"""Run search and fragment retrieval. Run the commands below in PowerShell from the repository root.

Search across two boxes and fetch one fragment.
    $env:PYTHONPATH='attempt2-private-search/model'; python -X utf8 attempt2-private-search/emu/town.py --demo
Run the full neighborhood simulation.
    $env:PYTHONPATH='attempt2-private-search/model'; python -X utf8 attempt2-private-search/emu/town.py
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

DEMO_QUESTION = "How do I convert a time with a time zone to another country's local time?"


def neighborhood(size, seed):
    """Add random neighbors to a ring. Every edge is bidirectional."""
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
    """Keep traffic and events fixed across device grades. Reserve link and scan slots in time order."""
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
            # Send searches only to direct neighbors. Boxes do not relay them.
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
                        raise ValueError("encrypted score differs from plaintext score")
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
                        raise ValueError("received title fragment differs from the served fragment")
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
    print(f"Box {reader} → {peer}, {sentence} → group {group}")
    print(f"measured bytes: search {wire['search']:,}/{wire['response']:,}, "
          f"fragment fetch {wire['fetch']:,}/{wire['fragment']:,} (upload/download for both)")
    print(f"Recovered title fragment {snippet!r}, matched source title {title!r}")


def main():
    parser = argparse.ArgumentParser(description="Run search and fragment retrieval between two boxes, or a day in the neighborhood.")
    parser.add_argument("--demo", action="store_true", help="run one search and fragment fetch between two boxes using the fixed query")
    args = parser.parse_args()
    print("Ciphertext bytes and recovered results between two boxes are measured. Table latency and traffic are estimated by the model.",
          flush=True)
    templates = new_templates()
    if args.demo:
        boxes, edges, _ = neighborhood(TOWN_SIZES[0], TOWN_SEED)
        groups, reps, queries = demo_catalog()
        query = next(row for row in queries if row[0] == DEMO_QUESTION)
        run = simulate(boxes, edges, [(0, "search", 0)], templates, catalog=(groups, reps, (query,)))
        show_flow(run)
        return

    print("Size | grade | median search s | p95 search s | scan s per box per day | "
          "upload/download bytes per box per day | late or failed searches | fragments received (any time)")
    for size in TOWN_SIZES:
        boxes, edges, jobs = neighborhood(size, TOWN_SEED)
        for device in (*range(len(COSTS)), None):
            label = "mixed" if device is None else COSTS[device][0]
            if device is not None and COSTS[device][1] is None:
                print(f"{size} | {label} | open")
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
