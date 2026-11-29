"""변환의 정답 시험: 역변환이 되돌리고, 변환으로 한 곱이 교과서식 음순환 곱과 같다. 두 법 모두."""
import random
import unittest

from ntt import forward, inverse
from params import MODULI, N, PSI


def schoolbook(a, b, q):
    """x^N + 1로 나눈 나머지 곱을 이중 반복문으로 바로 구한다. x^N = -1이므로 넘친 항은 빼서 접는다."""
    c = [0] * N
    for i in range(N):
        for j in range(N):
            k = i + j
            if k < N:
                c[k] += a[i] * b[j]
            else:
                c[k - N] -= a[i] * b[j]
    return [x % q for x in c]


def edges(q):
    one_hot = [0] * N
    one_hot[N - 1] = 1  # 가장 높은 차수 한 칸: x^(N-1)
    return {"전부 0": [0] * N, "전부 1": [1] * N, "전부 q-1": [q - 1] * N, "한 칸만 1": one_hot}


class NttTest(unittest.TestCase):
    def test_psi_is_primitive_2n_th_root(self):
        # psi^N = -1이면 psi의 차수는 2N을 나누되 N은 나누지 않으므로 정확히 2N이다.
        for q in MODULI:
            self.assertEqual(pow(PSI[q], N, q), q - 1)

    def test_inverse_undoes_forward(self):
        rnd = random.Random(2048)
        for q in MODULI:
            cases = {**edges(q), "무작위": [rnd.randrange(q) for _ in range(N)]}
            for name, a in cases.items():
                with self.subTest(q=q, case=name):
                    self.assertEqual(inverse(forward(a, q), q), a)

    def test_pointwise_product_is_negacyclic_product(self):
        rnd = random.Random(4096)
        for q in MODULI:
            with self.subTest(q=q):
                a = [rnd.randrange(q) for _ in range(N)]
                b = [rnd.randrange(q) for _ in range(N)]
                fa, fb = forward(a, q), forward(b, q)
                c = inverse([x * y % q for x, y in zip(fa, fb)], q)
                self.assertEqual(c, schoolbook(a, b, q))


if __name__ == "__main__":
    unittest.main()
