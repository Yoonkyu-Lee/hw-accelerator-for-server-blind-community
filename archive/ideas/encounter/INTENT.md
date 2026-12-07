# Encounter matching (encounter)

When two independently grown records meet, a box finds connections between them while the other person can still answer. Anonymity is not this branch's job.

- **Branch point:** the user asked to remove assignment principle 3, requiring real-world identity not be identifiable, and reconsider (2026-11-29). Earlier discussion found anonymity to be a property obtained through protocol (`DECISIONS.md` 58–60), so Astra and the orchestrator discussed three times where a personal accelerator could help another property (`DECISIONS.md` 61–63).
- **Verdict:** closed (2026-11-29). Even the remeasured first gate missed the prewritten pass line requiring 1.5× on both datasets, passing on one only. See “Remeasurement” below. Transfer what was learned to the second attempt in `TASK.md`, computation-powered information discovery. Reopen if, in an experiment with an instrument checked first, the deep method exceeds cheap retrieval for at least two different relationship types.

## Background to this branch

Start with lessons from three failures on anonymity: heavy work must attach to others' content passing through my box rather than my own use; it must not be possible to precompute; skipping computation must not be advantageous.

Propositions broken during discussion:

| Orchestrator's proposition | What broke it |
|---|---|
| A narrow link requires compression with a generative model | Send only title and hash, then fetch the original from its source |
| A box forwards only by restating what it receives, the hearsay rule | Forwarding the original is cheaper and better; preventing it needs proof |
| A rule fixing the model makes the model a circuit | If the same input yields the same result, copy another's result |
| Without a global index, every box repeats matching | Discoveries are copied with evidence; the first matching box is merely the discoverer |
| The five items a person sees must be the overall top five pairs | People want questions worth asking now; show the first good item immediately and narrow using its answer |

What remained:

1. **Not “it crosses only if restated,” but “some things can only be said after reaching the next home.”** Originals may be copied; copying alone does not create connections to that neighborhood's records. Proof of computation is unnecessary.
2. **The deadline comes from when follow-up is possible, not a rule.** If a box matches signs in two photos while the person who brought a photo is still nearby, one can ask. The answer is in no index and cannot arise from copying everything. “A processor can do it too, only slower,” which defeated anonymity designs, becomes “too late and the person is gone.”
3. **“Slower means narrower” is legitimate.** Assignment principle 2, better specifications give an advantage, does not require a deadline that must fail. But measure when a person opens the record. If a slower box catches up beforehand, there is no difference.

## What is protected

- No operator or platform. The box where both records meet finds connections.
- Each discovery includes evidence locations on both sides, allowing the next person to distinguish interpretive differences from factual errors. Inventing absent things is an error, not a feature.

## Accepted intrinsic features

- No chip, however fast, can connect two neighborhoods that never meet. Encounters determine reach; the chip determines what is found in each encounter.
- A person with a better box finds more. Discoveries remain in both records and reach neighbors, but faster boxes' interpretations spreading more widely cannot be prevented.
- Anonymity is not protected.

## Workload and chip work

- Workload: find relationships between my and the other person's records missed by cheap vector similarity, such as different testimony about the same event, rebuttals, or the same sign in photographs, and display them while the other person can answer.
- Chip work is not yet chosen. Effective pruning might leave “fetch token-level vectors of a few scattered candidates” instead of “stream the entire library”; memory layout, not multiplier count, would then determine the chip. Decide after measurement whether to continue the `blind-shelf` streaming-lane skeleton.
- Metrics: number of distinct new connections a person verifies against evidence and retains under the same encounter, review time, and energy; and time to first useful candidate.

## Experiment order (before the chip)

1. **Are there good pairs?** In public SciFact data, group several claims on one side and paper abstracts on the other, with five reviews for the whole encounter. Compare cheap ranking, token-vector late interaction, and a pair-reading model. Subtract rebuttals found only by the cheap method from those found only by deep methods. Close if there is no gain.
2. **Are they shown in time?** Score all pairs in two small libraries to find what pruning missed. In large libraries, increase candidate budgets and measure time to first useful candidate and number found over time. Include showing cheap results first and reranking in the background. Pruning baselines use existing implementations such as PLAID.
3. **What is slow?** For methods retaining a gain, measure the whole encounter on processor, integrated graphics, and neural device: index exchange, candidate generation, vector reads, device transfer, scoring, and first display. Then split per-pair time.

Write numerical pass lines in the working notes before measurement.

## First experiment (measured: Core Ultra 9 185H, public SciFact data; source `work/estimates/encounter/`)

The prewritten pass line: when choosing five pairs per encounter, deep methods find at least 1.5× as many correct connections as cheap retrieval.

| Method | Correct answers found (50 encounters, 250 slots) | Relative to cheap |
|---|---|---|
| Cheap retrieval (single-vector similarity) | 245 | 1.00 |
| Pair-reading model | 244 | 0.99 |
| Token-vector late interaction | 197 | 0.76 |
| Model distinguishing rebuttal and support | 58 | 0.22 |

- **Missed the pass line.**
- **But this design could not discriminate.** Cheap retrieval already filled 245 of 250 slots correctly, making 1.5× unreachable from the outset. The orchestrator put too many correct pairs in each encounter, and SciFact claims were written from abstracts, so wording overlap favored vector similarity. This is evidence neither that deep methods are useful nor that they are useless.
- The pair-reading and cheap methods found equal counts but different pairs: 142 and 143 unique to each, 102 found by both.
- Processor time per pair: pair-reading model 7.8 ms, late interaction about 0.08 ms, rebuttal model 47.7 ms.

## Remeasurement (measured: same laptop; source `work/estimates/encounter2/`)

Two changes: only three correct pairs among 10,000 per encounter, mixed with confusing alternatives; and a second condition, ArguAna claim–counterargument pairs without wording overlap. Pass line and invalidity condition were written before remeasurement (`DECISIONS.md` 65).

| Dataset | Correct answers, cheap | Pair-reading model | Ratio | Encounters with pair-reading equal or better | Verdict |
|---|---|---|---|---|---|
| SciFact | 37 of 150 | 63 | 1.70 | 48 of 50 | Passed |
| ArguAna | 1 of 150 | 1 | 1.00 | 49 of 50 | Failed |

- **Missed the pass line requiring both datasets to pass.** Close as prewritten.
- On SciFact, deep reading found clearly more: four found only cheaply, 32 only by the pair-reading model, and 36 by both.
- On ArguAna, both methods hit the floor. Correct answers were in the cheap candidate top 10 in 98% of cases, but neither method promoted them when selecting five across the encounter. The model had never learned the counterargument relationship. This time the instrument broke at the floor; the invalidity condition had covered only the ceiling.
- Late interaction was worse than cheap retrieval on SciFact (23 versus 37).
- Processor time for one pair read jointly is 21–45 ms. One encounter reranking the top 10 each takes 8–12 seconds.

## Known weaknesses

- It is unknown how common encounters permitting follow-up are. If rare, this could be a useful feature but weak justification for an always-on dedicated chip. Small field observation is needed separately.
- If cheap retrieval already selects enough things worth asking, neither deep matching nor a chip is needed.
- If a phone NPU does this at conversation speed, only energy and cost remain for a new chip.
- SciFact distinguishes correct evidence but cannot measure the value of getting a new answer by follow-up.

## Added mechanisms

None.
