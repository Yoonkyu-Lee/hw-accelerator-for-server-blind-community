"""isqrt 시험대의 정답 벡터. 정답은 math.isqrt(model/integer.py의 layer_norm이 부른다). 64비트 16진수.

isqrt_head.hex: 경우 수. isqrt.hex: 경우마다 x root.
"""
import random
from math import isqrt

SEED = 20261129
rng = random.Random(SEED)
xs = [0, 1, 2, 3, 4, (1 << 64) - 1, 1 << 63, (1 << 62) - 1, 1 << 14, (1 << 14) + 1]
for r in (1, 2, 127, 128, 65535, 1 << 31, (1 << 32) - 1, 3037000499):   # 완전제곱수와 그 바로 아래
    xs += [r * r, r * r - 1, r * r + 2 * r]
xs = [x for x in xs if 0 <= x < (1 << 64)]
xs += [rng.randrange(1 << 64) for _ in range(300)] + [rng.randrange(1 << 30) << 14 for _ in range(100)]
words = [w for x in xs for w in (x, isqrt(x))]
for name, ws in (("isqrt_head.hex", [len(xs)]), ("isqrt.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w:x}\n" for w in ws)
