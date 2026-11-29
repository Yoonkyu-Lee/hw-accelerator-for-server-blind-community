"""검색과 조각 받기를 실행한다. 아래 명령은 저장소 루트의 PowerShell에서 돌린다.

두 박스에서 검색하고 조각 한 번 받기
    $env:PYTHONPATH='ideas/blind-shelf/model'; python -X utf8 ideas/blind-shelf/emu/town.py --demo
동네 시뮬레이션 전체
    $env:PYTHONPATH='ideas/blind-shelf/model'; python -X utf8 ideas/blind-shelf/emu/town.py
"""
import argparse
from functools import cache
import heapq
from itertools import count
from math import ceil
from random import Random
from statistics import mean, median

from fragment import FRAGMENT_QUERY, decode_fragment, fragment_layout, pack_fragments
from params import (
    TOWN_BURST_S, TOWN_DAILY_WIRE, TOWN_DAY_S, TOWN_FRAGMENT_BYTES,
    TOWN_DEADLINE_S, TOWN_DOCS, TOWN_DOWN_BPS, TOWN_POSTS_PER_DAY, TOWN_SEARCHES_PER_DAY,
    TOWN_SEED, TOWN_SIZES, TOWN_SLOW_UP_BPS, TOWN_TARGET_DEGREE, TOWN_UP_BPS,
)
from search import decode_scores, encode_query, new_key, scan_shelf, shelf_poly_count
from search_once import dot, rank_groups
from town_clock import new_clock
from town_costs import COSTS
from town_wire import demo_catalog, demo_shelf, layout_for, new_templates

DEMO_QUESTION = "시간대가 있는 시각을 다른 나라의 현지 시각으로 바꾸려면?"


def neighborhood(size, seed):
    """고리 연결을 바탕으로 무작위 이웃을 더한다. 관계는 양방향이다."""
    rng = Random(seed)
    edges = {tuple(sorted((i, (i + 1) % size))) for i in range(size)}
    if size > 2:
        for i in range(size):
            for j in rng.sample(range(size - 1), rng.randrange(min(size - 1, TOWN_TARGET_DEGREE - 2) + 1)):
                peer = j + (j >= i)
                edges.add(tuple(sorted((i, peer))))
    boxes = [(i, i % (len(COSTS) - 1), rng.choice(TOWN_DOCS),
              rng.choice(TOWN_UP_BPS), rng.choice(TOWN_DOWN_BPS)) for i in range(size)]
    boxes[0] = (0, 0, max(TOWN_DOCS), TOWN_SLOW_UP_BPS, min(TOWN_DOWN_BPS))
    jobs = []
    for i in range(size):
        jobs.extend((rng.randrange(TOWN_DAY_S), "post", i) for _ in range(TOWN_POSTS_PER_DAY))
        jobs.extend((TOWN_DAY_S // 2 + rng.randrange(TOWN_BURST_S) if j == 0 else rng.randrange(TOWN_DAY_S),
                     "search", i) for j in range(TOWN_SEARCHES_PER_DAY))
    return boxes, sorted(edges), sorted(jobs)


