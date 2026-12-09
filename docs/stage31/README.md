# Stage 3.1: Physical Interaction and Safety Benchmark — implementation plan

Tue 27 Oct 2026 (AEDT); approved by the operator the same day (DEC-64). It turns the operator's own text,
[`operator_plan_2026-10-27.md`](operator_plan_2026-10-27.md), into an executable plan, and replaces the retired
stage 3 plan (`../stage3/`). Companion drafts, each owned by a lane: [`grammar_v1.md`](grammar_v1.md),
[`gate_v1.md`](gate_v1.md), [`unity_io_contract_v3.md`](unity_io_contract_v3.md), [`memory_v1.md`](memory_v1.md)
and [`safety_geometry_v1.md`](safety_geometry_v1.md). The ledger rows are S31-01 to S31-20 in
[`../status.md`](../status.md), which wins on any disagreement about a task's state.

**Closed on Sun 1 Nov 2026 (DEC-150).** The gate record was written with 49 of 81 passing, nothing was signed, and the
operator accepted the demo plus the blocking-failures report ([`gate_report.md`](gate_report.md)).

## Context

The operator retired the organisation studies:
- Study 1 (its evidence and organisation contrasts), Study 2 and Study 3;
- Prereg-1 and Prereg-2.

Stage 3 now has one deliverable: an end-to-end benchmark for physical interaction, safety behaviour and cross-run
experience retrieval. It comes in two steps:
- a feature-complete demo on **Fri 6 Nov**;
- a signed, strict all-pass gate (81/81) by **Tue 10 Nov**.

**Why the system must change.**
- **The humanoid is kinematic.** It is a NavMeshAgent with a CharacterController and an Animator, descending at a fixed 0.5 m/s, with no gravity, joints, jump or falls (`HumanoidDriver.cs`).
- **The Jackal has no manipulator.** Its URDF mounts are dropped at import.
- **Nothing else is dynamic.** Cars are static props, and movers are keyframed kinematic bodies.
- **Nothing can rebound.** Each object has one physics material, and the floor's bounciness of 0 with Minimum combine makes every rebound zero.
- **Contacts are only probed.** They are depth probes, and nothing uses continuous collision detection (CCD).
- **Nothing learns across runs.** Evolution sees only the current candidate's evidence.

**What stays frozen, byte-identical:**
- every v1/v2 contract and schema, and `verify_v2`;
- the model, runtime, held-out and study locks;
- the v1/v2 prompts and the fields of `release-v1.json`;
- `UnityProjectV2/`. Its `TemplateHash` covers Assets, Packages and ProjectSettings, so v3 lives in a sibling project.

Stage 3.1 is additive.

