# Conditions on handheld devices

Survey date 2026-11-29. Task 2. Labels: **manufacturer figure**, **paper figure**, **secondary source** (specification site, news, or report of video measurements), **measurement (community)** (third-party measurement, not reproduced), **estimated profile** (Qualcomm AI Hub prediction, not end-to-end application latency), **rough** (my calculation). Items not found say so. Nothing was run on this laptop.

## 0. What this survey can and cannot tell us

- **No public direct measurement of sustained tablet power (thermal limit) was found.** Only phone figures (5.4–7.3 W) and a passive cooling envelope (about 3.5 W) were found. The tablet budget is a rough estimate assuming it exceeds the phone's (section 5).
- Apple, Qualcomm, MediaTek, and Samsung do not officially publish power for **the neural device alone**. Only community measurements and one paper are available.
- TOPS definitions differ across manufacturers (INT8, FP16, whether sparsity is included); **do not use them for comparison**. Only inference times for the same model can be compared.

## 1. Published SoC neural-device figures

| SoC (device) | Published neural-device figure | Memory bandwidth | Evidence and label |
|---|---|---|---|
| Apple M4 (iPad Pro) | **38 TOPS** | about 120 GB/s | TOPS: [Apple announcement](https://www.apple.com/newsroom/2024/05/apple-introduces-m4-chip/) (manufacturer figure). Bandwidth: specification site (secondary source) |
| Apple A17 Pro (iPhone 15 Pro) | **35 TOPS** (third-party benchmarks suggest a smaller gap; 18 TOPS has also been claimed) | about 51.2 GB/s | Apple announcement (manufacturer figure), specification site (secondary source) |
| Snapdragon 8 Elite (phone) | **Phone TOPS not published**. Gen 5 is only described as up to 37% faster and 16% more efficient on the NPU than its predecessor | 76.6–85 GB/s (variant dependent, uncertain) | [Qualcomm product page](https://www.qualcomm.com/products/mobile/snapdragon/smartphones/snapdragon-8-series-mobile-platforms/snapdragon-8-elite-gen-5), specification site (secondary source) |
| Snapdragon X Elite / X2 Elite (laptop) | **45 TOPS (INT8) / 80 TOPS (INT8)** | - | Qualcomm claim (search summary only) |
| Samsung Exynos 2500 | **59 TOPS**, 24K MAC NPU (GNPU 2 + SNPU 2) + DSP | - | Samsung claim (secondary source) |
| MediaTek Dimensity 9400 | NPU 890. TOPS **not confirmed** (50 TOPS in unofficial reports) | - | Not found |
| Google Tensor (G5) | **Not found** | - | |
| **Intel Core Ultra 9 185H (this laptop)** | **NPU (Intel AI Boost) 11 TOPS INT8** (Intel specification). CPU, GPU and NPU together 35 TOPS | - | [Intel](https://www.intel.com/content/www/us/en/products/compare.html?productIds=236849) (manufacturer figure). Theoretical calculation: two NCE tiles, 4,096 INT8 MACs per cycle, **9.5 TOPS** at 1.16 GHz ([Chips and Cheese](https://chipsandcheese.com/p/intel-meteor-lakes-npu), secondary source) |

- **Inference time for the same model (Qualcomm AI Hub, estimated profile, [BERT-base](https://huggingface.co/qualcomm/Bert-Base-Uncased-Hf))**: 384 input tokens. Galaxy S25 (Snapdragon 8 Elite) **11.2–12.1 ms (FP16)**, w8a16 quantization **6.1 ms**. Galaxy S26 (8 Elite Gen 5) FP16 **9.0 ms**, w8a16 **4.5–4.6 ms**. Peak memory about 480–550 MB.
  - **Rough**: one BERT-base inference at 384 tokens is about 70 GFLOP (85 million in-layer weights × 2 × 384 plus about 5 GFLOP for attention). At 11.2 ms this is **about 6 effective TFLOPS (FP16)**; at 6.1 ms w8a16 it is about 11 T operations/s. This is the phone NPU's performance at BERT scale.
- **Small sentence embedding model (Qualcomm MiniLM-v2, 22.7M, 128 tokens)**: 8 Elite Gen 5 **0.45 ms**, 8 Gen 1 1.92 ms, QCS6490 (IoT, w8a16) 2.48 ms, automotive CPU 24.7 ms ([HF page](https://huggingface.co/qualcomm/MiniLM-v2), estimated profile, taken from `work/survey/private-search.md`). Around 1 ms per sentence is on the order of a thousand sentences per second (rough).

## 2. Neural-device power and throughput alone (community and paper, no official figures)

- **Apple Neural Engine (M4)**: community measurement: **up to about 19 TFLOPS FP16, about 6.6 TFLOPS/W, peak power about 2.8 W**. Apple's 38 TOPS counts operations differently and is not directly comparable ([maderix, M4 ANE part 2](https://maderix.substack.com/p/inside-the-m4-apple-neural-engine-615), measurement (community), code published). Another measurement (paper, M4 **Pro**): ANE GEMM **3.8 TFlops at 5.2 W**, same-SoC GPU 4.7 TFlops at 24 W ([arXiv 2511.13450](https://arxiv.org/abs/2511.13450), abstract level). The two differ by nearly a factor of five (different chips and loads). Both point to **much better throughput per watt for the neural device than the GPU**.
- **Intel NPU (Meteor Lake)**: standalone power **not found**. AnandTech's UL Procyon (OpenVINO) measurement had NPU package power about 10–12 W below CPU and about 3–4 W below GPU, with 46% higher performance than GPU. Digital Trends' 30-minute load found little difference: package power 18.9 W GPU, 17.6 W NPU (both whole-package figures, secondary sources). Thus **the NPU is more efficient than the GPU, but the magnitude depends on the load**.
- **On-device RAG on Snapdragon X Elite NPU**: embedding throughput was **9.1 times** CPU, with **12.3 times less** system energy. Across all 120 queries, system energy was 4.0 times lower. But **average system power was nearly identical across the three backends: 33.24, 32.94, and 32.25 W**. Energy savings come from **shorter time**, not lower power ([arXiv 2606.11257](https://arxiv.org/abs/2606.11257), paper figure, inferred from scattered tables, transcribed). The integrated GPU was 1.7 times slower than CPU and used 6.5 times more energy than NPU. The reranker (Jina Reranker v2, 278M) was **placed on the NPU in all configurations because of an OpenCL backend batch-scoring defect**; the authors call the NPU the "only viable on-chip accelerator" for this class.
  - **Implication**: measuring energy for the entire system masks device throughput-per-watt differences with fixed power such as the screen and memory. This connects to the earlier decision to **match device boundaries (NPU alone, chip alone)** in our comparison (choosing an energy formula favorable to the chip).
- **Static graph constraint**: Intel NPU currently accepts **only static models with fixed shapes for all nodes** (NITRO paper, [arXiv 2412.11053](https://arxiv.org/abs/2412.11053), abstract level). Qualcomm Hexagon requires precompiling **static QAIRT/QNN graphs** (RAG paper above). Apple ANE's fixed-shape requirement was **not confirmed**. → Work with variable candidate lengths, such as reranking, needs **padding** or graphs for different lengths (supported, but waste not measured).
- **Supported precision**: Qualcomm FP16 and w8a16 (8-bit weights, 16-bit activations), Intel INT8, Apple primarily FP16 (community measurement). PRISM says precision of 4 bits or less is difficult to turn into actual NPU speedups.

## 3. Sustainable power for a tablet over time

- **Phones (2026, reporting Geekerwan measurements)**: iPhone 18 Pro Max power limit **5.9 W**, iPhone 17 Pro Max 5.4 W, OnePlus 15 6.1 W, iQOO 15 Ultra **7.3 W (fan maximum)** ([Wccftech](https://wccftech.com/iphone-18-pro-max-vapor-chamber-cooling-matches-android-gaming-phones/), secondary source). Reports of instantaneous power above 15 W are anecdotal.
- **Passive cooling envelope**: a Southampton paper gives a sustainable passive thermal limit of about **3.5 W** and says throttling is unavoidable if sustained load averages over 7 W ([paper](https://eprints.soton.ac.uk/439709/1/tus_accepted_paper.pdf), phones from 2018 to early 2020s, abstract level).
- **Tablet**: iPad Pro M4 is 5.1 mm thick without active cooling (Notebookcheck). A one-hour load test changed the thermal state from "Nominal" to "Serious" **after 9 minutes (or 15 minutes)** (report of a YouTube test; values disagree, secondary source). **No sustained-watt measurement found.** Notebookcheck's "M4 40 W TDP" is a generic chip specification, not the iPad's sustained limit.
- **Budget for us (rough, weak evidence)**: sustained power for an entire tablet-class SoC may be assumed to be **from phone levels of 5–7 W to around 10 W**, but **measurements do not support this**. The neural device or dedicated discovery chip gets only a share, likely **a few watts or less** (rough). To use this as a pass line, show the user that it is an assumption.

## 4. Is this laptop's Intel NPU a reasonable proxy?

| Item | This laptop (185H NPU) | Tablet-class NPU | As a proxy |
|---|---|---|---|
| Published throughput | 11 TOPS INT8 (9.5 theoretical) | Apple 35–38, Exynos 59 (manufacturer claims), phone Snapdragon undisclosed | **3–5 times weaker** (TOPS is coarse). Can serve as a lower bound |
| Measured BERT class | Not measured. Intel NPU BERT-base time not found | 8 Elite 6–11 ms, Gen 5 4.6–9 ms (Qualcomm estimated profile) | Calibration requires measuring the same model at the same precision |
| Input shape | Static only | Qualcomm static graph; ANE unconfirmed | **Similar static constraint**; supports using it as proxy |
| Power | Undisclosed (package power only) | Undisclosed | Both unknown; same limit |
| Memory | Shared laptop DRAM (bandwidth not found) | LPDDR5X 51–120 GB/s (secondary source) | Laptop may have more bandwidth |
| Product position | First PC generation (Meteor Lake, 2023) | Phone and tablet generations 2–3 | Older generation; risks **inflating** chip advantage |

**Conclusion (judgment)**: usable as a proxy, but a **lower bound (weaker end)**. A "chip is N times the NPU" figure obtained this way may **overstate** the advantage over a tablet NPU. Also report a result **calibrated again** using tablet-class NPU figures for the same work (such as Qualcomm AI Hub times). This agrees with decision 70: label the proxy next to the number.

## 5. Small cross-encoder figures on mobile devices (including extrapolation)

- **Direct figure**: not found (public per-pair time for a MiniLM cross-encoder on a phone NPU). Instead:
  - A 0.6B cross-encoder on Mac Mini (M2), selecting 5 of 20 candidates: **5,754 ms**, reranking 96.3% of total latency (PRISM paper, paper figure).
  - Jina Reranker v2 (278M) on Snapdragon X Elite NPU: figures scattered through tables, exact per-pair time not read (arXiv 2606.11257).
- **Extrapolation (rough, with basis)**: one 6-layer MiniLM cross-encoder pair at 256 tokens is about 6 GFLOP (`survey-3-deep-reading.md`). If Qualcomm's BERT-base at 384 tokens achieves about 6 effective TFLOPS (FP16) on 8 Elite, one pair takes **about 1 ms**, or about 0.5 ms at w8a16. 1,000 candidates take **about 0.5–1 second**; 10,000 take 5–10 seconds. **A small model may be 2–4 times slower because NPU utilization is low** (estimate). On Intel NPU (assuming 40% of 11 TOPS effective), about 1.4 ms per pair and about 1.4 seconds for 1,000 candidates.
- **Meaning of this extrapolation**: a phone NPU alone can read 1,000 candidates in **1–3 seconds** (rough). If a chip must buy something, it is **a larger model (0.3B–8B)** or **10,000 or more candidates**. A 0.6B model needs tens to hundreds of GFLOP per pair, so 1,000 candidates need tens of TFLOP and **seconds to tens of seconds** on a phone NPU (a few effective TFLOPS) (rough).

## 6. Unfavorable evidence and missing figures

- **Unfavorable 1**: flagship NPUs already run BERT-base at 384 tokens in 5–11 ms (estimated profile). A small cross-encoder at depth 1,000 is under 1–3 seconds (rough), so **"a chip is needed for deep reading" is weak for small models**.
- **Unfavorable 2**: energy savings came from time while system power stayed equal (X Elite RAG measurement). System power masks the chip's power advantage; measure at matching device boundaries.
- **Unfavorable 3**: our Intel NPU proxy is weak and risks inflating the relative advantage (section 4).
- **Not found**: measured sustained tablet watts, manufacturer neural-device-only power, Dimensity and Tensor TOPS, Apple ANE static-shape requirement, measured small cross-encoder on a phone, Intel NPU BERT time, this laptop's DRAM bandwidth.
