"""동네 모형이 쓰는 장치별 문서당 처리 시간과 패키지 전력 가정."""
from params import N, SEARCH_DOCS_PER_POLY, TOWN_DOCS

# Intel 185H 사양의 Processor Base Power를 같은 패키지의 가정값으로 대입한다.
PACKAGE_W = (45, "어림", "Intel Core Ultra 9 185H 제품 사양의 기본 전력")
BASELINE_SOURCE = "측정 87ac330의 AVX2 검색 기준선, Core Ultra 9 185H, 데모 서재 중앙값"
BASELINE_DOCS = TOWN_DOCS[0]
ALL_S = 0.0039751
SINGLE_S = 0.0095487
GPU_BYTES_PER_S = 2.6 * (1 << 30)

# 이름, 문서당 초, 시간의 표시와 출처, 전력 근거.
COSTS = (
    ("CPU 전체", ALL_S / BASELINE_DOCS, BASELINE_SOURCE, PACKAGE_W),
    ("CPU 한 코어", SINGLE_S / BASELINE_DOCS, BASELINE_SOURCE, PACKAGE_W),
    ("내장 GPU", N / SEARCH_DOCS_PER_POLY / GPU_BYTES_PER_S,
     "추정: 의도.md의 Intel Arc 원본 서재 입출력 포함 처리량에서 환산", PACKAGE_W),
    ("칩", None, "미정: 전체 RTL 사이클과 합성 주파수 대기", (None, "미정", "전력 미측정")),
)
