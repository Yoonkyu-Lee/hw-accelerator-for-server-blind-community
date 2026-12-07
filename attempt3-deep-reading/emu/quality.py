"""Calibrate and compare quality independently on SciFact. External libraries run the released ONNX and validation GEMM.

Calibrate on train. Evaluate MiniLM on SciFact dev and ModernBERT on the first gate's test candidates.
"""
import argparse
import csv
import json
import math
import pickle
from collections import Counter, defaultdict
from hashlib import file_digest
from pathlib import Path
import random
import re
import sys

import numpy as np
import onnx
from onnx import TensorProto as T, helper as H
import onnxruntime as ort
from tokenizers import Tokenizer

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"model"))

from encoder import score_rows
from fast import NumpyOps, fp64_dot, numpy_dot
import modern
from params import ACT_MAX, LAYERS, MAP_LENGTHS, MODERN_DYNAMIC_SITES, MODERN_HEADS, MODERN_LAYERS, MODERN_NARROW_GROUPS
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
    temp = path.with_suffix(path.suffix+".tmp")
    temp.write_text(json.dumps(value,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    temp.replace(path)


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


def options(threads=1):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = threads
    opts.inter_op_num_threads = 1
    opts.log_severity_level = 3
    opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return opts


def session(model, threads=1):
    return ort.InferenceSession(model,options(threads),providers=["CPUExecutionProvider"])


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
    print(f"Calibration: {2*CALIBRATION_CLAIMS} pairs, {len(fields)} reference fields, {EVAL_QUERIES*CANDIDATES} evaluation pairs",flush=True)


def modern_calibrate(data, model_path, config_path, tok, out):
    """Read tensor ranges from the released FP32 ONNX on SciFact train only."""
    cases = choose_pairs(data,load_docs(data))
    config = json.loads(config_path.read_text(encoding="utf-8"))
    graph = onnx.load(model_path)
    nodes = {node.name:node for node in graph.graph.node}
    fields = {}

    def add(key,name,width=3,parts=()):
        tensor = nodes[name].output[0]
        fields[key] = (tensor,width,parts)
        graph.graph.output.append(H.make_tensor_value_info(tensor,T.FLOAT,[None]*width))

    add("embedding","/model/embeddings/norm/Mul")
    add("final","/model/final_norm/Mul")
    add("pool","/Div",2)
    add("head_linear","/head/dense/MatMul",2)
    add("head_gelu","/head/act/Mul_1",2)
    add("head_norm","/head/norm/Mul",2)
    for i in range(MODERN_LAYERS):
        p = f"/model/layers.{i}"
        for key,name in (
            ("context","attn/Reshape_1"),("attention_output","attn/Wo/MatMul"),
            ("residual_attn","Add"),("mlp_norm","mlp_norm/Mul"),
            ("mlp_gelu","mlp/act/Mul_1"),("mlp_gate","mlp/Mul_2"),
            ("mlp_output","mlp/Wo/MatMul"),("residual_mlp","Add_1"),
        ):
            add(f"{i}.{key}",f"{p}/{name}")
        if i:
            add(f"{i}.attention_norm",f"{p}/attn_norm/Mul")
        add(f"{i}.qkv",f"{p}/attn/Wqkv/MatMul",parts=("q","k","v"))
        add(f"{i}.rot_q",f"{p}/attn/Add",4)
        add(f"{i}.rot_k",f"{p}/attn/Add_1",4)
        add(f"{i}.mlp_input",f"{p}/mlp/Wi/MatMul",parts=("mlp_left","mlp_right"))
    scratch = out/"calibration.onnx"
    onnx.save(graph,scratch)
    del graph,nodes
    work = session(str(scratch))
    docs = load_docs(data)
    samples = defaultdict(list)
    peaks = defaultdict(float)
    for n,(_,feed) in enumerate(batches(cases["calibration"],docs,tok),1):
        mask = feed["attention_mask"].astype(bool)
        for (key,(_,width,parts)),x in zip(fields.items(),work.run([v[0] for v in fields.values()],{
                k:feed[k] for k in ("input_ids","attention_mask")})):
            y = x[mask] if width == 3 else x.transpose(0,2,1,3)[mask] if width == 4 else x
            if parts:
                pieces = zip((key.split(".")[0]+"."+part for part in parts),np.split(y,len(parts),axis=-1))
            else:
                pieces = ((key,y),)
            for name,values in pieces:
                absolute = np.abs(values)
                samples[name].append(absolute.reshape(-1)[::17])
                peaks[name] = max(peaks[name],float(absolute.max()))
                if name.rsplit(".",1)[-1] in ("q","k","v","rot_q","rot_k","context"):
                    headed = absolute.reshape(len(absolute),MODERN_HEADS,-1)
                    for head,group in enumerate(headed.transpose(1,0,2)):
                        field = f"{name}.head{head}"
                        samples[field].append(group.reshape(-1)[::17])
                        peaks[field] = max(peaks[field],float(group.max()))
        print(f"ModernBERT calibration batch {n}",flush=True)
    maxima = {key:float(np.quantile(np.concatenate(v),ACT_ABS_PERCENTILE)) for key,v in samples.items()}
    q = {key:scale_q24(value/ACT_MAX) for key,value in maxima.items()}
    save(out/"modern-scales.json",{"scales_q24":q,"maxima":dict(peaks),"epsilon":config["norm_eps"],
                                  "train_pairs":2*CALIBRATION_CLAIMS,"max_length":MAP_LENGTHS[-1],
                                  "absolute_percentile":ACT_ABS_PERCENTILE,"seed":SEED})
    save(out/"calibration-cases.json",cases["calibration"])


def onnx_dot(threads=1):
    """Use ORT integer dot products only during measurement. Rebase the left s8 input to u8 with zero point 128."""
    az = H.make_tensor("az",T.UINT8,[],[128])
    bz = H.make_tensor("bz",T.INT8,[],[0])
    shape = [None,None,None]
    tensors = [H.make_tensor_value_info(n,t,shape) for n,t in (("a",T.UINT8),("b",T.INT8),("y",T.INT32))]
    node = H.make_node("MatMulInteger",["a","b","az","bz"],["y"])
    model = H.make_model(H.make_graph([node],"signed_dot",tensors[:2],tensors[2:],[az,bz]),
                         opset_imports=[H.make_opsetid("",13)])
    model.ir_version = 8
    engine = session(model.SerializeToString(),threads)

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
        raise ValueError("ORT integer dot product differs from NumPy")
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
                raise ValueError(f'not enough candidates for query {c["id"]} correlation sample ({len(pool)} documents)')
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
        print(f'Query {c["id"]}: {len(a&b)} in common among the top ten ({len(overlaps)}/{len(evaluation)})',flush=True)
    sample = [(c["id"],doc) for c in evaluation for doc in c["correlation"]]
    rho = spearman([float_scores[k] for k in sample],[int_scores[k] for k in sample])
    mean = sum(c["overlap"] for c in overlaps)/len(overlaps)
    save(out/"quality.json",{"max_length":max_length,"spearman":rho,"correlation_pairs":len(sample),
                             "top10_mean_overlap":mean,
                             "ranking_queries":overlaps,"score_scale_q48":net["score_scale_q48"]})
    print(f"measured: Spearman {rho:.6f} ({len(sample)} pairs), mean top-10 overlap {mean:.2f} documents",flush=True)


def gate_data(folder):
    docs = {str(r["_id"]):(r.get("title","")+" "+r["text"]).strip() for r in rows(folder/"corpus.jsonl")}
    questions = {str(r["_id"]):r["text"] for r in rows(folder/"queries.jsonl")}
    labels = defaultdict(dict)
    with (folder/"qrels/test.tsv").open(encoding="utf-8-sig",newline="") as file:
        for query,doc,grade in list(csv.reader(file,delimiter="\t"))[1:]:
            if int(grade) > 0 and doc in docs:
                labels[query][doc] = int(grade)
    return docs,questions,labels


def ndcg(ranking, labels):
    def discounted(grades):
        return sum(g/math.log2(i+2) for i,g in enumerate(grades[:10]))

    return discounted([labels.get(d,0) for d in ranking])/discounted(sorted(labels.values(),reverse=True))


def gate_scores(path):
    class PlainScores(pickle.Unpickler):
        def find_class(self, module, name):
            raise pickle.UnpicklingError(f"disallowed value: {module}.{name}")

    with path.open("rb") as stream:
        return PlainScores(stream).load()


def modern_evaluate(data, model_path, bundle, audit, tok, out, gemm, threads, float_cache, resume=False,
                    shard=(0,1), correlation_only=False, fp32_samples=None, narrow_groups=(), dynamic_inputs=()):
    """Use the same FiQA candidates, with the first test queries for rank preservation and all queries for nDCG."""
    docs,questions,labels = gate_data(data/"fiqa")
    fixed = json.loads(audit.read_text(encoding="utf-8"))
    selected = random.Random(SEED).sample(fixed["fiqa"]["cases"],30)
    cases = [{"id":c["query"],"query":questions[c["query"]],"docs":c["candidates"],
              "labels":labels[c["query"]]} for c in selected]
    eligible = []
    for c in cases[:EVAL_QUERIES]:
        ids = c["docs"]
        tokens = tok.encode_batch([(c["query"],docs[d]) for d in ids])
        eligible.extend((c["id"],doc) for doc,encoded in zip(ids,tokens) if len(encoded.ids) == MAP_LENGTHS[-1])
    correlation = random.Random(SEED).sample(eligible,EVAL_QUERIES*CORRELATION_PER_QUERY)
    correlation_set = set(correlation)
    sources = {}
    for key,path in (("bundle",bundle),("fp32",model_path),("fp16",float_cache)):
        if path is not None:
            with path.open("rb") as file:
                sources[key] = file_digest(file,"sha256").hexdigest()
    plan = {"cases":cases,"correlation":[list(key) for key in correlation],"seed":SEED,
            "overlap_queries":EVAL_QUERIES,"float_cache":str(float_cache) if float_cache else None,"sources":sources}
    if narrow_groups:
        plan["narrow_groups"] = list(narrow_groups)
    if dynamic_inputs:
        plan["dynamic_inputs"] = list(dynamic_inputs)
    plan_path = out/"modern-evaluation-cases.json"
    fixed_fp32 = None
    if fp32_samples is not None:
        prior = json.loads((fp32_samples.parent/"modern-evaluation-cases.json").read_text(encoding="utf-8"))
        saved = json.loads(fp32_samples.read_text(encoding="utf-8"))["scores"]
        fixed_fp32 = {(r["query"],r["doc"]):r["fp32"] for r in saved if r["tokens"] == MAP_LENGTHS[-1]}
        if (prior["sources"]["fp32"] != sources["fp32"] or prior["cases"] != cases
                or fixed_fp32.keys() != correlation_set):
            raise ValueError("FP32 reference model, query, candidate, or sample mismatch")
        with fp32_samples.open("rb") as file:
            sources["fp32_samples"] = file_digest(file,"sha256").hexdigest()
    if resume:
        if json.loads(plan_path.read_text(encoding="utf-8")) != plan:
            raise ValueError("previous evaluation query, candidate, correlation sample, or FP16 source mismatch")
    else:
        save(plan_path,plan)
    cached = gate_scores(float_cache) if float_cache else None
    fp = None if cached and fixed_fp32 is not None else session(str(model_path.resolve()),threads)
    net = load(bundle,unpack=numpy_unpack)
    if narrow_groups or dynamic_inputs:
        if net.get("precision") != "all16" or "narrow_groups" in net or "dynamic_inputs" in net:
            raise ValueError("per-site experiments require the validated W8A16 bundle")
        if narrow_groups:
            net["narrow_groups"] = narrow_groups
        if dynamic_inputs:
            net["dynamic_inputs"] = dynamic_inputs
    scorer=modern.score_rows
    if gemm == "ort-int8":
        ops = NumpyOps(onnx_dot(threads))
        q,d = correlation[0]
        probe = tok.encode(questions[q],docs[d]).ids
        ids = np.array([probe],dtype=np.int64)
        valid = np.ones_like(ids,dtype=bool)
        expected = scorer(ids,valid,net,ops=NumpyOps(fp64_dot()))
        got = scorer(ids,valid,net,ops=ops)
        if not np.array_equal(got,expected):
            raise ValueError("released model's FP64 dot products differ from ORT INT8")
        print(f"Released weights: one {len(probe)}-token pair has matching FP64 and ORT INT8 integer scores ({got.item()})",flush=True)
    else:
        ops = NumpyOps(fp64_dot())

    def score(requests):
        result = {}
        for keys,feed in batches(requests,docs,tok):
            ids, mask = feed["input_ids"],feed["attention_mask"]
            check = list(range(len(keys))) if cached is None else [i for i,key in enumerate(keys) if key in correlation_set]
            fp32 = {i:fixed_fp32[key] for i,key in enumerate(keys) if key in fixed_fp32} if fixed_fp32 is not None else {}
            missing_fp = [i for i in check if i not in fp32]
            if missing_fp:
                full, = fp.run(["logits"],{"input_ids":ids[missing_fp],"attention_mask":mask[missing_fp]})
                fp32.update((i,float(f)) for i,f in zip(missing_fp,full.reshape(-1)))
            qi = scorer(ids,mask.astype(bool),net,ops=ops)
            for i,(key,value,size) in enumerate(zip(keys,qi.reshape(-1),mask.sum(axis=1))):
                if cached is not None and min(cached["lens"][key],MAP_LENGTHS[-1]) != size:
                    raise ValueError(f"token length differs from the first gate ({key})")
                original = fp32[i] if cached is None else cached["scores"][key]
                result[key] = dict(float=original,int8=int(value),tokens=int(size))
                if i in fp32:
                    result[key]["fp32"] = fp32[i]
        return result

    part,parts = shard
    focus_keys = set(correlation[part::parts]) if correlation_only and dynamic_inputs else correlation_set
    focused = [dict(c,docs=[doc for doc in c["docs"] if (c["id"],doc) in focus_keys]) for c in cases[:EVAL_QUERIES]]
    if correlation_only and parts != 1:
        if dynamic_inputs:
            groups = [focused]
        else:
            focused = focused[part::parts]
            groups = [focused[i:i+4] for i in range(0,len(focused),4)]
        partial = {}
        for group in groups:
            partial.update(score(group))
            print(f"FiQA correlation shard {part} contains {len(partial)} pairs",flush=True)
        save(out/"correlation-shard.json",{"integer_gemm":gemm,
             "scores":[dict(value,query=q,doc=d) for (q,d),value in partial.items()]})
        return
    matched = {}
    corr_path = out/"modern-correlation.json"
    if resume and corr_path.exists():
        previous = json.loads(corr_path.read_text(encoding="utf-8"))
        matched = {(r["query"],r["doc"]):r for r in previous["scores"]}
        if matched.keys() != correlation_set or previous["integer_gemm"] != gemm:
            raise ValueError("previous rank correlation sample or kernel differs")
    else:
        for c in focused:
            matched.update(score([c]))
            print(f'FiQA 256-token correlation sample: {len(matched)}/{len(correlation)} pairs',flush=True)
    pairs = [matched[key] for key in correlation]
    result = dict(integer_gemm=gemm,float_reference="first-gate FP16" if cached else "FP32",
                  correlation_pairs=len(pairs),
                  spearman_fp32=spearman([r["fp32"] for r in pairs],[r["int8"] for r in pairs]),
                  spearman_float=spearman([r["float"] for r in pairs],[r["int8"] for r in pairs]))
    save(corr_path,dict(result,scores=[dict(matched[q,d],query=q,doc=d) for q,d in correlation]))
    print(f'FiQA FP32 rank correlation {result["spearman_fp32"]:.6f}',flush=True)
    if correlation_only:
        return

    all_path = out/"fiqa-scores.json"
    scoring_cases = cases[part::parts]
    scored = json.loads(all_path.read_text(encoding="utf-8")) if resume and all_path.exists() else []
    if len(scored) > len(scoring_cases) or any(r["id"] != c["id"] or r["pairs"].keys() != set(c["docs"])
                                               for r,c in zip(scored,scoring_cases)):
        raise ValueError("previous FiQA scores use different candidates")
    for c in scoring_cases[len(scored):]:
        query = c["id"]
        missing = [doc for doc in c["docs"] if (query,doc) not in matched]
        fresh = score([dict(c,docs=missing)])
        pairs = {doc:(fresh[query,doc] if doc in missing else matched[query,doc]) for doc in c["docs"]}
        a,b = [sorted(c["docs"],key=lambda d:(-pairs[d][key],d)) for key in ("float","int8")]
        overlap = len(set(a[:10]) & set(b[:10]))
        scores = [ndcg(r,c["labels"]) for r in (a,b)]
        scored.append(dict(id=c["id"],overlap=overlap,ndcg_float=scores[0],ndcg_int8=scores[1],pairs=pairs))
        print(f'FiQA {len(scored)}/{len(scoring_cases)} query {c["id"]} overlap {overlap}/10 '
              f'nDCG {scores[0]:.4f} → {scores[1]:.4f}',flush=True)
        save(all_path,scored)

    if parts != 1:
        return
    result.update(queries=len(scored),candidates=len(cases[0]["docs"]),overlap_queries=EVAL_QUERIES,
                  top10_mean_overlap=sum(r["overlap"] for r in scored[:EVAL_QUERIES])/EVAL_QUERIES,
                  ndcg_float=sum(r["ndcg_float"] for r in scored)/len(scored),
                  ndcg_int8=sum(r["ndcg_int8"] for r in scored)/len(scored))
    save(out/"modern-quality.json",result)
    print(json.dumps(result,ensure_ascii=False),flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("calibrate","evaluate"))
    p.add_argument("data",type=Path)
    p.add_argument("onnx",type=Path)
    p.add_argument("tokenizer",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--config",type=Path)
    p.add_argument("--bundle",type=Path)
    p.add_argument("--cases",type=Path,help="existing calibration and evaluation candidate list to reuse")
    p.add_argument("--max-length",type=int,choices=MAP_LENGTHS,default=MAX_LENGTH)
    p.add_argument("--queries",type=int,choices=range(1,EVAL_QUERIES+1),metavar="N")
    p.add_argument("--candidates",type=int,choices=range(10,CANDIDATES+1),metavar="K")
    p.add_argument("--full-length-correlation",action="store_true",help="measure rank correlation only on pairs that fill the length limit")
    p.add_argument("--modern",action="store_true",help="use the first gate's released ModernBERT ONNX")
    p.add_argument("--gate-cases",type=Path,help="queries and candidates JSON from the first-gate cross-check")
    p.add_argument("--float-cache",type=Path,help="reuse first-gate FP16 scores for FiQA top ranks and nDCG")
    p.add_argument("--gemm",choices=("fp64","ort-int8"),default="fp64",
                   help="ModernBERT validation dot product. Check the full model against FP64 before using ORT")
    p.add_argument("--threads",type=int,choices=range(1,5),default=1,help="ORT worker threads for ModernBERT")
    p.add_argument("--resume",action="store_true",help="skip queries completed with the same ModernBERT weights")
    p.add_argument("--shard",nargs=2,type=int,metavar=("INDEX","TOTAL"),default=(0,1),
                   help="shard index and shard count for FiQA queries")
    p.add_argument("--correlation-only",action="store_true",help="measure only the fixed 200 pairs for precision comparisons")
    p.add_argument("--fp32-samples",type=Path,help="reuse the 200 pair scores for the same FP32 model and candidates")
    precision = p.add_mutually_exclusive_group()
    precision.add_argument("--narrow",nargs="+",choices=MODERN_NARROW_GROUPS,default=(),
                   help="W8A16 sites to narrow to s8")
    precision.add_argument("--dynamic-input",nargs="+",choices=MODERN_DYNAMIC_SITES,default=(),
                           help="W8A16 projection inputs to narrow to s8 with per-token shifts")
    a = p.parse_args()
    if (a.narrow or a.dynamic_input) and (not a.modern or a.action != "evaluate"):
        p.error("per-site precision is only for ModernBERT quality evaluation")
    tok = tokenizer(a.tokenizer,a.max_length)
    if a.action == "calibrate":
        if a.config is None:
            p.error("calibrate requires --config")
        if a.modern:
            if a.max_length != MAP_LENGTHS[-1]:
                p.error("calibrate ModernBERT at the longest resolution-map length")
            a.output.mkdir(parents=True,exist_ok=True)
            modern_calibrate(a.data,a.onnx,a.config,tok,a.output)
            return
        if a.max_length != MAX_LENGTH:
            p.error("keep the existing calibration length. Change --max-length only for evaluation")
        calibrate(a.data,a.onnx,a.config,tok,a.output)
    else:
        if a.bundle is None:
            p.error("evaluate requires --bundle")
        if a.modern:
            if a.gate_cases is None or a.max_length != MAP_LENGTHS[-1]:
                p.error("ModernBERT evaluation requires --gate-cases and the longest resolution-map length")
            a.output.mkdir(parents=True,exist_ok=True)
            part,parts = a.shard
            if not 0 <= part < parts <= 30:
                p.error("FiQA shard index is out of range")
            modern_evaluate(a.data,a.onnx,a.bundle,a.gate_cases,tok,a.output,a.gemm,a.threads,a.float_cache,
                            a.resume,a.shard,a.correlation_only,a.fp32_samples,a.narrow,a.dynamic_input)
            return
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
