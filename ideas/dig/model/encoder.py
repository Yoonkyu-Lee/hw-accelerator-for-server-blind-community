"""첫 토큰을 읽는 MiniLM/BERT의 정수 인코더와 분류 헤드."""
import integer


def encoder_layer(x, layer, heads, valid, *, ops=integer):
    """s8 토큰 행을 받는 후정규화 인코더 층. 출력도 s8이며 배율은 층의 계수에 있다."""
    q = ops.linear(x, layer["query"])
    k = ops.linear(x, layer["key"])
    v = ops.linear(x, layer["value"])
    ctx = ops.attention(q,k,v,heads,layer["logit_mul"],layer["context_mul"],valid)
    attn = ops.linear(ctx,layer["attention_output"])
    x = ops.layer_norm(ops.residual(x,attn,layer["attention_add"]),layer["attention_norm"])
    y = ops.gelu(ops.linear(x,layer["ffn_up"]),layer["gelu"])
    y = ops.linear(y,layer["ffn_down"])
    return ops.layer_norm(ops.residual(x,y,layer["ffn_add"]),layer["ffn_norm"])


def encode(ids, types, valid, network, *, ops=integer):
    """토큰·구분 번호와 키 마스크 → 마지막 층의 s8 토큰 행."""
    x = ops.layer_norm(ops.embedding(ids, types, network["embedding"]), network["embedding_norm"])
    for layer in network["layers"]:
        x = encoder_layer(x,layer,network["heads"],valid,ops=ops)
    return x


def score_rows(ids, types, valid, network, *, ops=integer):
    """CLS 사상과 tanh 뒤 최종 s32 누산 점수 행. 실수 단위는 score_scale_q48/2**48."""
    x = encode(ids, types, valid, network, ops=ops)
    x = ops.tanh(ops.linear(ops.first(x),network["pooler"]),network["tanh"])
    weight,bias = network["classifier"]
    return ops.linear_acc(x,weight,bias)


def score(ids, types, valid, network):
    """한 쌍의 s32 점수 한 건."""
    return score_rows(ids,types,valid,network)[0][0]
