# Searching by meaning while hidden: a survey of existing methods (2026-11-28, about 25 minutes)

Labels: **published** (read in the original), **read in the repository** (GitHub/HF page), **estimated** (converted by me from published values), **rough** (calculation only), **not found**.
What we read directly in the original: Tiptoe (SOSP'23 PDF copy), Wally (arXiv HTML v6), Pacmann (ICLR'25 PDF), Amora (arXiv 2610.21174), YPIR (authors' PDF). For Panther, Respire, and Compass we saw only the abstract or secondary citations (ePrint blocks automated requests with 403). Those numbers are marked "abstract" separately.

Sources
- Tiptoe: https://networks.cs.northwestern.edu/CS497-s25/papers/sosp23-tiptoe.pdf (copy of the SOSP'23 original), https://github.com/ahenzinger/tiptoe , https://github.com/ahenzinger/underhood
- Wally: https://arxiv.org/html/2406.06761v6
- Pacmann: https://proceedings.iclr.cc/paper_files/paper/2025/file/391d50b3fe1c59b3e2b8b644e0c8fe81-Paper-Conference.pdf
- Amora: https://arxiv.org/pdf/2610.21174
- YPIR: https://cs.utexas.edu/~dwu4/papers/YPIR.pdf
- Panther: https://eprint.iacr.org/2024/1774 (abstract only)
- Respire: https://eprint.iacr.org/2024/1165 (abstract only)
- Compass: https://www.usenix.org/conference/osdi25/presentation/zhu-jinhao (abstract only)
- MiniLM-v2 NPU numbers: https://huggingface.co/qualcomm/MiniLM-v2

## 1. By method

### Tiptoe (SOSP 2023)
- What it hides: the query content (what is being searched). It does not hide when the search happens. Cryptography only, no server collusion assumption. **Published**
- Server computation: the core (ranking, fetching URLs) is a SimplePIR-style **LWE (Regev) matrix-vector product**, 64-bit integer multiply-add with modulus 2^64. To reduce the download, the server uses a second cipher (BFV in Microsoft SEAL, **RLWE**) to do "solve the hint under encryption" (C·Enc2(s)). This RLWE part does not depend on the query, so it is done ahead of the query as a "query token". Preprocessing: document embeddings (msmarco-distilbert-base-tas-b, 768 dimensions) are reduced by PCA to 192 dimensions and signed 4 bits, and split with a k-means variant into clusters of about 50,000 documents (20% go into two clusters). A query looks at only the nearest cluster. **Published**
- Cost (text, 364 million documents): per query, server 145 core-s, communication 56.9 MiB (of which 42.2 MiB is the token before the query and the latency path is 14.7 MiB), end-to-end latency 2.7 s, AWS cost $0.003 per query. Detail: upload token 32.4 / ranking 11.6 / URL 2.4 MiB, download token 9.8 / ranking 0.5 / URL 0.1 MiB. Setup: token 32 vCPU, ranking 160 vCPU (40 r5.xlarge), URL 16 vCPU. Throughput: token 0.5 queries/s, ranking 2.9 queries/s, URL 5.0 queries/s. Index preprocessing: cluster assignment alone is 703 core-hours, and so on. Downloading a client-only index is 48 GiB. **Published**
  - Converted to throughput, the token stage (RLWE) is 32 vCPU / 0.5 = about 64 core-s per query and the ranking stage (LWE) is 160 / 2.9 = about 55 core-s per query. So in Tiptoe the RLWE hint compression weighs about as much as the LWE main computation. **Estimated**
  - Conversion by the Pacmann authors: scaled down to 3.2 million MS MARCO items, the ranking stage is about 0.27 s on 1 core. **Estimated (Pacmann paper's conversion)**
- Quality: on MS MARCO document ranking the right answer is at an average rank of 7.7 (MRR@100 about 0.13; ColBERT 2.3, tf-idf 6.7). Clustering lowers MRR@100 by 0.2 and 4-bit quantization lowers it by 0.005. **Published** (0.13 is the Tiptoe value cited by Pacmann)
- For us: the good points are that there is no server collusion assumption and that it is one round, and that with a small library clusters are not needed (then the 0.2 quality loss disappears). The bad points are that the main computation is an **LWE matrix multiplication**, which is not work for an NTT chip, that tens of MiB travel per query (heavy for a home uplink), and that a token can be used only once per query, so a token must be fetched separately for each serving neighbor. Only the token (BFV) part needs the NTT.

### Wally (Apple, arXiv 2406.06761)
- What it hides: the query embedding is hidden by BFV encryption. But **it does not hide which cluster is asked about**. Through an anonymity network plus fake queries it gives only differential privacy (ε=1/800, δ=2^-30, cumulative over 400 epochs (1, 2^-26)). It needs an anonymity network of 2 or more hops whose entrance does not collude with the server. **Published**
- Server computation: **BFV (RLWE)**, ring dimension n=4096, log2 Q=83 (CRT 27·28·28 bits), plaintext modulus 16 bits. Inside a cluster (K=256), plaintext-ciphertext multiplication (PtCtMult 0.02 ms per call, 1 core) and addition. The response is MulPIR (RLWE). The embeddings use the same model as Tiptoe, reduced by PCA to 192 dimensions. **Published** Of these, PtCtMult and the NTT are the same kind as our chip's operations (n and the modulus differ). **Rough**
- Cost: communication per query 0.56 / 1.7 / 2.6 MB (Δ=1/3/5, including fake queries), compared with Tiptoe's 17.4 MB. Throughput, assuming 10,000 cores, 25,974 / 9,881 / 6,667 QPS (Tiptoe 909 QPS). Data: about 3.2 million MS MARCO passages. Assumes 100,000 to 500,000 clients per epoch (half honest). **Published** (the Tiptoe number is the Wally authors' simulated estimate)
- Quality: MRR@100 0.12 / 0.16 / 0.18 (Δ=1/3/5), Tiptoe 0.11, Pacmann 0.26. **Published**
- For us: it is RLWE, so it fits the chip's operations. But the protection holds only when **hundreds of thousands of people ask at the same time**. In a small neighborhood of people who know each other, there is no crowd for fake queries to hide in. In practice it does not fit.

### Pacmann (ICLR 2025)
- What it hides: the query (which vertex is visited). It assumes the database is public (no server-side privacy). **Published**
- Server computation: **no homomorphic encryption.** Piano PIR (client-preprocessing PIR, at the level of symmetric ciphers and XOR parities). The client does the graph traversal and fetches each hop's neighbor information by PIR. **Published** (the nature of Piano's computation is written from the Piano design I know; in this PDF we confirmed only up to "computationally-intensive cryptographic techniques are not needed")
- Cost (MS MARCO 3 million, WAN): graph construction 8.5 min (server, once), PIR preprocessing at client sign-up 9.1 s and **2.7 GB download**, online latency per query 1.1 s, computation 0.10 s, online communication 1.5 MB, 20 rounds, maintenance after a query 0.19 s and **60.1 MB**, client storage 0.6 GB. SIFT 100 million: preprocessing download 59.6 GB, online 14.4 MB, maintenance 399.4 MB, storage 2.9 GB, 32 rounds. Machine Xeon E5-2680, 1 thread except for graph construction. **Published**
- Quality: MS MARCO MRR@100 0.266, SIFT recall@10 0.90 (about 90% of the non-private NGT). **Published**
- For us: the server computation is light, so no chip is needed. But the client must stream the whole index once (if the library is several GiB it is practically like downloading the whole library, **rough**), and tens of rounds per query pile up latency on a home line and in a setup that asks several neighbors. The authors write as a limit that it does not suit a library with frequent updates (a bulletin board).

