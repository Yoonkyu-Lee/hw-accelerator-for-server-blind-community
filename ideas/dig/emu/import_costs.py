"""첫 관문의 CPU·GPU 지연과 동적 칩 사양을 해상도 지도 비용표에 옮긴다.

실행: python ideas/dig/emu/import_costs.py --measurements work/측정/dig --out ideas/dig/emu/costs.csv
RAPL 원본이 있으면 CPU 전체와 GPU의 GTE 256토큰 시간·전력을 같은 창에서 가져온다.
다른 실행의 실측 전력은 미정이다. GTE의 두 낮은 모형 점은 MAC 비례 추정이다.
"""
import argparse
from decimal import Decimal as D
from pathlib import Path
from statistics import median

from dynamic_sizing import (
    HERE, LATEON_QUERY_TOKENS, estimate, grades, hybrid_extra, idle, read_inputs, workload,
)
from import_quality import read, source
from resolution import ALL_LENGTHS, COST_FIELDS, MAP_LENGTHS, UNKNOWN, write_rows

DEVICES = {"cpu1":"cpu_one","cpuall":"cpu_all","GPU":"gpu","NPU":"npu"}
MODELS = {"mid":"gte","small":"small","large":"large"}
ETTIN = ("ettin32","ettin68")  # 결정 114의 낮은 해상도 두 점.


def row(device,stage,model="",length="",seconds=None,watts=None,*,origin,power_origin=None,kind="측정",power_kind=None):
    return dict(device=device,operation=stage,model=model,length=length,documents="",
                seconds=seconds,seconds_kind=kind if seconds is not None else UNKNOWN,seconds_source=origin,
                watts=watts,watts_kind=(power_kind or ("가정" if stage=="idle" else "추정")) if watts is not None else UNKNOWN,
                watts_source=power_origin or ("측정 대기" if watts is None else origin))


def package_costs(folder):
    path=folder/"summary.json"
    if not path.exists():
        return
    data=read(path)
    floor=data["idle_w"]
    if not floor>0 or data["idle_runs"]<2:
        raise ValueError("패키지 유휴 측정이 부족하다")
    for name,device in (("CPU","cpu_all"),("GPU","gpu")):
        test=data["devices"][name]
        count,total,energy=(test[field] for field in ("pairs","total_s","gross_j"))
        if count<900 or test["repeats"]!=3 or min(total,energy)<=0:
            raise ValueError(f"{device} 패키지 측정이 부족하다")
        note=" 참고값(측정 조건은 원본 참조)" if test["reference_only"] else ""
        origin=f"{source(path)}#/devices/{name} RAPL_Package0_PKG 전체 창{note}"
        yield row(device,"rerank","gte",256,total/count,energy/total,origin=origin,power_kind="측정")
        yield row(device,"idle",seconds=1,watts=floor,origin="초당 비용의 단위",
                  power_origin=f"{source(path)}#/idle_w RAPL 패키지의 유휴 구간 중앙값{note}",
                  kind="가정",power_kind="측정")


