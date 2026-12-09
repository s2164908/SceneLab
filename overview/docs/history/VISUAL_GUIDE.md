# SceneLab visual guide

> **Project history.** This page is kept as it stood on 19 November 2026, before the current verification study became the project's focus. For the current project, read the [overview](../../README.md).

[History home](README.md) · [How it works](HOW_IT_WORKS.md) · [Project status](PROJECT_STATUS.md) · [New team guide](NEW_TEAM_GUIDE.md) · [FAQ](FAQ.md)

These three diagrams answer different questions. Start with the system map for the vocabulary and responsibilities, read the workflow to see how one scene attempt moves through them, then open the Stage 3 view to understand what the active study is comparing.

The interactive versions support theme switching, semantic search, and route tracing. The images below are static light-theme previews, so all essential meaning remains visible when JavaScript is unavailable.

The interactive diagrams are not published on a website. To open one, sign in to GitHub, follow its link below to the file page in this private repository, choose **Download raw file**, and open the downloaded `.html` file in a web browser.

## 1. The system at a glance

People set the task and govern public claims. AI agents propose scenes and repairs. SceneLab code builds, observes, and verifies what actually happened. Evidence, rather than model confidence, determines the recorded outcome.

![SceneLab system map. People frame the task; AI agents propose a bounded scene blueprint; deterministic code builds and records a Unity run; a verifier checks evidence and can send failed findings back to an AI critic.](diagrams/previews/system-map.svg)

[Open the interactive system map](diagrams/system-map.html)

## 2. From request to trusted evidence

A natural-language request becomes a bounded scene blueprint. Code checks and builds that blueprint in Unity, then records tests, measurements, and images. AI critics can propose a repair when evidence fails a requirement. The selected candidate must pass the same checks and three perturbed replays before it can be accepted.

![Evidence workflow. A request is framed, drafted as a scene blueprint, validated, built, run, and observed. Hard checks select a candidate for three replays; failures can produce a bounded repair or a rejected result with diagnostics.](diagrams/previews/evidence-loop.svg)

[Open the interactive evidence workflow](diagrams/evidence-loop.html)

## 3. What Stage 3 set out to test

This diagram shows the original Stage 3 study design, which was retired on 27 October 2026 before any study ran. It is kept as a record of the question. The design separated two explanations for why several AI agents might help: whether evidence over time matters, and whether separating work into different agent contexts matters. It would have compared them on the same indoor and outdoor benchmark families under shared acceptance rules.

![Stage 3 research design. Two questions compare plan-time evidence with observation over time, and separate agent contexts with one structured context. Both use the shared apartment and street-yard benchmarks, code checks, and three perturbed replays.](diagrams/previews/stage3-design.svg)

[Open the interactive Stage 3 design](diagrams/stage3-design.html)

## Reading the evidence boundary

The completed Stage 1 and Stage 2 prototype demonstrated this loop on a narrow robot-in-pipe benchmark. Stage 3 exercised both new environments through Unity validation, but its planned studies were retired before they ran. It produced no causal result.

The diagrams do not claim that:

- several agents are better than one;
- SceneLab works for arbitrary scenes;
- three replays establish long-term reliability;
- the Unity simulation predicts physical-robot behaviour; or
- AI-agent visual ratings match human judgement.

Read [Project status](PROJECT_STATUS.md) and the [FAQ](FAQ.md) before quoting a result. The original quick-read diagrams remain available in [How SceneLab works](HOW_IT_WORKS.md).
