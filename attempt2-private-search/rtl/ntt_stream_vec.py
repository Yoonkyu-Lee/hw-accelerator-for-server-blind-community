"""Golden hex vectors and twiddles for ntt_stream. Use ntt.forward and params.PSI.

ntt_stream_head.hex: Q1, Q2, N, polynomials per modulus.
ntt_stream_tw.hex: N entries per modulus in order, psi^bitrev(k) mod q at k. Entry 0 is unused.
ntt_stream.hex: N inputs and N outputs per polynomial, in modulus order. Stream consecutive polynomials without gaps.
"""
import random

import ntt
from params import MODULI, N, PSI

RANDOM_PER_MODULUS = 3  # Random polynomials per modulus.
SEED = 20261128  # Fixed seed for reproducibility.


def polys(q, rng):
    """Interleave boundary cases (all zeros, first entry one, all q-1) and random cases to catch state from preceding polynomials."""
    first = [1] + [0] * (N - 1)
    rand = [[rng.randrange(q) for _ in range(N)] for _ in range(RANDOM_PER_MODULUS)]
    return [rand[0], [0] * N, rand[1], first, [q - 1] * N] + rand[2:]


rng = random.Random(SEED)
per_q = [polys(q, rng) for q in MODULI]
rows = [(*a, *ntt.forward(a, q)) for q, ps in zip(MODULI, per_q) for a in ps]
tw = [pow(PSI[q], ntt.bitrev(k), q) for q in MODULI for k in range(N)]

for name, lines in (("ntt_stream_head.hex", [(*MODULI, N, len(per_q[0]))]), ("ntt_stream_tw.hex", [(x,) for x in tw]),
                    ("ntt_stream.hex", rows)):
    with open(name, "w") as f:
        f.writelines(" ".join(f"{x:x}" for x in line) + "\n" for line in lines)
