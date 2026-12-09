# Frequently asked questions

> **Project history.** This page is kept as it stood on 19 November 2026, before the current verification study became the project's focus. For the current project, read the [overview](../../README.md).

[History home](README.md) · [How it works](HOW_IT_WORKS.md) · [Visual guide](VISUAL_GUIDE.md) · [Project status](PROJECT_STATUS.md) · [New team guide](NEW_TEAM_GUIDE.md)

## Is SceneLab a product?

No. It is a research prototype. The public pages describe the work so that stakeholders and new team members can follow it; they are not a product offer or deployment guide.

## Does SceneLab generate any Unity scene I ask for?

No. The completed prototype focuses on bounded benchmark families. SceneLab validates a structured blueprint and uses an owned builder rather than accepting arbitrary model-written scene code. Stage 3 added new environments, but it did not establish general-purpose scene generation.

## Are the images real?

Yes. The images on the public pages come from Unity captures produced by project runs. They are not concept art. Screenshots are still only part of the evidence; tests, measurements, telemetry, and run records are also required.

## Does an AI model decide whether a scene passes?

Not for hard requirements. AI agents interpret prompts, critique evidence, and propose repairs. Deterministic code checks schema limits, tests, geometry, motion, and other hard constraints. A visual assessment rule can contribute to acceptance, but a model explanation cannot override a failed hard check.

## Has the visual judgement been tested against people?

Not yet. The completed Stage 2 visual gate was calibrated against two independent AI-agent raters, not human raters. Public evidence must retain that limitation. Stage 3 work includes attention to human rating where resources allow, but humans have not yet closed this gap.

## What does “replay” mean?

A replay runs a candidate again in a slightly perturbed episode, such as a small change in starting position or lighting. This checks whether a result depends on one lucky setup. The prototype uses three such episodes as a screening check, not a guarantee of reliability.

## Does a successful demo prove that SceneLab is reliable?

No. A demonstration can show that a mechanism works under specified conditions. Reliability requires a representative sample, repeated independent runs, calibrated judgements, and a defined scope. The public status page labels the evidence boundaries.

## Why was Stage 3 about multiple agents?

Several AI agents can divide planning, critique, and repair into separate contexts. That may help, but it may also add cost and coordination failures. Stage 3 planned to compare evidence over time and separate agent contexts against matched alternatives, including a structured single-agent condition. Those studies were retired on 27 October 2026 before they ran, so the question is still open.

## Does SceneLab control a physical robot?

No. The robots are simulated in Unity with controlled motion. The project does not claim validated sim-to-real transfer.

## Can I reuse the project documentation?

Yes. The README, project guides, and original diagrams are licensed under [CC BY 4.0](../../LICENSE), with attribution. Screenshots and third-party assets are excluded because they have separate terms; see [Asset credits](../../ASSET_CREDITS.md).

## Can I see the source code?

The implementation repository is invitation-only. New team members should ask the project lead who invited them. Public readers can follow the project through these pages and ask questions in GitHub Issues without access to the implementation.

## How can I ask a question or suggest a correction?

Use [GitHub Issues](https://github.com/s2164908/SceneLab/issues). Include the page and section you are asking about. Do not include credentials, personal information, confidential plans, or raw experiment data.
