# A chip for late-interaction scoring (MaxSim): prior work, bottlenecks, flash reads, and the case for dedicated hardware

Survey date: 2026-11-29. Requested by the orchestrator under the assumption in Decision 108 that the chip's job might become “MaxSim between stored document token vectors and query token vectors, plus a small amount of deep reading.” Labels: **paper figure** (I read the original PDF), **manufacturer figure**, **secondary source**, **estimated** (calculation or tool model), **rough** (calculation alone, with stated assumptions), **from memory**, and **not found**. Original text read this time: the relevant passages of PLAID (arXiv 2205.09707), WARP (2501.17788), EMVB (2404.02805), ESPN (2312.05417), TileMaxSim (2606.26439), and Flash-MaxSim (2605.29517), plus the energy passages of NORmal (2610.40000) and the SSD offloading paper (2508.06978). **Could not read:** the detailed tables in the ColBERTv2 paper (I verified only the index size from another paper's table) and Samsung's UFS voltage specifications.

## 0. Conclusions first

1. **(a) This search found no prior MaxSim or ColBERT scoring hardware using ASICs, FPGAs, near-storage computing, or in-memory computing.** I used seven search formulations (section 1). The results were all GPU kernels, CPU kernels, software engines, or server SSD offloading. The closest hardware is ANNA (HPCA 2022), a product quantization (PQ) search chip. Its operations, building a table and then looking up and adding entries, have the same form as WARP or EMVB scoring. **This survey cannot tell whether the gap is an opportunity or whether nobody built it because there is no demand.**
2. **(b) The main reported bottlenecks are gathering candidate token vectors from the index and decompressing their residuals. The MaxSim multiplications themselves are smaller.** Index lookup and decompression dominate vanilla ColBERTv2 (PLAID Figure 2a, 287 ms on GPU versus 58 ms with PLAID). Even with PLAID, decompression is almost constant at 150–200 ms at k=1000 (WARP, single CPU thread). These figures **include generating candidates from millions to hundreds of millions of documents**. Our reranking starts with 100–1,000 predetermined candidates.
3. **(c) Reading 1,000 candidates in PLAID format (36 bytes per token) takes about 4 MB of page reads, 0.33–3.3 mJ (estimated using the range from three sources in section 4), and 7–16 ms (rough, based on secondary figures of 60K–140K IOPS).** MaxSim for those candidates takes 280 million multiplications, or 0.29–0.39 mJ on our chip (estimated, 1.04–1.4 pJ/MAC). **Storage reads use as much energy as compute or more.** UFS manufacturers **do not publish** energy per byte. Public figures span an order of magnitude, from 8–10 pJ/bit to 100 pJ/bit (section 4).
4. **(d) The case for dedicated hardware over vector instructions is weak. There is more evidence against the chip** (section 5). The entire MaxSim job is 10–100 times smaller than one deep-reading job (about 2.97 GMAC for one mid-size model pair). A CPU kernel already handles 1,000 candidates in a few ms. **MaxSim is best treated as an extra feature with no new hardware, using the same dot-product module plus a maximum and a sum. It is hard to justify the chip on MaxSim alone.** Pipelining decompression and lookup on the chip is a possible justification, but the evidence here is weak.

## 1. (a) No prior hardware found and the closest alternatives

**Searches performed** (all returned nothing or non-hardware results): ColBERT + FPGA/ASIC, MaxSim accelerator, in-storage/computational storage + late interaction, PIM/ReRAM/CAM + multi-vector, SmartSSD + ColBERT, mobile NPU + ColBERT, and MaxSim + near-memory. The earlier survey (`survey-3-accelerators.md`) reached the same conclusion.

