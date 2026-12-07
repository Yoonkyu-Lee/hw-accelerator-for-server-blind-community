# Sift bottom-up estimate

Calculated on 2026-11-30 UTC. Repository baseline: b0ed409. Device measurements cite the first-gate raw data that opus collected at 4819a5b. The only new runs were counts and cost calculations using the standard library. RTL and Sift synthesis remain open.

Reproduce from the repository root with `python -B work/measurements/sift/2026-11-30-bottom-up/sizing.py`. `inputs.csv` lists values and sources. `workload.csv` records access and operation counts. `scenarios.csv` contains 112 cells with costs and bandwidth selected independently. `gate.csv` contains the raw comparison for 100,000 documents. A GB is 1 billion bytes.

## Gate (b)

**Measured (initial CPU):** Core Ultra 9 185H, Windows Balanced, 22 threads. For 100,000 documents, resident f32 BLAS took 0.834 seconds, with 39.53 J total package energy and 14.60 J incremental energy. The first uncached read took 2.22–3.35 seconds and used 30.35–66.97 J incremental package energy. Idle package power ranged from 15 to 44 W over all tests. Before and after the fastest resident run it was 38.63/21.13 W. The RAPL DRAM number was recorded as 0 and cannot serve as a measurement of external DRAM or SSD power.

The chip energy boundary covers dynamic computation, external reads, the active host (0.5 W assumed), and idle power and leakage. The column that compares with incremental CPU energy excludes chip idle and lane leakage and keeps active host power. The verdict is the same when comparing total chip energy with incremental CPU energy. Add estimated external storage costs to the raw CPU package figures. The main resident-DRAM comparison charges each side for reading the same 2.443 GB compressed index. The raw gate data also preserve a secondary calculation charging the CPU for 9.471 GB of logical reads from the f32 copy. Neither logical access count was measured on the bus.

Gate results at 100,000 documents. Values other than the measured input latency and package energy are estimated. The labeled CPU floor is rough. Ratios divide corresponding cells with the same costs.

| CPU comparison | Time (s) | CPU incremental + external (J) | One fifth (J) | Chip incremental (J) | CPU ÷ chip (ratio) | Result |
|---|---:|---:|---:|---:|---:|---|
| Initial resident NumPy, common DRAM read | 0.834 measured | 14.80–15.39 | 2.96–3.08 | 0.406–1.241 | 12.4–36.5 | Pass |
| Resident CPU floor, common DRAM read | 0.04–0.08 rough | 0.896–2.182 | 0.179–0.436 | 0.406–1.241 | 1.19–3.94 | Miss |
| Initial uncached CPU + external, direct flash to chip | 2.22–3.35 measured | 30.94–70.49 | 6.19–14.10 | 0.593–3.039 | 10.8–116.0 | Pass |
| Initial uncached CPU + external, flash→DRAM to chip | 2.22–3.35 measured | 30.94–70.49 | 6.19–14.10 | 0.984–4.904 | 6.91–68.7 | Pass |

The new resident VNNI result for 100,000 documents (22 threads, 180 queries, raw `work/measurements/sift/2026-11-30-baseline/grid.jsonl`) was 0.06781 seconds, 3.9897 J total package energy, and 2.6083 J incremental package energy. Idle package power before and after was 20.33/20.41 W (measured). It reads the same 2.4424 GB compressed index. Logical bytes divided by elapsed time give 36.02 GB/s (estimated from measurements). Incremental package power is 38.47 W (rough), higher than the 17.51 W used for the initial NumPy-based CPU floor.

| VNNI at the same boundary (estimated) | CPU incremental + external (J) | One fifth (J) | Chip incremental (J) | CPU ÷ chip (ratio) | Result |
|---|---:|---:|---:|---:|---|
| DRAM at 10 pJ/bit | 2.804 | 0.561 | 0.406–0.457 | 6.14–6.91 | Pass |
| DRAM at 40 pJ/bit | 3.390 | 0.678 | 1.190–1.241 | 2.73–2.85 | Miss |

Changing the chip's DRAM bandwidth to that logical 36.02 GB/s does not change the time or energy in any of the four DRAM cost cells for 100,000 documents (sensitivity estimate). All four hit the sustained-power limit in this model. The chip is 3.1–9.3× slower than VNNI (estimate compared with measurement). VNNI's package measurements are within the 0.3 seconds and 3 J in gate (a). Adding estimated off-package energy gives 2.80–3.39 J, spanning the 3 J threshold.

