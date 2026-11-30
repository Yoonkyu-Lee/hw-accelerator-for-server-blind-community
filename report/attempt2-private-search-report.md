# On-Device Semantic Search Accelerator for a Server-Blind Community

The community is called Hearsay. This report answers the assignment's (`TASK.md`) nine evaluation criteria and final question in order. Numbers are labeled: **measured** means command and device exist; **estimated** means derived from synthesis, a model, or someone else's measurement; **rough** means calculation only. Unless stated otherwise, the device is a Core Ultra 9 185H laptop. Decision numbers in `DECISIONS.md` identify branch points.

## Conclusion first

- **Built:** a protocol for a community where only acquaintances connect directly without a server; a neighbor's box searches its library without seeing my question and serves the chosen chunk without knowing what it is. A golden model for those operations, bit-exact RTL, and simulations of 2, 8, and 1,024 boxes.
- **Held:** encrypted scores match plaintext scores (measured). Search and retrieval use the same three basic operations (measured). The protocol yields the property that even a neighbor does not know what was searched for and fetched.
- **Failed:** the claim that this chip is at least 5× faster than a processor. Operations handled by the chip account for only 35.6–55.1% of processor time per lookup, so even zero-time execution caps speedup at about 2.2× (estimated and rough, decisions 42 and 43). The prewritten 5× pass line was missed and was not changed.
- **Where useful and useless:** if the library is small or quiet, fetch-all wins. With a slow connection, bandwidth determines delay for every device. The chip matters when the library is large, one million documents, and uplink at least 10 Mbps; even there an 18-pair chip reduces delay by at most 46.9%. Daily energy ratio is 1.21–2.48× with 0 W host while the chip runs and 0.56–1.98× at 45 W (estimated, decisions 28, 40, 52, 54).
- **Assumptions to change:** move the entire lookup flow into circuitry, not just a lane accelerating basic operations. Shift the verdict metric from speed to energy per lookup for an always-on box and measure matching boundaries.

## 1. How did we approach it from a blank slate, and what did we consult?

The original sentence was “a serverless community using hardware computation to obtain anonymity and freedom of expression.” The protocol determined the chip. The sequence was always the same: state the protection in one sentence, find the simplest structure that provides it, measure the structure's heavy computation using public implementations within ten minutes, and close a path if a general-purpose processor suffices.

More paths closed than opened.

| Path | What it protected | Why closed | Decision |
|---|---|---|---|
| Fixed heartbeat | Activity time | Workload was communication, not computation; pseudonym activity time did not need hiding | 2 |
| Several parties shuffle posts | Authorship | Bandwidth bottlenecked first and a processor handled shuffling | 3 |
| Select arrivals and inspect before publication | My box's preferences and mistakes | One person's workload was small enough for a processor; about 370 texts/s embedded, measured | 12, 15 |
| Price pseudonyms with sequential computation | Disadvantage multiple accounts | Dividing computation did not reduce total voice | 8 |
| Blind library, current | What was searched for and fetched | Not closed, but the chip claim failed | 5–44 |

Three recurring obstacles: bandwidth bottlenecks before computation; a processor handles one person's share; existing devices catch up when computation grows. The current path sought to avoid all three by choosing work scaling with library size rather than people.

Papers, repositories, and ideas drawn from them are listed individually in `report/attempt2-references.md`. The foundation is Spiral, low-communication PIR. Comparators are SimplePIR, YPIR, Tiptoe, Wally, IVE, INSPIRE, RISE, OpenNTT, CoFHEE, Freenet darknet, and OneSwarm.

## 2. User experience: what differs?

Four structural elements: direct connections only to acquaintances' boxes; pseudonyms as signing keys; each box has a library of its own and received material; and blind search and retrieval in a neighbor's library.

| | DC Inside, Reddit, YouTube | BitTorrent | Dark web using Tor | Hearsay |
|---|---|---|---|---|
| Who sees my address | Operator | Everyone downloading the same file | No one by design | Only neighbors I know |
| Who knows what I read | Operator | Peers and trackers | The site | No one; neighbors know only who visited |
| Search | Operator provides it and sees queries | External index sites | External search sites | Neighbor's box searches without seeing the query |
| Deletion and regulation | Operator | None | Site owner | None; only I edit and delete my posts |
| Joining | Anyone | Anyone | Anyone knowing the address | Must know one user |

The resulting experience:

