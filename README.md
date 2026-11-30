# Hearsay

A serverless anonymous community and a dedicated accelerator chip to run it.

People can establish pseudonymous identities within the community, but those pseudonyms must not lead back to their real homes. There is more than one way to achieve this, so we develop separate idea branches together.

## Promises

Every branch keeps these promises.

1. **Strangers cannot discover my real-world identity.** People in the community can recognize the same pseudonym, but someone who has never met me cannot follow it back to me in the real world.
2. **There is no server.** Participating boxes take on every role.
3. **Rely on computation rather than bandwidth.** It must be usable where the internet is slow. Video may become blurry or break up when connections are slow, but posts and comments work. No numerical upper limit on bandwidth has been fixed.
4. **Verify rather than trust.** Each box verifies what it receives itself.
5. **The chip matches the reference model bit for bit.**
6. **Numbers are labeled.** Distinguish measured, estimated, and rough values. Claims that an accelerator is needed must be based on measurements.
7. **The accelerator handles work that is extremely inefficient on general-purpose processors.** Protecting anonymity and proving eligibility are the targets. This does not mean the work must be impossible on a general-purpose processor.
8. **Even the home serving the data does not know what was fetched.** The structure enforces this, not a rule.

Hearsay is a foundation, not a platform with a fixed post format. Anyone can build a forum, file sharing service, or broadcasting station on top of it.

Out of scope: production-grade security implementations, real communication programs, and user interfaces.

## Idea branches

Only branches currently under consideration live in `ideas/<name>/`; older branches are moved to `ideas/archive/`. Branches share nothing. Each folder's `INTENT.md` records its intent and verdict.

| Branch | In one line | Status |
|---|---|---|
| `dig`: discovery powered by computation | My device reads original sources deeply against my own criteria and finds things no one else selected for me. A chip in a handheld device (tablet) increases the depth. | Active. The second attempt (`TASK.md`) started on 2026-11-29. Measurements established the value of the workload, but the claim that a chip is needed did not hold: it falls short of the target specification and is slower than a laptop's integrated graphics; memory is the bottleneck. `report/attempt3-deep-reading-report.md`, `report/final-talk-notes.md` |
| `sift`: selection chip | Scans token vectors saved at ingestion to select the top few items, without reading the text. It branched from the `dig` verdict. | Closed. A processor was sufficient at the first gate (measured: 0.07 seconds per query over 100,000 documents). No chip was written. |

Archived branches (`ideas/archive/`): `blind-shelf` (blind library; the protocol and chip worked, but the claim that a chip was needed fell short of the pass line), `blind-host` (blind serving box; recorded only as a candidate), `encounter` (meeting face to face; closed at the first gate), `envelope-shuffle` (envelope shuffling), and `blind-fetch` (private retrieval). Each branch's `INTENT.md` records its verdict and reopening conditions.

## Gates (`dig`)

| Gate | Pass line | Status |
|---|---|---|
| Does deeper reading find more? | Pass line written after checking the motivation | Passed. Reranking the top 100 with a medium-sized model improved quality by 29% and 35% on two of four datasets (measured), and found more than a small model on all four. The small model did worse than cheap retrieval on three datasets. |
| What consumes time and power? | Measure the workload in parts and state numerical target-device specifications | Measured. The reader is a 22-layer encoder (150 million parameters); the operating point is 30 candidates of 256 tokens (statistically equivalent to 100 candidates with 1/3.4 of the computation, measured). A smaller model and dropping candidates at an intermediate layer fell short of the pass line and were closed. It falls short of the original target specification (100 pairs per second at 2 W): about 1.8 pairs per second, estimated. |
| Chip | Modules match the golden model bit for bit. Synthesis numbers exist. | In progress. One layer matches the golden model bit for bit using the target model's actual weights (measured). The outer loop through all 22 layers and synthesis at the new width are in progress. Branch `w/dig-rtl`; merge after review. |
| Resolution map | What is obtained at the same power and wait across source sizes and device classes | Filled in. Estimates built from measured cycles and memory accesses give the chip 16–17 seconds and 18–28 J for 30 candidates; a laptop's integrated graphics took 0.86 seconds and 9.9–39 J (measured, reference values). At the same 2 W limit, the laptop device is outside the budget and the chip runs slowly. Without the budget, integrated graphics is equal or better in every cell. |

The first attempt's deliverables are in `report/` under names beginning with `attempt2-`. Branch points and decisions are recorded individually in `DECISIONS.md`.

## Decisions needed

- While the assignment (`TASK.md`) is underway, the orchestrator decides and records decisions in `DECISIONS.md`. Afterward, the verdict will be brought here.

Run the full checks with `python tools/check.py`.
The repository's working instructions are in `AGENTS.md`.
