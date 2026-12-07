"""Estimate GTE chip energy and the resolution map from RTL phase times and memory accesses.

Run: python attempt3-deep-reading/emu/dynamic_sizing.py --out work/chip-sizing
Figures are model estimates for one candidate. Assume per-phase overlap of DRAM and compute,
and clock only active lanes. Local SRAM read and write energy scales with bytes transferred.
Report a known subtotal without open modules. With them, assume power proportional to Yosys area.
"""
import argparse
from collections import Counter
from decimal import Decimal as D
from functools import lru_cache
from pathlib import Path

from chip_sizing import AREA_LIMIT_MM2, GRADE_DIVISORS, HERE, positive, write_rows
from dynamic_schedule import (
    H, I, LATEON_PROJECTIONS, LATEON_QUERY_TOKENS, VECTOR_POOL, activation_read_requests, bottleneck, ceildiv,
    lane_options, resident_fractions, row_load_ticks, workload,
)
from params import CHIP_LANES, MAP_LENGTHS, MAP_POWER_W, RESIDUAL_BITS
from resolution import budgeted_time, read_rows

INPUT_FIELDS = ("parameter","unit","value","kind","source")
ENERGY_FIELDS = ("projection_j","post_j","controller_j","sram_j","dram_j","leak_j","host_j")
TRAFFIC_FIELDS = ("weights_b","coeff_read_b","coeff_load_b","act_read_b","act_write_b","act_spill_b","score_read_b","score_write_b")
SIZE_FIELDS = ("device","budget_w","period_ns","dram_pj_bit","scale","proxy","status","lines","aux_sets","sram",
               "area_mm2","active_s","seconds","pairs_s","busy_w","watts","standby_w","joules",*ENERGY_FIELDS,
               "projection_cycles","post_cycles","setup_cycles","dram_limited_s",*TRAFFIC_FIELDS,"kind","source")
PHASE_FIELDS = ("stage","layers","cycles","seconds","dot_module","dot_lane_cycles","post_module","post_cycles",
                "dram_limited_s",*TRAFFIC_FIELDS,*ENERGY_FIELDS,"kind","source")
REQUEST_FIELDS = ("device","operation","count","seconds","joules","documents_hour","kind","source")
LAYOUT_FIELDS = ("memory","capacity_bytes","placement","read_pj_per_b","write_pj_per_b","standby_w","kind","source")
MEMORIES = ("act16","act64","act256","act512","act1024","act4096")
POST = ("norm","attention","rotary","residual","geglu","mean","shift","interp")
SCALES = (D(1),D("1.20"),D("1.50"))  # Synthesis power sensitivity from the instructions.
NANO = D("1e-9")
PICO = D("1e-12")
MILLI = D("1e-3")
ANCHOR = "9df6598 rtl16/layer-real/sim16.log L16/P16 all16 + per-phase model"
SOURCE = ANCHOR + ". Effective rates for width-1152 dynamic shifts and the outer loop, routing, CTS, indexing, tokenization, and initial embeddings are open"


def read_inputs(path):
    entries = {}
    for row in read_rows(path,INPUT_FIELDS):
        key,unit,value,kind,source = (row[k] for k in INPUT_FIELDS)
        if not (key and unit and source) or key in entries or kind not in ("measured","estimated","rough","assumed","open"):
            raise ValueError(f"invalid input label ({key})")
        if bool(value) == (kind == "open"):
            raise ValueError(f"input value and label do not match ({key})")
        entries[key] = positive(value) if value else None
    return entries


def module_mw(values, module, kind, proxy, *, area=None):
    name = f"{module}_{kind}_mw"
    if values[name] is not None:
        return values[name]
    if not proxy:
        return D(0)  # Omit only from the subtotal. Keep the open input label.
    area = values[f"{module}_area_um2"] if area is None else area
    # Proxy power density from Design Compiler W8A16 normalization power divided by its 45 nm area.
    return area*values[f"norm_{kind}_mw"]/values["norm_area_um2"]


