"""MiniLM safetensors와 FP32 보정 범위에서 정수 계수 ZIP을 만든다.

쓰는 법: python quantize.py model.safetensors scales.json minilm-int8.zip
이 변환 도구는 numpy를 쓴다. 만들어진 모델은 표준 라이브러리로 읽고 계산한다.
"""
import argparse
from json import dumps, loads
from math import floor, sqrt
from pathlib import Path
from struct import unpack
from zipfile import ZIP_STORED, ZipFile, ZipInfo

import numpy as np

from integer import activation_table, round_div
from params import (
    ACC_MAX, ACC_MIN, ACT_MAX, HEADS, HIDDEN, INTERMEDIATE, LAYERS, LOGIT_FRAC, MULT_ONE,
    NORM_AFFINE_ONE, POSITIONS, SCALE_ONE, SEGMENTS, VOCAB, WIDE_SCALE_TARGET,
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
                raise ValueError(f"읽을 수 없는 배포 가중치 {name}")
            file.seek(8+length+offset)
            out[name] = np.frombuffer(file.read(end-offset),dtype="<f4").reshape(item["shape"])
        return out


def quantized(a, low, high, dtype):
    rounded = np.copysign(np.floor(np.abs(a)+0.5),a)
    if not np.isfinite(rounded).all():
        raise ValueError("유한한 계수가 아니다")
    return np.clip(rounded,low,high).astype(dtype)


def scale_q24(x):
    return max(1,floor(x*SCALE_ONE+0.5))


def multiplier(numerator, denominator):
    m = round_div(int(numerator)*MULT_ONE,int(denominator))
    if not 0 <= m <= ACC_MAX:
        raise ValueError("정수 배율이 Q23 계수 폭을 넘었다")
    return m


def wide_sum(scales):
    # s8 최댓값들의 합을 s16으로 넓혀서 뒤 정규화의 입력 정보를 보존한다.
    unit = max(1,(sum(scales)+WIDE_SCALE_TARGET-1)//WIDE_SCALE_TARGET)
    return unit,[multiplier(s,unit) for s in scales]


def quantize(w, scales, epsilon):
    used = {}

    def affine(name, sx, sy=None):
        matrix = w[name+".weight"].astype(np.float64)
        # 출력 채널마다 대칭 양자화. 배율도 내보내기 전에 Q24에 고정한다.
        ws = [scale_q24(float(v)/ACT_MAX) for v in np.max(np.abs(matrix),axis=-1)]
        qt = quantized(matrix*SCALE_ONE/np.asarray(ws)[:,None],-ACT_MAX,ACT_MAX,np.int8)
        acc_scale = [sx*s for s in ws]
        bias = quantized(w[name+".bias"].astype(np.float64)*SCALE_ONE**2/np.asarray(acc_scale),
                         ACC_MIN,ACC_MAX,np.int32)
        used[name] = {"input_scale_q24":sx,"weight_scales_q24":ws,"output_scale_q24":sy}
        if sy is None:
            return (qt,bias),acc_scale[0]
        return (qt,bias,np.array([multiplier(s,sy*SCALE_ONE) for s in acc_scale],dtype=np.int32))

    def norm(name, before, after):
        weight = w[name+".weight"].astype(np.float64)
        # 정규화 계수는 별도 Q18 곱셈·편향으로 저장한다.
        coeff_scale = NORM_AFFINE_ONE*SCALE_ONE/after
        gamma = quantized(weight*coeff_scale,ACC_MIN,ACC_MAX,np.int32)
        beta = quantized(w[name+".bias"].astype(np.float64)*coeff_scale,ACC_MIN,ACC_MAX,np.int32)
        e = max(1,floor(epsilon*(len(weight)*SCALE_ONE/before)**2 + 0.5))
        if e > ACC_MAX:
            raise ValueError("분산의 epsilon 분자가 u31을 넘었다")
        return gamma,beta,e

    def table(name, shape):
        a = w[name+".weight"].astype(np.float64)
        if a.shape != shape:
            raise ValueError(f"배포 임베딩의 크기가 다르다 ({name})")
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
            raise ValueError("배포 FFN의 크기가 다르다")
        network["layers"].append(layer)
        prev = s["ffn_norm"]

    network["pooler"] = affine("bert.pooler.dense",prev,scales["pooler"])
    network["tanh"] = np.array(activation_table("tanh",scales["pooler"],scales["tanh"]),dtype=np.int8)
    network["classifier"],network["score_scale_q48"] = affine("classifier",scales["tanh"])
    return network,used


def write_bundle(path, network, calibration, scales):
    with ZipFile(path,"w",compression=ZIP_STORED) as bundle:
        def store(item, name):
            if isinstance(item,np.ndarray):
                enc = "i1" if item.dtype == np.int8 else "i4"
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
    args = cli.parse_args()
    calibration = loads(args.calibration.read_text(encoding="utf-8"))
    network,scales = quantize(read_safetensors(args.weights),calibration["scales_q24"],calibration["epsilon"])
    write_bundle(args.output,network,calibration,scales)
    print(f"{args.output}: {args.output.stat().st_size:,} B")


if __name__ == "__main__":
    main()
