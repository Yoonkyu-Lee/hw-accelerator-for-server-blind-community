"""선택 검증 경로. numpy 정수 배열로 같은 연산을 하고 품질 도구에서만 빠른 정수 내적을 끼운다."""
from math import isqrt

import numpy as np

from integer import lookup
from params import (
    ACC_MAX, ACC_MIN, ACT_MAX, ACT_MIN, ATTENTION_RECIP_FRAC, LOGIT_FRAC, LUT_FRAC, MODERN_DYNAMIC_MAX_SHIFT,
    MODERN_HIDDEN, MODERN_NARROW_SHIFT,
    MEAN_RECIP_FRAC, MULT_FRAC, NORM_AFFINE_FRAC, NORM_RECIP_FRAC, NORM_ROOT_FRAC, NORM_VALUE_FRAC,
    POSITIONS, RESIDUAL_MAX, RESIDUAL_MIN, ROPE_FRAC, WIDE_ACC_BITS, WIDE_EXP_STEP, WIDE_GELU_STEP,
    WIDE_LOGIT_FRAC, WIDE_MIX_RECIP_FRAC, WIDE_MULT_FRAC,
)
from tables import EXP_U8

# Q8의 모든 유효한 간격을 순수 정수 보간으로 채웠다. 그 뒤에는 전부 0이다.
_EXP_LIMIT = (len(EXP_U8)-1) << (LOGIT_FRAC-LUT_FRAC)
_EXP = np.array([lookup(EXP_U8,i,LOGIT_FRAC) for i in range(_EXP_LIMIT+1)], dtype=np.uint8)
_DYNAMIC_LIMITS = ACT_MAX << np.arange(MODERN_DYNAMIC_MAX_SHIFT+1,dtype=np.int64)


def round_shift(x, shift):
    return (x + (1 << (shift-1)) - (x < 0)) >> shift