### Panther (CCS 2025, ePrint 2024/1774)
- What it hides: both the query and the database (the server also does not hand out other vectors). **Abstract**
- Server computation: a mix of batch PIR, secret sharing, garbled circuits, and homomorphic encryption. Cluster-based. Which homomorphic encryption (whether RLWE/NTT) and which PIR: **not found** (access to the original failed).
- Cost: at 10 million points, 23 s per query, 318 MB communication. Upload/download split and core count **not found**. **Abstract**
- Quality: **not found**. Amora writes that the Panther index grows to about 200 GB on some data and must be put on disk. **Published (Amora)**
- For us: hiding the database side as well may touch our "we do not hand out the whole library carelessly". But hundreds of MB and tens of seconds per query are too heavy for a home line and a low-power box. **Rough**

### Amora (arXiv 2610.21174, October 2026)
- What it hides: the query. Server computation: **SimplePIR (LWE, 32-bit, n=1024)** applied to a graph-partitioned index, and one PIR query receives all distances of one partition. Batch PIR bundles several queries into one matrix multiplication. **Published**
- Cost: online communication per query 7.45 MB on MS MARCO (Pacmann 404.78 MB, with amortization), 0.75 MB on SIFT1M, 3.62 MB on SIFT10M. Latency 1.771 s on MS MARCO (Pacmann 1.557 s), 0.289 s on SIFT1M. Machine i7-10700 (8 cores/16 threads), RTT 50 ms. **Published**
- Quality: MS MARCO MRR@10 0.253 (Pacmann 0.240), recall@10 in the 0.9s. **Published**
- For us: it is an LWE matrix multiplication, so it does not fit an NTT chip. It runs in about 1 second on one 8-core desktop.

