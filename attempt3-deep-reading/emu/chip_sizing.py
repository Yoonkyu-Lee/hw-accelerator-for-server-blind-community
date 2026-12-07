"""Choose the lane count and candidate batch size for the tablet's MiniLM integer scorer.
Run: python attempt3-deep-reading/emu/chip_sizing.py --trial --out work/chip-sizing
Count layer weight reads and compute in series. Assume steady-state batches filled with equal-length candidates.
Keep one score and exp-weight buffer per attention head.
Implementation must establish operand supply, partial-sum and routing costs, SRAM ports, and weight tile rereads.
Process scaling gives a rough lane-area reference. Exclude it from sizing decisions.
"""
import argparse
from bisect import bisect_left, bisect_right
from decimal import Decimal, ROUND_CEILING
from functools import lru_cache
from pathlib import Path

from resolution import COST_FIELDS, HERE, MARKS, UNKNOWN, positive, read_rows, write_rows
from params import (
    ACC_BITS, ACT_BITS, HEADS, HIDDEN, INTERMEDIATE, LAYERS, MAP_LENGTHS, MAP_POWER_W,
    RESIDUAL_BITS, SEGMENTS,
)

ROUGH = "rough"
AREA_LIMIT_MM2 = 16  # Assumed area for lanes, auxiliary circuits, scratch SRAM, and the weight tile.
MAX_BATCH = 64  # Assumed search limit for buffered candidates per batch.
WEIGHT_TILE_BYTES = 64 * 1024  # Assumed size of one loaded weight tile.
GRADE_DIVISORS = {"chip_low": 4, "chip_high": 1}  # Assumed divisors of the resolution map's power budget.
MODEL = "small"

INPUTS = (
    "lane_um2", "mac_pj", "critical_ns", "clock_mhz", "weight_pj_byte", "weight_gb_s",
    "scratch_um2_byte", "scratch_pj_byte", "lookup_values_cycle", "lookup_pj",
    "norm_cycles_row", "norm_pj_row", "softmax_values_cycle", "softmax_pj_value",
    "post_values_cycle", "post_pj", "requant_pj", "aux_um2", "static_w",
)
NONNEGATIVE = {"aux_um2", "static_w"}
INPUT_FIELDS = ("parameter", "unit", "value", "kind", "source",
                "trial_value", "trial_kind", "trial_source")
WORK_FIELDS = ("length", "layer", "query_rows", "dense_macs", "attention_macs",
               "lookup_values", "norm_rows", "softmax_rows", "softmax_values",
               "post_values", "requant_values", "shared_weight_bytes", "word_bytes", "peak_bytes", "scratch_traffic_bytes",
               "kind", "source")
POINT_FIELDS = (
    "device", "length", "kind", "source", "budget_w", "area_limit_mm2", "lanes", "batch",
    "cycles_per_pair", "dense_cycles", "attention_cycles", "aux_cycles", "weight_cycles",
    "lookup_cycles", "norm_cycles", "softmax_cycles", "post_cycles", "spill_cycles",
    "batch_cycles", "batch_seconds", "pairs_s", "mac_j_pair", "weight_j_pair", "tile_j_pair", "scratch_j_pair",
    "spill_j_pair", "other_j_pair", "j_pair", "watts", "area_mm2", "scratch_bytes",
    "scratch_reserved_bytes", "weight_bytes_batch", "spill_bytes_batch",
    "time_bound", "next_lanes_limit", "next_batch_limit",
)
PROCESS_FIELDS = ("source_nm", "target_nm", "lane_area_um2", "area_factor", "kind", "source")
PROCESS_NODES_NM = (45, 7)  # Assumed process nodes for the published scaling rule.
PROCESS_SOURCE = "Square of the ideal feature-size ratio, DeepScaleTool §I https://arxiv.org/abs/2102.10195"
CONFIDENCE = ("measured", "estimated", ROUGH, UNKNOWN)


