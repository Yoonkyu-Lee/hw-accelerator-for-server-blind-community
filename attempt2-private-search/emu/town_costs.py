"""Per-document processing time and assumed package power by device for the neighborhood model."""
from params import N, SEARCH_DOCS_PER_POLY, TOWN_DOCS

# Use Intel 185H Processor Base Power as the assumed power for the same package.
PACKAGE_W = (45, "estimated", "Base power from the Intel Core Ultra 9 185H specification")
BASELINE_SOURCE = "measured AVX2 search baseline in 87ac330, Core Ultra 9 185H, median for the demo shelf"
BASELINE_DOCS = TOWN_DOCS[0]
ALL_S = 0.0039751
SINGLE_S = 0.0095487
ALL_HOST_S = 0.0001977 + 0.0003710 + 0.0002558
GPU_BYTES_PER_S = 2.6 * (1 << 30)

# Name, seconds per document, timing label and source, and power basis.
COSTS = (
    ("All CPU cores", ALL_S / BASELINE_DOCS, BASELINE_SOURCE, PACKAGE_W),
    ("Single CPU core", SINGLE_S / BASELINE_DOCS, BASELINE_SOURCE, PACKAGE_W),
    ("Integrated GPU", N / SEARCH_DOCS_PER_POLY / GPU_BYTES_PER_S + ALL_HOST_S / BASELINE_DOCS,
     "estimated: Intel Arc shelf throughput from README.md plus query receipt, reading, and response packing from the search baseline", PACKAGE_W),
    ("Chip", None, "open: full RTL cycle count and synthesized frequency pending", (None, "open", "power has not been measured")),
)
