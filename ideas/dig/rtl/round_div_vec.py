"""Golden vectors for round_div from model/integer.py round_div, covering attention 47/25, layer normalization 43/32, and mean 46/10. 64-bit hex.

round_div_head.hex: case count per width (attention, layer normalization, mean). round_div.hex: num, den, q in that order for each case.
"""
import random

from integer import round_div
from params import ACC_MAX, MEAN_RECIP_FRAC, MULT_ONE, NORM_RECIP_FRAC, POSITIONS, WIDE_MIX_RECIP_FRAC

SEED = 20261129
rng = random.Random(SEED)


def cases(nw, dw, fixed_num=None):
    """Denominator boundaries (1, 2, odd, even, max), halfway quotients and neighbors, numerator extremes, and random inputs."""
    out = []
    dens = [1, 2, 3, 255, 256, (1 << dw) - 1, (1 << (dw - 1)) + 1]
    for d in dens:
        nums = [fixed_num] if fixed_num is not None else [0, 1, d // 2, d // 2 + 1, (d + 1) // 2, d - 1, d, 3 * d // 2,
                                                          (1 << nw) - 1, (1 << nw) - 1 - d]
        out += [(n, d) for n in nums if 0 <= n < (1 << nw)]
    for _ in range(300):
        d = rng.randrange(1, 1 << dw)
        n = fixed_num if fixed_num is not None else rng.randrange(0, 1 << nw)
        out.append((n, d))
    return out


attn = cases(47, 25, 1 << WIDE_MIX_RECIP_FRAC) + [(1 << WIDE_MIX_RECIP_FRAC, s) for s in (65535, 65536, POSITIONS * 65535)]
norm = cases(43, 32, 1 << NORM_RECIP_FRAC) + [(1 << NORM_RECIP_FRAC, r) for r in (128, 129, (1 << 32) - 1, 3037000499)]
mean = cases(46, 10) + [(m << MEAN_RECIP_FRAC, t) for m in (0, 1, MULT_ONE, ACC_MAX) for t in (1, 2, 3, 255, POSITIONS)]
words = [w for n, d in attn + norm + mean for w in (n, d, round_div(n, d))]
for name, ws in (("round_div_head.hex", [len(attn), len(norm), len(mean)]), ("round_div.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w:x}\n" for w in ws)
