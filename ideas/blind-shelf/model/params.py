"""blind-shelf의 매개변수. 다른 파일은 이 이름만 쓰고 숫자를 다시 적지 않는다."""

# 다항식 길이. 환은 Z_q[x] / (x^N + 1). spiral-rs의 params_from_json_obj가 쓰는 poly_len.
N = 2048

# 법 둘. spiral-rs의 params_from_json_obj가 쓰는 moduli. 둘 다 소수이고 q - 1이 2N으로 나뉜다.
Q1 = 268369921  # 2^28 - 2^16 + 1
Q2 = 249561089  # 2^21 * 119 + 1
MODULI = (Q1, Q2)

# 법마다 원시 2N제곱근 psi (psi^N = -1). 곱셈군의 가장 작은 생성원 g로 psi = g^((q-1)/2N)를 구했다
# (Q1: g = 23, Q2: g = 3). 시험이 psi^N = -1을 확인한다.
PSI = {Q1: 66294444, Q2: 30909463}
