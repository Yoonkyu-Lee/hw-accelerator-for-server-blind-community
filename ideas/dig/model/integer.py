"""정수 추론의 비트 정답. 시간이나 부채널 방어는 구현 범위 밖이다.

I-BERT의 정수 비선형화와 GELU의 원식을 따른다. 여기서는 exp/GELU/tanh를
선형 보간 표로, 층 정규화를 정수 제곱근으로 구현한다.
https://proceedings.mlr.press/v139/kim21d.html
https://arxiv.org/abs/1606.08415
들어오는 지정 폭은 검사하고, 연산 결과는 명시한 폭으로 끝에서 한 번 포화한다.
"""
from math import isqrt

from params import (
    ACC_MAX, ACC_MIN, ACT_MAX, ACT_MIN, ACTIVATION_FRAC, ATTENTION_RECIP_FRAC, MODERN_HIDDEN,
    LOGIT_FRAC, LUT_FRAC, MEAN_RECIP_FRAC, MULT_FRAC, NORM_AFFINE_FRAC, NORM_RECIP_FRAC,
    NORM_ROOT_FRAC, NORM_VALUE_FRAC, POSITIONS, PROB_MAX, RESIDUAL_MAX, RESIDUAL_MIN, ROPE_FRAC, SCALE_FRAC,
)
from tables import EXP_U8, GELU_TAIL_Q12, TANH_Q12


