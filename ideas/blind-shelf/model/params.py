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
