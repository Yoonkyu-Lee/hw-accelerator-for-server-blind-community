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
