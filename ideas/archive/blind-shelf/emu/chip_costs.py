"""실제로 겹쳐 도는 서재 훑기와 연산 수로 어림한 펼치기·접기 시간을 둔다."""
from params import MODULI, N

# 값, 표시, 출처. 한 짝은 두 법을 나란히 맡는다.
CHIP_CLOCK = (250_000_000, "추정", "Apporto Design Compiler, FreePDK45. 축약과 나비가 목표 4 ns에 여유 0.00으로 맞음. 배치·배선 없음. 흘림 변환과 맨 위 줄은 합성 미완료")
CHIP_SCAN = (1, "측정", "Icarus scan_lane. 법 두 줄이 바이트 한 개를 받고 변환과 두 암호문 줄의 곱·누산을 겹쳐 처리")
CHIP_TRANSFORM = (N, "측정", "Icarus ntt_stream과 intt_stream. 이어지는 다항식의 처리 간격")
CHIP_FOLD_MAC = (1, "어림", "펼치기·접기의 제어가 미구현이므로 법당 계수 곱·누산 한 건을 한 클록으로 둠")
CHIP_PAIR_W = (0.22, "어림", "결정 50. 합성한 나비 전력에 개수를 곱하고 메모리 셀 누설을 더함. 메모리 동적 전력과 배선 제외")
INVERSE_BUTTERFLIES = N.bit_length() - 1
INVERSE_BUTTERFLY_W = (6.42e-3, "추정", "Design Compiler FreePDK45 4 ns butterfly_gs의 동적 전력")
INVERSE_SCALE_W = (2.41e-3, "추정", "Design Compiler FreePDK45 4 ns reduce_q의 동적 전력. N^-1 곱의 축약에 적용")
RESIDUE_BITS = max(MODULI).bit_length()
INVERSE_TWIDDLE_BITS = (N - 1) * RESIDUE_BITS
INVERSE_DELAY_BITS = 2 * INVERSE_TWIDDLE_BITS
DFF_LEAK_W = (54.98e-9, "옮겨 적음", "FreePDK45 DFF 셀의 누설")
MUX2_LEAK_W = (18.55e-9, "옮겨 적음", "FreePDK45 MUX2 셀의 누설")
INVERSE_LANE_W = (INVERSE_BUTTERFLIES * INVERSE_BUTTERFLY_W[0] + INVERSE_SCALE_W[0]
                  + (INVERSE_DELAY_BITS + INVERSE_TWIDDLE_BITS) * (DFF_LEAK_W[0] + MUX2_LEAK_W[0]))
CHIP_REDUCED_PAIR_W = (
    CHIP_PAIR_W[0] + len(MODULI) * INVERSE_LANE_W,
    "어림",
    f"앞 변환·훑기 {CHIP_PAIR_W[0]} W + {len(MODULI)} × ({INVERSE_BUTTERFLIES} × {INVERSE_BUTTERFLY_W[0]} W "
    f"+ {INVERSE_SCALE_W[0]} W + ({INVERSE_DELAY_BITS} + {INVERSE_TWIDDLE_BITS}) × "
    f"({DFF_LEAK_W[0]} W + {MUX2_LEAK_W[0]} W)). 나비·축약은 Design Compiler FreePDK45 4 ns, 셀 누설은 옮겨 적음",
)
CHIP_PAIR_COUNTS = (
    (1, "가정", "법 두 줄의 최소 등급"),
    (2, "가정", "최소 등급의 두 배"),
    (18, "어림", "250 MHz에서 원본 초당 약 4 GiB인 저장 장치에 맞춤"),
)

# 센 값(count_fetch, e31f9d1): 384 MiB 조각 받기의 앞 변환, 뒤 변환, 곱·누산. 모두 법별 합계다.
# 어림: 줄인 검색에서는 이 펼치기·싸기를 고정하고 접기만 서재 크기에 비례해 환산한다.
SPIRAL_REFERENCE_BYTES = 384 << 20
SPIRAL_EXPAND_PACK = (14_678, 5_056, 57_647_104)
SPIRAL_FOLD = (20_832, 3_024, 85_327_872)


def chip_time_rates(pairs, reduced, *, instant=False):
    """요청당 고정 초와 원본 바이트당 초. 서재는 scan_lane의 겹친 처리 간격으로 잰다."""
    if instant:
        return 0, 0

    rate = CHIP_CLOCK[0] * pairs
    per_byte = CHIP_SCAN[0] / rate
    fixed = 0
    if reduced:
        # 두 법에 센 횟수를 짝 단위로 나누어 흘림 변환·계수 연산 사이클을 적용한다.
        def seconds(operations):
            forward, inverse, mac = operations
            cycles = (forward + inverse) * CHIP_TRANSFORM[0] + mac * CHIP_FOLD_MAC[0]
            return cycles / (rate * len(MODULI))

        fixed = seconds(SPIRAL_EXPAND_PACK)
        per_byte += seconds(SPIRAL_FOLD) / SPIRAL_REFERENCE_BYTES
    return fixed, per_byte
