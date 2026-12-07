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

Spoken answers for the Q&A after the talk. Every number was checked against the record. Labels: measured (run on our laptop), estimated (synthesis or model), published (someone else's paper).

### Most likely

**Is this a failed project?**
The claim that we need a special chip did fail, but the work itself did not fail. We measured the value of the task, we built and verified the circuit, and we found exactly where it loses, so we think a negative result with evidence is still a useful result.

**Why is the chip 19 times slower? Is the design just poor?**
It is partly our design and partly the task. Our design reads the same data again for every group of outputs, which a better memory layout could reduce. However, this task is mostly matrix multiplication, and graphics chips and NPUs are built exactly for that, so it is a hard task to win.

**Is 45 nm against a modern chip a fair comparison?**
It is not a fair comparison, and it favors the laptop. However, a newer process would not save our design, because most of our energy goes to memory, and memory improves much less than logic when the process gets smaller (published: about 3x for an 8-bit multiply from 45 nm to 7 nm, about 1.3x for a small SRAM read).

**Slow is fine if it uses less power. Does it?**
We could not show an energy advantage either. Our estimate is 18 to 28 J for one search, while the laptop's graphics chip used about 10 J above idle in our measurement (39 J for the whole package), so we only say that our chip was not shown to be better.

**Which numbers are measured and which are estimated?**
The laptop numbers and the search quality numbers are measured on our own machine. The chip numbers are estimates, because the cycle counts come from simulation, the power comes from synthesis, and the memory energy comes from a memory model. We do not have a layout or real silicon.

**Is it a memory-bound problem?**
It is a memory problem, but more exactly it is a memory energy problem. Most of the energy goes to moving data, and under a 2 W limit that leaves little power for the computation itself. If we removed the power limit, we would reach the memory bandwidth limit soon after (rough).

### Relation to the proposal

**The proposal had a proof unit and an encoder. What happened to the encoder hardware?**
The encoder hardware was tested twice. In attempt 1 the encoder was about 98% of the daily ingest work, but a laptop NPU already met our goal, and against a Raspberry Pi 5 with a Hailo-8L the ordinary-day power was about the same (0.06 to 0.11 W apart, model estimate), so the encoder did not justify a chip. In attempt 3 we actually built the encoder circuit for a larger model, and the laptop's graphics chip was still faster.

**Is attempt 3 a newly added LLM?**
It is not an LLM that writes text. It is a text encoder with 22 layers that reads a question and a document together and gives one score, so it is the same kind of hardware as the encoder in our proposal, only for a larger model.

**Did you measure the proposal's original job, indexing posts?**
We measured it in attempt 3. Encoding one post takes 30 to 35 ms on the laptop's graphics chip (measured), which is about 30 posts per second, so a normal device keeps up at the size we proposed.

### Verification

**What does "bit-exact" mean?**
We wrote a reference version of the model in software using only integers. For the same input, every number that the circuit produces is equal to the number from the software, and we checked this for 13 blocks and for one full layer of the real model.

**You verified one layer. Can you claim the whole model works?**
We do not claim that the whole model is verified. The 22 layers use the same circuit with different weights, so one layer is strong evidence, but the loop over all layers was not built. A full simulation would take several days, and an FPGA board would be the next step.

**What were the two bugs the review caught?**
The first bug was a counter that was 10 bits wide but had to count to 1,152. The second was a testing tool that counted a compile error as a caught bug. Both were found by a different person from the one who wrote the code.

### Search quality

**Plus 29 percent compared with what?**
We compared with a normal fast search that uses word matching and a small embedding model. We took its top 100 results and let the larger encoder read them again, and we measured the quality of the top 10 results (nDCG@10) on 100 questions for each dataset.

**You used four datasets. Why show two?**
The other two datasets improved by 9% and by 3%. Our pass line, which we wrote before measuring, required at least 10% on two different kinds of task, and the two on the slide are the ones that passed. All four are in the report.

**Why does a small model not work?**
We tested eight public models. The small ones, around 20 million parameters, were worse than the normal search on three of the four datasets, and the closest smaller model missed our pass line by 0.002, so we did not move the line.

### The first two attempts

**Attempt 1: is "a Raspberry Pi survived" a measurement?**
That result comes from a model, not from a real attack. With a rule that limits unknown connections and drops a connection after its first bad proof, the model shows that a Raspberry Pi 5 without our chip survives except in a narrow band of attack rates.

**Attempt 1: how much of that chip was built?**
We built one block as a real circuit, a 254-bit modular multiplier, and we synthesized it at 45 nm. The rest of that chip, including the encoder, was only a model.

**Attempt 2: why was 2x the limit?**
The chip handled only about 35 to 55 percent of the work for one search. Even if that part took no time at all, the whole search could be at most about 2.2 times faster, and our pass line was 5 times.

### The last slide and next steps

**Does "~12x software speedup" mean the chip is 12 times faster?**
It does not mean that. It means that carefully written processor code was about 12 times faster than simple code, from 0.83 s to 0.07 s per search (measured). Because the processor was already that fast, we decided not to build a chip for that idea.

**Where do the three conditions come from?**
They come from our three attempts, so they are lessons and not a proven rule. Each attempt failed a different condition, and that is how we found them.

**Why would DNA reads or heart monitoring pass?**
We have not tested them, so they are only candidates. We chose them because the data comes fresh from a sensor and cannot be prepared ahead of time. There are strong objections too: a low-power microcontroller already detects heart events at about 13 microwatts (published, silicon). They still need the same first test, which is to check whether a normal chip is already enough.

**Why did you close the fourth idea so quickly?**
We measured the best processor version before designing any circuit. The tuned code needed only 0.07 s for one search, and our pass line was 0.3 s, so the processor was already fast enough.

### Where the specific numbers come from

Most numbers are not goals we chose. They are either the shape of the public model we selected, or rules we fixed before measuring. Two are our own choices, and we say so.

**Why 13 circuit blocks?**
We did not choose thirteen as a goal. We made one block for each kind of operation that the model actually uses, such as matrix multiplication, normalization, and attention, and when we counted them the result was thirteen. Twelve are operations, and one is the controller that runs a full layer.

**Why 22 layers and 150 million parameters?**
Those numbers come from the public model that we selected, so we did not design them. We tested eight public models, and this one was the smallest that passed our pass line.

**Why eight models?**
We tested the public re-ranking models that we could run on our laptop, from about 17 million to 570 million parameters. Eight is the number that we were able to compare under the same conditions.

**Why four datasets and 100 questions each?**
We first checked seven public datasets and kept the four where the normal search was neither almost perfect nor almost useless, because otherwise no difference would be visible. We used 100 questions per dataset, chosen with a fixed random seed, because that was what we could measure in the time we had.

**Why the top 100 results, and why 30 documents per search?**
Re-reading the top 100 results is a common setup for re-ranking, and we fixed it before measuring. Later we found that reading only 30 gives almost the same quality with about one third of the work (measured), so we used 30 for the timing comparison. We chose 30 after seeing the results, and the report says so.

**Why the top 10 for the score?**
The score looks at the top 10 results because that is what a user normally sees first, and it is the standard setting for this benchmark.

**Why 16 multipliers in one unit?**
An earlier accelerator paper reported that 16 multipliers per unit gave the best energy (published), and our own design ended up with the same shape, so we kept 16.

**Why 2 watts?**
Two watts is our own assumption for the power that a tablet could give to an accelerator. It is not a measured requirement.

**Why 250 MHz and 45 nm?**
We used the 45 nm library because it is the one available with the school's design tools. We set 250 MHz as a fixed starting target, and all the blocks that we synthesized meet it (estimated).

**Why 16 seconds versus 0.7 seconds?**
Both are estimates for the same chip. The first assumed an ideal memory layout. The second counts every byte that our actual circuit reads and writes, so the second is the honest number.

**Why was the pass line five times in attempt 2?**
We set five times before measuring, because a chip that is only slightly faster than a normal processor is not worth building. We did not change it after we saw the result.

### Answers to keep consistent

- On energy, always say "was not shown to be better". Never say the chip wins on energy.
- If asked about the two datasets that are not on the slide, give the numbers (9% and 3%) right away.
- Questions about attempt 1 are best answered by whoever worked in that repository.
- Agree on the "~12x" line with whoever presents the last slide. Read alone, that slide sounds like the chip became 12 times faster.
- "Who did what" is not covered here. Decide it before the talk.
