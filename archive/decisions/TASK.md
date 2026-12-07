I am giving you a large project. This is the second attempt. Complete it nonstop without asking me to choose or decide along the way. Time is limited: plan the project, write a roadmap, and carry it out within 12 hours. The orchestrator makes every decision, including opening and closing branches and choosing baseline devices and pass lines, and records them in `DECISIONS.md`. You may choose any basis that is convincing and compelling.

Plan, actually design, and verify a community that uses personal computing power to discover information, together with an Advanced Hardware accelerator semiconductor design that accomplishes this on a handheld device. The title is On-Device Semantic Search Accelerator for a Server-Blind Community.

We have background knowledge of Domain Specific Accelerators. Today's chips do more than one job. A processor may contain accelerators for diverse roles, including CPUs, GPUs, NPUs, communication modules, and cryptographic processors. Do not fixate on one: you may plan an SoC with several accelerators. ML and cryptography are both acceptable.

## Motivation

Today we see information selected by others. Search engines show results only in an order permitted and recommended by their operators. AI summaries now appear above search results, but an operator that must spend computation on billions of questions every day gives everyone the same shallow treatment. Ask AI to find material and it finds only what I know how to ask for. Deeper research is paid or limited in frequency. Many people want it, but computation is expensive, so it cannot be given to everyone.

We want to address this with **a different kind of search**, not just faster search. My device digs deeply into original sources against my own criteria. Just as better GPUs make game graphics more detailed, more computing power extracts more depth and breadth from the same information. I decide the depth and character of discovery. Let us call this **information resolution**.

In the previous attempt we fixated on anonymity and skipped this simple path. Just as one puts an expensive GPU into a device to play games and an NPU into it to run AI, we can make an SoC for information discovery.

## What to take from the previous attempt (read before starting)

Continue this repository; this is not a blank slate. First read `DECISIONS.md` (67 branch points and decisions), `report/attempt2-private-search-report.md` (the sober judgment of the first attempt), and the `INTENT.md` files under `ideas/`. The same topic failed three times for the same reasons:

- The operations we wanted to accelerate disappeared because of the protocol (fetching everything, connection limits, prepared state).
- We built the chip before measuring the baseline.
- The target was a handheld device, but we compared it with a laptop.
- We set pass lines with broken instruments: cheap retrieval was at the ceiling from the outset, and the next time both methods were at the floor.

There is already a first estimate for this topic. On one public dataset (SciFact), when selecting only five items for each encounter in which answers were rare, a model that reads two items together found 1.70 times as many answers as cheap vector search (63 versus 37; equal or more in 48 of 50 encounters; measured). On another dataset (ArguAna), both methods found only one of 150 and could not be distinguished. This missed the pass line written beforehand (both datasets). Thus **“deeper reading finds more” held on only one dataset, and the model adds value only when it knows the relationship.** Start this assignment by rebuilding that result. Deeply reading one pair on a laptop processor took 21–45 ms (measured).

Copy what the previous attempt built into a new branch if needed: a bit-exact RTL pipeline, synthesis scripts, gates, and neighborhood simulation.

## Principles

Principle 1: The sources to discover are posts in a community with no operator. Google's index belongs to Google, but this community's posts are on participants' devices. The community supplies raw material and a communication structure, not a discovery feature. Each device decides what to find and how. This must follow from the structure, not someone else's rules. This time, however, do not spend much time on the community protocol. The simplest approach suffices: posts spread between devices and each device stores them. Discovery is the center of this assignment.

Principle 2: This is central to the assignment. Do not assume everyone uses a device with the same specifications. A better accelerator gives higher information resolution. Basic reading and writing must not require an accelerator, and better hardware must not give anyone a greater voice. It only lets them extract more value from the same information.

Do not ask whether the chip has a reason to exist in terms of “can existing devices do this?” The fact that a desktop graphics card can do it is evidence for the target specification, not a refutation. Games can be played on gaming computers, yet Nintendo devices are made; nobody objects to powerful dedicated silicon in a tablet. **Choose a target device in the handheld class (a tablet or smartphone), state numerically the depth of discovery users expect within its power and size, and design a chip that achieves it.** Compare against a general-purpose processor and an NPU currently in the same class. Specialize any specification that is particularly necessary for discovery.

Principle 3: Anonymity is not a goal of this assignment. Preserve one accompanying property, however: what I search for, what I read, and my criteria never leave my device. This follows from performing discovery on-device. This is the “Server-Blind” in the title. Do not use optimizations that break it, such as outsourcing discovery to someone else's device or a server.

## Project conditions

Condition 1: You may assemble and adapt ideas from academic papers and open-source repositories to create derivative work. Briefly summarize what each influential source covers, and clearly organize the chain of ideas and judgments drawn from it in `report/`. In particular, investigate search reranking and deep reading (cross-encoders, late interaction, and reading with small language models), the actual throughput and power of handheld NPUs, prior accelerator research on vector search and reranking, and search near storage.