- **No view counts.** Even the serving home does not know what was read.
- **Reach equals neighbor count.** Queries do not propagate to neighbors' neighbors (decision 33). Finding farther away requires knowing more people.
- **Search is poor.** Examining only one nearby bundle yields 25.8% of plaintext search's top 10; asking three times yields 47.1% (measured, 2,560 documents, 24 queries, decision 32). Prior work pays a similar cost.
- **Slow.** Median search with unreduced queries is 74–156 seconds (estimated simulation, decision 38), determined by bandwidth.
- **Accepted limitations:** acquaintances may guess my pseudonym; clues in content are not prevented; someone retaining a signed original retains deleted posts; who visits whom and how often is visible.

## 3. Accelerator workloads

| Workload | Character | Field | Handled by |
|---|---|---|---|
| Embed text and photos | Once on posting and querying; one person's share | ML inference | Box processor, not accelerated (decision 15) |
| Private search: dot product of all library vectors with encrypted query | Scales with library size; streamed integer-polynomial operations | ML search over cryptography (lattice homomorphic computation) | Chip |
| Blind retrieval: multiply and accumulate entire library with encrypted query | Scales with library size, same operations | Cryptography (PIR) | Chip |
| Query expansion and folding | Fixed per query or proportional to library size | Cryptography | Only partly chip operations (decision 42) |

The chip has three operations: 2,048-point forward NTT, inverse transform, and coefficient-wise multiply-and-add under two 28-bit moduli. The workload is “one linear scan of the entire library per query.” It cannot skip data without leaking what was read; that is the cost of privacy.

## 4. Accelerator advantages and improvements

Built RTL matches the golden model bit for bit, checked by Icarus simulation. Synthesis used local Yosys and Nangate45, and Apporto Design Compiler and FreePDK45; both are estimates without placement and routing.

| Module | Role | Cycles (measured) | Local synthesis (estimated) | Apporto synthesis (estimated) |
|---|---|---|---|---|
| Reduction `reduce_q` | Modulus-specific remainder | One-clock latency | 3.53 ns, 0.0035 mm² | Meets 4 ns and 3 ns, 2.41 mW |
| Butterfly `butterfly` | One forward-transform step | Three-clock latency | 3.47 ns, 0.0103 mm² | Meets 4 ns, misses 3 ns by 0.06 ns, 6.59 mW |
| Butterfly `butterfly_gs` | One inverse-transform step | Three-clock latency | | Meets 4 ns, misses 3 ns by 0.26 ns, 6.42 mW |
| Forward streaming transform `ntt_stream` | One coefficient per clock, 11 stages | 2,048 per polynomial | Without memory, 3.65 ns, 0.111 mm² | Interrupted at 30-minute limit |
| Inverse streaming transform `intt_stream` | Same form, N^-1 at end | 2,048 per polynomial | Without memory, 3.20 ns, 0.118 mm² | Not run |
| Streaming lane `scan_lane` | Sign conversion, transform, multiply-and-add, per-position accumulation | One per original byte, about 410 per document | Without memory, 3.22 ns, 0.128 mm² | Not run |

Initially we built a transform cycling through stages with one butterfly. It took 11,266 clocks per transform and had a 22.0 ns critical path, yielding about 270 seconds per 1 GiB library (rough), much slower than a processor. Synthesis showed about 80% of the path was remainder circuitry rather than multiplication (multiplication 2.4 ns, remainder 17.1 ns), so we used modulus-specific reduction and unrolled stages. The initial module was deleted (decisions 20, 34–36, 45, 46).

One lane pair, two moduli, scans about 250 MB/s of originals and 610,000 documents/s at 250 MHz (rough). All processor cores achieve about 1.3 million documents/s (measured). Matching them takes two pairs; matching storage speed takes about 18.

- **Advantage:** small because there are only three operations. In first synthesis about 80% of the critical path was remainder, not multiplication (2.4 ns multiplication, 17.1 ns remainder); modulus-specific reduction brought that part to 3.4–4.0 ns (estimated, decisions 34, 35). Streaming from storage avoids holding a transformed library in memory; pretransforming costs 8× storage (measured).
- **Improvement one, scope:** the three operations are 35.6–55.1% of all-core processor time per lookup (estimated). Only 18.4% of expansion uses them. Extend the chip to the entire flow. Response time and energy per lookup would improve without changing community principles.
- **Improvement two, lane count:** a lane pair accepts one original byte per clock. Matching about 4 GiB/s storage speed (measured) needs about 18 pairs (rough). Splitting multiplication one more time appears able to meet 3 ns, 333 MHz (estimated), reducing pairs needed.
- **Improvement three, memory:** delay lines and accumulators written as standard arrays expand into flip-flops in synthesis. About 290,000 bits per lane; counted as flip-flops, one lane is about 2.4 mm² and 95% of area is memory (rough). Commercial tools therefore could not synthesize the streaming transform in 30 minutes. A real chip needs memory macros, changing area and power figures.
- **A change to the principle:** query reduction lowers communication to about one thirtieth but increases server computation (retrieval measurement: 16 KB query). The latency determinant moves from bandwidth to computation. The chip has value only in this trade (decision 24).

