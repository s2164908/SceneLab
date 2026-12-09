# New team member guide

> **Project history.** This page is kept as it stood on 19 November 2026, before the current verification study became the project's focus. For the current project, read the [overview](../../README.md).

[History home](README.md) · [How it works](HOW_IT_WORKS.md) · [Visual guide](VISUAL_GUIDE.md) · [Project status](PROJECT_STATUS.md) · [FAQ](FAQ.md)

This guide gives you enough context to join a SceneLab conversation without first reading the implementation.

## Your first ten minutes

| Time | Read or do this | Why |
|---|---|---|
| 3 minutes | [Project overview](README.md) and [visual guide](VISUAL_GUIDE.md) | Understand the problem, how the parts fit, and the current evidence |
| 3 minutes | [How SceneLab works](HOW_IT_WORKS.md) | Learn what the agents propose and what code verifies |
| 2 minutes | [Project status](PROJECT_STATUS.md) | Separate completed work from active research |
| 2 minutes | [FAQ](FAQ.md) | Avoid common misunderstandings about validity, AI judgement, and scope |
| 1 minute | Write down three questions | Bring uncertainty into the open rather than assuming a claim is broader than its evidence |

## The mental model

Think of SceneLab as a **structured proposal pipeline with verification built in**:

1. An agent proposes a bounded scene blueprint.
2. Code validates the blueprint and builds it in Unity.
3. The scene runs and produces tests, measurements, and images.
4. Agents interpret that evidence and propose repairs.
5. New candidates run again, and only verified evidence can support acceptance.

The system is interesting because AI helps with ambiguity and interpretation while reproducible code remains responsible for hard constraints.

## Public and private information

| Public repository | Private implementation repository |
|---|---|
| Plain-language project story | Source code and Unity project |
| Approved real screenshots | Raw evidence and experiment logs |
| Current milestone summary | Working plans, task records, and design decisions |
| Beginner glossary and FAQ | Credentials, paths, and unpublished results |
| Issues for questions and corrections | Active engineering and research work |

The public repository is a curated explanation. It is not a mirror of the private repository.

## Getting access

The implementation repository is invitation-only. Ask the project lead or the person who invited you to add your GitHub account. Do not post access requests containing personal or account information in a public issue.

Once you have access, start with the private repository's contributor and status guidance before changing files. The public and private repositories have different review and evidence rules.

## Vocabulary

| Term | Plain meaning |
|---|---|
| Prompt | The natural-language request for a scene |
| SceneSpec | A bounded, machine-readable scene blueprint |
| Candidate | One proposed version of a scene |
| Episode | A timed Unity execution of the scene |
| Evidence | Tests, measurements, logs, and captured frames from an execution |
| Hard gate | A requirement that deterministic code checks and a model cannot overrule |
| Visual gate | A frozen rule for judging visual evidence; the Stage 2 version was calibrated against AI-agent raters |
| Replay | A repeat of a candidate under a slightly changed episode seed |
| Acceptance | A result that satisfies the required evidence and verification rules |
| Stage | A major project phase with its own goals and exit criteria |

## Good first questions

- Which stage or study is the current priority?
- Is the statement I am reading a verified result, a descriptive observation, or a hypothesis?
- What exactly does the evidence cover, and what does it exclude?
- Which decisions belong to code, which belong to model agents, and which belong to people?
- Is this result frozen, provisional, or from a superseded run?
- What is the smallest useful contribution in my role?

## A caution about project language

SceneLab uses “valid” in a narrow, benchmark-specific way. Do not translate a passing demo into “works everywhere,” “reliable,” or “autonomous.” When discussing results, keep the scene family, sample size, calibration status, and evidence type attached.

If a public page is unclear or seems out of date, use GitHub Issues to ask or suggest a correction.
