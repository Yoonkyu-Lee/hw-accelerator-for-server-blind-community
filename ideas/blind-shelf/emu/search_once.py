"""가까운 문서 묶음을 골라 읽는 박스와 내주는 박스 사이의 검색을 실행한다."""
import argparse
import json
from math import sqrt
from operator import mul
from pathlib import Path
from random import Random

from params import (
    SEARCH_CLUSTER_PASSES, SEARCH_CLUSTER_SEED, SEARCH_COMPARISON_LAYOUT, SEARCH_DIM, SEARCH_LAYOUT,
    SEARCH_VALUE_BITS,
)
from search import decode_scores, encode_query, new_key, pack_group, scan_shelf

HERE = Path(__file__).resolve().parent


def read_vectors(path):
    """PSF 또는 자체 질의의 출처를 첫 행에, 제목과 부호 있는 벡터를 그 뒤에 둔다."""
    radix = 1 << SEARCH_VALUE_BITS
    with path.open(encoding="utf-8") as file:
        next(file)
        rows = []
        for line in file:
            title, digits = json.loads(line)
            if len(digits) != SEARCH_DIM:
                raise ValueError(f"{path.name}의 벡터 차원이 다르다")
            unsigned = [int(digit, radix) for digit in digits]
            rows.append((title, tuple(x - radix if x >= radix // 2 else x for x in unsigned)))
    return rows


def load_corpus():
    rows = read_vectors(HERE / "corpus.jsonl")
    return rows


def dot(a, b):
    return sum(map(mul, a, b))


def cluster(corpus, layout):
    """용량이 같은 k-평균으로 문서 번호와 검색 대표 벡터를 만든다."""
    count, capacity = layout
    if len(corpus) != count * capacity:
        raise ValueError("문서 수가 고정 서재의 크기와 다르다")
    vectors = [vector for _, vector in corpus]
    rng = Random(SEARCH_CLUSTER_SEED)
    order = list(range(len(vectors)))
    sums = [tuple(x * capacity for x in v) for v in rng.sample(vectors, count)]
    rng.shuffle(order)
    for _ in range(SEARCH_CLUSTER_PASSES):
        squared_norms = [dot(v, v) for v in sums]
        groups = [[] for _ in range(count)]
        open_groups = list(range(count))
        for doc in order:
            vector = vectors[doc]
            # 중심을 문서 합으로 두면 제곱거리의 순서를 정수로 비교할 수 있다.
            chosen = max(open_groups, key=lambda k: 2 * capacity * dot(vector, sums[k]) - squared_norms[k])
            groups[chosen].append(doc)
            # 용량을 같게 채워 응답 길이로 선택한 묶음이 드러나지 않게 한다.
            if len(groups[chosen]) == capacity:
                open_groups.remove(chosen)
        sums = [tuple(map(sum, zip(*(vectors[doc] for doc in group)))) for group in groups]

    norms = [sqrt(dot(v, v)) or 1 for v in sums]
    return groups, [tuple(x / norm for x in v) for v, norm in zip(sums, norms)]


def rank_groups(query, reps):
    return sorted(range(len(reps)), key=lambda i: -dot(query, reps[i]))


def pack_shelf(corpus, groups):
    return b"".join(pack_group([corpus[doc][1] for doc in group]) for group in groups)


def search_once(query, shelf, group, layout):
    key = new_key()
    outgoing = encode_query(query, group, key, layout=layout)
    incoming = scan_shelf(shelf, outgoing, layout=layout)
    return decode_scores(incoming, key, layout=layout), len(outgoing), len(incoming)


def main():
    from embed import load_embedder

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True, help="고정 ONNX 모델과 토크나이저의 폴더")
    parser.add_argument("--requests", type=int, choices=(1, 2, 3), default=1, help="가까운 묶음부터 보낼 질의 수")
    parser.add_argument("--comparison", action="store_true", help="비교용 묶음 배치 사용")
    parser.add_argument("sentence")
    args = parser.parse_args()
    layout = SEARCH_COMPARISON_LAYOUT if args.comparison else SEARCH_LAYOUT
    corpus = load_corpus()
    groups, reps = cluster(corpus, layout)
    shelf = pack_shelf(corpus, groups)
    query, = load_embedder(args.model_dir)([args.sentence], "query")
    up = down = 0
    ranked = []
    for group in rank_groups(query, reps)[:args.requests]:
        scores, query_bytes, response_bytes = search_once(query, shelf, group, layout)
        up += query_bytes
        down += response_bytes
        ranked.extend(zip(scores, groups[group]))
    print(f"측정, 읽는 박스: 상향 {up:,} 바이트, 하향 {down:,} 바이트")
    print(f"측정, 내주는 박스: 상향 {down:,} 바이트, 하향 {up:,} 바이트")
    for score, doc in sorted(ranked, key=lambda row: (-row[0], row[1])):
        print(f"{score:>6}  {corpus[doc][0]}")


if __name__ == "__main__":
    main()