| Closest example | What it is | Structure and figures | Relevance to our work |
|---|---|---|---|
| **ANNA** (HPCA 2022, read in `survey-3-accelerators.md`) | Dedicated **product quantization approximate search (Faiss, ScaNN)** chip. Builds a query-to-centroid distance table and uses codes to look up and add entries | TSMC 40 nm, 1 GHz, 17.51 mm² per chip (paper figure, transcribed from a split table), 2.3–61.6 times the throughput of CPUs and GPUs (paper figure). Server class | **WARP's implicit decompression (precompute a query-by-bucket-weight table, then look up and add using codes) and EMVB's PQ scoring use the same lookup operation** (my reading). A PQ lookup chip is the closest prior hardware for ColBERT-style scoring |
| **GPU kernels** TileMaxSim, Flash-MaxSim (2026) | Fused GPU kernels for MaxSim | **MaxSim is memory-bound in the ColBERT shape (32 query tokens)** and compute-bound for long ColPali-style queries (TileMaxSim text). Naive implementations use only 5–18% of HBM bandwidth. **Fusing PQ codes into the kernel moved 15.9 times fewer bytes but ran 3.0 times slower. The limit was 6.5×10⁹ dependent gathers** (paper text) | **Evidence for dependent gather count, rather than bytes, as the PQ lookup bottleneck** (GPU only). I estimate dedicated hardware might avoid it by keeping the table in on-chip SRAM. There is no direct evidence |
| **CPU kernel** maxsim-cpu (Mixedbread) | Rust, libxsmm, AVX2/Apple Silicon | At 1,000 candidates × 300 tokens and 32 query tokens: NumPy 50.3 ms, Numba 23.9 ms, maxsim-cpu **3.36 ms** (blog figures. It mentions only “48 cores,” so the machine conditions are unclear) | **The vector-instruction baseline is already a few ms.** This is the main counterargument in section 5 |
| **ESPN** (arXiv 2312.05417) | Moves the token embedding table for reranking **to SSD** (GPUDirect Storage, server) | 5–16 times less memory. Software prefetcher exceeded 90% hit rate, improving SSD retrieval up to 6.4 times. 3.9 times faster than mmap (paper figures) | Evidence that **reranking using stored token vectors read from SSD is already practical** on servers. The GPU computes and storage only reads |
| Server vector search accelerators | Chameleon, NDSearch, REIS, and others (`survey-3-accelerators.md`) | All do **single-vector** search | A different workload from MaxSim over sets of token vectors |
| Many vectors to one | MUVERA (NeurIPS 2024, secondary search summary) | Converts a set of token vectors to a fixed-dimensional vector for single-vector retrieval, followed by Chamfer reranking | Software, with no dedicated chip |

## 2. (b) Where time goes with compressed token vectors

| Engine | Reported time by stage | Conditions | Source |
|---|---|---|---|
| **Vanilla ColBERTv2** | **Index lookup (gather) and residual decompression dominate.** 287 ms total | MS MARCO v1, GPU (TITAN V), about 10,000–40,000 candidate documents. Per token, a roughly 4-byte centroid ID and 32-byte residual. Tens of tokens per document, up to 216 candidate documents. Index lookup uses a lot of memory bandwidth and **builds padded tensors on the fly** to handle variable lengths | PLAID Figure 2a and section 3.2 (paper figures) |
| **PLAID** | Cuts the same query to 58 ms. **Candidate generation (centroid-only scoring) and pruning** reduce how many need decompression | Same conditions | PLAID Figure 2b (paper figure). I could not read the numbers for each stage from the figure |
| **PLAID (CPU)** | Decompression is large among the 4 stages (retrieval, pruning, decompression, late interaction) | LoTTE Pooled, **one CPU thread**. At k=1000, **decompression takes about 150–200 ms of the 476 ms total**, almost constant across dataset sizes | WARP Figures 1 and 2 and section 3 (paper figures) |
| **PLAID (CPU), another measurement** | k=10: 131 ms, k=100: 180 ms, k=1000: 260 ms (MS MARCO, Xeon Gold 5318Y, AVX512, one thread). Stage shares are in a figure | | EMVB Table 1 (paper figures) |
| **EMVB** | 2.1–2.8 times faster than PLAID: 62/68/93 ms (m=16), 61/80/104 ms (m=32). **Retrieval (centroid distances and top nprobe) accounts for a substantial share**, with **top-nprobe selection** a large part. Three techniques: bit-vector prefiltering (branchless SIMD), PQ scoring, and per-document term selection | MS MARCO, same CPU. **36 bytes per token for PLAID versus 20 for PQ m=16** | EMVB Table 1 and section 4.1 (paper figures) |
| **WARP** | XTR + WARP takes 171 ms (k=1000, LoTTE Pooled, one CPU thread), 41 times faster than the XTR reference at 6,862 ms and about 3 times faster than PLAID. **Omit explicit decompression** (implicit decompression builds a query × bucket-weight table once, then looks up codes and adds). Reduces scores in two steps (maximum per token, sum per document) | | WARP abstract and section 4 (paper figures). An independent reproduction reports 16.1 times PLAID's average QPS (reproduction study 2605.00646, secondary) |

