"""Golden vectors for dyn_shift from model/precision.py dynamic_activation, in 64-bit two's complement hex.

dyn_shift_head.hex: MODERN_DYNAMIC_MAX_SHIFT, row count, word count, MODERN_INTERMEDIATE (widest row). dyn_shift.hex: width n, n inputs, expected shift, n expected s8 values per row.
"""
import random

from params import MODERN_DYNAMIC_MAX_SHIFT, MODERN_HIDDEN, MODERN_INTERMEDIATE, RESIDUAL_MAX, RESIDUAL_MIN
from precision import dynamic_activation

SEED = 20261129
rng = random.Random(SEED)
rows = [[0], [127], [-127], [128], [-128], [254], [255], [-255], [256], [RESIDUAL_MIN], [RESIDUAL_MAX], [RESIDUAL_MIN, 1, -1],
        [127 << 8], [(127 << 8) + 1], [-(127 << 8) - 1], [32511, -3], [3, -3, 5, 0], [1, 2, 3, -4] * 5, [255, -1, 1, 128]]   # Edges around 127·2^s shift thresholds and halfway rounding.
for s in range(MODERN_DYNAMIC_MAX_SHIFT):   # 127·2^s within s16. -32768 and values at or above 32513 select the last shift, 9.
    rows.append([127 << s, -(127 << s) - 1, (1 << s) // 2 if s else 1, -((3 << s) // 2)])
for n in (1, 7, 64, MODERN_HIDDEN, MODERN_INTERMEDIATE, 300):
    k = rng.randrange(0, 15)
    rows.append([rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> k for _ in range(n)])
rows.append([0] * (MODERN_INTERMEDIATE - 1) + [RESIDUAL_MAX])   # Only the last element of the widest row is extreme. Truncating the width gives a wrong shift.
rows.append([RESIDUAL_MIN] + [1] * (MODERN_INTERMEDIATE - 1))
data, shifts = dynamic_activation(rows)
words = []
for r, d, s in zip(rows, data, shifts):
    words += [len(r)] + r + [s] + d
for name, ws in (("dyn_shift_head.hex", [MODERN_DYNAMIC_MAX_SHIFT, len(rows), len(words), MODERN_INTERMEDIATE]), ("dyn_shift.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
