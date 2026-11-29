"""scan_lane 시험대의 정답 벡터를 쓴다. 정답은 search.scan_shelf가 낸 응답이다. 모두 16진수.

구성 둘을 이어 둔다. 하나는 정한 찾기 구성의 묶음 수(params.SEARCH_LAYOUT)에 다항식 둘을 두어 다음 다항식 자리에서
누산을 새로 시작하는 경계를 본다. 다른 하나는 묶음 수가 다른 경우(OTHER_GROUPS, 다항식 하나)다. 그 묶음 수는 칩이 입력으로 받는
값이 바뀌어도 맞는지를 보려는 것이라 작은 값을 쓴다(시뮬레이션 시간이 묶음 수에 비례한다).
다항식 수를 실제(묶음마다 수십 개)보다 줄인 것은 시뮬레이션 시간 때문이다. 칩의 줄은 다항식 수를 세지 않으므로 길 전체를 본다.

scan_lane_head.hex: Q1 Q2 N SEARCH_DOCS_PER_POLY 구성 수, 그 뒤 구성마다 묶음 수 다항식 수, 0으로 채워 HEAD_WORDS칸.
scan_lane_tw.hex: 법 차례대로 N칸씩, k칸에 psi^bitrev(k) mod q.
scan_lane_in.hex: 구성 차례로, 줄에 흘릴 서재 바이트를 [다항식 자리][묶음][계수] 차례(호스트의 약속)로.
scan_lane_q.hex: 구성 차례로, 법 차례대로, 묶음마다 a 줄 N칸과 b 줄 N칸(질의의 칸 차례 그대로).
scan_lane_resp.hex: 구성 차례로, 응답의 칸을 응답 배열 차례([다항식 자리][법][줄][계수]) 그대로.
"""
import random
from struct import unpack

import ntt
from params import MODULI, N, PSI, SEARCH_DIM, SEARCH_DOCS_PER_POLY, SEARCH_LAYOUT
from search import VALUE_LIMIT, decode_scores, encode_query, new_key, pack_group, scan_shelf

SEED = 20261128  # 고정 시드: 돌릴 때마다 같은 벡터
HEAD_WORDS = 16  # 시험대가 경고 없이 읽도록 머리 파일의 칸 수를 고정한다
OTHER_GROUPS = 3  # 정한 묶음 수와 다르고 2의 거듭제곱도 아닌 묶음 수
CONFIGS = [(SEARCH_LAYOUT[0], 2 * SEARCH_DOCS_PER_POLY), (OTHER_GROUPS, SEARCH_DOCS_PER_POLY)]


def vector(rng):
    return tuple(rng.randrange(-VALUE_LIMIT, VALUE_LIMIT) for _ in range(SEARCH_DIM))


def case(layout, rng):
    groups, docs = layout
    polys = docs // SEARCH_DOCS_PER_POLY
    shelf_docs = [[vector(rng) for _ in range(docs)] for _ in range(groups)]
    # 경계: 첫 묶음의 첫 문서는 모두 가장 작은 값(-8, 바이트 0xF8), 마지막 묶음의 첫 문서는 모두 가장 큰 값(7).
    shelf_docs[0][0] = (-VALUE_LIMIT,) * SEARCH_DIM
    shelf_docs[-1][0] = (VALUE_LIMIT - 1,) * SEARCH_DIM
    shelf = b"".join(pack_group(g) for g in shelf_docs)
    key = new_key(rng)
    query = encode_query(vector(rng), rng.randrange(groups), key, rng, layout=layout)
    decode_scores(scan_shelf(shelf, query, layout=layout), key, layout=layout)  # 응답이 풀리는지(잡음 한도 안인지) 확인한다
    # 부호 바꾸기의 경계 바이트: 문서 값(-8..7)에서는 나오지 않으므로 묶음 0의 마지막 다항식 빈 칸(문서 뒤의 0 채움)에 넣는다.
    # 이 서재로는 잡음 한도가 깨질 수 있어 풀지 않고, 칩과 정답의 응답만 맞춘다.
    edge = bytes((127, 128, 129, 255, 1))
    at = polys * N - len(edge)
    shelf = shelf[:at] + edge + shelf[at + len(edge):]
    response = scan_shelf(shelf, query, layout=layout)
    lane_in = [shelf[(c * polys + p) * N + z] for p in range(polys) for c in range(groups) for z in range(N)]
    words = unpack(f"<{len(query) // 4}I", query)  # [묶음][법][줄][칸]
    q_rows = [words[((c * len(MODULI) + i) * 2 + r) * N:][:N]
              for i in range(len(MODULI)) for c in range(groups) for r in range(2)]
    return (groups, polys), lane_in, [x for row in q_rows for x in row], list(unpack(f"<{len(response) // 4}I", response))


rng = random.Random(SEED)
cases = [case(layout, rng) for layout in CONFIGS]
tw = [pow(PSI[q], ntt.bitrev(k), q) for q in MODULI for k in range(N)]
head = [(*MODULI, N, SEARCH_DOCS_PER_POLY, len(cases))] + [shape for shape, *_ in cases]
head += [(0,)] * (HEAD_WORDS - sum(map(len, head)))

for name, lines in (("scan_lane_head.hex", head), ("scan_lane_tw.hex", [(x,) for x in tw]),
                    ("scan_lane_in.hex", [(x,) for _, xs, _, _ in cases for x in xs]),
                    ("scan_lane_q.hex", [(x,) for _, _, xs, _ in cases for x in xs]),
                    ("scan_lane_resp.hex", [(x,) for _, _, _, xs in cases for x in xs])):
    with open(name, "w") as f:
        f.writelines(" ".join(f"{x:x}" for x in line) + "\n" for line in lines)
