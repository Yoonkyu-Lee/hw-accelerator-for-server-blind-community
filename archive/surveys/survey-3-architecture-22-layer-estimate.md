# Energy per pair for all 22 layers: a schedule sharing each weight tile across candidates (AccelForge)

Survey date 2026-11-29. Continuation of `survey-3-architecture.md` (orchestrator request 2). Labels: **estimate** (tool calculation using synthesis and CACTI inputs), **rough** (my hand calculation with assumptions), **assumption** (weak basis or no primary source found), **not found**. **There are no measurements.** Originals (YAML, scripts, logs, aggregation scripts) are in `work/measurements/architecture2-accelforge/`.

## 0. Conclusions first

1. **Energy per pair is about 43–57 mJ (1.5–1.9 pJ/MAC)** (estimate; assuming DRAM 10 pJ/bit, depending on activation traffic to DRAM). This is **1.4–1.8 times** arithmetic-only 30.9 mJ (29.7 GMAC × 1.04 pJ). With 45 nm-era DRAM at 40 pJ/bit, 45–111 mJ.
2. **Interleaving candidates does not greatly reduce energy. The largest gain is from one candidate to 3–4, then the curve is nearly flat** (estimate). At 10 pJ/bit: one candidate with on-chip activations 50.4 mJ → four 43.7–48.6 mJ (4–13%); at 40 pJ/bit 78.2 → 51.7–56.7 mJ (27–34%). **Decision 109's "weight-read schedule determines energy" holds only when DRAM is expensive (40 pJ/bit); if cheap (10 pJ/bit), weights are just 2–9 mJ per pair, 5–18% of total.**
3. **More than four interleaved candidates cannot keep activations on chip.** One candidate's intermediate layer working set is about 0.8 MB (rough, section 4): 3.2 MB for four, 8 MB for ten, 79 MB for 100. Even a 4 MB on-chip buffer has CACTI area 13.7–15 mm² (`survey-3-memory.md`). Beyond that, activations travel to DRAM between layers (6.9 mJ at 10 pJ/bit), almost canceling saved weight energy (about 2–3 mJ from four to 30 candidates).
4. **After arithmetic, activation movement is largest**: about 15.5 mJ/pair (31%). Includes on-chip buffers (GlobalBuf 4.4 mJ, ActBuf 1.1, PsumBuf 3.1, 1 MB configuration), 6.9 DRAM round trip, attention score matrix round trip. **An 8 KB PsumBuf costs 11.8 mJ (38% of arithmetic); 1 KB reduces it to 3.1 mJ** (estimate). A smaller partial-sum buffer is the cheapest improvement.
5. **Required on-chip buffers (sizes in the tool's chosen configuration)**: weight registers 256 B (256 multipliers × 1 B), partial sums 1 KB, activations 8 KB, weights 16 KB, **global buffer 1 MB gives lowest total energy** (256 KB blocks weight sharing, 4 MB has expensive accesses). Keeping activations on chip adds candidate count × 0.8 MB.

## 1. Method

**Model** (public `config.json` of `Alibaba-NLP/gte-reranker-modernbert-base`, checked via repository API): 22 layers, hidden 768, intermediate size 1152 (GeGLU), 12 heads (head dimension 64), **global attention every 3 layers** (starting at first, eight total), remaining 14 use **local window 128**, no bias. Assume 256 input tokens.

**Matrix multiplications per layer** (256 rows per pair): QKV projection 768→2304, attention output 768→768, GeGLU input 768→2304 (both halves), GeGLU output 1152→768. 1.2835 GMAC per layer × 22 = **28.24 GMAC**. Attention: global 12 heads × 256×256×64 × 2 (QK and PV) = 100.7 M MAC × 8 layers = 0.805 G; local (window 128, rough) 50.3 M × 14 = 0.704 G. **Total 29.75 GMAC** agrees with orchestrator's 29.7 GMAC (rough, arithmetic verified).

**Chip model** (AccelForge 1.0.565, WSL virtual environment): 16 multipliers plus adder tree, **16 trees share one activation row** (256 multipliers). One multiply **1.04 pJ** (orchestrator synthesis figure, excludes memory, default activity). Memory hierarchy: DRAM → global buffer → weight buffer (16 KB) → activation buffer (8 KB) → partial-sum buffer (1 KB) → registers. Memory energy from CACTI 0.045 µm reads (`survey-3-memory.md` 256-bit table, `survey-3-architecture.md` 128-bit supplement): 16 KB 256-bit 13.6 pJ, 8 KB 128-bit 7.6, 1 KB partial sums 64-bit 1.61 (4 KB 3.32, 8 KB 6.05), global 256 KB 99.8 pJ/32 B, 1 MB 207.7, 4 MB 440. **DRAM**: **40 pJ/bit** (Pedram table from 45 nm era, `survey-3-memory.md`) and **10 pJ/bit** (**assumption**, no primary source for modern LPDDR found). Partial sums stored at 32 bits.

**Tool's work**: for each matrix multiplication (`QKV/GeGLU input`, `attention output`, `GeGLU output`), find energy-minimum mapping for 256 × C rows (rows are tokens of C candidates; mapping chooses sharing a weight tile across as many rows as possible). Attention (QK, PV) is independent per candidate, so one run with 256 rows each. Tool counts matrix inputs and outputs as **read from and written to DRAM** (activations travel to DRAM between layers; "A" below).

**"B" (keep activations on chip)** is a rough estimate subtracting only DRAM activation terms (X, Y) from A, leaving all else (including global buffer access) unchanged. **B holds only if the global buffer can hold activations**; required size is calculated by hand in section 4. The tool did not enforce this constraint.

**Hand estimates**: elementwise operations such as softmax, LayerNorm, GeGLU multiplication, residual addition, RoPE (section 5).

## 2. Results: energy per pair (mJ), 1 MB global buffer, 1 KB partial sums

**DRAM 10 pJ/bit (assumption)**

| Candidates C | Arithmetic | Weight reads (DRAM) | Weights on chip | Activations DRAM | Activations on chip | **A (activation DRAM round trip)** | **B (on chip, sufficient buffer)** |
|---|---|---|---|---|---|---|---|
| 1 | 30.9 | 9.30 | 1.47 | 6.90 | 8.65 | **57.3** (1.93 pJ/MAC) | **50.4** (1.70) |
| 3 | 30.9 | 3.41 | 1.44 | 6.90 | 8.65 | 51.3 (1.73) | 44.4 (1.50)* |
| 4 | 30.9 | 2.68 | 1.44 | 6.90 | 8.65 | 50.6 (1.70) | 43.7 (1.47)* |
| 5 | 30.9 | 2.24 | 2.39 | 6.90 | 8.65 | 51.1 (1.72) | 44.2 (1.49)* |
| 10 | 30.9 | 1.98 | 2.35 | 6.90 | 8.65 | 50.8 (1.71) | 43.9 (1.48)* |
| 30 | 30.9 | 2.22 | 1.70 | 6.90 | 8.65 | 50.4 (1.70) | 43.5 (1.46)* |
| 100 | 30.9 | 2.05 | 1.70 | 6.90 | 8.65 | 50.2 (1.69) | 43.3 (1.46)* |

(*) A 1 MB global buffer cannot hold even two candidates' activations (0.8 MB × C). **B requires a larger buffer, increasing access energy.** Recalculated B with 4 MB: **C=3: 49.4, C=4: 48.6, C=5: 48.2** mJ (4 MB access 440 pJ/32 B); later C values do not fit even 4 MB.

**DRAM 40 pJ/bit (45 nm-era figure)**

| C | Weight DRAM | Activation DRAM | A | B |
|---|---|---|---|---|
| 1 | 37.2 | 27.6 | 105.9 (3.56 pJ/MAC) | 78.2 (2.63) |
| 4 | 10.7 | 27.6 | 79.4 (2.67) | 51.7 (1 MB)\* / **56.7 (4 MB)** (1.91) |
| 5 | 8.95 | 27.6 | 78.5 | 54.9 (4 MB) |
| 30 | 3.06 | 27.6–30.4 | 75.5 (2.54) | (does not fit) |
| 100 | 2.24 | 30.4 | 74.8 (2.52) | (does not fit) |

**Interpretation**
- **Arithmetic is largest**. At 10 pJ/bit it is about 60–70% of total; unless multiplications are reduced, the floor is 30.9 mJ. **Even ideal memory does not go below about 43 mJ/pair (1.46 pJ/MAC)** in this configuration (estimate).
- **With cheap DRAM (10 pJ/bit), interleaving more than four candidates has little value**: A is 50.6 mJ at C=4, 50.2 at C=100. With more (30, 100), weight reads do not fall below 0.56–2.2 mJ (tool mapping limited by buffers, section 4).
- **With expensive DRAM (40 pJ/bit), interleaving has substantial value**: C=1 A 105.9 → C=30 A 75.5 mJ (29% saving).
- **Global buffer size**: at C=10, 256 KB leaves weight DRAM at 6.75 mJ (tool cannot hold enough partial sums to share weight tiles); 4 MB access is costly, making on-chip activation term 13.6 mJ. **1 MB minimizes total** (at C≥4 A 50.2–51.1, versus 4 MB 53.6–55.6, 256 KB 53.6–55.0).
- **8 KB partial-sum buffer adds 8.7 mJ** versus 1 KB: 8 KB at 6.05 pJ/64-bit access costs about 11.8 mJ/pair versus 3.0 mJ at 1 KB and 1.61 pJ. **A smaller partial-sum buffer under the same schedule is the cheapest improvement.** 4 KB also tested (+3.4 mJ).
- **On-chip weight access** (registers and 16 KB weight buffer) is small at about 1.4–2.4 mJ/pair.

## 3. Terms determining energy per pair (best configuration: C=4, global 1 MB, partial sums 1 KB, DRAM 10 pJ/bit, A)

| Term | mJ/pair | Share |
|---|---|---|
| Arithmetic (multiply + adder tree + accumulator, 1.04 pJ/MAC) | 30.9 | 61% |
| Weight DRAM read | 2.7 | 5% |
| Weights on chip (registers, 16 KB buffer) | 1.4 | 3% |
| Activation DRAM round trip (matrix multiply 4.3 + attention 2.6) | 6.9 | 14% |
| Activations on chip (global 4.4, activation 1.1, partial sums 3.1, etc.) | 8.7 | 17% |
| **Total** | **50.6** | |

- Attention (QK, PV) arithmetic is 1.57 mJ (3% of total); attention activation movement is 2.6 DRAM + 0.2 mJ on chip. The DRAM round trip writes and reads the score matrix once (tool treats it as a tensor); **row-block fusion per head (flash-attention style) could hold scores in about 8 KB on chip and avoid 2.6 mJ** (rough, not tested in tool).
- **1.70 pJ/MAC** for this configuration is 1.6 times arithmetic-only 1.04 pJ. It is below the one matrix layer in `survey-3-architecture.md` (2.15–2.19 pJ/MAC, 8 KB buffer) because partial sums were reduced to 1 KB and a 1 MB global buffer used.

## 4. Mapping not found by tool, hand estimates, and needed buffers

**Ideal weight reads (hand)**: all matrix-multiply weights = (4×768² + 3×768×1152) = 5.0135 M per layer × 22 = **110.3 MB** (8 bit). If C share one read, DRAM term = 110.3 MB × energy per byte ÷ C: **8.82 / C mJ** at 10 pJ/bit (80 pJ/B), **35.3 / C mJ** at 40 pJ/bit (320 pJ/B).

| C | Ideal (10 pJ/bit) | Tool (10 pJ/bit, global 1 MB) | Tool (global 4 MB) |
|---|---|---|---|
| 1 | 8.82 | 9.30 | 9.30 |
| 3 | 2.94 | 3.41 | 3.41 |
| 4 | 2.21 | 2.68 | 2.68 |
| 10 | 0.88 | 1.98 | 1.35 |
| 30 | 0.29 | 2.22 | 0.77 |
| 100 | 0.088 | 2.05 | 0.56 |

- **Through C ≤ 5 the tool is near ideal** (1.0–1.2 times). At C≥10 it diverges greatly (2–23 times at 1 MB). **Cause (my reading)**: all C×256 rows sharing a weight tile need their partial sums held while using it. **With 16 columns at once, partial-sum storage = rows × 16 columns × 4 B = 16 KB × C** (C=64 is 1 MB). A 1 MB global buffer appears to hold up to C≈60, but also holds activation and weight tiles, so tool stops at smaller batches. **4 MB (0.56 mJ at C=100) is six times ideal (0.088)**, so marginal gain from further interleaving is small (1–2 mJ). **The tool did not find an ideal-like mapping, and I did not verify one by hand.**
- **At 40 pJ/bit the difference quadruples** (ideal 35.3 / C): C=30 1.18 mJ ideal versus 3.06 tool (1 MB), C=100 0.35 versus 2.24 mJ.

**Activation working set (hand, 8 bit, one candidate)**

| Point | On-chip activations needed | Size |
|---|---|---|
| Layer input (residual) | 256 × 768 | **196.6 KB** |
| QKV output | 256 × 2304 | **589.8 KB** |
| Attention output | 256 × 768 | 196.6 KB |
| GeGLU input output (both halves) | 256 × 2304 | 589.8 KB (294.9 KB at width 1152 after fused multiplication) |
| GeGLU output input | 256 × 1152 | 294.9 KB |
| **Peak** in a layer (just after QKV: residual + QKV) | | **about 0.79 MB/candidate** |
| One attention head | K 16 KB + V 16 KB + score row block (16 rows × 256 × 2 B = 8 KB) | **about 40 KB** (fused, rough) |

**On-chip activation buffer needed = 0.79 MB × C**: C=1 0.8 MB, **C=3 2.4 MB, C=4 3.2 MB, C=5 3.9 MB**, C=10 7.9 MB, C=30 23.6 MB, C=100 78.8 MB. CACTI area of 4 MB SRAM is 13.7–15 mm² (`survey-3-memory.md`); CACTI was not run for 8 MB or more, but roughly twice 4 MB or more (30 mm² or more). Compared with chip areas seen (dot-product module 0.033 mm², SpAtten 18.7 mm², etc.), this is a design with **buffer over 100 times the compute area**.

**Buffer sizes together (on chip, tool's energy-optimal configuration)**

| Buffer | Size | Reason |
|---|---|---|
| Weight registers | 256 B (256 multipliers × 1 B) | Stationary weights |
| Partial sums | **1 KB** (8 KB adds 8.7 mJ) | Access energy |
| Activations | 8 KB | One 768 B activation row and column block |
| Weights | 16 KB | Weight tile |
| Global | **1 MB minimizes total energy** (256 KB and 4 MB add 3–5 mJ) | Balance weight sharing and access cost |
| Extra to keep activations on chip | 0.79 MB × C | Table above |

## 5. Elementwise operations (hand, outside tool)

Counts per pair (rough): softmax 11.8 M (8 global layers × 12 heads × 256×256 + 14 local layers × 12 × 256×128), LayerNorm 8.65 M elements (twice per layer), GeGLU multiply 6.5 M, residual addition 8.65 M, RoPE multiply 8.65 M. Total about 44 M operations. **Assuming 1–5 pJ per operation** (addition 0.03–0.1 pJ, multiply 0.2–0.6 pJ, lookup about 1 pJ plus wiring, assumption) gives **0.04–0.22 mJ**, 0.1–0.5% of total. A3's exponential uses two 256-entry tables and a multiplier; EdgeBERT eliminates division using LogSumExp (`survey-3-architecture.md`). This is **small enough to ignore** in this estimate.

## 6. Cautions and limitations

- **DRAM energy changes the result.** 10 pJ/bit is an **assumption**, 40 pJ/bit a 45 nm-era figure. No primary source for modern tablet LPDDR5 found. Conclusions differ between them (section 2).
- **Tool optimizes one matrix multiply at a time.** Whether activations stay on chip between layers (fusion) is not modeled; **B roughly subtracts DRAM terms from A**. Thus B's on-chip term must be calculated separately for global buffer size (4 MB values in section 2).
- **Tool's weight sharing falls short of ideal at C≥10** (section 4). Whether a mapping the tool missed exists is unconfirmed. If so, gain at C≥10 is larger (weight DRAM term falls to 0.1–0.9 mJ, rough). But the activation buffer required (0.79 MB × C) failing to fit on chip is the first obstacle.
- **Arithmetic 1.04 pJ/MAC is orchestrator synthesis (default activity).** At actual-value activity (about 1.4 pJ), arithmetic is 41.6 mJ, total +10.7 mJ (about 20%).
- **Wiring, clock, control, and leakage excluded.** CACTI assumes single bank, ED² optimization, high-performance transistors (`survey-3-memory.md`). Tool energy is accesses × energy per access.
- **32-bit partial sums and all activations 8-bit** assumed. Applying `survey-3-quantization.md`'s recommendation of 16-bit residual stream increases activation movement (residual 196 KB → 393 KB/candidate, rough).
- **Model local attention** approximated by window 128 (boundary effects and placement of global attention every third layer from first confirmed via config `global_attn_every_n_layers`).
- Not done: **on-chip data movement for LayerNorm, softmax, GeGLU** (only rough estimate in section 5), **latency of concurrent pairs in pipeline**, **pairs shorter than 256 tokens** (gain if accepted without padding), **4-bit weights** (halves DRAM weight term).

## 7. Brief answers to orchestrator's questions

- **Energy per pair**: arithmetic 30.9, weight read 2.7 (C=4) to 9.3 (C=1), activation reads and writes 15.6 mJ (DRAM 10 pJ/bit, global 1 MB, partial sums 1 KB). **Total about 50 mJ** (A), or about 44–49 mJ keeping activations on chip (B).
- **Interleaving 1, 10, 30, 100 candidates**: A 57.3 → 50.8 → 50.4 → 50.2 mJ (−12%, then flat); DRAM 40 pJ/bit 105.9 → 77.5 → 75.5 → 74.8 mJ (−29%). **Steep reduction until about four, then almost none.**
- **On-chip buffer needed**: weights about 17 KB (registers + 16 KB), activations 8 KB + partial sums 1 KB, **global 1 MB minimizes energy**. Keeping activations on chip between layers adds 0.79 MB/candidate (3.2 MB at C=4).
- **Meaning for decision 109**: "how many candidates share one weight read" changes per-pair energy by 30 mJ when DRAM is expensive (40 pJ/bit), but about 7 mJ when cheap (10 pJ/bit). **Marginal gain from interleaving ends around C≈4; after that activation movement (0.79 MB × C buffer and DRAM round trip) offsets it on the same scale.** To reduce per-pair energy further, **arithmetic (number of multiplies, energy per multiply)** comes first.

## 8. Originals and reproduction

`work/measurements/architecture2-accelforge/`: `mm.yaml` (matrix multiply work), `chip2.yaml` (chip architecture and energy table, jinja parameters), `run6.py`/`run8.py`/`run10.py`/`run12.py` (weight matrix sweeps), `run7.py`/`run9.py`/`run11.py` (attention sweeps), `*.log` (result JSON lines), `agg3.py`–`agg5.py` (aggregation), `calc.py` (late-interaction chip calculation). Run: `~/bl/tl/bin/python run*.py` in WSL (AccelForge 1.0.565, seconds per run). Date 2026-11-29, machine: this laptop's WSL (Ubuntu 24.04), commit hash not applicable because tracked repository files were not changed.
