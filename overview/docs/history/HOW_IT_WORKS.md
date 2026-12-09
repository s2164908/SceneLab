# How SceneLab works

> **Project history.** This page is kept as it stood on 19 November 2026, before the current verification study became the project's focus. For the current project, read the [overview](../../README.md).

[History home](README.md) · [Visual guide](VISUAL_GUIDE.md) · [Project status](PROJECT_STATUS.md) · [New team guide](NEW_TEAM_GUIDE.md) · [FAQ](FAQ.md)

SceneLab is an AI-assisted loop for creating robot scenes in Unity. The important idea is simple: **an AI proposal is not the same as a verified scene.**

## The problem in one example

Imagine a prompt asking for a wheeled robot to cross a room, pass through a doorway, and stop at a goal without touching a chair. A generated layout may look plausible from above. Once the episode runs, the doorway may be too narrow, the route may clip a table, or a prop may move into the robot's path.

SceneLab therefore evaluates the scene while it runs, not only when it is planned.

## The five stages

### 1. Describe

A language-model agent turns the prompt into a **SceneSpec**, a bounded, machine-readable blueprint. The blueprint describes the environment, objects, robot, route, cameras, lighting, and requirements.

The blueprint is checked before a scene is built. Permitted values, object counts, geometry, and references must all be valid. Important experimental goals are reviewed by a person before they are frozen.

### 2. Build

A deterministic C# builder applies the blueprint in Unity. The agents do not directly edit Unity scene files or run arbitrary code.

Using a builder means the same validated description is handled in the same way each time. The project can test the builder separately from the agents' decisions.

### 3. Run and observe

Unity runs the scene and records evidence:

- compiler and test results;
- the robot's path, speed, clearance, and contact measurements;
- whether the route, start, and goal requirements are satisfied;
- camera images and supporting measurements at fixed times;
- enough detail to reproduce and verify the run later.

A screenshot is useful, but it is only one part of the evidence.

### 4. Critique and repair

Critics compare the scene and its evidence with what the prompt and goal require. They can identify functional problems, such as a blocked route, or visual problems, such as a camera that does not show the robot.

An AI critic then proposes a structured change to the blueprint. The change is checked against the allowed fields and limits before it becomes a new candidate. Code validates the proposal; a persuasive explanation cannot make an invalid scene valid.

### 5. Replay and verify

The most promising candidate is run again in several slightly perturbed episodes. This exposes repairs that only work under one exact starting position or light setting.

Hard requirements are recomputed from the new results. A frozen visual assessment rule evaluates the captured evidence. Only a candidate that satisfies the required evidence and acceptance rules can be accepted.

![A guardrail diagram showing AI agents proposing changes, SceneLab code enforcing limits and running tests, and recorded evidence determining acceptance.](assets/verification.svg)

## Who decides what?

| Layer | Responsibility |
|---|---|
| AI agents | Interpret the prompt, propose a scene, critique evidence, suggest bounded repairs, and compare candidates |
| SceneLab code | Validate the blueprint, build the scene, run tests, measure limitations, recompute hard checks, and record evidence |
| Frozen acceptance rules | Define what must pass and prevent goals or thresholds from changing during a run |
| People | Review important goals and requirements, set the research design, and decide what claims may be published |

The guiding rule is: **AI proposes; code verifies; evidence decides.**

## Why use AI agents at all?

Robot-scene requirements are varied and expressed in natural language. Agents can connect a prompt to a plan, interpret mixed evidence, and propose repairs without hand-coding every possible failure.

It does not follow that multiple agents are automatically better than one. Stage 3 planned to test that question with matched tools, evidence, and budgets, but those studies were retired before they ran. The question is still open, and a result showing that one agent is sufficient would be a valid outcome.

## What "valid" includes

Depending on the benchmark, validation can include:

- successful compilation and named tests;
- required objects and components being present;
- safe clearance from walls, objects, and moving props;
- arrival at the intended goal;
- no unintended collisions or penetration;
- lights and cameras remaining where the scenario requires;
- sufficient, consistent evidence in the captured frames and measurements.

The exact rule set belongs to the experiment. A good-looking result is not a substitute for these checks.

## What SceneLab is not

- It is not a general-purpose scene generator that works for arbitrary prompts.
- It is not a physical-robot system or a validated sim-to-real pipeline.
- It is not an autonomous product: people still review goals, design studies, and approve public claims.
- It does not execute model-written C#.
- A passing demonstration is not proof that the same result will repeat across other scenes.

[Continue to the current project status](PROJECT_STATUS.md).