Condition 2: You have permission to use Apporto. ECEE CAD Desktop has Design Compiler 2023.12, PrimeTime, and VCS, with FreePDK45 and ASAP7 processes (confirmed in the previous attempt). Locally, synthesis scripts run with Yosys in WSL. Last time, commercial tools could not synthesize memory expressed as standard arrays within 30 minutes. This time, decide before design how to account for memory, for example by estimating from published macro numbers and labeling them. SystemVerilog is recommended for RTL and Python for everything else. External libraries may be used for neural model experiments.

Condition 3: Divide work among Paseo side sessions. `opus-5-5-worker` handles implementation, experiments, and the browser; a Sol session handles code review and golden models; a research session handles research. Consult Astra only when uncertain or stuck. **No session creates subagents.** The orchestrator neither writes nor reads code, and handles only judgment, planning, and assignment. Someone other than the author reviews every change; last time review caught a chip that did not run in the specified configuration and an energy equation biased in the chip's favor. Follow the project working rules. Do not create many documents; make the deliverables themselves the specifications, keeping them flat and easy to trace to intent.

Condition 4: Append each idea branch point and decision to `DECISIONS.md` in one to four lines. This supplies the evidence for judging the project's success or failure after the presentation is complete.

Condition 5: **Keep the order: measurement before the chip.**

1. Reestablish the first gate within the first two hours: “Given equal review time, does deeper reading find more things worth a person's attention?” Check the instrument first. Confirm that the data and setup do not put cheap retrieval at the ceiling or all methods at the floor, then write the pass line. Use at least two datasets and two kinds of relationship. If it does not pass, say so and spend the remaining time mapping where cheap retrieval is sufficient.
2. Measure the workload in parts: which of embedding, index scanning, deep reading of pairs, and reading with a language model consumes time and power, and what is lacking on devices of the same class. This defines the chip specification.
3. Then design the chip: golden model, bit-exact RTL, synthesis.

Write pass lines before measurement and do not change them. If a result falls short, say so.

Condition 6: Simulate discovery using the designed chip. Use three source sizes (1,000, 100,000, and 1,000,000 documents) and at least three device configurations (no accelerator, an NPU of the same class, and low and high specifications of the designed chip). Show how information resolution changes for the user under the same power budget and wait. For communities of 2, 8, and 1,024 users, simply show how the source material accumulates. Do not omit cells unfavorable to the chip.

Condition 7: If a session stops because of a usage limit, wait until it clears and resume from where it stopped. Transfer work that can be moved to another session. If Apporto login is needed, stop at the login screen and notify me; I will log in. Continue locally available work in the meantime.

Condition 8: Put deliverables in `report/`. Preserve the first attempt's report and presentation with the prefix `attempt2-`, and write new ones for this attempt. Put the demo in the branch's folder and make it run with a one-line command.

If you have created an accelerator within an SoC and its use, you should make a compelling case for why this project is valuable research that could replace other approaches with the same purpose. Make an understandable demo, report, and presentation.

## Evaluation criteria for the finished deliverables

1. How did you approach the problem initially? What did you take from the previous three failures, and what did you discard? What sources, papers and open-source repositories, did you consult?
2. Briefly compare and contrast discovery with everyday Google search, AI summaries above search results, asking AI to find material, and search and recommendations on DC Inside and Reddit. Summarize the actual user experience. What distinguishes this approach? What is worse?
3. In the context of discovery, what workload does each accelerator handle? What is the fundamental character of each workload, and what field does it belong to at a high level?
4. What are each accelerator's advantages and areas for improvement? If improved, exactly which metrics or specifications rise or change? How would the user's information resolution change?
5. Existing approaches aim at the same purpose: on-device AI (phone and PC NPU capabilities and local language models), search-service AI summaries and deep research, and decentralized communities (whose search is weak or relies on an operator's index). What are their problems, and which gaps can discovery-specific hardware fill? What can it not fill? Explain clearly and convincingly.
6. Make a convincing case for this accelerator instead of processors and NPUs already available in the same class. Show metrics obtained through measurements or experiments. Against a same-class general-purpose processor, it is preferable to consider a difference of at least 5–10 times. Against a same-class NPU, show discovery workload throughput per watt or information resolution at the same power and wait. Make the case that the accelerator handles the workload because of its specialization, not merely higher specifications. Match the boundaries of both sides, including what is included and excluded. If you cannot show a difference, say so.
7. Give a rough assessment of the semiconductor's product potential. What device would it enter, and in what form?

The following questions concern the title:

8. The broader scope is a Server-Blind Community. Why focus on an On-Device Semantic Search Accelerator? How does the answer differ from the answer to the same question in the previous attempt?
9. What is the demand for an On-Device Semantic Search Accelerator? In what environments is it useless, and where does it shine relative to other chips in the same class?

Completing the project alone does not make it valuable. Judge it soberly by the metrics and results. Is there anything you would change or improve about the idea? If the idea changes, what assumption changes? What would you do first in a fourth attempt?
