"""scan_lane 시험대의 정답 벡터를 쓴다. 정답은 search.scan_shelf가 낸 응답이다. 모두 16진수.

실제 묶음 수(SEARCH_GROUPS)를 쓰고, 묶음마다 다항식은 하나(문서 SEARCH_DOCS_PER_POLY개)로 줄인다. 칩의 줄은 다항식 수를 모르고
묶음 수만 세므로 이것으로 길 전체를 본다. 실제 구성(묶음마다 다항식 SEARCH_DOCS_PER_GROUP / SEARCH_DOCS_PER_POLY개)으로는
시뮬레이션이 그 배수만큼 길어져 게이트에 넣지 않는다.

scan_lane_head.hex: Q1 Q2 N 묶음 수 다항식 수.
scan_lane_tw.hex: 법 차례대로 N칸씩, k칸에 psi^bitrev(k) mod q.
scan_lane_in.hex: 줄에 흘릴 서재 바이트, [다항식 자리][묶음][계수] 차례(호스트의 약속).
scan_lane_q.hex: 법 차례대로, 묶음마다 a 줄 N칸과 b 줄 N칸(질의의 칸 차례 그대로).
scan_lane_resp.hex: 응답의 칸을 응답 배열 차례([다항식 자리][법][줄][계수]) 그대로.
"""
import random
from struct import unpack

import ntt
from params import MODULI, N, PSI, SEARCH_DIM, SEARCH_DOCS_PER_POLY, SEARCH_GROUPS
from search import VALUE_LIMIT, decode_scores, encode_query, new_key, pack_group, scan_shelf

SEED = 20261128  # 고정 시드: 돌릴 때마다 같은 벡터
LAYOUT = (SEARCH_GROUPS, SEARCH_DOCS_PER_POLY)
SELECTED = 5  # 고른 묶음


def vector(rng):
    return tuple(rng.randrange(-VALUE_LIMIT, VALUE_LIMIT) for _ in range(SEARCH_DIM))


rng = random.Random(SEED)
groups, docs = LAYOUT
polys = docs // SEARCH_DOCS_PER_POLY
shelf_docs = [[vector(rng) for _ in range(docs)] for _ in range(groups)]
# 경계: 첫 묶음의 첫 문서는 모두 가장 작은 값(-8, 바이트 0xF8), 마지막 묶음의 첫 문서는 모두 가장 큰 값(7).
shelf_docs[0][0] = (-VALUE_LIMIT,) * SEARCH_DIM
shelf_docs[-1][0] = (VALUE_LIMIT - 1,) * SEARCH_DIM
shelf = b"".join(pack_group(g) for g in shelf_docs)
key = new_key(rng)
query = encode_query(vector(rng), SELECTED, key, rng, layout=LAYOUT)
decode_scores(scan_shelf(shelf, query, layout=LAYOUT), key, layout=LAYOUT)  # 응답이 풀리는지(잡음 한도 안인지) 확인한다
# 부호 바꾸기의 경계 바이트: 문서 값(-8..7)에서는 나오지 않으므로 고르지 않은 묶음 1의 빈 칸(문서 뒤의 0 채움)에 넣는다.
# 이 서재로는 잡음 한도가 깨질 수 있어 풀지 않고, 칩과 정답의 응답만 맞춘다.
edge = bytes((127, 128, 129, 255, 1))
shelf = shelf[:2 * N - len(edge)] + edge + shelf[2 * N:]
response = scan_shelf(shelf, query, layout=LAYOUT)

lane_in = [shelf[(c * polys + p) * N + z] for p in range(polys) for c in range(groups) for z in range(N)]
words = unpack(f"<{len(query) // 4}I", query)  # [묶음][법][줄][칸]
q_rows = [words[((c * len(MODULI) + i) * 2 + r) * N:][:N] for i in range(len(MODULI)) for c in range(groups) for r in range(2)]
resp = unpack(f"<{len(response) // 4}I", response)
tw = [pow(PSI[q], ntt.bitrev(k), q) for q in MODULI for k in range(N)]

for name, lines in (("scan_lane_head.hex", [(*MODULI, N, groups, polys)]), ("scan_lane_tw.hex", [(x,) for x in tw]),
                    ("scan_lane_in.hex", [(x,) for x in lane_in]),
                    ("scan_lane_q.hex", [(x,) for row in q_rows for x in row]), ("scan_lane_resp.hex", [(x,) for x in resp])):
    with open(name, "w") as f:
        f.writelines(" ".join(f"{x:x}" for x in line) + "\n" for line in lines)
