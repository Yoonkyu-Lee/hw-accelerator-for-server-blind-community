"""작은 서재와 질의와 모델 응답을 Rust 기준선 시험용 파일에 쓴다."""
import random
from pathlib import Path
from struct import pack

from params import MODULI, N, SEARCH_DIM, SEARCH_DOCS_PER_POLY
from search import VALUE_LIMIT, encode_query, new_key, pack_group, scan_shelf

GROUPS = 2
POLYS = 3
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
Path(__file__).with_name("search_vector.bin").write_bytes(header + query + shelf + response)
