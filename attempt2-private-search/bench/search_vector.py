"""Write a small shelf, query, and golden response for the Rust baseline test."""
import argparse
import random
from pathlib import Path
from struct import pack

from params import MODULI, N, SEARCH_DIM, SEARCH_DOCS_PER_POLY
from search import VALUE_LIMIT, encode_query, new_key, pack_group, scan_shelf

GROUPS = 2
POLYS = 3


def fixture_bytes():
    rng = random.Random(1)
    layout = (GROUPS, POLYS * SEARCH_DOCS_PER_POLY)
    docs = [[rng.randrange(-VALUE_LIMIT, VALUE_LIMIT) for _ in range(SEARCH_DIM)]
            for _ in range(GROUPS * layout[1])]
    shelf = b"".join(pack_group(docs[start:start + layout[1]])
                     for start in range(0, len(docs), layout[1]))
    vector = [rng.randrange(-VALUE_LIMIT, VALUE_LIMIT) for _ in range(SEARCH_DIM)]
    query = encode_query(vector, GROUPS - 1, new_key(rng), rng, layout=layout)
    response = scan_shelf(shelf, query, layout=layout)
    header = pack("<6I", N, *MODULI, GROUPS, POLYS, len(query))
    return header + query + shelf + response


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare the file with a regenerated golden vector byte for byte")
    args = parser.parse_args()
    path = Path(__file__).with_name("search_vector.bin")
    data = fixture_bytes()
    if args.check:
        if path.read_bytes() != data:
            raise SystemExit("search_vector.bin differs from the current golden model")
    else:
        path.write_bytes(data)


if __name__ == "__main__":
    main()
