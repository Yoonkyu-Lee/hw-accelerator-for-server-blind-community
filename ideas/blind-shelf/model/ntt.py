"""한 법에서의 음순환 변환(NTT, x^N + 1)과 그 역변환. 칩의 변환 모듈의 정답이다.

정답을 정하는 코드이고 빠르게 짠 것이 아니다. 상수 시간 실행 같은 부채널 방어는 하지 않는다.

앞 변환은 Cooley-Tukey 나비로 자연 순서 입력을 비트 뒤집은 순서로 낸다. 뒤 변환은 Gentleman-Sande 나비로
그 순서를 받아 자연 순서로 돌려준다. 그래서 두 변환 사이에 순서를 다시 섞는 단계가 없고, 변환한 두 다항식을
자리끼리 곱하면 음순환 곱이 된다. 나비를 쓰는 차례가 칩이 한 단씩 따라 할 차례다.
두 변환의 출력은 공개 구현 spiral-rs의 ntt_forward, ntt_inverse와 비트까지 같다(시험이 대조한다). spiral-rs는 나비 안에서
덜 줄인 값([0, 4q))을 들고 다니다 끝에 줄이고, 뒤 변환의 N^-1을 단마다 1/2로 나눠 곱한다. 여기서는 나비마다 완전히 줄인다.
"""
from params import N, PSI

LOG_N = N.bit_length() - 1


def bitrev(i):
    """LOG_N 비트 안에서 i의 비트를 뒤집는다."""
    return int(format(i, f"0{LOG_N}b")[::-1], 2)


def butterfly(u, v, w, q):
    """앞 변환의 나비 하나. 칩의 butterfly 모듈의 정답이다. 값은 모두 [0, q)."""
    t = v * w % q
    return (u + t) % q, (u - t) % q


def butterfly_gs(u, v, w, q):
    """뒤 변환의 Gentleman-Sande 나비 하나. 칩의 butterfly_gs 모듈의 정답이다."""
    return (u + v) % q, (u - v) * w % q


def forward(a, q):
    """자연 순서 계수 a(길이 N, 값은 [0, q))를 비트 뒤집은 순서의 값으로 바꾼다."""
    psi = PSI[q]
    a = list(a)
    m, t = 1, N
    while m < N:  # 단마다 블록 m개, 블록 안의 나비 간격 t
        t //= 2
        for i in range(m):
            w = pow(psi, bitrev(m + i), q)  # 이 블록의 회전 인자
            for j in range(2 * i * t, 2 * i * t + t):
                a[j], a[j + t] = butterfly(a[j], a[j + t], w, q)
        m *= 2
    return a


def inverse(a, q):
    """forward의 역. 비트 뒤집은 순서의 값을 자연 순서 계수로 돌려준다."""
    psi_inv = pow(PSI[q], -1, q)
    a = list(a)
    m, t = N, 1
    while m > 1:
        h = m // 2
        for i in range(h):
            w = pow(psi_inv, bitrev(h + i), q)
            for j in range(2 * i * t, 2 * i * t + t):
                a[j], a[j + t] = butterfly_gs(a[j], a[j + t], w, q)
        t *= 2
        m = h
    n_inv = pow(N, -1, q)
    return [x * n_inv % q for x in a]
