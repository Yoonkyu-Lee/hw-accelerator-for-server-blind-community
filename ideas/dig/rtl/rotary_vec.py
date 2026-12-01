"""Golden vectors for rotary from model/integer.py rotary (wide). Rotate two 64-wide heads per row and flatten to one vector per element. 64-bit two's complement hex.

rotary_head.hex: ROPE_FRAC and vector count. rotary.hex: v, w, sin, cos, neg, expected output per vector.
"""
import math
import random

from integer import rotary
from params import RESIDUAL_MAX, RESIDUAL_MIN, ROPE_FRAC

SEED = 20261129
WIDTH, HEADS = 64, 2
HALF = WIDTH // 2
ONE = 1 << ROPE_FRAC
rng = random.Random(SEED)


def row(choice=None):
    return [rng.choice(choice) if choice else rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 15)
            for _ in range(WIDTH * HEADS)]


# One sin/cos row per position (width HALF). Include ±1 and -2 (=-32768), halfway rounding, real angles, and random values.
trig = [([0] * HALF, [ONE] * HALF), ([ONE] * HALF, [0] * HALF), ([-ONE] * HALF, [-ONE] * HALF),
        ([RESIDUAL_MIN] * HALF, [RESIDUAL_MIN] * HALF), ([RESIDUAL_MAX] * HALF, [RESIDUAL_MIN] * HALF),
        ([ONE // 2] * HALF, [ONE // 2 + 1] * HALF), ([ONE] * HALF, [ONE] * HALF)]
for pos in (1, 7, 200):
    freq = [10_000 ** (-2 * i / WIDTH) for i in range(HALF)]
    trig.append(([round(math.sin(pos * f) * ONE) for f in freq], [round(math.cos(pos * f) * ONE) for f in freq]))
trig += [([rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) for _ in range(HALF)], [rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) for _ in range(HALF)])
         for _ in range(4)]
xs = [row((RESIDUAL_MIN, RESIDUAL_MAX)), row((1, -1, 3, -3)), [RESIDUAL_MIN] * (WIDTH * HEADS), [RESIDUAL_MIN] * (WIDTH * HEADS)]   # Fourth case: sum is 2^31.
xs += [row(), row(), ([RESIDUAL_MIN] * HALF + [1] * HALF) * HEADS]   # Seventh case has sin = cos = 1 and rounds the first half to -32769 before saturation.
xs += [row() for _ in range(len(trig) - len(xs))]
out = rotary(xs, HEADS, [s for s, _ in trig], [c for _, c in trig], wide=True)

words = []
for x, (s, c), y in zip(xs, trig, out):
    for h in range(HEADS):
        for i in range(WIDTH):
            j = h * WIDTH + i
            first = i < HALF
            partner = x[j + HALF] if first else x[j - HALF]
            k = i % HALF
            words += [x[j], partner, s[k], c[k], int(first), y[j]]
for name, ws in (("rotary_head.hex", [ROPE_FRAC, len(words) // 6]), ("rotary.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