For the CPU floor, use the initial measurements to calculate 14.60 J ÷ 0.834 seconds = 17.51 W (rough). This gives 0.700–1.401 J of incremental package energy. There was no specified flash floor, so the resident floor was not used in its place. Achieving the resident-floor latency requires at least 30.5–61.1 GB/s (rough). Imposing the chip's 12.8 GB/s on the CPU makes reading alone take 0.191 seconds (rough). Using the same incremental power with that limit, low-cost DRAM passes at a one-fifth threshold of 0.707 J and high-cost DRAM misses at 0.825 J (sensitivity estimate). With the cheapest DRAM and the slow CPU floor, setting chip host power and leakage to zero puts 0.302 J of chip dynamic energy within the 0.319 J threshold (estimated). The results do not establish that every possible implementation misses.

## Read document tokens from external memory once

The maximum within a document for each query token can be updated as document tokens arrive. A bank holds 32 query vectors (4,096 B) and scales (128 B). It loads 1 document token (132 B) and reuses it across all query tokens, one group at a time. The offsets, vectors, and scales can each be read in forward order. Apply the token scale after each dot product, before comparing with the current maximum. Query scales are positive, so apply each one to the corresponding maximum at the end of the document, then sum. Give each bank a range of whole documents and merge the banks' top 10. Any result in the global top 10 must also be in its bank's top 10, provided scores and document IDs use the same tie-breaking order. Capacity (rough): query, document token, and maxima (32×4 B) use 4,484 B per bank. The top 10 and offset state also stay on chip.

Direct flash assumes a buffer and interface for the three streams. The flash→DRAM path counts one flash read, one DRAM write, and one DRAM read per byte. Neither path rereads a document token externally for each query token. On-chip costs include reading query registers for each product, reusing the token buffer by group, and accessing the maximum state.

| Documents | Document tokens (rough) | Billion MACs (rough) | Million maximum comparisons (rough) | External index, GB (rough) |
|---:|---:|---:|---:|---:|
| 1,000 | 209,000 | 0.856 | 6.688 | 0.027596 |
| 10,000 | 1,910,000 | 7.823 | 61.12 | 0.2522 |
| 100,000 | 18,500,000 | 75.776 | 592.0 | 2.4428 |
| 300,000 | 55,340,000 | 226.673 | 1,770.88 | 7.30728 |

The raw 100,000-document run has 18,496,999 document tokens and a 2,442,403,884 B file, including a 16 B header (measured). The table uses the rounded token count from the assignment.

## Energy and speed per query

All figures below are estimated. Left/right values give the fastest design under low/high unit costs respectively. The CSV independently crosses DRAM and flash energy costs with bandwidths. Arithmetic includes MACs, score scaling, and sums of document scores. Comparisons cover updating maxima and maintaining the top k. Internal energy covers register accesses. External energy covers reads on the indicated path and DRAM writes when staging. Idle includes base idle and lane leakage. Total energy is in J. Rounding may affect sums.