### Compass (OSDI 2025)
- What it hides: the query (and the access pattern). HNSW graph + Ring ORAM. The server computation is reading and writing ORAM blocks, not homomorphic encryption. **Abstract**
- Cost: a user-perceived latency of "around 1 second" (OSDI abstract). About 1.3 s on MS MARCO 8.84 million is a secondary citation (the MESS paper), so **not confirmed**. For communication, Amora writes 44.90 MB on AGNEWS. **Published (Amora)** Quality **not found**.
- For us: ORAM needs per-client state and server writes, so it does not fit a setup where several neighbors ask the same library. It is also unrelated to the chip's operations. **Rough**

### PIR building blocks (not search itself but "fetching")
- **SimplePIR / DoublePIR**: LWE, matrix-vector product with modulus 2^32. At 32 GB, SimplePIR is 12.5 GB/s per core, in exchange for a 724 MB hint downloaded offline. **Published (measurement in the YPIR paper)**
- **YPIR** (USENIX Sec'24): at 32 GB, **12.1 GB/s per core**, total communication 2.5 MB, no offline communication (r6i.16xlarge, Xeon 8375C). The online main computation is still an **LWE matrix multiplication over Z**. The NTT is used only for (1) server preprocessing (making hint computation 10 to 15 times faster) and (2) the DoublePIR and LWE-to-RLWE packing step. The parameters of that packing step are **n=2048, 56-bit modulus = (2^28−2^16+1)·(2^28−2^24−2^21+1)**, the same kind as our chip's NTT parameters (length 2048, two 28-bit moduli). And the authors measured that "lifting SimplePIR to a ring (RLWE) requires storing the database in NTT form, which increases memory and cuts throughput by 3.6 times, from 11.5 to 3.2 GB/s". **Published**
- **Respire** (CCS'24): Spiral-based RLWE, for small records. For more than a million 256-byte records, online communication 6.1 KB, server throughput about 200 to 400 MB/s (26% slower than Spiral). **Abstract**
- **FrodoPIR, Coeus, ColBERT-family PIR, MESS, O2N2, BiSON**: we could not read the originals in time. Coeus appears in the Tiptoe paper table as "Wikipedia 5 million documents, server 12,900 core-s per query, communication 50 MiB, 2.8 s, $0.059". **Published (Tiptoe table 6)**

### One-line summary: the kind of server computation
| Method | Server main computation | With an NTT chip |
|---|---|---|
| Tiptoe | LWE matrix-vector (64-bit) + BFV hint compression (RLWE, before the query) | Main computation does not fit, only the token does |
| Wally | BFV (RLWE, n=4096) plaintext-ciphertext multiplication | Fits (parameters differ), but needs a crowd |
| Pacmann | Piano PIR, no homomorphic encryption | No chip needed |
| Panther | Mix of PIR + secret sharing + GC + HE | Not found |
| Amora | SimplePIR (LWE, 32-bit) matrix multiplication | Does not fit |
| Compass | ORAM | Unrelated |
| YPIR | LWE matrix multiplication + RLWE/NTT packing (n=2048, two 28-bit moduli) | Only the packing step fits |
| Respire/Spiral | RLWE, NTT multiply-add | Fits |

## 2. A small sentence-embedding model at low power

- The all-MiniLM-L6-v2 family (Qualcomm writes it "MiniLM-v2"): 22.7M parameters, 128 input tokens, float model 86.7 MB. **Read in the repository** (HF qualcomm/MiniLM-v2). We could not confirm on the page whether the model of this name from Qualcomm has the same weights as sentence-transformers' all-MiniLM-L6-v2.
- Amount of computation: with 6 layers, hidden 384, FFN 1536, about 12·384²·6 ≈ 10.6M MAC per token, and for 128 tokens adding attention about 1.4 GMAC (about 2.8 GFLOP) once. **Rough** A published FLOPs number: **not found**.
- Qualcomm NPU (Hexagon) time for one inference (128 tokens): Snapdragon 8 Elite Gen 5 0.45 ms (float, ONNX), 8 Gen 1 1.92 ms, QCS6490 (IoT, w8a16) 2.481 ms, Q-6690 4.642 ms. SA8775P running on CPU is 24.747 ms. **Read in the repository** (Qualcomm AI Hub estimated profile, not application end-to-end latency) → converted to sentences per second, NPU about 200 to 2,000, CPU about 40. **Estimated**
- nomic-embed-text (a larger model) on the Snapdragon 8 Elite NPU about 4 to 7 ms: seen only in a search summary, **not confirmed**.
- Sentence-embedding throughput of the Apple Neural Engine, RK3588 NPU, Jetson Orin Nano, and Raspberry Pi 5: **not found** (there is a paper, arXiv 2611.06498, that ran all-MiniLM-L6-v2 on a Pi 5 with ONNX Runtime FP32/INT8, but it has no throughput numbers). Power (W): **not found** for any device.
- Judgment: a query embedding is one sentence per query, about 1.4 GMAC (**rough**), and a mobile NPU finishes in 1 to 5 ms and even an automotive CPU in 25 ms (**read in the repository**). **A general-purpose CPU or an off-the-shelf NPU inside the box is enough, and it is not work that needs a dedicated chip.** However, document embedding on the library side (millions in a batch) is a separate job and we did not measure it this time.

## 3. Findings unfavorable to our claim

1. **The well-known fast hidden fetch is an LWE matrix multiplication, not an NTT.** SimplePIR at 12.5 and YPIR at 12.1 GB/s per core (**published**) use up to 83% of memory bandwidth, and one core is about 36 times faster than our measurement (about 3 seconds with all cores on a 1 GiB library, about 0.33 GiB/s) (**estimated**, the machines differ so they cannot be compared directly). The YPIR authors measured that doing the same work with RLWE (NTT form) increases memory and cuts throughput by 3.6 times (**published**). Since on a general-purpose CPU the LWE method is bottlenecked by memory bandwidth, not computation, there is little room for a chip that speeds up computation. In a setup that streams the library from storage, both LWE and a chip are blocked at storage bandwidth (**rough**).
2. **Where the NTT is really heavy is in auxiliary stages, not the main "fetch".** Tiptoe's RLWE hint compression (token stage) is about 64 core-s per query by throughput, similar to the LWE ranking stage (about 55) (**estimated**). YPIR's packing step has the same parameters as our chip, n=2048 and two 28-bit moduli (**published**). If the chip has a use, it is here, but this differs from the chip's current central operation, "multiply and add while streaming the library".
3. **If the library is small, the need to hide a semantic search is itself small.** Downloading the whole Tiptoe index is 48 GiB for 364 million documents (**published**), and scaled to 3.2 million documents about 0.4 GiB (**rough**). With 192 dimensions and 4 bits it is about 96 MB per million documents (**rough**). If we download the embedding index of a neighbor's library of several GiB beforehand, search it inside the box by plaintext exhaustive comparison, and fetch only the originals by PIR, the query leaks nothing. Pacmann's exhaustive plaintext inner product over 3.2M takes about 0.25 s, 11.9 GB/s, with AVX-512 (**published**). In this case the chip has no reason to do "hidden search by meaning". The only objection left is that handing out the index breaks the library owner's privacy (the database-side protection that Panther addresses).
4. **Queries are already cheap on general-purpose servers.** Tiptoe costs $0.003 per query on 364 million documents (**published**), Amora takes 1.8 s on MS MARCO with one 8-core desktop (**published**), and Pacmann's server computation is 0.10 s per query on 1 thread (**published**). Our library (several GiB, and the number of documents is probably below MS MARCO) is smaller than this scale.
5. **Quality is low.** The one-round cluster methods (Tiptoe, Wally) have MRR@100 of 0.11 to 0.18, near tf-idf (**published**). The methods that raise quality (Pacmann 0.266, Amora MRR@10 0.253) are multi-round graph traversals based on LWE or Piano and are unrelated to an NTT chip.
6. **A method that fits the chip with RLWE, like Wally, presupposes a crowd.** Protection holds only with 100,000 to 500,000 clients per epoch (**published**), so it cannot be moved to a small neighborhood of people who know each other.
7. Low-power chip power, embedding throughput on ANE/RK3588/Jetson/Pi 5, and published numbers for a PIR server measured on a low-power ARM box: **not found**. This means public literature has no direct evidence yet to support or break our claim (on an always-on low-power box, a chip beats a general-purpose CPU). Unless we measure the LWE methods (YPIR/SimplePIR) as a baseline on the same low-power box and the same library, we cannot say the baseline was set favorably.
