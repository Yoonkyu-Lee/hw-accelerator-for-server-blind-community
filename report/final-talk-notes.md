# Final presentation: accessible version (eight slides, five minutes)

Slides are in `report/final-talk.pptx`, built on the original proposal, with English speaker notes for each slide. This document describes the structure and cross-checks slide statements against the record. Numbers were reduced so listeners can follow in five minutes, and retained numbers have explanations.

## Structure

| Slide | Title | One message | Numbers retained | Time |
|---|---|---|---|---|
| 1 | Title | We asked three times, and all three answers were “not yet” | None | 15 seconds |
| 2 | Problem, Motivation, Objectives (unchanged from proposal) | Without an operator my device must work. Is a chip needed to make that work cheap? | None | 25 seconds |
| 3 | We Tried Three Chips | Three chips: spam-proof verification, private search, deep reading | 2× and 5×, second attempt | 50 seconds |
| 4 | Does Reading Deeper Find Better Results? | Deep reading improves search results | +29%, +35%, 0.34 → 0.44 | 40 seconds |
| 5 | We Built the Chip and Checked It | We built circuitry that produces exactly the software's golden values | 13 modules, one layer, 10 minutes | 35 seconds |
| 6 | But the Chip Is Not Better | Laptop integrated graphics is much faster; memory is the reason | 16 seconds versus 0.9 versus 4.2, 19×, 0.7 seconds → 16 seconds | 45 seconds |
| 7 | When Is a Custom Chip Worth It? | Three conditions and where each attempt ran into a condition | None | 45 seconds |
| 8 | If We Did It Again | Measure before building. Choose work whose input is freshly created at a sensor | 0.83 seconds → 0.07 seconds | 45 seconds |

## Meaning of metrics (wording on slides)

- **Quality of the top 10 (nDCG@10):** between 0 and 1; at 1, all the best answers are at the top. Used only on slide 4.
- **Time to answer one query (seconds):** bar chart on slide 6. Lower is better.
- **Bit-exact to the golden model:** circuitry produces exactly the same numbers as the software golden result. Slide 5.
- Energy figures (J, pJ) and synthesis area were removed from slides. Only “it did not win on energy either” and “moving data costs 5–12× computation” remain. Answer questions with report figures.

## Cross-checking the three attempts (do slide statements match the record?)

The earlier version gave the attempts in the wrong order, calling private search first and theoretical discussion second. The user corrected this and the record was checked.

| Attempt | Location | Slide statement | Record checked | Match? |
|---|---|---|---|---|
| 1. Spam-proof verification and encoder chip (always-on home box) | Other repository `asu-eee-598-ahsml-fa26-notes/project` | A laptop is sufficient normally | That repository's `README.md`: “On an ordinary day the box is easy … a laptop NPU already meets the backlog goal” | Yes |
| | | The chip mattered only during a spam flood | Same source: “The box is defined by a spam flood: about 12,000 anonymous proofs per second” | Yes |
| | | A Raspberry Pi handled nearly all of it using a simple connection rule | `docs/chip.md` line 17, `LEDGER.md` D1, `journal/cp/CP35.md`: under connection policy a Pi 5 without a chip handles most regions and the band only a chip passes is narrow (model estimate) | Yes. Explain it is a model estimate if asked |
| | | Not stated: only one multiplier is RTL; the rest is a model | `README.md`: “Only the multiplier has RTL” | Answer if asked |
| 2. Private-search chip (anonymity) | This repository: `ideas/archive/blind-shelf`, `report/attempt2-private-search-report.md` | The circuit matched software exactly | First report: “bit-exact RTL to the golden model” | Yes |
| | | At most about 2× faster; line was 5× | First report line 9: operations handled by the chip are 35.6–55.1% of a lookup, so even zero time caps speedup at about 2.2×; pass line 5× | Yes |
| 3. Deep-reading chip (information discovery) | This repository: `ideas/dig`, `report/attempt3-deep-reading-report.md` | +29%, +35% | First-gate table in `ideas/dig/INTENT.md`: fiqa 0.343 → 0.441, arguana 0.454 → 0.613 | Yes |
| | | The small model did not help | Same table: small model is below cheap retrieval on three datasets | Yes |
| | | 13 modules, one layer of the actual model matches exactly | `DECISIONS.md` 123, 129. The layer with actual weights matched the all-16-bit golden model | Yes |
| | | 16 seconds versus 0.9 seconds (19×), 4.2 seconds | `DECISIONS.md` 125, 128: chip 16–17 seconds (estimated), integrated graphics 0.86 seconds, processor 4.2 seconds (rough from measurement) | Yes. Slide footnote says chip estimated and laptop measured |
| | | First estimate 0.7 seconds → 16 seconds | Sequence of calculations in `report/attempt3-deep-reading-report.md` section 6 | Yes |
| | | Moving data costs 5–12× computation | `DECISIONS.md` 128: arithmetic 44 mJ, external memory 234–522 mJ | Yes (5.3–11.9×) |
| Supplement: selection chip | This repository: `ideas/sift` | 0.83 seconds → 0.07 seconds, closed in half a day | `ideas/sift/INTENT.md`, `DECISIONS.md` 134–135 | Yes |

## Answers if asked

- “How much of the first attempt's chip was built?” One multiplier was synthesized in RTL; the rest is a model.
- “Did it run end to end at actual size?” No. Only one layer. Outer control for all 22 layers was not built.
- “What about energy?” Chip 18–28 J for 30 candidates (estimated); integrated graphics 9.9–39 J (measured, reference values). Boundaries differ, so do not claim superiority.
- “Why 30 candidates?” This point was chosen after seeing results because it was statistically indistinguishable from 100.
- “Compared with a same-class NPU?” We could not compare. This laptop's NPU could not run the model.
