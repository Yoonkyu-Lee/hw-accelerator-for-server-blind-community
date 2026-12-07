"""Use one time and power budget for reranking prepared candidates and receiving documents overnight.

Demo: python attempt3-deep-reading/emu/resolution.py --out work/resolution-map
Use observed candidate-quality curves. Quality at each corpus size and the cost of full retrieval are open.
"""
import argparse
import csv
from decimal import Decimal, InvalidOperation
from itertools import product
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"model"))
from params import (
    MAP_BYTES_PER_POST, MAP_CORPUS_SIZES, MAP_DATASETS, MAP_DAYS, MAP_LENGTHS, MAP_MEMBERS, MAP_POSTS_PER_DAY, MAP_POWER_W, MAP_WAIT_S,
)

UNKNOWN = "open"
ESTIMATE = "estimated"
MARKS = {"measured",ESTIMATE,"rough","assumed","published",UNKNOWN}
CHEAP = "cheap"
MEAN = "whole-set mean"
ALL_LENGTHS = (64,*MAP_LENGTHS)  # Include the 64-token curve from the input-length experiment.
QUERY_WAITS = MAP_WAIT_S[:-1]
NIGHT_S = MAP_WAIT_S[-1]
NPU_INDEX_J_PER_CHUNK = Decimal(19592)/9324  # arXiv:2606.11257 Table III. Full-laptop indexing energy uses a different boundary.

DEVICE_FIELDS = ("device","name","role")
COST_FIELDS = ("device","operation","model","length","documents",
               "seconds","seconds_kind","seconds_source","watts","watts_kind","watts_source")
QUALITY_FIELDS = ("dataset","model","length","k","vectors",
                  "ndcg10","ndcg10_kind","ndcg10_source","hits10","hits10_kind","hits10_source")
PANEL_FIELDS = ("wait_kind","wait_source","budget_kind","budget_source")
MAP_FIELDS = ("dataset","documents","device","wait_s","budget_w",*PANEL_FIELDS,"status","basis","boundary","missing",
              "model","length","k","vectors",*QUALITY_FIELDS[5:],"delta_ndcg10","delta_hits10",
              "rerank_active_s","rerank_s","rerank_j","query_s","query_j","rate_source",
              "time_ndcg10","time_model","time_length","time_k","time_vectors","time_s",
              "curve_points","costed_points","unmodeled_points")
NIGHT_FIELDS = ("device","documents","wait_s","budget_w",*PANEL_FIELDS,"status","vector_documents","time_only_documents",
                "active_s","night_j","source")
COMPARISON_FIELDS = ("chip","reference","basis","better","same","worse","same_or_worse","unknown")
COLLECTION_FIELDS = ("members","days","posts_per_member_day","bytes_per_post","documents","bytes","kind","source")


def read_rows(path,fields):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        reader=csv.DictReader(stream)
        if not set(fields)<=set(reader.fieldnames or []):
            raise ValueError(f"{path.name} is missing required columns")
        for number,row in enumerate(reader,2):
            if any(row[key] is None for key in fields) or None in row:
                raise ValueError(f"{path.name} {number}: wrong column count on this row")
            yield {key:row[key].strip() for key in fields}


def write_rows(path,fields,rows):
    with path.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def positive(text):
    try:
        value=Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"expected a numeric value ({text})") from exc
    if not value.is_finite() or value<=0:
        raise ValueError(f"expected a finite positive value ({text})")
    return value


def metric(row,key,upper=None):
    value,kind,source=(row[k] for k in (key,f"{key}_kind",f"{key}_source"))
    if kind not in MARKS or not source or (kind==UNKNOWN)!=(value==""):
        raise ValueError(f"{key}: value, label, or source does not match")
    if kind==UNKNOWN:
        return None
    if upper is None:
        return positive(value)
    try:
        number=Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"{key} is not numeric") from exc
    if not number.is_finite() or not 0<=number<=upper:
        raise ValueError(f"{key} is outside the valid range")
    return number


