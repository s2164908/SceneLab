# DIGEST: gap_robot_drivers.md (robot drivers, Unity 6.3 compatibility, measurable humanoid falls)

Source: `notes/gap_robot_drivers.md`, written 2026-10-15. Tags carried over: **[V:Sn]** = verified/fetched today; **[sec:Sn]** = secondary (snippet or third-party report, not opened in full); **[rec]** = recalled, not re-checked; **[inf]** = author's judgement. **This note supersedes** conflicting lines in `assets_robots_environments.md` §5/§7.4 and `unity_mechanics.md` §3–4 (see note §5).

## 1. Decision table (note §1)

| Family | Class | Primary robot + driver | Fallbacks | Rationale |
|---|---|---|---|---|
| A indoor room | Wheeled | **Clearpath Jackal** (BSD-3), owned ArticulationBody skid-steer prefab: 4 velocity-driven wheels (stiffness 0), primitive colliders, meshes + inertia from URDF imported offline | (1) same chassis on Rigidbody + 4 WheelColliders; (2) TurtleBot3 waffle from Unity Nav2 example; (3) kinematic NavMeshAgent (slip, tip-over = N/A) | ~0.42 m wide (track + wheel width) → door width becomes a sensitive seeded defect; one robot for both families halves tuning [inf] |
| A | Humanoid | **Starter Assets armature** (UCL): NavMeshAgent (`updatePosition=false`) → CharacterController + Animator; rule-triggered ragdoll on impact | Same without ragdoll (falls N/A) | Deterministic, cheap; shows foot sliding, doorway contact, moving shadows; ragdoll makes falls visible [inf] |
| B outdoor yard | Wheeled | **Jackal**, same prefab; wheel colliders physically meet curb faces | Husky (BSD-3, wheel radius 0.165 m) for higher curbs; WheelCollider variant on ramps only | WheelCollider wheel = downward raycast, curb faces do not stop it [rec] |
| B | Humanoid | **ML-Agents Walker** (Apache-2.0): shipped `Walker.onnx` on ml-agents 4.1.0 + Sentis 2.6.1, Burst CPU, deterministic actions | **Unitree G1 23-DOF** (BSD-3) on PD hold knocked over by moving obstacles + kinematic walker for locomotion. Stretch: unitree_rl_gym G1 policy (1 day) | Only licensed off-the-shelf physics humanoid found that walks and can genuinely fall without training [inf] |

**Verdicts:** URDF-Importer v0.5.2 = **GO with fixes, offline only** (§4). Nav2 `AGVController` = **re-implement, do not import**. ML-Agents + Sentis = **conditional GO** (packages released for 6000.3; physics overrides are the risk, T11–T12). Robot Kyle = **NO-GO** (deprecated).

## 2. Wheeled options compared (note §2)

