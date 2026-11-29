"""읽는 박스와 내주는 박스 사이에서 질의 한 건을 돌리고 제목과 실제 바이트를 낸다."""
import argparse
import json
from math import sqrt
from pathlib import Path

from params import SEARCH_DIM, SEARCH_DOCS_PER_GROUP, SEARCH_GROUPS, SEARCH_VALUE_BITS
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


def load_shelf():
    rows = read_vectors(HERE / "corpus.jsonl")
    if len(rows) != SEARCH_GROUPS * SEARCH_DOCS_PER_GROUP:
        raise ValueError("문서 수가 고정 서재의 크기와 다르다")
    return [rows[i:i + SEARCH_DOCS_PER_GROUP] for i in range(0, len(rows), SEARCH_DOCS_PER_GROUP)]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def representatives(groups):
    """문서 벡터의 합을 정규화해 읽는 박스가 가진 대표 벡터를 만든다."""
    reps = []
    for group in groups:
        centroid = tuple(map(sum, zip(*(vector for _, vector in group))))
        norm = sqrt(dot(centroid, centroid)) or 1
        reps.append(tuple(x / norm for x in centroid))
    return reps


def select_group(query, reps):
    return max(range(len(reps)), key=lambda i: dot(query, reps[i]))


def pack_shelf(groups):
    return b"".join(pack_group(vector for _, vector in docs) for docs in groups)


def search_once(query, shelf, reps):
    group = select_group(query, reps)
    key = new_key()
    outgoing = encode_query(query, group, key)
    incoming = scan_shelf(shelf, outgoing)
    return group, decode_scores(incoming, key), len(outgoing), len(incoming)


def main():
    from embed import load_embedder

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True, help="고정 ONNX 모델과 토크나이저의 폴더")
    parser.add_argument("sentence")
    args = parser.parse_args()
    groups = load_shelf()
    query, = load_embedder(args.model_dir)([args.sentence], "query")
    group, scores, up, down = search_once(query, pack_shelf(groups), representatives(groups))
    print(f"측정, 읽는 박스: 상향 {up:,} 바이트, 하향 {down:,} 바이트")
    print(f"측정, 내주는 박스: 상향 {down:,} 바이트, 하향 {up:,} 바이트")
    ranked = sorted(zip(scores, groups[group]), key=lambda row: row[0], reverse=True)
    for score, (title, _) in ranked:
        print(f"{score:>6}  {title}")


if __name__ == "__main__":
    main()
