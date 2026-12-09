# How SceneLab works

[Home](../README.md) · [Visual guide](VISUAL_GUIDE.md) · [Project status](PROJECT_STATUS.md) · [New team guide](NEW_TEAM_GUIDE.md) · [FAQ](FAQ.md)

SceneLab lets a language model describe a robot simulation scene, then uses ordinary code to build, run, and check it. The current study asks a narrower question: **when a scene passes those checks, how far can the pass be trusted?** It tests one thing, the checker that decides whether a scene passes, not the model that writes the scenes.

## The problem in one example

A site task asks a mobile robot to place material on a laydown table. The model writes a scene, the scene is built, and the robot completes the task. The check passes.

Looking at the scene shows what happened: the "table" was built as an 8 cm platform, far lower than a real table. The model did not choose that height; it came unchanged from the template the model edits. The scene passed, but it did not test the task it was meant to test.

The check that accepts a scene acts as a **test oracle**: it decides whether an outcome is correct. If the oracle is never tested itself, every result that relies on it is uncertain. That is the subject of the study.

## The system

The [verification pipeline diagram](VISUAL_GUIDE.md#2-from-specification-to-a-verdict) shows these steps.

### 1. The model edits a specification

A language model works in three steps. A **goal compiler** turns the task wording into a typed goal: the hazards, the objects, and the commanded speed. A **planner** edits a template **scene specification**, a typed, code-free description of one scene: the site shell, bodies with their colliders and materials, robots and their routes, hazards, and cameras. The planner is asked to change only what the task requires, so a value it leaves alone, such as the laydown table height, is a template constant, not a decision of the model. A **repair** step is described below.

A closed **capability grammar** lists what the system can build and which goal fields each capability needs.

### 2. Pre-engine checks

Before anything is built, **pre-engine checks** test the goal against the capability grammar, the specification against its schema, and the scene against the obligations of the goal: the hazards, objects, and stated values it requires. If they reject the planner's reply, the planner gets one more try with the errors. A second rejection, or a request for an unsupported capability, ends the run.

### 3. Code builds and runs the scene

Rule-based code builds the scene in Unity, inside a **site shell**: a prebuilt static model of a site. It runs the scene with scripted controllers. The humanoid stops before a declared edge. The haul-road vehicle reads the crossing pedestrian's declared path and brakes when rays cast into the corridor ahead of it hit objects marked as obstacles. None of the controllers use perception.

### 4. The engine records evidence

Each run records **engine evidence**: the pose of every body at each step (telemetry), contact events, and a record of what was built.

### 5. The checker decides

**The checker** recomputes each verdict from engine evidence, never from an agent's report or a simulator flag. It first compares the built scene with a separate record of what the task requires, which the model never sees. It then evaluates **predicates**, true-or-false conditions on the evidence. For safety tasks it also judges a **control episode**, which is meant to change only the hazard and has its own expected outcome, for example carrying on when the hazard is guarded. A run gets one verdict covering both episodes.

When the checker fails a scene, the repair step receives the failed checks and their values, not the telemetry, and rewrites the scene within the allowed ranges.

## How the study tests the checker

### Seeded faults (RQ1)

Thirteen **failure classes** name ways in which a scene, the robot's behaviour, or a verdict can be wrong, such as a missing hazard, a wrong hazard, simplified physics, a floating part, or a vehicle off the carriageway. A further class collects violations of general site rules.

A **mutation operator** edits a specification to introduce one fault of one class, with a clearly wrong value. Applied to a reference scene, its **parent**, it gives a **mutant**. Mutants are built and run without the model or repair, with several random seeds that shift start poses slightly. A detection is **matched** if the pre-engine checks reject the mutant for the reason expected of its operator, or if a run fails a check listed for that operator that the parent passed. Each match is reported at its **detection layer**: before the engine, on engine evidence, or not at all.

**Equivalent mutants** change only lighting and shadow fields that the runtime does not read. They should never fail, so they test for false alarms.

### A census of generated scenes (RQ2)

Earlier runs of the project stored many scenes that the model actually generated. A **census** classifies the first scene of every stored run by computable rules, without a language model or visual judgement. Two rules look for faults already seen in these runs: a vehicle that starts off the drawn lane of the haul road, the **carriageway**, and a laydown table or tool-cart deck of an unrealistic height. The census shows why the checker did not catch them: it has no predicate for either, so it misses both by construction. This is a **specification gap**, not a detection rate. One of the authors checked a sample of the census runs on fixed questions, without seeing the rules' classification, and the answers agreed with the rules; see the [FAQ](FAQ.md#did-people-review-the-scenes) for what that check can and cannot show.

### Rebuilds (RQ3)

A **rebuild** builds a stored, accepted specification again and runs it in a new launch on the same machine and runtime. A scene **flips** if its rebuilds give both verdicts. The study rebuilt accepted scenes before and after a fix that writes the objects of the scene file in a fixed order. In one investigated scene, the order of the humanoid's joints in the scene file changed the simulated trajectory.

## Registered first, added afterwards

The seeded faults and the rebuilds followed plans **registered** in advance: each plan was frozen with a SHA-256 digest (a file fingerprint) before the runs it governs. The registration fixed the operators, the checks listed for each, the outcomes, and the statistical tests. Departures from a plan are kept in **deviation records**.

Two analyses were added afterwards: the split of matched detections by detection layer, and the census. What rests on them is partly post hoc, and the paper says so.

The [study design diagram](VISUAL_GUIDE.md#3-how-the-study-is-set-up) shows how the parts fit together.

## Who decides what?

| Layer | Responsibility |
|---|---|
| Language model | Compile the goal, edit the specification, repair it after a failed run |
| Pre-engine checks | Reject goals and scenes that break the grammar, the schema, or the goal's obligations |
| Builder and executor | Build the scene in Unity and run it with scripted controllers |
| The checker | Recompute every verdict from engine evidence |
| The authors | Set the scope, approve the research questions, the analyses reported, and the conclusions |

## What this is not

- It is not a perception system. The controllers do not see.
- It does not design whole sites. Site shells are prefabricated.
- It does not test the model that generates scenes, or compare ways of generating them.
- It is not evidence about real robots. All results come from one system and simulation only, and are descriptive.

[Continue to the project status](PROJECT_STATUS.md).
