"""Check local attention boundaries and rotation, and compare pure integer and FP64 dot products for full ModernBERT."""
import unittest

import integer
import modern
from params import ACT_MIN, ACT_MAX, MODERN_HIDDEN, MULT_ONE, NORM_AFFINE_ONE, ROPE_FRAC

try:
    import numpy as np
    from fast import NumpyOps, fp64_dot
except ImportError:
    NumpyOps = None


def network():
    d = 4
    eye = [[int(i==j) for i in range(d)] for j in range(d)]

    def affine(weight):
        return weight,None,[MULT_ONE]*len(weight)

    norm = ([4*NORM_AFFINE_ONE]*d,None,1)
    table = list(range(ACT_MIN,ACT_MAX+1))
    main = dict(attention_norm=None, qkv=affine(eye*3), logit_mul=[MULT_ONE]*2,
                context_mul=[MULT_ONE,MULT_ONE//2],
                attention_output=affine(eye), attention_add=(MULT_ONE,MULT_ONE), mlp_norm=norm,
                mlp_in=affine(eye*2), gelu=table, gate_mul=MULT_ONE//4, mlp_out=affine(eye),
                mlp_add=(MULT_ONE,MULT_ONE), radius=None)
    half = 1<<ROPE_FRAC
    rope = ([[0],[half],[0],[-half]],[[half],[0],[-half],[0]])
    return dict(embedding=[[4,-3,2,-1],[0,4,1,-3],[3,2,-4,-1],[-4,-2,3,0]],embedding_norm=norm,
                heads=2, layers=[main,dict(main,attention_norm=norm,radius=1)], rope_global=rope, rope_local=rope,
                final_norm=norm, mean_mul=MULT_ONE, pooler=affine(eye),head_gelu=table,head_norm=norm,
                classifier=([[3,2,-1,1]],[3]))


class ModernBertTest(unittest.TestCase):
    def test_rope_half_rotation_and_saturation(self):
        unit = 1<<ROPE_FRAC
        x = [[1,2,-3,-4],[-128,-4,63,-128]]
        self.assertEqual(integer.rotary(x,1,[[0,0],[unit,unit]],[[unit,unit],[0,0]]),
                         [[1,2,-3,-4],[-63,127,-128,-4]])

    def test_local_attention_respects_boundary_and_empty_padded_row(self):
        q = [[1,2],[3,4],[5,6]]
        self.assertEqual(integer.attention(q,q,q,1,MULT_ONE,MULT_ONE,[True,True,False],radius=0),
                         [[1,2],[3,4],[0,0]])

    def test_context_multiplier_belongs_to_its_head(self):
        x = [[8,8]]
        self.assertEqual(integer.attention(x,x,x,2,[MULT_ONE]*2,[MULT_ONE,MULT_ONE//2],[True]),[[8,4]])

    def test_gate_and_mean_round_once_and_keep_signed_extremes(self):
        table = list(range(ACT_MIN,ACT_MAX+1))
        self.assertEqual(integer.geglu([[3,-128,-3,-128]],table,MULT_ONE//2),[[-5,127]])
        self.assertEqual(integer.masked_mean([[300,-300],[-100,100],[32767,-32768]],
                                            [True,True,False],MULT_ONE),[[100,-100]])

    def test_scoring_ignores_padded_tokens_and_uses_non_first_rows(self):
        w = network()
        base = modern.score([0,1,2],[True,True,False],w)
        self.assertEqual(base,modern.score([0,1,3],[True,True,False],w))
        self.assertNotEqual(base,modern.score([0,2,3],[True,True,False],w))

    @unittest.skipIf(NumpyOps is None,"Optional NumPy is unavailable")
    def test_tiny_score_with_exact_fp64_dots_matches_pure_integer(self):
        w = network()
        ids,mask = [[0,1,2],[0,2,3]],[[True,True,False],[True,True,True]]
        expected = [modern.score_rows(i,m,w) for i,m in zip(ids,mask)]
        dot = fp64_dot()
        ops = NumpyOps(dot)
        actual = modern.score_rows(np.array(ids),np.array(mask),w,ops=ops)
        self.assertEqual(actual.tolist(),expected)
        a = np.full((1,MODERN_HIDDEN),ACT_MIN,dtype=np.int8)
        b = np.full((MODERN_HIDDEN,1),ACT_MIN,dtype=np.int8)
        self.assertEqual(dot(a,b).item(),MODERN_HIDDEN*ACT_MIN**2)


if __name__ == "__main__":
    unittest.main()
