"""weighted_values 시험대의 정답 벡터. 정답은 model/precision.py의 attention16(헤드 하나, 질의 한 행, 모든 키가 유효). 64비트 2의 보수 16진수.

시험대에는 점수 = 질의 x 키(attention16 안의 같은 식)를 주고, 출력 D개는 attention16의 그 행이다.
weighted_values_head.hex: D WIDE_LOGIT_FRAC WIDE_MIX_RECIP_FRAC WIDE_EXP_STEP 표 수 경우 수 경우 낱말 수 값 줄 수 POSITIONS.
weighted_values_exp.hex: 표마다 4097칸. weighted_values_case.hex: 경우마다 표 번호, 키 수 L, 배율, 점수 L개, 정답 D개.
weighted_values_v.hex: 키마다 한 줄, 1024비트 = s16 값 D개(원소 0이 맨 아래).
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
odd_table = [65535] + sorted((rng.randrange(65536) for _ in range(SIZE - 1)), reverse=True)   # 첫 칸 65535를 지킨 무작위 감소 표
tables = [exp_table, odd_table]
cases = []   # (표 번호, 질의 한 행, 키 L행, 값 L행, 배율)


def rows(L, shift_max=15):
    return [[rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, shift_max) for _ in range(D)] for _ in range(L)]


# 키 하나, 모든 점수가 같은 줄, 값의 양 끝
cases.append((0, [1] * D, [[0] * D], [[RESIDUAL_MIN] * D], 1))
cases.append((0, rows(1)[0], [[7] * D] * 9, [[RESIDUAL_MAX] * D] * 9, GAIN_MAX))
cases.append((0, [RESIDUAL_MIN] * D, [[RESIDUAL_MIN] * D] * 4, [[RESIDUAL_MIN] * D] * 4, GAIN_MAX))
# 점수 거리가 정확히 절반에 걸리는 차(배율 2^24 → 차 / 256)와 65535에서 잘리는 큰 차
q = [1] + [0] * (D - 1)
diffs = [0, 128, 384, 127, 129, 640, 65535, 1 << 15, 255, 256]
cases.append((0, q, [[RESIDUAL_MAX - d if d < 65536 else 0] + [0] * (D - 1) for d in diffs], rows(len(diffs)), 1 << 24))
cases.append((0, [RESIDUAL_MIN] * D, [[RESIDUAL_MIN] * D] + [[RESIDUAL_MAX] * D] * 3, rows(4), GAIN_MAX))
# 중간 모형의 키 수: 국소 창 129, 전역 256과 512(가장 큰 합)
for L, gain in ((2, 1 << 20), (8, 12345), (64, rng.randrange(GAIN_MAX)), (129, 1 << 12), (256, rng.randrange(1 << 18)), (POSITIONS, 1 << 8)):
    cases.append((0, rows(1)[0], rows(L), rows(L), gain))
cases.append((0, [1] * D, [[0] * D] * POSITIONS, [[RESIDUAL_MAX] * D] * POSITIONS, 1))   # 가중치가 모두 65535: 합의 최대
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
