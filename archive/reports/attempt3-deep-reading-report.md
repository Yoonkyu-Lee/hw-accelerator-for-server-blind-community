# Second report: discovery powered by computation (dig)

2026-11-30 01:30 UTC, final version of the 12-hour assignment. Unfinished work is identified as unfinished. Number labels: **measured** (run on this Core Ultra 9 185H laptop), **estimated** (synthesis and tool values), **rough** (calculation only), **published**. Raw data is in `work/measurements/dig/`, original research documents are `survey-*.md` in this folder, and judgments are in `DECISIONS.md` 68–129. `python tools/check.py` passes on merged main (ca61df1), measured.

## In one sentence

A handheld device directly and deeply reads original sources against my own criteria instead of an operator's selections, finding more. Measurements show that deep reading adds value when performed by a 22-layer, 150-million-parameter encoder. An integer chip running the encoder was made bit-exact through one layer, but we did not show that it performs the same work better than existing devices.

## What we do and do not claim

- Claimed: deep reading with a sufficiently large model finds more than cheap search (measured on four datasets). Twelve chip modules and one layer match the integer golden model bit for bit (measured).
- Not established: a chip is needed. It missed the prewritten target of 100 pairs/s at 2 W, achieving about 1.8 pairs/s (estimated), is slower than this laptop's integrated graphics, and cannot be claimed better on energy.
- Record failures unchanged: a smaller model missed the pass line by 0.002. Intermediate candidate dropping was closed twice. “Deeper indexing at ingestion finds more” did not hold as a general claim. Chip energy was recalculated three times; the initial estimate was 20–50× optimistic, from 0.65–0.86 seconds for 30 candidates to 16–37 seconds.

## 1. Does deeper reading find more? (first gate, passed)

Pass lines and the verdict configuration were written before results. Quality is nDCG@10, 100 queries per dataset, reranking the top 100 from cheap retrieval combining lexical search and small embeddings. Input is 256 tokens. All measured.

| Dataset | Relationship | Cheap | Small model (20M), 100 | Medium model (150M), 100 | Medium vs. cheap |
|---|---|---|---|---|---|
| fiqa | Question and answer | 0.343 | 0.326 | 0.441 | +28.7% |
| webmasters | Find same question | 0.415 | 0.373 | 0.452 | +8.9% |
| scifact | Evidence for a claim | 0.738 | 0.695 | 0.761 | +3.0% |
| arguana | Claim and counterargument | 0.454 | 0.472 | 0.613 | +34.9% |

- The small model is worse than cheap retrieval on three datasets. Value comes from a sufficiently large model, not deep reading itself.
- Another person, Sol, independently recalculated the table from the original data and confirmed it.

## 2. How far can work be reduced? (amount read × computation per pair)

Measured eight models, three input lengths, and four candidate counts with the same instrument (quality measured, multiplication counts rough).

| Operating point | Mean nDCG@10 across four datasets | Multiplications per query | Note |
|---|---|---|---|
| Medium model, 256 tokens, 100 candidates | 0.566 | About 2.48 trillion | Original baseline |
| Medium model, 256 tokens, 30 candidates | 0.557 | About 740 billion | 95% interval for difference from baseline crosses zero on all four. **Chip operating point**, selected after results |
| Medium model, 256 tokens, 10 candidates | 0.537 | About 240 billion | Differs on fiqa and arguana |
| ettin 68M, 256 tokens, 100 candidates | 0.544 | About 1.17 trillion | 0.002 short of 0.546 pass line |
| ettin 32M, 256 tokens, 10 candidates | 0.532 | About 29 billion | Lower-tier point |
| Truncate length to 128 | 0.508–0.519 | | All models lose 0.03–0.06 |

- Five older small rerankers (MiniLM, jina v1, mxbai v1) lose even to cheap retrieval. The publisher's ranking, ettin 68M above the medium model, was not reproduced on our data.
- Closed paths: intermediate-layer candidate dropping failed in both six- and 22-layer models; scores become reliable only in the final third. Adding a small model as an earlier stage was worse at 0.506 and 0.550.

## 3. Pre-reading at ingestion (borderline, and dataset-dependent)

