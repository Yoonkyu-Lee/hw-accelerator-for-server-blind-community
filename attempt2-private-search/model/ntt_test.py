"""Check both moduli against the published NTT bit for bit, test inversion, and compare with textbook negacyclic multiplication.

Golden outputs are from spiral-rs (github.com/blyssprivacy/sdk, rev fdb7206517c249603b0c91b65f1f29f95272107c),
ntt::ntt_forward and ntt::ntt_inverse. An untracked Rust program put the same input as spiral_inputs into one modulus slot,
called both functions, and hashed the N outputs as concatenated 8-byte little-endian values with SHA-256.
The golden outputs use the default build without AVX2. A target-cpu=native (AVX2) build can emit q for zero in the forward transform
(2047 of 2048 slots for all-zero input), which agrees after reduction mod q. Other inputs and the inverse agreed across builds.
"""
import hashlib
import random
import unittest

from ntt import butterfly, butterfly_gs, forward, inverse
from params import MODULI, N, PSI, Q1, Q2


def schoolbook(a, b, q):
    """Compute the product mod x^N + 1 directly with nested loops. Subtract wrapped terms because x^N = -1."""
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
    one_hot[N - 1] = 1  # Only the highest-degree term x^(N-1).
    return {"all zeros": [0] * N, "all ones": [1] * N, "all q-1": [q - 1] * N, "one nonzero": one_hot}


def splitmix64(seed, q):
    """Use the temporary program's PRNG. Reduce N splitmix64 outputs mod q."""
    out, s = [], seed
    for _ in range(N):
        s = (s + 0x9E3779B97F4A7C15) % 2**64
        z = (s ^ s >> 30) * 0xBF58476D1CE4E5B9 % 2**64
        z = (z ^ z >> 27) * 0x94D049BB133111EB % 2**64
        out.append((z ^ z >> 31) % q)
    return out


def spiral_inputs(q):
    return {"all zeros": [0] * N, "first entry one": [1] + [0] * (N - 1), "all q-1": [q - 1] * N,
            "random 1": splitmix64(1, q), "random 2": splitmix64(2, q)}


def digest(vals):
    return hashlib.sha256(b"".join(v.to_bytes(8, "little") for v in vals)).hexdigest()


