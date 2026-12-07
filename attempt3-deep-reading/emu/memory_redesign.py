"""Estimate low-leakage SRAM and row-register clock gating with the same RTL phase model.

Run: python attempt3-deep-reading/emu/memory_redesign.py --cells <CACTI cells.csv> --out <output directory>
Keep the existing RTL results in the raw data. Compute comparison rows at the same 4 ns and continuous 2 W.
Pick the lowest-leakage peripheral circuit that meets 4 ns. Allow two cycles if a single cycle is too short.
Use CACTI data at 330 K with synthesized power. Two-cycle reads and clock-gating effects are assumed.
"""
import argparse
from decimal import Decimal as D, ROUND_CEILING
from pathlib import Path

from dynamic_sizing import HERE, PHASE_FIELDS, SCALES, SIZE_FIELDS, choose, evaluate, hardware, phase_metrics, read_inputs
from params import MAP_LENGTHS, MAP_POWER_W
from resolution import read_rows, write_rows

CACTI_FIELDS = ("capacity_bytes","port_bits","cell","peripheral","temperature_k","read_pj","write_pj","leak_mw",
                "access_ns","cycle_ns","area_mm2","source")
CELL_TABLE_FIELDS = (*CACTI_FIELDS,"read_clocks","kind")
DETAIL_FIELDS = ("sram_extra_cycles","row_load_cycles")
COMPARE_FIELDS = ("design","rtl_scope","memory_cell","controller_design","read_clocks","q30_active_s","q30_active_j",
                  "sram_extra_cycles","row_load_share",*SIZE_FIELDS)
TEMPERATURE = 330  # Assumed. Use the highest temperature in the planned 300–330 K range.


def cells(path):
    for row in read_rows(path,CACTI_FIELDS):
        integers = {k:int(row[k]) for k in ("capacity_bytes","port_bits","temperature_k")}
        quantities = {k:D(row[k]) for k in ("read_pj","write_pj","leak_mw","access_ns","cycle_ns","area_mm2")}
        if not all(v.is_finite() and v>0 for v in quantities.values()):
            raise ValueError(f'expected a finite positive CACTI value ({row["source"]})')
        yield dict(row,**integers,**quantities)


def read_clocks(cell,period):
    # Both access time and time until the next access count for a single port.
    limit = max(cell["access_ns"],cell["cycle_ns"])
    return int((limit/period).to_integral_value(rounding=ROUND_CEILING))


def low_power_inputs(original,records,period):
    by_size = {}
    for row in records:
        if row["cell"]!="lstp" or row["temperature_k"]!=TEMPERATURE:
            continue
        if row["port_bits"]!=(64 if row["capacity_bytes"]==4096 else 256):
            continue
        clocks = read_clocks(row,period)
        if clocks<=2:
            by_size.setdefault(row["capacity_bytes"],[]).append((clocks,row))
    updated = original.copy()
    memories = []
    selected = {}
    for size,options in sorted(by_size.items()):
        clocks,row = min(options,key=lambda pair:(pair[0],pair[1]["leak_mw"],pair[1]["access_ns"]))
        name = "points" if size==4096 else f"act{size//1024}"
        updated.update({f"{name}_capacity":size,f"{name}_port_bytes":row["port_bits"]//8,
                        f"{name}_read_clocks":clocks,
                        **{f"{name}_{k}":row[k] for k in ("read_pj","write_pj","leak_mw","area_mm2")}})
        if name!="points":
            memories.append(name)
        selected[name] = row | {"read_clocks":clocks,"kind":"estimated"}
    if not memories or not {"points","act64"}<=selected.keys():
        raise ValueError("no CACTI results at 330 K that fit in two cycles for the activation, coefficient, and partial-sum buffers")
    return updated,tuple(memories),selected


def details(length,values,point,gated):
    spec = point["lines"],point["aux_sets"],point["sram"]
    hw = hardware(values,*spec,True,point["scale"],gated=gated)
    return phase_metrics(values,length,*spec,hw,point["period_ns"],point["dram_pj_bit"],detail=True)


