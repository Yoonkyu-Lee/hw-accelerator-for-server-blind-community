# Remaining work

## Roadmap for the second attempt (TASK.md, 12 hours, started 2026-11-29 14:40 UTC)

The branch is `ideas/dig/`, decisions are in `DECISIONS.md` (starting at 69), and deliverables are in `report/`. Measure before building the chip.

| Time | Work | Owner |
|---|---|---|
| 0–2 hours | Check the instrument and first gate (does deeper reading find more?). Research prior work. Analytically count the operations of the deep-reading model. | opus-worker, research, Sol |
| 2–4 hours | Measure the workload in parts (processor, integrated graphics, neural device). State the target device's power budget and expected specifications numerically. | opus-worker, Sol |
| 4–8 hours | Chip: golden model (Sol), RTL (opus-worker), mutual review, local and Apporto synthesis. | Sol, opus-worker |
| 7–10 hours | Resolution map (three source sizes × device classes), demo. | Sol |
| 9–12 hours | Report, presentation, verdict. | Orchestrator |

Write each gate's pass line here before measuring.

- First gate pass line (2026-11-29, written after checking the instrument and before seeing the deep method's results; do not change it):
  - Instrument: all seven datasets were neither at the ceiling (cheap retrieval nDCG@10 greater than 0.85) nor at the floor (fewer than 30% of queries with an answer in the top 100), measured. Use four: fiqa (question and answer), webmasters (finding the same question), scifact (evidence for a claim), and arguana (claim and counterargument, retained as an unfavorable case). Use 100 queries per dataset with a fixed seed.
  - The configuration used for the verdict is fixed now: rerank cheap retrieval's top 100 with a medium model (a public reranking model of approximately 100–300 million parameters).
  - (a) Does deep reading find more? On at least two datasets with different relationship types, this configuration's nDCG@10 must be at least 10% higher relative to cheap retrieval and the 95% interval computed from per-query differences must exceed zero.
  - (b) Does spending more computation find more (resolution)? On at least two datasets, nDCG@10 reranking the same top 100 with the medium model must exceed that of a small model (approximately 20 million parameters), with a 95% interval above zero.
  - Both (a) and (b) must hold to pass. If only one holds, record “only one.” If it fails, spend the remaining time mapping where cheap retrieval is sufficient. Record the unfavorable case (arguana) unchanged regardless of the verdict.
- First gate result: passed (2026-11-29, `DECISIONS.md` 82).
- Expected specification set at the second gate (2026-11-29, written after measuring the workload in parts and before writing the chip; do not change it): within 2 W supplied to a tablet accelerator (assumed), read **at least 100 pairs of 256 tokens per second with the medium model (150 million parameters)**. This means reading 100 candidates for one query within one second. Comparators measured on the same laptop are 7.5–13 pairs per second on all processor cores and 32 pairs per second on integrated graphics. The chip figure is estimated from RTL cycles and synthesis; report any shortfall.
"
## First gate for the selection chip (`sift`) (2026-11-30, `DECISIONS.md` 133)

Pass line (write before measuring; do not change). Work: MaxSim of one query's token vectors against stored int8 token vectors of N documents, selecting the top 10. N is 1,000, 10,000, and 100,000; state that the 100,000 case is made by repeating real vectors.

- (a) Is the processor cost large enough for a user to notice? With the best processor implementation (all cores and vector instructions), at N=100,000, one query takes **more than 0.3 seconds or more than 3 J of incremental energy**. Measure separately with the index in memory and when first read from a file.
- (b) Is there room for a chip? At the same boundary, including bytes read, a bottom-up chip energy estimate is **at most one fifth of the processor's incremental energy**, the same fivefold threshold as the first attempt.
- Build a chip only if both (a) and (b) hold. If (a) fails, close with “the processor is sufficient.” If only (a) holds, close with “the work has value, but the chip cannot win.”
- First gate result (2026-11-30, `DECISIONS.md` 134–135): (a) failed. A hand-written vector-instruction kernel took 0.068–0.081 seconds and 1.5–2.6 J incremental energy for 100,000 documents (measured). Closed `sift`. After review corrected index-file checks and tie order, the baseline kernel was merged into main (23bfadb). Remaining decisions for the user: whether to move `sift` and `dig` to `ideas/archive/`, and whether to delete branches `w/sift-bench` and `w/dig-*` and worktrees in `work/trees/`.

## End state of the second attempt (2026-11-30 01:25 UTC, `DECISIONS.md` 128–129)

Verdict: the workload held up, but the chip claim did not. Recorded in `README.md`, `ideas/dig/INTENT.md`, `report/attempt3-deep-reading-report.md`, and `report/final-talk-notes.md`.

- Expected specification result: missed. 1.8–1.9 pairs per second at 2 W (estimated, after one design revision). Slower than integrated graphics, and cannot be claimed to be better on energy either. Memory is the bottleneck.
- Merged into main (ca61df1): the medium model's integer golden model (token-by-token streaming), specification calculation and resolution map, twelve chip modules and a one-layer top level.
- Not completed: connecting the outer loop through 22 layers and the scoring head; running the layer with token-by-token streaming at the actual configuration (it matched only at a small configuration); real-data activity factors (SAIF); Design Compiler for one attention row, GeGLU, table interpolation, and control for 16 lanes; merging the change that removes tables from flip-flops (`work/측정/dig/2026-11-29-rtl16/tables-wip.patch`); why clock gating failed; eleven mutation tests of the top level; remeasuring power in a quiet environment.
- Recast candidates: `layer_vec.py` separately assembles the model's layer order (put a one-layer function in the model and call it). The specification calculation contains both the old line (memory added by a ratio) and a bottom-up estimate (retain only the latter). The report follows the order in which work was done (the user decides whether to recast it around question, pass line, result, and reason).
- For the user to decide: whether to move `dig` to `ideas/archive/`; whether the next attempt uses a different strategy on the same topic (selection chip) or a different topic (`report/final-talk-notes.md` sections 10–11, `report/survey-5-workload-properties.md`, `report/survey-5-alternative-topics.md`); whether to delete branches `w/dig-model`, `w/dig-rtl`, `w/dig-merge-check` and worktrees in `work/trees/`; how to shorten the presentation to five minutes.
- Apporto: the CAD session was logged out. The synthesis working folder remains in `~`.

## Status of the first attempt (TASK.md first edition, 2026-11-29)

The assignment is `TASK.md`, decisions are in `DECISIONS.md` (53 entries), and deliverables are in `report/` (report, presentation, and references). The verdict is in `README.md` and `ideas/blind-shelf/INTENT.md`.

- Completed: golden model (transform, multiply-and-add, and search), seven RTL modules, processor baseline, neighborhood simulation (2, 8, and 1,024 boxes), usefulness map, local and Apporto synthesis, and report and presentation drafts.
- The pass line, fixed before measurement, was “five times all processor cores on the same lookup.” It was missed.
- Remaining: review and merge `w/blind-shelf-chipmap` (the usefulness map with chip classes); final reading of report and presentation. The user decides whether to delete Apporto's `~/bs-synth` and GitHub's `w/blind-shelf-lane` branch.
- Confirmed on Apporto (transcribed): Design Compiler 2023.12, PrimeTime, VCS, Genus, and Innovus are in `/usr/local2`. Processes are FreePDK45 (`gscl45nm.db`) and ASAP7. External GitHub is reachable for `git clone`, and results are retrieved through the on-screen Download. 16 cores, 61 GB memory. A keyring window appears at every connection.

## envelope-shuffle

Before entering the “one round” gate, the curve must be chosen before `model/params.py` can be written.

Next steps:

1. Once the curve is chosen, move the values below into `ideas/envelope-shuffle/model/params.py` as named constants and delete this table.
2. Write golden functions for finite-field multiplication and point addition and check them against public test vectors.
3. Run the smallest fixed form that creates and opens one envelope. Shuffling comes next.

Values to move to code (delete once moved). All are rough or assumed.

| Value | Content | Source |
|---|---|---|
| Neighborhood size | 128 seats | Astra's suggested starting point |
| Shuffling boxes | 8 | With 3, an attacker controlling 20% takes all of them with probability 0.8% per round (rough) |
| Round length | 15 minutes | Produces about 10 kbps average uplink (rough) |
| Envelope | 256-byte body plus signature and pseudonym public key, about 832 B | 29 bytes per point, two points per piece (rough) |
| Shuffle proof | Number of envelopes × about 160 B per stage | Based on Verificatum (rough) |

Design decisions: before choosing a mechanism, first ask Astra for “a simpler design without this hole.”

- How to agree on the list of seats and the round's input list within a neighborhood.
- Source of randomness for choosing shuffling seats.
- Threshold and total shares for the jointly opened key.
- Rules when a seat drops out (between narrowing pseudonym candidates and stopping the round).
- How the next round accepts envelopes carried over from delayed disclosure.

## blind-shelf

The chip's job was set to blind serving (user decision, 2026-11-28). Intent and measurements are in `ideas/blind-shelf/INTENT.md`.

Next steps (revised after Astra's objection, 2026-11-28):

1. (Done) Measured the cheapest single lookup, measured stages separately, and measured transforms on a graphics device. Results are in `INTENT.md`. One estimate remains: time to finish serving one chunk on the graphics device, including multiply-and-add after the transform. If it approaches storage speed, only power and cost remain as arguments for a dedicated chip.
2. Match the reference model's transform to a public implementation (spiral-rs). Add a test directly comparing transformed input x and a fixed vector.
3. The pass line is not library size. The box's specification determines library size (user correction). Measure “how many times larger a library the same box can hold while serving one chunk in the same time with the chip.” Report a curve with library size on the horizontal axis.
4. What exists: transform golden model (`model/ntt.py`) and butterfly chip module (a new Opus worker is writing it, instruction `work/지시/blind-shelf-나비칩.md`). Neither is used if the transform does not remain chip work.
5. To repeat the estimate: in `ideas/blind-shelf/bench`, run `RUSTFLAGS="-C target-cpu=native" cargo build --release`, then `./target/release/shelf-bench <지수...>` and `./target/release/unpacked <MiB>`. Storage speed: `work/측정/blind-shelf/2026-11-28-저장장치/seqread.ps1`.

What to retain from Astra's observations: the reason to buy a chip for others is that “a home serving much material, such as a library or broadcasting station, wants to answer more requests without recording readers' choices.” A rule such as “give as much as you receive” is unnecessary. However, Astra's claim that only heavy servers need a chip is rejected. The user's premise is that every user has a chip, and on this foundation every box serves acquaintances. Whether each box's work exceeds a general-purpose processor is judged by pass lines on library size and request count. Even with multi-hop retrieval, who asked and what was asked are different information, so blind retrieval retains value. The precise scope of the promise is that “the query does not reveal which chunk was selected within the same library.” If the library contains only one video, the choice can be inferred.

Still unknown: speed on a low-power device, transform speed on this computer's graphics device, and speed when streaming the library from storage.

- Next (2026-11-28, accepting Astra's interpretation): (1) match the chip operation's golden result bit for bit to a public implementation (done, `model/scan.py` and comparison tests). (2) Measure power. The most reliable figure is joules per lookup for the entire box measured with a power meter between outlet and adapter. Without a meter, read the processor package energy counter and label it “package J/lookup.” Whether this machine's counter can be read has not been checked. (3) Compare opening a photo as a batch of eight chunks and as one large record (time to first display, completion time, bytes exchanged). (4) Complete the same lookup on graphics through folding.
- Private semantic search (user direction “On-Device Semantic Search Accelerator,” 2026-11-28): it worked at toy scale using only the chip's two operations (`INTENT.md`). The user decides whether it adds one workload to the current branch or requires a new branch. The orchestrator recommends the current branch: same chip, same operations, one flow of searching then fetching. Open questions: whether a query propagates to neighbors of neighbors, daily queries received by one box, energy per lookup, and whether a low-power box can embed incoming library material.

## Archived branches

`blind-fetch` and `envelope-shuffle` in `ideas/archive/`. No remaining work.

## Unopened branch candidates

### Small room (recommended, awaiting user decision)

This design emerged after two discussions with Astra. If a branch opens, move the following into `INTENT.md` and code, then delete this section.

- A neighborhood is a fixed roster of dozens of homes. The hash of the roster names the room; people decide the roster outside the protocol.
- A round succeeds only if everyone submits an envelope. If even one home is absent, posts wait.
- Everyone strips one layer and shuffles in a fixed order. There is no random selection or jointly opened key.
- Verify before opening: while contents remain closed, each participant checks that their inner envelope is in the batch, and opening requires everyone to confirm the same batch. Stop if any home disagrees. This follows Dissent; its initial design has a correction, so use the strengthened version. Astra supplied the source; the orchestrator did not check it directly.
- Rounds follow a fixed schedule whether or not there are posts; if not, submit empty envelopes.

Accept as intrinsic features: the crowd is small; one home going offline stops the room; a membership change makes a new room, and safely carrying a pseudonym over is difficult; people decide admission; the system does not identify disruptors.

Condition for the protection: at least two honest homes that could have authored the post must remain.

First verdict criterion (Astra's suggestion): if the slowest home's envelope is missing, can anyone else exploit that failure to obtain information linking a post to a home first?

Accelerator: computation is light. Depending on envelope construction, one box performs tens to a thousand curve operations per room per round (rough). The claim that a chip is needed is unlikely to hold in this branch. A chip could shorten the round and the time everyone must be online together, but its benefit is small if network waiting determines that time. Set pass lines for room count and posting delay before measuring.

### Where communication is small and computation is essential (user question, 2026-11-28)

After two designs and Astra's objections, one rule remains: **to hide a choice, touch everything.** To hide what was read, compute over all memory; to hide which slot was written, compute over the entire board. Communication can be small, while computation is “number of requests × total size.” Thus small totals make computation light. Something must be large for it to become heavy.

#### Private reading: blind librarian (Astra recommends not opening now)

- A small room handles writes; old posts or posts outside the room are read using low-communication private retrieval. A box scans all memory to answer without knowing what it served.
- Evidence (measured in the Respire paper, 256-byte records, one Xeon core): at 1 GiB, query 7.7 KiB, response 2.0 KiB, 3.48 seconds. At 8 GiB, query 14.8 KiB, 20.84 seconds. First-contact key 3.9 MiB.
- Conversion (estimated, corrected by Astra): queries also consume somebody's uplink. If each home answers as many queries as it asks and uses all 50 kbps, the upper bound is about 0.63 requests per second per box at 1 GiB, requiring about 2.2 Xeon cores at that rate. The orchestrator's initial “3 requests per second, 11 cores” counted only responses and was wrong.
- The protected party is the reader. Removing the librarian leaves the small room's author protection unchanged.
- Most convincing use: a late arrival quietly retrieves only old posts referenced by the current post, without downloading the entire history. New posts are few, accumulated history large, and lookups rare.
- Weaknesses: if lookups are rare, a general-purpose processor suffices. If there is only text, fetch everything (rough: about 24 new posts per second total can be received by everyone). Images or long posts remove the advantage of this method. The 3.9 MiB first-contact cost cannot be reduced by computation. Visits are visible even if the lookup target is hidden. A reference must supply the number of the post to read. Chip research already accelerates this family (IVE, for data centers). No low-power processor measurements exist.
- Revisit if the user chooses “read old posts without revealing which ones to the custodian” as an independent promise.

When photos and video are included (asked by the user on 2026-11-28; Astra has not yet objected):

- The user sees Hearsay as a foundation on which anyone can build anything, not as a platform with a fixed post format. A broadcasting station could run on it.
- Large content breaks fetch-everything. Selective fetching reveals the selection to the custodian. Private reading becomes necessary rather than optional. The library grows, not the crowd.
- For large records use a family designed for large records, not Respire. SpiralPack (measured in the Spiral paper, one Xeon core): 14 KB query, 188 KB response for a 100 KB record, 358 MB/s, first-contact key 14–47 MB.
- Conversion (estimated): a custodian takes about 30 seconds at 50 kbps to upload one 100 KB chunk. Since the whole library must be scanned meanwhile, one Xeon core is barely enough for 10 GB, while 100 GB takes about nine cores.
- Writers are bandwidth-limited. Anonymous publication of large content through a small room gives about 17 MB per home per day (rough: 50 kbps, 15-minute rounds, 32 homes). Computation is light.
- Live broadcasting is infeasible because of bandwidth: 0.3 Mbps uplink is below the 0.7 Mbps for 360p.

#### Private writing (Astra's counterexample, not investigated)

- An author splits a request to “add this post to one slot of the board” into pieces. Boxes receiving the pieces compute over the entire board, and the post appears when results are combined. Empty requests have the same shape. Riposte; Astra supplied the source and the orchestrator did not check it directly.
- Heavy computation is part of hiding the original author. The author's communication is small.
- Cost: trust that several boxes receiving shares do not collude. Decide who takes that role.
- Orchestrator's rough estimate: if everyone takes the role, communication becomes quadratic in homes, like canceling-randomness broadcast. If only a few do, communication is small, but computation becomes heavy only once the board exceeds tens of thousands of slots.

### Other candidates

- Broadcast by canceling randomness: no shuffling. One approach reconstructs the set of posts using polynomial computation (DiceMix, source supplied by Astra); the computation is essential to the algorithm, not added. There is no evidence yet that a chip is needed.
- Split boxes into groups and shuffle: targets a large crowd. Astra roughly estimated uplink at three times the budget if group members verify each other. Mechanisms are added again.
- Make shuffle proofs very small: discarded. The desire to justify a chip led the design.

## Judgments remaining from discussion (2026-11-28)

- Heavy computation usually comes from scale. A larger crowd and allowing churn make a chip meaningful, but also cause mechanisms to be added.
- Discard the premise that “anonymous posting requires a dedicated chip.” Do not yet conclude that “a small room and an accelerator cannot coexist,” since it has not been measured.
- Judge chip need by “what must the user give up without this computation,” not “can it saturate the connection” (Astra).
- The orchestrator omitted uplink twice when counting communication. Without a server, all received bytes are somebody's uplink. Always base communication estimates on uplink.

## User corrections (2026-11-28)

The user removed constraints the orchestrator had quietly introduced. Future judgments follow these points.

- Low reliance on bandwidth is for usability everywhere. The budget of “50 kbps uplink, 0.2 Mbps downlink” was introduced by the orchestrator and is discarded. Revisit conclusions that relied on it, including bandwidth bottlenecking first and handling only text.
- The accelerator's threshold is not “impossible on a general-purpose processor” but “extremely inefficient on a general-purpose processor.” Revisit designs eliminated because computation was light.
- Do not use the baseline device, low-power box or desktop, as a yardstick before choosing the idea.
- The community properties the user initially described, such as ephemerality, exploration, and no view counts, were conjectures about what the structure might produce, not wishes. They are hypotheses to test, not requirements to preserve.
- The user also did not decide on 256-byte posts, small fixed rooms, or direct verification by every box.
- Do not prematurely close an idea because existing devices can do it (2026-11-28). Low power is also a justification, and a new SoC is allowed. Even when phones and computers have the same graphics and neural devices, their uses, expected performance, and expected power differ. In the blind-shelf verdict, the orchestrator wrongly read “integrated graphics achieves two thirds” as weakening the chip's case. Compare time and energy per lookup within that box's use and power budget.

## User decisions: proofs and accounts (2026-11-28)

- **The same pseudonym can be proven.** Only I can delete or edit what I posted; others cannot control it. Edits propagate to everyone within reach. Unless someone turns off and inspects a box that saved it, there is no way to prove something was deleted.
- **There is no feature proving membership of a group.** The foundation is the wild. Users create affiliation and boundaries above it themselves, like wearing uniforms or mutually recognizable tokens in real life. The protocol provides no roster or room.
- **Multiple accounts are allowed, but having more must necessarily create a structural disadvantage.** What becomes disadvantageous is undecided: anonymity, connection to real identity, bandwidth, comfort, and so on. Find a structure that makes it unavoidable.
- **Pseudonyms accumulate reputation.** A pseudonym is also a profile. How to detect impersonation is undecided.
- **There is one minimum protection:** someone who has never met or known me cannot discover my real-world identity.
- Use of the community may be visible, though invisibility is preferable.
- Connections are naturally visible inside the community, as when meeting a street performer means you know that person.
- Hiding what was read and watched is desirable but not required. It matters only if it follows from structure rather than a rule.
- The user does not preselect other things to hide. First build a structure and see what it hides.
- Two user imaginings: an accelerator expands the surfing radius so more content reaches me faster, not a question of video quality; and spam defense becomes more sophisticated. Both are “my box directly examines and selects what reaches it,” corresponding to the original interpretation C (inference within the box). The orchestrator had set this aside as “general inference unrelated to anonymity.” It has not yet been measured.
- Treat computation as two jobs: for oneself, examining and selecting what arrives; and for others, blind serving. The user's criterion rejects an idea if it contains no part solved through personal computation rather than communication.

Implication: the writing side of `blind-shelf` (a fixed-roster small room) implies the protocol supplies groups, contrary to the above. Reestablish how to hide the writing home in the wild.

## A wild foundation (under consideration, 2026-11-28)

The orchestrator proposed this design. Astra's objection is pending, and it has not been opened as a branch.

- Boxes connect directly only to boxes of people known in real life. Everything else travels over multiple hops through acquaintances.
- Strangers cannot reach my box and therefore cannot see my internet address. The minimum follows from the shape of the connections.
- A pseudonym is a key. Posting, editing, and deletion propagate under the same signature.
- Each box directly examines and selects what arrives. It does not forward material that is not worth forwarding, so spam dies near its source.
- Large content is retrieved over multiple hops when opened. Optionally use blind retrieval.
- Why more accounts are disadvantageous: pseudonyms on one box come from the same connection and are linked. Each pseudonym selects separately, dividing computation.
- Weaknesses seen by the orchestrator: the foundation itself involves little computation. The chip's job is selection, so it is hard to claim it creates anonymity. This approach already exists, such as Freenet's darknet mode.
- Astra's objection (2026-11-28). Astra considered it suitable as a foundation. Accepted points:
  - The structure guarantees only “do not hand my internet address to strangers.” Clues in photos, pseudonyms used elsewhere, and acquaintances' speech can still leak identity.
  - Separate pseudonym keys from connection keys to acquaintances. Photos and video must also follow the same path; direct retrieval of even one breaks it there.
  - The orchestrator's “more accounts are disadvantageous” claim does not hold. Others' posts also cross the same connection, so pseudonyms are not linked by it, and unused extra pseudonyms cost nothing. Astra's alternative: the receiver sets a forwarding share per connection. More pseudonyms do not increase that connection's share, so growing several pseudonyms divides the share.
  - Deletion: a stranger who saved the signed original can show that the pseudonym wrote it without inspecting a box. The possible promise is only “well-behaved boxes receiving an edit or deletion show the latest state.” Tell the user.
  - Selection does not add anonymity.
- New opportunity from Astra: **my box finds identifying clues before publication.** Before signing, remove photo location metadata and flag names and addresses on invoices, background name tags, and so on. Examining more video frames misses fewer clues. More computation actually reduces identifying clues sent to strangers. Orchestrator's addition: recognizing people by writing style belongs here too, examining or changing style before publishing.
- CPU quick estimate for selection (measured: Core Ultra 9 185H, ONNX Runtime 1.32, all cores, fastest configuration; source `work/견적/고르기/results_cpu.jsonl`):
  - Embed one text: about 370 texts/s with a small model, about 130 with a medium model.
  - Embed one image (224–256 pixels): about 95 images/s with a small model, about 20 with a medium model.
  - Classify one post as spam with a small language model (500 million parameters): about 7–18 posts/s.
  - Verdict: a general-purpose processor is sufficient for an amount one person can examine. Selection does not require a chip on this CPU.
- CPU quick estimate for pre-publication inspection (measured: same device, all cores, small public model, one 1920x1080 image; source `work/견적/살피기/보고.md`):
  - Detect text regions 193 ms, detect faces 17 ms, read 20 detected text regions 22 ms. About 0.23 seconds per image (rough sum).
  - Inspecting every scene in one minute of video takes about seven minutes; inspecting one image per second takes about 14 seconds (rough).
  - Image decoding and postprocessing are excluded. More accurate larger models were not measured.
  - Verdict: a general-purpose processor suffices for photos. Video also suffices with scene subsampling. Only examining every scene with a large model is heavy.
- Combined verdict of the three estimates (2026-11-28): in this foundation, only “blind serving with the library at its original size” clearly exceeds a general-purpose processor (about 11 cores for a 10 GiB library, estimated). Selection and inspection are one person's volume, so modern CPUs handle them. Raised to the user.

## Another perspective: pricing pseudonyms with sequential computation (2026-11-28)

idea-digger read and summarized `curation/curation.md`, a conversation the user supplied with another AI. The orchestrator assessed it as “the first perspective that breaks the repeated deadlock so far, worth raising as a branch candidate.”

- The source's perspective: the chip's goal is not “faster,” but “no one can get much faster.” A verifiable delay function (VDF), computation that must be sequential, cannot be helped by graphics hardware. If everyone uses ordinary devices, only an attacker with a custom chip becomes faster. Therefore everyone has a public chip close to physical limits.
- The source's use: to maintain one pseudonym, perform one hour of sequential computation on the chip each week as rent. One chip can maintain 168 pseudonyms. It expires if stopped, so work cannot be stockpiled.
- Difference from our conclusion: our yardstick was whether existing devices could do the work; when integrated graphics could, the chip's case weakened. In this perspective, ordinary devices being unable to do it is precisely why the chip is needed.
- Relationship to user requirements: the structure supplies the reason every user needs a chip. More accounts become disadvantageous through computation, not communication or rules. Identity has a cost without a phone number or real name.
- The orchestrator discarded this early, excluding time locks as “deliberately slowed computation” and communicating that as though it were the user's intent. The user never said that.
- Weaknesses seen by the orchestrator: the source gives no evidence for “a dedicated chip is tens of times faster.” Fairness holds only if nobody can get a faster chip, but how far ahead a chip on a more advanced process would be is unknown. Proving the work belongs to “this week” requires an unpredictable shared reference, an added mechanism in the wild. The anonymous rate-limit proof used by the source proves “I am on the roster,” conflicting with “do not provide groups.”
- Simpler form added by the orchestrator (not investigated): instead of weekly rent, continuously accumulate sequential work per pseudonym. The accumulated amount is the pseudonym's age. Several pseudonyms on one chip divide their ages. No shared clock or roster is necessary. Boxes forward posts from older pseudonyms first.
- Astra's objection (2026-11-28) and orchestrator's judgment: recommend not opening a branch; the user decides.
  - Accepted: dividing computation does not reduce total voice. If forwarding share is proportional to accumulated work, the combined share of two pseudonyms equals that of one. The disadvantage is determined not by computation but by how much the receiving box forwards from whom when congested.
  - Accepted: a cheaper structure is already in the foundation. If a receiving box sets a forwarding share per known neighbor, multiplying pseudonyms over the same connection does not increase the share. It costs no computation. Its protection covers gains from pseudonym count alone on the same connection.
  - Accepted: prioritizing age reduces the voice of someone forced to change pseudonyms after an identifying clue leaks, and favors buyers of aged keys.
  - Ratios (sources supplied by Astra, original not checked by the orchestrator): in 1024-bit repeated squaring, FPGA is about 18–20 times the processor (rough, ratio of published speeds). Chia's custom chip is about four times the fastest non-custom configuration at the time (manufacturer report). Neither number establishes proximity to physical limits.
  - Revisit if the user wants “a new pseudonym must wait before gaining a voice” for its own sake. That would be a new branch because the workload and chip operations differ from blind-shelf.
  - Astra's observation: integrated graphics achieving “about two thirds of storage speed” is an estimate of a section excluding reading, expansion, and folding. The next comparison is time and joules for the same complete lookup.

## Awaiting user decisions

- Curve (recommendation: Curve25519 family)
- Numerical pass lines
- Whether there is a low-power baseline device
- Meaning of “anyone”
- Whether to start a simpler branch than envelope shuffling from a blank slate

## Check at first connection (Apporto)

- Synthesis and simulation tools and versions installed on ECEE CAD Desktop
- GPU type on ECEE GPU Desktop
- How to obtain the repository and retrieve result files
- Browser tools available to the browser worker

## Environment

- Local environment is Windows. Icarus Verilog 12, Python 3.14, and cargo 1.99 are installed. The gate runs with these alone.
- Ubuntu 24.04 is installed in WSL but is not used. Use it if a check arises that Icarus cannot handle.

## Recast candidates

None.
