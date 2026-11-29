"""동네 하루를 모형 시계로 실행한다. PYTHONPATH를 model/로 두고 python emu/town.py."""
import heapq
from itertools import count
from math import ceil
from random import Random
from statistics import mean, median

from params import (
    SEARCH_DOCS_PER_POLY, SEARCH_GROUPS, TOWN_BURST_S, TOWN_DAILY_WIRE, TOWN_DAY_S,
    TOWN_DEADLINE_S, TOWN_DOCS, TOWN_DOWN_BPS, TOWN_POSTS_PER_DAY, TOWN_SEARCHES_PER_DAY,
    TOWN_SEED, TOWN_SIZES, TOWN_SLOW_UP_BPS, TOWN_TARGET_DEGREE, TOWN_UP_BPS,
)
from town_costs import COSTS
from town_wire import FRAGMENT_DOCS, layout_for, new_templates, real_exchange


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


def simulate(boxes, edges, agenda, templates, device=None, daily_wire=TOWN_DAILY_WIRE):
    """같은 회선과 사건에서 장치 등급만 바꿀 수 있다. 시각 순서로 회선과 훑기 자리를 잡는다."""
    size = len(boxes)
    neighbors = [[] for _ in boxes]
    for a, b in edges:
        neighbors[a].append(b)
        neighbors[b].append(a)
    documents = [row[2] for row in boxes]
    scan_time = [COSTS[row[1] if device is None else device][1] for row in boxes]
    upload, download, worker, busy = ([0.0] * size for _ in range(4))
    outgoing, incoming = [0] * size, [0] * size
    transfers, arrivals, results = [], [], []
    serial = count()
    events = [(t, next(serial), action, origin, -1, -1, 0) for t, action, origin in agenda]
    heapq.heapify(events)
    pending = {}
    query, ciphertext = templates
    responses = {}

    def schedule(t, action, origin, peer, request, detail=0):
        heapq.heappush(events, (t, next(serial), action, origin, peer, request, detail))

    def send(t, src, dst, payload, kind):
        length = len(payload)
        if outgoing[src] + length > daily_wire[0] or incoming[dst] + length > daily_wire[1]:
            return None
        finish = max(t, upload[src], download[dst]) + 8 * length / min(boxes[src][3], boxes[dst][4])
        upload[src] = download[dst] = finish
        outgoing[src] += length
        incoming[dst] += length
        transfers.append((t, kind, src, dst, length))
        return finish

    def scan(t, peer, work_docs):
        start = max(t, worker[peer])
        finish = start + work_docs * scan_time[peer]
        worker[peer] = finish
        busy[peer] += max(0, min(finish, TOWN_DAY_S) - start)
        return finish

    def response(polys):
        if polys not in responses:
            responses[polys] = ciphertext * polys
        return responses[polys]

    while events:
        t, event, action, reader, peer, request, detail = heapq.heappop(events)
        if action == "post":
            documents[reader] += 1
        elif action == "search":
            # 검색은 직접 아는 이웃에게만 보내고 다른 박스가 이어 보내지 않는다.
            pending[event] = [t, len(neighbors[reader]), None, False]
            for peer in neighbors[reader]:
                end = send(t, reader, peer, query, "search")
                schedule(t if end is None else end, "reply" if end is None else "arrive",
                         reader, peer, event, int(end is not None))
        elif action == "arrive":
            count_at_read = documents[peer]
            arrivals.append((request, reader, peer, count_at_read))
            _, capacity = layout_for(count_at_read)
            finish = scan(t, peer, SEARCH_GROUPS * capacity)
            schedule(finish, "respond", reader, peer, request, capacity // SEARCH_DOCS_PER_POLY)
        elif action == "respond":
            finish = send(t, peer, reader, response(detail), "response")
            schedule(t if finish is None else finish, "reply", reader, peer, request, int(finish is not None))
        elif action == "reply":
            state = pending[request]
            if detail and state[2] is None:
                state[2] = peer
            state[1] -= 1
            state[3] |= not detail
            if state[1] == 0:
                start, _, first, failed = pending.pop(request)
                latency = None if failed else t - start
                results.append((request, reader, latency, latency is None or latency > TOWN_DEADLINE_S))
                if first is not None:
                    finish = send(t, reader, first, query, "fetch")
                    if finish is not None:
                        schedule(finish, "fetch_arrive", reader, first, request)
        elif action == "fetch_arrive":
            finish = scan(t, peer, SEARCH_GROUPS * FRAGMENT_DOCS)
            schedule(finish, "fetch_respond", reader, peer, request)
        elif action == "fetch_respond":
            send(t, peer, reader, response(FRAGMENT_DOCS // SEARCH_DOCS_PER_POLY), "fragment")

    return results, busy, outgoing, incoming, transfers, arrivals


def summary(run):
    results, busy, outgoing, incoming, _, _ = run
    ordered = sorted(float("inf") if latency is None else latency for _, _, latency, _ in results)
    return (median(ordered), ordered[ceil(len(ordered) * .95) - 1], mean(busy),
            mean(outgoing), mean(incoming), sum(late for _, _, _, late in results) / len(results))


def main():
    templates = new_templates(TOWN_SEED)
    print("추정: 두 박스의 검색과 조각 받기는 실제 암호 연산과 대조한다. "
          "더 큰 동네는 같은 형식의 바이트열과 비용 표로 모형 시계를 돌린다.")
    print("규모 | 등급 | 중앙 초 | p95 초 | 박스당 하루 훑기 초 | 박스당 하루 상향/하향 바이트 | 늦음·실패")
    for size in TOWN_SIZES:
        boxes, edges, jobs = neighborhood(size, TOWN_SEED)
        for device, (label, seconds, _, _) in enumerate(COSTS):
            if seconds is None:
                print(f"{size} | {label} | 미정")
                continue
            row = summary(simulate(boxes, edges, jobs, templates, device=device))
            p50, p95, busy, up, down, late = row
            print(f"{size} | {label} | {p50:.3f} | {p95:.3f} | {busy:.4f} | {up:.0f}/{down:.0f} | {late:.1%}")
        mixed = simulate(boxes, edges, jobs, templates)
        p50, p95, busy, up, down, late = summary(mixed)
        print(f"{size} | 혼합 | {p50:.3f} | {p95:.3f} | {busy:.4f} | {up:.0f}/{down:.0f} | {late:.1%}")
        if size == TOWN_SIZES[0]:
            for i, (_, reader, peer, docs) in enumerate(mixed[-1]):
                flow = real_exchange(docs, TOWN_SEED + i)
                if i == 0:
                    text, group, title, search_wire, fetch_wire = flow
                    print(f"실제 예: 박스 {reader} → {peer}, {text} → 묶음 {group} → {title}")
                    print(f"측정 바이트: 검색 {search_wire}, 조각 받기 {fetch_wire} (각각 상향, 하향)")


if __name__ == "__main__":
    main()
