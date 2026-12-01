"""Golden model for private search. A shelf is signed bytes in [group][polynomial slot][natural-order coefficient] order.

Queries are [group][modulus][ciphertext row a or b][bit-reversed coefficient]. Responses have polynomial slot as the first axis.
Response slot p sums query[c] times shelf[c][p] across all groups c.
Each query or response element is a little-endian uint32. Modulus order follows params.MODULI.
Chip golden functions are byte_residue and scan_shelf. The model omits side-channel defenses and ciphertext authentication.
"""
from math import prod, sqrt
from random import SystemRandom
from struct import Struct

from ntt import forward, inverse
from params import (
    MODULI, N, Q1, Q2, SEARCH_DIM, SEARCH_DOCS_PER_POLY, SEARCH_LAYOUT,
    SEARCH_NOISE_RADIUS, SEARCH_PLAINTEXT_MOD, SEARCH_VALUE_BITS,
)
from scan import mul_add

VALUE_LIMIT = 1 << (SEARCH_VALUE_BITS - 1)
SCORE_LIMIT = SEARCH_DIM * VALUE_LIMIT**2
Q = prod(MODULI)
DELTA = Q // SEARCH_PLAINTEXT_MOD
Q1_INVERSE = pow(Q1, -1, Q2)
ROW = Struct(f"<{N}I")
CIPHERTEXT_ROWS = len(MODULI) * 2
CIPHERTEXT_BYTES = CIPHERTEXT_ROWS * ROW.size
SYSTEM_RANDOM = SystemRandom()


def quantize(vector):
    """Quantize normalized vectors to signed integers for search scoring."""
    scale = 2 * sqrt(SEARCH_DIM)
    return tuple(max(-VALUE_LIMIT, min(VALUE_LIMIT - 1, round(scale * value))) for value in vector)


def pack_group(vectors):
    """Pack one polynomial's worth of documents in reversed dimension order and zero-fill unused coefficients."""
    packed = bytearray()
    for start in range(0, len(vectors), SEARCH_DOCS_PER_POLY):
        docs = vectors[start:start + SEARCH_DOCS_PER_POLY]
        packed.extend(bytes(x & 0xFF for vector in docs for x in reversed(vector)).ljust(N, b"\0"))
    return bytes(packed)


def byte_residue(value, q):
    """Use the spiral-rs sign mapping. The byte midpoint remains positive."""
    return value if value <= 128 else q - (256 - value)


def noise_bound(radius, group_count):
    """Bound the error in each response polynomial slot if all group errors add in the same direction."""
    return group_count * SEARCH_DOCS_PER_POLY * SEARCH_DIM * VALUE_LIMIT * radius


def new_key(rng=SYSTEM_RANDOM):
    """Ternary polynomial held by the reading box only."""
    return tuple(rng.randrange(-1, 2) for _ in range(N))


def shelf_poly_count(layout):
    groups, docs = layout
    if groups <= 0 or docs <= 0 or docs % SEARCH_DOCS_PER_POLY:
        raise ValueError("each group must be nonempty and fill whole polynomials")
    return docs // SEARCH_DOCS_PER_POLY


