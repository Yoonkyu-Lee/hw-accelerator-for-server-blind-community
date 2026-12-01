"""Build an integer coefficient ZIP from MiniLM safetensors or ModernBERT ONNX and FP32 calibration ranges.

Usage: python quantize.py model.safetensors scales.json minilm-int8.zip
ModernBERT (dynamic by default): python quantize.py --modern model.onnx modern-scales.json modern-dynamic.zip
Export the full s16 configuration with --precision all16.
Conversion uses NumPy and, depending on the release format, ONNX. The integer model reads and runs with the standard library.
"""
import argparse
from json import dumps, loads
from math import ceil, erf, floor, sqrt
from pathlib import Path
from struct import unpack
from zipfile import ZIP_STORED, ZipFile, ZipInfo

import numpy as np

from integer import activation_table, round_div
from modern import layer_radius
from params import (
    ACC_MAX, ACC_MIN, ACT_MAX, HEADS, HIDDEN, INTERMEDIATE, LAYERS, LOGIT_FRAC, MAP_LENGTHS,
    MODERN_DYNAMIC_PROFILES, MODERN_HEADS, MODERN_HIDDEN, MODERN_LAYERS, MODERN_NARROW_PROFILES, MODERN_REFERENCE_PRECISION,
    MODERN_ROPE_GLOBAL, MODERN_ROPE_LOCAL, MULT_ONE, NORM_AFFINE_ONE, POSITIONS,
    RESIDUAL_MAX, RESIDUAL_MIN, ROPE_FRAC, SCALE_ONE, SEGMENTS, VOCAB, WIDE_GELU_STEP,
    WIDE_ACC_BITS, WIDE_DELTA_FRAC, WIDE_EXP_STEP, WIDE_LOGIT_FRAC, WIDE_MULT_FRAC, WIDE_SCALE_TARGET,
)


def read_safetensors(path):
    with path.open("rb") as file:
        length, = unpack("<Q",file.read(8))
        header = loads(file.read(length))
        out = {}
        for name,item in header.items():
            if name == "__metadata__":
                continue
            offset,end = item["data_offsets"]
            if item["dtype"] != "F32":
                if item["dtype"] == "I64" and name.endswith(".position_ids"):
                    continue
                raise ValueError(f"could not read released weights {name}")
            file.seek(8+length+offset)
            out[name] = np.frombuffer(file.read(end-offset),dtype="<f4").reshape(item["shape"])
        return out


def quantized(a, low, high, dtype):
    rounded = np.copysign(np.floor(np.abs(a)+0.5),a)
    if not np.isfinite(rounded).all():
        raise ValueError("coefficient is not finite")
    return np.clip(rounded,low,high).astype(dtype)


def scale_q24(x):
    return max(1,floor(x*SCALE_ONE+0.5))


def multiplier(numerator, denominator):
    m = round_div(int(numerator)*MULT_ONE,int(denominator))
    if not 0 <= m <= ACC_MAX:
        raise ValueError("integer scale exceeds the Q23 coefficient width")
    return m


