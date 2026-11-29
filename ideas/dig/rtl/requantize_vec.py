"""requantize 시험대의 정답 벡터. 정답은 model/integer.py의 requantize. 모두 64비트 2의 보수 16진수.

requantize_head.hex: MULT_FRAC 벡터 수. requantize.hex: 벡터마다 acc mult y.
"""
import random

from integer import requantize
from params import ACC_MAX, ACC_MIN, MULT_FRAC, MULT_ONE

SEED = 20261129
RANDOM = 3000
HALF = 1 << (MULT_FRAC - 1)


def edges():
    """누산의 양 끝, 0과 1, 배율의 0, 1, Q23의 1, 최대, 그리고 반올림이 정확히 절반에 걸리는 값과 그 이웃, 포화가 갈리는 127.5와 -128.5."""
    accs = [0, 1, -1, 2, -2, ACC_MAX, ACC_MIN, ACC_MAX - 1, ACC_MIN + 1, 127, 128, -128, -129]
    mults = [0, 1, HALF, MULT_ONE - 1, MULT_ONE, MULT_ONE + 1, ACC_MAX]
    rows = [(a, m) for a in accs for m in mults]
    for a in (1, -1, 3, -3, 255, -255, 257, -257):   # a x 2^22 = a/2 x 2^23: 정확히 절반
        rows += [(a, HALF), (a, HALF - 1), (a, HALF + 1)]
    rows += [(255, MULT_ONE // 2), (-257, MULT_ONE // 2), (-255, MULT_ONE // 2), (257, MULT_ONE // 2)]
    return rows


rng = random.Random(SEED)
rows = edges()
rows += [(rng.randrange(ACC_MIN, ACC_MAX + 1), rng.randrange(0, ACC_MAX + 1)) for _ in range(RANDOM // 2)]
rows += [(rng.randrange(-1 << 20, 1 << 20), rng.randrange(0, 4 * MULT_ONE)) for _ in range(RANDOM // 2)]
words = [w for a, m in rows for w in (a, m, requantize(a, m))]
for name, ws in (("requantize_head.hex", [MULT_FRAC, len(rows)]), ("requantize.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & (1 << 64) - 1:x}\n" for w in ws)
