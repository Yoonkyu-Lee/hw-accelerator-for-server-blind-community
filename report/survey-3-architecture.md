# Prior accelerator architecture: dataflow taxonomy, actual public designs, and comparison with ours

Survey date 2026-11-29. Orchestrator's request: "We have never systematically read the architecture of prior accelerators." Labels: **paper figure** (original PDF or official documentation text read directly), **checked in repository**, **measurement** (run on this laptop, section 6), **estimate** (synthesis, tool model, or conversion of others' measurements), **rough** (calculation only), **my memory** (original not read here), **secondary source**, **not found**. Originals read here: Sze et al. tutorial (arXiv 1703.09039), Eyeriss v2 (arXiv 1807.07928), MAESTRO (arXiv 1805.02566), Gemmini (arXiv 1911.09925), A3 (arXiv 2002.10941), SpAtten (arXiv 2012.09852), EdgeBERT (arXiv 2011.14203), VS-Quant (arXiv 2102.04503), official NVDLA hardware documentation. **Originals not read**: Eyeriss v1 (ISCA 2016, JSSC), DianNao family, ELSA, DOTA, FACT, Sanger (no arXiv, could not obtain ACM version).

## 0. Conclusions first

**Question: for matrix multiplication (tokens × 768 × 768), did prior designs choose "accumulator per multiplier + broadcast" or "adder tree + reread every time"?**

1. **Neither. Most use "adder tree + one stationary operand in registers + broadcast the other."** NVDLA sums 64 products within a MAC cell, holds a weight block in the cell, and broadcasts the activation block to all 16 cells. Partial sums go to an external accumulator array (32 elements) (official NVDLA documentation, text read). A3's dot-product module has d multipliers + d-input adder tree, holds query in registers, reads one key row per cycle (paper text). SpAtten Q×K also has 512 multipliers + adder tree (query broadcast); EdgeBERT has n vector MACs with n multipliers each, **n=16 energy-optimal** (paper figure).
2. **"Accumulator per multiplier" is output-stationary**: ShiDianNao, Eyeriss PEs (partial-sum scratchpad), systolic arrays (TPU family) (Sze tutorial text). The reason is **convolution reuse patterns and PE-array utilization** (Eyeriss v2 text), not matrix-multiply energy. Two direct pieces of evidence suggest this form is unfavorable for matrix multiplication: Gemmini synthesis and our synthesis, 2.32 versus 1.04.
3. **No design chooses to reread both operands every time.** All keep one in registers. Applying this to our module makes memory most of per-multiply energy (section 4: reread 8.8 pJ/MAC, stationary + reuse 2.2 pJ/MAC; **estimate**).
4. **Our compute module (16 multipliers + adder tree + one accumulator, V=16) resembles an NVDLA MAC cell reduced from 64 to 16; VS-Quant's hardware-evaluated vector MAC is also V=16.** The form agrees with prior work. The issues are **synthesized energy per multiply** (`survey-3-same-process.md`: A3 0.22–0.24 versus ours 1.04–1.4 pJ/MAC) and **operand supply**.

