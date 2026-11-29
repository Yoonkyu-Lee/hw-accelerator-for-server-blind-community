"""SciFact의 독립 보정·품질 대조. 원래 ONNX와 검증 행렬 내적에 외부 라이브러리를 사용한다.

보정 쌍은 train, 평가 쌍은 dev다. 한 논리 작업 스레드로 제한한다.
"""
import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
import random
import re

import numpy as np
import onnx
from onnx import TensorProto as T, helper as H
import onnxruntime as ort
from tokenizers import Tokenizer

from encoder import score_rows
from fast import NumpyOps, numpy_dot
from params import ACT_MAX, LAYERS, MAP_LENGTHS
from quantize import scale_q24
from weights import load

SEED = 20261129
MAX_LENGTH = 128
BATCH = 8
ACT_ABS_PERCENTILE = 0.9995
CALIBRATION_CLAIMS = 24
EVAL_QUERIES = 20
CANDIDATES = 100
CORRELATION_PER_QUERY = 10
WORDS = re.compile(r"[a-z0-9]+")


def save(path, value):
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")


def rows(path):
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def load_docs(data):
    return {d["doc_id"]:d["title"]+". "+" ".join(d["abstract"]) for d in rows(data/"corpus.jsonl")}


def choose_pairs(data, docs):
    rng = random.Random(SEED)
    postings = defaultdict(list)
    lengths = {}
    for ident,text in docs.items():
        counts = Counter(WORDS.findall(text.lower()))
        lengths[ident] = counts.total()
        for word,freq in counts.items():
            postings[word].append((ident,freq))
    avg_length = sum(lengths.values())/len(lengths)
    normalizers = {key:1.2*(0.25+0.75*length/avg_length) for key,length in lengths.items()}

    def rank(claim, k):
        scores = defaultdict(float)
        for word in sorted(set(WORDS.findall(claim.lower()))):
            entries = postings[word]
            idf = math.log1p((len(docs)-len(entries)+0.5)/(len(entries)+0.5))
            for ident,freq in entries:
                scores[ident] += idf*2.2*freq/(freq+normalizers[ident])
        best = sorted(scores,key=lambda ident:(-scores[ident],ident))
        if len(best) < k:
            best.extend(sorted(docs.keys()-scores.keys()))
        return best[:k]

    train = [c for c in rows(data/"claims_train.jsonl") if c["evidence"]]
    dev = [c for c in rows(data/"claims_dev.jsonl") if c["evidence"]]
    calibration = []
    for c in rng.sample(train,CALIBRATION_CLAIMS):
        gold = sorted(map(int,c["evidence"]))
        harder = next(i for i in rank(c["claim"],CANDIDATES) if i not in gold)
        calibration.append({"id":c["id"],"query":c["claim"],"docs":[rng.choice(gold),harder]})
    evaluation = []
    for c in rng.sample(dev,EVAL_QUERIES):
        best = rank(c["claim"],CANDIDATES)
        corr = sorted(rng.sample(best,CORRELATION_PER_QUERY))
        evaluation.append({"id":c["id"],"query":c["claim"],"docs":best,"correlation":corr})
    assert not {c["id"] for c in calibration}&{c["id"] for c in evaluation}
    return {"seed":SEED,"max_length":MAX_LENGTH,"batch":BATCH,"calibration":calibration,"evaluation":evaluation}


def batches(cases, docs, tok):
    pairs = [(c["id"],i,c["query"],docs[i]) for c in cases for i in c["docs"]]
    encoded = tok.encode_batch([(q,text) for _,_,q,text in pairs])
    order = sorted(range(len(pairs)),key=lambda i:len(encoded[i].ids))
    for start in range(0,len(order),BATCH):
        selected = order[start:start+BATCH]
        width = max(len(encoded[i].ids) for i in selected)
        ids,types,valid = (np.zeros((len(selected),width),dtype=np.int64) for _ in range(3))
        for row,index in enumerate(selected):
            x = encoded[index]
            size = len(x.ids)
            ids[row,:size],types[row,:size],valid[row,:size] = x.ids,x.type_ids,1
        yield [(pairs[i][0],pairs[i][1]) for i in selected],{
            "input_ids":ids,"attention_mask":valid,"token_type_ids":types,
        }


def tokenizer(path, max_length=MAX_LENGTH):
    tok = Tokenizer.from_file(str(path))
    tok.no_padding()
    tok.enable_truncation(max_length)
    return tok


def options():
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    opts.log_severity_level = 3
    return opts


def session(model):
    return ort.InferenceSession(model,options(),providers=["CPUExecutionProvider"])