At ingestion, generate and store a vector per token (LateOn, the same 22-layer backbone), then perform only cheap comparison (MaxSim) at query time. All measured; multiplication counts rough.

| Configuration (100 fixed candidates) | fiqa | webmasters | scifact | arguana | Mean | Multiplications per query |
|---|---|---|---|---|---|---|
| Deep read 100 | 0.441 | 0.452 | 0.761 | 0.613 | 0.566 | 1 |
| Token vectors only | 0.461 | 0.482 | 0.771 | 0.440 | 0.539 | About 1/1,000 |
| Token vectors (int8) + deep read 10 | 0.455 | 0.459 | 0.772 | 0.555 | 0.560 | 1/10 |

- Only one configuration barely reached the prewritten pass line: mean no more than 0.01 lower and multiplications at most one fifth. The same configuration in fp16 fell short by 0.002.
- On three datasets, ingestion-time token vectors alone exceed 100 deep reads. On counterargument finding (arguana), they are below even cheap retrieval, and query-time deep reading wins.
- The ingestion-depth ladder over the full corpus—lexical search, static embeddings, small encoder, medium encoder, two token-vector models—missed its pass line. On scifact token vectors exceed the small encoder by 0.22, but tie on arguana, and tiers do not rise monotonically. Query length was corrected and the experiment repeated once; verdict unchanged.
- State only this: the same encoder chip raises depth in two places, document reading at ingestion and a few deep reads at query time; which adds value depends on the relationship. Ingesting one document costs 18.6–25.6 billion multiplications (rough) and 20–28 KB storage (int8, measured).
- MaxSim itself is not a chip justification. It is one tenth to one hundredth of one deep-reading pair, and storage reads bottleneck it (research).

## 4. Integer golden model

- The small MiniLM model works with 8-bit weights and 8-bit activations.
- The medium model collapses with 8-bit activations, rank correlation 0.253 with floating point. With 16-bit activations (W8A16), it passes three lines: rank correlation 0.996 (200 pairs), top-10 overlap 9.60, and nDCG@10 0.408 versus 0.403 (measured; calibrate on scifact, evaluate on fiqa).
- Cost: 95% of multiplications are 16×8, and that dot product consumes about 1.8× 8×8 energy (estimated).
- Narrowing locations requiring 16 bits leaves only 2.4% 8×8. Returning projection inputs to 8 bits using per-token power-of-two scaling, maximum scan and shifting in the chip, passes all three lines: rank correlation 0.981, overlap 8.75, nDCG@10 0.397 versus 0.403. On arguana, not used for calibration, overlap is 9.10. Now 84% of multiplications are 8×8 (quality measured, counts rough). Adopted as chip golden model, one added mechanism.

## 5. Chip

- Shape: parallel dot-product lanes, each with 16 multipliers, an adder tree, and one accumulator; each fixes a different output channel's weights in registers and broadcasts the same activations to all lanes. This matches prior designs NVDLA, A3, SpAtten, and EdgeBERT; EdgeBERT reports 16 multipliers as energy-optimal (published).
- Twelve modules match the golden model bit for bit (measured, zero Icarus warnings): requantize, linear (8- and 16-bit activations), layer_norm, weighted_values (one attention row), interp (table interpolation), round_div, isqrt, rotary, geglu, mean_pool, residual, dyn_shift (per-token shifting).
- Top-level control for a whole layer: all activation memory matches bit for bit at the target model's actual first-layer weights (16 tokens, width 768, 12 heads), measured. One dot-product lane takes 5,565,456 clocks; 16 lanes take 819,216, one 6.8th. Activation reads fall from 161.6 MB to 11.2 MB, one 14.5th. Projection takes 78% of clocks at 16 lanes.
- Synthesis (estimated: Design Compiler V-2023.12, gscl45nm, 4 ns, default activity, modeled interconnect). All meet 4 ns.

