"""준비된 색인에서 예산 안으로 고를 수 있는 재순위화를 원본 규모별로 정리한다.

데모: python ideas/dig/emu/resolution.py --out work/해상도지도
기기 목록, 비용, 품질의 평평한 CSV를 읽는다. 수집과 벡터 준비는 조회에 앞서 끝났다고 둔다.
비용의 초/와트 단위는 rerank가 쌍당, embed가 원본 한 건당, lookup이 해당 크기의 값싼 조회 한 건당이다.
lookup이 비어 있으면 재순위만의 예산을 계산하고 전체 조회 시간과 에너지는 미정이다.
원본 크기별 품질은 주어진 자료의 후보 곡선을 쓰되 후보 수가 원본 크기를 넘는 점은 건너뛴다.
가정은 model/params.py. 평균 전력 예산의 에너지 한도는 기다림 × 전력이다.
"""
import argparse
import csv
from decimal import Decimal, InvalidOperation
from itertools import product
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "model"))
from params import (
    MAP_BYTES_PER_POST, MAP_CORPUS_SIZES, MAP_DATASETS, MAP_DAYS, MAP_LENGTHS, MAP_MEMBERS,
    MAP_POSTS_PER_DAY, MAP_POWER_W, MAP_SUMMARY_WAIT_S, MAP_WAIT_S,
)

UNKNOWN = "미정"
ESTIMATE = "추정"
MARKS = {"측정", ESTIMATE, "어림", UNKNOWN}
CHEAP = "cheap"

DEVICE_FIELDS = ("device", "name", "role")
COST_FIELDS = ("device", "operation", "model", "length", "documents",
               "seconds", "seconds_kind", "seconds_source", "watts", "watts_kind", "watts_source")
QUALITY_FIELDS = ("dataset", "model", "length", "k",
                  "ndcg10", "ndcg10_kind", "ndcg10_source", "hits10", "hits10_kind", "hits10_source")
MAP_FIELDS = ("dataset", "documents", "length", "device", "wait_s", "wait_kind", "wait_source",
              "budget_w", "budget_kind", "budget_source", "status", "boundary",
              "model", "k", "max_pairs", "ndcg10", "ndcg10_kind", "ndcg10_source",
              "hits10", "hits10_kind", "hits10_source", "delta_ndcg10", "delta_hits10", "delta_kind",
              "rerank_active_s", "rerank_s", "rerank_j", "query_s", "query_j", "query_kind",
              "rate_source", "lookup_source", "index_status", "index_active_s", "index_s", "index_j", "index_source",
              "curve_points", "costed_points", "missing")
COMPARISON_FIELDS = ("chip", "better", "same", "worse", "same_or_worse", "unknown")
COLLECTION_FIELDS = ("members", "days", "posts_per_member_day", "bytes_per_post", "documents", "bytes", "kind", "source")


def read_rows(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not set(fields) <= set(reader.fieldnames or []):
            raise ValueError(f"{path.name}에 필요한 열이 없다")
        for number, row in enumerate(reader, 2):
            if any(row[name] is None for name in fields) or None in row:
                raise ValueError(f"{path.name} {number}행의 칸 수가 맞지 않는다")
            yield {field: row[field].strip() for field in fields}


def write_rows(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def positive(text):
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"숫자가 아니다 ({text})") from exc
    if not value.is_finite() or value <= 0:
        raise ValueError(f"유한한 양수가 필요하다 ({text})")
    return value


def metric(row, key, upper=None):
    value, kind, source = (row[k] for k in (key, f"{key}_kind", f"{key}_source"))
    if kind not in MARKS or not source or (kind == UNKNOWN) != (value == ""):
        raise ValueError(f"{key}의 값, 표시, 출처가 맞지 않는다")
    if kind == UNKNOWN:
        return None
    if upper is None:
        return positive(value)
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"{key}가 숫자가 아니다") from exc
    if not number.is_finite() or not 0 <= number <= upper:
        raise ValueError(f"{key}의 범위가 맞지 않는다")
    return number


