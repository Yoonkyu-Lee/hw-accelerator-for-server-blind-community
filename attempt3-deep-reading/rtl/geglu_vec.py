"""Golden vectors for geglu from model/precision.py geglu16 without narrowing, in 64-bit two's complement hex.

geglu_head.hex: WIDE_GELU_STEP, WIDE_MULT_FRAC, table count, word count.
geglu.hex: scale, element count k, 1025 entries, then k triples (a, b, expected) per table.
"""
import math
import random

from params import RESIDUAL_MAX, RESIDUAL_MIN, WIDE_GELU_STEP, WIDE_MULT_FRAC
from precision import geglu16

SEED = 20261129
SIZE = 65536 // WIDE_GELU_STEP + 1
ONE = 1 << WIDE_MULT_FRAC
rng = random.Random(SEED)


def gelu_table(scale):
    """Like quantize_wide gelu_table: store GELU at each s16-grid x using the scale."""
    xs = ((i * WIDE_GELU_STEP + RESIDUAL_MIN) / scale for i in range(SIZE))
    return [max(RESIDUAL_MIN, min(RESIDUAL_MAX, math.floor(abs(v * (1 + math.erf(v / math.sqrt(2))) / 2 * scale) + 0.5)
                                  * (1 if v >= 0 else -1))) for v in xs]


def pairs():
    edge = [RESIDUAL_MIN, RESIDUAL_MIN + 1, -1, 0, 1, RESIDUAL_MAX, RESIDUAL_MAX - WIDE_GELU_STEP // 2, WIDE_GELU_STEP // 2 - 32768,
            WIDE_GELU_STEP - 32768]   # Last: exact table address. On the alternating table, g = -32768 and g × b = 2^30.
    out = [(a, b) for a in edge for b in (RESIDUAL_MIN, -1, 1, RESIDUAL_MAX, 3)]
    return out + [(rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 15), rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 15))
                  for _ in range(400)]


tables = [(gelu_table(4000.0), ONE), (gelu_table(300.0), (1 << 32) - 1), (gelu_table(9000.0), 1 << (WIDE_MULT_FRAC - 1)),
          ([rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) for _ in range(SIZE)], rng.randrange(1 << 32)),
          ([RESIDUAL_MIN if i % 2 else RESIDUAL_MAX for i in range(SIZE)], 1), (gelu_table(4000.0), 0),
          ([-1] * SIZE, ONE)]   # g = -1, b = -32768: saturate at exactly 32768.
words = []
for t, m in tables:
    ps = pairs()
    words += [m, len(ps)] + t + [w for a, b in ps for w in (a, b, geglu16([[a, b]], t, m)[0][0])]
for name, ws in (("geglu_head.hex", [WIDE_GELU_STEP, WIDE_MULT_FRAC, len(tables), len(words)]), ("geglu.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