def wide_sum(scales):
    # Widen the sum of s8 maxima to s16 to preserve input information for normalization.
    unit = max(1,(sum(scales)+WIDE_SCALE_TARGET-1)//WIDE_SCALE_TARGET)
    return unit,[multiplier(s,unit) for s in scales]


def affine_coeffs(matrix, bias, sx, sy, acc_bits=32):
    matrix = matrix.astype(np.float64)
    # Quantize symmetrically per output channel with Q24.
    ws = [scale_q24(float(v)/ACT_MAX) for v in np.max(np.abs(matrix),axis=-1)]
    qt = quantized(matrix*SCALE_ONE/np.asarray(ws)[:,None],-ACT_MAX,ACT_MAX,np.int8)
    acc_scale = [sx*s for s in ws]
    limit = 1<<(acc_bits-1)
    b = None if bias is None else quantized(bias.astype(np.float64)*SCALE_ONE**2/np.asarray(acc_scale),
                                             -limit,limit-1,np.int64 if acc_bits>32 else np.int32)
    if sy is None:
        return (qt,b),acc_scale[0],ws
    outputs = [sy]*len(ws) if type(sy) is int else sy
    return (qt,b,np.array([multiplier(s,y*SCALE_ONE) for s,y in zip(acc_scale,outputs,strict=True)],
                          dtype=np.int32)),None,ws


def norm_coeffs(weight, bias, before, after, epsilon, wide=False):
    # Store normalization coefficients as separate Q18 multipliers and biases.
    coeff_scale = NORM_AFFINE_ONE*SCALE_ONE/after
    limit = 1<<39 if wide else ACC_MAX+1
    dtype = np.int64 if wide else np.int32
    gamma = quantized(weight.astype(np.float64)*coeff_scale,-limit,limit-1,dtype)
    beta = None if bias is None else quantized(bias.astype(np.float64)*coeff_scale,-limit,limit-1,dtype)
    e = max(1,floor(epsilon*(len(weight)*SCALE_ONE/before)**2 + 0.5))
    if e > ACC_MAX:
        raise ValueError("variance epsilon numerator exceeds u31")
    return gamma,beta,e


def quantize(w, scales, epsilon):
    used = {}

    def affine(name, sx, sy=None):
        coeff,unit,ws = affine_coeffs(w[name+".weight"],w[name+".bias"],sx,sy)
        used[name] = {"input_scale_q24":sx,"weight_scales_q24":ws,"output_scale_q24":sy}
        return (coeff,unit) if sy is None else coeff

    def norm(name, before, after):
        return norm_coeffs(w[name+".weight"],w[name+".bias"],before,after,epsilon)

    def table(name, shape):
        a = w[name+".weight"].astype(np.float64)
        if a.shape != shape:
            raise ValueError(f"released embedding has the wrong size ({name})")
        s = scale_q24(float(np.max(np.abs(a)))/ACT_MAX)
        used[name] = {"weight_scale_q24":s}
        return quantized(a*SCALE_ONE/s,-ACT_MAX,ACT_MAX,np.int8),s

    p = "bert.embeddings"
    emb = [table(p+"."+name,(rows,HIDDEN)) for name,rows in (
        ("word_embeddings",VOCAB),("position_embeddings",POSITIONS),("token_type_embeddings",SEGMENTS),
    )]
    unit,mul = wide_sum([s for _,s in emb])
    prev = scales["embedding"]
    network = {
        "embedding":[a for a,_ in emb]+[mul],
        "embedding_norm":norm(p+".LayerNorm",unit,prev),
        "heads":HEADS,
        "layers":[],
    }
    for i in range(LAYERS):
        p = f"bert.encoder.layer.{i}"
        s = scales["layers"][i]
        a_unit, a_mul = wide_sum((prev,s["attention_output"]))
        f_unit, f_mul = wide_sum((s["attention_norm"],s["ffn_down"]))
        layer = {
            name:affine(p+".attention.self."+name,prev,s[name]) for name in ("query","key","value")
        }
        layer.update({
            "logit_mul":floor(s["query"]*s["key"] * (1<<LOGIT_FRAC)*MULT_ONE /
                              (SCALE_ONE**2 * sqrt(HIDDEN//HEADS)) + 0.5),
            "context_mul":multiplier(s["value"],s["context"]),
            "attention_output":affine(p+".attention.output.dense",s["context"],s["attention_output"]),
            "attention_add":a_mul,
            "attention_norm":norm(p+".attention.output.LayerNorm",a_unit,s["attention_norm"]),
            "ffn_up":affine(p+".intermediate.dense",s["attention_norm"],s["ffn_up"]),
            "gelu":np.array(activation_table("gelu",s["ffn_up"],s["gelu"]),dtype=np.int8),
            "ffn_down":affine(p+".output.dense",s["gelu"],s["ffn_down"]),
            "ffn_add":f_mul,
            "ffn_norm":norm(p+".output.LayerNorm",f_unit,s["ffn_norm"]),
        })
        if layer["ffn_up"][0].shape != (INTERMEDIATE,HIDDEN):
            raise ValueError("released FFN has the wrong size")
        network["layers"].append(layer)
        prev = s["ffn_norm"]

    network["pooler"] = affine("bert.pooler.dense",prev,scales["pooler"])
    network["tanh"] = np.array(activation_table("tanh",scales["pooler"],scales["tanh"]),dtype=np.int8)
    network["classifier"],network["score_scale_q48"] = affine("classifier",scales["tanh"])
    return network,used


def read_modern_onnx(path):
    import onnx
    from onnx.numpy_helper import to_array

    model = onnx.load(path)
    nodes = {n.name:n for n in model.graph.node}
    arrays = {item.name:item for item in model.graph.initializer}
    weights = {key:to_array(value) for key,value in arrays.items()
               if key.endswith((".weight",".bias")) and value.data_type == onnx.TensorProto.FLOAT}
    # Released MatMul weights use [input, output]. The golden model uses [output, input].
    for i in range(MODERN_LAYERS):
        for suffix in ("attn/Wqkv","attn/Wo","mlp/Wi","mlp/Wo"):
            name = f"/model/layers.{i}/{suffix}"
            weights[name+".weight"] = to_array(arrays[nodes[name+"/MatMul"].input[1]]).T
    weights["pooler.weight"] = to_array(arrays[nodes["/head/dense/MatMul"].input[1]]).T
    return weights


def rope_tables(theta, length, head_width):
    """Compute each position's sin/cos pair once in s16 Q14 for all heads to share."""
    freq = theta**(-2*np.arange(head_width//2,dtype=np.float64)/head_width)
    phase = np.arange(length,dtype=np.float64)[:,None]*freq[None,:]
    return [quantized(fn(phase)*(1<<ROPE_FRAC),RESIDUAL_MIN,RESIDUAL_MAX,np.int16) for fn in (np.sin,np.cos)]


def quantize_modern(w, scales, epsilon):
    d, h = MODERN_HIDDEN,MODERN_HEADS
    width = d//h
    used = {}

    def affine(name, sx, sy, factors=None):
        weights = w[name+".weight"]
        if factors is not None:
            # Absorb each head's context units into the output projection's input columns.
            weights = weights*np.asarray(factors,dtype=np.float64)
        coeff,unit,ws = affine_coeffs(weights,w.get(name+".bias"),sx,sy)
        used[name] = {"input_scale_q24":sx,"weight_scales_q24":ws,"output_scale_q24":sy}
        return (coeff,unit) if sy is None else coeff

    def norm(name, before, after):
        return norm_coeffs(w[name+".weight"],w.get(name+".bias"),before,after,epsilon)

    emb = w["model.embeddings.tok_embeddings.weight"].astype(np.float64)
    emb_unit = scale_q24(float(np.max(np.abs(emb)))/ACT_MAX)
    minimum_residual = ceil(d*SCALE_ONE*sqrt(epsilon/ACC_MAX))

    def residual_unit(peak, skip, branch):
        # Keep the chosen headroom and fit both the Q23 scales and u31 epsilon.
        return max(ceil(peak*ACT_MAX/8192),ceil(max(skip,branch)/128),minimum_residual)

    focus = ceil(scales["final"]/16)
    network = {
        "embedding":quantized(emb*SCALE_ONE/emb_unit,-ACT_MAX,ACT_MAX,np.int8),
        "embedding_norm":norm("model.embeddings.norm",emb_unit,scales["embedding"]),
        "rope_global":rope_tables(MODERN_ROPE_GLOBAL,MAP_LENGTHS[-1],width),
        "rope_local":rope_tables(MODERN_ROPE_LOCAL,MAP_LENGTHS[-1],width),
        "heads":h,"layers":[],
    }
    prev = scales["embedding"]
    for i in range(MODERN_LAYERS):
        s = {k.split(".",1)[1]:v for k,v in scales.items() if k.startswith(f"{i}.")}
        p,wname = f"model.layers.{i}", f"/model/layers.{i}"
        q = [max(s[f"q.head{j}"],s[f"rot_q.head{j}"]) for j in range(h)]
        k = [max(s[f"k.head{j}"],s[f"rot_k.head{j}"]) for j in range(h)]
        v = [s[f"v.head{j}"] for j in range(h)]
        ctx = [s[f"context.head{j}"] for j in range(h)]
        res_attn = residual_unit(s["residual_attn"],prev,s["attention_output"])
        res_mlp = residual_unit(s["residual_mlp"],res_attn,s["mlp_output"])
        before = scales["embedding"] if i == 0 else s["attention_norm"]
        f = w[wname+"/mlp/Wi.weight"].shape[0]//2
        layer = {
            "radius":layer_radius(i),
            "attention_norm":None if i == 0 else norm(p+".attn_norm",prev,before),
            "qkv":affine(wname+"/attn/Wqkv",before,[unit for unit in q+k+v for _ in range(width)]),
            "logit_mul":[floor(qs*ks*(1<<LOGIT_FRAC)*MULT_ONE/(SCALE_ONE**2*sqrt(width))+0.5)
                         for qs,ks in zip(q,k)],
            "context_mul":[multiplier(vs,cs) for vs,cs in zip(v,ctx)],
            "attention_output":affine(wname+"/attn/Wo",s["context"],s["attention_output"],
                                      [unit/s["context"] for unit in ctx for _ in range(width)]),
            "attention_add":[multiplier(prev,res_attn),multiplier(s["attention_output"],res_attn)],
            "mlp_norm":norm(p+".mlp_norm",res_attn,s["mlp_norm"]),
            "mlp_in":affine(wname+"/mlp/Wi",s["mlp_norm"],[s["mlp_left"]]*f+[s["mlp_right"]]*f),
            "gelu":np.array(activation_table("gelu",s["mlp_left"],s["mlp_gelu"]),dtype=np.int8),
            "gate_mul":multiplier(s["mlp_gelu"]*s["mlp_right"],s["mlp_gate"]*SCALE_ONE),
            "mlp_out":affine(wname+"/mlp/Wo",s["mlp_gate"],s["mlp_output"]),
            "mlp_add":[multiplier(res_attn,res_mlp),multiplier(s["mlp_output"],res_mlp)],
        }
        network["layers"].append(layer)
        used[f"{i}.residual_attn_q24"],used[f"{i}.residual_mlp_q24"] = res_attn,res_mlp
        prev = res_mlp
    network.update(final_norm=norm("model.final_norm",prev,focus),mean_mul=multiplier(focus,scales["pool"]),
                   pooler=affine("pooler",scales["pool"],scales["head_linear"]),
                   head_gelu=np.array(activation_table("gelu",scales["head_linear"],scales["head_gelu"]),dtype=np.int8),
                   head_norm=norm("head.norm",scales["head_gelu"],scales["head_norm"]))
    network["classifier"],network["score_scale_q48"] = affine("classifier",scales["head_norm"],None)
    used["final_q24"],used["embedding_q24"] = focus,emb_unit
    return network,used


def quantize_wide(w, calibration, mode):
    """Keep the same 8-bit weights and widen the attention path or all activations."""
    scales,peaks,epsilon = (calibration[k] for k in ("scales_q24","maxima","epsilon"))
    net,used = quantize_modern(w,scales,epsilon)
    d,h = MODERN_HIDDEN,MODERN_HEADS
    head_width=d//h
    whole=mode=="all16"
    net["precision"]=mode
    unit_values=(np.arange(65536//WIDE_EXP_STEP+1,dtype=np.float64)*WIDE_EXP_STEP)/(1<<WIDE_DELTA_FRAC)
    net["exp_wide"]=quantized(np.exp(-unit_values)*65535,0,65535,np.int32)

    def unit(name):
        # Allow one bit of headroom over the calibration maximum.
        return scale_q24(peaks[name]/(RESIDUAL_MAX//2))

    def norm(name, before, after):
        return norm_coeffs(w[name+".weight"],w.get(name+".bias"),before,after,epsilon,wide=True)

    def affine(name, sx, sy, factors=None, input_wide=True):
        matrix=w[name+".weight"]
        if factors is not None:
            matrix=matrix*np.asarray(factors,dtype=np.float64)
        (weights,bias),score,ws=affine_coeffs(matrix,w.get(name+".bias"),sx,None,WIDE_ACC_BITS)
        if sy is None:
            return (weights,bias,None),score
        sy=[sy]*len(ws) if type(sy) is int else sy
        gains=[round_div((sx*weight)<<WIDE_MULT_FRAC,y*SCALE_ONE) for weight,y in zip(ws,sy,strict=True)]
        dot_bound=weights.shape[-1]*(32768 if input_wide else 128)*128
        if max(gains)>=1<<40 or dot_bound*max(gains) >= 1<<62:
            raise ValueError(f"requantization width is too small for the wide projection ({name})")
        return weights,bias,np.array(gains,dtype=np.int64)

    def gelu_table(before, after):
        x=np.arange(RESIDUAL_MIN,RESIDUAL_MAX+2,WIDE_GELU_STEP,dtype=np.float64)*before/SCALE_ONE
        y=np.fromiter((v*(1+erf(v/sqrt(2)))/2 for v in x),dtype=np.float64)
        return quantized(y*SCALE_ONE/after,RESIDUAL_MIN,RESIDUAL_MAX,np.int16)

    prev=unit("embedding") if whole else scales["embedding"]
    if whole:
        net["embedding_norm"]=norm("model.embeddings.norm",used["embedding_q24"],prev)
    for i,layer in enumerate(net["layers"]):
        p,wname=f"model.layers.{i}",f"/model/layers.{i}"
        q=[max(unit(f"{i}.q.head{j}"),unit(f"{i}.rot_q.head{j}")) for j in range(h)]
        k=[max(unit(f"{i}.k.head{j}"),unit(f"{i}.rot_k.head{j}")) for j in range(h)]
        v=[unit(f"{i}.v.head{j}") for j in range(h)]
        before=prev if i==0 else unit(f"{i}.attention_norm") if whole else scales[f"{i}.attention_norm"]
        qkv=[s for s in q+k+v for _ in range(head_width)]
        layer["qkv"]=affine(wname+"/attn/Wqkv",before,qkv,input_wide=whole)
        layer["logit_gain"]=[floor(a*b*(1<<(WIDE_DELTA_FRAC+WIDE_LOGIT_FRAC))/(SCALE_ONE**2*sqrt(head_width))+.5)
                            for a,b in zip(q,k)]
        if 2*head_width*32768**2*max(layer["logit_gain"]) >= 1<<62:
            raise ValueError("requantization width is too small for wide attention scores")
        context=max(v)
        out=unit(f"{i}.attention_output") if whole else scales[f"{i}.attention_output"]
        layer["attention_output"]=affine(wname+"/attn/Wo",context,out,
                                         [value/context for value in v for _ in range(head_width)])
        if whole:
            a=max(unit(f"{i}.residual_attn"),used[f"{i}.residual_attn_q24"],ceil(max(prev,out)/128))
            if i:
                layer["attention_norm"]=norm(p+".attn_norm",prev,before)
            layer["attention_add"]=[multiplier(prev,a),multiplier(out,a)]
            ma=unit(f"{i}.mlp_norm")
            layer["mlp_norm"]=norm(p+".mlp_norm",a,ma)
            left,other,gelu_out,gate,down = [unit(f"{i}.{key}") for key in
                                             ("mlp_left","mlp_right","mlp_gelu","mlp_gate","mlp_output")]
            f=w[wname+"/mlp/Wi.weight"].shape[0]//2
            layer["mlp_in"]=affine(wname+"/mlp/Wi",ma,[left]*f+[other]*f)
            layer["gelu"]=gelu_table(left,gelu_out)
            layer["gate_mul"]=round_div((gelu_out*other)<<WIDE_MULT_FRAC,gate*SCALE_ONE)
            if layer["gate_mul"] >= 1<<32:
                raise ValueError("requantization width is too small for wide GeGLU")
            layer["mlp_out"]=affine(wname+"/mlp/Wo",gate,down)
            prev=max(unit(f"{i}.residual_mlp"),used[f"{i}.residual_mlp_q24"],ceil(max(a,down)/128))
            layer["mlp_add"]=[multiplier(a,prev),multiplier(down,prev)]
    if whole:
        final,head,hgelu,hnorm = [unit(k) for k in ("final","head_linear","head_gelu","head_norm")]
        net.update(final_norm=norm("model.final_norm",prev,final),mean_mul=MULT_ONE,
                   pooler=affine("pooler",final,head),head_gelu=gelu_table(head,hgelu),
                   head_norm=norm("head.norm",hgelu,hnorm))
        net["classifier"],net["score_scale_q48"]=affine("classifier",hnorm,None)
    return net,used


def write_bundle(path, network, calibration, scales):
    with ZipFile(path,"w",compression=ZIP_STORED) as bundle:
        def store(item, name):
            if isinstance(item,np.ndarray):
                enc = f"i{item.dtype.itemsize}"
                key = f"{name}.bin"
                bundle.writestr(ZipInfo(key),item.astype("<"+enc,copy=False).tobytes())
                return {"array":key,"dtype":enc,"shape":list(item.shape)}
            if isinstance(item,(list,tuple)):
                return [store(v,f"{name}.{i}") for i,v in enumerate(item)]
            if isinstance(item,dict):
                return {k:store(v,f"{name}.{k}") for k,v in item.items()}
            return item

        manifest = {"version":1,"network":store(network,"model"),
                    "calibration":calibration,"scales":scales}
        bundle.writestr(ZipInfo("manifest.json"),dumps(manifest,ensure_ascii=False))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("weights",type=Path)
    cli.add_argument("calibration",type=Path)
    cli.add_argument("output",type=Path)
    cli.add_argument("--modern",action="store_true")
    cli.add_argument("--precision",choices=("s8","attention16","all16",*MODERN_NARROW_PROFILES,*MODERN_DYNAMIC_PROFILES),
                     help="defaults to dynamic for ModernBERT and s8 for MiniLM")
    args = cli.parse_args()
    calibration = loads(args.calibration.read_text(encoding="utf-8"))
    mode=args.precision or (MODERN_REFERENCE_PRECISION if args.modern else "s8")
    if mode != "s8":
        if not args.modern:
            cli.error("wide activations are supported only for ModernBERT")
        if "maxima" not in calibration:
            cli.error("wide activation maxima are missing. Recalibrate ModernBERT or use --precision s8 with the old bundle")
        groups = MODERN_NARROW_PROFILES.get(mode,())
        dynamic = MODERN_DYNAMIC_PROFILES.get(mode,())
        network,scales = quantize_wide(read_modern_onnx(args.weights),calibration,"all16" if groups or dynamic else mode)
        if groups:
            network["narrow_groups"] = list(groups)
        if dynamic:
            network["dynamic_inputs"] = list(dynamic)
    else:
        read,pack = (read_modern_onnx,quantize_modern) if args.modern else (read_safetensors,quantize)
        network,scales = pack(read(args.weights),calibration["scales_q24"],calibration["epsilon"])
    write_bundle(args.output,network,calibration,scales)
    print(f"{args.output}: {args.output.stat().st_size:,} B")


if __name__ == "__main__":
    main()
