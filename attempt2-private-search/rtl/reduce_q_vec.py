"""Golden hex vectors for reduce_q. The model has no reduction function, so compute x % q directly.

reduce_q_head.hex: Q1, Q2, MU (floor(2^56 / Q2)), and vector count.
reduce_q.hex: one vector per line, modulus selector in MODULI order, x, x % q.
"""
import random

from params import MODULI, Q2

RANDOM_PER_MODULUS = 2000  # Random vectors per modulus.
SEED = 20261128  # Fixed seed for reproducibility.


# Q2 input maximizing the remainder before subtraction, r = x - q3 Q2 = 395190756 < 2 Q2. Found by exhaustive checking of x >> 27 over x < Q2^2.
WIDEST_R_Q2 = 62049598549524479


def edges(q):
    """0, 1, q-1, q, q+1, input limit q^2 - 1 and (q-1)^2, and quotient boundaries k q - 1 and k q where the Barrett estimate is most exposed.
    Also test all high bits set for Q1 folding and the largest Q2 remainder before subtraction."""
    top = q * q - 1
    near = [k * q + d for k in range(1, q, q // 61) for d in (-1, 0)]
    ones = [((1 << 28) - 1) << 28 | x for x in (0, (1 << 28) - 1)]
    widest = [WIDEST_R_Q2] if q == Q2 else []
    return [x for x in [0, 1, q - 1, q, q + 1, top, (q - 1) ** 2] + near + ones + widest if 0 <= x <= top]


rng = random.Random(SEED)
rows = []
for sel, q in enumerate(MODULI):
    xs = edges(q) + [rng.randrange(q * q) for _ in range(RANDOM_PER_MODULUS)]
    rows += [(sel, x, x % q) for x in xs]

for name, lines in (("reduce_q_head.hex", [(*MODULI, (1 << 56) // Q2, len(rows))]), ("reduce_q.hex", rows)):
    with open(name, "w") as f:
        f.writelines(" ".join(f"{v:x}" for v in line) + "\n" for line in lines)