| Documents | Data path | Arithmetic J | Comparison J | Internal J | External J | Idle J | Host J | Total J | Time s | Lanes |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | DRAM | .00114/.00135 | .000001/.000007 | .00006/.00028 | .00221/.00883 | .00011/.00020 | .00117/.00355 | .00469/.01422 | .00234/.00711 | 96/32 |
| 10,000 | DRAM | .01045/.01229 | .000006/.000062 | .00053/.00255 | .02018/.08070 | .00097/.00185 | .01071/.03249 | .04284/.12995 | .02142/.06497 | 96/32 |
| 100,000 | DRAM | .10122/.11907 | .000060/.000597 | .00512/.02475 | .19542/.78170 | .00940/.01790 | .10374/.31467 | .41496/1.25868 | .20748/.62934 | 96/32 |
| 300,000 | DRAM | .30277/.35619 | .000179/.001786 | .01532/.07403 | .58458/2.33833 | .02812/.05353 | .31032/.94129 | 1.24129/3.76516 | .62064/1.88258 | 96/32 |
| 1,000 | Direct flash | .00114/.00135 | .000001/.000007 | .00006/.00029 | .00221/.02208 | .00021/.00051 | .00329/.01061 | .00691/.03484 | .00657/.02123 | 48/16 |
| 10,000 | Direct flash | .01045/.01229 | .000006/.000062 | .00054/.00263 | .02018/.20176 | .00196/.00470 | .03002/.09700 | .06316/.31844 | .06005/.19400 | 48/16 |
| 100,000 | Direct flash | .10122/.11907 | .000060/.000597 | .00526/.02543 | .19542/1.95424 | .01899/.04551 | .29081/.93954 | .61176/3.08439 | .58162/1.87908 | 48/16 |
| 300,000 | Direct flash | .30277/.35619 | .000179/.001786 | .01574/.07608 | .58458/5.84582 | .05681/.13613 | .86991/2.81049 | 1.83000/9.22650 | 1.73983/5.62098 | 48/16 |
| 1,000 | Flash→DRAM | .00114/.00135 | .000001/.000007 | .00006/.00030 | .00662/.03974 | .00021/.00062 | .00329/.01400 | .01133/.05602 | .00657/.02801 | 48/8 |
| 10,000 | Flash→DRAM | .01045/.01229 | .000006/.000062 | .00054/.00277 | .06053/.36317 | .00196/.00566 | .03002/.12798 | .10351/.51193 | .06005/.25597 | 48/8 |
| 100,000 | Flash→DRAM | .10122/.11907 | .000060/.000597 | .00526/.02681 | .58627/3.51763 | .01899/.05481 | .29081/1.23964 | 1.00261/4.95857 | .58162/2.47928 | 48/8 |
| 300,000 | Flash→DRAM | .30277/.35619 | .000179/.001786 | .01574/.08019 | 1.75375/10.52248 | .05681/.16397 | .86991/3.70821 | 2.99916/14.83283 | 1.73983/7.41641 | 48/8 |

Dominant costs (estimated): DRAM reads for 100,000 documents use 0.195–0.782 J, or 47–62% of total energy. Chip MACs cannot reduce the bytes read from the same compressed index. MACs use 0.100 J, or 8–24% of the total (9–24% with scaling and sums). For low-cost flash, the 0.291 J host term exceeds the 0.195 J read term. Reads are the largest cost for high-cost flash. The external transfers rise to 3.518 J when flash is staged through DRAM.

At 100,000 documents and a sustained 2 W limit (assumed), DRAM uses 32–96 lanes and reaches 159,000–482,000 documents/s (estimated). Both cost endpoints hit the sustained-power limit. Low-cost DRAM's bandwidth-only lower bound is 0.191 seconds (rough). Direct flash uses 16–48 lanes and reaches 53,200–172,000 documents/s (estimated). Both endpoints hit the flash bandwidth limit. The staged flash path uses 8–48 lanes and reaches 40,300–172,000 documents/s (estimated). Flash bandwidth limits the low-cost case, and sustained power limits the high-cost one. A lane has 16 parallel s8 multipliers (assumed).

## Assumptions and omissions

- Favor the chip: assume ideal bank scheduling that accounts for document lengths, enough physical ports for the resident query, overlap between device transfers and compute, uniform sequential accesses, one-cycle issue for score post-processing, a 4 ns period, and 0.5 W for a low-activity host. Direct flash and its nominal 4.2 GB/s peak are optimistic bounds. Alignment, external DRAM refresh and interface differences, the full SSD power rail, full-design routing, clock, control and buffer leakage, area, and peak power are open.
- Disfavor the chip: 1.32 pJ per 8×8 MAC is a gscl45nm synthesis estimate from another design. It includes bias and requantization that this dot product does not need. Score scaling is also counted separately. Top-10 selection counts 10 comparisons and updates per document, and the maximum state is charged for an update on each comparison. Charging total chip idle and leakage gives the same gate result. The high external-cost endpoints do not come from joint measurement on one device.
- Comparison boundary: off-package DRAM and flash are estimated for both sides. Whether memory energy partly overlaps with controller energy inside the package is open. Reusing 17.51 W for the CPU floor is also rough. There is no full transfer accounting yet for a comparison with the same compressed-index bytes.
- Scores and quality: the algorithm follows the scaling order of the first gate's INT8 CPU path. Converting the f32 query to s8, encoding, building the index, and fixed OS costs are outside the common search boundary. Ranking with s8 queries, score ties, approximate scales and accumulator width, and bit-level comparison of an s8 chip with existing scores are open. Passing the energy gate against the initial NumPy measurement does not establish equivalent quality for the circuit.