## 5. Gaps in protocol-only decentralized communities and accelerators

Research (`report/attempt2-references.md`): Nostr relays see my address and requests; Mastodon and Lemmy instance operators see them. BitTorrent exposes addresses to everyone downloading the same file (148 million addresses over 103 days from one laptop, published). SSB (Manyverse) hides reading by fully replicating posts 2–3 hops away. Freenet darknet and OneSwarm connect only acquaintances directly.

The sober conclusion: **we did not find a gap that cannot be filled without an accelerator** (decision 23, research conclusion).

- The gap where strangers see my address is closed by structure, connecting only acquaintances, not a chip. Prior art exists.
- PIR closes the gap where the server knows what was read, and PIR works in software.
- The accelerator changes not feasibility but how large a library a home box can serve under what bandwidth while preserving the promise. Full replication (SSB) breaks down on slow uplinks when libraries are large and change often: uploading 1 GiB to eight neighbors takes about 19 hours (rough). Low-communication PIR matters only there, and its computation is heavy.
- Gaps beyond the accelerator's reach are larger: query timing and frequency, and attacks narrowing the original author within a friend network, observed in OneSwarm and Freenet.

## 6. Why this accelerator instead of a commercial processor?

The honest answer: **the accelerator built here did not establish a reason.**

| Comparison | Number | Label |
|---|---|---|
| One search, one million documents, all processor cores | 0.76 seconds | Measured |
| Same work, one core | 3.6 seconds | Measured |
| Limit if chip scan takes zero time, same boundary | 3.3–4.8× | Rough |
| Three operations' share of one retrieval, all cores | 35.6–55.1% | Estimated |
| Limit if those three take zero time | About 2.2× | Rough |
| Integrated graphics, transform and multiply-and-add only | About 2.6 GiB/s, about 8× all processor cores | Measured, narrower scope |
| Other family (SimplePIR), one core, 1 GiB library | About 0.07 seconds; first needs 211 MiB of hints | Preliminary measured |
| One chip lane pair, 250 MHz | About 610,000 documents/s, about half all processor cores | Rough |
| One lane pair power | About 0.22 W | Rough |
| Energy to scan 1 MB original data, one pair | About 0.87 mJ | Rough |
| Same work, all processor cores | About 84 mJ | Rough: measured time × specified 45 W |

- The prewritten pass line was 5× all processor cores on the same lookup. Response time missed it (decision 43).
- Energy has only rough estimates. Scanning alone suggests a lane pair uses about 100× less than the processor (decision 50), but boundaries differ. Chip side excludes memory dynamic power, interconnect, and off-chip storage reads; activity uses the tool default. Processor side uses specified power, not actual consumption. The chip handles only about half a lookup, so processor energy for the remainder remains. Do not use this for the verdict; call it only “a rough estimate supporting the energy hypothesis” (decision 16).
- One fact remains: this operation needs all 22 laptop processor threads to reach one thirteenth of storage speed (measured and rough). A small dedicated circuit doing the same work could matter in an always-on low-power box. This is an unmeasured hypothesis, not a claim.
- Data centers already have an answer. IVE implements the entire flow in circuitry and uses 0.03 J/query, about 1/2,400 of the processor's 72 J (published). That gain depends on 128-query batches and high-bandwidth memory. A home box has neither.

## 7. Product potential

- **Most plausible form: a small always-on box** beside a router with attached storage. Streaming the library from storage allows small memory.
- **Chip form: one SoC block** alongside a processor for embedding, expansion, and protocol, and a storage controller. The block alone has a weak sales case (section 6).
- **Meaning of an upgrade** (assignment principle 2): lane-pair count determines scan speed, storage determines library size, and uplink determines neighbor count. A better box serves a larger library to more neighbors.
- **Obstacle:** no 5–10× figure. Without it, the design cannot beat a same-cost general-purpose SoC with attached storage.

## 8. Why focus on On-Device Semantic Search?

- Without a server there is no search engine. Blind retrieval alone requires knowing the chunk number, leaving the step of finding what exists empty.
- At toy scale we first confirmed that performing that step privately uses the same operations as retrieval (measured, decision 11). This produced a picture of one chip handling the whole search-and-fetch flow.
- “On-Device” was interpreted as “a neighbor's box, not a server, scans its own library.” A processor sufficed for searching only within one's own box (decision 12).

