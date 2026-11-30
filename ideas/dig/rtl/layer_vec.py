"""layer 시험대의 메모리 그림과 정답. 정답은 model/precision.py의 encode 안 층 하나(all16, 좁히지 않음)를 같은 함수로 같은 차례에 부른 것이다.

작은 설정 넷(L 8, 폭 128, 헤드 2, 앞먹임 128): 첫 층 꼴(주의 앞 정규화 없음, 전역)과 국소 꼴(정규화 있음, 반경 3)을 all16과 토큰마다 밀기(dynamic)로.
무작위 계수, 고정 시드.
DIG_GTE_BUNDLE이 W8A16 계수 묶음을 가리키면 대신 실제 설정 하나를 쓴다: 토큰 DIG_LAYER_L개(기본 16)를 임베딩과 0층에 통과시킨 값을 1층(국소)에 넣는다.
DIG_LAYER_DYN이 1이면 실제 설정도 토큰마다 밀기로 돈다(0층도 같은 길로).
layer_head.hex: NHDR ROWG 경우 수. 경우마다 layer_<c>_info.hex(낱말 수들과 L, 폭), _act(처음 활성값), _w(가중치 16바이트 줄), _c(계수 128비트),
_seg(계수 구간마다 시작, 끝, 바이트, 종류 0 상수 표 1 계수 2 표), _want(끝난 뒤의 활성값 전체).
"""
import math
import os
import random

from integer import layer_norm, rotary, split, token_rows
from params import (MODERN_HEADS, MODERN_HIDDEN, MODERN_INTERMEDIATE, MULT_ONE, NORM_AFFINE_ONE, RESIDUAL_MAX, RESIDUAL_MIN,
                    ROPE_FRAC, WIDE_DELTA_FRAC, WIDE_EXP_STEP, WIDE_GELU_STEP, WIDE_MULT_FRAC)
import precision
from precision import attention16, dynamic_activation, geglu16, linear16, projected, wide_residual

SEED = 20261129
HEAD = 64
# layer.sv의 상수 표 낱말 번호와 같은 차례
HEADER = ("L", "H", "NH", "I", "R", "NORM", "qkv_b", "qkv_m", "out_b", "out_m", "in_b", "in_m", "mo_b", "mo_m",
          "n1", "e1", "n2", "e2", "gain", "add1", "add2", "gate", "gelu", "exp", "rope",
          "w_qkv", "w_out", "w_in", "w_mo", "x", "y", "qkv", "ctx", "z", "x2", "u", "g", "DYN", "n8")
ROWG = MODERN_INTERMEDIATE // 16
rng = random.Random(SEED)


def reference(x, layer, heads, rope, exp_table, dyn):
    """precision.encode의 층 하나(all16 또는 dynamic, 좁힌 묶음 없음). 칩이 끝에 남기는 중간 값과 N8에 차례로 쓰이는 s8 행도 돌려준다."""
    proj = lambda rows, coeff: projected(precision, rows, coeff, False, dynamic=dyn)
    narrowed = []
    before = layer["attention_norm"]
    y = x if before is None else layer_norm(x, before, wide=True)
    q, k, v = split(proj(y, layer["qkv"]), 3)
    sine, cosine = rope
    q, k = (rotary(z, heads, sine, cosine, wide=True) for z in (q, k))
    a = attention16(q, k, v, heads, layer["logit_gain"], [True] * len(x), exp_table, layer["radius"])
    z1 = linear16(a, layer["attention_output"], True)
    x2 = wide_residual(x, z1, layer["attention_add"])
    y2 = layer_norm(x2, layer["mlp_norm"], wide=True)
    u = proj(y2, layer["mlp_in"])
    g = geglu16(u, layer["gelu"], layer["gate_mul"])
    z2 = proj(g, layer["mlp_out"])
    if dyn:
        narrowed = [dynamic_activation(rows)[0] for rows in (y, y2, g)]
    x3 = wide_residual(x2, z2, layer["mlp_add"])
    return dict(x=x3, y=y2, qkv=[a1 + b1 + c1 for a1, b1, c1 in zip(q, k, v)], ctx=a, z=z2, x2=x2, u=u, g=g), narrowed


