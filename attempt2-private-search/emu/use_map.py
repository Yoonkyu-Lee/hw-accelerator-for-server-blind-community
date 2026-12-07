"""Write the usefulness map to CSV. Run the command below in PowerShell from the repository root.

    $env:PYTHONPATH='attempt2-private-search/model'; python -X utf8 attempt2-private-search/emu/use_map.py work/demo-map
"""
import argparse
from contextlib import ExitStack
import csv
from itertools import product
from math import inf, isclose, isfinite
from pathlib import Path

from chip_costs import (
    CHIP_CLOCK, CHIP_FOLD_MAC, CHIP_PAIR_COUNTS, CHIP_PAIR_W, CHIP_REDUCED_PAIR_W, CHIP_SCAN,
    CHIP_TRANSFORM, DFF_LEAK_W, INVERSE_BUTTERFLIES, INVERSE_BUTTERFLY_W, INVERSE_DELAY_BITS,
    INVERSE_SCALE_W, INVERSE_TWIDDLE_BITS, MUX2_LEAK_W, SPIRAL_EXPAND_PACK, SPIRAL_FOLD,
)
from map_costs import CPU_ALL, DEVICES, DIRECT, PROTOCOLS, REDUCED, cost_profile, wire_profile
from map_town import map_neighborhood, simulate_searches, summary
from params import MAP_DOCS, MAP_SEARCHES, MAP_SIZES, MAP_UP_BPS, TOWN_SEED
from town_costs import PACKAGE_W
from town_wire import new_templates

METRICS = ("median_s", "p95_s", "compute_share", "chip_work_share", "busy_s_per_box",
           "upload_bytes_per_box", "download_bytes_per_box", "late_or_failed_share", "completed_share",
           "host_busy_s_per_box", "chip_busy_s_per_box", "host_active_j_per_box", "chip_j_per_box",
           "energy_j_per_box_host0", "energy_j_per_box_host45")
COMPARISON = ("cpu_median_s", "cpu_p95_s", "cpu_j_per_box", "cpu_completed_share",
              "chip_median_s", "chip_p95_s", "chip_j_per_box_host0", "chip_j_per_box_host45", "chip_completed_share",
              "delay_reduction_pct", "cpu_to_chip_energy_ratio_host0", "cpu_to_chip_energy_ratio_host45",
              "cpu_to_chip_energy_ratio_range")
ACCELERATED = (DIRECT, REDUCED)
CHIP_DEVICES = tuple(i for i, (_, pairs) in enumerate(DEVICES) if pairs)
DEVICE_CODES = ("C", "S", "G") + tuple(str(pairs) for pairs, _, _ in CHIP_PAIR_COUNTS)
HOST_DURING_CHIP_W = (0, PACKAGE_W[0])


def csv_writer(directory, name, header, stack):
    writer = csv.writer(stack.enter_context((directory / name).open("w", encoding="utf-8-sig", newline="")))
    writer.writerow(header)
    return writer


def chip_power(method, pairs):
    if not pairs or method not in ACCELERATED:
        return (0, "not applicable", "no chip work")
    watts, kind, source = CHIP_REDUCED_PAIR_W if method == REDUCED else CHIP_PAIR_W
    return (pairs * watts, kind, source)


def energy_stats(stats, chip_w):
    busy = stats[4]
    chip_busy = min(busy, stats[-1]) if chip_w else 0
    host_busy = busy - chip_busy
    host = host_busy * PACKAGE_W[0]
    chip = chip_busy * chip_w
    bounds = tuple(host + chip + chip_busy * watts for watts in HOST_DURING_CHIP_W)
    return (*stats[:-1], host_busy, chip_busy, host, chip, *bounds)


def comparison(cpu, chip):
    """Compare with all CPU cores for the same protocol. Leave incomplete cells or zero energy denominators blank."""
    cpu_median, cpu_p95 = cpu[:2]
    chip_median, chip_p95 = chip[:2]
    cpu_energy = cpu[-1]
    chip_energy = chip[-2:]
    change = None
    if isfinite(cpu_median) and isfinite(chip_median):
        if isclose(cpu_median, chip_median, abs_tol=1e-9):
            change = 0.0
        elif cpu_median:
            change = 100 * (cpu_median - chip_median) / cpu_median
    ratios = tuple(cpu_energy / energy if energy else None for energy in chip_energy)
    interval = f"{ratios[0]:.2f}~{ratios[1]:.2f}×" if None not in ratios else "—"
    return (cpu_median, cpu_p95, cpu_energy, cpu[8], chip_median, chip_p95, *chip_energy, chip[8],
            change, *ratios, interval)


