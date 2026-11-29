"""GTE 동적 정답의 폭별 산술, 보조 회로 및 메모리 에너지를 합성값으로 환산한다.

실행: python ideas/dig/emu/dynamic_sizing.py --out work/칩사양
줄마다 동시에 16개를 곱한다. 단계별 시간을 직렬로 더하고 보조 회로 복제 수는 명시한 가정이다.
면적은 8비트 곱셈기 등가 면적이다. 보조 회로, 배선, 클록 트리, 저장장치, 메모리 배치의 면적은 미정이다.
에너지는 호스트와 칩의 대기를 포함한다. 기타 보조 연산의 동적 에너지와 전체 검색 비용은 미정이다.
LateOn은 같은 인코더 뼈대에 GTE 정밀도를 빌린 추정이며 LateOn 정수 품질 및 L2 정규화 회로는 미정이다.
"""
import argparse
from decimal import Decimal as D
from pathlib import Path

from chip_medium import HERE, mixed_macs, modern_workload
from chip_sizing import AREA_LIMIT_MM2, GRADE_DIVISORS, positive, write_rows
from resolution import budgeted_time, read_rows
from params import (
    CHIP_LANES, MAP_LENGTHS, MAP_POWER_W, MODERN_DYNAMIC_PROFILES, MODERN_HIDDEN, MODERN_INTERMEDIATE, MODERN_LAYERS,
)

INPUT_FIELDS = ("parameter","unit","value","kind","source")
WORK_FIELDS = ("work","length","unit","mac_8x8","mac_16x8","mac_16x16","dot_macs",
               "aux_wide_products","norm_cycles","softmax_cycles","interp_cycles","scan_cycles","other_cycles","kind","source")
SIZE_FIELDS = ("scenario","device","budget_w","lines","aux_sets","multiplier_mm2","pairs_s","watts",
               "dynamic_j","joules","seconds","kind","source")
REQUEST_FIELDS = ("scenario","device","operation","count","seconds","joules","documents_hour","kind","source")
WIDTHS = ("mac_8x8","mac_16x8","mac_16x16")
POST = ("norm_cycles","softmax_cycles","interp_cycles","scan_cycles","other_cycles")
MEMORY = ("산술만","메모리 낮음","메모리 높음")
LATEON_PROJECTIONS = ((768,1536),(1536,768),(768,128))  # 배포 투영 세 개. 미리계산/late.py.
VECTOR_POOL = 100  # 첫 관문의 고정 후보 풀. MaxSim은 이 풀을 다시 채점한다.
LATEON_QUERY_TOKENS = (32,256)  # 미리계산/late.py, q256.py의 두 입력 상한.
PJ = D("1e-12")


def read_inputs(path):
    entries = {}
    for row in read_rows(path,INPUT_FIELDS):
        name,unit,value,kind,source = (row[k] for k in INPUT_FIELDS)
        if not (name and unit and source) or name in entries or kind not in ("측정","추정","어림","가정","미정"):
            raise ValueError(f"입력 표시가 맞지 않는다 ({name})")
        if bool(value) == (kind == "미정"):
            raise ValueError(f"입력 값과 표시가 맞지 않는다 ({name})")
        entries[name] = positive(value) if value else None
    return entries


def ceildiv(n,d):
    return (n+d-1)//d


def workload(length, values, *, layer=None, lateon=False):
    """AV 항의 에너지는 폭별로, 그 사이클은 weighted_values에서 센다."""
    rows = modern_workload(length)
    if layer is not None:
        chosen = [rows[layer+1]]
    elif lateon:
        chosen = rows[:-1]
    else:
        chosen = rows
    d,f = MODERN_HIDDEN,MODERN_INTERMEDIATE
    layers = [r for r in chosen if "softmax_widths" in r]
    weights = sum(sum(r["dense_macs"]) for r in chosen)
    av = sum(r["attention_macs"] for r in layers)//2
    dense8 = sum(r["dense_macs"][0]+r["dense_macs"][2]+r["dense_macs"][3] for r in layers)
    if lateon:
        weights += length*sum(i*o for i,o in LATEON_PROJECTIONS)
    norm = sum(r["norm_rows"] for r in chosen) + (length if lateon else 0)
    softmax = sum((values["softmax_passes"]*keys+values["softmax_overhead"])*amount
                  for r in layers for keys,amount in r["softmax_widths"])
    interp = sum(r["lookup_values"] for r in layers)//int(values["interp_throughput"])
    interp += len(layers)*values["geglu_latency"]
    scan = (values["scan_cycles"] or values["scan_passes"])*length*(2*d+f)*len(layers)
    other = len(layers)*(3*length*d+values["rotary_latency"]+2*values["residual_latency"])
    if not lateon and layer is None:
        interp += ceildiv(d,int(values["interp_throughput"])) + values["interp_latency"]
        other += length*d+values["mean_overhead"]
    return dict(work="LateOn" if lateon else "GTE",length=length,unit=layer+1 if layer is not None else "전체",
                mac_8x8=dense8,mac_16x8=weights-dense8,mac_16x16=2*av,dot_macs=weights+av,
                aux_wide_products=sum(r["rotary_products"]+r["gate_products"] for r in layers),
                norm_cycles=norm*(values["norm_passes"]*d+values["norm_overhead"]),
                softmax_cycles=softmax,interp_cycles=interp,scan_cycles=scan,other_cycles=other,
                kind="추정",source="model/precision.py, e40c9fa 시험, dynamic_inputs.csv. AV 사이클은 값 섞기에 포함")


