# Archive

Nothing here is needed to run the demos or to understand the results; the top-level README and the three attempt READMEs are enough. This folder keeps the trail behind them: how we thought, what we read, and what we dropped. Files are kept as they were written (only translated to English where needed), so some links point to old paths or to raw measurement folders that are not in the repository.

## decisions/

| File | What |
|---|---|
| `DECISIONS.md` | The decision log, 141 entries in order: every branch point, pass line, measurement, review, and correction, for attempts 2 and 3 and the ideas after them. Read this to follow the reasoning. |
| `TASK.md` | The brief we wrote for ourselves for attempts 2 and 3: goals, constraints, evaluation criteria. The attempt reports answer it. |

## reports/

| File | What |
|---|---|
| `attempt2-private-search-report.md` | Full report of attempt 2, answering the brief's criteria with every number |
| `attempt2-private-search-talk.md` | Talk notes for attempt 2, superseded by the final talk |
| `attempt3-deep-reading-report.md` | Full report of attempt 3 |
| `attempt2-references.md`, `attempt3-references.md` | Papers and code we used, with what we took from each |
| `final-talk.pptx` | The final presentation slides with speaker notes |
| `final-talk-notes.md` | Every claim on the final slides checked against the record, plus prepared answers |
| `briefing.md` | A five-minute briefing for teammates written before the talk |

## surveys/

Literature notes, numbered in the order we wrote them.

| Files | For |
|---|---|
| `survey-1-*`, `survey-2-*` | Attempt 2: baselines, decentralization, open chips, private search, proofs, estimates |
| `survey-3-*`, `survey-4-*` | Attempt 3: accelerators, architecture, memory, quantization, devices, comparators, landscape, model candidates |
| `survey-5-*` | Attempt 3 reviews and the search for alternative topics |
| `survey-6-sift-bottom-up.md` | The estimate that closed the selection-chip follow-up |

## ideas/

Ideas that never became an attempt. Each has a README or INTENT stating what it protected, how far it got, and why it closed.

| Folder | What |
|---|---|
| `envelope-shuffle` | Several parties shuffle posts to hide authorship. Closed: bandwidth ran out first and a processor handled the shuffle |
| `blind-fetch` | A neighbor answers a query on its stored posts without learning it. Closed: home bandwidth was the bottleneck, no code. Attempt 2 grew from its reopening condition |
| `blind-host` | Put the chip only in serving boxes that aggregate many readers, after attempt 2. A candidate that was never started |
| `encounter` | Find links between independently grown records with a pair-reading model. Closed after its first gate; taught us to check the instrument before setting a pass line |
| `sift` | Selection chip over stored token vectors (attempt 3 follow-up). Closed: tuned processor code was enough. Holds the Rust baseline |
| `prove` | Generating anonymous proofs on the sender's device, opened after the final talk. A candidate with no verdict yet; not part of the submitted results |

Attempt 1's own research log (CP0–CP40) and review notes are in its source repository, `asu-eee-598-ahsml-fa26-notes`, folder `project/journal/`.
