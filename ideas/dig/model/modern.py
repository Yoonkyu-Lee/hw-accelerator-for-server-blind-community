"""ModernBERT의 정수 읽기 차례. 부채널 방어 없이 계수 파일의 정수 약속을 따른다."""
import integer
import precision
from params import MODERN_GLOBAL_EVERY, MODERN_LOCAL_RADIUS


def layer_radius(layer):
    """배포 층 번호는 0부터다. 정한 간격마다 모든 키를 본다."""
    return MODERN_LOCAL_RADIUS if layer%MODERN_GLOBAL_EVERY else None


def encoder_layer(x, valid, layer, heads, rope, *, ops=integer):
    """s8 또는 s16 남김에 사전 정규화·RoPE 주의·GeGLU를 적용해 s16을 낸다."""
    before = layer["attention_norm"]
    y = x if before is None else ops.layer_norm(x,before)
    q,k,v = ops.split(ops.linear(y,layer["qkv"]),3)
    sine,cosine = rope
    q = ops.rotary(q,heads,sine,cosine)
    k = ops.rotary(k,heads,sine,cosine)
    ctx = ops.attention(q,k,v,heads,layer["logit_mul"],layer["context_mul"],valid,radius=layer["radius"])
    x = ops.residual(x,ops.linear(ctx,layer["attention_output"]),layer["attention_add"],wide=True)
    y = ops.linear(ops.layer_norm(x,layer["mlp_norm"]),layer["mlp_in"])
    y = ops.geglu(y,layer["gelu"],layer["gate_mul"])
    return ops.residual(x,ops.linear(y,layer["mlp_out"]),layer["mlp_add"],wide=True)


def encode(ids, valid, network, *, ops=integer):
    """낱말 s8 임베딩에서 유효 토큰 전체의 최종 s16 정규화 행을 얻는다."""
    if "precision" in network:
        return precision.encode(ids,valid,network,ops=None if ops is integer else ops)
    x = ops.layer_norm(ops.token_rows(ids,network["embedding"]),network["embedding_norm"])
    for layer in network["layers"]:
        rope = network["rope_global"] if layer["radius"] is None else network["rope_local"]
        x = encoder_layer(x,valid,layer,network["heads"],rope,ops=ops)
    return ops.layer_norm(x,network["final_norm"],wide=True)


def score_rows(ids, valid, network, *, ops=integer):
    """평균과 분류의 s48 점수. 이전 s8 묶음은 s32이며 단위는 score_scale_q48 / 2**48이다."""
    if "precision" in network:
        return precision.score_rows(ids,valid,network,ops=None if ops is integer else ops)
    x = ops.masked_mean(encode(ids,valid,network,ops=ops),valid,network["mean_mul"])
    x = ops.gelu(ops.linear(x,network["pooler"]),network["head_gelu"])
    x = ops.layer_norm(x,network["head_norm"])
    return ops.linear_acc(x,*network["classifier"])


def score(ids, valid, network):
    """한 쌍의 정수 점수 한 건."""
    return score_rows(ids,valid,network)[0][0]
