"""쓸모지도의 통신 비용과 칩 안팎 처리 시간을 출처와 함께 둔다."""
from chip_costs import CHIP_PAIR_COUNTS, chip_time_rates
from params import MAP_DOCS, N, SEARCH_DIM
from search import shelf_poly_count
from town_costs import COSTS, GPU_BYTES_PER_S
from town_wire import layout_for

DIRECT, REDUCED, COPY, HINT = range(4)
CPU_ALL, CPU_SINGLE, GPU = range(3)
DEVICES = tuple((name, 0) for name, *_ in COSTS[:GPU + 1]) + tuple(
    (f"칩 {pairs}짝", pairs) for pairs, _, _ in CHIP_PAIR_COUNTS)
GIB = 1 << 30
KIB = 1 << 10

# 이름, 표의 기호, 첫 상향, 첫 하향, 질의, 응답, 출처. 가변 길이는 함수에서 구한다.
PROTOCOLS = (
    ("줄이지 않은 질의", "원", 0, 0, None, None,
     "측정: model/search.py가 만든 암호문 길이. 추정: 응답 다항식 개수로 크기 환산"),
    ("줄인 질의", "줄", 1_700_000, 0, 16_000, 86_000,
     "측정: INTENT.md의 spiral-rs 조각 받기. 추정: 미구현 검색의 통신에 같은 크기를 대입"),
    ("통째로 받기", "복", 0, None, 0, 0,
     "어림: 첫 원본 검색 서재 전체와 그 뒤에 추가된 벡터. 내주는 쪽 연산은 구조상 없음"),
    ("SimplePIR", "힌", 0, 216_160 * KIB, 64 * KIB, 211 * KIB,
     "같은 노트북에서 한 번 돌린 예비 측정, 원본은 저장소 밖. 1 GiB·32 KiB 구성. 추정: 힌트만 서재 크기로 환산"),
)


def shelf_bytes(documents):
    layout = layout_for(documents)
    return layout[0] * shelf_poly_count(layout) * N


def wire_profile(method, documents, template_sizes):
    _, _, setup_up, setup_down, query, reply, _ = PROTOCOLS[method]
    size = shelf_bytes(documents)
    if method == DIRECT:
        query, ciphertext = template_sizes
        groups, _ = layout_for(documents)
        reply = size // (groups * N) * ciphertext
    elif method == COPY:
        setup_down = size
    elif method == HINT:
        setup_down = (setup_down * size + GIB - 1) // GIB
    return setup_up, setup_down, query, reply


def copy_delta(known_docs, documents):
    return (documents - known_docs) * SEARCH_DIM


# 측정 87ac330의 가장 큰 서재 중앙값. 고정 질의 받기, 응답 싸기, 원본 읽기, 변환·곱·누산.
SEARCH_ANCHOR = MAP_DOCS[-1]
ALL = (0.0003437, 0.0736876, 0.1456601, 0.5377213)
SINGLE = (0.0005659, 0.0787738, 0.1604195, 3.3979979)
# INTENT.md의 조각 받기 단계별 측정, 한 코어·원본 서재 1 GiB.
SPIRAL_EXPAND_S, SPIRAL_FOLD_S, SPIRAL_PACK_S = 0.50, 1.19, 0.004
# 추정: count_fetch의 384 MiB 받기, 단계별로 따로 잰 펼치기·접기·싸기의 칩 대상 시간 비율.
SPIRAL_SINGLE_SHARE = (0.4986, 0.6573, 0.4074)
SPIRAL_ALL_SHARE = (0.1836, 0.6492, 0.2118)
SIMPLE_ONLINE_S = 0.07  # 같은 노트북에서 한 번 돌린 예비 측정, 원본은 저장소 밖. 한 코어·메모리 1 GiB.


def cost_profile(method, device, *, instant=False):
    """고정 호스트 초, GiB당 호스트·읽기·칩 대상 초, 고정 칩 대상 초와 출처를 준다."""
    _, pairs = DEVICES[device]
    if method == COPY:
        return (0, 0, 0, 0, 0, "어림: 복사본으로 찾아 내주는 쪽은 전송만 함")
    if method == HINT:
        return (0, SIMPLE_ONLINE_S, 0, 0, 0,
                "같은 노트북에서 한 번 돌린 예비 측정, 원본은 저장소 밖. 단일 코어 온라인 처리. 힌트 전처리 시간 미측정")

    factor = GIB / shelf_bytes(SEARCH_ANCHOR)
    fixed, pack, read, kernel = SINGLE if device == CPU_SINGLE else ALL
    pack, read, kernel = (stage * factor for stage in (pack, read, kernel))
    chip_fixed = 0
    source = "측정에서 환산: 87ac330, 가장 큰 검색 서재의 질의·읽기·훑기·응답 단계"
    if device == GPU:
        kernel = GIB / GPU_BYTES_PER_S
        source = "추정: INTENT.md의 Intel Arc 처리량과 CPU 전체의 검색 호스트 비용"
    elif pairs:
        chip_fixed, chip_byte = chip_time_rates(pairs, method == REDUCED, instant=instant)
        kernel = chip_byte * GIB
        source = "추정: CPU 전체의 호스트 비용과 scan_lane의 바이트당 처리 간격, 목표 주파수·짝 수로 환산"
    if method == REDUCED:
        expand, fold, pack_share = SPIRAL_SINGLE_SHARE if device == CPU_SINGLE else SPIRAL_ALL_SHARE
        fixed_target = SPIRAL_EXPAND_S * expand + SPIRAL_PACK_S * pack_share
        fold_target = SPIRAL_FOLD_S * fold
        fixed += SPIRAL_EXPAND_S + SPIRAL_PACK_S - fixed_target
        pack = SPIRAL_FOLD_S - fold_target
        if not pairs:
            chip_fixed = fixed_target
            kernel += fold_target
        else:
            source += ". 펼치기·싸기·접기의 칩 시간은 미구현 제어의 연산 횟수 × 사이클로 옮긴 추정"
        source += ". 추정: 받기의 펼치기·접기·싸기를 더하고, count_fetch의 단계별 비율로 칩 안팎을 가름"
    return fixed, pack, read, kernel, chip_fixed, source
