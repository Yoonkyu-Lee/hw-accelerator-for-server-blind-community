# Alternatives aiming at the same purpose

Survey date 2026-11-29. Task 4. For assignment evaluation criteria 2 (Google search, AI summaries, asking AI to find information, DC Inside and Reddit) and 5 (on-device AI, search-service AI, decentralized communities). Labels: **documentation checked**, **secondary source** (news, blogs, search summaries), **paper figure**, **rough**, **not found**. Most sources are secondary. Service limits change often and official figures are often unavailable, so **check official pages again before using them**.

## 0. At a glance

| Alternative | Same depth for everyone? | User chooses depth? | What does the operator see? |
|---|---|---|---|
| Search engine + AI summary (AI Overviews, AI Mode) | Operator sets summary depth; one query fans out into multiple subqueries | No (only choices such as AI Mode or Deep Search) | All queries and clicks |
| AI service deep research | Varies by plan; same depth within a plan | **Plan sets number of uses; service sets depth** | All queries and results read |
| On-device AI (Recall, Apple Intelligence, Gemini Nano) | Depth of manufacturer-defined feature | No | Depends on feature; some stays on device, some goes to cloud |
| Decentralized community search (Mastodon, Lemmy, Nostr) | Depends on index set by operator (instance, relay) | No | Instance or relay receiving query |
| Reddit and DC Inside search and Google workaround | Site search is regarded as shallow | No | Site and Google |
| **Our picture** | **Depends on device specifications** | **User (and specifications)** | **Nothing leaves the device** |

## 1. Search engine AI summaries