## 9. Demand: where is it useless, and where might it shine?

A simulation mapped the space (estimated, decisions 39, 40, 52): three library document counts, 2,560, 100,000, and 1,000,000; four server uplinks, 128 kbps, 1, 10, and 100 Mbps; three daily searches per box, 2, 20, and 200; and two box counts, 8 and 1,024, for 72 cells. Axis values are orchestrator assumptions. Four methods: unreduced query, reduced query, fetch-all, and SimplePIR hints. Devices: all processor cores, one core, integrated graphics, and chips with one, two, or 18 pairs. The chip is assumed at 250 MHz and about 0.22 W per pair.

| Question | Answer |
|---|---|
| Cells where the chip is fastest across all methods and devices | 31 of 72 |
| Cells where fetch-all or hints is fastest | 38 |
| Delay reduction from an 18-pair chip relative to all processor cores, same method | 0–46.9% |
| Cells where reduction exceeds 30% | One million documents and uplink at least 10 Mbps |
| Cells where one or two chip pairs are slower than all processor cores, same method | 67 of 72; worst is 85.4% slower |
| Daily energy serving other boxes' queries, processor ÷ chip box using the fastest chip per cell | Host 0 W while chip runs: 1.21–2.48×. Host 45 W: 0.56–1.98× |
| Cells where chip box uses more at the unfavorable boundary | Four; one and two pairs use more in all cells, 0.44–0.99× |

- **Useless:** small libraries of thousands of documents; fetching all and searching locally wins. Even a medium library favors copying when searched often. A slow connection determines delay for every device; at 128 kbps chip gain is below 3%.
- **Useful:** one million documents, at least 10 Mbps uplink. An 18-pair chip lowers median search from 1.72 to 0.92 seconds (eight boxes, 100 Mbps, 20 searches daily), less than 2×.
- **Small chips are slower than the processor.** One and two pairs do not beat all laptop cores. Their value is power, 0.2–0.4 W, not speed. The comparator should be a low-power box's processor, not a laptop; that device was not measured.
- **Why energy is around 2× rather than a double-digit ratio:** scanning alone differs by about 100× (section 6), but processor energy for the remaining half of a lookup at 45 W remains. The chip must handle the whole flow to change this. The box processor also remains on while the chip runs; that power was never measured, so results use 0 W and 45 W bounds. Initially only 0 W was used, biasing the result toward the chip; review caught it (decision 54).
- In 14 cells where fetch-all won on median, the slowest 5% exceeded the transfer budget and did not finish. Copies are not always the answer.
- Reduced-query search was not implemented; its estimate transfers values measured in retrieval. The chip share of expansion and folding is estimated from operation counts times cycles. Energy excludes memory dynamic power, interconnect, idle power, and network.

## Sober judgment and changes

- **Succeeded:** the protocol runs end to end. For 2,560 real documents, a sentence query was encrypted, scores decrypted to show titles, and the selected chunk blindly fetched (measured). RTL matches the golden model bit for bit; the golden model matches a public implementation bit for bit. A map includes unfavorable results.
- **Failed:** the claim that an accelerator is needed. It missed 5×.
- **Why:** the chip scope was set to the operation that looked heaviest, but measurement showed only half of a lookup. The chip was enlarged before measuring baselines. The picture was that the chip would pay back the tens-of-times computation cost of a low-communication method, but high-communication methods were simply cheaper on most connections.
- **If changed:**
  1. Expand the chip to the entire lookup flow: expansion, scan, folding, packing. This changes the premise from “one small block” to “a small PIR-specific SoC.”
  2. Move the yardstick to energy and measure matching boundaries: whole box with an outlet power meter, chip power after placement and routing.
  3. Use an always-on low-power box, not a laptop, as baseline. On one core the three operations' share rises to 58.9–67.2% (estimated).
  4. Improve search quality. Examining one bundle misses half. Higher-quality methods such as multi-round graph exploration have a different computation shape and require redesigning the chip.
  5. For most users with small libraries, make fetch-all the default and use blind search and retrieval only for large libraries. Then only boxes serving large libraries need chips, changing the original premise of a chip in every user's box.

## How to rerun

```
python tools/check.py                      # all golden-model, RTL, emulation, and baseline tests
python tools/synth.py blind-shelf <module>   # public-tool synthesis (Yosys in WSL)
```

Commands for the demo, one search and retrieval between two boxes, neighborhood simulation, and usefulness map are in file headers under `ideas/archive/blind-shelf/emu/`.
