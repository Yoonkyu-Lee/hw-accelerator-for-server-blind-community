# Node box (node-box)

The first attempt, made before this repository: an always-on home node box does the operator's work for an operator-free community, and a 45 nm chip makes that work cheap. Only its multiplier was built as RTL; it is kept here so the RTL can be simulated against a golden model.

- **Origin:** repository `asu-eee-598-ahsml-fa26-notes`, folder `project/`, commit `adb977d`. Copied byte-exact: `chip/rtl/mont_mul_pipe.sv`, `run_syn.csh`, `syn_pipe.tcl`, `results/chip/cp9_synth.json`, `cp10_synth.json` (all now in `rtl/`). Rewritten for this repository: the golden model (from `gen_vectors.py`) and the testbench (from `tb_mont_mul_pipe.sv`).
- **Question:** a chip for the node box with a proof-verification unit (254-bit Montgomery multipliers and adders) and a transformer encoder for search embeddings.
- **Verdict:** closed. On an ordinary day the box needs no chip, and the spam flood that justified the verification unit is mostly absorbed by a connection policy on a Pi 5 without the unit. See "Verdict inputs".

## Verdict inputs (source journal CP numbers)

- Ingesting one post on a laptop CPU is almost all text encoding: encoder about 98 %, verify and decrypt about 0.5 % (measured, CP1).
- A laptop NPU already meets the backlog goal: 8 h of posts in 45 min, from 174 min (measured, CP4, CP5).
- The chip was justified by a spam flood: about 12,000 proofs/s to verify at 100 Mbps of 1 KB messages, 24-181 W on CPUs (estimated, CP6). Those numbers assume no limit on new connections.
- With a connection policy (known neighbours first, a cap on unknown connections, cut on the first invalid proof), a Pi 5 without the verification unit keeps every service rule unless an attacker hits at least 90 % of a newcomer's candidate boxes with about 3x10^4 connection attempts/s each. At 10^5/s the handshakes alone overload the host with or without the chip. The unit's remaining job: an admitted unknown connection costs the host 0.57 ms instead of 4.9 ms, so the cap can be about 8x higher (estimated, model, not measured; CP35). The band depends on the unmeasured cost of refusing a connection (assumed 2-50 us).

## Workload and chip work

- Workload: verify each received message's anonymous membership proof (Groth16 over BN254) and encode its text for search. The chip's work is the box's received traffic: each valid message is verified and encoded once per box (estimated, model counted; CP29, CP30).
- RTL exists only for the multiplier: `mont_mul_pipe`, word-serial CIOS, y = a * b * 2^-256 mod P, golden function `model/montgomery.py` `mont_mul`. The rest of the verification unit and the encoder are models in the source repository.
- The multiplier at W = 64, S = 1 (the chosen configuration): 0.28 mm^2 (283,293 um^2), longest path 3.33 ns (about 300 MHz), 129 mW, 1.76 nJ per multiply, 4 cycles per multiply when streamed (measured, synthesis: Design Compiler V-2023.12-SP5-1 `compile_ultra`, FreePDK45 OSU gscl45nm, power from SAIF of the timed VCS run, no placement or routing; numbers transcribed from the report screens into `rtl/cp10_synth.json`). Energy per multiply is power x 4 cycles x 3.4 ns (rough from measured).
- Interleaving S = 2-4 independent multiplications raised the clock only 1.20-1.22x with retiming (measured, synthesis, `rtl/cp10_synth.json`), below the 1.5x rule written before the run, so S = 1 was kept (CP10).
- In this repository: Icarus Verilog runs 1,000 golden vectors through both S = 1 and the source default S = 3. Streamed cycles per multiply are 4.00 at S = 1 and 4.01 at S = 3; first-result latency is 5 and 13 cycles (measured, simulation, `python tools/check.py node-box rtl`).
- The source model built a verification unit of 6 multipliers and 6 adders (2.12 mm^2) and a chip of 10.3 mm^2 with a 16 x 16 FP16 encoder and 2 MB SRAM (estimated, CP14, CP34).

## Not imported (in the source repository)

- The node box demo (real crypto, embeddings, search, sync, web UI), the community and sync simulators, the model checker, and the Timeloop/Accelergy encoder models.
- The source testbench `tb_mont_mul_pipe.sv` and `gen_vectors.py`. `rtl/run_syn.csh` still names them and `$CP9_ENV`; rerunning synthesis needs the source repository.

## Accepted intrinsic features (left as in the synthesized source)

- `mont_mul_pipe.sv` breaks this repository's RTL rules: asynchronous active-low `rst_n`, parameters W, S, TAGW instead of fixed constants, a valid/ready input with tags instead of start/done, registers without `_q`/`_d`. Changing it would detach it from the synthesis numbers.
- Icarus prints a "constant selects in always_* processes" note for this module; the gate ignores that note only (`tools/check.py` `SENSITIVITY_NOTE`).
- Synthesis numbers were transcribed from report screens, not copied as files.

## Added mechanisms

None.
