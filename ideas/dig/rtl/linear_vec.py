"""linear 시험대의 정답 벡터. 정답은 model/precision.py의 linear16(출력 채널 LANES개씩)과 attention16의 점수 내적. 모두 16진수.

두 실체를 본다: AW 16(s16 활성값, 밀기 0)과 AW 8(s8 활성값, 내적을 채널마다 0~MODERN_DYNAMIC_MAX_SHIFT자리 민다, 정답 input_shift). AW 16의 채널이 먼저다.
linear_head.hex: CHIP_LANES WIDE_MULT_FRAC MODERN_DYNAMIC_MAX_SHIFT AW 16의 채널 수 AW 8의 채널 수 묶음 줄 수.
linear_case.hex: 출력 채널마다 64비트 2의 보수로 묶음 수, 편향, 배율, y 정답, 누산 정답, 밀기.
linear_elem.hex: 묶음마다 한 줄, 512비트 = 위 256비트는 가중치 16개, 아래 256비트는 활성값 16개(원소 0이 맨 아래, 원소마다 16비트 칸).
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
cases = []   # (x[n], w[LANES][n], bias, mult); 가중치가 s8 밖이면 주의 점수(편향 0, 배율 없음)
narrow = []  # AW 8: (x[n] s8, w s8, bias, mult, 밀기)


def same(v):
    return [v] * LANES


def rx(n):
    return [rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 15) for _ in range(n)]


def rw(n, low=ACT_MIN, high=ACT_MAX):
    return [[rng.randint(low, high) for _ in range(n)] for _ in range(LANES)]


# 곱의 끝, 편향의 양 끝에서의 s48 포화, 배율 0과 최대, s16 포화
cases.append(([RESIDUAL_MIN], [[ACT_MIN]] * LANES, same(0), same(ONE)))
cases.append(([1], [[1]] * LANES, same(S48_MAX), [0, 1, HALF, ONE, MULT_MAX] + [ONE >> k for k in range(11)]))
cases.append(([RESIDUAL_MIN], [[ACT_MAX]] * LANES, same(S48_MIN), same(1)))
cases.append(([RESIDUAL_MAX], [[ACT_MIN]] * LANES, same(S48_MIN), same(MULT_MAX)))
# 반올림이 정확히 절반에 걸리는 누산과 그 이웃: 누산 a에 배율 2^29 → a/2
accs = [1, -1, 3, -3, 5, -5, 65535, -65535, 2, -2, 0, 127, -127, 65537, -65537, 65536]
cases.append(([1], [[0]] * LANES, accs, same(HALF)))
cases.append(([1], [[0]] * LANES, accs, [HALF + (1 if i % 2 else -1) for i in range(LANES)]))
# 가장 긴 내적(4095 묶음): s16 x s16이 s48의 위쪽 끝을 넘긴다
cases.append(([RESIDUAL_MIN] * (4095 * LANES), [[RESIDUAL_MIN] * (4095 * LANES)] * LANES,
              [S48_MAX - k for k in range(LANES)], None))
# 중간 모형의 폭: 768(질의/키/값, 출력 사상, 앞먹임 앞), 1152(앞먹임 뒤), 머리 64의 점수(s16 키)
for n in (768, 1152):
    cases.append((rx(n), rw(n), [rng.randrange(S48_MIN, S48_MAX) >> rng.randrange(8, 40) for _ in range(LANES)],
                  [rng.randrange(0, MULT_MAX) >> rng.randrange(10, 30) for _ in range(LANES)]))
cases.append((rx(64), rw(64, RESIDUAL_MIN, RESIDUAL_MAX), same(0), None))
cases.append(([RESIDUAL_MIN] * 64, [[RESIDUAL_MIN] * 64] * LANES, same(0), None))
# 고정 시드의 무작위: 연이어 줄 수 있는 폭과 묶음 하나, 둘의 짧은 폭(acc_q가 done 전에 바뀌는 경우)
for n in [16, 17, 40, 64, 16, 1, 5, 15, 33, 2, 384, 16, 3]:
    cases.append((rx(n), rw(n), [rng.randrange(S48_MIN, S48_MAX) >> rng.randrange(0, 40) for _ in range(LANES)],
                  [rng.randrange(0, MULT_MAX) >> rng.randrange(0, 30) for _ in range(LANES)]))
    cases.append((rx(n), rw(n, RESIDUAL_MIN, RESIDUAL_MAX), same(0), None))

# AW 8: 곱의 끝, 밀기 뒤의 s48 포화, 반올림, 연이은 짧은 채널, 실제 폭
def r8(n):
    return [rng.randint(ACT_MIN, ACT_MAX) for _ in range(n)]


narrow.append(([ACT_MIN], [[ACT_MIN]] * LANES, same(0), same(ONE), MODERN_NARROW_SHIFT))
narrow.append(([ACT_MIN] * 1024, [[ACT_MIN] * 1024] * LANES, [S48_MAX - k for k in range(LANES)], same(1), MODERN_DYNAMIC_MAX_SHIFT))
narrow.append(([1], [[1]] * LANES, [-(1 << 7) - k for k in range(LANES)], same(HALF), MODERN_NARROW_SHIFT))
for n, sh in ((1, 0), (2, 9), (16, 3), (1, 7), (2, 1), (33, 5), (768, 8), (1152, 2), (16, 0), (1, 9)):   # 짧은 채널이 이어 와도 채널마다 밀기가 따로 간다
    narrow.append((r8(n), [r8(n) for _ in range(LANES)],
                   [rng.randrange(S48_MIN, S48_MAX) >> rng.randrange(8, 40) for _ in range(LANES)],
                   [rng.randrange(0, MULT_MAX) >> rng.randrange(10, 30) for _ in range(LANES)], sh))

jobs, elems = [], []
for shift, (x, w, bias, mult) in [(0, c) for c in cases] + [(c[4], c[:4]) for c in narrow]:
    groups = -(-len(x) // LANES)
    xp = x + [0] * (groups * LANES - len(x))
    wide_key = any(not ACT_MIN <= v <= ACT_MAX for row in w for v in row)
    if wide_key:   # attention16의 점수: 같은 식 sum(a*b)이 함수로 나뉘어 있지 않다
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
