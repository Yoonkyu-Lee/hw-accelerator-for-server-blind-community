"""낮은 누설의 SRAM과 행 레지스터 클록 차단의 효과를 같은 RTL 단계식으로 계산한다.

실행: python ideas/dig/emu/memory_redesign.py --cells <CACTI cells.csv> --out <결과 폴더>
현재 RTL의 행은 기존 원본에 남긴다. 여기서는 같은 4 ns·연속 2 W의 대조 행을 낸다.
4 ns에 맞는 주변 회로 중 누설이 낮은 쪽을 고른다. 1클록이 안 되면 2클록까지 본다.
CACTI 값을 330 K에서 골라 합성 전력과 함께 쓴다. 2클록 읽기와 클록 차단 효과는 가정이다.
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
TEMPERATURE = 330  # 가정. 측정 계획의 300~330 K 가운데 가장 높은 온도를 사용.


def cells(path):
    for row in read_rows(path,CACTI_FIELDS):
        integers = {k:int(row[k]) for k in ("capacity_bytes","port_bits","temperature_k")}
        quantities = {k:D(row[k]) for k in ("read_pj","write_pj","leak_mw","access_ns","cycle_ns","area_mm2")}
        if not all(v.is_finite() and v>0 for v in quantities.values()):
            raise ValueError(f'CACTI 값이 유한한 양수가 아니다 ({row["source"]})')
        yield dict(row,**integers,**quantities)


def read_clocks(cell,period):
    # 단일 포트의 access와 다음 접근까지의 시간 모두 클록 수에 든다.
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
        selected[name] = row | {"read_clocks":clocks,"kind":"추정"}
    if not memories or not {"points","act64"}<=selected.keys():
        raise ValueError("330 K에서 활성값·계수·부분합 버퍼에 사용할 최대 2클록 CACTI 결과가 없다")
    return updated,tuple(memories),selected


def details(length,values,point,gated):
    spec = point["lines"],point["aux_sets"],point["sram"]
    hw = hardware(values,*spec,True,point["scale"],gated=gated)
    return phase_metrics(values,length,*spec,hw,point["period_ns"],point["dram_pj_bit"],detail=True)


def labeled(length,point,values,design,gated,memory_label):
    labels = dict(design=design,memory_cell=memory_label,
                  rtl_scope="단계·쓰기 인에이블은 RTL. SRAM 셀은 CACTI의 물리 선택",
                  controller_design="가정: 행 레지스터의 클록만 로드 클록에 개방" if gated
                  else "기존 RTL의 쓰기 조건. 클록 나무 추가 절감 미적용")
    if "sram" in point:
        clocks = values.get(f'{point["sram"]}_read_clocks',1)
        labels["read_clocks"] = clocks
        if clocks>1:
            labels["rtl_scope"] += ". 2클록 응답 연결은 미구현"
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
            yield labeled(length,baseline,original,"현행 HP",False,"ITRS-HP 셀·주변 360 K")
            new = choose(length,updated,budget,period,dram,scale=scale,memories=memories,continuous=True,gated=True)
            name = new.get("sram")
            cell = selected.get(name)
            label = f'ITRS-LSTP 셀, ITRS-{cell["peripheral"].upper()} 주변 {TEMPERATURE} K' if cell else ""
            if name:
                net = new["lines"],new["aux_sets"],name
                ungated = evaluate(length,updated,*net,budget,period,dram,scale=scale,continuous=True)
                yield labeled(length,ungated,updated,"같은 저누설 구성 · 차단 전",False,label)
            yield labeled(length,new,updated,"저누설 + 클록 차단",True,label)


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
               (dict(c,read_clocks=read_clocks(c,period),kind="추정") for c in records))
    write_rows(args.out/"selected-cells.csv",CELL_TABLE_FIELDS,selected.values())
    table=list(compare(original,updated,length,memories,selected,budget,period))
    write_rows(args.out/"design-variants.csv",COMPARE_FIELDS,table)
    candidates = []
    for ram in memories:
        cell = selected[ram]
        memory_label = f'ITRS-LSTP 셀, ITRS-{cell["peripheral"].upper()} 주변 {TEMPERATURE} K'
        for dram in (original["dram_low"],original["dram_high"]):
            point=choose(length,updated,budget,period,dram,memories=(ram,),continuous=True,gated=True)
            candidates.append(labeled(length,dict(point,sram=ram),updated,"저누설 + 클록 차단",True,memory_label))
    write_rows(args.out/"memory-sizes.csv",COMPARE_FIELDS,candidates)
    for point in table:
        if point["design"]=="저누설 + 클록 차단" and point["scale"]==1 and "lines" in point:
            write_rows(args.out/f'dram{point["dram_pj_bit"]}_phases.csv',(*PHASE_FIELDS,*DETAIL_FIELDS),
                       details(length,updated,point,True))
    print("추정 | CACTI 저누설 매크로와 합성 전력. 가정 | 행 레지스터의 클록 차단, 읽기 대기, 칩 전체 배치.")
    for point in table:
        head=f'{point["design"]} {point["dram_pj_bit"]} pJ/bit ×{point["scale"]}'
        if "lines" not in point:
            print(f'{head} | {point["status"]}')
            continue
        print(f'{head} | {point["sram"]} {point["lines"]}줄/{point["aux_sets"]}벌 '
              f'{point["read_clocks"]}클록 읽기 | {point["busy_w"]:.3f}W | '
              f'{1/point["active_s"]:.3f}쌍/s | 30건 {point["q30_active_s"]:.2f}초 / {point["q30_active_j"]:.2f}J')


if __name__=="__main__":
    main()
