"""칩의 법별 연산 수를 한 쌍의 처리 단위로 바꾸어 주파수와 줄 수로 환산한다."""
from params import MODULI, N
from search import CIPHERTEXT_ROWS

# RTL의 벡터 시험과 합성에서 값을 얻는다. 사이클은 법 한 줄의 지속 처리 간격이다.
CHIP_FORWARD_CYCLES = None
CHIP_INVERSE_CYCLES = None
CHIP_MAC_CYCLES = None
CHIP_CLOCK_HZ = None
CHIP_LANE_PAIRS = None

# 어림: count_fetch가 센 384 MiB 받기의 앞 변환, 뒤 변환, 곱·누산. 각각 법별로 센 합계다.
# 검색의 줄인 질의와 접기는 미구현이라 펼치기·싸기는 고정, 접기는 이 서재 크기에서 선형 환산한다.
SPIRAL_REFERENCE_BYTES = 384 << 20
SPIRAL_EXPAND_PACK = (14_678, 5_056, 57_647_104)
SPIRAL_FOLD = (20_832, 3_024, 85_327_872)


def chip_time_rates(reduced, *, instant=False):
    """요청당 고정 초와 원본 바이트당 초. 우선 원본을 변환하고 두 암호문 줄에 누산한다."""
    if instant:
        return 0, 0
    cycles = (CHIP_FORWARD_CYCLES, CHIP_INVERSE_CYCLES, CHIP_MAC_CYCLES)
    if None in (*cycles, CHIP_CLOCK_HZ, CHIP_LANE_PAIRS):
        return None, None

    laws = len(MODULI)
    scan = (laws / N, 0, CIPHERTEXT_ROWS)
    rate = laws * CHIP_CLOCK_HZ * CHIP_LANE_PAIRS
    fixed = 0
    if reduced:
        fixed = sum(ops * cycle for ops, cycle in zip(SPIRAL_EXPAND_PACK, cycles)) / rate
        scan = tuple(a + b / SPIRAL_REFERENCE_BYTES for a, b in zip(scan, SPIRAL_FOLD))
    per_byte = sum(ops * cycle for ops, cycle in zip(scan, cycles)) / rate
    return fixed, per_byte
