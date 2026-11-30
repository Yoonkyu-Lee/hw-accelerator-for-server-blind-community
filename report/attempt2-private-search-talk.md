# Presentation: On-Device Semantic Search Accelerator for a Server-Blind Community

One point per slide. Number labels match the report: measured, estimated, rough. Evidence: `report/attempt2-private-search-report.md` and `DECISIONS.md`.

---

## 1. One sentence

**In a serverless community, a neighbor's box searches without seeing my question and serves content without knowing what it is. We built a chip for that computation, but did not show that the chip is necessary.**

---

## 2. What did we try to protect?

- Strangers cannot discover my real-world identity.
- There is no operator. Boxes are the infrastructure.
- Even the serving neighbor does not know what was searched for or read.
- Structure, not rules, makes this true.

---

## 3. Four parts of the structure

1. Connect directly only to acquaintances' boxes → strangers have no path to my address (no computation).
2. A pseudonym is a signing key → only I edit my posts.
3. Every box has a library.
4. Search and fetch blindly in a neighbor's library → **this costs computation**.

---

## 4. Why does this cost computation?

To hide what was read, the server must scan the **entire** library. Reading only part leaks the choice.

- Work scales with library size, not number of people.
- On 22 laptop processor threads, 3.3 seconds per 1 GiB library, about one thirteenth of storage speed (measured, rough).

---

## 5. The path: more things closed than opened

| Path | Reason for closure |
|---|---|
| Hide activity by always sending the same amount | Communication, not computation |
| Several people shuffle posts | Bandwidth bottlenecked first |
| My box selects and inspects | Processor was sufficient |
| Price pseudonyms with sequential computation | Dividing computation did not reduce total voice |
| **Blind library** | Still open; chip claim failed |

Quick estimate in ten minutes, pass line before measuring, unfavorable results unchanged.

---

## 6. One search actually runs (demo)

```
python -X utf8 ideas/archive/blind-shelf/emu/town.py --demo      # 7.9 seconds (measured)
```

1. Embed a sentence (my box's processor).
2. Select a nearby bundle and send an encrypted query (0.5 MB).
3. The neighbor scans its entire library and returns encrypted scores (1.0 MB).
4. Decrypt and see titles. Encrypted scores equal plaintext scores (measured).
5. Blindly fetch the chunk.

2,560 real CPython documents. Search is poor: only 25.8% of plaintext top-10 results appear (measured).

---

## 7. Chip: streaming lane for three basic polynomial operations

Original byte → sign conversion → forward transform (11 stages) → multiply by query → reduction → per-position accumulation → response

- One clock per original byte (measured, simulation).
- Bit-exact to the golden model, which is bit-exact to the public implementation.
- Seven modules, with separate authors and reviewers. Review caught a chip that did not run in the specified configuration.

---

## 8. What synthesis taught us

- First synthesis: butterfly 22.0 ns. 80% was **remainder circuitry**, not multiplication (multiplication 2.4 ns, remainder 17.1 ns).
- Modulus-specific reduction brought it to 3.47 ns and reduced area.
- Commercial tool (Design Compiler, FreePDK45) meets 4 ns, 250 MHz (estimated, no placement or routing).
- One butterfly 6.59 mW; one lane pair about 0.22 W (estimated, rough).

---

## 9. Broken claim

Pass line: **5×** all processor cores on the same lookup, set before measurement.

| | |
|---|---|
| Share of one lookup in the chip's three operations | 35.6–55.1% (estimated) |
| Limit if those finish in zero time | About 2.2× (rough) |
| Latency reduction from 18-pair chip in simulation | At most 46.9% (estimated) |
| One- and two-pair chips | Slower than laptop in 67 of 72 cells (estimated) |

**Missed 5×. The pass line was not changed.**

---

## 10. Two more unfavorable facts

- **Another family, SimplePIR, takes about 0.07 seconds for a 1 GiB library on one processor core** (preliminary measured). It first receives 211 MiB of hints per library. We win only on communication.
- **For a small library, fetching everything wins.** In 38 of 72 cells copying or hints is fastest (estimated).

The chip trades bandwidth for computation. With ample bandwidth or a small library, there is nothing to trade.

---

## 11. What still remains

- Looking only at scanning, one lane pair takes about 0.87 mJ per 1 MB original data versus about 84 mJ for the processor (rough, different boundaries).
- For the whole box, daily energy ratio is 0.56–2.48× (estimated), depending on whether the box's processor is counted at 0 W or 45 W while the chip runs. Small chips, one or two pairs, use more under the unfavorable boundary.
- Value in an always-on low-power box is an unmeasured hypothesis.

---

## 12. Where is it useless and where might it shine?

| | |
|---|---|
| Useless | Small library; slow connection determining latency; or ample bandwidth and a quiet library |
| Somewhat useful | One million documents, at least 10 Mbps uplink, 18 pairs: 1.72 → 0.92 seconds |
| Might shine (hypothesis) | Large frequently changing library, chip handles the whole flow, comparator is a low-power box |

---

## 13. If done again

1. Cover the entire lookup flow: a small PIR-specific SoC, not a small block.
2. Use energy as the yardstick at the same boundary.
3. Use an always-on low-power box as baseline device.
4. Measure the baseline first, then grow the chip. This time the order was reversed.
5. Discard “a chip in every box”; put it only in boxes serving large libraries.

---

## 14. What is valuable

- An end-to-end protocol and a chip bit-exact to the golden model.
- 53 recorded decisions, preserving where and why we changed course.
- After trying to find a hole that cannot be filled without an accelerator, we can state numerically that we did not find one.

```
python tools/check.py     # all tests, about 2 minutes
```
