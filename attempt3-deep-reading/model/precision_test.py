"""Compare width limits in attention and wide projections between pure integer and array paths."""
import unittest

import precision
import modern
from modern_test import network
from params import (
    ACT_MAX, ACT_MIN, MODERN_DYNAMIC_MAX_SHIFT, MODERN_DYNAMIC_PROFILES, MODERN_INTERMEDIATE, MODERN_NARROW_SHIFT,
    MODERN_REFERENCE_PRECISION, MULT_FRAC, RESIDUAL_MAX,
    RESIDUAL_MIN, WIDE_EXP_STEP, WIDE_GELU_STEP, WIDE_LOGIT_FRAC, WIDE_MULT_FRAC,
)

try:
    import numpy as np
    from fast import NumpyOps, fp64_dot
except ImportError:
    NumpyOps=None


class PrecisionTest(unittest.TestCase):
    def test_accumulator_preserves_more_than_signed_32_bits(self):
        n=MODERN_INTERMEDIATE
        coeff=([[-128]*n],None,None)
        data=[[-32768]*n]
        expected=[[n*32768*128]]
        self.assertEqual(precision.linear16(data,coeff),expected)
        if NumpyOps is not None:
            actual=NumpyOps(fp64_dot()).linear16(np.array(data,dtype=np.int16),coeff)
            self.assertEqual(actual.tolist(),expected)

    def test_rounding_and_saturation_at_each_output_width(self):
        x=[[-32768],[32767]]
        coeff=([[1]],None,[1<<WIDE_MULT_FRAC])
        self.assertEqual(precision.linear16(x,coeff),x)
        self.assertEqual(precision.linear16(x,coeff,False),[[-128],[127]])

    def test_context_keeps_wide_values_and_discards_padded_rows(self):
        q=[[-32768],[32767],[32767]]
        v=[[12345],[-30000],[30000]]
        keep=[True,True,False]
        table=[65535]+[0]*(65536//WIDE_EXP_STEP)
        args=q,q,v,1,[1<<WIDE_LOGIT_FRAC],keep,table,0
        expected=[[12345],[-30000],[0]]
        self.assertEqual(precision.attention16(*args),expected)
        if NumpyOps is not None:
            actual=NumpyOps.attention16(*(np.array(x,dtype=np.int16) for x in (q,q,v)),
                                        1,[1<<WIDE_LOGIT_FRAC],np.array(keep),table,0)
            self.assertEqual(actual.tolist(),expected)

    def test_narrow_projection_restores_dot_units_before_bias(self):
        unit = 1 << MODERN_NARROW_SHIFT
        row = [[unit//2,-unit//2-1,RESIDUAL_MAX,RESIDUAL_MIN]]
        coeff = ([[2,3,4,-5]],[3],None)
        self.assertEqual(precision.narrow_activation(row),[[1,-1,ACT_MAX,ACT_MIN]])
        expected = [[(2-3+ACT_MAX*4-ACT_MIN*5)*unit+3]]
        self.assertEqual(precision.projected(precision,row,coeff,True),expected)
        if NumpyOps is not None:
            self.assertEqual(precision.projected(NumpyOps(),np.array(row),coeff,True).tolist(),expected)

    def test_dynamic_shift_is_per_row_and_handles_signed_endpoints(self):
        edge = ACT_MAX << (MODERN_DYNAMIC_MAX_SHIFT-1)
        rows = [[0,0],[ACT_MAX,-ACT_MAX],[ACT_MAX+1,-1],[2*ACT_MAX+1,-2],
                [edge,-edge],[edge+1,0],[RESIDUAL_MAX,RESIDUAL_MIN]]
        low = [[0,0],[127,-127],[64,-1],[64,-1],[127,-127],[64,0],[64,-64]]
        shifts = [0,0,1,2,MODERN_DYNAMIC_MAX_SHIFT-1,MODERN_DYNAMIC_MAX_SHIFT,MODERN_DYNAMIC_MAX_SHIFT]
        self.assertEqual(precision.dynamic_activation(rows),(low,shifts))
        coeff = ([[3,-7]],[-3],None)
        expected = [[((3*a-7*b)<<shift)-3] for (a,b),shift in zip(low,shifts,strict=True)]
        self.assertEqual(precision.projected(precision,rows,coeff,False,dynamic=True),expected)
        if NumpyOps is not None:
            data = np.asarray([rows,rows[::-1]],dtype=np.int16)
            q,k = NumpyOps.dynamic_activation(data)
            self.assertEqual(q.tolist(),[low,low[::-1]])
            self.assertEqual(k[...,0].tolist(),[shifts,shifts[::-1]])
            got = precision.projected(NumpyOps(fp64_dot()),data,coeff,False,dynamic=True)
            self.assertEqual(got.tolist(),[expected,expected[::-1]])

    def test_narrow_attention_matches_attention_in_restored_units(self):
        unit = 1 << MODERN_NARROW_SHIFT
        x = [[unit//2,-3*unit],[-unit//2,2*unit],[0,2*unit//3]]
        grid = [[unit,-3*unit],[-unit,2*unit],[0,unit]]
        weights = [65535//(i+1) for i in range(65536//WIDE_EXP_STEP+1)]
        args = (1,[1<<24],[True,True,False],weights,1)
        expected = precision.attention16(grid,grid,grid,*args)
        self.assertEqual(precision.attention16(x,x,x,*args,narrow_qkv=True),expected)
        if NumpyOps is not None:
            data = np.array(x,dtype=np.int16)
            self.assertEqual(NumpyOps.attention16(data,data,data,*args,narrow_qkv=True).tolist(),expected)

    def test_narrow_gate_restores_both_operand_scales(self):
        unit = 1 << MODERN_NARROW_SHIFT
        row = [[unit//2,-unit//2,unit//2,3*unit//2]]
        table = [min(i,RESIDUAL_MAX) for i in range(RESIDUAL_MIN,RESIDUAL_MAX+2,WIDE_GELU_STEP)]
        gain = 1 << (WIDE_MULT_FRAC-3)
        expected = [[unit**2//8,-unit**2//4]]
        self.assertEqual(precision.geglu16(row,table,gain,narrow_arms=True),expected)
        if NumpyOps is not None:
            self.assertEqual(NumpyOps.geglu16(np.array(row),table,gain,narrow_arms=True).tolist(),expected)

    @unittest.skipIf(NumpyOps is None,"Optional NumPy is unavailable")
    def test_reference_and_explicit_wide_modes_match_the_pure_encoder(self):
        def promote(coeff):
            w,b,m=coeff
            return w,b,[q<<(WIDE_MULT_FRAC-MULT_FRAC) for q in m]

        self.assertEqual(MODERN_REFERENCE_PRECISION,"dynamic")
        for mode in ("attention16","all16",MODERN_REFERENCE_PRECISION):
            net=network()
            wide=mode!="attention16"
            net["precision"]="all16" if wide else mode
            if mode in MODERN_DYNAMIC_PROFILES:
                net["dynamic_inputs"]=MODERN_DYNAMIC_PROFILES[mode]
            net["exp_wide"]=[max(0,65535-i*WIDE_EXP_STEP) for i in range(65536//WIDE_EXP_STEP+1)]
            identity=[min(32767,i) for i in range(-32768,32769,WIDE_GELU_STEP)]
            for layer in net["layers"]:
                layer["qkv"]=promote(layer["qkv"])
                layer["attention_output"]=promote(layer["attention_output"])
                layer["logit_gain"]=[1<<WIDE_LOGIT_FRAC]*net["heads"]
                if wide:
                    for key in ("mlp_in","mlp_out"):
                        layer[key]=promote(layer[key])
                    layer["gelu"]=identity
                    layer["gate_mul"]<<=WIDE_MULT_FRAC-MULT_FRAC
            if wide:
                net["pooler"]=promote(net["pooler"])
                net["head_gelu"]=identity
                net["classifier"]=(*net["classifier"],None)
            ids=[0,2,3]
            mask=[True,True,False]
            expected=precision.score_rows(ids,mask,net)
            self.assertEqual(modern.score(ids,mask,net),expected[0][0])
            self.assertEqual(modern.encode(ids,mask,net),precision.encode(ids,mask,net))
            actual=modern.score_rows(np.array([ids]),np.array([mask]),net,ops=NumpyOps(fp64_dot()))
            self.assertEqual(actual.tolist(),[expected])


if __name__=="__main__":
    unittest.main()
