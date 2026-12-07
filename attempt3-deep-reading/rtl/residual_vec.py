"""Golden vectors for residual from model/precision.py wide_residual, in 64-bit two's complement hex.

residual_head.hex: MULT_FRAC and vector count. residual.hex: a, b, ma, mb, and expected output per vector.
"""
import random

from params import ACC_MAX, MULT_FRAC, MULT_ONE, RESIDUAL_MAX, RESIDUAL_MIN
from precision import wide_residual

SEED = 20261129
HALF = MULT_ONE >> 1
rng = random.Random(SEED)
vals = [RESIDUAL_MIN, RESIDUAL_MIN + 1, -1, 0, 1, 3, RESIDUAL_MAX]
mults = [0, 1, HALF, MULT_ONE, ACC_MAX]
rows = [(a, b, m, n) for a in vals for b in vals for m in mults for n in (0, HALF, ACC_MAX)]
rows += [(rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 15), rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 15),
          rng.randrange(0, 2 * MULT_ONE), rng.randrange(0, 2 * MULT_ONE)) for _ in range(2000)]
words = [w for a, b, m, n in rows for w in (a, b, m, n, wide_residual([[a]], [[b]], [m, n])[0][0])]
for name, ws in (("residual_head.hex", [MULT_FRAC, len(rows)]), ("residual.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