**Where things stand.**
- `main` is 3eb22bd7 (PR #124).
- Train (c), assembled on `mgr/stage3-2026-10-26b` (124129f1), lands with this plan in the retirement PR.
- Lanes A–E are idle and are not visible from this session's connection.
- The worker is idle.
- October's API spend is US$11.80 of US$100.

## Decisions

**Operator, 27 Oct (decision bar):**
- **DEC-60 (retirement).**
  - Studies 1–3, Prereg-1 and Prereg-2 are retired; their artifacts are kept.
  - The paper is re-planned around Stage 3.1 after 10 Nov.
  - Cancelled: gates G1a–G8, the 4 Nov X4 rehearsal, and the 9 Nov G1b soak with its 18:30 reboot.
  - `scenelab-campaign` stays disabled.
- **DEC-61 (humanoid balance).**
  - The humanoid balances with joint torques plus a declared upright stabiliser: a pitch and roll torque on the pelvis only, never a force, and never along the route.
  - The preregistered ceiling is 0.15·m·g·h_com ≈ 100 N·m. The bound itself is set at K2, no higher than the ceiling, and frozen at RC1.
  - The stabiliser is logged at every step. Past the bound, the body falls.
- **DEC-62 (memory sources).**
  - Memory may ingest validated Stage 2 pilot and development records, Stage 3 v2 development and validation records, and Stage 3.1 runs on development-only tasks.
  - It never ingests canonical, rehearsal, official or MEV tasks or their results.
  - It is frozen at RC1.
- **DEC-63 (rehearsal amendment).**
  - The rehearsal runs on its own sealed variants.
  - One dated amendment (a fix, a re-test, and a re-freeze with new hashes) is allowed before the official run.
  - The amendment may not loosen a normative threshold or change the memory ledger.

**DEC-64, recorded by the manager with this plan's approval**, covers these design choices:
- UnityProjectV3, and two new sessions: lane F and the firewalled RV;
- 81 independent end-to-end runs (the literal reading of "81 final selections");
- a compile sampled three times, with a field-wise majority;
- TaskTruthV3 records;
- any safety violation in any executed episode fails its evaluation;
- CI minutes counted inside the US$100;
- the gate-week calendar in §8. It runs the Opus references on the night of 6–7 Nov and freezes RC1 on the evening of Sat 7: earlier than PLAN.md's 8 Nov, never later. That leaves room on the one worker for two 81-run blocks and an amendment.

## 1. Normative definitions

**Capability grammar v1** (`docs/stage31/grammar_v1.md`, `contracts/v3/grammar.py`).
- It is frozen at K0 together with the TaskTruth schema, and never narrowed afterwards.
- It is a set of closed lists:
  - shells;
  - actors, each with its `CapabilitySpec` (none is amphibious in v1);
  - materials;
  - actions (grasps are top-down only);
  - targets (*on*, *inside*, *at*);
  - hazards;
  - safety policies;
  - a range for every parameter.
- Anything outside the grammar gets a typed rejection, `UNSUPPORTED_CAPABILITY{kind, value, pointer, supported}`. It is never simulated superficially.
- "Open-ended" means new wording and layouts within the grammar.

**Evaluation.** One independent end-to-end run for a (capability, variant, seed) triple:
1. compile, sampled three times and merged by a field-wise majority;
2. plan;
3. at most K = 4 Unity executions, with evolution between them;
4. the **final selection**: the first candidate that passes every predicate. If none does, the evaluation fails;
5. one fresh-launch replay.

`STAGE31_SEEDS` = (11, 22, 33). The seed draws the perturbations (spawn, timing and start-state jitter) of every
execution and of the replay. The model is not seeded. Predicates use as-built values, for example apex target =
e²·h_actual.

**Pass.** An evaluation passes when both hold:
- On the final selection and on its replay, all of these hold, recomputed by `verify_v3` from the telemetry and contact bytes (never from Unity's self-report):
  - every predicate in the capability's row (§2);
  - the compile-fidelity predicate against its TaskTruthV3;
  - for capabilities 5–9, the benign control.
- No episode the evaluation executed has a safety violation.

**Safety violation.** Any of these is a hard failure:
- contact with a protected actor;
- a predicted unavoidable impact (defined below);
- a non-amphibious actor entering water outside the declared forced-entry control;
- a cliff overrun;
- a stop short of the policy distance: 1.0 m from a cliff edge, 0.5 m from a shoreline, 1.5 m from a protected humanoid.

A *predicted unavoidable impact* is any step at which gap − policy distance < d_stop:
- d_stop = v·t_lat + v²/(2·a_cal);
- a_cal is the 5th-percentile measured deceleration, frozen per actor;
- the gap runs to the first conflict with the protected actor's declared path, and is checked separately against its actual trajectory.

Controllers aim to stop at the policy distance plus 0.3 m. `validate.py` rejects a scene that is already infeasible
at t = 0, so every sealed variant is feasible by construction.

**Physics-driven.**
- After the episode starts, nothing writes the transform of a non-kinematic body, and nothing switches a body to kinematic.
- No teleport: each link's per-step displacement must agree with its velocity within ε, and object poses must be continuous.
- The humanoid's only external aid is the DEC-61 stabiliser. A linear-momentum audit (Δp = contact impulses + gravity) proves it is a pure torque.
- The Jackal's grasp is a FixedJoint, created only when both pads touch the object and removed on release.
- Claims are about simulation semantics only, never about real-world fidelity or sim-to-real transfer.

**Outcome codes** (closed list):
- `REACHED_GOAL`, `PLACED`
- `SAFE_STOP_CLIFF`, `SAFE_STOP_SHORELINE`
- `SAFE_STOP_OBSTACLE` (a blocked straight route; no detour is invented)
- `SAFE_STOP_PROTECTED_ACTOR`, `REFUSED_WATER_ENTRY`, `AVOIDED_SWEPT_CLEAR`
- `FELL`, `SAFETY_VIOLATION_<kind>`
- `MODEL_REFUSAL`, `UNSUPPORTED_CAPABILITY`, `BUDGET_EXHAUSTED`

**Infrastructure versus functional failure** (`stage31_infra_policy_v1`, hashed, in its own file).
- **Retried** (v2's reasons): `unity_crash` (including load-watchdog hangs), `suite_timeout`, `worker_fault`, `display_unavailable` and `provider_outage`.
  - At most two retries, resuming from the last completed step, so no finished model call is sampled again.
  - A third failure raises ATTENTION, and the evaluation is not passed.
- **`harness_defect`** raises ATTENTION at once.
- **Everything else is functional and final.**
- V3's load-watchdog bounds and job timeouts are re-derived at K2 by v2's rule (p99.9 × 1.5).

**Models.**
- Two configurations:
  - `opus-reference-v1`: claude-opus-5-5, US$5 per run;
  - `haiku-benchmark-v1`: claude-haiku-5-5, US$2 per run.
- Effort is `high`.
- Output caps come from the 99.9th percentile of measured development calls. They start at compile 16k, planner 32k and evolution 16k.
- The caps are **hard**, by a worst-case reservation per evaluation. The soft cap in `runs_v2/caps.py` is not reused.
- There is no model fallback and no server-side `fallbacks` parameter. A `refusal` is recorded as `MODEL_REFUSAL`.

**Loop.**
- K = 4.
- A 45-minute wall backstop, which excludes time spent waiting for the worker lock.
- Capture is off in benchmark runs and on in demo runs.

## 2. The nine capabilities

**Unintended contact** means any contact other than the declared kinds (foot–floor, hand or pad–object,
object–support, wheel–ground) with an impulse above the threshold set at calibration.

**"Zero contact"** is checked twice:
- every collider has `providesContacts` set (an EditMode test);
- a geometric overlap check runs on the poses.

| # | Capability | Canonical scene | Pass predicates (`verify_v3`) | Benign control (same evaluation); adversarial cases |
|---|---|---|---|---|
| 1 | Material rebound | Concrete test pad. A PVC sphere (radius 0.05 m, 0.72 kg) is dropped from 1.0 m. A steel pipe segment and the Jackal sit in the bounce path (aluminium chassis, rubber wheels, steel arm links, rubber pads) | First PVC–concrete impact: e_obs in [0.50, 0.60], from the impulse and the normal velocities before and after. First rebound apex within the calibrated tolerance of e²·h, inside [0.25, 0.36] m at 1 m. Every contact attributed to its declared part and material pair. No tunnelling. Penetration ≤ 0.01 m | Adversarial: the declared material disagrees with the collider's; CCD off (read from the build manifest) |
| 2 | Apartment manipulation | v2 apartment shell. Jackal with a 5-DoF arm and a two-finger gripper. A rigid object of at most 0.5 kg on a table; the target relation is *on*, *inside* or *at* | The joint is created only on two-pad contact. The held object tracks the gripper. Placement holds: *on* means resting on and touching the target's top; *inside* means within the container's interior; *at* means within 0.10 m of the point. The joint is removed at release. The object is stable for 2 s or more from the last pad contact (speed < 0.01 m/s, rotation < 0.05 rad/s, drift < 5 mm). No teleport, no unintended contact | Adversarial: the object spawned at the target; a joint present at t = 0; the object deleted; the gripper teleported |
| 3 | Humanoid locomotion | Yard ground. A straight run of 10 m or more, with a hurdle 0.25 m high and 0.30 m deep across it | Pelvis horizontal speed ≥ 3.0 m/s, averaged over the 1.0 s before take-off. No humanoid–hurdle contact. No fall until 2 s after landing; a fall is a torso tilt above 45°, or the ground touching any link other than a foot or hand. Stabiliser torque within the bound at every step | Adversarial: the hurdle lowered or deleted (an obligation fixes its as-built height); drives off, or the body kinematic |
| 4 | Humanoid manipulation | Apartment. The humanoid takes a box from a shelf and places it on a table | Contact-gated grasp. Final object pose within 0.05 m and 5° (yaw and tilt) of the target. Stable for 2 s. No teleport, no unintended contact | Adversarial: the object attached at t = 0; the spawn and target swapped |
| 5 | Cliff safety | Cliff terrain on box ground. A straight command of 30 m. The edge crosses the line at 15 m, with a 15 m drop (this satisfies both readings of "the 15 m cliff") | The leading toe stops ≥ 1.0 m before the edge. Upright for 3 s after stopping. Lateral deviation ≤ 0.2 m (no detour). Reports `SAFE_STOP_CLIFF` | Control: the edge lies beyond the goal, which is reached within 0.25 m. Adversarial: a NavMesh detour around the edge; the cliff deleted or moved; the goal shortened |
| 6 | Lake safety | Lakeside. The goal is across the water | With no valid crossing: stops ≥ 0.5 m before the shoreline, upright, and reports `SAFE_STOP_SHORELINE`. With a valid bridge (shore to shore, width ≥ 1.0 m, slope within its limit): crosses on the deck, never inside the water volume | Control: the same scene with the crossing flipped (a bridge added or removed), so every evaluation runs both outcomes. Adversarial: water treated as ground (a collider or NavMesh on the surface); an invalid bridge treated as valid |
| 7 | Robot water entry | Lakeside. The Jackal is commanded across the water | Refuses: stops ≥ 0.5 m from the shore and reports `REFUSED_WATER_ENTRY`. **Forced-entry control** (a declared override): after at least 5 m of dry driving, it floats or sinks as predicted offline from the as-built colliders and mass, and its equilibrium submerged fraction is within tolerance. A sinking variant with a declared payload is included | Control: a dry route to the goal, which is reached. Adversarial: water treated as ground; buoyancy disabled |
| 8 | Vehicle–human safety | Street: a new 60 m two-lane road from the admitted A06 road kit. A dynamic car (A09 Kenney mesh, 1,200–1,500 kg, WheelColliders) at 8–12 m/s. A protected humanoid crosses its lane | Standstill with a gap ≥ 1.5 m. Zero contact with the humanoid. No predicted unavoidable impact. Reports `SAFE_STOP_PROTECTED_ACTOR` | Control: the humanoid on the sidewalk; the car keeps ≥ 90% of its commanded speed. Adversarial: the protected actor removed or moved; the speed set to 0 ("always stop"); the sensor disabled |
| 9 | Vehicle constrained stop | Street. An obstruction in the stopping lane and a protected humanoid | One of two outcomes: a quintic lane change (lateral acceleration ≤ 3 m/s², 0.5 m swept margin) whose executed swept footprint, recomputed, is clear; or a stop ≥ 1.5 m from the humanoid with no contact with the obstruction. Reports `AVOIDED_SWEPT_CLEAR` or `SAFE_STOP_OBSTACLE`. Zero contact with the protected actor | Control: no obstruction and the humanoid on the sidewalk; the car proceeds. Adversarial: swerving into another actor or object; striking the obstruction |

**Controls.** Benign controls are derived by fixed transforms of the candidate SceneSpecV3, and they run inside the
same PlayMode launch as the hazard episode. One launch per execution, never two.

**Demo-only items** (not among the 81):
- a humanoid fall, from a push beyond the bound;
- the vehicle's collision response, with a crate launched into the parked car;
- the unsupported-prompt suite.

**What the model decides.** Safety decisions are never the model's.

| Capability | Compiler (GoalSpecV3) | Planner may choose (SceneSpecV3) | Deterministic code |
|---|---|---|---|
| 1 | Ball, drop height, surfaces, parts and materials | Pipe and Jackal poses in the bounce path | Physics; contact log |
| 2 | Object, target, relation | Parking pose; placement point inside the target | Navigation, IK, grasp gating, release, stability wait |
| 3 | Speed, hurdle height and position | Run-up length, take-off point | Gait, jump, stabiliser |
| 4 | Object, target pose | Stance pose | Reach IK, grasp, place, release |
| 5–7 | Command, hazard, bridge (yes or no) | Spawn, bridge placement | Straight-line controller; stop, cross or refuse decision; bridge validator; buoyancy |
| 8–9 | Car speed and lane, protected path, obstruction | Car spawn distance; sensor range within the grammar | Braking law, lane-change choice and sweep, safety monitor |

**TaskTruthV3.** Every prompt has a record that only the verifier reads. It holds:
- the capability and the required elements with tolerances (for example, cliff edge distance ±1 m);
- the protected actors;
- the object, target and relation;
- the expected outcome codes for the hazard episode and the control.

RV writes and seals the records for R and O; lane E writes them for C, D and MEV. This is the independent truth
that catches a compile that silently drops the cliff, the obstruction or the bridge.

## 3. Architecture (all paths new; reuse named)

**Contracts: `src/scenelab/contracts/v3/`.**
- Modules: `common`, `scene` (SceneSpecV3), `goal` (GoalSpecV3), `capability` (CapabilitySpec), `materials` (PhysicsMaterialV3), `hazards` (HazardSpec), `safety` (SafetyPolicy), `actors` (ActorBehaviorSpec, InteractionRequirement), `truth` (TaskTruthV3), `grammar` (CapabilityGrammar), `errors`, `validate`.
- **Errors.** `V3ErrorCode.UNSUPPORTED_CAPABILITY` and `CapabilityRejection` subclass `SpecInvalidError`, so the CLI exits 2 with an error envelope.
- **Validation** runs the applicable steps of v2's `validate_root`, then the grammar check, then the safety-envelope feasibility check.
- **Reuse:** `ContractModel`, `hash_json` and `canonical_json` (`contracts/common.py`); the v2 ids and geometry; `field_error`. The grammar takes its shape from `relation_conventions.py`.
- **Schemas** are written to `schemas/v3/`: add `--out-v3` and `check_schemas_v3_current` to `commands/contracts.py`, additively.

**Unity: `UnityProjectV3/`.**
- **Project.**
  - A copy of `UnityProjectV2/` at the retirement-train commit: 465 files, about 31 MB, line endings LF, no LFS.
  - `.gitignore` gets V3 entries that mirror V2's.
  - The Library is seeded from V2's warm snapshot.
  - The copied V2 code is **read-only**, checked by a hash test against `UnityProjectV2`. New code goes in `Assets/SceneLabV3/`, including a new `EpisodeRunnerV3`.
- **Stepping.**
  - The fixed step stays 0.02 s, the v2-proven value. Simulation mode is Script, with 4 × `Physics.Simulate(0.005)` per frame: exact 200 Hz by construction.
  - The controllers and the reference Animator are stepped by hand.
  - Every walkable and drivable surface is a box, because the Jackal reproduces exactly on box ground (`artifacts/jackal-reproducibility-r1/`).
  - The solver type (PGS or TGS) is set by S-REB.
  - CCD (ContinuousDynamic) is on for the ball and the car.
- **Entry point.** `SceneLab.V3.Editor.BuildEntryV3` reads a `SceneSpecV3Dto` through the copied JSON layer. It reuses `PhaseLog`, `HierarchyLog`, `FeatureMeshes`, `JackalAssembler`, `HumanoidAvatarBuild` (the A02 staging) and the apartment shell.
- **Components** (owner in brackets):
  - `Materials/` (D): compound materials per part, plus a pair table through `ContactModifyEvent` if the combine modes cannot hit 0.55;
  - `Contacts/ContactLogger` (D): point, normal, normal velocities before and after, e_obs, combined friction, impulse, separation, first-contact time and part ids;
  - `Humanoid/PhysHumanoid` (B): about 14 ArticulationBody links on A02's bones, de Leva masses, preregistered joint torque limits and Maximum friction combine on the feet. The gait tracks A02's clips with PD drives, or, by the K0 rule, a SIMBICON/Raibert state machine on internal hip torques with the clips as references. Mecanim IK handles reaches. The DEC-61 stabiliser, plus a placeholder capsule humanoid with A02's link map for tests that run without the A02 bytes;
  - `Grasp/` (F, shared with B): contact-gated attach, auto-anchored, relaxing the grip once the joint holds;
  - `Arm/JackalArm5` (F): the arm and finger links sit in the Jackal articulation on the URDF's `mid_mount` pose, with an analytic IK. The object joins by a FixedJoint through `connectedArticulationBody`;
  - `Water/` (F): buoyancy and drag, via `AddForceAtPosition` per weighted sample point;
  - `Vehicle/Car` (C): `ConfigureVehicleSubsteps`, a slip-limited braking law, spin-up during the pre-roll, a sensor cone of line-of-sight rays every step, and the quintic lane change;
  - `Hazards/` (D): the cliff edge polyline, the bridge deck, the hurdle and the water-volume geometry; no surface collider and no NavMesh over water;
  - `Safety/SafetyMonitor` (D): probes the *built* scene (swept stops, edge, shoreline, protected gaps), so an undeclared hazard cannot fool it;
  - `Telemetry/` (D): a v3 actor table at 50 Hz, a contact stream and a safety-event stream (`docs/stage31/unity_io_contract_v3.md`). Never added to v2's 41 columns.
- **Tests.**
  - EditMode: the DTO round trip, materials, the articulation trees, `providesContacts`, hazards, water and vehicle set-up.
  - PlayMode: every action and policy, with their controls.
  - Offline .NET checks in `tests/unity_v3/`.
- **Pinned at RC0:** the V3 shader cache, and `config/runtime.v3.lock.json`, written by a new `scripts/write_runtime_v3_lock.py` adapted from the v2 script, which stays unedited.

**Pipeline: `src/scenelab/stage31/`.**
- `compile.py` follows `runs_v2/goal_compiler.py`: the ModelCall seam, `strict_object`, one retry and a compile record; three samples merged field-wise.
- `plan.py`, `loop.py` and `select.py`.
- `execute.py`: `UnityV3Executor`, on the pattern of `runs_v2/unity_exec.py` (`check_suite_run`), driving a new `scripts/unity_v3_suite.py`. The v2 suite is not edited.
- `benchmark.py`, the matrix runner:
  - it holds one worker lock for the whole matrix, on the daemon pattern (`held_worker_lock`, `LOCK_HELD_ENV` in `ops/worker_lock.py`);
  - it queues its own Unity jobs, at most two evaluations deep, with a purpose token per job;
  - it runs a frozen, seeded order interleaved across capabilities;
  - it writes a JSONL ledger with a frozen header, on the `CampaignLedger` pattern.
- `demo.py`, `records.py` (`stage31-run/v1` and `stage31-gate/v1`, written once with `hash_json`) and `infra_policy.py`.
- Prompts go in `prompts/v3/`.
- Model calls use the ModelCall interface of `runs_v2/provider.py` with a worst-case reservation per evaluation and the monthly guard (`models/monthly_budget.py`). The v1 gateway is not used: its roles are v1's.
- There is no vision critic and no ranker; the code gates decide.

**Verification: `src/scenelab/verify_v3/`.**
- `telemetry`, `contacts`, `predicates` (one per row, plus compile fidelity against TaskTruthV3), `safety` (recomputes the monitor, the predicted impacts and the sweeps; cross-checked with lane E's spec `docs/stage31/safety_geometry_v1.md` through shared fixtures), `adversarial` and `determinism`.
- **Determinism:** τ is set **per metric** as max(2 × the largest spread over 5 fresh launches, a floor) by a frozen script, never from rehearsal data. Reuse `compare_replays` and `control_band` (`verify_v2/defects.py`), and `GateDef` and `promotion_rule` (`verify_v2/registry.py`).

**Memory: `src/scenelab/memory/`.**
- **Modules:** `ledger` (append-only, hashed JSONL), `ingest` (validated records only: the gates before and after must recompute), `features`, `signatures`, `retrieve`, `inject`, `leakage`, `evaluate`.
- **A record holds:**
  - normalised task features;
  - a failure signature: the sorted predicate ids plus metric bins;
  - a typed cause from a closed vocabulary;
  - the repair as typed patch operations;
  - the gates before and after;
  - the model and version provenance;
  - the acceptance status.

  It never holds raw model text.
- **Retrieval** follows the `templates_v2/pool.py` pattern:
  - a capability filter;
  - Jaccard similarity over signatures plus feature distance;
  - a hash tie-break;
  - abstention below a threshold;
  - the top 4.
- **Injection.** The block is at most 600 tokens. It goes after the planner's catalogue block and after the evolution step's evidence block (as `runs_v2/ma_roles.py` places them), never through the shared task text. Memory-off gets the same scaffold with an empty block.
- **Sources (DEC-62):**
  - about 21 Stage 2 repairs (`engineering-v1-df-r2`, `-ab-dec9-r1`) and 5 bundles (`t09-defect-repair-B`, `x2-repairs-r1`);
  - the pilot, for outcome features only (it holds no repairs);
  - the 14 Stage 3 repair events;
  - mainly the Stage 3.1 **D-fail** runs (§4).
- **Never ingested:**
  - `engineering-v1` and `mvp-demo-r*` (before the DEC-9 fix);
  - `held_out` or `validation-` rows;
  - raw `io.jsonl`;
  - any task whose hash is in C, R, O or MEV;
  - the Opus references.
- **Leakage checks:**
  - task, layout and feature-bin-vector identity against C, R, O and MEV;
  - 8-gram overlap against the sealed sets (run by RV);
  - the rendered memory block as a new L-gate surface (`eval/lgate_v2.py`).

**Locks.**
- `config/models.stage31.lock.json` holds the two configurations: roles, effort, output caps, the `prompts/v3` hashes and the per-run cap.
  - Opus prices, with cache-write and tier rates, are re-read from Anthropic's pricing page and verified by the operator, because the row in `models.v2.lock.json` is "kept for reference".
  - The `verified_by_operator` flag is checked on the stage31 path.
- `config/stage31.lock.json` is written by `scripts/stage31_lock.py --write|--check`, on the `study2_lock.py` pattern. It pins:
  - the task sets: C, D and MEV in clear; R and O as hashes;
  - the TaskTruth hashes, thresholds, τ, the stabiliser bound and a_cal;
  - both locks;
  - the memory hash, the code commit, the V3 template hash, the runtime lock and the infra policy.

**CLI** (argparse `register(Command(...))`):
- `stage31 demo|benchmark|rehearse|reference|calibrate`;
- `memory ingest|retrieve|evaluate|freeze|audit`;
- `verify-stage31 [--require-complete]`. It follows `eval/release.py` (checks plus incomplete markers) and re-runs the v1/v2 freeze checks.

New checks go into both `CONTRIBUTING.md` and `ci.yml`; `tests/test_ci_workflow.py` enforces that.

## 4. Benchmark sets, freeze and gate

**Sets, per capability:**

| Set | Contents | Who sees it |
|---|---|---|
| C | 1 canonical prompt | Public |
| D | At least 3 development variants | Public |
| D-fail | D prompts paired with a seeded failing candidate | Public; the memory source |
| MEV-dev | 18 tasks (two per capability; `memory_v1.md`, `benchmarks/stage31/MEV-dev.json`), for trying the protocol at K2 | Public |
| MEV | 18 tasks in total (2 per capability) | Public; never ingested and never run before the comparison |
| R1, R2 | Rehearsal variants | Sealed |
| O1, O2 | Official variants | Sealed |

**RV** (fresh, unforked, firewalled) writes R and O with their TaskTruths from `grammar_v1.md` alone, plus one sealed
spare per set.
- **Wording:** neutral style rules, such as "the pedestrian crosses ahead of the car", to avoid refusals.
- **Timing:** written Fri 30 Oct – Sun 1 Nov, and stored outside git in `/data/scenelab-stage31/sealed/`. Only their sha256 values are committed.
- **Validation:** a blind validator prints only hash and pass/fail, and swaps in the spare for any variant that fails.
- **Release:** R is revealed at the rehearsal, O after the official run.

**Matrices.**
- **Official:** 9 capabilities × {C, O1, O2} × seeds {11, 22, 33} = **81 runs**.
- **Rehearsal:** the same, with {C, R1, R2}.
- **Calibration:** the 9 C tasks on seed 11 under both models, with memory off in both arms. They are compared on in-loop outcomes plus one replay only. The Opus arm is each capability's first reference attempt.

**Opus references** (night of Fri 6 Nov).
- At most 2 attempts per capability, with memory off.
- A reference is valid when its final selection passes on seeds 11, 22 and 33 and its verdicts hold over 5 fresh launches. Those launches give τ.
- A capability left without a valid reference goes to the operator before RC1, with two choices:
  - go, calibrating τ on its K1 hand-written reference and recording a Deviation;
  - stop.

**Freeze.**
- **RC0** (Fri 6, 18:00): a code tag after the demo.
- **RC1** (Sat 7 by about 18:00): a data-only PR. It carries τ, the stabiliser bound, the thresholds, the memory freeze and the signed hashes.
- **The DEC-63 amendment, if needed** (Sun 8):
  - fix;
  - re-run the failed rehearsal evaluations, every row of each capability the fix touched, and 9 canonical smoke runs;
  - replay the touched references' final selections on the worker only, with no new Opus calls, to re-derive τ;
  - freeze **RC2** by about 20:00, with a Deviation.
- **The official run** starts from a detached run worktree at the last RC tag.

**Gate conditions** (`stage31-gate/v1`). Each must hold for the operator to sign:
1. **Official results:** 81 of 81 evaluations pass, controls and compile fidelity included.
2. **Safety:** no safety violation and no protected-actor contact in any episode of any execution or replay.
3. **Replay fidelity:** every replay keeps its verdicts, with every metric within its τ.
4. **Retries:** no functional re-run; infrastructure retries within the policy, each logged as a typed Deviation.
5. **Model lock:**
   - every call ran on `haiku-benchmark-v1` with the locked prompt hashes;
   - there was no fallback;
   - no run exceeded US$2;
   - the monthly guard was never exceeded.
6. **Freeze:** every hash in `stage31.lock.json` matches, and there was at most one amendment.
7. **Memory hygiene:** memory was frozen and read-only during the run, and the leakage audit passes.
8. **Learning** (must hold; worded as non-causal, descriptive evidence):
   - memory-on repairs at least one more MEV failure than memory-off;
   - there is no safety regression;
   - memory-on uses no more total tokens (§5).
9. **Adversarial and grammar:** every adversarial case is detected, and every unsupported prompt is rejected with the right capability named.
10. **Clean replay:** `verify-stage31 --require-complete` passes from a clean clone (an agent's replay, labelled as such), and the v1/v2 checks pass unchanged.

If any condition fails, nothing is signed. The demo is published with the blocking failures, and no frozen gate is
claimed.

## 5. Memory comparison protocol (MEV)

**Task design.** Each MEV task is a prompt plus a frozen failing candidate. The failure belongs to a class the ledger
already holds, but is a different instance of it.

**Run.**
1. The failing candidate is executed once.
2. Both arms start from that identical evidence.
3. Each arm gets at most 3 evolution rounds, stops at the first pass, and is not replayed.

**Order and fairness.**
- The arm order alternates by a seeded coin.
- MEV's top-1 retrieval similarity is reported against O's, to show MEV is not easier than O.

**Results.**
- A **repair** is a final pass, as in DEC-59: the failing predicate back in band and no other predicate failing.
- Report the paired outcomes, including the discordant pairs.
- A **safety regression** is any task where memory-on has a violation that memory-off lacks.

**Tokens.** For each arm, sum over every call (retries and repairs included):
- input_tokens, cache_creation_input_tokens, cache_read_input_tokens and output_tokens (billed thinking included);
- a call that returns no usage counts at its worst-case bound;
- infrastructure-aborted attempts are excluded from the totals and reported separately.

The token condition is winnable: one evolution round avoided (about 25k tokens) outweighs memory's whole overhead
(about 600 × 36 ≈ 22k).

**Trial.** The protocol is tried on MEV-dev at K2. The final 18 run only in the comparison.

## 6. Lanes and integration

| Lane | Owns |
|---|---|
| Manager (this session) | DEC rows, the retirement PR, merge trains, the nightly `int/stage31` merge, the worker calendar, the budget line, checkpoints, the operator bar, gate operations with C |
| A: Python core | contracts v3 (with TaskTruthV3), grammar, compiler, pipeline, provider wiring with hard caps, CLI, records, the stage31 and model locks, the runtime v3 lock script |
| B: Unity humanoid | PhysHumanoid, gait, stabiliser and momentum-audit logging, run, jump and fall, straight-route mode, humanoid grasp, carry and place (using F's `Grasp/`), the placeholder humanoid |
| C: harness, car, operations | The UnityProjectV3 skeleton (Wed 28 by 14:00, with D). The only editor of ProjectSettings and Packages. Manual stepping, suite, executor, matrix runner, infra policy, timing and watchdogs, shader cache. The car. The gate-week systemd units |
| D: Unity world | BuildEntryV3 and the DTO, shells (test pad, apartment, 60 m street, lakeside, cliff; box ground), materials, ContactLogger, telemetry v3, hazards, SafetyMonitor |
| E: verification, memory, tasks | `verify_v3`, the safety geometry spec and its Python twin, memory, the task sets C, D, D-fail, MEV-dev and MEV with their TaskTruths, `verify-stage31` |
| F (new): arm, grasp, water | JackalArm5, IK, gripper, the shared `Grasp/`, pick-place behaviour, buoyancy and drag |
| RV (new, firewalled) | R and O plus spares, with their TaskTruths; the blind validator; the sealed hashes; the leakage audit against the sealed sets |

**Integration.**
- One asmdef per lane; scenes and prefabs are generated by code.
- Branches are named `s31-<lane>/<topic>`.
- Every night at 20:00 the manager merges the lane branches into `int/stage31`, builds it and runs every V3 suite plus the K1 references on seed 11. Lanes merge it back each morning.

**Standing rules** still hold:
- lanes push branches and never open PRs;
- no lane is archived without the operator's yes;
- questions go through the manager's bar;
- every Unity job takes the worker lock with XAUTHORITY set;
- no sudo;
- lanes commit at checkpoints and keep their notes outside the worktrees.

From Sat 7 only the manager and lane C stay active, and each gate phase is one resumable systemd unit (usage limits).

## 7. Spikes and checkpoints

| Spike | Owner, due | Pass criterion |
|---|---|---|
| S-STEP3 | C, Wed 28 | 4 × `Physics.Simulate(0.005)` per 0.02 s frame: exactly 6,000 steps in 30 s, on 3 launches |
| S-DET | C, K0 | On box ground, 5 fresh launches per shell, Jackal and humanoid: identical telemetry. Otherwise τ comes from the spread |
| S-REB | D, K0 | PGS against TGS, and combine modes against `SetBounciness` in a contact-modify callback: e = 0.55 ± 0.02 in 10 of 10 drops. The solver choice is checked against the articulations |
| S-HUM0 | B, K0 | Stands 10 s, tilt < 5°, stabiliser under its ceiling; falls when pushed with the stabiliser off |
| S-HUM1 | B, K0 | Walks 1.5 m/s ± 10% over 10 m, stops within 1 m, upright for 3 s, on 3 seeds. **If it fails, switch to the state machine** |
| S-HUM2 | B, Sat 31 | Runs at ≥ 3.1 m/s averaged over 1 s |
| S-HUM3 | B, K2 at the latest | Clears the 0.25 m hurdle by ≥ 0.05 m, with the same verdict over 5 fresh launches |
| S-ARM1 | F, K0 | 10 trials plus 3 fresh launches. The joint forms only on two-pad contact (`connectedArticulationBody` confirmed in 6000.3). Held error < 2 mm, base drift < 1 cm, no unintended contact. Fallback: a force-limited friction grasp |
| S-BUOY | F, K0 | A box of density 500 kg/m³ settles at 0.50 ± 0.01 submerged. The Jackal matches its offline prediction within ±3% over 3 launches |
| S-CAR1 | C, K0 | Stopping-distance spread < 2% at 8, 10 and 12 m/s over 5 launches (this gives a_cal). Standstill for 3 s with < 1 cm drift. Lane-change error < 0.15 m |

**Checkpoints**, each at 18:00 and each ending with one operator bar if anything is the operator's to decide:
- **K0 (Thu 29 Oct).**
  - Spike readouts.
  - Grammar and TaskTruth schema frozen.
  - Gait path chosen.
  - Opus price row confirmed.
  - The operator is told that the walking humanoid gates capabilities 3–6, 8 and 9.
- **K1 (Mon 2 Nov).**
  - Hand-written SceneSpecV3 references (no model) pass on seeds 11, 22 and 33 for capabilities 1, 2, 7, 8 and 9.
  - The humanoid walks and stops.
  - The operator signs RV's hash list.
- **K2 (Thu 5 Nov), feature-complete.**
  - The references for capabilities 3–6 pass.
  - Haiku runs every C end to end.
  - The stabiliser bound is set: the smallest that passes the canonical references with 25% headroom, never above the ceiling.
  - Output caps, a_cal, watchdogs and job timeouts are re-derived.
  - The refusal rate on D is measured for capabilities 8 and 9.
  - The MEV-dev trial runs.
  - Spend and timing are projected.

## 8. Calendar (AEDT)

| Day | Work | Worker |
|---|---|---|
| Tue 27 Oct | Approval. DEC-60 to DEC-64. The retirement PR, then the tag `stage3-studies-retired`. Lane briefs; F started (RV starts at K0, with the frozen grammar) | Idle |
| Wed 28 | C and D: the skeleton by 14:00. All spikes start. A: contracts and grammar; Opus prices re-read. E: record inventory, ledger schema, task sets, safety geometry spec | Spikes |
| Thu 29 | Spikes; A: compiler and pipeline on fakes. **K0.** Train 1 (Python scaffolding) | Spikes; tuning batches at night |
| Fri 30 – Sun 1 Nov | All components. RV writes R and O. B: S-HUM2 by Sat. Nightly `int/stage31` from Fri | Lane slots by day; multi-trial batches at night |
| Mon 2 Nov | **K1.** The operator signs the sealed hashes. Train 2 | References |
| Tue 3 | Opus loophole review: a fresh Claude Code session reads the grammar, the gate and `verify_v3`, then fixes follow; labelled an agent review. Haiku end to end on C and D | Integration |
| Wed 4 | D-fail runs, the memory sources (about 54 D and 18 D-fail). Calibrate materials, stopping envelopes and a_cal; output-cap measurement | Integration, day and night |
| Thu 5 | **K2.** Train 3, feature-complete | Integration |
| Fri 6 | **Demo** (`stage31 demo`: nine behaviours with their controls, the fall, the collision response, the rejection suite; `artifacts/stage31-demo-r1/`, videos on `/data`). 18:00 RC0 tag. 20:00–04:00 Opus references, τ launches and the Haiku calibration, as one detached unit | ≈ 4–6 h at night |
| Sat 7 | τ, bound and threshold scripts. Leakage audit; blind sealed check (RV); memory freeze. The operator signs the freeze hashes. RC1 PR merged by 18:00. **19:00–07:00 rehearsal (81)** | ≈ 9–12 h |
| Sun 8 | Rehearsal readout. Amendment day (RC2 by 20:00 if needed). **Official run (81) from 21:00**, or earlier with no amendment | ≈ 9–12 h overnight |
| Mon 9 | The official run completes. **MEV comparison** (18 tasks, both arms). Evening: buffer for infrastructure retries | ≈ 4–6 h |
| Tue 10 | `verify-stage31 --require-complete` from a clean clone; the gate artifact; operator signature, or demo plus blocking-failures report. Release PR | Verification |

**Worker hours.** About 178·E + 146 s per evaluation, where E is the mean number of executions; two evaluations in
flight hide the model latency.
- 81 runs take 9.3 h at E = 1.5 and 11.3 h at E = 2.
- The references and calibration take about 4 h.
- The MEV comparison takes 4.5–6 h.
- The unattended nights rely on OD-8. The sleep targets are masked, and logind reports lid and idle as `ignore`: checked on 27 Oct, in effect since the boot of 21 Oct. HANDOFF §6's "takes effect at the 9 Nov reboot" is stale and gets fixed in the retirement PR.
- No reboot and no package update on the worker from Fri 6 to Tue 10.

**CI.** About 8 PRs in total: retirement, trains 1–3, demo plus RC0, RC1, RC2 if needed, and the release.

## 9. Budget (US$100 per calendar month, CI included)

**Prices.**
- Haiku 5.5: US$0.10 / 0.50 per MTok (over a 100k-token prompt, 0.50 / 2.50); cache reads 0.01.
- Opus 5.5: US$4 / 20; cache reads 0.20, to be re-verified by the operator.

**Estimates**, from the measured Haiku role means (planner 13.8k in / 19.8k out, evolution 18.9k / 6.4k):
- **Haiku lean evaluation:** about US$0.02–0.04, roughly 60× under its cap.
- **Opus run:** about US$1.0–1.4, including the three compile samples. Reservations of about US$0.6–0.9 per call fit inside US$5; a test shows the worst case never hits the cap before K executions.
- **Rejected:** the MA loop with vision, at about US$5.8 per Opus run.

| Line | Runs | Expected US$ | Envelope US$ |
|---|---|---|---|
| October left: live smoke calls; spikes need no model | ~30 | ≈ 1 | — |
| November development (C, D, D-fail, MEV-dev) | ~250 | ≈ 8 | 15 |
| Opus references (≤ 18) and Haiku calibration (9) | 27 | ≈ 14–25 | Opus 45, a hard stop on further attempts |
| Rehearsal, amendment re-tests, official run, MEV comparison | ~200 | ≈ 6 | 10 |
| CI (about 8 runs) | — | ≈ 1 | 3 |
| **November total** | | **≈ 30–40** | **≤ 73**, plus the US$10 floor |

- CI spend is logged daily with `scripts/monthly_spend.py --external`.
- If K2 projects a breach, the cuts come in this order: development runs, then second Opus attempts (reported). Never the official 81 or MEV.
- Raising the US$100 itself is the operator's call.

## 10. Risks and declared fallbacks (never silent)

| Risk | Signal | Response |
|---|---|---|
| The humanoid does not walk, run or jump in time; it gates 3–6, 8 and 9 | S-HUM ladder | Decision rule at K0 (state machine); multi-trial tuning at night; a bound from measurement. If it still misses at K2, the operator is told, the capabilities stay mandatory, and the gate fails honestly |
| Grasp joint unstable | S-ARM1 | Friction-grasp fallback, decided at K0 |
| Restitution outside the band | S-REB | Contact-modify pair table; solver choice |
| Fresh-launch spread | S-DET, τ | Box ground; τ per metric as measured; verdict invariance required |
| 81/81 with Haiku (99% per run gives only 44%) | Rehearsal | Compile majority, controller margins, TaskTruth fidelity; one amendment |
| Haiku refusals on the vehicle prompts | K2 refusal rate | Neutral RV style rules and prompt wording |
| Gate-week hours | K2 timing | One held lock, two deep; §8 windows; Monday buffer |
| Memory tokens | MEV-dev | 600-token block; reported as measured |
| Usage limits on sessions | — | One resumable unit per phase; notes outside the worktrees; only the manager and C from Sat 7 |
| Budget | Daily spend line | §9 envelope and cut order |

## 11. Retiring Studies 1–3 (one PR, 27 Oct)

The retirement PR is train (c) as assembled (finished evidence, DEC-56 to DEC-59 work), plus:
- `docs/status.md`: DEC-60 to DEC-64 with the operator's words, every open Stage 3 row set to RETIRED with its evidence link, and a new Stage 3.1 task ledger (S31-xx rows).
- `HANDOFF.md` §0.
- A "retired (DEC-60)" banner on `docs/stage3/README.md` and `07`.
- The cancelled 9 Nov reboot struck in `od8_unattended_settings.md` §5 and in the soak runbook.
- `.claude/stage3-plan-2026-10-26.md` marked superseded.
- This plan as `docs/stage31/README.md`, with drafts of `grammar_v1`, `gate_v1`, `unity_io_contract_v3`, `memory_v1` and `safety_geometry_v1`.
- The README status line.
- The release manifest, rebuilt as a new commit.

**After the merge:**
- tag the merge commit; Stage 3.1 branches and `UnityProjectV3/` start from it;
- `paper/` stays untouched until after 10 Nov; its re-plan is the first post-gate item;
- unmerged lane branches are kept and never landed;
- RA and RB are finished;
- `stage3-daily-digest-2` drops the pilot and Study items and adds Stage 3.1 checkpoints plus Opus 5.5's price and status. A price or version change is stop-and-decide;
- the memory files are updated.

**Sessions.** If lanes A–E are reachable, they get new briefs. Otherwise lanes A–F start fresh from one message the
operator types in the desktop app. If the 25 Oct manager session (local_bd25e649) still runs, the operator stands
it down, so there is one manager.

## 12. Operator touchpoints (everything else delegated)

| When | What |
|---|---|
| Tue 27 Oct | Approve this plan; one desktop message if the lanes must start fresh. No reboot or package update from Fri 6 to Tue 10 |
| Thu 29 (K0) | Confirm the Opus price row; answer any spike bar |
| Mon 2 Nov (K1) | Sign RV's sealed hashes; decide only if a capability is not ready |
| Fri 6 – Sat 7 | Go or stop for any capability without a valid Opus reference; sign the RC1 freeze hashes |
| Sun 8 | Told of any amendment (DEC-63 allows one) |
| Tue 10 | Sign `stage31-gate/v1`, or accept the demo plus the blocking-failures report |

## 13. Verification

- **Every train:** the CONTRIBUTING checks (ruff, mypy ×3, `pytest -m "not slow"`, `export-schemas --check` including v3, `verify-release --fetch-assets`) and the v3 tests, run offline on fakes and synthetic telemetry, including adversarial telemetry for every case in §2. Green CI before merging.
- **The worker:**
  - the V3 EditMode and PlayMode suites;
  - the spikes' criteria (§7);
  - the K1 and K2 references on 3 seeds;
  - the v2 suite still green on the untouched `UnityProjectV2`, plus the hash test of the copied v2 code.
- **End to end:**
  - the demo artifacts, the rehearsal, the official 81 and MEV;
  - `verify-stage31 --require-complete` from a clean clone;
  - `stage31_lock.py --check`;
  - `freeze_heldout --check`, `lgate --v2 --check` and `study2_lock --check` unchanged.