def round_div(x, den):
    """분모가 양수인 정수 나눗셈. 가장 가까운 정수로, 정확히 절반이면 0에서 멀어지게."""
    if type(x) is not int or type(den) is not int or den <= 0:
        raise ValueError("양수 분모와 정수 분자가 필요하다")
    rounded = (abs(x) + den // 2) // den
    return -rounded if x < 0 else rounded


def round_shift(x, shift):
    """부호 있는 정수를 2**shift로 나눈다. 절반은 0에서 멀어지게."""
    if type(x) is not int or type(shift) is not int or shift < 0:
        raise ValueError("정수와 음이 아닌 밀기 폭이 필요하다")
    if shift == 0:
        return x
    rounded = (abs(x) + (1 << (shift - 1))) >> shift
    return -rounded if x < 0 else rounded


def sat(x, low, high):
    """수학적 정수를 명시한 양 끝에 포화한다."""
    return min(high, max(low, x))


def values(data, low, high):
    """넘치는 정수와 정수 아닌 입력을 경계에서 거부한다."""
    if any(type(x) is not int or not low <= x <= high for x in data):
        raise ValueError(f"지정한 정수 폭 밖의 입력 ({low}~{high})")


def matrix(rows, low=ACT_MIN, high=ACT_MAX):
    """비어 있지 않은 행렬의 행 너비와 입력 범위를 확인한다."""
    if not rows or not rows[0]:
        raise ValueError("빈 행렬")
    width = len(rows[0])
    for row in rows:
        if len(row) != width:
            raise ValueError("행 너비가 다르다")
        values(row, low, high)
    return width


def requantize(acc, multiplier):
    """s32 누산 × u31 Q23 계수 → 절반은 0 밖으로 반올림 → s8 포화."""
    values((acc,), ACC_MIN, ACC_MAX)
    values((multiplier,), 0, ACC_MAX)
    return sat(round_shift(acc * multiplier, MULT_FRAC), ACT_MIN, ACT_MAX)


def linear_acc(x, weight, bias):
    """s8 입력·출력별 s8 가중치와 선택 s32 편향 → s32. 내적 뒤 한 번 포화."""
    width = matrix(x)
    if bias is None:
        bias = [0]*len(weight)
    if width != matrix(weight) or len(weight) != len(bias) or width > ACC_MAX // (ACT_MIN * ACT_MIN):
        raise ValueError("내적의 폭, 출력 수 또는 누산 범위가 맞지 않는다")
    values(bias, ACC_MIN, ACC_MAX)
    return [[sat(sum(a * b for a, b in zip(row, column)) + c, ACC_MIN, ACC_MAX)
             for column, c in zip(weight, bias)] for row in x]


def linear(x, coeff):
    """s8 입력에 s8 가중치, s32 편향, 출력별 u31 Q23을 적용해 s8을 얻는다."""
    weight, bias, multipliers = coeff
    if len(multipliers) != len(weight):
        raise ValueError("출력별 배율 수가 다르다")
    acc = linear_acc(x, weight, bias)
    return [[requantize(x,m) for x,m in zip(row,multipliers)] for row in acc]


def residual(a, b, multipliers, *, wide=False):
    """s8 또는 s16 남김과 s8 가지를 각각 u31 Q23으로 정렬해 더하고 s16으로 포화한다."""
    low, high = (RESIDUAL_MIN, RESIDUAL_MAX) if wide else (ACT_MIN, ACT_MAX)
    if matrix(a,low,high) != matrix(b) or len(a) != len(b) or len(multipliers) != 2:
        raise ValueError("잔차 크기나 배율 수가 다르다")
    values(multipliers, 0, ACC_MAX)
    m, n = multipliers
    return [[sat(round_shift(x * m + y * n, MULT_FRAC), RESIDUAL_MIN, RESIDUAL_MAX)
             for x, y in zip(row, other)] for row, other in zip(a, b)]


def embedding(ids, types, coeff):
    """토큰·위치·구분 세 s8 행을 u31 Q23 계수로 정렬한 뒤 합산해 s16으로 포화한다."""
    word, position, segment, multipliers = coeff
    if not ids or len(ids) > len(position) or len(ids) != len(types) or len(multipliers) != 3:
        raise ValueError("임베딩 입력의 길이가 맞지 않는다")
    values(ids, 0, len(word)-1)
    values(types, 0, len(segment)-1)
    values(multipliers, 0, ACC_MAX)
    a, b, c = [word[i] for i in ids], position[:len(ids)], [segment[i] for i in types]
    if matrix(a) != matrix(b) or matrix(a) != matrix(c):
        raise ValueError("임베딩 벡터의 폭이 맞지 않는다")
    x, y, z = multipliers
    return [[sat(round_shift(v*x+p*y+t*z, MULT_FRAC), RESIDUAL_MIN, RESIDUAL_MAX)
             for v, p, t in zip(w, s, k)] for w, s, k in zip(a,b,c)]


def lookup(table, x, fractional_bits):
    """0 이상의 고정소수점 위치를 선형 보간한다. 마지막 칸부터는 표 끝의 값이다."""
    bits = fractional_bits - LUT_FRAC
    index, fraction = divmod(x, 1 << bits)
    if index >= len(table) - 1:
        return table[-1]
    a, b = table[index:index+2]
    return a + round_shift((b-a)*fraction, bits)


def activation_table(kind, scale_in, scale_out):
    """Q24 양의 두 배율로 s8→s8의 GELU 또는 tanh 표를 만든다. 표 주소는 입력+128."""
    values((scale_in, scale_out), 1, ACC_MAX)
    if kind not in ("gelu", "tanh"):
        raise ValueError("비선형 표의 종류를 모른다")
    table = []
    for i in range(ACT_MIN, ACT_MAX+1):
        x = round_shift(i*scale_in, SCALE_FRAC-ACTIVATION_FRAC)
        if kind == "gelu":
            y = max(0, x) - lookup(GELU_TAIL_Q12, abs(x), ACTIVATION_FRAC)
        else:
            y = lookup(TANH_Q12, abs(x), ACTIVATION_FRAC)
            if x < 0:
                y = -y
        table.append(sat(round_div(y << (SCALE_FRAC-ACTIVATION_FRAC), scale_out), ACT_MIN, ACT_MAX))
    return table


def activation(x, table):
    """s8 입력을 256개 s8 출력의 사전 계산 GELU 또는 tanh 표로 바꾼다."""
    matrix(x)
    if len(table) != ACT_MAX-ACT_MIN+1:
        raise ValueError("활성 표의 길이가 맞지 않는다")
    values(table, ACT_MIN, ACT_MAX)
    return [[table[v-ACT_MIN] for v in row] for row in x]


gelu = tanh = activation


def layer_norm(x, coeff, *, wide=False):
    """s16 행 → s8/s16. 행마다 u43(2**42) ÷ u32 Q7 제곱근을 절반 올림해 u36 Q42로 쓴다."""
    gamma, beta, epsilon = coeff  # s32/s40 Q18 감마·베타와 u31 분산 분자 보정.
    width = matrix(x, RESIDUAL_MIN, RESIDUAL_MAX)
    if beta is None:
        beta = [0]*width
    if width > MODERN_HIDDEN or len(gamma) != width or len(beta) != width:
        raise ValueError("층 정규화의 폭이 맞지 않는다")
    coeff_limit = 1<<39 if wide else ACC_MAX+1
    values(gamma,-coeff_limit,coeff_limit-1)
    values(beta,-coeff_limit,coeff_limit-1)
    values((epsilon,), 1, ACC_MAX)
    out = []
    low, high = (RESIDUAL_MIN, RESIDUAL_MAX) if wide else (ACT_MIN, ACT_MAX)
    for row in x:
        total = sum(row)
        variance = width*sum(v*v for v in row) - total*total + epsilon
        root = isqrt(variance << (2*NORM_ROOT_FRAC))
        inverse = round_div(1<<NORM_RECIP_FRAC,root)
        scaled = [round_shift((width*v-total)*inverse,NORM_RECIP_FRAC-NORM_ROOT_FRAC-NORM_VALUE_FRAC)
                  for v in row]
        out.append([sat(round_shift(v*g + (b << NORM_VALUE_FRAC), NORM_AFFINE_FRAC+NORM_VALUE_FRAC),
                        low, high) for v,g,b in zip(scaled,gamma,beta)])
    return out


def softmax(logits, valid):
    """s32 Q8 점수를 안정화해 U8 exp 가중치와 U17 행 합을 낸다. 실제 확률은 가중치/행 합."""
    if not logits or len(logits) != len(valid) or len(logits) > POSITIONS or not any(valid):
        raise ValueError("유효한 키가 없거나 마스크 길이가 다르다")
    values(logits, ACC_MIN, ACC_MAX)
    if any(type(k) is not bool for k in valid):
        raise ValueError("마스크는 참과 거짓으로 준다")
    largest = max(s for s, ok in zip(logits, valid) if ok)
    weights = [lookup(EXP_U8, largest-s, LOGIT_FRAC) if ok else 0 for s,ok in zip(logits, valid)]
    return weights, sum(weights)


def weighted_values(weights, value, multiplier, denom=None):
    """U8·s8 내적 → s8. 행마다 u55(Q23 배율<<24) ÷ u17 exp 합을 절반 올림한 역배율을 쓴다."""
    matrix(value)
    values(weights, 0, PROB_MAX)
    values((multiplier,), 0, ACC_MAX)
    if denom is None:
        denom = sum(weights)
    if not denom or len(value) != len(weights) or len(weights) > POSITIONS:
        raise ValueError("값 섞기의 길이나 가중치 합이 맞지 않는다")
    inverse = round_div(multiplier<<ATTENTION_RECIP_FRAC,denom)
    return [sat(round_shift(sum(w*v for w,v in zip(weights,col))*inverse,MULT_FRAC+ATTENTION_RECIP_FRAC),ACT_MIN,ACT_MAX)
            for col in zip(*value)]


def attention_window(length, row, radius):
    """토큰 순서대로 볼 수 있는 키의 반열린 구간. 양쪽 경계의 거리도 포함한다."""
    return (0,length) if radius is None else (max(0,row-radius),min(length,row+radius+1))


def attention(q, k, v, heads, logit_multiplier, context_multiplier, valid, *, radius=None):
    """s8 질의·키·값 → s32 Q8·U8 exp → s8 문맥. 두 Q23 배율은 헤드마다 줄 수 있다."""
    width = matrix(q)
    if (heads <= 0 or width > MODERN_HIDDEN or width % heads or matrix(k) != width or matrix(v) != width or
            not len(q) <= len(k) == len(v) == len(valid) <= POSITIONS):
        raise ValueError("주의 헤드나 입력 차원이 맞지 않는다")
    score_mul = [logit_multiplier]*heads if type(logit_multiplier) is int else logit_multiplier
    mix_mul = [context_multiplier]*heads if type(context_multiplier) is int else context_multiplier
    if len(score_mul) != heads or len(mix_mul) != heads:
        raise ValueError("주의 배율 수가 헤드 수와 다르다")
    values(score_mul,0,ACC_MAX)
    values(mix_mul,0,ACC_MAX)
    size = width // heads
    result = [[] for _ in q]
    for head,start in enumerate(range(0,width,size)):
        keys = [row[start:start+size] for row in k]
        content = [row[start:start+size] for row in v]
        for i, (row, out) in enumerate(zip(q, result)):
            a = row[start:start+size]
            lo, hi = attention_window(len(k),i,radius)
            keep = valid[lo:hi]
            if radius is not None and not any(keep):
                out.extend([0]*size)
                continue
            logits = [sat(round_shift(sum(x*y for x,y in zip(a,b))*score_mul[head], MULT_FRAC), ACC_MIN, ACC_MAX)
                      for b in keys[lo:hi]]
            weights, weight_sum = softmax(logits, keep)
            out.extend(weighted_values(weights,content[lo:hi],mix_mul[head],weight_sum))
    return result


def first(x):
    """s8 토큰 행렬의 첫 행(분류 토큰)만 돌려준다."""
    return x[:1]


def token_rows(ids, table):
    """토큰 정수 번호마다 한 행을 읽는다. ModernBERT 임베딩은 s8 낱말 행만 저장한다."""
    values(ids,0,len(table)-1)
    out = [table[i] for i in ids]
    matrix(out)
    return out


def split(x, parts):
    """s8 행의 마지막 축을 같은 폭으로 가른다. 융합 QKV와 GeGLU에서 배열 순서를 보존한다."""
    width = len(x[0])//parts
    return tuple([row[i:i+width] for row in x] for i in range(0,len(x[0]),width))


def rotary(x, heads, sine, cosine, *, wide=False):
    """s8/s16 Q·K의 헤드별 앞·뒤를 s16 Q14 sin/cos로 돌려 같은 폭에 한 번 반올림한다."""
    width = len(x[0])//heads
    half = width//2
    low,high = (RESIDUAL_MIN,RESIDUAL_MAX) if wide else (ACT_MIN,ACT_MAX)
    out = []
    for row, ss, cc in zip(x,sine[:len(x)],cosine[:len(x)],strict=True):
        rotated = []
        for i in range(0,len(row),width):
            a,b = row[i:i+half],row[i+half:i+width]
            for left,right,sign in ((a,b,-1),(b,a,1)):
                rotated.extend(sat(round_shift(v*c+sign*w*s,ROPE_FRAC),low,high)
                               for v,w,s,c in zip(left,right,ss,cc,strict=True))
        out.append(rotated)
    return out


def geglu(x, table, multiplier):
    """앞 s8 절반은 GELU s8 표로, 뒤 s8 절반은 그대로. 곱 s16에 u31 Q23을 적용해 s8."""
    a,b = split(x,2)
    return [[requantize(v*w,multiplier) for v,w in zip(aa,bb)] for aa,bb in zip(gelu(a,table),b)]


def masked_mean(x, valid, multiplier, *, wide=False):
    """s16 유효 행의 평균 → s8/s16. u46(Q23 배율<<15) ÷ u10 토큰 수를 절반 올림해 공유한다."""
    matrix(x,RESIDUAL_MIN,RESIDUAL_MAX)
    if len(x) != len(valid) or len(x)>POSITIONS or not any(valid) or any(type(b) is not bool for b in valid):
        raise ValueError("평균에 넣을 토큰 마스크가 맞지 않는다")
    values((multiplier,),0,ACC_MAX)
    kept = [row for row, ok in zip(x,valid) if ok]
    inverse = round_div(multiplier<<MEAN_RECIP_FRAC,len(kept))
    low,high = (RESIDUAL_MIN,RESIDUAL_MAX) if wide else (ACT_MIN,ACT_MAX)
    return [[sat(round_shift(sum(col)*inverse,MULT_FRAC+MEAN_RECIP_FRAC),low,high) for col in zip(*kept)]]
