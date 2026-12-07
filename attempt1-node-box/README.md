# Attempt 1: a chip for the always-on home node box

**In one line:** we designed a chip that verifies anonymous proofs and encodes text for a home box that replaces a community's server, and found that a connection rule on an ordinary Raspberry Pi 5 does most of the chip's job.

This attempt was carried out in another repository (`asu-eee-598-ahsml-fa26-notes`, folder `project/`, commit `adb977d`; research log entries are called CP0–CP40 below). Only its RTL, the multiplier, is copied here so it can be simulated against a reference model. Everything else stays in the source repository.

## Introduction

A server-blind community has no operator: no server can read the posts, and nobody has privileged access. Search, feeds, spam filtering and identity checks still have to work, so each member keeps an always-on **node box** at home (like a router or a NAS) that does the operator's job. When a message arrives, the box checks that it is real (a signature and an anonymous membership proof with a rate limit), decrypts it, encodes the text with a transformer for semantic search, and adds it to a local index. The proposal was to measure this pipeline, find the heaviest stage, and build hardware for it, in a 45 nm process.

## Why we tried this

- **The ordinary day did not need a chip.** On a laptop CPU, ingesting a post is almost all text encoding: the encoder is about 98% and verification plus decryption about 0.5% (measured, CP1). A laptop NPU already met the backlog goal, 8 hours of posts in 45 minutes instead of 174 (measured, CP4–CP5).
- **The case moved to a spam flood.** Every message carries a zero-knowledge proof (Groth16 over BN254) that must be checked before the message is accepted. An attacker filling a 100 Mbps link with 1 KB messages makes the box check about 12,000 proofs per second, which would take 24–181 W of CPU (estimated, CP6). Edge AI accelerators (Hailo, Coral, Jetson NPU, RK3588) have 8- and 16-bit MAC arrays and no 254-bit modular arithmetic (published, CP6 survey).
- So the chip got two parts: a **verification unit** built from 254-bit Montgomery multipliers, and a small **encoder** for text and images.

## What we built

| Part | Result | Label |
|---|---|---|
| Montgomery multiplier `mont_mul_pipe` (RTL, this folder) | 0.28 mm², longest path 3.33 ns (about 300 MHz), 1.76 nJ per multiply, 4 cycles per multiply when streamed | measured (Design Compiler, FreePDK45, no placement or routing; transcribed from report screens) |
| Interleaving 2–4 multiplications on one datapath | clock only 1.20–1.22× higher, below the 1.5× rule written before the run, so the simple version was kept | measured (synthesis, CP10) |
| Verification unit | 6 multipliers + 6 adders, 2.12 mm², at least 13,429 proofs/s in the worst flood of invalid proofs | estimated (cycle model replaying BN254 field operations, CP11–CP14) |
| Whole chip | 10.3 mm² with a 16 × 16 FP16 encoder and 2 MB SRAM; 16.6 mW on an ordinary day, 0.99 W in a flood | estimated (Timeloop/Accelergy and the cycle model, CP34) |
| Protocol and node-box software | Boxes sync by set reconciliation; 0 safety violations across random runs, directed scenes, small-scope exhaustive search and fault tests on real box processes | estimated (model) and measured (real boxes); in the source repository |

## The doubts

On 2026-11-18 an outside review challenged the chip's premises, and we checked each claim against our own log before running anything new. What we had to admit:

- **The verification unit stood on an untested premise:** that the network layer cannot stop a flood of invalid proofs. We had modelled one rule (cut a connection after 10 invalid proofs, limit new connections per IP address), but we had rejected a box-wide cap on unknown connections in one sentence ("it blocks new users from joining") without measuring it. The hardware had been measured with models; the protocol alternative had been dismissed in words.
- **An honest box relays a message only after verifying it**, so a single invalid proof already proves that the connection is malicious. Cutting it on the first invalid proof is free.
- **Per-IP limits mean little under IPv6**, which points again to a box-wide cap.
- **The encoder's size stood on a threshold with no user behind it.** "Text must be FP16" came from Recall@10 ≥ 0.95, which was a comparison rule, not a user need, and it grew the encoder from 8 × 8 to 16 × 16.
- **What really breaks such a community is spam with valid proofs** (bots that own identities), and no chip fixes that.

From then on our checklist required that alternatives be measured the same way: a hardware claim counts only after the algorithm and protocol have been squeezed, and only after a measured duel against the protocol alternative.

## The result, and why it is negative

We ran that duel (CP35): the same Pi 5-class box, the same attacker, the same connection policy (known neighbours first, a cap on unknown connections, cut on the first invalid proof). The only difference was where proofs are verified, on the CPU or on the verification unit.

- With the policy, a Pi 5 **without** the unit keeps every service rule unless an attacker hits at least 90% of a newcomer's candidate boxes with about 3 × 10⁴ connection attempts per second each (estimated, model).
- At 10⁵ attempts per second the connection handshakes alone overload the host, **with or without** the chip, because the chip does not accelerate handshakes (estimated, model).
- What is left for the unit: an admitted unknown connection costs the host 0.57 ms instead of 4.9 ms, so the cap can be about 8× higher (estimated, model). The band depends on the unmeasured cost of refusing a connection (assumed 2–50 µs).

This is a model, not a measured attack. Still, it removed the reason for the chip: **a cheaper way around the problem existed**, a protocol rule. The chip was accelerating work that the protocol could simply refuse to do. That pattern, accelerating computation the protocol can eliminate, is what we tried to avoid in attempts 2 and 3.

## Run it

```
python tools/check.py attempt1-node-box model    # reference model tests
python tools/check.py attempt1-node-box rtl      # 1,000 vectors through the multiplier at S = 1 and S = 3
```

The testbench prints 4.00 cycles per multiply at S = 1 (the synthesized configuration) and 4.01 at S = 3, with first results after 5 and 13 cycles (measured, simulation), matching the source records.

| File | What |
|---|---|
| `model/montgomery.py` | Reference: `mont_mul(a, b) = a · b · 2⁻²⁵⁶ mod p` over the BN254 base field |
| `model/params.py` | p, R = 2²⁵⁶ and the chip constant |
| `rtl/mont_mul_pipe.sv` | The multiplier, byte-identical to the synthesized source |
| `rtl/mont_mul_pipe_tb.sv`, `_vec.py` | Testbench and golden-vector generator (rewritten for this repository) |
| `rtl/run_syn.csh`, `syn_pipe.tcl`, `cp9_synth.json`, `cp10_synth.json` | Synthesis scripts and recorded results from the school's Design Compiler setup; rerunning them needs the source repository |

Notes: the multiplier keeps the source's style (asynchronous `rst_n`, parameters, valid/ready) because changing it would detach it from the synthesis numbers. Icarus prints a "constant selects in always_* processes" notice for it, which the gate ignores; results are unaffected.
