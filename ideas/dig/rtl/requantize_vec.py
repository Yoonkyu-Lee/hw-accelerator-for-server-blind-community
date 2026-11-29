"""requantize 시험대의 정답 벡터. 정답은 model/precision.py의 linear16에서 내적이 0인 경우(편향이 곧 누산). 64비트 2의 보수 16진수.

requantize_head.hex: WIDE_MULT_FRAC 벡터 수. requantize.hex: 벡터마다 acc mult y.
"""
import random

from params import WIDE_ACC_BITS, WIDE_MULT_FRAC
from precision import linear16

SEED = 20261129
RANDOM = 3000
HALF = 1 << (WIDE_MULT_FRAC - 1)
ONE = 1 << WIDE_MULT_FRAC
ACC_MAX, ACC_MIN = (1 << (WIDE_ACC_BITS - 1)) - 1, -(1 << (WIDE_ACC_BITS - 1))
MULT_MAX = (1 << 40) - 1


def requantize(acc, mult):
    return linear16([[0]], ([[0]], [acc], [mult]))[0][0]


def edges():
    """누산의 양 끝, 0과 1, 배율의 0, 1, Q30의 1, 최대, 반올림이 정확히 절반에 걸리는 값과 그 이웃, 포화가 갈리는 32767.5와 -32768.5."""
    accs = [0, 1, -1, 2, -2, ACC_MAX, ACC_MIN, ACC_MAX - 1, ACC_MIN + 1, 32767, 32768, -32768, -32769]
    mults = [0, 1, HALF, ONE - 1, ONE, ONE + 1, MULT_MAX]
    rows = [(a, m) for a in accs for m in mults]
    for a in (1, -1, 3, -3, 65535, -65535, 65537, -65537):   # a x 2^29 = a/2 x 2^30: 정확히 절반
        rows += [(a, HALF), (a, HALF - 1), (a, HALF + 1)]
    return rows


rng = random.Random(SEED)
rows = edges()
rows += [(rng.randrange(ACC_MIN, ACC_MAX + 1), rng.randrange(0, MULT_MAX + 1)) for _ in range(RANDOM // 2)]
rows += [(rng.randrange(-1 << 36, 1 << 36), rng.randrange(0, 1 << 24)) for _ in range(RANDOM // 2)]
words = [w for a, m in rows for w in (a, m, requantize(a, m))]
for name, ws in (("requantize_head.hex", [WIDE_MULT_FRAC, len(rows)]), ("requantize.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & (1 << 64) - 1:x}\n" for w in ws)
