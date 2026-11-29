"""두 박스의 검색과 조각 받기에 쓰는 실제 서재와 전송 바이트를 만든다."""
from math import ceil
from random import Random

from fragment import FRAGMENT_QUERY
from params import N, SEARCH_DIM, SEARCH_DOCS_PER_POLY, SEARCH_GROUPS, SEARCH_LAYOUT, TOWN_SEED
from search import encode_query, new_key, pack_group, scan_shelf
from search_once import HERE, cluster, read_vectors


def layout_for(documents):
    docs_per_stripe = SEARCH_GROUPS * SEARCH_DOCS_PER_POLY
    return SEARCH_GROUPS, ceil(documents / docs_per_stripe) * SEARCH_DOCS_PER_POLY


def new_templates():
    """큰 동네의 응답은 실제 암호문 한 다항식을 전송 크기만큼 반복한다."""
    rng = Random(TOWN_SEED)
    layout = SEARCH_GROUPS, SEARCH_DOCS_PER_POLY
    query = encode_query(FRAGMENT_QUERY, 0, new_key(rng), rng, layout=layout)
    response = scan_shelf(bytes(SEARCH_GROUPS * N), query, layout=layout)
    return query, response


def demo_catalog():
    corpus = read_vectors(HERE / "corpus.jsonl")
    group_ids, reps = cluster(corpus, SEARCH_LAYOUT)
    groups = [[corpus[doc] for doc in group] for group in group_ids]
    return groups, reps, read_vectors(HERE / "queries.jsonl")


def demo_shelf(groups, documents):
    """원본 묶음의 자료를 차례로 반복해 큰 서재를 만들고 게시할 때 한 자리씩 늘린다."""
    rows = [[] for _ in groups]
    for i in range(documents):
        group = i % len(groups)
        source_rows = groups[group]
        rows[group].append(source_rows[i // len(groups) % len(source_rows)])
    _, capacity = layout_for(documents)
    zero = (0,) * SEARCH_DIM
    packed = b"".join(pack_group([vector for _, vector in group] + [zero] * (capacity - len(group)))
                      for group in rows)
    return packed, rows