| | (i) URDF → ArticulationBody velocity drives | (ii) Rigidbody + WheelCollider | (iii) Kinematic NavMeshAgent |
|---|---|---|---|
| Tuning | **Medium.** Unity TurtleBot3 values (wheel r 0.033 m, track 0.288 m, forceLimit 10, damping 10, tyre friction 0.8) tuned at **0.01 s, 20/20 solver iterations** [V:S9,S10] → must retune for 0.02 s. Stiffness 0 = velocity-only drive [V:S6] | **Medium–high.** Defaults suit 1,500 kg car [V:S11]; Jackal 18.4 kg, TurtleBot3 2.1 kg; skid-steer needs sideways-friction tuning [rec] | **Low** |
| Unity 6 pitfalls | Importer issues (§4); Unity 6 asserts on multi-DOF reduced-space writes to 1-DOF joints [V:S5]; `velocity`→`linearVelocity` [V:S7]; AGVController needs `ROSConnection` + legacy `Input.GetAxis` [V:S9] and its turn formula doubles yaw rate [inf]; TargetVelocity drives reportedly ignored below 1 (2022.3–2023.2, Won't Fix) [sec:S20] | On 6.2, runtime-instantiated WheelColliders stay asleep until `enabled` toggled [V:S21]; ground drop-through (fixed 6000.0.23f1), body lift on Play (fixed 6000.0.25f) [sec:S22] | Moves Transform outside physics; kinematic-vs-static contacts raise no `OnCollision` → use overlap queries (`unity_mechanics.md` §3) |
| Determinism | Expected identical on one machine with fixed insertion order [rec]; measure via replay hashes | As (i) | Deterministic if `captureDeltaTime` fixed [inf] |
| Failure signals | Slip (wheel ω·r vs chassis contact speed), tilt/tip-over, curb-face contact, stall (`GetDriveForces`), chassis contacts | `forwardSlip`/`sidewaysSlip`, `isGrounded`, suspension travel, tip-over, chassis contacts; **no curb faces** | Path feasibility, clearance, arrival time, door overlap; **no slip/tip-over** |
| Per-step cost | ~5 bodies, negligible vs ≈30 s capture [inf] | 4 raycasts/substep (`ConfigureVehicleSubsteps` [V:S12]) | Lowest |

**Robot dimensions** [V:S13–S15]:

| Robot | Mass | Wheel r | Track | Other |
|---|---|---|---|---|
| TurtleBot3 waffle | 2.118 kg | 0.033 m | (0.288 m per Unity values) | indoor-only [inf] |
| Jackal | 18.4 kg (16.523 + 4×0.477) | 0.098 m | 0.376 m | wheelbase 0.262 m; box/cylinder collisions; suits ~5 cm curbs [inf] |
| Husky | base 46.0 kg | 0.165 m | 0.555 m | base 0.99 × 0.57 m; suits ~10 cm curbs [inf] |

## 3. Humanoid options (note §3)

**H1 ML-Agents Walker + Sentis (primary for family B)**
- Licence Apache-2.0 (repo).
- Unity 6 evidence: Release 23 (`com.unity.ml-agents` 4.0.0) requires 6000.0, uses Inference Engine 2.2.1, ships 6000.0.40f1 example project [V:S16]. 6000.3 manual: "Package version 4.1.0 is released for Unity Editor version 6000.3"; 4.1.0 (29 Jul 2026) depends on `com.unity.ai.inference` 2.6.1 [V:S17]; displayed as **"Sentis" since 2.4.0**, released for 6000.3 [V:S18].
- Ships: `Walker.unity`, `Walker.onnx` (821 KB); Rigidbody + ConfigurableJoint ragdoll with slerp drives (spring 40,000, damper 5,000, force limit 20,000); DecisionPeriod 5; Burst inference; target speed randomised up to 10 m/s. Scene `ProjectSettingsOverrides`: **gravity ×1.5, fixedDeltaTime 0.01333 s, solver iterations 12/12** [V:S19]. `SentisPolicy` has deterministic action-selection flag [V:S19].
- Effort ~2–3 days: vendor `Walker/` + `SharedAssets/`, wrapper moving `target` along waypoints [inf].
- Signals: real falls (`GroundContact` flags non-foot contact), trips, pushes.
- Risks: (a) overrides break SceneLab 0.02 s / 1 g contract → options: per-body extra gravity, or humanoid episodes at 0.01333 s (2,250 rows) [inf]; (b) trained on flat platform → slopes/clutter are out-of-distribution; falls confound controller weakness with scene defects → need reference-scene ceiling [inf]; (c) ConfigurableJoint jitter bug UUM-146852 (6000.0.66f2), staff said fix "in the pipe" Jul 2026 [V:S23]; (d) player-build clash #6310 closed, irrelevant to editor runs [V:S24; inf].

**H2 Active ragdoll / animation tracking — design reference only [inf]**
- sergioabreu-g/active-ragdolls (Apache-2.0, Unity 2020.1.9f1, 2021): ConfigurableJoint targets from animated guide body; balance by upright torque, stabiliser joint or frozen rotations. ashleve/ActiveRagdoll (MIT, 2020.1.3f1): PID forces, loses strength on collision [V:S25].
- No licensed ArticulationBody humanoid found via GitHub search [V:S25]. Effort 3–5 days. Falling governed by artificial balance torque whose threshold would need preregistering.

**H3 Kinematic animation + ragdoll on impact (primary for family A)**
- Starter Assets armature + Unity Ragdoll Wizard (documented for 6000.3 [V:S26]).
- Trigger rule switches bodies non-kinematic on: obstacle overlap above speed threshold; foot over drop > `stepOffset`; or impulse. Effort ~2 days.
- Signals: foot-skating ratio (GMD rule, `evaluation_methodology.md` §6), doorway overlaps, blocked steps, visible fall.
- **Caveat:** fall measures the rule, not balance; paper must say so [inf].

**H4 Physics-standing Unitree H1/G1 under pushes (BSD-3)**
- H1: 19 revolute joints, 59.3 kg, pitch-only ankles (40 N·m). G1 `g1_23dof_rev_1_0.urdf`: 32.1 kg, ankle pitch + roll (35 N·m each), relative mesh paths [V:S27]. Unitree: its Gazebo sim "cannot do high-level control, namely walking" [V:S27].
- On PD hold = compliant statue that falls when pushed past support polygon → valid "knocked over" test, **not locomotion**. Prefer G1 (ankle roll + pitch, ~half mass) [inf].
- Stretch: `unitree_rl_gym` (BSD-3) ships G1/H1 `motion.pt`, MuJoCo sim2sim at 0.002 s physics, 50 Hz control, 12 leg DOFs [V:S28]; PhysX transfer unproven [inf].

## 4. Unity 6 compatibility evidence (note §4)

**URDF-Importer upstream:** tag v0.5.2 = commit `90f353e` (2 Feb 2022, also `main` HEAD), `"unity": "2020.2"`; OpenUPM latest 0.5.2-preview; not archived; 32 open issues, 4 open PRs, newest Sep 2023 [V:S1,S2].
- Grep of v0.5.2 runtime vs 6000.3 reference source: only obsolete call `GraphicsSettings.renderPipelineAsset` (`[Obsolete(..., false)]` = warning, UnityUpgradable → `defaultRenderPipeline`) [V:S3]. No `PhysicMaterial`, `Rigidbody.velocity`/`drag`, `ArticulationBody.velocity`, `computeParentAnchor` [V:S3,S7]. → expect compile with warnings only [inf].
- Field: #231 user on 6000.0.47f1 reached Android player build (failed on duplicate `assimp.dll`) → editor compile succeeded [V:S4; inf]. No issue reports editor compile failure on Unity 6.
- Native binaries: `AssimpNet.dll`, `assimp.dll` (x86, x86_64), `libvhacd.dll` [V:S3]; duplicate-DLL problem (#212, #231) breaks player builds only [V:S4].
- #230: same-named visual/collision STLs swap meshes [V:S4]; Husky `base_link.dae`/`base_link.stl` pair needs probe [inf].

**Maintained fork** `hijimasa/URDF-Importer` (Apache-2.0, branch `dev-hijimasa`, head `c66e442`, 15 Aug 2026; 4 stars, one maintainer). Commit `39b64fa`: **"Runtime.Tests: 169/169 pass on Unity 6000.3.21f1"** after adapting to 3 Unity 6 changes (reduced-space DOF assert; `CreateAsset` rejecting non-native types; auto-corrected swapped drive limits). Also: `defaultRenderPipeline`, fixes magenta STL meshes, dropped meshes (#230, #202), per-fixed-link ArticulationBodies, adjacent-link collisions [V:S5]. 16 forks updated 2025–26 carry no descriptions [V:S8].

**Physics API renames 6000.3** [V:S7] — owned driver code must use new names:
- `ArticulationBody.velocity`→`linearVelocity`, `computeParentAnchor`→`matchAnchors` (warnings).
- `Rigidbody.velocity`/`drag`/`angularDrag` → `linearVelocity`/`linearDamping`/`angularDamping` (warnings).
- `PhysicMaterial`→`PhysicsMaterial` = **error=true**.

**Nav2 example:** Unity 2020.3.11f1, URDF-Importer v0.5.0, ROS-TCP-Connector v0.6.0, Perception 0.8 preview, enhanced determinism off; ships expanded waffle `model.urdf` (`package://` paths) and a `.physicMaterial` [V:S9,S10].

**Conclusion GO with fixes — 5 actions:**
1. Importer only in offline "robot-import" project; bake prefabs, strip `Urdf*` scripts → run template never contains importer or native DLLs (keeps Stage 2 no-executable-downloads rule) [inf].
2. Pin upstream `v0.5.2` (`90f353e`); switch to fork `c66e442` if T2 fails; vendor + hash whichever used.
3. Pre-expand xacro (Jackal uses `$(optenv …)` accessories and `outdoornav_enabled` include [V:S13]); rewrite `package://` paths.
4. Re-implement AGVController drive in owned C#: `FixedUpdate`, no ROS, no legacy Input, retuned at 0.02 s.
5. Write single-DOF `ArticulationReducedSpace` values.

## 5. Contradictions resolved + mesh licences (note §5)

| Item | Live evidence 2026-10-15 | Resolution |
|---|---|---|
| Starter Assets v1.1.7 (`unity_mechanics.md` §4) vs v2.0.1 (`assets_robots_environments.md` §3) | Listing 196526 ("First Person + Third Person \| Character Controllers"): **v2.0.1, 17 Sep 2026, 76.7 MB, FREE, "Non standard EULA"**, URP-compatible on 6000.3.0f1 [V:S29]. FirstPerson (196525) and 267961 deprecated [V:S30,S31] | **2.0.1 current**; pin by hash |
| Licence UCL vs standard EULA | Page shows only "Non standard EULA" (description JS-rendered); snippets say Unity Companion License [sec:S32]; UCL v1.4 [V:S33] | **Treat as UCL (tier 2)**; operator confirms in import dialog, hashes text |
| Dependencies | Built with Cinemachine + Input System on CharacterController [V:S34]. Released for 6000.3: Input System 1.20.1, Cinemachine 3.1.7 and 2.10.7 [V:S35,S36]. Which Cinemachine major 2.0.1 needs = **unverified** | Not needed for scripted driving; extract armature, Avatar, clips, Animator Controller in staging project (T8) |
| Robot Kyle URP (4696) free vs deprecated | Removed, "no longer available", existing owners only [V:S37] | **Deprecated; drop** |
| ML-Agents "verified for 2020.1+" (both notes) | 4.0.0 requires 6000.0; 4.1.0 released for 6000.3 [V:S16,S17] | Correct both notes |
| "Inference Engine (formerly Sentis)" | Display name back to "Sentis" in 2.4.0; id stays `com.unity.ai.inference` [V:S18] | Pin `com.unity.ai.inference` 2.6.1 |

**Mesh licences:**
- unitree_ros: one repo-root BSD-3 `LICENSE` ("Copyright (c) 2016-2022 … Unitree Robotics"), no per-folder licences; `h1_description/package.xml` `<license>TODO</license>`, Go2 `BSD`, G1 none [V:S27].
- husky, jackal: repo-root BSD `LICENSE` ("Copyright 2021 Clearpath Robotics Inc."), `package.xml` `BSD`, no mesh-specific notices [V:S13,S14].
- Verdict [inf]: no carve-out → repo-level BSD-3 covers meshes. Ship LICENSE + copyright line; **exclude Jackal sensor-accessory meshes** (Hokuyo, SICK, NovAtel); ask Unitree to confirm given `TODO`.
- Fallback humanoid: CC0 Kenney animated characters (untested [rec]); **not Mixamo** (no redistribution).

## 6. Smoke tests (note §6)

All in scratch copies of the **6000.3.25f1 URP template**, outside run pipeline. Total **~620 min ≈ 2 operator days** [inf].

| ID | Test | Pass criterion | Min |
|---|---|---|---|
| T1 | Compile upstream importer v0.5.2 | 0 compile errors; log CS0618 warnings | 15 |
| T2 | Import Jackal (expanded xacro) + TurtleBot3 (Nav2 `model.urdf`) | Link/joint counts match; mass within 1% (18.43 / 2.118 kg); no magenta in URP; no "Invalid AABB" | 30 |
| T3 | Bake and strip | Built-in-only prefab loads without importer; hash stable over 2 builds | 30 |
| T4 | ArticulationBody drive @0.02 s: 5 m at 0.5 m/s, then 90° turn | Distance err < 5%, heading < 3°, slip < 5%, rest drift < 1 mm/s; identical telemetry over 3 replays | 45 |
| T5 | Terrain: 5 cm curb, 15° ramp, 30° side slope | Jackal climbs curb; no tunnelling; tip-over only in seeded case | 45 |
| T6 | WheelCollider variant of T4/T5; scene-placed vs instantiated | All 4 `isGrounded` at t = 0.1 s; T4 criteria | 60 |
| T7 | NavMeshAgent + `BuildNavMesh` in EditMode | Identical path over 3 replays; 0.40 m door flagged | 20 |
| T8 | Import Starter Assets 2.0.1 into staging | Compiles; licence hashed; `Avatar.isHuman`; owned prefab extracted | 30 |
| T9 | Kinematic humanoid through doorway at 1.2 m/s | Foot-skating ratio < 10% on straight walk; identical replays | 60 |
| T10 | Ragdoll on impact | Fires only when seeded; pelvis < 0.5 × height within 1.5 s; no body > 20 m/s; identical replays | 45 |
| T11 | Walker on ml-agents 4.1.0 + Sentis 2.6.1, Burst, deterministic. (a) native overrides; (b) 0.02 s, per-body 1.5 g, DecisionPeriod 3 | No fall in ≥ 9/10 seeds following 1.5 m/s target for 30 s; no rest jitter (UUM-146852); identical replays | 90 |
| T12 | Walker hazards: 5 cm curb, 5° ramp, 0.3 m box; 10 seeds each | Flat falls ≤ 10% AND one hazard adds ≥ 50 pp | 60 |
| T13 | G1 23-DOF PD hold | Stands 30 s at URDF effort limits (else record multiplier); 20 kg cart at 2 m/s knocks it over; control stands | 60 |
| T14 | Budget in furnished room | Warm job ≤ 90 s (timeout 165 s); VRAM ≤ 2 GB | 30 |

**Fallback ladder:**

| Fails | Fall back to |
|---|---|
| T1/T2 | Fork `c66e442`; then hand-build Jackal from xacro numbers, STL→OBJ offline (no native STL import [rec]) |
| T4 (unstable @0.02 s) | Raise solver iterations (Nav2 used 20/20) → WheelCollider (T6) → NavMeshAgent with slip/tip-over N/A |
| T5 (curb stall) | Husky for family B; curb height becomes seeded variable |
| T6 (wheels asleep) | Toggle `enabled` after build; else drop WheelCollider variant |
| T8 | CC0 Kenney rigged humanoid (untested [rec]); not Mixamo |
| T9 (skating ≥ 10%) | Root motion (agent follows animation) → IK foot planting → else report foot sliding as driver artefact |
| T11a | Drop Walker; G1 under pushes (T13) becomes physical-fall subject |
| T11a pass, T11b fail | Humanoid episodes at 0.01333 s with per-body gravity; log contract change |
| T12 (not discriminative) | Walker only for push tests, or drop |
| T13 | Raise `forceLimit` and declare it; else ragdoll-on-impact is only fall evidence |
| T14 | Drop WheelCollider variant first |

## 7. Open questions (note §7)

1. Does Starter Assets 2.0.1 ship UCL text; Cinemachine 2.10 or 3.x? (checked in T8)
2. Will Unitree and Clearpath confirm BSD-3 covers meshes (H1 `package.xml` = `TODO`)?
3. Is UUM-146852 fixed in 6000.3.25f1? Which PhysX version ships with 6000.3 (docs silent)?
4. Will reviewers accept rule-triggered fall (H3) as evidence or see it as circular?
5. Is ArticulationBody wheel contact on Terrain colliders stable at 0.02 s?
6. Is a 1-day sim2sim port of unitree_rl_gym G1 policy worth the risk?

## 8. Implications for plan drafters [digest author's reading, inf]

- 05_environments: robot roster = Jackal (both families), Starter Assets kinematic humanoid (A), Walker (B), G1 push target; door-width and curb-height as seeded defects; metrics per driver table §2.
- 07_work_plan: schedule T1–T14 (~2 operator days) before matrix runs; kill/fallback ladder above feeds risk register; licence confirmations (Q1–Q2) as dependencies.
- 06_evaluation/threats: Walker OOD confound and H3 rule-circularity must be stated; timestep/gravity contract change must be logged if T11b fails.

Sources S1–S37 with URLs: note §8 (all fetched 2026-10-15 except S20, S22, S32 secondary).
