"""Golden hex vectors for mont_mul_pipe from montgomery.mont_mul.

mont_mul_pipe_head.hex: P, NP, and vector count. The testbench checks the module constants and sets the $readmemh range.
mont_mul_pipe.hex: one vector per line: a, b, a * b * R^-1 mod P.
"""
import random

from montgomery import mont_mul
from params import NP, P, R

COUNT = 1000  # Vectors per run, as in the source repository's VCS runs.
SEED = 598  # Seed of the source gen_vectors.py.
CARRY = (1 << 253) - 1  # All ones below P's top bit: carries run through every 64-bit word.

# Source edge cases (gen_vectors.py), then the carry value.
EDGES = [(0, 0), (0, P - 1), (1, 1), (P - 1, P - 1), (P - 1, 1), (R % P, R % P), (P - 2, P - 3),
         (CARRY, CARRY), (CARRY, P - 1)]

rng = random.Random(SEED)
pairs = EDGES + [(rng.randrange(P), rng.randrange(P)) for _ in range(COUNT - len(EDGES))]

with open("mont_mul_pipe_head.hex", "w") as f:
    f.write(f"{P:x} {NP:x} {len(pairs):x}\n")
with open("mont_mul_pipe.hex", "w") as f:
    f.writelines(f"{a:x} {b:x} {mont_mul(a, b):x}\n" for a, b in pairs)
