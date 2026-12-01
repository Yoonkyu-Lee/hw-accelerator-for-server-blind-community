# On-Device Semantic Search Accelerator for a Server-Blind Community

EEE 598 final project. We asked three times whether a community with no operator needs its own chip. Each time we built and measured it, and an ordinary device was already good enough.

- **Start here:** `report/briefing.md` (five-minute summary for teammates), then `report/final-talk.pptx` (slides) and `report/final-talk-notes.md` (what each slide claims, checked against the record, plus expected Q&A).
- **Attempt 1** (spam-proof checker chip) lives in a separate repository: <https://github.com/Yoonkyu-Lee/asu-eee-598-ahsml-fa26-notes>, folder `project/`. **Attempt 2** (private search) is `ideas/archive/blind-shelf` with `report/attempt2-private-search-report.md`. **Attempt 3** (deep reading) is `ideas/dig` with `report/attempt3-deep-reading-report.md`. A follow-up idea closed in half a day is `ideas/sift`.
- **Layout:** each idea folder has `INTENT.md` (goal and verdict), `model/` (golden model), `rtl/` (circuit), `emu/` (estimates), `bench/` (processor baseline). `DECISIONS.md` records every decision in order. `report/survey-*.md` are literature notes.
- **Check everything:** `python tools/check.py` (needs Python 3, Icarus Verilog 12, and Rust).
- Numbers are labeled measured, estimated, rough, or published. Chip numbers are estimates; there is no silicon.
