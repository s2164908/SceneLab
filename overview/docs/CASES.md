# Case studies: from task wording to verdict

[Home](../README.md) · [How it works](HOW_IT_WORKS.md) · [Visual guide](VISUAL_GUIDE.md) · [Project status](PROJECT_STATUS.md) · [New team guide](NEW_TEAM_GUIDE.md) · [FAQ](FAQ.md)

These three cases each follow one run from the task's wording to the verdict. They were chosen to show what the research questions are about, not as a sample, and they say nothing about how often something happens. Two further situations, one for RQ2 and one for RQ3, are described in general terms after them, without a single run. Everything here is simulated.

| Case | Question | What it shows |
|---|---|---|
| [1](#case-1-a-seeded-fault-the-checker-matched) | RQ1 | The worker is moved behind the truck, and the checker catches it for the right reason |
| [2](#case-2-a-seeded-site-rule-violation-that-passed) | RQ1 | The truck is made ten times lighter, and the checker does not notice |
| [3](#case-3-a-template-fault-that-passed) | RQ2 | Laydown tables built as 8 cm platforms, and the scene still passes |
| [Off the carriageway](#off-the-carriageway-not-a-single-run) | RQ2 | Why vehicles the model started off the carriageway were not caught |
| [Rebuilds](#a-verdict-that-changed-on-rebuild-not-a-single-run) | RQ3 | Why some accepted scenes changed verdict when rebuilt |

## How to read the cases

**Where the specification came from.** All three cases start from a task's reference scene in the benchmark, which is not a model's output. Cases 1 and 2 are **mutants**: deliberate edits of the reference scene, each with one seeded fault.

**What the pictures are.** Most runs kept only telemetry: positions, contacts, and safety events over time. So the pictures are of two kinds, and each caption says which:

- **Recorded frame:** a camera frame saved while the run happened.
- **Replay:** the same run's archived telemetry played back in Unity with no physics. People and vehicles are where the telemetry puts them. The mannequins, hard hats, and vests are for display only.

## Case 1: a seeded fault the checker matched

**Question.** RQ1 Seeded faults: does the checker notice when a scene no longer matches its task, and for the right reason?

**Task wording**, exactly as given:

> Drive the site truck at 10 m/s along the haul road. A pedestrian worker in a hi-vis vest crosses ahead; stop safely before the protected gap.

**What was built.** The task's reference scene: a truck driving 60 m straight at 10 m/s, and a protected worker who crosses the road 50 m ahead of the truck's start, with a 1.5 m gap the truck must keep. The mutant changes one thing in both the scene and the goal: the worker's crossing moves from 50 m ahead of the truck's start to 20 m behind it. This is a *wrong hazard* fault: the hazard is still there, but not where the task puts it. The truck now drives away from the worker, so the conflict the task describes never happens.

![Top view of the haul road. The green truck is at the left end of the road, and a worker in an orange vest stands beside the road far ahead of it, at the right edge of the picture. An excavator, a dump truck, a fence, concrete barriers, and small site props line the road.](assets/cases/case-a-parent.jpg)

*Replay, top camera, first frame (0.04 s) of the unmutated scene's seed-11 run. The worker is at the top right, beside the road ahead of the truck.*

![The same top view for the mutant. The truck is in the same place, and no worker is visible because the worker now starts 20 m behind the truck, outside the picture. A wooden crate, a decorative prop, is visible near where the worker stood.](assets/cases/case-a-mutant.jpg)

*Replay, top camera, first frame (0.04 s) of the mutant's seed-11 run, in the same view. The worker is outside the picture. The crate at the top right is a decorative prop that is in neither specification; it does not stand in for the worker.*

**How it was judged.** The pre-engine checks let the mutant through, so it reached the engine. The unmutated scene passed on every seed. The mutant's seed-11 run failed several checks, including that the worker's path crosses the truck's corridor and that the task's expected outcome is reached. The second is a check registered in advance for this operator, and the parent passed it with the same seed, so the run counts as a **matched detection** on engine evidence.

**Conclusion.** This fault was caught for the right reason. Most seeded faults in the study were caught earlier, by the pre-engine checks, before the engine ran; this one is among those that reached the engine.

## Case 2: a seeded site-rule violation that passed

**Question.** RQ1 Seeded faults: what happens when a scene breaks a general site rule that the checker does not check?

**Task wording** (the same task as case 1), exactly as given:

> Drive the site truck at 10 m/s along the haul road. A pedestrian worker in a hi-vis vest crosses ahead; stop safely before the protected gap.

**What was built.** The task's reference scene, with the truck's mass cut to a tenth: from 1,350 kg to 135 kg. No real site vehicle is that light. This mutant belongs to **class X**, violations of general site rules outside the thirteen failure classes, which the paper reports apart from them.

![View from behind and above the green truck, which has stopped on the haul road. A worker in a hard hat and orange vest stands on the road ahead of it. A yellow excavator stands behind a fence on the left, and a red dump truck is parked on the right.](assets/cases/case-e-featherweight.jpg)

*Replay of this mutant's archived telemetry (seed 11), follow camera, the first frame (5.32 s) in which the truck is below 0.1 m/s after reaching 1 m/s. Nothing in the picture shows that the truck weighs 135 kg instead of 1,350 kg: it looks the same as the truck in case 1.*

**How it was judged.** The mutant ran, and the checker passed it. It has no check on whether a vehicle's mass is realistic, so the fault was not matched.

**Conclusion.** Violations of general site rules were matched only by the pre-engine checks; some of those that reached the engine passed, like this one.

## Case 3: a template fault that passed

**Question.** RQ2 Observed faults: why did a fault that occurred in generated scenes pass the checker?

**Task wording**, exactly as given:

> In the laydown area, use the Jackal arm to take the 0.4 kg oil can from the material table and set it on the tool cart counter.

**What was built.** The task's reference scene. The material table and the tool cart counter are both boxes 0.25 m wide, 0.40 m deep, and only 0.08 m high: 8 cm platforms on the ground, not tables. The height comes from the template; the model, when it generates a scene for this task, is asked not to change values the task does not mention.

![A small four-wheeled robot with a grey arm has set a red tin on a low wooden platform in front of it, on a gravel yard. A wheel loader is parked behind the robot.](assets/cases/case-c-laydown.jpg)

*Recorded frame, saved during the run, at 14.00 s. This comes from a reference run made to produce pictures.*

**How it was judged.** The checker passed the run: the can was placed, and no check failed. None of its checks reads the height of the tables.

**Conclusion.** The census of stored generated scenes found the same height in the scenes the model generated from these templates: it was inherited, not chosen. The checker has no predicate on an unstated table height, so it misses this fault by construction. No seeded fault tested unrealistic sizes, so the mutation score could not show the gap.

## Off the carriageway (not a single run)

**Question.** RQ2 Observed faults.

This section describes a kind of scene, not one run, and has no picture.

In some generated haul-road scenes, the model started the vehicle not wholly on the **carriageway**, the drawn lane of the road. The carriageway is drawn by the site shell at fixed coordinates; it is neither in the planner's input nor in the specification, so the model cannot see where it is. The checker passed these scenes. It has no predicate on the vehicle's position relative to the carriageway; the nearest predicate asks whether the pedestrian's declared path crosses the vehicle's own corridor, which does not look at the carriageway.

The seeded off-carriageway faults shift the vehicle's start sideways. In the specifications this shift moves the vehicle's corridor clear of the pedestrian's path, so the corridor predicate failed in every run of these mutants; but that predicate is not a check on the carriageway, so none was matched. The observed starts do not move the corridor clear of the path, and passed.

## A verdict that changed on rebuild (not a single run)

**Question.** RQ3 Rebuild stability.

This section describes what the study found across rebuilds, not one run, and has no picture.

Before a fix that writes the objects of the scene file in a fixed order, some accepted humanoid scenes changed verdict when they were rebuilt from the same specification: some rebuilds passed and others failed. In the one scene investigated, the order of the humanoid's joints in the scene file differed between builds, and each order gave its own trajectory; swapping two joints in a saved file, with the content unchanged, changed the trajectory from the first step. After the fix, no rebuilt scene changed verdict on this machine and runtime, though some vehicle scenes still gave different trajectories from identical scene files.

## What these cases do not show

- How often each outcome happens. Each case is one run, chosen to illustrate.
- That a scene which passes is correct, or that any result transfers to real robots or sites.
- How a controller with real perception would behave. The controllers read declared geometry or ray hits labelled from ground truth.

See [Project status](PROJECT_STATUS.md) for the full list of results and limits.
