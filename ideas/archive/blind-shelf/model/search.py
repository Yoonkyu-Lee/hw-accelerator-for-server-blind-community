"""숨긴 검색의 정답. 서재는 [묶음][다항식 자리][자연 순서 계수]의 부호 있는 바이트다.

질의는 [묶음][법][암호문 줄 a, b][비트 뒤집힌 계수]다. 응답은 첫 축이 다항식 자리인 같은 순서다.
응답의 자리 p는 모든 묶음 c에서 질의[c]와 서재[c][p]를 곱해 더한 것이다.
질의와 응답의 한 칸은 little-endian uint32, 법의 순서는 params.MODULI다.
칩의 정답은 byte_residue와 scan_shelf다. 정답 모델은 부채널 방어와 암호문 인증을 하지 않는다.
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
    """정규화한 벡터를 검색 점수에 쓰는 부호 있는 정수로 줄인다."""
    scale = 2 * sqrt(SEARCH_DIM)
    return tuple(max(-VALUE_LIMIT, min(VALUE_LIMIT - 1, round(scale * value))) for value in vector)


def pack_group(vectors):
    """한 다항식 분량씩 문서 차원을 뒤집어 붙이고 남는 계수는 영으로 채운다."""
    packed = bytearray()
    for start in range(0, len(vectors), SEARCH_DOCS_PER_POLY):
        docs = vectors[start:start + SEARCH_DOCS_PER_POLY]
        packed.extend(bytes(x & 0xFF for vector in docs for x in reversed(vector)).ljust(N, b"\0"))
    return bytes(packed)


def byte_residue(value, q):
    """spiral-rs와 같은 부호 매핑. 바이트 가운데 값까지는 양수로 둔다."""
    return value if value <= 128 else q - (256 - value)


def noise_bound(radius, group_count):
    """응답 다항식 자리마다 모든 묶음의 오차가 같은 방향으로 쌓일 때의 상한."""
    return group_count * SEARCH_DOCS_PER_POLY * SEARCH_DIM * VALUE_LIMIT * radius


def new_key(rng=SYSTEM_RANDOM):
    """읽는 박스에만 두는 삼진 다항식."""
    return tuple(rng.randrange(-1, 2) for _ in range(N))


def shelf_poly_count(layout):
    groups, docs = layout
    if groups <= 0 or docs <= 0 or docs % SEARCH_DOCS_PER_POLY:
        raise ValueError("묶음은 비어 있지 않고 다항식 단위로 채워야 한다")
    return docs // SEARCH_DOCS_PER_POLY


def encode_query(vector, selected_group, key, rng=SYSTEM_RANDOM, *, layout=SEARCH_LAYOUT):
    """고른 묶음에는 질의 벡터, 다른 묶음에는 영을 암호화한다."""
    shelf_poly_count(layout)
    group_count, _ = layout
    if SCORE_LIMIT >= SEARCH_PLAINTEXT_MOD // 2 or 2 * noise_bound(SEARCH_NOISE_RADIUS, group_count) >= DELTA:
        raise ValueError("점수 또는 잡음이 평문 복원 한도를 넘는다")
    if not 0 <= selected_group < group_count:
        raise ValueError("검색 묶음 번호가 범위를 벗어났다")

    key_ntt = [forward([x % q for x in key], q) for q in MODULI]
    message = [DELTA * x for x in vector] + [0] * (N - SEARCH_DIM)
    wire = bytearray()
    for group in range(group_count):
        noisy = [rng.getrandbits(SEARCH_NOISE_RADIUS).bit_count()
                 - rng.getrandbits(SEARCH_NOISE_RADIUS).bit_count() for _ in range(N)]
        if group == selected_group:
            noisy = [e + m for e, m in zip(noisy, message)]
        for q, secret in zip(MODULI, key_ntt):
            # NTT가 전단사이므로 이 영역에서 a를 직접 균등 표본으로 뽑는다.
            a = [rng.randrange(q) for _ in range(N)]
            error_message = forward([x % q for x in noisy], q)
            b = [(x * s + t) % q for x, s, t in zip(a, secret, error_message)]
            wire.extend(ROW.pack(*a))
            wire.extend(ROW.pack(*b))
    return bytes(wire)


def _read_row(wire, offset, q):
    row = ROW.unpack_from(wire, offset)
    if max(row) >= q:
        raise ValueError("암호문의 계수가 법의 범위를 벗어났다")
    return row


def scan_shelf(shelf, query, *, layout=SEARCH_LAYOUT):
    """각 서재 다항식을 변환하고 같은 자리의 응답 두 줄에 곱해 더한다."""
    group_count, _ = layout
    poly_count = shelf_poly_count(layout)
    if len(shelf) != group_count * poly_count * N or len(query) != group_count * CIPHERTEXT_BYTES:
        raise ValueError("서재나 질의의 길이가 다르다")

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
    """문서의 내적이 놓인 계수만 읽는다."""
    slots = range(SEARCH_DIM - 1, SEARCH_DIM * SEARCH_DOCS_PER_POLY, SEARCH_DIM)
    return decode_positions(response, key, layout, ((p, slots) for p in range(shelf_poly_count(layout))))


def decode_positions(response, key, layout, positions):
    """CRT로 합쳐 가운데 나머지를 취하고 읽을 계수만 반올림한다."""
    group_count, _ = layout
    poly_count = shelf_poly_count(layout)
    if len(response) != poly_count * CIPHERTEXT_BYTES:
        raise ValueError("응답의 길이가 다르다")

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
                raise ValueError("응답의 점수나 잡음이 복원 한도를 넘었다")
            values.append(score)
    return values
