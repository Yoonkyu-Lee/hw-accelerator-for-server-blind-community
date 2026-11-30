"""정수 채점기의 층별 산수, 두 길이의 사양 한도와 지도 비용표 연결을 확인한다."""
import csv
from decimal import Decimal
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from chip_sizing import (
    AREA_LIMIT_MM2, GRADE_DIVISORS, MAP_LENGTHS, MAP_POWER_W, ROUGH, UNKNOWN,
    batch_load, choose, fastest, load_inputs, point, workload,
)
from resolution import HERE, load_costs, load_devices


class ChipSizingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = load_inputs(HERE/"chip_inputs.csv", trial=True)
        cls.values = {name: entry[0] for name, entry in cls.entries.items()}

    def test_last_layer_only_scores_one_query_but_projects_all_keys_and_values(self):
        # MiniLM 256토큰 연산 세기에서 끝 층에 생략 가능한 행을 직접 빼 본다(어림).
        rows = workload(256)
        last = rows[-2]
        self.assertEqual(last["query_rows"], 1)
        old_total = 3_020_046_720
        removed = 255*(2*384**2 + 2*384*1536 + 2*256*384)
        new_total = sum(sum(row["dense_macs"]) + row["attention_macs"] for row in rows)
        self.assertEqual(old_total-removed, new_total)
        self.assertEqual(last["dense_macs"][1:3], (256*384**2,)*2)
        self.assertEqual(last["attention_macs"], 2*256*384)

    def test_more_lanes_do_not_reduce_pairs_per_second(self):
        for length in MAP_LENGTHS:
            for batch in (1, 3):
                rates = [point(length, lanes, batch, self.values)["pairs_s"]
                         for lanes in (1, 16, 128, 1_024, 2_223, 4_096)]
                self.assertEqual(rates, sorted(rates))

    def test_weight_reuse_and_scratch_growth(self):
        one, scratch = batch_load(256, 1)
        three, scratch_three = batch_load(256, 3)
        self.assertEqual(three-one, 2*256*384)
        self.assertLess(Decimal(three)/3, one)
        self.assertEqual(scratch_three, scratch*3)
        many = point(256, 128, 3, self.values)
        single = point(256, 128, 1, self.values)
        self.assertLess(many["weight_j_pair"], single["weight_j_pair"])
        self.assertLess(many["tile_j_pair"], single["tile_j_pair"])
        self.assertEqual(many["scratch_j_pair"], single["scratch_j_pair"])

    def test_power_and_area_apply_to_both_lengths(self):
        points = list(choose(self.entries))
        self.assertEqual(len(points), len(GRADE_DIVISORS)*len(MAP_LENGTHS))
        for device, divisor in GRADE_DIVISORS.items():
            group = [row for row in points if row["device"] == device]
            self.assertEqual(len({(row["lanes"], row["batch"]) for row in group}), 1)
            for row in group:
                self.assertEqual(row["kind"], ROUGH)
                self.assertLessEqual(row["watts"], Decimal(MAP_POWER_W)/divisor)
                self.assertLessEqual(row["area_mm2"], AREA_LIMIT_MM2)
        for impossible in ({"power": self.values["static_w"]}, {"area": Decimal("0.01")}):
            self.assertTrue(all(row["kind"] == UNKNOWN for row in choose(self.entries, **impossible)))

    def test_binary_search_matches_all_points_on_a_small_feasible_grid(self):
        values = dict(self.values, lane_um2=Decimal("1000000"), scratch_um2_byte=Decimal("1"))
        area = Decimal("5.5")
        # 128토큰이 전력을 먼저 넘는 경우까지 양쪽 길이를 견준다.
        target = [point(length, 3, 2, values) for length in MAP_LENGTHS]
        budget = sum(row["watts"] for row in target)/2
        self.assertGreater(target[0]["watts"], budget)
        self.assertLess(target[1]["watts"], budget)
        feasible = []
        for n in range(1, 6):
            for batch in range(1, 7):
                group = [point(length, n, batch, values) for length in MAP_LENGTHS]
                if all(row["watts"] <= budget and row["area_mm2"] <= area for row in group):
                    feasible.append(min(row["pairs_s"] for row in group))
        chosen = fastest(values, budget, area)
        self.assertEqual(min(row["pairs_s"] for row in chosen), max(feasible))
        self.assertTrue(all(row["watts"] <= budget for row in chosen))

    def test_bad_clock_cannot_produce_a_grade(self):
        entries = dict(self.entries, critical_ns=(Decimal(5), ROUGH, "시험 가정"))
        for row in choose(entries):
            self.assertEqual(row["kind"], UNKNOWN)
            self.assertIn("클록 주기", row["source"])

    def test_missing_and_trial_exports_load_in_resolution_map(self):
        devices = load_devices(HERE/"devices.csv")
        original = load_costs(HERE/"costs.csv", devices)
        keys = {(grade, "rerank", "small", length, 0)
                for grade in GRADE_DIVISORS for length in MAP_LENGTHS}
        with TemporaryDirectory() as folder:
            for trial in (False, True):
                out = Path(folder)/str(trial)
                cmd = [sys.executable, str(HERE/"chip_sizing.py"), "--out", str(out)]
                if trial:
                    cmd.append("--trial")
                proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", check=True)
                self.assertIn("어림", proc.stdout.splitlines()[0])
                exported = load_costs(out/"costs.csv", devices)
                self.assertEqual(exported.keys(), original.keys() | keys)
                for key in original.keys() - keys:
                    self.assertEqual(exported[key], original[key])
                for key in keys:
                    if trial:
                        self.assertGreater(exported[key][0], 0)
                        self.assertIn(ROUGH, exported[key][2])
                    else:
                        self.assertEqual(exported[key][:2],(None,None))
                        self.assertIn("입력 대기",exported[key][2])
                with (out/"process.csv").open(encoding="utf-8", newline="") as stream:
                    row, = csv.DictReader(stream)
                self.assertEqual(row["kind"], ROUGH)
                self.assertEqual(Decimal(row["area_factor"]), (Decimal(7)/45)**2)


if __name__ == "__main__":
    unittest.main()
