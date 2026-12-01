# The big picture: reducing energy per useful result by more than an order of magnitude

Survey date: 2026-11-29. Labels: **paper figure** (I read the PDF text or table), **abstract only** (abstract, model card, or search summary), **secondary source**, **my calculation** (averaged or divided figures from a paper's table), **rough** (calculation with stated assumptions), **from memory** (unverified), and **not found**. Nothing was run on this laptop.

## 0. Read this first (conclusions)

1. **Savings above tenfold come from the first and second factors, rather than the low-level circuitry in the third.** A swap to public models alone can cut operations per pair by 3.7–5 times (rough). The number of pairs read can fall by 1.5–3.3 times, and input length by 2 times. These three gains multiply without retraining. The combined rough estimate is about 30 times in the optimistic case and 4 times in the pessimistic case. The circuit changes (4-bit weights, value reuse, and bit sparsity) give about 4 times in the optimistic case and 1.5 times in the pessimistic case.
2. **The most striking result:** the published 70M reranker `mxbai-rerank-xsmall` (about 22M weights within the layers, from memory) **averages 50.27 across 8 BEIR datasets, within 1.1 points of monoT5-3B (51.36)** (my average of a paper table). A much cheaper model than our current 150M, 22-layer model reaches the same range of quality. By comparison, the MiniLM-L6-class model we measured is near or below BM25 (43.42). **A small model's quality depends on how it was trained.**
3. **Most reported breakthroughs apply under narrow conditions** (section 6). BitNet's 71.4-fold figure is an arithmetic energy estimate, and there is no encoder model. MADDNESS and LUT-NN require retraining. In-memory chips' 26–39 TOPS/W are macro figures. Measuring the whole system can bring that down by nearly an order of magnitude.

## 1. Baseline and the three factors

- **Our workload:** 100 candidates, 29.7 GMAC per pair (256 tokens, orchestrator figure). That is **2.97 TMAC** per query. Compute at 1.04–1.4 pJ/MAC takes **about 3.1–4.2 J** (excludes memory and DRAM). Adding memory increases the figure by 2–8 times depending on reuse (`survey-3-memory.md`).
- The product to reduce is (number of pairs read K) × (operations per pair C) × (energy per operation E).

## 2. Factor 2: Operations per pair C

### 2.1 Match quality with a smaller model (public models, without retraining)

Mean nDCG@10 on 8 BEIR datasets (Covid, NFCorpus, Touché, DBPedia, SciFact, Signal, News, Robust04). **I averaged** the table in [How Good are LLM-based Rerankers? (arXiv 2508.16757)](https://arxiv.org/abs/2508.16757) (reranking BM25's top 100, paper figures). BM25 scores 43.42 ([RankGPT, Table 1](https://arxiv.org/abs/2304.09542)).

| Model | Parameters | BEIR-8 mean | Versus BM25 | Operations per pair (256 tokens, rough) | Label |
|---|---|---|---|---|---|
| monoT5 | 3B | **51.36** | +7.9 | About 1,500 GMAC (2×3B/2×256) | Paper figure |
| mxbai-rerank-large | 435M (from memory) | 52.67 | +9.2 | Not found | My calculation |
| mxbai-rerank-base | 184M | 50.81 | +7.4 | About 22 GMAC (DeBERTa-v3-base 12×768, from memory) | My calculation |
| **mxbai-rerank-xsmall** | **70.8M** | **50.27** | **+6.8** | **About 6–8 GMAC** (DeBERTa-v3-xsmall 12×384, about 22M within layers from memory. Including relative positions puts it near the upper end) | My calculation |
| monoT5 | 220M | 48.41 | +5.0 | About 22 GMAC (rough) | My calculation |
| jina-reranker-v1-tiny / turbo | 33M / 38M | 47.87 / 47.22 | +4.4 / +3.8 | Layer counts **unverified** | My calculation. Manufacturer cards give 48.54 / 49.60 on 17 BEIR datasets |
| FlashRank MiniLM (likely L-12, name is split in the table) | 33M | 46.41 | +3.0 | About 6 GMAC | My calculation |
| bge-reranker-base | 278M | 44.48 | +1.1 | About 22 GMAC | My calculation (low on Covid at 67.5 and Robust04 at 42.9) |
| FlashRank TinyBERT (L-2) | About 4M (from memory) | 42.24 | **−1.2 (below BM25)** | About 0.4 GMAC | My calculation |
| Our current model | About 150M, 22 layers | Absent from this table | - | **29.7 GMAC** | Orchestrator figure |
| ColBERT v2 (late interaction) | 110M | 46.85 | +3.4 | About 1 MMAC per pair for MaxSim alone (32 query tokens × 256 document tokens × 128 dimensions). Document encoding is done in advance | My calculation |

- Another result in the same paper. **For roughly the same 7–8 point gain over BM25, compute differs by about 250 times (monoT5-3B versus xsmall).** Model choice has the largest effect on compute.
- **Rankings change by dataset.** bge-reranker-base scores 67.5 on Covid (+8 versus BM25 at 59.5) and 42.9 on Robust04 (+2.2 versus BM25 at 40.7). jina turbo scores 42.8 on News and 44.2 on Robust04. We need separate measurements on our datasets (SciFact and others).
- **Different baselines.** The mixedbread cards give 43.9 for xsmall, 46.9 for base, and 48.8 for large on 11 BEIR datasets. In the other paper above, the same xsmall model averages 50.27 on 8 datasets. **The dataset sets differ, so the figures differ. Use only the relative order of the models.**

### 2.2 Ways to reduce tokens

| Method | Reported factor and baseline | Quality loss | Retraining | Silicon and fit for us | Source and label |
|---|---|---|---|---|---|
| **Input truncation** (256 → 128 tokens) | About 1.8–2 times less compute (within-layer weight operations scale linearly with length, attention scales quadratically) | Depends on whether the start of the document holds the evidence. **Measurement needed** | None | Fits our workload (short documents) | My calculation (rough) |
| PoWER-BERT (progressively removes token vectors) | Up to **4.5 times** on GLUE (K80 GPU, batch 128, wall clock), 6.8 times with ALBERT, less than 1% loss | Less than 1% | **Required** (learns how much to remove) | GPU timings. PRISM says reranking inputs are short and dense, leaving little gain from token sparsity | [arXiv 2001.08950](https://arxiv.org/abs/2001.08950) (abstract only) |
| LTP, ToMe (token pruning and merging) | **Not found** (search gave no figures) | - | - | - | Not found |

### 2.3 Exit layers early or drop candidates between layers

| Method | Reported gain | Quality loss | Retraining | Fit for our workload | Source and label |
|---|---|---|---|---|---|
| DeeBERT | About **40%** less inference time (1.7 times) | Small | Required (exit classifiers) | Built for classification, so it does not transfer directly to scoring | [ACL 2020](https://arxiv.org/abs/2004.12993) (abstract only) |
| PABEE | 2.0 times with ALBERT (secondary summary) | - | Required | Same | Secondary source |
| FastBERT | **Unverified** (“1–12 times” from memory) | - | - | - | Unverified |
| EdgeBERT | 7 times lower energy than inference without early exit | About 1% | Required | Works per sentence. Our workload uses candidate batches | [arXiv 2011.14203](https://arxiv.org/abs/2011.14203) |
| **Dropping candidates between layers (PRISM)** | Latency improvement up to 89.2% | Preserves precision | None | **Closed on our 6-layer model** (Decision 79: saving over 40% leaves only 6.6 of the top 10 in common). Gains from a deep model did not transfer to the small one | [arXiv 2510.15620](https://arxiv.org/abs/2510.15620) |
| Cascade Transformer | **37%** less compute with nearly unchanged accuracy (two answer-sentence selection datasets) | Almost none | Required | Drops candidates between layers. Closest prior work for us | [ACL 2020, arXiv 2005.02534](https://arxiv.org/abs/2005.02534) (abstract) |

### 2.4 Precompute work on the document side

| Method | Reported gain | Quality | Retraining | Fit for our workload | Source |
|---|---|---|---|---|---|
| **Late interaction (ColBERT v2)** | About 1 MMAC per pair, **a few thousandths of cross-encoder compute or less** (my calculation). BEIR-8 mean quality 46.85 | **−3.4 points** versus xsmall (50.27), +3.4 versus BM25 | Public weights available, no retraining to adopt them | **Storage:** 256 tokens × 128 dimensions × 1 byte = about 32 KB per document (8 bits), or about 4 KB with 2-bit residual compression (PLAID, rough). For 100,000 documents, 0.4–3.2 GB | BEIR (ColBERT +2.5%, 9 of 18), table above, [PLAID](https://arxiv.org/abs/2205.09707) |
| PreTTR (precompute lower layers on the document side) | Up to **42 times** in reranking, storage compression 95–97.5% | Similar P@20 | **Required** (changes the model with an attention mask and trains it) | No public model to use | [arXiv 2004.14255](https://arxiv.org/abs/2004.14255) (abstract only) |

### 2.5 Replace multiplication with lookup

| Method | Reported gain | Quality | Retraining | Reports on transformers | Source |
|---|---|---|---|---|---|
| **MADDNESS** (“multiplying matrices without multiplying”) | Up to 10 times better speed-quality trade-off than prior approximate matrix multiplication, and “often 100 times” faster than exact multiplication (secondary summary) | Close to exact for general matrices. A separate study reports **a large drop in neural inference accuracy** (“Look-ups are not (yet) all you need”) | Offline, assuming weights are known | **No transformer report found** | [arXiv 2106.10860](https://arxiv.org/abs/2106.10860), [arXiv 2207.05808](https://arxiv.org/abs/2207.05808) |
| **Stella Nera** (MADDNESS accelerator) | **161 TOp/s/W at 0.55 V**, 25 times an existing matrix multiplication accelerator (abstract). CIFAR-10 accuracy 92.5% | Recovered by fine-tuning | Required (differentiable approximation) | CNN (CIFAR-10) only | [arXiv 2311.10207](https://arxiv.org/abs/2311.10207) (abstract only) |
| **LUT-NN** (MobiCom 2023) | **Up to 16 times** fewer FLOPs, 7 times smaller model, up to 6.8 times less latency, and 41.7% less power (final abstract). BERT latency up to 7 times lower and size 7 times smaller (v1 abstract) | Claims similar to original (v1 gives less than 5% difference) | **Required** (learns centroids) | Includes BERT on GLUE | [arXiv 2302.03213](https://arxiv.org/abs/2302.03213) (abstract only) |

## 3. Factor 3: Energy per operation E

| Method | Reported gain and baseline | Quality | Retraining | Silicon or estimate | Fit for our workload | Source and label |
|---|---|---|---|---|---|---|
| **4-bit weights + 8-bit activations** (per-vector scaling, VS-Quant) | **26% less area** versus an 8-bit baseline. Both at 4 bits save 24% energy (ResNet50). **Near original accuracy** on SQuAD for BERT-base and large | Almost no loss (W4A8) | **None** (“without requiring retraining”) | Estimate for accelerator design variants | **Fits** (quantize an existing public model) | [MLSys 2021, arXiv 2102.04503](https://arxiv.org/abs/2102.04503) (abstract only) |
| NVIDIA 5 nm prototype | 4 bits, **1,711 BERT inferences/s/W** (0.58 mJ/inference), 0.7% accuracy loss. Benchmark layer 95.6 TOPS/W at 0.46 V, 38.7 TOPS/W at nominal voltage | 0.7% loss | Possible fine-tuning (absent from abstract) | **Prototype silicon** | Abstract gives neither BERT size nor inputs | [VLSI 2022](https://research.nvidia.com/publication/2022-06_17-956-topsw-deep-learning-inference-accelerator-vector-scaled-4-bit) (paper figures) |
| Bit-serial computation with time proportional to precision (**Stripes**) | **1.30–4.51 times** DaDianNao's performance, with energy gains too | None (precision set per layer) | Precision study required | Simulation | 16-bit baseline. Gains are smaller with an 8-bit baseline | [Stripes](https://people.ece.ubc.ca/aamodt/papers/stripes-final.pdf) (abstract only) |
| **Skipping zero bits (Bit-Pragmatic)** | **2.6–3.1 times** performance (arXiv version), **1.48 times** energy improvement, and 1.35 times area versus DaDianNao. MICRO version gives 4.31 times performance, 1.70 times energy improvement, and 1.68 times area. **Reports gains even at 8 bits.** The paper gives up to 12.7% essential bits at 16-bit fixed point and up to 38.4% at 8-bit quantization | None | None | Simulation and synthesis | 8-bit values average about 3 essential bits, for a **theoretical upper bound of about 2.6 times** | [arXiv 1610.06920](https://arxiv.org/abs/1610.06920) (read the paper text) |
| **Laconic** (only essential bits in activations and weights) | Versus the baseline (2K weight lanes), 128 lanes give **2.3 times** faster and **2.13 times** better energy. 1K lanes give 15.4 times and 1.95 times (mainly convolutions) | None | None | Synthesis | Different baseline. Cannot compare directly with our 8-bit baseline | [arXiv 1805.04513](https://arxiv.org/abs/1805.04513) (part of paper text) |
| **Bit Fusion** (bit-level composition) | **3.9 times** performance and **5.1 times** energy efficiency versus Eyeriss (same area, clock, and process). 2.6 and 3.9 times versus Stripes (45 nm) | Depends on precision | Precision study | Simulation and synthesis | 16-bit Eyeriss baseline. Gains are smaller for us, already at 8 bits | [arXiv 1712.01507](https://arxiv.org/abs/1712.01507) (search summary) |
| **In-memory computation (digital SRAM, 8 bits)** | **26.1 TOPS/W** (28 nm FD-SOI, CIMple, 0.85 V), **34.1 TOPS/W** (65 nm attention score macro, 1.24 mW), **38.9 TOPS/W** (8-bit CIMFormer, A-SSCC 2023), and 4.84–19.36 TOPS/W for eDRAM DPIM (BERT-large INT8) | 8-bit accuracy | None | Estimated after synthesis and some silicon (could not read which) | **Macro figures.** For a complete system (weight loading and peripherals), the UCSD analog hybrid gives **14.8 for the core and 1.65 TOPS/W for the full system**, a factor of 9 | [arXiv 2511.12152](https://arxiv.org/abs/2511.12152), [arXiv 2604.15944](https://arxiv.org/abs/2604.15944), [arXiv 2409.04940](https://arxiv.org/abs/2409.04940) (abstract only) |
| **Ternary weights (BitNet b1.58)** | **71.4 times** lower arithmetic energy (matrix multiplication, LLaMA baseline, estimated). bitnet.cpp CPU measurements show **71.9–82.2% energy savings** (3.6–5.6 times). 2B4T model estimate of 0.028 J/token versus 0.186–0.258 J for the FP baseline | Claims parity with same-size LLMs starting at 3B | **Trains from scratch** | Estimates and CPU measurements | **No ternary encoder or reranker model found.** Public models are LLMs | [BitNet b1.58 2B4T, arXiv 2504.12285](https://arxiv.org/abs/2504.12285) (search summary) |
| Ternary LLM accelerator | TENET ASIC uses **21.1 times** less energy than A100. TerEffic FPGA uses 8 times less | LLM | Ternary model | Simulation and FPGA | **Decode is memory-bound. Our encoder is compute-bound.** A100 is a weak baseline for batch-1 decoding | [TENET, arXiv 2509.13765](https://arxiv.org/abs/2509.13765), [TerEffic, arXiv 2502.16473](https://arxiv.org/abs/2502.16473) (abstract only) |
| Approximate multipliers, logarithmic number systems | Mitchell multiplier saves 27–88% energy versus an exact 32-bit multiplier. AlexNet performance loss 0.2–1% | Small | Optional | Synthesis | 8-bit multipliers are already small, with less than a 2-fold gain (rough) | [Survey arXiv 2203.08737](https://arxiv.org/abs/2203.08737) (abstract only) |
| Near-threshold voltage | **Not found** (search gave no figures). From memory, energy falls severalfold and speed falls 5–10 times | - | - | - | Unverified | Not found |

## 4. Factor 1: Number of pairs to read K

| Approach | Reported result | Quality | Fit for our workload | Source |
|---|---|---|---|---|
| Multiple stages (cheap → deep) | Cascade Transformer cuts compute by **37%** (answer-sentence selection) | Nearly unchanged | Fits (drops candidates between layers) | [arXiv 2005.02534](https://arxiv.org/abs/2005.02534) |
| **Better first stage (learned sparse retrieval)** | SPLADE v2 averages **0.470 on BEIR, about 4.1 points above BM25**, and SPLADE-v3 gives 51.7. The v3 authors say reranking **only the top 50** is a good trade-off. One domain evaluation found −0.012 versus BM25 | Depends on dataset | Fits (reduce K from 100 to 50 or 30). Could also use our embedding and BM25 hybrid | [SPLADE-v3, arXiv 2403.06789](https://arxiv.org/abs/2403.06789) (search summary) |
| Diminishing returns with depth | Elastic reports 90% of the effect at around 100 pairs on average (BM25 first stage). A stronger first stage needs fewer | - | **Reducing K is the safe direction** | [Elastic](https://www.elastic.co/search-labs/blog/elastic-semantic-reranker-part-3) |
| Hybrid first-stage recall at K=10/30/50 | **No direct numbers found** | - | Needs measurement | Not found |

## 5. Three combinations and rough gains

The baseline is our current design (150M, 22 layers, 256 tokens, K=100, 8 bits, and compute at 1.04 pJ/MAC). **Separate factors multiply. Improvements within a factor overlap.** For example, moving to a small model at the same time as adding early exits leaves less to gain from early exits.

| Combination | Factors | What it does | Optimistic | Pessimistic | Overlap and assumptions | Retraining |
|---|---|---|---|---|---|---|
| **A. Match the model and input to the job** | K × C | (1) Reduce K from 100 to 30–50 (stronger first stage or a small model filters first, with the deep model on the top candidates only). (2) Reduce one pair from 29.7 GMAC to 6–8 GMAC (public small reranker, 3.7–5 times). (3) Shorten input from 256 to 128 tokens (1.8–2 times) | **About 30 times** (3.3 × 5 × 2 = 33) | **About 4 times** (1.5 × 2.5 × 1) | Stage filtering in (1) and model replacement in (2) both capture the same candidate savings. Add only about half the smaller gain to the larger one instead of multiplying them separately. **This rough estimate leaves out quality losses** (check with the experiments referred to below in section 5) | **None** (public models) |
| **B. 8-bit circuitry** | E | W4A8 (per-vector scaling, no retraining) halves multiplier size. Skip zero bits (8-bit essential bits ≤38%). Reuse values to keep memory energy below compute | **About 4 times** (W4A8 1.8 × bit skipping 2) | **About 1.5 times** (reported 24–26% savings, bit skipping 1.2) | Bit skipping theoretical limit is 2.6 times. Actual reported energy gains are 1.5–2.1 times (16-bit baseline). **Without memory reuse, these gains disappear in the total** (`survey-3-memory.md`: memory uses 2–8 times compute energy) | **None** (VS-Quant) |
| **C. Broad late-interaction filtering, then deep reading** | K × C | Filter 1,000 documents with ColBERT-style MaxSim (about 1 MMAC per pair), then run a small cross-encoder (about 6–8 GMAC) on the top 30. About 1 GMAC + 30 × 7 GMAC = about 210 GMAC per query | **About 14 times** (2,970 / 210) | **About 3 times** (document encoding, storage, and K=80 due to a 3.4-point quality loss) | **Overlaps** with A (both change K and C). Using both adds only part of A. Encode each document once (ColBERT 110M uses about 28 GMAC per 256-token document). Store 4–32 KB/document | **None** (public weights) |
| (For reference) In-memory compute | E | Multiply fixed weights inside SRAM | **About 15 times** (26–39 TOPS/W versus our 1.4–1.9 TOPS/W) | **About 3 times** (measuring the system widens the gap ninefold, from 14.8 for the core to 1.65 TOPS/W overall) | Hard to fit 22M weights (22 MB at 8 bits) on chip. The cost of reloading weights each layer returns (DRAM weights are 1–3% only when candidates are batched) | None |
| (For reference) Ternary and LUT methods | E, C | BitNet, LUT-NN, MADDNESS | Severalfold to tens of times (claims) | **No report** on transformer reranking | Requires retraining and lacks public reranking models | **Required** |

**Product of A and B:** about **120 times** optimistic (30 × 4), about **6 times** pessimistic (4 × 1.5). **Using C in place of A** gives about 56 times optimistic and about 4.5 times pessimistic. **These are rough and exclude quality loss.** Exceeding a factor of ten almost requires **combination A**. Circuits alone (B) are unlikely to reach it.

## 6. Quick estimates we can make within a few hours on this laptop with public models

Our environment has four datasets and a golden model, plus an existing 8-bit integer golden model (rank correlation 0.983 with the original).

1. **Compare small rerankers** (1–2 hours). Run mxbai-rerank-xsmall, jina tiny/turbo, MiniLM-L12, and bge-reranker-base on the same 100 candidates as the current 150M model. Put nDCG@10, relevant results found, and CPU time per pair in one table. This directly tests combination A's main assumption about quality loss.
2. **Truncate input** (1 hour). Use 256 → 128 → 64 tokens for the same model to get a quality curve.
3. **Improve the first stage** (tens of minutes). Use the existing embeddings and BM25 in a hybrid (RRF). Measure recall at K=10/30/50/100 to see if relevant documents remain when K falls.
4. **Cascade** (2–3 hours). Use xsmall to go from 100 to 30 candidates, then run the large model on the top 30. Compare total compute and quality.
5. **W4A8 post-training quantization** (2–3 hours). Change our integer golden model to 4-bit weights with per-vector scaling. Measure rank correlation and top-10 overlap. VS-Quant reports this works without retraining.
6. **Measure the share of essential bits** (a few minutes to 1 hour). Count average set bits in the golden model's 8-bit activations and weights for an upper bound on Pragmatic- and Laconic-style gains on our values. This is the cheapest check.
7. **ColBERT v2 MaxSim filtering** (3–4 hours, including document encoding). Use public weights to filter 1,000 candidates to 100. Measure recall and subsequent quality.
8. **Skip MADDNESS, LUT-NN, BitNet, and PreTTR.** They require retraining or training from scratch, taking days, and offer no public reranking models.

## 7. Caution: reported breakthroughs with narrow conditions or no reproduction

- **BitNet's 71.4 times** is a theoretical estimate of matrix-multiplication energy against LLaMA FP16. It excludes the system. CPU measurements from the same report series are 3.6–5.6 times. The public model is an LLM (2B4T), and **there is no encoder or reranker model**. The model card warns that efficiency gains require the dedicated C++ implementation (bitnet.cpp).
- **MADDNESS.** The general-matrix figure (“100 times”) is from a secondary summary. Follow-up work reports a large drop in neural inference accuracy. I found no transformer report. Stella Nera's 161 TOp/s/W is for a CIFAR-10 CNN.
- **LUT-NN.** Requires retraining to learn centroids. The wording about similar accuracy changes by version (v1 less than 5% difference, final version says it is “at a similar level”). BERT latency's 7-fold figure is from the v1 abstract.
- **PoWER-BERT's 4.5 times and DeeBERT's 40%.** These are wall-clock figures for short GLUE classification tasks. PRISM notes that reranking inputs are short and dense, which limits gains from token sparsity. Retraining is required.
- **In-memory compute TOPS/W.** These are peak macro figures (the specific 8-bit layer matters, and weight loading and peripherals are excluded). Papers in the same area show a 9-fold gap from 14.8 for the core to 1.65 TOPS/W for the system. NVIDIA's 95.6 TOPS/W is for a 4-bit benchmark layer at 0.46 V. At nominal voltage it gives 38.7 TOPS/W.
- **Bit skipping.** Figures vary by version (Pragmatic arXiv version 2.6–3.1 times, MICRO version 4.31 times). The baseline is 16-bit DaDianNao, so gains shrink against an 8-bit baseline. At 38.4% essential bits, about 3 bits are set on average even in 8-bit values, giving a theoretical limit of about 2.6 times.
- **The 8–21 times for ternary LLM accelerators.** These figures are for decoding against A100, a memory-bound workload. Our encoder workload is compute-bound, so the gains do not transfer.
- **Small reranker scores.** The manufacturer's self-evaluated card and an independent paper give different results for the same model (xsmall 43.9 versus 50.27). **They use different sets of datasets.**

## 8. What I did not find or still need to verify in the original

- Layer counts for jina tiny/turbo, backbone size for mxbai-rerank-xsmall (from memory), and BEIR scores for gte-reranker-modernbert.
- Figures for LTP, ToMe, and FastBERT. Energy gains from near-threshold voltage.
- Reports of ternary or 1-bit reranking models (encoders), or applying MADDNESS to a transformer.
- BEIR hybrid retrieval recall by candidate count K.
- Whether VS-Quant works without retraining on a reranker (cross-encoder). I verified it only for BERT on SQuAD.
- ColBERT v2 storage size in our tablet environment and the energy to encode documents.
