"""Reserve neighborhood links and serving slots in time order."""
from params import TOWN_DAY_S


def new_clock(boxes, daily_wire):
    upload, download, worker, busy = ([0.0] * len(boxes) for _ in range(4))
    outgoing, incoming = [0] * len(boxes), [0] * len(boxes)
    up_rates = [box[3] for box in boxes]
    down_rates = [box[4] for box in boxes]
    up_limit, down_limit = daily_wire

    def send(t, src, dst, length):
        if outgoing[src] + length > up_limit or incoming[dst] + length > down_limit:
            return None
        finish = max(t, upload[src], download[dst]) + 8 * length / min(up_rates[src], down_rates[dst])
        upload[src] = download[dst] = finish
        outgoing[src] += length
        incoming[dst] += length
        return finish

    def work(t, peer, duration):
        if not duration:
            return t
        start = max(t, worker[peer])
        finish = start + duration
        worker[peer] = finish
        busy[peer] += max(0, min(finish, TOWN_DAY_S) - start)
        return finish

    return send, work, busy, outgoing, incoming