def load_devices(path):
    devices={}
    for row in read_rows(path,DEVICE_FIELDS):
        key=row["device"]
        if not key or not row["name"] or row["role"] not in ("cpu","gpu","npu","chip") or key in devices:
            raise ValueError("missing device name or role, or duplicate device ID")
        devices[key]=row
    if not devices:
        raise ValueError("device table is empty")
    return devices


def load_costs(path,devices):
    costs={}
    for row in read_rows(path,COST_FIELDS):
        device,stage,model,length,docs=(row[k] for k in COST_FIELDS[:5])
        length,docs=int(length or 0),int(docs or 0)
        axes=(stage in ("rerank","vectors") and model and model!=CHEAP and length in ALL_LENGTHS and not docs
              or stage in ("embed","idle") and not (model or length or docs)
              or stage=="lookup" and not (model or length) and docs in MAP_CORPUS_SIZES)
        identity=(device,stage,model,length,docs)
        if device not in devices or not axes or identity in costs:
            raise ValueError(f"invalid or duplicate device cost coordinates ({identity})")
        seconds,watts=metric(row,"seconds"),metric(row,"watts")
        costs[identity]=(seconds,watts,
                         f'{row["seconds_kind"]} {row["seconds_source"]} / {row["watts_kind"]} {row["watts_source"]}')
    return costs


def load_quality(path):
    curves={}
    for row in read_rows(path,QUALITY_FIELDS):
        d,m,l,k,v=(row[key] for key in QUALITY_FIELDS[:5])
        length,depth=int(l),int(k)
        identity=(d,length,m,depth,v)
        if not (d and m) or length not in ALL_LENGTHS or depth<0 or identity in curves:
            raise ValueError(f"invalid or duplicate quality coordinates ({identity})")
        if m==CHEAP and (depth or v) or m!=CHEAP and not (depth or v):
            raise ValueError(f"candidate count does not match cheap retrieval ({identity})")
        row.update(ndcg10=metric(row,"ndcg10",1),hits10=metric(row,"hits10",10))
        curves[identity]=row
    return curves


def lookup_cost(costs,device,op,model="",length=0,docs=0):
    return costs.get((device,op,model,length,docs),(None,None,"cost open"))


def add_cost(stages):
    if any(seconds is None for seconds,_,_ in stages):
        return None,None,""
    seconds=sum(s for s,_,_ in stages)
    energy=sum(s*w for s,w,_ in stages) if all(w is not None for _,w,_ in stages) else None
    return seconds,energy," | ".join(source for _,_,source in stages)


def lookup_boundary(costs,device,docs):
    seconds,watts,source=lookup_cost(costs,device,"lookup",docs=docs)
    if seconds is None:
        return "prepared candidates",Decimal(0),Decimal(0),""
    return "full retrieval",seconds,seconds*watts if watts is not None else None,source


def idle_w(costs,device):
    return lookup_cost(costs,device,"idle")[1] or Decimal(0)


def budgeted_time(active,energy,idle,power):
    if energy is None or idle>power:
        return None,None
    dynamic=max(Decimal(0),energy-idle*active)
    if idle==power:
        return (active,idle*active) if not dynamic else (None,None)
    elapsed=max(active,dynamic/(power-idle))
    return elapsed,dynamic+idle*elapsed


def choice_rank(choice):
    _,k,_,_,quality,seconds,energy,_=choice
    return (-quality["ndcg10"],k,seconds,energy if energy is not None else Decimal("Infinity"))


