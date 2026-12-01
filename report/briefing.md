# Briefing for teammates

Read this first. It takes five minutes. Everything else in the repository is detail behind it.

## The one-paragraph version

Our proposal asked: in a community with no operator, each member's own device must do the server's work (search, spam checks), so does it need its own chip? We tried three different chips. Each time we built it, measured it, and found that an ordinary device was already good enough. The final talk reports this honestly as a negative result with evidence, and ends with what we learned about when a custom chip is worth building.

## The three attempts

| # | Chip | What we found | Where |
|---|---|---|---|
| 1 | Spam-proof checker plus text encoder for an always-on home box | On a normal day a laptop already keeps up. The chip only mattered in a spam flood, and a simple connection rule let a Raspberry Pi survive almost all of that (model estimate). Only one block, a multiplier, was built in RTL. | A separate repository: <https://github.com/Yoonkyu-Lee/asu-eee-598-ahsml-fa26-notes>, folder `project/` |
| 2 | Private search: a neighbor answers my query without being able to read it | The circuit matched the software exactly. But it covered only about half the work per query, so it could be at most ~2x faster than a processor. Our pass line was 5x. | `ideas/archive/blind-shelf`, `report/attempt2-private-search-report.md` |
| 3 | Deep reading: a language model re-reads the top search results to rank them better | The task is worth doing: top-10 quality improved 29% and 35% on two benchmarks (measured). We built the circuit and one full layer matches the reference exactly. But the laptop's built-in graphics does the same job about 19x faster, and we could not show an energy win. | `ideas/dig`, `report/attempt3-deep-reading-report.md` |

After attempt 3 we tested a fourth idea (a chip that picks the best documents from a stored index) and closed it in half a day, before writing any circuit: tuned processor code already took 0.07 s per search. See `ideas/sift`.

## The numbers that are on the slides

- **+29% and +35%**: improvement in top-10 result quality (the metric is nDCG@10, from 0 to 1, where 1 means the best answers are all at the top). Measured on public benchmarks, 100 questions each.
- **16 s vs 0.9 s vs 4.2 s**: time to answer one search (re-read 30 documents) for our chip (estimated), the laptop's built-in graphics (measured), and the laptop's processor (measured).
- **0.7 s then 16 s**: our first estimate of the chip, and the estimate after counting every byte the circuit actually reads. The first one ignored memory.
- **5 to 12 times**: how much more energy the chip spends moving data than computing (estimated).
- **2x against a 5x pass line**: attempt 2.
- **0.83 s then 0.07 s**: simple processor code versus hand-tuned code, for the fourth idea (measured).

## Why attempt 3 lost

Not the arithmetic. The model is dense matrix multiplication, which is exactly what graphics chips and NPUs are built for. And in our design, moving data in and out of memory costs far more than the multiplies, because the circuit re-reads the same data many times. A faster multiplier does not fix that.

## What we learned

A custom chip is worth it only when all three hold:

1. **The task clearly matters**, and you can show it with one number.
2. **Ordinary chips are bad at it**, not just a bit slow.
3. **There is no cheaper way around it**, such as doing the work ahead of time or changing the protocol.

Attempt 1 failed the third. Attempt 2 failed the first. Attempt 3 failed the second. The method lesson: measure the best ordinary-device version and count the memory traffic before designing a circuit.

## What is solid and what is not

Solid:
- Search-quality numbers are measured, with pass lines written down before measuring.
- 13 circuit modules and one full layer of the real model match the software reference bit for bit.
- Laptop time and power are measured on our own machine.
- `python tools/check.py` passes on the whole repository.

Not solid, and we say so in the talk:
- All chip numbers are estimates from simulation, synthesis, and a memory model. There is no layout and no silicon.
- Only one of the model's 22 layers was run in simulation. The loop over all layers was not built. Simulation is too slow for the full model; an FPGA would be the next step.
- The chip uses a 45 nm educational library; the laptop is a modern chip. The comparison favors the laptop.
- We did not compare against a phone-class NPU. The laptop's NPU could not run the model.
- The "Raspberry Pi survives" result in attempt 1 is a model estimate, not a measured attack.

