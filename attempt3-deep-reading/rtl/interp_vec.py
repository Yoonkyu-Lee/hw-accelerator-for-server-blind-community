"""Golden vectors for interp from model/precision.py interpolated, in 64-bit two's complement hex.

interp_head.hex: WIDE_EXP_STEP, WIDE_GELU_STEP, table count, word count.
interp.hex: per-table kind (0 exp, 1 GELU), lookup count k, entries, then k (address, expected) pairs.
"""
import math
import random

from params import RESIDUAL_MAX, RESIDUAL_MIN, WIDE_DELTA_FRAC, WIDE_EXP_STEP, WIDE_GELU_STEP
from precision import interpolated

SEED = 20261129
rng = random.Random(SEED)
STEPS = (WIDE_EXP_STEP, WIDE_GELU_STEP)
SIZES = tuple(65536 // s + 1 for s in STEPS)


def addresses(step):
    """First and last offsets in a cell, exact halfway, final address, and random addresses."""
    xs = [0, 1, step // 2, step - 1, step, 65535, 65535 - step // 2, 65536 - step, 32768, 32768 + step // 2]
    xs += [k * step + step // 2 for k in range(0, 65536 // step, 97)]
    return xs + [rng.randrange(65536) for _ in range(600)]


tables = []
# Use the golden bundle's exp table formula (quantize_wide exp_wide).
tables.append((0, [min(65535, math.floor(math.exp(-i * WIDE_EXP_STEP / (1 << WIDE_DELTA_FRAC)) * 65535 + 0.5))
                   for i in range(SIZES[0])]))
tables.append((0, [rng.randrange(65536) for _ in range(SIZES[0])]))          # Adjacent values can differ across the full u16 range.
tables.append((1, [rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) for _ in range(SIZES[1])]))
tables.append((1, [max(RESIDUAL_MIN, min(RESIDUAL_MAX, round(v * (1 + math.erf(v / math.sqrt(2))) / 2 * 4000)))
                   for v in ((i * WIDE_GELU_STEP + RESIDUAL_MIN) / 4000 for i in range(SIZES[1]))]))
tables.append((1, [RESIDUAL_MIN if i % 2 else RESIDUAL_MAX for i in range(SIZES[1])]))   # Largest adjacent difference.

words = []
for kind, t in tables:
    xs = addresses(STEPS[kind])
    words += [kind, len(xs)] + t + [w for x in xs for w in (x, interpolated(t, x, STEPS[kind]))]
for name, ws in (("interp_head.hex", [*STEPS, len(tables), len(words)]), ("interp.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
