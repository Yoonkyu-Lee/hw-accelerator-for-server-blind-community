# Blind library (blind-shelf)

Whatever is fetched from a custodian home's library, the serving home does not know what it is. The chip does that work.

- **Branch point:** the reopening condition for `blind-fetch`, a low-communication method. On 2026-11-28 the user corrected the premise, changing the foundation from “a fixed small room” to “the wild, with direct connections only among acquaintances.” Chip work and measurements remain unchanged.
- **Verdict:** open with claim broken (2026-11-29). The protocol held and the chip was built bit-exactly to the golden model, but the claim that a chip is needed missed the pass line of 5× all processor cores. See “Assignment verdict” below and `DECISIONS.md` 37–53.

## Foundation

- Boxes connect directly only to boxes of real-world acquaintances; everything else travels over multiple hops through acquaintances. Strangers cannot see my internet address.
- A pseudonym is a key. Posting, editing, and deletion propagate with the same signature. Pseudonym keys and connection keys are separate.
- Text, photos, video, and files can all be posted. Large content is fetched from a box holding it when opened, always by the same multi-hop path.
- Every user's box has a chip (the user's original premise). Since this foundation cannot directly reach a stranger's box, content is fetched from acquaintances' libraries. Every box therefore serves acquaintances and performs this work. Only acquaintances know my real identity, so they are also the parties from whom hiding what I fetched has most value.

## What is protected

- My internet address is not passed to strangers. Connection structure enforces it.
- Even the serving home does not know what was fetched. Every chunk served puts the entire library into the computation. Structure, not a rule, enforces it.

## Accepted intrinsic features

- Joining requires knowing at least one existing user.
- Acquaintances can guess my pseudonym.
- This structure does not prevent leaks from clues in content, such as addresses in photos or writing style. A general-purpose processor can inspect before publication.
- Who visited whom and how many times they fetched is visible; only what was fetched is hidden.
- No view counts.
- Deletion guarantees only that well-behaved boxes show the latest state. Someone retaining a signed original still has it.
- My chip protects others' freedom to read, not my own.
- A small library provides weak cover.

## Workload and chip work

- Workload: blindly serve one chunk. Communication is tied to chunk size and work scales with library size. The work follows library size, not one person's usage, so a general-purpose processor cannot keep up.
- The chip streams the original-size library from storage, transforms it (NTT), and multiplies and adds. This follows comparison with pretransforming and storing it; see estimates below.
- Claim to test: “Blind serving a library of a size a personal box can support is extremely inefficient on a general-purpose processor, and an accelerator solves it.” Not yet established.

## First estimate (measured: Core Ultra 9 185H, public spiral-rs implementation, 32 KiB chunk)

- One chunk: 16 KB query, 86 KB response, about 1.7 MB initially uploaded key.
- One core scans a 1 GiB library in 4.0 seconds, about 255 MiB/s. All 16 cores take 1.2 seconds.
- This implementation holds the transformed library in memory at eight times original size: a 1 GiB library needs 8 GiB RAM. A 2 GiB library uses 16 GiB RAM and collapses to 32.9 seconds.
- Memory, not computation, therefore bottlenecks this computer first. Uploading one response at 50 kbps takes about 14 seconds (rough), during which one core could scan about 3.5 GiB. That much cannot be held in memory.
- The 8× expansion comes from the method, not implementation waste. Pretransforming 8-bit values with NTT makes each 56 bits.
- Keeping the library at original size requires transforming all of it per request. Transform alone takes 11.1 seconds per GiB on one core, optimistic because memory-read cost is excluded. Adding the 4.0-second scan gives about 15 seconds per GiB.
- Thus during the approximately 14 seconds to upload a response (rough), one core handles about a 1 GiB library. A 10 GiB library takes about 11 cores and 100 GiB about 110 cores (estimated). With an original-size library, computation bottlenecks first. About three quarters of the work is transformation.
- The approximately 15 seconds and three quarters above are estimates adding separately measured stages. Reading originals, transforming, and producing an answer have never been measured together.
- Another option stores the pretransformed library on storage rather than in memory. This laptop's NVMe sequentially reads 2.2–4.8 GiB/s without cache (measured, three 4 GiB runs). Reading 8 GiB transformed from a 1 GiB library takes 1.7–3.6 seconds (rough), with no transform. On one core this is faster than original-size storage at about 15 seconds. The cost is 8× storage space.
- Cheapest single lookup (measured: same device, `bench/src/bin/fetch_one.rs`, from uncached storage read through answer verification, median of three, one chunk from a 1 GiB library):

  | | Original size, transform per request | Pretransformed on storage |
  |---|---|---|
  | One core | 20.4 seconds (read 0.2, transform 16.6, scan 3.7) | 5.8 seconds (read 1.8, scan 3.5) |
  | All cores | 3.3 seconds (read 0.25, transform 1.85, scan 1.18) | 2.95 seconds (read 1.86, scan 1.1) |
  | Storage | 1 GiB | 8 GiB |

  Time scaled with size from 128 MiB to 1 GiB, and all 48 answers were correct. Both methods loaded everything read into memory before scanning, so peak memory was about nine times library size. No streaming-computation implementation exists yet.
