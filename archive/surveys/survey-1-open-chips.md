# Survey 1: Public chip designs we can compare against

Survey date 2026-11-28. Labels: **published** (read in the paper body), **read in the repository** (downloaded and looked at the files), **rough** (my own calculation), and **transcribed** (PDF text extraction scattered the table and I read it by guessing). The commands used were `git clone --depth 1`, `curl`, and `pdftotext`. We did not run synthesis. The GitHub search API hit the anonymous limit, so some later searches came back empty (see "Not found" below).

## The yardstick for comparing with our chip

The job of our chip is to stream the library from storage at storage speed (about 4 GiB/s, a rough number in INTENT.md) while transforming it. One transform (length 2048, two moduli) covers about 2 KiB of the original (INTENT.md: an 8-bit value becomes 56 bits). The required transform rate is then, roughly, as follows.

- 4 GiB/s ÷ 2 KiB ≈ 2.1 million polynomials per second. With two moduli, that is about 4.2 million transforms per second, or about 0.24 µs per transform. **Rough**
- The public designs below reduce the **latency** of one transform. Our yardstick is **throughput (bytes per second) divided by area and power**. Comparing latency alone can read as unfavorable or favorable to us.

## Table of candidate repositories

| Repository | License | Language | Polynomial length / modulus width | Published synthesis or measurement | One transform |
|---|---|---|---|---|---|
| [flokrieger/OpenNTT](https://github.com/flokrieger/OpenNTT) (ICCAD'24, TCAD'25) | MIT (repository LICENSE). The README says "limited to academic research" | The generator is Python and the output is SystemVerilog (65 files in `hardware/*.sv`). The repository also has VHDL and IP files for a PYNQ project | n any power of 2, moduli given by bit count or prime list, number of moduli set with `--q_count` (read in the repository) | Virtex-7 xc7vx690t, Vivado. n=1024, 28 bits: with 1 PE, LUT 1,689, FF 2,278, BRAM 3, DSP 10, 333 MHz; with 8 PEs, LUT 12,717, FF 14,217, BRAM 9, DSP 80, 320 MHz (paper table 3, transcribed) | n=1024, 28 bits: 15.5 µs (1 PE), 2.2 µs (8 PE) (published). n=4096, 60 bits, 8 PE: 13.1 µs |
| [momalab/CoFHEE](https://github.com/momalab/CoFHEE) (DATE'23, TCAD'24) | GPL-3.0 | Verilog | n 128 to 8192, modulus up to 128 bits (read in the repository) | GF 55nm silicon, 250 MHz, design area 12 mm² (published). The README says 15 mm² at 200 MHz (the two values disagree). Power: not found | At n=8192, 53,535 cycles, 0.27 ms at 200 MHz (README). For n=2048, (N/2)·log N = 11,264 cycles, so about 45 µs at 250 MHz (rough) |
| [acmert/parametric-ntt](https://github.com/acmert/parametric-ntt) (TC 2020) | **No license** (the copyright holder reserves rights. We can download, read, and run it but cannot redistribute it) | Plain Verilog, 15 files | n a power of 2, modulus 8 to 64 bits, number of PEs set (README) | No synthesis results in the repository. Not updated since 2021-04 | Not found |
| [Kyrie-T/HPMM](https://github.com/Kyrie-T/HPMM) (2026-06) | MIT | Verilog | For Kyber (q=3329) and Falcon (q=12289), n 256 and 1024. Differs from our size | Artix-7 | Not our transform size. Not a comparison candidate |
| [xiang-rc/cfntt_ref](https://github.com/xiang-rc/cfntt_ref) | MIT | Verilog | n=1024, modulus 14 bits (example) | Virtex-7 | The modulus is narrow and does not fit our 28 bits |
| [fyquah/hardcaml_zprize](https://github.com/fyquah/hardcaml_zprize) | MIT or Apache-2.0 | OCaml (Hardcaml) generates Verilog | Large NTT for zero-knowledge proofs (ZPrize) | AWS FPGA | Modulus and length differ from ours. Excluded |

One-line judgments:

- **OpenNTT** can generate our values directly (n=2048, 28 bits, 2 moduli). The paper has FPGA numbers for the same 28 bits and n=1024. It is the public design closest to our chip.
- **CoFHEE** is the only public RTL that came out as silicon. Its synthesis script (`modules/ccs0302/synth/run_synth.tcl`) is for Synopsys DC and has the 55nm library path hard-coded. The library must be replaced with ours. This chip has a 128-bit modulus, so its multiplier is much wider than ours.

## Two candidates to synthesize with the same tool and compare side by side

**1. OpenNTT** (MIT, SystemVerilog output). Why we chose it:

- It can generate n=2048 with 28-bit moduli directly (`python3 openntt.py --transf_type=NTT --n=2048 --q_count=2 --q_list=28 --io_band=<number of PEs × 2>`). It is the same operation as our transform.
- Multiply and add are in the same generator (`--coeff_arith=1` supports per-coefficient multiply, add, and subtract, README). This matches our chip's two operations.
- The paper has numbers for N=1024, 28 bits with 1 and 8 PEs, so we can first check whether a value synthesized again with the same tool lands near the paper's value (reproduction check).
- Caution: (1) The generator calls a Linux x86-64 ELF named `tool/pythonConnector.so` (read in the repository). It will probably run on Apporto RHEL8, but this is unconfirmed. (2) The memories and multipliers target the FPGA's BRAM and DSP (`ram.sv`, `rom.sv`, `intmul.sv`, and so on mention this). To synthesize with an ASIC flow, the memories would have to be replaced with standard-cell latches or memory-compiler macros. This change is unconfirmed, and making it weakens the fairness of "the public design as it is". (3) The testbenches and some files are Vivado-only. They do not run in our gate (Icarus).

**2. CoFHEE** (GPL-3.0, Verilog). Why we chose it:

- It is the only public RTL with silicon measurements. Compared with our "synthesis results are rough", the real chip value is a reference point.
- A synthesis script for DC already exists. If Apporto has DC, we can put our module through the same flow (needs the Apporto tool check recorded in the working notes).
- Caution: it is GPL-3.0, so we do not copy it into this repository's `ideas/` but keep it in `work/external/` (untracked). The Cortex-M0 RTL is left out under an NDA, so the repository's top level `ccs0302` may not run as it is (README). The realistic way is to detach and use only the NTT and multiplication pool part (`modules/multpool/rtl/`). To be fair we must also state the disadvantage of the large-area "128-bit modulus".

Reserve candidate: **acmert/parametric-ntt**. It is plain Verilog, so it has the advantage of running right away in open tools such as Icarus and Yosys. It has no license so we cannot put it in the repository, and it publishes no synthesis results or cycle counts. It is the alternative if the two above do not work on Apporto.

When comparing values synthesized from the two candidates with our chip, we fix the yardstick as follows. (a) Area and maximum frequency in the same tool and the same library, (b) throughput (transforms per second) divided by area and power, (c) record the version with the modulus width matched to 28 bits and the original width separately.

## Converted to throughput (rough)

Scaling OpenNTT (8 PE, n=1024, 28 bits, 2.2 µs at 320 MHz) to n=2048 gives about 4.4 µs per transform (a rough number assuming the cycle count is proportional to (N/2)·log N divided by the number of PEs). To match the required throughput of one transform per 0.24 µs, about 18 of these engines are needed. For CoFHEE (45 µs), about 190. This calculation assumes simple parallelization and does not include memory bandwidth or area limits. So whether "just stack public designs" is right must be checked with synthesized area, and here lies the structural reason that our chip builds the transform as a pipeline matched to the library stream. But this survey measured nothing about the gain of this structure.

## Chips without RTL or whose RTL we did not find (published numbers only)

| Chip | What | Process, frequency | Area, power | Performance | RTL |
|---|---|---|---|---|---|
| **IVE** (HPCA 2026, [arXiv 2512.01574](https://arxiv.org/abs/2512.01574)) | Single-server HE-PIR accelerator. For a server that reads the DB from DRAM. One unit (sysNTTU) handles transform, multiply, and fold. Modulus 28 bits (2^27 to 2^28), 4 residues | ASAP7 7nm synthesis, 1 GHz | 32 cores total 155.3 mm², peak 239.1 W. The HBM system is 59.6 mm², 68.6 W (transcribed). One core is 2.91 mm², 5.12 W | On DBs of 2/4/8 GB, 4,261 / 2,350 / 1,242 QPS (batched). 0.03/0.05/0.09 J per query. A 32-core CPU does the same work in 72/107/176 J. 1,243 times the earlier PIR hardware INSPIRE | Not found (we could not confirm any public mention on the paper side) |
| **INSPIRE** (ISCA 2022, [NSF PAR](https://par.nsf.gov/servlets/purl/10357545)) | PIR inside the storage device. Protocol and chip designed together | 28nm, 400 MHz | Total 39.562 mm², 15.947 (the unit was lost in extraction. Since the items are mW, I read it as about 15.9 W, transcribed) | On a 288 GiB DB, 36 seconds per query (FastPIR 28.4 minutes). Query size from 27 GiB to 3.6 MiB | Not found |
| **RISE** (TVLSI 2023, [arXiv 2302.07104](https://arxiv.org/abs/2302.07104)) | RISC-V SoC for the edge. Accelerates only **encryption and decryption** (turning a message into ciphertext). Not a server-side operation | GlobalFoundries 12nm, Synopsys DC, 1 GHz, SystemVerilog simulated with VCS | Baseline (core only) power 27.19 mW. Memory is 41.49% of it (11.4 mW) | Energy is up to 6191 times lower for encryption and 2481 times for decryption than using the core only (arXiv version. The TVLSI version says 5987 times and 1164 times) | Repository not found |

Read from our side, IVE is this. It supports our chip's operation choices in that it uses the same 28-bit moduli and the same transform structure. On the other hand, that chip is a datacenter part with HBM (155 mm², 239 W), and its throughput comes from batching queries 128 at a time and scanning once. Our home box has rare queries and power of single-digit watts. We must not take the numbers as they are and use them as evidence for our claim.

## Not found

- Public RTL repositories for IVE, INSPIRE, and RISE: they did not show up in search (the GitHub search API hit its limit and only part of it ran). It is "we did not find them", not "they do not exist".
- Measured power of CoFHEE: we could not confirm it in the arXiv body text.
- The cycle count on the N=1024 line of the OpenNTT paper PDF: text extraction broke it into "51,69". Reading it as 5,169 cycles matches (N/2)·log N = 5,120 (transcribed).
- RTL of public full FHE accelerators (F1, CraterLake, ARK, BTS, and so on): not looked at this time. Most are simulators or published numbers.

## Findings unfavorable to our claim

- **Dedicated chips are already public and even came out as silicon.** The transform part of our chip is itself not new. CoFHEE proved the NTT in silicon, and OpenNTT automatically generates an NTT of our size. What we can put forward is the combination "one chip does transform, multiply, and add while streaming the library at storage speed" and the home-power position. It is not the transformer itself.
- **It is hard to claim 5 to 10 times superiority with one transform operation.** OpenNTT already does n=1024, 28 bits in 2.2 µs on an FPGA. The cost of scaling this to the required speed (0.24 µs) is only an area problem, not a structure problem. The structural gain (streaming transform, a pipeline matched to storage) must be shown by synthesis, not by assumption.
- **A chip doing the same work already exists at datacenter scale.** IVE claims to cut energy per query by about 2,400 times compared with a CPU (72 J versus 0.03 J, rough, at 2 GB). It is right to bring this as evidence for "extremely inefficient on a general-purpose processor", but a large part of that gain comes from query batching (batch 128) and HBM. It will not come out the same on a home box with rare queries (rough, not measured).
- **A matrix accelerator inside the CPU already speeds up PIR a lot.** AltoPIR ([GitHub](https://github.com/GyuyeongKim/AltoPIR-public), [arXiv 2611.02376](https://arxiv.org/abs/2611.02376), Apache-2.0) serves a 1 GB DB at 2,013 QPS in batches of 128 queries on a 16-core server CPU with Intel AMX, 24 to 50 times faster than the earlier no-hint methods (published, read in the repository README). This is an LWE matrix-multiplication method and differs from the RLWE (NTT) method we use. But it means "a general-purpose processor cannot keep up" breaks depending on the method. We must keep the reason we chose the NTT method (communication volume) separate from the reason this chip exists. We could not confirm whether the laptop processor (Core Ultra 9 185H) has AMX (estimated: no).
- **The only edge-side prior work is RISE, and its direction is opposite.** RISE accelerates the work of my box doing encryption and decryption. We did not find, in this survey, an edge chip for the work we need, "the serving side multiplies the whole library". This is either a gap (favorable to us) or the work was not built because there is no demand (unfavorable). This survey cannot tell which.
