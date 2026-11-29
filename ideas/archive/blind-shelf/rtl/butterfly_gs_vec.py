"""butterfly_gs 시험대의 정답 벡터를 쓴다. 정답은 ntt.butterfly_gs다. 모두 16진수.

butterfly_gs_head.hex: Q1 Q2 벡터 개수. 시험대가 개수를 먼저 알아야 $readmemh의 범위를 맞춰 경고 없이 읽는다.
butterfly_gs.hex: 한 줄에 벡터 하나. 법 고르기(MODULI의 차례) u v w 합 차.
"""
import random

import ntt
from params import MODULI

RANDOM_PER_MODULUS = 1000  # 법마다 넣는 무작위 벡터 수
SEED = 20261128  # 고정 시드: 돌릴 때마다 같은 벡터


def edges(q):
    """경계값. 0, 1, q-1의 모든 조합에 뺄셈이 음수로 가는 경우(0 - 1)와 덧셈이 q를 넘는 경우(q-1 + q-1)가 든다.
    덧셈이 q를 넘는 경우(q-1 + q-1)와 뺄셈이 음수로 가는 경우(0 - 1)가 든다. 마지막 하나는 butterfly의 벡터와 같은 올림 경우다."""
    vals = (0, 1, q - 1)
    carry = (1 << q.bit_length()) - (q - 1)
    return [(u, v, w) for u in vals for v in vals for w in vals] + [(carry, q - 1, 1)]


rng = random.Random(SEED)
rows = []
for sel, q in enumerate(MODULI):
    cases = edges(q) + [tuple(rng.randrange(q) for _ in range(3)) for _ in range(RANDOM_PER_MODULUS)]
    rows += [(sel, u, v, w, *ntt.butterfly_gs(u, v, w, q)) for u, v, w in cases]

for name, lines in (("butterfly_gs_head.hex", [(*MODULI, len(rows))]), ("butterfly_gs.hex", rows)):
    with open(name, "w") as f:
        f.writelines(" ".join(f"{x:x}" for x in line) + "\n" for line in lines)
