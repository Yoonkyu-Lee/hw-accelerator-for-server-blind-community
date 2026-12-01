"""Compare initial transfers, reuse, and serving work to finish a search in the neighborhood model."""
from functools import cache
from heapq import heappop, heappush
from itertools import count
from math import ceil, inf
from random import Random
from statistics import mean, median

from map_costs import COPY, GIB, REDUCED, copy_delta, shelf_bytes, wire_profile
from params import TOWN_DAILY_WIRE, TOWN_DAY_S, TOWN_DEADLINE_S, TOWN_SEARCHES_PER_DAY
from town import neighborhood
from town_clock import new_clock


def map_neighborhood(size, searches, seed):
    boxes, edges, agenda = neighborhood(size, seed)
    rng = Random(seed)
    # Changing load does not change the already scheduled post and search times.
    for _ in range(searches - TOWN_SEARCHES_PER_DAY):
        agenda.extend((rng.randrange(TOWN_DAY_S), "search", box) for box in range(size))
    return boxes, edges, sorted(agenda)


def simulate_searches(boxes, edges, agenda, method, costs, template_sizes, daily_wire=TOWN_DAILY_WIRE):
    transmit, work, busy, outgoing, incoming = new_clock(boxes, daily_wire)
    chip_busy = [0.0] * len(boxes)
    neighbors = [[] for _ in boxes]
    for a, b in edges:
        neighbors[a].append(b)
        neighbors[b].append(a)
    documents = [box[2] for box in boxes]
    events, results, cached_at = [], [], {}
    serial = count()
    fixed, host, read, kernel, chip_fixed = costs[:5]

    @cache
    def profile(docs):
        size_gib = shelf_bytes(docs) / GIB
        accelerated_s = chip_fixed + kernel * size_gib
        compute_s = fixed + host * size_gib + accelerated_s
        return wire_profile(method, docs, template_sizes), compute_s + read * size_gib, compute_s, accelerated_s

    def reply(request, time, compute_s=0, accelerated_s=0):
        request[1] -= 1
        if time is None:
            request[2] = True
        elif time > request[3]:
            request[3:] = [time, compute_s, accelerated_s]
        if request[1] == 0:
            start, _, failed, end, compute_s, accelerated_s = request
            duration = inf if failed else end - start
            results.append((duration, compute_s / duration if duration else 0,
                            accelerated_s / duration if duration else 0))

    def send_query(time, reader, peer, request, peer_profile):
        wire, _, _, _ = peer_profile
        arrived = transmit(time, reader, peer, wire[2])
        if arrived is None:
            reply(request, None)
        else:
            heappush(events, (arrived, next(serial), "arrive", reader, peer, request, peer_profile))

    def drain(until):
        while events and events[0][0] < until:
            t, _, kind, reader, peer, request, peer_profile = heappop(events)
            if kind == "query":
                send_query(t, reader, peer, request, peer_profile)
            elif kind == "arrive":
                _, service_s, _, chip_s = peer_profile
                before = busy[peer]
                end = work(t, peer, service_s)
                # For work crossing midnight, allocate only time spent within the day to chip and host.
                if chip_s:
                    chip_busy[peer] += (busy[peer] - before) * chip_s / service_s
                heappush(events, (end, next(serial), "respond", reader, peer, request, peer_profile))
            else:
                wire, _, compute_s, accelerated_s = peer_profile
                end = transmit(t, peer, reader, wire[3])
                reply(request, end, compute_s, accelerated_s)

    for t, kind, reader in agenda:
        drain(t)
        if kind == "post":
            documents[reader] += 1
            continue

        request = [t, len(neighbors[reader]), False, t, 0, 0]
        for peer in neighbors[reader]:
            # Keep the version visible when search begins until the response. Its hint uses the same version.
            docs = documents[peer]
            peer_profile = profile(docs)
            setup_up, setup_down, _, _ = peer_profile[0]
            ready = t
            if setup_up or setup_down:
                version = 0 if method == REDUCED else docs
                known, ready = cached_at.get((reader, peer), (-1, t))
                if version != known:
                    if setup_up:
                        ready = transmit(t, reader, peer, setup_up)
                    else:
                        length = copy_delta(known, docs) if method == COPY and known >= 0 else setup_down
                        ready = transmit(t, peer, reader, length)
                    if ready is not None:
                        cached_at[reader, peer] = (version, ready)
            if ready is None or method == COPY:
                reply(request, None if ready is None else max(t, ready))
            elif ready > t:
                heappush(events, (ready, next(serial), "query", reader, peer, request, peer_profile))
            else:
                send_query(t, reader, peer, request, peer_profile)

    drain(inf)
    return results, busy, outgoing, incoming, chip_busy


def summary(run):
    results, busy, outgoing, incoming, chip_busy = run
    delays = sorted(row[0] for row in results)
    successful = [row for row in results if row[0] < inf]
    share = median(row[1] for row in successful) if successful else None
    chip_share = median(row[2] for row in successful) if successful else None
    return (median(delays), delays[ceil(len(delays) * .95) - 1], share, chip_share, mean(busy),
            mean(outgoing), mean(incoming), sum(t > TOWN_DEADLINE_S for t in delays) / len(delays),
            len(successful) / len(delays), mean(chip_busy))