def energy(work, values, scenario):
    costs = (values["mac_8"],values["mac_8"]*values["wide_ratio"],
             values["mac_16x16"] or values["mac_8"]*values["wide_ratio"]*values["wide_attention_fallback"])
    joules = PJ*(sum(work[key]*cost for key,cost in zip(WIDTHS,costs,strict=True))+
                  work["aux_wide_products"]*costs[-1])
    share = values["arithmetic_share"]
    if scenario != MEMORY[0]:
        weight = values["weight_share_low" if scenario==MEMORY[1] else "weight_share_high"]
        joules *= (share+values["activation_share"]+weight)/share
    return joules


def time(work,lines,aux,values):
    clocks = ceildiv(work["dot_macs"],lines*CHIP_LANES)
    clocks += sum(ceildiv(work[key],aux) for key in POST)
    return D(clocks)/(values["clock"]*10**6)


def idle(values):
    return values["host_w"]+values["idle_w"]


def size(work,values,scenario,lines,budget,*,aux=None):
    aux = ceildiv(lines,int(values["lines_per_aux"])) if aux is None else aux
    seconds = time(work,lines,aux,values)
    dynamic = energy(work,values,scenario)
    return dict(scenario=scenario,budget_w=budget,lines=lines,aux_sets=aux,
                multiplier_mm2=lines*CHIP_LANES*values["multiplier_area"]/10**6,
                pairs_s=1/seconds,watts=idle(values)+dynamic/seconds,dynamic_j=dynamic,
                joules=dynamic+idle(values)*seconds,seconds=seconds,kind="추정",
                source="dynamic_inputs.csv의 MAC 단가·보조 회로 수·호스트 및 유휴 전력")


def choose(work,values,scenario,budget,area=AREA_LIMIT_MM2):
    maximum = int(D(area)*10**6/(CHIP_LANES*values["multiplier_area"]))
    def fits(lines):
        return size(work,values,scenario,lines,budget)["watts"] <= budget
    if not maximum or not fits(1):
        raise ValueError("줄 하나와 호스트·대기 전력이 예산에 들어오지 않는다")
    lo,hi=1,maximum
    while lo<hi:
        middle=(lo+hi+1)//2
        if fits(middle):
            lo=middle
        else:
            hi=middle-1
    return size(work,values,scenario,lo,budget)


def grades(values,power=MAP_POWER_W):
    work = workload(max(MAP_LENGTHS),values)
    available = D(power)-idle(values)
    return {name:dict(choose(work,values,MEMORY[-1],idle(values)+available/divisor),device=name)
            for name,divisor in GRADE_DIVISORS.items()}


def estimate(work,values,grade,scenario=MEMORY[-1]):
    return size(work,values,scenario,grade["lines"],grade["budget_w"],aux=grade["aux_sets"])


def hybrid_extra(query_tokens,values,grade,scenario=MEMORY[-1]):
    query = workload(query_tokens,values,lateon=True)
    rating = estimate(query,values,grade,scenario)
    dim,doc_tokens = LATEON_PROJECTIONS[-1][-1],max(MAP_LENGTHS)
    vector_bytes = VECTOR_POOL*doc_tokens*dim
    comparisons = vector_bytes*query_tokens
    seconds = D(ceildiv(comparisons,grade["lines"]*CHIP_LANES))/(values["clock"]*10**6)
    seconds += D(vector_bytes)/(values["dram_bandwidth"]*10**9)
    read = 8*vector_bytes*values["dram_energy"] if scenario != MEMORY[0] else 0
    joules = (comparisons*values["mac_8"]+read)*PJ+idle(values)*seconds
    return rating["seconds"]+seconds,rating["joules"]+joules