def hardware_rows(writer):
    for label, unit, entry in (("Target frequency", "Hz", CHIP_CLOCK), ("Shelf scan", "cycle/byte", CHIP_SCAN),
                              ("Streaming transform", "cycle/polynomial", CHIP_TRANSFORM),
                              ("Separate MAC", "cycle/coefficient", CHIP_FOLD_MAC),
                              ("Unreduced-query pair power", "W", CHIP_PAIR_W),
                              ("Reduced-query pair power", "W", CHIP_REDUCED_PAIR_W),
                              ("One inverse butterfly", "W", INVERSE_BUTTERFLY_W), ("Inverse transform normalization reduction", "W", INVERSE_SCALE_W),
                              ("DFF cell leakage", "W", DFF_LEAK_W), ("MUX2 cell leakage", "W", MUX2_LEAK_W),
                              ("Host package power", "W", PACKAGE_W)):
        writer.writerow((label, entry[0], unit, *entry[1:]))
    writer.writerow(("Inverse butterflies per modulus", INVERSE_BUTTERFLIES, "count", "counted", "intt_stream stages verified in Icarus"))
    writer.writerow(("Inverse transform delay lines per modulus", INVERSE_DELAY_BITS, "bit", "counted", "Combined width of the two ntt_stage delay lines"))
    writer.writerow(("Inverse transform twiddles per modulus", INVERSE_TWIDDLE_BITS, "bit", "counted", "Combined width of ntt_stage twiddle tables"))
    for edge, watts in zip(("A", "B"), HOST_DURING_CHIP_W):
        writer.writerow((f"Host power while chip runs, edge {edge}", watts, "W", "assumed", "Comparison bounds because host idle power was not measured"))
    for pairs, kind, source in CHIP_PAIR_COUNTS:
        writer.writerow((f"chip {pairs} pairs", pairs, "pair", kind, source))
    for stage, counts in (("Expansion and packing", SPIRAL_EXPAND_PACK), ("Folding", SPIRAL_FOLD)):
        for operation, value in zip(("Forward transform", "Inverse transform", "MAC"), counts):
            writer.writerow((f"{stage} {operation}", value, "operation", "counted",
                             "count_fetch(e31f9d1), 384 MiB fragment fetch summed over both moduli"))


def write_grade_summary(writer, comparisons_by_device):
    for device, rows in comparisons_by_device.items():
        label = DEVICES[device][0]
        changes, host0, host45 = zip(*rows)
        values = [x for x in changes if x is not None]
        faster = sum(x > 0 for x in values)
        slower = sum(x < 0 for x in values)
        tied = len(values) - faster - slower
        unavailable = len(changes) - len(values)
        ratio_spans = []
        for column in (host0, host45):
            numeric = [x for x in column if x is not None]
            ratio_spans.append((min(numeric), max(numeric)) if numeric else (None, None))
        writer.writerow((label, faster, slower, tied, unavailable, *ratio_spans[0], *ratio_spans[1]))
        spans = [f"{lo:.2f}–{hi:.2f}×" if lo is not None else "—" for lo, hi in ratio_spans]
        print(f"{label} | lower latency {faster} cells | higher {slower} cells | ties {tied} cells | unavailable {unavailable} cells | "
              f"energy A {spans[0]} ~ B {spans[1]}", flush=True)


