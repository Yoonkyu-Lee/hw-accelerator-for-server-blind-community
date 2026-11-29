"""blind-shelf의 매개변수. 다른 파일은 이 이름만 쓰고 숫자를 다시 적지 않는다."""

# 다항식 길이. 환은 Z_q[x] / (x^N + 1). spiral-rs의 params_from_json_obj가 쓰는 poly_len.
N = 2048

# 법 둘. spiral-rs의 params_from_json_obj가 쓰는 moduli. 둘 다 소수이고 q - 1이 2N으로 나뉜다.
Q1 = 268369921  # 2^28 - 2^16 + 1
Q2 = 249561089  # 2^21 * 119 + 1
MODULI = (Q1, Q2)

# 법마다 원시 2N제곱근 psi (psi^N = -1). spiral-rs의 build_ntt_tables가 get_minimal_primitive_root(2N, q)로 고르는
# 값, 곧 원시 2N제곱근 가운데 가장 작은 수다. 시험이 psi^N = -1과 가장 작음을 확인한다.
PSI = {Q1: 66687, Q2: 158221}

# 질의 하나가 누산기 하나에 쌓는 곱의 수. 서재의 첫 차원 2^nu_1이다. bench의 params_from_json이 nu_1 = 9를 쓴다.
DIM0 = 2**9

# multilingual-e5-small의 출력 차원과 숨긴찾기 견적의 양자화 폭.
SEARCH_DIM = 384
SEARCH_VALUE_BITS = 4
# 내적 위치가 겹치지 않는 다항식의 문서 수.
SEARCH_DOCS_PER_POLY = N // SEARCH_DIM
# 결정의 두 검색 구성. 둘 다 같은 서재를 쓰며 받기의 DIM0과 독립이다.
SEARCH_GROUPS = 16
SEARCH_DOCS_PER_GROUP = 160
SEARCH_LAYOUT = (SEARCH_GROUPS, SEARCH_DOCS_PER_GROUP)
SEARCH_COMPARISON_LAYOUT = (64, 40)
# 묶음 배치가 재현되도록 시드와 갱신 횟수를 고정한다.
SEARCH_CLUSTER_SEED = 20261128
SEARCH_CLUSTER_PASSES = 4
# 숨긴찾기 견적의 평문 법. 내적의 최댓값과 잡음 여유를 시험에서 대조한다.
SEARCH_PLAINTEXT_MOD = 2**17
# 계산한 잡음 상한을 지키기 위해 두 비트 개수의 차로 오차를 만든다.
SEARCH_NOISE_RADIUS = 32

# 과제의 동네 규모와 배치 재현용 시드.
TOWN_SIZES = (2, 8, 1024)
TOWN_SEED = 20261128
# 지휘가 가정함. 하루에 박스마다 올리는 글과 검색하는 횟수.
TOWN_POSTS_PER_DAY = 2
TOWN_SEARCHES_PER_DAY = 2
# 동네 모형의 연결 밀도, 동시 접속 구간, 검색 마감.
TOWN_TARGET_DEGREE = 6
TOWN_DAY_S = 86_400
TOWN_BURST_S = 30
TOWN_DEADLINE_S = 60
# 동네 모형의 서재 크기와 상·하향 bit/s. 가장 느린 집에 가장 큰 서재를 둔다.
TOWN_DOCS = (2560, 3840, 5120)
TOWN_UP_BPS = (1_000_000, 5_000_000, 20_000_000)
TOWN_DOWN_BPS = (10_000_000, 50_000_000, 100_000_000)
TOWN_SLOW_UP_BPS = 128_000
# 모형에서 하루에 전송할 수 있는 상·하향 바이트와 가져오는 제목 조각 크기.
TOWN_DAILY_WIRE = (256 << 20, 512 << 20)
TOWN_FRAGMENT_BYTES = 16

# 지휘가 정한 쓸모지도 입력. 동네의 이웃 배치와 하향 속도는 그대로 쓴다.
MAP_SIZES = TOWN_SIZES[1:]
MAP_DOCS = (SEARCH_GROUPS * SEARCH_DOCS_PER_GROUP, 100_000, 1_000_000)
MAP_UP_BPS = (TOWN_SLOW_UP_BPS, TOWN_UP_BPS[0], 10_000_000, 100_000_000)
MAP_SEARCHES = (TOWN_SEARCHES_PER_DAY, 20, 200)
