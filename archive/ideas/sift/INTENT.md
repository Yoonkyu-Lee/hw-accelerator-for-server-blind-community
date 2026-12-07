# Selection chip (sift)

Scan token vectors stored for each document at ingestion, compare them to a query, and select the top few. The chip selects without reading text.

- **Branch point:** the `dig` verdict (`DECISIONS.md` 128) and two findings there. Ingestion-time token vectors alone exceeded 100 deep reads on three of four datasets (measured, 118). Data movement, not computation, bottlenecked the `dig` chip (127). The workload changes, so this is a new branch. It is the proposal's RTL candidate “streaming top-k selection.”
- **Verdict:** closed (2026-11-30, `DECISIONS.md` 135) at the first gate. A processor is sufficient. No chip was written; remaining code is the processor baseline (`bench/`). Reopen if, for an index too large to fit in memory (several GB or more), a bottom-up chip estimate is at least 5× better at the same boundary including storage reads than a processor using quality-preserving filtering.

## First-gate results (measured: Core Ultra 9 185H, one 32-token query, 2.44 GB of int8 token vectors for 100,000 documents; source `work/measurements/sift/`)

| Processor implementation | Index in memory | Verdict line (0.3 seconds, 3 J incremental) |
|---|---|---|
| numpy and BLAS, 22 threads | 0.83 seconds, 14.6 J incremental | Exceeds |
| Hand-written vector-instruction kernel (AVX-VNNI), 22 threads | 0.068–0.081 seconds, 1.5–2.6 J incremental | **Does not exceed** |

- The first measured implementation exceeded the line. Rebuilding the most favorable baseline made it 10–12× faster, below the line. The kernel reaches memory bandwidth (effective 30–41 GB/s; increasing threads from 8 to 22 speeds it up only slightly).
- The first file read takes 1.4–2.1 seconds, of which storage reading takes 1.3–2.0 seconds and computation 0.06–0.07 seconds. Storage is the bottleneck; the chip does not make storage faster.
- Bottom-up estimate built from access counts before circuitry: 47–62% of chip energy is index reading, and multiply-and-accumulate 8–24%. The processor also pays the read cost. The chip is 3.1–9.3× slower than the new kernel, using 6.1–6.9× less energy with cheap DRAM reads or 2.7–2.9× less with expensive reads; this straddles the 5× line.
- Cheap filtering (top 1,000 by document mean vector) collapsed quality, scifact 0.779 to 0.705 and arguana 0.435 to 0.226, so it was not a same-quality path. Quality-preserving filtering was not measured; if feasible it favors the processor further.
- Near the line, reported unchanged though it does not alter the verdict: package-total rather than incremental energy is 3.9–4.0 J/query, above 3 J. A long 256-token query takes 0.45–0.51 seconds for 100,000 documents, above 0.3 seconds (measured). The verdict configuration, 32-token query and incremental energy, was fixed before measurement. Reconsider if long queries, such as finding text with text, are common.
- Unmeasured: quiet energy (idle power fluctuated 11–46 W), first read for 300,000 documents, query encoding.

## What is protected

- What is searched for and read does not leave the device, as in `dig`.
- Each selection includes its source location.

## Accepted intrinsic features

- Quality is determined by the ingestion encoder. This chip does not improve quality; it only reduces selection cost.
- This method loses on difficult relationships such as finding counterarguments (measured, 118–120). A few separate deep reads are then necessary and are outside this branch.
- A processor can win when the index fits in memory. Where that size boundary lies is the first gate's question.

## Workload and chip work

- Workload: MaxSim between query token vectors (dozens) and stored token vectors for N documents (hundreds per document, int8), then top-k selection.
- Decide chip work after the first gate and bottom-up estimate.

## Gates (in order, before the chip)

1. **Is the processor already sufficient?** Measure time, energy, and bytes read for the same work on the best processor implementation. Write the pass line in the working notes first.
2. **Bottom-up estimate.** Before writing circuitry, build chip energy from bytes read and written and comparison count.
3. **Chip.** Golden model, bit-exact RTL, synthesis.

## Added mechanisms

None.
