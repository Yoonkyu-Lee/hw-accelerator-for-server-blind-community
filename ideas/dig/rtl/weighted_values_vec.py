"""weighted_values 시험대의 정답 벡터. 정답은 model/integer.py의 softmax와 weighted_values(가중치 합을 함께 넘긴다). 16진수.

weighted_values_head.hex(64비트): D ATTENTION_RECIP_FRAC 경우 수 키 줄 수 표 길이 낱말 수.
weighted_values_exp.hex(8비트): tables.py의 EXP_U8.
weighted_values_case.hex(64비트): 경우마다 키 수 L, 배율, 그다음 키마다 (유효 << 32 | 점수의 32비트), 그다음 정답 D개.
weighted_values_v.hex(512비트): 키마다 값 행 하나(원소 0이 맨 아래).
"""
import random

from integer import softmax, weighted_values
from params import ACC_MAX, ACC_MIN, ATTENTION_RECIP_FRAC, MODERN_HEADS, MODERN_HIDDEN, MULT_ONE, POSITIONS
from tables import EXP_U8

D = MODERN_HIDDEN // MODERN_HEADS
SEED = 20261129
rng = random.Random(SEED)
cases = []


def add(logits, valid, rows, mult):
    cases.append((logits, valid, rows, mult))


def rand_rows(n, lo=-128, hi=127):
    return [[rng.randint(lo, hi) for _ in range(D)] for _ in range(n)]


add([5], [True], [[127] * (D // 2) + [-128] * (D // 2)], MULT_ONE)
add([0] * POSITIONS, [True] * POSITIONS, [[127] * D] * POSITIONS, ACC_MAX)                    # 합이 가장 큰 줄, 포화
add([0] * POSITIONS, [True] * POSITIONS, [[-128] * D] * POSITIONS, ACC_MAX)
# 표의 경계: 최댓값 0에서 차가 0, 1, 15, 16, 17, ..., 1791, 1792(이후 0), 아주 큰 차
gaps = [0, 1, 15, 16, 17, 31, 32, 1775, 1776, 1777, 1790, 1791, 1792, 1793, 5000, 1 << 31]
add([0] + [-g for g in gaps], [True] * (len(gaps) + 1), rand_rows(len(gaps) + 1), MULT_ONE)
add([ACC_MAX, ACC_MIN, ACC_MAX - 1, 0], [True, True, True, True], rand_rows(4), MULT_ONE * 3)
# 가려진 키: 가장 큰 점수가 가려져 있어도 최댓값에 들어가지 않는다
add([1000, 10, 20, 2000, 5], [False, True, True, False, True], rand_rows(5), MULT_ONE)
add([7, 7], [False, True], rand_rows(2), 0)                                                     # 배율 0
for L in (2, 3, 17, 64, 200, 512, 37):
    add([rng.randint(-3000, 3000) for _ in range(L)], [rng.random() < 0.8 or i == 0 for i in range(L)],
        rand_rows(L), rng.randrange(0, 4 * MULT_ONE))
for L in (8, 33):   # 실제 범위에 가까운 점수(Q8로 ±8)와 작은 값
    add([rng.randint(-2048, 2048) for _ in range(L)], [True] * L, rand_rows(L, -20, 20), rng.randrange(MULT_ONE // 4, MULT_ONE))

words, vrows = [], []
for logits, valid, rows, mult in cases:
    w, total = softmax(logits, valid)
    out = weighted_values(w, rows, mult, total)
    words += [len(logits), mult] + [(int(ok) << 32) | (s & 0xFFFFFFFF) for s, ok in zip(logits, valid)] + out
    for r in rows:
        line = 0
        for d, x in enumerate(r):
            line |= (x & 0xFF) << (8 * d)
        vrows.append(line)
for name, ws, bits in (("weighted_values_head.hex", [D, ATTENTION_RECIP_FRAC, len(cases), len(vrows), len(EXP_U8), len(words)], 64),
                       ("weighted_values_exp.hex", list(EXP_U8), 8), ("weighted_values_case.hex", words, 64),
                       ("weighted_values_v.hex", vrows, 8 * D)):
    with open(name, "w") as f:
        f.writelines(f"{x & ((1 << bits) - 1):x}\n" for x in ws)