- Verdict: using all cores, the methods are nearly equal. Either way the general-purpose processor takes about three seconds per GiB, or 0.33 GiB/s. Storage reads about 4.1–4.5 GiB/s uncached (rough from measured read times).
- Chip opportunity: with pretransformation, 1.86 seconds of reading remains regardless of chip speed, limiting speedup to about 1.6×. With original-size data, reading is only 0.25 seconds; if the chip matches transform and scan to storage speed, speedup could reach about 13× (rough: 3.3 versus 0.25 seconds). Thus chip work is “transform and scan an original-size library at storage read speed.” The 13× is a ceiling, not a measured chip.
- The scan is only about 3.1× faster on 22 threads than one. Scan time includes query expansion and appears limited by the public implementation's parallel structure (estimated). Separate per-request and per-library work to determine the benefit of serving multiple chunks together.
- Separately measured stages (measured: one core, 1 GiB library, temporary program `work/estimates/stage-split/`): query expansion 0.50 seconds independent of library size, library multiply-and-add 2.23 seconds, folding 1.19 seconds, packing 0.004 seconds. Multiplication and folding scale with library size and are separate per request. Only reading and transformation can be shared across requests.
- Measured transforms on this laptop's Intel Arc integrated graphics (measured: pyopencl, temporary program `work/estimates/graphics/`, checked against the reference model). Device computation alone reaches about 4.4 GiB/s of original data, matching storage. Downloading all transformed results to the processor falls to about 0.95 GiB/s. Multiply-and-add within graphics was not measured.
- Meaning: this is extremely inefficient on a general-purpose processor, one thirteenth of storage speed, but an existing graphics device may close much of the gap. A dedicated chip is not strictly necessary. Remaining arguments are power and cost for the same work and boxes without graphics.
- Performed transform followed by library multiply-and-add within graphics (measured: `work/estimates/graphics/gpu_fetch.py`, libraries 8 MiB to 2 GiB, checked against golden results at small sizes). From upload through downloading accumulated results: about 2.6 GiB/s original data; computation alone about 3.0–3.2 GiB/s. This is about 65% of storage speed and about 8× the 16-core processor, 3.3 seconds per GiB or about 0.3 GiB/s (rough; boundaries differ: graphics excludes folding, query expansion, and storage reads and is not bit-identical to the public implementation).
- Verdict (2026-11-28): this work does need an accelerator, but existing laptop graphics already reaches two thirds of storage speed. A new dedicated chip can gain at most about 1.5× more throughput. Remaining arguments are power, cost, boxes without graphics, and as-yet-unmeasured “serve multiple requests in one scan”; graphics slowed when accumulators increased.
- Serving multiple requests in one scan (measured: same integrated graphics, temporary `gpu_multi.py`, 512 MiB library, from upload through downloading all results, median of three; matched separately run requests at 4 MiB): for 1, 2, 4, 8, 16, and 32 requests, single-scan speed is 2.33, 2.01, 1.68, 0.89, 0.47, and 0.33 GiB/s. Aggregate throughput rises from 2.3 to 10.4 GiB/s, but beyond eight requests scan time grows nearly proportionally with request count. The compiler reported register overflow from extra accumulators. This first kernel was written in under ten minutes, so graphics numbers may improve.
- Chip implication (rough): with one transform lane at storage speed, about 4 GiB/s, and one parallel multiply-and-add lane per request, it is about 1.7× faster than graphics for one request, 4.5× for eight, and 12× for 32. This is not a chip measurement; off-chip bandwidth for per-request query values and accumulators may cap the chip. All processor cores together achieve about 3.3 GiB/s for 32 requests (rough: assume one transform and add separately measured times).
- Therefore fix only this chip shape: “multiple requests share one transform lane's result.” Leave multiply-and-add lane count open. The 4.5× and 12× figures divide partial graphics measurements by an assumption that the chip sustains storage speed. On the same graphics device, accumulating 32 requests together took 49.9 seconds; groups of eight took 1.54 seconds (measured). Request deadlines, required multiplications per second, and off-chip bytes determine lane count.
- The reason for multiple simultaneous requests must come from the workload. First example: open a photo. A 256 KiB photo has eight chunks (rough). They can be batched only if all chunk numbers are known initially. Do not count video chunks directly as request count; another method reuses the same selection across batches.
- Leave folding outside the first chip, on the processor. Compare completed responses from beginning through folding. Bring folding into the chip only if measurement shows waiting for it delays responses.
- Not measured: power, low-power processors, slower storage, a streaming implementation, and completing one identical lookup on graphics including reading, expansion, and folding.
- The reference model's transform and multiply-and-add match public implementation output bit for bit (tests in `model/`). The public implementation converts original bytes to signed values before transforming (for b over 128, q - (256 - b)); there is not yet a golden function for this stage. With AVX2 the public forward transform can output q for zero, so reduce modulo q before direct chip comparison.
- Private semantic search also works using the same two operations (measured: toy scale, temporary `work/estimates/hidden-search/toy.py`, 64 bundles, 640 documents, dimension 192; decrypted scores equal plaintext dot products). One polynomial contains vectors for ten documents; the query is ciphertext containing the query vector only for the chosen bundle. The server performs one transform per bundle and multiply-and-add per coefficient, the same operations as retrieval. Noise was 2^15, limit 2^38. Query reduction and folding beyond 512 bundles were not implemented (estimated: the retrieval method applies).
- Cost of one search (rough: convert measured retrieval time by polynomial count): vectors of one million documents are about 96 MB original data and about 100,000 polynomials. Equivalent to one scan of about 195 MiB, taking about four seconds on one laptop core and 0.6 seconds on all cores. Lighter than one retrieval. It grows heavy because queries go to several neighboring homes and each box receives others' queries throughout the day. Frequency and power were not measured.
- Not measured on low-power processors.

