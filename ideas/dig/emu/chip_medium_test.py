"""Check mean pooling, local attention, and spill traffic for a chip with insufficient SRAM."""
import unittest

from chip_medium import fixed_grades, key_widths, matrix_weight_bytes, mixed_macs, modern_workload, precision_macs, sram_choices, summarize
from chip_sizing import HERE, MAP_LENGTHS, choose, load_inputs, point
from params import MODERN_DYNAMIC_SITES, MODERN_HEADS, MODERN_HIDDEN, MODERN_LAYERS, MODERN_NARROW_GROUPS


class ChipMediumTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = load_inputs(HERE/"chip_inputs.csv", trial=True)
        cls.values = {name:entry[0] for name,entry in cls.entries.items()}

    def test_mean_pool_keeps_all_final_queries_and_local_windows_respect_edges(self):
        length = max(MAP_LENGTHS)
        rows = modern_workload(length)
        self.assertEqual(rows[-2]["query_rows"], length)
        self.assertEqual(key_widths(length, 0), (length,)*length)
        local = key_widths(length, 1)
        self.assertEqual(local[0], 65)
        self.assertEqual(local[64], 129)
        self.assertEqual(local, local[::-1])
        self.assertEqual(rows[2]["attention_macs"], 2*sum(local)*MODERN_HIDDEN)
        self.assertEqual(sum(n for _,n in rows[2]["softmax_widths"]), length*MODERN_HEADS)
        self.assertEqual(sum(r["norm_rows"] for r in rows), (2*MODERN_LAYERS+1)*length+1)
        # Independent check: sum the products of matrix dimensions in the public ONNX.
        self.assertEqual(matrix_weight_bytes(), 149_570_304)

    def test_fixed_sram_adds_external_traffic_and_keeps_area(self):
        length = max(MAP_LENGTHS)
        room = point(length, 1024, 1, self.values, modern_workload)["scratch_bytes"]
        full = point(length, 1024, 1, self.values, modern_workload, room)
        smaller = point(length, 1024, 1, self.values, modern_workload, room//2)
        self.assertEqual(full["spill_bytes_batch"], 0)
        self.assertEqual(smaller["weight_bytes_batch"], full["weight_bytes_batch"])
        self.assertGreater(smaller["spill_bytes_batch"], 0)
        self.assertGreater(smaller["spill_j_pair"], 0)
        self.assertGreater(smaller["batch_cycles"], full["batch_cycles"])
        self.assertLess(smaller["area_mm2"], full["area_mm2"])

    def test_wide_precision_preserves_work_and_counts_both_wide_attention_products(self):
        narrow,attention,whole,*mixed=precision_macs(max(MAP_LENGTHS))
        for row in (attention,whole):
            self.assertEqual(row["mac_8x8"]+row["mac_16x8"]+row["mac_16x16"],narrow["mac_8x8"])
            self.assertEqual(row["qk_s16xs16"]+row["av_u16xs16"],row["mac_16x16"])
        self.assertGreater(whole["mac_16x8"],attention["mac_16x8"])
        self.assertEqual(whole["mac_8x8"],0)
        self.assertFalse(whole["reference"])
        for row in mixed:
            self.assertEqual(row["reference"],row["precision"]=="dynamic")
            self.assertEqual(sum(row[key] for key in ("mac_8x8","mac_16x8","mac_16x16")),narrow["mac_8x8"])

    def test_mixed_geometry_separates_query_keys_value_mix_and_gate(self):
        length = max(MAP_LENGTHS)
        rows = modern_workload(length)
        all_groups = mixed_macs(length,MODERN_NARROW_GROUPS)
        alone = mixed_macs(length,("norm-first",))
        attention = sum(row["attention_macs"] for row in rows)//2
        wo = length*MODERN_LAYERS*MODERN_HIDDEN**2
        self.assertEqual(all_groups["mac_16x8"],wo+attention)
        self.assertEqual(all_groups["mac_16x16"],0)
        self.assertEqual(all_groups["qk_s8xs8"],attention)
        self.assertEqual(all_groups["av_u16xs8"],attention)
        self.assertEqual(all_groups["gate_8x8"],sum(row["gate_products"] for row in rows[1:-1]))
        self.assertEqual(alone["mac_8x8"],sum(row["dense_macs"][0]+row["dense_macs"][2]
                                            for row in rows[1:1+MODERN_LAYERS//2]))

    def test_dynamic_sites_count_only_their_projection_inputs(self):
        length = max(MAP_LENGTHS)
        rows = modern_workload(length)
        for site,index in zip(MODERN_DYNAMIC_SITES,(0,2,3),strict=True):
            counts = mixed_macs(length,(),dynamic_inputs=(site,))
            self.assertEqual(counts["mac_8x8"],sum(row["dense_macs"][index] for row in rows[1:-1]))
            self.assertEqual(counts["mac_16x16"],sum(row["attention_macs"] for row in rows))

    def test_resizing_includes_fixed_hardware_as_a_candidate(self):
        small = list(choose(self.entries))
        fixed = list(summarize("fixed", fixed_grades(small, self.values), self.values))
        sizes = {row["scratch_reserved_bytes"] for row in small}
        resized = list(choose(self.entries,work=modern_workload,
                              capacities=lambda b,full:sram_choices(b,full,sizes)))
        self.assertTrue(any("pairs_s" in row for row in fixed))
        for old,new in zip(fixed,resized):
            self.assertEqual((old["device"],old["length"]), (new["device"],new["length"]))
            self.assertLessEqual(new["watts"], new["budget_w"])
            self.assertLessEqual(new["area_mm2"], new["area_limit_mm2"])
            if "pairs_s" in old:
                if old["length"] == max(MAP_LENGTHS):
                    self.assertGreaterEqual(new["pairs_s"], old["pairs_s"])
                self.assertGreater(old["bandwidth_pairs_s"], old["pairs_s"])


if __name__ == "__main__":
    unittest.main()
