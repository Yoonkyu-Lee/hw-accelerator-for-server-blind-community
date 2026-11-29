"""곱하고 더하기의 정답 시험: 경계값, 더할 때마다 줄여도 한 번에 줄인 값과 같음, 공개 구현의 출력과 같음. 두 법 모두.

대조 값의 출처: spiral-rs(github.com/blyssprivacy/sdk, rev fdb7206517c249603b0c91b65f1f29f95272107c)의
server::multiply_reg_by_database. 추적하지 않는 임시 Rust 프로그램이 SPIRAL의 값 식으로 서재와 질의를 채워 그 함수를 부르고,
출력 전체를 칸마다 8바이트 little-endian으로 이어 SHA-256을 냈다. AVX2를 켠 빌드와 끈 빌드가 같았다.
"""
import hashlib
import random
import unittest
from functools import reduce

from params import DIM0, MODULI, N, Q1, Q2
from scan import mul_add

ROWS = 2  # 질의 암호문의 줄 수. 서재 값 하나가 줄마다 한 번씩 곱해진다.


def spiral_multiply(db, v, dim0, num_per):
    """multiply_reg_by_database의 배치를 따라 mul_add로 누산한다.

    db[(z * num_per + i) * dim0 + j]와 v[(z * dim0 + j) * ROWS + r]는 (법 Q1 값, 법 Q2 값)의 쌍이다. 공개 구현은 이 쌍을
    u64 하나의 아래 32비트와 위 32비트에 담는다. 출력은 i마다 (줄 r, 법, 계수 z) 순서로 이어 붙인다."""
    out = [0] * (num_per * ROWS * len(MODULI) * N)
    for z in range(N):
        for i in range(num_per):
            for r in range(ROWS):
                for n, q in enumerate(MODULI):
                    acc = 0
                    for j in range(dim0):
                        acc = mul_add(acc, v[(z * dim0 + j) * ROWS + r][n], db[(z * num_per + i) * dim0 + j][n], q)
                    out[((i * ROWS + r) * len(MODULI) + n) * N + z] = acc
    return out


def by_index(k, c):
    x = k * 2654435761 + c
    return x % Q1, x % Q2


def top(k, c):
    return Q1 - 1, Q2 - 1


# 경우 -> (dim0, num_per, 값 식, spiral-rs 출력의 SHA-256, 앞 8칸). 값 식은 자리 번호 k와 c(서재 1, 질의 2)를 받는다.
SPIRAL = {
    "자리 번호 값": (4, 2, by_index, "87ea0fd8b12cf9a1c4e744047534c61b71c98dd8d03b2aa9d8b7bada62132c54",
                 (31869482, 120004184, 138195430, 86443220, 233117475, 41478353, 48265696, 253479504)),
    "전부 q-1": (DIM0, 1, top, "214b218e930bd0d8af29ff9532760189537bd0a7fa730199c1aa6f3ad55e0614",
               (512, 512, 512, 512, 512, 512, 512, 512)),
}


class ScanTest(unittest.TestCase):
    def test_edges(self):
        for q in MODULI:
            with self.subTest(q=q):
                self.assertEqual(mul_add(0, 0, 0, q), 0)
                self.assertEqual(mul_add(0, 1, 1, q), 1)
                self.assertEqual(mul_add(1, 0, q - 1, q), 1)
                self.assertEqual(mul_add(0, q - 1, q - 1, q), 1)  # (-1)(-1)
                self.assertEqual(mul_add(q - 1, 1, 1, q), 0)  # 누산이 법을 넘는다
                self.assertEqual(mul_add(q - 1, q - 1, q - 1, q), 0)

    def test_reducing_each_step_equals_reducing_once(self):
        # 공개 구현은 DIM0개의 곱을 줄이지 않고 쌓는다. 가장 큰 합은 65비트라서 64비트 누산기로는 넘친다.
        rnd = random.Random(DIM0)
        for q in MODULI:
            with self.subTest(q=q):
                self.assertEqual((DIM0 * (q - 1) ** 2).bit_length(), 65)
                for pairs in ([(q - 1, q - 1)] * DIM0, [(rnd.randrange(q), rnd.randrange(q)) for _ in range(DIM0)]):
                    once = sum(a * b for a, b in pairs) % q
                    self.assertEqual(reduce(lambda acc, ab: mul_add(acc, *ab, q), pairs, 0), once)

    def test_matches_spiral_rs(self):
        for name, (dim0, num_per, value, sha, head) in SPIRAL.items():
            with self.subTest(case=name):
                db = [value(k, 1) for k in range(N * num_per * dim0)]
                v = [value(k, 2) for k in range(N * dim0 * ROWS)]
                out = spiral_multiply(db, v, dim0, num_per)
                self.assertEqual(tuple(out[:8]), head)
                self.assertEqual(hashlib.sha256(b"".join(x.to_bytes(8, "little") for x in out)).hexdigest(), sha)


if __name__ == "__main__":
    unittest.main()
