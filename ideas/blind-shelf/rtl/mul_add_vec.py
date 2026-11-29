"""mul_add 시험대의 정답 벡터를 쓴다. 정답은 scan.mul_add를 DIM0번 접은 값이다. 모두 16진수.

mul_add_head.hex: Q1 Q2 DIM0 묶음 수. 시험대가 개수를 먼저 알아야 $readmemh의 범위를 맞춰 경고 없이 읽는다.
mul_add.hex: 한 줄에 쌍 하나. 법 고르기(MODULI의 차례) a b. 묶음마다 DIM0줄.
mul_add_want.hex: 한 줄에 묶음 하나의 정답.
"""
import random
from functools import reduce

from params import DIM0, MODULI
from scan import mul_add

RANDOM_PER_MODULUS = 4  # 법마다 넣는 무작위 묶음 수
SEED = 20261128  # 고정 시드: 돌릴 때마다 같은 벡터


def groups(q, rng):
    """경계 묶음(0, 1, q-1의 조합, 전부 q-1은 누산기가 가장 커지는 경우)과 무작위 묶음."""
    top = q - 1
    edge = [[(0, 0)] * DIM0, [(1, 1)] * DIM0, [(1, top)] * DIM0, [(top, top)] * DIM0,
            [(rng.choice((0, 1, top)), rng.choice((0, 1, top))) for _ in range(DIM0)]]
    rand = [[(rng.randrange(q), rng.randrange(q)) for _ in range(DIM0)] for _ in range(RANDOM_PER_MODULUS)]
    return edge + rand


rng = random.Random(SEED)
per_q = [groups(q, rng) for q in MODULI]
# 두 법의 묶음을 번갈아 둔다: 이어 붙여 흘릴 때 묶음마다 법이 바뀐다.
order = [(sel, g) for pair in zip(*per_q) for sel, g in enumerate(pair)]
pairs = [(sel, a, b) for sel, g in order for a, b in g]
want = [(reduce(lambda acc, ab: mul_add(acc, *ab, MODULI[sel]), g, 0),) for sel, g in order]

for name, lines in (("mul_add_head.hex", [(*MODULI, DIM0, len(order))]), ("mul_add.hex", pairs),
                    ("mul_add_want.hex", want)):
    with open(name, "w") as f:
        f.writelines(" ".join(f"{x:x}" for x in line) + "\n" for line in lines)