def exp_table():
    return [min(65535, math.floor(math.exp(-i * WIDE_EXP_STEP / (1 << WIDE_DELTA_FRAC)) * 65535 + 0.5))
            for i in range(65536 // WIDE_EXP_STEP + 1)]


def rope_table(theta, length):
    freq = [theta ** (-2 * i / HEAD) for i in range(HEAD // 2)]
    q = lambda v: max(RESIDUAL_MIN, min(RESIDUAL_MAX, math.floor(abs(v) * (1 << ROPE_FRAC) + 0.5) * (1 if v >= 0 else -1)))
    return ([[q(math.sin(p * f)) for f in freq] for p in range(length)], [[q(math.cos(p * f)) for f in freq] for p in range(length)])


def small_layer(H, I, NH, has_norm, radius):
    """출력이 s16의 가운데쯤에 오도록 배율을 잡은 무작위 층."""
    def affine(n_in, n_out):
        w = [[rng.randint(-127, 127) for _ in range(n_in)] for _ in range(n_out)]
        b = [rng.randint(-1 << 21, 1 << 21) for _ in range(n_out)]
        m = [int((1 << WIDE_MULT_FRAC) / (74 * math.sqrt(n_in)) * rng.uniform(0.8, 1.2)) for _ in range(n_out)]
        return w, b, m

    def norm(n):
        return ([int(3000 * NORM_AFFINE_ONE * rng.uniform(0.7, 1.3)) for _ in range(n)],
                [rng.randint(-500 * NORM_AFFINE_ONE, 500 * NORM_AFFINE_ONE) for _ in range(n)], rng.randint(1, 1 << 20))

    gelu = [max(RESIDUAL_MIN, min(RESIDUAL_MAX, round(v * (1 + math.erf(v / math.sqrt(2))) / 2 * 3000)))
            for v in ((i * WIDE_GELU_STEP + RESIDUAL_MIN) / 3000 for i in range(65536 // WIDE_GELU_STEP + 1))]
    return dict(radius=radius, attention_norm=norm(H) if has_norm else None, qkv=affine(H, 3 * H),
                logit_gain=[rng.randint(300_000, 700_000) for _ in range(NH)], attention_output=affine(H, H),
                attention_add=[int(MULT_ONE * 0.6), int(MULT_ONE * 0.5)], mlp_norm=norm(H), mlp_in=affine(H, 2 * I),
                gelu=gelu, gate_mul=360_000, mlp_out=affine(I, H), mlp_add=[int(MULT_ONE * 0.7), int(MULT_ONE * 0.4)])


def cases():
    bundle = os.environ.get("DIG_GTE_BUNDLE", "")
    if bundle:
        from weights import load
        net = load(bundle)
        L = int(os.environ.get("DIG_LAYER_L", "16"))
        ids = [50281] + [rng.randrange(1000, 50000) for _ in range(L - 2)] + [50282]   # [CLS] 낱말들 [SEP]
        x = layer_norm(token_rows(ids, net["embedding"]), net["embedding_norm"], wide=True)
        first = net["layers"][0]
        rope = lambda lay: [t[:L] for t in (net["rope_global"] if lay["radius"] is None else net["rope_local"])]
        dyn = os.environ.get("DIG_LAYER_DYN", "0") == "1"
        x = reference(x, first, net["heads"], rope(first), net["exp_wide"], dyn)[0]["x"]
        layer = net["layers"][1]
        return [(x, layer, net["heads"], rope(layer), net["exp_wide"], MODERN_HIDDEN, MODERN_INTERMEDIATE, dyn)]
    L, H, I, NH = 8, 128, 128, 2
    out = []
    for dyn in (False, True):
        for has_norm, radius, theta in ((False, None, 160_000), (True, 3, 10_000)):
            x = [[rng.randint(RESIDUAL_MIN, RESIDUAL_MAX) >> rng.randrange(1, 4) for _ in range(H)] for _ in range(L)]
            out.append((x, small_layer(H, I, NH, has_norm, radius), NH, rope_table(theta, L), exp_table(), H, I, dyn))
    return out


def image(x, layer, heads, rope, exp_t, H, I, dyn):
    L = len(x)
    want, narrowed = reference(x, layer, heads, rope, exp_t, dyn)
    # 활성값 자리(원소 번호): X, Y, QKV, CTX, Z, X2, U, G, N8(토큰마다 밀린 s8 행, 한 원소를 한 바이트로 센다)
    sizes = dict(x=L * H, y=L * H, qkv=3 * L * H, ctx=L * H, z=L * H, x2=L * H, u=2 * L * I, g=L * I, n8=L * max(H, I))
    base, at = {}, 0
    for name in ("x", "y", "qkv", "ctx", "z", "x2", "u", "g", "n8"):
        base[name], at = at, at + sizes[name]
    act_size = at if dyn else base["n8"]   # all16은 N8 자리를 쓰지 않는다(맨 끝이라 대조에서 뺀다)
    # 가중치(16바이트 줄): qkv, out, in, mo
    wlines, wbase = [], {}
    for name, key in (("w_qkv", "qkv"), ("w_out", "attention_output"), ("w_in", "mlp_in"), ("w_mo", "mlp_out")):
        wbase[name] = 16 * len(wlines)
        for row in layer[key][0]:
            for g in range(0, len(row), 16):
                wlines.append(sum((v & 0xFF) << (8 * i) for i, v in enumerate(row[g:g + 16])))
    # 계수: 구간마다 (이름, 값 쌍들, 바이트, 종류)
    def pairs(a, b=None):
        return [(v, 0 if b is None else u) for v, u in zip(a, b if b is not None else a)]

    zero = lambda n: [0] * n
    def bias(key, n):
        b = layer[key][1]
        return pairs(zero(n) if b is None else b)

    def gb(coeff):
        if coeff is None:
            return pairs(zero(H), zero(H)), [(1, 0)]
        g, b, e = coeff
        return pairs(g, zero(H) if b is None else b), [(e, 0)]

    n1, e1 = gb(layer["attention_norm"])
    n2, e2 = gb(layer["mlp_norm"])
    sine, cosine = rope
    segs = [("qkv_b", bias("qkv", 3 * H), 6, 1), ("qkv_m", pairs(layer["qkv"][2]), 5, 1),
            ("out_b", bias("attention_output", H), 6, 1), ("out_m", pairs(layer["attention_output"][2]), 5, 1),
            ("in_b", bias("mlp_in", 2 * I), 6, 1), ("in_m", pairs(layer["mlp_in"][2]), 5, 1),
            ("mo_b", bias("mlp_out", H), 6, 1), ("mo_m", pairs(layer["mlp_out"][2]), 5, 1),
            ("n1", n1, 10, 1), ("e1", e1, 4, 1), ("n2", n2, 10, 1), ("e2", e2, 4, 1),
            ("gain", pairs(layer["logit_gain"]), 4, 1), ("add1", pairs(layer["attention_add"]), 4, 1),
            ("add2", pairs(layer["mlp_add"]), 4, 1), ("gate", [(layer["gate_mul"], 0)], 4, 1),
            ("gelu", pairs(layer["gelu"]), 2, 2), ("exp", pairs(exp_t), 2, 2),
            ("rope", [(s, c) for srow, crow in zip(sine, cosine) for s, c in zip(srow, crow)], 4, 2)]
    words, cbase, seg_rows = [], {}, []
    at = len(HEADER)
    for name, vals, nbytes, kind in segs:
        cbase[name] = at
        seg_rows.append((at, at + len(vals), nbytes, kind))
        words += vals
        at += len(vals)
    values = dict(L=L, H=H, NH=heads, I=I, R=layer["radius"] or 0, NORM=int(layer["attention_norm"] is not None), DYN=int(dyn),
                  **cbase, **wbase, **base)
    header = [(values[name], 0) for name in HEADER]
    seg_rows.insert(0, (0, len(HEADER), 4, 0))
    coef = [(lo & (1 << 64) - 1) | ((hi & (1 << 64) - 1) << 64) for lo, hi in header + words]
    act = [v for row in x for v in row]
    full = [0] * act_size
    for name, rows in want.items():
        flat = [v for row in rows for v in row]
        full[base[name]:base[name] + len(flat)] = flat
    for rows in narrowed:   # N8 자리는 차례로 덮어쓴다
        flat = [v for row in rows for v in row]
        full[base["n8"]:base["n8"] + len(flat)] = flat
    return dict(info=[act_size, len(wlines), len(coef), len(seg_rows), len(act), L, H, I, heads, int(dyn)],
                act=act, w=wlines, c=coef, seg=[v for r in seg_rows for v in r], want=full)


all_cases = cases()
for c, case in enumerate(all_cases):
    img = image(*case)
    for part, bits in (("info", 64), ("act", 16), ("w", 128), ("c", 128), ("seg", 64), ("want", 16)):
        with open(f"layer_{c}_{part}.hex", "w") as f:
            f.writelines(f"{v & ((1 << bits) - 1):x}\n" for v in img[part])
with open("layer_head.hex", "w") as f:
    f.writelines(f"{v:x}\n" for v in (len(HEADER), ROWG, len(all_cases), MODERN_HIDDEN, MODERN_HEADS))
