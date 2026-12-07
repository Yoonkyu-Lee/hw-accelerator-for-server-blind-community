# Survey 2, task B: the work of generating proofs

opus-5-5-worker, 2026-11-29. Done with web search and reading originals, without subagents. It took about 40 minutes.

## Labels

- **Original**: I opened and read the original myself (repository README, paper PDF).
- **Secondary**: I saw only a text in which a search engine summarized the original. I did not recheck the numbers in the original.
- **Rough**: I only calculated from the numbers above.
- Nothing was measured directly. Measuring directly is task C (Sol).

## Conclusion first

Proof generation **gets caught** by "it is one person's share of work, so a processor can handle it". This survey did not find a workload that slips through that net.

- **Anonymous rate limit and anonymous credentials:** one proof takes under 1 second on a laptop and 1 to 5 seconds on a phone (secondary).
  - RLN, Semaphore, and BBS+ fall here.
  - Even writing dozens of posts a day is a few seconds on a laptop and a few minutes on a phone (rough).
- **"My box honestly ran this model on this post" (zkML):** it was heavy until 2024. In 2026 public implementations it has dropped a lot.
  - Proving the embedding model BGE-small (33M) takes 0.83 seconds and 1.0 GB. GPT-2 takes 1.16 seconds (original: Jolt Atlas README, 32-core server, 16 tokens).
  - Moving to a laptop, it is a few seconds to ten-odd seconds per post (rough).
- **Trying to kill each one ourselves leaves nothing.**
  - Anonymous rate limits can be done with blind signatures, with ARC, or other paths without proofs, or with very light proofs.
  - zkML is not needed if the receiver can see the post, because the receiver can recompute the embedding directly and check.
  - It remains only when the receiver cannot see the post. Even then, it is a few seconds per post and one person's share.
- **The user decides the amount.** The rules only set an upper limit, and the amount of proofs is tied to the number of posts I write. It is not tied to the number of other people's requests or the size of other people's data, as a library scan is.

## 1. What is proved: published numbers