**What the results show**

- **Bottlenecks in order:** (1) memory reads to gather compressed candidate vectors, irregular due to variable lengths, (2) residual decompression, unpacking and adding, (3) centroid distances and top-n selection, which apply only to the first stage and are absent with predetermined candidates. **None of the reports identify MaxSim multiplication itself (query token × document token matrix multiplication and maximum) as a bottleneck.**
- **WARP replaces decompression with lookup without multiplication.** On a chip it would be “code → weight lookup → add,” with no multiplier (my reading). It uses different hardware from our 8-bit multiplication module.
- **Stages we do not use:** candidate generation and pruning are first-stage work. **Our MaxSim starts with 100–1,000 predetermined candidates, so it does not incur those costs. PLAID and WARP figures are not upper bounds on our job.** The part close to our job is reading and decompressing candidate vectors and running MaxSim against the query.

## 3. Token-vector size per candidate

MS MARCO v1 has 8.8M documents and 597.9M token vectors, or **about 68 per document** (PLAID table, paper figure). ColBERTv2 uses 128 dimensions.

| Storage format | Bytes per token | Per document (68 tokens) | Source |
|---|---|---|---|
| Original fp16 | 256 | 17.4 KB | Calculation |
| Original int8 | 128 | 8.7 KB | Calculation |
| **PLAID/ColBERTv2 (4 B centroid ID + 32 B of 2-bit residuals)** | **36** | **2.4 KB** | EMVB Table 1, PLAID section 3.2 (paper figures) |
| **EMVB PQ m=16** | **20** | **1.4 KB** | EMVB Table 1 (paper figure) |
| WARP 4-bit residual (centroid ID + 128×4 bits) | About 68 | About 4.6 KB | Calculated from WARP section 4 (rough, assumes same centroid ID size as PLAID) |

**Full index:** ColBERTv2 on MS MARCO is 21.6 GB, ColBERTv1 is 154 GB, and BM25 is 0.73 GB (ESPN Table 1, transcribed from the split table). **Our scale:** about 245 MB for 100,000 documents × 68 tokens × 36 B, and about 2.4 GB for 1 million (PLAID format, rough). The fp16 equivalents are 1.7 GB and 17 GB. Either format fits in tablet storage.

## 4. (c) Latency and energy to read candidates from flash

**Public figures for read energy per byte have weak evidence and differ by a factor of ten.**

| Source | Value | What the value covers | Confidence |
|---|---|---|---|
| Samsung UFS 4.0 product page and press release | **6.0 MB/s of sequential read per 1 mA** (46% better than UFS 3.1), sequential read up to 4,200 MB/s | Manufacturer figure. **No pJ figure** | Manufacturer figure |
| My conversion from the above | At an assumed 2.5 V supply (UFS VCC, **from memory**, unverified), 6.0 MB/s at 2.5 mW gives **about 0.42 nJ/B = about 52 pJ/bit**. Excludes VCCQ (around 1.2 V, from memory) | Sequential reads only | Rough (voltage assumption) |
| NORmal comparison table (arXiv 2610.40000) | The UFS 4.0/5.0 read cell **appears to say “>10 pJ/bit”** (uncertain because the table is split). The paper text's “read 8 pJ/bit, write 100 pJ/bit” is for **HBF (high-bandwidth flash)**, not UFS | Table in a concept paper, no measurement | Uncertain |
| SSD offloading paper (arXiv 2508.06978) | **102.4 pJ/bit for flash reads** (server NVMe SSD, read energy divided by page size, citing a FlashPower-based model). The same paper also lists 4.2 pJ/b for HBM reads | **Internal page reads only** | Estimated (model) |

**Working range:** **about 10–100 pJ/bit = 0.08–0.8 nJ/byte**, with 0.42 nJ/B from the manufacturer conversion as the middle value. **I did not find a definitive UFS figure.** NORmal says 4 KB read pages can cause up to 13.6 times read amplification for small reads such as a 320-byte row (paper figure). **My recollection is that iPads use NVMe-class storage rather than UFS.** Even within the tablet class this needs per-device verification.

