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
| 1. Spam-proof verification and encoder chip (always-on home box) | Other repository <https://github.com/Yoonkyu-Lee/asu-eee-598-ahsml-fa26-notes>, folder `project/` | A laptop is sufficient normally | That repository's `README.md`: “On an ordinary day the box is easy … a laptop NPU already meets the backlog goal” | Yes |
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

## Expected questions and answers

Short answers for the Q&A after the talk. Every number here was checked against the record. Labels: measured (run on our laptop), estimated (synthesis or model), published (someone else's paper).

### Most likely

**Is this a failed project?**
The chip claim failed. The work did not: we measured the task's value, built and verified the circuit, and found exactly where it loses. A negative result with evidence is still a result, and it changed how we would choose a topic.

**Why is the chip 19 times slower? Is it just a poor design?**
Partly our design, partly the task. Our layer re-reads the same data for every group of output channels, about 4 GB per document pair (measured in RTL simulation, scaled). A better memory layout would help. But this task is dense matrix multiplication, which is what graphics chips and NPUs are built for. We also used a 45 nm educational library against a modern laptop chip.

**Is 45 nm against a modern process a fair comparison?**
No, and we say so. It favors the laptop. Scaling would not rescue us, though: most of our energy is memory traffic, and memory improves much less with process than logic. Published numbers give about 3x for an 8-bit multiply from 45 nm to 7 nm, but only about 1.3x for a small SRAM read.

**What about energy? Slow is fine if it uses less power.**
We could not show an energy win either. Our estimate is 18 to 28 J per search. The laptop's built-in graphics measured about 10 J above idle, or 39 J for the whole package. The boundaries differ, so we only claim "not shown to be better".

**Which numbers are measured and which are estimated?**
Laptop time and power are measured on our machine. Search quality is measured. Chip numbers are estimates: cycle counts and memory accesses come from RTL simulation, power from synthesis, memory energy from a memory model. There is no layout and no silicon.

### Verification

**What does "bit-exact" mean?**
We wrote an integer reference model in Python. For the same inputs, every value the circuit produces equals the reference, bit for bit. We checked this for 13 modules and for one full layer of the real model with its real weights.

**You verified one layer. Can you claim the whole model works?**
No, and we do not. The 22 layers use the same circuit with different weights, so one layer is strong evidence, not proof. The loop over 22 layers was not built. Full-length simulation would take days. An FPGA would be the next step.

**What were the two bugs the review caught?**
A counter that was 10 bits wide but had to count to 1,152, and a testing tool that counted compile errors as caught bugs. Both were found by someone other than the author.

### The workload

**Plus 29 percent compared with what?**
Compared with a normal fast search: keyword matching plus a small embedding model. We take its top 100 results and let a larger model re-read them. Quality is the standard top-10 score, nDCG@10, on 100 questions per dataset. The pass line was written before measuring.

**You used four datasets. Why show two?**
The other two improved less: plus 9 percent and plus 3 percent. Our pass line asked for at least 10 percent on two different kinds of task, and those are the two that passed. All four are in the report.

**Why does a small model not work?**
We tested eight public models. The small ones, around 20 million parameters, were worse than plain search on three of four datasets. The closest smaller model missed our pass line by 0.002, and we did not move the line.

### The first two attempts

**Attempt 1: is "a Raspberry Pi survived" a measurement?**
It is a model estimate, not a measured attack. With a rule that limits unknown connections and drops a connection on its first bad proof, the model shows a Pi 5 without the chip surviving except in a narrow band of attack rates.

**Attempt 1: how much of that chip was built?**
One block in RTL: a 254-bit modular multiplier, synthesized at 45 nm. The rest of that chip was modeled.

**Attempt 2: why was 2x the limit?**
The chip covered only about 35 to 55 percent of the work for one query. Even if that part took zero time, the whole could be at most about 2.2 times faster. Our pass line was 5 times.

### Looking ahead

**Where do the three conditions come from? Are they general?**
They come from our three failures, so they are lessons, not a theorem. They are consistent with what the accelerator literature shows: the task matters, general hardware is structurally poor at it, and there is no cheaper software or protocol fix.

**Why would DNA reads or heart monitoring pass?**
We have not tested them. They are candidates because the data arrives fresh from a sensor and cannot be prepared ahead of time. There is prior work with large reported gains (published, mostly estimated), but also strong objections: a low-power microcontroller already detects heart events at about 13 microwatts (published, silicon). They need the same first test.

**Why did you close the fourth idea so quickly?**
Because we measured the best processor version first. Simple code took 0.83 s per search. A hand-tuned version using vector instructions took 0.07 s (measured). Our pass line was 0.3 s, so the processor was already enough.

### Answers to keep consistent

- On energy, always say "not shown to be better". Never say the chip wins on energy.
- If asked about the two datasets that are not on the slide, give the numbers (plus 9 percent, plus 3 percent) right away.
- Questions about attempt 1 are best answered by whoever worked in that repository.
- "Who did what" is not covered here. Decide it before the talk.
