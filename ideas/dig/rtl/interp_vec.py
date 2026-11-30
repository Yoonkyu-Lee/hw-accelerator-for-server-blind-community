"""interp 시험대의 정답 벡터. 정답은 model/precision.py의 interpolated. 64비트 2의 보수 16진수.

interp_head.hex: WIDE_EXP_STEP WIDE_GELU_STEP 표 수 낱말 수.
interp.hex: 표마다 종류(0 지수, 1 GELU), 찾기 수 k, 칸 값들, 그다음 k쌍의 (주소, 정답).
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
    """칸의 첫 자리와 끝 자리, 정확히 절반, 맨 끝 주소, 그리고 무작위."""
    xs = [0, 1, step // 2, step - 1, step, 65535, 65535 - step // 2, 65536 - step, 32768, 32768 + step // 2]
    xs += [k * step + step // 2 for k in range(0, 65536 // step, 97)]
    return xs + [rng.randrange(65536) for _ in range(600)]


tables = []
# 정답 묶음이 쓰는 지수 표와 같은 식(quantize_wide의 exp_wide)
tables.append((0, [min(65535, math.floor(math.exp(-i * WIDE_EXP_STEP / (1 << WIDE_DELTA_FRAC)) * 65535 + 0.5))
                   for i in range(SIZES[0])]))
tables.append((0, [rng.randrange(65536) for _ in range(SIZES[0])]))          # 이웃 차가 u16 전체에 걸침
tables.append((1, [rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) for _ in range(SIZES[1])]))
tables.append((1, [max(RESIDUAL_MIN, min(RESIDUAL_MAX, round(v * (1 + math.erf(v / math.sqrt(2))) / 2 * 4000)))
                   for v in ((i * WIDE_GELU_STEP + RESIDUAL_MIN) / 4000 for i in range(SIZES[1]))]))
tables.append((1, [RESIDUAL_MIN if i % 2 else RESIDUAL_MAX for i in range(SIZES[1])]))   # 이웃 차가 가장 큼

words = []
for kind, t in tables:
    xs = addresses(STEPS[kind])
    words += [kind, len(xs)] + t + [w for x in xs for w in (x, interpolated(t, x, STEPS[kind]))]
for name, ws in (("interp_head.hex", [*STEPS, len(tables), len(words)]), ("interp.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
