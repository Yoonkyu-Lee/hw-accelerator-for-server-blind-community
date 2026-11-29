"""activation 시험대의 정답 벡터. 정답은 model/integer.py의 activation_table과 activation. 16진수.

activation_head.hex(16비트, 64낱말): PORTS 표 수 표마다의 입력 수, 나머지는 0.
activation.hex(8비트): 표마다 256칸, 이어서 그 표에 거는 입력과 정답(입력 하나에 두 낱말).
표마다 입력은 -128..127 전부와 고정 시드의 무작위다. 실제 표: DIG_MINILM_BUNDLE이 있으면 0층 GELU와 tanh를 넣는다.
"""
import os
import random

from integer import activation, activation_table
from params import SCALE_ONE

PORTS = 16
SEED = 20261129
RANDOM = 256
rng = random.Random(SEED)
# 배율: 1, 1/16, 1/128, 그리고 입력이 거의 0에 몰리는 작은 배율과 끝에서 포화하는 큰 배율
tables = [activation_table("gelu", s_in, s_out) for s_in, s_out in
          ((SCALE_ONE // 16, SCALE_ONE // 16), (SCALE_ONE // 32, SCALE_ONE // 32), (SCALE_ONE, SCALE_ONE // 128),
           (SCALE_ONE // 1000, SCALE_ONE // 4000), (4 * SCALE_ONE, SCALE_ONE // 8))]
tables += [activation_table("tanh", SCALE_ONE // 32, SCALE_ONE // 127), activation_table("tanh", SCALE_ONE // 4, SCALE_ONE // 64)]
tables.append([rng.randrange(-128, 128) for _ in range(256)])   # 아무 값이나 든 표: 주소 매김만 본다
bundle = os.environ.get("DIG_MINILM_BUNDLE", "")
if bundle and os.path.exists(bundle):
    from weights import load
    net = load(bundle)
    tables += [net["layers"][0]["gelu"], net["tanh"]]
    print("real tables included")

head, body = [PORTS, len(tables)], []
for t in tables:
    xs = list(range(-128, 128)) + [rng.randrange(-128, 128) for _ in range(RANDOM)]
    ys = activation([xs], t)[0]
    head.append(len(xs))
    body += t + [v for pair in zip(xs, ys) for v in pair]
head += [0] * (64 - len(head))                 # 시험대가 머리를 64낱말로 읽는다
for name, ws, mask in (("activation_head.hex", head, 0xFFFF), ("activation.hex", body, 0xFF)):
    with open(name, "w") as f:
        f.writelines(f"{w & mask:x}\n" for w in ws)