def simulate(boxes, edges, agenda, templates, device=None, daily_wire=TOWN_DAILY_WIRE, *, catalog=None):
    """같은 회선과 사건에서 장치 등급만 바꿀 수 있다. 시각 순서로 회선과 훑기 자리를 잡는다."""
    neighbors = [[] for _ in boxes]
    for a, b in edges:
        neighbors[a].append(b)
        neighbors[b].append(a)
    documents = [row[2] for row in boxes]
    scan_time = [COSTS[row[1] if device is None else device][1] for row in boxes]
    transmit, work, busy, outgoing, incoming = new_clock(boxes, daily_wire)
    transfers, arrivals, results, fetched, flows = [], [], [], [], []
    serial = count()
    events = [(t, next(serial), action, origin, -1, -1, None) for t, action, origin in agenda]
    heapq.heapify(events)
    pending = {}
    query_template, ciphertext = templates
    rng = Random(TOWN_SEED)
    live = {}

    @cache
    def shelf(documents):
        return demo_shelf(catalog[0], documents)

    @cache
    def fragments(documents):
        _, groups = shelf(documents)
        return pack_fragments([[title for title, _ in group] for group in groups], layout_for(documents))

    @cache
    def response(layout):
        return ciphertext * shelf_poly_count(layout)

    def schedule(t, action, origin, peer, request, detail=None):
        heapq.heappush(events, (t, next(serial), action, origin, peer, request, detail))

    def send(t, src, dst, payload, kind, request):
        length = len(payload)
        finish = transmit(t, src, dst, length)
        if finish is not None:
            transfers.append((request, t, kind, src, dst, length))
        return finish

    while events:
        t, event, action, reader, peer, request, detail = heapq.heappop(events)
        if action == "post":
            documents[reader] += 1
        elif action == "search":
            # 검색은 직접 아는 이웃에게만 보내고 다른 박스가 이어 보내지 않는다.
            pending[event] = [t, len(neighbors[reader]), None, False]
            if catalog is not None:
                _, reps, queries = catalog
                text, vector = rng.choice(queries)
                group = rank_groups(vector, reps)[0]
                key = new_key(rng)
                live[event] = (text, vector, group, key)
            for peer in neighbors[reader]:
                query = query_template if catalog is None else encode_query(vector, group, key, rng)
                end = send(t, reader, peer, query, "search", event)
                if end is None:
                    schedule(t, "reply", reader, peer, event)
                else:
                    schedule(end, "arrive", reader, peer, event, query)
        elif action == "arrive":
            count_at_read = documents[peer]
            arrivals.append((request, reader, peer, count_at_read))
            groups, capacity = layout_for(count_at_read)
            finish = work(t, peer, groups * capacity * scan_time[peer])
            schedule(finish, "respond", reader, peer, request, (count_at_read, detail))
        elif action == "respond":
            docs, query = detail
            layout = layout_for(docs)
            payload = response(layout) if catalog is None else scan_shelf(shelf(docs)[0], query, layout=layout)
            finish = send(t, peer, reader, payload, "response", request)
            if finish is None:
                schedule(t, "reply", reader, peer, request)
            else:
                schedule(finish, "reply", reader, peer, request, (docs, payload))
        elif action == "reply":
            state = pending[request]
            if detail is not None and state[2] is None:
                state[2] = (peer, *detail)
            state[1] -= 1
            state[3] |= detail is None
            if state[1] == 0:
                start, _, first, failed = pending.pop(request)
                latency = None if failed else t - start
                results.append((request, reader, latency, latency is None or latency > TOWN_DEADLINE_S))
                if failed:
                    live.pop(request, None)
                    fetched.append((request, reader, None))
                    continue
                first_peer, docs, payload = first
                query = query_template
                if catalog is not None:
                    text, vector, group, key = live[request]
                    layout = layout_for(docs)
                    rows = shelf(docs)[1][group]
                    scores = decode_scores(payload, key, layout=layout)
                    if scores[:len(rows)] != [dot(vector, values) for _, values in rows] or any(scores[len(rows):]):
                        raise ValueError("암호 점수가 평문 점수와 다르다")
                    doc = max(range(len(rows)), key=scores.__getitem__)
                    title = rows[doc][0]
                    key = new_key(rng)
                    query = encode_query(FRAGMENT_QUERY, group, key, rng, layout=fragment_layout(layout))
                    live[request] = (text, group, key, doc, title)
                finish = send(t, reader, first_peer, query, "fetch", request)
                if finish is None:
                    schedule(t, "fetch_done", reader, first_peer, request, (start, docs, None))
                else:
                    schedule(finish, "fetch_arrive", reader, first_peer, request, (start, docs, query))
        elif action == "fetch_arrive":
            start, docs, query = detail
            groups, capacity = fragment_layout(layout_for(docs))
            finish = work(t, peer, groups * capacity * scan_time[peer])
            schedule(finish, "fetch_respond", reader, peer, request, (start, docs, query))
        elif action == "fetch_respond":
            start, docs, query = detail
            layout = fragment_layout(layout_for(docs))
            payload = response(layout) if catalog is None else scan_shelf(fragments(docs), query, layout=layout)
            finish = send(t, peer, reader, payload, "fragment", request)
            schedule(t if finish is None else finish, "fetch_done", reader, peer, request,
                     (start, docs, payload if finish is not None else None))
        elif action == "fetch_done":
            start, docs, payload = detail
            fetched.append((request, reader, None if payload is None else t - start))
            if catalog is not None:
                text, group, key, doc, title = live.pop(request)
                if payload is not None:
                    fragment = decode_fragment(payload, key, layout_for(docs), doc)
                    expected = title.encode("utf-8")[:TOWN_FRAGMENT_BYTES].ljust(TOWN_FRAGMENT_BYTES, b"\0")
                    if fragment != expected:
                        raise ValueError("받은 제목 조각이 내준 조각과 다르다")
                    flows.append((request, reader, peer, text, group, title, fragment))

    return results, busy, outgoing, incoming, transfers, arrivals, fetched, flows


