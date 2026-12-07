"""Golden vectors for mean_pool from model/integer.py masked_mean (wide, all tokens valid), in 64-bit two's complement hex.

mean_pool_head.hex: MEAN_RECIP_FRAC, MULT_FRAC, case count, word count, POSITIONS, MODERN_HIDDEN.
mean_pool.hex: per case token count n, column count c, scale, n × c values column-major, then c expected outputs.
"""
import random

from integer import masked_mean
from params import ACC_MAX, MEAN_RECIP_FRAC, MODERN_HIDDEN, MULT_FRAC, MULT_ONE, POSITIONS, RESIDUAL_MAX, RESIDUAL_MIN

SEED = 20261129
rng = random.Random(SEED)
cases = []   # (rows, scale).


def rows(n, c):
    return [[rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 15) for _ in range(c)] for _ in range(n)]


cases.append(([[5]], MULT_ONE))                                             # One token and one column.
cases.append(([[RESIDUAL_MIN, RESIDUAL_MAX, 0]], ACC_MAX))                  # Saturation at the scale limit.
cases.append(([[1, -1, 3, 100, -127]], ACC_MAX))                         # Unsaturated values at the scale limit, with reciprocal at least 2^45.
cases.append(([[RESIDUAL_MIN] * 4] * POSITIONS, MULT_ONE))                  # Largest sum.
cases.append(([[RESIDUAL_MAX] * 3] * POSITIONS, ACC_MAX))
cases.append(([[1], [2]], MULT_ONE))                                        # 1.5: tie rounds up.
cases.append(([[-1], [-2]], MULT_ONE))                                      # -1.5
cases.append(([[1], [1], [0]], MULT_ONE))                                   # The reciprocal itself rounds.
cases.append((rows(3, 1), 0))
for n, c, m in ((7, 5, MULT_ONE), (30, MODERN_HIDDEN, MULT_ONE), (1, 9, rng.randrange(ACC_MAX)), (255, 17, rng.randrange(1 << 26)),
                (512, 2, MULT_ONE), (100, 64, rng.randrange(1 << 20))):
    cases.append((rows(n, c), m))

words = []
for x, m in cases:
    out = masked_mean(x, [True] * len(x), m, wide=True)[0]
    words += [len(x), len(x[0]), m] + [x[t][j] for j in range(len(x[0])) for t in range(len(x))] + out
for name, ws in (("mean_pool_head.hex", [MEAN_RECIP_FRAC, MULT_FRAC, len(cases), len(words), POSITIONS, MODERN_HIDDEN]), ("mean_pool.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
