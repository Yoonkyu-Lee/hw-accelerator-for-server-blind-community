"""rotary 시험대의 정답 벡터. 정답은 model/integer.py의 rotary(wide). 행마다 헤드 둘(폭 64)을 돌리고 원소마다 한 벡터로 편다. 64비트 2의 보수 16진수.

rotary_head.hex: ROPE_FRAC 벡터 수. rotary.hex: 벡터마다 v w sin cos neg 정답.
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


# 위치마다 sin/cos 한 줄(폭 HALF). 끝값 ±1, -2(=-32768), 반올림이 절반에 걸리는 값, 실제 각도와 무작위
trig = [([0] * HALF, [ONE] * HALF), ([ONE] * HALF, [0] * HALF), ([-ONE] * HALF, [-ONE] * HALF),
        ([RESIDUAL_MIN] * HALF, [RESIDUAL_MIN] * HALF), ([RESIDUAL_MAX] * HALF, [RESIDUAL_MIN] * HALF),
        ([ONE // 2] * HALF, [ONE // 2 + 1] * HALF), ([ONE] * HALF, [ONE] * HALF)]
for pos in (1, 7, 200):
    freq = [10_000 ** (-2 * i / WIDTH) for i in range(HALF)]
    trig.append(([round(math.sin(pos * f) * ONE) for f in freq], [round(math.cos(pos * f) * ONE) for f in freq]))
trig += [([rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) for _ in range(HALF)], [rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) for _ in range(HALF)])
         for _ in range(4)]
xs = [row((RESIDUAL_MIN, RESIDUAL_MAX)), row((1, -1, 3, -3)), [RESIDUAL_MIN] * (WIDTH * HEADS), [RESIDUAL_MIN] * (WIDTH * HEADS)]   # 넷째: 합이 2^31
xs += [row(), row(), ([RESIDUAL_MIN] * HALF + [1] * HALF) * HEADS]   # 일곱째는 sin = cos = 1: 앞 절반이 -32769로 반올림되어 포화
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
