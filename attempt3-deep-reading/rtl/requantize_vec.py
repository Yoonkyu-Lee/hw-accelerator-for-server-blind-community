"""Golden vectors for requantize from model/precision.py linear16 with zero dot product, so bias is the accumulator. 64-bit two's complement hex.

requantize_head.hex: WIDE_MULT_FRAC and vector count. requantize.hex: acc, mult, y per vector.
"""
import random

from params import WIDE_ACC_BITS, WIDE_MULT_FRAC
from precision import linear16

SEED = 20261129
RANDOM = 3000
HALF = 1 << (WIDE_MULT_FRAC - 1)
ONE = 1 << WIDE_MULT_FRAC
ACC_MAX, ACC_MIN = (1 << (WIDE_ACC_BITS - 1)) - 1, -(1 << (WIDE_ACC_BITS - 1))
MULT_MAX = (1 << 40) - 1


def requantize(acc, mult):
    return linear16([[0]], ([[0]], [acc], [mult]))[0][0]


def edges():
    """Accumulator limits, 0 and 1, scale 0 and 1, Q30 unity, maximum, halfway-rounding boundaries and neighbors, and saturation at 32767.5 and -32768.5."""
    accs = [0, 1, -1, 2, -2, ACC_MAX, ACC_MIN, ACC_MAX - 1, ACC_MIN + 1, 32767, 32768, -32768, -32769]
    mults = [0, 1, HALF, ONE - 1, ONE, ONE + 1, MULT_MAX]
    rows = [(a, m) for a in accs for m in mults]
    for a in (1, -1, 3, -3, 65535, -65535, 65537, -65537):   # a × 2^29 = a/2 × 2^30: exact halfway.
        rows += [(a, HALF), (a, HALF - 1), (a, HALF + 1)]
    return rows


rng = random.Random(SEED)
rows = edges()
rows += [(rng.randrange(ACC_MIN, ACC_MAX + 1), rng.randrange(0, MULT_MAX + 1)) for _ in range(RANDOM // 2)]
rows += [(rng.randrange(-1 << 36, 1 << 36), rng.randrange(0, 1 << 24)) for _ in range(RANDOM // 2)]
words = [w for a, m in rows for w in (a, m, requantize(a, m))]
for name, ws in (("requantize_head.hex", [WIDE_MULT_FRAC, len(rows)]), ("requantize.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & (1 << 64) - 1:x}\n" for w in ws)