def summary(run):
    results, busy, outgoing, incoming, _, _, fetched, _ = run
    ordered = sorted(float("inf") if latency is None else latency for _, _, latency, _ in results)
    return (median(ordered), ordered[ceil(len(ordered) * .95) - 1], mean(busy),
            mean(outgoing), mean(incoming), sum(late for _, _, _, late in results) / len(results),
            sum(duration is not None for _, _, duration in fetched) / len(fetched))


def show_flow(run):
    request, reader, peer, sentence, group, title, fragment = min(run[-1])
    wire = {kind: length for req, _, kind, _, _, length in run[4] if req == request}
    snippet = fragment.rstrip(b"\0").decode("utf-8", errors="replace")
    print(f"박스 {reader} → {peer}, {sentence} → 묶음 {group}")
    print(f"측정 바이트: 검색 {wire['search']:,}/{wire['response']:,}, "
          f"조각 받기 {wire['fetch']:,}/{wire['fragment']:,} (각각 상향, 하향)")
    print(f"복원한 제목 조각 {snippet!r}, 대조한 원문 제목 {title!r}")


def main():
    parser = argparse.ArgumentParser(description="두 박스의 검색과 조각 받기 또는 동네 하루를 실행한다.")
    parser.add_argument("--demo", action="store_true", help="두 박스에서 고정 질의로 검색과 조각 받기를 한 번 실행")
    args = parser.parse_args()
    print("측정은 두 박스에서 만든 암호문 바이트와 복원 결과입니다. 표의 지연과 회선 사용량은 모형 추정입니다.",
          flush=True)
    templates = new_templates()
    if args.demo:
        boxes, edges, _ = neighborhood(TOWN_SIZES[0], TOWN_SEED)
        groups, reps, queries = demo_catalog()
        query = next(row for row in queries if row[0] == DEMO_QUESTION)
        run = simulate(boxes, edges, [(0, "search", 0)], templates, catalog=(groups, reps, (query,)))
        show_flow(run)
        return

    print("규모 | 등급 | 검색 중앙 초 | 검색 p95 초 | 박스당 하루 훑기 초 | "
          "박스당 하루 상향/하향 바이트 | 검색 늦음·실패 | 조각 수신(기한 무관)")
    for size in TOWN_SIZES:
        boxes, edges, jobs = neighborhood(size, TOWN_SEED)
        for device in (*range(len(COSTS)), None):
            label = "혼합" if device is None else COSTS[device][0]
            if device is not None and COSTS[device][1] is None:
                print(f"{size} | {label} | 미정")
                continue
            catalog = demo_catalog() if size == TOWN_SIZES[0] and device is None else None
            run = simulate(boxes, edges, jobs, templates, device=device, catalog=catalog)
            p50, p95, busy, up, down, late, completed = summary(run)
            print(f"{size} | {label} | {p50:.3f} | {p95:.3f} | {busy:.4f} | {up:.0f}/{down:.0f} | "
                  f"{late:.1%} | {completed:.1%}")
            if run[-1]:
                show_flow(run)


if __name__ == "__main__":
    main()
