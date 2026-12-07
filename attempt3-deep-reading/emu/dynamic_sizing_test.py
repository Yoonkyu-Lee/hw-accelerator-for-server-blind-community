"""Reproduce a real layer trace and check energy and power budget limits."""
from decimal import Decimal as D
import unittest

from dynamic_schedule import ANCHOR_LENGTH, ANCHOR_LINES, H, layer_schedule, narrow, projection, resident_fractions
from dynamic_sizing import (
    ENERGY_FIELDS, HERE, balanced_aux, choose, evaluate, grades, read_inputs,
)
from import_costs import chip_costs
from params import MAP_LENGTHS


class DynamicSizingTest(unittest.TestCase):
    def setUp(self):
        self.values = read_inputs(HERE/"dynamic_inputs.csv")
        self.length = max(MAP_LENGTHS)

    def test_p16_layer_cycles_and_bytes_match_the_original_log(self):
        rows = layer_schedule(ANCHOR_LENGTH,1,ANCHOR_LINES,dynamic=False)
        expected = dict(control=43,tables=5126,norm1=26069,qkv=226948,rotary=26884,attention=44368,
                        output=75652,residual1=13638,norm2=26069,mlp_in=226948,
                        geglu=21317,mlp_out=112516,residual2=13638)
        self.assertEqual({r["stage"]:r["cycles"] for r in rows},expected)
        self.assertEqual(sum(r["cycles"] for r in rows),819216)
        self.assertEqual(sum(r["weights"] for r in rows),5013504)
        # The raw trace prints three categories separately: 313420 coefficients + 148 header words + 108548 table entries.
        self.assertEqual(sum(r["coeff"] for r in rows),313420+148+108548)
        self.assertEqual(sum(sum(r["reads"].values()) for r in rows),11157504)
        self.assertEqual(sum(sum(r["writes"].values()) for r in rows),405504)
        self.assertEqual(sum(r["score_reads"] for r in rows),6144)
        self.assertEqual(sum(r["score_writes"] for r in rows),3072)

    def test_dynamic_scans_use_wide_reads_and_narrow_broadcast(self):
        wide = {r["stage"]:r for r in layer_schedule(16,1,16,dynamic=False)}
        dynamic = {r["stage"]:r for r in layer_schedule(16,1,16)}
        for key in ("qkv","mlp_in","mlp_out"):
            self.assertEqual(sum(wide[key]["reads"].values()),2*dynamic[key]["reads"]["n8"])
            self.assertEqual(wide[key]["weights"],dynamic[key]["weights"])
        self.assertEqual(sum(dynamic["shift_qkv"]["reads"].values()),16*H*4)
        self.assertEqual(dynamic["attention"],wide["attention"])

    def test_small_dynamic_trace_checks_scan_and_new_dot_pipeline(self):
        # Local L8, P16, width-128 layer from rtl-7623274-dynamic-small.log.
        scan = narrow("shift",8,128,1,"y")
        qkv = projection("qkv",8,128,384,16,"n8","qkv",narrow=True)
        self.assertEqual((scan["cycles"],qkv["cycles"]),(2116,5596))
        self.assertEqual((scan["reads"]["y"],scan["writes"]["n8"],qkv["reads"]["n8"]),(4096,1024,24576))

    def test_sram_spill_preserves_bytes_and_slow_clock_preserves_dynamic_energy(self):
        v = self.values
        args = (self.length,v,16,1)
        small = evaluate(*args,"act16",D(2),v["reference_ns"],v["dram_low"])
        large = evaluate(*args,"act512",D(2),v["reference_ns"],v["dram_low"])
        slow = evaluate(*args,"act16",D(2),v["slow_ns"],v["dram_low"])
        self.assertGreater(small["act_spill_b"],large["act_spill_b"])
        self.assertEqual(small["act_read_b"],large["act_read_b"])
        self.assertGreater(small["dram_j"],large["dram_j"])
        for k in ("projection_j","post_j","controller_j","sram_j","dram_j"):
            self.assertEqual(small[k],slow[k])
        self.assertGreater(slow["active_s"],small["active_s"])
        fractions = resident_fractions(self.length,16384)
        self.assertEqual(sum(fit for fit,_ in fractions.values()),16384)

    def test_budgeted_point_charges_wait_leakage_total_and_keeps_infeasible_macro(self):
        v = self.values
        high = grades(v)["chip_high"]
        self.assertLessEqual(high["watts"],D(2))
        self.assertLessEqual(high["aux_sets"],balanced_aux(self.length,high["lines"]))
        self.assertAlmostEqual(sum(high[k] for k in ENERGY_FIELDS),high["joules"],places=22)
        self.assertGreater(high["sram_j"],0)
        self.assertGreater(high["post_j"],0)
        huge = choose(self.length,v,D(2),v["slow_ns"],v["dram_high"],memories=("act4096",))
        self.assertEqual(huge["status"],"no feasible design")
        self.assertIsNone(v["attention_dynamic_mw"])

    def test_proxy_and_its_sensitivity_increase_same_hardware_cost(self):
        v = self.values
        args = self.length,v,16,1,"act16",D(2),v["slow_ns"],v["dram_high"]
        known = evaluate(*args,proxy=False)
        full = evaluate(*args)
        up = evaluate(*args,scale=D("1.50"))
        self.assertEqual(full["dram_j"],known["dram_j"])
        self.assertEqual(full["sram_j"],known["sram_j"])
        self.assertGreater(full["post_j"],known["post_j"])
        self.assertGreater(up["joules"],full["joules"])
        self.assertLessEqual(up["pairs_s"],full["pairs_s"])

    def test_map_gets_active_cost_before_its_shared_power_budget(self):
        high = grades(self.values)["chip_high"]
        rows = list(chip_costs(self.values))
        row = next(r for r in rows if (r["device"],r["model"],r["length"])==("chip_high","gte",self.length))
        self.assertEqual((row["seconds"],row["watts"]),(high["active_s"],high["busy_w"]))
        missing = next(r for r in rows if (r["device"],r["model"],r["length"])==("chip_high","ettin32",self.length))
        self.assertEqual((missing["seconds_kind"],missing["watts_kind"]),("open","open"))


if __name__ == "__main__":
    unittest.main()
