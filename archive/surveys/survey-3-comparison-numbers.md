# One table of comparison figures (evaluation criterion 6)

Survey date 2026-11-29. Each row has its source and label: **paper figure** (original PDF read), **manufacturer figure**, **estimated profile** (Qualcomm AI Hub prediction), **measurement (community)** (third-party measurement, not reproduced), **measurement** (this repository), **orchestrator's rough estimate** (figures supplied by orchestrator, basis in `DECISIONS.md` 74–75), **rough** (my calculation), **transcribed**, **not found**.

## 0. How to read this table

- **MAC conversions** are my calculations: in-layer weights × input tokens + attention (2·L²·H per layer). Embedding table excluded as lookup. Values match `DECISIONS.md` 74 (about 3 billion MACs per MiniLM pair at 256 tokens).
  - MiniLM 6 layers (hidden 384): about 3.0 GMAC (256 tokens), matching this repository's rough estimate.
  - DistilBERT 6 layers (768): about 42.5 million in-layer weights × 128 + attention ≈ **5.6 GMAC** (128 tokens).
  - BERT-base 12 layers (768): about **11.2 GMAC** (128 tokens). MobileBERT paper's "22.5B FLOPs" matches 2×MAC (its FLOPs are 2×MAC).
- **pJ/MAC** is (power × time) ÷ MAC count. **What power includes** (neural device alone or whole system) differs by row; scarce published data prevents matching boundaries.
- **Our chip**: 45 nm synthesis, small model (MiniLM class), one 256-token pair about **2–3 mJ** (orchestrator's rough estimate) → **0.67–1.0 pJ/MAC** (3.0 GMAC, rough).

## 1. Time and power for comparable neural devices reading small transformers

| Device (unit, process) | Model, input | Time | Power | Energy per pair or inference, pJ/MAC (rough) | Source and label |
|---|---|---|---|---|---|
| **iPhone 13 (A15, 5 nm class) Neural Engine** | **DistilBERT** (66M, 6 layers 768), 128 tokens, batch 1, Apple reference implementation | **3.47 ms** | **0.454 W** | 1.58 mJ, **0.28 pJ/MAC** (5.6 GMAC) | [Apple ML Research](https://machinelearning.apple.com/research/neural-engine-transformers) (manufacturer figure) |
| Same device, low-power state | Same | **9.44 ms** | **0.072 W** | 0.68 mJ, **0.12 pJ/MAC** | Same article (manufacturer figure). Apple says ANE throughput is far from saturation on this model. **Could not determine** whether power is device-only |
| Galaxy S25 (Snapdragon 8 Elite) NPU | **BERT-base** (110M), **384 tokens** | **11.2–12.1 ms** (FP16), **6.1 ms** (w8a16) | **None** (Qualcomm AI Hub gives only time) | About 3.1 effective TMAC/s (FP16, rough: about 35 GMAC ÷ 11.2 ms) | [HF model card](https://huggingface.co/qualcomm/Bert-Base-Uncased-Hf) (estimated profile, not end-to-end app latency) |
| Galaxy S26 (8 Elite Gen 5) NPU | Same | **9.0 ms** (FP16), **4.5–4.6 ms** (w8a16) | None | Same conversion | Same card (estimated profile) |
| Snapdragon 8 Elite Gen 5 NPU | **MiniLM-v2** (22.7M), **128 tokens** | **0.45 ms** (float, ONNX) | None | About 1.4 GMAC at 128 tokens, about 3 effective TMAC/s (rough) | [HF page](https://huggingface.co/qualcomm/MiniLM-v2) (estimated profile) |
| Snapdragon 8 Gen 1 / QCS6490 / Q-6690 NPU | Same | 1.92 ms / 2.48 ms (w8a16) / 4.64 ms | None | - | Same page (estimated profile) |
| **Apple M4 ANE** | GEMM (matrix multiply), FP16 | Peak **about 19 TFLOPS** | Peak **about 2.8 W** (device estimate) | **0.147 pJ/FLOP = 0.29 pJ/MAC** | [maderix blog](https://maderix.substack.com/p/inside-the-m4-apple-neural-engine-615) (**measurement (community)**, code public; operation counting differs from Apple's 38 TOPS) |
| **Apple M4 Pro ANE** | GEMM, precision not read | **3.8 TFlops** | **5.2 W** (same SoC GPU: 4.7 TFlops at 24 W) | **1.37 pJ/FLOP = 2.7 pJ/MAC** | [arXiv 2511.13450](https://arxiv.org/abs/2511.13450) (abstract level, paper figure). **Differs 9-fold from row above** (different chip, precision, load) |
| **Intel Core Ultra NPU** (proxy on this laptop) | BERT-like | **Not found** | Standalone power **not found** | - | AnandTech UL Procyon (OpenVINO): NPU package power about 10–12 W below CPU and 3–4 W below GPU, 46% higher performance (secondary source). Another independent test says **MobileNet V3 NPU is nearly 4 times slower than GPU at the same precision** ([AnandTech NUC review](https://at-web1.www.anandtech.com/show/21398/asrock-industrial-nuc-box155h-and-asus-nuc-14-pro-review-meteor-lake-ucff-pcs-bring-accelerated-ai/6), search summary only). 11 TOPS INT8 is Intel specification |

**Converted to one MiniLM pair (3.0 GMAC, rough)**: applying iPhone 13 ANE DistilBERT energy density (0.12–0.28 pJ/MAC) unchanged gives **0.36–0.84 mJ**, about 1.9 ms (3.47 ms point) to 5.1 ms (9.44 ms point). M4 ANE community value (0.29 pJ/MAC) gives 0.88 mJ; M4 Pro paper value (2.7 pJ/MAC) 8.2 mJ. **A small model may utilize the device poorly and have worse pJ/MAC** (estimate).

**Position versus our chip (2–3 mJ, 0.67–1.0 pJ/MAC)**: about **2.4–8 times worse** than iPhone 13 ANE, **about 3 times better** than M4 Pro paper value. Direction depends on measurement source. Processes differ (5 nm versus 45 nm).

## 2. Time for tablet/mobile general processors (one big core, all cores) reading the same models

| Device | Model, input | Time | Power | Source and label |
|---|---|---|---|---|
| Pixel 4 (2019, 4-thread CPU), TensorFlow Lite | **BERT-base** (109M), 128 tokens, 22.5 GFLOP | **342 ms** | Not found | [MobileBERT paper](https://arxiv.org/abs/2004.02984) (paper figure). About 66 effective GFLOPS (rough) |
| Same | **MobileBERT** (25.3M), 128 tokens, 5.7 GFLOP | **62 ms** (192 ms without operation optimization) | Not found | Same paper |
| Same | MobileBERT-tiny (15.1M), 128 tokens, 3.1 GFLOP | **40 ms** | Not found | Same paper |
| Automotive CPU (SA8775P) | MiniLM-v2 (22.7M), 128 tokens | **24.7 ms** | Not found | [HF page](https://huggingface.co/qualcomm/MiniLM-v2) (estimated profile) |
| **This laptop** (Core Ultra 9 185H, all cores) | Previous estimate's deep-reading model (name not confirmed in this document) | **21–45 ms per pair** | Not measured | This repository's measurement (`DECISIONS.md` 67). **Not a tablet** |
| **2024–2026 tablet/phone one big core / all cores** | MiniLM, BERT-base class | **Not found** (no public measurements; Pixel 4 is 2019) | Not found | Must measure directly |

**Energy estimate (state upper-bound assumption)**: assuming general processor **package power at least 5 W** while reading a pair, 21 ms is about 105 mJ (rough; laptop time, power unmeasured). This differs **13–290 times** from neural devices (0.4–8 mJ) (rough). The assumption is unmatched and **must be measured directly before using it to support a "5–10 times" chip-versus-CPU claim.**

## 3. Paper figures for edge transformer chips

| Chip (publication) | Process | Area | Power | Model, input | Energy and time | pJ/MAC (rough) | Source and label |
|---|---|---|---|---|---|---|---|
| **EdgeBERT** (MICRO 2021) | **12 nm** | **1.4 mm²** (post place-and-route, energy-optimal n=16 configuration) | Average **86 mW** | **ALBERT** (hidden 768, 12 shared-weight layers, embedding 128), sentence length 128, 8-bit floating point | At **50 ms** latency target **about 4.3 mJ or less** (86 mW × 50 ms, **rough**: sentence-level DVFS assumed to slow execution near target). Average early-exit layer 5.8–8.6 / 12 by task, so actual MACs about half to two-thirds of full model | **0.38 pJ/MAC or less** using full 11.2 GMAC; about **0.4–0.6 pJ/MAC** including early exit and sparsity (rough) | [arXiv 2011.14203](https://arxiv.org/abs/2011.14203) (paper figures: area, power, target, mean exit layer. Absolute per-sentence energy only in figure, **not read directly**). Energy 7 times below unoptimized inference, 2.5 times latency-oblivious early exit, **53 times** Jetson TX2 |
| **NVIDIA 5 nm prototype** (VLSI 2022) | **5 nm** | Not read | Not read | **BERT**, 4-bit multiply; model size and input length **absent from abstract** | **1,711 inferences/s/W** = **0.58 mJ** per inference. 0.7% accuracy loss | **Assuming** BERT-base 128 tokens (11.2 GMAC), **0.052 pJ/MAC** (rough; assumption, cannot stand alone) | [NVIDIA Research](https://research.nvidia.com/publication/2022-06_17-956-topsw-deep-learning-inference-accelerator-vector-scaled-4-bit) (paper figure, abstract). 95.6 TOPS/W is benchmark figure |
| **SpAtten** (HPCA 2021) | 40 nm (secondary source) | Not read | Not read | BERT and GPT-2, attention token/head pruning | Energy 1.4 times lower than A3, 3.2 MNNFast, 1,193 TITAN Xp GPU, 4,059 Xeon | Cannot calculate | [arXiv 2012.09852](https://arxiv.org/abs/2012.09852) (abstract level). **Absolute energy not read** |
| **Our chip** | **45 nm synthesis** | Not read in this document | 2 W budget | MiniLM class (about 20 million), 256 tokens, 8-bit | About **2–3 mJ** per pair | 0.67–1.0 | Orchestrator's rough estimate |

- **EdgeBERT versus our chip**: processes 12 nm versus 45 nm, but pJ/MAC is **same order** (0.4–0.6 versus 0.67–1.0). Converted to same process ours might look better or worse (section 4). EdgeBERT already includes **early exit and sparsity**, uses **ALBERT** (larger model), and I did not directly read absolute per-sentence energy.
- **NVIDIA 5 nm prototype** combines 4-bit and 5 nm. It **cannot be directly compared** to our 8-bit and 45 nm. For position only: this family is **below 1 mJ** per BERT inference.

## 4. One public rule for comparing process nodes and its limits

**Rule**: **DeepScaleTool** (Sarangi and Baas, 2021) public spreadsheet converts **area, delay, energy** between 130 nm and 7 nm. It fits curves to Intel's public silicon trends. Against TSMC's published 10 nm→7 nm values, error is **1.7% area, 2.5% delay, 5% power** ([arXiv 2102.10195](https://arxiv.org/abs/2102.10195), paper figure). Its predecessor is Stillmaker and Baas (Integration 2017, 180 nm–7 nm), based on PTM and ITRS simulation.

**Not done here**: unable to download the tool file (SourceForge), so **actual 45 nm→12 nm and 5 nm conversion factors were not obtained.** Therefore **no converted figure is in the table.** Do not invent numbers; read the tool factors directly if conversion is needed.

**Limits (paper and my reading)**:
1. **Classical scaling (energy ∝ 1/K³) is outdated.** K about 6.4 from 45→7 nm implies about 1/266, but reality is much flatter (paper cites voltage-scaling limits and interconnect delay). Do not use even as an upper bound.
2. **The two scaling formulas differ by up to 7 times**: 130→7 nm area scaling Stillmaker 110 versus DeepScaleTool 754.55 (paper). Paper says **energy errors are larger**.
3. **Generations differ**: 45 nm planar, below 16 nm FinFET. Smooth curve fits may miss steps between generations (my reading).
4. **Not equivalent**: ours is **post-synthesis estimate excluding wiring and SRAM** (`DECISIONS.md` 22); comparators are **silicon measurements**. Scaling only reduces process differences, not **measurement versus synthesis differences**.
5. **Memory energy**: on-chip SRAM and DRAM accesses exceed arithmetic (Horowitz ISSCC 2014 text: cache fetch 20 pJ, DRAM about 0.6 nJ/8 bytes, instruction about 70 pJ; 45 nm 0.9 V, paper figure; per-operation table in figure **not read**). Memory and arithmetic scale differently.
6. 45 nm 8-bit multiply about 0.2 pJ, addition about 0.03 pJ are **from my memory**; the original figure was not read. `DECISIONS.md` 75's 0.3 pJ/MAC relies on them, so **check the original figure directly before publication.**

**Recommendation (my judgment)**: do not claim a single process-scaled multiplier. Instead (a) **build and compare a same-process synthesis baseline** (e.g., general MAC array in same FreePDK45), (b) if scaling is unavoidable, **put the uncertainty in scaling factors (several-fold) next to the figure**.

## 5. Evidence unfavorable to us

1. **iPhone 13's three-year-old NPU reads DistilBERT at about 1.6 mJ or less (0.7–1.6 mJ)** (manufacturer figure). Converted to a MiniLM pair, 0.36–0.84 mJ, **2.4–8 times lower** than 45 nm synthesis rough estimate (2–3 mJ). Processes 5 nm versus 45 nm prevent direct comparison, but the NPU **already exists**.
2. **A small-model pair takes about 1–5 ms on NPU** (Apple iPhone 13 conversion, Qualcomm MiniLM 0.45–4.6 ms). There is **no room for 5–10 times in latency** for small models (rough).
3. **Chip versus NPU energy direction depends on source**: M4 ANE community value makes NPU 2–3 times better (0.29 versus 0.67–1.0 pJ/MAC); M4 Pro paper makes our chip about 3 times better (2.7 versus 0.67–1.0). **The two disagree by 9 times, so neither should be used as evidence.**
4. **Qualcomm NPU gives time but no power.** Throughput per watt cannot be calculated.
5. **Our Intel NPU proxy has neither BERT time nor power, and one independent test found it nearly 4 times slower than GPU at the same precision.** A weak proxy increases risk of inflating relative gains (`survey-3-devices.md`).
6. **Power boundaries differ**: it is unclear whether Apple's 0.454 W and 0.072 W cover ANE only; other rows are system or package power. **This table cannot compare energy at matching boundaries.**

## 6. Not found
- **Standalone power** of tablet/phone neural devices (Qualcomm, MediaTek, Samsung, Google, Intel). Apple has only one iPhone 13 point from 2022.
- Recent tablet/phone CPU (one big core, all cores) MiniLM/BERT-base time; only Pixel 4 (2019).
- Intel NPU BERT time and power.
- EdgeBERT absolute energy per sentence (not read from figure), SpAtten area and power.
- NVIDIA 5 nm prototype BERT size and input length.
- DeepScaleTool 45 nm→12/5 nm factors and original Horowitz 45 nm per-operation energy table.
- Model name for this laptop's 21–45 ms per pair measurement.
