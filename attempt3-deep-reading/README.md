# Attempt 3: deep reading, a chip that re-reads search results with a transformer

**In one line:** re-ranking search results with a 22-layer text encoder really finds better answers (+29% and +35% top-10 quality, measured), and we built the encoder in RTL bit-exact down to one full layer, but the laptop's integrated graphics does the job about 19× faster and the chip is not shown to be better on energy, because memory traffic, not arithmetic, dominates.

## Introduction

Attempts 1 and 2 failed in the same way. Without a server, work is spread across people, and one person's share is small, so it fits on an ordinary processor; a dedicated chip pays off where work concentrates. After a round of theory discussions we dropped anonymity as a goal and kept only one property: **what you search for and read never leaves your device.**

The new topic was computation-powered discovery on a handheld device. A search engine shows, shallowly, what its operator selected. Instead, your own device reads original sources deeply, against your own criteria: it takes the top 100 results of a cheap search and re-reads each one together with the query using a cross-encoder (a re-ranker). More computation should extract more from the same information. The target was a tablet-class device with about 2 W for the accelerator (assumed).

## Why we tried this

- **A smaller first test had failed, and taught us how to test.** A branch that matched related records twice broke its own measuring instrument: once cheap retrieval was already at the ceiling, once at the floor. So this time we first checked that cheap retrieval was neither at ceiling nor floor on seven datasets (measured), and wrote the pass line before seeing any deep-reading result.
- **The first gate passed** (measured, Core Ultra 9 185H laptop, 100 queries per dataset, nDCG@10, inputs truncated at 256 tokens):

| Dataset | Relationship | Cheap retrieval | Re-ranked by medium model | Change |
|---|---|---|---|---|
| fiqa | question and answer | 0.343 | 0.441 | +28.7% |
| arguana | claim and counterargument | 0.454 | 0.613 | +34.9% |
| webmasters | find the same question | 0.415 | 0.452 | +8.9% |
| scifact | evidence for a claim | 0.738 | 0.761 | +3.0% |

- The line was +10% on two datasets with different relationships; fiqa and arguana passed with 95% intervals above zero. The value comes from **reading with a large enough model**: the small 20-million-parameter model was worse than cheap retrieval on three datasets. So the chip had to run the medium model, `Alibaba-NLP/gte-reranker-modernbert-base` (about 150 million parameters, 22 layers). It is a text encoder, not a generative language model.

## What we built

- **Integer reference model** of the medium model with 8-bit weights. A per-token shift brings 84% of multiplications back to 8 × 8 (rough) while passing all three quality lines (measured): rank correlation 0.981, top-10 overlap 8.75 of 10, nDCG@10 0.397 against 0.403.
- **RTL, 13 modules**: `linear`, `dyn_shift`, `requantize`, `round_div`, `layer_norm`, `isqrt`, `rotary`, `interp`, `geglu`, `weighted_values`, `residual`, `mean_pool`, and the layer controller `layer`. Every module matches the reference bit for bit, and one full ModernBERT layer with the real weights of gte layer 1 (16 tokens, width 768, 12 heads) matches it too (measured, Icarus simulation, with the weight bundle described under "Run it"; the default test uses small synthetic layers). 64 deliberate mutations across twelve modules were all caught by the tests (measured).
- **Synthesis** of the modules with Design Compiler and FreePDK45, and a bottom-up energy estimate built from measured cycles and memory accesses (`emu/`).

## The doubts

