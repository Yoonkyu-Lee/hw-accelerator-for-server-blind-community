"""intt_stream 시험대의 정답 벡터와 회전 인자 표를 쓴다. 정답은 ntt.inverse, 표는 params.PSI의 역원에서 만든다. 모두 16진수.

intt_stream_head.hex: Q1 Q2 N 법마다 다항식 수 N^-1 mod Q1 N^-1 mod Q2.
intt_stream_tw.hex: 법 차례대로 N칸씩, k칸에 psi^-bitrev(k) mod q (k = 0은 쓰지 않는다).
intt_stream.hex: 법 차례대로, 다항식마다 입력 N칸(forward의 출력 차례)과 출력 N칸(자연 순서). 시험대는 한 법의 다항식들을 이어 흘린다.
"""
import random

import ntt
from params import MODULI, N, PSI

RANDOM_PER_MODULUS = 3  # 법마다 넣는 무작위 다항식 수
SEED = 20261129  # 고정 시드: 돌릴 때마다 같은 벡터


def polys(q, rng):
    """경계(전부 0, 첫 칸만 1, 전부 q-1)와 무작위. 무작위를 경계 사이에 두어 이어 흘릴 때 앞 다항식이 남는지 본다.
    마지막 하나는 forward의 출력이라 inverse가 원래 계수로 돌아오는지도 본다."""
    first = [1] + [0] * (N - 1)
    rand = [[rng.randrange(q) for _ in range(N)] for _ in range(RANDOM_PER_MODULUS)]
    return [rand[0], [0] * N, rand[1], first, [q - 1] * N, ntt.forward(rand[2], q)]


rng = random.Random(SEED)
per_q = [polys(q, rng) for q in MODULI]
rows = [(*a, *ntt.inverse(a, q)) for q, ps in zip(MODULI, per_q) for a in ps]
tw = [pow(pow(PSI[q], -1, q), ntt.bitrev(k), q) for q in MODULI for k in range(N)]

for name, lines in (("intt_stream_head.hex", [(*MODULI, N, len(per_q[0]), *(pow(N, -1, q) for q in MODULI))]),
                    ("intt_stream_tw.hex", [(x,) for x in tw]), ("intt_stream.hex", rows)):
    with open(name, "w") as f:
        f.writelines(" ".join(f"{x:x}" for x in line) + "\n" for line in lines)
