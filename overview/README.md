# SceneLab

**When an AI writes a robot simulation scene and the scene passes its checks, how far can that pass be trusted?**

**Research prototype** · **Verification study** · [Visual guide](docs/VISUAL_GUIDE.md) · [Case studies](docs/CASES.md) · [Project status](docs/PROJECT_STATUS.md) · [Project history (Stage 1–3)](docs/history/README.md)

SceneLab builds robot simulation scenes for construction-site safety tasks. A language model writes a description of the scene; ordinary code builds it in the Unity game engine, runs it, and checks the result. This project tests those checks.

## What this project asks

A scene can look right and still be wrong. A laydown table can be built as an 8 cm platform. A vehicle can start off the lane it was meant to drive in. If such a scene passes its checks, every test run in it gives false assurance about the robot behaviour it was meant to test. The check that accepts a scene is a **test oracle**, and this project tests it.

The study tests one scene checker, not the model that writes the scenes. It asks three research questions (RQs):

| Question | In plain words |
|---|---|
| **RQ1 Seeded faults** | Which faults, seeded into scenes on purpose, does the checker detect, and at which layer: before the engine runs, or from the engine's evidence? |
| **RQ2 Observed faults** | Why did faults that occurred in scenes the model generated pass the checker? |
| **RQ3 Rebuild stability** | Does the verdict on a scene stay the same when the scene is rebuilt? |

## How the work is set up

- **The language model edits only a specification.** It edits a typed, code-free scene description from a template, never code. A fixed grammar rejects requests the system cannot build.
- **Pre-engine checks come first.** They test the goal and the specification before anything is built, and reject scenes that break the goal's obligations.
- **Rule-based code builds and runs the scene.** It builds the scene in Unity inside a prebuilt site shell, runs it with scripted controllers, and records engine evidence: positions over time, contacts, and what was built.
- **The checker decides.** It recomputes every verdict from the engine evidence, never from the model's own reports.
- **We test the checker three ways.** We seed known faults into scenes, classify the faults in the scenes the model actually generated (a census), and rebuild accepted scenes.
- **We registered before running.** The seeded-fault and rebuild plans were written down with SHA-256 digests (file fingerprints) before the runs they govern. Two analyses were added afterwards, and are labelled as such.

[Read how it works, step by step](docs/HOW_IT_WORKS.md).

## What we found so far

These statements follow the paper draft of 26 November 2026. Counts are left out until the paper is published. All results are from simulation and are descriptive.

| Question | Result |
|---|---|
| RQ1 | Most seeded faults were caught by the pre-engine checks, before the engine ran. Every seeded scene fault that reached the engine was failed, but often through a check that does not target the fault, and none of the faults that move a vehicle off the carriageway was matched. |
| RQ2 | Two kinds of fault in generated scenes were not caught: vehicles the model started off the carriageway, and laydown tables inherited from a template as 8 cm platforms. The checker has no predicate for either, so it misses both by construction, and the overall mutation score did not show it. |
| RQ3 | Before a fix that writes the scene file's objects in a fixed order, some accepted humanoid scenes changed verdict when rebuilt. After the fix, none did on this machine and runtime. |

These are results from one system, one generation model, and a small set of site and benchmark tasks. They are **not** accident rates, a general success rate, or evidence about real robots.

To see what these results look like in single runs, from the task wording to the verdict, read the [case studies](docs/CASES.md).

## Where the project is now

| Milestone | State |
|---|---|
| Stages 1 to 3 | Closed. See the [project history](docs/history/README.md) |
| Experiments for the verification study | Complete |
| Added analyses (detection layers, census) | Complete |
| Authors' check of sampled census runs | Complete |
| Paper | Being completed |

[Read the full status and evidence boundaries](docs/PROJECT_STATUS.md).

## Important limits

- **Simulation only.** Nothing here transfers directly to real robots or real sites.
- **One system.** One checker, one generation model, and a small set of tasks.
- **No perception.** The controllers read declared hazard geometry or ray hits labelled from ground truth. They do not see.
- **Prefabricated shells.** The model places things inside site shells that were built by hand; it does not design whole sites.
- **Partly post hoc.** The split by detection layer and the census were added after the registered analyses.
- **Only the authors' own check.** One author checked a sample of the census runs on fixed questions, and the answers agreed with the rules. That was one rater, not an independent expert, and not blind to the hypotheses. No independent expert adjudicated any run.

[See the FAQ for definitions and common misconceptions](docs/FAQ.md).

## Start here

### I want the big picture

Read [How SceneLab works](docs/HOW_IT_WORKS.md).

### I want to see how the parts fit

Open the [visual guide](docs/VISUAL_GUIDE.md) for the project structure, the verification pipeline, and the study design.

Collaborators can open the interactive diagrams in a browser from the link in the pinned [live preview issue](https://github.com/s2164908/SceneLab/issues).

### I want to see real examples

The [case studies](docs/CASES.md) follow three runs from the task wording to the verdict, and describe two further situations.

### I am joining the team

Start with the [new team guide](docs/NEW_TEAM_GUIDE.md).

### I want the earlier work

The [project history](docs/history/README.md) keeps the Stage 1 to Stage 3 pages and diagrams as they stood on 19 November 2026.

### I found something unclear

Use [GitHub Issues](https://github.com/s2164908/SceneLab/issues) to ask a question or suggest a correction. Do not include confidential project material, credentials, or personal information.

Project guides and original diagrams are available under [CC BY 4.0](LICENSE). Screenshots and third-party assets have separate credit and reuse terms in [Asset credits](ASSET_CREDITS.md).
