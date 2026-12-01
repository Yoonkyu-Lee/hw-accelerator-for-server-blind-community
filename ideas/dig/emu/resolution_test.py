"""Check budgets, open inputs, importers, and all map output axes with small test inputs."""
from contextlib import redirect_stdout
import csv
from decimal import Decimal as D
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import import_quality
from import_costs import package_costs
import resolution as r


def quality(ndcg, hits):
    return dict(ndcg10=D(ndcg), ndcg10_kind="measured", ndcg10_source="quality test",
                hits10=D(hits), hits10_kind="measured", hits10_source="golden result test")


def curves():
    return {("scifact",128,model,k,""):quality(q,hits) for model,k,q,hits in (
        ("cheap", 0, ".3", 1), ("small", 10, ".7", 3), ("small", 30, ".6", 2),
        ("small", 50, ".75", 3), ("small", 100, ".8", 4),
    )}


def cost(seconds, watts):
    return D(seconds), D(watts), "time and power test"


class ResolutionTest(unittest.TestCase):
    def test_budget_rejects_waste_and_never_lowers_the_selected_quality(self):
        costs = {("npu", "rerank", "small", 128, 0): cost(".05", 4)}

        def row(seconds, watts):
            return r.row_for("scifact", 1000, 128, "npu", seconds, D(watts), curves(), costs)

        runs = [row(3, 1), row(3, 2), row(3, 4), row(30, 4)]
        self.assertEqual([p["k"] for p in runs], [10,10,50,100])
        self.assertEqual([p["costed_points"] for p in runs], [4,4,4,4])
        self.assertEqual([p["ndcg10"] for p in runs], sorted(p["ndcg10"] for p in runs))
        self.assertEqual(row(3,2), row(3,2))
        self.assertEqual(runs[1]["rerank_active_s"],D(".5"))
        self.assertEqual(runs[1]["rerank_s"],D(1))
        self.assertEqual(runs[1]["rerank_j"],D(2))
        self.assertNotIn("query_s", runs[1])
        self.assertEqual(runs[1]["boundary"],"prepared candidates")

    def test_lookup_cost_is_charged_per_query_and_prep_is_separate(self):
        cs = {("npu", "rerank", "small", 128, 0): cost(".1",2),
              ("npu", "lookup", "", 0, 1000): cost("1",3),
              ("npu", "embed", "", 0, 0): cost(".25",4)}
        row = r.row_for("scifact",1000,128,"npu",3,D(2),curves(),cs)
        self.assertEqual((row["model"],row["k"]),("small",10))
        self.assertEqual((row["query_s"],row["query_j"]), (D("2.5"),D(5)))
        self.assertEqual((row["delta_ndcg10"],row["delta_hits10"]),(D(".4"),D(2)))
        cheap = r.row_for("scifact",1000,128,"npu",3,D(1),curves(),cs)
        self.assertEqual((cheap["model"],cheap["query_s"],cheap["query_j"]),("cheap",D(3),D(3)))
        not_enough = r.row_for("scifact",1000,128,"npu",3,D(".5"),curves(),cs)
        self.assertEqual(not_enough["status"],"over budget")

    def test_unpriced_options_are_counted_alongside_the_known_choice(self):
        q = curves()
        q["scifact",128,"mid",30,""] = quality(".9",5)
        cs = {("npu","rerank","small",128,0):cost(".05",2)}
        row = r.row_for("scifact",1000,128,"npu",30,D(2),q,cs)
        self.assertEqual(row["status"],r.ESTIMATE)
        self.assertEqual(row["unmodeled_points"],1)
        self.assertEqual(row["model"],"small")
        self.assertEqual(row["costed_points"], 4)
        self.assertEqual(r.row_for("scifact",1000,256,"npu",30,D(2),q,cs)["status"],r.UNKNOWN)

    def test_missing_quality_stays_unknown(self):
        cs = {("npu","rerank","small",128,0):cost(".1",2)}
        row = r.row_for("scifact",1000,128,"npu",3,D(2),{},cs)
        self.assertEqual(row["status"],r.UNKNOWN)

    def test_unknown_power_preserves_time_only_choice(self):
        q=curves()
        q["scifact",128,"gte",10,"lateon/int8-q32"]=quality(".9",5)
        cs={("gpu","rerank","small",128,0):(D(".1"),None,"measured latency"),
            ("gpu","rerank","gte",128,0):(D(".05"),None,"measured latency"),
            ("gpu","vectors","lateon/int8-q32",128,0):(D(".1"),None,"measured latency")}
        point=r.row_for("scifact",1000,128,"gpu",1,D(2),q,cs)
        self.assertEqual((point["status"],point["basis"]),("open","time only"))
        self.assertEqual((point["vectors"],point["rerank_s"],point["rerank_j"]),("lateon/int8-q32",D(".6"),None))

    def test_measured_idle_can_exceed_budget_even_when_timing_fits(self):
        cs={("gpu","rerank","small",128,0):(D(".05"),None,"measured latency"),
            ("gpu","idle","",0,0):cost(1,35)}
        point=r.row_for("scifact",1000,128,"gpu",30,D(2),curves(),cs)
        self.assertEqual(point["status"],"over budget")
        self.assertEqual(point["missing"],"idle power exceeds the budget")
        self.assertEqual((point["time_k"],point["time_ndcg10"]),(100,D(".8")))
        night=next(r.night_rows(("gpu",),cs,D(2)))
        self.assertEqual(night["status"],"over budget")

    def test_package_cost_import_keeps_paired_time_power_and_reference_mark(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            pairs=dict(pairs=960,repeats=3,total_s=120,gross_j=5760,reference_only=True)
            (folder/"summary.json").write_text(json.dumps(
                dict(idle_w=35,idle_runs=7,devices={"CPU":pairs,"GPU":pairs})),encoding="utf-8")
            cpu,idle,gpu,_=package_costs(folder)
            self.assertEqual((cpu["device"],cpu["model"],cpu["length"]),("cpu_all","gte",256))
            self.assertEqual((cpu["seconds"],cpu["watts"],cpu["watts_kind"]),(D(".125"),D(48),"measured"))
            self.assertEqual((idle["watts"],idle["watts_kind"]),(D(35),"measured"))
            self.assertIn("reference value",gpu["watts_source"])

    def test_night_charges_the_idle_power_through_the_entire_window(self):
        cs={("gpu","embed","",0,0):(D(".2"),None,"measured latency"),
            ("chip","idle","",0,0):cost(1,".5"),
            ("chip","embed","",0,0):cost(".2",3)}
        night={(x["device"],x["documents"]):x for x in r.night_rows(("gpu","chip"),cs,D(2))}
        self.assertEqual(night["gpu",1_000_000]["time_only_documents"],144000)
        self.assertEqual(night["gpu",1_000_000]["status"],"open")
        self.assertEqual((night["chip",1_000_000]["vector_documents"],night["chip",1_000_000]["night_j"]),
                         (86400,D(57600)))
        self.assertEqual(night["chip",1000]["night_j"],D(14900))

    def test_counts_all_chip_cells_including_same_worse_and_unknown(self):
        q = curves()
        roles = {name:{"role":role} for name,role in (("npu","npu"),("a","chip"),("b","chip"),("c","chip"))}
        cs = {("npu","rerank","small",128,0):cost(".2",1),
              ("a","rerank","small",128,0):cost("1",1),
              ("b","rerank","small",128,0):cost(".2",1)}
        items = [r.row_for("scifact",1000,128,n,3,D(2),q,cs) for n in roles]
        strict=[z for z in r.comparisons(items,roles) if z["basis"]=="time and power"]
        self.assertEqual([(z["same"],z["worse"],z["unknown"],z["same_or_worse"]) for z in strict],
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
                                    seconds=seconds, seconds_kind="measured", seconds_source="time test",
                                    watts=watts, watts_kind="estimated",watts_source="power test"))
            r.write_rows(costs_path,r.COST_FIELDS,entries)
            argv = ["resolution.py","--quality",str(quality_csv),"--costs",str(costs_path),"--out",str(path)]
            with patch.object(sys,"argv",argv),redirect_stdout(io.StringIO()) as console:
                r.main()
            first = console.getvalue().splitlines()[0]
            self.assertTrue(all(word in first for word in ("measured","estimated","open")))
            with (path/"map.csv").open(encoding="utf-8",newline="") as stream:
                table = list(csv.DictReader(stream))
            self.assertEqual(len(table),len(r.MAP_DATASETS)*len(r.MAP_CORPUS_SIZES)*len(devices)*len(r.QUERY_WAITS))
            row = next(e for e in table if (e["dataset"],e["documents"],e["length"],e["wait_s"],e["device"])
                       == ("scifact","1000","128","30","npu"))
            self.assertEqual((row["model"],row["k"],row["query_j"]),("small","10","1.10"))
            self.assertEqual(row["budget_w"],"2")
            self.assertTrue(any(e["device"]=="chip_low" and e["status"]==r.UNKNOWN for e in table))
            self.assertEqual([z["documents"] for z in r.collection()],[60,240,30720])
            before = [(path/name).read_bytes() for name in ("map.csv","comparison.csv","collection.csv","night.csv")]
            with patch.object(sys,"argv",argv),redirect_stdout(io.StringIO()):
                r.main()
            self.assertEqual(before,[(path/name).read_bytes() for name in ("map.csv","comparison.csv","collection.csv","night.csv")])

    def test_import_does_not_certify_a_k_larger_than_the_scored_pairs(self):
        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp)/"step2.json"
            raw.write_text('{"scifact":{"small_K300":{"ndcg10":0.4,"hits10":2},'
                           '"small_K1000":{"ndcg10":0.4,"hits10":2},"small_meta":{"pairs":30000},'
                           '"n_q":100}}',encoding="utf-8")
            known, missing = import_quality.import_rows([(256,raw)])
            self.assertEqual(known["ndcg10_kind"],"measured")
            self.assertIsNone(missing["ndcg10"])
            self.assertEqual(missing["hits10_kind"],r.UNKNOWN)
            self.assertIn("100,000 pairs",missing["ndcg10_source"])

    def test_bad_metric_boundaries(self):
        for v in ("NaN","-1","Infinity","0"):
            with self.subTest(v=v),self.assertRaises(ValueError):
                r.positive(v)
        with self.assertRaises(ValueError):
            r.metric({"seconds":"2","seconds_kind":"open","seconds_source":"test"},"seconds")


if __name__ == "__main__":
    unittest.main()
