"""작은 입력으로 해상도 지도의 예산, 미정, 가져오기, 모든 출력 축을 대조한다."""
from contextlib import redirect_stdout
import csv
from decimal import Decimal as D
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import import_quality
import resolution as r


def quality(ndcg, hits):
    return dict(ndcg10=D(ndcg), ndcg10_kind="측정", ndcg10_source="품질 시험",
                hits10=D(hits), hits10_kind="측정", hits10_source="정답 시험")


def curves():
    return {("scifact", 128, model, k): quality(q, hits) for model,k,q,hits in (
        ("cheap", 0, ".3", 1), ("small", 10, ".7", 3), ("small", 30, ".6", 2),
        ("small", 50, ".75", 3), ("small", 100, ".8", 4),
    )}


def cost(seconds, watts):
    return D(seconds), D(watts), "시간·전력 시험"


class ResolutionTest(unittest.TestCase):
    def test_budget_rejects_waste_and_never_lowers_the_selected_quality(self):
        costs = {("npu", "rerank", "small", 128, 0): cost(".05", 4)}

        def row(seconds, watts):
            return r.row_for("scifact", 1000, 128, "npu", seconds, D(watts), curves(), costs)

        runs = [row(3, 1), row(3, 2), row(3, 4), row(30, 4)]
        self.assertEqual([p["k"] for p in runs], [10,10,50,100])
        self.assertEqual([p["max_pairs"] for p in runs], [15,30,60,600])
        self.assertEqual([p["ndcg10"] for p in runs], sorted(p["ndcg10"] for p in runs))
        self.assertEqual(row(3,2), row(3,2))
        self.assertEqual(runs[1]["rerank_active_s"],D(".5"))
        self.assertEqual(runs[1]["rerank_s"],D(1))
        self.assertEqual(runs[1]["rerank_j"],D(2))
        self.assertNotIn("query_s", runs[1])
        self.assertEqual(runs[1]["query_kind"],r.UNKNOWN)

    def test_lookup_cost_is_charged_per_query_and_prep_is_separate(self):
        cs = {("npu", "rerank", "small", 128, 0): cost(".1",2),
              ("npu", "lookup", "", 0, 1000): cost("1",3),
              ("npu", "embed", "", 0, 0): cost(".25",4)}
        row = r.row_for("scifact",1000,128,"npu",3,D(2),curves(),cs)
        self.assertEqual((row["model"],row["k"],row["max_pairs"]),("small",10,15))
        self.assertEqual((row["query_s"],row["query_j"]), (D("2.5"),D(5)))
        self.assertEqual((row["index_active_s"],row["index_s"],row["index_j"]),(D(250),D(500),D(1000)))
        self.assertEqual((row["delta_ndcg10"],row["delta_hits10"]),(D(".4"),D(2)))
        cheap = r.row_for("scifact",1000,128,"npu",3,D(1),curves(),cs)
        self.assertEqual((cheap["model"],cheap["query_s"],cheap["query_j"]),("cheap",D(3),D(3)))
        not_enough = r.row_for("scifact",1000,128,"npu",3,D(".5"),curves(),cs)
        self.assertEqual(not_enough["status"],"예산 부족")

    def test_unknown_prices_that_could_win_are_not_ranked_as_a_loss(self):
        q = curves()
        q["scifact",128,"mid",30] = quality(".9",5)
        cs = {("npu","rerank","small",128,0):cost(".05",2)}
        row = r.row_for("scifact",1000,128,"npu",30,D(2),q,cs)
        self.assertEqual(row["status"], r.UNKNOWN)
        self.assertEqual(row["costed_points"], 4)
        self.assertEqual(r.row_for("scifact",1000,256,"npu",30,D(2),q,cs)["status"],r.UNKNOWN)
        q["scifact",128,"small",1000] = None
        q["scifact",128,"mid",30] = quality(".1",0)
        # 질 수밖에 없는 점의 비용과 예산 밖 점의 품질은 선택을 바꾸지 않는다.
        known = r.row_for("scifact",1000,128,"npu",3,D(2),q,cs)
        self.assertEqual(known["model"],"small")
        self.assertEqual(known["k"],50)

    def test_counts_capacity_before_quality_is_available(self):
        cs = {("npu","rerank","small",128,0):cost(".1",2)}
        row = r.row_for("scifact",1000,128,"npu",3,D(2),{},cs)
        self.assertEqual(row["max_pairs"],30)
        self.assertEqual(row["status"],r.UNKNOWN)

    def test_counts_all_chip_cells_including_same_worse_and_unknown(self):
        q = curves()
        roles = {name:{"role":role} for name,role in (("npu","npu"),("a","chip"),("b","chip"),("c","chip"))}
        cs = {("npu","rerank","small",128,0):cost(".2",1),
              ("a","rerank","small",128,0):cost("1",1),
              ("b","rerank","small",128,0):cost(".2",1)}
        items = [r.row_for("scifact",1000,128,n,3,D(2),q,cs) for n in roles]
        self.assertEqual([(z["same"],z["worse"],z["unknown"],z["same_or_worse"]) for z in r.comparisons(items,roles)],
                         [(0,1,0,1),(1,0,0,1),(0,0,1,0)])

    def test_demo_reads_the_imports_and_writes_all_axes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            raw = path/"step2.json"
            raw.write_text('{"scifact":{"cheap":{"ndcg10":0.300,"hits10":1},'
                           '"small_K10":{"ndcg10":0.7,"hits10":3},"small_meta":{"pairs":20},'
                           '"mid_vs_small_K100":{"mean_diff":0.1}}}',encoding="utf-8")
            quality_csv = path/"quality.csv"
            write_quality = list(import_quality.import_rows([(128,raw)]))
            self.assertEqual(len(write_quality),2)
            self.assertTrue(write_quality[1]["hits10_source"].endswith("#/scifact/small_K10/hits10"))
            r.write_rows(quality_csv,r.QUALITY_FIELDS,write_quality)
            with self.assertRaises(ValueError):
                list(import_quality.import_rows([(128,raw),(128,raw)]))

            devices = r.load_devices(r.HERE/"devices.csv")
            costs_path = path/"cost.csv"
            entries = []
            for op, model, length, docs, seconds, watts in (
                ("rerank","small",128,"",".05","2"),("lookup","","",1000,".1","1"),("embed","","","",".2","3"),
            ):
                entries.append(dict(device="npu", operation=op, model=model,length=length,documents=docs,
                                    seconds=seconds, seconds_kind="측정", seconds_source="시간 시험",
                                    watts=watts, watts_kind="추정",watts_source="전력 시험"))
            r.write_rows(costs_path,r.COST_FIELDS,entries)
            argv = ["resolution.py","--quality",str(quality_csv),"--costs",str(costs_path),"--out",str(path)]
            with patch.object(sys,"argv",argv),redirect_stdout(io.StringIO()) as console:
                r.main()
            first = console.getvalue().splitlines()[0]
            self.assertTrue(all(word in first for word in ("측정","추정","미정")))
            with (path/"map.csv").open(encoding="utf-8",newline="") as stream:
                table = list(csv.DictReader(stream))
            self.assertEqual(len(table), len(r.MAP_DATASETS)*len(r.MAP_CORPUS_SIZES)*
                             len(r.MAP_LENGTHS)*len(devices)*len(r.MAP_WAIT_S))
            row = next(e for e in table if (e["dataset"],e["documents"],e["length"],e["wait_s"],e["device"])
                       == ("scifact","1000","128","30","npu"))
            self.assertEqual((row["model"],row["k"],row["query_j"]),("small","10","1.10"))
            self.assertEqual((row["budget_w"],row["budget_source"]),("2","지휘가 가정함"))
            self.assertTrue(any(e["device"]=="chip_low" and e["status"]==r.UNKNOWN for e in table))
            self.assertEqual([z["documents"] for z in r.collection()],[60,240,30720])
            before = [(path/name).read_bytes() for name in ("map.csv","comparison.csv","collection.csv")]
            with patch.object(sys,"argv",argv),redirect_stdout(io.StringIO()):
                r.main()
            self.assertEqual(before,[(path/name).read_bytes() for name in ("map.csv","comparison.csv","collection.csv")])

    def test_import_does_not_certify_a_k_larger_than_the_scored_pairs(self):
        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp)/"step2.json"
            raw.write_text('{"scifact":{"small_K300":{"ndcg10":0.4,"hits10":2},'
                           '"small_K1000":{"ndcg10":0.4,"hits10":2},"small_meta":{"pairs":30000},'
                           '"n_q":100}}',encoding="utf-8")
            known, missing = import_quality.import_rows([(256,raw)])
            self.assertEqual(known["ndcg10_kind"],"측정")
            self.assertIsNone(missing["ndcg10"])
            self.assertEqual(missing["hits10_kind"],r.UNKNOWN)
            self.assertIn("100,000쌍",missing["ndcg10_source"])

    def test_bad_metric_boundaries(self):
        for v in ("NaN","-1","Infinity","0"):
            with self.subTest(v=v),self.assertRaises(ValueError):
                r.positive(v)
        with self.assertRaises(ValueError):
            r.metric({"seconds":"2","seconds_kind":"미정","seconds_source":"시험"},"seconds")


if __name__ == "__main__":
    unittest.main()
