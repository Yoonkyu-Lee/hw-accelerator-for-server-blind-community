"""ModernBERT의 16비트 활성 실험. 사상 s16×s8과 주의 s16×s16/u16×s16은 s48로 누산한다.

주의는 u16 Q12 점수 거리와 u16 지수값을 쓴다. 순수 정수 경로이며 부채널 방어는 생략한다.
"""
import sys

from integer import (
    attention_window, geglu, gelu, layer_norm, masked_mean, matrix, residual, rotary, round_div,
    round_shift, sat, split, token_rows, linear, linear_acc,
)
from params import (
    ACT_MAX, ACT_MIN, MULT_FRAC, RESIDUAL_MAX, RESIDUAL_MIN, WIDE_ACC_BITS, WIDE_EXP_STEP,
    WIDE_GELU_STEP, WIDE_LOGIT_FRAC, WIDE_MIX_RECIP_FRAC, WIDE_MULT_FRAC,
)


def linear16(x, coeff, wide=True):
    """s16×s8(또는 s8×s8) → s48 누산, u40 Q30 배율로 s16/s8. 배율 없는 마지막 점수는 s48."""
    w,b,m = coeff
    low,high = (RESIDUAL_MIN,RESIDUAL_MAX) if wide else (ACT_MIN,ACT_MAX)
    width = matrix(x,RESIDUAL_MIN,RESIDUAL_MAX)
    if matrix(w)!=width:
        raise ValueError("넓은 사상의 가중치 폭이 맞지 않는다")
    bias = b if b is not None else [0]*len(w)
    acc = [[sat(sum(a*z for a,z in zip(row,col))+base,-(1<<(WIDE_ACC_BITS-1)),(1<<(WIDE_ACC_BITS-1))-1)
            for col,base in zip(w,bias,strict=True)] for row in x]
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


def geglu16(x, table, multiplier):
    """보간 GELU s16과 문 s16의 곱 s32를 u32 Q30으로 되돌려 s16에 담는다."""
    a,b = split(x,2)
    return [[sat(round_shift(v*w*multiplier,WIDE_MULT_FRAC),RESIDUAL_MIN,RESIDUAL_MAX)
             for v,w in zip(aa,bb)] for aa,bb in zip(gelu16(a,table),b)]


def attention16(q,k,v,heads,logit_gain,valid,table,radius):
    """QK s16×s16와 AV u16×s16은 s48 누산. u16 Q12 점수 거리에서 u16 exp를 얻는다.
    u47(2**46) ÷ u25 exp 합을 절반 올림해 행의 역수로 쓰고 문맥은 값과 같은 단위의 s16이다.
    """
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
            dist=[min(65535,round_shift((peak-score)*logit_gain[head],WIDE_LOGIT_FRAC)) for score in scores]
            weights=[interpolated(table,d,WIDE_EXP_STEP) for d in dist]
            gain=round_div(1<<WIDE_MIX_RECIP_FRAC,sum(weights))
            out[i].extend(sat(round_shift(sum(w*v[j][c] for w,j in zip(weights,keys))*gain,WIDE_MIX_RECIP_FRAC),
                              RESIDUAL_MIN,RESIDUAL_MAX) for c in range(s,s+width))
    return out


def encode(ids, valid, net, *, ops=None):
    """토큰 s8 임베딩에서 선택한 정밀도로 모든 유효 토큰의 최종 s16 행을 얻는다."""
    ops = sys.modules[__name__] if ops is None else ops
    wide = net["precision"] == "all16"
    x=ops.layer_norm(ops.token_rows(ids,net["embedding"]),net["embedding_norm"],wide=wide)
    heads=net["heads"]
    for layer in net["layers"]:
        before=layer["attention_norm"]
        y=x if before is None else ops.layer_norm(x,before,wide=wide)
        q,k,v=ops.split(ops.linear16(y,layer["qkv"]),3)
        sine,cosine=net["rope_global"] if layer["radius"] is None else net["rope_local"]
        q,k=(ops.rotary(z,heads,sine,cosine,wide=True) for z in (q,k))
        a=ops.attention16(q,k,v,heads,layer["logit_gain"],valid,net["exp_wide"],layer["radius"])
        y=ops.linear16(a,layer["attention_output"],wide)
        x=ops.wide_residual(x,y,layer["attention_add"]) if wide else ops.residual(x,y,layer["attention_add"],wide=True)
        y=ops.layer_norm(x,layer["mlp_norm"],wide=wide)
        if wide:
            y=ops.geglu16(ops.linear16(y,layer["mlp_in"]),layer["gelu"],layer["gate_mul"])
            x=ops.wide_residual(x,ops.linear16(y,layer["mlp_out"]),layer["mlp_add"])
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
        x=ops.gelu16(ops.linear16(x,net["pooler"]),net["head_gelu"])
        return ops.linear16(ops.layer_norm(x,net["head_norm"],wide=True),net["classifier"])
    x=ops.gelu(ops.linear(x,net["pooler"]),net["head_gelu"])
    return ops.linear_acc(ops.layer_norm(x,net["head_norm"]),*net["classifier"])
