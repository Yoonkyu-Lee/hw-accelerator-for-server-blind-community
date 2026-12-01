# Energy to read one value from memory around 45 nm

Survey date: 2026-11-29. The orchestrator asked about an activation byte and a weight byte per product in the dot-product module. One multiply-accumulate (MAC) costs about 1.0–1.4 pJ (synthesis estimate). If those two bytes cost more, the architecture needs to change. Labels: **published** (I read the PDF directly), **slides** (I read the authors' slides directly), **secondary source**, **tool estimate** (CACTI or OpenRAM output, **unavailable in the initial pass**), **my division**, **rough**, **from memory** (unverified), and **not found**.

**The environment initially blocked CACTI. It ran after the user authorized it.** Sections 1–5 use published papers and slides. **Section 6 gives CACTI estimates.** Its wide-read figure (0.33 pJ/B for 8 KB) changes the conclusions of sections 2–3, which use 1.25 pJ/B. **Read section 6 first.**

## 1. Energy per read, by process, capacity, and width

| Target | Process | Capacity | Bits per read | Energy | Per byte (my division) | Source and label |
|---|---|---|---|---|---|---|
| Register file | 45 nm | 16 words | 16 | **0.12 pJ** | 0.06 pJ/B | [Pedram et al., Dark Memory (IEEE Micro 2017), Table I](https://arxiv.org/abs/1602.04183) (published, transcribed. Columns were misaligned, so I inferred the row correspondence.) |
| Register file | 45 nm | 64 words | 16 | **0.23 pJ** | 0.115 pJ/B | Same table |
| SRAM | 45 nm | 4K words (8 KB) | 16 | **8 pJ** | 4 pJ/B | Same table |
| SRAM | 45 nm | 32K words (64 KB) | 16 | **11 pJ** | 5.5 pJ/B | Same table |
| DRAM | 45 nm class | - | 16 | **640 pJ** | 320 pJ/B (40 pJ/bit) | Same table (2,560 pJ in the 64-bit column) |
| SRAM | 45 nm | 32 KB | 32 | **5 pJ** | 1.25 pJ/B | [EIE Table I](https://arxiv.org/abs/1602.01528) cites Horowitz (published) |
| DRAM | 45 nm | - | 32 | **640 pJ** | 160 pJ/B (20 pJ/bit) | Same table (published) |
| Cache | 45 nm | 8 KB / 32 KB / 1 MB | 64 | About 10 / 20 / 100 pJ | 1.25 / 2.5 / 12.5 pJ/B | **From memory** (Horowitz ISSCC 2014). The figure's font was garbled, so I could not read it. The text says a cache fetch costs 20 pJ and that DRAM access remains expensive even if improved to 10 pJ/bit, or 0.6 nJ per 8 bytes ([original](https://gwern.net/doc/cs/hardware/2014-horowitz-2.pdf), read directly). |
| DRAM | 45 nm | - | 64 | About 1.3–2.6 nJ | 160–325 pJ/B | **From memory** (same table) |
| **Eyeriss relative values** | Measured on commercial 65 nm | Register file 0.5–1 KB / neighbor in array / buffer 100–500 KB / DRAM | One 16-bit MAC = 1 | **1 / 2 / 6 / 200** | - | [ISCA 2016 slides](https://eems.mit.edu/wp-content/uploads/2016/06/eyeriss_isca_2016_slides.pdf) (slides read directly, “measured in commercial 65 nm process”). A search summary gives different ratios for the authors' ISSCC 2016 slides (500/10/3), **unverified**. Figure 22 of the Sze et al. survey (arXiv 1703.09039) also gives 1/2/6/200. |
| Open SRAM density | FreePDK45 | OpenRAM generator | - | 0.826 Mb/mm² (area only, no energy table found) | - | [OpenRAM results](https://github.com/VLSIDA/OpenRAM/blob/stable/docs/source/results.md) (read). At this density, 8 KB is about 0.08 mm², 64 KB about 0.6 mm², and 1 MB about 10 mm² (rough, assume peripheral circuits included). |
| Small latch or flip-flop buffer (SCM) | 65 nm | 1 KB (256×32) | 32 | **No absolute value found.** Read power more than 65% lower than foundry SRAM. | - | Teman et al., ACM TODAES 2016 (search summary, secondary). Meinerzhagen et al.: dynamic-latch SCM is smaller than commercial 6T SRAM macros up to about 2 kb (ISSCC 2012 poster, search summary). |
| **Rough 1 KB flip-flop buffer** | 45 nm | 1 KB (512 words) | 16 | **About 1.3 pJ** (0.7 pJ/B) | 0.7 pJ/B | **My interpolation:** log-linear between the 64-word entry (0.23 pJ) and 4K-word SRAM (8 pJ) in Pedram's table. They are different circuit types, so this is weak evidence. |
| DDR3 | 2012 | - | - | **70 pJ/bit** at 100% bus use, 260 pJ/bit at low utilization | 560 pJ/B | [Malladi et al., ISCA 2012 slides](https://www.seas.upenn.edu/~leebcc/documents/malladi2012-isca-slides.pdf) (slides, system level, includes static power) |
| **LPDDR2** | 2012 | - | - | **About 40 pJ/bit** (one-half to one-fifth of DDR3) | 320 pJ/B | Same slides (system level) |
| **LPDDR4 (current)** | - | - | - | **No primary source found.** JEDEC slides leave I/O energy per bit as “TBD.” Their table shows power at 1, 2, 5, and 10 pJ/bit only ([JEDEC slides](https://pc.watch.impress.co.jp/img/pcw/docs/1197/355/JEDEC.pdf)). One summary gave about 3 pJ/bit, which I could not verify from the slides. | - | Not found. For reference, HBM3E/4 is about 6 pJ/bit (arXiv 2610.14244 summary). HBM2e at about 4 pJ/bit and DDR4/5 at about 40 pJ/bit are from **forum comments** (low confidence). |

**Cautions:** (a) For the same “8 KB SRAM,” using a 16-bit versus 64-bit **read width** changes energy per byte by a factor of 3 (4 vs. 1.25 pJ/B above). Pedram's footnote says SRAM fetches 64–256 bits internally, so using only a few bits raises the per-bit cost. (b) Rows use different methods: circuit estimates, measurements of commercial chips, or system-level measurements. (c) I transcribed the row correspondence and the “0.18 pJ add” and “0.62 pJ multiply” from Pedram's misaligned columns. They agree with the text saying that three register reads at 0.36 pJ cost more than a 0.18 pJ add.

## 2. Relative to one 8-bit MAC

Use two denominators. **Ideal 8-bit MAC ≈ 0.3 pJ** (rough). Quadratically scaling Pedram's 0.62 pJ 16-bit multiply gives about 0.16 pJ at 8 bits, with about 0.1 pJ for addition. Horowitz's 8-bit multiply, about 0.2 pJ, is on the same scale. **Our synthesized MAC ≈ 1.04 pJ** (the orchestrator's figure).

| Read source (45 nm) | Energy per byte | Multiple of ideal MAC (0.3 pJ) | Multiple of our synthesized MAC (1.04 pJ) |
|---|---|---|---|
| Small register file (64 words, 128 B) | 0.115 pJ | **About 0.4×** | About 0.11× |
| 1 KB flip-flop buffer (interpolated) | About 0.7 pJ | About 2× | About 0.7× |
| **8 KB SRAM**, full wide read | 1.25 pJ | **About 4×** | About 1.2× |
| 8 KB SRAM, byte at a time through a 16-bit port | 4 pJ | **About 13×** | About 3.8× |
| 64 KB SRAM (16-bit port) | 5.5 pJ | **About 18×** | About 5.3× |
| 1 MB SRAM (from memory, 64 bits) | 12.5 pJ | About 42× | About 12× |
| **DRAM** | 160–320 pJ | **About 530–1,070×** | About 150–310× |

(Eyeriss's 65 nm values normalize a 16-bit MAC to 1: register file 1, buffer 6, DRAM 200. **An 8-bit MAC is cheaper than a 16-bit MAC, so the same memory costs more relative to it.**)

**In one line:** Relative to one 8-bit MAC at 45 nm, **one byte costs 0.4 for a small register file, 4–13 for 8 KB SRAM, about 18 for 64 KB SRAM, and about 500–1,000 for DRAM.** Fetching two fresh SRAM bytes per product costs 8–26× ideal arithmetic energy, or 2.4–7.6× our synthesized MAC.

## 3. What this means for our architecture (rough)

- **Change the design if the dot-product module fetches a fresh activation byte and weight byte from SRAM for every product.** Even an 8 KB wide read (1.25 pJ/B) gives 2.5 pJ per MAC, or 2.4× our synthesized 1.04 pJ MAC. Through a 16-bit port the cost is 8 pJ/MAC (7.7×).
- **Reuse needed to put memory below arithmetic:** Reuse each fetched byte across N MACs. Memory energy per MAC is `2 × 1.25 pJ ÷ N` (8 KB wide read). At **N ≥ 2.4**, it is at most the arithmetic cost. At **N ≥ 24**, it is at most 10% (relative to our 1.04 pJ MAC). With register-file reads (0.115 pJ/B), N ≥ 0.22 is nearly always satisfied.
- **Our work is matrix multiplication (token count × 768 × 768–2304), so reuse can be high.** A weight byte can serve every token (256 times for 256 tokens, or 25,600 times for 100 candidates processed together). An activation byte can serve every output column (768–2304 times). Broadcasting weights and holding activation rows in registers puts N in the hundreds and memory energy at a few percent of arithmetic or below (rough). **Change the two fresh reads per product. The arithmetic structure can stay.**
- **DRAM weight reads** (23 MB and 278 MB of 8-bit weights, decision 74): Rereading weights per candidate costs **3.7–7.4 mJ** for the small model (23 MB × 160–320 pJ/B), **1.2–2.4×** its 3.0 GMAC × 1.04 pJ = 3.1 mJ arithmetic. The medium model costs **44–89 mJ** (278 MB × 160–320 pJ/B), **1.4–2.9×** its 29.7 GMAC × 1.04 pJ = 31 mJ arithmetic (rough). **A batch of 100 candidates sharing each weight read brings this to about 1–3% of compute or less.** This supports processing 100 candidates together at each layer. However, keeping 23 MB in on-chip SRAM takes substantial area (at 0.826 Mb/mm², 23 MB takes about 220 mm², rough), so stream by layer.

## 4. Unfavorable evidence

1. **Our chip does not yet include memory costs** (point 4 under unfavorable evidence in `survey-3-same-process.md`). With arithmetic at 1.04–1.4 pJ, memory costs 2–8× arithmetic without reuse, as shown here. We cannot claim the chip beats an NPU by a given factor.
2. **Prior full-chip figures already include memory** (DianNao 2.15 and ELSA 2.7 pJ/MAC, for example). Adding memory to our 1.04 pJ arithmetic can put us on the same scale (rough).
3. **SRAM read energy is very sensitive to width** (4 vs. 1.25 pJ/B). Feeding sixteen 8-bit products takes 256 bits (32 bytes) per read. A port that does not match can triple the cost.
4. **I found no primary source for present-day LPDDR4.** A design decision needs the original figures from a Micron power-calculation note (such as TN-53-01) or the JEDEC specification.
5. **I found no absolute value for a 1 KB flip-flop buffer.** The 1.3 pJ above is my interpolation and has weak support.
6. **Horowitz's 64-bit cache and DRAM figures are from memory.** I could not read the original figure. The EIE citation (5 pJ for 32 bits from 32 KB SRAM, 640 pJ for DRAM) and Pedram table (8 pJ for 16 bits from 8 KB) in this document are on the same scale, supporting the direction of the comparison.

## 5. Values not found
- Read energy for FreePDK45 SRAM from OpenRAM and CACTI (the tools had not run in the initial pass).
- Absolute 45 nm energy for latch-based memory and buffers around 1 KB.
- Primary per-bit energy source for current LPDDR4/5.
- Horowitz's original figure for energy by cache size.

## 6. CACTI estimates (run with user authorization, 2026-11-29)

**Tool:** Built [HewlettPackard/cacti](https://github.com/HewlettPackard/cacti) from `~/bl/cacti` in WSL using `make` and ran it with `-infile`. **Configuration:** 0.045 µm, pure RAM (“ram,” no tags), associativity 1, one read/write port, `itrs-hp` cells and peripherals, 360 K, ED² optimization (CACTI default), one bank. Set the **output width to 8, 64, and 256 bits** and report dynamic energy per read. **Label: tool estimate** (circuit model, without a silicon measurement). Leakage is excluded. Assume every bit of a read is used.

| Capacity | 8-bit read | 64-bit read | 256-bit read | Per byte (8 / 64 / 256 bits) | Area (data array, mm²) |
|---|---|---|---|---|---|
| 1 KB | 1.07 pJ | 1.61 pJ | 8.31 pJ | 1.07 / 0.20 / 0.26 pJ/B | 0.004–0.013 |
| 4 KB | 2.50 pJ | 3.32 pJ | 9.40 pJ | 2.50 / 0.41 / 0.29 | 0.015–0.022 |
| **8 KB** | 4.69 pJ | 6.05 pJ | **10.7 pJ** | 4.69 / 0.76 / **0.33** | 0.029–0.035 |
| 16 KB | 9.02 pJ | 8.91 pJ | 13.6 pJ | 9.02 / 1.11 / 0.42 | 0.055–0.061 |
| **64 KB** | 11.2 pJ | 21.2 pJ | **36.3 pJ** | 11.2 / 2.65 / **1.13** | 0.22–0.25 |
| 256 KB | 16.4 pJ | 46.0 pJ | 99.8 pJ | 16.4 / 5.75 / 3.1 | 0.9–1.0 |
| 1 MB | 27.1 pJ | 77.2 pJ | 207.7 pJ | 27.1 / 9.65 / 6.5 | 3.6–4.2 |
| 4 MB | 65.7 pJ | 139.5 pJ | 440 pJ | 65.7 / 17.4 / 13.8 | 13.7–15.0 |

- **Earlier literature values:** For 8 KB SRAM, Pedram's 16-bit read is 8 pJ. CACTI gives 4.7 pJ at 8 bits and 6.05 pJ at 64 bits, on the same scale. At 64 KB, Pedram gives 11 pJ at 16 bits and CACTI gives 21 pJ at 64 bits, about 2× higher. CACTI's 77 pJ at 1 MB and 64 bits is close to the 100 pJ I recall from Horowitz.
- **Density:** CACTI's 1 MB at 3.6 mm² gives about 2.3 Mb/mm², about 3× OpenRAM FreePDK45's 0.826 Mb/mm². OpenRAM gives larger areas and is the more conservative area estimate.
- **Limits:** One bank, ED² optimization, and high-performance transistors. Low-power cells or other objectives will change the figures. The configuration files are at `~/bl/cacti/runs/c_0.045_*.cfg` (WSL).

**How these figures change sections 2–3:**
- **Wide reads greatly lower per-byte energy.** Reading 8 KB at 256 bits (32 bytes) gives **0.33 pJ/B**, one-quarter of the 1.25 pJ/B above (Horowitz, 32-bit read). If the 32 bytes for 16 products per cycle (16 activation + 16 weight) arrive in **one 256-bit read**, **memory energy is 0.66 pJ per MAC**, or **0.63×** our 1.04 pJ synthesized MAC.
- **Reads get expensive at 64 KB and above.** At 256 bits, 64 KB costs 1.13 pJ/B (2.3 pJ per MAC, 2.2× arithmetic). 1 MB costs 6.5 pJ/B (13 pJ per MAC). **Keep the local buffer within 8–16 KB.**
- **Reuse to bring memory below 10% of arithmetic:** For 8 KB at 256 bits, `2 × 0.33 ÷ N ≤ 0.104` gives **N ≥ 6.3**. At 64 KB, N ≥ 22 (our synthesized MAC at 1.04 pJ). The earlier N ≥ 24 is close to the 64 KB case, while a wide 8 KB read relaxes the requirement.
- **Reading one 8-bit byte at a time costs 3–10× more** (4.69 vs. 0.33 pJ/B at 8 KB). Matching the port to the data needed by 16 products is **the first design requirement**, as in unfavorable point 3 of section 4.
- **Area:** One 8 KB bank is about 0.03 mm², comparable to our 0.033 mm² dot-product module. One bank per 16 products would roughly double the arithmetic block's area.
