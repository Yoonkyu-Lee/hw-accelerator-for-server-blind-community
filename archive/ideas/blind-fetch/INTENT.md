# Private retrieval (blind-fetch)

Every box stores posts it selected. When a neighbor queries that memory, it answers without knowing what was asked.

- **Branch point:** the original design.
- **Verdict:** closed. Home bandwidth bottlenecks first, so no accelerator is needed. No code was written.

## What is protected

- What is searched for and read is hidden: queries are ciphertext and the responding box scans all memory.
- No box retains a reading history.

## Accepted intrinsic features

- No global facts: each box knows only what it received within its radius.
- Posts are ephemeral. Larger memory costs more to answer, so boxes forget on their own.
- No view counts. Even the serving box does not know what was read.

## Workload and chip work

- Workload: private search and private retrieval, matrix multiplication of encrypted vectors against all memory.
- Chip work: multiply and add multiple queries concurrently during one scan of memory.

## Reasons for closure

- Communication scales with the square root of memory size, computation with memory size. At a 300 GB/month uplink budget, remaining computation is 2–13% of one processor core (estimated from published measurements: YPIR, USENIX Security 2024).
- For short text, fetch all new neighborhood posts and select within the box. That alone hides reading.
- The box first publishing a new post cannot be hidden. The goal is to protect authors.
- Prior work already processes multiple queries in one scan.

## Reopening conditions

- Use a private retrieval method with small queries and heavy computation, passing bandwidth while computation falls short. This idea is unverified.
- Target only environments with ample bandwidth.
- Center the use case of one or two queries to memory too large to fetch completely, for distant exploration.

## Added mechanisms

1. Relaying, to hide network addresses.
2. Mutual service, to prevent query flooding and free riding.
3. Fixed heartbeat, to prevent locating boxes by traffic volume and timing.

After adding the third, the network was found unable to support it.
