"""Select nearby document groups and run a search between reading and serving boxes."""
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
    """The first row gives PSF or query provenance. Titles and signed vectors follow."""
    radix = 1 << SEARCH_VALUE_BITS
    with path.open(encoding="utf-8") as file:
        next(file)
        rows = []
        for line in file:
            title, digits = json.loads(line)
            if len(digits) != SEARCH_DIM:
                raise ValueError(f"{path.name}: vector dimension mismatch")
            unsigned = [int(digit, radix) for digit in digits]
            rows.append((title, tuple(x - radix if x >= radix // 2 else x for x in unsigned)))
    return rows


def dot(a, b):
    return sum(map(mul, a, b))


def cluster(corpus, layout):
    """Use balanced k-means to assign document IDs and build group representatives."""
    count, capacity = layout
    if len(corpus) != count * capacity:
        raise ValueError("document count does not match the fixed shelf size")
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
            # Use sums as centroids to compare squared distances with integer arithmetic.
            chosen = max(open_groups, key=lambda k: 2 * capacity * dot(vector, sums[k]) - squared_norms[k])
            groups[chosen].append(doc)
            # Equal group capacity keeps response length from revealing the selected group.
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
    parser.add_argument("--model-dir", type=Path, required=True, help="directory with the fixed ONNX model and tokenizer")
    parser.add_argument("--requests", type=int, choices=(1, 2, 3), default=1, help="number of queries to send, starting with the closest group")
    parser.add_argument("--comparison", action="store_true", help="use the comparison group layout")
    parser.add_argument("sentence")
    args = parser.parse_args()
    layout = SEARCH_COMPARISON_LAYOUT if args.comparison else SEARCH_LAYOUT
    corpus = read_vectors(HERE / "corpus.jsonl")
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
    print(f"measured, reading box: upload {up:,} bytes, download {down:,} bytes")
    print(f"measured, serving box: upload {down:,} bytes, download {up:,} bytes")
    for score, doc in sorted(ranked, key=lambda row: (-row[0], row[1])):
        print(f"{score:>6}  {corpus[doc][0]}")


if __name__ == "__main__":
    main()
