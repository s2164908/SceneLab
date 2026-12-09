# Frequently asked questions

[Home](../README.md) · [How it works](HOW_IT_WORKS.md) · [Visual guide](VISUAL_GUIDE.md) · [Project status](PROJECT_STATUS.md) · [New team guide](NEW_TEAM_GUIDE.md)

## Is SceneLab a product?

No. It is a research prototype. These pages explain the work to readers and new team members; they are not a product offer or a deployment guide.

## Does the language model write the scene's code?

No. The model edits only a scene specification, a typed, code-free description of the scene, starting from a template. Pre-engine checks test it against a fixed capability grammar, its schema, and the obligations of the task's goal before anything is built. Rule-based code then builds the scene in Unity and runs it with scripted controllers.

## What is a mutant?

A mutant is a scene with one fault seeded on purpose by a **mutation operator**: a missing or misplaced hazard, changed physics, a floating part, or a vehicle moved off the carriageway. Because we know the fault is there, we can ask whether the checks catch it. An **equivalent mutant** changes only fields the runtime does not read, so it should pass; it tests for false alarms.

## What counts as catching a fault?

The main measure is a **matched detection**: either the pre-engine checks reject the mutant for the reason expected of its operator, or a run fails a check registered for that fault which the unmutated scene passed with the same seed. A failure on an unrelated check is counted separately: the scene failed, but not for the right reason. Each match is reported at its **detection layer**, before the engine or on engine evidence.

## Why report results by detection layer?

Because one total can hide where the catching happens. In this study most seeded faults were caught before the engine ran, and many of those that reached the engine failed only through checks that do not target the fault. A single mutation score would not show that.

## If seeded faults were mostly caught, how did real faults pass?

The two kinds of fault that the census rules look for in the scenes the model generated are kinds the checker has no predicate for: a vehicle started off the carriageway, which is not in the specification at all, and a table height inherited from a template. So the checker misses both by construction. The mutation score did not show the gap: the few seeded off-carriageway faults were outweighed by the many seeded hazard faults, and no operator seeded an unrealistic size. The paper suggests seeding faults from observed ones and reporting scores by fault class and layer.

## Why would rebuilding the same scene change the verdict?

Before the fix, rebuilds of the same specification wrote different scene files, and some accepted humanoid scenes changed verdict. The cause was traced in one of them, not the others: the order of the humanoid's joints in the scene file changed the simulated trajectory. The fix writes the objects in a fixed order. After it, no rebuilt scene changed verdict on this machine and runtime, though some vehicle scenes still gave different trajectories from identical scene files. A stable verdict is not the same as a correct one.

## Did people review the scenes?

One of the authors checked a sample of the census runs on fixed questions: is the vehicle wholly on the carriageway at its start, and is the table height plausible? For each run the author saw a top view and a fact table, not the rules' classification. The answers agreed with the rules. This checks the rules' reading of the values the pages show, not an independent truth, and mostly on runs in which a rule had found a fault. This was the authors' own check: one rater, not an independent expert, and not blind to the study's hypotheses. The pages were revised once during the check; the sample, the questions, and their order did not change.

The author also made other notes. Most of them hold in the specification or the built scene, and some describe faults that neither census rule looks for, such as an open container without its walls. These notes enter no rate.

No independent expert adjudicated any run.

## Why are some registered analyses not in the paper?

The project registered more than the paper reports: added checks and a second implementation of the checks, a sweep of vehicle speed and pedestrian timing, sensitivity analyses of assumed thresholds, an audit of what the repair step changed, and the human review. The paper names them so that they are not assumed, and reports only the seeded faults, the census with the authors' check of a sample of it, and the rebuilds.

## Does SceneLab control a physical robot?

No. All robots, vehicles, and people are simulated in Unity. The project does not claim that the results transfer to real robots or sites.

## Is the question of several agents against one answered?

No. Stage 3 planned to compare multi-agent and single-agent set-ups, but those studies were retired before they ran. The current study tests one checker and does not compare ways of generating scenes. See the [project history](history/README.md).

## Can I see the source code?

The implementation and paper repositories are invitation-only. New team members should ask the project lead who invited them. Public readers can follow the work through these pages.

## Can I reuse the project documentation?

Yes. The README, project guides, and original diagrams are licensed under [CC BY 4.0](../LICENSE), with attribution. Screenshots and third-party assets are excluded because they have separate terms; see [Asset credits](../ASSET_CREDITS.md).

## How can I ask a question or suggest a correction?

Use [GitHub Issues](https://github.com/s2164908/SceneLab/issues). Include the page and section you are asking about. Do not include credentials, personal information, confidential plans, or raw experiment data.
