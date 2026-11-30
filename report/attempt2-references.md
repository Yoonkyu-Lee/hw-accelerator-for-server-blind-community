# Papers and repositories consulted

List each source we relied on or compared against, with three things: what it covers, the ideas and judgments drawn from it (decision numbers refer to `DECISIONS.md`), and sources. Number labels are **published** (paper), **checked in repository** (downloaded and read), **measured** (this repository), and **rough** (calculation only). Unfavorable evidence is retained.

Baseline: our chip enables a neighbor's box to scan its library and serve a chunk while hiding what was fetched (blind retrieval), and uses the same operations to produce scores on ciphertext (private semantic search). Operations are NTT of length 2,048 under two 28-bit moduli and multiply-and-add.

---

## A. Blind retrieval and private search

### Spiral and the public spiral-rs implementation
- **Covers:** single-server PIR, serving an item without the server knowing which. Combines two lattice cryptosystems, Regev and GSW, to target small responses and high server throughput.
- **What we learned:** our chip operations, transform and multiply-and-add, and query-size baseline came from here. A 16 KB query, 86 KB response, and roughly 1.7 MB initial uploaded key were measured with spiral-rs. Matching the reference model bit for bit to the public implementation revealed a differing primitive root (decision 10). One core scans a 1 GiB library in 4.0 seconds; all cores in 1.2 seconds (measured).
- **Unfavorable:** this implementation loads the library at 8× original size, making memory rather than computation the first bottleneck (starting point of decision 6). Its README says it is research code and side channels and memory safety have not been audited.
- **Sources:** https://eprint.iacr.org/2022/368 (paper), https://github.com/menonsamir/spiral-rs (implementation, checked in repository).

### SimplePIR and DoublePIR
- **Covers:** the same problem using different lattice computation, LWE matrix multiplication. The server performs fewer than one multiplication per item, making it very fast, at the cost of an initially downloaded hint proportional to library size.
- **What we learned:** the strongest correction to our claim. One core scans about 10 GB/s (published); our RLWE transform-based family achieves about 0.33 GiB/s on all laptop cores (measured). Thus “a processor cannot keep up” breaks depending on method (decision 23). For our size, 32 KiB chunk and 1 GiB library, calculated hint about 211 MiB, query 64 KB, response 211 KB (confirmed running `go test -run=BW`, `survey-1-baselines.md`).
- **Unfavorable:** it does the same work much faster; our advantage is communication (decision 24). Hints must be downloaded again when the library changes, a burden for frequently changing libraries.
- **Sources:** https://eprint.iacr.org/2022/949 (USENIX Security 2023), https://github.com/ahenzinger/simplepir (MIT, Go and C).

### YPIR
- **Covers:** eliminates hints on top of DoublePIR. Server preprocesses the library once; clients download nothing in advance. Final packing uses transforms our size, length 2,048 and two moduli.
- **What we learned:** showed where we stand between “small communication, large computation” and “small computation, large communication.” For a 32 GB library: 12.1 GB/s on one core and 2.5 MB total communication (published). We transfer about 0.1 MB/query (measured), about 1/25, which became the chip claim (decisions 23–25). The closed `blind-fetch` branch also used this paper's measurements to estimate computation under a monthly uplink budget.
- **Unfavorable:** authors measured throughput falling from 11.5 to 3.2 GB/s when lifting SimplePIR over transforms (published). Public code requires AVX-512 and cannot be measured on this laptop (`survey-1-baselines.md`). Standard YPIR supports 1–8-bit items; our chunks require YPIR+SP.
- **Sources:** https://eprint.iacr.org/2024/270 (USENIX Security 2024), https://github.com/menonsamir/ypir (MIT, 5,800 lines Rust and C++, checked in repository).

### Tiptoe
- **Covers:** private semantic web-document search. Embed documents, find similar clusters, then retrieve documents. Main computation is LWE matrix multiplication; BFV, which uses transforms, is only for pre-query hint compression.
- **What we learned:** supplied the search-then-fetch flow (decision 11). At 364 million documents: 145 server core-seconds/query, 56.9 MiB communication, 2.7 seconds latency (published).
- **Unfavorable:** evidence that software already works; $0.003/query (published). A one-round cluster method yields MRR@100 about 0.11–0.13, near tf-idf. Its main computation is not NTT, so it does not match our chip's core operation.
- **Sources:** https://networks.cs.northwestern.edu/CS497-s25/papers/sosp23-tiptoe.pdf, https://github.com/ahenzinger/tiptoe.

### Wally (Apple)
- **Covers:** semantic search hiding queries using BFV homomorphic encryption with transforms. Dummy queries and an anonymous network hide which cluster is queried.
- **What we learned:** a real search example using the same type of operations as our chip, plaintext–ciphertext multiplication and transforms. Communication 0.56–2.6 MB/query (published).
- **Unfavorable:** protection holds only with 100,000–500,000 clients per epoch (published), unsuitable for small neighborhoods of acquaintances.
- **Source:** https://arxiv.org/abs/2406.06761.

