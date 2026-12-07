"""Integer ModernBERT inference using the coefficient file's arithmetic contract. No side-channel defenses."""
import integer
import precision
from params import MODERN_GLOBAL_EVERY, MODERN_LOCAL_RADIUS


def layer_radius(layer):
    """Deployed layer indices start at zero. At fixed intervals a layer attends to every key."""
    return MODERN_LOCAL_RADIUS if layer%MODERN_GLOBAL_EVERY else None


def encoder_layer(x, valid, layer, heads, rope, *, ops=integer):
    """Apply pre-normalization, RoPE attention, and GeGLU to an s8 or s16 residual and return s16."""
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
    """Return final normalized s16 rows for all valid tokens, starting from s8 word embeddings."""
    if "precision" in network:
        return precision.encode(ids,valid,network,ops=None if ops is integer else ops)
    x = ops.layer_norm(ops.token_rows(ids,network["embedding"]),network["embedding_norm"])
    for layer in network["layers"]:
        rope = network["rope_global"] if layer["radius"] is None else network["rope_local"]
        x = encoder_layer(x,valid,layer,network["heads"],rope,ops=ops)
    return ops.layer_norm(x,network["final_norm"],wide=True)


def score_rows(ids, valid, network, *, ops=integer):
    """Compute an s48 score after mean pooling and classification. Older s8 bundles yield s32 in units of score_scale_q48 / 2**48."""
    if "precision" in network:
        return precision.score_rows(ids,valid,network,ops=None if ops is integer else ops)
    x = ops.masked_mean(encode(ids,valid,network,ops=ops),valid,network["mean_mul"])
    x = ops.gelu(ops.linear(x,network["pooler"]),network["head_gelu"])
    x = ops.layer_norm(x,network["head_norm"])
    return ops.linear_acc(x,*network["classifier"])


def score(ids, valid, network):
    """One integer score per pair."""
    return score_rows(ids,valid,network)[0][0]