def hardware(values, lines, aux, sram, proxy, scale, *, gated=False):
    # Dynamic layers have both narrow and wide lanes. Use the wide lane's dynamic power proxy for 16×8.
    row_area = I*RESIDUAL_BITS*values["controller_bit_area"]
    controller_area = values["controller_area_um2"]+(lines-1)*row_area
    logic_area = lines*(values["dot8_area_um2"]+values["dot16x16_area_um2"])+controller_area
    logic_area += aux*sum(values[f"{name}_area_um2"] for name in POST)
    area = logic_area/10**6+values[f"{sram}_area_mm2"]+values["act64_area_mm2"]+aux*values["points_area_mm2"]
    logic_leak = lines*sum(module_mw(values,name,"leak",proxy) for name in ("dot8","dot16x16"))
    logic_leak += aux*sum(module_mw(values,name,"leak",proxy) for name in POST)
    logic_leak += module_mw(values,"controller","leak",proxy,area=controller_area)
    sram_leak = values[f"{sram}_leak_mw"]+values["act64_leak_mw"]+aux*values["points_leak_mw"]
    power = {name:module_mw(values,name,"dynamic",proxy)*scale for name in (*POST,"dot8","dot16x8","dot16x16")}
    controller_mw = module_mw(values,"controller","dynamic",proxy,area=controller_area)*scale
    # Reduce active duty only for row registers. Leakage and other control power stay the same.
    gated_mw = controller_mw*lines*row_area/controller_area if gated else D(0)
    return dict(area_mm2=area,leak_w=(logic_leak*scale+sram_leak)*MILLI,power_mw=power,
                controller_mw=controller_mw-gated_mw,gated_mw=gated_mw)