### Pacmann
- **Covers:** private semantic search following a graph with client-preprocessing PIR and no cryptography. Quality MRR@100 0.266.
- **What we learned:** server work is light, 0.10 seconds/query on one thread (published). Accepted as unfavorable evidence that search may not need a chip, supporting the choice to treat search as an auxiliary use of the same chip rather than its essential justification (decisions 11, 12).
- **Unfavorable:** unrelated to our chip. Initial full-index download, 2.7 GB, and tens of rounds per query do not fit our design.
- **Source:** https://proceedings.iclr.cc/paper_files/paper/2025/file/391d50b3fe1c59b3e2b8b644e0c8fe81-Paper-Conference.pdf (ICLR 2025).

### AltoPIR
- **Covers:** PIR using a CPU's Intel AMX matrix engine without a separate GPU.
- **What we learned:** 2,013 QPS with 128-query batches on a 1 GB library, 24–50× faster than prior methods (published, checked in repository README). Accepted the objection that CPUs already contain accelerators without a new custom chip.
- **Unfavorable:** LWE method and server CPU with AMX. We believe this laptop's CPU lacks AMX (estimated).
- **Sources:** https://arxiv.org/abs/2611.02376, https://github.com/GyuyeongKim/AltoPIR-public (Apache-2.0).

---

## B. Chip design

### OpenNTT
- **Covers:** automatically generates SystemVerilog transform hardware for a polynomial length and modulus, generating twiddle values on demand to reduce memory.
- **What we learned:** it can generate our 2,048-length, 28-bit-modulus transform and was chosen as a comparator (decision 26). At the same 28-bit width and length 1,024, FPGA Virtex-7 takes 15.5 µs with one PE and 2.2 µs with eight (published).
- **Unfavorable:** the transform itself is not novel. One transform alone cannot readily justify 5× (decision 26). Our proposed contribution is connecting transform, multiplication, and accumulation at storage speed and in the target power range. The generator invokes a Linux executable and memory targets FPGA, so ASIC synthesis requires changes.
- **Sources:** https://github.com/flokrieger/OpenNTT (MIT), https://eprint.iacr.org/2024/1740 (ICCAD 2024).

### CoFHEE
- **Covers:** coprocessor for homomorphic polynomial operations, transforms, pointwise multiplication, and addition. Fabricated and validated a 55 nm chip.
- **What we learned:** the only public RTL chip realized in silicon, a real-chip rather than synthesis-only reference (decision 26). 250 MHz, 12 mm² design area (published).
- **Unfavorable:** 128-bit moduli are much wider than ours. Looking only at one transform's latency, about 45 µs for n=2,048 (rough), it differs by two orders of magnitude from our required approximately 0.24 µs (rough). GPL-3.0; not copied into this repository.
- **Sources:** https://github.com/momalab/CoFHEE (GPL-3.0), https://arxiv.org/abs/2204.08742.

### IVE
- **Covers:** server PIR accelerator reading a database from DRAM and batching queries from multiple users. Combines transforms and multiplication in one device, using the same 28-bit modulus as us.
- **What we learned:** evidence that a dedicated chip actually helps this problem. 0.03 J/query versus 72 J for a 32-core CPU on a 2 GB DB (published). Confirms the chip's chosen transform and multiply-and-add operations were not wrong.
- **Unfavorable:** a data-center component with HBM: 155.3 mm², 239.1 W peak, ASAP7 7 nm synthesis (published). Much of the benefit comes from 128-query batches. Do not expect the same ratio in a home box with rare queries (decision 26).
- **Source:** https://arxiv.org/abs/2512.01574 (HPCA 2026).

### INSPIRE
- **Covers:** a PIR-specific chip inside an SSD, moving computation near storage because library read bandwidth is the bottleneck.
- **What we learned:** precedent close to our chip shape of streaming the library from storage (decisions 6, 21). A 288 GiB DB query takes 36 seconds versus 28.4 minutes for FastPIR; 28 nm, 400 MHz, 39.562 mm² (published).
- **Unfavorable:** 36 seconds/query is slow for a home box and IVE reports being 1,243× faster (published). It handles one query alone.
- **Source:** https://par.nsf.gov/servlets/purl/10357545 (ISCA 2022).

### RISE
- **Covers:** RISC-V SoC accelerating edge-device message encryption and decryption. Parallel butterfly hardware performs transforms; encryption and decryption share circuitry.
- **What we learned:** illustrated a processor-plus-accelerator SoC for an always-on low-power box. Baseline power 27.19 mW, GF 12 nm, 1 GHz (published).
- **Unfavorable:** opposite direction: encrypting locally versus multiplying an entire neighbor's library. This survey found no chip multiplying a library at the edge. We cannot tell whether that is a gap or lack of demand.
- **Source:** https://arxiv.org/abs/2302.07104 (TVLSI 2023).