def load_inputs(path, trial=False):
    rows = {}
    for row in read_rows(path, INPUT_FIELDS):
        name = row["parameter"]
        if name not in INPUTS or name in rows or not row["unit"]:
            raise ValueError(f"invalid input name or unit ({name})")
        entries = []
        for prefix in ("", "trial_"):
            raw, kind, source = (row[prefix + field] for field in ("value", "kind", "source"))
            marks = {ROUGH, UNKNOWN} if prefix else MARKS
            if kind not in marks or (kind == UNKNOWN) != (raw == "") or not source:
                raise ValueError(f"input value, label or source does not match ({name}, {prefix or 'input'})")
            number = None if kind == UNKNOWN else Decimal(raw) if name in NONNEGATIVE else positive(raw)
            if number is not None and (not number.is_finite() or number < 0):
                raise ValueError(f"expected a finite, nonnegative value ({name})")
            entries.append((number, kind, source))
        rows[name] = entries[1] if trial and entries[0][0] is None else entries[0]
    if set(rows) != set(INPUTS):
        raise ValueError(f"missing input rows ({', '.join(sorted(set(INPUTS) - rows.keys()))})")
    return rows


@lru_cache
def workload(length):
    """Per-layer work in encoder.score and arrays written and reread once at layer boundaries (rough)."""
    d, f, h = HIDDEN, INTERMEDIATE, HEADS
    a, r, s = ACT_BITS // 8, RESIDUAL_BITS // 8, ACC_BITS // 8
    table_bytes = (1 << ACT_BITS) * a
    norm_bytes = (2 * d + 1) * s  # Gamma, beta, and a correction to the variance numerator.
    embedding = dict(length=length, layer="embedding", query_rows=length, dense_macs=(),
                     attention_macs=0, lookup_values=0, norm_rows=length, softmax_rows=0,
                     softmax_values=0, post_values=length*d,
                     shared_weight_bytes=(length+SEGMENTS)*d*a + 3*s + norm_bytes,
                     word_bytes=length*d*a, peak_bytes=length*d*(a+r), scratch_traffic_bytes=2*length*d*(a+r))
    rows = [embedding]
    for layer in range(1, LAYERS+1):
        q = 1 if layer == LAYERS else length
        dense = (q*d*d, length*d*d, length*d*d, q*d*d, q*d*f, q*f*d)
        logits = q * length  # Scores and exp weights for one head.
        affines = (2*q+2*length)*d + q*(f+d)
        # Keep input, Q, K, V, context, and one head's scores, weights, and row sums during attention.
        qkv_ctx = (2*q + 2*length)*d*a
        scores = logits*(s+a) + q*s
        attention_live = length*d*a + qkv_ctx + scores
        ffn_live = q*(d+2*f)*a
        residual_live = (length+q)*d*a + q*d*r
        dense_width = 5*d + f
        rows.append(dict(length=length, layer=str(layer), query_rows=q, dense_macs=dense,
                         attention_macs=2*logits*d, lookup_values=q*f, norm_rows=2*q,
                         softmax_rows=h*q, softmax_values=h*logits,
                         post_values=affines + 2*q*d + h*logits + q*d, requant_values=affines,
                         shared_weight_bytes=(4*d*d+2*d*f)*a + (2*dense_width+6)*s
                                             + 2*norm_bytes + table_bytes,
                         word_bytes=0, peak_bytes=max(attention_live, ffn_live, residual_live),
                         scratch_traffic_bytes=2*(qkv_ctx + h*scores + (4*q*d+2*q*f)*a + 2*q*d*r)))
    rows.append(dict(length=length, layer="score", query_rows=1, dense_macs=(d*d, d),
                     attention_macs=0, lookup_values=d, norm_rows=0, softmax_rows=0,
                     softmax_values=0, post_values=d+1, requant_values=d,
                     shared_weight_bytes=(d*d+d)*a+(2*d+1)*s+table_bytes,
                     word_bytes=0, peak_bytes=2*d*a, scratch_traffic_bytes=4*d*a))
    return rows


def cycles(units, rate):
    return int((Decimal(units) / rate).to_integral_value(rounding=ROUND_CEILING))


@lru_cache
def batch_load(length, batch, work=workload):
    rows = work(length)
    shared = sum(row["shared_weight_bytes"] for row in rows)
    words = sum(row["word_bytes"] for row in rows)
    scratch = batch*max(row["peak_bytes"] for row in rows)
    return shared + batch*words, scratch


