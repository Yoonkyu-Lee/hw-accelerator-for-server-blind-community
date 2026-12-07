"""Check mont_mul against public properties of Montgomery multiplication over the BN254 base field.

Sources: P is EIP-196 field_modulus. INV_WORD (-P^-1 mod 2^64) is gnark-crypto ecc/bn254/fp qInvNeg = 9786893198990664585.
R mod P and R^2 mod P are the BN254 Fq Montgomery constants R and R2 published in arkworks ark-bn254 and gnark-crypto.
"""
import random
import unittest

from montgomery import mont_mul
from params import NP, P, R

INV_WORD = 9786893198990664585
R_MOD_P = 0x0e0a77c19a07df2f666ea36f7879462c0a78eb28f5c70b3dd35d438dc58f0d9d
R2_MOD_P = 0x06d89f71cab8351f47ab1eff0a417ff6b5e71911d44501fbf32cfc5b538afa89


def to_mont(x):
    return x * R % P


def is_product(a, b, y):
    """Independent check of a claimed result: fully reduced and y * R == a * b (mod P)."""
    return 0 <= y < P and (y * R - a * b) % P == 0


class Constants(unittest.TestCase):
    def test_published_constants(self):
        self.assertEqual(NP % (1 << 64), INV_WORD)
        self.assertEqual(R % P, R_MOD_P)
        self.assertEqual(R * R % P, R2_MOD_P)

    def test_np_is_negative_inverse(self):
        self.assertEqual(NP * P % R, R - 1)

    def test_one_final_subtraction_suffices(self):
        # CIOS keeps T < 2P when 4P < R, so the RTL ends with a single conditional subtraction.
        self.assertLess(4 * P, R)


class MontMul(unittest.TestCase):
    def test_published_montgomery_conversion(self):
        # mont_mul(x, R^2 mod P) converts x into Montgomery form; mont_mul(xR, 1) converts back.
        for x in (0, 1, 2, P - 1):
            self.assertEqual(mont_mul(x, R2_MOD_P), to_mont(x))
            self.assertEqual(mont_mul(to_mont(x), 1), x)

    def test_edges(self):
        r_inv = pow(R, -1, P)
        self.assertEqual(mont_mul(0, P - 1), 0)
        self.assertEqual(mont_mul(1, 1), r_inv)
        self.assertEqual(mont_mul(P - 1, P - 1), r_inv)
        for x in (0, 1, P - 1):
            self.assertEqual(mont_mul(R_MOD_P, x), x)  # R mod P is one in Montgomery form.

    def test_montgomery_form_multiplies(self):
        rng = random.Random(1)
        for _ in range(200):
            a, b = rng.randrange(P), rng.randrange(P)
            y = mont_mul(to_mont(a), to_mont(b))
            self.assertEqual(y, to_mont(a * b % P))
            self.assertTrue(is_product(to_mont(a), to_mont(b), y))

    def test_rejects_wrong_results(self):
        rng = random.Random(2)
        for _ in range(50):
            a, b = rng.randrange(1, P), rng.randrange(1, P)
            y = mont_mul(a, b)
            self.assertFalse(is_product(a, b, (y + 1) % P))
            self.assertFalse(is_product(a, b, y + P))       # Unreduced: what the RTL's final subtraction removes.
            self.assertFalse(is_product(a, b, a * b % P))   # Plain product without R^-1.


if __name__ == "__main__":
    unittest.main()