**Reading 100 and 1,000 candidates** (68 tokens/document, rounded up to 4 KB pages, **estimated** at 0.08 / 0.42 / 0.8 nJ/B):

| Format | 100 candidates | 1,000 candidates |
|---|---|---|
| fp16, 128 dimensions (about 20 KB/document rounded to pages) | 2.05 MB, 0.16 / 0.85 / 1.64 mJ | 20.5 MB, 1.6 / 8.5 / 16.4 mJ |
| int8, 128 dimensions (12 KB/document) | 1.23 MB, 0.10 / 0.51 / 0.98 mJ | 12.3 MB, 1.0 / 5.1 / 9.8 mJ |
| **PLAID 36 B** (one page/document) | **0.41 MB, 0.03 / 0.17 / 0.33 mJ** | **4.1 MB, 0.33 / 1.7 / 3.3 mJ** |
| EMVB PQ 20 B (one page/document) | 0.41 MB, same energy | 4.1 MB, same energy (**page rounding makes 20 B and 36 B equivalent**) |
| WARP 68 B (one page/document) | 0.82 MB, 0.07 / 0.34 / 0.66 mJ | 8.2 MB, 0.66 / 3.4 / 6.6 mJ |

- **Latency (rough).** 1,000 candidates mean 1,000 random page reads. I **found no official figure** for UFS random-read IOPS. Secondary sources differ (UFS 3.0/3.1: 63–68K, UFS 4.0: 100K–140K. The 700K figure is untrustworthy). **At 60K–140K, 1,000 candidates take 7–16 ms**, and 100 take 1–2 ms. Sequential reads at 4,200 MB/s (manufacturer figure) would read 4 MB in 1 ms, but candidates are scattered. **Store a document's token vectors contiguously in one page.** Vectors that exceed 4 KB take more pages.
- **Effect of page rounding.** More compression (36 B → 20 B) **does not lower energy below one 4 KB page.** When one document's token vectors exceed 4 KB (68 tokens at more than 60 B each), the page count doubles. **Page size determines the storage format** (my reading). Packing multiple documents per page helps if nearby documents are read together as candidates.
- **MaxSim compute** (same calculation). 32 query tokens × 128 dimensions × 68 document tokens × 1,000 candidates = **278.5 million MACs**. For 100 candidates, 27.9 million MACs. At 96 dimensions these numbers are 209 million and 20.9 million. On our chip at 1.04–1.4 pJ/MAC this is **0.29–0.39 mJ** for 1,000 and **0.029–0.039 mJ** for 100 (estimated, excludes memory). **Storage reads (0.33–3.3 mJ for 1,000 in PLAID format) are 1–10 times the compute energy.**
- **CPU compute.** I **could not find a mobile CPU energy per multiplication**. Assuming 15–50 pJ/MAC (rough, weak basis, well below the 750–3,050 pJ/MAC for 45 nm-era CPUs in `survey-3-same-process.md`) gives 4.2–13.9 mJ for 1,000 candidates. **Read and compute energy are equal at about 6 pJ per multiply** (1.7 mJ / 278.5 million). I found no evidence that CPU multiplication is cheaper than this figure. CPU compute could cost more than reads, but **this is unverified**.
- **Compared with deep reading.** One pair at 2.97 GMAC for the mid-size model (estimated, orchestrator figure) uses about 3.1 mJ on our chip at 1.04 pJ/MAC. The small model at 3.0 GMAC uses about the same. **MaxSim for 1,000 candidates (279 million MACs) is about 1/10–1/100 of one deep-reading pair.**

## 5. (d) The case for dedicated hardware over processor vector instructions

**Evidence in favor (weak)**