| Proof | Proof system | Circuit size | Proof generation | Verification | Label and source |
|---|---|---|---|---|---|
| Anonymous rate limit RLN-v3 | Groth16 (gnark) | Not found | About 90 ms (MacBook Air M2) | 1.7 ms | Secondary: [vac.dev rln-v3](https://vac.dev/rlog/rln-v3). The original is a JavaScript page, so we could not get the text |
| Anonymous rate limit RLN (original circuit) | Groth16 (circom, ark-circom) | Not found | Not found | — | [zerokit](https://github.com/vacp2p/zerokit), [PSE](https://pse.dev/blog/rate-limiting-nullifier-rln) |
| Anonymous set membership Semaphore (circom) | Groth16 | Not found | About 175 to 387 ms (Node), browser about 200 to 300 ms | — | Secondary: [HashCloak Noir report](https://hashcloak.github.io/semaphore-noir-final-report/benchmarks.html). We did not see the official v4 table ([docs](https://docs.semaphore.pse.dev/benchmarks)) |
| Same, ported to Noir | UltraHonk | — | Node about 296 to 538 ms, browser about 1 to 2 s | — | Secondary: same report. It gives the browser memory limit as the reason |
| Anonymous credential BBS (selective disclosure) | Sigma proof | Not applicable | About 1.65 ms (Ryzen 5800X), 11.3 ms (Raspberry Pi 4B), about 3.3 ms (M1 Pro) | — | Secondary: [selective disclosure survey paper](https://arxiv.org/pdf/2401.08196), [libbbs](https://github-redirect.dependabot.com/Fraunhofer-AISEC/libbbs) |
| Anonymous rate-limited credential ARC (IETF draft by Apple and Cloudflare) | Key-verified credential + a fixed number of sigma proofs | Not applicable | Not found | — | Secondary: [ARC crypto draft](https://datatracker.ietf.org/doc/html/draft-ietf-privacypass-arc-crypto-01). One credential makes a fixed number of mutually unlinkable tokens |
| zkML: small classifier (MNIST CNN) | EZKL (halo2) | — | 1310 s, 21 GB | — | Secondary, a competing team's table: [Bionetta](https://arxiv.org/pdf/2510.06784) |
| Same, Bionetta (UltraGroth, on-device) | — | — | 3.05 s, 0.27 GB, proof 0.88 KB | — | Secondary, self-reported. In exchange, it writes itself that compilation takes about 2000 times that of EZKL |
| zkML: embedding model BGE-small-en-v1.5 (33M) | Jolt Atlas (lookup, sumcheck) | — | **0.83 s, peak 1.0 GB**, proof 1.28 MiB | 90 ms | **Original**: [Jolt Atlas README](https://github.com/ICME-Lab/jolt-atlas), AWS c7g.8xlarge 32 cores, 16 tokens, median of three, commit d8fe08fde (2026-11-19) |
| zkML: GPT-2 (124M) | Jolt Atlas | — | 1.16 s, 2.8 GB | 106 ms | Original: same README |
| zkML: Qwen2-0.5B (494M) | Jolt Atlas | — | 2.71 s, 8.2 GB | 230 ms | Original: same README |
| zkML: GPT-2 | zkGPT | — | Under 25 s, proof about 101 KB | — | Secondary: [USENIX Sec '25](https://www.usenix.org/conference/usenixsecurity25/presentation/qu-zkgpt). We could not confirm the device |
| zkML: distilled GPT-2 | ZKML (EuroSys '24, halo2) | — | 66 min, 1 TB RAM | — | Secondary: citation in a survey paper ([survey](https://arxiv.org/pdf/2502.18535)) |
| zkML: 13B LLM | zkLLM (CCS '24) | — | Under 15 min, proof under 200 kB | — | Secondary: [arXiv 2404.16109](https://arxiv.org/abs/2404.16109) |

- **The trend in zkML:** In 2024 (EZKL, ZKML) even small models took minutes to hours. In 2025 to 2026 (zkGPT, Jolt Atlas) it came down to seconds.
- **Limit of Jolt Atlas:** the table is the project's own README and not an independent reproduction. It is for 16 tokens, so with our posts (e5 average 63 tokens, from the selection estimate) it could be several times longer (rough, we did not find the relation between length and time).

## 2. Speeding up proof generation

| What | Number | Label and source |
|---|---|---|
| Breakdown of Groth16 time | MSM and NTT together exceed 90%. In older GPU implementations MSM exceeds 70%. On a GPU with optimized MSM, NTT goes up to 90% | Secondary: [ZKProphet](https://arxiv.org/html/2509.22684v1), [cuZK](https://tches.iacr.org/index.php/TCHES/article/view/10961) |
| Witness computation | On mobile this can become the bottleneck. In an RSA verification circuit, witness about 5 s, proof about 2 s (iPhone 14 Pro Max) | Secondary: [mopro talk](https://docs.google.com/presentation/d/1afIEgm8oYRvteWxUd04CcMOxChAiHaD55d5AKd0RkvY/htmlpresent) |
| Breakdown of one example (Sapling Output 31,211 constraints, WebGPU) | Synthesis 14.5 ms, NTT (H polynomial) 152 ms, bucket sort (CPU) 92 ms, GPU MSM 781 ms | Secondary: [webgpu-groth16](https://docs.rs/crate/webgpu-groth16/0.1.0) |
| ZPrize MSM (FPGA, Jane Street) | One MSM (BLS12-377, 2^26 points) average 5.08 s, FPGA 52 W | Secondary: [Jane Street blog](https://blog.janestreet.com/zero-knowledge-fpgas-hardcaml/) |
| PipeZK (ASIC, 28 nm, ISCA '21) | End to end 10 times on a standard benchmark, 5 times on Zcash. Looking only at sub-blocks, 197 times and 77 times. Area 52.91 mm², 7.04 W | Secondary. Area and power were seen in a table of the follow-up paper [ZKPU](https://arxiv.org/pdf/2610.27530) and not confirmed in the original |
| SZKP (accelerator design) | Whole proof over 400 times a CPU, 3 times an ASIC, 12 times a GPU | Secondary: [arXiv 2408.05890](https://arxiv.org/pdf/2408.05890) |
| cuZK (GPU) | MSM 2.08 times and total 2.65 times earlier GPU implementations | Secondary. Not relative to a CPU |

- **Where it overlaps with our chip:** the two parts of proof generation are MSM (elliptic-curve point operations) and NTT. The NTT is the same operation as our streaming transform. But the field differs: the 254- to 381-bit fields of BN254/BLS12 versus our two 28-bit moduli. We cannot use the same RTL, and the multiplier width is 9 to 14 times (rough).
- **Baseline of the multiples:** most of the multiples above are relative to a single-core CPU or to earlier implementations. We did not find a number relative to "an optimized library using all cores".

## 3. Proofs at the edge

- **Groth16 on phones:**
  - Keccak256 (about 150,000 constraints) about 1.5 s, RSA verification (anon-aadhaar) about 6.5 s. iPhone 14 Pro Max, mopro native (secondary, talk above).
  - A circuit of 443,351 constraints takes about 4.5 s with rapidsnark on an iPhone 15 Plus (secondary, [mopro issue 44](https://github.com/zkmopro/mopro/issues/44)).
  - The browser was several times slower than native (same source).
- **Large-scale hash-based (STARK) measurement, FibRace:** 2,195,488 proofs were made on 1,420 kinds of devices. Most recent phones finished within 5 s, high-end devices within 3 s, and 3 GB or more of RAM was needed (secondary, [arXiv 2510.14693](https://arxiv.org/pdf/2510.14693)).
- **Stwo:** peak memory of a transaction proof on mobile is 2.1 GiB (secondary, news article).
- **On-device zkML Bionetta:** proves a small CNN in about 3 s with phone-class memory (0.27 GB) (secondary, self-reported).
- **Not found:** the time of Groth16 or Nova on low-power devices (Raspberry Pi class, router class). Only BBS has 11 ms on a Pi 4B.

## 4. Trying to kill each one ourselves

| Candidate | Killing question | Result |
|---|---|---|
| Anonymous rate limit (one proof per post) | Can it be done a cheaper way? Is it one person's share? | **Killed.** One proof is 0.1 to 0.4 s (laptop), 1 to 5 s (phone). With 20 posts a day it is a few seconds on a laptop and under 2 minutes on a phone (rough). With a server, a key-verified credential or blind token as in ARC or Privacy Pass works, but the issuer becomes an operator (this conflicts with "no server"). In our serverless picture RLN is right, and it too is light |
| Anonymous credential, reputation (BBS+, AnonRep type) | Same | **Killed.** It is in milliseconds |
| Making them in advance | What about inputs that are fixed only at the moment of writing a post? | In RLN the hash of the post and the time interval (epoch) are tied to the proof, so everything cannot be made in advance. Part of it, such as the witness computation of the Merkle path, can probably be done in advance (estimated, task C measures the share). It is already light, so there is no need to make them in advance |
| "I honestly ran a classifier or embedding on this post" (zkML) | Can't the receiver just rerun it? | **Mostly killed.** The neighbor who receives the post can see the post. One embedding is about 3 ms with e5-small (measured, selection estimate), so recomputing replaces the proof |
| Same, where the receiving side cannot see the input | Is it still heavy? | **Weakly remains, one person's share.** Example: in hidden search, a proof that the query vector is an honest embedding and within range. Here a BGE-small-class proof per post or query is 0.83 s on 32 cores (original). On a laptop it is a few seconds to ten-odd seconds (rough), so dozens a day is a few minutes. Also, to prove a hidden query we must add a lattice-side proof that the ciphertext holds the query vector, and we did not find its time |
| Proofs whose amount the rules set (retention proofs per period, and so on) | Can it be done with signatures or challenge checks? | **Killed.** Filecoin-style storage proofs are SNARKs because they are posted to a blockchain and everyone wants to verify cheaply (estimated). In our picture with no server and no chain, the neighbor can just ask for Merkle paths at random, and that is a few hashes |
| Proof aggregation and recursion (gather neighbors' proofs into one) | Who needs it? | **Killed.** Verification is already milliseconds, so there is no reason to aggregate. What happened on the verification side in an earlier project, being filled by a connection limit, happens on the generation side too |
| "Proof made with a key inside the chip" (combination with task A) | Is it computation or key protection? | Anonymous remote attestation (DAA) and BBS presentation are millisecond-class signatures and proofs (BBS is secondary, DAA time is in task A). **It is not heavy computation but the job of protecting a key.** If a chip is needed, it is as a security chip and not as an accelerator (estimated) |

## 5. Conclusion

- **Answer to the question:** proof generation gets caught by "it is one person's share, so a processor can handle it".
  - Anonymous rate limits and credentials take under 1 second on a laptop (secondary).
  - Even zkML, the heaviest, takes about 1 second for one embedding model on 32 cores in a 2026 public implementation (original).
  - The amount is tied to the number of posts I write, dozens a day.
- **We did not find a workload that is not caught, to put forward with a name and a number.**
  - The closest is "prove for every query that the hidden query is an honest embedding". It is 0.83 s on 32 cores (original) plus a lattice-side proof (time not found).
  - That too is tied to how many times one person asks, and is a few seconds to ten-odd seconds on a laptop (rough). It is weak as a hole for a chip to fill.
- **The point that existing accelerators cannot do big-number arithmetic is right.** Edge NPUs cannot do MSM over a 254-bit field, and ZK acceleration exists in FPGA (52 W), ASIC (PipeZK 7 W, 53 mm²), and GPU (secondary). But it is an amount that a phone CPU finishes in a few seconds even without a chip, so what a chip saves is only "a few seconds of waiting" and its energy.
- **The only angle this data shows if we open a new branch:** a structure where a low-power always-on box (router class) must, by the rules, regularly produce heavy proofs. This survey produced no evidence that such a structure is needed. On the contrary, "recompute without a proof" and "random questions from neighbors" erased most of it.

## Not found

- The constraint counts of the original RLN circuit and Semaphore v4, and official proof times measured on the same device. The vac.dev original did not give us text, so it stays secondary.
- On which device zkGPT's 25 s was measured.
- Generation time of lattice-based proofs (proof that the hidden-query ciphertext is correct).
- The multiple of a ZK accelerator relative to an optimized CPU library using all cores, and the power measured on the same work.
- ICICLE's mobile (Metal) multiple, and Cysic's public numbers.
- Proof times of Groth16, PLONK, Nova, and Binius measured on low-power devices.
