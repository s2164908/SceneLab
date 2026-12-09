# Project status

> **Project history.** This page is kept as it stood on 19 November 2026, before the current verification study became the project's focus. For the current project, read the [overview](../../README.md).

[History home](README.md) · [How it works](HOW_IT_WORKS.md) · [Visual guide](VISUAL_GUIDE.md) · [New team guide](NEW_TEAM_GUIDE.md) · [FAQ](FAQ.md)

- **Last reviewed:** 19 November 2026
- **Private source snapshot:** 19 November 2026

This page is a plain-language snapshot of a fast-moving research project. It is reviewed at major project gates, not after every internal change.

## In one sentence

The Stage 1 and Stage 2 prototype demonstrated a working build, execute, critique, repair, and verification loop on a narrow robot benchmark. Stage 3 closed on 1 November 2026 with a physical interaction and safety benchmark in place of its planned agent-organisation studies. Current work tests how far a passing result can be trusted and is being written up for peer review.

## Milestones

| Milestone | State | What was completed |
|---|---|---|
| Stage 1 | Complete · 7 October 2026 | The full loop ran on a real Unity worker with live model calls and one robot-in-pipe benchmark family |
| Stage 2 | Complete · 15 October 2026 | The visual assessment rule was frozen, real repairs were accepted, evidence bundles could be verified, and engineering comparisons ran |
| Held-out prototype pilot | Complete · 21 October 2026 | A planned 180-run pilot of earlier prototype conditions finished; its descriptive report does not establish statistical significance |
| Stage 3 studies | Retired · 27 October 2026 | The planned comparisons of evidence timing and agent organisation, and their preregistrations, were withdrawn before any study ran. No result exists for those questions |
| Stage 3 benchmark | Closed · 1 November 2026 | A physical interaction and safety benchmark ran in full on real Unity. It did not meet its all-pass target, and the stage closed with a report of the failures that blocked it |
| Verification study | Active | Testing how far a passing result can be trusted; a conference paper is in preparation |

A conference paper based on this work is in preparation. Its venue, dates, and results are not published here until peer review is complete.

## Latest progress

Three things have changed since the previous public snapshot on 26 October.

1. **The planned Stage 3 studies were retired on 27 October.** They would have compared evidence timing and agent organisation in the apartment and the street yard. They were withdrawn, with their preregistrations, before any study ran.
2. **Stage 3 closed on 1 November.** Its one remaining deliverable was a physical interaction and safety benchmark. The benchmark ran in full on real Unity and did not meet its all-pass target. The stage closed with a report of the failures that blocked it.
3. **Work since then has narrowed to verification.** The question is how far a scene's pass can be trusted. The project is testing its own checks instead of assuming they are right. This work is being written up as a conference paper.

None of this is a public experimental result. Outcomes will be summarised here after peer review.

## What has been demonstrated

### Execution feedback changed engineering outcomes

In a controlled six-case engineering comparison within the completed pipe benchmark:

- **0 of 6** hard-failing cases reached the target without execution feedback;
- **6 of 6** reached it when the repair loop could use execution feedback.

This was an engineering check that the feedback path functions. It was not a random sample, a general success rate, or a test across scene families.

### Real repairs passed the frozen acceptance rule

Real geometry and motion defects were repaired and accepted under the Stage 2 visual gate. Each accepted result retained recorded execution evidence and was replayed in perturbed episodes.

The visual gate was calibrated against two independent AI-agent raters. **No person has calibrated that gate**, so public results must remain labelled as AI-agent-calibrated.

### A larger pilot completed, but remains descriptive

The 180-run held-out pilot of earlier prototype conditions completed on 21 October 2026. It covers ten prompts in one benchmark family and three seeds. The report is descriptive and includes model-version changes during the campaign; it does not support a general claim about which agent condition is better.

## What Stage 3 set out to investigate

Stage 3 was planned around two linked questions:

1. Does checking evidence over time improve scene validity compared with checking the scene only at planning time?
2. With the same tools, evidence, workflow, and budget, does separating work into multiple agent contexts improve results compared with one capable agent?

The studies would have used an indoor apartment and an outdoor street yard, with a wheeled robot and a kinematic humanoid avatar.

**Current boundary:** these studies were retired on 27 October 2026 before they ran. There is no result for either question, in either direction. The public site does not quote provisional experiment numbers as findings.

## What is not established

- That SceneLab generalises to arbitrary scenes or prompts.
- That several agents are better than one agent on this task.
- That a scene which passes SceneLab's checks is correct in every respect.
- That AI-agent visual ratings match human judgement.
- That the simulation predicts physical-robot behaviour.
- That three replay episodes establish long-term reliability.
- That any result has statistical significance outside the preregistered analysis it belongs to.

## Maintenance rule

At each major internal gate, the project owner or delegate checks this page against the private status record. They update:

- the visible review date;
- the private source snapshot revision;
- completed milestones;
- whether any Stage 3 result is now public;
- any limitation that changes the meaning of a claim.

The public repository never promises more than the verified internal record. Provisional experiments, raw evidence, internal task identifiers, credentials, and unpublished paper material stay private.