---

## C. Serverless community structures

### Freenet (Hyphanet) darknet mode and OneSwarm
- **Covers:** directly connect only to known friends; reach others through friends of friends, friend-to-friend P2P.
- **What we learned:** prior work with our foundation's idea, directly connecting only to known people's boxes so strangers cannot see my IP. Decision 4, protecting identity structurally without computation, takes the same path.
- **Unfavorable:** the structure is not novel. Source-narrowing attacks have been demonstrated. In OneSwarm, an attacker controlling 15% of peers reveals sources of over 90% of remaining peers (published). Freenet has a statistical downloader-identification investigation technique, which Hyphanet disputes. The chip does not address this gap.
- **Sources:** https://www.hyphanet.org/pages/about.html, https://homes.cs.washington.edu/~arvind/papers/oneswarm.pdf (SIGCOMM 2010), https://www.freehaven.net/anonbib/cache/ccs2011-oneswarm.pdf (CCS 2011).

### Secure Scuttlebutt (Manyverse)
- **Covers:** replicate followed people's posts to the device for offline reading.
- **What we learned:** source of the unfavorable baseline “with a small library, fetching all and reading locally is simpler than PIR” (decision 25). It fully replicates feeds 2–3 hops through the follow graph, so a server cannot know what was read.
- **Unfavorable:** the simplest counterexample to needing our chip. Our method stands when libraries are large or neighbors want to serve only some material.
- **Source:** https://ssbc.github.io/scuttlebutt-protocol-guide/.

### Nostr
- **Covers:** a simple protocol where authors have signing keys and exchange posts through relay servers.
- **What we learned:** same pseudonym-as-signing-key model. But clients send `REQ` filters directly, so relays know what is read. This separates our serverless promise (decision 1) and reason to hide reading.
- **Unfavorable:** Nostr does not solve our reading-privacy gap, but its protocol is much simpler. The simpler approach may reach users first, unfavorable to us; user counts were not investigated.
- **Source:** https://github.com/nostr-protocol/nips/blob/master/01.md (NIP-01).

### Tor onion services
- **Covers:** connects service and user over six relays without either knowing the other's IP.
- **What we learned:** software already prevents strangers seeing my IP without a chip. We therefore did not assign this gap to the chip, instead addressing it with direct connections only among acquaintances (decision 4).
- **Unfavorable:** a low-latency path retains attacks observing both ends, a shared limitation of Tor and Session. We did not read Tor primary sources this time, only overview documentation.
- **Source:** https://community.torproject.org/onion-services/overview/.

---

## D. Closed and unopened paths

The repository record contains no evidence that the following three were read. They address related problems, hiding authorship and pricing pseudonyms; only their connections to closure decisions are recorded. The orchestrator decides whether to include them.

### Riposte
- **Covers:** anonymous broadcast using several servers that do not know which slot a user wrote; PIR reversed from reading to writing. An experiment used three servers and 2,895,216 users (published).
- **Connection:** envelope shuffle (decision 3) also aimed to hide authorship. Both require honest servers or shuffling boxes and post in rounds. Ours closed because bandwidth bottlenecked before computation.
- **Source:** https://people.csail.mit.edu/henrycg/pubs/oakland15riposte/ (IEEE S&P 2015).

### Dissent
- **Covers:** strong anonymous group communication in the DC-net family, requiring at least one honest server. Cost scales linearly with users. Scaled to 5,000 users on DeterLab (published).
- **Connection:** prior work solving the envelope-shuffle problem by another path. It too encounters the closed branch's bandwidth-first bottleneck, in server communication.
- **Source:** https://people.csail.mit.edu/henrycg/pubs/osdi12dissent (OSDI 2012).

### Verifiable delay functions (VDF)
- **Covers:** sequential computation in which each step must finish before the next, preventing parallelization, while results verify quickly.
- **Connection:** foundation for pricing pseudonyms by waiting time (`curation/curation.md`), which was not opened (decision 8). Dividing computation does not reduce total voice, and per-neighbor shares accomplish the same thing without computation.
- **Source:** https://eprint.iacr.org/2018/601 (CRYPTO 2018).

---

## One-page summary

- We relied on Spiral for operations and sizes, public spiral-rs for reference-model correctness, IVE and INSPIRE for chip shape, OpenNTT and CoFHEE as comparators, and Freenet, OneSwarm, and SSB for structure.
- Greatest corrections: SimplePIR and YPIR show “a processor cannot keep up” depends on method; AltoPIR shows acceleration already inside CPUs; SSB offers fetch-all.
- Where our claim stands: a low-communication method, about 0.1 MB/query measured, needs large computation and the chip handles it. Where bandwidth is ample, this chip is unnecessary.