def labeled(length,point,values,design,gated,memory_label):
    labels = dict(design=design,memory_cell=memory_label,
                  rtl_scope="Phases and write enables are in RTL. SRAM cell is a physical choice from CACTI",
                  controller_design="assumed: allow the row-register clock only on load cycles" if gated
                  else "Current RTL write condition. No additional clock-tree savings applied")
    if "sram" in point:
        clocks = values.get(f'{point["sram"]}_read_clocks',1)
        labels["read_clocks"] = clocks
        if clocks>1:
            labels["rtl_scope"] += ". Two-cycle response integration is unimplemented"
    if "lines" not in point:
        return dict(point,**labels)
    phases = list(details(length,values,point,gated))
    total_cycles,read_waits,load_ticks = (sum(p["layers"]*p[k] for p in phases)
                                         for k in ("cycles",*DETAIL_FIELDS))
    return dict(point,**labels,
                q30_active_s=30*point["active_s"],q30_active_j=30*point["active_s"]*point["busy_w"],
                sram_extra_cycles=read_waits,row_load_share=D(load_ticks)/total_cycles)


def compare(original,updated,length,memories,selected,budget,period):
    for dram in (original["dram_low"],original["dram_high"]):
        for scale in SCALES:
            baseline = choose(length,original,budget,period,dram,scale=scale,continuous=True)
            yield labeled(length,baseline,original,"current HP",False,"ITRS-HP cells and peripherals at 360 K")
            new = choose(length,updated,budget,period,dram,scale=scale,memories=memories,continuous=True,gated=True)
            name = new.get("sram")
            cell = selected.get(name)
            label = f'ITRS-LSTP cells, ITRS-{cell["peripheral"].upper()} peripherals at {TEMPERATURE} K' if cell else ""
            if name:
                net = new["lines"],new["aux_sets"],name
                ungated = evaluate(length,updated,*net,budget,period,dram,scale=scale,continuous=True)
                yield labeled(length,ungated,updated,"same low-leakage design before clock gating",False,label)
            yield labeled(length,new,updated,"low leakage + clock gating",True,label)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--inputs",type=Path,default=HERE/"dynamic_inputs.csv")
    args=parser.parse_args()
    original=read_inputs(args.inputs)
    length,period,budget=max(MAP_LENGTHS),original["reference_ns"],D(MAP_POWER_W)
    records=list(cells(args.cells))
    updated,memories,selected=low_power_inputs(original,records,period)
    args.out.mkdir(parents=True,exist_ok=True)
    write_rows(args.out/"memory-cells.csv",CELL_TABLE_FIELDS,
               (dict(c,read_clocks=read_clocks(c,period),kind="estimated") for c in records))
    write_rows(args.out/"selected-cells.csv",CELL_TABLE_FIELDS,selected.values())
    table=list(compare(original,updated,length,memories,selected,budget,period))
    write_rows(args.out/"design-variants.csv",COMPARE_FIELDS,table)
    candidates = []
    for ram in memories:
        cell = selected[ram]
        memory_label = f'ITRS-LSTP cells, ITRS-{cell["peripheral"].upper()} peripherals at {TEMPERATURE} K'
        for dram in (original["dram_low"],original["dram_high"]):
            point=choose(length,updated,budget,period,dram,memories=(ram,),continuous=True,gated=True)
            candidates.append(labeled(length,dict(point,sram=ram),updated,"low leakage + clock gating",True,memory_label))
    write_rows(args.out/"memory-sizes.csv",COMPARE_FIELDS,candidates)
    for point in table:
        if point["design"]=="low leakage + clock gating" and point["scale"]==1 and "lines" in point:
            write_rows(args.out/f'dram{point["dram_pj_bit"]}_phases.csv',(*PHASE_FIELDS,*DETAIL_FIELDS),
                       details(length,updated,point,True))
    print("estimated | CACTI low-leakage macros and synthesized power. assumed | Row-register clock gating, read latency, and full-chip placement.")
    for point in table:
        head=f'{point["design"]} {point["dram_pj_bit"]} pJ/bit ×{point["scale"]}'
        if "lines" not in point:
            print(f'{head} | {point["status"]}')
            continue
        print(f'{head} | {point["sram"]} {point["lines"]} lanes/{point["aux_sets"]} aux sets '
              f'{point["read_clocks"]}-cycle read | {point["busy_w"]:.3f}W | '
              f'{1/point["active_s"]:.3f} pairs/s | 30 candidates {point["q30_active_s"]:.2f} s / {point["q30_active_j"]:.2f}J')


if __name__=="__main__":
    main()