def calibration_outputs(model):
    by_name = {node.name:node for node in model.graph.node}
    fields = {"embedding":by_name["/bert/embeddings/LayerNorm/Add_1"].output[0]}
    for i in range(LAYERS):
        p = f"/bert/encoder/layer.{i}"
        outputs = {
            name:by_name[f"{p}/attention/self/{name}/Add"].output[0]
            for name in ("query","key","value")
        }
        outputs.update({
            "context":by_name[p+"/attention/output/dense/MatMul"].input[0],
            "attention_output":by_name[p+"/attention/output/dense/Add"].output[0],
            "attention_norm":by_name[p+"/attention/output/LayerNorm/Add_1"].output[0],
            "ffn_up":by_name[p+"/intermediate/dense/Add"].output[0],
            "gelu":by_name[p+"/output/dense/MatMul"].input[0],
            "ffn_down":by_name[p+"/output/dense/Add"].output[0],
            "ffn_norm":by_name[p+"/output/LayerNorm/Add_1"].output[0],
        })
        fields.update({f"layer.{i}.{key}":v for key,v in outputs.items()})
    fields["pooler"] = by_name["/bert/pooler/dense/Gemm"].output[0]
    fields["tanh"] = by_name["/bert/pooler/activation/Tanh"].output[0]
    for key,value in fields.items():
        model.graph.output.append(H.make_tensor_value_info(value,T.FLOAT, [None]*(2 if key in ("pooler","tanh") else 3)))
    return fields


def calibrate(data, model_path, config_path, tok, out):
    docs = load_docs(data)
    cases = choose_pairs(data,docs)
    save(out/"cases.json",cases)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    graph = onnx.load(model_path)
    fields = calibration_outputs(graph)
    work = session(graph.SerializeToString())
    del graph
    samples = defaultdict(list)
    for _,feed in batches(cases["calibration"],docs,tok):
        valid = feed["attention_mask"].astype(bool)
        for name,x in zip(fields,work.run(list(fields.values()),feed)):
            active = x[valid] if x.ndim == 3 else x
            samples[name].append(np.abs(active.reshape(-1)[::17]))
    maxima = {k:float(np.quantile(np.concatenate(v),ACT_ABS_PERCENTILE)) for k,v in samples.items()}
    q = {k:scale_q24(v/ACT_MAX) for k,v in maxima.items()}
    scales = {k:q[k] for k in ("embedding","pooler","tanh")}
    scales["layers"] = [{k.rsplit(".",1)[1]:v for k,v in q.items() if k.startswith(f"layer.{i}.")} for i in range(LAYERS)]
    save(out/"scales.json",{"scales_q24":scales,"epsilon":config["layer_norm_eps"],
                            "absolute_percentile":ACT_ABS_PERCENTILE,"seed":SEED,
                            "train_pairs":2*CALIBRATION_CLAIMS})
    print(f"보정 {2*CALIBRATION_CLAIMS}쌍, 참조값 {len(fields)}종, 시험 후보 {EVAL_QUERIES*CANDIDATES}쌍",flush=True)


def onnx_dot():
    """계측에서만 ORT 정수 내적을 쓴다. 왼쪽 s8은 U8 원점 128로 옮긴다."""
    az = H.make_tensor("az",T.UINT8,[],[128])
    bz = H.make_tensor("bz",T.INT8,[],[0])
    shape = [None,None,None]
    tensors = [H.make_tensor_value_info(n,t,shape) for n,t in (("a",T.UINT8),("b",T.INT8),("y",T.INT32))]
    node = H.make_node("MatMulInteger",["a","b","az","bz"],["y"])
    model = H.make_model(H.make_graph([node],"signed_dot",tensors[:2],tensors[2:],[az,bz]),
                         opset_imports=[H.make_opsetid("",13)])
    model.ir_version = 8
    engine = session(model.SerializeToString())

    def dot(a,b):
        if b.ndim == 2:
            rows = a.reshape(1,-1,a.shape[-1])
            cols = b[None,...]
        else:
            rows = a.reshape(-1,*a.shape[-2:])
            cols = b.reshape(-1,*b.shape[-2:])
        got, = engine.run(["y"],{"a":np.ascontiguousarray(rows.view(np.uint8)^128),
                                 "b":np.ascontiguousarray(cols)})
        return got.reshape(*a.shape[:-1],b.shape[-1])

    rng = np.random.default_rng(SEED)
    x = rng.integers(-128,128,(3,9,1536),dtype=np.int8)
    y = rng.integers(-128,128,(1536,13),dtype=np.int8)
    check_cases = ((x,y),(x,y.T.reshape(1,1536,13).repeat(len(x),axis=0)),(np.full_like(x,-128),np.full_like(y,-128)),
                   (np.full_like(x,127),np.full_like(y,127)),(np.full_like(x,127),np.full_like(y,-128)))
    if not all(np.array_equal(dot(a,b),numpy_dot(a,b)) for a,b in check_cases):
        raise ValueError("ORT 정수 내적이 numpy 정수 내적과 다르다")
    return dot


def numpy_unpack(raw,shape,fmt):
    return np.frombuffer(raw,dtype="<"+fmt).reshape(shape)


def ranks(vector):
    order = sorted(range(len(vector)),key=vector.__getitem__)
    r = [0.0]*len(vector)
    start = 0
    while start < len(order):
        end = start+1
        while end < len(order) and vector[order[start]] == vector[order[end]]:
            end += 1
        rank = (start+end+1)/2
        for i in order[start:end]:
            r[i] = rank
        start = end
    return r


