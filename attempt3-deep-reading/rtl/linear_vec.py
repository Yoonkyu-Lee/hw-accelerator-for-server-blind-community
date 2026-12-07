"""Golden vectors for linear: model/precision.py linear16 (LANES output channels at a time) and attention16 score dot products. All hex.

Test AW 16 (s16 activations, shift 0) and AW 8 (s8 activations, per-channel shift 0–MODERN_DYNAMIC_MAX_SHIFT, golden model input_shift). AW 16 channels come first.
linear_head.hex: CHIP_LANES, WIDE_MULT_FRAC, MODERN_DYNAMIC_MAX_SHIFT, AW 16 channel count, AW 8 channel count, block count.
linear_case.hex: block count, bias, multiplier, expected y, expected accumulator, and shift per channel in 64-bit two's complement.
linear_elem.hex: one 512-bit line per block. High 256 bits: 16 weights. Low 256 bits: 16 activations. Element 0 is lowest. Each slot is 16 bits.
"""
import random

from params import ACT_MAX, ACT_MIN, CHIP_LANES, MODERN_DYNAMIC_MAX_SHIFT, MODERN_NARROW_SHIFT, RESIDUAL_MAX, RESIDUAL_MIN, WIDE_ACC_BITS, WIDE_MULT_FRAC
from precision import linear16

LANES = CHIP_LANES
SEED = 20261129
ONE = 1 << WIDE_MULT_FRAC
HALF = ONE >> 1
MULT_MAX = (1 << 40) - 1
S48_MAX, S48_MIN = (1 << (WIDE_ACC_BITS - 1)) - 1, -(1 << (WIDE_ACC_BITS - 1))
rng = random.Random(SEED)
cases = []   # (x[n], w[LANES][n], bias, mult). Weights outside s8 denote attention scores (zero bias, no scale).
narrow = []  # AW 8: (x[n] s8, w s8, bias, mult, shift).


def same(v):
    return [v] * LANES


def rx(n):
    return [rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 15) for _ in range(n)]


def rw(n, low=ACT_MIN, high=ACT_MAX):
    return [[rng.randint(low, high) for _ in range(n)] for _ in range(LANES)]


# Product boundaries, s48 saturation at both bias extremes, zero and maximal scales, and s16 saturation.
cases.append(([RESIDUAL_MIN], [[ACT_MIN]] * LANES, same(0), same(ONE)))
cases.append(([1], [[1]] * LANES, same(S48_MAX), [0, 1, HALF, ONE, MULT_MAX] + [ONE >> k for k in range(11)]))
cases.append(([RESIDUAL_MIN], [[ACT_MAX]] * LANES, same(S48_MIN), same(1)))
cases.append(([RESIDUAL_MAX], [[ACT_MIN]] * LANES, same(S48_MIN), same(MULT_MAX)))
# Exact halfway rounding cases and neighbors: scaling accumulator a by 2^29 gives a/2.
accs = [1, -1, 3, -3, 5, -5, 65535, -65535, 2, -2, 0, 127, -127, 65537, -65537, 65536]
cases.append(([1], [[0]] * LANES, accs, same(HALF)))
cases.append(([1], [[0]] * LANES, accs, [HALF + (1 if i % 2 else -1) for i in range(LANES)]))
# Longest dot product (4095 blocks): s16 × s16 exceeds the positive s48 limit.
cases.append(([RESIDUAL_MIN] * (4095 * LANES), [[RESIDUAL_MIN] * (4095 * LANES)] * LANES,
              [S48_MAX - k for k in range(LANES)], None))
# Medium-model widths: 768 (QKV, output projection, FFN input), 1152 (FFN output), and 64-wide head scores (s16 keys).
for n in (768, 1152):
    cases.append((rx(n), rw(n), [rng.randrange(S48_MIN, S48_MAX) >> rng.randrange(8, 40) for _ in range(LANES)],
                  [rng.randrange(0, MULT_MAX) >> rng.randrange(10, 30) for _ in range(LANES)]))
