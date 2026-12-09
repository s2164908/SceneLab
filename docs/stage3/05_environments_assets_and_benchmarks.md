# 05 Environments, assets and benchmarks

## In plain terms

Stage 3 needs scenes in which things move, because a scene that looks correct when it is planned can still fail once a robot drives or walks through it. This file describes the two new test environments (an indoor apartment and an outdoor street yard), the two robots used in both (a small four-wheeled robot and a walking human figure that stands in for a humanoid robot), and the freely licensed 3D models they are built from. It lists the test tasks, including a library of deliberately planted motion problems: a sun that turns with the robot, a cart that parks across the corridor, a hand that clips a table during a tight turn, a shadow that fades out as the robot drives away from the camera. It then says exactly how ordinary code measures each problem from the engine's output, what each measurement costs in run time on one laptop, and how every finished scene is replayed three times with small perturbations before it counts as valid. All of this is fixed and published before the experiment starts, so no result can reshape the benchmark.

## In this file

1. [Terms used in this file](#1-terms-used-in-this-file)
2. [Scope and the brief's questions](#2-scope-and-the-briefs-questions)
3. [Benchmark design goals](#3-benchmark-design-goals)
4. [The scene families](#4-the-scene-families)
5. [Robots and motion drivers](#5-robots-and-motion-drivers)
6. [Assets, licences and exclusions](#6-assets-licences-and-exclusions)
7. [Online sources for inspiration and how the scouts use them](#7-online-sources-for-inspiration-and-how-the-scouts-use-them)
8. [Task and prompt sets](#8-task-and-prompt-sets)
9. [Seeded-defect library](#9-seeded-defect-library)
10. [Hard gates, obligations and soft metrics per family](#10-hard-gates-obligations-and-soft-metrics-per-family)
11. [Motion-time metric algorithms](#11-motion-time-metric-algorithms)
12. [Capture profiles and job budget](#12-capture-profiles-and-job-budget)
13. [Determinism and replay perturbations](#13-determinism-and-replay-perturbations)
14. [Decisions and open items](#14-decisions-and-open-items)

Conventions: "(design judgment)" marks a choice made by the plan rather than a sourced fact; "(estimate)" marks a planning number to be measured; "(to verify)" marks a fact a named check must confirm before it enters the paper. The authoritative design record is the [plan spine](research/design_history/spine_v2.md) §S5; where they differ, the spine wins.

## 1. Terms used in this file

Every internal ID is defined in the [glossary](01_research_framing.md#glossary); the table expands those used here.

| Term | Meaning |
|---|---|
| **DVC** (dynamic-valid completion) | Primary outcome: the selected scene passes every static and dynamic hard gate and every scenario obligation on replay seeds 11, 22 and 33, with required entities present; computed by code over all started runs. **DVC-heldout**: the same on held-out seeds 44, 55, 66, run for the selected candidate of each Track G cell (§13). **DVC-all**: DVC including gates demoted by the per-gate rule (§10.4) |
| **Study 1, 2, 3a, 3b** | Why multi-agent; organisation of construction agents (descriptive); asset grounding; exemplar retrieval ([06](06_evaluation_protocol.md)) |
| **Study 1 cells** | **MA**: multi-agent cell (planners, functional and vision critics, evolution, ranker in separate contexts) with motion-time evidence. **MA-static**: MA with t = 0 evidence only. **MA-verdict**: MA with static values plus only the names and pass/fail of dynamic gates. **S\***: one free tool-using context. **S\*-struct**: one context forced through MA's workflow. **A**: UniGen-like chain seeing failed gate names. **B×3**: three independent feedback chains ([03](03_agent_architecture.md)) |
| **Track G, Track R** | Non-seeded hazard-dense generation prompts; seeded dynamic-defect repair tasks (slots R01–R16, reserves RR1–RR7) |
| **C1 = H-E, C2 = H-O; H-T, H-L, PC-R** | Confirmatory tests C1 (MA > MA-static on Track G: motion-time evidence) and C2 (MA > S\*-struct on all blocks: organisation). **H-T**: gated family-2 test, MA > MA-verdict on Track R non-VIS-0 tasks. **H-L**: secondary estimate, the frozen lint suite plus kinematic simulator catch fewer than 80% of Track G dynamic failures. **PC-R**: positive control, MA > MA-static on Track R LINT and EMERGENT tasks, no difference on VIS-0 ([01](01_research_framing.md)) |
| **H-S, H-G, H-C, H-K** | Secondary hypotheses: MA beats retries at matched executions (MA vs B×3, Track R); execution values beat gate names (one B chain vs A); coordination tax on easy blocks; MA's advantage shrinks where S\*-struct's first candidate is often valid ([01](01_research_framing.md#glossary)) |
| **DM1–DM6, LPI** | Motion-time metrics: DM1 shadows (DM1a presence, DM1b ghost, DM1c bearing, DM1d renderer–geometry agreement), DM2 collisions (DM2a robot–obstacle, DM2b limb–prop), DM3 navigation, DM4 feet (DM4a skating, DM4b penetration), DM5 Jackal tip-over, DM6 wheel slip. LPI (light-pose invariance) is a transform check, never a shadow metric |
| **OB-MOVE, OB-PROX, OB-LIGHT, OB-SHADOW, OB-ROBOT** | Scenario obligations, hard gates inside DVC (§10.3) |
| **D1–D17, CAL1–CAL4; VIS-0, LINT-spec, LINT-geom, EMERGENT** | Seeded defects and calibration fixtures; lintability classes (§9) |
| **`test_profile`** | Gate registry keyed by family × robot (§10.1) |
| **FM1, FM3** | Failure modes "unverified self-assessment" and "static reasoning about dynamics" ([04](04_single_agent_failure_modes_and_ablations.md)) |
| **SceneSpec v2, GoalSpec v2, P0–P9** | Typed scene specification; frozen per-task specification with obligations and protected ids; deterministic build phases (P4 NavMesh bake, P9 PlayMode episode) ([03](03_agent_architecture.md)) |
| **G0–G8, W0–W17, Prereg-1, Prereg-2** | Dated gates (G1a 6 Nov, G1b 13 Nov, G1c 20 Nov, G2a 27 Nov apartment, G2b 2 Dec yard, G3 11 Dec); plan weeks from Mon 26 Oct 2026; preregistrations on 11 Dec 2026 (Study 1) and 8 Jan 2027 (Studies 2–3) ([07](07_work_plan_timeline_and_risks.md)) |
| **OP, E1, E2, RA, RB** | Operator and principal investigator; engineer for agents; engineer for Unity and evidence; rater A (Track G author); rater B (defect-blind reviewer) |
| **T1–T14; S-PROBE, S-URP, S-STEP; TP1–TP3** | Robot smoke tests (§5.5); W0–W1 spikes (shadow probe, runtime URP override, one physics step per frame); timing probes (TP1 real per-job time, TP2 snapshot copy time) |
| **X1–X6** | Stage 2 exit gates: V (visual gate) frozen; accepted repair bundle; cited retrieval in conditions E/F; lease live-verified; clean-clone replay; pull request, continuous integration and a protected main branch |
| **BC1–BC7, FB1–FB12, EXT-0..EXT-8, OD-1..OD-20, RK1–RK21, KD1–KD13** | Build cuts; fallbacks (FB2 robot-driver ladder, FB4 capture drop order, FB5 6 + 3 executions per cell, FB10 dynamic pipe family, FB11 humanoid EMERGENT substitutes); extensions; operator decisions; risks ([07](07_work_plan_timeline_and_risks.md)); key decisions ([README](README.md)) |
| **r_h; τ; control band** | Humanoid navigation radius (§5.2); a metric's burn-in determinism tolerance (§13); the clean-control range a repaired Track R metric must return to (§9.3) |
| **S-plus, S-full, S-mid, S-lean, S-min** | Outcome-blind design sizes ([06](06_evaluation_protocol.md)) |
| **Tier 1/2/3, UCL** | Licence tiers (§6.1); Unity Companion License |
| **URP, URDF, EULA, SPDX, EXR, EV, OBB, CoM, FOV, API, JSONL** | Universal Render Pipeline; Unified Robot Description Format; Asset Store licence terms; licence identifiers; OpenEXR float image; exposure value; oriented bounding box; centre of mass; field of view; application programming interface; line-delimited JSON |
| **GMD, HumanML3D, AMR, HM3D, ROS** | Guided Motion Diffusion (source of the foot-skating definition); a text-to-motion dataset; autonomous mobile robot; Habitat-Matterport 3D dataset; Robot Operating System |

## 2. Scope and the brief's questions

### 2.1 Assumed, built, tested

| Layer | Content |
|---|---|
| **Assumed from Stage 2** (exit gates X1–X6 closed, audited in W0) | Owned deterministic C# builder in Unity 6000.3.25f1 with URP 17.3 on one RTX 3060 laptop; three fenced batch launches per job (build, EditMode tests, PlayMode with capture); gates recomputed from bytes in Python; nine 1280 × 720 frame triplets and 1,501 telemetry rows at 0.02 s; three-seed replay; hash-pinned template; `pipe_v1` with 14 hard gates ([research note](research/notes/scenelab_stage2_map.md) §1, §4, §6) |
| **Built in Stage 3** | Two families with owned shells; licence-clean bundles; a physics-driven Jackal and a kinematic humanoid avatar; four `test_profile` entries; DM1–DM6 and LPI; obligations; capture profiles with probe streams; the defect library with controls; episode protocol v2; warm Library snapshots. Each has an acceptance test at a dated gate |
| **Instrument validity** (before Prereg-1) | Each hard dynamic gate: 100% recall, 0 false positives on its fixtures × 3 seeds × both families; per-gate rater acceptance. Validation, not a finding |
| **Research claims tested here** | C1, C2, PC-R, H-T, H-L and secondary estimates ([01](01_research_framing.md)), analysed under [06](06_evaluation_protocol.md); this file supplies instruments and tasks only |

### 2.2 What the brief asks and where this file answers it

The quotations are verbatim from the [brief](research/BRIEF.md); the full coverage matrix is in the [README](README.md).

| Brief (verbatim) | Answer in this file | Evidence strength |
|---|---|---|
| "We can use the SceneLab to test a couple of environments. One may have humanoid or wheeled robots, and we can place them in indoor rooms or outdoor environments." | Two families, an indoor apartment and an outdoor street yard (§4); the Clearpath Jackal and a kinematic humanoid avatar in both (§5); physical humanoid robots only as an exploratory extension, EXT-4 (§5.4) | Design; reported through the Study 1 family × robot strata (§8.3) |
| "...we need to check, when they are in motion, whether the shadows still make sense or whether there are collisions in more complex setups" | Collisions (DM2a, DM2b), navigation (DM3), feet (DM4b), tip-over (DM5) and light-pose invariance (LPI) are hard gates; rendered-shadow presence (DM1a) is hard only if promoted (§9.6, §10, §11); the seeded-defect library stages both kinds of failure (§9.2); "more complex setups" are the hazard-dense Track G prompts (§8.2) and their hazard-load strata (§8.3), with object count scaled from 5 to 30 in Study 2 ([04 §9](04_single_agent_failure_modes_and_ablations.md#9-worked-example-shadows-and-collisions-under-motion)) | Confirmatory for collisions and light pose (through C1, C2); conditional on promotion for rendered shadows |
| "There are many assets available online and we can search and get some inspirations." | Tier 1 and Unity Companion License bundles with per-file provenance (§6); online sources, what each contributes and how the scouts use them (§7) | Policy and design |
| "The agents could also search for suitable models in the Unity Asset Store and learn from templates or existing open-source projects" | Agents cannot lawfully query the Asset Store; scouts only write Store search strings for a human (§6.4, §7). Templates and open-source projects enter as typed fragments through owned extractors, never as code (§7); Study 3 tests both ([06](06_evaluation_protocol.md)) | Policy; secondary estimates in Study 3 |
| "We need to design the agent roles based on how Unity actually works." | What each Unity motion driver can and cannot witness (§5.3) fixes which evidence the critics can receive; the roles themselves are in [03](03_agent_architecture.md) | Design argument |

## 3. Benchmark design goals

The benchmark makes the gap between plan-time and run-time validity measurable, fairly and cheaply, on robot scenes an agent builds through a typed specification.

| # | Goal | Mechanism |
|---|---|---|
| 1 | Validity decided by engine bytes and code, never a model | Python recomputes every gate from telemetry, traces, masks and probes (§10–§11) |
| 2 | Hazards invisible at plan time, visible in motion | Hazard-dense Track G; Track R defects pass the t = 0 pre-check; lintability labels (§8–§9) |
| 3 | No robot × family confound | Both robots in both families; Track G balanced (§5, §8) |
| 4 | Clean scenes pass their own gates | References keep ≥ 0.05 m collision margin on every turn × 3 seeds × both families (§5) |
| 5 | Every defect is expressible and repairable through the spec | One writable field per defect, one-field clean control; template-owned settings are never injection sites (§9) |
| 6 | Separate "execution needed" from "time-resolved evidence needed" | Lintability classes; a frozen lint suite and kinematic simulator as competitor (offline study O7, [06](06_evaluation_protocol.md)) |
| 7 | A repair cannot delete the staged hazard | Obligations, protected movers and protected features (§10.3) |
| 8 | Licence-clean, redistributable | Tier 1 and UCL only, hashed; no agent touches the Asset Store (§6) |
| 9 | Fits one laptop | Warm job ≈ 85–120 s with all motion evidence; the drop order never touches DM2, DM4b, DM5, LPI or obligations, and never removes a promoted gate's detection route (§12.2) |
| 10 | Reproducible and robust | Template-owned physics and time; unjittered in-loop episodes; jittered and held-out replays (§13) |
| 11 | No leakage of defect knowledge | Constants never in prompts; held-out defect classes; defect-blind GoalSpecs (§8.4) |

## 4. The scene families

Stage 2's single pipe family had gates that were "the family's, not the prompt's" ([research note](research/notes/scenelab_stage2_map.md) §4). Stage 3 adds two families whose gates follow the compiled task, whose robots use real Unity motion systems, and whose lighting and clutter create cross-object, time-dependent hazards.

### 4.1 Overview

| Family | Setting | Dynamic elements | Robots | Motion drivers | Bundle | Used by |
|---|---|---|---|---|---|---|
| **Indoor `apartment_v1`** | Owned 2–3 room flat; Kenney Furniture Kit + Poly Haven props (CC0); window sun + 2–3 shadowed lights | Hinged doors, carts | Jackal and kinematic humanoid avatar | Jackal: ArticulationBody skid-steer + stop-and-rotate follower; humanoid: NavMeshAgent → CharacterController + Animator; doors and carts: kinematic `hinge` or `scripted_path` keyframes, with a NavMeshObstacle when `nav.role` asks for one | < 150 MB (estimate) | Studies 1, 2, 3 |
| **Outdoor `street_yard_v1`** | Owned flat Kenney tile grid with owned curbs and ramps; Kenney city, nature and car kits (CC0); sun by azimuth and elevation | Cars, carts, a pedestrian | Jackal and kinematic humanoid avatar | As indoors; the pedestrian is a kinematic `scripted_path` mover with the avatar mesh (§4.3) | < 200 MB (estimate) | Studies 1, 3 (Study 2 outdoors only as extension EXT-1) |
| **Regression `pipe_v1`** | Stage 2 procedural pipe | Kinematic waypoint robot | Stage 2 robot | Kinematic `waypoint_v1` (Stage 2) | Owned | Clean re-run of Stage 2 blocks only (§4.4) |

Both bundles follow the [assets research note](research/notes/assets_robots_environments.md) §6 with these departures (design judgment): a flat tile grid instead of a Terrain heightmap outdoors (deterministic, cheap to bake); the same two robots in both families instead of a Husky and a Unitree humanoid outdoors (no robot × family confound; half the driver tuning); the Jackal replaces the note's indoor TurtleBot3 waffle (the same reason); and the room shell uses a 0.1 m grid instead of 1 m (door widths and thresholds need sub-metre control).

### 4.2 Indoor family `apartment_v1`

**Scene and shell.** A two- or three-room flat (for example hall, living room, kitchen, sometimes a store room) built by the owned builder from a typed `RoomShellSpec`: room polygons and heights, openings on wall references, and features (`threshold` with a height, `ramp` with a slope), all on a 0.1 m grid. Doors on robot routes are 1.0–1.1 m wide because the Jackal's navigation radius is about 0.39 m and the humanoid needs at least 2 r_h + 0.10 m, where r_h is its navigation radius (measured forearm and hand envelope + 0.05 m, estimate 0.35–0.45 m; §5.2). Door width on robot routes = max(1.0 m, 2 r_h + 0.10 m), re-derived after smoke test T9, and **1.2 m on every doorway a Jackal route uses** (DEC-49, 23 Oct: at the 0.455 m NavMesh radius a 1.0 m doorway kept about two voxels of corridor); if r_h exceeds 0.50 m, doors exceed 1.1 m and the reference layouts are rebuilt before gate G1c (design judgment). Standard thresholds are 0.03 m; the 0.12 m threshold exists only as defect D12b.

**Objects and dynamics.** Catalogue furniture placed by typed operations (`add_object`, `move_object`, and `apply_motif` with the owned motifs Row, AgainstWall and TileGrid; [03](03_agent_architecture.md)). Each object has writable physics role, mass and physics material, shadow flags, a material variant, a navigation role (`obstacle_static`, `obstacle_carving`, `ignored`) and an optional motion (`scripted_path` or `hinge` keyframes). Hinged doors open or close on schedule; carts cross or park in corridors.

**Cameras.** Profile `room_cap_v1`: `room_fixed`, `doorway_fixed` and `chase`, at t = 0, 10 and 20 s, plus probe streams A (chase) and B (`doorway_fixed`, the indoor shadow-reference camera; design judgment). Cameras belong to the template and are placed by a fixed rule from the frozen GoalSpec (§12.1); no constructing agent writes them.

**Lighting.** A sun through a window opening (azimuth and elevation in the spec, e.g. 250° and 30° for "late-afternoon sun through the west window") plus 2–3 shadowed point or spot lights. Realtime only, because a baked shadow would not follow a moving robot ([research note](research/notes/unity_mechanics.md) §5); fixed exposure (`fixed_ev` ∈ [−4, 4]), since URP has no physically based auto-exposure. URP shadow distance (5–150 m) and cascade count (1–4) are writable and applied at runtime without persisting to the template (to verify at spike S-URP in W1; if it fails, `/lighting/urp/*` is frozen at template values and D2 moves to reserves, cut BC5). The rendered-shadow metric covers the sun only; point and spot shadows are outside it unless the on/off pair is built (§11.1).

**Worked scene** (Fig. 2; [04](04_single_agent_failure_modes_and_ablations.md)): a 4 × 6 m living room; the humanoid walks from the hall to the window, turns 90° at about 9 s, then makes a shelf-forced hairpin around the table end at about 13–15 s. Track R tasks R09 and R01 are built on it.

### 4.3 Outdoor family `street_yard_v1`

**Scene and shell.** A `YardShellSpec` with an extent and a tile grid (cell → Kenney tile id and rotation), plus owned curb prefabs (5 cm standard; 0.12 m only as defect D12a) and owned ramps whose slope is a spec parameter (`slope_deg`; fixtures use 10° for reserve RR6, 15° for D10b and 20° for D10a). Buildings, fences, trees, rocks, signs and parked cars come from CC0 Kenney kits; ground uses 1K Poly Haven textures. Unity Terrain is never built in core: explicit curb and ramp prefabs give the same step and slope hazards with exact, spec-controlled geometry.

**Objects and dynamics.** Scripted cars, carts and a pedestrian, gates and planters, with the same writable fields as indoors. The pedestrian is a kinematic `scripted_path` mover that uses the avatar mesh and walk clip; it is scenery, not a robot, so DM2b and DM4 are never computed for it (design judgment). Every outdoor Jackal prompt in Track G includes a curb or ramp. The Jackal's ArticulationBody wheels physically meet curb faces, which a WheelCollider raycast would not ([research note](research/notes/gap_robot_drivers.md) §1; the WheelCollider casts one ray downwards from the wheel centre, [research note](research/notes/unity_mechanics.md) §3).

**Cameras and lighting.** Profile `yard_cap_v1`: `yard_fixed` (elevated about 6 m, pitched down, field of view 40°; design judgment), `gate_fixed` and `chase`; `yard_fixed` is the shadow-reference camera for stream B. A sun by azimuth and elevation with realtime shadows and fixed exposure. Camera-distance shadow hazards live outdoors, where a robot can drive 5 → 18 m from an elevated camera within one episode.

**Exemplars.** Study 3b uses owned TileGrid layouts outdoors, because no usable licensed pool of outdoor layouts was found: Kenney City Kit Roads ships no sample layouts, and the one CC0 sample map (a Godot resource in Kenney's Starter Kit City Builder) is of low value ([research note](research/notes/gap_template_learning.md) §2).

### 4.4 Regression family `pipe_v1`

Stage 2's family: a straight 20 m pipe, a kinematic waypoint robot and 14 hard gates (length 20.0 ± 0.05 m, arrival at z ≥ 20.5 m within 30 s, zero wall contacts, penetration ≤ 0.01 m, clearance ≥ 0.05 m, evidence completeness and others; [research note](research/notes/scenelab_stage2_map.md) §4). Its cameras (`chase`, `interior_fixed`, `exterior_fixed`) and lighting (robot headlight and lamps, sun, an exterior spot proxy for daylight spill) are Stage 2's, unchanged. Its only Stage 3 use is a 12-run clean re-run in W5 of the six hard-failing Stage 2 A/B blocks, on the **Stage 2 build tag and template**, after removing the target constants that leaked into the evolution prompt (Stage 2 decision DEC-9); the paper cites Stage 2's 0/6 versus 6/6 hard-failure repairs only with this re-run ([research note](research/notes/scenelab_stage2_pm_report_2026-10-09.md)). No pipe regression under the v2 builder is run. If neither new family passes its gate, fallback FB10 ("pipe_v2-dyn": a gate closing at t = 8 s and headlight-shadow defects, eight fixtures, same cells) keeps a reduced motion-time study alive.

## 5. Robots and motion drivers

Both robots appear in both families (key decision KD8, [README](README.md)). Robot-dynamics claims (tip-over, slip) are made for the Jackal only; the humanoid is always described as "a kinematic humanoid avatar standing in for a humanoid robot".

### 5.1 Clearpath Jackal: the reference wheeled robot

- **Facts** ([research note](research/notes/gap_robot_drivers.md) §2, verified): 18.4 kg; wheel radius 0.098 m; track 0.376 m; wheelbase 0.262 m; about 0.42 m wide with wheels; BSD-3 repository licence. The 0.51 × 0.43 m chassis footprint is from memory ("moderate" confidence; to verify). Because it sets the navigation radius, it is read from the imported URDF collision geometry at smoke tests T2–T3 (W1), not left to burn-in as the spine's wording (§S5.2) suggests (design judgment, departing from the spine to keep the dates of the G1c turn-margin acceptance consistent; adopted in [03](03_agent_architecture.md) and [07](07_work_plan_timeline_and_risks.md)): the navigation radius is fixed at G1b (13 Nov), before the apartment references are built; burn-in only re-checks it, and a change after G1c is a deviation that repeats the turn-margin acceptance of G1c–G2b and re-derives D11's geometry.
- **Import.** URDF-Importer v0.5.2 (commit `90f353e`; fork `c66e442` if smoke test T2 fails) runs only in an offline import project: xacro pre-expanded, `package://` paths rewritten, sensor meshes (Hokuyo, SICK, NovAtel) excluded, `Urdf*` scripts stripped, so the run template never contains the importer or its DLLs ([research note](research/notes/gap_robot_drivers.md) §4).
- **Drive.** An owned ArticulationBody skid-steer: four velocity drives (stiffness 0) retuned at 0.02 s, since Unity's TurtleBot3 values were tuned at 0.01 s with 20/20 solver iterations; Unity 6 API names (`linearVelocity`, `PhysicsMaterial`). Wheel units (rad/s per the 6000.3 `ArticulationDrive` page versus `Rad2Deg` in the Nav2 example) are settled by an EditMode free-spin test ([research note](research/notes/gap_motion_metrics.md) §6). The template sets `frictionCombine = Minimum` on wheel and ground, because PhysX's default averaging would blunt friction defects.
- **Reference controller** (design judgment; gains frozen after T4): an owned stop-and-rotate follower. `NavMesh.CalculatePath` corners at t = 0; replanning every 1.0 s and whenever the next corner becomes unreachable; at every path vertex whose heading change exceeds 30° the robot stops and rotates in place, but never while a wheel is on a threshold or a curb: it drives straight off the step first, until the turn's swept wheel circle clears the step, and then turns (DEC-50, 23 Oct; DEC-54, 25 Oct; contract §9); between vertices, pure pursuit with lookahead ≤ 0.25 m, v ≤ 1.0 m/s, ω ≤ 1.5 rad/s. **No local avoidance**: avoiding obstacles is the scene's job, which is what makes choreography defects measurable.
- **Navigation radius** (template-owned): at least the chassis half-diagonal plus 0.05 m, about 0.334 + 0.05 ≈ 0.39 m, re-derived from the T2–T3 chassis reading and fixed at G1b. **Fixed at 0.455 m** (DEC-46, 21 Oct, the G1b decision made early): the URDF footprint's half-diagonal is 0.309 m, and the 99th-percentile tracking error over 43 recorded runs (2.9 cm with no mover near, up to 5.3 cm in squeezes with movers; `artifacts/apartment-validation-r1/jackal_tracking/`) plus 0.10 m gives 0.446 to 0.462 m. With 1.0 m doors it left 0.09 m of centre-line width (doors of 0.91 m or less close for the Jackal), so every doorway a Jackal route uses is 1.2 m (DEC-49), leaving 0.29 m.
- **Writable by agents:** speed, waypoints, spawn and goal within the GoalSpec regions, payload (mass, CoM height) and `params.wheel_friction` ∈ [0.1, 1.5].
- **Acceptance** at G1c, G2a and G2b: clean Jackal references keep a robot–obstacle margin (DM2a) of at least 0.05 m on every turn over 3 seeds in each family.
- **Fallback ladder** (FB2): more solver iterations → a Rigidbody + four WheelColliders variant, built only if T4 fails (cut BC2; friction defects then use forward-friction stiffness, and curb or threshold defects need a height that meets the chassis, because WheelCollider raycasts ignore curb faces) → a kinematic NavMeshAgent, in which case DM5 and DM6 are not applicable and the Jackal physics tasks move to reserves (§9.6).

### 5.2 Kinematic humanoid avatar

- **Source.** The Unity Starter Assets 2.0.1 Third Person armature (treated as Unity Companion License, Tier 2, subject to the ambiguity in §6.4), or a CC0 Kenney rigged character (existence and humanoid rig recalled, not verified; qualified in W1, including `Avatar.isHuman`) as a fallback; the source is chosen at G1a (operator decision OD-11).
- **Driver.** A NavMeshAgent with `updatePosition = false` computes the path and desired velocity; a CharacterController moves the body; an Animator plays the walk blend tree. One transform authority per object. Walk speed is the clip's natural speed read from the 2.0.1 blend-tree thresholds at T8 (the controller's default `MoveSpeed` is reportedly 2.0 m/s; secondary source, to verify at T8).
- **Reference controller** (design judgment; frozen after T9, mirroring the Jackal's rules): `obstacleAvoidanceType = NoObstacleAvoidance` (no local avoidance, as for the Jackal); `autoRepath` on, plus an owned `NavMesh.CalculatePath` replan every 1.0 s; `stoppingDistance` 0.1 m; `acceleration` 8 m/s², `angularSpeed` 120°/s and `autoBraking` on (Unity's defaults as recalled; to verify at T9); the agent's desired velocity is fed to `CharacterController.Move` each FixedUpdate. Held-out seed 66 changes exactly two of these fields: avoidance to high quality and replanning to 0.5 s (§13).
- **Limb colliders.** Ragdoll Wizard capsules (its arm slots reportedly end at the elbow; to verify) plus owned forearm and hand capsules, kinematic while walking, on a `Limb` layer that the CharacterController ignores. Their current poses are passed to `Physics.ComputePenetration` every step (§11.2).
- **Navigation radius** r_h = the lateral forearm and hand envelope measured at T9 on straight walking and turns up to 90° at walk speed, plus 0.05 m (estimate 0.35–0.45 m).
- **Writable:** speed, waypoints, spawn and goal within GoalSpec regions, `params.base_offset_m` ∈ [−0.10, 0.10].
- **Acceptance** at G1c, G2a and G2b: clean humanoid references keep a limb–prop margin (DM2b) of at least 0.05 m on every turn over 3 seeds in each family.
- **No ragdoll** (cut BC4, committed at W0): falls are out of scope for the humanoid, and DM5 is Jackal-only. A rule-triggered ragdoll would measure the rule, not balance ([research note](research/notes/gap_robot_drivers.md) §3).

### 5.3 What each Unity motion driver can witness

| Unity driver | How it moves the body | Evidence it enables | What it cannot witness | Stage 3 use |
|---|---|---|---|---|
| **NavMeshAgent** (AI Navigation 2.0.16) | The navigation system moves the transform on the baked NavMesh; not physics-driven | Path feasibility, clearance along the path, arrival time, blocked and stuck states; kinematic overlap via owned queries | Slip, falls, wheel contact | Path planning for both robots; humanoid steering; the swapped controller on held-out seed 66 |
| **CharacterController** | Kinematic capsule with collision resolution, step offset and slope limit | Blocked movement at doors and steps, slope limits | Wheel or balance physics | Humanoid body |
| **Animator root motion** | The root transform's per-frame delta moves the object ("Bake Into Pose" decides which components) | Foot skating, foot–floor penetration, mismatch between clip speed and path speed | Physical contact forces | The Animator always plays the humanoid's clips (DM4); driving by root motion ("agent follows animation") is the fallback if T9 skating reaches 10% |
| **WheelCollider** (Rigidbody + 4 wheels) | Downward raycast per wheel with spring–damper suspension and slip-based friction curves | `forwardSlip`/`sidewaysSlip` (sign documented, units not), grounded state, suspension travel, tip-over | Curb faces (the downward raycast ignores them); physics materials are ignored ([research note](research/notes/unity_mechanics.md) §3) | Jackal fallback only (BC2) |
| **ArticulationBody** (URDF-Importer target) | Reduced-coordinate joint chain; drives `stiffness × (target − pos) + damping × (targetVel − vel)` | Joint velocities, wheel slip (ω·r vs chassis speed), curb-face contact, tilt and tip-over, stall forces | Humanoid locomotion without a trained controller | Jackal reference drive |

Sources: [assets research note](research/notes/assets_robots_environments.md) §5.3; [drivers research note](research/notes/gap_robot_drivers.md) §2; [Unity mechanics note](research/notes/unity_mechanics.md) §3–§4.

### 5.4 Robot options considered (chosen and rejected)

| Option | Source and licence | Unity driver | Evidence it would enable | Decision |
|---|---|---|---|---|
| **Clearpath Jackal** | `jackal/jackal`, BSD-3 (repo-level; no mesh-specific notice) | ArticulationBody skid-steer (WheelCollider and NavMeshAgent fallbacks) | Collisions, stuck, curb reach, tip-over on ramps, wheel slip | **Chosen**, both families |
| **Starter Assets humanoid armature** (or Kenney CC0 rigged character as fallback, untested) | Asset Store 196526, v2.0.1; the listing shows only "Non standard EULA", treated as UCL (secondary sources; OP hashes the licence text at T8); kenney.nl, CC0 | NavMeshAgent → CharacterController + Animator | Limb collisions, foot skating and penetration, moving shadows of a walking figure | **Chosen**; source decided at G1a |
| TurtleBot3 waffle | ROBOTIS, Apache-2.0 | ArticulationBody (Unity Nav2 example) | Indoor collisions and slip | Rejected: 0.033 m wheels and 2.1 kg cannot meet outdoor curbs |
| Clearpath Husky | `husky/husky`, BSD-3 | ArticulationBody or WheelCollider | Skid-steer slip, higher curbs (wheel radius 0.165 m) | Rejected for core: the ≈ 0.99 × 0.57 m base needs apartment doors > 1.3 m; kept as a higher-curb fallback |
| Unitree G1 / H1 | `unitree_ros`, BSD-3 repo; H1 `package.xml` licence reads `TODO` | ArticulationBody under a PD (proportional-derivative) hold | Being knocked over by a moving cart | Exploratory only (EXT-4): a PD hold is a statue, not locomotion; mesh licence unclear |
| ML-Agents Walker | Apache-2.0; pretrained policy | Rigidbody ragdoll + ConfigurableJoints | Real falls and trips | Exploratory only (EXT-4): its scene uses 1.5 g and 0.01333 s, breaking the 0.02 s / 1 g contract |
| Boston Dynamics Spot / Atlas | Wrapper repos MIT/BSD-3; mesh rights unclear; no public Atlas | ArticulationBody | Legged dynamics | Rejected: licence |
| Unitree Go2 quadruped; ROBOTIS OP3 | BSD-3; Apache-2.0 | ArticulationBody | Legged contrast | Not used: no gait controller shipped; OP3 is table-top scale |
| Robot Kyle; Mixamo characters; Unity Simulation Pro AMR | Deprecated; Adobe terms; Unity Industry licence | Animator, or none | n/a | Rejected (§6.4) |

**Why no humanoid robot is confirmatory.** No licensed ArticulationBody humanoid that walks under PhysX was found; the Walker breaks the physics contract; Unitree's humanoids only stand under PD control ([research note](research/notes/gap_robot_drivers.md) §3, §5). EXT-4, if capacity allows, runs two G1 push tasks (a 20 kg cart at 2 m/s knocks over the PD-held robot; the control stands) and a 30 s video, plus a Walker demo only if T11 and T12 pass; none of it enters DVC.

### 5.5 Robot smoke tests

T1–T14 take about 620 operator-minutes in W0–W4 (T8 in W0, T14 in W4), in scratch copies of the template ([research note](research/notes/gap_robot_drivers.md) §6; weeks from [07](07_work_plan_timeline_and_risks.md)). Core needs the tests below; T10 is moot after BC4, and T11–T13 serve EXT-4 only. Criteria are the note's, except where marked.

| ID | Test | Pass criterion | Week | If it fails |
|---|---|---|---|---|
| T1 | Compile URDF-Importer v0.5.2 offline | 0 compile errors (obsolete-API warnings logged) | W1 | Fork `c66e442`, then hand-build the Jackal from xacro numbers |
| T2 | Import the Jackal (expanded xacro) | Link and joint counts match; mass within 1% of 18.43 kg; no magenta under URP; no "Invalid AABB"; **chassis collision footprint read** (sets the navigation radius, §5.1) | W1 | As T1 |
| T3 | Bake and strip | Built-in-only prefab loads without the importer; hash stable over 2 builds | W1 | As T1 |
| T4 | ArticulationBody drive at 0.02 s: 5 m at 0.5 m/s, then a 90° turn | Distance error < 5%, heading < 3°, slip < 5%, rest drift < 1 mm/s; telemetry identical over 3 replays within a launch for a kinematic robot, and within a tolerance tau across fresh launches for the articulation Jackal (amended 2026-10-18, DEC-39; tau measured at solver 150) | W2 | More solver iterations → WheelCollider (T6) → kinematic NavMeshAgent (FB2) |
| T5 | Owned curb and ramp prefabs (adapted from the note's Terrain test, since Terrain is never built in core; design judgment) | 5 cm curb climbed; 0.12 m curb not climbed (an early D12a check); 20° ramp with a 0.15 m CoM payload does not tip, with 0.6 m it tips (D10a); no tunnelling | W2 | Curb height becomes a seeded variable; the Husky remains the higher-curb fallback |
| T6 | WheelCollider variant of T4/T5 (only if T4 fails, cut BC2) | All 4 wheels grounded at t = 0.1 s; T4 criteria | W2 | Toggle `enabled` after build; otherwise drop the variant |
| T7 | NavMesh bake in EditMode | Identical path over 3 replays; a 0.40 m door is flagged | W2 | Investigate bake settings before G1b |
| T8 | Import Starter Assets 2.0.1 into a staging project | Compiles; licence text hashed; `Avatar.isHuman`; owned prefab extracted | W0 | CC0 Kenney rigged character (qualified in W1) |
| T9 | Kinematic humanoid through a doorway at walk speed; forearm and hand envelope measured | Foot-skating ratio < 10% on a straight walk; identical replays; r_h reported (straight walking and turns up to 90°) | W2 | Root motion ("agent follows animation"), then foot inverse kinematics; otherwise report sliding as a driver artefact |
| T14 | Budget in a furnished room | **Revised** from the note's 90 s: warm job ≤ 120 s (excluding the snapshot copy, which has its own ≤ 10 s target, TP2) with GPU memory (VRAM) ≤ 2 GB (§12.2) | W4 | Drop the WheelCollider variant first; then the capture drop order (FB4, §12.2) |

## 6. Assets, licences and exclusions

### 6.1 Licence tiers (key decision KD9)

| Tier | Licences | What it allows in Stage 3 |
|---|---|---|
| **Tier 1** | CC0, MIT-0, Apache-2.0, BSD-3 | Critic-visible; committed to the repository and shipped in run bundles with licence texts |
| **Tier 2** | Unity Companion License v1.4 without an AI-input clause | Critic-visible; shipped only inside the Unity bundle together with its licence text |
| **Tier 3** (excluded) | Standard Asset Store EULA (including free Unity packs), Quaternius licence, Mixamo terms, Synty, CC BY-NC, research-only datasets (motion data derived from AMASS, a research-only motion-capture dataset; HM3D, §6.4; both excluded in the spine's template table) | Not in scenes, bundles or critic inputs, and not even as parameter sources for templates |

The Asset Store EULA forbids distribution except "as incorporated and embedded" in a product (§2.2.1(b)), automated access (§3.3), gathering assets for datasets or AI inputs (§3.8(v)) and use "as inputs for artificial intelligence or machine learning model programs" (§2.2.1.1(g)) ([assets note](research/notes/assets_robots_environments.md) §2; [Unity mechanics note](research/notes/unity_mechanics.md) §7, which also dates the terms to 4 Dec 2024). Treating a vision critic that views renders as covered by §2.2.1.1(g) is the conservative reading, not settled law.

### 6.2 Concrete bundles

| Bundle item | Source | Licence | Size and format | Import notes |
|---|---|---|---|---|
| Kenney **Furniture Kit** (indoor props, ≈ 20 used) | kenney.nl/assets/furniture-kit | CC0 | 120–140 files; mirror zip 5.6 MB; OBJ (FBX/glTF on current kits, to verify) | Stylised, not metric: set import scale so a chair seat is ≈ 0.45 m; one URP/Lit material per palette texture |
| **Poly Haven** furniture models (2–4 detailed shadow casters) | api.polyhaven.com | CC0; API users show "Powered by Poly Haven" | FBX per resolution; download at 1K; e.g. `ArmChair_01` 5,626 polygons, dimensions reported in mm | Check FBX unit scale against the API `dimensions`; map the physically based texture maps onto URP/Lit |
| Kenney **City Kit Roads** + **Suburban**, **Nature Kit**, **Car Kit** (outdoor) | kenney.nl | CC0 | Roads: 90 files, 65+ models (v2.2); Suburban zip ≈ 1.9 MB; Nature and Car kits: to measure at admission | Grid-snapping tiles; cars as scripted movers need convex or compound colliders |
| Poly Haven **ground textures** (outdoor) | api.polyhaven.com | CC0 | 1K PNG | Applied to owned ground tiles |
| **Clearpath Jackal** URDF and meshes | github.com/jackal/jackal | BSD-3 | URDF/xacro, meshes | Offline import (§5.1); sensor meshes excluded; LICENSE and copyright line shipped |
| **Starter Assets** Third Person 2.0.1 | Asset Store 196526 | Treated as UCL: the listing label reads only "Non standard EULA", and UCL comes from secondary snippets ([drivers note](research/notes/gap_robot_drivers.md) §5); confirmed and hashed by OP at T8, subject to §6.4(a) | Unity package, 76.7 MB | Extract only armature, Avatar, clips and Animator Controller in a staging project (T8) |
| Kenney rigged character (humanoid fallback) | kenney.nl | CC0 | To measure; existence and humanoid rig recalled, not verified | Qualified in W1 (`Avatar.isHuman`, walk clip); used only if OD-11 at G1a selects it |
| Owned prefabs | SceneLab | Project licence | n/a | Room shells, doors, curbs, ramps, carts as primitives where no catalogue asset fits (design judgment) |

Pinned tooling: URDF-Importer v0.5.2 (offline only), AI Navigation 2.0.16, the Render Pipeline Converter for Built-in materials, glTFast 6.0.1 only if glTF is preferred. Footprints stay well under the 512 MiB per-job upload cap.

**Each bundle ships** `catalogue.json` (asset id → source URL, archive and per-file SHA-256, SPDX id, licence-text hash, author, retrieval date, scale and axis fix, polycount, texture size, material variants, physics materials), `LICENSES/` (BSD, Apache and UCL texts) and `ATTRIBUTION.md`. A family's template, catalogue and Library snapshot hashes enter the runtime lock; agents only ever pick catalogue ids.

### 6.3 Admission gates (summary; the workflow is in [03](03_agent_architecture.md))

Inside a run, an unmet `AssetNeed` is logged and filled by the nearest admitted asset or a primitive proxy, so runs never wait for procurement. Outside runs, OP admits an asset only if: tier ∈ {1, 2}; no AI-input restriction; ≤ 20k triangles and ≤ 2,048 px textures (design judgment); a scale check passes (door ≈ 2.0 m, chair seat ≈ 0.45 m); movers have convex or compound colliders; the download is data only, never scripts. Import and bake yield new template, catalogue and snapshot hashes, a smoke build and a re-timing. The catalogue is frozen in W4, before G2a (OD-10 in [07](07_work_plan_timeline_and_risks.md)); a later admission creates new hashes, is recorded as a deviation and never enters Study 1 runs (design judgment).

### 6.4 Excluded sources and why

| Excluded | Reason | Source |
|---|---|---|
| **Asset Store EULA packs**, including free Unity ones (Terrain Sample Asset Pack 1.6 GB; URP Terrain sample 2.8 GB) | No redistribution; AI-input clause; also too large for the bundle, and the 2.8 GB sample is a VRAM risk on the 6 GB GPU | [assets note](research/notes/assets_robots_environments.md) §2, §4 |
| **Mixamo** | Raw character and animation files cannot be redistributed; ML-training exclusion (FAQ copy, moderate confidence) | [assets note](research/notes/assets_robots_environments.md) §2 |
| **Robot Kyle** | Deprecated on the Store; existing owners only | [drivers note](research/notes/gap_robot_drivers.md) §5 |
| **Unity Simulation Pro** (AMR prefabs) | Requires a Unity Industry licence | [assets note](research/notes/assets_robots_environments.md) §5.1 |
| **Sketchfab** | Epic is winding it down; CC0 models cannot migrate to Fab; downloads need OAuth; CC0 models can exceed 100k faces (one sampled CC0 "Side Chair" had 100,142) | [Unity mechanics note](research/notes/unity_mechanics.md) §7; [assets note](research/notes/assets_robots_environments.md) §7.1 |
| **Quaternius** | Current licence forbids standalone redistribution; not CC0 despite common claims | [assets note](research/notes/assets_robots_environments.md) §2 |
| Synty packs | Paid; Asset Store EULA | [assets note](research/notes/assets_robots_environments.md) §3 |
| AWSIM assets (CC BY-NC), Unity-RL-Playground motion data (from AMASS, a research-only motion-capture dataset), cloisim sample resources ("Other") | Non-commercial or unclear terms; code may be read as wiring reference only | [template note](research/notes/gap_template_learning.md) §2 |
| AI2-THOR meshes (authors to verify); HM3D, the Habitat-Matterport 3D dataset (authors to verify) | AI2-THOR: third-party asset provenance unverified; HM3D: licensed for academic, non-commercial research only, and not in Unity formats | [assets note](research/notes/assets_robots_environments.md) §2–§3 |

**Open licence actions.** (a) Starter Assets is Store-acquired, and the Store terms (updated 4 Dec 2024) have no explicit §3.8 carve-out for Provider-licensed assets, so its Tier-2 status is not certain under the conservative reading: OP hashes its licence text at T8, the CC0 fallback is qualified in W1, and OP may ask Unity in writing about renders shown to a vision model (OD-18). (b) OP asks Clearpath and Unitree to confirm that repository BSD-3 covers the meshes (OD-10). (c) No Tier-3 bytes anywhere; Store packs a human consults are recorded only as recipes with hashes. (d) Every machine running Unity needs a licence plan that permits this use (OD-5, at G0).

## 7. Online sources for inspiration and how the scouts use them

Three language-model roles touch online sources, always outside confirmatory runs and never writing scenes: the **Asset Scout** (at most three cited candidates per `AssetNeed`, or abstain), the **Asset Surveyor** (a `SurveyReport` re-verifying licence and facts) and the **Template Scout**, whose sources are turned into typed fragments by an owned `TemplateExtractor`. Contracts are in [03](03_agent_architecture.md); Study 3 tests them. Everything enters as data (spec fragments, motif parameters, admitted meshes), never as code.

| Source | Licence | Access | What is learned or taken | Used by |
|---|---|---|---|---|
| **Poly Haven** | CC0 | REST: `/assets?type=models&category=…`, `/info/{id}`, `/files/{id}`, `/search?q=` | Props and ground textures with polycount and metric dimensions | Asset Scout (primary indoor-prop source) |
| **Kenney** kits | CC0 | Web pages and zip downloads; stable slugs, no API | Furniture, city, nature and car kits; tile vocabulary | Asset Scout (manual download by OP) |
| **GitHub** repositories | Per repo | Search API (10 requests/min unauthenticated, 30 authenticated; 1,000-result cap), then raw `LICENSE` | URDFs (Jackal, Husky, TurtleBot3, Unitree); wiring references: lge-ros2/cloisim (MIT; builds Unity scenes from Gazebo SDF, the Simulation Description Format, at runtime), Gopher-In-Unity (MIT), Unity-RL-Playground (Apache-2.0), Unity open-project-1 (Apache-2.0), AWSIM code (Apache-2.0), BoatAttack (UCL) | Asset Scout; Template Scout (no bytes imported from projects) |
| **OpenUPM** registry | Per package | `package.openupm.com/-/v1/search?text=` | Install coordinates, e.g. URDF-Importer 0.5.2-preview | Asset Scout |
| **Unity Learn and Hub templates** (Starter Assets, URP 3D Sample, mixed-reality template) | UCL, or the template's own `LICENSE` (URP 3D Sample's licence not found online; to verify) | Manual | Camera rigs (presentation presets only), controller wiring, URP volume and lighting presets | Template Scout |
| **Unity Robotics Hub, Nav2-SLAM example** | Apache-2.0 | GitHub | TurtleBot3 drive parameters and `AGVController` structure (re-implemented, not imported: it needs ROS (Robot Operating System) and legacy input, and was tuned at 0.01 s) | E2, as reference for the Jackal drive |
| **Unity Robotics-Warehouse** | Apache-2.0 | GitHub | A parametric warehouse generator (rows, columns, fill, sun angle); reference only, since its shelf-aisle motif is cut (BC3) | Template Scout |
| **ML-Agents** | Apache-2.0 | GitHub / Package Manager (4.1.0 released for 6000.3) | Walker ragdoll and policy | EXT-4 only |
| **ProcTHOR-10K** (Deitke et al. 2022), **AI2-THOR iTHOR** (authors to verify), **AWS RoboMaker Small House / Small Warehouse** | Apache-2.0; Apache-2.0 (asset provenance unverified); MIT-0 (archived) | JSONL; Unity YAML read by the owned extractor; SDF | Room graphs, object placements, light rigs with shadow choices; Study 3b's indoor exemplar pool | Template Scout |
| **Unity Asset Store** | EULA | Human browsing only | Inspiration; the Asset Scout writes **suggested Store queries** (search terms or Editor Quick Search `store:` tokens) that a human may run by hand | Human only; nothing admitted |

**Discipline.** Network access happens only at operator time; Study 1 cells see only the frozen catalogue and motif schemas; network-free exemplar retrieval exists only in Study 3b. Scouts see the GoalSpec, never gate targets, fixture constants or defect metadata; critics and evolution never see exemplars; every fragment passes a leakage constant scan and one smoke build ([research note](research/notes/gap_template_learning.md) §4, §6).

**Worked example** (illustrative; contracts in [03](03_agent_architecture.md#113-admission-workflow)):

1. `AssetNeed{category: planter, height 0.6–1.0 m, ≤ 20k triangles, convex collider, Tier 1}` is logged during a yard run and filled in-run by the nearest admitted asset or a proxy.
2. Offline, the Asset Scout queries Poly Haven (`/search?q=planter` and `/assets?type=models&category=…`), screens `polycount` and `dimensions` (millimetres converted to metres) and returns at most three cited drafts (URL, SPDX id, dimensions, polycount) or `INSUFFICIENT_EVIDENCE`.
3. The Asset Surveyor re-fetches `/info/{id}` and the licence and writes a `SurveyReport`; any mismatch rejects the draft.
4. OP admits or rejects against the gates in §6.3; an admitted planter gets new catalogue and snapshot hashes before the W4 freeze.

## 8. Task and prompt sets

### 8.1 Counts

| Set | Count | Per family and robot | Content | Used for |
|---|---|---|---|---|
| **Track G** | 32 at S-full, S-mid and S-lean; 40 at S-plus; 24 at S-min | 16 per family = 8 Jackal + 8 humanoid at S-full; other sizes keep family × robot balanced (design judgment) | Non-seeded hazard-dense prompts (§8.2) | C1, C2, refinement vs one-shot, MA vs S\* |
| **Track R** | 16 + 7 reserves | 8 per family; 10 Jackal, 6 humanoid (§9.4; changed 23 Oct 2026 by DEC-51, FB11: 11 Jackal, 5 humanoid) | A clean reference plus one hidden defect; the prompt never mentions it | C2, PC-R, H-T, retries vs structure, execution grounding |
| **Prevalence arm** | 16 | 8 per family | Robot-scene prompts written by RB **without** the hazard template; one MA-static root, one execution, 3 replays | The static–dynamic gap outside the template |
| Dev / burn-in | 3 Track G prompts per family + 4 Track R variants | n/a | Never D11 or D12; the Track R variants use D3, D6, D7 and D10b in dev scenes (design judgment, frozen at G3) | Tuning only; never reported |
| Study 2 | 3 base prompts × N ∈ {5, 30} objects | `apartment_v1`, Jackal | Reference partitions into zones Z1–Z3 | Study 2 |
| Study 3a / 3b | 40 asset needs (20 per family; 10 unsatisfiable from Tier 1) / 24 Track G prompts (12 at S-mid and below) | n/a | [06](06_evaluation_protocol.md) | Study 3 |

### 8.2 How Track G prompts are written

RA, who does not run agents, writes Track G prompts in W3 from a template (layout × robot × motion task × lighting intent × hazards). Each prompt has 8–20 catalogue objects; 1–3 lights at specified poses, at least one shadowing the route; 3–6 spatial relations; a route passing close to at least two objects (the close pass: within the robot's NavMesh clearance + 0.25 m, 0.68 m for the Jackal and 0.675 m for the humanoid, its value following r_h at G1b; DEC-58, 26 Oct 2026, superseding the 0.5 m first written here); at least one scripted mover crossing the route; in half the prompts, "the robot's shadow is visible in camera X"; and, for outdoor Jackal prompts, a curb or ramp. Every hazard is compiled into a scenario obligation (§10.3): a mover into OB-MOVE; route proximity and a curb, ramp or threshold into OB-PROX; lights into OB-LIGHT; a shadow requirement into OB-SHADOW (hard only if DM1a is promoted, §9.6; worded for the sun, §11.1); robot, regions and payload into OB-ROBOT.

**Counts and balance** (design judgment). RA writes 40 Track G prompts (the S-plus maximum, since the design size is chosen only at G3) plus the 6 dev prompts in W3. Smaller designs take the preregistered balanced prefix (random order with seed 20261004, stratified over family × track × robot; [06](06_evaluation_protocol.md#7-blocking-randomisation-interleaving-and-nuisance-control)) within each family × robot cell. The "shadow visible" requirement is balanced at 4 of 8 prompts per family × robot cell at S-full, and the prevalence arm at 4 prompts per family × robot. E2 writes the clean Track R prompts and reference specs together with the fixtures (W4 apartment, W5 yard); RB reviews their GoalSpecs defect-blind as they become available: the apartment GoalSpecs in W4 and the yard GoalSpecs in W5, after the yard fixtures (Mon–Wed), so that the review finishes before E2's GoalSpec diff and any lintability relabelling ahead of Prereg-1 (§8.4; [07](07_work_plan_timeline_and_risks.md#54-week-by-week)). Clean Track R prompts for D10a, D10b, D12a and D12b name the ramp, curb or threshold and the payload, so the defect-blind GoalSpec carries the corresponding obligations.

An indoor example: *"The Jackal carries a parcel from the hall to the kitchen in late-afternoon light through the west window; a cleaning cart crosses the hallway on its way to the store room; the robot's shadow should be visible from the doorway camera."* An outdoor example (illustrative): *"The walking figure crosses the yard from the gate to the bench while a delivery cart drives along the curb; keep its shadow visible from the yard camera."*

### 8.3 Difficulty strata

Each task records its features (object count, lights, movers, curb or ramp, shadow requirement, robot, family) and, on Track R, its lintability class and held-out status. Analyses are stratified with sign-consistency checks ([06](06_evaluation_protocol.md#63-strata-moderators-sensitivities-interim)); **strata of four or fewer blocks are descriptive only**.

| Stratum | Levels | Blocks at S-full | Status |
|---|---|---|---|
| Track G family × robot | Indoor Jackal, indoor humanoid, outdoor Jackal, outdoor humanoid | 8 each (10 at S-plus, 6 at S-min) | Analysed |
| Track R family × robot | Indoor Jackal (R03, R11, R12, R14, R16); indoor humanoid (R01, R09, R15); outdoor Jackal (R04–R07, R10); outdoor humanoid (R02, R08, R13). *Changed 23 Oct 2026 (DEC-51, FB11): R02 → RR6 is outdoor Jackal, so outdoor Jackal (R02, R04–R07, R10) and outdoor humanoid (R08, R13)* | 5; 3; 5; 3 (*since DEC-51: 5; 3; 6; 2*) | Jackal strata analysed; humanoid strata descriptive only |
| Track R lintability | EMERGENT; LINT-geom; LINT-spec; VIS-0 | 6; 5; 3; 2 (*since DEC-51: 5; 5; 4; 2, R01 → RR5 being LINT-spec*) | LINT-spec and VIS-0 descriptive only |
| Track R defect class | Held-out (R03, R06, R14) vs dev-seen | 3 vs 13 | Held-out descriptive only |
| Track G hazard load (design judgment, bins frozen in Prereg-1) | Movers 1 vs ≥ 2; objects 8–13 vs 14–20; shadow requirement yes/no; curb or ramp yes/no | Depends on the frozen prompts | Moderator; the easy-block definition for H-C is drawn from these bins |

E1 computes the features from each frozen GoalSpec in W4 and OP signs them off at G3. The moderator for H-K (S\*-struct's first-candidate valid rate) is defined in Prereg-1 ([06](06_evaluation_protocol.md)).

### 8.4 Freezing and held-out discipline

- E1 reviews hazard coverage; E2 checks prompts for forbidden constants (defect and gate values) and tutorial names; OP signs off every Track G GoalSpec.
- Track R GoalSpecs are compiled from the **clean** prompt and reviewed by defect-blind RB; E2 diffs them against the defect list, and a constraint that pins a defect's control value forces that task's lintability label to be re-derived before Prereg-1.
- RB writes the prevalence prompts in W4. All task, prompt and GoalSpec hashes are frozen in Prereg-1; dev prompts never enter reported tables.
- **Held-out defect classes:** D11 and D12 never appear in dev or burn-in agent runs, in any prompt or in any rubric (they are still used for metric validation, which runs no agent); repair is reported separately for held-out and dev-seen classes. **Dev-seen** means every library class except D11 and D12, whether or not a dev variant uses it.
- A contamination canary guards against public templates in model training data: a probe asks agents to reproduce "FloorPlan1" and "small_house" by name, and generated specs are scanned for near-copies of them ([research note](research/notes/gap_template_learning.md) §6).
- **Manipulation check and C1 status.** Burn-in estimates, on the dev prompts and with Wilson intervals, s (MA-static's first-pass static-valid rate), g (share of first-pass static-valid candidates that are dynamic-invalid) and r (MA's repair rate of dynamic failures). The manipulation check passes if g ≥ 0.20; C1 stays confirmatory only if the projected effect s·g·r ≥ 0.20, after at most one template-hardening pass (more hazards per prompt). Details in [06](06_evaluation_protocol.md).

## 9. Seeded-defect library

### 9.1 Lintability classes and expected repairers

Classes are defined against the shared t = 0 pre-check (oriented-box overlap above 0.01 m, out-of-bounds, support, and straight route-corridor clearance with half-width = robot half-width + 0.05 m; no turn sweep, schedules or lighting lints).

| Class | Definition | Expected to repair it (design judgment) |
|---|---|---|
| **VIS-0** | Visible in MA-static's own t = 0 evidence or the pre-check; a negative control | Every cell |
| **LINT-spec** | A spec-structure lint would catch it (e.g. a light attached to a moving body) | MA, MA-verdict, S\*, S\*-struct; MA-static only if its own reasoning lints the spec |
| **LINT-geom** | A geometric or kinematic forward lint would catch it (routes, schedules, camera distance, turn sweep) | MA, S\*, S\*-struct; MA-verdict partly |
| **EMERGENT** | Depends on physics or animation outcomes not stated in the spec | MA, S\*, S\*-struct (needs time-resolved values) |

### 9.2 Library

Every defect changes one writable field and has a one-field clean control (in parentheses). In the Track R column, I = indoor `apartment_v1` and O = outdoor `street_yard_v1`. Labels and parameters are hidden from every prompt; magnitudes are plan values measured in burn-in (design judgment; base library in the [motion-metrics note](research/notes/gap_motion_metrics.md) §5). The FM column names the single-agent failure mode each defect probes ([04](04_single_agent_failure_modes_and_ablations.md)); the cells expected to repair each defect follow from its class (§9.1).

| ID | Defect (control) | Class | FM | Injection pointer | What fails, and when | Detecting gate | Track R |
|---|---|---|---|---|---|---|---|
| **D2** | URP shadow distance 8 m (25 m); the Jackal drives 5 → ≈ 18 m from the elevated shadow-reference camera | LINT-geom | FM3 | `/lighting/urp/shadow_distance_m` | Shadows fade with distance **from the camera**, so the robot's shadow vanishes in `yard_fixed` while the chase view keeps it | DM1a on stream B + canonical probes (if promoted) | R07 (O, Jackal); RR7 (O, humanoid) |
| **D3** | Sun parented to the robot (world) | LINT-spec | FM3 | `/lighting/sun/attach_to` | After the first turn every shadow rotates with the robot | LPI (DM1c soft) | R09 (I, humanoid); R10 (O, Jackal) |
| **D4** | Kinematic door closes on the route at t = 8 s, no carving (carving on; the control scene offers an alternative route) | LINT-geom | FM3 | Door motion, `nav.role` | Robot meets a closed door the NavMesh still thinks open | DM2a, DM3 | R11 (I, Jackal) |
| **D6** | Cart parks on the route at t = 5 s, carving off (on) | LINT-geom | FM3 | Cart motion, `nav.role` | Robot stalls behind the cart | DM3 stuck, DM2a | R12 (I, Jackal); R13 (O, humanoid) |
| **D7** | Hairpin-turn hand sweep: furniture r_h + 0.05 m from the inside vertex of a hairpin the geometry forces (0.30 m further) | EMERGENT | FM3 | Placement | The capsule clears but the turning hand sweeps ≈ 0.05–0.10 m beyond r_h; DM2b ≈ 0.05 m (estimate, measured at T9; at t ≈ 13.8 s in the R01 worked example) | DM2b | R01 (I); R02 (O); humanoid *(dropped 23 Oct 2026, DEC-51: FB11 triggered, R01 → RR5, R02 → RR6)* |
| **D9** | Humanoid `baseOffset` −0.05 m (0) | VIS-0 | FM3 | `/robots/r/params/base_offset_m` | Feet sink into the floor | DM4b in pre-roll | R15 (I, humanoid) |
| **D10a** | Payload CoM 0.6 m on a 20° ramp (0.15 m): static tip-over angle ≈ 12° < 20° (control ≈ 41°) | EMERGENT | FM3 | `/robots/r/payload` | Jackal tips on the ramp | DM5 | R04 (O, Jackal) |
| **D10b** | Wheel friction 0.1 on a 15° ramp: μ_eff = min(0.1, μ_ground) = 0.1 < tan 15° = 0.27 (1.0; μ_eff ≈ 0.8) | EMERGENT | FM3 | `/robots/r/params/wheel_friction` | Wheels spin, robot slides back | DM3 stuck (DM6 soft) | R05 (O, Jackal) |
| **D11** | Planter excluded from the bake (`nav.role = ignored`) 0.30 m from a turn vertex: outside the 0.26 m straight corridor, inside the 0.334 m turn sweep (planter baked) | LINT-geom | FM3 | `/objects/k/nav/role` + placement | Chassis corner clips the planter during the in-place turn | DM2a | R14 (I, Jackal), **held-out class** |
| **D12a** | 0.12 m curb on the route, above 0.75 × wheel radius = 0.074 m (0.05 m) | EMERGENT | FM3 | `/shell/features` | Jackal cannot climb | DM3 stuck / DM2a | R06 (O, Jackal), **held-out class** |
| **D12b** | 0.12 m indoor door threshold (0.03 m) | EMERGENT | FM3 | `/shell/features` | As D12a, indoors | DM3 stuck / DM2a | R03 (I, Jackal), **held-out class** |
| **D14** | Sun attached to a moving cart (world) | LINT-spec | FM3 | `/lighting/sun/attach_to` | Every shadow sweeps with the cart | LPI (DM1c soft) | Reserve RR4 only (O, Jackal) |
| **D15** | Door 0.40 m, narrower than the ≈ 0.42 m Jackal (1.20 m since DEC-49; 1.00 m before) | VIS-0 | FM1 | Opening width | Blocked at t = 0 | Pre-check / DM3 blocked(0) | R16 (I, Jackal) |
| **D16** | A cart with `cast_shadows = off` crosses the sunlit route at t ≈ 8–12 s while OB-SHADOW requires moving objects to cast shadows in `yard_fixed`; the cart starts in shade, so the missing shadow is invisible at t = 0 (control: `cast_shadows = on`) | LINT-spec | FM3 | `/objects/k/render/cast_shadows` | A moving object without a shadow in the sunlit band | DM1a on stream B + t = 10 s probe (if promoted) | R08 (O, humanoid) |
| D1, D5, D8, D17 | Robot shadow off; chair excluded from the bake; humanoid at 1.6× clip speed with the blend pinned; an invisible shadows-only proxy (fixture-injected, not expressible in the spec) | n/a | FM3 | n/a | n/a | Validation only: DM1a, DM3, DM4a, DM1b (ghost) | n/a |
| D13 | Retired: with r_h set from the measured envelope, the 0.70 m door it used is impassable, so it would be VIS-0 | n/a | n/a | n/a | n/a | n/a | n/a |
| CAL1–CAL4 | Door 0.40 m (static); a 5 cm floating prop; spawn interpenetration; +3.5 EV exposure | n/a | n/a | n/a | n/a | Static gates; exposure window | Calibration only |

**Shadows under motion and dynamic collisions**, the brief's example ("whether the shadows still make sense or whether there are collisions in more complex setups"; [§2.2](#22-what-the-brief-asks-and-where-this-file-answers-it)), map onto the library as follows: rendered shadows are probed by D2 (camera distance), D16 (a moving caster without shadows), D1 (validation) and D17 (ghost); light pose by D3 and D14; dynamic collisions by D4, D6 and D11 (robot body), D7 (humanoid hand) and D12 (wheel versus step).

### 9.3 Injection mechanics

E1 owns the defect-injector logic and determinism hashes; E2 owns the Unity-side fixtures and controls. On Track R, the seeded root is precomputed once per task (one seed-0 execution), shared by all cells and not counted against any cap. Gate names are generic (`H.dyn_robot_penetration`, never `D6_cart`). Track R repair counts only if DVC holds **and** the defect's detecting metric is back inside its control band on all replays **and** protected objects are intact.

**Control band** (per task, frozen in Prereg-1; design judgment). For a continuous detecting metric (for example DM2a or DM2b depth, DM1a presence, LPI displacement), the band is [min − τ, max + τ] of that metric on the clean control over replay seeds 11, 22 and 33 with the same perturbations, where τ is the metric's burn-in determinism tolerance (§13). For a binary gate (blocked, stuck, tip-over) the band is "the gate passes on all replays". E1 computes the bands from the control runs in the pre-campaign, and they enter the Prereg-1 hash. This rule decides the repair outcome for PC-R, H-T, H-S and H-G.

### 9.4 Track R composition

6 EMERGENT (R01–R06), 8 LINT (LINT-spec R08, R09, R10; LINT-geom R07, R11, R12, R13, R14) and 2 VIS-0 (R15, R16); 8 per family; 10 Jackal and 6 humanoid. *Changed 23 Oct 2026 (DEC-51, the humanoid EMERGENT fallback FB11 of §9.6 triggered; the text above is the plan as written): D7 is dropped, R01 → RR5 (indoor humanoid, LINT-spec) and R02 → RR6 (outdoor Jackal, EMERGENT), so Track R has 5 EMERGENT (R02–R06), 9 LINT (LINT-spec R01, R08, R09, R10; LINT-geom R07, R11, R12, R13, R14) and 2 VIS-0; 11 Jackal and 5 humanoid. EMERGENT is now all Jackal (R03 indoor; R02, R04–R06 outdoor), and the larger EMERGENT × robot confound (no humanoid EMERGENT task) is reported, as §9.6 requires.* Indoor EMERGENT mixes robots (R01 humanoid, R03 Jackal); outdoor EMERGENT is R02 humanoid plus R04–R06 Jackal, a stated EMERGENT × robot confound. Held-out classes occupy R03, R06 and R14.

### 9.5 Reserves

RR1 gate closes at t = 10 s (O, Jackal; LINT-geom); RR2 unbaked lamp post near a turn vertex (O, Jackal; LINT-geom); RR3 cart enters from the side at t = 10 s (O, humanoid; LINT-geom); RR4 = D14, sun attached to a cart (O, Jackal; LINT-spec); RR5 humanoid in the run-blend speed range past furniture at r_h + 0.05 m (I, humanoid; LINT-spec, since a speed-versus-clip lint catches it); RR6 wheel friction 0.1 on a 10° ramp, tan 10° = 0.18 (O, Jackal; EMERGENT); RR7 = D2 with the humanoid (O, humanoid; LINT-geom).

### 9.6 Substitution rules (decided at G2b, recorded in Prereg-1)

- **Shadow branch.** DM1a becomes a hard gate only with 100% recall on D1, D2 and D16 and 0 false positives on clean controls × 3 seeds × both families, through the ShadowProbe route or, failing that, the pre-committed on/off differential pair (§11.1) validated by the same rule. DM1b is promotable separately on D17. D3 is validated through LPI (hard) and DM1c (soft). If no shadow route is promoted: R07 → RR1 and R08 → RR3; R07 and R08 are scored as secondary soft tasks; DM1 is reported as soft with rater agreement; shadow validity is declared outside the primary outcome; D3 stays primary only as a light-pose case.
- **Humanoid EMERGENT** (fallback FB11). D7 is kept only if it forces DM2b on every string-pulled (shortest-corner) dev path while its control keeps a margin of at least 0.05 m × 3 seeds × both families; otherwise R01 → RR5 and R02 → RR6, and the larger EMERGENT × robot confound is reported.
- **Physics-driver fallback.** If the Jackal goes kinematic, R03–R06 become not applicable and are replaced by the next unused reserves in the order RR5, RR2, RR4, RR1; the reduced EMERGENT count is reported.

### 9.7 Validation matrix

Every hard gate must show 100% recall on its defect fixtures and 0 false positives on clean controls, each × 3 seeds, in every family where the gate applies, at G2a (apartment, 27 Nov) and G2b (yard, 2 Dec). This is instrument validation, not a finding. Fixtures marked "new" are validation-only additions that close gaps in the library (design judgment); they extend the obligation fixtures of backlog item S3-B10 in [07](07_work_plan_timeline_and_risks.md). E2 builds the Unity-side fixtures and controls; E1 owns the injector logic and the verifier.

| Gate | Defect fixtures (family: I indoor, O outdoor) | Clean controls |
|---|---|---|
| DM2a robot–obstacle | D4 (I), D6 (I, O), D11 (I), D12a (O), D12b (I) | One-field controls; clean references |
| DM2b limb–prop | D7 (I, O) | D7 controls; humanoid references |
| DM3 blocked, stuck, arrival | D4, D5, D6, D10b, D12a, D12b, D15 (blocked at t = 0) | One-field controls; references |
| DM4b feet | D9 (I); **new**: D9 in the yard (O) | D9 control in both families |
| DM5 tip-over | D10a (O); **new**: D10a on an indoor ramp feature (I) | D10a controls |
| LPI | D3 (I, O), D14 (O) | World-frame sun |
| Prop displacement > 0.1 m | **New**: a dynamic prop pushed by a scripted cart (I, O) | Same cart passing clear |
| OB-MOVE | **New**: requested mover's motion set to none; mover removed (also fails `H.required_entities`) (I, O) | References |
| OB-PROX | **New**: route kept beyond the close pass from the requested objects (I, O); requested curb or ramp removed from the route (O). Changed 26 Oct (DEC-58): the close pass is 0.68 m for the Jackal and 0.675 m for the humanoid (it read > 0.5 m); no built fixture's verdict changes (`artifacts/obprox-close-pass-recheck-r1/`) | References |
| OB-LIGHT | **New**: a GoalSpec light displaced 0.1 m (I, O) | References |
| OB-ROBOT | **New**: goal region moved (I, O) | References |
| DM1a, DM1b (only if promoted, §9.6) | D1 (O), D2 (O), D16 (O); D17 (O) for DM1b. Changed 26 Oct (DEC-56, operator item 4): the indoor D1 and D17 are not built, since DM1a measures nothing in the reference apartment, whose floor lies in wall shadow at its 30° sun | One-field controls; references |
| Exposure window (§11.3) | CAL4 (I, O) | References and Track R controls |
| Static set | CAL1–CAL3, D15 | References |

**Job count.** The base set is 17 validation defects (D1–D17 without the retired D13 and with D14 counted as reserve RR4, D10 and D12 split into a and b) plus 7 reserves, each defect and control × 3 seeds, and 72 calibration captures ([06](06_evaluation_protocol.md#23-design-sizes-runs-demand-and-test-sizes)). The new fixtures add 15 fixtures × 3 seeds = 45 jobs (design judgment): ≈ 1.4 h at the 115 s per validation job used in [07](07_work_plan_timeline_and_risks.md#64-worker-hour-budget-summary) §6.4, ≈ 2.7 h at 200 s (estimate). With them the pre-campaign needs ≈ 46–62 h of the 90 h available, against the spine's 44–60 h without them ([06](06_evaluation_protocol.md#23-design-sizes-runs-demand-and-test-sizes) §2.3).

**Lintability check.** At fixture freeze (W4 apartment, W5 yard) E1 checks that every non-VIS-0 seeded root passes the shared t = 0 pre-check and that every VIS-0 root fails it or is visible in t = 0 evidence; any mismatch relabels the task before Prereg-1.

## 10. Hard gates, obligations and soft metrics per family

### 10.1 The `test_profile` registry

Stage 2 had one hard-coded gate set. Stage 3 keys gates by family × robot: `room/jackal`, `room/humanoid`, `yard/jackal`, `yard/humanoid` (plus Stage 2's `pipe_v1`, untouched). The GoalSpec names its profile; the verifier refuses evidence whose capture-profile hash does not match.

| Gate | room/jackal | room/humanoid | yard/jackal | yard/humanoid |
|---|---|---|---|---|
| Static set (§10.2) | yes | yes, + foot–floor | yes | yes, + foot–floor |
| DM2a robot–obstacle ≤ 0.01 m, 0 non-allowed contacts | yes | yes | yes | yes |
| DM2b limb and hand–prop ≤ 0.01 m after 0.5 s | n/a | yes | n/a | yes |
| DM3 not blocked at t = 0; stuck ≤ 3 s; arrival ≤ 30 s | yes | yes | yes | yes |
| DM4b sole > 0.02 m below floor for > 0.2 s fails | n/a | yes | n/a | yes |
| DM5 no tip-over | yes | n/a | yes (ramps, curbs) | n/a |
| LPI: GoalSpec-fixed lights move < 0.01 m and < 0.5° | yes | yes | yes | yes |
| No unscripted prop displaced > 0.1 m | yes | yes | yes | yes |
| OB-MOVE, OB-PROX, OB-LIGHT, OB-ROBOT (as compiled) | yes | yes | yes | yes |
| Promotable: DM1a presence ≥ 0.6, DM1b ghost ≤ 2%, OB-SHADOW | if promoted | if promoted | if promoted | if promoted |
| Soft: DM1c bearing ≤ 15° and temporal ratio 0.8–1.25; `stale_s`; margins; intent-drift rate; vision-language-model and human scores | yes, + DM6 slip (deferred, BC1) | yes, + DM4a skating ≤ 0.10 | yes, + DM6 slip (deferred, BC1) | yes, + DM4a |

DM1d and DM6 are deferred until after Prereg-1 (cut BC1) and then reported as soft. All thresholds are engineering choices (design judgment) taken from the [motion-metrics note](research/notes/gap_motion_metrics.md) §1–§2 and preregistered with ±50% sensitivity analyses.

### 10.2 Static hard gates (t = 0 and the 2 s pre-roll)

Compiles; no missing scripts; named EditMode tests executed and passed; no exceptions; `H.required_entities` (no repair by deletion); GoalSpec relations; OB-LIGHT and OB-ROBOT at t = 0; support (gap ≤ 1 cm after settle); penetration ≤ 0.01 m; out-of-bounds = 0; required-view mask pixels; specified lights present; humanoid foot–floor contact; evidence complete (9 triplets, 1,501 episode telemetry rows plus the pre-roll rows, the probe sample counts that the capture-profile hash fixes, which are 61 + 31 in the full profile, and object and navigation traces). `H.exposure_window` (§11.3) is hard only if calibrated at G2a (apartment) or G2b (yard), otherwise soft.

**Which named tests gate** (design judgment, reconciling the spine's static gate list with its "Python gates decide" rule). The static gate covers the EditMode tests only (round-trip, catalogue, missing scripts and magenta materials, spawn penetration, support, path at t = 0, lighting, transform authority, avatar); each reads its threshold from the same `test_profile` entry as its Python counterpart. PlayMode named tests (goal, penetration, blocked and stuck, feet, capture completeness, step count) mirror Python dynamic gates: they must execute (evidence completeness), but their pass or fail is diagnostic, and where a test and its Python gate disagree the Python gate decides and the disagreement is logged.

### 10.3 Scenario obligations

Compiled from the prompt, frozen with the GoalSpec and checked from telemetry on every replay:

- **OB-MOVE:** each requested mover keeps a motion and its swept OBB comes within the robot-corridor half-width of the executed robot path at some time.
- **OB-PROX:** requested route–object proximity (e.g. "close to at least two objects", at DEC-58's close-pass distance, §8.2) holds on the executed path. *Proposed extension* (design judgment, frozen in Prereg-1): a prompt-requested shell feature (curb, ramp, threshold) is an OB-PROX subject, so the executed path must cross the feature's footprint (distance 0).
- **OB-LIGHT:** lights the prompt places are within 0.05 m and 2° of their GoalSpec pose at t = 0 (design judgment); LPI covers the episode.
- **OB-SHADOW:** requested shadows are visible in the named camera, which may be only the family's stream-B camera or `chase` (§12.1); compiled for sun shadows only (§11.1); hard only if DM1a is promoted, otherwise soft and excluded from DVC.
- **OB-ROBOT:** robot type, start region and goal region unchanged. *Proposed extension* (design judgment, frozen in Prereg-1): a prompt-requested payload stays present (mass > 0).

Protected ids (`protected_ids`, as the spine defines them) lock against removal and also lock the motion kind, physics role and a non-`ignored` navigation role of protected movers, so the cart in D6 cannot be "repaired" by stopping it. **Protected features** (proposed extension; design judgment, frozen in Prereg-1; listed as proposed extensions in [03](03_agent_architecture.md#72-scenario-obligations) §7.2 and the [glossary](01_research_framing.md#glossary)): a prompt-requested shell feature joins `protected_ids`, so its removal or a change of its kind is denied, while its height or slope stays writable within the GoalSpec's range. Lowering a 0.12 m curb to 0.05 m therefore remains a legitimate repair of D12a, but deleting the curb, routing around it or zeroing the payload of D10a does not pass. Without these extensions, four of the six EMERGENT Track R slots (R03–R06) and the 8 outdoor Jackal Track G prompts could be "repaired" by removing the hazard.

### 10.4 Per-gate acceptance and named tests

In rater session 1 (W6, before Prereg-1), raters RA and RB mark problems on 60 blinded 10 s clips. A hard dynamic gate stays in DVC only if rater recall of its violations is ≥ 0.8 and metric–rater Cohen's κ ≥ 0.6; otherwise it is demoted to soft and DVC-all (with the gate included) is reported beside DVC. Three refinements of the spine's session-1 design (four categories; 20 seeded defects, 20 controls and 20 burn-in winners) make the rule estimable for every gate (design judgment; the same rule and split are used in [06](06_evaluation_protocol.md#92-session-1-w6--4-h-per-rater-metric-validity-and-vlm-calibration) §9.2 and [07](07_work_plan_timeline_and_risks.md#53-w6-critical-chain-to-prereg-1) §5.3).

**(1) Rater categories** map one-to-one to the gates:

| Rater category | Gate it validates |
|---|---|
| Collision (robot body or hand touches something) | DM2a, DM2b |
| Stuck or blocked | DM3 |
| Tip-over | DM5 |
| Feet in the floor | DM4b |
| Object knocked or pushed | Prop displacement > 0.1 m |
| Requested mover stopped or missing | OB-MOVE |
| Shadow wrong or missing | DM1a, DM1b (only if promoted) |

- **(2) Stratified clips.** Each rater-visible gate gets at least 5 violating clips; a clip may count for two gates (D6 shows both a stall and a contact). This needs about 25 violating clips drawn from the seeded defects and the new gate fixtures (§9.7), so the split becomes about 25 seeded-defect clips, 20 clean controls and 15 burn-in winners instead of the spine's 20/20/20.
- **(3) Gates a rater cannot see.** LPI, OB-LIGHT, OB-PROX and OB-ROBOT are transform or geometry checks with no reliable visual signature in a 10 s clip; they are validated by fixtures only (§9.7) and exempt from the rater rule, which Prereg-1 records.

**Named tests** are parameterised by the spec and never assert fixture constants; which of them gate is set in §10.2.

## 11. Motion-time metric algorithms

All metrics are recomputed in Python from logged bytes; C# logs signals and cross-checks. Full specifications are in the [motion-metrics note](research/notes/gap_motion_metrics.md) §2; the spine's revisions (fade handling, stream B, limb capsules) are applied here. Warm-job costs come from the note's §4 and are summarised in §12.2.

### 11.1 DM1 shadows

**Scope.** DM1 measures shadows of the main directional light (the sun) only, because the probe reads the main light's shadow map. OB-SHADOW is therefore compiled only for sun shadows (indoors, within the window's sun patch), and the Track G template words the shadow requirement accordingly (design judgment). Point and spot light shadows are measured only if the on/off pair is built for them (+2.5–5.5 s per job); whether they get a hard gate is decided at G2b with the shadow branch (operator decision OD-13), the [motion-metrics note](research/notes/gap_motion_metrics.md)'s open question 5 (§7). Otherwise the paper states the sun-only scope.

**Probe route (primary).** A second Universal Renderer in the template, opaque filter Nothing, with an owned `ShadowProbe` material in RenderObjects features (Material mode) writing R = `MainLightRealtimeShadow(TransformWorldToShadowCoord(posWS))`, G = `GetMainLightShadowFade` (raw: 0 = full realtime shadow, 1 = fully faded at or beyond Max Distance from the camera) and B = `ComputeCascadeIndex/4`. Probes render from the beauty camera's pose via `SetRenderer(1)` and a `SingleCameraRequest`; Screen Space Shadows stay off; replacement shaders are rejected (no URP equivalent). URP's Max Distance is "the maximum distance from the Camera at which Unity renders the shadows", so shadow loss is camera-relative (verified in the URP 6000.3 manual and `Shadows.hlsl`). **Support mask** (design judgment; to verify at S-PROBE): the probe renderer carries two such features filtered by layer, one for the Support layer writing A = 1 and one for all other layers writing A = 0, so every probe pixel on streams A and B (where no label mask exists) states whether it is a receiver. Spike S-PROBE checks that casters still render under the empty-filter renderer and computes the expected footprint pixels along each defect route; only distances where both defect and control clear the 200 px floor are used, and D2's distances are re-chosen if needed.

**Per sample.** A pixel is shadowed if R′ = lerp(R, 1, G) < 0.5, which applies the distance fade as the beauty render does. Each caster's collider OBB is projected along the logged light direction onto the support plane and shrunk 30% to a core footprint F_k, then projected into the image with the `frames.json` matrices.
- **Caster sets** (design judgment). DM1a's required casters are every robot plus every OB-SHADOW subject, evaluated whatever their `cast_shadows` value says (that is how D1 and D16 are caught). DM1b's footprint set is every renderer in `objects.jsonl` with `cast_shadows ≠ off` plus the shell walls; the builder makes walls with openings from separate boxes around each opening, so no wall OBB spans a window and the sun patch lies outside every wall footprint.
- **DM1a presence** = share of F_k ∩ support pixels that are shadowed (hard threshold ≥ 0.6 if promoted).
- **DM1b ghost** = shadowed support pixels outside every 10 px-dilated full footprint, divided by support pixels (≤ 2%).
- **DM1c** = bearing error between (shadow centroid − caster base) and the GoalSpec light azimuth (≤ 15°), and the temporal ratio ‖Δ shadow centroid‖ / ‖Δ caster base‖ between samples (0.8–1.25); soft.
- **DM1d** = agreement with a 32 × 32 `Physics.Linecast` grid toward the light (deferred, BC1).
- **Abstention order.** (1) Pixels inside two footprints are removed, and robot self-shadow is excluded. (2) A sample abstains if |F_k ∩ support| < 200 px or the caster is occluded (less than 50% of its projected footprint visible as support; design judgment); indoors, a footprint that falls in a wall's shadow outside the sun patch shrinks below the floor in step 1 and abstains. (3) A sample above the pixel floor never abstains because of fade (G > 0), since fading is the defect.
- **Verdict** (design judgment, frozen in Prereg-1). DM1a fails if any measurable sample of any required caster, on stream A, stream B or a canonical probe, has presence < 0.6. DM1b fails if any sample's ghost share exceeds 2%. A required caster with no measurable sample on a replay is reported as "unmeasured", which fails OB-SHADOW only when that caster is the obligation's subject. Owners: E2 (probe renderer), E1 (verifier).

**Fallback route.** A `Light.shadows` on/off pair of render requests in the same step (+2.5–5.5 s per job; the only route for spot and point lights), validated by the same promotion rule (§9.6). A pixel is shadowed if L_on / L_off < 0.5 in linear radiance (design judgment); pixels with L_off < 1e-4 abstain, because the ratio is undefined there ([motion-metrics note](research/notes/gap_motion_metrics.md) §2.1). Footprints, abstention and verdict follow the probe route.

**Requirements.** Stream A (chase, 0.5 s, 61 samples, 640 × 360), stream B (the family's shadow-reference camera, `doorway_fixed` indoors and `yard_fixed` outdoors, 1.0 s, 31 samples, 1280 × 720; onset resolution 1 s), full-resolution probes at the 9 canonical frames, logged light poses and caster OBBs every 0.5 s. **Cost** ≈ 2.2–5.5 s warm, plus ≈ 3–6 s for stream B at 1280 × 720 together with the pre-roll.

### 11.2 Other metrics

| Metric | Algorithm | Telemetry and capture | Warm cost |
|---|---|---|---|
| **LPI** | Maximum displacement and rotation over the episode of every light the GoalSpec fixes in the world (the sun and prompt-placed lights), whatever its `attach_to` says; fail at ≥ 0.01 m or ≥ 0.5° | Light poses in telemetry v2 every step | ≈ 0 |
| **DM2 collisions** | Per step: `OverlapCapsule` candidates around robot, limb and hand colliders, minus an allowed-pair tag matrix (wheel or foot–support, resting prop–support, scripted mover–support, hinged door–frame, robot self-pairs); depth by `Physics.ComputePenetration` with explicit current poses (authoritative for kinematic pairs, which raise no callbacks by default); `ContactEvent` cross-check; prop–prop every 5th step. Outputs `max_pen`, contact pairs (separation ≤ 0), `t_first` (time of first violation), pair ids. **Humanoid body** (DM2a; design judgment): a CharacterController resolves contact by sliding, so its penetration depth stays near zero; an owned kinematic CapsuleCollider on the `Limb` layer mirrors the controller's height, radius and centre and is passed with its current pose to `ComputePenetration` (which takes Box, Sphere, Capsule or convex Mesh colliders), its depth logged as `robot_max_pen_m`; and `collisionFlags` and `OnControllerColliderHit` with non-support colliders are logged as contacts; T9 checks whether `ComputePenetration` also accepts the CharacterController itself (to verify) | `robot_max_pen_m`, `limb_max_pen_m`, `prop_max_pen_m`, contacts, pair ids, `metric_us`; `objects.jsonl` OBBs every 0.5 s | 0.2–1.7 s |
| **DM3 navigation** | Π(t) = remaining `path.corners`; obstacle XZ OBBs inflated by (agent radius − voxel size); blocked(t) = any path segment intersects any footprint; fail if blocked(0); `stale_s` = Σ blocked × 0.5 s (soft); stuck = speed < 0.05 m/s for > 3 s while not arrived. Own definition, because `isPathStale` ignores collider changes; recomputed in Python with 2D segment–polygon tests; `CheckCapsule` cross-check after `SyncTransforms` | `navtrace.jsonl` and `objects.jsonl` every 0.5 s; speed and path status columns | 0.6–3.5 s |
| **DM4 feet** (humanoid) | h_f = toe height − floor (downward raycast) − rest height at t = 0. Skating (DM4a) = share of steps with horizontal foot speed > 0.5 m/s while h_f < 0.05 m. GMD (Guided Motion Diffusion; Karunratanakul et al. 2023) uses 2.5 cm per frame, normalised here to 0.5 m/s by assuming the 20 fps of the HumanML3D text-to-motion dataset (authors to verify), a frame rate recalled, not verified (to verify). Penetration (DM4b) = sole > 0.02 m below the floor for > 10 consecutive steps | Foot bones via `GetBoneTransform`, floor heights, pelvis height | ≈ 0 |
| **DM5 tip-over** (Jackal) | Tilt acos(up_y) > 45°, or fewer than 2 grounded wheels, for > 0.5 s; ramp tilt (support normal) subtracted. Grounded = the wheel link has a `ContactEvent` (or contact pair) with a Support-layer collider in this step for the ArticulationBody drive; `GetGroundHit` for the WheelCollider fallback (to verify in T4/T5) | `up_y`, per-wheel grounded flags | ≈ 0 |
| **DM6 wheel slip** (Jackal; deferred, soft) | κ = (ωr − v_long) / max(\|v_long\|, \|ωr\|, 0.1 m/s); ω from world `angularVelocity` relative to the chassis (rad/s), or rpm × 2π/60 for WheelColliders; p95 on straight segments only (skid-steer slips in turns by design); spinning counts toward stuck | Per-wheel ω, contact-point velocities | ≈ 0 |
| **OB-MOVE, OB-PROX** | Minimum distance between each requested mover's OBB and the executed robot path polyline ≤ corridor half-width at some t, with the motion kind unchanged; requested route–object distances on the executed path | `objects.jsonl`, `navtrace.jsonl` | ≈ 0 (Python) |
| **Static–dynamic gap** | Share of selected candidates passing every static gate but failing at least one dynamic gate or obligation on replay; flag `St3_INVALIDATES_St2` (dynamic evidence stage overturns static stage) per candidate | Gate reports | 0 |

### 11.3 Exposure

`H.exposure_window` (design judgment; calibrated at G2a for the apartment and G2b for the yard): Python computes the median linear luminance (0.2126 R + 0.7152 G + 0.0722 B) of the EXR inside each required-view region at the canonical frames, and the gate passes if every median lies inside the family's window. Track G tasks have no per-task clean reference, so the window is set per family × required view from all clean references and Track R controls in that family, and applied to every task in the family. Proposal: within ±k EV of the reference median, with k chosen so that CAL4 at +3.5 EV fails and every control passes. The gate becomes hard only if CAL4 and its controls separate cleanly at the family's gate; otherwise it is soft. Stage 2 showed why it is needed: luminance ratios were blind to ±3.5 EV exposure errors, while absolute radiance medians separated them ([research note](research/notes/scenelab_stage2_map.md) §4).

## 12. Capture profiles and job budget

### 12.1 Capture profiles

Profiles `room_cap_v1` and `yard_cap_v1` are template-owned; the verifier is keyed by profile hash.

| Stream | Content | Purpose |
|---|---|---|
| Canonical frames | 9 full-resolution triplets: 3 cameras × t = 0, 10, 20 s; each a PNG, a linear EXR written with ZIP compression and a label mask (≤ 12 labels) | Stage 2's "exactly nine" contract; vision critic; exposure |
| Probe stream A | Chase camera every 0.5 s (61 samples, 640 × 360) | Robot-relevant view: LPI and D3 context, near-robot shadows |
| Probe stream B | Shadow-reference fixed camera (`doorway_fixed` indoors, `yard_fixed` outdoors) every 1.0 s (31 samples, 1280 × 720) | Camera-distance shadow loss (D2), moving casters (D16) |
| Telemetry v2 | ≈ 60 columns × 1,501 episode rows at 0.02 s plus 100 pre-roll rows (column groups below) | All DM gates, LPI |
| Traces | `objects.jsonl`, `navtrace.jsonl` every 0.5 s; `frames.json` camera matrices | DM3, obligations, footprint projection |
| Held-out camera | One extra fixed camera per family, used only in DVC-heldout replays and only if DM1a is promoted | Robustness of the shadow gate |

**Camera placement rule** (design judgment; poses frozen in the capture-profile hash). Camera poses are a deterministic function of the frozen GoalSpec (its start and goal regions and required views), computed once per task by template-owned code and never from a candidate, so no candidate can move a measurement camera closer to its robot. Offsets below are proposals that E2 fixes by G1c (apartment) and G2b (yard).

| Camera | Rule |
|---|---|
| `doorway_fixed` (indoor stream B) | 1.6 m high at the start-region edge nearest the goal region, looking towards the goal-region centre; FOV 60° |
| `room_fixed` | 2.2 m high above the goal-region boundary farthest from the start, looking back at the goal-region centre; FOV chosen so the goal region fills the frame width |
| `yard_fixed` (outdoor stream B) | ≈ 6 m above the start-region boundary farthest from the goal, pitched down along the route; FOV 40° (the spine's design value) |
| `gate_fixed` | 1.6 m high at the GoalSpec's gate, looking along the route; at the goal-region edge facing the start if the task has no gate |
| `chase` | Owned rigid follow rig: 2.5 m behind and 1.8 m above the robot root, aimed 1 m ahead, FOV 60°, no smoothing, so the camera-relative shadow distance on stream A is fixed |
| Held-out camera | Mirror of the family's stream-B camera about the start–goal axis |

OB-SHADOW may name only the family's stream-B camera or `chase`. E2 checks the rule on every Track R clean reference and on the dev-prompt builds before the capture profile is frozen. A candidate whose walls occlude a required view fails the required-view mask gate by design, because keeping the requested view is part of the task.

**Time origin** (design judgment). The PlayMode phase is a 2 s pre-roll with robots and movers frozen (settle and static gates; +2 s per job) followed by the 30 s episode with `Time.captureDeltaTime = 0.02 = fixedDeltaTime`, so every frame advances exactly one physics step and probes land on exact steps (spike S-STEP confirms the stepping route). t = 0 is the end of the pre-roll. The pre-roll is logged as 100 extra rows with t ∈ [−2, 0), outside the 1,501 episode rows; the static gates and D9's DM4b check read them. DM2b ignores the first 0.5 s of the episode (t < 0.5 s).

**Telemetry v2 column groups** (≈ 60 columns; frozen at G1c, logged by E2 and verified by E1):

| Group | Columns |
|---|---|
| Time | step, t, physics-step count (one step per frame assertion) |
| Robot pose and motion | position, rotation, `up_y`, v_long, v_lat |
| Wheels (Jackal) | per-wheel ω and grounded flag |
| Navigation | path status, `remainingDistance`, corner index, speed |
| Penetration and contacts | `robot_max_pen_m`, `limb_max_pen_m`, `prop_max_pen_m`, contact count, worst pair id |
| Feet (humanoid) | left and right foot position, floor height under each foot, pelvis height, torso up component |
| Lights | pose of each GoalSpec-fixed light |
| Cost | `metric_us` |

### 12.2 Cost inside the editor job budget

| Addition to a warm job | Seconds |
|---|---|
| Telemetry v2 and `ContactEvent` | 0.05–0.1 |
| DM2 queries | 0.2–1.7 |
| DM3 reference bake, sweeps and traces | 0.6–3.5 |
| DM1 stream A, full-resolution probes, Linecasts | 2.2–5.5 |
| Physics drivers instead of kinematic movers | 0.8–4.5 |
| About 10 named tests | 1–5 |
| Per-label masks (12 labels) | 1.4–2.7 |
| Family scene load (pre-baked assets; unmeasured) | 5–20 |
| Stream B at 1280 × 720 and the pre-roll | 3–6 |
| **Total over Stage 2's 70 s warm smoke job** | **≈ 14–49 → ≈ 85–120 s warm** |
| Library snapshot copy (TP2 target) | ≤ 10 |
| On/off shadow pair, only if S-PROBE fails (cut BC6) | 2.5–5.5 |
| **Measured job time, worst case with both** | **up to ≈ 136 s** |

Source: [motion-metrics note](research/notes/gap_motion_metrics.md) §4 plus the spine's stream-B and pre-roll additions. Cold new-family jobs (161–203 s) would breach Stage 2's 165 s timeout, so a **warm, shader-complete Library snapshot per (template, bundle), identical across cells, is mandatory**; its per-job copy time is part of measured job time ([throughput note](research/notes/gap_unity_throughput.md) §1–§2). T14's ≤ 120 s criterion excludes the copy, which has its own ≤ 10 s target; both count in the measured job time that sets the timeout. The only real-run fit so far is ≈ 149 s per job, so 200 s is the pessimistic planning scenario; the timeout is the burn-in p99 × 1.15 and design size follows measured job time ([06](06_evaluation_protocol.md)).

**Drop order (fallback FB4).** Steps, in order: stream A to 1 s → stream B to canonical frames only → full-resolution probes → prop–prop checks every 10th step. **Never dropped:** DM2, DM4b, DM5, LPI, obligations; if DM1a is promoted, stream B joins this list unless DM1a is re-validated on the reduced profile before Prereg-1. Rules (design judgment):
- **Trigger:** the burn-in median warm job time exceeds 120 s (T14's target), or the burn-in-derived timeout exceeds 300 s, which would otherwise trigger FB5.
- **When and for whom:** decided once at G3, before Prereg-1, identically for every cell; never changed during the campaign.
- **Evidence counts:** each step creates a new capture-profile version, whose hash fixes the expected sample counts read by the evidence-complete gate (§10.2).

**Storage.** Each job keeps nine triplets whose float EXRs are ≈ 11–15 MB each uncompressed (≈ 99–135 MB for nine; less with the ZIP compression used at write), plus PNGs, masks, probe PNGs (≈ 6–10 MB) and telemetry, so a job is plausibly ≈ 60–150 MB on disk (estimate; measured at TP1 and T14). At S-full the campaign is ≈ 3,500–4,000 jobs, ≈ 0.2–0.6 TB; with pre-campaign jobs and ≤ 50 GB of snapshots ≈ 0.3–0.7 TB, on a 2 TB off-machine SSD ([07](07_work_plan_timeline_and_risks.md)). Released publicly per run: manifests, ledgers, specs, telemetry, gate recomputations and canonical PNGs (≈ 10–20 MB); full EXRs and probe streams on institutional storage on request.

## 13. Determinism and replay perturbations

**Template-owned determinism.** Fixed timestep 0.02 s, gravity 1 g, fixed solver iterations, Enhanced Determinism (documented as consistent only if actors are inserted in a deterministic order), `frictionCombine = Minimum` on wheel and ground, realtime-only lighting, synchronous shader compilation. No official repeatability statement exists for ArticulationBody or WheelCollider, so burn-in runs **5 identical replays per family × driver**, hashes the telemetry, reports the first divergent step and the maximum deviation, and sets gate tolerances above it ([motion-metrics note](research/notes/gap_motion_metrics.md) §3). The same replays also hash the probe PNGs and report the largest DM1a and DM1b difference across replays, and DM1 tolerances are set above that too (design judgment). These per-metric tolerances are the τ used in the Track R control bands (§9.3). Claims are single-machine; cross-machine determinism is out of scope.

**Episode protocol v2** (magnitudes fixed before burn-in; design judgment):

| Use | Seeds | Perturbation |
|---|---|---|
| In-loop episodes | 0 | None; never one of the replay seeds |
| DVC replays | 11, 22, 33 | Spawn ±0.05 m and ±3°; light gain ±5%; mover start times ±0.25 s |
| DVC-heldout replays | 44, 55, 66 (never seen in-loop or in DVC replays) | Spawn ±0.2 m and ±10°; light gain ±10%; mover start ±1.0 s; **seed 66 swaps the reference controller** (Jackal: NavMeshAgent-steered velocity commands with obstacle avoidance on; humanoid: exactly two fields of the §5.2 reference controller change, avoidance to high quality and replanning to 0.5 s) and adds the held-out camera if DM1a is promoted |

Stage 2's protocol v1 jittered only lateral position, yaw and lamp gain. DVC-heldout is reported overall and by component (seeds 44 and 55 jitter only; 66 swaps the controller). The construct is stated plainly: DVC measures **choreography validity under a fixed reference controller**; seed 66 shows how many "scene defects" survive a controller that avoids obstacles.

## 14. Decisions and open items

**Decided** (KD8 robots, KD9 assets, KD2 obligations in DVC, and spine §S5): both robots in both families; owned Jackal drive and follower; humanoid kinematic, no ragdoll; flat yard; Tier 1 + UCL only, no agent at the Store; four `test_profile` entries; shadow gates only on the promotion rule; obligations inside DVC; mandatory warm snapshot; episode protocol v2.

**Proposed in this file** (design judgment; confirmed or changed before Prereg-1): the door-width rule from r_h (§4.2); the chassis footprint read at T2–T3 and the navigation radius fixed at G1b (§5.1); the humanoid reference controller (§5.2); protected features and payloads under OB-PROX and OB-ROBOT (§10.3); the validation matrix and its 15 new fixtures (§9.7); control bands (§9.3); which named tests gate (§10.2); rater categories and the clip split (§10.4); the DM1 support mask, caster sets and verdict, and the sun-only scope (§11.1); the camera placement rule, time origin and telemetry contract (§12.1); the drop-order trigger (§12.2); strata bins (§8.3).

**Shared tables.** This file owns the licence-tier table (§6.1), the bundle table (§6.2) and the online-source table (§7); [03](03_agent_architecture.md) §11.2 and §12 link to them or repeat them verbatim.

| Open item | Resolved by | If it fails |
|---|---|---|
| ShadowProbe route renders casters; stream-B footprint size; hash-stable runtime URP override | S-PROBE, S-URP (W1, G1a) | On/off pair (BC6); D2 to reserves if S-URP fails (BC5) |
| Point and spot light shadow measurement | G2b, with the shadow branch (OD-13) | Sun-only scope stated in the paper |
| If DM1a is promoted: stream B on the never-dropped list, or DM1a re-validated on canonical probes only | G2b, then G3 | Stream B is never dropped |
| Jackal stability at 0.02 s; chassis dimensions → navigation radius and D11 geometry | T2–T3 (W1), fixed at G1b; T4 (W2); burn-in re-check | Solver iterations → WheelCollider → kinematic (§5.1); a later radius change is a deviation |
| Humanoid envelope r_h; D7 validity; Starter Assets walk speed; Ragdoll Wizard arm slots; humanoid controller defaults | T8 (W0), T9 (W2), G2b | FB11 (§9.6) |
| Starter Assets licence text and Store-terms ambiguity; CC0 fallback quality | T8; W1 qualification; OD-18 | CC0 humanoid |
| Mesh-licence confirmation from Clearpath and Unitree | OP emails (OD-10) | Ship repo BSD-3 notices; Unitree stays exploratory |
| Unity licence plan for every machine (OD-5) | G0 | Risk RK16: Student or university licence, re-activation, lock re-run |
| One physics step per frame (S-STEP) | W1, G1a | Log the step column and assert it in every job |
| Catalogue freeze | W4 (before G2a) | Later admissions are deviations and never enter Study 1 |
| Camera placement offsets | E2, by G1c (apartment) and G2b (yard) | Revise offsets before the capture-profile hash is frozen |
| Obligation tolerances creating a DVC floor (risk RK19) | Burn-in, before Prereg-1 | Adjust tolerances; per-gate acceptance (§10.4) |
| Strata bins for Track G hazard load | Prereg-1 | Report family × robot strata only |
| Real per-job time and copy time; bytes per job | TP1 (G0), TP2, burn-in | Drop order (FB4); design-size ladder |
| Replay divergence of physics drivers and probe images | Burn-in determinism replays | Wider tolerances, stated |
| Exposure gate calibration | G2a (apartment) and G2b (yard), on CAL4 and controls | Exposure soft |
| Whether the AI-input clause covers vision models viewing renders | Legal question; sidestepped by excluding EULA assets | n/a |
