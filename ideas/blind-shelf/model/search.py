"""숨긴 검색의 정답. 서재는 [묶음][자연 순서 계수]의 부호 있는 바이트다.

질의는 [묶음][법][암호문 줄 a, b][비트 뒤집힌 계수], 응답은 묶음 축을 뺀 같은 순서다.
질의와 응답의 한 칸은 little-endian uint32, 법의 순서는 params.MODULI다.
칩의 정답은 byte_residue와 scan_shelf다. 정답 모델은 부채널 방어와 암호문 인증을 하지 않는다.
"""
from math import prod, sqrt
from random import SystemRandom
from struct import Struct

from ntt import forward, inverse
from params import (
    MODULI, N, Q1, Q2, SEARCH_DIM, SEARCH_DOCS_PER_GROUP, SEARCH_GROUPS,
    SEARCH_NOISE_RADIUS, SEARCH_PLAINTEXT_MOD, SEARCH_VALUE_BITS,
)
from scan import mul_add

VALUE_LIMIT = 1 << (SEARCH_VALUE_BITS - 1)
SCORE_LIMIT = SEARCH_DIM * VALUE_LIMIT**2
Q = prod(MODULI)
DELTA = Q // SEARCH_PLAINTEXT_MOD
Q1_INVERSE = pow(Q1, -1, Q2)
ROW = Struct(f"<{N}I")
RESPONSE_BYTES = len(MODULI) * 2 * ROW.size
SYSTEM_RANDOM = SystemRandom()


def quantize(vector):
    """정규화한 벡터를 검색 점수에 쓰는 부호 있는 정수로 줄인다."""
    scale = 2 * sqrt(SEARCH_DIM)
    return tuple(max(-VALUE_LIMIT, min(VALUE_LIMIT - 1, round(scale * value))) for value in vector)


def pack_group(vectors):
    """문서마다 차원 순서를 뒤집어 붙인다. 빈 자리는 계수 영으로 채운다."""
    return bytes(x & 0xFF for vector in vectors for x in reversed(vector)).ljust(N, b"\0")


def byte_residue(value, q):
    """spiral-rs와 같은 부호 매핑. 바이트 가운데 값까지는 양수로 둔다."""
    return value if value <= 128 else q - (256 - value)


def noise_bound(radius):
    """선택과 무관하게 모든 묶음의 오차가 같은 방향으로 쌓일 때의 상한."""
    return SEARCH_GROUPS * SEARCH_DOCS_PER_GROUP * SEARCH_DIM * VALUE_LIMIT * radius


def new_key(rng=SYSTEM_RANDOM):
    """읽는 박스에만 두는 삼진 다항식."""
    return tuple(rng.randrange(-1, 2) for _ in range(N))


def encode_query(vector, selected_group, key, rng=SYSTEM_RANDOM):
    """고른 묶음에는 질의 벡터, 다른 묶음에는 영을 암호화한다."""
    if SCORE_LIMIT >= SEARCH_PLAINTEXT_MOD // 2 or 2 * noise_bound(SEARCH_NOISE_RADIUS) >= DELTA:
        raise ValueError("점수 또는 잡음이 평문 복원 한도를 넘는다")
    if not 0 <= selected_group < SEARCH_GROUPS:
        raise ValueError("검색 묶음 번호가 범위를 벗어났다")

    key_ntt = [forward([x % q for x in key], q) for q in MODULI]
    message = [DELTA * x for x in vector] + [0] * (N - SEARCH_DIM)
    wire = bytearray()
    for group in range(SEARCH_GROUPS):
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


def scan_shelf(shelf, query):
    """묶음과 법마다 한 번 변환하고 두 암호문 줄에 같은 서재 값을 곱해 더한다."""
    if len(shelf) != SEARCH_GROUPS * N or len(query) != SEARCH_GROUPS * RESPONSE_BYTES:
        raise ValueError("서재나 질의의 길이가 다르다")

    sums = [[0] * N for _ in range(len(MODULI) * 2)]
    offset = 0
    for group in range(SEARCH_GROUPS):
        packed = shelf[group * N:(group + 1) * N]
        for i, q in enumerate(MODULI):
            transformed = forward([byte_residue(x, q) for x in packed], q)
            for r in range(2):
                row = _read_row(query, offset, q)
                acc = sums[2 * i + r]
                sums[2 * i + r] = [mul_add(s, a, b, q) for s, a, b in zip(acc, row, transformed)]
                offset += ROW.size
    return b"".join(ROW.pack(*row) for row in sums)


def decode_scores(response, key):
    """CRT로 합쳐 가운데 나머지를 취한 뒤 점수가 든 자리만 반올림한다."""
    if len(response) != RESPONSE_BYTES:
        raise ValueError("응답의 길이가 다르다")

    residues = []
    for i, q in enumerate(MODULI):
        a = _read_row(response, (2 * i) * ROW.size, q)
        b = _read_row(response, (2 * i + 1) * ROW.size, q)
        secret = forward([x % q for x in key], q)
        residues.append(inverse([(y - x * s) % q for x, y, s in zip(a, b, secret)], q))

    bound = noise_bound(SEARCH_NOISE_RADIUS)
    scores = []
    for end in range(SEARCH_DIM - 1, SEARCH_DIM * SEARCH_DOCS_PER_GROUP, SEARCH_DIM):
        lo, hi = residues[0][end], residues[1][end]
        value = lo + Q1 * ((hi - lo) * Q1_INVERSE % Q2)
        if value > Q // 2:
            value -= Q
        score = (value + DELTA // 2) // DELTA
        if abs(score) > SCORE_LIMIT or abs(value - score * DELTA) > bound:
            raise ValueError("응답의 점수나 잡음이 복원 한도를 넘었다")
        scores.append(score)
    return scores