| Module | Area µm² | Dynamic power |
|---|---|---|
| 8×8 dot-product lane | 51,128 | 5.27 mW (1.32 pJ per multiplication, rough) |
| 16×16 dot-product lane | 90,502 | 15.32 mW (3.83 pJ) |
| requantize | 30,277 | 7.82 mW |
| layer_norm | 71,395 | 7.59 mW |
| mean_pool | 22,360 | 1.41 mW |
| residual | 15,661 | 3.88 mW |
| isqrt | 9,818 | 0.83 mW |
| rotary | 8,136 | 2.05 mW |
| round_div | 3,506 | 0.71 mW |
| dyn_shift | 2,813 | 0.33 mW |

- The wide requantization multiplication (48-bit × 40-bit) initially missed timing by 0.42 ns. Splitting in two worsened it (−0.95); four partial products met timing at +1 clock latency. Before and after were retained.
- Per-token shifting occupies about 5% of one dot-product lane's area.
- Design Compiler figures for one attention row, GeGLU, and table interpolation, and actual-value activity, were not obtained. A change removing tables from flip-flops passed module tests but was not merged because top-level simulation did not finish in 25 minutes; retained as a patch. Thus merged RTL retains tables in flip-flops for one attention row and GeGLU (0.90 and 0.18 mm² estimated by Yosys, mostly tables).
- Mutation tests (measured with corrected tool): 64 mutations in the twelve modules excluding top level, all 64 caught, zero compile failures and zero survivors. The previous tool counted compile failures as caught; the corrected tool found an unnecessary register stage in a dot-product lane, which was removed. Eleven top-level mutations could not be run. The top level with per-token shifting matched only small configurations; the actual-weight layer matched the all-16-bit golden model.
- Independent review found the shift-module counter was ten bits and could not hold actual width 1,152 (tests checked only 128), and the mutation tool counted compile errors as “caught.” Both were fixed before merge.

## 6. Expected specification and comparison: chip claim failed

The calculation was performed three times, becoming worse each time. Preserve the sequence.

| Calculation | Per pair | Per query (30 candidates) | Included |
|---|---|---|---|
| First (rough) | 43–57 mJ | 0.65–0.86 seconds | Good memory mapping chosen by AccelForge, default activity, 0 W host |
| Second (estimated) | 148–168 mJ | 2.55 seconds, 4.6–5.0 J | Multiplications by width, real activity, memory ratio from first, 0.5 W host, ten postprocessing units assumed |
| Third (estimated, bottom-up) | 2.44 J | 36.6 seconds, 73 J | Measured RTL stage cycles and bytes read/written, synthesized power per module, CACTI high-performance cells, DRAM 40 pJ/bit |
| One design revision of third (estimated) | 0.62–0.92 J | 16–17 seconds, 18–28 J | Low-leakage on-chip memory 512 KiB–1 MiB; weight-lane register clock gating assumed |

| Comparison device (this laptop, measured, reference) | 30 candidates | Energy |
|---|---|---|
| Integrated graphics | 0.86 seconds | 9.9 J idle-subtracted incremental / 39.4 J package total |
| All processor cores | 4.2 seconds | 57.8 J / 205.7 J |

- **The prewritten target of 100 256-token pairs/s at 2 W is missed.** Even the revised design achieves 1.8–1.9 pairs/s (estimated).
- **The chip takes 19× longer than integrated graphics and cannot be claimed better on energy** (18–28 J versus 9.9–39 J; different boundaries make the comparison itself loose). It uses less energy than the processor.
- The reason is memory, not computation. Arithmetic per pair is 44 mJ and postprocessing 13 mJ, but even the revised design spends 234–522 mJ on external DRAM reads and writes and 266–277 mJ on the host. Current RTL rereads the same activations for each output-channel batch, 4.13 GB per pair. Prior research (`survey-3-architecture.md`) had already said multiplication is 2–9% of power and memory determines the result; we recorded it but used a ratio in the calculation anyway.
- Independent review (`survey-5-specification-review.md`) identified optimism in the first and second calculations; bottom-up calculation confirmed it.
- Of the revision's two assumptions, clock gating was not established by synthesis. Design Compiler on top-level control alone (estimated, one lane, lower modules black-boxed): 0.489 mm², 24,448 flip-flops, mostly 18,432 weight-lane register bits; 356.7 mW dynamic, likely below real activity; +1.12 ns at 4 ns. Even with `compile -gate_clock`, zero registers were gated; it did not work with this library and configuration, and the reason was not determined. Thus revised 18–28 J applies only “if clock gating works”; otherwise it lies between this and the prerevision 31–103 J line.
- Only one design revision was made, with no further sweep. Next steps are clear: keep a token batch's activations on-chip and revise channel-loop tiling, increase lanes to eliminate rereads, and use 4-bit weights. Outside this assignment.
- Laptop measurements were taken while another session's simulation ran continuously: idle power 34.8 W, varying 33.6–38.1 W. Three waits found no quiet period. The meter boundary is the processor package. The NPU could not finish the first batch of this model within 180 seconds. No same-class neural-device comparison was completed. One published figure: Snapdragon X Elite NPU indexing costs about 2.1 J per chunk for the whole laptop, rough from a paper, at a different boundary.
- The resolution map (three corpus sizes × three waits × four datasets and mean) was rerun with bottom-up values. Under the same 2 W limit, both laptop devices are outside budget and the chip runs slowly within it. Without the budget, integrated graphics is equal or better in every cell.

