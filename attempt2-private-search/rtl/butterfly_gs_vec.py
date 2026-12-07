"""Golden hex vectors for butterfly_gs from ntt.butterfly_gs.

butterfly_gs_head.hex: Q1, Q2, and vector count. The testbench uses the count to set the $readmemh range without warnings.
butterfly_gs.hex: one vector per line: modulus selector in MODULI order, u, v, w, sum, difference.
"""
import random

import ntt
from params import MODULI

RANDOM_PER_MODULUS = 1000  # Random vectors per modulus.
SEED = 20261128  # Fixed seed for reproducibility.


def edges(q):
    """Boundary values. All combinations of 0, 1, and q-1 cover a negative subtraction (0 - 1) and an addition above q (q-1 + q-1).
    Include wrap in both directions. The last vector uses the same carry case as butterfly."""
    vals = (0, 1, q - 1)
    carry = (1 << q.bit_length()) - (q - 1)
    return [(u, v, w) for u in vals for v in vals for w in vals] + [(carry, q - 1, 1)]


rng = random.Random(SEED)
rows = []
for sel, q in enumerate(MODULI):
    cases = edges(q) + [tuple(rng.randrange(q) for _ in range(3)) for _ in range(RANDOM_PER_MODULUS)]
    rows += [(sel, u, v, w, *ntt.butterfly_gs(u, v, w, q)) for u, v, w in cases]

for name, lines in (("butterfly_gs_head.hex", [(*MODULI, len(rows))]), ("butterfly_gs.hex", rows)):
    with open(name, "w") as f:
        f.writelines(" ".join(f"{x:x}" for x in line) + "\n" for line in lines)