# (transform, modulus, input) -> (SHA-256 of spiral-rs output, first 8 entries).
SPIRAL = {
    ("forward", Q1, "all zeros"): ("4fe7b59af6de3b665b67788cc2f99892ab827efae3a467342b3bb4e3bc8e5bfe", (0, 0, 0, 0, 0, 0, 0, 0)),
    ("inverse", Q1, "all zeros"): ("4fe7b59af6de3b665b67788cc2f99892ab827efae3a467342b3bb4e3bc8e5bfe", (0, 0, 0, 0, 0, 0, 0, 0)),
    ("forward", Q1, "first entry one"): ("3ff6c238a98ca6a7da11b2e65354523857170384301c95ae445e24514d8fc904", (1, 1, 1, 1, 1, 1, 1, 1)),
    ("inverse", Q1, "first entry one"): ("5f723abb6390be781bdcaa8d85026acad4dedb59f96a65fa011f039898bb9d5f", (268238881, 104527722, 19366602, 129603561, 90512956, 17515204, 59781557, 157376009)),
    ("forward", Q1, "all q-1"): ("fb6e137b53c40472028de579ded79420705d2f69d43ec2f24f57814118400691", (128739972, 108695291, 223417252, 139566266, 157702450, 104487067, 134283332, 171199125)),
    ("inverse", Q1, "all q-1"): ("8d2c1de9c6f131aa7b1888a56b6aa2b039995cecb3787dddeb966f649c873c91", (268369920, 0, 0, 0, 0, 0, 0, 0)),
    ("forward", Q1, "random 1"): ("9f064f10da1252102881f6e72c5c7da67fa6868fd4055f5fa022319ce3195d9d", (64047430, 73706323, 118437756, 148474157, 26617135, 25880686, 202197549, 254397522)),
    ("inverse", Q1, "random 1"): ("69fb15a61b1d845ea441b2f68117563e667c7ce91fdc64d580676d039d322ddd", (39053498, 207580343, 114717159, 221985897, 260696285, 254437758, 73285661, 238469880)),
    ("forward", Q1, "random 2"): ("fd8195bc96bf6062bcee4a99e9946e34fa7cbad5620d33693d941c4f26958767", (256591164, 52826654, 179171715, 3818683, 170813307, 16418122, 65705225, 84408353)),
    ("inverse", Q1, "random 2"): ("af8b2561f79f67323aa62b07877612e4c82b32c17c73329f91a3b6490b5e12cb", (232700686, 111876334, 90020883, 94431355, 212847779, 145631845, 75003753, 202434945)),
    ("forward", Q2, "all zeros"): ("4fe7b59af6de3b665b67788cc2f99892ab827efae3a467342b3bb4e3bc8e5bfe", (0, 0, 0, 0, 0, 0, 0, 0)),
    ("inverse", Q2, "all zeros"): ("4fe7b59af6de3b665b67788cc2f99892ab827efae3a467342b3bb4e3bc8e5bfe", (0, 0, 0, 0, 0, 0, 0, 0)),
    ("forward", Q2, "first entry one"): ("3ff6c238a98ca6a7da11b2e65354523857170384301c95ae445e24514d8fc904", (1, 1, 1, 1, 1, 1, 1, 1)),
    ("inverse", Q2, "first entry one"): ("ea7c32f14b159d5b7a4a06786c1f10d27304df37935b5f4f031e14dfd2588137", (249439233, 200008809, 12952428, 185590844, 194834880, 64522034, 27598327, 53503576)),
    ("forward", Q2, "all q-1"): ("18a66f5bea7f5c60d5b8e7ec4dcb6a5f99afd9d10e97eab5ad899389e7e96aeb", (19877189, 209233082, 27687913, 208546387, 163370137, 151263983, 12985075, 29486185)),
    ("inverse", Q2, "all q-1"): ("aa11f891cf0e6ea1f862a7ccc38b8690c68b465b2a688a879d07b57995285ff0", (249561088, 0, 0, 0, 0, 0, 0, 0)),
    ("forward", Q2, "random 1"): ("8174f18128ea65911a1fed43dc5e6e07541a1582b7a23eed322f79993fe8ef5e", (238284941, 172696924, 2183051, 153505395, 59168356, 163920934, 61724969, 168480861)),
    ("inverse", Q2, "random 1"): ("391fa33125e7fe6df75bf4250ec95bf8215c68f668cec5f783c6ade0286bcf72", (32335512, 43219148, 9824675, 95833876, 54774468, 135173853, 187311070, 43249863)),
    ("forward", Q2, "random 2"): ("a8c3e114e61fb20a0092f5ace32ff9b870320b211d3b7f2b36e0e5b13782ced6", (35432247, 243374550, 91460117, 227388841, 211582814, 54228994, 84207312, 188829709)),
    ("inverse", Q2, "random 2"): ("f8c826ad03d968690826176df01820a107c937f94ce85c1d8c700c4ce4922c52", (173685616, 185067836, 26523850, 70316277, 22169559, 187471358, 175128145, 77245741)),
}


class NttTest(unittest.TestCase):
    def test_gentleman_sande_undoes_one_butterfly_before_normalization(self):
        for q in MODULI:
            w = PSI[q]
            w_inv = pow(w, -1, q)
            for u, v in ((0, 0), (0, q - 1), (q - 1, 1), (q - 1, q - 1)):
                with self.subTest(q=q, u=u, v=v):
                    a, b = butterfly(u, v, w, q)
                    self.assertEqual(butterfly_gs(a, b, w_inv, q), (2 * u % q, 2 * v % q))

    def test_psi_is_primitive_2n_th_root(self):
        # psi^N = -1, so its order divides 2N but not N. The order is exactly 2N.
        for q in MODULI:
            self.assertEqual(pow(PSI[q], N, q), q - 1)

    def test_psi_is_smallest_primitive_2n_th_root(self):
        # The primitive 2N-th roots are the N odd powers of psi. spiral-rs uses the smallest.
        for q in MODULI:
            self.assertEqual(min(pow(PSI[q], 2 * k + 1, q) for k in range(N)), PSI[q])

    def test_matches_spiral_rs(self):
        transforms = {"forward": forward, "inverse": inverse}
        for (name, q, case), (sha, head) in SPIRAL.items():
            with self.subTest(transform=name, q=q, case=case):
                out = transforms[name](spiral_inputs(q)[case], q)
                self.assertEqual(tuple(out[:8]), head)
                self.assertEqual(digest(out), sha)

    def test_inverse_undoes_forward(self):
        rnd = random.Random(2048)
        for q in MODULI:
            cases = {**edges(q), "random": [rnd.randrange(q) for _ in range(N)]}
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
