"""ntt 시험대의 정답 벡터와 회전 인자 표를 쓴다. 정답은 ntt.forward, 표는 params.PSI에서 만든다. 모두 16진수.

ntt_head.hex: Q1 Q2 N 경우 수. 시험대가 개수를 먼저 알아야 $readmemh의 범위를 맞춰 경고 없이 읽는다.
ntt_tw.hex: 칩의 회전 인자 메모리에 넣을 값. 법 차례대로 N칸씩, k칸에 psi^bitrev(k) mod q.
ntt.hex: 경우마다 한 줄에 법 고르기, 다시 넣기(0이면 앞 경우의 출력이 메모리에 남은 채로 다시 변환), 입력 N칸, 출력 N칸.
"""
import random

import ntt
from params import MODULI, N, PSI

RANDOM_PER_MODULUS = 2  # 법마다 넣는 무작위 다항식 수
SEED = 20261128  # 고정 시드: 돌릴 때마다 같은 벡터


def cases(q, rng):
    """경계(전부 0, 첫 칸만 1, 전부 q-1)와 무작위."""
    first = [1] + [0] * (N - 1)
    return [[0] * N, first, [q - 1] * N] + [[rng.randrange(q) for _ in range(N)] for _ in range(RANDOM_PER_MODULUS)]


rng = random.Random(SEED)
rows = []
for sel, q in enumerate(MODULI):
    for a in cases(q, rng):
        rows.append((sel, 1, *a, *ntt.forward(a, q)))
    # 마지막 출력을 다시 넣지 않고 한 번 더 변환한다: 앞 변환의 상태(단, 나비 번호)가 남지 않는지 본다.
    prev = rows[-1][2 + N:]
    rows.append((sel, 0, *prev, *ntt.forward(prev, q)))

tw = [pow(PSI[q], ntt.bitrev(k), q) for q in MODULI for k in range(N)]
for name, lines in (("ntt_head.hex", [(*MODULI, N, len(rows))]), ("ntt_tw.hex", [(x,) for x in tw]),
                    ("ntt.hex", rows)):
    with open(name, "w") as f:
        f.writelines(" ".join(f"{x:x}" for x in line) + "\n" for line in lines)
