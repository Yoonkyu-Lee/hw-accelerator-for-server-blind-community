"""dyn_shift 시험대의 정답 벡터. 정답은 model/precision.py의 dynamic_activation. 64비트 2의 보수 16진수.

dyn_shift_head.hex: MODERN_DYNAMIC_MAX_SHIFT 행 수 낱말 수 MODERN_INTERMEDIATE(가장 넓은 행). dyn_shift.hex: 행마다 폭 n, 원소 n개, 정답 밀기, 정답 s8 n개.
"""
import random

from params import MODERN_DYNAMIC_MAX_SHIFT, MODERN_HIDDEN, MODERN_INTERMEDIATE, RESIDUAL_MAX, RESIDUAL_MIN
from precision import dynamic_activation

SEED = 20261129
rng = random.Random(SEED)
rows = [[0], [127], [-127], [128], [-128], [254], [255], [-255], [256], [RESIDUAL_MIN], [RESIDUAL_MAX], [RESIDUAL_MIN, 1, -1],
        [127 << 8], [(127 << 8) + 1], [-(127 << 8) - 1], [32511, -3], [3, -3, 5, 0], [1, 2, 3, -4] * 5, [255, -1, 1, 128]]   # 경계: 밀기가 갈리는 127·2^s 둘레와 절반 올림
for s in range(MODERN_DYNAMIC_MAX_SHIFT):   # s16에 드는 127·2^s(마지막 밀기 9는 -32768과 32513 이상이 고른다)
    rows.append([127 << s, -(127 << s) - 1, (1 << s) // 2 if s else 1, -((3 << s) // 2)])
for n in (1, 7, 64, MODERN_HIDDEN, MODERN_INTERMEDIATE, 300):
    k = rng.randrange(0, 15)
    rows.append([rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> k for _ in range(n)])
rows.append([0] * (MODERN_INTERMEDIATE - 1) + [RESIDUAL_MAX])   # 가장 넓은 행의 마지막 원소만 끝값(폭을 담지 못하면 밀기가 틀린다)
rows.append([RESIDUAL_MIN] + [1] * (MODERN_INTERMEDIATE - 1))
data, shifts = dynamic_activation(rows)
words = []
for r, d, s in zip(rows, data, shifts):
    words += [len(r)] + r + [s] + d
for name, ws in (("dyn_shift_head.hex", [MODERN_DYNAMIC_MAX_SHIFT, len(rows), len(words), MODERN_INTERMEDIATE]), ("dyn_shift.hex", words)):
    with open(name, "w") as f:
        f.writelines(f"{w & ((1 << 64) - 1):x}\n" for w in ws)
