"""ModernBERT의 넓은 활성 정답과 자리별 s8 구성. 사상과 주의의 내적을 s48로 누산한다.

동적 사상은 토큰의 최대 절댓값이 s8 양의 끝에 들 때까지 오른쪽으로 민다.
절반은 0에서 멀어지게 반올림한다. 내적 뒤 편향을 더하기 전에 같은 폭만큼 왼쪽으로 민다.
Q·K·V는 정규화 뒤의 토큰 한 행을 함께 훑어 폭 하나를 공유한다.
앞먹임 첫 사상은 정규화 뒤, 마지막 사상은 GeGLU 뒤의 행에서 각각 폭을 정한다.
주의는 u16 Q12 점수 거리와 u16 지수값을 쓴다. 순수 정수 경로이며 부채널 방어는 생략한다.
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
    """s16의 고정 범위를 s8 격자로 옮긴다. 입력 단위는 2**MODERN_NARROW_SHIFT배가 된다."""
    return [[sat(round_shift(value,MODERN_NARROW_SHIFT),ACT_MIN,ACT_MAX) for value in row] for row in x]


def dynamic_activation(x):
    """s16 행마다 필요한 최소 밀기로 s8 행과 밀기 폭 하나를 낸다."""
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
    """s16×s8(또는 s8×s8) → s48 누산, u40 Q30 배율로 s16/s8. 배율 없는 마지막 점수는 s48."""
    w,b,m = coeff
    low,high = (RESIDUAL_MIN,RESIDUAL_MAX) if wide else (ACT_MIN,ACT_MAX)
    width = matrix(x,RESIDUAL_MIN,RESIDUAL_MAX)
    if matrix(w)!=width:
        raise ValueError("넓은 사상의 가중치 폭이 맞지 않는다")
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
    """s16 남김과 s16 가지를 u31 Q23으로 같은 단위에 더해 s16으로 포화한다."""
    return [[sat(round_shift(a*m[0]+b*m[1],MULT_FRAC),RESIDUAL_MIN,RESIDUAL_MAX)
             for a,b in zip(u,v,strict=True)] for u,v in zip(x,y,strict=True)]


def interpolated(table,value,step):
    bits=step.bit_length()-1
    i,fraction=value>>bits,value&(step-1)
    return table[i]+round_shift((table[i+1]-table[i])*fraction,bits)


def gelu16(x, table):
    """s16 주소에서 이웃 s16 GELU 값을 선형 보간해 s16을 낸다."""
    return [[interpolated(table,value-RESIDUAL_MIN,WIDE_GELU_STEP) for value in row] for row in x]


def geglu16(x, table, multiplier, *, narrow_arms=False):
    """보간 GELU s16과 문 s16의 곱 s32를 u32 Q30으로 되돌려 s16에 담는다."""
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
    """QK s16×s16와 AV u16×s16은 s48 누산. u16 Q12 점수 거리에서 u16 exp를 얻는다.
    u47(2**46) ÷ u25 exp 합을 절반 올림해 행의 역수로 쓰고 문맥은 값과 같은 단위의 s16이다.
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
    """s8 입력이면 편향을 더하기 전에 내적의 단위를 기존 사상의 단위에 맞춘다."""
    if dynamic:
        rows,shifts = ops.dynamic_activation(x)
        return ops.linear16(rows,coeff,input_shift=shifts)
    if narrow:
        return ops.linear16(ops.narrow_activation(x),coeff,input_shift=MODERN_NARROW_SHIFT)
    return ops.linear16(x,coeff)


def narrow_norm(groups, layer):
    return ("norm-first" if layer < MODERN_LAYERS//2 else "norm-last") in groups


def encode(ids, valid, net, *, ops=None):
    """토큰 s8 임베딩에서 선택한 정밀도로 모든 유효 토큰의 최종 s16 행을 얻는다."""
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
    """단계에 따라 s8 또는 s16으로 평균·분류 사상을 하고 s32/s48 점수를 낸다."""
    ops = sys.modules[__name__] if ops is None else ops
    wide = net["precision"] == "all16"
    x=ops.masked_mean(encode(ids,valid,net,ops=ops),valid,net["mean_mul"],wide=wide)
    if wide:
        narrow = "head" in net.get("narrow_groups", ())
        x=ops.gelu16(projected(ops,x,net["pooler"],narrow),net["head_gelu"])
        return projected(ops,ops.layer_norm(x,net["head_norm"],wide=True),net["classifier"],narrow)
    x=ops.gelu(ops.linear(x,net["pooler"]),net["head_gelu"])
    return ops.linear_acc(ops.layer_norm(x,net["head_norm"]),*net["classifier"])
