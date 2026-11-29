"""선택 검증 경로. numpy 정수 배열로 같은 연산을 하고 품질 도구에서만 빠른 정수 내적을 끼운다."""
from math import isqrt

import numpy as np

from integer import lookup
from params import (
    ACC_MAX, ACC_MIN, ACT_MAX, ACT_MIN, HIDDEN, LOGIT_FRAC, LUT_FRAC, MULT_FRAC,
    NORM_AFFINE_FRAC, NORM_ROOT_FRAC, NORM_VALUE_FRAC, POSITIONS,
    RESIDUAL_MAX, RESIDUAL_MIN,
)
from tables import EXP_U8

# Q8의 모든 유효한 간격을 순수 정수 보간으로 채웠다. 그 뒤에는 전부 0이다.
_EXP_LIMIT = (len(EXP_U8)-1) << (LOGIT_FRAC-LUT_FRAC)
_EXP = np.array([lookup(EXP_U8,i,LOGIT_FRAC) for i in range(_EXP_LIMIT+1)], dtype=np.uint8)


def round_shift(x, shift):
    return np.where(x < 0, -1, 1) * ((np.abs(x) + (1 << (shift-1))) >> shift)


def round_div(x, den):
    return np.where(x < 0, -1, 1) * ((np.abs(x) + den//2) // den)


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


class NumpyOps:
    """순수 numpy 내적이나 같은 비트의 행렬 커널을 공유하는 배열 경로."""

    def __init__(self, dot=numpy_dot):
        self.dot = dot

    def linear_acc(self, x, weight, bias):
        x,w = i8(x),i8(weight)
        b = checked(bias,ACC_MIN,ACC_MAX,np.int64)
        if (x.ndim not in (2,3) or w.ndim != 2 or x.shape[-1] != w.shape[-1] or b.shape != (w.shape[0],)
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
    def residual(a, b, multipliers):
        x,y = i8(a),i8(b)
        if x.shape != y.shape:
            raise ValueError("잔차 크기가 다르다")
        m,n = checked(multipliers,0,ACC_MAX,np.int64)
        return narrow(round_shift(x.astype(np.int64)*m+y.astype(np.int64)*n,MULT_FRAC),
                      RESIDUAL_MIN,RESIDUAL_MAX,np.int16)

    @staticmethod
    def layer_norm(x, coeff):
        gamma,beta,eps = coeff
        t = checked(x,RESIDUAL_MIN,RESIDUAL_MAX,np.int64)
        width = t.shape[-1]
        gamma,beta = (checked(v,ACC_MIN,ACC_MAX,np.int64) for v in (gamma,beta))
        if width > HIDDEN or gamma.shape != (width,) or beta.shape != (width,) or type(eps) is not int or not 1 <= eps <= ACC_MAX:
            raise ValueError("층 정규화의 폭이나 계수가 맞지 않는다")
        sums = t.sum(axis=-1,keepdims=True)
        var = width*(t*t).sum(axis=-1,keepdims=True) - sums*sums + eps
        roots = np.fromiter((isqrt(int(v) << (2*NORM_ROOT_FRAC)) for v in var.flat),
                            dtype=np.int64,count=var.size).reshape(var.shape)
        scaled = round_div((width*t-sums) << (NORM_ROOT_FRAC+NORM_VALUE_FRAC),roots)
        y = scaled*gamma + (beta << NORM_VALUE_FRAC)
        return narrow(round_shift(y,NORM_AFFINE_FRAC+NORM_VALUE_FRAC),ACT_MIN,ACT_MAX,np.int8)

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

    def attention(self, q, k, v, heads, logit_multiplier, context_multiplier, valid):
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
                or heads <= 0 or width > HIDDEN or width % heads
                or m.dtype != np.bool_ or m.shape != (batches,keys) or not m.any(axis=-1).all()):
            raise ValueError("주의 헤드, 입력 차원 또는 마스크가 맞지 않는다")
        a,b,c = (x.reshape(batches,x.shape[1],heads,width//heads).transpose(0,2,1,3) for x in (a,b,c))
        if any(type(m) is not int or not 0 <= m <= ACC_MAX for m in (logit_multiplier,context_multiplier)):
            raise ValueError("주의 배율 폭이 맞지 않는다")
        dots = self.dot(a,b.swapaxes(-1,-2)).astype(np.int64)
        logits = np.clip(round_shift(dots*logit_multiplier,MULT_FRAC),ACC_MIN,ACC_MAX)
        keep = m[:,None,None,:]
        largest = np.where(keep,logits,ACC_MIN).max(axis=-1,keepdims=True)
        exp = np.where(keep,_EXP[np.minimum(np.maximum(largest-logits,0),_EXP_LIMIT)],0).astype(np.uint8)
        # 부호 있는 내적 커널을 사용하되 U8 가중치의 원점을 정확히 복원한다.
        shifted = (exp ^ 128).view(np.int8)
        acc = self.dot(shifted,c).astype(np.int64) + 128*c.sum(axis=-2,keepdims=True)
        ctx = narrow(round_div(acc*context_multiplier,exp.sum(axis=-1,keepdims=True,dtype=np.int64)<<MULT_FRAC),
                     ACT_MIN,ACT_MAX,np.int8)
        x = ctx.transpose(0,2,1,3).reshape(batches,queries,width)
        return x[0] if single else x