def row_for(dataset,docs,length,device,wait,power,curves,costs):
    """Choose among all lengths when length is omitted. Report selections with energy open for time-only devices."""
    point=dict(dataset=dataset,documents=docs,device=device,wait_s=wait,budget_w=power,
               status=UNKNOWN,basis=UNKNOWN,model=UNKNOWN)
    boundary,base_s,base_j,base_source=lookup_boundary(costs,device,docs)
    point["boundary"]=boundary
    idle=idle_w(costs,device)
    lengths=(length,) if length is not None else reversed(ALL_LENGTHS)
    base=next((curves[(dataset,n,CHEAP,0,"")] for n in lengths if (dataset,n,CHEAP,0,"") in curves),None)
    if base is None or base["ndcg10"] is None:
        point["missing"]="cheap retrieval baseline quality"
        return point
    candidates=[]
    unknown=0
    observed=0
    for (d,n,model,k,vectors),quality in curves.items():
        if d!=dataset or length not in (None,n) or k>docs or model==CHEAP:
            continue
        observed+=1
        if quality["ndcg10"] is None:
            unknown+=1
            continue
        stages=[]
        if k:
            t,w,origin=lookup_cost(costs,device,"rerank",model,n)
            stages.append((None if t is None else k*t,w,origin))
        if vectors:
            stages.append(lookup_cost(costs,device,"vectors",vectors,n))
        seconds,energy,source=add_cost(stages)
        if seconds is None:
            unknown+=1
            continue
        candidates.append((model,k,n,vectors,quality,seconds,energy,source))
    point.update(curve_points=observed,costed_points=len(candidates),unmodeled_points=unknown)
    if not candidates:
        point["missing"]="reranking time or quality"
        return point
    known_power=any(row[6] is not None for row in candidates)
    candidates.append((CHEAP,0,0,"",base,Decimal(0),Decimal(0),""))
    in_time=[row for row in candidates if row[5]+base_s<=wait]
    if not in_time:
        return dict(point,status="over budget",missing=base_source)
    timed=min(in_time,key=choice_rank)
    point.update(time_model=timed[0],time_k=timed[1],time_length=timed[2],time_vectors=timed[3],
                 time_ndcg10=timed[4]["ndcg10"],time_s=timed[5]+base_s)
    if idle>power:
        return dict(point,status="over budget",basis="time and power",missing="idle power exceeds the budget",
                    rate_source=lookup_cost(costs,device,"idle")[2])
    feasible=[]
    for row in in_time:
        energy=row[6]
        total=None if energy is None or base_j is None else energy+base_j
        elapsed,used=budgeted_time(row[5]+base_s,total,idle,power)
        if elapsed is not None and elapsed<=wait:
            feasible.append((row,elapsed,used))
    if known_power and feasible:
        selected,elapsed,used=min(feasible,key=lambda item:choice_rank(item[0]))
        point.update(status=ESTIMATE,basis="time and power")
        if boundary=="full retrieval":
            point.update(query_s=elapsed,query_j=used)
    elif known_power and base_j is not None:
        return dict(point,status="over budget",basis="time and power",missing=base_source)
    else:
        selected=timed
        point["basis"]="time only"
    model,k,length,vectors,quality,active,energy,source=selected
    marginal_t,marginal_j=(budgeted_time(active,energy,idle,power)
                           if point["basis"]=="time and power" else (active,None))
    point.update({field:quality[field] for field in QUALITY_FIELDS[5:]})
    point.update(model=model,k=k,length=length,vectors=vectors,rerank_active_s=active,rerank_s=marginal_t,
                 rerank_j=marginal_j,rate_source=source,delta_ndcg10=quality["ndcg10"]-base["ndcg10"],
                 missing="cheap retrieval cost" if boundary=="prepared candidates" else "")
    if point["basis"]=="time only":
        point["missing"]=(point["missing"]+" and " if point["missing"] else "")+"device power"
    if quality["hits10"] is not None and base["hits10"] is not None:
        point["delta_hits10"]=quality["hits10"]-base["hits10"]
    return point


def make_map(devices,costs,curves,power):
    datasets=sorted(set(MAP_DATASETS)|{d for d,_,_,_,_ in curves})
    return [row_for(dataset,docs,None,device,wait,power,curves,costs)
            for dataset,docs,device,wait in product(datasets,MAP_CORPUS_SIZES,devices,QUERY_WAITS)]


