# Papers and repositories consulted (second attempt)

Each item actually relied on or compared in this attempt records four things: coverage, ideas and judgments drawn from it (`DECISIONS.md` number), unfavorable evidence, and sources. Labels: **published** (paper), **manufacturer**, **secondary source** (blog, news, specifications), **abstract only**, **measured** (this repository), **rough** (calculation only), **estimated**. Prior-attempt sources are one line each at the end.

Our picture: a tablet-class device uses cheap retrieval to select candidates from saved documents against the user's criteria, then deeply rereads candidates to discover more. The chip performs deep reading within tablet power.

---

## A. Value of deep reading (reranking)

### BEIR benchmark and cross-encoders
- **Covers:** out-of-domain comparison of search methods on 18 datasets: cheap lexical BM25, dense vectors, late interaction (ColBERT), and a six-layer MiniLM cross-encoder reranking BM25's top 100.
- **What we learned:** first evidence that deep reading has real value. The cross-encoder averages about 11% above BM25 and wins on 16 of 18 (published). Interpreting joint pair reading as important to generalization started our first gate (decisions 67, 78).
- **Unfavorable:** **loses on ArguAna and Touché-2020, claim and counterargument.** ArguAna is where the previous attempt's experiment failed (decision 66). The cross-encoder takes 6.1 seconds CPU or 450 ms GPU versus 20 ms BM25 on DBPedia, one million documents and 100 candidates, hundreds of times slower (published).
- **Source:** [BEIR, arXiv 2104.08663](https://arxiv.org/abs/2104.08663).

### monoT5 and “In Defense of Cross-Encoders”
- **Covers:** out-of-domain gains for cross-encoders of different sizes. Larger models improve greatly on unseen domains, and a dual encoder as first stage does not improve on BM25.
- **What we learned:** evidence for model size as a resolution axis (decision 72). Mean over eight BEIR datasets: BM25 43.4, 220M model 49.1, 3B model 51.4 (RankGPT table, published).
- **Unfavorable:** a 15× size increase gains only 2.3 points and costs tens of times more computation. If model size is what the chip must buy, feasibility at tablet power is critical.
- **Sources:** [In Defense of Cross-Encoders, arXiv 2212.06121](https://arxiv.org/abs/2212.06121) (abstract only), [RankGPT, arXiv 2304.09542](https://arxiv.org/abs/2304.09542) (table 1 read).

### RankGPT, RankZephyr, FIRST (listwise language-model reading)
- **Covers:** a large language model ranks windows of 20 candidates sliding by ten. GPT-4 averages 53.68 across eight BEIR datasets, exceeding monoT5 3B at 51.36. FIRST uses only the first token instead of a full permutation to reduce latency by 50%.
- **What we learned:** the highest ceiling for depth. A 7B model needs about 210 TFLOP per query for 100 candidates (rough), showing the scale of work mobile devices cannot do. We did not target this with the chip (decision 80, within tablet power).
- **Unfavorable:** the score is cloud GPT-4; the table does not establish equal quality for on-device 7B. On Touché, GPT-4 at 38.57 is below BM25 at 44.22.
- **Sources:** [RankGPT](https://arxiv.org/abs/2304.09542), [RankZephyr, arXiv 2312.02724](https://arxiv.org/abs/2312.02724) (abstract only), [FIRST, arXiv 2406.15657](https://arxiv.org/abs/2406.15657).

### ColBERT and PLAID (late interaction)
- **Covers:** separately produce query and document token vectors and match with MaxSim. Precomputing documents makes query-time computation small.
- **What we learned:** since documents are already on-device, precomputation may be suitable. PLAID reduces index size by a single-digit factor and CPU latency by 9–45× (abstract only).
- **Unfavorable:** averages only +2.5% over BM25 and wins on nine of 18. DBPedia's one-million-document index is 20 GB versus 0.4 GB for BM25 (published), a tablet storage burden.
- **Sources:** [BEIR table](https://arxiv.org/abs/2104.08663), [PLAID, arXiv 2205.09707](https://arxiv.org/abs/2205.09707) (abstract only).

### Reports of diminishing returns with depth
- **Covers:** quality as candidate count K rises. Elastic counts 72.6% of BEIR cases saturating, 20.2% declining after a peak, and 7.1% declining immediately; the 90% rule averages about 100 pairs. Databricks reports recall can decline with K and fall below first-stage retrieval due to phantom hits. DRUID reports six rerankers fail to beat BM25 on claim verification. Conversely one CheckThat! 2026 result reports small depth effects.
- **What we learned:** early in the attempt these changed direction: model size, rather than candidate count, appeared the rising axis (decisions 71, 72).
- **Unfavorable:** one axis of our premise that more computation finds more, candidate count, is weak. A stronger dense first-stage embedding reduces or reverses gains.
- **Sources:** [Elastic blog](https://www.elastic.co/search-labs/blog/elastic-semantic-reranker-part-3) (secondary), [Drowning in Documents, arXiv 2411.11767](https://arxiv.org/abs/2411.11767), [Language Model Re-rankers are Fooled by Lexical Similarities, arXiv 2502.17036](https://arxiv.org/abs/2502.17036) (abstract only).

### PRISM (software solution for mobile reranking)
- **Covers:** training-free on-device cross-encoder acceleration. Batch candidates, finalize or discard candidates with stable ranks at each layer, and stream layer weights from SSD. Reduces latency by up to 89.2% and memory by up to 91.3% on 0.6B–8B models, Apple M2 and RTX 5070 (published). Selecting five of 20 with 0.6B took 5,754 ms on Mac Mini, 96.3% of which was reranking.
- **What we learned:** evidence that on-device deep reading bottlenecks first, and a possible chip distinction, a scorer reducing candidates per layer (decision 73). We directly tested it on our model.
- **Unfavorable:** **it did not transfer to our small six-layer model.** Saving over 40% of intermediate multiplications preserved only 6.6 of the fully read top 10 (measured, decision 79). Its gains were for a deeper model. PRISM also already reduces latency in software, reducing the chip's role. It states sparse-attention accelerators do not suit short, dense reranking inputs.
- **Source:** [PRISM, arXiv 2510.15620](https://arxiv.org/abs/2510.15620) (EuroSys 2026, full paper read).

### PreTTR (document-side precomputation)
- **Covers:** precompute and store lower-layer document representations before cross-attention at indexing; compute only upper layers at query time. Up to 42× reranking speedup and 95–97.5% storage compression, varying by version (abstract only).
- **What we learned:** saved documents allow precomputation. Query-side reuse is at most 0.24%, so we discarded it (decision 76).
- **Unfavorable:** requires changing and retraining the model, increases storage, and recomputes changed documents. Not used in this attempt.
- **Source:** [PreTTR, arXiv 2004.14255](https://arxiv.org/abs/2004.14255).

## B. Integer inference and edge transformer chips

### I-BERT (integer-only transformer)
- **Covers:** approximates all BERT operations in integers, including GELU, softmax, and normalization, without floating point. INT8 inference is 2.4–4.0× faster than FP32 on a T4 GPU with equal or slightly better accuracy (published).
- **What we learned:** basis for an integer-only chip golden model. Our model uses small tables for softmax and GELU and integer square root for normalization (decision 77). Rank correlation with the original is 0.983, top-10 overlap 8.65 (measured, SciFact).
- **Unfavorable:** gain was measured on GPU INT8 tensor cores, a different question from our chip's energy.
- **Source:** [I-BERT, arXiv 2101.01321](https://arxiv.org/abs/2101.01321) (ICML 2021, full paper read).

### EdgeBERT, NVIDIA 5 nm prototype, SpAtten (edge transformer chips)
- **Covers:** **EdgeBERT** (MICRO 2021) runs BERT-like inference at 12 nm using sentence-level early exit and voltage/frequency control: 1.4 mm², average 86 mW, 7× less energy than unoptimized inference and 53× less than Jetson TX2 GPU (published). **NVIDIA's 5 nm prototype** runs 4-bit BERT at 1,711 inferences/s/W, 0.58 mJ/inference (abstract). **SpAtten** prunes attention tokens and heads per layer.
- **What we learned:** power evidence that BERT-class inference can run below 100 mW. Helped choose values for the same-process energy comparison in decision 76 (`survey-3-comparison-numbers.md`).
- **Unfavorable:** baselines are old, TITAN Xp, Jetson TX2, and Xeon, not current phone or tablet NPUs. We could not directly read EdgeBERT's absolute energy per sentence. A 5 nm 4-bit device cannot be directly compared with our 45 nm 8-bit design.
- **Sources:** [EdgeBERT, arXiv 2011.14203](https://arxiv.org/abs/2011.14203), [NVIDIA VLSI 2022](https://research.nvidia.com/publication/2022-06_17-956-topsw-deep-learning-inference-accelerator-vector-scaled-4-bit), [SpAtten, arXiv 2012.09852](https://arxiv.org/abs/2012.09852) (abstract only, MIT repository).

### Scaling numbers across processes: DeepScaleTool and Horowitz
- **Covers:** DeepScaleTool fits area, delay, and energy scaling coefficients from 130 nm to 7 nm to public silicon trends (10→7 nm error: area 1.7%, delay 2.5%, power 5%). Horowitz (ISSCC 2014) showed memory accesses much more expensive than operations at 45 nm: cache fetch 20 pJ, DRAM about 0.6 nJ per 8 bytes.
- **What we learned:** caution comparing 45 nm synthesis with 5 nm devices. Basis of our rough 0.3 pJ per multiply-add (decision 75).
- **Unfavorable:** we could not obtain the 45→5 nm coefficient; two scaling formulas differ 7× in 130→7 nm area (paper). Horowitz's 0.2 pJ 8-bit multiplier figure could not be read from the original because the figure font was broken.
- **Sources:** [DeepScaleTool, arXiv 2102.10195](https://arxiv.org/abs/2102.10195), [Horowitz ISSCC 2014](https://gwern.net/doc/cs/hardware/2014-horowitz-2.pdf).

## C. Vector search and near-storage search

- **ANNA** (HPCA 2022): product-quantization approximate nearest-neighbor search accelerator, TSMC 40 nm, 1 GHz, 17.51 mm² per accelerator; 2.3–61.6× CPU/GPU throughput and orders-of-magnitude energy improvement (published). **NDSearch** (ISCA 2024): graph search inside SmartSSD, 31.7× CPU (abstract). **REIS** (ISCA 2025): RAG search inside SSD, 13× performance and 55× energy (abstract). **Chameleon** (PVLDB 2024): FPGA search and GPU language model, up to 23.72× (abstract). **Falcon**, **Proxima**, and **IKS** were also read.
  - **What we learned:** index scanning, the first stage, has much accelerator and near-storage work. We chose **deep reading**, not the first stage, as chip work (decisions 73, 80). An index of one million vectors is hundreds of MB to several GB and fits tablet DRAM, so near-storage calculation has little benefit at our scale (rough).
  - **Unfavorable:** **no dedicated reranking chip was found.** Absence is not evidence; demand may be absent (decision 73).
  - **Sources:** [ANNA](https://yjyjlee.github.io/assets/pdf/hpca22_anna.pdf), [NDSearch, arXiv 2312.03141](https://arxiv.org/abs/2312.03141), [REIS, arXiv 2506.16444](https://arxiv.org/abs/2506.16444), [Chameleon, arXiv 2310.09949](https://arxiv.org/abs/2310.09949), [Falcon, PVLDB 2025](https://www.vldb.org/pvldb/vol18/p3797-jiang.pdf).
- **EdgeRAG** (software) and **DIRC-RAG** (compute in ReRAM): ways to address memory limits in edge RAG. Numbers could not be read. Sources: [EdgeRAG, arXiv 2412.21023](https://arxiv.org/abs/2412.21023), [DIRC-RAG, arXiv 2510.25278](https://arxiv.org/abs/2510.25278).

## D. Published mobile neural-device figures

- **Apple, “Deploying Transformers on the Apple Neural Engine”:** DistilBERT on iPhone 13, 128 tokens, batch one: 3.47 ms at 0.454 W, 9.44 ms at 0.072 W (manufacturer). The **only small-transformer figures with power available to us**. Used to estimate same-class neural-device energy density at 0.12–0.28 pJ/MAC (rough, `survey-3-comparison-numbers.md`). **Unfavorable:** 2.4–8× below our chip's rough 0.67–1.0 pJ/MAC. [Apple ML Research](https://machinelearning.apple.com/research/neural-engine-transformers).
- **Qualcomm AI Hub BERT-base and MiniLM-v2 profiles:** BERT-base, 384 tokens, 11.2 ms FP16 and 6.1 ms W8A16; 8 Elite Gen 5, 9.0 and 4.6 ms. MiniLM-v2, 128 tokens, 0.45 ms. All are time only, without power (estimated profiles). **What we learned:** basis of about 1 ms per small-model pair (rough, decision 71). **Unfavorable:** little chip role for small models. [HF Bert-Base](https://huggingface.co/qualcomm/Bert-Base-Uncased-Hf), [HF MiniLM-v2](https://huggingface.co/qualcomm/MiniLM-v2).
- **Community M4 ANE measurement and M4 Pro paper:** differ 9×, 0.29 versus 2.7 pJ/MAC. **Unfavorable:** no basis to assert neural-device energy definitively. [maderix](https://maderix.substack.com/p/inside-the-m4-apple-neural-engine-615), [arXiv 2511.13450](https://arxiv.org/abs/2511.13450).
- **On-device RAG on Snapdragon X Elite NPU** (arXiv 2606.11257): first end-to-end pipeline running embedding, reranking, and LLM generation on one NPU. Energy gain came from shorter time, not system power; system mean stayed 33 W. **What we learned:** evidence for measuring energy at matched device boundaries. [arXiv 2606.11257](https://arxiv.org/abs/2606.11257).
- **Intel NPU (Meteor Lake):** 11 TOPS INT8 (Intel). One independent test reports almost 4× slower than GPU at the same precision. **Unfavorable:** our proxy (decision 70) is weak, risking inflated relative gains. [Chips and Cheese](https://chipsandcheese.com/p/intel-meteor-lakes-npu), [AnandTech](https://at-web1.www.anandtech.com/show/21398/asrock-industrial-nuc-box155h-and-asus-nuc-14-pro-review-meteor-lake-ucff-pcs-bring-accelerated-ai/6) (secondary sources).
- **MobileBERT:** on Pixel 4, four-thread CPU, BERT-base 342 ms and MobileBERT 62 ms at 128 tokens. Our only published general-purpose processor measurement, from 2019. [arXiv 2004.02984](https://arxiv.org/abs/2004.02984).

## E. Approaches aimed at the same purpose

- **Search AI summaries (Google AI Overviews, AI Mode):** expand queries into multiple subqueries, query fan-out, and synthesize. Subquery and document counts are undisclosed (secondary). Unlike ours, the operator controls summary depth and queries go to a server. [Search Engine Land](https://searchengineland.com/guide/query-fan-out).
- **AI-service deep research (OpenAI, Perplexity, Gemini):** takes 5–30 minutes and usage counts depend on plan; OpenAI launch-time Plus was ten per month, now only Limited/Expanded/Maximum without numbers. Limits change frequently; secondary sources. This fits the motivating observation that many want it but computation is expensive. [BGR](https://bgr.com/tech/heres-how-often-you-can-use-deep-research-with-chatgpt-plus), [TechCrunch](https://techcrunch.com/2025/02/15/perplexity-launches-its-own-freemium-deep-research-product/).
- **On-device AI (Windows Recall, Apple Intelligence, Gemini Nano):** mostly handles material already on the device. Recall requires a 40 TOPS NPU and opt-in. We found no feature saving and deeply investigating web or community sources. [Microsoft](https://blogs.windows.com/windowsexperience/2025/10/02/npu-paves-the-way-toward-a-more-intelligent-windows/).
- **Decentralized community search:** Mastodon full-text search is opt-in and needs Elasticsearch; Lemmy uses local DB queries with no federated search (old source); Nostr relays interpret queries (NIP-50). This confirms the assignment's problem, “search is weak or relies on an operator's index.” [fedi.tips](https://fedi.tips/how-do-i-opt-into-or-out-of-full-text-search-on-mastodon/), [NIP-50](https://github.com/nostr-protocol/nips/blob/master/50.md).

## F. What was carried from the first attempt (one line each)

- **Closed `encounter` first gate** (decisions 64–67): deep reading achieved 1.70× only on SciFact and could not be distinguished on ArguAna. Writing a pass line without checking the instrument broke the experiment. This time the instrument was checked first (decision 78).
- **Spiral** ([ePrint 2022/368](https://eprint.iacr.org/2022/368)), **SimplePIR** ([ePrint 2022/949](https://eprint.iacr.org/2022/949)), **IVE** ([arXiv 2512.01574](https://arxiv.org/abs/2512.01574)): pillars of the first attempt's blind-library chip. Depending on method, processors already performed the same work and eliminated the chip's role (decisions 23–25). Not used for this topic. The lesson is that computation targeted for acceleration can disappear through protocol or existing devices; this survey repeatedly asked that question.