1. **Decompression and lookup are bottlenecks** (section 2). **On GPU, dependent gathers prevented fewer bytes from reducing time** (TileMaxSim, 15.9 times fewer bytes and 3.0 times slower). A chip could avoid that bottleneck by keeping the PQ/WARP table in on-chip SRAM and looking up and adding codes without multiplication (my estimate, no direct evidence). ANNA used dedicated hardware for the same kind of operation and achieved 2.3–61.6 times CPU/GPU throughput (paper figure, server class, different workload).
2. **Avoid writing bytes from storage to DRAM and then reading them back.** The SSD offloading paper calculates 102.4 pJ/b for flash + 4.2 pJ/b for HBM writes + 4.2 pJ/b for HBM reads. The DRAM round trip is about 8% (estimated, server figures). **If UFS is at the low end (10 pJ/bit), the DRAM round trip costs almost as much as the read.** Section 4 could not determine which applies.
3. **The chip is already in the same device.** Offloading MaxSim to the CPU requires transferring token vectors between chip and CPU (my reading). Only around ten scores for the 1,000 candidates need to travel back and forth, so the cost is small.

**Evidence against (more of it)**

1. **The compute workload is too small.** MaxSim uses 279 million MACs for 1,000 candidates, 1/10–1/100 of a deep-reading pair (above). **It is hard to justify the area and design cost of dedicated hardware.** Using the same dot-product module would carry almost no cost.
2. **A CPU kernel already handles 1,000 candidates in a few ms** (maxsim-cpu at 3.36 ms, blog figure, unclear conditions). That is faster than the storage reads (7–16 ms, rough). **Storage reads are the bottleneck.**
3. **MaxSim is memory-bound** (TileMaxSim with the ColBERT shape). More arithmetic hardware will not speed it up. **The chip can reduce bytes through compression and reduce read counts. It cannot reduce the number of multiplications.**
4. **Energy shares:** 0.3–0.4 mJ on our chip and 0.33–3.3 mJ for storage reads (PLAID format). **Even making compute free would only reduce total energy by a factor within one order of magnitude.** At 6 pJ per multiply or less on the CPU, read energy overshadows chip savings.
5. **No prior hardware found** (section 1). No researcher has reported that the task was worth a chip.
6. **Format dependence.** PLAID, EMVB, and WARP compress, decompress, and look up data differently. New engines keep appearing (PLAID 2022, EMVB 2024, WARP 2025). Fixing the format in hardware risks obsolescence (my reading).
7. **Quality.** MaxSim quality on our datasets is **unmeasured** (Decision 108). We also have not measured quality loss from compression formats on our datasets.

**Overall (my judgment). Building a chip for MaxSim has weak support. Whether to run MaxSim on the chip depends on two tests. Can the deep-reading dot-product module do it at no extra cost? Can the CPU keep up with decompression and lookup?** The tests below would help decide.

## 6. Cheap tests that can decide (proposed; the orchestrator sets the pass lines)

1. **MaxSim and compression quality on our data** (already targeted by Decision 108). Compare the 36 B, 20 B, and 68 B formats on the same datasets.
2. **Measure the CPU baseline.** Use a maxsim-cpu-style kernel on this laptop or a tablet-class CPU. Measure time and energy for 100 and 1,000 candidates, 32 query tokens, and 96 or 128 dimensions. This measures the “6 pJ per multiply” boundary in section 4. **Possible within 10 minutes.**
3. **Measure storage.** Measure time for 1,000 random 4 KB reads on a tablet or UFS device. This gives measured IOPS in place of secondary figures. Energy requires a power meter, so measure latency only.
4. **Test the chip after those runs.** Estimate a decompression and lookup module only if tests 1–3 show that the CPU is slow or uses substantial energy.

## 7. What I did not find or still need to verify

- **Prior MaxSim/ColBERT hardware** (ASIC, FPGA, PIM, ReRAM, CAM, near-storage compute): not found. Broader searches with the same result could support saying none exists, but I only ran seven searches this time.
- **Read energy per byte for UFS.** No manufacturer figure in pJ found. The conversion relies on a voltage assumption (from memory).
- **Official UFS random-read IOPS and latency.** Secondary sources differ.
- **Mobile CPU energy per multiplication** (NEON/AMX, 8-bit and fp16): no figure with a sound basis found.
- **PLAID and EMVB millisecond breakdown by stage.** I could not read the numbers from the figures. Available information is limited to totals and descriptions of shares.
- **The maxsim-cpu benchmark machine specifications.** The blog only mentions 48 cores.
- Detailed ColBERTv2 compression (only part of the original read) and whether a chip such as Eyeriss could run MaxSim were outside scope.
