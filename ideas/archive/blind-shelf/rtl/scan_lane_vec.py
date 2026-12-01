"""Golden hex vectors for scan_lane from the response of search.scan_shelf.

Use two configurations. The first uses the chosen search group count (params.SEARCH_LAYOUT) and two polynomials to test that accumulation
restarts at the next polynomial slot. The other uses a different group count (OTHER_GROUPS, one polynomial) to check configuration input.
Keep the second group count small because simulation time grows with it.
Use fewer polynomials than real groups (dozens per group) to shorten simulation. The chip does not count polynomials, so this exercises the full path.

scan_lane_head.hex: Q1, Q2, N, SEARCH_DOCS_PER_POLY, configuration count, then groups and polynomials per configuration, zero padded to HEAD_WORDS.
scan_lane_tw.hex: N entries per modulus in order, psi^bitrev(k) mod q at k.
scan_lane_in.hex: shelf bytes per configuration in host order [polynomial slot][group][coefficient].
scan_lane_q.hex: per configuration, modulus order, then N row-a entries and N row-b entries per group in query layout.
scan_lane_resp.hex: per configuration, responses in [polynomial slot][modulus][row][coefficient] order.
"""
import random
from struct import unpack

import ntt
from params import MODULI, N, PSI, SEARCH_DIM, SEARCH_DOCS_PER_POLY, SEARCH_LAYOUT
from search import VALUE_LIMIT, decode_scores, encode_query, new_key, pack_group, scan_shelf

SEED = 20261128  # Fixed seed for reproducibility.
HEAD_WORDS = 16  # Fixed header length for warning-free testbench reads.
OTHER_GROUPS = 3  # A different group count that is also not a power of two.
CONFIGS = [(SEARCH_LAYOUT[0], 2 * SEARCH_DOCS_PER_POLY), (OTHER_GROUPS, SEARCH_DOCS_PER_POLY)]


def vector(rng):
    return tuple(rng.randrange(-VALUE_LIMIT, VALUE_LIMIT) for _ in range(SEARCH_DIM))


def case(layout, rng):
    groups, docs = layout
    polys = docs // SEARCH_DOCS_PER_POLY
    shelf_docs = [[vector(rng) for _ in range(docs)] for _ in range(groups)]
    # Boundary: all values in the first document of the first group are -8 (0xF8), and all in the first document of the last group are 7.
    shelf_docs[0][0] = (-VALUE_LIMIT,) * SEARCH_DIM
    shelf_docs[-1][0] = (VALUE_LIMIT - 1,) * SEARCH_DIM
    shelf = b"".join(pack_group(g) for g in shelf_docs)
    key = new_key(rng)
    query = encode_query(vector(rng), rng.randrange(groups), key, rng, layout=layout)
    decode_scores(scan_shelf(shelf, query, layout=layout), key, layout=layout)  # Check that response recovery succeeds within the noise bound.
    # Sign-mapping boundary bytes do not occur in documents (-8..7). Put them in trailing padding of group 0's last polynomial.
    # This shelf may exceed the decryption noise bound. Compare chip and golden responses without decoding.
    edge = bytes((127, 128, 129, 255, 1))
    at = polys * N - len(edge)
    shelf = shelf[:at] + edge + shelf[at + len(edge):]
    response = scan_shelf(shelf, query, layout=layout)
    lane_in = [shelf[(c * polys + p) * N + z] for p in range(polys) for c in range(groups) for z in range(N)]
    words = unpack(f"<{len(query) // 4}I", query)  # [group][modulus][row][slot].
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
