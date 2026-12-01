"""Check multiply-accumulate boundaries, per-addition versus final reduction, and published outputs for both moduli.

Golden outputs are from spiral-rs (github.com/blyssprivacy/sdk, rev fdb7206517c249603b0c91b65f1f29f95272107c)
server::multiply_reg_by_database. An untracked Rust program filled the shelf and query using the SPIRAL value formulas, called the function,
and SHA-256 hashed the output as 8-byte little-endian values in order. Builds with and without AVX2 agreed.
"""
import hashlib
import random
import unittest
from functools import reduce

from params import DIM0, MODULI, N, Q1, Q2
from scan import mul_add

ROWS = 2  # Query ciphertext rows. Each shelf value is multiplied once per row.


def spiral_multiply(db, v, dim0, num_per):
    """Use mul_add in the multiply_reg_by_database layout.

    db[(z * num_per + i) * dim0 + j] and v[(z * dim0 + j) * ROWS + r] are (Q1 value, Q2 value) pairs. The published implementation packs them
    into the low and high 32 bits of one u64. For each i, append outputs in (row r, modulus, coefficient z) order."""
    out = [0] * (num_per * ROWS * len(MODULI) * N)
    for z in range(N):
        for i in range(num_per):
            for r in range(ROWS):
                for n, q in enumerate(MODULI):
                    acc = 0
                    for j in range(dim0):
                        acc = mul_add(acc, v[(z * dim0 + j) * ROWS + r][n], db[(z * num_per + i) * dim0 + j][n], q)
                    out[((i * ROWS + r) * len(MODULI) + n) * N + z] = acc
    return out


def by_index(k, c):
    x = k * 2654435761 + c
    return x % Q1, x % Q2


def top(k, c):
    return Q1 - 1, Q2 - 1


# Case -> (dim0, num_per, value formula, spiral-rs output SHA-256, first 8 entries). The formula accepts index k and c (shelf 1, query 2).
SPIRAL = {
    "value by index": (4, 2, by_index, "87ea0fd8b12cf9a1c4e744047534c61b71c98dd8d03b2aa9d8b7bada62132c54",
                 (31869482, 120004184, 138195430, 86443220, 233117475, 41478353, 48265696, 253479504)),
    "all q-1": (DIM0, 1, top, "214b218e930bd0d8af29ff9532760189537bd0a7fa730199c1aa6f3ad55e0614",
               (512, 512, 512, 512, 512, 512, 512, 512)),
}


class ScanTest(unittest.TestCase):
    def test_edges(self):
        for q in MODULI:
            with self.subTest(q=q):
                self.assertEqual(mul_add(0, 0, 0, q), 0)
                self.assertEqual(mul_add(0, 1, 1, q), 1)
                self.assertEqual(mul_add(1, 0, q - 1, q), 1)
                self.assertEqual(mul_add(0, q - 1, q - 1, q), 1)  # (-1)(-1)
                self.assertEqual(mul_add(q - 1, 1, 1, q), 0)  # The accumulation crosses the modulus.
                self.assertEqual(mul_add(q - 1, q - 1, q - 1, q), 0)

    def test_reducing_each_step_equals_reducing_once(self):
        # The published implementation accumulates DIM0 products without reducing. The largest sum needs 65 bits and overflows 64.
        rnd = random.Random(DIM0)
        for q in MODULI:
            with self.subTest(q=q):
                self.assertEqual((DIM0 * (q - 1) ** 2).bit_length(), 65)
                for pairs in ([(q - 1, q - 1)] * DIM0, [(rnd.randrange(q), rnd.randrange(q)) for _ in range(DIM0)]):
                    once = sum(a * b for a, b in pairs) % q
                    self.assertEqual(reduce(lambda acc, ab: mul_add(acc, *ab, q), pairs, 0), once)

    def test_matches_spiral_rs(self):
        for name, (dim0, num_per, value, sha, head) in SPIRAL.items():
            with self.subTest(case=name):
                db = [value(k, 1) for k in range(N * num_per * dim0)]
                v = [value(k, 2) for k in range(N * dim0 * ROWS)]
                out = spiral_multiply(db, v, dim0, num_per)
                self.assertEqual(tuple(out[:8]), head)
                self.assertEqual(hashlib.sha256(b"".join(x.to_bytes(8, "little") for x in out)).hexdigest(), sha)


if __name__ == "__main__":
    unittest.main()