## How to answer the hard questions

- **"So the project failed?"** The chip claim failed. The work did not: we measured the value, built and verified the circuit, and found exactly where it loses.
- **"Is the energy better at least?"** Say "not shown to be better". Never say the chip wins on energy.
- **"Why only two datasets on the slide?"** The other two improved 9% and 3%. Our pass line needed 10% on two different kinds of task, and those two passed.
- **"Is 45 nm a fair comparison?"** No, and it would not rescue us: memory improves much less with process than logic does.

More prepared answers are in `report/final-talk-notes.md` under "Expected questions and answers".

## What you need to do before the talk

- Open the slides and read the speaker notes. Each slide has a plain-English script.
- Decide who answers what. Questions about attempt 1 should go to whoever worked on that repository.
- Decide how to describe each person's contribution. This is not written anywhere yet.

## Where to look for more

| If you want | Look at |
|---|---|
| The slides and the script | `report/final-talk.pptx` |
| Every slide claim checked against the record, plus Q&A | `report/final-talk-notes.md` |
| The full story of attempt 3 with all numbers | `report/attempt3-deep-reading-report.md` |
| The full story of attempt 2 | `report/attempt2-private-search-report.md` |
| Why each decision was made, in order | `DECISIONS.md` |
| The goal and verdict of one idea | `ideas/<name>/INTENT.md` |
| The circuit and its reference model | `ideas/dig/rtl/`, `ideas/dig/model/` |
| Literature notes | `report/survey-*.md` |

## Everything else you will run into (rough notes)

Leftovers from the process. None of it is needed for the talk.

| What | What it is |
|---|---|
| `ideas/archive/blind-fetch`, `envelope-shuffle`, `blind-host`, `encounter` | Four ideas we wrote down and dropped early. Each is one `INTENT.md` and no code. Two were other ways to get anonymity (dropped because home bandwidth, not compute, was the limit), one moved the chip into a serving box (never started), one tried matching related records (closed after its first measurement). |
| `ideas/dig/emu/` | Scripts that turn measurements into the time and energy estimates for attempt 3. |
| `ideas/sift/bench/` | The hand-tuned processor code (Rust) that closed the fourth idea. |
| `tools/check.py` | The one command that checks the repository: file layout, reference models, circuit simulations, processor baselines. |
| `tools/synth.py`, `tools/dc_synth.tcl` | Scripts for circuit synthesis (open-source tool locally, Design Compiler on the school's remote desktop). |
| `TASK.md` | The brief we wrote for ourselves at the start of attempts 2 and 3: goals, constraints, grading criteria. The reports answer it. |
| `report/attempt2-private-search-talk.md` | Talk notes for attempt 2, from before attempt 3 existed. Superseded by the final talk. |
| `report/attempt2-references.md`, `report/attempt3-references.md` | Short lists of papers and code we read. |
| `report/survey-1` to `survey-6` | Literature notes, in the order we wrote them: 1 and 2 are background for attempt 2 (private search, decentralization, proofs), 3 to 5 are for attempt 3 (accelerators, memory, quantization, devices, alternative topics), 6 is the estimate that closed the fourth idea. Some links point to raw measurement folders that are not in the repository. |
| Branches `w/dig-rtl`, `w/blind-shelf-lane` on GitHub | Old work branches. Everything in them is already merged into `main`. |
| Korean commit messages, and "Astra", "Sol", "Opus", "Terra" in `DECISIONS.md` | The history was written in Korean before we switched to English. The names are the AI assistants used as reviewer, coder, and researcher; `DECISIONS.md` says who did what. |

Numbers in the repository are labeled measured, estimated, rough, or published. If a number has no label, treat it as a mistake and ask.
