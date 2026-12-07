"""Check rounding, saturation, and masks in integer layers, including fixed-seed boundary cases."""
import math
import random
import unittest

from integer import (
    activation_table, attention, embedding, gelu, layer_norm, linear, linear_acc, requantize,
    residual, round_div, round_shift, softmax, tanh, weighted_values,
)
from params import ACC_MAX, ACC_MIN, MULT_ONE, NORM_AFFINE_ONE, SCALE_ONE


class FixedPointTest(unittest.TestCase):
    def test_halves_round_away_from_zero(self):
        self.assertEqual([round_shift(x, 1) for x in range(-5, 6)], [-3,-2,-2,-1,-1,0,1,1,2,2,3])
        self.assertEqual([round_div(x, 4) for x in (-10, -6, -2, -1, 0, 1, 2, 6, 10)], [-3,-2,-1,0,0,0,1,2,3])

    def test_linear_accumulator_limits_and_saturation(self):
        self.assertEqual(linear_acc([[-128, 127, 0]], [[-128, 127, 0]], [0]), [[32513]])
        self.assertEqual(linear_acc([[1],[-1],[0]], [[1],[1]], [ACC_MAX,ACC_MIN]),
                         [[ACC_MAX,ACC_MIN+1],[ACC_MAX-1,ACC_MIN],[ACC_MAX,ACC_MIN]])
        self.assertEqual(linear_acc([[1,-1]], [[1,1]], [ACC_MAX]), [[ACC_MAX]])
        self.assertEqual(requantize(ACC_MIN, MULT_ONE), -128)
        self.assertEqual(requantize(ACC_MAX, MULT_ONE), 127)
        self.assertEqual(requantize(0, 0), 0)

    def test_boundaries_reject_instead_of_silently_narrowing(self):
        bad_calls = (
            lambda: linear_acc([[128]], [[1]], [0]),
            lambda: linear_acc([[1]], [[-129]], [0]),
            lambda: linear_acc([[1]], [[1]], [ACC_MAX+1]),
            lambda: linear_acc([[1]], [[1,2]], [0]),
            lambda: softmax([1,2], [False,False]),
            lambda: gelu([[128]], activation_table("gelu", SCALE_ONE, SCALE_ONE)),
            lambda: layer_norm([[32768]], ([1], [1], 1)),
            lambda: embedding([2], [0], ([[0]], [[0]], [[0]], [MULT_ONE]*3)),
            lambda: round_div(3, 0),
        )
        for call in bad_calls:
            with self.subTest(call=call), self.assertRaises(ValueError):
                call()

    def test_random_linear_matches_an_independent_dot_and_division(self):
        rng = random.Random(8128)
        x = [[rng.randrange(-128,128) for _ in range(9)] for _ in range(7)]
        w = [[rng.randrange(-128,128) for _ in range(9)] for _ in range(5)]
        b = [rng.randrange(-10000,10000) for _ in w]
        mul = [rng.randrange(2*MULT_ONE) for _ in w]
        expected = []
        for row in x:
            c = [sum(a*z for a,z in zip(row,col))+bias for col,bias in zip(w,b)]
            expected.append([max(-128,min(127,math.floor(q+0.5) if q>=0 else math.ceil(q-0.5)))
                             for v,m in zip(c,mul) for q in [v*m/MULT_ONE]])
        self.assertEqual(linear(x,(w,b,mul)), expected)

    def test_residual_aligns_before_single_rounding(self):
        scales = (MULT_ONE//2, MULT_ONE//2)
        self.assertEqual(residual([[1, -1, -128]], [[0,-2,-128]], scales), [[1,-2,-128]])
        self.assertEqual(residual([[127,-128]], [[127,-128]], (ACC_MAX, ACC_MAX)), [[32767,-32768]])

    def test_attention_uses_a_row_denominator_and_discards_masked_keys(self):
        self.assertEqual(softmax([ACC_MIN,0,ACC_MAX], [True,True,False]), ([0,255,0],255))
        self.assertEqual(softmax([0]*512, [True]*512), ([255]*512,130560))
        # This sum's Q24 reciprocal produces a magnitude below the exact halfway rounding boundary.
        self.assertEqual(weighted_values([255,255,0], [[127],[-128],[127]], MULT_ONE, 510), [0])
        self.assertEqual(attention([[0],[0]], [[0],[0]], [[-128],[127]], 1, MULT_ONE, MULT_ONE, [True,False]),
                         [[-128],[-128]])

    def test_gelu_and_tanh_keep_zero_and_clip_extrema(self):
        f = activation_table("gelu", SCALE_ONE//16, SCALE_ONE//16)
        t = activation_table("tanh", SCALE_ONE//16, SCALE_ONE//128)
        self.assertEqual(gelu([[-128,0,127]], f), [[0,0,127]])
        self.assertEqual(tanh([[-128,0,127]], t), [[-128,0,127]])
        self.assertEqual(gelu([[-16,16]], f), [[-3,13]])

    def test_seeded_nonlinear_reference_within_one_output_bin(self):
        rng = random.Random(331)
        xs = [rng.randrange(-128,128) for _ in range(64)]
        table = activation_table("gelu", SCALE_ONE//32, SCALE_ONE//32)
        actual = gelu([xs],table)[0]
        for v,y in zip(xs,actual):
            expected = v*0.5*(1+math.erf(v/(32*math.sqrt(2))))
            self.assertLessEqual(abs(y-expected), 1)
        scores = [rng.randrange(-4096,4096) for _ in range(32)]
        keep = [i%3 != 0 for i in range(len(scores))]
        exp, denom = softmax(scores,keep)
        peak = max(x for x,valid in zip(scores,keep) if valid)
        self.assertEqual(denom,sum(exp))
        for score, valid, q in zip(scores,keep,exp):
            expected = 255*math.exp((score-peak)/256) if valid else 0
            self.assertLessEqual(abs(q-expected), 1)

    def test_residual_and_layernorm_with_seeded_known_scales(self):
        rng = random.Random(9493)
        left = [rng.randrange(-128,128) for _ in range(31)]
        right = [rng.randrange(-128,128) for _ in left]
        exact = [3*a+2*b for a,b in zip(left,right)]
        wide = residual([left],[right],(3*MULT_ONE,2*MULT_ONE))
        self.assertEqual(wide,[exact])
        mu = sum(exact)/len(exact)
        variance = sum((x-mu)**2 for x in exact)/len(exact)
        expected = [17*(x-mu)/math.sqrt(variance) for x in exact]
        result = layer_norm(wide,([17*NORM_AFFINE_ONE]*31,[0]*31,1))[0]
        self.assertTrue(all(abs(x-y) < 0.51 for x,y in zip(expected,result)))

    def test_normalization_constant_two_point_and_full_width(self):
        gamma = [4*NORM_AFFINE_ONE]*2
        beta = [0, NORM_AFFINE_ONE]
        self.assertEqual(layer_norm([[0,0],[-32768,32767],[12,-12]], (gamma,beta,1)),
                         [[0,1],[-4,5],[4,-3]])
        rng = random.Random(19)
        xs = [rng.randrange(-32768,32768) for _ in range(384)]
        unit = [NORM_AFFINE_ONE]*384
        zeros = [0]*384
        self.assertEqual(layer_norm([xs], (unit,zeros,1))[0],
                         layer_norm([[-1-x for x in xs]], ([-u for u in unit],zeros,1))[0])


if __name__ == "__main__":
    unittest.main()
