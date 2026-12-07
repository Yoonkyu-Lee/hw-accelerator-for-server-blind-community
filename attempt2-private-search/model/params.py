"""Blind Shelf parameters. Other files refer to these named values."""

# Polynomial length in Z_q[x] / (x^N + 1). This is spiral-rs params_from_json_obj poly_len.
N = 2048

# The two moduli from spiral-rs params_from_json_obj. Both are prime and q - 1 is divisible by 2N.
Q1 = 268369921  # 2^28 - 2^16 + 1
Q2 = 249561089  # 2^21 * 119 + 1
MODULI = (Q1, Q2)

# Primitive 2N-th root psi for each modulus (psi^N = -1). spiral-rs build_ntt_tables chooses it with get_minimal_primitive_root(2N, q),
# returning the smallest primitive 2N-th root. Tests check psi^N = -1 and minimality.
PSI = {Q1: 66687, Q2: 158221}

# Products per accumulator for one query. This is the shelf's first dimension 2^nu_1. The benchmark params_from_json uses nu_1 = 9.
DIM0 = 2**9

# multilingual-e5-small output width and quantization width from the private search estimate.
SEARCH_DIM = 384
SEARCH_VALUE_BITS = 4
# Documents per polynomial without overlapping dot-product positions.
SEARCH_DOCS_PER_POLY = N // SEARCH_DIM
# The two selected search configurations use the same shelf and are independent of fetch DIM0.
SEARCH_GROUPS = 16
SEARCH_DOCS_PER_GROUP = 160
SEARCH_LAYOUT = (SEARCH_GROUPS, SEARCH_DOCS_PER_GROUP)
SEARCH_COMPARISON_LAYOUT = (64, 40)
# Fixed seed and update count for reproducible grouping.
SEARCH_CLUSTER_SEED = 20261128
SEARCH_CLUSTER_PASSES = 4
# Plaintext modulus from the private search estimate. Tests check maximum dot product and noise headroom.
SEARCH_PLAINTEXT_MOD = 2**17
# Form the error as the difference between two bit counts to meet the calculated noise bound.
SEARCH_NOISE_RADIUS = 32

# Neighborhood sizes from the assignment and seed for reproducible placement.
TOWN_SIZES = (2, 8, 1024)
TOWN_SEED = 20261128
# Assumed by the orchestrator: daily posts and searches per box.
TOWN_POSTS_PER_DAY = 2
TOWN_SEARCHES_PER_DAY = 2
# Neighborhood degree, simultaneous online window, and search deadline.
TOWN_TARGET_DEGREE = 6
TOWN_DAY_S = 86_400
TOWN_BURST_S = 30
TOWN_DEADLINE_S = 60
# Neighborhood shelf sizes and upload/download bit/s. Give the slowest home the largest shelf.
TOWN_DOCS = (2560, 3840, 5120)
TOWN_UP_BPS = (1_000_000, 5_000_000, 20_000_000)
TOWN_DOWN_BPS = (10_000_000, 50_000_000, 100_000_000)
TOWN_SLOW_UP_BPS = 128_000
# Daily upload/download byte allowances and title-fragment size in the model.
TOWN_DAILY_WIRE = (256 << 20, 512 << 20)
TOWN_FRAGMENT_BYTES = 16

# Orchestrator's usefulness map inputs. Keep the neighborhood's peer placement and download rates.
MAP_SIZES = TOWN_SIZES[1:]
MAP_DOCS = (SEARCH_GROUPS * SEARCH_DOCS_PER_GROUP, 100_000, 1_000_000)
MAP_UP_BPS = (TOWN_SLOW_UP_BPS, TOWN_UP_BPS[0], 10_000_000, 100_000_000)
MAP_SEARCHES = (TOWN_SEARCHES_PER_DAY, 20, 200)