def load_devices(path):
    devices = {}
    for row in read_rows(path, DEVICE_FIELDS):
        key = row["device"]
        if not key or not row["name"] or row["role"] not in ("cpu", "npu", "chip") or key in devices:
            raise ValueError("기기 이름·역할이 비었거나 식별자가 겹친다")
        devices[key] = row
    if not devices:
        raise ValueError("기기 표가 비었다")
    return devices


def load_costs(path, devices):
    costs = {}
    for row in read_rows(path, COST_FIELDS):
        device, stage, model, length, docs = (row[k] for k in COST_FIELDS[:5])
        length, docs = int(length or 0), int(docs or 0)
        axes = (
            stage == "rerank" and model and model != CHEAP and length in MAP_LENGTHS and not docs
            or stage == "embed" and not (model or length or docs)
            or stage == "lookup" and not (model or length) and docs in MAP_CORPUS_SIZES
        )
        identity = (device, stage, model, length, docs)
        if device not in devices or not axes or identity in costs:
            raise ValueError(f"기기 비용의 종류·축이 맞지 않거나 중복됐다 ({identity})")
        seconds, watts = metric(row, "seconds"), metric(row, "watts")
        if seconds is not None and watts is not None:
            costs[identity] = (seconds, watts, f'{row["seconds_kind"]} {row["seconds_source"]} / '
                                                f'{row["watts_kind"]} {row["watts_source"]}')
        else:
            costs[identity] = None
    return costs


def load_quality(path):
    curves = {}
    for row in read_rows(path, QUALITY_FIELDS):
        dataset, model, length, k = (row[n] for n in QUALITY_FIELDS[:4])
        length, k = int(length), int(k)
        identity = (dataset, length, model, k)
        if not (dataset and model) or length not in MAP_LENGTHS or k < 0 or (k == 0) != (model == CHEAP) or identity in curves:
            raise ValueError(f"품질의 자료·길이·후보 수가 맞지 않거나 중복됐다 ({identity})")
        ndcg, hits = metric(row, "ndcg10", 1), metric(row, "hits10", 10)
        if ndcg is not None and hits is not None:
            row.update(ndcg10=ndcg, hits10=hits)
            curves[identity] = row
        else:
            curves[identity] = None
    return curves


def measured_quality(row):
    return row["ndcg10"], row["hits10"]


def embedding_fields(cost, docs, power):
    if cost is None:
        return dict(index_status=UNKNOWN)
    seconds, watts, source = cost
    active = docs * seconds
    energy = active * watts
    return dict(index_status=ESTIMATE, index_active_s=active, index_s=max(active, energy / power),
                index_j=energy, index_source=source)


