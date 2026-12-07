"""Golden vectors for layer_norm from model/integer.py layer_norm (wide: s40 Q18 gamma/beta, s16 output), in 64-bit two's complement hex.

layer_norm_head.hex: NORM_ROOT_FRAC, NORM_VALUE_FRAC, NORM_AFFINE_FRAC, NORM_RECIP_FRAC, case count, word count.
layer_norm.hex: width W, eps, x/gamma/beta per element, then W expected values per case.
"""
import random

from integer import layer_norm
from params import (ACC_MAX, MODERN_HIDDEN, NORM_AFFINE_FRAC, NORM_AFFINE_ONE, NORM_RECIP_FRAC,
                    NORM_ROOT_FRAC, NORM_VALUE_FRAC, RESIDUAL_MAX, RESIDUAL_MIN)

SEED = 20261129
C_MAX, C_MIN = (1 << 39) - 1, -(1 << 39)
rng = random.Random(SEED)
cases = []
one = NORM_AFFINE_ONE
half = MODERN_HIDDEN // 2
cases.append(([5], [one], [0], 1))                                                  # Width 1: zero variance.
cases.append(([0, 0], [4 * one] * 2, [0, one], 1))                                  # Constant row.
cases.append(([RESIDUAL_MIN, RESIDUAL_MAX], [4 * one] * 2, [0, one], 1))            # Both extremes.
cases.append(([12, -12], [C_MAX, C_MIN], [C_MAX, C_MIN], ACC_MAX))                  # Coefficient and eps extremes, saturation.
cases.append(([RESIDUAL_MIN] * half + [RESIDUAL_MAX] * half, [one] * MODERN_HIDDEN, [0] * MODERN_HIDDEN, 1))   # Row with maximum variance.
cases.append(([RESIDUAL_MAX] + [RESIDUAL_MIN] * (MODERN_HIDDEN - 1), [C_MAX] * MODERN_HIDDEN, [C_MIN] * MODERN_HIDDEN, 1))  # A single outlier and extreme coefficients.
for W in (3, 17, 384, 768):
    cases.append(([rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(0, 14) for _ in range(W)],
                  [rng.randint(-8 * one, 8 * one) for _ in range(W)], [rng.randint(-64 * one, 64 * one) for _ in range(W)],
                  rng.randint(1, 1 << 20)))
# Large gamma (2^29–2^39) can amplify one bit of first-shift rounding enough to change output rounding.
for W in (768, 200, 64):
    cases.append(([rng.randint(-3000, 3000) for _ in range(W)],
                  [rng.choice((1, -1)) * rng.randrange(1 << 29, 1 << rng.randrange(30, 40)) for _ in range(W)],
                  [rng.randint(C_MIN, C_MAX) >> rng.randrange(0, 30) for _ in range(W)], rng.randint(1, 1000)))

words = []
for row, gamma, beta, eps in cases:
    out = layer_norm([row], (gamma, beta, eps), wide=True)[0]
    words += [len(row), eps] + [w for t in zip(row, gamma, beta) for w in t] + out
for name, ws in (("layer_norm_head.hex", [NORM_ROOT_FRAC, NORM_VALUE_FRAC, NORM_AFFINE_FRAC, NORM_RECIP_FRAC, len(cases), len(words)]),
                 ("layer_norm.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
