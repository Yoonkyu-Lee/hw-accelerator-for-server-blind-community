"""Golden model for wide ModernBERT activations and per-site s8 options. Accumulate projection and attention dot products in s48.

Dynamic projections shift right until the largest magnitude in a token fits under the positive s8 limit.
Round ties away from zero. Shift the accumulated dot product left by the same amount before adding bias.
Q, K, and V share one shift chosen by scanning the token row after normalization.
Choose the first feed-forward projection's shift after normalization and the last projection's shift after GeGLU.
Attention uses u16 Q12 score distances and u16 exponentials. All arithmetic is integer. Side-channel defenses are out of scope.
"""
import sys

from integer import (
    attention_window, geglu, gelu, layer_norm, masked_mean, matrix, residual, rotary, round_div,
    round_shift, sat, split, token_rows, linear, linear_acc,
)
from params import (
    ACT_MAX, ACT_MIN, MODERN_LAYERS, MODERN_NARROW_SHIFT, MULT_FRAC, RESIDUAL_MAX, RESIDUAL_MIN, WIDE_ACC_BITS, WIDE_EXP_STEP,
    WIDE_GELU_STEP, WIDE_LOGIT_FRAC, WIDE_MIX_RECIP_FRAC, WIDE_MULT_FRAC,
)


def narrow_activation(x):
    """Move the fixed s16 range onto an s8 grid. The input unit grows by 2**MODERN_NARROW_SHIFT."""
    return [[sat(round_shift(value,MODERN_NARROW_SHIFT),ACT_MIN,ACT_MAX) for value in row] for row in x]


def dynamic_activation(x):
    """Return an s8 row and its minimum shift for each s16 row."""
    shifts = []
    data = []
    for row in x:
        peak = max(map(abs,row))
        shift = max(0,peak.bit_length()-ACT_MAX.bit_length())
        shift += peak > ACT_MAX << shift
        shifts.append(shift)
        data.append([round_shift(value,shift) for value in row])
    return data,shifts


def linear16(x, coeff, wide=True, *, input_shift=0):
    """Accumulate s16×s8 (or s8×s8) into s48. With a u40 Q30 scale return s16 or s8. Final unscaled scores are s48."""
    w,b,m = coeff
    low,high = (RESIDUAL_MIN,RESIDUAL_MAX) if wide else (ACT_MIN,ACT_MAX)
    width = matrix(x,RESIDUAL_MIN,RESIDUAL_MAX)
    if matrix(w)!=width:
        raise ValueError("wide projection weight width does not match")
    bias = b if b is not None else [0]*len(w)
    shifts = [input_shift]*len(x) if type(input_shift) is int else input_shift
    limit = 1<<(WIDE_ACC_BITS-1)
    acc = [[sat((sum(a*z for a,z in zip(row,col))<<shift)+base,-limit,limit-1)
            for col,base in zip(w,bias,strict=True)] for row,shift in zip(x,shifts,strict=True)]
    if m is None:
        return acc
    return [[sat(round_shift(y*factor,WIDE_MULT_FRAC),low,high) for y,factor in zip(row,m,strict=True)]
            for row in acc]


def wide_residual(x,y,m):
    """Align an s16 residual and an s16 branch with u31 Q23 scales, add, and saturate to s16."""
    return [[sat(round_shift(a*m[0]+b*m[1],MULT_FRAC),RESIDUAL_MIN,RESIDUAL_MAX)
             for a,b in zip(u,v,strict=True)] for u,v in zip(x,y,strict=True)]


def interpolated(table,value,step):
    bits=step.bit_length()-1
    i,fraction=value>>bits,value&(step-1)
    return table[i]+round_shift((table[i+1]-table[i])*fraction,bits)


def gelu16(x, table):
    """Linearly interpolate adjacent s16 GELU entries at an s16 input address."""
    return [[interpolated(table,value-RESIDUAL_MIN,WIDE_GELU_STEP) for value in row] for row in x]


def geglu16(x, table, multiplier, *, narrow_arms=False):
    """Requantize the s32 product of interpolated s16 GELU and the s16 gate to s16 using u32 Q30."""
    a,b = split(x,2)
    shift = MODERN_NARROW_SHIFT if narrow_arms else 0
    if narrow_arms:
        a = [[value<<shift for value in row] for row in narrow_activation(a)]
        b = narrow_activation(b)
    a = gelu16(a,table)
    if narrow_arms:
        a = narrow_activation(a)
    return [[sat(round_shift(v*w*multiplier,WIDE_MULT_FRAC-2*shift),RESIDUAL_MIN,RESIDUAL_MAX)
             for v,w in zip(aa,bb)] for aa,bb in zip(a,b)]


