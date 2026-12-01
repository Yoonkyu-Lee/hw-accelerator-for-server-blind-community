"""Golden vectors for isqrt from math.isqrt, as used by model/integer.py layer_norm. Use 64-bit hex.

isqrt_head.hex: case count. isqrt.hex: x and root per case.
"""
import random
from math import isqrt

SEED = 20261129
rng = random.Random(SEED)
xs = [0, 1, 2, 3, 4, (1 << 64) - 1, 1 << 63, (1 << 62) - 1, 1 << 14, (1 << 14) + 1]
for r in (1, 2, 127, 128, 65535, 1 << 31, (1 << 32) - 1, 3037000499):   # Perfect squares and the values immediately below them.
    xs += [r * r, r * r - 1, r * r + 2 * r]
xs = [x for x in xs if 0 <= x < (1 << 64)]
xs += [rng.randrange(1 << 64) for _ in range(300)] + [rng.randrange(1 << 30) << 14 for _ in range(100)]
words = [w for x in xs for w in (x, isqrt(x))]
for name, ws in (("isqrt_head.hex", [len(xs)]), ("isqrt.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w:x}\n" for w in ws)
