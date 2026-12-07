"""Communication and on-chip and off-chip processing costs for the usefulness map, with sources."""
from chip_costs import CHIP_PAIR_COUNTS, chip_time_rates
from params import MAP_DOCS, N, SEARCH_DIM
from search import shelf_poly_count
from town_costs import COSTS, GPU_BYTES_PER_S
from town_wire import layout_for

DIRECT, REDUCED, COPY, HINT = range(4)
CPU_ALL, CPU_SINGLE, GPU = range(3)
DEVICES = tuple((name, 0) for name, *_ in COSTS[:GPU + 1]) + tuple(
    (f"chip {pairs} pairs", pairs) for pairs, _, _ in CHIP_PAIR_COUNTS)
GIB = 1 << 30
KIB = 1 << 10

# Name, table symbol, initial upload, initial download, query, response, and source. A function computes variable lengths.
PROTOCOLS = (
    ("Unreduced query", "U", 0, 0, None, None,
     "measured: ciphertext lengths from model/search.py. estimated: response size from polynomial count"),
    ("Reduced query", "R", 1_700_000, 0, 16_000, 86_000,
     "measured: spiral-rs fragment fetch in README.md. estimated: use those sizes for unimplemented search traffic"),
    ("Full replication", "C", 0, None, 0, 0,
     "rough: the whole initial search shelf plus vectors added later. Serving requires no computation by design"),
    ("SimplePIR", "H", 0, 216_160 * KIB, 64 * KIB, 211 * KIB,
     "One preliminary run on the same laptop, raw data outside the repository. 1 GiB shelf and 32 KiB fragments. estimated: scale only the hint with shelf size"),
)


def shelf_bytes(documents):
    layout = layout_for(documents)
    return layout[0] * shelf_poly_count(layout) * N


def wire_profile(method, documents, template_sizes):
    _, _, setup_up, setup_down, query, reply, _ = PROTOCOLS[method]
    size = shelf_bytes(documents)
    if method == DIRECT:
        query, ciphertext = template_sizes
        groups, _ = layout_for(documents)
        reply = size // (groups * N) * ciphertext
    elif method == COPY:
        setup_down = size
    elif method == HINT:
        setup_down = (setup_down * size + GIB - 1) // GIB
    return setup_up, setup_down, query, reply


def copy_delta(known_docs, documents):
    return (documents - known_docs) * SEARCH_DIM


# Median measured in 87ac330 for the largest shelf. Fixed query receipt, response packing, original data read, and transform/MACs.
SEARCH_ANCHOR = MAP_DOCS[-1]
ALL = (0.0003437, 0.0736876, 0.1456601, 0.5377213)
SINGLE = (0.0005659, 0.0787738, 0.1604195, 3.3979979)
# Fetch phase measurements in README.md for one core and a 1 GiB original shelf.
SPIRAL_EXPAND_S, SPIRAL_FOLD_S, SPIRAL_PACK_S = 0.50, 1.19, 0.004
# Estimated: fractions of measured expansion, folding, and packing times eligible for acceleration, from the count_fetch 384 MiB fetch.
SPIRAL_SINGLE_SHARE = (0.4986, 0.6573, 0.4074)
SPIRAL_ALL_SHARE = (0.1836, 0.6492, 0.2118)
SIMPLE_ONLINE_S = 0.07  # One preliminary run on the same laptop, raw data outside the repository. One core, 1 GiB in memory.


def cost_profile(method, device, *, instant=False):
    """Return fixed host seconds, per-GiB host/read/chip-eligible seconds, fixed chip-eligible seconds, and the source."""
    _, pairs = DEVICES[device]
    if method == COPY:
        return (0, 0, 0, 0, 0, "rough: with replication, the serving box only transfers the copy")
    if method == HINT:
        return (0, SIMPLE_ONLINE_S, 0, 0, 0,
                "One preliminary run on the same laptop, raw data outside the repository. Single-core online processing. Hint preprocessing time is unmeasured")

    factor = GIB / shelf_bytes(SEARCH_ANCHOR)
    fixed, pack, read, kernel = SINGLE if device == CPU_SINGLE else ALL
    pack, read, kernel = (stage * factor for stage in (pack, read, kernel))
    chip_fixed = 0
    source = "Derived from measured query, read, scan, and response phases for the largest search shelf in 87ac330"
    if device == GPU:
        kernel = GIB / GPU_BYTES_PER_S
        source = "estimated: Intel Arc throughput from README.md and all-core CPU search host cost"
    elif pairs:
        chip_fixed, chip_byte = chip_time_rates(pairs, method == REDUCED, instant=instant)
        kernel = chip_byte * GIB
        source = "estimated: all-core CPU host cost and scan_lane cycles per byte, scaled by target frequency and pair count"
    if method == REDUCED:
        expand, fold, pack_share = SPIRAL_SINGLE_SHARE if device == CPU_SINGLE else SPIRAL_ALL_SHARE
        fixed_target = SPIRAL_EXPAND_S * expand + SPIRAL_PACK_S * pack_share
        fold_target = SPIRAL_FOLD_S * fold
        fixed += SPIRAL_EXPAND_S + SPIRAL_PACK_S - fixed_target
        pack = SPIRAL_FOLD_S - fold_target
        if not pairs:
            chip_fixed = fixed_target
            kernel += fold_target
        else:
            source += ". Chip expansion, packing, and folding times are estimated as operation counts times cycles. Control is unimplemented"
        source += ". estimated: add fetch expansion, folding, and packing. Split on-chip and off-chip work using count_fetch phase ratios"
    return fixed, pack, read, kernel, chip_fixed, source
