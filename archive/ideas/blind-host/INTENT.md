# Blind serving box (blind-host)

Put the accelerator not in every user's box but in a box serving large amounts of data to others. That box does not know who searched for and fetched what.

- **Branch point:** the `blind-shelf` verdict that the chip-need claim failed, and five subsequent theoretical discussions with Astra (`DECISIONS.md` 58–60). Intent changes, so this is a new branch: `blind-shelf` put chips in all boxes; this branch puts them only in serving boxes.
- **Verdict:** candidate (2026-11-29). No code. Build no chip before passing the two gates below.

## Background to this branch

Three attempts on the same topic failed, for these combined reasons:

| Attempt | What was to be accelerated | Why it failed |
|---|---|---|
| Previous project | Anonymous-credential verification during a spam flood | A connection-limit protocol stopped the flood |
| `blind-shelf` | Blind search and retrieval | Fetch-all and another family of methods were cheaper. The chip handled only half a lookup and was compared with a laptop |
| Research | Chip as identity root, proof generation | Existing security chips do this and make the manufacturer an operator. Proof generation takes 0.4–1.2 seconds on a laptop (measured) |

Three things remained from discussion:

1. The lower bound for hiding an author depends on sending, not computation. If k homes are candidates, all k must send. There is no accelerator role on the author's side.
2. Preparation (copies, pre-shared keys, hints) and relationships (links between acquaintances) eliminate most heavy computation. What remains is when **the party performing the work is also the party from whom it must be hidden**: blind lookup, private matching of two groups' rosters, and aggregation.
3. The work scales not with one person's events but with **requests accumulating at the custodian box**. One reader may visit too rarely to repay a copy, but a custodian aggregating many readers' requests may stay busy. That region is this branch's opportunity.

The user's separately stated direction, “a nominal operator absolutely blind to user activity,” reaches the same place. “Server-Blind” in the opening title returns to its original meaning: a server exists but cannot see.

## What is protected

- A serving box does not know what a reader searched for or fetched from its library. This holds under cryptographic assumptions.
- Serving boxes have no privilege. Anyone can become one, and readers can choose among boxes.

## Accepted intrinsic features

- Who visits which serving box is visible. Only the selection inside it is hidden. Visiting a box on a rare topic exposes interest through the visit alone.
- This branch does not protect the promise that strangers cannot discover my real-world identity. That belongs to the connection structure, such as links only among acquaintances, or another means.
- The chip is bought by users wishing to serve, not all users.
- “On-Device” in the title no longer fits.

## Workload and chip work

- The workload is the same as `blind-shelf`: blind search and retrieval. Three differences: the chip handles the whole lookup flow (expand, scan, fold, pack); the comparator is an always-on low-power device, not a laptop; and metrics are whole-box energy per request and fraction meeting deadlines, not response time.
- There is data-center prior work (IVE: batches of 128 queries, high-bandwidth memory, hundreds of watts). This branch looks below it: home or club boxes, a few watts, streaming from storage, small batches, frequently changing data.
- Copy the `blind-shelf` golden model and streaming RTL if needed. Branches do not share code.

## Gates (before the chip)

Replay one real library's usage trace. Required: library size, bytes actually changed, each reader's visits and lookups, and request arrival times.

1. **Does it beat copying?** Compare bytes per reader for first copy plus incremental synchronization against blind lookup including initial setup, updates, queries, and responses. For search, also include replicating only the index and blindly retrieving bodies. Close if copying wins.
2. **Is there a gap for silicon to fill?** Measure whether the cheapest general implementation on a low-power device, including other PIR families, meets deadlines; test whether an ideal chip with zero-time cryptographic computation meets them. Close if the general device already succeeds or even the ideal chip fails. Actual requests must remain between the two bounds before building a chip.

Write numerical pass lines in the working notes before measuring.

## Known weaknesses

- Who read what and when is not normally public. If public usage traces cannot be obtained, simulate readers from published distributions, and that simulation will determine the result. This was a weakness of the `blind-shelf` usefulness map.
- It is unknown whether a real region exists where data is “too large to fetch entirely but too small for a data center.”
- Other PIR families, SimplePIR and YPIR, have not been measured on low-power processors. On the same laptop, one core took about 0.07 seconds for a 1 GiB library (preliminary measured).

## Added mechanisms

None.
