"""Golden model for private title-fragment retrieval. Reuse search scanning. Side-channel defenses and authentication are out of scope."""
from math import ceil

from params import N, SEARCH_DIM, SEARCH_DOCS_PER_POLY, TOWN_FRAGMENT_BYTES
from search import VALUE_LIMIT, decode_positions

FRAGMENT_QUERY = (1,) + (0,) * (SEARCH_DIM - 1)
FRAGMENT_SLOTS = 2 * TOWN_FRAGMENT_BYTES
# Fill each group only up to the coefficient count allowed by the search noise bound.
FRAGMENTS_PER_POLY = SEARCH_DOCS_PER_POLY * SEARCH_DIM // FRAGMENT_SLOTS


def fragment_layout(search_layout):
    groups, docs = search_layout
    return groups, ceil(docs / FRAGMENTS_PER_POLY) * SEARCH_DOCS_PER_POLY


def pack_fragments(groups, search_layout):
    """Split each title byte into two digits that fit the signed search value range."""
    _, capacity = fragment_layout(search_layout)
    polys = capacity // SEARCH_DOCS_PER_POLY
    shelf = bytearray()
    for titles in groups:
        for poly in range(polys):
            start = poly * FRAGMENTS_PER_POLY
            block = bytearray()
            for title in titles[start:start + FRAGMENTS_PER_POLY]:
                fragment = title.encode("utf-8")[:TOWN_FRAGMENT_BYTES].ljust(TOWN_FRAGMENT_BYTES, b"\0")
                block.extend((int(digit, 16) - VALUE_LIMIT) & 0xFF for digit in fragment.hex())
            shelf.extend(block.ljust(N, b"\0"))
    return bytes(shelf)


def decode_fragment(response, key, search_layout, doc):
    poly, slot = divmod(doc, FRAGMENTS_PER_POLY)
    start = slot * FRAGMENT_SLOTS
    digits = decode_positions(response, key, fragment_layout(search_layout),
                              [(poly, range(start, start + FRAGMENT_SLOTS))])
    if any(not -VALUE_LIMIT <= digit < VALUE_LIMIT for digit in digits):
        raise ValueError("title-fragment digit is out of range")
    return bytes((hi + VALUE_LIMIT) * 16 + lo + VALUE_LIMIT
                 for hi, lo in zip(digits[::2], digits[1::2]))
