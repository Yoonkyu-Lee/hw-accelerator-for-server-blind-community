"""Integer MiniLM/BERT encoder and classification head that reads the first token."""
import integer


def encoder_layer(x, layer, heads, valid, *, ops=integer, first_only=False):
    """An s8 encoder layer. Read every key and value even when only the first output token is needed."""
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
    """Token and segment IDs plus a key mask produce the first s8 token row of the final layer."""
    x = ops.layer_norm(ops.embedding(ids, types, network["embedding"]), network["embedding_norm"])
    layers = network["layers"]
    if not layers:
        return ops.first(x)
    for layer in layers[:-1]:
        x = encoder_layer(x, layer, network["heads"], valid, ops=ops)
    return encoder_layer(x, layers[-1], network["heads"], valid, ops=ops, first_only=True)


def score_rows(ids, types, valid, network, *, ops=integer):
    """Project CLS, apply tanh, and return the final s32 accumulator row. Its real unit is score_scale_q48/2**48."""
    x = encode(ids, types, valid, network, ops=ops)
    x = ops.tanh(ops.linear(x,network["pooler"]),network["tanh"])
    weight,bias = network["classifier"]
    return ops.linear_acc(x,weight,bias)


def score(ids, types, valid, network):
    """One s32 score per pair."""
    return score_rows(ids,types,valid,network)[0][0]