def requests(values,config):
    rows = []
    length = max(MAP_LENGTHS)
    work = workload(length,values)
    for name,grade in config.items():
        cap = grade["budget_w"]
        standby = idle(values)
        for scenario in MEMORY:
            pair = estimate(work,values,grade,scenario)
            doc = estimate(workload(length,values,lateon=True),values,grade,scenario)
            for count in (30,100):
                seconds,joules = budgeted_time(count*pair["seconds"],count*pair["joules"],standby,cap)
                rows.append(dict(scenario=scenario,device=name,operation="GTE 물음",count=count,
                                 seconds=seconds,joules=joules,kind="추정",
                                 source="고정 256토큰 재순위 경계. 앞단 후보 찾기는 미정"))
            seconds,joules=hybrid_extra(LATEON_QUERY_TOKENS[0],values,grade,scenario)
            seconds,joules=budgeted_time(seconds+10*pair["seconds"],joules+10*pair["joules"],standby,cap)
            rows.append(dict(scenario=scenario,device=name,operation="LateOn int8 + GTE 물음",count=10,
                             seconds=seconds,joules=joules,kind="추정",
                             source="32토큰 물음 인코더와 준비된 벡터 100건 MaxSim. 플래시와 앞단 후보 찾기는 미정"))
            seconds,joules = budgeted_time(doc["seconds"],doc["joules"],standby,cap)
            rows.append(dict(scenario=scenario,device=name,operation="LateOn 문서",count=1,
                             seconds=seconds,joules=joules,documents_hour=3600/seconds,
                             kind="추정",source="256토큰 인코딩. 토큰화, L2, 색인 쓰기 및 정수 품질 미정"))
    return rows


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs",type=Path,default=HERE/"dynamic_inputs.csv")
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--power-w",type=positive,default=D(MAP_POWER_W))
    cli.add_argument("--lines",type=int,nargs="+",default=(),help="전력 제한과 별개로 보고 싶은 양의 줄 수")
    args=cli.parse_args()
    values=read_inputs(args.inputs)
    length=max(MAP_LENGTHS)
    work=workload(length,values)
    exact=mixed_macs(length,(),dynamic_inputs=MODERN_DYNAMIC_PROFILES["dynamic"])
    assert all(work[key]==exact[key] for key in WIDTHS)
    grid=grades(values,args.power_w)
    scenarios=[dict(choose(work,values,label,args.power_w),device="2 W 사양") for label in MEMORY]
    scenarios.extend(grid.values())
    scenarios.append(dict(size(work,values,MEMORY[-1],grid["chip_high"]["lines"],args.power_w,aux=1),
                          device="같은 줄 수 · 보조 회로 한 벌"))
    if any(lines<=0 for lines in args.lines):
        cli.error("줄 수는 양수여야 한다")
    scenarios.extend(dict(size(work,values,MEMORY[-1],lines,args.power_w),device="지정한 줄 수") for lines in args.lines)
    args.out.mkdir(parents=True,exist_ok=True)
    write_rows(args.out/"dynamic_work.csv",WORK_FIELDS,
               [*(workload(length,values,layer=i) for i in range(MODERN_LAYERS)),work,
                workload(length,values,lateon=True)])
    write_rows(args.out/"dynamic_sizes.csv",SIZE_FIELDS,scenarios)
    write_rows(args.out/"dynamic_requests.csv",REQUEST_FIELDS,requests(values,grid))
    print("추정 | 합성 MAC 단가와 Icarus 보조 회로 사이클. 가정 | 호스트·대기와 보조 회로 복제. 미정 | 전체 칩 합성·색인 I/O.")
    for pair in scenarios:
        print(f'{pair["device"]} {pair["scenario"]} | {pair["lines"]}줄 / 보조 {pair["aux_sets"]}벌 | '
              f'{pair["pairs_s"]:.2f}쌍/s | {1000*pair["joules"]:.2f}mJ/쌍 | '
              f'{pair["watts"]:.3f}W | 곱셈기 등가 {pair["multiplier_mm2"]:.3f}mm²')


if __name__=="__main__":
    main()