def attention16(q,k,v,heads,logit_gain,valid,table,radius, *, narrow_qkv=False):
    """Accumulate QK s16×s16 and AV u16×s16 in s48. Look up u16 exp from a u16 Q12 score distance.
    Divide u47 (2**46) by the u25 exp sum, with ties up, for a shared row reciprocal. The s16 context uses the same unit as the values.
    """
    shift = MODERN_NARROW_SHIFT if narrow_qkv else 0
    if narrow_qkv:
        q,k,v = (narrow_activation(z) for z in (q,k,v))
    width=len(q[0])//heads
    out=[[] for _ in q]
    for head in range(heads):
        s=head*width
        for i,row in enumerate(q):
            lo,hi=attention_window(len(k),i,radius)
            keys=[j for j in range(lo,hi) if valid[j]]
            if not keys:
                out[i].extend([0]*width)
                continue
            scores=[sum(a*b for a,b in zip(row[s:s+width],k[j][s:s+width])) for j in keys]
            peak=max(scores)
            dist=[min(65535,round_shift((peak-score)*logit_gain[head],WIDE_LOGIT_FRAC-2*shift)) for score in scores]
            weights=[interpolated(table,d,WIDE_EXP_STEP) for d in dist]
            gain=round_div(1<<WIDE_MIX_RECIP_FRAC,sum(weights))
            out[i].extend(sat(round_shift(sum(w*v[j][c] for w,j in zip(weights,keys))*gain,WIDE_MIX_RECIP_FRAC-shift),
                              RESIDUAL_MIN,RESIDUAL_MAX) for c in range(s,s+width))
    return out


def projected(ops, x, coeff, narrow, *, dynamic=False):
    """For s8 input, restore the dot product to the original projection unit before adding bias."""
    if dynamic:
        rows,shifts = ops.dynamic_activation(x)
        return ops.linear16(rows,coeff,input_shift=shifts)
    if narrow:
        return ops.linear16(ops.narrow_activation(x),coeff,input_shift=MODERN_NARROW_SHIFT)
    return ops.linear16(x,coeff)


def narrow_norm(groups, layer):
    return ("norm-first" if layer < MODERN_LAYERS//2 else "norm-last") in groups


def encode(ids, valid, net, *, ops=None):
    """Return the final s16 rows of all valid tokens, starting with s8 token embeddings at the chosen precision."""
    ops = sys.modules[__name__] if ops is None else ops
    wide = net["precision"] == "all16"
    groups = net.get("narrow_groups", ())
    dynamic = net.get("dynamic_inputs", ())
    x=ops.layer_norm(ops.token_rows(ids,net["embedding"]),net["embedding_norm"],wide=wide)
    heads=net["heads"]
    for i,layer in enumerate(net["layers"]):
        before=layer["attention_norm"]
        y=x if before is None else ops.layer_norm(x,before,wide=wide)
        narrow = narrow_norm(groups,i)
        q,k,v=ops.split(projected(ops,y,layer["qkv"],narrow,dynamic="qkv-input" in dynamic),3)
        sine,cosine=net["rope_global"] if layer["radius"] is None else net["rope_local"]
        q,k=(ops.rotary(z,heads,sine,cosine,wide=True) for z in (q,k))
        a=ops.attention16(q,k,v,heads,layer["logit_gain"],valid,net["exp_wide"],layer["radius"],narrow_qkv="qkv" in groups)
        y=ops.linear16(a,layer["attention_output"],wide)
        x=ops.wide_residual(x,y,layer["attention_add"]) if wide else ops.residual(x,y,layer["attention_add"],wide=True)
        y=ops.layer_norm(x,layer["mlp_norm"],wide=wide)
        if wide:
            y=ops.geglu16(projected(ops,y,layer["mlp_in"],narrow,dynamic="mlp-input" in dynamic),
                          layer["gelu"],layer["gate_mul"],
                          narrow_arms="mlp-arms" in groups)
            y=projected(ops,y,layer["mlp_out"],"mlp-gate" in groups,dynamic="mlp-gate" in dynamic)
            x=ops.wide_residual(x,y,layer["mlp_add"])
        else:
            y=ops.geglu(ops.linear(y,layer["mlp_in"]),layer["gelu"],layer["gate_mul"])
            x=ops.residual(x,ops.linear(y,layer["mlp_out"]),layer["mlp_add"],wide=True)
    return ops.layer_norm(x,net["final_norm"],wide=True)


def score_rows(ids, valid, net, *, ops=None):
    """Use s8 or s16 per-stage mean pooling and classification projection and return an s32 or s48 score."""
    ops = sys.modules[__name__] if ops is None else ops
    wide = net["precision"] == "all16"
    x=ops.masked_mean(encode(ids,valid,net,ops=ops),valid,net["mean_mul"],wide=wide)
    if wide:
        narrow = "head" in net.get("narrow_groups", ())
        x=ops.gelu16(projected(ops,x,net["pooler"],narrow),net["head_gelu"])
        return projected(ops,ops.layer_norm(x,net["head_norm"],wide=True),net["classifier"],narrow)
    x=ops.gelu(ops.linear(x,net["pooler"]),net["head_gelu"])
    return ops.linear_acc(ops.layer_norm(x,net["head_norm"]),*net["classifier"])