## 7. Limitations

- Samples are 100 queries each. The 30-candidate operating point and lower ettin tiers were chosen after results.
- Energy is estimated from synthesis and tools. There is no placement and routing, clock tree, or memory macro. Process is a 45 nm educational library.
- One actual-size pair was never run through all 22 layers. RTL simulation of one actual-size layer with 16 tokens takes ten minutes (measured). Verification was split across modules and one layer with actual weights. Outer 22-layer control and scoring-head connection were not built. Full actual-size verification belongs on an FPGA; no equipment was available this time.
- The ettin scoring head could not be compared with the reference implementation. The golden result used by the top-level test separately assembles the model's layer order; the model has no separate one-layer function. Review confirmed both computations bit-exact but they may diverge later. Testbench memory holds only up to 16 tokens.

## 8. Lessons and what to try again

- There were three attempts. The first was a spam-proof verification and encoder chip in another repository (`asu-eee-598-ahsml-fa26-notes/project`): a laptop sufficed normally and a protocol alternative, connection rules, removed most of the spam-flood justification (that repository's CP35, model estimate). The second was this repository's private-search chip for anonymity and missed the 5× line (`attempt2-private-search-report.md`). The third is this report's deep-reading chip for information discovery.
- An accelerator stands where valuable work and work structurally difficult for general devices overlap and cannot be avoided by a cheaper path. The first could be avoided by protocol rules; the second used operations difficult for general devices but did not establish workload value; the third measured workload value but the work was matrix multiplication, what NPUs do best.
- Data movement, not arithmetic, determines the result (section 6). Build energy estimates from measured access counts, and build that model before RTL.
- Computation generally bought quality at ingestion (section 3). Query-time deep reading added value only for hard relationships.
- Next examine a “selection chip” rather than a “reading chip”: scan and compare compressed token vectors stored per document near storage, select the top few, and use deep reading only on candidates whose order is uncertain. Evidence from this work: saved representations beat deep reading on three datasets, and reading rather than multiplication bottlenecks the work (1,000 candidates: reads 0.33–3.3 mJ versus multiplications 0.29–0.39 mJ, estimated). It may diverge from general devices when the corpus grows and the index no longer fits in memory, 2–3 GB for 100,000 documents.
- This is a hypothesis (`survey-5-workload-properties.md`, `survey-3-late-interaction-chip.md`). No hardware precedent was found, and processor vector instructions win when the index fits in memory. The first gate measures where bytes read and quality are determined on a real device with the best processor implementation, with a prewritten pass line.
- If choosing a new topic: the three attempts left three criteria. Work value is established first. General devices are structurally poor at it, because arithmetic is absent, access and control depend on data, or the device must sit where data originates. It cannot be eliminated by precomputation or storage because input is new each time. Search failed the third: more precomputation helped. Of four candidates researched against these criteria (`survey-5-alternative-topics.md`), recommend read alignment beside a handheld sequencer and rare-event detection on a wearable. On-device proof generation ranked lower because phones already take 0.5–18 seconds (publisher measurements) and the first attempt's NTT cannot be reused directly; general processors already handle stream filtering well. In either case, before chips, split and measure the entire work and compare against the best general implementation at the same boundary.