def measured_costs(root):
    first = root/"2026-11-29-첫관문"
    bench = first/"bench.json"
    buckets = {}
    failure = {}
    package = root/"2026-11-29-기기전력"
    direct = list(package_costs(package))
    replaced = {(r["device"],r["model"],r["length"]) for r in direct if r["operation"]=="rerank"}
    attempt=package/"npu.json"
    if attempt.exists():
        replaced.add(("npu","gte",256))
    for i,test in enumerate(read(bench)):
        old,device,length = (test[k] for k in ("model","device","L"))
        if old not in MODELS or device not in DEVICES:
            continue
        # 128토큰 MiniLM의 NPU 성공도 같은 표에 두고 256토큰 실패와 구별한다.
        key = DEVICES[device],MODELS[old],length
        if key in replaced:
            continue
        link = f'{source(bench)}#/{i} (묶음 {test["batch"]})'
        if "ms_per_pair" in test:
            seconds = median(test["ms_per_pair"])/1000
            previous = buckets.get(key)
            if previous is None or seconds<previous[0]:
                buckets[key]=seconds,link
        elif "error" in test:
            failure[key]=link+" 장치 실행·준비 실패"
    for (device,model,length),(seconds,link) in buckets.items():
        yield row(device,"rerank",model,length,seconds,origin=link+" 같은 길이에서 묶음별 중앙값 중 빠른 것")
    for (device,model,length),link in failure.items():
        if (device,model,length) not in buckets:
            yield row(device,"rerank",model,length,origin=link)
    yield from direct
    documents = root/"2026-11-29-미리계산"/"ladder.json"
    timing = read(documents)["datasets"]
    name = max(timing,key=lambda d:timing[d]["lateon"]["ms_per_doc"])
    yield row("gpu","embed",seconds=timing[name]["lateon"]["ms_per_doc"]/1000,
              origin=f"{source(documents)}#/datasets/{name}/lateon/ms_per_doc (OpenVINO 내장 그래픽 실제 글 길이)")
    yield row("npu","embed",origin="같은 노트북의 LateOn은 미측정. Snapdragon 논문 수치는 별도 경계")
    if ("npu","gte",256) not in (buckets.keys()|failure.keys()):
        origin="노트북 256토큰 NPU 경로 실패 보고. GTE 쌍당 시간 미확인"
        if attempt.exists():
            status=read(attempt)["status"]
            outcome={"failed":"GTE 실행 실패","timeout":"GTE 첫 실행 시간 내 응답 없음",
                     "compiled-and-one-batch-completed":"GTE 첫 묶음 실행 성공"}[status]
            origin=f"{source(attempt)} {outcome}. 지속 처리율과 전력 미정"
        yield row("npu","rerank","gte",256,origin=origin)


def chip_costs(root,values):
    model = read(root/"2026-11-29-모형고르기"/"pick.json")["summary"]
    for device,grade in grades(values).items():
        spec=f'{grade["lines"]}줄과 보조 {grade["aux_sets"]}벌, dynamic_inputs.csv의 메모리 높음'
        yield row(device,"idle",seconds=1,watts=idle(values),origin="초당 비용의 단위",
                  power_origin="호스트 0.5 W와 칩 대기 0.02 W (dynamic_inputs.csv)",kind="가정")
        for length in ALL_LENGTHS:
            pair = estimate(workload(length,values),values,grade)
            yield row(device,"rerank","gte",length,pair["seconds"],pair["watts"],origin=spec,kind="추정")
            for name in ETTIN:
                ratio=D(model[name]["macs_256"])/model["gte"]["macs_256"]
                origin=f"{spec} 및 pick.json의 MAC 비례 환산. 같은 폭·후처리 비율 가정. 정수 품질과 실효 속도 미정"
                yield row(device,"rerank",name,length,pair["seconds"]*ratio,pair["watts"],
                          origin=origin,kind="어림")
        for query in LATEON_QUERY_TOKENS:
            extra,joules=hybrid_extra(query,values,grade)
            yield row(device,"vectors",f"lateon/int8-q{query}",256,extra,joules/extra,kind="추정",
                      origin=f"{spec}. LateOn 물음과 준비된 벡터 100건 MaxSim. 색인과 플래시 비용 미정")
        doc=estimate(workload(max(MAP_LENGTHS),values,lateon=True),values,grade)
        yield row(device,"embed",seconds=doc["seconds"],watts=doc["watts"],kind="추정",
                  origin=f"{spec}. LateOn 256토큰에 GTE 폭을 옮김. L2·쓰기·저장 대기 미정")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--measurements",type=Path,required=True)
    cli.add_argument("--inputs",type=Path,default=HERE/"dynamic_inputs.csv")
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    device=[*measured_costs(args.measurements),*chip_costs(args.measurements,read_inputs(args.inputs))]
    args.out.parent.mkdir(parents=True,exist_ok=True)
    write_rows(args.out,COST_FIELDS,device)
    print(f"비용 {len(device)}행을 옮김 ({args.out})")


if __name__=="__main__":
    main()
