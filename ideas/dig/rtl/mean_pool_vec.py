"""mean_pool 시험대의 정답 벡터. 정답은 model/integer.py의 masked_mean(wide, 모든 토큰이 유효). 64비트 2의 보수 16진수.

mean_pool_head.hex: MEAN_RECIP_FRAC MULT_FRAC 경우 수 낱말 수 POSITIONS MODERN_HIDDEN.
mean_pool.hex: 경우마다 토큰 수 n, 열 수 c, 배율, 값 n x c(열 우선), 정답 c개.
"""
import random

from integer import masked_mean
from params import ACC_MAX, MEAN_RECIP_FRAC, MODERN_HIDDEN, MULT_FRAC, MULT_ONE, POSITIONS, RESIDUAL_MAX, RESIDUAL_MIN

SEED = 20261129
rng = random.Random(SEED)
cases = []   # (행들, 배율)


def rows(n, c):
    return [[rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 15) for _ in range(c)] for _ in range(n)]


cases.append(([[5]], MULT_ONE))                                             # 토큰 하나, 열 하나
cases.append(([[RESIDUAL_MIN, RESIDUAL_MAX, 0]], ACC_MAX))                  # 배율 끝의 포화
cases.append(([[1, -1, 3, 100, -127]], ACC_MAX))                         # 배율 끝에서 포화하지 않는 값(역수가 2^45 이상)
cases.append(([[RESIDUAL_MIN] * 4] * POSITIONS, MULT_ONE))                  # 가장 큰 합
cases.append(([[RESIDUAL_MAX] * 3] * POSITIONS, ACC_MAX))
cases.append(([[1], [2]], MULT_ONE))                                        # 1.5: 절반 올림
cases.append(([[-1], [-2]], MULT_ONE))                                      # -1.5
cases.append(([[1], [1], [0]], MULT_ONE))                                   # 역수 자체가 반올림
cases.append((rows(3, 1), 0))
for n, c, m in ((7, 5, MULT_ONE), (30, MODERN_HIDDEN, MULT_ONE), (1, 9, rng.randrange(ACC_MAX)), (255, 17, rng.randrange(1 << 26)),
                (512, 2, MULT_ONE), (100, 64, rng.randrange(1 << 20))):
    cases.append((rows(n, c), m))

words = []
for x, m in cases:
    out = masked_mean(x, [True] * len(x), m, wide=True)[0]
    words += [len(x), len(x[0]), m] + [x[t][j] for j in range(len(x[0])) for t in range(len(x))] + out
for name, ws in (("mean_pool_head.hex", [MEAN_RECIP_FRAC, MULT_FRAC, len(cases), len(words), POSITIONS, MODERN_HIDDEN]), ("mean_pool.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
