"""Golden vectors for weighted_values from model/precision.py attention16 (one head, one query, all keys valid), in 64-bit two's complement hex.

Drive query × key scores using the attention16 formula. Expected D outputs are the corresponding attention16 row.
weighted_values_head.hex: D, WIDE_LOGIT_FRAC, WIDE_MIX_RECIP_FRAC, WIDE_EXP_STEP, table count, case count, case word count, value row count, POSITIONS.
weighted_values_exp.hex: 4097 entries per table. weighted_values_case.hex: table index, key count L, scale, L scores, and D expected outputs per case.
weighted_values_v.hex: one 1024-bit line per key with D s16 values, element 0 at the bottom.
"""
import math
import random

from params import MODERN_HEADS, MODERN_HIDDEN, POSITIONS, RESIDUAL_MAX, RESIDUAL_MIN, WIDE_DELTA_FRAC, WIDE_EXP_STEP, WIDE_LOGIT_FRAC, WIDE_MIX_RECIP_FRAC
from precision import attention16

D = MODERN_HIDDEN // MODERN_HEADS
SEED = 20261129
GAIN_MAX = (1 << 25) - 1
rng = random.Random(SEED)
SIZE = 65536 // WIDE_EXP_STEP + 1
exp_table = [min(65535, math.floor(math.exp(-i * WIDE_EXP_STEP / (1 << WIDE_DELTA_FRAC)) * 65535 + 0.5)) for i in range(SIZE)]
odd_table = [65535] + sorted((rng.randrange(65536) for _ in range(SIZE - 1)), reverse=True)   # Random decreasing table with first entry fixed to 65535.
tables = [exp_table, odd_table]
cases = []   # (table index, one query row, L key rows, L value rows, scale).


def rows(L, shift_max=15):
    return [[rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, shift_max) for _ in range(D)] for _ in range(L)]


# One key, equal scores, and both value extremes.
cases.append((0, [1] * D, [[0] * D], [[RESIDUAL_MIN] * D], 1))
cases.append((0, rows(1)[0], [[7] * D] * 9, [[RESIDUAL_MAX] * D] * 9, GAIN_MAX))
cases.append((0, [RESIDUAL_MIN] * D, [[RESIDUAL_MIN] * D] * 4, [[RESIDUAL_MIN] * D] * 4, GAIN_MAX))
# Distances exactly halfway after scaling (2^24 gives distance / 256), and a large distance clamped to 65535.
q = [1] + [0] * (D - 1)
diffs = [0, 128, 384, 127, 129, 640, 65535, 1 << 15, 255, 256]
cases.append((0, q, [[RESIDUAL_MAX - d if d < 65536 else 0] + [0] * (D - 1) for d in diffs], rows(len(diffs)), 1 << 24))
cases.append((0, [RESIDUAL_MIN] * D, [[RESIDUAL_MIN] * D] + [[RESIDUAL_MAX] * D] * 3, rows(4), GAIN_MAX))
# Medium-model key counts: local window 129 and global windows 256 and 512 (largest sum).
for L, gain in ((2, 1 << 20), (8, 12345), (64, rng.randrange(GAIN_MAX)), (129, 1 << 12), (256, rng.randrange(1 << 18)), (POSITIONS, 1 << 8)):
    cases.append((0, rows(1)[0], rows(L), rows(L), gain))
cases.append((0, [1] * D, [[0] * D] * POSITIONS, [[RESIDUAL_MAX] * D] * POSITIONS, 1))   # All weights are 65535: maximum sum.
cases.append((1, rows(1)[0], rows(100), rows(100), 1 << 16))

case_words, vlines = [], []
for t, qrow, keys, vals, gain in cases:
    L = len(keys)
    out = attention16([qrow], keys, vals, 1, [gain], [True] * L, tables[t], None)[0]
    scores = [sum(a * b for a, b in zip(qrow, k)) for k in keys]
    case_words += [t, L, gain] + scores + out
    for row in vals:
        line = 0
        for i, x in enumerate(row):
            line |= (x & 0xFFFF) << (16 * i)
        vlines.append(line)
head = [D, WIDE_LOGIT_FRAC, WIDE_MIX_RECIP_FRAC, WIDE_EXP_STEP, len(tables), len(cases), len(case_words), len(vlines), POSITIONS]
for name, ws, bits in (("weighted_values_head.hex", head, 64), ("weighted_values_exp.hex", [w for t in tables for w in t], 64),
                       ("weighted_values_case.hex", case_words, 64), ("weighted_values_v.hex", vlines, 1024)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << bits) - 1):x}\n" for w in ws)