- **What they do**: Google expands **one query into multiple subqueries (query fan-out)** in AI Mode, Deep Search, and some AI Overviews, searches, and synthesizes results with citations. A Google search director described finding additional queries that can produce results relevant to the original (secondary sources [SEJ](https://www.searchenginejournal.com/query-fan-out-technique-in-ai-mode-new-details-from-google/), [Search Engine Land](https://searchengineland.com/guide/query-fan-out)). An interpretation of the "Thematic Search" patent calls subqueries "themes" (secondary source).
- **How much is read and synthesized**: **Google has not published the number of subqueries or documents.** A third party says "dozens of semantically distinct subqueries," but this is not Google's figure. Documents per query: **not found**.
- **Assignment premise of computation for billions of daily queries**: **not confirmed** in this survey. No published figure was found for what share of queries gets the feature or its scale.
- **Same depth for all?** The operator sets one summary stage. There is no user depth control, apart from choices such as AI Mode.
- **What the operator sees**: queries, subqueries, clicks, and account information (my reading of the service structure).
- **Better than us**: current web-wide coverage, large models, no setup. Our chip cannot win here.
- **Worse than us**: sees only what the operator permits and ranks. Does not know the user's criteria (sources I trust, what I already know). Queries go to the server.

## 2. AI services' deep research

| Service | Time | Usage limit | Price | Sources |
|---|---|---|---|---|
| **OpenAI Deep Research** | 5–30 minutes (depending on question complexity) | At 2025 launch **Plus 10/month**, Pro raised from 100 to 120 (old information). Current pricing page says only Free "Limited", Plus "Expanded", Pro "Maximum", **no numbers** | OpenAI help: Pro $100 gets 5 times Plus, **Pro $200 gets 20 times** usage. PCWorld reported a chart saying the $200 multiplier fell to 10 (based on an X post). Another notice says new $200 subscriptions were suspended from 2026-09-10 | **Not found** |
| **Perplexity Deep Research** | 2–4 minutes (reviewer) | At launch 5/day for free non-subscribers, 500/day Pro (report). One reviewer got 3/day free | Free option | **Not found** |
| **Gemini Deep Research** | Not found | Old sources: 5/month free, 20 reports/month Advanced. Latest: "not disclosed" | | **Not found** |

(Sources: [BGR](https://bgr.com/tech/heres-how-often-you-can-use-deep-research-with-chatgpt-plus), [Tom's Guide](https://www.tomsguide.com/ai/chatgpt/chatgpt-plus-just-got-a-huge-deep-research-upgrade-how-to-try-it-now), [TechCrunch](https://techcrunch.com/2025/02/15/perplexity-launches-its-own-freemium-deep-research-product/), [Search Engine Journal](https://www.searchenginejournal.com/google-opens-gemini-deep-research-to-free-users-with-limits/542022/), [OpenAI help](https://help.openai.com/en/articles/9793128-about-chatgpt-pro-plans); all secondary sources or search summaries only; limits changed during 2026.)

- **What is missing**: users buy **number of uses**, while the service sets depth. Documents read per use and the model are undisclosed. The assignment's motivation that **demand is high but computation is expensive** fits limits tied to plans (existence of limits confirmed; computational cost as cause is my interpretation, not the service's statement).
- **What the operator sees**: all queries, results read, and reports.
- **Better than us**: large models, whole web, agent-like iterative search, no setup.
- **Worse than us**: limits and price, no control of depth, queries sent to server.

## 3. On-device AI features

- **Windows Copilot+ PC**: requires an NPU of at least 40 TOPS. **Recall** stores screen snapshots on device for later search and is **opt-in**; a sensitive-information filter also runs on the device NPU ([Microsoft explanation](https://blogs.windows.com/windowsexperience/2025/10/02/npu-paves-the-way-toward-a-more-intelligent-windows/), search summary only). PCWorld says Microsoft has moved away from reliance on NPU (unconfirmed).
- **Apple Intelligence**: many models run on device; complex requests use larger models on Private Cloud Compute servers (secondary source). **On-device model size not found** here.
- **Gemini Nano (Pixel)**: limited to relatively simple uses such as text and speech summaries (secondary source, AICore not found).
- **Local language models**: runtimes such as llama.cpp. An end-to-end RAG on X Elite NPU exists but is an academic prototype (`work/survey3/devices.md`).
- **Common limit (my reading)**: most handle **material already on the device** (screenshots, files, messages). No feature was found here that **receives and stores original web or community material and digs deeply into it**. No user depth control was found either.
- **Better than us**: already on devices and integrated with manufacturer UI.
- **Worse than us**: closer to retrieving "what I left behind"; does not target **finding what fits my criteria in a large body written by others** (my reading).

## 4. Decentralized community search

| System | Search | Depth | What the operator sees |
|---|---|---|---|
| **Mastodon** | **Full-text search is opt-in from 4.2.0**. Default is hashtags only. Results are **public posts of opted-in accounts**, **only after opting in**. Server needs **Elasticsearch**; otherwise only hashtag search ([fedi.tips](https://fedi.tips/how-do-i-opt-into-or-out-of-full-text-search-on-mastodon/), [Mastodon documentation](https://docs.joinmastodon.org/admin/elasticsearch/), secondary source and documentation) | Shallow. Keywords | Server receives query |
| **Lemmy** | Scope: subscribed, local, all (federated instances). An instance **queries its local DB** (ILIKE according to a developer post); **no federated search**. Communities on another instance appear only once someone searches or subscribes to start federation. Third-party search-lemmy.com covers crawled instances only (at one point 278 of about 1,000 indexed) ([ActivityPub forum](https://socialhub.activitypub.rocks/t/searching-the-fediverse/2649), old secondary source) | Shallow. String matching (ILIKE based on one developer post only) | Instance receives query |
| **Nostr** | `search` field **interpreted by relay** (NIP-50), support differs; client sends filters as-is to each relay ([NIP-50](https://github.com/nostr-protocol/nips/blob/master/50.md), documentation checked, `work/survey/decentralization.md`) | Depends on relay implementation | Relay sees filters and search terms |

- **Who has the index**: instance or relay. **Originals are distributed, but search remains the operator's job.** This confirms the assignment's claim that search is weak or relies on operator indexes.
- **Can user set depth?** No. The user enters keywords.
- **Better than us**: server indexes for them without setup. Simple.
- **Worse than us**: shallow depth; query goes to operator; scope varies with opt-in or server resources.

## 5. Reddit, DC Inside, and the Google workaround

- **Adding "reddit" to a Google search** spread over several years and broke during the 2023 Reddit blackout, when links to private subreddits could not be read. Reports say Google executives admitted users were "not really happy" with search ([Fortune](https://fortune.com/2023/06/27/google-alphabet-reddit-search-protest-hack-ai-all-hands-meeting/), secondary source). Google promoted forum and video results with Perspectives.
- **Reddit search**: poorly regarded. One criticism says "best cinematic camera" returned video-game results (Reason and other secondary sources, anecdote).
- **Reddit Answers (AI search), DC Inside search limitations**: **not found** here. This part of criterion 2 needs users' direct experience, not published material.
- **Meaning**: people find community posts through an **external search engine (operator index)**. This confirms that community search itself is weak.

## 6. Where our picture is worse (not omitted)

1. **Original material is limited to what is downloaded to the device.** It cannot see the whole web, current posts, or communities not downloaded. Services see everything without setup.
2. **A small model reads each item less well than a large server model.** On BEIR (8 datasets), BM25 scored 43.42, monoT5 220M 49.07, and gpt-4 53.68 (`survey-3-deep-reading.md`). A small cross-encoder on device is not equivalent to server gpt-4 class.
3. **Initial indexing cost is high.** On Snapdragon X Elite NPU (45 TOPS), the tables appear to show about 15 chunks/s for a 300M embedding model (arXiv 2606.11257, transcribed from scattered tables). At that rate one million chunks take about 18 hours (rough). A 22.7M model (MiniLM-v2) taking 0.45–5 ms per sentence on a phone NPU takes 8–80 minutes for a million sentences (rough, estimated profile). **A smaller model cuts initial cost and quality.**
4. **Battery and heat**: sustained phone power is 5–7 W (`survey-3-devices.md`), so long deep reading leads to throttling (rough).
5. **Accuracy responsibility**: our architecture attempts to avoid fabricated summaries by attaching the location in the original, but its value needs experimental demonstration.
6. **Setup and usability**: users must set interests and depth. Services require one query.
7. **Our winning area is narrow (my reading)**: queries stay on device, no usage limits, user criteria. The premise that **more computation finds more** is weak along the depth axis in `survey-3-deep-reading.md`.

## 7. Not found

- Google AI Overviews subqueries and documents per query, daily query volume.
- Documents read per deep-research query and exact current limits.
- On-device Apple Intelligence model size, Gemini Nano AICore feature scope, Click to Do.
- Limits of Reddit Answers and DC Inside search.
- Current Lemmy search implementation (only an old developer post).
