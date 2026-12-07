# Attempt 2: private search, a neighbor's box answers without learning the question

**In one line:** we built a streaming lattice-crypto lane that lets a neighbor's box search and serve its library without learning what was asked; the circuit is exact, but it covers only about half of a lookup, so it can never be 5× faster than a processor.

## Introduction

After attempt 1 we restarted from a blank slate with a stricter reading of "server-blind": there is no server at all, and participants are the infrastructure. Boxes connect directly only to boxes of people their owners know in real life, so strangers never see your address. Each box keeps a library of what it posted and received, and you search and fetch from your neighbors' libraries.

That leaves one leak: **the neighbor serving you learns what you searched for and what you fetched.** Hiding that is private information retrieval (PIR). The serving box must touch its whole library for every request, otherwise it learns which part you wanted. So the work grows with library size, not with the number of people, and it is done by whoever serves. We hoped this was finally work that a protocol cannot remove.

## Why we tried this

- **Earlier ideas in this line closed for the same three reasons:** bandwidth ran out before computation, one person's share fit on a processor, or an existing device caught up. Fixed-rate cover traffic, shuffling posts among several parties, and pricing pseudonyms with sequential computation all closed this way (dropped ideas are in [archive](../archive/)).
- **Private search scales with the library.** One scan of a 1 GiB library took 3.3 s on all laptop cores (measured), about one thirteenth of storage speed (rough).
- **Search and retrieval share three operations:** a 2,048-point forward NTT, the inverse NTT, and coefficient-wise multiply-and-add under two 28-bit moduli. Encrypted scores matched plaintext scores on 2,560 real documents (measured), and our reference model matches the public implementation spiral-rs bit for bit (measured).

## What we built

- **Protocol and simulation**: one search end to end on real documents, and neighborhoods of 2, 8 and 1,024 boxes with measured message sizes (`emu/`).
- **Reference model** of the three operations and of search (`model/`).
- **RTL, 7 modules, all bit-exact against the model** (measured, Icarus simulation):

| Module | Role | Timing |
|---|---|---|
| `reduce_q` | Modulus-specific reduction | meets 4 ns and 3 ns (estimated, Design Compiler, FreePDK45) |
| `butterfly`, `butterfly_gs` | Forward and inverse NTT steps | meet 4 ns (estimated, Design Compiler, FreePDK45) |
| `ntt_stage`, `ntt_stream`, `intt_stream` | Streaming transforms, one coefficient per clock, 2,048 clocks per polynomial | 3.2–3.7 ns without memory (estimated, Yosys, Nangate45) |
| `scan_lane` | Sign conversion, transform, multiply-and-add, accumulation: one input byte per clock | 3.22 ns without memory (estimated, Yosys, Nangate45) |

- Our first transform reused one butterfly for every stage: 11,266 clocks per transform with a 22.0 ns critical path, about 80% of it a generic remainder circuit (estimated). Replacing the remainder with modulus-specific reduction and unrolling the stages brought the butterfly to 3.47 ns (estimated).
- **Processor baseline**: the public transform implementation with AVX2, 0.76 s on all cores for one search over one million documents (measured, `bench/`).

## The doubts

- **Integrated graphics already ran part of the scan at about 2.6 GiB/s** (measured). We first read this as a threat to the chip; we then decided to compare time and energy per lookup within the box's own use and power budget rather than "can an existing device do it".
- **Another PIR family is far faster on a processor.** SimplePIR answered a 1 GiB library in about 0.07 s on one laptop core (preliminary, measured), against 3.3 s on all cores for our family. It pays with about 211 MiB of hints up front. So our chip claim narrowed to "trade bandwidth for computation", which only matters on slow uplinks.
- **Bandwidth, not computation, set the user's wait.** In the neighborhood simulation the median search took 74–156 s, and it changed by less than 0.02 s between device classes (estimated): uploading a 0.5 MB query on a slow uplink was the whole delay. Across a 72-cell usefulness map the chip reduced nothing in 44 cells (estimated).
- **The search itself was weak.** Looking in only the nearest bundle of documents returned 25.8% of plaintext search's top 10 (measured, 2,560 documents, 24 queries); this configuration was chosen after seeing results, so it is not evidence of quality. Prior systems with the same structure report MRR@100 of 0.11–0.18 (published).

## The result, and why it is negative

The pass line, written before measuring, was 5× faster than all processor cores, from receiving the encrypted query to producing every response byte.

- Work the chip does not do (reading the library, receiving the query, packing the response) is about 30% of a search on all cores, so even a zero-time scan gives only 3.3–4.8× (rough).
- In one retrieval, the chip's three operations are 35.6–55.1% of time on all cores (estimated). Query expansion uses them for only 18.4%. Making them free caps the speedup at about 2.2× (rough).
- An 18-pair chip reduced search delay by 0–46.9% against the same method on a processor; one or two pairs were slower than the laptop in 67 of 72 cells (estimated). Daily energy came out 1.21–2.48× better if the host draws 0 W while the chip runs and 0.56–1.98× if it draws 45 W (estimated), so energy is undecided.

**Verdict:** the protocol held and the chip was built exactly, but the claim that a chip is needed missed the line, and we did not move the line. The chip accelerated only part of the job, and a method that spends bandwidth instead of computation, or simply fetching everything, wins wherever the network is not the bottleneck. In terms of our three conditions, the task did not clearly matter enough: private search that returns a quarter of the right answers is not a number that sells a chip.

## Measured inputs used by `emu/`

The cost tables in `emu/map_costs.py` and `emu/town_costs.py` read these (Core Ultra 9 185H laptop):

- One retrieval from a 1 GiB library on one core, by stage: query expansion 0.50 s (independent of library size), multiply-and-add 2.23 s, folding 1.19 s, packing 0.004 s (measured, separately timed stages).
- Transform plus multiply-and-add on the laptop's Intel Arc integrated graphics, from upload to downloading the accumulated result: about 2.6 GiB/s of original data (measured, pyopencl, checked against the reference at small sizes; excludes folding, query expansion and storage reads).

## Run it

```
python tools/check.py attempt2-private-search rtl     # all 7 RTL modules against the reference
python tools/check.py attempt2-private-search model   # reference model tests (incl. spiral-rs agreement)
python tools/check.py attempt2-private-search emu     # neighborhood simulation tests
python tools/check.py attempt2-private-search bench   # processor baseline (needs cargo)
```

The full report with every number and decision is in [archive/reports/attempt2-private-search-report.md](../archive/reports/attempt2-private-search-report.md); papers and repositories we used are in [archive/reports/attempt2-references.md](../archive/reports/attempt2-references.md).