- **Prior work was unfavorable from the start.** Gains from re-ranking more candidates usually saturate, and a current phone NPU reads one small-model pair in about 1 ms (rough conversion from a manufacturer's figures). At 0.3 pJ per multiply-add, 2 W allows only about 290 pairs per second for a large model even before memory (rough).
- **Every "distinctive structure" we proposed disappeared.** Dropping weak candidates at intermediate layers kept only 6.6 of the true top 10 (measured; the line was 9). Reusing query-side work saves at most 0.24%. Removing padding is a software fix (2% by sorting by length). We removed the claim that the chip has a unique structure.
- **A same-class device was already ahead on energy.** A three-year-old phone NPU runs a 66-million-parameter model on 128 tokens for 0.7–1.6 mJ (published), below our early chip estimate. Our 45 nm library cannot be compared directly with a 3–5 nm phone chip, and memory improves far less with process than logic does.
- **An independent review rejected our "2.0–7.8× less energy" figure**, because postprocessing energy, clock tree, wiring and control were missing and memory was a ratio rather than a count of accesses. Counting honestly made each estimate worse:

| Estimate | Per query (30 candidates) |
|---|---|
| First (ideal memory mapping, 0 W host) | 0.65–0.86 s (rough) |
| Second (real activity, memory ratio) | 2.55 s, 4.6–5.0 J (estimated) |
| Third (bottom-up: measured RTL cycles and bytes) | 36.6 s, 73 J (estimated) |
| One design revision (on-chip memory, clock gating assumed) | 16–17 s, 18–28 J (estimated) |

## The result, and why it is negative

- The pass line written in advance was 100 pairs per second at 2 W. The revised design reaches 1.8–1.9 pairs per second (estimated).
- For one 30-candidate query the chip needs 16–17 s and 18–28 J (estimated). The same laptop does it in 0.86 s and 9.9 J incremental (39.4 J package) on its integrated graphics, and in 4.2 s on all processor cores (measured, reference). **The chip is about 19× slower and is not shown to be better on energy.**
- The cause is memory. Arithmetic is 44 mJ per pair, but moving data to and from DRAM costs 234–522 mJ, 5–12× the arithmetic (estimated), because the current design re-reads the same activations for each batch of output channels, 4.13 GB per pair.
- In terms of our three conditions, the task clearly matters, but **ordinary chips are not bad at it**: a transformer is dense matrix multiplication, exactly what graphics and NPUs are built for.

Clock gating in the revision did not take effect in synthesis (estimated, Design Compiler), so 18–28 J holds only if it works. Only one of 22 layers was simulated; the loop over all layers was not built.

## Follow-up: a selection chip, closed in half a day

Token vectors stored at ingest time scored higher than 100 deep reads on three of four datasets (measured), so we asked whether a chip that scans those vectors and picks the top 10 (the proposal's streaming top-k candidate) was worth it. Measured before any circuit: simple processor code took 0.83 s per query over 100,000 documents, but a hand-written vector kernel took 0.068–0.081 s and 1.5–2.6 J incremental (measured), under the 0.3 s and 3 J lines written in advance. Storage, not arithmetic, was the bottleneck. We closed it without RTL. Judged from the first untuned code, we would have claimed a win. The baseline code is kept in [archive/ideas/sift](../archive/ideas/sift/).

## Run it

```
python tools/check.py attempt3-deep-reading rtl     # 13 RTL modules against the reference; layer runs four small synthetic layers
python tools/check.py attempt3-deep-reading model   # integer reference model tests
python tools/check.py attempt3-deep-reading emu     # cost and sizing models
```

**The real-weight layer test is not part of the default command.** By default `rtl/layer_vec.py` builds four small synthetic layers (8 tokens, width 128, 2 heads, fixed seed). Only when `DIG_GTE_BUNDLE` points to an integer coefficient ZIP of gte-reranker-modernbert-base does it run one real case: 16 tokens (`DIG_LAYER_L`) through layer 0 in the reference, then layer 1 through the RTL (`DIG_LAYER_DYN=1` for per-token shifts):

```
DIG_GTE_BUNDLE=<bundle.zip> python tools/check.py attempt3-deep-reading rtl
```

The bundle is not in this repository and could not be found on the development laptop when this was written. Building it needs packages outside the standard library (NumPy, ONNX, ONNX Runtime, tokenizers), the released ONNX model and tokenizer of `Alibaba-NLP/gte-reranker-modernbert-base` at the revision pinned in `model/params.py`, and SciFact for calibration: `emu/quality.py calibrate --modern` writes `modern-scales.json`, then `model/quantize.py --modern <model.onnx> <modern-scales.json> <bundle.zip>` writes the bundle. This route has not been rerun end to end since the restructure.

The full report with every number is in [archive/reports/attempt3-deep-reading-report.md](../archive/reports/attempt3-deep-reading-report.md); literature notes for this attempt are `archive/surveys/survey-3-*` to `survey-5-*`.
