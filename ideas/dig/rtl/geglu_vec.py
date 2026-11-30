"""geglu 시험대의 정답 벡터. 정답은 model/precision.py의 geglu16(좁히지 않는 꼴). 64비트 2의 보수 16진수.

geglu_head.hex: WIDE_GELU_STEP WIDE_MULT_FRAC 표 수 낱말 수.
geglu.hex: 표마다 배율, 원소 수 k, 칸 1025개, 그다음 k개의 (a, b, 정답).
"""
import math
import random

from params import RESIDUAL_MAX, RESIDUAL_MIN, WIDE_GELU_STEP, WIDE_MULT_FRAC
from precision import geglu16

SEED = 20261129
SIZE = 65536 // WIDE_GELU_STEP + 1
ONE = 1 << WIDE_MULT_FRAC
rng = random.Random(SEED)


def gelu_table(scale):
    """quantize_wide의 gelu_table과 같은 꼴: s16 격자의 x에서 GELU를 배율로 담는다."""
    xs = ((i * WIDE_GELU_STEP + RESIDUAL_MIN) / scale for i in range(SIZE))
    return [max(RESIDUAL_MIN, min(RESIDUAL_MAX, math.floor(abs(v * (1 + math.erf(v / math.sqrt(2))) / 2 * scale) + 0.5)
                                  * (1 if v >= 0 else -1))) for v in xs]


def pairs():
    edge = [RESIDUAL_MIN, RESIDUAL_MIN + 1, -1, 0, 1, RESIDUAL_MAX, RESIDUAL_MAX - WIDE_GELU_STEP // 2, WIDE_GELU_STEP // 2 - 32768,
            WIDE_GELU_STEP - 32768]   # 마지막: 칸에 꼭 맞는 주소(번갈음 표에서 g = -32768, b와 곱해 2^30)
    out = [(a, b) for a in edge for b in (RESIDUAL_MIN, -1, 1, RESIDUAL_MAX, 3)]
    return out + [(rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 15), rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 15))
                  for _ in range(400)]


tables = [(gelu_table(4000.0), ONE), (gelu_table(300.0), (1 << 32) - 1), (gelu_table(9000.0), 1 << (WIDE_MULT_FRAC - 1)),
          ([rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) for _ in range(SIZE)], rng.randrange(1 << 32)),
          ([RESIDUAL_MIN if i % 2 else RESIDUAL_MAX for i in range(SIZE)], 1), (gelu_table(4000.0), 0),
          ([-1] * SIZE, ONE)]   # g = -1, b = -32768: 정확히 32768에서 포화
words = []
for t, m in tables:
    ps = pairs()
    words += [m, len(ps)] + t + [w for a, b in ps for w in (a, b, geglu16([[a, b]], t, m)[0][0])]
for name, ws in (("geglu_head.hex", [WIDE_GELU_STEP, WIDE_MULT_FRAC, len(tables), len(words)]), ("geglu.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