def encode_query(vector, selected_group, key, rng=SYSTEM_RANDOM, *, layout=SEARCH_LAYOUT):
    """Encrypt the query vector for the selected group and zeros for the others."""
    shelf_poly_count(layout)
    group_count, _ = layout
    if SCORE_LIMIT >= SEARCH_PLAINTEXT_MOD // 2 or 2 * noise_bound(SEARCH_NOISE_RADIUS, group_count) >= DELTA:
        raise ValueError("score or noise exceeds the plaintext recovery bound")
    if not 0 <= selected_group < group_count:
        raise ValueError("search group index is out of range")

    key_ntt = [forward([x % q for x in key], q) for q in MODULI]
    message = [DELTA * x for x in vector] + [0] * (N - SEARCH_DIM)
    wire = bytearray()
    for group in range(group_count):
        noisy = [rng.getrandbits(SEARCH_NOISE_RADIUS).bit_count()
                 - rng.getrandbits(SEARCH_NOISE_RADIUS).bit_count() for _ in range(N)]
        if group == selected_group:
            noisy = [e + m for e, m in zip(noisy, message)]
        for q, secret in zip(MODULI, key_ntt):
            # NTT is bijective, so sample a uniformly directly in this domain.
            a = [rng.randrange(q) for _ in range(N)]
            error_message = forward([x % q for x in noisy], q)
            b = [(x * s + t) % q for x, s, t in zip(a, secret, error_message)]
            wire.extend(ROW.pack(*a))
            wire.extend(ROW.pack(*b))
    return bytes(wire)


def _read_row(wire, offset, q):
    row = ROW.unpack_from(wire, offset)
    if max(row) >= q:
        raise ValueError("ciphertext coefficient is outside the modulus range")
    return row


def scan_shelf(shelf, query, *, layout=SEARCH_LAYOUT):
    """Transform each shelf polynomial and accumulate products into the two response rows at the same slot."""
    group_count, _ = layout
    poly_count = shelf_poly_count(layout)
    if len(shelf) != group_count * poly_count * N or len(query) != group_count * CIPHERTEXT_BYTES:
        raise ValueError("shelf or query length mismatch")

    sums = [[[0] * N for _ in range(CIPHERTEXT_ROWS)] for _ in range(poly_count)]
    offset = 0
    for group in range(group_count):
        for i, q in enumerate(MODULI):
            rows = (_read_row(query, offset, q), _read_row(query, offset + ROW.size, q))
            offset += 2 * ROW.size
            for p, acc in enumerate(sums):
                start = (group * poly_count + p) * N
                packed = shelf[start:start + N]
                transformed = forward([byte_residue(x, q) for x in packed], q)
                for r, row in enumerate(rows):
                    slot = 2 * i + r
                    acc[slot] = [mul_add(s, a, b, q) for s, a, b in zip(acc[slot], row, transformed)]
    return b"".join(ROW.pack(*row) for ciphertext in sums for row in ciphertext)


def decode_scores(response, key, *, layout=SEARCH_LAYOUT):
    """Read only coefficients that hold document dot products."""
    slots = range(SEARCH_DIM - 1, SEARCH_DIM * SEARCH_DOCS_PER_POLY, SEARCH_DIM)
    return decode_positions(response, key, layout, ((p, slots) for p in range(shelf_poly_count(layout))))


def decode_positions(response, key, layout, positions):
    """Combine with CRT, take the centered residue, and round only the required coefficients."""
    group_count, _ = layout
    poly_count = shelf_poly_count(layout)
    if len(response) != poly_count * CIPHERTEXT_BYTES:
        raise ValueError("response length mismatch")

    key_ntt = [forward([x % q for x in key], q) for q in MODULI]
    bound = noise_bound(SEARCH_NOISE_RADIUS, group_count)
    values = []
    for poly, slots in positions:
        residues = []
        offset = poly * CIPHERTEXT_BYTES
        for q, secret in zip(MODULI, key_ntt):
            a = _read_row(response, offset, q)
            b = _read_row(response, offset + ROW.size, q)
            offset += 2 * ROW.size
            residues.append(inverse([(y - x * s) % q for x, y, s in zip(a, b, secret)], q))
        for end in slots:
            lo, hi = residues[0][end], residues[1][end]
            value = lo + Q1 * ((hi - lo) * Q1_INVERSE % Q2)
            if value > Q // 2:
                value -= Q
            score = (value + DELTA // 2) // DELTA
            if abs(score) > SCORE_LIMIT or abs(value - score * DELTA) > bound:
                raise ValueError("response score or noise exceeds the recovery bound")
            values.append(score)
    return values