def spearman(x,y):
    a,b = ranks(x),ranks(y)
    mean = (len(a)+1)/2
    a,b = [x-mean for x in a],[y-mean for y in b]
    return sum(x*y for x,y in zip(a,b))/math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))


def evaluation_cases(cases, docs, tok, max_length, queries, candidates, full_length):
    selected = []
    rng = random.Random(cases["seed"])
    for c in cases["evaluation"][:queries]:
        ids = c["docs"][:candidates]
        corr = c["correlation"]
        if full_length:
            tokens = tok.encode_batch([(c["query"], docs[doc]) for doc in ids])
            pool = [doc for doc, encoded in zip(ids, tokens) if len(encoded.ids) == max_length]
        else:
            pool = ids
        if full_length or candidates is not None:
            if len(pool) < len(corr):
                raise ValueError(f'물음 {c["id"]}의 상관 표본 후보가 부족하다 ({len(pool)}건)')
            corr = sorted(rng.sample(pool, len(corr)))
        selected.append(dict(c, docs=ids, correlation=corr))
    return selected


def evaluate(docs, model_path, bundle, tok, evaluation, out, max_length):
    fp = session(str(model_path.resolve()))
    net = load(bundle,unpack=numpy_unpack)
    ops = NumpyOps(onnx_dot())
    float_scores, int_scores = {},{}
    overlaps = []
    for c in evaluation:
        pairs = []
        for keys,feed in batches([c],docs,tok):
            fl, = fp.run(["logits"],feed)
            qi = score_rows(feed["input_ids"],feed["token_type_ids"],feed["attention_mask"].astype(bool),net,ops=ops)
            lengths = feed["attention_mask"].sum(axis=1)
            for (claim,doc), f, q, length in zip(keys,fl.reshape(-1),qi.reshape(-1),lengths):
                float_scores[claim,doc] = float(f)
                int_scores[claim,doc] = int(q)
                pairs.append({"doc":doc,"tokens":int(length),"fp32":float(f),"int8":int(q)})
        a = set(sorted(c["docs"],key=lambda d:(-float_scores[c["id"],d],d))[:10])
        b = set(sorted(c["docs"],key=lambda d:(-int_scores[c["id"],d],d))[:10])
        overlaps.append({"claim":c["id"],"overlap":len(a&b),"scores":pairs})
        print(f'물음 {c["id"]}: 상위 열 건 중 {len(a&b)}건 ({len(overlaps)}/{len(evaluation)})',flush=True)
    sample = [(c["id"],doc) for c in evaluation for doc in c["correlation"]]
    rho = spearman([float_scores[k] for k in sample],[int_scores[k] for k in sample])
    mean = sum(c["overlap"] for c in overlaps)/len(overlaps)
    save(out/"quality.json",{"max_length":max_length,"spearman":rho,"correlation_pairs":len(sample),
                             "top10_mean_overlap":mean,
                             "ranking_queries":overlaps,"score_scale_q48":net["score_scale_q48"]})
    print(f"측정: Spearman {rho:.6f} ({len(sample)}쌍), Top-10 평균 {mean:.2f}건",flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("calibrate","evaluate"))
    p.add_argument("data",type=Path)
    p.add_argument("onnx",type=Path)
    p.add_argument("tokenizer",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--config",type=Path)
    p.add_argument("--bundle",type=Path)
    p.add_argument("--cases",type=Path,help="평가에 재사용할 기존 보정·평가 후보 목록")
    p.add_argument("--max-length",type=int,choices=MAP_LENGTHS,default=MAX_LENGTH)
    p.add_argument("--queries",type=int,choices=range(1,EVAL_QUERIES+1),metavar="N")
    p.add_argument("--candidates",type=int,choices=range(10,CANDIDATES+1),metavar="K")
    p.add_argument("--full-length-correlation",action="store_true",help="상한까지 찬 쌍에서만 순위 상관을 잰다")
    a = p.parse_args()
    tok = tokenizer(a.tokenizer,a.max_length)
    if a.action == "calibrate":
        if a.config is None:
            p.error("calibrate에는 --config가 필요하다")
        if a.max_length != MAX_LENGTH:
            p.error("기존 보정 길이를 유지한다. --max-length는 평가에서만 바꾼다")
        calibrate(a.data,a.onnx,a.config,tok,a.output)
    else:
        if a.bundle is None:
            p.error("evaluate에는 --bundle이 필요하다")
        cases_path = a.cases if a.cases is not None else a.output/"cases.json"
        cases = json.loads(cases_path.read_text(encoding="utf-8"))
        docs = load_docs(a.data)
        evaluation = evaluation_cases(cases,docs,tok,a.max_length,a.queries,a.candidates,a.full_length_correlation)
        a.output.mkdir(parents=True,exist_ok=True)
        save(a.output/"evaluation-cases.json",{"source":str(cases_path),"seed":cases["seed"],
                                             "max_length":a.max_length,"full_length_correlation":a.full_length_correlation,
                                             "evaluation":evaluation})
        evaluate(docs,a.onnx,a.bundle,tok,evaluation,a.output,a.max_length)


if __name__ == "__main__":
    main()
