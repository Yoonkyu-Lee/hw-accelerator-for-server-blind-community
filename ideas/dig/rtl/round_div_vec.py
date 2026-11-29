"""round_div 시험대의 정답 벡터. 정답은 model/integer.py의 round_div. 두 폭(값 섞기 55/17, 층 정규화 43/32)을 함께 본다. 64비트 16진수.

round_div_head.hex: 경우 수(값 섞기) 경우 수(층 정규화). round_div.hex: 경우마다 num den q (값 섞기 먼저).
"""
import random

from integer import round_div
from params import ACC_MAX, ATTENTION_RECIP_FRAC, NORM_RECIP_FRAC, PROB_MAX, POSITIONS

SEED = 20261129
rng = random.Random(SEED)


def cases(nw, dw, fixed_num=None):
    """분모의 끝(1, 2, 홀짝, 최대), 몫이 정확히 절반에 걸리는 분자와 그 이웃, 분자의 끝, 실제 쓰임의 범위와 무작위."""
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


attn = cases(55, 17)
attn += [(m << ATTENTION_RECIP_FRAC, s) for m in (0, 1, 1 << 23, ACC_MAX) for s in (255, 256, POSITIONS * PROB_MAX)]
norm = cases(43, 32, 1 << NORM_RECIP_FRAC) + [(1 << NORM_RECIP_FRAC, r) for r in (128, 129, (1 << 32) - 1, 3037000499)]
words = [w for n, d in attn + norm for w in (n, d, round_div(n, d))]
for name, ws in (("round_div_head.hex", [len(attn), len(norm)]), ("round_div.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w:x}\n" for w in ws)
