"""reduce_q 시험대의 정답 벡터를 쓴다. model/에 축약 함수가 없으므로 정답은 x % q를 여기서 바로 계산한 값이다. 모두 16진수.

reduce_q_head.hex: Q1 Q2 MU(floor(2^56 / Q2)) 벡터 개수.
reduce_q.hex: 한 줄에 벡터 하나. 법 고르기(MODULI의 차례) x x % q.
"""
import random

from params import MODULI, Q2

RANDOM_PER_MODULUS = 2000  # 법마다 넣는 무작위 벡터 수
SEED = 20261128  # 고정 시드: 돌릴 때마다 같은 벡터


# Q2 쪽에서 한 번 빼기 전 나머지 r = x - q3 Q2가 가장 커지는 입력(r = 395190756 < 2 Q2). x < Q2^2 전체를 x >> 27마다 전수 계산해 찾았다.
WIDEST_R_Q2 = 62049598549524479


def edges(q):
    """0, 1, q-1, q, q+1, 입력의 상한 q^2 - 1과 (q-1)^2, 몫이 바뀌는 자리 k q - 1과 k q (Barrett의 어림이 빗나가기 쉬운 곳),
    Q1 접기에서 위 비트가 모두 1인 값, Q2에서 한 번 빼기 전 나머지가 가장 커지는 값."""
    top = q * q - 1
    near = [k * q + d for k in range(1, q, q // 61) for d in (-1, 0)]
    ones = [((1 << 28) - 1) << 28 | x for x in (0, (1 << 28) - 1)]
    widest = [WIDEST_R_Q2] if q == Q2 else []
    return [x for x in [0, 1, q - 1, q, q + 1, top, (q - 1) ** 2] + near + ones + widest if 0 <= x <= top]


rng = random.Random(SEED)
rows = []
for sel, q in enumerate(MODULI):
    xs = edges(q) + [rng.randrange(q * q) for _ in range(RANDOM_PER_MODULUS)]
    rows += [(sel, x, x % q) for x in xs]

for name, lines in (("reduce_q_head.hex", [(*MODULI, (1 << 56) // Q2, len(rows))]), ("reduce_q.hex", rows)):
    with open(name, "w") as f:
        f.writelines(" ".join(f"{v:x}" for v in line) + "\n" for line in lines)