**Three techniques worth bringing over, with evidence**
1. **Stationary weights + input broadcast + candidate interleaving to increase weight reuse.** NVDLA says using a weight once in FC layers drops MAC efficiency to 6.25% (idle during 16 cycles of loading weights), and multi-batch interleaves inputs onto one weight to hide it (official documentation text). Our 100 candidates are that batch (section 4's tool calculation agrees).
2. **Find maximum during computation.** A3's dot-product module finds maximum while producing dot products so the next stage (exponential) need not scan again. Exponential splits an 8-bit input into two 4-bit parts using **two 256-entry tables and one multiplier**, with one division per row (paper text). EdgeBERT replaces softmax with LogSumExp and maximum technique to **eliminate division** (paper text). Our VS-Quant-style activation scale (section 7) can find its maximum there too.
3. **Use different storage and compute widths, converting at SRAM boundary.** SpAtten stores at 4/8/12 bits in DRAM but uses fixed 12 bits on chip; converter is only MUX and shifter. DRAM accesses account for about 70% of SpAtten power (paper text). Our 4-bit weights + 8-bit compute has the same structure.

**What prior work says does not work well**
- TPU-like (pipeline register per PE): at same 256 PEs, maximum frequency 2.7 times but **area 1.8 times and power 3.0 times** NVDLA-like adder tree (Gemmini text).
- FC using each weight once: NVDLA 6.25%. Eyeriss v2 also says FC has almost no weight reuse.
- Eyeriss v1: MAC is under 5% of PE area and **only 2–9% of PE power** (Eyeriss v2 text); storage and movement make up the rest. **Looking only at MAC energy is misleading.**
- EdgeBERT: at n=32 datapath power exceeds throughput gain; n=16 is energy-optimal.
- A3 and MNNFast: **all data must be fetched from DRAM before pruning, so DRAM accesses do not fall** (SpAtten critique). A3 preprocessing amortizes only when n=320 queries use the key matrix (paper text). **Our 100 candidates are different texts, so there is no such amortization.**
- Sparse-attention families (SpAtten, Sanger, etc.) assume long contexts. Reranking inputs are short and gain is small (PRISM as described in `survey-3-accelerators.md`).

**Tables and tools we can use directly** (section 6): **AccelForge** (new tool from Accelergy-Project, MIT, installed in WSL virtual environment with `pip install accelforge`, run here), Timeloop/Accelergy (BSD-3/MIT, not installed), `timeloop-accelergy-exercises` (MIT, Eyeriss-like and Simba-like, simple OS/WS examples and gpt2, mobilebert, vision_transformer layer shapes). **We can specify our architecture in YAML and find an optimal mapping instead of deciding by logic alone.**

## 1. Dataflow taxonomy

**Four categories in Sze et al.'s tutorial (text read)**, from Eyeriss researchers:

| Flow | Stationary | Moving | Representative design | Matrix multiplication form |
|---|---|---|---|---|
| Weight stationary (WS) | Weights in PE registers | Broadcast inputs, partial sums accumulate across array | nn-X/neuFlow, NVDLA-like (my classification) | Weight tile fixed, tokens flow. More partial-sum reads/writes |
| Output stationary (OS) | Partial sums in PE registers | Inputs flow through array, weights broadcast | ShiDianNao | Accumulator per multiplier. Supply weights each time |
| No local reuse (NLR) | Nothing (all in large buffer) | All | UCLA example, **DianNao** (adder tree + dedicated partial-sum registers) | Adder tree completes accumulation in one cycle |
| Row stationary (RS) | Filter row | Reuse both input and partial sums | Eyeriss v1/v2 | For convolution. Matrix multiplication degenerates to one row |

- Sze classifies **DianNao as NLR, using a customized adder tree and dedicated partial-sum registers** (text). Multiplier/neuron counts (16×16 etc.) are **my memory**, as original not read here.
- **MAESTRO** (text read) expresses WS/OS/input stationary (IS) as directives and compares NVDLA, Eyeriss, ShiDianNao dataflows in one model. Conclusion: **optimal flow differs by layer type**; FC and GEMM reuse differs from convolution, so the same flow does not fit.
- Eyeriss v2 calls two categories close to matrix multiplication (text): **spatial accumulation array** (common in WS, parallelize output and input channels, collect partial sums across) and **temporal accumulation array** (common in OS, one PE accumulates partial sums over time). **Spatial accumulation corresponds to adder tree, temporal to accumulator per multiplier.**

## 2. Actual public designs

| Design (publication) | Multiplier group | Accumulator location | Operand supply | Softmax, normalization, division | Batch, variable length | Early exit, pruning | RTL and license |
|---|---|---|---|---|---|---|---|
| **NVDLA** (2018–) | 16 MAC cells, 64 multiplies/cell (int16) or 128 (int8), adder tree inside cell. 1024/2048 total MAC | External 32-element accumulator array (CACC); each cell sends one partial sum/cycle | 1×1×64 weight block fixed in cell, activation block broadcast to 16 cells. 512 KB convolution buffer (CBUF) | Separate SDP/PDP units (details not read) | **Multi-batch mode** interleaves inputs to hide weight-loading cycles | Winograd mode. Pruning not read | [nvdla/hw](https://github.com/nvdla/hw) Verilog, **NVIDIA Open NVDLA License v1.0** (royalty-free, terms apply), no updates after 2022-03 |
| **Gemmini** (DAC 2021) | One MAC per PE, combinational connections inside tile, **pipeline registers between tiles**. One template from TPU-like to NVDLA-like (adder tree) | In PE (WS/OS selectable); results in wider accumulator SRAM | Scratchpad (explicitly managed, banked) | Nonlinear functions in peripheral circuits (ReLU etc.) | Runtime tile-size heuristic from ONNX | - | [ucb-bar/gemmini](https://github.com/ucb-bar/gemmini) Chisel, **BSD family** (Regents copyright, checked in repository), updated 2026-11-28 |
| **Eyeriss v1** (ISCA 2016) | 168 PEs, one 16-bit MAC per PE | PE partial-sum scratchpad | Row stationary; weights/inputs/partial sums reused in PE registers | - | Batch reuses filters | Zero gating | RTL not found. (Text not read; secondary sources and Eyeriss v2 description) |
| **Eyeriss v2** (JETCAS 2019) | 12 PE clusters, hierarchical mesh NoC. Optional **SIMD 2** in PE (two weights, one input) | In PE (temporal accumulation), 20-bit partial sums | Activations and weights processed compressed as CSC; SIMD halves input SPad reads | - | **FC mode: weight unicast, activation broadcast** | Sparse skipping | RTL not found |
| **DianNao family** (ASPLOS 2014–) | (Sze: adder tree) (my memory: NFU 16×16 multipliers) | Dedicated partial-sum registers (Sze) | Dedicated non-convolution buffer | (My memory) piecewise-linear approximation table for nonlinear functions | - | Cambricon-X is sparse | RTL not found |
| **A3** (HPCA 2020) | d multipliers + d-input adder tree, one key row/cycle | No per-cycle accumulation (result in one register-file entry) | Stationary query, key and value SRAM (80 KB total) | **Exponent: input split into upper/lower 4 bits, two 256-entry tables + one multiplier. Dot-product stage finds and subtracts maximum (exponent ≤1). One 7-cycle division unit** | Key matrix shared by n queries (amortizes preprocessing) | **Candidate selection**: pick large candidates using per-column sorted values | Repository not found |
| **SpAtten** (HPCA 2021) | Q×K 512 multipliers + configurable adder tree (D<512 splits into 512/D D-input trees), Attn×V 512 multipliers | After adder tree | Key/value SRAM 196 KB each, **HBM2 16 channels, bit-width converter** (MUX + shifter) | Softmax pipeline **floating-point exponent, accumulation, division**, then requantize to fixed point | One sentence at a time. Token/head importance accumulated across layers | **Cascaded token/head pruning + progressive quantization** (fetch LSBs only when needed, only 5.9% of input needed). Top-k engine 1.0% power, 2.7% area | [mit-han-lab/spatten](https://github.com/mit-han-lab/spatten) Scala (SpinalHDL), **MIT** (checked in repository), 2024-08. 40 nm synthesis, **18.71 mm², 8.30 W** (paper figure) |
| **EdgeBERT** (MICRO 2021) | **n vector MACs (n multiplies each), n=16 energy-optimal**, FP8 inputs and weights | 32-bit fixed-point accumulation, quantize to 8-bit at end | Bitmask-compressed sparse matrices, shared embeddings in eNVM | **Softmax LogSumExp + maximum (no division), LayerNorm reformulated to avoid instability and division** (text) | One sentence at a time, 50 ms latency target | **Entropy-based layer early exit + predictor table + DVFS**, adaptive attention span | [harvard-acc/EdgeBERT](https://github.com/harvard-acc/EdgeBERT) **Apache-2.0** (LICENSE checked), `hw/` has SystemC (MatchLib), HLS, cmod. **Verilog appears absent from repository** (my reading) |
| **Sanger** (MICRO 2021) | Reconfigurable systolic array (secondary source). UMC 55 nm, 500 MHz (secondary) | Not read | Predict mask using quantized query/key to regularize sparse structure | Not read | - | Dynamic sparse attention | [hatsu3/Sanger](https://github.com/hatsu3/Sanger) **no license stated**, 2021-08, `hardware/` appears to contain Chisel (`build.sbt`, `src`) (my reading) |
| **DOTA** (ASPLOS 2022), **FACT** (ISCA 2023), **ELSA** (ISCA 2021) | **Not read.** DOTA predicts and skips weak attention using low-precision low rank (secondary); FACT predicts attention before QKV generation, mixed precision FFN (abstract level); ELSA approximate self-attention (search summary). Architectural details not read | - | - | - | - | Attention sparsity prediction | Repository not found |
| **VS-Quant PE** (MLSys 2021, based on MAGNet) | **V=16 vector MAC** (16 in design-space table), adder tree | **Accumulation collector** (in PE, outside vector MAC) | Vector + per-vector scale in same weight and activation buffer row | PPU (vector maximum, reciprocal, shifter, rounding) | - | - | Synthesis flow: Catapult HLS, Design Compiler, 16 nm class. Code not found |

**Caution**: all designs above target convolution or one attention layer. None runs a **matrix-multiply-heavy 22-layer encoder on batches of 100 candidates** as ours does (`survey-3-accelerators.md`). This table shows how designs were built, not evidence that ours is right.

## 3. More detailed answers

**Why an adder tree**, in evidence order:
1. **Gemmini synthesis** (text read): same 256 PEs synthesized TPU-like (pipeline registers) versus NVDLA-like (combinational MAC chain as adder tree), TPU-like has **2.7 times maximum frequency** but **1.8 times area, 3.0 times power** (registers). Registers per multiplier are expensive.
2. **Our synthesis** (`survey-3-same-process.md`, orchestrator figures): old accumulator-per-row form 2.32/3.18 pJ (default/actual-value activity), current adder tree + one accumulator 1.04/about 1.4 pJ. **2.2 times** difference, same direction as Gemmini's 3.0 times power (estimate).
3. **A3 dot-product module 0.22–0.24 pJ/MAC** is possible because there is no accumulator register each cycle (interpretation in `survey-3-same-process.md`, rough).

**Why some choose accumulator per multiplier**: convolution has reuse dimensions beyond just input channels, making **PE array utilization** the issue (Eyeriss v2). Output stationary keeps partial sums in PE, eliminating their movement (Sze), while inputs and weights flow between neighboring PEs. Matrix multiplication has a long dimension of 768, keeping an adder tree full. **This is a convolution choice and does not apply to our form** (my reading).

**How to avoid rereading every time**: keep one operand in registers (NVDLA weight block per cell, A3 query vector, SpAtten query). **The module description alone does not show whether our module does this** (orchestrator to check).

## 4. Per-multiply energy of two forms, including operand supply (CACTI + AccelForge)

**Method**: Y[R×768] = X[R×768]·W[768×768], 8-bit. Two designs specified in AccelForge YAML, optimal energy mapping found (`pip install accelforge` 1.0.565, WSL Python 3.12 virtual environment, seconds per run).
- **Form T**: 16 multipliers + adder tree + one accumulator, synthesized **1.04 pJ per multiply** (orchestrator, default activity, excludes memory).
- **Form B**: accumulator per multiplier, one activation broadcast to 16, **2.32 pJ** (old form synthesis, same activity assumption).
- **Memory**: CACTI 0.045 µm read energy (`survey-3-memory.md` table + 128-bit read added here; 128 bits is 16 bytes = one cycle for 16 multiplies): 1 KB 3.18 pJ, 2 KB 3.59, 8 KB 7.60, 64 KB 38.4, 256 KB 62.3, **1 MB 120.7 pJ per 16 bytes**. Per byte: 1 KB 0.20 pJ/B, 8 KB 0.47, **1 MB 7.5 pJ/B**. **Caution: 64 KB 128-bit value (38.4) exceeds 256-bit value (36.3, `survey-3-memory.md`), because CACTI ED² optimization selected a different organization; 256-bit value is better.**
- **Weight store** assumed 1 MB SRAM (smallest that fits 590 KB weights; 3.6–4.2 mm², `survey-3-memory.md`). Full model (about 150 MB at 8 bits) must come from DRAM or flash (below).
- Partial-sum register-file access **roughly estimated by me** at 0.5 pJ/32 bits (scaled for size and width from Pedram table's 16-word RF 0.12 pJ/16 bits). This controls form B partial-sum cost.

| Configuration (256 rows, 768×768) | MAC | Activation buffer | Partial sums | Weight read (1 MB) | Total pJ/MAC |
|---|---|---|---|---|---|
| T, **reread every time without stationary** (one accumulator, 16 B weights/cycle) | 1.04 | 0.20 | 0 | **7.56** | **8.85** |
| B, reread every time without stationary (accumulator per multiplier) | 2.32 | 0.01 | 0 | **7.56** | **9.94** |
| **T, stationary weights + partial-sum buffer** (buffer 1–2 KB) | 1.04 | 0.20 | 0.18 | 0.71 | **2.15** |
| T, same, buffer 8 KB | 1.04 | 0.48 | 0.42 | 0.24 | **2.19** |
| B, stationary weights + partial-sum RF (each multiplier's accumulator additionally reads/writes RF) | 2.32 | 0.01 | 1.01 | 0.71 | **4.08** |
| B, same, buffer 8 KB | 2.32 | 0.03 | 1.01 | 0.24 | **3.61** |

(Raising rows to 25,600, or 100 candidates, yields same figures **because reuse is limited by buffer size, not rows**. A larger buffer may increase reuse, but read energy also rises.)

**Interpretation**
- **Memory dominates computation only without reuse**: reading weights each time from 1 MB costs 7.6 pJ/MAC, seven times MAC (1.04). Stationary weights + reuse reduce total to 2.2 pJ/MAC, **about half computation**.
- **T is always below B**: with reuse 2.15–2.19 versus 3.61–4.08 (**0.53–0.61 times**), without 8.85 versus 9.94 (0.89). Difference comes mostly from **synthesized compute energy (2.32 versus 1.04) and partial-sum access** (B reads/writes RF every MAC, T once per 16 MACs).
- **Activation buffer 0.2–0.48 pJ/MAC assumes one adder tree in T.** Sharing one activation across G trees (NVDLA broadcast to 16 cells) divides it by G. **Multiple trees with activation broadcast are the next step** (rough: G=16 gives 0.03 pJ/MAC).
- **When DRAM stores weights**: using 45 nm-era 40 pJ/bit (`survey-3-memory.md`, modern LPDDR primary source not found), same configuration gives 31 pJ/MAC. Tool reuse is limited by buffer size (about 8 KB), so each weight is used only about 10–30 times. **A mapping sharing one weight read over all 100 candidates × 256 tokens = 25,600 rows needs 25,600 partial sums stored and was not found with this tool's small buffer** (my limitation). Roughly, reading 150 MB weights once for a batch (100 pairs) gives 150 MB × 320 pJ/B ÷ (100 pairs × 29.7 GMAC) ≈ **0.016 pJ/MAC** (rough, matches 1–3% in `survey-3-memory.md`). Thus **a schedule reading weights once across the whole candidate batch is key to chip energy**.
- **Labels**: all are **estimates**. Synthesis values 1.04, 2.32 are orchestrator Design Compiler/FreePDK45; memory is CACTI (circuit model); partial-sum RF is rough. Wiring energy and clock tree excluded.

## 5. Prior negative findings and implications

| Prior statement | Source | For us |
|---|---|---|
| MAC efficiency 6.25% if weight used once | NVDLA documentation | Candidate-batch interleaving essential; chip looks poor at batch 1 |
| TPU-like 1.8 times area, 3.0 times power | Gemmini | Avoid register per multiplier (already avoided) |
| MAC only 2–9% of PE power | Eyeriss v2 | **Optimizing compute module alone covers only part of total.** Section 4 still has half memory even with reuse |
| Energy gain disappears at n=32 | EdgeBERT | Prior work also finds 16 multiplies energy-optimal; more multiplies are not the answer |
| Fetching all from DRAM before pruning does not reduce DRAM | SpAtten (critique of A3) | With weights in DRAM, **number of weight reads** precedes compute pruning |
| DRAM 70% of power | SpAtten | Same conclusion as section 4 (`survey-3-memory.md`) |
| Preprocessing amortizes only with many queries | A3 | Candidates are different texts → A3 candidate selection does not amortize as-is |

## 6. Can Timeloop and Accelergy be used?

- **Status (checked through repository API)**: [timeloop](https://github.com/Accelergy-Project/timeloop) (C++, BSD-3-Clause, last updated 2024-01), [accelergy](https://github.com/Accelergy-Project/accelergy) (MIT, 2025-05), [timeloop-accelergy-exercises](https://github.com/Accelergy-Project/timeloop-accelergy-exercises) (MIT, 2025-04; example designs: eyeriss_like, simba_like, simple_output_stationary, simple_weight_stationary, sparse_tensor_core_like, sparseloop; layer shapes MM, gpt2, mobilebert, vision_transformer etc.), table-based plug-in (accelergy-table-based-plug-ins, MIT), CACTI plug-in (MIT). Same organization's newer **[AccelForge](https://github.com/Accelergy-Project/accelforge)** (MIT, updated 2026-11-24, `pip install accelforge`).
- **Installation**: Timeloop recommends Docker image (`timeloopaccelergy/accelergy-timeloop-infrastructure`); this WSL has no Docker. Native installation needs scons and C++ libraries and was **not attempted**. Instead **AccelForge installed and ran with only `pip install accelforge` in WSL Python virtual environment (`~/bl/tl`)** (`accelforge 1.0.565`, `hwcomponents 1.0.114`, `hwcomponents_cacti 1.0.40`; no system change). Examples absent from pip package, so repository tarball (`~/bl/accelforge-main`) downloaded.
- **Process tables**: checked `hwcomponents_cacti/cacti/tech_params/45nm.dat` (CACTI 45 nm process parameters), example Eyeriss uses `tech_node: 65e-9`, Simba `16e-9`. **Coverage of 45/65 nm multiplier tables (Aladdin plug-in etc.) was not confirmed** (my memory: Accelergy Aladdin plug-in supplies 45 nm tables).
- **Run here (tool estimate, not measurement)**: (a) optimal mapping of 256×768×768 matrix multiply onto example Eyeriss (65 nm, LPDDR4): **4.01 pJ/MAC** (MAC 1.36, output scratchpad 0.63, global buffer 0.89, main memory 0.50, input 0.19, weight scratchpad 0.45; 18 seconds). (b) Our two forms in section 4. Confirmed tool runs and input format.
- **Limits**: tool calculates access counts and energy tables, so **wiring, clock, control, leakage excluded**. Reuse limited by buffer in section 4 because I chose 1–8 KB; larger configurations not run. Mapping search covers one layer, not all 22 or attention (QK, softmax, PV).
- **Suggested use**: a few configurations varying multiplies, buffer KB, tree count as YAML parameters can be estimated within 10 minutes. Decisions can follow this calculation instead of logic alone. Tutorials at `~/bl/accelforge-main/notebooks/tutorials/` (model, mapper, memory_size_vs_access_tradeoff etc.).

## 7. What adding VS-Quant per-vector dynamic scale to the chip adds

**Based on original VS-Quant sections 4.2–4.5 and figure 2.** VS-Quant hardware evaluation uses **V=16 vector MAC** (design-space table). PE: several vector MACs, weight and activation buffers, **accumulation collector**, **post-processing unit (PPU)**, control.

| Addition | Description (paper text) | Size (rough) |
|---|---|---|
| **Scale storage** | Store M-bit integer scale per vector (16 elements) in same buffer row. N=M=4, V=16 adds **6.25%** storage (effective width 4.25) | Both weights and activations. Buffer width 4.25/4 times |
| **Two multipliers inside vector MAC** | ① weight scale × activation scale (M bits × M bits, round if needed); ② adder-tree output (2N+log₂V bits) × product of scales → 2N+log₂V+2M bits | For ours (N=8), tree output 20 bits. **One 20×(≤8)-bit and one small multiplier per 16 multipliers**. About 2–3 of our 8×8 multipliers (rough), so **compute module area and energy +10–20%** (rough; using our 1.2 pJ multiplier proportionally, about +3 pJ per 16 MACs = +0.19 pJ/MAC). VS-Quant calls overhead "modest" and says rounding scale product to 4–6 bits reduces it greatly; small values become zero, increasing gating opportunities and possibly lowering energy |
| **Accumulator width** | Scale product increases width (2N+log₂V+2M) | Must inspect module to know whether our 34-bit accumulator already exceeds it |
| **Find maximum** | PPU has **vector maximum unit** for maximum absolute value of next-layer input vector | One comparison per output element; about 1/768 of MAC (rough) |
| **Rescale (quantization)** | **Reciprocal and shifter** calculate scale from maximum, plus rounding; **buffer for 16 outputs** needed because scale is determined only after collecting 16 | One multiply per output element. Negligible (rough). But **latency and buffer to hold 16 high-precision outputs** are added |
| **Scale-product precision** | Choice of rounding to 4/6/8 bits affects energy | Decide by synthesis |

**Cheaper alternatives (my synthesis, all estimates)**
1. **Static scales only, folding SmoothQuant or gamma migration into LayerNorm γ and weights**: no chip addition. No encoder result found in section 3 of `survey-3-quantization.md`.
2. **Dynamic per-token scale + static per-output-channel weight scale** (ZeroQuant): multiply scales **once at output after matrix multiplication**, no multiplier inside vector MAC. Token maximum can be found when one 768-element row emerges from LayerNorm or residual sum. **But structural outliers occur in embedding dimensions (channels), so per-token scale cannot handle them** (Bondarenko, `survey-3-quantization.md` section 2). Combine with channel-outlier folding (1) or 16-bit residual (`survey-3-quantization.md` section 4 item 2).
3. **Restrict scales to powers of two so multiplier becomes shifter**: whether VS-Quant evaluated this **not found**. My estimate; accuracy testing needed.

**Comparison**: VS-Quant V=16 dynamic scaling has strongest accuracy evidence (BERT SQuAD W4A8 86.24, `survey-3-quantization.md`) but adds multipliers. Folding and 16-bit residual barely change the chip but only have BERT GLUE accuracy evidence. **Test the two cheaper options first in Sol's model, then add VS-Quant if they fail**, is my recommendation.

## 8. Not read and needing confirmation

- **Full text of Eyeriss v1, DianNao family, ELSA, DOTA, FACT, Sanger** (ACM or IEEE, unavailable here). DianNao multiplier count and NFU architecture from memory.
- **NVDLA SDP (activation, normalization) and nonlinear processing details** (only part of documentation read).
- **Coverage of 45/65 nm process tables** (Accelergy plug-in).
- **Timeloop installation** (Docker needed, not attempted); AccelForge used instead.
- **Energy calculation for all 22 layers including attention** (only one matrix-multiply layer here).
- Section 4 **partial-sum RF 0.5 pJ** is rough, so form B may move ±0.5 pJ (but B arithmetic 2.32 already approximates T total 2.15–2.19).
- Synthesis 2.32 is **one synthesis of old form** (orchestrator figure) at default activity. T under same conditions is 1.04.
