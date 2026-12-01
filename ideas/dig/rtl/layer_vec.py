"""Memory image and golden vectors for layer. Call the same functions in the same order as one model/precision.py encode layer (all16, no narrowing).

Four small cases (L 8, width 128, 2 heads, FFN 128): first global layer without pre-attention normalization and a local radius-3 layer with normalization, each in all16 and per-token dynamic modes.
Random coefficients use a fixed seed.
If DIG_GTE_BUNDLE points to W8A16 coefficients, use one real case instead. Embed DIG_LAYER_L tokens (default 16), run layer 0, and feed the result to local layer 1.
DIG_LAYER_DYN=1 uses per-token shifts for the real case, including layer 0.
layer_head.hex: NHDR, ROWG, case count. Per case: layer_<c>_info.hex (word counts, L, widths), _act (initial activations), _w (16-byte weight words), _c (128-bit coefficients),
_seg (coefficient segment start, end, byte count, and kind: 0 header, 1 coefficients, 2 tables), and _want (all final activations).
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
# Same header word order as layer.sv.
HEADER = ("L", "H", "NH", "I", "R", "NORM", "qkv_b", "qkv_m", "out_b", "out_m", "in_b", "in_m", "mo_b", "mo_m",
          "n1", "e1", "n2", "e2", "gain", "add1", "add2", "gate", "gelu", "exp", "rope",
          "w_qkv", "w_out", "w_in", "w_mo", "x", "y", "qkv", "ctx", "z", "x2", "u", "g", "DYN", "n8")
ROWG = MODERN_INTERMEDIATE // 16
rng = random.Random(SEED)


def reference(x, layer, heads, rope, exp_table, dyn):
    """One precision.encode layer (all16 or dynamic, no static narrowing). Return final intermediates and successive s8 rows written to N8."""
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
    """Random layer with scales chosen to keep outputs near the center of s16."""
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
        ids = [50281] + [rng.randrange(1000, 50000) for _ in range(L - 2)] + [50282]   # [CLS] tokens [SEP]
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
    # Activation layout by element index: X, Y, QKV, CTX, Z, X2, U, G, N8 (per-token shifted s8 rows, one byte per element).
    sizes = dict(x=L * H, y=L * H, qkv=3 * L * H, ctx=L * H, z=L * H, x2=L * H, u=2 * L * I, g=L * I, n8=L * max(H, I))
    base, at = {}, 0
    for name in ("x", "y", "qkv", "ctx", "z", "x2", "u", "g", "n8"):
        base[name], at = at, at + sizes[name]
    act_size = at if dyn else base["n8"]   # all16 omits unused N8 from the comparison because it is the last region.
    # Weights in 16-byte words: qkv, out, in, mo.
    wlines, wbase = [], {}
    for name, key in (("w_qkv", "qkv"), ("w_out", "attention_output"), ("w_in", "mlp_in"), ("w_mo", "mlp_out")):
        wbase[name] = 16 * len(wlines)
        for row in layer[key][0]:
            for g in range(0, len(row), 16):
                wlines.append(sum((v & 0xFF) << (8 * i) for i, v in enumerate(row[g:g + 16])))
    # Coefficient segments: (name, value pairs, bytes, kind).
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
    for rows in narrowed:   # N8 is overwritten in order.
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
