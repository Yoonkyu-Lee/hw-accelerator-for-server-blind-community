"""Check BN254 G1 with independent affine arithmetic and go-ethereum v1.16.5 bn256Add chfast1."""
import random
import unittest

from field import ONE, to_mont
from g1 import (
    AFFINE_INFINITY, INFINITY, add_jacobian, double_jacobian, encode_affine,
    mixed_add_jacobian, normalize,
)
from params import GENERATOR, P

# EIP-196 ECADD: https://github.com/ethereum/go-ethereum/blob/v1.16.5/core/vm/testdata/precompiles/bn256Add.json
ECADD_LEFT = (
    0x18B18ACFB4C2C30276DB5411368E7185B311DD124691610C5D3B74034E093DC9,
    0x063C909C4720840CB5134CB9F59FA749755796819658D32EFC0D288198F37266,
)
ECADD_RIGHT = (
    0x07C2B7F58A84BD6145F00C9C2BC0BB1A187F20FF2C92963A88019E7C6A014EED,
    0x06614E20C147E940F2D70DA3F74C9A17DF361706A4485C742BD6788478FA17D7,
)
ECADD_RESULT = (
    0x2243525C5EFD4B9C3D3C45AC0CA3FE4DD85E830A4CE6B65FA1EEAEE202839703,
    0x301D1D33BE6DA8E509DF21CC35964723180EED7532537DB9AE5E7D48F195C915,
)


def affine_add(left, right):
    if left == (0, 0):
        return right
    if right == (0, 0):
        return left
    x1, y1 = left
    x2, y2 = right
    if x1 == x2:
        if (y1 + y2) % P == 0:
            return (0, 0)
        slope = 3 * x1 * x1 * pow(2 * y1, -1, P) % P
    else:
        slope = (y2 - y1) * pow(x2 - x1, -1, P) % P
    x3 = (slope * slope - x1 - x2) % P
    return x3, (slope * (x1 - x3) - y1) % P


def affine_multiply(point, scalar):
    total = (0, 0)
    while scalar:
        if scalar & 1:
            total = affine_add(total, point)
        point = affine_add(point, point)
        scalar >>= 1
    return total


def scaled_jacobian(point, z):
    x, y = point
    return to_mont(x * z**2 % P), to_mont(y * z**3 % P), to_mont(z)


class G1Test(unittest.TestCase):
    def test_host_encoding_rejects_off_curve_and_noncanonical_points(self):
        for point in ((1, 3), (0, 1), (P + 1, 2), (1, 2 - P)):
            with self.subTest(point=point), self.assertRaises(ValueError):
                encode_affine(point)

    def test_infinity_has_one_emitted_encoding(self):
        generator = encode_affine(GENERATOR)
        bucket = scaled_jacobian(GENERATOR, 7)
        self.assertEqual(mixed_add_jacobian(INFINITY, generator), (*generator, ONE))
        self.assertEqual(mixed_add_jacobian(bucket, AFFINE_INFINITY), bucket)
        self.assertEqual(mixed_add_jacobian(INFINITY, AFFINE_INFINITY), INFINITY)
        self.assertEqual(double_jacobian(INFINITY), INFINITY)
        self.assertEqual(add_jacobian(INFINITY, bucket), bucket)
        self.assertEqual(add_jacobian(bucket, INFINITY), bucket)
        self.assertEqual(normalize(INFINITY), (0, 0))

    def test_equal_and_opposite_points_with_nonunit_z(self):
        bucket = scaled_jacobian(GENERATOR, 7)
        doubled = double_jacobian(bucket)
        self.assertEqual(mixed_add_jacobian(bucket, encode_affine(GENERATOR)), doubled)
        self.assertEqual(normalize(doubled), affine_add(GENERATOR, GENERATOR))
        self.assertEqual(add_jacobian(bucket, scaled_jacobian(GENERATOR, 3)), doubled)
        opposite = (1, P - 2)
        self.assertEqual(mixed_add_jacobian(bucket, encode_affine(opposite)), INFINITY)
        self.assertEqual(add_jacobian(bucket, scaled_jacobian(opposite, 3)), INFINITY)

    def test_exact_projective_coordinates(self):
        doubled = to_mont(P - 23), to_mont(P - 11), to_mont(4)
        self.assertEqual(double_jacobian(scaled_jacobian(GENERATOR, 1)), doubled)
        # madd-2007-bl gives Z3 = 2 * Z1 * (X2 * Z1^2 - X1) = 312.
        expected = scaled_jacobian(affine_multiply(GENERATOR, 3), 312)
        self.assertEqual(mixed_add_jacobian(doubled, encode_affine(GENERATOR)), expected)

    def test_published_ecadd_vector(self):
        bucket = scaled_jacobian(ECADD_LEFT, 1)
        self.assertEqual(normalize(mixed_add_jacobian(bucket, encode_affine(ECADD_RIGHT))), ECADD_RESULT)

    def test_projective_operations_against_affine_oracle(self):
        rng = random.Random(196)
        for _ in range(24):
            left = affine_multiply(GENERATOR, rng.randrange(1, 1 << 32))
            right = affine_multiply(GENERATOR, rng.randrange(1, 1 << 32))
            bucket = scaled_jacobian(left, rng.randrange(1, P))
            projective_right = scaled_jacobian(right, rng.randrange(1, P))
            expected = affine_add(left, right)
            with self.subTest(left=left, right=right):
                self.assertEqual(normalize(mixed_add_jacobian(bucket, encode_affine(right))), expected)
                self.assertEqual(normalize(add_jacobian(bucket, projective_right)), expected)
                self.assertEqual(normalize(double_jacobian(bucket)), affine_add(left, left))
