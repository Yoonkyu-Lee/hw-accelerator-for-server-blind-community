# Discovery powered by computation (dig)

My device directly and deeply reads original sources against my criteria, finding things no one else selected for me. More computation extracts more from the same information. This is information resolution. A chip inside a handheld device increases that resolution.

- **Branch point:** three failures on the same topic (`DECISIONS.md` 1–57), two discussions with Astra (58–63), and the first gate of the closed `encounter` branch (64–67). The user chose “computation-powered information discovery” and revised assignment `TASK.md` for the second attempt (68). Unlike preceding branches, anonymity is no longer a goal.
- **Verdict:** the workload held, but the chip claim did not (2026-11-30, `DECISIONS.md` 128). Measurement established that deeper reading finds more; the first gate passed. Twelve chip modules and one layer match the golden model bit for bit, but the chip misses the prewritten expected specification of 100 pairs/s at 2 W (about 1.8 pairs/s, estimated), is slower than laptop integrated graphics, and cannot be claimed better on energy. Memory is the bottleneck. Numbers: `report/attempt3-deep-reading-report.md`. Revisit if a design with revised tiling order for on-chip activation reuse and revised lane count has bottom-up estimated energy clearly below the incremental energy of integrated graphics.

## What is protected

- What I search for, what I read, and my criteria never leave my device. This follows structurally from on-device discovery. Do not optimize by outsourcing discovery to another device or server.
- Better hardware does not confer a greater voice. It only extracts more from the same information. Reading and writing require no accelerator.
- Discoveries include the source locations. Inventing things that are absent is an error, not a feature.

## Accepted intrinsic features

- Different specifications extract different amounts from the same sources. This is the goal.
- A small on-device model reads an individual item less well than a large server model, but reads many, against my criteria, without a limit. Measure and report which finds more.
- Sources are limited to what has been stored on the device. Unstored material cannot be discovered.
- Anonymity is not protected.

## Target device and expected specification

- Target a tablet-class device: it suits reading and researching long documents and has more power headroom than a smartphone, making resolution differences easier to show.
- Write numerical power budget and expected depth, how many candidates are deeply read in how long, after measuring workload components. Compare a general-purpose processor and neural device currently in the same class.
- A desktop graphics device accomplishing it is evidence for the target specification, not a refutation.

## Workload and chip work

- Split the workload into four: embedding text, scanning an index, deeply reading a query and document together, and reading with a small language model. Do not choose chip work before measuring what consumes time and power.
- Earlier estimate (closed `encounter`): deep reading takes 21–45 ms per pair on a laptop processor (measured).

## Gates (in order, before the chip)

1. **Does deeper reading find more?** Check the instrument first: data where cheap retrieval is neither at ceiling nor floor. At least two datasets and two relationship types. Record pass lines in the working notes after checking the instrument and before results.
2. **What consumes time and power?** Measure workload parts and write numerical target-device specifications.
3. **Chip.** Golden model, bit-exact RTL, synthesis. Compare same-class devices at the same boundary.
4. **Resolution map.** How do outcomes at the same power and wait differ across three source sizes and at least three device classes? Do not omit cells unfavorable to the chip.

## First-gate results (measured: Core Ultra 9 185H, 100 queries each, source `work/measurements/dig/2026-11-29-first-gate/`)

Pass lines and verdict configuration were written in the working notes before seeing deep-method results (`DECISIONS.md` 78). Quality is nDCG@10. Inputs were truncated at 256 tokens.

| Dataset | Relationship | Cheap retrieval | Small model, 100 | Medium model, 100 | Medium vs. cheap | Medium vs. small |
|---|---|---|---|---|---|---|
| fiqa | Question and answer | 0.343 | 0.326 | 0.441 | +28.7% | +0.114 |
| webmasters | Find same question | 0.415 | 0.373 | 0.452 | +8.9% | +0.079 |
| scifact | Evidence for a claim | 0.738 | 0.695 | 0.761 | +3.0% | +0.066 |
| arguana | Claim and counterargument | 0.454 | 0.472 | 0.613 | +34.9% | +0.141 |

- **Passed.** (a) On two datasets, fiqa and arguana with different relationships, the medium model is at least 10% higher relative to cheap retrieval and the 95% interval exceeds zero. (b) The medium model exceeds the small model with the interval above zero on all four.
- **The small 20-million-parameter model is worse than cheap retrieval on three datasets.** Value comes from reading with a sufficiently large model, not deep reading itself. The chip must read the medium model (150 million parameters, 22 layers).
- The medium model improved as candidates increased from 10 to 100 (fiqa 0.384 → 0.428 → 0.441, arguana 0.565 → 0.583 → 0.613). The small model declined with more candidates.
- The medium model improved most on arguana, known to be unfavorable, contrary to earlier reports. Queries are long text; 96% were truncated at 256 tokens in this measurement.
- The large 570-million-parameter model was measured on only 30 queries and was no better than the medium model (fiqa, 30 candidates: 0.373 versus 0.384).
- Medium-model pair time on processor during the experiment was 28–38 ms (reference values measured concurrently with other work).

## Added mechanisms

- **Per-token shifting** (`DECISIONS.md` 122): shift projection inputs 0–9 positions based on each token's maximum to reduce them to 8 bits, then shift back after the dot product. Prevents the medium model collapsing with 8-bit activations, which otherwise makes 95% of multiplications 16×8. This returns 84% of multiplications to 8×8 (rough; quality passed three pass lines, measured). No extra multiplier.