def residency_bytes(transfers, fractions):
    # For tensors that only partially fit, assign the resident bytes to SRAM and spill the remainder to DRAM.
    return sum(byte_count*fractions[name][0]//fractions[name][1] for name,byte_count in transfers.items())


def access_j(values, macro, reads, writes, *, payload=None):
    size = values[f"{macro}_port_bytes"] if payload is None else payload
    return PICO*(reads*values[f"{macro}_read_pj"]+writes*values[f"{macro}_write_pj"])/size


@lru_cache
def phase_bytes(length, lines, aux, sram_capacity, lateon):
    fractions = resident_fractions(length,sram_capacity)
    rows = []
    for amount,s in workload(length,lines,aux,lateon=lateon):
        reads,writes = sum(s["reads"].values()),sum(s["writes"].values())
        local_reads,local_writes = residency_bytes(s["reads"],fractions),residency_bytes(s["writes"],fractions)
        spill = reads+writes-local_reads-local_writes
        rows.append((amount,s,local_reads,local_writes,dict(weights_b=s["weights"],
                    coeff_read_b=s["coeff"],coeff_load_b=s["coeff_load"],act_read_b=reads,act_write_b=writes,
                    act_spill_b=spill,score_read_b=s["score_reads"]*6,score_write_b=s["score_writes"]*6)))
    return tuple(rows)


def sram_wait_cycles(values, macro, stage, fractions):
    """Extra cycles for one read port. Count requests over 32 bytes as multiple transfers."""
    extra = values.get(f"{macro}_read_clocks",1)-1
    waits = 0
    if extra:
        requests = activation_read_requests(stage)
        port = int(values[f"{macro}_port_bytes"])
        trans = {name:max(requests[name],ceildiv(payload,port)) for name,payload in stage["reads"].items()}
        waits += extra*residency_bytes(trans,fractions)
    waits += (values.get("act64_read_clocks",1)-1)*ceildiv(stage["coeff"],int(values["act64_port_bytes"]))
    waits += (values.get("points_read_clocks",1)-1)*stage["score_reads"]
    return waits


def phase_metrics(values, length, lines, aux, sram, hw, ns, bit_pj, *, lateon=False, detail=False):
    reference = values["reference_ns"]*D("1e-12")  # mW × ns → J. A longer period reduces only instantaneous dynamic power.
    power = hw["power_mw"]
    capacity = int(values[f"{sram}_capacity"])
    resident = resident_fractions(length,capacity)
    for count,s,reads,writes,traffic in phase_bytes(length,lines,aux,capacity,lateon):
        outside = traffic["weights_b"]+traffic["coeff_load_b"]+traffic["act_spill_b"]
        waits = sram_wait_cycles(values,sram,s,resident)
        cycles = s["cycles"]+waits
        loaded = row_load_ticks(s)
        cycle_s = cycles*ns*NANO
        dram_s = D(outside)/(values["dram_bandwidth"]*10**9)
        seconds = max(cycle_s,dram_s)
        # Assume the dot-product lanes idle during tile loads and waits. AV and both tables' internal reads are in auxiliary synthesis power.
        projection_j = power.get(s["dot"],0)*s["dot_ticks"]*reference
        post_ticks_j = power.get(s["post"],0)*s["post_ticks"]*reference
        table_j = aux*sum(power[module]*ticks for module,ticks in s["load"])*reference
        inside_j = access_j(values,sram,reads,writes)
        inside_j += access_j(values,"act64",s["coeff"],s["coeff_load"])
        inside_j += access_j(values,"points",traffic["score_read_b"],traffic["score_write_b"],payload=6)
        detail_fields = dict(sram_extra_cycles=waits,row_load_cycles=loaded) if detail else {}
        yield dict(stage=s["stage"],layers=count,cycles=cycles,seconds=seconds,
                   dot_module=s["dot"],dot_lane_cycles=s["dot_ticks"],post_module=s["post"],post_cycles=s["post_ticks"],
                   dram_limited_s=max(D(0),dram_s-cycle_s),**traffic,projection_j=projection_j,
                   post_j=post_ticks_j+table_j,controller_j=(hw["controller_mw"]*cycles+hw["gated_mw"]*loaded)*reference,
                   **detail_fields,
                   sram_j=inside_j,dram_j=outside*8*bit_pj*PICO,leak_j=hw["leak_w"]*seconds,
                   host_j=values["host_w"]*seconds,kind="estimated",source=SOURCE)


def evaluate(length, values, lines, aux, sram, budget, ns, bit_pj, proxy=True, scale=D(1), *, lateon=False, gated=False, continuous=False):
    hw = hardware(values,lines,aux,sram,proxy,scale,gated=gated)
    rows = list(phase_metrics(values,length,lines,aux,sram,hw,ns,bit_pj,lateon=lateon))
    total = {k:sum(r["layers"]*r[k] for r in rows) for k in (*ENERGY_FIELDS,*TRAFFIC_FIELDS,"dram_limited_s")}
    energy = sum(total[k] for k in ENERGY_FIELDS)
    active = sum(r["layers"]*r["seconds"] for r in rows)
    standby = values["host_w"]+hw["leak_w"]
    if continuous:
        elapsed,used = active,energy
        status = "continuous budget exceeded" if energy>budget*active else "continuous"
    else:
        elapsed,used = budgeted_time(active,energy,standby,budget)
        status = "over budget" if used is None else "including wait" if elapsed>active else "continuous"
    if used is not None:
        total["leak_j"] += (elapsed-active)*hw["leak_w"]
        total["host_j"] += (elapsed-active)*values["host_w"]
    cycles = bottleneck(length,lines,aux)
    return dict(lines=lines,aux_sets=aux,sram=sram,budget_w=budget,period_ns=ns,dram_pj_bit=bit_pj,scale=scale,
                proxy="includes area proxy" if proxy else "known subtotal",
                area_mm2=hw["area_mm2"],active_s=active,seconds=elapsed,pairs_s=1/elapsed if elapsed else None,
                busy_w=energy/active,watts=used/elapsed if elapsed else None,standby_w=standby,joules=used,
                projection_cycles=cycles["projection"],post_cycles=cycles["post"],setup_cycles=cycles["setup"],**total,
                status=status,
                kind="estimated",source=SOURCE)


@lru_cache
def balanced_aux(length, lines):
    """First auxiliary set count where total post-processing cycles no longer exceed projection cycles. At most one set per lane."""
    for aux in range(1,lines+1):
        cycles = bottleneck(length,lines,aux)
        if cycles["post"] <= cycles["projection"]:
            return aux
    return lines


def choose(length, values, budget, ns, bit_pj, proxy=True, scale=D(1), *, memories=MEMORIES, area=AREA_LIMIT_MM2, continuous=False, gated=False):
    best = None
    for sram in memories:
        for lines in lane_options():
            for aux in range(1,balanced_aux(length,lines)+1):
                hw = hardware(values,lines,aux,sram,proxy,scale)
                if hw["area_mm2"]>area or hw["leak_w"]+values["host_w"]>=budget:
                    break
                point = evaluate(length,values,lines,aux,sram,budget,ns,bit_pj,proxy,scale,gated=gated,continuous=continuous)
                if continuous and point["status"]!="continuous":
                    continue
                if best is None or (point["pairs_s"],-point["area_mm2"]) > (best["pairs_s"],-best["area_mm2"]):
                    best = point
    if best is None:
        return dict(budget_w=budget,period_ns=ns,dram_pj_bit=bit_pj,scale=scale,
                    proxy="includes area proxy" if proxy else "known subtotal",status="no feasible design",
                    kind="estimated",source=SOURCE)
    return best


def grades(values,power=MAP_POWER_W):
    length = max(MAP_LENGTHS)
    available = D(power)-values["host_w"]
    return {name:dict(choose(length,values,values["host_w"]+available/divisor,
                            values["slow_ns"],values["dram_high"]),device=name)
            for name,divisor in GRADE_DIVISORS.items()}


def estimate(length,values,grade,*,lateon=False):
    return evaluate(length,values,grade["lines"],grade["aux_sets"],grade["sram"],grade["budget_w"],
                    grade["period_ns"],grade["dram_pj_bit"],lateon=lateon)


def hybrid_extra(query_tokens,values,grade):
    query = estimate(query_tokens,values,grade,lateon=True)
    dim = LATEON_PROJECTIONS[-1][-1]
    vector_bytes = VECTOR_POOL*max(MAP_LENGTHS)*dim
    products = vector_bytes*query_tokens
    cycles = ceildiv(products,grade["lines"]*CHIP_LANES)
    c_s = cycles*grade["period_ns"]*NANO
    dram_s = D(vector_bytes)/(values["dram_bandwidth"]*10**9)
    seconds = max(c_s,dram_s)
    dot = products/ D(CHIP_LANES)*values["dot8_dynamic_mw"]*values["reference_ns"]*PICO
    read = 8*vector_bytes*grade["dram_pj_bit"]*PICO
    return query["active_s"]+seconds,query["active_s"]*query["busy_w"]+dot+read+grade["standby_w"]*seconds


def requests(values,config):
    length = max(MAP_LENGTHS)
    for name,grade in config.items():
        if "lines" not in grade:
            continue
        pair = estimate(length,values,grade)
        doc = estimate(length,values,grade,lateon=True)
        for count in (30,100):  # Operating point chosen after seeing results, plus the comparison point.
            yield dict(device=name,operation="GTE query",count=count,seconds=count*pair["seconds"],
                       joules=count*pair["joules"],kind="estimated",source="Partial estimate for prepared 256-token candidates, including post-processing")
        t,j = hybrid_extra(LATEON_QUERY_TOKENS[0],values,grade)
        t,j = budgeted_time(t+10*pair["active_s"],j+10*pair["active_s"]*pair["busy_w"],
                            grade["standby_w"],grade["budget_w"])
        yield dict(device=name,operation="LateOn int8 + GTE query",count=10,seconds=t,
                   joules=j,kind="estimated",
                   source="32-token query, MaxSim over 100 prepared vectors, and 10 GTE candidates. L2, flash, and max-comparison costs are open")
        yield dict(device=name,operation="LateOn document",count=1,seconds=doc["seconds"],joules=doc["joules"],
                   documents_hour=3600/doc["seconds"],kind="estimated",
                   source="256-token LateOn estimate mapped to the same 22-layer widths. Tokenization, L2, index writes, and integer quality are open")


def layout(values,config):
    for device,grade in config.items():
        if "lines" not in grade:
            continue
        sram = grade["sram"]
        for role,macro,n,payload,placement in (
            ("activations",sram,1,values[f"{sram}_port_bytes"],"Addresses in N8, QKV, residual, context, Y, X2, U, G, Z order. The tail spills to DRAM"),
            ("coefficients","act64",1,values["act64_port_bytes"],"Load each phase's distinct coefficients once from DRAM and reread locally"),
            ("scores","points",grade["aux_sets"],6,"One 48-bit row at a time, stored as 64 bits in each auxiliary set"),
        ):
            yield dict(memory=f"{device} {role}",capacity_bytes=n*values[f"{macro}_capacity"],placement=placement,
                       read_pj_per_b=values[f"{macro}_read_pj"]/payload,write_pj_per_b=values[f"{macro}_write_pj"]/payload,
                       standby_w=n*values[f"{macro}_leak_mw"]*MILLI,kind="estimated",
                       source="Raw CACTI results and assumed placement. Internal table storage is included in the GeGLU and attention estimates")
        yield dict(memory=f"{device} weights",placement="Read once per layer from DRAM into the lane registers",
                   read_pj_per_b=8*grade["dram_pj_bit"],kind="estimated",source="DRAM inputs and RTL read bytes")


def experiments(length,values,power,high):
    for ns in (values["reference_ns"],values["slow_ns"]):
        for bit in (values["dram_low"],values["dram_high"]):
            for scale in SCALES:
                for proxy in (False,True):
                    yield dict(choose(length,values,power,ns,bit,proxy,scale),device="2 W search")
    for sram in MEMORIES:
        yield dict(choose(length,values,power,values["slow_ns"],values["dram_high"],memories=(sram,)),
                   device=f"activation SRAM {sram}")
    for bit in (values["dram_low"],values["dram_high"]):
        yield dict(choose(length,values,power,values["slow_ns"],bit,continuous=True),device="continuous 2 W")
    if "lines" in high:
        shape = high["lines"],high["aux_sets"],high["sram"]
        for bit in (values["dram_low"],values["dram_high"]):
            for scale in SCALES:
                for proxy in (False,True):
                    yield dict(evaluate(length,values,*shape,power,values["slow_ns"],bit,proxy,scale),
                               device="same high-spec design")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs",type=Path,default=Path(HERE)/"dynamic_inputs.csv")
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--power-w",type=positive,default=D(MAP_POWER_W))
    cli.add_argument("--lines",type=int,nargs="+",choices=lane_options(),default=(),
                     help="lane counts to check with the high-spec design's buffer, period, and DRAM")
    args=cli.parse_args()
    v=read_inputs(args.inputs)
    length=max(MAP_LENGTHS)
    config=grades(v,args.power_w)
    high=config["chip_high"]
    cases=[*experiments(length,v,args.power_w,high),*config.values()]
    if args.lines and "lines" not in high:
        cli.error("no eligible buffer for the high-spec design")
    for lines in args.lines:
        point=evaluate(length,v,lines,balanced_aux(length,lines),high["sram"],args.power_w,
                       high["period_ns"],high["dram_pj_bit"])
        if point["area_mm2"]>AREA_LIMIT_MM2:
            point["status"]="over area limit"
        cases.append(dict(point,device="requested lane count"))
    args.out.mkdir(parents=True,exist_ok=True)
    write_rows(args.out/"bottom_sizes.csv",SIZE_FIELDS,cases)
    write_rows(args.out/"bottom_requests.csv",REQUEST_FIELDS,requests(v,config))
    write_rows(args.out/"bottom_memory.csv",LAYOUT_FIELDS,layout(v,config))
    write_rows(args.out/"bottom_missing.csv",INPUT_FIELDS,
               (r for r in read_rows(args.inputs,INPUT_FIELDS) if r["kind"]=="open"))
    def phases(grade):
        spec = grade["lines"],grade["aux_sets"],grade["sram"]
        return phase_metrics(v,length,*spec,hardware(v,*spec,True,D(1)),grade["period_ns"],grade["dram_pj_bit"])
    for name,grade in config.items():
        if "lines" in grade:
            write_rows(args.out/f"{name}_phases.csv",PHASE_FIELDS,phases(grade))
    print("estimated | RTL phase times and access bytes, DC and CACTI. assumed | Yosys power per area, host, memory placement, and replication. open | Full-chip power.")
    print(f"Old arithmetic {v['old_arithmetic_mj']} mJ/pair, old 30-candidate point {v['old_query_s']:.2f} s {v['old_query_j']} J (estimated)")
    first = next(((n,balanced_aux(length,n)) for n in lane_options()
                  if bottleneck(length,n,1)["post"]>bottleneck(length,n,1)["projection"]),None)
    print(f"Lane count where one auxiliary set becomes the bottleneck, and balanced set count (estimated): {first}")
    for row in cases:
        if "lines" in row:
            print(f'{row["device"]} {row["period_ns"]}ns {row["dram_pj_bit"]}pJ/bit ×{row["scale"]} {row["proxy"]} | '
                  f'{row["lines"]} lanes {row["aux_sets"]} aux sets {row["sram"]} | {row["pairs_s"]:.3f} pairs/s '
                  f'{1000*row["joules"]:.2f} mJ/pair | {row["watts"]:.3f}W (active {row["busy_w"]:.3f}W) '
                  f'{row["area_mm2"]:.2f}mm² {row["status"]}')
        else:
            print(f'{row["device"]} | {row["status"]}')


if __name__ == "__main__":
    main()