def round_div(x, den):
    return (x + den//2 - ((x < 0) & (den % 2 == 0))) // den


def narrow(x, low, high, dtype):
    return np.clip(x,low,high).astype(dtype)


def checked(x, low, high, dtype):
    d = np.asarray(x)
    if not d.size or d.dtype.kind not in "iu":
        raise ValueError("정수 배열이 아니다")
    width = np.iinfo(d.dtype)
    if (low > width.min and int(d.min()) < low) or (high < width.max and int(d.max()) > high):
        raise ValueError("배열이 지정한 정수 폭 밖이다")
    return d.astype(dtype, copy=False)


def i8(x):
    return checked(x,ACT_MIN,ACT_MAX,np.int8)


def numpy_dot(a, b):
    """두 s8 행렬의 내적. 지원하는 내적 크기에서 s32에 정확하다."""
    return a.astype(np.int32) @ b.astype(np.int32)


def fp64_dot():
    """검증 내적. s8 최악 합인 내적 폭×128²는 s32 범위라 FP64의 2**53보다 작다."""
    weights = {}

    def dot(a,b):
        if b.ndim == 2:
            if b.flags.writeable:
                w = b.astype(np.float64)
            else:
                key = (b.ctypes.data,b.shape,b.strides)
                if key not in weights:
                    weights[key] = (b,b.astype(np.float64))
                w = weights[key][1]
            x = a.reshape(-1,a.shape[-1]).astype(np.float64)
            return (x @ w).astype(np.int32).reshape(*a.shape[:-1],b.shape[-1])
        return (a.astype(np.float64) @ b.astype(np.float64)).astype(np.int32)

    return dot


class NumpyOps:
    """순수 numpy 내적이나 같은 비트의 행렬 커널을 공유하는 배열 경로."""

    def __init__(self, dot=numpy_dot):
        self.dot = dot

    def linear_acc(self, x, weight, bias):
        x,w = i8(x),i8(weight)
        b = 0 if bias is None else checked(bias,ACC_MIN,ACC_MAX,np.int64)
        if (x.ndim not in (2,3) or w.ndim != 2 or x.shape[-1] != w.shape[-1]
                or bias is not None and b.shape != (w.shape[0],)
                or w.shape[-1] > ACC_MAX // (ACT_MIN*ACT_MIN)):
            raise ValueError("정수 사상의 크기나 편향이 맞지 않는다")
        return narrow(self.dot(x,w.T).astype(np.int64)+b,ACC_MIN,ACC_MAX,np.int32)

    def linear(self, x, coeff):
        w,b,m = coeff
        acc = self.linear_acc(x,w,b).astype(np.int64)
        m = checked(m,0,ACC_MAX,np.int64)
        if m.shape != (acc.shape[-1],):
            raise ValueError("출력별 배율 수가 다르다")
        return narrow(round_shift(acc*m,MULT_FRAC),ACT_MIN,ACT_MAX,np.int8)

    @staticmethod
    def embedding(ids, types, coeff):
        word,position,segment,m = coeff
        x,t = np.asarray(ids),np.asarray(types)
        word,position,segment = (i8(table) for table in (word,position,segment))
        if (x.ndim not in (1,2) or not x.size or x.shape != t.shape or x.shape[-1] > len(position)
                or x.dtype.kind not in "iu" or t.dtype.kind not in "iu"
                or x.min() < 0 or x.max() >= len(word) or t.min() < 0 or t.max() >= len(segment)):
            raise ValueError("임베딩 입력의 길이나 번호가 맞지 않는다")
        m = checked(m,0,ACC_MAX,np.int64)
        if m.shape != (3,):
            raise ValueError("임베딩 배율 수가 다르다")
        a = word[x].astype(np.int64)*int(m[0])
        b = position[:x.shape[-1]].astype(np.int64)*int(m[1])
        c = segment[t].astype(np.int64)*int(m[2])
        return narrow(round_shift(a+b+c,MULT_FRAC),RESIDUAL_MIN,RESIDUAL_MAX,np.int16)

    @staticmethod
    def residual(a, b, multipliers, *, wide=False):
        x = checked(a,RESIDUAL_MIN,RESIDUAL_MAX,np.int16) if wide else i8(a)
        y = i8(b)
        if x.shape != y.shape:
            raise ValueError("잔차 크기가 다르다")
        m,n = checked(multipliers,0,ACC_MAX,np.int64)
        return narrow(round_shift(x.astype(np.int64)*m+y.astype(np.int64)*n,MULT_FRAC),
                      RESIDUAL_MIN,RESIDUAL_MAX,np.int16)

    @staticmethod
    def layer_norm(x, coeff, *, wide=False):
        gamma,beta,eps = coeff
        t = checked(x,RESIDUAL_MIN,RESIDUAL_MAX,np.int64)
        width = t.shape[-1]
        lim = 1<<39 if wide else ACC_MAX+1
        gamma = checked(gamma,-lim,lim-1,np.int64)
        bias = 0 if beta is None else checked(beta,-lim,lim-1,np.int64)
        if (width > MODERN_HIDDEN or gamma.shape != (width,) or beta is not None and bias.shape != (width,)
                or type(eps) is not int or not 1 <= eps <= ACC_MAX):
            raise ValueError("층 정규화의 폭이나 계수가 맞지 않는다")
        sums = t.sum(axis=-1,keepdims=True)
        var = width*(t*t).sum(axis=-1,keepdims=True) - sums*sums + eps
        roots = np.fromiter((isqrt(int(v) << (2*NORM_ROOT_FRAC)) for v in var.flat),
                            dtype=np.int64,count=var.size).reshape(var.shape)
        inverse = round_div(1<<NORM_RECIP_FRAC,roots)
        scaled = round_shift((width*t-sums)*inverse,NORM_RECIP_FRAC-NORM_ROOT_FRAC-NORM_VALUE_FRAC)
        y = scaled*gamma + (bias << NORM_VALUE_FRAC)
        output = round_shift(y,NORM_AFFINE_FRAC+NORM_VALUE_FRAC)
        return narrow(output,RESIDUAL_MIN,RESIDUAL_MAX,np.int16) if wide else narrow(output,ACT_MIN,ACT_MAX,np.int8)

    @staticmethod
    def gelu(x, table):
        table = i8(table)
        if table.shape != (ACT_MAX-ACT_MIN+1,):
            raise ValueError("활성 표의 크기가 다르다")
        return table[i8(x).astype(np.int16)-ACT_MIN]

    tanh = gelu

    @staticmethod
    def first(x):
        return x[...,:1,:]

    def attention(self, q, k, v, heads, logit_multiplier, context_multiplier, valid, *, radius=None):
        a,b,c = (i8(x) for x in (q,k,v))
        if a.ndim not in (2,3) or a.ndim != b.ndim or b.shape != c.shape:
            raise ValueError("주의의 질의·키·값 차원이 맞지 않는다")
        single = a.ndim == 2
        if single:
            a,b,c = (x[None,...] for x in (a,b,c))
        batches,queries,width = a.shape
        keys = b.shape[-2]
        m = np.asarray(valid)
        if single:
            m = m[None,...]
        if (b.shape != (batches,keys,width) or not queries <= keys <= POSITIONS
                or heads <= 0 or width > MODERN_HIDDEN or width % heads
                or m.dtype != np.bool_ or m.shape != (batches,keys) or not m.any(axis=-1).all()):
            raise ValueError("주의 헤드, 입력 차원 또는 마스크가 맞지 않는다")
        a,b,c = (x.reshape(batches,x.shape[1],heads,width//heads).transpose(0,2,1,3) for x in (a,b,c))
        def scales(m):
            if type(m) is int and 0 <= m <= ACC_MAX:
                return m
            h = checked(m,0,ACC_MAX,np.int64)
            if h.shape != (heads,):
                raise ValueError("주의 배율 수가 헤드 수와 다르다")
            return h[None,:,None,None]

        score_mul,mix_mul = (scales(m) for m in (logit_multiplier,context_multiplier))
        dots = self.dot(a,b.swapaxes(-1,-2)).astype(np.int64)
        logits = narrow(round_shift(dots*score_mul,MULT_FRAC),ACC_MIN,ACC_MAX,np.int32)
        keep = m[:,None,None,:]
        if radius is not None:
            distance = np.abs(np.arange(queries)[:,None] - np.arange(keys))
            keep = keep & (distance <= radius)
        largest = np.where(keep,logits,ACC_MIN).max(axis=-1,keepdims=True)
        # 유효 위치의 차는 음이 아니며 s32 양 끝의 차도 u32에 들어간다.
        delta = np.subtract(largest,logits,dtype=np.uint32,casting="unsafe")
        np.minimum(delta,_EXP_LIMIT,out=delta)
        exp = _EXP[delta]
        np.copyto(exp,0,where=~keep)
        # 부호 있는 내적 커널을 사용하되 U8 가중치의 원점을 정확히 복원한다.
        shifted = (exp ^ 128).view(np.int8)
        acc = self.dot(shifted,c).astype(np.int64) + 128*c.sum(axis=-2,keepdims=True)
        denom = np.maximum(1,exp.sum(axis=-1,keepdims=True,dtype=np.int64))
        inverse = round_div(mix_mul<<ATTENTION_RECIP_FRAC,denom)
        ctx = narrow(round_shift(acc*inverse,MULT_FRAC+ATTENTION_RECIP_FRAC),
                     ACT_MIN,ACT_MAX,np.int8)
        x = ctx.transpose(0,2,1,3).reshape(batches,queries,width)
        return x[0] if single else x

    @staticmethod
    def token_rows(ids, table):
        ids = checked(ids,0,len(table)-1,np.int64)
        return i8(table)[ids]

    @staticmethod
    def split(x, parts):
        return np.split(x,parts,axis=-1)

    @staticmethod
    def rotary(x, heads, sine, cosine, *, wide=False):
        a = checked(x,RESIDUAL_MIN,RESIDUAL_MAX,np.int16) if wide else i8(x)
        group = a.reshape(*a.shape[:-1],heads,a.shape[-1]//heads).astype(np.int32)
        left,right = np.split(group,2,axis=-1)
        s,c = (np.asarray(v[:a.shape[-2]],dtype=np.int32)[:,None,:] for v in (sine,cosine))
        out = np.concatenate((left*c-right*s,right*c+left*s),axis=-1)
        return narrow(round_shift(out,ROPE_FRAC),np.iinfo(a.dtype).min,np.iinfo(a.dtype).max,a.dtype).reshape(a.shape)

    @staticmethod
    def geglu(x, table, multiplier):
        a,b = NumpyOps.split(x,2)
        product = NumpyOps.gelu(a,table).astype(np.int64)*b
        return narrow(round_shift(product*multiplier,MULT_FRAC),ACT_MIN,ACT_MAX,np.int8)

    @staticmethod
    def masked_mean(x, valid, multiplier, *, wide=False):
        data = checked(x,RESIDUAL_MIN,RESIDUAL_MAX,np.int64)
        keep = np.asarray(valid)
        if (keep.dtype != np.bool_ or keep.shape != data.shape[:-1] or data.shape[-2]>POSITIONS
                or not keep.any(axis=-1).all()):
            raise ValueError("평균에 넣을 토큰 마스크가 맞지 않는다")
        total = (data*keep[...,None]).sum(axis=-2,keepdims=True)
        count = keep.sum(axis=-1,keepdims=True)[...,None]
        inverse = round_div(multiplier<<MEAN_RECIP_FRAC,count)
        result = round_shift(total*inverse,MULT_FRAC+MEAN_RECIP_FRAC)
        return narrow(result,RESIDUAL_MIN,RESIDUAL_MAX,np.int16) if wide else narrow(result,ACT_MIN,ACT_MAX,np.int8)

    @staticmethod
    def narrow_activation(x):
        return narrow(round_shift(x.astype(np.int32),MODERN_NARROW_SHIFT),ACT_MIN,ACT_MAX,np.int8)

    @staticmethod
    def dynamic_activation(x):
        data = x.astype(np.int32)
        shifts = np.searchsorted(_DYNAMIC_LIMITS,np.abs(data).max(axis=-1,keepdims=True))
        return round_div(data,1 << shifts).astype(np.int8),shifts

    def linear16(self, x, coeff, wide=True, *, input_shift=0):
        """s48 사상. s16 입력은 부호 상위 바이트와 원점을 옮긴 하위 바이트를 정확히 합친다."""
        w,b,m = coeff
        wt=i8(w).T
        x=np.asarray(x)
        if x.dtype == np.int8:
            acc=self.dot(x,wt).astype(np.int64)
        else:
            data=checked(x,RESIDUAL_MIN,RESIDUAL_MAX,np.int16)
            hi=(data>>8).astype(np.int8)
            lo=(data.astype(np.uint8)^128).view(np.int8)
            hi_result,lo_result=np.split(self.dot(np.concatenate((hi,lo),axis=-2),wt),2,axis=-2)
            acc=(hi_result.astype(np.int64)<<8)+lo_result+128*wt.sum(axis=0,dtype=np.int64)
        acc <<= input_shift
        if b is not None:
            acc+=b
        limit=1<<(WIDE_ACC_BITS-1)
        acc=np.clip(acc,-limit,limit-1)
        if m is None:
            return acc
        result=round_shift(acc*m,WIDE_MULT_FRAC)
        return narrow(result,RESIDUAL_MIN,RESIDUAL_MAX,np.int16) if wide else narrow(result,ACT_MIN,ACT_MAX,np.int8)

    @staticmethod
    def wide_residual(x,y,m):
        a,b = (checked(z,RESIDUAL_MIN,RESIDUAL_MAX,np.int64) for z in (x,y))
        return narrow(round_shift(a*m[0]+b*m[1],MULT_FRAC),RESIDUAL_MIN,RESIDUAL_MAX,np.int16)

    @staticmethod
    def interpolated(table,delta,step):
        bits=step.bit_length()-1
        index,fraction=delta>>bits,delta&(step-1)
        values=np.asarray(table,dtype=np.int32)
        base=values[index]
        return base+round_shift((values[index+1]-base)*fraction,bits)

    @staticmethod
    def gelu16(x, table):
        return NumpyOps.interpolated(table,x.astype(np.int32)-RESIDUAL_MIN,WIDE_GELU_STEP).astype(np.int16)

    @staticmethod
    def geglu16(x, table, m, *, narrow_arms=False):
        a,b=NumpyOps.split(x,2)
        shift = MODERN_NARROW_SHIFT if narrow_arms else 0
        if narrow_arms:
            a = NumpyOps.narrow_activation(a).astype(np.int16) << shift
            b = NumpyOps.narrow_activation(b)
        a = NumpyOps.gelu16(a,table)
        if narrow_arms:
            a = NumpyOps.narrow_activation(a)
        y = a.astype(np.int64)*b
        return narrow(round_shift(y*m,WIDE_MULT_FRAC-2*shift),RESIDUAL_MIN,RESIDUAL_MAX,np.int16)

    @staticmethod
    def attention16(q,k,v,heads,logit_gain,valid,table,radius, *, narrow_qkv=False):
        """s48 두 내적의 절댓값 합은 2**53 미만이라 FP64로도 정수와 일치한다."""
        shift = MODERN_NARROW_SHIFT if narrow_qkv else 0
        if narrow_qkv:
            q,k,v = (NumpyOps.narrow_activation(z) for z in (q,k,v))
        single=q.ndim==2
        if single:
            q,k,v,valid=(np.asarray(z)[None,...] for z in (q,k,v,valid))
        batch, length, width=q.shape
        q,k,v=(z.reshape(batch,length,heads,width//heads).transpose(0,2,1,3)
               for z in (q,k,v))
        raw=(q.astype(np.float64)@k.swapaxes(-1,-2).astype(np.float64)).astype(np.int64)
        keep=valid[:,None,None,:]
        if radius is not None:
            ix=np.arange(length)
            keep=keep & (np.abs(ix[:,None]-ix)<=radius)
        peak=np.where(keep,raw,-(1<<47)).max(axis=-1,keepdims=True)
        # 지운 값과 전부 지운 행은 거리의 곱셈에도 넣지 않는다.
        dist=np.where(keep,peak-raw,0)
        scaled=round_shift(dist*np.asarray(logit_gain,dtype=np.int64)[None,:,None,None],WIDE_LOGIT_FRAC-2*shift)
        delta=np.minimum(scaled,65535)
        exp=NumpyOps.interpolated(table,delta,WIDE_EXP_STEP)
        np.copyto(exp,0,where=~keep)
        mass=np.maximum(1,exp.sum(axis=-1,keepdims=True,dtype=np.int64))
        inv=round_div(1<<WIDE_MIX_RECIP_FRAC,mass)
        acc=(exp.astype(np.float64)@v.astype(np.float64)).astype(np.int64)
        ctx=narrow(round_shift(acc*inv,WIDE_MIX_RECIP_FRAC-shift),RESIDUAL_MIN,RESIDUAL_MAX,np.int16)
        result=ctx.transpose(0,2,1,3).reshape(batch,length,width)
        return result[0] if single else result
