"""Build a real shelf and wire bytes for search and fragment retrieval between two boxes."""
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
    """For larger neighborhoods, repeat one real ciphertext polynomial to fill the response wire size."""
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
    """Repeat the original groups in order to build a larger shelf. Each post adds one slot."""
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
