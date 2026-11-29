"""layer_norm 시험대의 정답 벡터. 정답은 model/integer.py의 layer_norm(줄마다 역수 한 번). 64비트 2의 보수 16진수.

layer_norm_head.hex: NORM_ROOT_FRAC NORM_VALUE_FRAC NORM_AFFINE_FRAC NORM_RECIP_FRAC 경우 수 낱말 수.
layer_norm.hex: 경우마다 폭 W, eps, wide, 원소마다 x 감마 베타, 그다음 정답 W개.
실제 행: DIG_MINILM_BUNDLE이 있으면 실제 문장의 임베딩 행과 MiniLM의 임베딩 정규화 계수를 넣는다.
"""
import os
import random

from integer import layer_norm
from params import (ACC_MAX, ACC_MIN, MODERN_HIDDEN, NORM_AFFINE_FRAC, NORM_AFFINE_ONE, NORM_RECIP_FRAC,
                    NORM_ROOT_FRAC, NORM_VALUE_FRAC, RESIDUAL_MAX, RESIDUAL_MIN)

SEED = 20261129
rng = random.Random(SEED)
cases = []


def add(row, gamma, beta, eps, wide):
    cases.append((row, gamma, beta, eps, wide))


one = NORM_AFFINE_ONE
for wide in (False, True):
    add([5], [one], [0], 1, wide)                                                  # 폭 1: 분산 0
    add([0, 0], [4 * one] * 2, [0, one], 1, wide)                                  # 상수 행
    add([RESIDUAL_MIN, RESIDUAL_MAX], [4 * one] * 2, [0, one], 1, wide)            # 양 끝
    add([12, -12], [ACC_MAX, ACC_MIN], [ACC_MAX, ACC_MIN], ACC_MAX, wide)          # 계수와 eps의 끝, 포화
    half = MODERN_HIDDEN // 2
    add([RESIDUAL_MIN] * half + [RESIDUAL_MAX] * half, [one] * MODERN_HIDDEN, [0] * MODERN_HIDDEN, 1, wide)   # 분산이 가장 큰 행
    add([RESIDUAL_MAX] + [RESIDUAL_MIN] * (MODERN_HIDDEN - 1), [37 * one] * MODERN_HIDDEN, [0] * MODERN_HIDDEN, 1, wide)  # 한 원소만 튐
    for W in (3, 17, 384, 768):
        add([rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 14) for _ in range(W)],
            [rng.randint(-8 * one, 8 * one) for _ in range(W)], [rng.randint(-64 * one, 64 * one) for _ in range(W)],
            rng.randint(1, 1 << 20), wide)
# 감마가 클 때(2^29~2^31): 첫 밀기의 반올림 한 자리가 출력의 반올림을 가를 만큼 커진다(wide라 포화하지 않는다)
for W in (768, 200):
    add([rng.randint(-3000, 3000) for _ in range(W)], [rng.choice((1, -1)) * rng.randrange(1 << 29, 1 << 31) for _ in range(W)],
        [rng.randint(-one, one) for _ in range(W)], rng.randint(1, 1000), True)
bundle = os.environ.get("DIG_MINILM_BUNDLE", "")
if bundle and os.path.exists(bundle):
    from integer import embedding
    from weights import load
    net = load(bundle)
    ids = [101, 2054, 2003, 6891, 102, 4300, 4086, 102]
    rows = embedding(ids, [0] * 5 + [1] * 3, net["embedding"])
    gamma, beta, eps = net["embedding_norm"]
    for r in rows[:3]:
        add(r, gamma, beta, eps, False)
    print("real rows included")

words = []
for row, gamma, beta, eps, wide in cases:
    out = layer_norm([row], (gamma, beta, eps), wide=wide)[0]
    words += [len(row), eps, int(wide)] + [w for t in zip(row, gamma, beta) for w in t] + out
for name, ws in (("layer_norm_head.hex", [NORM_ROOT_FRAC, NORM_VALUE_FRAC, NORM_AFFINE_FRAC, NORM_RECIP_FRAC, len(cases), len(words)]),
                 ("layer_norm.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