## Assignment verdict (2026-11-29)

Evidence and branch points are in `DECISIONS.md` and `report/attempt2-private-search-report.md`. Only verdict inputs are listed here.

- Two workloads emerged: blind retrieval and private semantic search. The server performs transforms and multiply-and-add for both. Encrypted scores matched plaintext for 2,560 real documents (measured). Search quality is low: asking for one nearest bundle returns 25.8% of plaintext top 10 (measured).
- The chip is a streaming lane for one modulus. One clock per original byte (measured, simulation). Butterfly and reduction meet 4 ns (estimated: Design Compiler, FreePDK45, no placement or routing).
- Processor baseline for one search over one million documents: 0.76 seconds on all cores (measured). The chip's three operations account for 35.6–55.1% of one retrieval on all cores (estimated). Even making them free limits speedup to about 2.2× (rough).
- In 72 simulated cells, an 18-pair chip reduced same-method processor latency by 0–46.9% (estimated). Daily energy is 1.21–2.48× at 0 W host while the chip runs and 0.56–1.98× at 45 W host (estimated). One and two pairs are slower than the laptop in 67 cells. Fetch-all or hints is fastest in 38 cells.
- Another family, SimplePIR, takes about 0.07 seconds on one core of the same laptop for a 1 GiB library (preliminary measured). This branch wins only on communication.
- Reopening conditions: the chip handles the whole lookup flow, expansion, scanning, folding, and packing; comparison device is a low-power box; energy is measured at the same boundary. This changes intent and therefore requires a new branch.
- Not done: query reduction and folding implementation, memory macros, placement and routing, low-power device measurement, energy measured with a power meter.

## Added mechanisms

None.
