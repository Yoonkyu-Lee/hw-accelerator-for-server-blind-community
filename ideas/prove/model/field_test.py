"""Check canonical Fq words against the CIOS schedule of attempt 1's mont_mul_pipe.sv."""
import itertools
import random
import unittest

from field import ONE, add, from_mont, mont_mul, sub, to_mont
from params import P, R


def cios(a, b):
    word_bits = 64  # W in the attempt 1 synthesis point.
    radix = 1 << word_bits
    mask = radix - 1
    neg_inverse = -pow(P, -1, radix) % radix
    total = 0
    for _ in range((R.bit_length() - 1) // word_bits):
        partial = total + (a & mask) * b
        total = (partial + ((partial * neg_inverse) & mask) * P) >> word_bits
        a >>= word_bits
    return total - P if total >= P else total


class FieldTest(unittest.TestCase):
    def test_canonical_boundaries(self):
        carry_chain = (1 << 192) - 1
        self.assertEqual(add(carry_chain, 1), 1 << 192)
        self.assertEqual(sub(1 << 192, 1), carry_chain)
        self.assertEqual(add(P - 1, 1), 0)
        self.assertEqual(sub(0, 1), P - 1)
        self.assertEqual(mont_mul(P - 1, ONE), P - 1)
        self.assertEqual(mont_mul(0, P - 1), 0)

    def test_raw_words_match_cios(self):
        edges = (0, 1, P - 1, ONE, (1 << 192) - 1)
        rng = random.Random(254)
        pairs = list(itertools.product(edges, repeat=2))
        pairs.extend((rng.randrange(P), rng.randrange(P)) for _ in range(64))
        for a, b in pairs:
            with self.subTest(a=a, b=b):
                self.assertEqual(mont_mul(a, b), cios(a, b))
                self.assertEqual(add(a, b), (a + b) % P)
                self.assertEqual(sub(a, b), (a - b) % P)

    def test_montgomery_conversions_and_products(self):
        self.assertEqual(to_mont(1), R % P)
        self.assertEqual(from_mont(ONE), 1)
        rng = random.Random(256)
        for _ in range(32):
            a, b = rng.randrange(P), rng.randrange(P)
            self.assertEqual(from_mont(to_mont(a)), a)
            self.assertEqual(from_mont(mont_mul(to_mont(a), to_mont(b))), a * b % P)
