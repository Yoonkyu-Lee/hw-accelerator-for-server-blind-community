"""첫 토큰을 읽는 MiniLM/BERT의 정수 인코더와 분류 헤드."""
import integer


def encoder_layer(x, layer, heads, valid, *, ops=integer, first_only=False):
    """s8 인코더 층. 첫 토큰만 출력할 때에도 모든 키와 값을 읽는다."""
    query_rows = ops.first(x) if first_only else x
    q = ops.linear(query_rows, layer["query"])
    k = ops.linear(x, layer["key"])
    v = ops.linear(x, layer["value"])
    ctx = ops.attention(q,k,v,heads,layer["logit_mul"],layer["context_mul"],valid)
    attn = ops.linear(ctx,layer["attention_output"])
    x = ops.layer_norm(ops.residual(query_rows,attn,layer["attention_add"]),layer["attention_norm"])
    y = ops.gelu(ops.linear(x,layer["ffn_up"]),layer["gelu"])
    y = ops.linear(y,layer["ffn_down"])
    return ops.layer_norm(ops.residual(x,y,layer["ffn_add"]),layer["ffn_norm"])


def encode(ids, types, valid, network, *, ops=integer):
    """토큰·구분 번호와 키 마스크 → 마지막 층의 첫 s8 토큰 행."""
    x = ops.layer_norm(ops.embedding(ids, types, network["embedding"]), network["embedding_norm"])
    layers = network["layers"]
    if not layers:
        return ops.first(x)
    for layer in layers[:-1]:
        x = encoder_layer(x, layer, network["heads"], valid, ops=ops)
    return encoder_layer(x, layers[-1], network["heads"], valid, ops=ops, first_only=True)


def score_rows(ids, types, valid, network, *, ops=integer):
    """CLS 사상과 tanh 뒤 최종 s32 누산 점수 행. 실수 단위는 score_scale_q48/2**48."""
    x = encode(ids, types, valid, network, ops=ops)
    x = ops.tanh(ops.linear(x,network["pooler"]),network["tanh"])
    weight,bias = network["classifier"]
    return ops.linear_acc(x,weight,bias)


def score(ids, types, valid, network):
    """한 쌍의 s32 점수 한 건."""
    return score_rows(ids,types,valid,network)[0][0]
