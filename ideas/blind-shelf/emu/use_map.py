"""쓸모지도를 CSV로 쓴다. 아래 명령은 저장소 루트의 PowerShell에서 돌린다.

    $env:PYTHONPATH='ideas/blind-shelf/model'; python -X utf8 ideas/blind-shelf/emu/use_map.py work/demo-map
"""
import argparse
from contextlib import ExitStack
import csv
from itertools import product
from math import inf, isclose, isfinite
from pathlib import Path

from chip_costs import (
    CHIP_CLOCK, CHIP_FOLD_MAC, CHIP_PAIR_COUNTS, CHIP_PAIR_W, CHIP_SCAN, CHIP_TRANSFORM,
    SPIRAL_EXPAND_PACK, SPIRAL_FOLD,
)
from map_costs import CPU_ALL, DEVICES, DIRECT, PROTOCOLS, REDUCED, cost_profile, wire_profile
from map_town import map_neighborhood, simulate_searches, summary
from params import MAP_DOCS, MAP_SEARCHES, MAP_SIZES, MAP_UP_BPS, TOWN_SEED
from town_costs import PACKAGE_W
from town_wire import new_templates

METRICS = ("median_s", "p95_s", "compute_share", "chip_work_share", "busy_s_per_box",
           "upload_bytes_per_box", "download_bytes_per_box", "late_or_failed_share", "completed_share",
           "host_busy_s_per_box", "chip_busy_s_per_box", "host_j_per_box", "chip_j_per_box", "energy_j_per_box")
COMPARISON = ("cpu_median_s", "cpu_p95_s", "cpu_j_per_box", "cpu_completed_share",
              "chip_median_s", "chip_p95_s", "chip_j_per_box", "chip_completed_share",
              "delay_reduction_pct", "cpu_to_chip_energy_ratio")
ACCELERATED = (DIRECT, REDUCED)
CHIP_DEVICES = tuple(i for i, (_, pairs) in enumerate(DEVICES) if pairs)
DEVICE_CODES = ("C", "S", "G") + tuple(str(pairs) for pairs, _, _ in CHIP_PAIR_COUNTS)


def csv_writer(directory, name, header, stack):
    writer = csv.writer(stack.enter_context((directory / name).open("w", encoding="utf-8-sig", newline="")))
    writer.writerow(header)
    return writer


def energy_stats(stats, pairs):
    busy = stats[4]
    chip_busy = min(busy, stats[-1]) if pairs else 0
    host_busy = busy - chip_busy
    host = host_busy * PACKAGE_W[0]
    chip = chip_busy * pairs * CHIP_PAIR_W[0]
    return (*stats[:-1], host_busy, chip_busy, host, chip, host + chip)


def comparison(cpu, chip):
    """같은 프로토콜에서 CPU 전체와 대비한다. 불완료나 에너지 분모가 영인 칸은 빈 값으로 둔다."""
    cpu_median, cpu_p95 = cpu[:2]
    chip_median, chip_p95 = chip[:2]
    cpu_energy, chip_energy = cpu[-1], chip[-1]
    change = None
    if isfinite(cpu_median) and isfinite(chip_median):
        if isclose(cpu_median, chip_median, abs_tol=1e-9):
            change = 0.0
        elif cpu_median:
            change = 100 * (cpu_median - chip_median) / cpu_median
    ratio = cpu_energy / chip_energy if chip_energy else None
    return (cpu_median, cpu_p95, cpu_energy, cpu[8], chip_median, chip_p95, chip_energy, chip[8], change, ratio)


def hardware_rows(writer):
    for label, unit, entry in (("목표 주파수", "Hz", CHIP_CLOCK), ("서재 훑기", "cycle/byte", CHIP_SCAN),
                              ("흘림 변환", "cycle/polynomial", CHIP_TRANSFORM),
                              ("별도 곱·누산", "cycle/coefficient", CHIP_FOLD_MAC),
                              ("칩 한 짝 전력", "W", CHIP_PAIR_W), ("호스트 패키지 전력", "W", PACKAGE_W)):
        writer.writerow((label, entry[0], unit, *entry[1:]))
    for pairs, kind, source in CHIP_PAIR_COUNTS:
        writer.writerow((f"칩 {pairs}짝", pairs, "pair", kind, source))
    for stage, counts in (("펼치기·싸기", SPIRAL_EXPAND_PACK), ("접기", SPIRAL_FOLD)):
        for operation, value in zip(("앞 변환", "뒤 변환", "곱·누산"), counts):
            writer.writerow((f"{stage} {operation}", value, "operation", "센 값",
                             "count_fetch(e31f9d1), 384 MiB 조각 받기의 두 법 합계"))


