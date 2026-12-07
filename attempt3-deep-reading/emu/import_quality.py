"""Import first-gate, model, length, candidate-count, and token-vector quality data into the resolution map CSV.

Run: python attempt3-deep-reading/emu/import_quality.py --measurements work/measurements/dig --out attempt3-deep-reading/emu/quality.csv
Keep the full-index ladder separate because it searches a different scope from the fixed-candidate map.
"""
import argparse
import json
from decimal import Decimal
from pathlib import Path
import re

from resolution import ALL_LENGTHS, CHEAP, MAP_DATASETS, QUALITY_FIELDS, UNKNOWN, write_rows

DEPTH = re.compile(r"([a-z][a-z0-9_-]*)_K([1-9][0-9]*)")
VECTOR_RUNS = {"late.json":32,"late_q256.json":256}
MODELS = {"mid":"gte","minilm6":"small"}
LADDER_FIELDS = ("run","dataset","index_model","index_query_length","rerank_length","k","ndcg10","kind","source")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"),parse_float=Decimal)


def source(path):
    return f"work/measurements/dig/{path.parent.name}/{path.name}"


def point(dataset,model,length,k,vectors,result,origin):
    row = dict(dataset=dataset,model=model,length=length,k=k,vectors=vectors)
    for metric in ("ndcg10","hits10"):
        value = result.get(metric)
        if value is not None and (isinstance(value,bool) or not isinstance(value,(int,Decimal))):
            raise ValueError(f"quality value is not numeric ({origin}, {metric})")
        row[metric] = value
        row[f"{metric}_kind"] = UNKNOWN if value is None else "measured"
        row[f"{metric}_source"] = f"{origin}/{metric}"
    return row


def import_rows(runs):
    keys = set()
    for length, path in runs:
        if length not in ALL_LENGTHS:
            raise ValueError(f"supported lengths: {ALL_LENGTHS} only")
        data = read(path)
        for dataset, scores in data.items():
            for name, result in scores.items():
                deep = DEPTH.fullmatch(name)
                if (name != CHEAP and not deep) or not isinstance(result, dict) or not (
                        "ndcg10" in result or "hits10" in result):
                    continue
                model, k = (CHEAP, 0) if name == CHEAP else (deep[1], int(deep[2]))
                key = (dataset, model, length, k)
                if key in keys:
                    raise ValueError(f"duplicate quality for the same dataset, model, length, and candidate count ({key})")
                keys.add(key)
                origin = f"{source(path)}#/{dataset}/{name}"
                metadata = scores.get(f"{model}_meta", {})
                pairs = metadata.get("pairs") if isinstance(metadata, dict) else None
                questions = scores.get("n_q")
                # Quality at this depth is unavailable if there are fewer final scores than K times the query count.
                short = (k > 0 and type(pairs) is int and type(questions) is int and questions > 0
                         and pairs < k * questions)
                row = point(dataset,MODELS.get(model,model),length,k,"",{} if short else result,origin)
                if short:
                    for metric in ("ndcg10","hits10"):
                        row[f"{metric}_source"] += f" ({pairs:,} scored pairs, {k*questions:,} pairs required)"
                yield row


def measured_rows(root):
    gate,pick,late = (root/f"2026-11-29-{name}" for name in ("first-gate","model-choice","precompute"))
    first = list(import_rows([(256,gate/"step2.json")]))
    for row in first:
        for length in ALL_LENGTHS if row["model"]==CHEAP else (row["length"],):
            yield dict(row,length=length)
    file = pick/"pick.json"
    for dataset, models in read(file)["per_dataset"].items():
        for model,result in models.items():
            yield point(dataset,MODELS.get(model,model),256,100,"",result,f"{source(file)}#/per_dataset/{dataset}/{model}")
    file = pick/"axes.json"
    for model,series in read(file).items():
        for i,row in enumerate(series):
            for dataset,result in row["cells"].items():
                yield point(dataset,model,row["L"],row["K"],"",result,
                            f"{source(file)}#/{model}/{i}/cells/{dataset}")
    for name,query in VECTOR_RUNS.items():
        file = late/name
        for dataset, row in read(file)["datasets"].items():
            for config,result in row["configs"].items():
                vectors,_,depth = config.partition("+gte")
                if vectors.split("/")[0] not in ("colbert","lateon"):
                    continue
                k = int(depth or 0)
                yield point(dataset,"gte",256,k,f"{vectors}-q{query}",result,
                            f"{source(file)}#/datasets/{dataset}/configs/{config}")


def quality_rows(root):
    rows = {}
    for row in measured_rows(root):
        key = tuple(row[k] for k in QUALITY_FIELDS[:5])
        old = rows.get(key)
        if old is not None:
            for metric in ("ndcg10","hits10"):
                a,b = old[metric],row[metric]
                if a is not None and b is not None and abs(a-b)>Decimal("1e-9"):
                    raise ValueError(f"sources disagree for the same quality point ({key}, {a}, {b})")
                if a is None and b is not None:
                    for field in (metric,f"{metric}_kind",f"{metric}_source"):
                        old[field] = row[field]
        else:
            rows[key]=row
    by_config = {}
    for (dataset,*config),row in rows.items():
        by_config.setdefault(tuple(config),{})[dataset]=row
        yield row
    for config,group in by_config.items():
        row = dict(zip(QUALITY_FIELDS[1:5],config),dataset="whole-set mean")
        for metric in ("ndcg10","hits10"):
            scores = [group.get(d,{}).get(metric) for d in MAP_DATASETS]
            row[metric] = sum(scores)/len(scores) if all(x is not None for x in scores) else None
            row[f"{metric}_kind"] = "rough" if row[metric] is not None else UNKNOWN
            row[f"{metric}_source"] = "Equal-weight mean over the four first-gate datasets"
        yield row


def ladder_rows(root):
    for file in sorted((root/"2026-11-29-precompute").glob("ladder*.json")):
        query = 256 if file.stem.endswith("q256") else 32
        for dataset,models in read(file)["datasets"].items():
            for model,value in models.items():
                for k,key in ((0,"ndcg10"),(10,"gte10"),(20,"gte20")):
                    if key in value:
                        length = query if model in ("colbert","lateon") else 256 if model!="bm25" else ""
                        yield dict(run=file.stem,dataset=dataset,index_model=model,index_query_length=length,
                                   rerank_length=256 if k else "",k=k,ndcg10=value[key],
                                   kind="measured",source=f"{source(file)}#/datasets/{dataset}/{model}/{key}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="append", nargs=2, metavar=("LENGTH", "STEP2_JSON"))
    mode.add_argument("--measurements",type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    rows = list(quality_rows(args.measurements) if args.measurements else
                import_rows((int(length),Path(path)) for length,path in args.run))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_rows(args.out, QUALITY_FIELDS, rows)
    if args.measurements:
        write_rows(args.out.with_name("ladder.csv"),LADDER_FIELDS,ladder_rows(args.measurements))
    print(f"Imported {len(rows)} quality rows ({args.out})")


if __name__ == "__main__":
    main()