cases.append((rx(64), rw(64, RESIDUAL_MIN, RESIDUAL_MAX), same(0), None))
cases.append(([RESIDUAL_MIN] * 64, [[RESIDUAL_MIN] * 64] * LANES, same(0), None))
# Fixed-seed cases: back-to-back widths and short one- and two-block channels where acc_q changes before done.
for n in [16, 17, 40, 64, 16, 1, 5, 15, 33, 2, 384, 16, 3]:
    cases.append((rx(n), rw(n), [rng.randrange(S48_MIN, S48_MAX) >> rng.randrange(0, 40) for _ in range(LANES)],
                  [rng.randrange(0, MULT_MAX) >> rng.randrange(0, 30) for _ in range(LANES)]))
    cases.append((rx(n), rw(n, RESIDUAL_MIN, RESIDUAL_MAX), same(0), None))

# AW 8: product extremes, s48 saturation after shift, rounding, short back-to-back channels, and real widths.
def r8(n):
    return [rng.randint(ACT_MIN, ACT_MAX) for _ in range(n)]


narrow.append(([ACT_MIN], [[ACT_MIN]] * LANES, same(0), same(ONE), MODERN_NARROW_SHIFT))
narrow.append(([ACT_MIN] * 1024, [[ACT_MIN] * 1024] * LANES, [S48_MAX - k for k in range(LANES)], same(1), MODERN_DYNAMIC_MAX_SHIFT))
narrow.append(([1], [[1]] * LANES, [-(1 << 7) - k for k in range(LANES)], same(HALF), MODERN_NARROW_SHIFT))
for n, sh in ((1, 0), (2, 9), (16, 3), (1, 7), (2, 1), (33, 5), (768, 8), (1152, 2), (16, 0), (1, 9)):   # Keep shifts distinct for consecutive short channels.
    narrow.append((r8(n), [r8(n) for _ in range(LANES)],
                   [rng.randrange(S48_MIN, S48_MAX) >> rng.randrange(8, 40) for _ in range(LANES)],
                   [rng.randrange(0, MULT_MAX) >> rng.randrange(10, 30) for _ in range(LANES)], sh))

jobs, elems = [], []
for shift, (x, w, bias, mult) in [(0, c) for c in cases] + [(c[4], c[:4]) for c in narrow]:
    groups = -(-len(x) // LANES)
    xp = x + [0] * (groups * LANES - len(x))
    wide_key = any(not ACT_MIN <= v <= ACT_MAX for row in w for v in row)
    if wide_key:   # attention16 score formula sum(a*b) has no separate function.
        acc = [max(S48_MIN, min(S48_MAX, sum(a * b for a, b in zip(x, col)) + c)) for col, c in zip(w, bias)]
        y = [0] * LANES
    else:
        acc = linear16([x], (w, bias, None), input_shift=shift)[0]
        y = linear16([x], (w, bias, mult), input_shift=shift)[0] if mult is not None else [0] * LANES
    for j in range(LANES):
        wp = w[j] + [0] * (groups * LANES - len(x))
        jobs += [groups, bias[j], 0 if mult is None else mult[j], y[j], acc[j], shift]
        for g in range(groups):
            line = 0
            for i in range(LANES):
                line |= (xp[g * LANES + i] & 0xFFFF) << (16 * i) | (wp[g * LANES + i] & 0xFFFF) << (16 * (LANES + i))
            elems.append(line)
for name, ws, bits in (("linear_head.hex", [LANES, WIDE_MULT_FRAC, MODERN_DYNAMIC_MAX_SHIFT, LANES * len(cases), LANES * len(narrow), len(elems)], 64),
                       ("linear_case.hex", jobs, 64), ("linear_elem.hex", elems, 512)):
    with open(name, "w") as f:
        f.writelines(f"{v & ((1 << bits) - 1):x}\n" for v in ws)
