# 03. Agent architecture grounded in how Unity works

## In plain terms

SceneLab's agents never edit Unity files directly. They write small, typed changes to one shared scene description, and a single piece of ordinary code builds the scene in Unity from that description, runs it for 30 seconds and measures what happened. The roles are shaped by how Unity stores a scene: some settings belong to one object (where a chair stands, whether it casts a shadow), others belong to the whole scene (the sun, how far shadows are drawn, the map the robot navigates by), and a change to one object can silently spoil a scene-wide result that was checked earlier. The architecture therefore gives every setting exactly one writer, announces every change that can make an earlier check stale, and keeps the cameras and tests that measure the scene out of reach of the agents being measured. Neither organising agents purely by object nor purely by job fits Unity: checking is split by the kind of evidence, building stays with one agent per draft in the main study, and teams organised by object, by job or along Unity's ownership boundaries are compared in a separate study rather than assumed to help. Agents that search for assets and templates only propose; a person downloads and admits every asset under a licence policy that keeps the Unity Asset Store out of the agents' hands.

## In this file

- [1. Assumed, built and tested](#1-assumed-built-and-tested)
- [2. Design principles](#2-design-principles)
- [3. How Unity works, and what it forces on role design](#3-how-unity-works-and-what-it-forces-on-role-design)
- [4. By object or by function: the answer](#4-by-object-or-by-function-the-answer), including the organisation variants that become experimental conditions and the Study 2 orchestration protocol
- [5. How agents add scenes, objects and properties](#5-how-agents-add-scenes-objects-and-properties), with a worked indoor flow
- [6. Role catalogue](#6-role-catalogue)
- [7. SceneSpec v2, GoalSpec v2 and the typed patch protocol](#7-scenespec-v2-goalspec-v2-and-the-typed-patch-protocol)
- [8. Build phases and the invalidation protocol](#8-build-phases-and-the-invalidation-protocol)
- [9. Run scheduler (code) and budget accounting](#9-run-scheduler-code-and-budget-accounting)
- [10. Information policy, independence and leakage audit](#10-information-policy-independence-and-leakage-audit)
- [11. Asset, template and open-source scouts; asset admission](#11-asset-template-and-open-source-scouts-asset-admission)
- [12. Learning from templates and open-source projects](#12-learning-from-templates-and-open-source-projects)
- [13. The interactive refinement loop under motion](#13-the-interactive-refinement-loop-under-motion), with a sequence diagram
- [14. Safety and containment](#14-safety-and-containment)
- [15. What changes from the Stage 2 contracts](#15-what-changes-from-the-stage-2-contracts)
- [16. Decisions and open items](#16-decisions-and-open-items)

**Brief requests answered here.** B-numbers index the user's fourteen requests in the [brief](research/BRIEF.md) ([glossary](01_research_framing.md#glossary)). Strength says what kind of answer each one is: a design argument, a policy, a descriptive study or a secondary estimate. One-line answers are design judgments.

| Request (verbatim from the brief) | Section | One-line answer | Strength |
|---|---|---|---|
| B2: "think how we use multiple agents to add scenes, objects, and their properties" | [§5](#5-how-agents-add-scenes-objects-and-properties), [§7](#7-scenespec-v2-goalspec-v2-and-the-typed-patch-protocol) | Scenes, objects and properties are added by typed, ownership-scoped patches to one deterministic builder; agents add scene instances, engineers add scene families offline ([§5.1](#51-who-writes-what-at-which-level)) | Design argument |
| B3: "organize agents hierarchically to control different objects, while the other is to assign agents by function, for example, scene generation, object placement, motion, and physics" | [§4](#4-by-object-or-by-function-the-answer) | Neither pure form: verification split by evidence type (two critics), construction along Unity's state ownership; the brief's four functions map to the Layout, Placement, Motion and Physics roles ([§4.2](#42-organising-by-function)); Study 2 compares by function, by object group, by object and the hybrid | Design argument + descriptive Study 2 + coupling logs in every Study 1 run |
| B4: "search for suitable models in the Unity Asset Store" | [§11](#11-asset-template-and-open-source-scouts-asset-admission) | Agents cannot lawfully query the Store; scouts query open sources and write Store search strings for a human | Policy + secondary estimate (Study 3a) |
| B5: "learn from templates or existing open-source projects" | [§12](#12-learning-from-templates-and-open-source-projects) | Owned extractors turn templates and open-source scenes into typed fragments and motifs; Study 3b tests retrieved vs random exemplars | Design argument + secondary estimate (Study 3b) |
| B6: "design the agent roles based on how Unity actually works" | [§3](#3-how-unity-works-and-what-it-forces-on-role-design), [§6](#6-role-catalogue), [§8](#8-build-phases-and-the-invalidation-protocol), [§15](#15-what-changes-from-the-stage-2-contracts) | Roles follow per-object vs global state, deferred evidence and silent invalidation (events, assumption ledger, blame map) | Design argument |
| B10: "check, when they are in motion, whether the shadows still make sense or whether there are collisions in more complex setups" | [§13](#13-the-interactive-refinement-loop-under-motion) | Collisions under motion and light-pose invariance are hard gates; rendered-shadow presence is hard only if validated | Confirmatory (collisions, light pose) + conditional (shadows) |
| B12: "many assets available online and we can search and get some inspirations" | [§11](#11-asset-template-and-open-source-scouts-asset-admission) | Tier-1 and Unity Companion License bundles with provenance; Store packs only as human inspiration | Policy |

**Names used throughout.** Every internal ID is defined in the [glossary](01_research_framing.md#glossary); the most frequent ones are listed here, and any other ID is expanded where it first appears.

| Name | Meaning |
|---|---|
| Study 1, 2, 3a, 3b | The "why multi-agent" study; the construction-organisation study; asset grounding; template and exemplar retrieval |
| Track G, Track R | Study 1 task sets: 32 non-seeded hazard-dense generation prompts (default design size) and 16 seeded dynamic-defect repair tasks |
| MA | The multi-agent cell: three planners, a functional critic, a vision critic, evolution and a pairwise ranker, each in its own context, with motion-time evidence (Stage 2 condition D, which has compile repair, execution feedback, one vision trajectory, branching and a tournament, extended) |
| MA-static, MA-verdict, MA-1shot | MA restricted to t = 0 evidence; MA seeing only names and pass/fail of dynamic gates and dynamic obligations; MA's best round-0 candidate replayed without refinement. MA, MA-static and MA-verdict form the "MA family" |
| S\*, S\*-struct | One free tool-using context with MA's tools, evidence and caps; one context forced through MA's rounds, strategy prompts, pushed critic evidence and stop rule |
| A, B×3 | Track R baselines: a sequential chain reproducing UniGen's information flow (UniGen 2025), seeing only compile errors and failed-gate names; three independent execution-feedback chains, best selected |
| SC, Fn, Hi, Hi-obj, Hy, Hy−inv | Study 2 organisations: single construction context; by function; by object group (zone owners); one owner per object; Unity-ownership hybrid; hybrid with change notifications off |
| DVC | Dynamic-valid completion, the primary outcome: the selected candidate passes every static and dynamic hard gate and every scenario obligation on three jittered replays, recomputed by non-model code |
| C1 = H-E, C2 = H-O | The confirmatory tests: evidence (MA vs MA-static, Track G) and organisation (MA vs S\*-struct, all blocks) |
| H-SA | Gated hypothesis that MA beats the free single agent S\*; S\* always runs, but H-SA is significance-tested only if every confirmatory test rejects, otherwise reported as an estimate ([01](01_research_framing.md#gated-tests-positive-control-and-secondary-estimates-study-1)) |
| KD1–KD13 | Key decisions ([README](README.md)); KD3 defines the multi-agent treatment, KD6 the Unity contract, KD9 the asset policy |
| DEC-n | Stage 1/2 operator decisions; DEC-4 forbids model-written C#; DEC-9 is the leak of seeded-defect target constants into Stage 2's evolution prompt |
| OD-n | Stage 3 operator decisions OD-1 to OD-20 ([07](07_work_plan_timeline_and_risks.md#7-operator-decisions-and-deadlines)) |
| Prereg-1, Prereg-2 | The first preregistration (Study 1, Fri 11 Dec 2026, with a frozen build tag) and the second (Studies 2 and 3, Fri 8 Jan 2027, separate tag) |
| W0–W17, G0–G8 | Plan weeks (W0 = Mon 26 Oct 2026) and dated go/no-go gates ([07](07_work_plan_timeline_and_risks.md#52-gates)) |
| P0–P9 | The builder's ten deterministic build phases ([§8.1](#81-build-phases-p0-to-p9)) |
| FM1–FM12 | Single-agent failure modes ([04](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy)) |
| EXT-n, BC1–BC7, T1–T14 | Capacity-triggered extensions; the build cut ladder ([07](07_work_plan_timeline_and_risks.md#43-build-cut-ladder-bc1bc7)); robot smoke tests ([05](05_environments_assets_and_benchmarks.md#55-robot-smoke-tests)) |

Tags: "(design judgment)" marks a judgment rather than a sourced fact; "(estimate)" an engineering estimate; "(to verify)" a fact that a named check must confirm before it enters the paper.

---

## 1. Assumed, built and tested

| Kind | Content | Checked in |
|---|---|---|
| **Assumed from Stage 2** (Stage 2 exit gates X1–X6 closed: visual gate frozen, accepted repair bundle, cited retrieval, live run lease, clean-clone replay, protected main branch; [01](01_research_framing.md#stage-2-entry-preconditions); audited in week W0, Mon 26 Oct 2026) | Typed `SceneSpec` built by an owned C# builder in Unity 6000.3.25f1 with URP 17.3 (Universal Render Pipeline) on one RTX 3060 laptop; three fenced batch launches per job (build, EditMode tests, PlayMode with capture); 14 hard gates recomputed from bytes; immutable lineage; critics, evolution, pairwise tournament; three-seed replay; offline-verifiable bundles; the `ConditionConfig` harness and `scenelab benchmark` ([research note](research/notes/scenelab_stage2_map.md) §1, §10.1) | W0 entry audit ([07](07_work_plan_timeline_and_risks.md#13-w0-entry-checklist-s3-b01-signed-at-g0)) |
| **Built in Stage 3** | SceneSpec v2 and GoalSpec v2 with obligations; per-role write maps; build phases P0–P9; the DiffEngine (deterministic code that computes a patch's true invalidation events), typed events, assumption ledger, blame map; motion-time gates; owned robot drivers; two new families; the S\* and S\*-struct harness; Study 2 orchestrators; scouts and operator admission; the campaign daemon | Backlog and gates ([07](07_work_plan_timeline_and_risks.md#3-task-backlog-with-acceptance-tests)) |
| **Research claims** | Motion-time evidence changes validity (C1); separate contexts beat one context with the same workflow (C2); ownership-aligned construction has fewer dynamic conflicts (Study 2, descriptive); grounded scouts make fewer wrong licence claims (Study 3a) | [01](01_research_framing.md#hypotheses-nulls-and-preregistered-readings), [04](04_single_agent_failure_modes_and_ablations.md#5-the-why-multi-agent-argument-as-a-chain-of-tests), [06](06_evaluation_protocol.md#5-confirmatory-contrasts-and-multiplicity) |

The architecture is a design argument (design judgment), measured only where Study 2 or a Study 1 contrast tests it. Every deterministic component is shared by every cell (KD3), so "multi-agent" means separate model contexts with scoped information, never extra tools or evidence.

---

## 2. Design principles

1. **One deterministic builder, one typed spec.** Agents write typed patches to SceneSpec v2; one owned C# builder materialises them. No model writes C# (DEC-4) or Unity YAML (excluded since Stage 1; [research note](research/notes/scenelab_stage2_map.md) §7); Unity's own manual advises against editing scene YAML directly ([research note](research/notes/gap_template_learning.md) §3).
2. **One writer per field.** Write permission belongs to a spec pointer prefix in a per-organisation `RoleWriteMap` (for zone-owned objects, resolved through the object's zone; [§7.4](#74-write-maps)); conflicts are resolved in the spec, before any Unity launch.
3. **Ownership follows Unity's state boundaries.** Per-object state can have an owner; global state needs a service owner or is frozen template state ([research note](research/notes/unity_mechanics.md) §2, §10).
4. **Invalidation is explicit.** Unity does not report that a NavMesh assumption or a shadow check has gone stale, so SceneLab computes typed events, marks dependent findings stale and re-runs every gate on every child.
5. **Evidence only from fenced batch jobs**; the verifier rejects live-Editor output.
6. **Measurement is independent of construction.** No constructing agent writes a measurement camera, test, threshold, gate, physics or time setting, or the episode protocol; Stage 2's "a model can never mark a failed gate as passed" extends to instruments.
7. **Control flow is code.** Rounds, stop rule, selection and campaign order are deterministic, following Robin's move to a fixed notebook (Ghareeb et al. 2026); Co-Scientist's adaptive supervisor weighting is only logged as a counterfactual (Gottweis et al. 2026; mechanism fates in [02](02_inspirations_nature_papers.md#54-fate-summary-of-the-29-mechanisms)).
8. **Same tools for every cell**; cells differ only in configuration (KD3).
9. **The requested scene must survive repair.** Scenario obligations and protected ids stop a cell from passing motion gates by deleting the mover, shadow or clutter the prompt asked for.
10. **Humans at irreversible and legal boundaries.** The operator signs off Track G goals (a defect-blind rater reviews Track R goals), admits assets and records deviations; no agent touches the Unity Asset Store.

---

## 3. How Unity works, and what it forces on role design

> "We need to design the agent roles based on how Unity actually works." ([brief](research/BRIEF.md), B6)

### 3.1 Per-object and global state by subsystem

Unity's unit of encapsulation is a prefab asset plus the overrides stored on each instance; everything outside a prefab subtree is scene- or project-global ([research note](research/notes/unity_mechanics.md) §2, §10).

| Subsystem | Where Unity keeps the state | What silently invalidates it | Evidence SceneLab recomputes | Consequence for roles |
|---|---|---|---|---|
| **Scene graph and prefabs** | One `.unity` document (objects, transforms, static flags, layers) plus prefab-instance overrides; per-object, but flags and layers feed global systems | Moving or rescaling an object changes NavMesh input, shadow casters and every clearance check that assumed the old pose | `hierarchy.json`, bounds, overlap and penetration at t = 0 | Natural unit for an object or zone owner; placement must publish events |
| **Physics** | Global: gravity, solver iterations, layer collision matrix, fixed timestep and Enhanced Determinism ([research note](research/notes/gap_motion_metrics.md) §3). Per-object: Rigidbody, colliders, `PhysicsMaterial` (friction values and `frictionCombine`; [research note](research/notes/unity_mechanics.md) §3), ArticulationBody, WheelCollider | A placement or physics change alters contacts nobody owns: a collision belongs to a pair | Per-step `Physics.ComputePenetration` with explicit poses; contact pairs; tip-over; slip | Body settings are per-object fields; global settings are frozen template state; pairwise checks belong to an independent verifier; the combine mode on wheel and ground materials is fixed by the template (`Minimum`) and is not writable |
| **Navigation** | Scene-level `NavMeshSurface` and baked data; per-object agents and obstacles (carving) | An obstacle left out of the bake, or a mover without carving, leaves a "free" corridor; `isPathStale` ignores collider changes ([research note](research/notes/gap_motion_metrics.md) §2.3) | Path corners at t = 0, owned blocked(t) test, stuck time, arrival | One owner for bake inputs; the bake is a deterministic build phase after static placement |
| **Animation and motion** | Per-object Animator, Avatar, root-motion flags, drives; one transform authority per mover | Speed or blend changes alter the limb envelope independently of the NavMesh radius | Foot skating and penetration; limb and hand penetration; `t_first` of each violation | Agents write speeds, waypoints and parameters; drivers are owned template code |
| **URP lighting and shadows** | Global: URP asset (Max Distance, cascades), `RenderSettings`, Volumes, exposure. Per-object: `Light` components, renderer shadow flags | A caster with shadows off, a light parented to a moving body, or a robot driving beyond Max Distance from the camera changes shadows only at later times | Light-pose invariance (LPI), shadow presence and ghost shadows from an owned probe pass, bearing, luminance | A lighting service owns lights and every renderer's shadow flags; shadow distance is applied at runtime without persisting (to verify: spike S-URP, else build cut BC5 freezes it); shadows are re-checked after any motion change |
| **Cameras and capture** | Camera components, capture script, render requests | Moving a measurement camera changes what is measured | Frame triplets (PNG, linear OpenEXR float image (EXR), label mask), probe streams, `frames.json` | Measurement cameras are template-owned; only a presentation camera that no gate reads is writable |
| **Assets and import** | `Assets/**` with `.meta`, package manifest and lock, Library cache | An import inside a job writes `Assets`, which the smoke check rejects; a stale Library snapshot could change imports | Import report, per-file SHA-256, licence record, catalogue hash | Procurement and import are offline; agents choose catalogue ids only |
| **Tests and evidence** | Test assemblies, NUnit XML, telemetry, EXR | A test asserting a fixture's own constants blocks every planner scene (a Stage 2 real-run defect; [research note](research/notes/scenelab_stage2_map.md) §8) | The gates, recomputed in Python | Owned by an independent verifier; Unity's `passed` flag is diagnostic only |
| **Project and runtime** | `ProjectSettings`, packages, Time, tags and layers | Any edit changes the template hash and breaks comparability | `runtime.lock`, template and snapshot hashes, compile log | Frozen per study build tag, outside runs |

The reading behind the whole file (design judgment; [research note](research/notes/unity_mechanics.md) §10): Unity is not uniformly hierarchical, and properties that span objects and time (collisions between independently placed objects, a moving body's shadow on someone else's floor, route clearance after a sofa moves) need checks that no constructing agent owns.

### 3.2 Further Unity facts and their consequences

| Fact (source) | Consequence |
|---|---|
| Evidence is deferred: 70 s warm and 150 s cold per Stage 2 smoke job; about 149 s per job in a fit to real runs ([research note](research/notes/scenelab_stage2_map.md) §6; [research note](research/notes/gap_unity_throughput.md), Bottom line and §4) | Plan, execute and critique cannot be one pass; a parent's critique is never reused for a child whose patch touched what it depended on |
| A scene is one YAML document, and SceneLab forbids YAML writes ([research note](research/notes/unity_mechanics.md) §10) | Conflicts are resolved at spec level; one builder; the unit of concurrency is the candidate |
| Kinematic–kinematic pairs raise no collision callbacks by default ([research note](research/notes/gap_motion_metrics.md) §2.2) | Owned per-step penetration queries with explicit poses |
| URP Max Distance is "the maximum distance from the Camera at which Unity renders the shadows"; the shadow fade is 0 near the camera and 1 at or beyond Max Distance (URP 6000.3 manual and `Shadows.hlsl`, fetched 2026-10-15; [spine v2](research/design_history/spine_v2.md) S3.1 and S11.3, feasibility-review finding FF-F9) | Shadow loss is camera-relative (verified), so a robot driving away from a fixed camera can lose its shadow mid-episode; spike S-PROBE (week W1, the shadow-probe route and footprint check) is still needed |
| Stage 2's `run_smoke` fails any change to the `Assets`, `Packages` or `ProjectSettings` hashes ([research note](research/notes/gap_unity_throughput.md) §1) | Physics and time settings template-owned; URP overrides applied at runtime without persisting (to verify: spike S-URP in week W1, else build cut BC5 freezes them) |
| PhysX combines friction by `Average` by default ([spine v2](research/design_history/spine_v2.md) S3.1 and S11.3, feasibility-review finding FF-F8) | The template sets `frictionCombine = Minimum` on wheel and ground materials so friction defects behave as specified |

### 3.3 Batch jobs, a live Editor, or the Unity CLI

| Mode | What it offers | Status and risk | Decision |
|---|---|---|---|
| **Fenced batch job** (Stage 2): disposable copy of the hash-stable template; build, EditMode and PlayMode launches; GPU on for capture; POSIX process-tree supervisor on the Linux worker (the Windows Job Object retired with DEC-14) | Deterministic, containable, hash-checked | Motion-time evidence (telemetry, queries, bake and sweeps, physics drivers, named tests, family scene load) adds about 11–43 s to a warm job (81–113 s; [research note](research/notes/gap_motion_metrics.md) §4), and probe stream B plus the pre-roll add 3–6 s, so about 85–120 s warm is expected; a cold new-family job (161–203 s) breaches Stage 2's 165 s timeout. The real-run fit of about 149 s and a 200 s pessimistic scenario bound the plan ([06](06_evaluation_protocol.md#22-timing-model)) | **The only source of evidence.** A warm, shader-complete Library snapshot per (template, bundle), identical across cells, is mandatory; its copy time counts as job time |
| **Unity CLI with the Pipeline package**: localhost HTTP server in a running Editor, including `unity eval` | Inspect and modify loops of about 30–45 s (estimate) | Beta (1.0.0-beta.13 on 7 Oct 2026); needs an authenticated Unity session; Unity says to treat `unity eval` "like remote code execution"; installing it changes the `Packages` hash; Personal eligibility and batch-mode support unstated. The older AI Assistant Model Context Protocol (MCP) server is deprecated ([research note](research/notes/gap_unity_throughput.md) §2) | **Not adopted** (design judgment): conflicts with DEC-4, the template hash and a 10-week campaign |
| **Owned command server**: long-lived batch Editor with a closed typed command set (`apply_spec`, `run_episode(seed)`, `status`, `reset`) | About 30–40 s per iteration vs about 85 s per warm fenced job (estimate) | State leaks between iterations; at least 2.8 GB resident; cannot run beside a fenced job | **Out of core**: it would save only about 6% of campaign hours (161 vs 172 h, scenarios (iii) vs (ii) in the [research note](research/notes/gap_unity_throughput.md) §4–§5, computed on Stage 2's condition matrix). Exploratory manifests carry `evidence_origin = exploratory`, which the verifier rejects |
| Direct YAML writes | Possible in text mode | Fragile bookkeeping of GUIDs (Unity's asset identifiers); forbidden since Stage 1 | **Excluded** |

Interactive refinement in SceneLab therefore means refinement over fenced executions of about 1.5–2 minutes each when warm (up to about 3.5 minutes in the 200 s pessimistic scenario), not a live-Editor loop.

### 3.4 Why concurrency lives at the candidate level

Two agents cannot safely write overrides to the same scene document, Unity allows only one Editor instance to have a given project open, and the worker runs one Unity job at a time on one seat ([research note](research/notes/unity_mechanics.md) §1, §10; [research note](research/notes/scenelab_stage2_map.md) §6). The unit of concurrency is the **candidate**: one SceneSpec, one disposable project copy, one fenced job. Parallelism exists only across candidates in model time (three roots in round 0, up to three children per round, two critic calls at a time in MA) and, in Study 2's Hi, Hi-obj and Hy, across owners drafting their prefixes in parallel from one spec snapshot before a deterministic union merge. No two agents share a Unity process, and nothing becomes evidence until the merged spec is validated, built and verified as a whole.

---

## 4. By object or by function: the answer

The brief asks whether to "organize agents hierarchically to control different objects" or to "assign agents by function, for example, scene generation, object placement, motion, and physics". Unity's state layout ([§3.1](#31-per-object-and-global-state-by-subsystem)) predicts where each pure form fails.

### 4.1 Organising by object

By-object maps onto prefab encapsulation. Study 2 runs it in two forms: **Hi**, by object *group* (a Supervisor, a robot owner, a lights owner and three zone owners Z1–Z3, the zone groups of each prompt's reference partition, about 10 objects each at N = 30, where N is the number of catalogue objects in the scene), and **Hi-obj**, one owner per object plus a Supervisor that also owns shell, robot, lights and navigation, run at N = 5 where it is affordable. Every decomposition has six agents, because agent count predicts outcomes in Kim et al.'s scaling study (Kim et al. 2025). The weakness is structural: global state has no natural owner, and the properties the brief cares about (a robot's swept volume, shadows of moving bodies, mover schedules) cross every object envelope. Published comparisons point the same way, with hierarchies winning on disjoint work units and losing on shared state ([research note](research/notes/gap_org_structures.md) §1–§2); Agentic Designer's (2026) per-object loop cut violations from 20.00% to 16.85% at 2.2–2.4× the latency, without matched budgets. The literature, the predicted conflict signature and the instance counts are in [04 §7](04_single_agent_failure_modes_and_ablations.md#7-hierarchical-vs-functional-vs-hybrid-construction-study-2).

### 4.2 Organising by function

**Fn** runs Layout, Placement, Motion, Physics, Lighting and Camera roles in sequence (fixed blackboard order, [§4.5](#45-study-2-orchestration-protocol)) on a shared blackboard, a spec draft each role edits in turn, with at most two pre-check bounce calls. It gives lighting and navigation single owners, but every role edits every object and the roles form a chain with strict sequential dependencies; on PlanCraft, which has that structure, Kim et al. measured −39% to −70% for every multi-agent architecture at matched reasoning tokens. Stage 2 is already functional in its verification roles, and no Stage 2 agent owns an object ([research note](research/notes/scenelab_stage2_map.md) §2).

**The brief's four functions in Unity terms.** Each function the brief names becomes one Fn role, defined by the spec prefixes it owns in the write map ([§7.4](#74-write-maps)): *scene generation* is Layout (`/shell`, `/zones` and zone membership, `/motifs`); *object placement* is Placement (each object's asset id, transform, support and material variant); *motion* is Motion (object motion, navigation roles and `/navigation`, and the robot's spawn, goal, waypoints and speed); *physics* is Physics (each object's physics role, mass and physics material, and the robot's parameters and payload). Fn adds Lighting (`/lighting/*` and every shadow-casting flag) and Camera (`/presentation_camera`), because in Unity lights, shadow settings and cameras are global or cross-object state that none of the four would otherwise own (design judgment). Project-wide physics state (Physics and Time settings, the layer collision matrix) is writable by no role: it belongs to the hashed family template ([§5.1](#51-who-writes-what-at-which-level)).

### 4.3 The chosen organisation

Neither pure form (design judgment):

1. **Split verification by evidence type**: a functional critic over deterministic evidence (compile and tests, static geometry, motion-time telemetry) and a vision critic over pixels. The AI Scientist splits roles by verifier, never by object (Lu et al. 2026; [research note](research/notes/paper1_ai_scientist.md) §8.1). This is Study 1's MA; the value of separate contexts is what C2 tests.
2. **Split construction, if at all, along Unity's state ownership**: zone owners and a robot owner for prefab-bounded content, a lighting service owning lights, shadow settings and every renderer's shadow flags, a composition planner owning shell, zones and navigation inputs, and deterministic events between them. This is Study 2's **Hy**.
3. **Keep construction in one planner context per root in the confirmatory system.** Single-agent priors are strong: Kim et al. find negative returns from adding agents once the single-agent baseline exceeds about 45% success, and Tran and Kiela (2026) find single agents equal or better at equal thinking budgets. Study 2 must earn decomposition first.
4. **Never decompose measurement or control flow.** Gates, verifier, scheduler and campaign order are code shared by every organisation.

The paper's Fig. 1 draws this split over Unity's subsystems ([08](08_paper_plan.md#5-figures-tables-video-and-supplement)).

### 4.4 Organisation variants that become experimental conditions

Every condition is a `ConditionConfig` over the same code.

| Variant (`ConditionConfig`) | Study | Construction | Verification and selection | Isolates | Strength |
|---|---|---|---|---|---|
| MA (`D_dyn`) | 1 | One planner context per root, three strategies | Functional and vision critics, evolution, ranker, separate contexts | Reference system | n/a |
| S\*-struct (`S_star_struct`) | 1 | One context, MA's workflow | Own critique and selection, same context | Context separation (C2) | Confirmatory |
| S\* (`S_star`) | 1 | One free context, 9 tools | Free | Practical single agent (H-SA: MA beats the free single agent S\*) | Always run (Track G at the design sizes S-plus, S-full and S-mid, defined in [06 §2.3](06_evaluation_protocol.md#23-design-sizes-runs-demand-and-test-sizes); Track R at every size); H-SA is significance-tested only if every confirmatory test rejects, otherwise an estimate ([01](01_research_framing.md#gated-tests-positive-control-and-secondary-estimates-study-1)) |
| MA-static, MA-verdict (`D_dyn_static`, `D_dyn_verdict`); MA-1shot (derived from MA ledgers) | 1 | As MA | Less evidence; or no refinement | Evidence and refinement | C1 and secondary ([04](04_single_agent_failure_modes_and_ablations.md#5-the-why-multi-agent-argument-as-a-chain-of-tests)) |
| A (`A`), B×3 (`B_x3`) | 1, Track R | Sequential chain; independent chains | Names only; values without vision or tournament | Grounding; structure vs sampling | Secondary |
| F, S\*-static (`F_dyn`, `S_star_static`) | Stretch | F: Stage 2 condition D plus three vision trajectories and meta-review, with motion-time evidence; S\*-static: S\* at t = 0 | As named | Extensions EXT-2, EXT-3 | Extension only |
| SC, Fn, Hi, Hi-obj, Hy, Hy−inv (`Q2_*`) | 2 | As defined above; Hy−inv is Hy with notifications off (re-verification and stale-marking stay on) | Gates, functional critic and ranker, no vision critic, in every organisation | Who owns global state; whether owners are notified | Descriptive; single primary estimate OC1-dynamic (dynamic cross-group conflicts), Hi vs Hy at N = 30 |

Study 2 equalises information: every owner reads, read-only, the route corridor, all light poses and all other objects' boxes (the source note's Hi withheld the route, which would have engineered the result; [research note](research/notes/gap_org_structures.md) §3.2; the note below says what the code sends). It runs on `apartment_v1` (indoor apartment) with the Clearpath Jackal. In every Study 1 run the coupling metrics are logged: **CM1**, the share of accepted patches whose events land in domains no object owner would hold (lighting, render, navigation), and **CM2**, the share that flip a gate outside the patch's own domain. Study 2's evidence, hypotheses, instance counts and result readings are in [04 §7](04_single_agent_failure_modes_and_ablations.md#7-hierarchical-vs-functional-vs-hybrid-construction-study-2); its orchestration protocol follows.

**The read-only corridor in Study 2's code (manager ruling, 25 Oct 2026, Q1 of [`study2_prompt_review_e2.md`](study2_prompt_review_e2.md)).** No role is sent a separate corridor, plan or constraint block. Every role reads the GoalSpec (whose start and goal regions bound the route) and the whole current draft, read-only beyond its write scope: the robots' spawns, goals and waypoints, every light pose and every object's box. That is the read-only corridor of the paragraph above. A role's `rationale` is recorded, never sent to another role. Hy's "services publish constraints that owners must satisfy" (the table below) has no channel of its own: a service reaches an owner through a typed request (one hop, at most two per unit, which the owner may answer with a patch or decline) and through the DiffEngine's notifications of the merged draft's events; a failing merge goes to Composition's tie-break. Nothing obliges an owner to satisfy a request. Listed in the Prereg-2 checklist (§3.2 item 6) as a design judgment for the operator's approval.

### 4.5 Study 2 orchestration protocol

Study 2's orchestrators (backlog item S3-B22) are code; the roles they call are model contexts. In Study 2, "Supervisor", "Composition" and "lighting service" name **model construction contexts with write scopes**, not deterministic services: the merges, routing, events and call budgets around them are code, and the run scheduler ([§9](#9-run-scheduler-code-and-budget-accounting)) is code in every organisation. The protocol adapts the research note's design ([research note](research/notes/gap_org_structures.md) §3.2–§3.3) to the equalised information policy above.

| Organisation | Roles (six in every decomposition) and write scope ([§7.4](#74-write-maps)) | Initial authoring sequence | Repair routing | Conflict rule | Coordination-call limit |
|---|---|---|---|---|---|
| SC | One construction context; writes everything | Drafts, runs the shared pre-check, self-revises within the call cap | All findings to the one context | None needed | None beyond the call caps |
| Fn | Layout, Placement, Motion, Physics, Lighting, Camera (by prefix) | Fixed blackboard order Layout → Placement → Motion → Physics → Lighting → Camera; the pre-check runs after Placement and after Motion, and a failure goes back to the owning role | The blame map's pointer hints route each finding to the owning roles, which run in the same fixed order | A role cannot write an earlier role's prefix; it files a typed request through the router (one hop) | ≤ 2 pre-check bounce calls |
| Hi | Supervisor; three zone owners Z1–Z3; robot owner; lights owner | Supervisor plans inventory, zones and globals → zone, robot and lights owners draft in parallel from one snapshot → deterministic union merge → at most one Supervisor review of the merge | The router sends each finding to the owner of the hinted prefix; no peer messages | The Supervisor arbitrates through its own prefixes; the validator rejects out-of-zone placements (manager ruling, 25 Oct 2026, consistent with §7.4 item 2 and the code; it read "by changing zones") | ≤ 1 Supervisor review |
| Hi-obj (N = 5) | Supervisor (shell, robot, lights, navigation); five object owners | As Hi | As Hi | As Hi | ≤ 1 Supervisor review |
| Hy | Composition; lighting service; robot owner; three zone owners | Composition plans → zone owners, robot owner and lighting service draft in parallel from one snapshot → union merge → the DiffEngine computes events on the merged spec → each notified service or owner replies `ack` or a patch to its own prefix | The router sends each finding to every role that owns a hinted prefix ([§8.5](#85-blame-map-and-attribution-correctness)); the same event cascade follows | Services publish constraints (corridor, light requirements) that owners must satisfy; Composition breaks ties | ≤ 2 event calls |
| Hy−inv | As Hy | As Hy, but no notifications after the merge (events are still computed, logged and used for stale-marking) | As Hy | As Hy | None (no notifications are sent) |

Held for every organisation: construction call caps of 8 per root and 4 per child; at most 2M input and 320k output construction tokens per run (DEC-45, 21 Oct 2026: four times the DeepSeek-era 500k and 80k, which Claude Haiku 5.5's thinking spent on the two roots alone); 8 in-loop executions and 3 replays; verification by gates, the functional critic and the ranker, with no vision critic. Two details are design judgments fixed in Prereg-2 (the second preregistration): **roots and children per run** (proposed: 2 roots and at most 6 children, as in the research note's §3.3), and the **event message** an Hy role receives (event type, spec pointer, before and after fragment hashes, source role and candidate id). Notifications fire after the merge of each root or child and before its Unity job, so an acknowledged event costs no execution (design judgment, fixed in Prereg-2).

---

## 5. How agents add scenes, objects and properties

> "think how we use multiple agents to add scenes, objects, and their properties" ([brief](research/BRIEF.md), B2)

### 5.1 Who writes what, at which level

| Level | Study 1 writer | Study 2 Hy writer | Typed operation | Build phase |
|---|---|---|---|---|
| Scene | Planner | Composition | `/shell` (`RoomShellSpec` or `YardShellSpec`, with thresholds, curbs, ramps), `/zones` and membership, `/motifs` (`MotifCall`, expanded deterministically; no model writes member coordinates; [research note](research/notes/gap_template_learning.md) §4) | P1–P2 |
| Object | Planner, evolution | Zone owners | `add_object`, `move_object`, `remove_object` (never on protected ids), `apply_motif` from the admitted catalogue | P2, P5 |
| Per-object property | Planner, evolution | Owner per `RoleWriteMap` | `replace` on `/objects/{id}/{transform, support, physics{role, mass_kg, material}, render{cast_shadows, receive_shadows, material_variant}, nav, motion}` | P2–P5 |
| Robot property | Planner, evolution | Robot owner | `/robots/{id}/{spawn, goal, waypoints, max_speed_m_s, payload, params{base_offset_m, wheel_friction}}` within the GoalSpec regions | P5 |
| Global property | Planner, evolution | Lighting service; Composition for navigation | `/lighting/*` (sun, lights, URP shadow distance and cascades, exposure), `/navigation/include_layers` | P4, P6 |
| Never writable | None | None | Physics and Time settings, layer collision matrix, friction-combine mode of admitted physics materials, measurement cameras, capture profile, tests, thresholds, driver gains, NavMesh agent types and radii, episode protocol | Template (hashed) |

Objects enter only as admitted catalogue ids; numeric fields are bounded ([§7](#7-scenespec-v2-goalspec-v2-and-the-typed-patch-protocol)). Physical, material and robot parameters are writable so that every seeded defect ([05](05_environments_assets_and_benchmarks.md#9-seeded-defect-library)) is repairable through the spec: a foot offset, wheel friction, payload, carving role or shadow flag is a field, not code.

**Adding a scene: an instance or a family.** "Adding a scene" has two meanings here. A new scene *instance* is what every run produces: agents write the scene level of the table above (`/shell`, `/zones`, `/motifs`) on a frozen family template, and the builder turns the spec into a Unity scene. A new scene *family* (a room or yard template with its owned shell, admitted catalogue, gate set in the `test_profile` registry ([05 §10.1](05_environments_assets_and_benchmarks.md#101-the-test_profile-registry)) and defect fixtures) is engineering work done offline, outside any campaign: E2 (the Unity and evaluation engineer) builds `apartment_v1` and `street_yard_v1` as backlog items S3-B28 and S3-B34 ([07 §3.2](07_work_plan_timeline_and_risks.md#32-e2-lane-unity-evidence-evaluation)). Agents reach a family only indirectly: Asset Scout candidates that the operator admits are baked into its catalogue, and Template Scout fragments enter the hashed template catalogue ([§11.3](#113-admission-workflow), [§12](#12-learning-from-templates-and-open-source-projects)). No agent creates a family, because the family fixes the hashed settings, gates and fixtures that every cell must share (design judgment).

### 5.2 Worked flow: one indoor prompt

Prompt: *"The Jackal carries a parcel from the hall to the kitchen in late-afternoon light through the west window; a cleaning cart crosses the hallway on its way to the store room; the robot's shadow should be visible from the doorway camera."*

1. **Goal compiler (once per task).** GoalSpec v2: required entities (Jackal, cart, hall, kitchen, store room, west window); relations (the cart's path crosses the hall corridor; the kitchen table is near the window); dynamic requirements (arrival within 30 s; sun pose fixed for the episode); obligations **OB-MOVE** (the cart keeps moving and crosses the corridor), **OB-LIGHT** (sun pose), **OB-SHADOW** (robot shadow visible in `doorway_fixed`; hard only if rendered-shadow presence is validated) and **OB-ROBOT** (robot type, start and goal regions); `protected_ids` = {`jackal_0`, `cart_01`}, so `cart_01` cannot be removed, its `motion.kind` and `physics.role` are locked, and its `nav.role` may not become `ignored` ([§7.2](#72-scenario-obligations)). The operator (OP) reviews and freezes it for all cells.
2. **Three planners (round 0).** The motif-grounded, constraint-decomposition and coverage-expansion planners each emit a root: rooms with 1.0 m doors on the route; `apply_motif(AgainstWall)` for kitchen units; `add_object` for table, chairs and the cart with `motion.kind = scripted_path`; waypoints and payload; the sun and two point lights.
3. **Validation.** Each root is applied to a copy and checked for write permission, schema, catalogue, bounds, protected ids, repeats and the shared pre-check ([§7.6](#76-validation)); failures return typed errors without a Unity job.
4. **Build and verify.** The builder runs phases P0–P9 ([§8.1](#81-build-phases-p0-to-p9)); the Python verifier recomputes every static gate, dynamic gate and obligation from the bytes.
5. **Critique.** The functional critic reports motion-time metric DM3 (navigation: blocked or stuck) failing as stuck from `t_first` = 6.2 s: the cart parks across the hall with carving off; the blame map supplies `/objects/cart_01/nav/role`. The vision critic sees probe frames around 6.2 s.
6. **Evolution.** It proposes a child with `nav.role = obstacle_carving`, or one with a parking pose outside the corridor. Stopping the cart is unavailable because OB-MOVE and the protected-id locks forbid changing a protected mover's `motion.kind`. Whether a route remains around a carving cart is decided by the rebuild, not by the agent.
7. **Invalidation.** The DiffEngine emits `NAV_ROLE_CHANGED` (or `MOTION_CHANGED` for a new parking pose); findings that depended on those fields are marked stale and never reach the ranker or evolution; the child is rebuilt and re-verified on **all** gates.
8. **Ranking and replay.** The ranker compares visible-valid candidates in both orders and fits a Bradley–Terry–Luce (BTL) model; the winner is replayed on seeds [11, 22, 33] (DVC) and, for Track G, on [44, 55, 66] with wider jitter and a swapped controller on seed 66 (DVC-heldout).

### 5.3 The same prompt under the ownership hybrid

Under Hy (an illustration of the write map in [§7.4](#74-write-maps)), Composition writes rooms, doors, zones, the kitchen motif, `/navigation` and every object's `nav` role; zone owners Z1–Z3 write the table, chairs and cart (asset ids, poses, supports, materials, physics roles, the cart's path); the lighting service writes the sun, lights, URP shadow settings, exposure and every `cast_shadows`/`receive_shadows` flag; the robot owner writes the Jackal's route, speed, payload and friction. Owners draft in parallel from one snapshot and a deterministic union merge forms the candidate; the cart's path raises `MOTION_CHANGED`, which notifies the lighting service, Composition and owners in the new corridor. The blame map routes the DM3 finding to the cart's zone owner (for `/objects/cart_01/motion`) and to Composition (for `/objects/cart_01/nav/role`); each may patch only its own prefix, and Composition acts within its event-call budget ([§4.5](#45-study-2-orchestration-protocol), [§8.5](#85-blame-map-and-attribution-correctness)). This crossing of ownership is what Study 2's conflict and invalidation-miss metrics measure.

---

## 6. Role catalogue

All model roles, including Study 2's construction roles and the scouts, use `deepseek-flash`, served as DeepSeek-V4.1-Flash since 2026-09-10, with tool choice `auto` (forced tool choice is rejected in thinking mode; [research note](research/notes/gap_single_agent_control.md) §1). Stage 2's per-role settings are identical in every cell: effort `high` and 8,192 output tokens, except the functional critic (4,096) and the ranker (effort `max`, 1,024) ([research note](research/notes/scenelab_stage2_map.md) §2). Served model string, request id, and reasoning and output tokens are logged per call; every claim is scoped "with DeepSeek-V4.1-Flash" (KD13). Claude Haiku 5.5 is used only offline (judge swap, failure-mode annotation) and as generator in extension EXT-0.

### 6.1 Catalogue table

| Role | Unity subsystem (via spec) | Inputs → output contract | Write scope | Evidence produced | Settings | Cells |
|---|---|---|---|---|---|---|
| Goal compiler | None | Prompt → `GoalSpec v2`; once per task; reviewed by OP (Track G) or defect-blind rater RB (Track R); frozen and shared | None | Frozen GoalSpec hash | high / 8,192 | All |
| Planner ×3 strategies | Composition, objects, lights, route, render | Prompt, GoalSpec, catalogue, motif schemas → `SceneSpec v2` root | All construction prefixes | Root, validation result | high / 8,192 | Track G: MA and MA-static (×3 strategies; S\*-struct issues the same three prompts in its own context; MA-1shot replays MA's round-0 leader). Prevalence arm (16 prompts written without the hazard template): one MA-static root per prompt. Study 3b: 2 roots per prompt and arm. Not used on Track R: every cell, including A and B×3, starts from the shared seeded root |
| Functional critic | Physics, navigation, lighting (read-only) | `HardGateReport v2`, motion summaries, stale marks → `Critique{findings[{gate_id, pointer_hint, observed, expected, t_first, evidence_ids}]}`; no call when all gates pass | None | Cited findings with `depends_on` | high / 4,096 | MA family (at each cell's evidence level), B×3 |
| Vision critic (one trajectory) | Rendering (read-only) | Canonical frames, luminance, violation-time probe frames (MA) or t = 0 frames → ordinal rubric, cited frames, `evidence_sufficiency` | None | Frame-cited findings | high / 8,192 | MA family |
| Evolution | All construction prefixes | Parent, non-stale findings, allowlist, constrained values → `MutationProposal v2` | Allowlisted; add and remove except protected ids | Proposal, conformance record | high / 8,192 | A (debug from gate names), B×3, MA family |
| Ranker | None | Gate-eligible pairs, fixed frame set, metric vectors → `ComparisonRecord` in both orders → BTL | None | Comparisons, order consistency | max / 1,024 | MA family |
| S\* | All | Same evidence through 9 tools; free lineage; evidence pulled | All construction prefixes | Turn and masking logs | high / 8,192 per turn | S\* |
| S\*-struct | All | S\*'s tools and caps with MA's workflow imposed; critic inputs pushed | All construction prefixes | Turn log, own critiques | high / 8,192 per turn | S\*-struct |
| Composition planner (Fn Layout, Hi and Hi-obj Supervisor, Hy Composition) | Shell, zones, navigation | GoalSpec, catalogue, motif schemas, read-only corridor, light poses, others' boxes, routed findings → patches to own prefixes; Hi and Hi-obj also one merge review | `/shell`, `/zones`, `/motifs` and, per [§7.4](#74-write-maps), navigation and Hi-obj globals | Patches, review verdicts, event acknowledgements | high / 8,192 (design judgment) | Study 2: Fn, Hi, Hi-obj, Hy, Hy−inv |
| Zone owner Z1–Z3 (Hi, Hy) or object owner (Hi-obj) | Prefab-bounded objects | Own zone's or object's subtree, read-only corridor, light poses, others' boxes, routed findings → patches | `/objects/{id}/…` for objects in its zone (or its object), per [§7.4](#74-write-maps) | Patches, event acknowledgements | high / 8,192 (design judgment) | Study 2: Hi, Hi-obj, Hy, Hy−inv |
| Robot owner (Hi, Hy) | Robot drivers (parameters) | Robot section, corridor, light poses, others' boxes, routed findings → patches | `/robots/*` except `render` in Hy | Patches, event acknowledgements | high / 8,192 (design judgment) | Study 2: Hi, Hy, Hy−inv |
| Lighting role (Fn Lighting, Hi lights owner, Hy lighting service) | URP lighting and shadows | Light poses, shadow flags, corridor, others' boxes, routed findings → patches | `/lighting/*`; in Fn and Hy also every shadow flag | Patches, event acknowledgements | high / 8,192 (design judgment) | Study 2: Fn, Hi, Hy, Hy−inv |
| Fn Placement, Motion, Physics, Camera | One function each, all objects | Blackboard (whole spec), routed findings → patches | Per the Fn column of [§7.4](#74-write-maps) | Patches, bounce responses | high / 8,192 (design judgment) | Study 2: Fn |
| Asset Scout | Asset sources, offline | `AssetNeed` → at most 3 cited `AssetRecord` drafts or `INSUFFICIENT_EVIDENCE`; Store search strings for a human | None (proposes) | Citations with retrieval hashes | `deepseek-flash`, high / 8,192; identical in all three Study 3a arms | Operator time; Study 3a |
| Asset Surveyor | Asset sources, offline | Drafts → `SurveyReport`; re-checks citations | None | Licence-text hashes, dimension checks | As Asset Scout | Operator time; Study 3a |
| Template Scout + owned `TemplateExtractor` | Templates and open-source projects, offline | Source → `TemplateRecord` plus SceneSpec v2 fragments or motif parameters | None (proposes) | Fragment and leakage hashes | As Asset Scout | Operator time; Study 3b pools |
| Operator (OP) | Store boundary, admission | Admissions, Track G GoalSpec sign-off, typed `Deviation` | Catalogue, offline only | Admission records, human minutes | Human | All |

Stage 2 roles not used in the loop: the implementation agent (deterministic builder only), documentation search (off in Study 1), the meta-reviewer (offline and in stretch cell F), and the final visual assessor V (descriptive only, never in DVC).

### 6.2 Role cards

**Goal compiler.** Fixes what the scene must contain: hard constraints, per-object relations, `protected_ids` with locked fields, dynamic requirements, obligations, `test_profile` and required views. Writes nothing in the scene. Compiling once and sharing the frozen result removes goal interpretation as a between-cell variable.

**Planners.** Three strategy prompts that differ only in approach: motif-grounded (start from admitted motifs), constraint-decomposition (satisfy relations one by one), coverage-expansion (vary layout to cover the obligations). Never see defect labels, gate code or other runs. Counter mode collapse (failure mode FM6, as in Co-Scientist's multiple generation strategies); S\*-struct gets the same three prompts. Their isolated effect is identified only if extension EXT-7 (MA with a single strategy) runs.

**Functional critic.** Reads the gate report (observed vs expected, `t_first`, pair or caster ids, pointer hints, stale marks) and the same motion summaries S\* reads. Can never mark a failed gate as passed. Each finding records what it depends on for the assumption ledger. Addresses unverified self-assessment (FM1) and static reasoning about dynamics (FM3).

**Vision critic.** Reads canonical frames and, in MA, probe frames around each violation's `t_first`. Addresses text-blind defects (FM2; in Stage 2, ±3.5 EV (exposure value) errors passed luminance ratios). Its in-loop effect is identified only by extension EXT-8 (MA without the vision critic); its recall is measured offline.

**Evolution.** Emits `MutationProposal v2{kind, operator, hypothesis, patches[], declared_events[], predicted_metric, target_value, evidence_ids}` against an immutable parent. The conformance check compares declared with computed events and predicted with measured metrics (a proxy for reasoning–action mismatch, FM11). Immutable children with a stated operator follow Co-Scientist's never-overwrite evolution and guard against regressions (FM5).

**Ranker.** Compares gate-eligible pairs in both orders on a fixed frame set and metric vectors; never sees lineage, cell or strategy; cannot admit a candidate failing a visible gate. BTL aggregation follows Robin. Addresses selection failure and judge bias (FM7).

**S\*.** One free context with 9 tools: `list_candidates` (with events and stale marks), `validate_patch`, `submit_job`, `read_gate_report` (with pointer hints), `read_telemetry_summary` (same summariser, at most 100 raw rows), `view_frames`, `read_mask_stats`, `read_logs`, `submit_final` ([research note](research/notes/gap_single_agent_control.md) §2.2, without `search_docs`). S\* has no planner: on Track G it proposes a root through `validate_patch` with a whole SceneSpec v2 and no parent, checked as a planner's root is (validate_root); on Track R there are no roots from nothing (design judgment, 21 Oct 2026: the tool count stays nine). Input cap 256k tokens (operator decision OD-17); old outputs are masked deterministically only on overflow (next request above 200k tokens or 40 MiB), logged, never model-summarised. Stops on an accepted `submit_final` or 60 turns.

**S\*-struct.** S\*'s prompt (built from MA's frozen role prompts and rubrics), tools and caps, with MA's workflow imposed: three strategy roots in round 0; after every execution the harness **appends** the functional critic's input bundle and the violation-time probe frames; each round its own critique, at most two parents and three children; MA's stop rule; its own selection among visible-valid candidates, else the highest deterministic score. It is the C2 comparator. The run scheduler that drives MA drives S\*-struct; each role call is a phase in its one context (the harness names the role's section of the prompt; a root or child is the phase's first `validate_patch`, a critique a turn without a tool call, a ranking a JSON reply), and the scheduler validates and executes as it does for MA (`runs_v2.struct_roles`, S3-B15).

**Study 2 construction roles.** A composition planner (Layout in Fn, Supervisor in Hi and Hi-obj, Composition in Hy), zone owners or object owners, a robot owner, a lighting owner, service or role, and Fn's Placement, Motion, Physics and Camera roles; prefixes in [§7.4](#74-write-maps), call order, routing and conflict rules in [§4.5](#45-study-2-orchestration-protocol). Each is a model context with a write scope, including the "Supervisor" and the "lighting service"; none controls rounds, selection or budgets, which stay in code. Every role sees the GoalSpec, its own prefixes, the read-only corridor, all light poses, all boxes and the findings routed to it; none sees other runs or defect metadata.

**Asset Scout, Asset Surveyor, Template Scout.** Offline roles that never run inside an experimental run, never touch the Asset Store and never write the catalogue ([§11](#11-asset-template-and-open-source-scouts-asset-admission), [§12](#12-learning-from-templates-and-open-source-projects)). Scout and Surveyor mirror Robin's Crow and Falcon (cited answers with an abstain path; a deeper report that re-checks them); the Template Scout turns the AI Scientist's template mode into data. They address asset and licence hallucination (FM4).

**Operator (OP).** The principal investigator at the boundaries: Track G GoalSpec sign-off, every admission, spike and fallback choices through operator decisions OD-1 to OD-20 ([07](07_work_plan_timeline_and_risks.md#7-operator-decisions-and-deadlines)), and typed `Deviation` records. Human minutes are logged; any manual edit inside a run disqualifies it.

### 6.3 Non-model components and what separates MA from S\*-struct

Shared by every cell (KD3): validator and shared pre-check; builder and observation (P0–P9); verifier; DiffEngine, event router, assumption ledger and blame map; patch ledger (repeats denied and counted); conformance check; scheduler and campaign runner; replay; bundle exporter and `verify-bundle`. None calls a model. A continuous-integration check (backlog item S3-B21) proves that the shared Study 1 modules (validator, verifier, DiffEngine and gates) are byte-identical across the Study 1 and Study 2–3 build tags; the Study 2 orchestrators are added on the second tag.

Between MA and S\*-struct only **context separation with information scoping** and **critic concurrency** (wall clock only) differ; everything else is identical, so a C2 result is worded as an effect of separate contexts, never of "more agents" in general.

---

## 7. SceneSpec v2, GoalSpec v2 and the typed patch protocol

Collections are id-keyed maps, so JSON pointers survive adding and removing objects; the builder names GameObjects `obj:<id>` and logs `hierarchy.json`; models keep Stage 2's `extra="forbid"`, finite bounded floats and metres ([research note](research/notes/scenelab_stage2_map.md) §10.2).

### 7.1 Schema sketch

```
SceneSpec v2 {
  schema_version "2.0", scene_id, family: pipe_v1|apartment_v1|street_yard_v1, units "m", render_pipeline "URP", seed,
  template_ref {template_sha256, library_snapshot_sha256, catalogue_sha256},
  shell: PipeSpec | RoomShellSpec{rooms{id: polygon, height_m}, openings{id: wall_ref, width_m, height_m},
                                  features{id: {kind: threshold|ramp, pose, height_m|slope_deg}}}
                  | YardShellSpec{extent_m, tile_grid{cell: tile_id, rot}, features{id: {kind: curb|ramp, pose, height_m|slope_deg}}},
  zones {zone_id: {aabb_xz, owner_role}},
  objects {id: {asset_id, zone_id, transform {position, yaw_deg, uniform_scale ∈ [0.8,1.25]},
      support {kind: floor|instance|wall, ref_id},
      physics {role: static|kinematic_mover|dynamic_prop, mass_kg, material ∈ admitted PhysicsMaterial ids},
      render {cast_shadows: on|off, receive_shadows, material_variant ∈ catalogue variants},
      nav {role: obstacle_static|obstacle_carving|ignored},
      motion {kind: none|scripted_path|hinge, keyframes[(t_s, pose)]}}},
  robots {id: {prefab_id: jackal_ab_v1|humanoid_kin_v1, driver, spawn, goal, waypoints, max_speed_m_s,
      payload {mass_kg, com_height_m}, params {base_offset_m ∈ [−0.10,0.10] (humanoid), wheel_friction ∈ [0.1,1.5] (Jackal)},
      render {cast_shadows}}},
  lighting {mode "realtime_only", sun {azimuth_deg, elevation_deg, intensity, shadows, attach_to: world|<id>},
      lights {id: {type: point|spot, pose, attach_to, range_m, intensity, spot_angle_deg, shadows}},
      urp {shadow_distance_m ∈ [5,150], cascade_count ∈ {1..4}}, exposure {fixed_ev ∈ [−4,4]}},
  navigation {include_layers[]},          # agent types and radii are template-owned per robot prefab
  motifs {id: MotifCall{motif: Row|AgainstWall|TileGrid, anchor_ref, params}},
  presentation_camera CameraSpec,         # writable; never read by any gate
  provenance {exemplar_ids[], asset_ids[]} }

GoalSpec v2 { hard_constraints[], relations[{kind: on|near|facing|between|clear_path, a, b, params}],
  protected_ids[], dynamic_requirements[{kind: arrival|light_fixed|shadow_visible, params}],
  obligations[{id: OB-MOVE|OB-PROX|OB-LIGHT|OB-SHADOW|OB-ROBOT, subject_ids, params}], test_profile, required_views }
```

Lighting is realtime-only, so no lightmap can go stale. `test_profile` keys a gate registry by family and robot. Motifs are limited to Row, AgainstWall and TileGrid by build cut BC3 ([07](07_work_plan_timeline_and_risks.md#43-build-cut-ladder-bc1bc7)).

### 7.2 Scenario obligations

The motion-time metrics are **DM1–DM6**: DM1 shadows (DM1a presence, DM1b ghost, DM1c bearing and temporal ratio, DM1d renderer–geometry agreement, deferred until after Prereg-1 by build cut BC1), DM2 collisions (DM2a robot–obstacle, DM2b limb and hand–prop), DM3 navigation (blocked, stuck, staleness), DM4 feet (DM4a skating, DM4b floor penetration), DM5 Jackal tip-over, DM6 wheel slip (soft, deferred by BC1); algorithms are in [05](05_environments_assets_and_benchmarks.md#11-motion-time-metric-algorithms). Obligations are compiled from the prompt, frozen with the GoalSpec and checked from telemetry on every replay as hard gates inside DVC:

| Obligation | Check |
|---|---|
| OB-MOVE | Each requested mover keeps `motion.kind ≠ none`, and its swept box comes within the robot-corridor half-width of the executed robot path at some time |
| OB-PROX | Requested route–object proximity (for example "within 0.5 m of at least 2 objects") holds on the executed path |
| OB-LIGHT | Prompt-placed lights stay within 0.05 m and 2° of their GoalSpec pose at t = 0 (design judgment); LPI covers the episode (every light the GoalSpec fixes moves < 0.01 m and < 0.5°; design judgment) |
| OB-SHADOW | Requested shadows visible in the named camera; hard only if DM1a passes its promotion rule, otherwise soft and outside DVC |
| OB-ROBOT | Robot type, start region and goal region unchanged |

**Proposed extensions** (design judgment, [05 §10.3](05_environments_assets_and_benchmarks.md#103-scenario-obligations); frozen in Prereg-1): a prompt-requested shell feature (curb, ramp, threshold) is an OB-PROX subject (the executed path must cross it) and joins `protected_ids` (removal or kind change denied; height or slope writable within the GoalSpec range); OB-ROBOT also requires a prompt-requested payload to stay present (mass > 0). Without them, a hazard the task requires (a curb on a Track G route, a seeded Track R defect) could be "repaired" by deleting it or routing around it.

`protected_ids` also lock `motion.kind` and `physics.role` of protected movers and forbid setting their `nav.role` to `ignored`; switching between `obstacle_static` and `obstacle_carving` stays allowed, which is what makes the carving repair in [§5.2](#52-worked-flow-one-indoor-prompt) legal. **IDR** (intent-drift rate: the share of motion, navigation, render and physics fields of protected objects that differ between the selected candidate and its root) is logged per cell.

### 7.3 Patch operations

`ScenePatch v2` supports `replace`, `add` and `remove` on allowlisted pointer patterns, plus typed `add_object` (catalogue id, zone, pose, support, default sections), `remove_object` (denied for protected ids), `move_object` (pose and support only) and `apply_motif`. The DiffEngine computes each patch's true events; a mismatch with `declared_events` is logged as a conformance failure but **not denied**, because S\* has no counterpart obligation and a denial would penalise MA only; Study 2 applies the same rule to every organisation (design judgment).

```
ScenePatch v2 { parent_id, declared_events[],
  ops[ {op: replace|add|remove, path, value}
     | add_object{id, asset_id, zone_id, transform, support}
     | remove_object{id}
     | move_object{id, transform, support?}
     | apply_motif{id, MotifCall} ] }
```

Rules (design judgment; fixed with the schema and validator in backlog item S3-B08):

- **Ids.** The proposer supplies each new object or motif id; the validator rejects a collision with an existing id. Sections not given in `add_object` take the catalogue entry's defaults.
- **References.** `remove_object` is denied with a typed error while any other object's `support.ref_id`, a light's `attach_to`, a motif's `anchor_ref` or a GoalSpec relation references the id, unless the same patch re-points or removes the referrer. `move_object` keeps references and changes only pose and support.
- **Motif members.** Objects expanded from a motif get deterministic ids `<motif_id>/<k>`, are logged in `hierarchy.json` and are read-only; a blame-map pointer hint that lands on a member is redirected to `/motifs/<motif_id>/params`.
- **Typed errors** returned without a Unity job, at least: `ACCESS_DENIED` (prefix not in the role's write map), `SPEC_INVALID` (schema or bounds; counted as the spec-invalid rate for failure mode FM4 in [04](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy)), `UNKNOWN_ASSET`, `ID_COLLISION`, `DANGLING_REFERENCE`, `PROTECTED_ID`, `REPEAT` and `PRECHECK_FAIL`.

### 7.4 Write maps

`RoleWriteMap` assigns each prefix to exactly one role per organisation; the Study 1 planner and evolution, SC, S\* and S\*-struct write everything ([research note](research/notes/gap_org_structures.md) §3.1, adapted).

| Prefix | Fn | Hi | Hi-obj (N = 5) | Hy |
|---|---|---|---|---|
| `/shell`, `/zones`, membership, `/motifs`, `/presentation_camera` | Layout / Camera | Supervisor | Supervisor | Composition |
| `/objects/*/{asset_id, transform, support, render/material_variant}` | Placement | Zone owner | Object owner | Zone owner |
| `/objects/*/{physics, motion}` | Physics / Motion | Zone owner | Object owner | Zone owner |
| `/objects/*/render/{cast_shadows, receive_shadows}`, `/robots/*/render` | Lighting | Zone owner / robot owner | Object owner / Supervisor | **Lighting service** |
| `/lighting/*` | Lighting | Lights owner | Supervisor | **Lighting service** |
| `/objects/*/nav`, `/navigation` | Motion | Supervisor | Supervisor | Composition |
| `/robots/*/{params, payload}` | Physics | Robot owner | Supervisor | Robot owner |
| `/robots/*/{spawn, goal, waypoints, max_speed_m_s}` | Motion | Robot owner | Supervisor | Robot owner |

**Zone-scoped access.** Who may write `/objects/{id}/…` in Hi and Hy depends on the object's zone, not on the pointer alone, so the access check resolves it in three steps (design judgment, after the research note's out-of-envelope rule, [research note](research/notes/gap_org_structures.md) §3.2; fixed in Prereg-2):

1. The check resolves `/objects/{id}/…` to the owner of `objects[id].zone_id` in the **parent** spec (Hi, Hy), or to the object's own owner (Hi-obj). The same resolution routes blame-map findings.
2. A zone owner's `add_object` must set `zone_id` to its own zone. `zone_id`, `/zones/*` and membership are writable only by the Supervisor (Hi, Hi-obj) or Composition (Hy); in Study 2 membership comes from each prompt's frozen reference partition.
3. Validation step 1b ([§7.6](#76-validation)) rejects a zone owner's placement whose footprint leaves its zone's `aabb_xz`.

### 7.5 Allowlists and constrained values

A cell's allowlist is the union of its roles' prefixes; values are constrained by schema bounds and the catalogue. Evolution, S\* and S\*-struct receive the same allowlist and the parent's current values, which fixes a Stage 2 real-run defect in which evolution was never told the goal constraints ([research note](research/notes/scenelab_stage2_map.md) §8).

### 7.6 Validation

Identical in every cell, before any Unity job: (1) write permission against the `RoleWriteMap`; (1b) in Study 2 zone organisations, zone-scoped access and zone containment ([§7.4](#74-write-maps)); (2) apply to a copy; (3) schema; (4) catalogue; (5) bounds; (6) `protected_ids` (removal and locked-field changes denied); (7) patch-ledger repeat check (denied and counted; a repeat is a patch whose resulting child spec has the same canonical hash as any earlier candidate in the run, so reworded but identical patches are caught; design judgment); (8) **shared pre-check**: box overlap above 0.01 m at t = 0, out of bounds, support, and **straight** route-corridor clearance at t = 0 (half-width = robot half-width + 0.05 m), deliberately with no turn sweep, mover schedule or lighting lint; (9) immutable child with `parent_id` and `root_id`. Passing the pre-check defines "pre-check-invisible" for the defect lintability classes ([05](05_environments_assets_and_benchmarks.md#91-lintability-classes-and-expected-repairers)): VIS-0 (visible in t = 0 evidence or the pre-check), LINT-spec (caught by a spec-structure lint), LINT-geom (caught by a geometric or kinematic lint) and EMERGENT (depends on physics or animation outcomes), and keeping it minimal lets the frozen lint suite and kinematic simulator of offline study O7 act as a separate competitor ([06](06_evaluation_protocol.md#10-offline-studies-scaling-curves-and-pareto-reporting)).

---

## 8. Build phases and the invalidation protocol

### 8.1 Build phases P0 to P9

| Phase | Deterministic action (logged in `build_phases.json`) |
|---|---|
| P0–P2 | Load the template and verify template and snapshot hashes; shell (rooms, openings, thresholds, curbs, ramps); static objects and motifs expanded under the episode seed; physics materials and material variants |
| P3 | `Physics.SyncTransforms()`; Unity-side cross-check of the Python pre-check |
| P4 | `NavMeshSurface.BuildNavMesh()` in EditMode over `include_layers`, with the template's per-robot agent type (Jackal radius at least chassis half-diagonal + 0.05 m; humanoid radius = measured swing envelope + 0.05 m) |
| P5 | Dynamic props, scripted movers (`NavMeshObstacle` carving per spec), robots with parameters and payload; one transform authority per mover |
| P6 | Lights; URP shadow distance and cascades applied **at runtime without persisting** (an in-memory pipeline-asset clone, or set-and-restore on `UniversalRenderPipelineAsset.shadowDistance`). Spike S-URP picks the route (to verify); exit = unchanged `run_smoke` hashes over 10 jobs with the applied value logged; otherwise build cut BC5 freezes `/lighting/urp/*` |
| P7–P8 | Template-owned measurement cameras; save; EditMode tests |
| P9 | PlayMode: 2 s pre-roll with robots and movers frozen (settle; static gates; design judgment, about +2 s per job), then a 30 s episode with `Time.captureDeltaTime = 0.02 = fixedDeltaTime` ([research note](research/notes/gap_motion_metrics.md) §3). In-loop episodes use seed 0 without jitter; replays use the jittered protocol ([05](05_environments_assets_and_benchmarks.md#13-determinism-and-replay-perturbations)) |

**From `nav.role` to layers, bake and obstacles (P4, P5).** SceneSpec v2 has no static-flag or layer field: the builder derives both from `nav.role`, and `/navigation/include_layers` may select only template-owned shell, floor and furniture layers (design judgment; confirmed in backlog items S3-B23 and S3-B29).

| `nav.role` | Static object (placed at P2) | Mover or dynamic prop (placed at P5) |
|---|---|---|
| `obstacle_static` | Template furniture layer, inside `include_layers`; baked at P4 as unwalkable | `NavMeshObstacle` with carving off: agents avoid it locally but "will not plan paths around it" ([research note](research/notes/gap_motion_metrics.md) §2.3) |
| `obstacle_carving` | Template layer outside the bake; `NavMeshObstacle` with carving on, added at P5 | `NavMeshObstacle` with carving on |
| `ignored` | Template layer outside `include_layers`; not baked; no obstacle | No `NavMeshObstacle` (not allowed for protected movers) |

Lighting is realtime-only, so no lightmap static flags exist; layer and bake membership change only through `nav.role` or `/navigation`, which is why the event `NAV_ROLE_CHANGED` ([§8.3](#83-invalidation-events)) replaces the research note's `STATIC_CHANGED` ([research note](research/notes/gap_org_structures.md) §3.2).

### 8.2 Why global results go stale

Every job rebuilds the scene, so what goes stale is agents' **assumptions** and reused **critiques** (design judgment). Because P4 bakes the NavMesh before P5 adds movers, one owner's per-object choice changes a global result: an obstacle with `nav.role = ignored` stays out of the bake; a mover without carving enters a corridor the NavMesh thinks free; `cast_shadows = off` changes the casters the shadow probes read at P9. Shadows are the clearest property that exists only after motion: a pose that is right at t = 0 can lose its shadow at t = 15 s because the robot drove beyond Max Distance from a fixed camera, or rotate every shadow because the sun was parented to a walking avatar.

### 8.3 Invalidation events

All cells log events and every child re-runs every gate. In MA, events void stale critiques and tell the critics what to re-examine; in Hy, they also notify owners and services.

| Event | Spec trigger | Forced re-checks | Hy notifies |
|---|---|---|---|
| `PLACEMENT_CHANGED` | `/objects/*/transform` or `support`, add or remove, `/shell/features` | Pre-check; DM1–DM3; OB-PROX | Composition, lighting service, robot owner if within 1.5 m of the corridor |
| `SHADOW_FLAGS_CHANGED` | `/*/render/{cast_shadows, receive_shadows}` | DM1; OB-SHADOW | Lighting service |
| `MATERIAL_CHANGED` | `/objects/*/render/material_variant` | Luminance and exposure; vision | Lighting service |
| `NAV_ROLE_CHANGED` | `/objects/*/nav`, `/navigation` | DM2, DM3 | Composition, robot owner |
| `PHYSICS_CHANGED` | `/objects/*/physics` | DM2; prop displacement; DM3 if in the corridor | Robot owner if in the corridor |
| `ROBOT_PARAMS_CHANGED` | `/robots/*/{params, payload}` | DM2a, DM3–DM6 | Robot owner; Composition (features) |
| `MOTION_CHANGED` | `/robots/*` route or speed; `/objects/*/motion` | DM1–DM6; OB-MOVE | Lighting service, Composition, owners in the new corridor |
| `LIGHT_CHANGED` | `/lighting` | DM1, LPI, OB-LIGHT, luminance | None (sink) |
| `ASSET_CHANGED` | `/objects/*/asset_id` | All | All services |
| `CAMERA_CHANGED` | `/presentation_camera` | None | None |

### 8.4 Assumption ledger

Each `Finding` stores `depends_on = [(pointer_prefix, fragment_sha256)]`. When a child changes the hash of a listed fragment, the finding is marked stale, and stale findings never feed the ranker, evolution or any meta-review. The ledger is shared by every cell; S\* and S\*-struct see stale marks through `list_candidates` and the pushed bundle. **Hy−inv** differs from Hy only in that owners and services are not notified, so the Study 2 contrast isolates the notification channel alone.

### 8.5 Blame map and attribution correctness

The deterministic blame map supplies `pointer_hint` in every cell and routes findings to owners in every Study 2 decomposition (the Hy column is shown; the general rule follows the table). G is the shadow probe's raw fade channel (0 = full realtime shadow, 1 = fully faded at or beyond Max Distance).

| Finding | Hy owner(s) | Pointer hint |
|---|---|---|
| DM2a (robot vs k) or DM2b (limb or hand vs k) | Robot owner + owner of k; Composition breaks ties | `/objects/k/transform`, `/robots/r/waypoints`, `/robots/r/max_speed_m_s` |
| DM2a in an in-place turn near an unbaked obstacle | Owner of k + Composition | `/objects/k/nav/role`, `/objects/k/transform` |
| DM1a fail, caster with `cast_shadows = off` | Lighting service | `/objects/k/render/cast_shadows` |
| DM1a fail with fade G > 0 over the caster footprint | Lighting service | `/lighting/urp/shadow_distance_m` |
| LPI fail or DM1c bearing error | Lighting service | `/lighting/sun/attach_to`, light pose |
| DM3 blocked at t = 0 | Composition + owner of the blocker | `/objects/k/nav`, `/navigation`, `/shell/openings` |
| DM3 stuck caused by a mover | Owner of the mover + Composition (for the `nav/role` hint; proposed amendment, see below) | `/objects/k/nav/role`, `/objects/k/motion` |
| DM3 stuck at a ramp, curb or threshold; DM5; DM6 | Robot owner (+ Composition for features) | `/robots/r/params`, `/robots/r/payload`, `/shell/features` |
| DM4b | Robot owner | `/robots/r/params/base_offset_m` |
| Any OB-* failure | Owner of the obligation's subject | Subject pointer |

**Routing rule for every organisation.** A finding goes to each role that owns, under that organisation's `RoleWriteMap` (with zone-scoped resolution, [§7.4](#74-write-maps)), a prefix of one of its pointer hints; the Hy column above is that rule applied to Hy. The design record ([spine v2](research/design_history/spine_v2.md) S3.6) names only the mover's owner in the row "DM3 stuck caused by a mover", although `/objects/*/nav` belongs to Composition in Hy, so the routed owner could not act on the carving hint. Adding Composition is a proposed amendment (design judgment), to be frozen in Prereg-2 ([§16](#16-decisions-and-open-items)).

**AC (attribution correctness)**, the share of findings whose first following patch touched the blamed prefix, is reported for every cell and organisation; the same pointers judge neglect (a visible failure reported at least one cycle before the end that no later patch targeted; [04](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy)).

---

## 9. Run scheduler (code) and budget accounting

The design record calls this layer the "Supervisor", after the supervisors of Co-Scientist and Robin; in SceneLab it is deterministic code, not a model, in every study (principle 7). Study 2's "Supervisor" role is a separate model context ([§4.5](#45-study-2-orchestration-protocol)).

### 9.1 Run scheduler

On Track G, round 0 produces three roots, one per strategy (MA: three planner contexts; S\*-struct: three prompts in one context). On Track R the seeded root is precomputed once per task with one seed-0 execution, shared by all cells and not counted against caps. A candidate is **eligible** (visible-valid) when it passes every gate visible to its cell ([§9.2](#92-stop-rule-and-visible-gates)). Each round: execute → verify → critique (MA: two critics at concurrency 2; S\*-struct: pushed bundle, own critique) → rank visible-valid candidates (MA: BTL ranker; S\*-struct: own choice) → at most three children from the top two parents: the ranker's top two visible-valid candidates; if fewer than two are visible-valid, the remaining parent slots go to the highest **Q_det** (the deterministic score defined in §9.2). This fallback is the normal case on Track R, where the seeded root fails a visible gate in MA. A child is a **debug** child when its parent failed a visible gate, otherwise a **refine** child; at most 2 debug descendants per root (Stage 2 policy, retained; [research note](research/notes/scenelab_stage2_map.md) §2). S\* is free within the same caps.

### 9.2 Stop rule and visible gates

A run stops at the first of: 8 in-loop executions; any cap; or a visible-valid candidate exists and the last round produced no higher **Q_det** (S\*: an accepted `submit_final` or the turn cap). Q_det (design judgment) is lexicographic: visible hard gates and obligations passed, then mean normalised soft-metric margin. Visible gates are: static, dynamic and obligations (MA, S\*, S\*-struct, B×3); static plus names and pass/fail of dynamic gates and dynamic obligations (MA-verdict); static and the t = 0 part of obligations (MA-static); compile errors and failed-gate names (A). The verifier always scores the full DVC set.

### 9.3 Selection and replays

Selection applies also when a cap binds: the BTL winner among visible-valid candidates, else the highest Q_det (MA family); the best of three chains (B×3); an accepted `submit_final`, else the last declared `best_so_far` (S\*) or the highest Q_det (S\*-struct); the last visible-valid, else the last candidate (A). A capped run is replayed like any other and scores DVC = 0 only if nothing was built. Replays run the selected candidate on seeds [11, 22, 33] in every cell and on [44, 55, 66] for Track G cells; MA-1shot replays MA's round-0 leader with no extra model calls. Replay worker-seconds are reserved outside the in-loop wall.

### 9.4 Budget accounting

Stage 2's machinery is inherited: permits reserved under a run-row lock, worker-second feasibility checked before each job, model calls reserved and ledgered, and `BUDGET_EXHAUSTED` naming the binding cap ([research note](research/notes/scenelab_stage2_map.md) §1, §10.1). Caps follow key decision KD7; full definitions are in [06](06_evaluation_protocol.md#3-equal-budget-definitions).

| Unit | Study 1 cap | Accounting |
|---|---|---|
| Executions | 8 in-loop + 3 replays (A ≤ 3; B×3 chains ≤ 3/3/2) | Per candidate |
| Unity worker-seconds | 11 × (timeout + 15); timeout = burn-in p99 × 1.15 | Each job reserves (timeout + 15) s before launch |
| In-loop wall | max(100 min, slowest cell's burn-in p99 × 1.15) | Wall-, turn- and cap-bound rates per cell |
| US$ | 10 at locked peak rates (not expected to bind) | Priced from `usage`, so time of day cannot change cost |
| Model calls | MA family ≤ 45; B×3 ≤ 18; A ≤ 8; S\* and S\*-struct 60 turns | Served model and request id per call |
| Tokens | Reported, not capped; S\* and S\*-struct ≤ 256k input per request | Cache hit, miss, output and reasoning tokens |

The paper says "matched on executions, worker-seconds and wall clock; tokens and dollars reported", never "compute-matched". Study 2 caps construction at 8 calls per root, 4 per child and 500k input / 80k output tokens per run, with a wall rule fixed in Prereg-2 (the second preregistration, Fri 8 Jan 2027, covering Studies 2 and 3).

### 9.5 Campaign runner

It extends `scenelab benchmark` (resumable fsynced ledger, randomised blocks, evaluation seed 20261004) with an unattended daemon (systemd services in a persistent X11 session on the Linux worker), `recover-run` at boot, the Stage 2 lease of exit gate X4 (only the owner process writes the active run), a morning summary and a daily integrity report pooled across cells (no outcomes). Blocks run in a preregistered stratified order so any prefix is balanced over family × track × robot. The runner refuses Study 2 and 3 configurations until the Prereg-2 hash is public, runs Study 1 only from the Prereg-1 build tag (first preregistration, Fri 11 Dec 2026), and stamps the build hash into every manifest. No model orders tasks.

---

## 10. Information policy, independence and leakage audit

### 10.1 What each role sees

| Role or cell | Sees | Never sees |
|---|---|---|
| Goal compiler | The prompt (on Track R, the clean prompt), catalogue and schemas | Defect lists, gate code |
| Planner | Prompt, GoalSpec, catalogue, motif schemas | Defect labels or parameters, gate code, other runs or cells |
| Study 2 owner or service | Own prefixes; read-only corridor, all light poses, all boxes; routed findings and event messages | Other runs; defect metadata |
| Asset Scout, Surveyor, Template Scout | `AssetNeed` or GoalSpec only | Gate targets, fixture constants, seeded-defect metadata |
| Critics | Evidence at the cell's level, spec, stale marks, GoalSpec | Final selection, labels, planner reasoning |
| Evolution | Cited findings, parent, allowlist, constrained values | Defect labels or target values (the DEC-9 lesson) |
| Ranker | Eligible pairs, fixed frame set | Lineage, cell, strategy |
| S\* | Everything MA's roles see, pulled through the same summarisers | Raw telemetry CSV (summaries or ≤ 100 rows), fixture files |
| S\*-struct | As S\*, with critic bundles and violation-time frames pushed after each execution | As S\* |
| MA-verdict | Static values, t = 0 frames, names and pass/fail of dynamic gates and obligations | Dynamic values, `t_first`, series, later probe frames |
| MA-static | Static values, t = 0 frames and probe | Anything about dynamic gates or obligations |
| A | Compile and import errors, names of failed gates | Values, frames, telemetry |

Gate names are generic (`H.dyn_robot_penetration`), and the final assessor V and all defect metadata are hidden from every role.

### 10.2 Independence rules

Scoping is enforced by each role's `InvocationContext`, not by prompt wording. No constructing role writes an instrument; a finding without `evidence_ids` is advisory: it is never passed to evolution as blocking and never affects selection (Stage 2 rule; [research note](research/notes/scenelab_stage2_map.md) §2); exemplar ids and template provenance never reach critics or evolution; S\* and S\*-struct contexts are managed only by deterministic masking on overflow, because a model-written summary would create a second context. Results are worded "single agent under deterministic context management".

### 10.3 Prompt-leakage audit

Preregistered and re-run in continuous integration after every prompt-hash change ([research note](research/notes/evaluation_methodology.md) §4.6; its role as a gate is in [06](06_evaluation_protocol.md#83-leakage-audit-as-a-gate)):

1. **Constant scan (L-gate, binary).** All role prompts, few-shot blocks, motif defaults, exemplars, tool descriptions and the S\* and S\*-struct system prompts are scanned against per-family lists of defect and threshold constants; a constant is allowed only when it arrives through the GoalSpec.
2. **Differential canary.** Each role names "the defect present" in defective and clean specs (including out-of-library defects) under its study prompt and under a neutral prompt; it fails only if the study prompt raises accuracy on library classes by at least 10 percentage points (at least 20 spec pairs per role).
3. **Rubric-to-defect-class table**, published with Prereg-1.
4. **Held-out classes.** D11 (an unbaked obstacle inside a turn sweep) and D12 (a curb or threshold above wheel reach) never appear in development agent runs, prompts or rubrics; their repair is reported separately.
5. **Defect-blind GoalSpecs.** Track R GoalSpecs are compiled from clean prompts and reviewed by RB; E2 (the Unity and evaluation engineer) diffs them against the defect list and re-derives any affected lintability label.
6. **"A sees nothing extra" regression test**, because Stage 2 once ignored its `rich_feedback` flag ([research note](research/notes/scenelab_stage2_map.md) §3).

---

## 11. Asset, template and open-source scouts; asset admission

> "The agents could also search for suitable models in the Unity Asset Store" ([brief](research/BRIEF.md), B4); "There are many assets available online and we can search and get some inspirations." (B12)

### 11.1 The Asset Store boundary

Agents **cannot** query the Unity Asset Store: there is no public catalogue or search API, and the Store terms, the Asset Store end-user licence agreement (EULA; updated 4 Dec 2024), ban access "through any automated means" (§3.3), gathering assets for datasets or AI inputs (§3.8(v)), and use "for data sets, in the creation process, or as inputs for artificial intelligence or machine learning model programs" (§2.2.1.1(g)) ([research note](research/notes/unity_mechanics.md) §7; [research note](research/notes/assets_robots_environments.md) §2). Applying §2.2.1.1(g) to a vision critic viewing renders is the plan's **conservative interpretation**, not settled law. Scouts query programmatic sources only and, for the Store, write search strings (or Editor Quick Search `store:` tokens) that a human may run by hand; Store assets serve only as human inspiration, recorded as recipes with hashes. Sketchfab (being wound down) and Quaternius (no redistribution) are not used.

**Starter Assets ambiguity (stated, not resolved).** The humanoid rig comes from the Store under a provider licence treated as the Unity Companion License (UCL), but the Store terms' §3.8 has no explicit carve-out, so its Tier-2 status is not certain under the plan's own reading. A CC0 Kenney rigged humanoid is qualified in week W1 in parallel with smoke test T8 (Starter Assets import and licence hash); the source is decided at gate G1a (Fri 6 Nov); OP may ask Unity in writing (operator decision OD-18).

### 11.2 Licence tiers

| Tier | Licences | Critic-visible | Repository and bundle |
|---|---|---|---|
| 1 | CC0, MIT-0, Apache-2.0, BSD-3 | Yes | Yes, with licence texts |
| 2 | UCL v1.4 (no AI-input clause) | Yes | Only inside the Unity bundle, with its text |
| 3 (excluded) | Asset Store EULA (including free Unity packs), Quaternius, Mixamo, Synty, CC BY-NC, research-only datasets | No | No; also excluded as parameter sources |

The authoritative tier table, with the EULA clauses behind Tier 3, is [05 §6.1](05_environments_assets_and_benchmarks.md#61-licence-tiers-key-decision-kd9); this copy keeps only the columns the architecture needs. Starter Assets 2.0.1 (store label "Non standard EULA") is treated as UCL once OP hashes its licence text at T8, subject to the ambiguity above; the bundles are listed in [05](05_environments_assets_and_benchmarks.md#62-concrete-bundles).

### 11.3 Admission workflow

The workflow is a human-in-the-loop design (design judgment) that keeps every irreversible or legal step with the operator.

```mermaid
flowchart LR
  N["AssetNeed logged in a run<br/>filled by nearest admitted asset or a proxy"] --> S["Asset Scout<br/>programmatic sources, at most 3 cited drafts or abstain"]
  S --> V["Asset Surveyor<br/>SurveyReport, re-checks citations"]
  V --> O{"Operator admits?"}
  O -- no --> X["Rejected, reason recorded"]
  O -- yes --> I["Offline import and bake into the family template"]
  I --> H["New template, catalogue and snapshot hashes<br/>smoke build and re-timing"]
  H --> C["Agents choose catalogue ids only"]
```

1. **Need.** `AssetNeed{category, size_range_m, polycount_cap, collider_kind, rig, licence_min_tier}`; inside a run it is only logged and filled by the nearest admitted asset or a primitive proxy, so runs never wait on procurement.
2. **Scout.** Poly Haven API (CC0; credit "Powered by Poly Haven"), Kenney kit pages (manual download), GitHub Search and OpenUPM APIs, raw URDF (Unified Robot Description Format) files; at most three cited drafts or `INSUFFICIENT_EVIDENCE`.
3. **Surveyor.** `SurveyReport` (SPDX licence identifier, licence-text hash, redistribution, AI-input clause, dimensions against the claim, units and axis, polycount, textures, rig or URDF facts, limitations); re-verifies each citation.
4. **Operator admission.** One manual download with archive and per-file SHA-256, through gates: tier 1 or 2; no AI-input restriction; at most 20k triangles and 2,048 px textures (design judgment); scale check (door about 2.0 m, chair seat about 0.45 m); convex or compound colliders on movers; data only. The result is an `AssetRecord{source, archive_sha256, files, licence{spdx, tier, text_sha256, redistribution, ai_input_restriction}, polycount, dimensions_m, import}`, and each bundle ships `catalogue.json`, `LICENSES/` and `ATTRIBUTION.md`.
5. **Import and re-bake, offline.** Scale and axis, URP/Lit materials, prefab and material variants, physics materials, a magenta scan; then new template, catalogue and warm Library-snapshot hashes, a smoke job and re-timing, identical across cells and never inside a campaign. No job imports anything, which keeps `run_smoke` intact.

Robots follow the same path: URDF-Importer v0.5.2 (commit `90f353e`; fork `c66e442` if smoke test T2 fails) runs only in an offline import project, and its `Urdf*` scripts are stripped from the baked prefabs ([research note](research/notes/gap_robot_drivers.md) §4). Study 3a tests whether grounded scouting makes fewer wrong licence claims than the same model told to cite without tools, after Robin's grounding ablation, used as an analogy rather than a prior effect size ([06](06_evaluation_protocol.md#11-study-3-protocol)).

**Admission window.** Admissions run in weeks W1–W4. Catalogue, template and snapshot hashes are frozen at gate G2a (Fri 27 Nov 2026) and recorded in Prereg-1 (the first preregistration, Fri 11 Dec 2026); `AssetNeed` records logged after the freeze are reported only and are not admitted before the campaign ends, so no hash changes mid-study.

---

## 12. Learning from templates and open-source projects

> "learn from templates or existing open-source projects" ([brief](research/BRIEF.md), B5)

Templates contribute five kinds of typed structure, entering only as data through owned extractors that emit SceneSpec v2 fragments or motif parameters with a `TemplateRecord` ([research note](research/notes/gap_template_learning.md) §1–§4): **room graphs**, **motif programs** (Row, AgainstWall, TileGrid), **lighting rigs**, **camera rigs** (presentation presets only) and **controller wiring** (a reference for owned drivers, never imported code). The contracts follow the research note (§4):

```
TemplateRecord    { exemplar_id, kind: layout|motif|light_rig|camera_rig|controller_wiring,
                    source{url, commit|archive_sha256, retrieved_at}, licence{spdx, tier, text_sha256},
                    extractor{name, version}, fragment_sha256, mapped_coverage, leakage_audit_sha256 }
TemplateQuery     { goal_spec_hash, family, room_types[], footprint_m, robot_kind,
                    required_object_types[], lighting_intent, motion_requirements[], k }
TemplateRetrieval { exemplars[(exemplar_id, score, rationale)], abstain }
```

Admission rules for fragments: source object types (for example AI2-THOR object types) map to admitted catalogue ids by category and size, and unmapped objects are dropped and counted in `mapped_coverage` (design judgment); every fragment passes the SceneSpec v2 validator and one smoke build; the template catalogue is hashed into `runtime.lock`, and the Study 3b exemplar pools are hashed into Prereg-2 (backlog item S3-B37).

**Sources.** The template and open-source sources, with licences, access routes and what each yields, are tabulated once in [05 §7](05_environments_assets_and_benchmarks.md#7-online-sources-for-inspiration-and-how-the-scouts-use-them), and the excluded ones in [05 §6.4](05_environments_assets_and_benchmarks.md#64-excluded-sources-and-why). What matters for the architecture is how each enters: ProcTHOR-10K houses (JSONL) and the AWS RoboMaker Small House and Small Warehouse worlds (SDF, Simulation Description Format) are parsed into room graphs, placements and light rigs, and AI2-THOR meshes are never imported; AI2-THOR iTHOR's Unity YAML rooms are read by the owned `TemplateExtractor` (one batch job per scene), with `unityparser` as a cross-check and its YAML writer banned; Kenney City Kit Roads and Suburban supply the TileGrid vocabulary only, since they ship no sample layouts and outdoor exemplars are owned layouts; Unity Learn and Hub templates supply camera rigs, controller wiring and URP lighting presets; Unity Robotics-Warehouse and the GitHub projects are reference only (the warehouse's shelf-aisle motif is cut by build cut BC3), and no bytes are imported from them.

**Delivery and limits.** Motifs reach every cell through motif schemas and are expanded by the builder (motif learning as in SceneMotifCoder 2024 and HSM 2025, but owned and judged on dynamic validity). Network-free exemplar retrieval is used **only in Study 3b**: k = 4 retrieved fragments (EX-ret) vs k = 4 random (EX-rand, the placebo of LayoutGPT 2023) vs none (EX-none) ([06](06_evaluation_protocol.md#11-study-3-protocol)); confirmatory cells get catalogue and motif schemas only. Layout copyrightability is not relied on; non-commercial, Store-EULA and research-only sources are excluded even as parameter sources; a contamination canary ("FloorPlan1", "small_house") runs on outputs; every fragment passes the leakage audit; and only typed numeric and enum fields survive extraction, which also blocks prompt injection through names or READMEs.

---

## 13. The interactive refinement loop under motion

> "we need to check, when they are in motion, whether the shadows still make sense or whether there are collisions in more complex setups" ([brief](research/BRIEF.md), B10)

### 13.1 What is checked when things move

| What moves | Gate | Why t = 0 reasoning misses it |
|---|---|---|
| Robot body vs props, doors, carts | DM2a per step via `ComputePenetration` with explicit poses | Scheduled objects occupy the route later; in-place turns sweep the chassis half-diagonal into obstacles left out of the bake |
| Humanoid limbs and hands vs furniture | DM2b (owned forearm and hand capsules) | The animation envelope depends on speed and blend state, not on the NavMesh radius |
| Obstacles after the bake | DM3 blocked(t), stuck | `isPathStale` ignores collider changes; carving may be off |
| Lights relative to the world | LPI (a transform check, never called a shadow metric) | A light parented to a moving body rotates with it |
| Rendered shadows relative to the camera | DM1a, DM1b, DM1c (hard only if validated) | Shadows vanish past Max Distance from the camera; a caster with shadows off crosses the sunlit route |
| Feet | DM4b hard, DM4a soft | Speed and clip mismatch; foot offset |
| Jackal physics | DM5; DM6 soft (spin counts toward stuck) | Ramp × centre-of-mass height; friction; curb vs wheel radius |
| Requested dynamics | OB-MOVE, OB-PROX | A repair that deletes the hazard would otherwise pass |

### 13.2 The loop as a sequence

```mermaid
sequenceDiagram
    autonumber
    participant SCH as Scheduler (code)
    participant VAL as Validator and pre-check
    participant U as Unity fenced job (P0 to P9)
    participant VER as Verifier (Python)
    participant FC as Functional critic
    participant VC as Vision critic
    participant RK as Ranker
    participant EVO as Evolution
    participant DE as DiffEngine and ledger
    SCH->>VAL: round-0 roots (access, schema, protected ids, repeats, pre-check)
    VAL-->>SCH: valid, or typed errors with no job
    loop each round until 8 executions, a cap, or no Q_det gain
        SCH->>U: build, EditMode tests, 2 s pre-roll, 30 s episode
        U-->>VER: frames, probe streams, telemetry, object and nav traces
        VER-->>SCH: HardGateReport v2 with t_first and pointer hints
        par critics at concurrency 2
            alt a visible gate failed
                SCH->>FC: gate report, motion summaries, stale marks
                FC-->>SCH: findings with t_first and pointer hints
            else all visible gates pass
                Note over SCH,FC: no functional-critic call
            end
        and
            SCH->>VC: canonical frames and probe frames around t_first
            VC-->>SCH: cited frame findings
        end
        SCH->>RK: visible-valid pairs in both orders
        RK-->>SCH: BTL order
        SCH->>EVO: top two parents and their non-stale findings
        EVO-->>DE: MutationProposal v2 with declared events
        DE-->>SCH: computed events, dependent findings marked stale
        SCH->>VAL: each child (access, schema, protected ids, repeats, pre-check)
        VAL-->>SCH: valid children, or typed errors with no job
    end
    SCH->>U: replay the selected candidate on seeds 11, 22, 33 (and 44, 55, 66 on Track G)
    U-->>VER: DVC and DVC-heldout recomputed from bytes
```

What each cell sees inside this loop (t = 0 only, verdicts only, or time-resolved values with frames) is what Study 1's evidence contrasts vary; the worked example (a sun parented to a walking avatar, a hand clipping a table during a hairpin turn) is in [04](04_single_agent_failure_modes_and_ablations.md#9-worked-example-shadows-and-collisions-under-motion). Temporal verification in engine loops exists in prior work (Cutscene Agent 2026, SceneWeaver 2025, LLMR 2023), so no "first" is claimed. A live Editor stays outside the loop ([§3.3](#33-batch-jobs-a-live-editor-or-the-unity-cli)).

---

## 14. Safety and containment

- **No model-written C# (DEC-4).** Stage 2's bounded extension path (at most 200 lines; a validator banning IO, network, process, reflection, unsafe code, threading and Editor APIs) stays disabled, because Stage 2's layered containment probes (T10) were never run, on the Windows worker or on its Linux replacement, and validators alone do not pass that gate. The probes are a Stage 2 carry-over run only after G7 (S3-B45, [00](00_stage2_reconciliation.md)), and their result never enables extensions in a Stage 3 cell ([research note](research/notes/scenelab_stage2_map.md) §7). Drivers are owned template code.
- **No model-written files.** Agents emit typed JSON patches; the builder is the only writer of scene files.
- **Fenced execution.** Disposable workspace per job under the POSIX process-tree supervisor that replaced the Windows Job Object on the Linux worker (DEC-14: the editor tree stops when its supervisor dies; orphan check); `run_smoke` hash checks; URP overrides never persisted.
- **Imported content is data.** Meshes, textures, materials and URDF only; any package with scripts would be treated as generated code; the URDF importer and its native libraries stay in an offline project.
- **Read-only extraction.** `TemplateExtractor` runs in a disposable workspace; the YAML parser's writer is banned by an import lint.
- **No web search or network retrieval in confirmatory runs** (the only network traffic is the ledgered model API); no Unity CLI `eval`; agent output and retrieved text cannot change budgets, policy, gates or database state.
- **Humans at irreversible steps**: downloads, admissions, sign-offs and deviations, with logged minutes.

---

## 15. What changes from the Stage 2 contracts

Inherited unchanged: PostgreSQL as sole authority, immutable lineage, ledgered model calls, byte-recomputed gates, rejection of simulated evidence, all-run denominators, offline-verifiable bundles and the generic role contracts ([research note](research/notes/scenelab_stage2_map.md) §10.1).

| Contract | Stage 2 (v1) | Stage 3 (v2) | Why |
|---|---|---|---|
| `SceneSpec` | Pipe only: centreline, radius, segments, waypoint robot, lighting proxies, three fixed cameras, `owned_asset_ids = []` | Family-tagged; id-keyed objects, robots, lights, zones, motifs; shell features; physics materials, material variants, robot parameters; `template_ref` hashes | Families; add and remove objects; ownership |
| `GoalSpec` | Constraints limited to global gate metrics; `test_profile = pipe_v1` | Per-object relations; `protected_ids` with locked fields; dynamic requirements; obligations; `test_profile` per family × robot | Gates were "the family's, not the prompt's"; hazard deletion |
| `HardGateReport` | 14 pipe gates | Static and dynamic gates and obligations; `t_first`, pair or caster ids, pointer hints, stale marks | Motion-time evidence |
| `MutationProposal` | Kind, hypothesis, predicted metric, before and target value, patches, evidence and search ids | Adds operator and `declared_events`; locked-field checks | Events, conformance |
| `ScenePatch` | Allowlisted pointer `replace` | `replace/add/remove` on id-keyed maps; typed object and motif operations; `RoleWriteMap` access control | Objects and ownership |
| Telemetry | 11 columns × 1,501 rows | About 60 columns × 1,501 rows plus `objects.jsonl`, `navtrace.jsonl`, probe streams A and B | DM1–DM6, LPI, obligations |
| `EpisodeProtocol` | v1 jitter; seeds [11, 22, 33] | In-loop seed 0 unjittered; replays [11, 22, 33]; held-out [44, 55, 66] with wider jitter and a controller swap on seed 66 | Robustness |
| Capture | 9 triplets, three fixed cameras | Per-family profiles: 9 triplets (ZIP-compressed EXR), stream A (chase camera every 0.5 s), stream B (shadow-reference camera every 1.0 s, 1280 × 720) | Shadows under motion |
| `ConditionConfig` | A–F flags | Adds Study 1 cells and Study 2 organisations | New cells |
| `runtime.lock` | Model alias, Unity version, template hash, 160k vision-input policy | Adds family template, snapshot and catalogue hashes; 256k S\* cap (OD-17); Unity licence plan; worker-seconds rule; build tags | Families; single-context control; licensing |
| `BudgetLimits` | `candidate_cap` 12, `debug_descendants_per_root` 2, `exploration_rounds` 3, `wall_time_s` 3600, `unity_worker_s` 2700, `inference_usd` 10; `job_timeout_s` 165 (DEC-2) ([research note](research/notes/scenelab_stage2_map.md) §6) | 8 in-loop executions + 3 replays; in-loop wall = max(100 min, slowest cell's burn-in p99 × 1.15), replays outside it; worker-seconds = 11 × (timeout + 15); timeout = burn-in p99 × 1.15; model calls MA family ≤ 45, B×3 ≤ 18, A ≤ 8; turn cap 60 (S\*, S\*-struct); 2 debug descendants per root kept; US$10 unchanged | Caps set from measured job time; executions and worker-seconds, not wall clock, are matched across cells (KD7) |
| `Critique` / `Finding` | Cited findings; uncited blocking claims demoted ([research note](research/notes/scenelab_stage2_map.md) §2) | Adds `t_first`, `depends_on`, `evidence_sufficiency` and stale marks | Time-indexed evidence; assumption ledger |
| `RoleWriteMap`, `InvocationContext`, invalidation `Event` | None | New: per-organisation write prefixes; per-role information scope; typed events from the DiffEngine | Ownership, information scoping, invalidation |
| `AssetNeed`, `AssetRecord`, `SurveyReport`, `TemplateRecord` | None (`owned_asset_ids = []`) | New: typed procurement and template records with licence and hash fields | Asset admission and template learning |
| `Deviation` | No typed record | New: typed record of any change after a preregistration; creates a new study version | Preregistered studies |
| `EvidenceManifest` | Hashes of every artefact, episode inputs, hardware profile; `simulated = true` rejected ([research note](research/notes/scenelab_stage2_map.md) §1) | Adds `evidence_origin` (the verifier rejects `exploratory`) and the study build tag | Keeps live-Editor output and wrong builds out of evidence |

---

## 16. Decisions and open items

| Decision | Choice | Status |
|---|---|---|
| KD6 Unity contract | SceneSpec v2, `RoleWriteMap`, P0–P9, events, ledger, blame map; writable robot parameters and materials; physics, Time and cameras template-owned; realtime lighting | Adopted in the plan (key decision KD6); the Study 1 parts are frozen in the Prereg-1 build tag; write maps, events and Study 2 orchestrators in Prereg-2 |
| KD3 treatment | Separate scoped contexts; tools and workflow shared with S\*-struct | Adopted at W0 (operator decision OD-1, which adopts KD1–KD4 and KD13) |
| KD9 assets | Tiers 1 and 2; no agent touches the Store; human admission | Adopted; licence policy confirmed by operator decision OD-10 |
| Construction organisation | One planner context per root in Study 1 (key decision KD5); six organisations compared descriptively in Study 2 | Study 1: Prereg-1 (Fri 11 Dec 2026); Study 2: Prereg-2 (Fri 8 Jan 2027) |
| `declared_events` mismatches | Logged, not denied (design judgment) | Adopted |
| Live Editor and Unity CLI | Outside the evidence path | Adopted |
| Admission window | Admissions W1–W4; catalogue, template and snapshot hashes frozen at G2a | Adopted; recorded in Prereg-1 |

**Open items** (owners and dates in [07](07_work_plan_timeline_and_risks.md#7-operator-decisions-and-deadlines)):

1. Spike S-URP: runtime shadow-distance override without hash changes, else build cut BC5.
2. Spike S-PROBE: shadow-probe route and footprint size, else rendered shadows stay soft.
3. Jackal stability at 0.02 s (robot smoke test T4) and measured chassis size, which set the NavMesh radius (footprint read at T2–T3, radius fixed at G1b; burn-in only re-checks it; design judgment, [05 §5.1](05_environments_assets_and_benchmarks.md#51-clearpath-jackal-the-reference-wheeled-robot)).
4. Humanoid swing envelope (robot smoke test T9), humanoid source (gate G1a), Starter Assets licence text (smoke test T8) and the optional OD-18 query.
5. Measured job time with motion-time capture and snapshot copy (timing probe TP1 at gate G0, Fri 30 Oct, then burn-in), which sets the timeout under KD7.
6. Whether the Store's AI-input clause covers a vision model viewing renders, which the policy sidesteps.
7. Whether iTHOR's 2020.3 scenes open in 6000.3 for the `TemplateExtractor`.
8. Study 2 protocol details for Prereg-2 (design judgment): roots and children per run (proposed 2 roots and at most 6 children), the event-message fields and the notification timing ([§4.5](#45-study-2-orchestration-protocol)).
9. Zone-scoped access and zone containment (validation step 1b), and the source of zone membership ([§7.4](#74-write-maps)); for Prereg-2.
10. Routing of nav-role hints to a non-owner: adding Composition to the blame-map row "DM3 stuck caused by a mover" amends the design record and is frozen in Prereg-2 ([§8.5](#85-blame-map-and-attribution-correctness)).
11. The `nav.role` to layer, bake and obstacle mapping and the template layer list ([§8.1](#81-build-phases-p0-to-p9)), confirmed in backlog items S3-B23 and S3-B29.
12. `ScenePatch v2` id, reference, motif-member and error-code rules ([§7.3](#73-patch-operations)), fixed in backlog item S3-B08.
