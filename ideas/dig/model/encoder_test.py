"""Check fixed-seed layers, full model scores, and the optional array implementation."""
import os
import random
import unittest

from encoder import encode, encoder_layer, score, score_rows
from params import MULT_ONE, NORM_AFFINE_ONE, SCALE_ONE
import integer
from integer import activation_table
from weights import load
from weights import unpack_rows

try:
    from fast import NumpyOps
except ModuleNotFoundError as exc:
    if exc.name != "numpy":
        raise
    NumpyOps = None


def network(enabled=True):
    rng = random.Random(127)
    d,f = 4,8

    def table(rows,columns):
        return [[rng.randrange(-128,128) if enabled else 0 for _ in range(columns)] for _ in range(rows)]

    def affine(in_size,out):
        return (table(out,in_size),[rng.randrange(-1024,1024) if enabled else 0 for _ in range(out)],
                [MULT_ONE//out]*out)

    def norm():
        return [19*NORM_AFFINE_ONE]*d,[0]*d,1

    def layer():
        return {
            "query":affine(d,d), "key":affine(d,d), "value":affine(d,d),
            "logit_mul": MULT_ONE//8, "context_mul": MULT_ONE,
            "attention_output":affine(d,d), "attention_add":[MULT_ONE]*2, "attention_norm":norm(),
            "ffn_up":affine(d,f), "gelu":activation_table("gelu",SCALE_ONE//32,SCALE_ONE//32),
            "ffn_down":affine(f,d), "ffn_add":[MULT_ONE]*2, "ffn_norm":norm(),
        }

    return {
        "heads":2, "layers":[layer(),layer()],
        "embedding":(table(9,d),table(6,d),table(2,d),[MULT_ONE]*3),
        "embedding_norm":norm(), "pooler":affine(d,d),
        "tanh":activation_table("tanh",SCALE_ONE//32,SCALE_ONE//127),
        "classifier":affine(d,1)[:2], "score_scale_q48":1,
    }


def full_score_rows(ids, types, valid, model, ops=integer):
    x = ops.layer_norm(ops.embedding(ids, types, model["embedding"]), model["embedding_norm"])
    for layer in model["layers"]:
        x = encoder_layer(x, layer, model["heads"], valid, ops=ops)
    cls = ops.tanh(ops.linear(ops.first(x), model["pooler"]), model["tanh"])
    return ops.linear_acc(cls, *model["classifier"])


class EncoderTest(unittest.TestCase):
    def test_zero_model(self):
        self.assertEqual(score([0,1],[0,1],[True,True],network(False)),0)

    def test_tiny_network_frozen_score_and_padding_keys(self):
        m = network()
        a = score([0,1,2],[0,0,1],[True]*3,m)
        self.assertEqual(a,score([0,1,2,7,8],[0,0,1,1,1],[True,True,True,False,False],m))
        self.assertEqual(a, -21600)

    def test_cls_shortcut_matches_full_score_with_masks_and_lengths(self):
        rng = random.Random(821)
        model = network()
        for length in range(1, 7):
            ids = [rng.randrange(9) for _ in range(length)]
            types = [rng.randrange(2) for _ in ids]
            valid = [False]*(length-1)+[True]
            with self.subTest(length=length):
                self.assertEqual(len(encode(ids, types, valid, model)), 1)
                self.assertEqual(score_rows(ids, types, valid, model),
                                 full_score_rows(ids, types, valid, model))

    def test_attention_uses_all_keys_for_a_single_query(self):
        rows = [[127,-128,48,-64], [-8,50,-15,19], [22,-9,-128,127]]
        args = (rows,rows,2,MULT_ONE//8,MULT_ONE,[True,False,True])
        self.assertEqual(integer.attention(rows[:1], *args),
                         integer.attention(rows, *args)[:1])

    @unittest.skipUnless(os.environ.get("DIG_MINILM_BUNDLE"), "Set DIG_MINILM_BUNDLE to compare with the published weights")
    @unittest.skipIf(NumpyOps is None, "Optional NumPy is unavailable")
    def test_public_minilm_same_bits_with_cls_shortcut(self):
        import numpy as np

        def unpack(raw, shape, fmt):
            return np.frombuffer(raw, dtype="<"+fmt).reshape(shape)

        model = load(os.environ["DIG_MINILM_BUNDLE"], unpack=unpack)
        ops = NumpyOps()
        cases = [
            [101,2671,102,3350,102,0,0,0],
            [101,2054,2003,6891,102,4300,4086,102],
            [101,2129,2116,102,2190,3460,102,0],
        ]
        types = [[0,0,0,1,1,0,0,0], [0,0,0,0,0,1,1,1], [0,0,0,0,1,1,1,0]]
        valid = [[bool(token) for token in row] for row in cases]
        shortcut = score_rows(cases, types, valid, model, ops=ops)
        previous = full_score_rows(cases, types, valid, model, ops=ops)
        self.assertEqual(shortcut.tolist(), previous.tolist())
        self.assertEqual(int(shortcut[0,0,0]), -1998015)

    def test_weight_payload_rejects_wrong_length(self):
        self.assertEqual(unpack_rows(b"\xff\x80\x7f\x00",[2,2],"i1"),[[-1,-128],[127,0]])
        self.assertEqual(unpack_rows(b"\x00\x00\x00\x80",[1],"i4"),[-2147483648])
        with self.assertRaises(ValueError):
            unpack_rows(bytes(8),[1],"i4")

    @unittest.skipIf(NumpyOps is None,"Optional NumPy is unavailable")
    def test_numpy_agrees_through_layer_and_padded_batches(self):
        m, ops = network(), NumpyOps()
        ids,types,valid = [0,1,2,3],[0,0,1,1],[True,True,True,False]
        x = [[-128,127,0,-1],[127,-128,0,1],[-128,-128,127,127],[0,0,0,0]]
        self.assertEqual(encoder_layer(x,m["layers"][0],2,valid),
                         encoder_layer(x,m["layers"][0],2,valid,ops=ops).tolist())
        self.assertEqual(encode(ids,types,valid,m),encode(ids,types,valid,m,ops=ops).tolist())
        got = score_rows([ids,[0,1,2,8]],[types,types],[valid,[True]*4],m,ops=ops).tolist()
        self.assertEqual(got,[[[score(ids,types,valid,m)]],[[score([0,1,2,8],types,[True]*4,m)]]])
        self.assertEqual(got,full_score_rows([ids,[0,1,2,8]],[types,types],[valid,[True]*4],m,ops=ops).tolist())


if __name__ == "__main__":
    unittest.main()
