"""동적 사양의 폭별 에너지, 값 섞기 일정과 호스트 전력 경계를 점검한다."""
from decimal import Decimal as D
import unittest

from chip_medium import mixed_macs
from dynamic_sizing import HERE, MEMORY, WIDTHS, choose, energy, grades, idle, read_inputs, size, workload
from params import MAP_LENGTHS, MODERN_DYNAMIC_SITES, MODERN_LAYERS


class DynamicSizingTest(unittest.TestCase):
    def setUp(self):
        self.values=read_inputs(HERE/"dynamic_inputs.csv")
        self.length=max(MAP_LENGTHS)
        self.work=workload(self.length,self.values)

    def test_counts_widths_and_charges_av_time_once(self):
        counts=mixed_macs(self.length,(),dynamic_inputs=MODERN_DYNAMIC_SITES)
        self.assertEqual([self.work[k] for k in WIDTHS],[counts[k] for k in WIDTHS])
        self.assertEqual(self.work["dot_macs"],sum(self.work[k] for k in WIDTHS)-counts["av_u16xs16"])
        layers=[workload(self.length,self.values,layer=i) for i in range(MODERN_LAYERS)]
        self.assertEqual(sum(x["mac_8x8"] for x in layers),self.work["mac_8x8"])
        self.assertEqual(sum(x["softmax_cycles"] for x in layers),self.work["softmax_cycles"])

    def test_energy_ratios_and_host_stay_visible(self):
        values=self.values
        baseline=energy(self.work,values,MEMORY[0])
        high=energy(self.work,values,MEMORY[-1])
        self.assertAlmostEqual(high/baseline,(D(61)+31+18)/61)
        self.assertGreater(high,baseline)
        rating=size(self.work,values,MEMORY[-1],4,D(2))
        self.assertEqual(rating["joules"],high+idle(values)*rating["seconds"])
        self.assertLess(rating["pairs_s"],size(self.work,values,MEMORY[-1],16,D(2))["pairs_s"])

    def test_best_grade_fits_its_cap_and_next_line_exceeds_it(self):
        values=self.values
        high=choose(self.work,values,MEMORY[-1],D(2))
        self.assertLessEqual(high["watts"],2)
        self.assertGreater(size(self.work,values,MEMORY[-1],high["lines"]+1,D(2))["watts"],2)
        configured=grades(values)
        self.assertLess(configured["chip_low"]["lines"],configured["chip_high"]["lines"])
        self.assertGreater(configured["chip_low"]["budget_w"],idle(values))


if __name__=="__main__":
    unittest.main()
