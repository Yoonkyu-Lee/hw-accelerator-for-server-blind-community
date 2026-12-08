# On-Device Semantic Search Accelerator for a Server-Blind Community

EEE 598 (Advanced Hardware and Systems for Machine Learning), final project, Fall 2026.

**The question.** In a community with no operator, no server can read the posts, so each member's own device has to do the server's work: checking messages, searching, ranking. Does that work need its own chip?

**The answer we found, three times: no, not yet.** We built and checked three different chips. Each time the circuit matched its software reference bit for bit, and each time an ordinary device (a laptop CPU, its integrated graphics, or a Raspberry Pi with a protocol rule) was already good enough. This repository is the evidence: the RTL, the reference models, the measurement scripts, and a short write-up of each attempt, including why we tried it and what killed it.

Numbers carry a label: **measured** (we ran it), **estimated** (synthesis, a model, or converted from someone else's measurement), **rough** (arithmetic only), **published** (from a paper or datasheet). There is no layout and no silicon; every chip number is estimated.

## The three attempts

| # | Chip | What held | What killed the chip claim | Folder |
|---|---|---|---|---|
| 1 | Proof-verification unit + text encoder for an always-on home box | 254-bit Montgomery multiplier in RTL, synthesized: 0.28 mm², about 300 MHz, 1.76 nJ per multiply (measured, synthesis) | A laptop NPU already keeps up on a normal day (measured). The spam flood that justified the chip is mostly stopped by a connection rule on a Pi 5 without the chip (estimated, model) | [attempt1-node-box](attempt1-node-box/) |
| 2 | Private search: a neighbor's box answers my query without learning it | 7 streaming RTL modules (NTT, scan lane) match the reference bit for bit; one byte per clock (measured, simulation) | The chip's operations are only 35.6–55.1% of one lookup on all cores (estimated), so the speedup is at most about 2.2× (rough). Pass line written before measuring: 5× | [attempt2-private-search](attempt2-private-search/) |
| 3 | Deep reading: re-rank the top search results with a 22-layer text encoder | Re-ranking raises top-10 quality (nDCG@10) by +28.7% and +34.9% on two benchmarks (measured). 13 RTL modules and one full layer with real weights match the reference bit for bit (measured, simulation; the real-weight layer runs only with a weight bundle that is not in this repository, see the attempt 3 README) | The chip needs 16–17 s per query against 0.86 s on the laptop's integrated graphics (estimated vs measured), and is not shown to be better on energy. Memory traffic, not arithmetic, dominates | [attempt3-deep-reading](attempt3-deep-reading/) |

## What we learned

A dedicated chip is worth building only when all three hold:

1. **The task clearly matters**, and one number shows it. Attempt 2 failed this: the search it made private had low quality.
2. **Ordinary chips are structurally bad at it**, not just a little slow. Attempt 3 failed this: dense matrix multiplication is exactly what graphics and NPUs are built for.
3. **There is no cheaper way around it**, such as doing the work ahead of time or changing the protocol. Attempt 1 failed this.

The method lesson: measure the best-tuned ordinary-device version and count the memory traffic before designing a circuit. Our own first numbers were too optimistic every time (attempt 3's estimate went 0.65–0.86 s → 2.55 s → 36.6 s → 16–17 s per query as we counted more honestly).

## Run the demos

Requirements: Python 3.10 or newer (standard library only), Icarus Verilog (`iverilog`, `vvp` on PATH; tested with 14.0 devel, written for 12 or newer). Rust (`cargo`) only for attempt 2's processor baseline. The full run takes about 12 minutes (measured, this laptop), almost all of it attempt 3's layer-controller simulation on small synthetic layers.

```
python tools/check.py                                   # everything: layout, reference models, RTL simulations, baselines
python tools/check.py attempt1-node-box rtl             # 254-bit Montgomery multiplier, 1,000 vectors
python tools/check.py attempt2-private-search rtl       # NTT butterflies, streaming NTT/INTT, scan lane
python tools/check.py attempt3-deep-reading rtl         # transformer layer blocks and the layer controller (small synthetic layers)
```

Each RTL test generates golden vectors from the attempt's `model/` (the Python reference), simulates the circuit in Icarus, prints `PASS <count>` and the cycle count, and stops on the first mismatch. Generated files go to `work/sim/` (not tracked).

## Layout

| Path | What |
|---|---|
| `attemptN-*/README.md` | The story of one attempt: why, what we built, the doubts, the result |
| `attemptN-*/model/` | Reference models (the golden answers) and their tests |
| `attemptN-*/rtl/` | SystemVerilog: `<name>.sv` module, `<name>_tb.sv` testbench, `<name>_vec.py` vector generator |
| `attemptN-*/emu/`, `bench/` | Simulations of many boxes, cost tables, and processor baselines |
| `tools/check.py` | The one command that checks the repository; `tools/synth.py` runs synthesis |
| `archive/` | Not needed to run or understand the results: full reports, the final talk, literature notes, the decision log, and ideas we dropped |

## Not in this repository

The full software of attempt 1 (node-box server, sync simulators, Timeloop models) lives in its original repository, `asu-eee-598-ahsml-fa26-notes`, folder `project/`, commit `adb977d`. Raw measurement folders and downloaded models are not tracked.
