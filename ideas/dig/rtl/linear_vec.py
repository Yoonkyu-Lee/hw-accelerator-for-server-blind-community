"""linear 시험대의 정답 벡터. 정답은 model/integer.py의 linear(출력 채널 LANES개씩). 모두 16진수.

linear_head.hex: LANES MULT_FRAC 채널 수 묶음 줄 수.
linear_case.hex: 출력 채널마다 64비트 2의 보수로 묶음 수, 편향, 배율, 정답.
linear_elem.hex: 묶음마다 한 줄, 256비트 = 위 128비트는 가중치 16개, 아래 128비트는 활성값 16개(원소 0이 맨 아래).
실제 가중치 한 줄: DIG_MINILM_BUNDLE(없으면 work/측정/dig/2026-11-29-정수정답/minilm-int8.zip)이 있으면 넣는다.
"""
import os
import random

from integer import embedding, layer_norm, linear
from params import ACC_MAX, ACC_MIN, ACT_MAX, ACT_MIN, MULT_FRAC, MULT_ONE

LANES = 16
SEED = 20261129
HALF = 1 << (MULT_FRAC - 1)
BUNDLE = os.environ.get("DIG_MINILM_BUNDLE",
                        os.path.join("..", "..", "측정", "dig", "2026-11-29-정수정답", "minilm-int8.zip"))
rng = random.Random(SEED)
cases = []   # (x[n], w[LANES][n], bias, mult)


def same(v):
    return [v] * LANES


def add(x, w, bias, mult):
    cases.append((x, w, bias, mult))


# 곱의 끝(-128 x -128), 편향의 양 끝에서의 s32 포화, 배율 0과 최대, s8 포화
add([-128], [[-128]] * LANES, same(0), same(MULT_ONE))
add([1], [[1]] * LANES, same(ACC_MAX), [0, 1, HALF, MULT_ONE, ACC_MAX] + [MULT_ONE >> k for k in range(11)])
add([-128], [[127]] * LANES, same(ACC_MIN), same(1))
add([127], [[-128]] * LANES, same(ACC_MIN), same(MULT_ONE >> 24 or 1))
# 반올림이 정확히 절반에 걸리는 누산과 그 이웃: 누산 a에 배율 2^22 → a/2
accs = [1, -1, 3, -3, 5, -5, 255, -255, 2, -2, 0, 127, -127, 257, -257, 256]
add([1], [[a] if ACT_MIN <= a <= ACT_MAX else [0] for a in accs],
    [0 if ACT_MIN <= a <= ACT_MAX else a for a in accs], same(HALF))
add([1], [[a] if ACT_MIN <= a <= ACT_MAX else [0] for a in accs],
    [0 if ACT_MIN <= a <= ACT_MAX else a for a in accs], [HALF + (1 if i % 2 else -1) for i in range(LANES)])
# 긴 내적: 누산이 s32의 위쪽 끝을 넘는 33번째 비트, 그리고 MiniLM의 넓은 폭 1536
add([-128] * 20000, [[-128] * 20000] * LANES, [ACC_MAX - k for k in range(LANES)], same(MULT_ONE >> 10))
add([rng.randrange(-128, 128) for _ in range(1536)], [[rng.randrange(-128, 128) for _ in range(1536)] for _ in range(LANES)],
    [rng.randrange(-1 << 20, 1 << 20) for _ in range(LANES)], [rng.randrange(1 << 10, 1 << 15) for _ in range(LANES)])
# 고정 시드의 무작위: 연이어 줄 수 있는 폭(16 이상)과 기다려야 하는 폭(16 미만)
for n in [16, 17, 40, 64, 16, 1, 5, 15, 33, 2, 384, 16, 3]:
    add([rng.randrange(-128, 128) for _ in range(n)], [[rng.randrange(-128, 128) for _ in range(n)] for _ in range(LANES)],
        [rng.randrange(ACC_MIN, ACC_MAX + 1) >> rng.randrange(0, 20) for _ in range(LANES)],
        [rng.randrange(0, 4 * MULT_ONE) >> rng.randrange(0, 16) for _ in range(LANES)])
# 실제 가중치 한 줄: 질의 사상의 앞 LANES 채널을, 실제 문장의 임베딩과 정규화를 거친 첫 행에 건다
if os.path.exists(BUNDLE):
    from weights import load
    net = load(BUNDLE)
    ids = [101, 2054, 2003, 6891, 102, 4300, 4086, 102]
    x = layer_norm(embedding(ids, [0] * 5 + [1] * 3, net["embedding"]), net["embedding_norm"])[0]
    for name in ("query", "ffn_up"):
        w, b, m = net["layers"][0][name]
        add(x, w[:LANES], b[:LANES], m[:LANES])
    print("real weight rows included")

# 경우마다 출력 채널 LANES개를 따로 흘린다. 채널 하나 = 폭을 16의 배수로 0으로 채운 묶음들.
jobs, elems = [], []
for x, w, bias, mult in cases:
    y = linear([x], (w, bias, mult))[0]
    groups = -(-len(x) // LANES)
    xp = x + [0] * (groups * LANES - len(x))
    for j in range(LANES):
        wp = w[j] + [0] * (groups * LANES - len(x))
        assert linear([xp], ([wp], [bias[j]], [mult[j]]))[0][0] == y[j]   # 0으로 채워도 정답이 같다
        jobs += [groups, bias[j], mult[j], y[j]]
        for g in range(groups):
            line = 0
            for i in range(LANES):
                line |= (xp[g * LANES + i] & 0xFF) << (8 * i) | (wp[g * LANES + i] & 0xFF) << (8 * (LANES + i))
            elems.append(line)
for name, ws, bits in (("linear_head.hex", [LANES, MULT_FRAC, len(jobs) // 4, len(elems)], 64),
                       ("linear_case.hex", jobs, 64), ("linear_elem.hex", elems, 256)):
    with open(name, "w") as f:
        f.writelines(f"{v & ((1 << bits) - 1):x}\n" for v in ws)
