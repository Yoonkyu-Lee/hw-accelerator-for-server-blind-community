# Prior accelerator research

Survey date 2026-11-29. Task 3. Labels: **paper figure** (original PDF read), **abstract level** (abstract or search summary only), **checked in repository**, **secondary source**, **rough**, **transcribed** (inferred from scattered tables). Missing items say "not found."

## 0. First answer to the central question

**No accelerator designed for "scoring hundreds to thousands of short texts for the same query in a batch" was found here.** There are many transformer-inference and vector-search accelerators. Search did not find a chip targeting reranking that joins the two to reread a candidate pool. Reranking is treated as a software problem on general NPUs or GPUs (PRISM, section 3). This might be a gap favorable to us, or nobody may have built one for lack of demand. This survey cannot distinguish them.

**What a general NPU wastes in this pattern**: the only supported waste is static-shape padding (magnitude not measured). The rest (repeated weight reads, repeated query-side work, no candidate pruning) are **already addressed in software, disappear with large batches, or require changing the model** (section 4). Section 5 lists possible chip differentiators only as candidates.

## 1. Transformer inference accelerators (edge ASICs)

| Name (publication) | Accelerated work | Process, area, power, throughput | Baseline and gain | RTL |
|---|---|---|---|---|
| **EdgeBERT** (MICRO 2021, [arXiv 2011.14203](https://arxiv.org/abs/2011.14203)) | BERT-like inference for one sentence. **Sentence-level early exit** (entropy predicts exit layer), **DVFS**, adaptive attention span, pruning, floating-point quantization. Shared weights in eNVM | **12 nm, placed-and-routed design 1.4 mm², average 86 mW** (energy-optimal MAC vector n=16, paper figure). Latency target 50 ms | Energy **7 times** lower than unoptimized inference, 2.5 times lower than latency-oblivious early exit, **53 times** lower than Jetson TX2 mobile GPU (paper figure) | SystemC (MatchLib, HLSLibs) → Catapult HLS generates Verilog. [harvard-acc/EdgeBERT](https://github.com/harvard-acc/EdgeBERT) (Python, license marked NOASSERTION, 2024-03). **Could not confirm RTL in repository** |
| **SpAtten** (HPCA 2021, [arXiv 2012.09852](https://arxiv.org/abs/2012.09852)) | **Cascaded token and head pruning across attention layers**, progressive quantization | TSMC 40 nm (secondary source). Area and power not read | Energy 1.4 times lower than A3, 3.2 times MNNFast, 1,193 times TITAN Xp GPU, 4,059 times Xeon CPU (abstract level) | [mit-han-lab/spatten](https://github.com/mit-han-lab/spatten) Scala (Chisel), **MIT** (checked in repository) |
| **Sanger** (MICRO 2021) | Dynamic sparse attention, reconfigurable array | Not read | Not read | Chisel converted to Verilog (secondary source). Repository not confirmed |
| **ESACT** ([arXiv 2512.02403](https://arxiv.org/abs/2512.02403), 2025) | Predicts sparsity from local similarity to reduce operations | End-to-end **3.27 TOPS/W** | 51.7% fewer operations with under 1% accuracy loss (26 benchmarks). Attention-level energy efficiency 2.95 times SpAtten, 2.26 times Sanger (abstract level) | Not found |
| **NVDLA**, **Gemmini** | General deep-learning accelerators. **Open RTL** (NVDLA Verilog, Gemmini Chisel) | - | Candidates for general NPU comparison model | [nvdla/hw](https://github.com/nvdla/hw) (Verilog, license marked NOASSERTION), [ucb-bar/gemmini](https://github.com/ucb-bar/gemmini) (Scala, NOASSERTION). Licenses inside files not read |

- **Observation**: EdgeBERT solves **sentence-level early layer exit** using chip control and voltage. Its shape resembles our **candidate-level early exit** for reranking (3.2). But EdgeBERT handles **one sentence at a time**, not **batches of thousands of candidates for the same query**. A BERT-class design at 86 mW supports the **power budget** (caution: model size and per-pair time were not read).
- **Why sparse-attention methods (SpAtten, Sanger, ESACT) may not fit**: they assume redundant tokens in long contexts. PRISM says reranking inputs are **short and dense, leaving little benefit from token sparsity** (statement, not paper figure).
- **Old baselines**: these compare with TITAN Xp, Xeon, A3, Jetson TX2, not 2026 phone/tablet NPUs (tens of TOPS). Figures such as "1,000 times" are not the same against today's baselines (my reading).

## 2. Vector-search and near-storage accelerators

| Name (publication) | Accelerated work | Process, area, power | Baseline and gain | RTL |
|---|---|---|---|---|
| **ANNA** (HPCA 2022, [paper](https://yjyjlee.github.io/assets/pdf/hpca22_anna.pdf)) | Product-quantization (PQ) approximate nearest-neighbor search (Faiss and ScaNN compatible). Data reuse | **TSMC 40 nm, 1 GHz**, implemented in Chisel and verified with VCS. One accelerator **17.51 mm²**, 12 together **210.12 mm²**, peak power about 64.8 W for 12 (transcribed from scattered table). Server class | Against CPU and GPU (V100), throughput **2.3–61.6 times**, latency **4.3–82.1 times**, energy **orders of magnitude** (paper figure) | Repository not found |
| **Falcon** (PVLDB 2025, [paper](https://www.vldb.org/pvldb/vol18/p3797-jiang.pdf)) | Graph vector search (HNSW etc.), delayed synchronous traversal, on-chip Bloom filter tracks traversal state | FPGA prototype | Abstract level | Not confirmed |
| **NDSearch** (ISCA 2024, [arXiv 2312.03141](https://arxiv.org/abs/2312.03141)) | Graph-traversal ANN **inside SmartSSD**. Two-stage scheduling, speculative search, new graph format | SmartSSD (FPGA + SSD) | Throughput **31.7 times CPU**, 14.6 GPU, 7.4 SmartSSD-only design, 2.9 DeepStore. Energy efficiency **tens of times** CPU/GPU (abstract level) | Not confirmed |
| **Proxima** ([arXiv 2312.04257](https://arxiv.org/abs/2312.04257)) | Graph ANN near 3D NAND flash | - | Throughput and energy **at least single-digit multiples** over CPU/GPU (abstract level) | Not confirmed |
| **REIS** (ISCA 2025, [arXiv 2506.16444](https://arxiv.org/abs/2506.16444)) | RAG retrieval **inside SSD**. Claims to use existing SSD resources without extra hardware. IVF adapted for storage | - | Mean retrieval performance **13 times**, energy efficiency **55 times** server system (abstract level) | Not confirmed |
| **Chameleon** (PVLDB 2024, [arXiv 2310.09949](https://arxiv.org/abs/2310.09949)) | Heterogeneous distributed RAG: **FPGA near-memory retriever** with quantized vectors in DRAM and GPU language model | FPGA | Up to **23.72 times** faster and **26.2 times** energy improvement over CPU and CPU-GPU vector retrieval (abstract level) | Not confirmed |
| **IKS** (ASPLOS 2025) | Exact nearest-neighbor search near CXL memory | - | **18–52 times** Sapphire Rapids on-chip accelerator on 512 GB vector DB (versions differ: 13.4–27.9 times also reported; choose which version to use) | Not confirmed |
| **Small edge RAG** | **DIRC-RAG** ([arXiv 2510.25278](https://arxiv.org/abs/2510.25278), digital compute in ReRAM), **wearable RAG retriever** ([arXiv 2510.27107](https://arxiv.org/abs/2510.27107), INT4 approximate first stage + INT8 precise second stage, off-chip DRAM access bottleneck), **RoCR** ([arXiv 2405.04700](https://arxiv.org/abs/2405.04700), compute in memory) | - | Figures not read | Not confirmed |
| **EdgeRAG** ([arXiv 2412.21023](https://arxiv.org/abs/2412.21023)) | **Software**: prunes embeddings within clusters and generates them online to overcome memory limits | - | - | - |

- **Common feature**: all accelerate **vector retrieval (index scan, first stage)**. Bottlenecks are memory bandwidth and irregular access. None accelerates **reranking (deep reading of pairs)**.
- **Near storage (NDSearch, REIS, Proxima)**: a solution when the library exceeds RAM. A vector index for one million tablet documents is hundreds of MB to several GB (rough: 768-dimensional INT8 is 768 bytes each, about 0.77 GB for one million). Thus **at this scale the index fits in DRAM**. This family gains more when the library exceeds DRAM (billions of items) (my reading).
- **ColBERT MaxSim accelerators**: no ASIC or FPGA found, only GPU kernels. FLASH-MaxSim up to 3.9 times on A100; TileMaxSim reports naive code uses 5–18% of HBM bandwidth (abstract level, software).

## 3. Accelerators for reranking and retrieval augmentation

### 3.1 What exists
- Chameleon and REIS above accelerate **RAG retrieval**; reranker and language model are on GPU or outside the SSD.
- **On-device RAG benchmark**: first end-to-end pipeline running embeddings, cross-encoder reranking, and LLM generation on one Snapdragon X Elite NPU. Reranker **fixed on NPU due to an OpenCL backend batch-scoring defect**. Authors call NPU the only viable on-chip accelerator for this class ([arXiv 2606.11257](https://arxiv.org/abs/2606.11257), paper figure, 2026-06).
- **No dedicated reranking chip found.**

### 3.2 PRISM (EuroSys 2026): software solution for this pattern
- Problem: reranking inputs are short and information dense; independent forward pass per candidate; latency linear in candidates; peak memory proportional to candidates in batch. Decoding optimizations (KV cache, speculative decoding) **do not fit prefill-heavy reranking**, token sparsity gives no gain, and compression and early exit **require retraining** (statements).
- Solution: **put candidates in one large batch (monolithic forwarding), cluster score distributions per layer, and confirm or discard candidates whose rank has stabilized**. Stream layer weights from SSD overlapping computation (at most two layers in memory). No training.
- Result: **up to 89.2% less latency and 91.3% less peak memory** (Apple M2 and RTX 5070 Laptop, 0.6B–8B rerankers, paper figure). Latency down 11.6–51.0% in three applications.
- **Key observation**: uses **sequence-level sparsity** when rank stabilizes midway through layers. This is a **structure hardware control could target**, but **software already does it**, so further chip benefit is a separate question.

## 4. Waste in general neural devices for this pattern (evidence status)

| Possible waste | Evidence | Magnitude | Solved by software or model change? | Chip's share |
|---|---|---|---|---|
| **Padding to static shape** (filling short inputs) | **Yes**: Intel NPU static models only; Qualcomm precompiles static graphs ([arXiv 2412.11053](https://arxiv.org/abs/2412.11053), arXiv 2606.11257). Apple ANE unconfirmed | **Not measured.** Depends on length distribution and padding policy; measure | Precompile several length-specific graphs (more memory), sort candidates by length | Datapath accepting variable-length inputs directly |
| **Repeated weight reads** | PRISM says existing systems split inputs into batches because of memory | **Small (rough)**: 6-layer MiniLM INT8 weights about 10.6 MB. One pass over 1,000 candidates reads 10.6 MB once for about 6 TFLOP; arithmetic intensity is very high, **compute-bound**. Same for 0.6B (about 600 MB INT8) with large batches | Large batches and layerwise streaming (PRISM) | Small model weights can reside on chip. Gain when **few candidates** (K tens or fewer) and **streaming a large model from DRAM** |
| **Repeated query-side computation** | Cross-encoder mixes query tokens with candidate from first layer; hard to share (requires PreTTR-like model change) | Query is short (a few to tens of tokens), small share of pair (rough) | **Requires model change** (training) | Model's job, not chip's |
| **No candidate pruning** (compute even settled candidates to final layer) | PRISM shows existence and size (up to 89.2% latency). **Not found whether it works on NPU** (PRISM measured M2 and RTX 5070) | Large (software figure) | **Already solved** (PRISM, no training) | **Need to check whether static NPU graphs prevent dynamic control reducing candidates each layer** (my unsupported estimate) |
| **Compute inputs to score precision** | PRISM: only relative order needed | Same as pruning above | Same | Same |

**Reading**: an **execution method** with large batches and intermediate pruning already greatly reduces this waste in software. Static-shape padding has not been measured, and **whether pruning works on static-graph NPUs** is the nearest question deciding whether the chip can differentiate. Currently confirmed waste is weak.

## 5. Candidate chip differentiators (kept in order of weak evidence)

1. **Candidate-pool scorer**: fix query and stream hundreds to thousands of candidates, with hardware control reading scores and reducing candidates each layer. Basis: PRISM sequence sparsity, EdgeBERT sentence-level early exit. Weakness: PRISM already does this in software. Whether dynamic control constraints on NPU are a real barrier is unmeasured.
2. **Read document representations from storage and compute upper layers only (PreTTR)**: precompute and store lower-layer representations of received texts, compute only upper layers at query time. 42 times (reranking stage, paper figure). Weakness: model must be modified and trained, storage rises (95–97.5% compression), recompute when library changes. REIS and NDSearch provide precedent for computing while reading storage.
3. **Power**: existence of 86 mW BERT-class accelerator (EdgeBERT, 12 nm). Model size and per-pair time were not read; baseline Jetson TX2 is old.

## 6. Evidence unfavorable to us

1. **Lack of prior design for discovery does not establish a case.** We did not distinguish why none was built, including lack of demand.
2. **Prior baselines are old** (TITAN Xp, Jetson TX2, Xeon). Gains versus today's phone/tablet NPUs differ.
3. **Software already reduced reranking waste** (PRISM, up to 89.2%), leaving less for a chip.
4. **No prior work showed throughput-per-watt advantage over general NPUs.** X Elite RAG compared NPU only against CPU and GPU; energy savings came from shorter time (system power almost equal).
5. **Sparse attention does not fit** short, dense inputs.
6. **Little open RTL**: confirmed SpAtten (Scala, MIT), NVDLA (Verilog), Gemmini (Scala). EdgeBERT generates Verilog with HLS; RTL in repository unconfirmed. Repositories for ANNA, Falcon, NDSearch, REIS not found. **NVDLA and Gemmini are about the only candidates for synthesis with the same tools**, and both are general-purpose, not reranking.

## 7. Not found
- Dedicated reranking hardware, MaxSim ASIC, chip for scoring batches of short texts.
- EdgeBERT per-pair time, throughput, model size; SpAtten and Sanger area and power.
- RTL repositories for ANNA, Falcon, NDSearch, REIS, Chameleon.
- Apple ANE input-shape constraints.
- Dynamic candidate pruning on a static-graph NPU.