def night_rows(devices,costs,power):
    for device,docs in product(devices,MAP_CORPUS_SIZES):
        seconds,watts,source=lookup_cost(costs,device,"embed")
        out=dict(device=device,documents=docs,wait_s=NIGHT_S,budget_w=power,status=UNKNOWN,source=source)
        standby=idle_w(costs,device)
        if standby>power:
            out.update(status="over budget",source=lookup_cost(costs,device,"idle")[2])
        if seconds is not None:
            count=min(docs,int(Decimal(NIGHT_S)//seconds))
            out["time_only_documents"]=count
            if watts is not None and standby<power:
                delta=max(0,watts-standby)*seconds
                if delta:
                    count=min(count,int(NIGHT_S*(power-standby)//delta))
                out.update(status=ESTIMATE,vector_documents=count,active_s=count*seconds,
                           night_j=standby*NIGHT_S+count*delta)
        yield out


def comparisons(rows,devices):
    axes=("dataset","documents","wait_s","budget_w")
    by_key={(row["device"],*(row[k] for k in axes)):row for row in rows}
    groups={}
    for row in rows:
        chip=row["device"]
        if devices[chip]["role"]!="chip":
            continue
        for ref,dev in devices.items():
            if dev["role"] not in ("gpu","npu"):
                continue
            other=by_key[(ref,*(row[k] for k in axes))]
            for basis in ("time and power","time only"):
                key=chip,ref,basis
                out=groups.setdefault(key,dict(chip=chip,reference=ref,basis=basis,better=0,same=0,worse=0,unknown=0))
                if basis=="time and power":
                    x,y=(p.get("ndcg10") if p["status"]==ESTIMATE else
                         -1 if p["status"]=="over budget" else None for p in (row,other))
                else:
                    x,y=(p.get("time_ndcg10") for p in (row,other))
                if row["boundary"]!=other["boundary"] or x is None or y is None:
                    out["unknown"]+=1
                else:
                    out["better" if x>y else "worse" if x<y else "same"]+=1
    return [dict(row,same_or_worse=row["same"]+row["worse"]) for row in groups.values()]


def collection():
    return [dict(members=n,days=MAP_DAYS,posts_per_member_day=MAP_POSTS_PER_DAY,bytes_per_post=MAP_BYTES_PER_POST,
                 documents=n*MAP_DAYS*MAP_POSTS_PER_DAY,bytes=n*MAP_DAYS*MAP_POSTS_PER_DAY*MAP_BYTES_PER_POST,
                 kind="rough",source="Assume receiving everyone's posts for one month") for n in MAP_MEMBERS]


def display(rows,devices,nights,versus,power):
    print("measured: input quality, latency, and GTE package power for all CPU cores and the integrated GPU. estimated: time and energy under budget. rough: dataset mean. open: missing comparison inputs.")
    print(f"Mean nDCG@10 (difference from cheap retrieval) · time · energy | {power} W | The 30-candidate operating point was chosen after seeing the results")
    print("Routes without power measurements are time only. If package idle power exceeds the budget, the route is over budget.")
    average={(r["documents"],r["wait_s"],r["device"]):r for r in rows if r["dataset"]==MEAN}

    def choice(row):
        if row is not None and row["status"]=="over budget":
            return "over budget"
        if row is None or row["model"]==UNKNOWN:
            return UNKNOWN
        if row["model"]==CHEAP:
            model="cheap retrieval"
        elif not row["k"]:
            model=row["vectors"]
        else:
            model=f'{row["model"]} {row["length"]}t/{row["k"]} docs'
            if row["vectors"]:
                model+=" + "+row["vectors"]
        score=f'{row["ndcg10"]:.3f} ({row["delta_ndcg10"]:+.3f})'
        seconds=row.get("query_s",row["rerank_s"])
        joules=row.get("query_j",row.get("rerank_j"))
        return f"{model} {score} · {seconds:.2f} s, "+(f"{joules:.2f}J" if joules is not None else "J open")

    tables={}
    for docs in MAP_CORPUS_SIZES:
        cells=tuple(tuple(choice(average.get((docs,wait,device))) for wait in QUERY_WAITS) for device in devices)
        tables.setdefault(cells,[]).append(docs)
    for cells,sizes in tables.items():
        print("Corpus "+" / ".join(f"{docs:,} docs" for docs in sizes)+" | prepared candidates")
        print("Device | "+" | ".join(f"{wait} s" for wait in QUERY_WAITS))
        for dev,choices in zip(devices.values(),cells,strict=True):
            print(dev["name"],"|"," | ".join(choices))
    print(f"Documents converted to token vectors in 8 hours ({power} W, estimated energy includes host and idle)")
    print("Device | "+" | ".join(f"{size:,} docs" for size in MAP_CORPUS_SIZES))
    index={(r["device"],r["documents"]):r for r in nights}
    for key,dev in devices.items():
        cells=[]
        for docs in MAP_CORPUS_SIZES:
            r=index[key,docs]
            if r["status"]==ESTIMATE:
                cells.append(f'{r["vector_documents"]:,} docs · {r["night_j"]/3600:.2f}Wh')
            elif "time_only_documents" in r:
                cells.append(f'{r["status"]} (time only: {r["time_only_documents"]:,} docs)')
            else:
                cells.append(r["status"])
        print(dev["name"],"|"," | ".join(cells))
    print("Comparison | equal or lower (ties/lower) · higher · open. Includes four datasets and the mean")
    for chip in (key for key,dev in devices.items() if dev["role"]=="chip"):
        for ref in (key for key,dev in devices.items() if dev["role"] in ("gpu","npu")):
            group=[r for r in versus if (r["chip"],r["reference"])==(chip,ref)]
            cells=[f'{r["basis"]} {r["same_or_worse"]}({r["same"]}/{r["worse"]}) · {r["better"]} · {r["unknown"]}' for r in group]
            print(f'{devices[chip]["name"]} / {devices[ref]["name"]} | '+" | ".join(cells))
    print("MiniLM at 256 tokens failed on this laptop's NPU (measured). GTE time is open. "
          f"Snapdragon X Elite indexing was about {NPU_INDEX_J_PER_CHUNK:.2f} J/chunk (published, different boundary).")
    print("Full cheap retrieval, vector tokenization, and index-writing costs are open. Comparisons cover candidate curves with cost data.")
    print("Chip grades use the original model's observed quality curves. A chip run over the entire curve is open.")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--devices",type=Path,default=HERE/"devices.csv")
    cli.add_argument("--costs",type=Path,default=HERE/"costs.csv")
    cli.add_argument("--quality",type=Path,default=HERE/"quality.csv")
    cli.add_argument("--power-w",type=positive)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    power=Decimal(MAP_POWER_W) if args.power_w is None else args.power_w
    panel=dict(wait_kind="assumed",wait_source="scenarios from the resolution map instructions",budget_kind="assumed",
               budget_source="assumed by the orchestrator" if args.power_w is None else "--power-w input")
    devices=load_devices(args.devices)
    costs=load_costs(args.costs,devices)
    curves=load_quality(args.quality)
    rows=make_map(devices,costs,curves,power)
    nights=list(night_rows(devices,costs,power))
    versus=comparisons(rows,devices)
    common={key:value for key,value in curves.items() if key[2] in (CHEAP,"gte") and not key[4]}
    shares=make_map(devices,costs,common,power)
    versus.extend(dict(row,basis="same GTE, time only") for row in comparisons(shares,devices)
                  if row["basis"]=="time only" and devices[row["reference"]]["role"]=="gpu")
    args.out.mkdir(parents=True,exist_ok=True)
    write_rows(args.out/"map.csv",MAP_FIELDS,(dict(row,**panel) for row in rows))
    write_rows(args.out/"night.csv",NIGHT_FIELDS,(dict(row,**panel) for row in nights))
    write_rows(args.out/"comparison.csv",COMPARISON_FIELDS,versus)
    write_rows(args.out/"collection.csv",COLLECTION_FIELDS,collection())
    display(rows,devices,nights,versus,power)


if __name__=="__main__":
    main()