@lru_cache
def batch_compute(length, lanes, batch, work=workload):
    dense = 0
    attention = 0
    for row in work(length):
        dense += sum((batch*count + lanes-1)//lanes for count in row["dense_macs"])
        # QK and AV are separate phases per head. Assume each lane accumulates one term per cycle.
        heads = row.get("attention_heads", HEADS)
        per_head = row["attention_macs"] // (2*heads)
        attention += 2*heads*((batch*per_head + lanes-1)//lanes)
    return dense, attention


def pair_energy(length, batch, inputs, work):
    rows = work(length)
    macs = sum(sum(row["dense_macs"]) + row["attention_macs"] for row in rows)
    weight_bytes, _ = batch_load(length, batch, work)
    scratch_bytes = sum(row["scratch_traffic_bytes"] for row in rows)
    aux_pj = sum(row["lookup_values"]*inputs["lookup_pj"]
                 + row["norm_rows"]*row.get("norm_width_ratio", 1)*inputs["norm_pj_row"]
                 + row["softmax_values"]*inputs["softmax_pj_value"]
                 + (row["post_values"]-row.get("requant_values",0))*inputs["post_pj"]
                 + row.get("requant_values",0)*inputs["requant_pj"] for row in rows)
    to_j = Decimal("1e-12")
    # Write and read the tile once per byte. Whether lanes reread data depends on the implementation.
    sram_j_byte = inputs["scratch_pj_byte"]*to_j
    return (macs*inputs["mac_pj"]*to_j, weight_bytes*inputs["weight_pj_byte"]*to_j/batch,
            2*weight_bytes*sram_j_byte/batch, scratch_bytes*sram_j_byte, aux_pj*to_j)


def point(length, lanes, batch, inputs, work=workload, scratch_capacity=None):
    rows = work(length)
    dense, attention = batch_compute(length, lanes, batch, work)
    # Softmax runs by row within a head. Count lookups and post-processing by the number of layer elements.
    lookup = sum(cycles(batch*r["lookup_values"], inputs["lookup_values_cycle"]) for r in rows)
    norm = sum(cycles(batch*r["norm_rows"]*r.get("norm_width_ratio", 1)*inputs["norm_cycles_row"], 1)
               for r in rows)
    softmax = batch*sum(count*cycles(width, inputs["softmax_values_cycle"]) for r in rows
                        for width, count in r.get("softmax_widths", ((length, r["softmax_rows"]),)))
    post = sum(cycles(batch*r["post_values"], inputs["post_values_cycle"]) for r in rows)
    aux = lookup+norm+softmax+post
    weight_bytes, scratch = batch_load(length, batch, work)
    reserved = scratch if scratch_capacity is None else scratch_capacity
    hz = inputs["clock_mhz"]*10**6
    bytes_cycle = inputs["weight_gb_s"]*10**9/hz
    memory = sum(cycles(r["shared_weight_bytes"] + batch*r["word_bytes"], bytes_cycle) for r in rows)
    # If fixed SRAM fills up, write and read the spill once per layer in external memory.
    overflow = [max(0, batch*r["peak_bytes"] - reserved) for r in rows]
    spill_cycles = 2*sum(cycles(n, bytes_cycle) for n in overflow)
    spill_bytes = 2*sum(overflow)
    total = dense+attention+aux+memory+spill_cycles
    seconds = total/hz
    mac_j, weight_j, tile_j, scratch_j, aux_j = pair_energy(length, batch, inputs, work)
    spill_j = spill_bytes*inputs["weight_pj_byte"]*Decimal("1e-12")/batch
    other_j = aux_j + inputs["static_w"]*seconds/batch
    pair_j = mac_j+weight_j+tile_j+scratch_j+spill_j+other_j
    area = (lanes*inputs["lane_um2"] + (reserved+WEIGHT_TILE_BYTES)*inputs["scratch_um2_byte"]
            + inputs["aux_um2"])/10**6
    stages = {"MACs": dense+attention, "external memory bandwidth": memory+spill_cycles, "auxiliary operations": aux}
    return dict(length=length, lanes=lanes, batch=batch, cycles_per_pair=Decimal(total)/batch,
                dense_cycles=dense, attention_cycles=attention, aux_cycles=aux, weight_cycles=memory,
                lookup_cycles=lookup, norm_cycles=norm, softmax_cycles=softmax, post_cycles=post,
                spill_cycles=spill_cycles,
                batch_cycles=total, batch_seconds=seconds, pairs_s=batch/seconds, mac_j_pair=mac_j,
                weight_j_pair=weight_j, tile_j_pair=tile_j, scratch_j_pair=scratch_j, spill_j_pair=spill_j,
                other_j_pair=other_j, j_pair=pair_j,
                watts=pair_j*batch/seconds, area_mm2=area, scratch_bytes=scratch,
                scratch_reserved_bytes=reserved, weight_bytes_batch=weight_bytes, spill_bytes_batch=spill_bytes,
                time_bound=max(stages, key=stages.get))


def limit(points, watts, area, area_name):
    reasons = []
    if any(p["area_mm2"] > area for p in points):
        reasons.append(area_name)
    if any(p["watts"] > watts for p in points):
        reasons.append("power")
    return "·".join(reasons) or "fits"


def fastest(values, budget, area, work=workload, capacities=None):
    """For each batch size and SRAM capacity, bound lanes by area and binary-search the power limit."""
    def worst(points, field):
        return max(p[field] for p in points)

    def slowest_rate(points):
        return min(p["pairs_s"] for p in points)

    def best_for_capacity(batch, scratch, reserve):
        free = area*10**6 - (scratch+WEIGHT_TILE_BYTES)*values["scratch_um2_byte"] - values["aux_um2"]
        cap = int(free//values["lane_um2"])
        if cap < 1:
            return None

        @lru_cache
        def at(lanes):
            return tuple(point(length, lanes, batch, values, work, reserve) for length in MAP_LENGTHS)

        # Dynamic energy per batch is fixed. More lanes reduce time and raise active power.
        possible = range(1, cap+1)
        allowed = bisect_right(possible, budget, key=lambda n: worst(at(n), "watts"))
        if allowed:
            rate = slowest_rate(at(allowed))
            smallest = bisect_left(range(1, allowed+1), rate, key=lambda n: slowest_rate(at(n))) + 1
            return at(smallest)
        return None

    best = []
    for batch in range(1, MAX_BATCH+1):
        full = max(batch_load(length, batch, work)[1] for length in MAP_LENGTHS)
        reserves = capacities(batch, full) if capacities else (None,)
        if (reserves[0] or full)*values["scratch_um2_byte"] >= area*10**6:
            break
        for reserve in reserves:
            candidate = best_for_capacity(batch, reserve or full, reserve)
            if candidate:
                best.append(candidate)
    return max(best, key=lambda p: (slowest_rate(p), -worst(p, "watts"), -worst(p, "area_mm2")), default=None)


def choose(entries, power=MAP_POWER_W, area=AREA_LIMIT_MM2, work=workload, model_name="MiniLM", capacities=None):
    missing = [name for name, entry in entries.items() if entry[0] is None]
    values = {name: entry[0] for name, entry in entries.items()}
    if missing:
        note = f"inputs pending ({', '.join(missing)})"
    elif values["critical_ns"]*values["clock_mhz"] > 1000:
        note = "clock period is shorter than the lane's critical path"
    else:
        note = ""
    kind = max((entry[1] for entry in entries.values()), key=CONFIDENCE.index)
    for device, divisor in GRADE_DIVISORS.items():
        budget = Decimal(power)/divisor
        base = dict(device=device, budget_w=budget, area_limit_mm2=area)
        chosen = None if note else fastest(values, budget, area, work, capacities)
        if not chosen:
            for length in MAP_LENGTHS:
                yield dict(base, length=length, kind=UNKNOWN, source=note or "the designs searched exceed the power or area limits")
            continue
        n, b = chosen[0]["lanes"], chosen[0]["batch"]
        source = f"{model_name} model estimate, {n} lanes and {b} candidates, seconds per pair and active power for a full batch"
        reserve = chosen[0]["scratch_reserved_bytes"] if capacities else None
        next_n = tuple(point(length, n+1, b, values, work, reserve) for length in MAP_LENGTHS)
        width_limit = limit(next_n, budget, area, "lane area")
        if b == MAX_BATCH:
            batch_limit = "search limit"
        else:
            next_reserve = None
            if capacities:
                full = max(batch_load(length, b+1, work)[1] for length in MAP_LENGTHS)
                next_reserve = max(reserve, capacities(b+1, full)[0])
            next_b = tuple(point(length, n, b+1, values, work, next_reserve) for length in MAP_LENGTHS)
            batch_limit = limit(next_b, budget, area, "scratch SRAM area")
        for row in chosen:
            yield dict(base, **row, kind=kind, source=source,
                       next_lanes_limit=width_limit, next_batch_limit=batch_limit)


def map_costs(path, points):
    updates = {}
    for row in points:
        key = (row["device"], "rerank", MODEL, str(row["length"]), "")
        seconds = 1/row["pairs_s"] if "pairs_s" in row else ""
        cost = dict(zip(COST_FIELDS[:5], key))
        cost.update(seconds=seconds, watts=row.get("watts", ""), seconds_kind=row["kind"],
                    watts_kind=row["kind"], seconds_source=row["source"], watts_source=row["source"])
        updates[key] = cost
    for old in read_rows(path, COST_FIELDS):
        key = tuple(old[field] for field in COST_FIELDS[:5])
        yield updates.pop(key, old)
    yield from updates.values()


def process_reference(entry):
    start, target = PROCESS_NODES_NM
    factor = (Decimal(target)/start)**2
    area = entry[0]
    return dict(source_nm=start, target_nm=target, lane_area_um2=factor*area if area is not None else "",
                area_factor=factor if area is not None else "", kind=ROUGH if area is not None else UNKNOWN,
                source=f"{PROCESS_SOURCE} / {entry[2]}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs", type=Path, default=HERE/"chip_inputs.csv")
    cli.add_argument("--costs", type=Path, default=HERE/"costs.csv")
    cli.add_argument("--trial", action="store_true", help="fill missing inputs with the table's rough trial values")
    cli.add_argument("--power-w", type=positive, default=MAP_POWER_W)
    cli.add_argument("--area-mm2", type=positive, default=AREA_LIMIT_MM2)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    inputs = load_inputs(args.inputs, args.trial)
    points = list(choose(inputs, args.power_w, args.area_mm2))
    costs = list(map_costs(args.costs, points))
    reference = process_reference(inputs["lane_um2"])
    args.out.mkdir(parents=True, exist_ok=True)
    write_rows(args.out/"resolved_inputs.csv", INPUT_FIELDS[:5], (
        dict(parameter=row["parameter"], unit=row["unit"], value=inputs[row["parameter"]][0],
             kind=inputs[row["parameter"]][1], source=inputs[row["parameter"]][2])
        for row in read_rows(args.inputs, INPUT_FIELDS)
    ))
    write_rows(args.out/"sizing.csv", POINT_FIELDS, points)
    write_rows(args.out/"costs.csv", COST_FIELDS, costs)
    write_rows(args.out/"workload.csv", WORK_FIELDS, (
        dict(row, dense_macs=sum(row["dense_macs"]), kind=ROUGH,
             source="layer order and array widths from model/encoder.py, model/integer.py, and model/params.py")
        for length in MAP_LENGTHS for row in workload(length)
    ))
    write_rows(args.out/"process.csv", PROCESS_FIELDS, [reference])
    print("Reranker estimates inherit input labels. Trial inputs and process scaling are rough. Missing values are open.")
    for row in points:
        label = f'{row["device"]} · {row["length"]} tokens · {row["kind"]}'
        if "pairs_s" in row:
            print(f'{label} | lanes {row["lanes"]:,}, candidates {row["batch"]} | {row["pairs_s"]:,.2f} pairs/s '
                  f'| {row["watts"]:.3f} W | {row["area_mm2"]:.2f} mm² | {row["j_pair"]*1000:.3f} mJ/pair '
                  f'| time {row["time_bound"]}, next lane count {row["next_lanes_limit"]}, next batch {row["next_batch_limit"]}')
        else:
            print(f'{label} | {row["source"]}')


if __name__ == "__main__":
    main()
