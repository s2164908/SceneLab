# SceneLab project history: Stage 1 to Stage 3

> **Project history.** This page is kept as it stood on 19 November 2026, before the current verification study became the project's focus. For the current project, read the [overview](../../README.md).

**AI agents that build, test, and improve scenes for robot simulation.**

**Research prototype** · **Stage 3 closed · paper in preparation** · [Visual guide](VISUAL_GUIDE.md) · [Read the current status](PROJECT_STATUS.md)

SceneLab is a research prototype that builds, runs, checks, and improves Unity robot scenes from a natural-language prompt.

## Why this matters

A scene can look convincing and still fail once it runs. A robot may hit a wall, stop before its goal, or move through a doorway that looked wide enough in a still image. A light may no longer illuminate the right place when the scene changes.

SceneLab treats a scene as a claim that must be tested. AI agents propose plans and repairs, while deterministic code runs the scene, measures what happened, and decides whether hard requirements pass.

![The five-stage SceneLab loop: describe, build, run and observe, critique and repair, then replay and verify.](assets/loop.svg)

## See the work

The images below are real Unity captures, not concept art.

![Three real Unity scenes: a robot in a pipe, an apartment, and an outdoor street yard.](assets/scene-gallery.jpg)

*Left to right: the completed pipe benchmark, the apartment development scene, and the street-yard development scene.*

The indoor and outdoor environments were built for Stage 3 studies that were later retired. Both were exercised through engine-based validation, but no study ran in them, so there is no study result to report.

### Better evidence changes what the system can see

The capture below shows a camera correction made while the apartment environment was being validated. The left pane captured almost none of the room needed to judge the robot. The corrected view on the right gives the review and verification steps useful visual evidence.

![Before and after real Unity camera views. The before view shows an empty floor area; the after view shows the room and furniture needed to assess the scene.](assets/camera-comparison.jpg)

*From an almost unusable framing to a useful evidence view. Robot visibility is evaluated separately. This was an engineering correction, not an AI model repair.*

## What we have shown

| Evidence | What it means |
|---|---|
| In a controlled engineering comparison on the pipe benchmark, **0/6** hard-failing cases reached the target without execution feedback, while **6/6** did with it. | Seeing what the running scene actually does can change the repair outcome. This was a narrowly scoped check that the loop works, not a measure of how often it works. |
| By the end of Stage 2, real geometry and motion defects had been repaired and accepted under the project's frozen visual gate, with recorded execution evidence. | The prototype can complete the repair-and-verification loop on real engine output. The visual gate was calibrated against two AI-agent raters, not people. |

These results come from a small family of carefully controlled benchmarks. They are **not a general success rate**, a statistical result, or evidence that SceneLab works for arbitrary scenes.

## Where the project is now

| Stage | State | Outcome |
|---|---|---|
| Stage 1 | Complete · 7 October 2026 | End-to-end scene generation, execution, critique, repair, ranking, and replay on a real Unity worker |
| Stage 2 | Complete · 15 October 2026 | A frozen visual assessment rule, accepted real repairs, a reproducible release, and engineering comparisons |
| Stage 3 | Closed · 1 November 2026 | The planned agent-organisation studies were retired on 27 October before any ran. A physical interaction and safety benchmark replaced them; it ran in full, missed its all-pass target, and closed with a report of the failures that blocked it |
| Verification study | Active | Testing how far a passing result can be trusted. A conference paper is in preparation; its results stay private until peer review is complete |

Stage 3 set out to ask a specific question: **why should several cooperating AI agents outperform one capable agent at building valid robot scenes?** Those studies were retired before they ran, so the question is still open. Nothing here shows that several agents are better than one, or that they are not.

At the 19 November snapshot, the work has narrowed to an earlier question: when a generated scene passes its checks, how far can that pass be trusted? The project is testing its own verification rather than assuming it is right. No result from this work is public yet.

[Read the full status, evidence boundaries, and next milestone](PROJECT_STATUS.md).

## Important limits

- **Focused scope:** the completed prototype was built around one robot-in-pipe family. Later work added other environments and a physical interaction and safety benchmark, but those results are not public.
- **Not human-calibrated:** the completed visual gate was evaluated against AI-agent raters rather than people. Its results must always carry that label.
- **Simplified simulation:** robots follow controlled paths in Unity. This is not a physical robot, a full dynamics stack, or a validated sim-to-real system.
- **Screen, not guarantee:** three perturbed replays are designed to catch fragile results. They do not establish long-term reliability or generalisation.

[See the FAQ for clearer definitions and common misconceptions](FAQ.md).

## Start here

### I want the big picture

Read [How SceneLab works](HOW_IT_WORKS.md) for a plain-language tour of the loop.

### I want to see how the parts fit

Open the [visual guide](VISUAL_GUIDE.md) for an explorable system map, the evidence workflow, and the original Stage 3 study design, which has since been retired.

### I am joining the team

Start with the [ten-minute team guide](NEW_TEAM_GUIDE.md). It explains what to read, how access works, and which questions to ask first.

### I found something unclear

Use [GitHub Issues](https://github.com/s2164908/SceneLab/issues) to ask a question or suggest a correction. Do not include confidential project material, credentials, or personal information.

Project guides and original diagrams are available under [CC BY 4.0](../../LICENSE). Screenshots and third-party assets have separate credit and reuse terms in [Asset credits](../../ASSET_CREDITS.md).
