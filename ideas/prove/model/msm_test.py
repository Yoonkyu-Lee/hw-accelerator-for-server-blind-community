"""Check signed Pippenger against affine sums and go-ethereum v1.16.5 bn256ScalarMul chfast1."""
import random
import unittest

from g1 import INFINITY, encode_affine, mixed_add_jacobian, normalize
from g1_test import affine_add, affine_multiply
from msm import accumulate_window, msm
from params import GENERATOR, P, SCALAR_ORDER

# EIP-196 ECMUL: https://github.com/ethereum/go-ethereum/blob/v1.16.5/core/vm/testdata/precompiles/bn256ScalarMul.json
ECMUL_POINT = (
    0x2BD3E6D0F3B142924F5CA7B49CE5B9D54C4703D7AE5648E61D02268B1A0A9FB7,
    0x21611CE0A6AF85915E2F1D70300909CE2E49DFAD4A4619C8390CAE66CEFDB204,
)
ECMUL_SCALAR = 0x11138CE750FA15C2
ECMUL_RESULT = (
    0x070A8D6A982153CAE4BE29D434E8FAEF8A47B274A053F5A4EE2A6C9C13C31E5C,
    0x031B8CE914EBA3A9FFB989F9CDD5B0F01943074BF4F0F315690EC3CEC6981AFC,
)


class MsmTest(unittest.TestCase):
    def test_host_rejects_off_curve_points_and_unmatched_inputs(self):
        with self.assertRaises(ValueError):
            msm([(1, 3)], [0])  # Zero scalars still cross the host validation boundary.
        with self.assertRaises(ValueError):
            msm([GENERATOR], [])
        for scalar in (-1, SCALAR_ORDER):
            with self.subTest(scalar=scalar), self.assertRaises(ValueError):
                msm([GENERATOR], [scalar])

    def test_window_input_order_signed_edges_and_cancellation(self):
        g = GENERATOR
        twice_g = affine_add(g, g)
        neg_g = (1, P - 2)
        digits = (2, 0, 2, 2, -512, 511, 3, 3)
        points = tuple(map(encode_affine, (g, twice_g, twice_g, g, g, (0, 0), g, neg_g)))
        buckets, result = accumulate_window(digits, points)
        both = mixed_add_jacobian(INFINITY, points[0])
        both = mixed_add_jacobian(both, points[2])
        both = mixed_add_jacobian(both, points[3])
        self.assertEqual(len(buckets), 512)
        self.assertEqual(buckets[1], both)
        self.assertEqual(buckets[2], INFINITY)
        self.assertEqual(buckets[510], INFINITY)
        self.assertEqual(normalize(buckets[511]), neg_g)
        self.assertEqual(normalize(result), affine_multiply(neg_g, 504))

    def test_empty_and_zero_msm(self):
        self.assertEqual(msm([], []), (0, 0))
        self.assertEqual(msm([GENERATOR, (0, 0)], [0, SCALAR_ORDER - 1]), (0, 0))

    def test_scalar_limits_and_window_carry(self):
        for scalar in (1, 511, 512, 513, 1023, 1024, (1 << 250) - 1, SCALAR_ORDER - 1):
            with self.subTest(scalar=scalar):
                self.assertEqual(msm([GENERATOR], [scalar]), affine_multiply(GENERATOR, scalar))

    def test_published_ecmul_vector(self):
        self.assertEqual(msm([ECMUL_POINT], [ECMUL_SCALAR]), ECMUL_RESULT)

    def test_small_msm_against_independent_affine_sum(self):
        rng = random.Random(197)
        for n in (2, 5, 12):
            points = [affine_multiply(GENERATOR, rng.randrange(1, 1 << 16)) for _ in range(n)]
            scalars = [rng.randrange(SCALAR_ORDER) for _ in points]
            expected = (0, 0)
            for point, scalar in zip(points, scalars, strict=True):
                expected = affine_add(expected, affine_multiply(point, scalar))
            self.assertEqual(msm(points, scalars), expected)
