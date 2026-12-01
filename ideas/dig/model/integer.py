"""Bit-exact golden model for integer inference. Timing and side-channel defenses are out of scope.

Follow the I-BERT integer nonlinearities and the original GELU formula. Here exp, GELU, and tanh use
linearly interpolated tables, while layer normalization uses an integer square root.
https://proceedings.mlr.press/v139/kim21d.html
https://arxiv.org/abs/1606.08415
Check declared widths on input and saturate once to the specified result width.
"""
from math import isqrt

from params import (
    ACC_MAX, ACC_MIN, ACT_MAX, ACT_MIN, ACTIVATION_FRAC, ATTENTION_RECIP_FRAC, MODERN_HIDDEN,
    LOGIT_FRAC, LUT_FRAC, MEAN_RECIP_FRAC, MULT_FRAC, NORM_AFFINE_FRAC, NORM_RECIP_FRAC,
    NORM_ROOT_FRAC, NORM_VALUE_FRAC, POSITIONS, PROB_MAX, RESIDUAL_MAX, RESIDUAL_MIN, ROPE_FRAC, SCALE_FRAC,
)
from tables import EXP_U8, GELU_TAIL_Q12, TANH_Q12


def round_div(x, den):
    """Divide integers with a positive denominator. Round to nearest, with ties away from zero."""
    if type(x) is not int or type(den) is not int or den <= 0:
        raise ValueError("expected a positive denominator and an integer numerator")
    rounded = (abs(x) + den // 2) // den
    return -rounded if x < 0 else rounded


def round_shift(x, shift):
    """Divide a signed integer by 2**shift, with ties away from zero."""
    if type(x) is not int or type(shift) is not int or shift < 0:
        raise ValueError("expected an integer and a nonnegative shift")
    if shift == 0:
        return x
    rounded = (abs(x) + (1 << (shift - 1))) >> shift
    return -rounded if x < 0 else rounded


def sat(x, low, high):
    """Saturate a mathematical integer at the specified bounds."""
    return min(high, max(low, x))


def values(data, low, high):
    """Reject out-of-range integers and non-integers at the boundary."""
    if any(type(x) is not int or not low <= x <= high for x in data):
        raise ValueError(f"input outside the specified integer range ({low}~{high})")


def matrix(rows, low=ACT_MIN, high=ACT_MAX):
    """Check row widths and input ranges of a nonempty matrix."""
    if not rows or not rows[0]:
        raise ValueError("empty matrix")
    width = len(rows[0])
    for row in rows:
        if len(row) != width:
            raise ValueError("row widths differ")
        values(row, low, high)
    return width


def requantize(acc, multiplier):
    """Multiply an s32 accumulator by a u31 Q23 coefficient, round ties away from zero, and saturate to s8."""
    values((acc,), ACC_MIN, ACC_MAX)
    values((multiplier,), 0, ACC_MAX)
    return sat(round_shift(acc * multiplier, MULT_FRAC), ACT_MIN, ACT_MAX)


def linear_acc(x, weight, bias):
    """Accumulate s8 inputs and per-output s8 weights with optional s32 bias. Saturate to s32 once after each dot product."""
    width = matrix(x)
    if bias is None:
        bias = [0]*len(weight)
    if width != matrix(weight) or len(weight) != len(bias) or width > ACC_MAX // (ACT_MIN * ACT_MIN):
        raise ValueError("invalid dot-product width, output count, or accumulator range")
    values(bias, ACC_MIN, ACC_MAX)
    return [[sat(sum(a * b for a, b in zip(row, column)) + c, ACC_MIN, ACC_MAX)
             for column, c in zip(weight, bias)] for row in x]


def linear(x, coeff):
    """Apply s8 weights, s32 biases, and per-output u31 Q23 scales to s8 inputs to produce s8 outputs."""
    weight, bias, multipliers = coeff
    if len(multipliers) != len(weight):
        raise ValueError("scale count does not match output count")
    acc = linear_acc(x, weight, bias)
    return [[requantize(x,m) for x,m in zip(row,multipliers)] for row in acc]


def residual(a, b, multipliers, *, wide=False):
    """Align an s8 or s16 residual and an s8 branch using their u31 Q23 scales, then add and saturate to s16."""
    low, high = (RESIDUAL_MIN, RESIDUAL_MAX) if wide else (ACT_MIN, ACT_MAX)
    if matrix(a,low,high) != matrix(b) or len(a) != len(b) or len(multipliers) != 2:
        raise ValueError("residual sizes or scale count do not match")
    values(multipliers, 0, ACC_MAX)
    m, n = multipliers
    return [[sat(round_shift(x * m + y * n, MULT_FRAC), RESIDUAL_MIN, RESIDUAL_MAX)
             for x, y in zip(row, other)] for row, other in zip(a, b)]


def embedding(ids, types, coeff):
    """Align three s8 token, position, and segment rows with u31 Q23 coefficients, sum them, and saturate to s16."""
    word, position, segment, multipliers = coeff
    if not ids or len(ids) > len(position) or len(ids) != len(types) or len(multipliers) != 3:
        raise ValueError("embedding input lengths do not match")
    values(ids, 0, len(word)-1)
    values(types, 0, len(segment)-1)
    values(multipliers, 0, ACC_MAX)
    a, b, c = [word[i] for i in ids], position[:len(ids)], [segment[i] for i in types]
    if matrix(a) != matrix(b) or matrix(a) != matrix(c):
        raise ValueError("embedding vector widths do not match")
    x, y, z = multipliers
    return [[sat(round_shift(v*x+p*y+t*z, MULT_FRAC), RESIDUAL_MIN, RESIDUAL_MAX)
             for v, p, t in zip(w, s, k)] for w, s, k in zip(a,b,c)]


def lookup(table, x, fractional_bits):
    """Linearly interpolate at a nonnegative fixed-point position. Clamp to the final table entry."""
    bits = fractional_bits - LUT_FRAC
    index, fraction = divmod(x, 1 << bits)
    if index >= len(table) - 1:
        return table[-1]
    a, b = table[index:index+2]
    return a + round_shift((b-a)*fraction, bits)


def activation_table(kind, scale_in, scale_out):
    """Build an s8-to-s8 GELU or tanh table with two positive Q24 scales. The address is input+128."""
    values((scale_in, scale_out), 1, ACC_MAX)
    if kind not in ("gelu", "tanh"):
        raise ValueError("unknown nonlinearity table")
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
    """Map s8 inputs through a precomputed GELU or tanh table with 256 s8 outputs."""
    matrix(x)
    if len(table) != ACT_MAX-ACT_MIN+1:
        raise ValueError("activation table has the wrong length")
    values(table, ACT_MIN, ACT_MAX)
    return [[table[v-ACT_MIN] for v in row] for row in x]


gelu = tanh = activation


def layer_norm(x, coeff, *, wide=False):
    """Map an s16 row to s8 or s16. Per row, divide u43 (2**42) by the u32 Q7 square root and round ties up to u36 Q42."""
    gamma, beta, epsilon = coeff  # s32/s40 Q18 gamma and beta, and a u31 variance numerator correction.
    width = matrix(x, RESIDUAL_MIN, RESIDUAL_MAX)
    if beta is None:
        beta = [0]*width
    if width > MODERN_HIDDEN or len(gamma) != width or len(beta) != width:
        raise ValueError("layer normalization width does not match")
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
    """Stabilize s32 Q8 scores to get u8 exp weights and a u17 row sum. Probability is weight divided by row sum."""
    if not logits or len(logits) != len(valid) or len(logits) > POSITIONS or not any(valid):
        raise ValueError("no valid key or mismatched mask length")
    values(logits, ACC_MIN, ACC_MAX)
    if any(type(k) is not bool for k in valid):
        raise ValueError("mask must contain booleans")
    largest = max(s for s, ok in zip(logits, valid) if ok)
    weights = [lookup(EXP_U8, largest-s, LOGIT_FRAC) if ok else 0 for s,ok in zip(logits, valid)]
    return weights, sum(weights)


def weighted_values(weights, value, multiplier, denom=None):
    """Map u8 by s8 dot products to s8. Use a shared reciprocal per row: divide u55 (Q23 scale << 24) by the u17 exp sum, with ties up."""
    matrix(value)
    values(weights, 0, PROB_MAX)
    values((multiplier,), 0, ACC_MAX)
    if denom is None:
        denom = sum(weights)
    if not denom or len(value) != len(weights) or len(weights) > POSITIONS:
        raise ValueError("value mixing length or weight sum does not match")
    inverse = round_div(multiplier<<ATTENTION_RECIP_FRAC,denom)
    return [sat(round_shift(sum(w*v for w,v in zip(weights,col))*inverse,MULT_FRAC+ATTENTION_RECIP_FRAC),ACT_MIN,ACT_MAX)
            for col in zip(*value)]


def attention_window(length, row, radius):
    """Half-open interval of visible keys in token order, including keys at the distance limit on both sides."""
    return (0,length) if radius is None else (max(0,row-radius),min(length,row+radius+1))


def attention(q, k, v, heads, logit_multiplier, context_multiplier, valid, *, radius=None):
    """Use s8 query, key, and value rows, s32 Q8 scores, and u8 exp weights to produce s8 context. The two Q23 scales can vary by head."""
    width = matrix(q)
    if (heads <= 0 or width > MODERN_HIDDEN or width % heads or matrix(k) != width or matrix(v) != width or
            not len(q) <= len(k) == len(v) == len(valid) <= POSITIONS):
        raise ValueError("attention heads or input dimensions do not match")
    score_mul = [logit_multiplier]*heads if type(logit_multiplier) is int else logit_multiplier
    mix_mul = [context_multiplier]*heads if type(context_multiplier) is int else context_multiplier
    if len(score_mul) != heads or len(mix_mul) != heads:
        raise ValueError("attention scale count does not match head count")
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
    """Return only the first row (classification token) of the s8 token matrix."""
    return x[:1]


def token_rows(ids, table):
    """Look up one row per token ID. ModernBERT stores only s8 word embedding rows."""
    values(ids,0,len(table)-1)
    out = [table[i] for i in ids]
    matrix(out)
    return out


def split(x, parts):
    """Split the last axis into equal-width parts. Preserve array order for fused QKV and GeGLU."""
    width = len(x[0])//parts
    return tuple([row[i:i+width] for row in x] for i in range(0,len(x[0]),width))


def rotary(x, heads, sine, cosine, *, wide=False):
    """Rotate each s8 or s16 Q/K head's two halves using s16 Q14 sin/cos. Round once to the original width."""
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
    """Apply the s8 GELU table to the first s8 half. Multiply by the second half and requantize the s16 product to s8 with u31 Q23."""
    a,b = split(x,2)
    return [[requantize(v*w,multiplier) for v,w in zip(aa,bb)] for aa,bb in zip(gelu(a,table),b)]


def masked_mean(x, valid, multiplier, *, wide=False):
    """Mean of valid s16 rows as s8 or s16. Share u46 (Q23 scale << 15) divided by the u10 token count, with ties up."""
    matrix(x,RESIDUAL_MIN,RESIDUAL_MAX)
    if len(x) != len(valid) or len(x)>POSITIONS or not any(valid) or any(type(b) is not bool for b in valid):
        raise ValueError("token mask does not match the mean input")
    values((multiplier,),0,ACC_MAX)
    kept = [row for row, ok in zip(x,valid) if ok]
    inverse = round_div(multiplier<<MEAN_RECIP_FRAC,len(kept))
    low,high = (RESIDUAL_MIN,RESIDUAL_MAX) if wide else (ACT_MIN,ACT_MAX)
    return [[sat(round_shift(sum(col)*inverse,MULT_FRAC+MEAN_RECIP_FRAC),low,high) for col in zip(*kept)]]