def write_map(directory):
    directory.mkdir(parents=True, exist_ok=True)
    template_sizes = tuple(map(len, new_templates()))
    methods, devices = range(len(PROTOCOLS)), range(len(DEVICES))
    profiles = {(method, device): cost_profile(method, device)
                for method, device in product(methods, devices)}
    instant = {method: cost_profile(method, CHIP_DEVICES[0], instant=True) for method in ACCELERATED}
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
        wires = csv_writer(directory, "wire.csv", ("protocol", "documents", "first_upload_bytes",
                           "first_download_bytes", "query_bytes", "reply_bytes", "source"), stack)
        bounds = csv_writer(directory, "chip_limit.csv", (*titles[:4], "best_cpu_or_gpu_median_s",
                            "best_with_instant_chip_work_median_s", "instant_chip_work_protocol", "lower_median"),
                            stack)
        for method, (name, _, _, _, _, _, wire_source) in enumerate(PROTOCOLS):
            for documents in MAP_DOCS:
                wires.writerow((name, documents, *wire_profile(method, documents, template_sizes), wire_source))
            for device, (label, pairs) in enumerate(DEVICES):
                chip_power = (pairs * CHIP_PAIR_W[0], *CHIP_PAIR_W[1:]) if pairs else (0, "해당 없음", "칩 작업 없음")
                costs.writerow((name, label, *profiles[method, device], *PACKAGE_W, *chip_power))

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
                        label, pairs = DEVICES[device]
                        profile = profiles[method, device]
                        key = (method, *profile[:5])
                        if key not in compared:
                            compared[key] = summary(simulate_searches(boxes, edges, agenda, method,
                                                                      profile, template_sizes))
                        stats = energy_stats(compared[key], pairs)
                        grades[method, device] = stats
                        results.writerow((*coordinates, name, label, "추정", *stats))

                    for method, device in product(methods, CHIP_DEVICES):
                        compared_row = comparison(grades[method, CPU_ALL], grades[method, device])
                        comparisons.writerow((*coordinates, PROTOCOLS[method][0], DEVICES[device][0], *compared_row))

                    def rank(pair):
                        return (*grades[pair][:2], *pair)

                    winner = min(grades, key=rank)
                    winner_method, winner_device = winner
                    chip_method, chip_device = min(product(ACCELERATED, CHIP_DEVICES), key=rank)
                    matched = comparison(grades[chip_method, CPU_ALL], grades[chip_method, chip_device])
                    detail.writerow((*coordinates, PROTOCOLS[winner_method][0], DEVICES[winner_device][0],
                                     *grades[winner][:2], PROTOCOLS[chip_method][0], DEVICES[chip_device][0], *matched))
                    change, ratio = matched[-2:]
                    change_text = f"{change:+.2f}%" if change is not None else "—"
                    ratio_text = f"{ratio:.2f}×" if ratio is not None else "—"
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


def main():
    parser = argparse.ArgumentParser(description="쓸모지도를 실행하고 CSV로 쓴다.")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print("측정 입력은 CPU 기준선의 시간과 실제 암호문 길이입니다. 표의 지연과 전송량, 칩 비교는 모형 추정입니다.",
          flush=True)
    print("칸은 최속 방식·등급 / 최속 칩의 방식·등급, 같은 방식의 CPU 전체 대비 지연 감소율과 에너지 배수입니다.", flush=True)
    print("박스", "서재 문서", "박스당 하루 검색", *(f"상향 {bps:,} bps" for bps in MAP_UP_BPS), sep=" | ", flush=True)
    write_map(args.directory)


if __name__ == "__main__":
    main()
