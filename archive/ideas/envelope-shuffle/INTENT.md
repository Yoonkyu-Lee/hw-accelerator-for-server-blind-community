# Envelope shuffle (envelope-shuffle)

Every box submits one envelope of the same size each round; boxes shuffle the batch and open it together.

- **Branch point:** evaluation of `blind-fetch`. Started from a blank slate after Astra's objection that posting, not reading, needed to be hidden.
- **Verdict:** active, before the “one round” gate.

## What is protected

- Hide which home submitted a post, subject to two conditions: one shuffling box is honest, and at least two honest homes that could have authored it remain. If all other homes collude, elimination reveals it.
- Writing, reading, and idle boxes look identical from outside.
- Hide what is read, because all public posts are fetched and selected within the box.

## Accepted intrinsic features

Do not try to fill these holes; they define the branch.

- Posts appear only per round, not immediately.
- The time a pseudonym posted is visible at round granularity.
- A home's participation in Hearsay is visible.
- The anonymity unit is the neighborhood that first posted the text. Spreading to other neighborhoods does not increase the candidate set.
- Boxes must always remain on.

## Workload and chip work

- Workload: one round—create envelopes, shuffle and prove, verify proofs, and jointly open.
- Chip work: elliptic-curve multiscalar multiplication, needed to create and verify shuffle proofs.
- Claim to test: “On a connection averaging 50 kbps uplink, an accelerated box directly verifies and maintains more neighborhoods than a box with only a general-purpose processor.” Not yet measured.

## Added mechanisms

Record additions that close holes. A long list signals a new branch from a blank slate.

1. Assurance shares, to prevent one person filling crowd and shuffling seats with many boxes.
2. Admit posts only when regular participants gather, to prevent narrowing pseudonyms by comparing rounds.
3. Optional delayed disclosure, for users whose boxes often go offline.
4. Split the joint-opening key among seats, so one box cannot open alone.
5. Neighborhood agreement on roster and input list, to prevent two conflicting results.
6. Shared randomness for choosing shuffling seats, to prevent manipulating the draw.

There are six. Methods for 4, 5, and 6 are undecided.

After discussion with Astra, these six are not essential to the goal. A small fixed roster with rounds opening only when everyone submits removes 2, 3, 4, and 6 and greatly reduces 1 and 5. The root choice is whether to ensure eventual posting despite disruption or departures, or give up posting to protect authors. This branch chose the former, leading to added mechanisms.