def row_for(dataset, docs, length, device, wait, power, curves, costs):
    point = dict(dataset=dataset, documents=docs, length=length, device=device, wait_s=wait, budget_w=power,
                 wait_kind="가정", wait_source="지도 지시문의 장면", status=UNKNOWN, model=UNKNOWN, query_kind=UNKNOWN)
    point.update(embedding_fields(costs.get((device, "embed", "", 0, 0)), docs, power))
    lookup = costs.get((device, "lookup", "", 0, docs))
    point["boundary"] = "전체 조회" if lookup else "재순위만"
    base_time, base_energy = Decimal(0), Decimal(0)
    if lookup:
        seconds, watts, source = lookup
        base_time, base_energy = seconds, seconds * watts
        point["lookup_source"] = source
        if max(base_time, base_energy / power) > wait:
            point.update(status="예산 부족", model="", max_pairs=0, missing="")
            return point
    rates = {}
    for (ident, operation, model, tokens, _), cost in costs.items():
        if ident == device and operation == "rerank" and tokens == length and cost is not None:
            seconds, watts, source = cost
            capacity = min(docs, int((wait-base_time) // seconds),
                           int((wait*power-base_energy) // (seconds*watts)))
            rates[model] = (capacity, seconds, watts, source)
    if rates:
        point["max_pairs"] = max(rate[0] for rate in rates.values())
    base = curves.get((dataset, length, CHEAP, 0))
    if base is None:
        point["missing"] = "값싼 기준 품질"
        return point
    candidates = [(model,k,quality) for (d,n,model,k),quality in curves.items()
                  if d == dataset and n == length and 0 < k <= docs]
    # 비용이 있는 곡선 점만 같은 예산으로 비교한다. 더 좋은 점의 비용이 비면 승자는 미정이다.
    point["curve_points"] = len(candidates)
    choices = [(CHEAP, 0, base, Decimal(0), Decimal(0), "")]
    costed = 0
    unresolved = []
    for model, k, quality in candidates:
        rate = rates.get(model)
        if rate is None:
            unresolved.append((k, quality))
            continue
        capacity, seconds, watts, source = rate
        if quality is None:
            if k <= capacity:
                unresolved.append((k, None))
            continue
        costed += 1
        if k <= capacity:
            choices.append((model, k, quality, k*seconds, k*seconds*watts, source))
    point["costed_points"] = costed
    if not costed:
        point["missing"] = "재순위 품질 또는 쌍당 시간·전력"
        return point

    def rank(choice):
        model, k, quality, active, energy, _ = choice
        ndcg, hits = measured_quality(quality)
        return -ndcg, -hits, k, max(active+base_time, (energy+base_energy)/power), energy, model

    model, k, quality, active, energy, source = min(choices, key=rank)
    chosen_rank = (*measured_quality(quality), -k)
    if any(other is None or (*measured_quality(other), -size) >= chosen_rank for size, other in unresolved):
        point["missing"] = "더 좋은 선택을 가릴 품질 또는 기기 비용"
        return point
    point.update({k: quality[k] for k in QUALITY_FIELDS[4:]})
    point.update(status=ESTIMATE, model=model, k=k, rerank_active_s=active,
                 rerank_s=max(active, energy/power), rerank_j=energy, rate_source=source,
                 delta_ndcg10=quality["ndcg10"]-base["ndcg10"], delta_hits10=quality["hits10"]-base["hits10"],
                 delta_kind=ESTIMATE, missing="" if lookup else "값싼 조회 시간·전력")
    if lookup:
        point.update(query_s=max(active+base_time, (energy+base_energy)/power), query_j=energy+base_energy,
                     query_kind=ESTIMATE)
    return point


def make_map(devices, costs, curves, power, budget_source):
    datasets = sorted(set(MAP_DATASETS) | {d for d, _, _, _ in curves})
    return [dict(row_for(dataset,docs,length,device,wait,power,curves,costs),
                 budget_kind="가정", budget_source=budget_source)
            for dataset,docs,length,device,wait in product(datasets,MAP_CORPUS_SIZES,MAP_LENGTHS,devices,MAP_WAIT_S)]


def comparisons(rows, devices):
    def quality(row):
        # 예산이 모자라 정답 후보를 낼 수 없는 경우를 빈 결과로 비교한다.
        return (-1, -1) if row["status"] == "예산 부족" else measured_quality(row)

    proxies = [device for device, row in devices.items() if row["role"] == "npu"]
    if len(proxies) != 1:
        raise ValueError("비교할 NPU 대리 등급은 하나여야 한다")
    proxy = proxies[0]
    axes = ("dataset", "documents", "length", "wait_s", "budget_w")
    baseline = {tuple(row[k] for k in axes): row for row in rows if row["device"] == proxy}
    out = {device: dict(chip=device, better=0, same=0, worse=0, unknown=0)
           for device, row in devices.items() if row["role"] == "chip"}
    for row in rows:
        tally = out.get(row["device"])
        if tally is None:
            continue
        ref = baseline[tuple(row[k] for k in axes)]
        if UNKNOWN in (row["status"], ref["status"]) or row["boundary"] != ref["boundary"]:
            tally["unknown"] += 1
        else:
            ours, theirs = quality(row), quality(ref)
            tally["better" if ours > theirs else "worse" if ours < theirs else "same"] += 1
    return [dict(row, same_or_worse=row["same"]+row["worse"]) for row in out.values()]


def collection():
    return [dict(members=n, days=MAP_DAYS, posts_per_member_day=MAP_POSTS_PER_DAY, bytes_per_post=MAP_BYTES_PER_POST,
                 documents=n*MAP_DAYS*MAP_POSTS_PER_DAY, bytes=n*MAP_DAYS*MAP_POSTS_PER_DAY*MAP_BYTES_PER_POST,
                 kind="어림", source="한 달 동안 전원의 글을 전부 받는다고 가정")
            for n in MAP_MEMBERS]


def duration(seconds):
    for unit, label in ((86400,"일"), (3600,"시간"), (60,"분")):
        if seconds >= unit:
            return f"{seconds/unit:.2f}{label}"
    return f"{seconds:.2f}초"


def display(rows, devices, versus, gathered, power):
    print(f"같은 {MAP_SUMMARY_WAIT_S}초 · 평균 {power} W | 값싼 조회 비용이 빈 칸은 재순위만 비교(*)")
    print("자료 · 문서 · 토큰 |", " | ".join(d["name"] for d in devices.values()))
    table = {}
    indexing = {}
    for row in rows:
        if row["wait_s"] != MAP_SUMMARY_WAIT_S:
            continue
        table.setdefault((row["dataset"],row["documents"],row["length"]),{})[row["device"]] = row
        indexing[row["device"],row["documents"]] = row

    def choice(row):
        if row["status"] != ESTIMATE:
            return row["status"]
        name = "값싼 방식" if row["model"] == CHEAP else f'{row["model"]} K={row["k"]}'
        suffix = "*" if row["boundary"] == "재순위만" else ""
        return f'{name} {row["ndcg10"]:.3f} (정답 {row["hits10"]:.2f}건){suffix}'

    for (dataset, docs, length), group in table.items():
        print(f"{dataset} · {docs:,} · {length} |", " | ".join(choice(group[d]) for d in devices))
    print("벡터 준비(한 번) |", " | ".join(f"{size:,}건" for size in MAP_CORPUS_SIZES))

    def index(row):
        if row["index_status"] == UNKNOWN:
            return UNKNOWN
        return f'{duration(row["index_s"])} · {row["index_j"]:.2f} J'

    for key, device in devices.items():
        print(device["name"], "|", " | ".join(index(indexing[key, size]) for size in MAP_CORPUS_SIZES))
    for row in versus:
        print(f'{devices[row["chip"]]["name"]}의 대리 NPU 대비 같거나 못한 칸 {row["same_or_worse"]} '
              f'(같음 {row["same"]}, 낮음 {row["worse"]}), 높음 {row["better"]}, 미정 {row["unknown"]}')
    print("한 달 동안 기기마다 전원의 원본을 받는 경우 (어림)")
    for row in gathered:
        print(f'{row["members"]:,}명 | {row["documents"]:,}건 | {row["bytes"]:,} B')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--devices", type=Path, default=HERE/"devices.csv")
    cli.add_argument("--costs", type=Path, default=HERE/"costs.csv")
    cli.add_argument("--quality", type=Path, default=HERE/"quality.csv")
    cli.add_argument("--power-w", type=positive)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    print("측정은 입력의 시간·전력·품질, 추정은 예산 모형의 결과, 어림은 모이는 원본의 산수, 미정은 값이 비어 있는 칸입니다.")
    devices = load_devices(args.devices)
    power = Decimal(MAP_POWER_W) if args.power_w is None else args.power_w
    budget_source = "지휘가 가정함" if args.power_w is None else "--power-w 입력"
    rows = make_map(devices, load_costs(args.costs, devices), load_quality(args.quality), power, budget_source)
    versus, gathered = comparisons(rows, devices), collection()
    args.out.mkdir(parents=True, exist_ok=True)
    write_rows(args.out/"map.csv", MAP_FIELDS, rows)
    write_rows(args.out/"comparison.csv", COMPARISON_FIELDS, versus)
    write_rows(args.out/"collection.csv", COLLECTION_FIELDS, gathered)
    display(rows, devices, versus, gathered, power)


if __name__ == "__main__":
    main()
