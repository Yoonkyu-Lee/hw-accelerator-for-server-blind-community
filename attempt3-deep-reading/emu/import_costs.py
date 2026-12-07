"""Import first-gate CPU/GPU latency and dynamic chip estimates into the resolution map cost table.

Run: python attempt3-deep-reading/emu/import_costs.py --measurements work/measurements/dig --out attempt3-deep-reading/emu/costs.csv
When raw RAPL data are available, take GTE 256-token time and power from the same window for all CPU cores and the GPU.
Estimate shorter lengths using the 256-token GTE chip specification. Ettin chip costs are open.
"""
import argparse
from pathlib import Path
from statistics import median

from dynamic_sizing import (
    HERE, LATEON_QUERY_TOKENS, estimate, grades, hybrid_extra, read_inputs,
)
from import_quality import read, source
from resolution import ALL_LENGTHS, COST_FIELDS, MAP_LENGTHS, UNKNOWN, write_rows

DEVICES = {"cpu1":"cpu_one","cpuall":"cpu_all","GPU":"gpu","NPU":"npu"}
MODELS = {"mid":"gte","small":"small","large":"large"}
ETTIN = ("ettin32","ettin68")  # Two lower-resolution points from decision 114.


def row(device,stage,model="",length="",seconds=None,watts=None,*,origin,power_origin=None,kind="measured",power_kind=None):
    return dict(device=device,operation=stage,model=model,length=length,documents="",
                seconds=seconds,seconds_kind=kind if seconds is not None else UNKNOWN,seconds_source=origin,
                watts=watts,watts_kind=(power_kind or ("assumed" if stage=="idle" else "estimated")) if watts is not None else UNKNOWN,
                watts_source=power_origin or ("measurement pending" if watts is None else origin))


def package_costs(folder):
    path=folder/"summary.json"
    if not path.exists():
        return
    data=read(path)
    floor=data["idle_w"]
    if not floor>0 or data["idle_runs"]<2:
        raise ValueError("insufficient idle package measurements")
    for name,device in (("CPU","cpu_all"),("GPU","gpu")):
        test=data["devices"][name]
        count,total,energy=(test[field] for field in ("pairs","total_s","gross_j"))
        if count<900 or test["repeats"]!=3 or min(total,energy)<=0:
            raise ValueError(f"{device} has insufficient package measurements")
        note=" reference value (see the raw data for measurement conditions)" if test["reference_only"] else ""
        origin=f"{source(path)}#/devices/{name} RAPL_Package0_PKG full window{note}"
        yield row(device,"rerank","gte",256,total/count,energy/total,origin=origin,power_kind="measured")
        yield row(device,"idle",seconds=1,watts=floor,origin="per-second cost unit",
                  power_origin=f"{source(path)}#/idle_w RAPL package median over the idle window{note}",
                  kind="assumed",power_kind="measured")


def measured_costs(root):
    first = root/"2026-11-29-first-gate"
    bench = first/"bench.json"
    buckets = {}
    failure = {}
    package = root/"2026-11-29-device-power"
    direct = list(package_costs(package))
    replaced = {(r["device"],r["model"],r["length"]) for r in direct if r["operation"]=="rerank"}
    attempt=package/"npu.json"
    if attempt.exists():
        replaced.add(("npu","gte",256))
    for i,test in enumerate(read(bench)):
        old,device,length = (test[k] for k in ("model","device","L"))
        if old not in MODELS or device not in DEVICES:
            continue
        # Include MiniLM's successful 128-token NPU run and distinguish it from the 256-token failure.
        key = DEVICES[device],MODELS[old],length
        if key in replaced:
            continue
        link = f'{source(bench)}#/{i} (batch {test["batch"]})'
        if "ms_per_pair" in test:
            seconds = median(test["ms_per_pair"])/1000
            previous = buckets.get(key)
            if previous is None or seconds<previous[0]:
                buckets[key]=seconds,link
        elif "error" in test:
            failure[key]=link+" device execution or setup failed"
    for (device,model,length),(seconds,link) in buckets.items():
        yield row(device,"rerank",model,length,seconds,origin=link+" fastest batch median at this length")
    for (device,model,length),link in failure.items():
        if (device,model,length) not in buckets:
            yield row(device,"rerank",model,length,origin=link)
    yield from direct
    documents = root/"2026-11-29-precompute"/"ladder.json"
    timing = read(documents)["datasets"]
    name = max(timing,key=lambda d:timing[d]["lateon"]["ms_per_doc"])
    yield row("gpu","embed",seconds=timing[name]["lateon"]["ms_per_doc"]/1000,
              origin=f"{source(documents)}#/datasets/{name}/lateon/ms_per_doc (OpenVINO integrated GPU, actual document lengths)")
    yield row("npu","embed",origin="LateOn has not been measured on the same laptop. The published Snapdragon figure has a different measurement boundary")
    if ("npu","gte",256) not in (buckets.keys()|failure.keys()):
        origin="Laptop NPU failed at 256 tokens. GTE time per pair is unverified"
        if attempt.exists():
            status=read(attempt)["status"]
            outcome={"failed":"GTE execution failed","timeout":"Initial GTE run timed out",
                     "compiled-and-one-batch-completed":"First GTE batch completed"}[status]
            origin=f"{source(attempt)} {outcome}. Sustained throughput and power are open"
        yield row("npu","rerank","gte",256,origin=origin)


def chip_costs(values):
    for device,grade in grades(values).items():
        if "lines" not in grade:
            yield row(device,"idle",origin="no 2 W design from the phase and memory model")
            continue
        spec=(f'{grade["lines"]} lanes, {grade["aux_sets"]} auxiliary sets, activations {grade["sram"]}, '
              f'{grade["period_ns"]} ns, DRAM {grade["dram_pj_bit"]} pJ/bit '
              '(dynamic_inputs.csv. Includes the Yosys area-based power proxy, converted from active time to the map budget)')
        yield row(device,"idle",seconds=1,watts=grade["standby_w"],origin="per-second cost unit",
                  power_origin="Assumed host power and DC/CACTI leakage. Use a Yosys area proxy for open logic leakage",
                  kind="assumed",power_kind="estimated")
        for length in ALL_LENGTHS:
            pair = estimate(length,values,grade)
            yield row(device,"rerank","gte",length,pair["active_s"],pair["busy_w"],origin=spec,kind="estimated")
            for name in ETTIN:
                yield row(device,"rerank",name,length,origin="Ettin chip phases, memory accesses, and integer quality are open")
        for query in LATEON_QUERY_TOKENS:
            extra,joules=hybrid_extra(query,values,grade)
            yield row(device,"vectors",f"lateon/int8-q{query}",max(MAP_LENGTHS),extra,joules/extra,kind="estimated",
                      origin=f"{spec}. LateOn query and MaxSim over prepared vectors. Index and flash costs are open")
        doc=estimate(max(MAP_LENGTHS),values,grade,lateon=True)
        yield row(device,"embed",seconds=doc["active_s"],watts=doc["busy_w"],kind="estimated",
                  origin=f"{spec}. Uses GTE widths for LateOn. L2, writes, and storage latency are open")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--measurements",type=Path,required=True)
    cli.add_argument("--inputs",type=Path,default=HERE/"dynamic_inputs.csv")
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    device=[*measured_costs(args.measurements),*chip_costs(read_inputs(args.inputs))]
    args.out.parent.mkdir(parents=True,exist_ok=True)
    write_rows(args.out,COST_FIELDS,device)
    print(f"Imported {len(device)} cost rows ({args.out})")


if __name__=="__main__":
    main()
