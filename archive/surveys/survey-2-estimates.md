# Semaphore anonymous-posting proofs measured on this laptop

**Conclusion.** If the posting scope and the membership list are known in advance, the proof for one post took **0.948 seconds** on one logical CPU and **0.182 seconds** on all of them (measured directly). Even if we start from preparation every time, 30 posts per day use about **32 CPU-seconds** of one logical CPU (rough). This load alone gives no grounds for a separate proof accelerator. If the service is one where the waiting time of one post matters, the roughly **1 second** on a single core must be examined separately.

## What we ran

We used the **v4.13.0** artifacts that Semaphore **v4.14.5** requests by default, snarkjs **0.7.5** **BN254 Groth16**, and ffjavascript **0.3.1** (checked in public code and the installed copy). The circuit depth is **10**, and the group is **1,024** synthetic membership entries (experiment setting). **3,971** constraints, **3,984** witness entries, **4** public inputs and outputs, and an NTT domain of **4,096 points** were confirmed from the distributed `zkey`. We identified the public-signal rows appended to the end of the coefficient section and obtained the constraint count from the number of the first row. We read the source and the distributed files directly. [proof generator](https://github.com/semaphore-protocol/semaphore/blob/v4.14.5/packages/proof/src/generate-proof.ts) · [circuit source](https://github.com/semaphore-protocol/semaphore/blob/v4.13.0/packages/circuits/src/semaphore.circom) · [distributed zkey](https://snark-artifacts.pse.dev/semaphore/4.13.0/semaphore-10.zkey) · [snarkjs key-writing code](https://github.com/iden3/snarkjs/blob/v0.7.5/src/zkey_new.js) · [file hashes and read values](../work/external/2026-11-29-semaphore-estimate/artifacts.txt)

The device is Windows 11 Pro on an Intel Core Ultra 9 185H (**16** physical cores, **22** logical CPUs), Node **v26.13.1** (checked on the device). The single condition applied snarkjs `singleThread` together with Windows process affinity and pinned the run to one of the logical CPUs with the highest performance class. The all condition opened every logical CPU with snarkjs's default multithreading. For each condition we changed the post and ran **3 times** in sequence in a fresh process (experiment setting). Node process start, dependency download, and the time to build the membership list were subtracted from the posting delay. We did not clear the operating system file cache. We could not confirm whether other agents were idle. [device and runtime environment](../work/external/2026-11-29-semaphore-estimate/machine.json) · [code that measures with affinity set](../work/external/2026-11-29-semaphore-estimate/measure.py)

## Time and memory

All are **measured directly**, as the **median of 3 runs** per condition. "Prepared" means the membership path, local WASM and proving-key bytes, and the curve engine were prepared before the post was fixed. "Prepared up to the witness" is when the posting scope and the membership root are also fixed in advance. Verification is the official `verifyProof` call with the curve engine already on. Memory is the peak RSS of the Node process read right after generation. RSS includes the preparation and the workers. [raw samples](../work/external/2026-11-29-semaphore-estimate/measurements.jsonl) · [aggregate](../work/external/2026-11-29-semaphore-estimate/summary.txt) · [verifier source](https://github.com/semaphore-protocol/semaphore/blob/v4.14.5/packages/proof/src/verify-proof.ts)

| CPU | Preparation | Generation after posting | Verification | Peak RSS | Preparation before posting |
|---|---|---:|---:|---:|---:|
| One logical CPU | None | 1,182.6 ms | 13.26 ms | 150.9 MiB | — |
| All | None | 398.7 ms | 18.98 ms | 451.3 MiB | — |
| One logical CPU | Path, key, engine | 1,026.7 ms | 12.84 ms | 131.6 MiB | 154.3 ms |
| All | Path, key, engine | 223.4 ms | 21.69 ms | 450.9 MiB | 165.5 ms |
| One logical CPU | Up to the witness | 947.8 ms | 13.47 ms | 131.5 MiB | 221.6 ms |
| All | Up to the witness | 182.4 ms | 21.99 ms | 444.9 MiB | 216.9 ms |

The proof body, with point coordinates packed by ABI, was **256 bytes**. Packing depth, root, the duplicate-posting identifier (nullifier), message, and scope together as fixed-width ABI fields gave **416 bytes** (measured directly, this experiment's serialization). [measurement code](../work/external/2026-11-29-semaphore-estimate/bench.mjs) · [raw samples](../work/external/2026-11-29-semaphore-estimate/measurements.jsonl)

### Share of generation time

We divided the stage times of the run whose generation time is the median by the total time of the same run (measured directly). MSM is the multi-scalar multiplication, NTT is the forward and inverse finite-field transform, and witness is Circom's witness computation call. Key reading, curve and worker initialization, WASM preparation, the multiplications for moving the transform points, and proof finalization are counted in "other". [snarkjs proving stages source](https://github.com/iden3/snarkjs/blob/v0.7.5/src/groth16_prove.js) · [instrumentation code](../work/external/2026-11-29-semaphore-estimate/instrument.py) · [aggregate](../work/external/2026-11-29-semaphore-estimate/summary.txt)

| CPU | Preparation | MSM | NTT | Witness computation | Other |
|---|---|---:|---:|---:|---:|
| One logical CPU | None | 70.4% | 3.4% | 3.8% | 22.4% |
| All | None | 27.0% | 7.0% | 8.6% | 57.4% |
| One logical CPU | Path, key, engine | 84.5% | 4.0% | 4.1% | 7.3% |
| All | Path, key, engine | 48.3% | 13.2% | 14.9% | 23.7% |
| One logical CPU | Up to the witness | 90.9% | 4.2% | 0.0% | 4.9% |
| All | Up to the witness | 61.2% | 22.0% | 0.0% | 16.8% |

## How far can we go before posting?

- The hash of the post is fixed when the post is finalized. `scope` is set by the posting rule. For example, if the day and the posting slot are agreed in advance, the scope is also known in advance. The same identity and scope produce the same duplicate-posting identifier, so the verifier rejects a value already used in a scope. In practice, when we left the proof as it was and changed only the post or only the scope, the official verifier rejected each (confirmed directly). [circuit source](https://github.com/semaphore-protocol/semaphore/blob/v4.13.0/packages/circuits/src/semaphore.circom) · [official generation and verification test](../work/external/2026-11-29-semaphore-estimate/bench.mjs)
- **Even when neither the post nor the scope is known**, if the membership root is kept, the path, key, and engine can be prepared. When we brought this preparation forward, the median after posting dropped by **13.2%** on one logical CPU and **44.0%** on all of them (difference of measured medians). A box that stays on can spread the initialization cost over several posts. [raw samples](../work/external/2026-11-29-semaphore-estimate/measurements.jsonl)
- **When the posting scope and the membership root are fixed**, we also prepared the witness with a temporary message. Replacing it with the real message in the same circuit changed **2 of the 3,984 cells** of the witness. They are the public message and its square. In a control that changed only the scope, **238 cells** changed (confirmed directly). Filling in only the two message-related cells at the right time gave every byte the same as a witness obtained by ordinary generation, and the official verifier accepted the proof made by the same snarkjs. The time after posting dropped by **19.9%** on one logical CPU and **54.3%** on all of them compared with the case without preparation (difference of measured medians). If the scope or the membership root changes, the witness is made again. A separate implementation that brings MSM and NTT forward is not included in these numbers. [circuit source](https://github.com/semaphore-protocol/semaphore/blob/v4.13.0/packages/circuits/src/semaphore.circom) · [byte comparison code and instrumentation](../work/external/2026-11-29-semaphore-estimate/bench.mjs) · [aggregate](../work/external/2026-11-29-semaphore-estimate/summary.txt)

## From what posting volume does it become a burden?

In the condition prepared up to the witness, the total CPU time for one post after posting was **0.860 CPU-seconds** on one logical CPU and **1.595 CPU-seconds** on all of them (measured directly). The after-posting cost of **30 posts per day (example)** is about **26 CPU-seconds** and **48 CPU-seconds** respectively (rough). The CPU time to prepare in advance the witness for each posting slot is missing from these two numbers. If we set the start of the burden at **1%** of the time one logical CPU gives in a day, that is **864 CPU-seconds** (assumed), it starts from about **1,005 posts** and **542 posts** per day respectively with the scope and root prepared in advance (rough). With the values measured when we start from preparation at every posting, it is about **802 posts** and **367 posts** per day respectively (rough). In this case **30 posts** per day on one logical CPU is about **32 CPU-seconds** (rough). This estimate covers the cost of generating one person's proofs. The verification load of proofs coming in from other boxes and the battery consumption must be measured separately. [CPU time originals](../work/external/2026-11-29-semaphore-estimate/measurements.jsonl) · [calculation](../work/external/2026-11-29-semaphore-estimate/summarize.py)

## Reproduction

Copy the [original folder](../work/external/2026-11-29-semaphore-estimate/) to a temporary folder outside the repository and run it in Windows PowerShell. `measure.py` writes again to `measurements.jsonl` in the working folder. After a clean install from the lock file, we ran the official generation and verification and the witness comparison again to confirm.

```powershell
npm.cmd ci --no-audit --no-fund
node bench.mjs smoke
python instrument.py
"run" | node bench.mjs all inspect 1
python read-key.py
python measure.py
python summarize.py
```
