"""쓸모지도를 CSV로 쓴다. PYTHONPATH를 model로 두고 python emu/use_map.py <출력 폴더>."""
import argparse
from contextlib import ExitStack
import csv
from itertools import product
from math import inf, isclose, isfinite
from pathlib import Path

from map_costs import CHIP, DIRECT, PROTOCOLS, REDUCED, cost_profile, wire_profile
from map_town import map_neighborhood, simulate_searches, summary
from params import MAP_DOCS, MAP_SEARCHES, MAP_SIZES, MAP_UP_BPS, TOWN_SEED
from town_costs import COSTS
from town_wire import new_templates

METRICS = ("median_s", "p95_s", "compute_share", "chip_work_share", "busy_s_per_box",
           "upload_bytes_per_box", "download_bytes_per_box", "late_or_failed_share", "completed_share")


def csv_writer(directory, name, header, stack):
    writer = csv.writer(stack.enter_context((directory / name).open("w", encoding="utf-8-sig", newline="")))
    writer.writerow(header)
    return writer


def write_map(directory, chip_gib_per_s):
    directory.mkdir(parents=True, exist_ok=True)
    template_sizes = tuple(map(len, new_templates()))
    methods, devices = range(len(PROTOCOLS)), range(len(COSTS))
    profiles = {(method, device): cost_profile(method, device, chip_gib_per_s)
                for method, device in product(methods, devices)}
    instant = {method: cost_profile(method, CHIP, inf) for method in (DIRECT, REDUCED)}
    titles = ("boxes", "documents", "upload_bps", "searches_per_box", "protocol", "device", "status")
    with ExitStack() as stack:
        results = csv_writer(directory, "results.csv", (*titles, *METRICS), stack)
        map_rows = csv_writer(directory, "summary.csv", ("boxes", "documents", "searches_per_box",
                              *(str(bps) for bps in MAP_UP_BPS)), stack)
        costs = csv_writer(directory, "costs.csv", ("protocol", "device", "fixed_host_compute_s",
                           "host_compute_s_per_gib", "read_s_per_gib", "chip_work_s_per_gib", "time_source",
                           "display_package_w", "power_kind", "power_source"), stack)
        wires = csv_writer(directory, "wire.csv", ("protocol", "documents", "first_upload_bytes",
                           "first_download_bytes", "query_bytes", "reply_bytes", "source"), stack)
        bounds = csv_writer(directory, "chip_limit.csv", (*titles[:4], "best_cpu_or_gpu_median_s",
                            "best_with_instant_chip_work_median_s", "instant_chip_work_protocol", "lower_median"),
                            stack)
        for method, (name, _, _, _, _, _, wire_source) in enumerate(PROTOCOLS):
            for documents in MAP_DOCS:
                wires.writerow((name, documents, *wire_profile(method, documents, template_sizes), wire_source))
            for device, (label, _, _, power) in enumerate(COSTS):
                costs.writerow((name, label, *profiles[method, device], *power))

        for size in MAP_SIZES:
            towns = {searches: map_neighborhood(size, searches, TOWN_SEED) for searches in MAP_SEARCHES}
            for documents, searches in product(MAP_DOCS, MAP_SEARCHES):
                original_boxes, edges, agenda = towns[searches]
                cells = []
                for uplink in MAP_UP_BPS:
                    boxes = [(box, device, documents, uplink, down) for box, device, _, _, down in original_boxes]
                    compared, best = {}, (inf, inf, len(PROTOCOLS), len(COSTS))
                    baseline = inf
                    symbol = "×?"
                    for method, device in product(methods, devices):
                        name, code, *_ = PROTOCOLS[method]
                        label = COSTS[device][0]
                        row = (size, documents, uplink, searches, name, label)
                        profile = profiles[method, device]
                        if profile[3] is None:
                            results.writerow((*row, "미정", *([None] * len(METRICS))))
                            continue
                        key = (method, *profile[:4])
                        if key not in compared:
                            compared[key] = summary(simulate_searches(boxes, edges, agenda, method,
                                                                      profile, template_sizes))
                        stats = compared[key]
                        results.writerow((*row, "추정", *stats))
                        if device != CHIP:
                            baseline = min(baseline, stats[0])
                        ranking = (*stats[:2], method, device)
                        if stats[0] < inf and ranking < best:
                            best = ranking
                            symbol = code + ("+" if stats[2] > 0.5 else "-")
                    cells.append(symbol)
                    delay, chip_method = baseline, None
                    if baseline > 0:
                        for method, profile in instant.items():
                            trial = summary(simulate_searches(boxes, edges, agenda, method, profile, template_sizes))
                            if trial[0] < delay and not isclose(trial[0], delay, abs_tol=1e-9):
                                delay, chip_method = trial[0], PROTOCOLS[method][0]
                    bounds.writerow((size, documents, uplink, searches, baseline, delay, chip_method,
                                     int(chip_method is not None)))
                line = (size, documents, searches, *cells)
                map_rows.writerow(line)
                print(*line, sep=",", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--chip-gib-per-s", type=float, help="칩이 초당 처리하는 원본 서재 GiB")
    args = parser.parse_args()
    rate = args.chip_gib_per_s
    if rate is not None and (not isfinite(rate) or rate <= 0):
        parser.error("칩 처리량은 유한한 양수여야 한다")
    write_map(args.directory, rate)


if __name__ == "__main__":
    main()
