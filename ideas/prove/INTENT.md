# Sender-side proof chip (prove)

Every message carries a small zero-knowledge proof that says "I am a real member and I am within my rate limit". The sender's own device has to create that proof. This branch asks whether creating it needs a chip.

- **Branch point:** the final talk's question "what would you build if you chose again, still within internet communication?" (`DECISIONS.md` 138). Attempt 1 looked at the receiver side (verifying such proofs) and a protocol rule removed most of that work. Here the work is created by the honest sender, so a receiver-side rule cannot refuse it.
- **Verdict:** candidate. No chip code. Nothing is built before the gates below pass.

## Where this sits in the proposal's pipeline

The proposal's ingest path was verify signature, decrypt, text encoder, insert into index. This branch replaces the first stage. A plain signature becomes an anonymous membership proof, and that splits into two jobs: **prove** on the sender (this branch) and **verify** on the receiver (attempt 1). It is not related to the decrypt stage.

## What it keeps

- The sender does not reveal which member they are.
- One member cannot send more than the rate limit without being caught.
- No operator or issuer is needed.

## What it accepts as its own character

- The proof system is an existing public one. We do not design cryptography.
- A phone that is fast enough already is not a failure of the idea. It closes the branch.

## Workload and the chip's job

- Workload: generating one membership-and-rate-limit proof (RLN-style, Groth16 over BN254, Merkle depth 20) per message.
- The chip's job is decided only after the gates: whichever operation the measured prover actually spends its time in (expected: multi-scalar multiplication and number-theoretic transforms over a 254-bit field).

## Gates (in order, all before any large RTL)

1. **Is the cost large enough to matter?** Measure the best public prover on a low-power core.
2. **Is there a cheaper way around it?** Try precomputing the message-independent part, and proving once for several messages.
3. **Is there room for a chip?** Bottom-up estimate from operation and memory-access counts, against the tuned processor at the same boundary.
4. **Chip.** Golden model, bit-exact RTL of the dominant block, synthesis, and a benchmark table against the tuned processor.

Pass lines are written in `DECISIONS.md` 138 before measuring.

## Added mechanisms

None.
