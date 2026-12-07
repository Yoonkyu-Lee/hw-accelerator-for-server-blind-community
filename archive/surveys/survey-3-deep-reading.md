# Deep reading methods and their value

Survey date 2026-11-29. Task 1 in `work/instructions/dig-survey.md`. Labels: **paper figure** (original PDF read), **abstract level** (abstract or search summary only), **secondary source** (blog, news, anecdote), **rough** (my calculation), **transcribed** (inferred from scattered PDF tables). What was not found is identified. Nothing was run on this laptop.

## 0. First: reports that deeper reading brings little improvement

1. **Original BEIR paper**: a cross-encoder (6-layer MiniLM reranking BM25's top 100) beats BM25 on 16 of 18 datasets, but **loses on ArguAna and Touché-2020**. Both differ greatly in task shape from the training data (MS MARCO) (paper checked). ArguAna, where our previous estimate had both methods finding 1 of 150, is also a weakness here.
2. **Increasing depth K also turns downward**: Elastic's BEIR curves **saturate after a rapid rise in 72.6%**, **rise then fall after a peak in 20.2%**, and **fall from the start in 7.1%** (secondary source, internal research). Mean depth giving 90% of maximum benefit is about 100 pairs.
3. **Databricks "Drowning in Documents"**: even recent rerankers rise initially, then **recall falls as more documents are read and becomes worse than first-stage retrieval beyond a limit** (abstract, paper figure). The authors cite "phantom hits": high scores assigned to nonsensical matches.
4. **DRUID study (2025)**: six language-model rerankers **do not beat simple BM25** on claim-verification datasets. They fail when the correct answer uses different words from the query (abstract, paper figure).
5. Contrary evidence: another study found little effect of depth on performance (CheckThat! 2026, abstract level). Thus the size of the downturn depends on first-stage retriever, reranker, and data.

→ **Our premise that "more computation finds more" is weak along the depth (K) axis.** Some curves rise, others turn down. The rising axes are **model size and method** (section 2).

## 1. Representatives and value by family (reranking BM25's top 100; average nDCG@10 on 8 BEIR datasets)

RankGPT paper table 1 (paper figure, [arXiv 2304.09542](https://arxiv.org/abs/2304.09542), original checked). The eight are Covid, NFCorpus, Touché, DBPedia, SciFact, Signal, News, and Robust04.

| Method | Size | BEIR mean | Versus BM25 |
|---|---|---|---|
| BM25 (cheap method) | - | 43.42 | - |
| monoBERT (cross-encoder) | 340M | 47.16 | +3.74 |
| monoT5 (cross-encoder) | 220M | 49.07 | +5.65 |
| Cohere Rerank-v2 (commercial) | Undisclosed | 49.45 | +6.03 |
| monoT5 | 3B | 51.36 | +7.94 |
| gpt-3.5-turbo (listwise, generates permutation) | Undisclosed | 49.37 | +5.95 |
| gpt-4 (listwise, only top 30 arranged by gpt-3.5) | Undisclosed | 53.68 | +10.26 |

- **Increasing size 15-fold raises the mean only about 2.3 points** (monoT5 220M to 3B). gpt-4 gains another 2.3 points over 3B. Computational costs in this table differ much more (section 2).
- Results differ by dataset. On Touché (claims and counterarguments), BM25 is 44.22, monoT5 220M 30.82, 3B 32.41, gpt-4 38.57: **all below BM25** (table 1). ArguAna is not in this table.
- In Defense of Cross-Encoders says bigger models improve **much more on unseen domains** (only slightly within a dataset), cross-encoders substantially beat same-size dual encoders, and **using a dual encoder as first stage is no better than BM25** ([arXiv 2212.06121](https://arxiv.org/abs/2212.06121), abstract level).

### 1.1 Cross-encoder (read both items together)
- **BEIR's cross-encoder (6-layer MiniLM, 384 dimensions, BM25 top 100)**: mean **+11%** versus BM25 over 18 datasets, winning 16. Losses: ArguAna and Touché-2020 (paper checked, inferred from scattered tables). SciFact BM25 0.665, cross-encoder 0.688, +0.023 (transcribed). On one million DBPedia items, BM25 latency 20 ms, **BM25 + cross-encoder 450 ms GPU, 6,100 ms CPU (8-core Xeon Platinum 8168)** ([BEIR, arXiv 2104.08663](https://arxiv.org/abs/2104.08663), paper figure).
- **Operations per pair (rough)**: 6-layer MiniLM (hidden 384, FFN 1536) has 4×384²+2×384×1536 ≈ 1.77 million in-layer weights per layer, about 10.6 million over six (excluding embeddings). About 21 MFLOP per token; at 256 tokens, adding attention gives **about 6 GFLOP per pair** (about 3 GFLOP at 128 tokens). 1,000 candidates need about 6 TFLOP. Compared with our earlier 21–45 ms per pair (CPU, measured), the laptop CPU achieved about 130–290 GFLOPS per pair (rough).
- A 0.6B model (Qwen3-Reranker family) has 28 layers, about 15 million weights per layer, with layer weights over 70% of the total (PRISM, paper figure). The same calculation gives tens to hundreds of GFLOP per pair (rough).
- Query and candidate require **one independent forward pass per candidate**, so latency is linear in candidate count (PRISM).

### 1.2 Late interaction (ColBERT family)
- **BEIR mean +2.5% versus BM25**, wins on only 9 of 18 datasets (weaker than cross-encoder; BEIR table, paper figure). BEIR authors interpret cross-attention-like MaxSim as important for out-of-domain generalization.
- **Large storage**: for one million DBPedia items, BM25 index 0.4 GB, ColBERT 20 GB (BEIR table, paper figure). For 20 million Wikipedia passages, ColBERT 650 GB, PLAID 65–110 GB (presentation, secondary source). Tens of GB for 100,000–1 million posts burdens a tablet (rough).
- PLAID reduces latency by 2.5–7 times on GPU, 9–45 times on CPU, and index size by a single-digit factor (abstract level, LoTTE, not BEIR).
- A recent dedicated MaxSim GPU kernel: naive implementation uses only 5–18% of HBM bandwidth, and scoring 100,000 candidates falls from 268 ms to 1.2 ms (TileMaxSim, abstract level). This is **memory-bandwidth-bound work**.

### 1.3 Listwise reading with language models
- RankGPT: generate permutations in a 20-candidate window sliding by 10. RankZephyr 7B uses the same settings (window 20, stride 10, top 100) (paper figure, abstract level).
- **FIRST** uses only first-token probabilities instead of generating the entire permutation, **reducing latency 50%** while maintaining performance (paper claim, [arXiv 2406.15657](https://arxiv.org/abs/2406.15657), first page checked).
- **Operations per query (rough)**: if a 7B model reads 100 candidates × about 150 tokens ≈ 15,000 tokens, 2×7B×15,000 ≈ **210 TFLOP** (excluding decoding). By the same calculation 100 candidates for a 6-layer MiniLM cross-encoder need about 0.6 TFLOP. Listwise reading is therefore **about 350 times** heavier (rough). At a few effective TFLOPS on a mobile device, tens of seconds per query (rough).
- Highest quality (gpt-4 in table above). But that gpt-4 is a cloud API; the table does not show whether an on-device 7B reaches the same value.

## 2. Quality versus candidate count K: rise then fall?
- **Elastic (secondary source, internal research)**: multiple rerankers and datasets on BEIR show three patterns: (1) rapid rise then saturation 72.6%, (2) rise then decline after peak 20.2%, (3) decline from start 7.1%. The strongest reranker improves consistently with depth. Weaker models decline as more **false positives** enter candidates. Stopping at 90% of maximum benefit reduces cost about 3-fold, at average depth about 100 pairs. Where first-stage recall saturates at low depth, reranking depth is shorter too. Another study comparing depths 50, 100, and 200 generally finds a large gain at 50 and near saturation thereafter ([Elastic blog](https://www.elastic.co/search-labs/blog/elastic-semantic-reranker-part-3)).
- **Databricks**: recall@10 rises initially as K increases, then falls below first-stage retrieval beyond a limit. This occurs in averages over both academic and enterprise data (paper figure, figure caption in original checked, [arXiv 2411.11767](https://arxiv.org/abs/2411.11767)). The same paper says a stronger first stage (modern dense embeddings) diminishes or reverses reranking gains.
- **Meaning for us**: increasing candidates into the thousands to find more is closed unless the model is very strong. Evidence for a chip buying "10 times as many candidates" is weak. What it should buy is **running a larger model for the same wait** (model-size axis in section 1). This means recasting our prior estimate's "the deeper we look, the more we find" along model size (estimate).

## 3. Ways to shrink models and what is lost
| Method | What it does | Quality loss and evidence |
|---|---|---|
| Distillation | Large reranker (LLM) into small cross-encoder | A 2026 preprint (arXiv 2607.11933) combines LLM-to-cross-encoder distillation and 4-bit quantization, but figures not read (abstract level) |
| INT8/4-bit quantization | Reduce weight and activation precision | Elastic ELSER v2: dynamic INT8 quantization improves speed but **some layers have disproportionately large errors** (secondary source). Intel fastRAG provides a cross-encoder quantization script but figures not read. One personal note claims 10–15% precision loss in noisy top 3 for small rerankers, ONNX-INT8 about 50% additional speed (**anecdotal, not evidence**). PRISM says below 4 bits actual speedups are difficult for prefill-dominated work |
| Early layer exit | Skip later layers when confident | SIGIR 2025 paper proposes training-free early exit (exclude some candidates in one list filter) (abstract level). PRISM claims retraining is usually required |
| **Prune candidates between layers (PRISM)** | Reranking only needs relative order, so **confirm or discard candidates whose order has stabilized at an intermediate layer**. No training | Maintains precision while reducing **latency up to 89.2%, peak memory 91.3%** (Apple M2 Mac Mini, RTX 5070 Laptop, 0.6B–8B rerankers, paper figure). Latency down 11.6–51.0% in three actual on-device applications (paper figure). A **competitor already possible in software** |
| Precompute document side (PreTTR) | Precompute and store document representations at indexing in lower layers before cross-attention starts; use upper layers at query time | **Up to 42 times** reranking stage (TREC WebTrack 2012), similar P@20. Storage compression 95% (v2) or 97.5% (ar5iv version), varies by version (paper figure, abstract level). Requires modifying model with attention mask during training. **Usable in our situation because documents are stored on device** (my estimate) |
| Compute query side once | Avoid repeating query representation for each candidate | In cross-encoders query tokens attend to candidates from first layer, so **only lower layers can be shared** (requires a change like PreTTR). No evidence found here for sharing a query prefix in decoder rerankers |

- **Reality of on-device reranking**: a 0.6B cross-encoder selecting 5 of 20 candidates took **5,754 ms on Mac Mini, reranking 96.3% of total latency**, peak memory 1,184 MiB (PRISM, paper figure). Keyword and embedding search appear to take 8 ms and 211 ms respectively (figure 1 scattered, inferred, transcribed). Thus deep reading is the first bottleneck on mobile devices.
- **PRISM's counterargument**: sparse attention and token pruning assume redundancy in long inputs (long context), while **reranking inputs are short and dense, leaving little benefit from token sparsity** (paper). A chip imitating attention-sparsity accelerators (SpAtten family) therefore does not fit (see `survey-3-accelerators.md`).

## 4. Evidence unfavorable to our premise
1. BEIR's +11% is mean nDCG. It differs from finding something a person would check (rough). Our previous SciFact estimate of 1.70× came from a rare-answer setting on one dataset.
2. Increasing depth turns downward (section 0). The rising axis is model size, costing tens to hundreds of times more computation (1.3).
3. Cross-encoders lose on data with different relationships, such as ArguAna and Touché. No evidence one model wins all the assignment's "two or more types of relationship."
4. A strong dense embedding first stage reduces or reverses reranking gains (Databricks). Today's stronger cheap methods make this less favorable.
5. Software (PRISM) already reduced latency by up to 89%. The chip's share shrinks accordingly.

## 5. Not found
- Reliable quality-loss figures for INT8 and 4-bit rerankers (only blog anecdote).
- Training-free way to eliminate repeated query-side computation in a cross-encoder.
- Time for one MiniLM-class cross-encoder pair on a tablet-class device (extrapolation from Qualcomm BERT-base is in `survey-3-devices.md`).
- Could not cleanly read cross-encoder nDCG for each of BEIR's 18 datasets from scattered original tables. ArguAna BM25 0.315 versus cross-encoder about 0.31, Touché 0.367 versus about 0.27 only agree roughly with my memory and inference from the table: **check the original table again before use**.
