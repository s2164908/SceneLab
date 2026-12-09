# New team member guide

[Home](../README.md) · [How it works](HOW_IT_WORKS.md) · [Visual guide](VISUAL_GUIDE.md) · [Project status](PROJECT_STATUS.md) · [FAQ](FAQ.md)

This guide gives you enough context to join a conversation about the verification study without first reading the code.

## Your first ten minutes

| Time | Read or do this | Why |
|---|---|---|
| 3 minutes | [Project overview](../README.md) and [visual guide](VISUAL_GUIDE.md) | Understand the question, how the parts fit, and the current results |
| 3 minutes | [How SceneLab works](HOW_IT_WORKS.md) | Learn what the model writes, what code does, and how the checker is tested |
| 2 minutes | [Project status](PROJECT_STATUS.md) | Separate finished work from what is still open |
| 2 minutes | [FAQ](FAQ.md) | Avoid common misreadings of mutants, matched detections, and rebuilds |
| 1 minute | Write down three questions | Bring uncertainty into the open rather than assuming a claim is broader than its evidence |

## The mental model

Think of the study as **testing the tester**:

1. A language model edits a scene specification.
2. Pre-engine checks reject specifications that break the grammar, the schema, or the goal's obligations.
3. Code builds and runs the scene in Unity and records evidence.
4. The checker decides from that evidence whether the scene passes.
5. The study then tests the checker: seeded faults, a census of the scenes the model actually generated, and rebuilds of accepted scenes.
6. Every number in the paper is computed from imported data by one command.

The interesting part is step 5. A checker that is never tested gives a pass that nobody can weigh.

## How the project is organised

The [project structure diagram](VISUAL_GUIDE.md#1-how-the-project-is-organised) shows this in one picture.

| Part | What it holds |
|---|---|
| Runtime repository | The Unity project, the builder, the executor, and the checker |
| Paper repository | The analysis code, imported data, the paper, and the supplement, with material for registered parts that the paper does not report |
| Overview repository | These pages |
| Cold disk | Run evidence and registration files. Treat it as read-only |
| Data disk | Earlier archives and runs the analysis still reads |
| System disk | Clones, worktrees, and Unity caches |
| Working disk | Scratch space that can be rebuilt at any time |

During the project all three repositories were private. In December 2026 they were combined into this public repository.

## Where numbers come from

Every number in the paper is computed by `make_all` in the paper repository. It reads imported data, whose files each have a SHA-256 entry in `data/MANIFEST.json`, and writes the numbers into marked blocks of the paper's single `main.tex` file.

So:

- never type a number into the paper by hand;
- if a number looks wrong, trace it back through `make_all` to the data, not around it;
- quote a number in public only once it appears in the generated paper.

## Register first, then run

Plans come before data. The seeded-fault and rebuild studies registered their operators, checks, outcomes, and tests, each file frozen with a SHA-256 digest before the runs it governs. A registered file is never edited. A change becomes a new versioned file or an entry in a deviation record.

Some analyses are added afterwards, such as the census. That is allowed, but it must be labelled as added afterwards, and conclusions that rest on it are partly post hoc.

If you find yourself wanting to change how something is counted after seeing results, that is a deviation. Write it down.

## Vocabulary

| Term | Plain meaning |
|---|---|
| Scene specification | The typed, code-free scene description the model edits from a template |
| Capability grammar | The fixed list of what the system can build; anything else is rejected |
| Pre-engine checks | Checks of the goal and the specification before anything is built |
| Site shell | A prebuilt static site model the scene is placed in |
| Carriageway | The drawn lane of the haul road, fixed in the site shell, not in the specification |
| Engine evidence | Poses of every body over time (telemetry), contact events, and a record of what was built |
| The checker | The rule-based checker under test, which recomputes each verdict from engine evidence |
| Predicate | A true-or-false condition on engine evidence that the checker evaluates |
| Control episode | A second episode that is meant to change only the hazard, with its own expected outcome |
| Failure class | A named way in which a scene, behaviour, or verdict can be wrong |
| Mutant | A scene with one fault seeded on purpose by a mutation operator |
| Equivalent mutant | A scene changed only in fields the runtime does not read; it should pass |
| Matched detection | The scene is rejected before the engine for the expected reason, or fails a check registered for its fault that its parent passed |
| Detection layer | Where a fault was matched: before the engine, on engine evidence, or not at all |
| Census | A rule-based classification of the scenes the model actually generated |
| Rebuild flip | The same stored scene getting different verdicts when built again |
| Registration | A plan written down with a SHA-256 digest before the runs it governs |
| Deviation | A recorded departure from a registered plan |
| Post hoc | Added after the data were seen, and labelled as such |

## Getting access

The repositories are invitation-only. Ask the project lead or the person who invited you to add your GitHub account. Do not post access requests containing personal or account information in a public issue.

Once you have access, read the paper repository's README, progress notes, and test instructions before changing files.

## Good first questions

- Which research question does this piece of work answer?
- Is this number generated by `make_all`, or typed somewhere by hand?
- Was this plan registered before the runs, or is it a deviation?
- Was this fault caught before the engine, by the checker on engine evidence, or not at all?
- What does the evidence cover, and what does it exclude?
- Is the statement simulated and descriptive, or does it claim more?

## A caution about project language

"Passed" means passed this checker on these tasks. Do not turn it into "safe", "correct", or "works on site". When discussing results, keep the checker, the task, the run count, and the fact that everything is simulated attached to the claim.

If a page is unclear or seems out of date, use GitHub Issues to ask or suggest a correction.
