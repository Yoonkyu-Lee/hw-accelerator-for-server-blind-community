"""Golden hex vectors and twiddles for intt_stream. Use ntt.inverse and the inverses of params.PSI.

intt_stream_head.hex: Q1, Q2, N, polynomials per modulus, N^-1 mod Q1, N^-1 mod Q2.
intt_stream_tw.hex: N entries per modulus in order, psi^-bitrev(k) mod q at k. Entry 0 is unused.
intt_stream.hex: N inputs in forward output order and N natural-order outputs per polynomial, in modulus order. Stream consecutive polynomials of a modulus.
"""
import random

import ntt
from params import MODULI, N, PSI

RANDOM_PER_MODULUS = 3  # Random polynomials per modulus.
SEED = 20261129  # Fixed seed for reproducibility.


def polys(q, rng):
    """Boundary cases (all zeros, first entry one, all q-1) and random cases. Interleave them to catch state from preceding polynomials.
    The last input is a forward output, to check that inverse restores its original coefficients."""
    first = [1] + [0] * (N - 1)
    rand = [[rng.randrange(q) for _ in range(N)] for _ in range(RANDOM_PER_MODULUS)]
    return [rand[0], [0] * N, rand[1], first, [q - 1] * N, ntt.forward(rand[2], q)]


rng = random.Random(SEED)
per_q = [polys(q, rng) for q in MODULI]
rows = [(*a, *ntt.inverse(a, q)) for q, ps in zip(MODULI, per_q) for a in ps]
tw = [pow(pow(PSI[q], -1, q), ntt.bitrev(k), q) for q in MODULI for k in range(N)]

for name, lines in (("intt_stream_head.hex", [(*MODULI, N, len(per_q[0]), *(pow(N, -1, q) for q in MODULI))]),
                    ("intt_stream_tw.hex", [(x,) for x in tw]), ("intt_stream.hex", rows)):
    with open(name, "w") as f:
        f.writelines(" ".join(f"{x:x}" for x in line) + "\n" for line in lines)