def write_map(directory):
    directory.mkdir(parents=True, exist_ok=True)
    template_sizes = tuple(map(len, new_templates()))
    methods, devices = range(len(PROTOCOLS)), range(len(DEVICES))
    profiles = {(method, device): cost_profile(method, device)
                for method, device in product(methods, devices)}
    powers = {(method, device): chip_power(method, DEVICES[device][1])
              for method, device in product(methods, devices)}
    instant = {method: cost_profile(method, CHIP_DEVICES[0], instant=True) for method in ACCELERATED}
    comparisons_by_device = {device: [] for device in CHIP_DEVICES}
    axes = ("boxes", "documents", "upload_bps", "searches_per_box")
    titles = (*axes, "protocol", "device", "status")
    with ExitStack() as stack:
        results = csv_writer(directory, "results.csv", (*titles, *METRICS), stack)
        comparisons = csv_writer(directory, "comparisons.csv", (*axes, "protocol", "chip_device", *COMPARISON), stack)
        detail = csv_writer(directory, "cells.csv", (*axes, "winner_protocol", "winner_device", "winner_median_s",
                            "winner_p95_s", "comparison_protocol", "chip_device", *COMPARISON), stack)
        map_rows = csv_writer(directory, "summary.csv", ("boxes", "documents", "searches_per_box",
                              *(str(bps) for bps in MAP_UP_BPS)), stack)
        costs = csv_writer(directory, "costs.csv", ("protocol", "device", "fixed_host_compute_s",
                           "host_compute_s_per_gib", "read_s_per_gib", "chip_work_s_per_gib", "fixed_chip_work_s", "time_source",
                           "host_w", "host_power_kind", "host_power_source", "chip_w", "chip_power_kind", "chip_power_source"), stack)
        hardware = csv_writer(directory, "hardware.csv", ("parameter", "value", "unit", "kind", "source"), stack)
        hardware_rows(hardware)
        grade_summary = csv_writer(directory, "grades.csv", ("chip_device", "faster_cells", "slower_cells", "tied_cells",
                                   "unavailable_cells", "host0_min_ratio", "host0_max_ratio", "host45_min_ratio",
                                   "host45_max_ratio"), stack)
        wires = csv_writer(directory, "wire.csv", ("protocol", "documents", "first_upload_bytes",
                           "first_download_bytes", "query_bytes", "reply_bytes", "source"), stack)
        bounds = csv_writer(directory, "chip_limit.csv", (*titles[:4], "best_cpu_or_gpu_median_s",
                            "best_with_instant_chip_work_median_s", "instant_chip_work_protocol", "lower_median"),
                            stack)
        for method, (name, _, _, _, _, _, wire_source) in enumerate(PROTOCOLS):
            for documents in MAP_DOCS:
                wires.writerow((name, documents, *wire_profile(method, documents, template_sizes), wire_source))
            for device, (label, _) in enumerate(DEVICES):
                costs.writerow((name, label, *profiles[method, device], *PACKAGE_W, *powers[method, device]))

        for size in MAP_SIZES:
            towns = {searches: map_neighborhood(size, searches, TOWN_SEED) for searches in MAP_SEARCHES}
            for documents, searches in product(MAP_DOCS, MAP_SEARCHES):
                original_boxes, edges, agenda = towns[searches]
                cells = []
                for uplink in MAP_UP_BPS:
                    boxes = [(box, device, documents, uplink, down) for box, device, _, _, down in original_boxes]
                    coordinates = (size, documents, uplink, searches)
                    compared, grades = {}, {}
                    for method, device in product(methods, devices):
                        name = PROTOCOLS[method][0]
                        label = DEVICES[device][0]
                        profile = profiles[method, device]
                        key = (method, *profile[:5])
                        if key not in compared:
                            compared[key] = summary(simulate_searches(boxes, edges, agenda, method,
                                                                      profile, template_sizes))
                        stats = energy_stats(compared[key], powers[method, device][0])
                        grades[method, device] = stats
                        results.writerow((*coordinates, name, label, "estimated", *stats))

                    matched_rows = {(method, device): comparison(grades[method, CPU_ALL], grades[method, device])
                                    for method, device in product(methods, CHIP_DEVICES)}
                    for (method, device), row in matched_rows.items():
                        comparisons.writerow((*coordinates, PROTOCOLS[method][0], DEVICES[device][0], *row))

                    def rank(pair):
                        return (*grades[pair][:2], *pair)

                    winner = min(grades, key=rank)
                    winner_method, winner_device = winner
                    best_by_device = [min(((m, device) for m in ACCELERATED), key=rank) for device in CHIP_DEVICES]
                    for pair in best_by_device:
                        comparisons_by_device[pair[1]].append(matched_rows[pair][-4:-1])
                    best_chip = min(best_by_device, key=rank)
                    chip_method, chip_device = best_chip
                    matched = matched_rows[best_chip]
                    detail.writerow((*coordinates, PROTOCOLS[winner_method][0], DEVICES[winner_device][0],
                                     *grades[winner][:2], PROTOCOLS[chip_method][0], DEVICES[chip_device][0], *matched))
                    change, _, _, ratio_text = matched[-4:]
                    change_text = f"{change:+.2f}%" if change is not None else "—"
                    win_tag = PROTOCOLS[winner_method][1] + DEVICE_CODES[winner_device] if isfinite(grades[winner][0]) else "—"
                    chip_tag = PROTOCOLS[chip_method][1] + DEVICE_CODES[chip_device]
                    cells.append(f"{win_tag} / {chip_tag} {change_text} {ratio_text}")

                    baseline = min(stats[0] for (_, device), stats in grades.items() if device not in CHIP_DEVICES)
                    delay, chip_method = baseline, None
                    if baseline > 0:
                        for method, profile in instant.items():
                            trial = summary(simulate_searches(boxes, edges, agenda, method, profile, template_sizes))
                            if trial[0] < delay and not isclose(trial[0], delay, abs_tol=1e-9):
                                delay, chip_method = trial[0], PROTOCOLS[method][0]
                    bounds.writerow((*coordinates, baseline, delay, chip_method,
                                     int(chip_method is not None)))
                line = (size, documents, searches, *cells)
                map_rows.writerow(line)
                print(*line, sep=" | ", flush=True)
        write_grade_summary(grade_summary, comparisons_by_device)


def main():
    parser = argparse.ArgumentParser(description="Run the usefulness map and write CSV.")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(f"Energy bounds A and B are model estimates with host-power bounds {HOST_DURING_CHIP_W[0]}·{HOST_DURING_CHIP_W[1]} W while the chip runs. "
          "Measured inputs are CPU baseline timings and real ciphertext lengths.",
          flush=True)
    print("Cells show the fastest method and grade overall and on chip, plus latency reduction and energy ratio A~B versus all CPU cores using the same method.", flush=True)
    print("Boxes", "Shelf documents", "Daily searches per box", *(f"Upload {bps:,} bps" for bps in MAP_UP_BPS), sep=" | ", flush=True)
    write_map(args.directory)


if __name__ == "__main__":
    main()
