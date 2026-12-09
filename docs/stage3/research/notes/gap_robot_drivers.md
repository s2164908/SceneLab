# Gap note: robot drivers, Unity 6.3 compatibility and measurable humanoid falls

Written 2026-10-15 for the Stage 3 plan. Tags: **[verified: Sn]** = fetched today from source Sn in §8; **[secondary: Sn]** = search snippet or third-party report I could not open in full; **[recalled]** = prior knowledge, not re-checked today; **[inference]** = my judgement. It supersedes conflicting lines in `assets_robots_environments.md` §5/§7.4 and `unity_mechanics.md` §3–4 (§5).

## 1. Summary decision table

| Family | Robot class | Primary robot + driver | Fallback | Why |
|---|---|---|---|---|
| A indoor room | Wheeled | **Clearpath Jackal** (BSD-3) as an owned ArticulationBody skid-steer prefab: 4 velocity-driven wheels (stiffness 0), primitive colliders, meshes and inertia from the URDF imported offline | (1) same chassis on Rigidbody + 4 WheelColliders; (2) TurtleBot3 waffle from Unity's Nav2 example; (3) kinematic NavMeshAgent, slip and tip-over N/A | At about 0.42 m wide (track plus wheel width), Jackal makes door width a sensitive seeded defect. One robot for both families halves tuning [inference] |
| A | Humanoid | **Starter Assets armature** (UCL): NavMeshAgent (`updatePosition=false`) → CharacterController + Animator, with a rule-triggered ragdoll on impact | Same without the ragdoll (falls N/A) | Deterministic and cheap. Shows foot sliding, doorway contact and moving shadows; the ragdoll makes falls visible [inference] |
| B outdoor yard | Wheeled | **Jackal**, same prefab. Its wheel colliders physically meet curb faces | Husky (BSD-3, wheel radius 0.165 m) for higher curbs; WheelCollider variant on ramps only | A WheelCollider wheel is a downward raycast that curb faces do not stop [recalled] |
| B | Humanoid | **ML-Agents Walker** (Apache-2.0): shipped `Walker.onnx` on ml-agents 4.1.0 + Sentis 2.6.1, Burst CPU, deterministic actions | **Unitree G1 23-DOF** (BSD-3) on PD hold, knocked over by moving obstacles, plus the kinematic walker for locomotion. Stretch: unitree_rl_gym G1 policy (1 day) | Walker is the only licensed off-the-shelf physics humanoid I found that walks and can genuinely fall without training [inference] |

**Verdicts.**
- URDF-Importer v0.5.2: **GO with fixes, offline only** (§4).
- Nav2 `AGVController`: **re-implement it; do not import it.**
- ML-Agents + Sentis: **conditional GO.** Packages are released for 6000.3; the physics overrides are the risk (T11–T12).
- Robot Kyle: **NO-GO** (deprecated).

## 2. Wheeled options

| | (i) URDF → ArticulationBody velocity drives | (ii) Rigidbody + WheelCollider (URDF dimensions) | (iii) Kinematic NavMeshAgent |
|---|---|---|---|
| Tuning effort | **Medium.** Unity's TurtleBot3 values (wheel radius 0.033 m, track 0.288 m, forceLimit 10, damping 10, tyre friction 0.8) were tuned at **0.01 s** with **20/20 solver iterations** [verified: S9, S10], so they need retuning for 0.02 s. Stiffness 0 gives "a drive that only aims at reaching a specific velocity" [verified: S6] | **Medium–high.** Defaults suit a 1,500 kg car [verified: S11]; Jackal is 18.4 kg, TurtleBot3 2.1 kg. Skid-steer needs sideways-friction tuning [recalled] | **Low** |
| Known Unity 6 pitfalls | Importer issues (§4). Unity 6 asserts on multi-DOF reduced-space writes to 1-DOF joints [verified: S5]. `velocity` → `linearVelocity` [verified: S7]. AGVController needs `ROSConnection` and legacy `Input.GetAxis` [verified: S9], and its turn formula doubles the yaw rate [inference]. TargetVelocity drives reportedly ignored below 1 (2022.3–2023.2, Won't Fix) [secondary: S20] | On 6.2, runtime-instantiated WheelColliders stay asleep until `enabled` is toggled [verified: S21]. Ground drop-through (fixed 6000.0.23f1) and body lift on Play (fixed 6000.0.25f) [secondary: S22] | Moves the Transform outside physics; kinematic-vs-static contacts raise no `OnCollision`, so use overlap queries (`unity_mechanics.md` §3) |
| Determinism | Expected identical on one machine with fixed insertion order [recalled]; measure with replay hashes | As (i) | Deterministic if `captureDeltaTime` is fixed [inference] |
| Failure signals | Slip (wheel ω·r vs chassis contact speed), tilt and tip-over, curb-face contact, stall (`GetDriveForces`), chassis contacts | `forwardSlip`/`sidewaysSlip`, `isGrounded`, suspension travel, tip-over, chassis contacts; no curb faces | Path feasibility, clearance, arrival time, door overlap. **No slip or tip-over** |
| Per-step cost | About 5 bodies; negligible next to the ≈30 s capture [inference] | 4 raycasts per substep (`ConfigureVehicleSubsteps` [verified: S12]) | Lowest |

**Dimensions** [verified: S13–S15]: TurtleBot3 waffle 2.118 kg, wheel radius 0.033 m; Jackal 18.4 kg (16.523 + 4 × 0.477), radius 0.098 m, track 0.376 m, wheelbase 0.262 m, box/cylinder collisions; Husky base 46.0 kg, radius 0.165 m, track 0.555 m, base 0.99 × 0.57 m. So TurtleBot3 is indoor-only, Jackal suits curbs of about 5 cm and Husky about 10 cm [inference].

## 3. Humanoid options

**H1. ML-Agents Walker, pretrained policy under Sentis.**
- **Licence:** Apache-2.0 (repo).
- **Unity 6 evidence:** Release 23 (`com.unity.ml-agents` 4.0.0) requires 6000.0, uses Inference Engine 2.2.1 and ships a 6000.0.40f1 example project [verified: S16]. The 6000.3 manual says "Package version 4.1.0 is released for Unity Editor version 6000.3"; 4.1.0 (29 Jul 2026) depends on `com.unity.ai.inference` 2.6.1 [verified: S17], displayed as **"Sentis" since 2.4.0** and released for 6000.3 [verified: S18].
- **What ships:**
  - One `Walker.unity` scene and `Walker.onnx` (821 KB).
  - A Rigidbody + ConfigurableJoint ragdoll with slerp drives (spring 40,000, damper 5,000, force limit 20,000), DecisionPeriod 5, Burst inference, and target speed randomised up to 10 m/s.
  - The scene's `ProjectSettingsOverrides` sets **gravity ×1.5, fixedDeltaTime 0.01333 s and 12/12 solver iterations** [verified: S19].
  - `SentisPolicy` has a deterministic action-selection flag [verified: S19].
- **Effort:** about 2–3 days to vendor `Walker/` and `SharedAssets/` and write a wrapper that moves `target` along waypoints [inference].
- **Signals:** real falls (`GroundContact` flags non-foot contact), trips, pushes.
- **Risks:**
  - The overrides break SceneLab's 0.02 s / 1 g contract. Options: per-body extra gravity, or humanoid episodes at 0.01333 s (2,250 rows) [inference].
  - Trained on a flat platform, so slopes and clutter are out of distribution; falls mix controller weakness with scene defects and need a reference-scene ceiling [inference].
  - ConfigurableJoint jitter bug UUM-146852 (6000.0.66f2); staff said a fix was "in the pipe" in Jul 2026 [verified: S23].
  - Player-build clash #6310 is closed and irrelevant to editor runs [verified: S24; inference].

**H2. Active ragdoll / animation tracking.** sergioabreu-g/active-ragdolls (Apache-2.0, Unity 2020.1.9f1, 2021) drives ConfigurableJoint targets from an animated guide body and balances with upright torque, a stabiliser joint or frozen rotations. ashleve/ActiveRagdoll (MIT, 2020.1.3f1) uses PID forces and loses strength on collision [verified: S25]. GitHub search found no licensed ArticulationBody humanoid [verified: S25]. Effort 3–5 days. Falling is set by an artificial balance torque whose threshold would need preregistering. **Use as a design reference only** [inference].

**H3. Kinematic animation plus ragdoll on impact.** Starter Assets armature plus Unity's Ragdoll Wizard, still documented for 6000.3 [verified: S26]. A rule switches the bodies to non-kinematic: obstacle overlap above a speed threshold, a foot over a drop larger than `stepOffset`, or an impulse. Effort about 2 days. Signals: foot-skating ratio (GMD rule, `evaluation_methodology.md` §6), doorway overlaps, blocked steps, a visible fall. **Caveat:** the fall measures the rule, not balance, and the paper must say so [inference].

**H4. Physics-standing H1/G1 under pushes (BSD-3).** H1: 19 revolute joints, 59.3 kg, pitch-only ankles (40 N·m). G1 `g1_23dof_rev_1_0.urdf`: 32.1 kg, ankle pitch + roll (35 N·m each), relative mesh paths. Unitree says its Gazebo simulation "cannot do high-level control, namely walking" [verified: S27]. On PD hold it is a compliant statue that falls when pushed past its support polygon: a valid "knocked over" test, not locomotion. Prefer G1, which has ankle roll as well as pitch and about half the mass [inference]. **Stretch:** `unitree_rl_gym` (BSD-3) ships G1/H1 `motion.pt`, with MuJoCo sim2sim at 0.002 s physics and 50 Hz control on 12 leg DOFs [verified: S28]; transfer to PhysX is unproven [inference].

## 4. Unity 6 compatibility evidence

**URDF-Importer upstream.**
- Tag v0.5.2 = commit `90f353e` (2 Feb 2022, also `main` HEAD), `"unity": "2020.2"`; OpenUPM latest is 0.5.2-preview. Not archived; 32 open issues, 4 open PRs, newest Sep 2023 [verified: S1, S2].
- I grepped the v0.5.2 runtime source against Unity's 6000.3 reference source:
  - The only obsolete call is `GraphicsSettings.renderPipelineAsset`. It is marked `[Obsolete(..., false)]` (a warning, "UnityUpgradable → defaultRenderPipeline") [verified: S3].
  - There is no use of `PhysicMaterial` (an error in 6000.3), `Rigidbody.velocity`/`drag`, `ArticulationBody.velocity` or `computeParentAnchor` [verified: S3, S7].
  - So I expect it to compile with warnings only [inference].
- Field evidence: in #231 a user on 6000.0.47f1 reached an Android player build (failed on duplicate `assimp.dll`), so the editor compile succeeded [verified: S4; inference]. No issue reports an editor compile failure on Unity 6.
- **Native binaries:** `AssimpNet.dll`, `assimp.dll` (x86, x86_64), `libvhacd.dll` [verified: S3]; the duplicate-DLL problem (#212, #231) only breaks player builds [verified: S4].
- #230: same-named visual and collision STLs swap meshes [verified: S4]; Husky's `base_link.dae`/`base_link.stl` pair needs a probe [inference].

**Maintained fork.** `hijimasa/URDF-Importer` (Apache-2.0, branch `dev-hijimasa`, head `c66e442`, 15 Aug 2026; 4 stars, one maintainer). Commit `39b64fa` reports **"Runtime.Tests: 169/169 pass on Unity 6000.3.21f1"** after adapting tests to three Unity 6 changes: a reduced-space DOF assert, `CreateAsset` rejecting non-native types, and auto-corrected swapped drive limits. It also switches to `defaultRenderPipeline` and fixes magenta STL meshes, dropped meshes (#230, #202), per-fixed-link ArticulationBodies and adjacent-link collisions [verified: S5]. The 16 forks updated in 2025–26, this one included, carry no descriptions [verified: S8].

**Physics API renames in 6000.3** [verified: S7]:
- `ArticulationBody.velocity` → `linearVelocity` and `computeParentAnchor` → `matchAnchors` (both warnings).
- `Rigidbody.velocity`, `drag`, `angularDrag` → `linearVelocity`, `linearDamping`, `angularDamping` (warnings).
- `PhysicMaterial` → `PhysicsMaterial` is **error=true**.

Owned driver code must use the new names.

**Nav2 example.** Unity 2020.3.11f1, URDF-Importer v0.5.0, ROS-TCP-Connector v0.6.0, Perception 0.8 preview, enhanced determinism off; ships an expanded waffle `model.urdf` (`package://` paths) and a `.physicMaterial` [verified: S9, S10].

**Conclusion: GO with fixes.**
1. Run the importer only in an offline "robot-import" project. Bake the prefabs and strip the `Urdf*` scripts. The run template then never contains the importer or its native DLLs, which keeps Stage 2's no-executable-downloads rule [inference].
2. Pin upstream `v0.5.2` (commit `90f353e`). Switch to fork `c66e442` if T2 fails. Vendor and hash whichever is used.
3. Pre-expand xacro: Jackal uses `$(optenv …)` accessories and an `outdoornav_enabled` include [verified: S13]. Rewrite `package://` paths.
4. Re-implement the AGVController drive in owned C#: `FixedUpdate`, no ROS, no legacy Input, retuned at 0.02 s.
5. Write single-DOF `ArticulationReducedSpace` values.

## 5. Contradictions resolved, and mesh licences

| Item | Live evidence (2026-10-15) | Resolution |
|---|---|---|
| Starter Assets v1.1.7 (`unity_mechanics.md` §4) vs v2.0.1 (`assets_robots_environments.md` §3) | Listing 196526, now "First Person + Third Person \| Character Controllers": **v2.0.1, 17 Sep 2026, 76.7 MB, FREE, "Non standard EULA"**, URP-compatible on 6000.3.0f1 [verified: S29]. FirstPerson (196525) and 267961 are deprecated [verified: S30, S31] | **2.0.1 is current;** 1.1.7 is stale. Pin 2.0.1 by hash |
| Licence: UCL vs standard EULA | Page shows only "Non standard EULA"; the description is JS-rendered. Snippets say "Asset is under Unity Companion License" [secondary: S32]; UCL v1.4 [verified: S33] | **Treat as UCL (tier 2);** operator confirms in the import dialog and hashes the text |
| Dependencies | Built "using Cinemachine and the Input System packages" on CharacterController [verified: S34]. Released for 6000.3: Input System 1.20.1, Cinemachine 3.1.7 and 2.10.7 [verified: S35, S36]. Which Cinemachine major 2.0.1 needs is **unverified** | Not needed for scripted driving; extract armature, Avatar, clips and Animator Controller in a staging project (T8) |
| Robot Kyle URP (4696): "free" vs "deprecated" | Removed from the store, "no longer available", existing owners only [verified: S37] | **Deprecated.** Drop it |
| ML-Agents "verified for 2020.1+" (both notes) | 4.0.0 requires 6000.0; 4.1.0 is released for 6000.3 [verified: S16, S17] | Correct both notes |
| "Inference Engine (formerly Sentis)" | Display name went back to "Sentis" in 2.4.0; the package id stays `com.unity.ai.inference` [verified: S18] | Pin `com.unity.ai.inference` 2.6.1 |

**Mesh licences (task e).**
- **unitree_ros:** one repo-root BSD-3 `LICENSE` ("Copyright (c) 2016-2022 … Unitree Robotics") and no per-folder licence files. `h1_description/package.xml` says `<license>TODO</license>`, Go2's says `BSD`, G1 has none [verified: S27].
- **husky and jackal:** repo-root BSD `LICENSE` ("Copyright 2021 Clearpath Robotics Inc."), `package.xml` `BSD`, and no mesh-specific notices [verified: S13, S14].
- **Verdict:** with no carve-out, the repo-level BSD-3 covers the meshes [inference]. Ship the LICENSE and copyright line with them, exclude Jackal sensor-accessory meshes (Hokuyo, SICK, NovAtel), and ask Unitree to confirm given the `TODO`.

## 6. Smoke tests and fallbacks

All tests run in scratch copies of the 6000.3.25f1 URP template, outside the run pipeline. Total is about 620 min, roughly 2 operator days [inference].

| ID | Test | Pass criterion | Min |
|---|---|---|---|
| T1 | Compile upstream importer v0.5.2 | 0 compile errors; log the CS0618 warnings | 15 |
| T2 | Import Jackal (expanded xacro) and TurtleBot3 (Nav2 `model.urdf`) | Link/joint counts match; mass within 1% (18.43 / 2.118 kg); no magenta in URP; no "Invalid AABB" | 30 |
| T3 | Bake and strip | Built-in-only prefab loads without the importer; hash stable over 2 builds | 30 |
| T4 | ArticulationBody drive at 0.02 s: 5 m at 0.5 m/s, then a 90° turn | Distance error < 5%, heading < 3°, slip < 5%, rest drift < 1 mm/s; identical telemetry over 3 replays | 45 |
| T5 | Terrain: 5 cm curb, 15° ramp, 30° side slope | Jackal climbs the curb; no tunnelling; tip-over only in the seeded case | 45 |
| T6 | WheelCollider variant of T4/T5; scene-placed vs instantiated | All 4 `isGrounded` at t = 0.1 s; T4 criteria | 60 |
| T7 | NavMeshAgent with `BuildNavMesh` in EditMode | Identical path over 3 replays; a 0.40 m door is flagged | 20 |
| T8 | Import Starter Assets 2.0.1 into a staging project | Compiles; licence text hashed; `Avatar.isHuman`; owned prefab extracted | 30 |
| T9 | Kinematic humanoid through a doorway at 1.2 m/s | Foot-skating ratio < 10% on a straight walk; identical replays | 60 |
| T10 | Ragdoll on impact | Fires only when seeded; pelvis < 0.5 × height within 1.5 s; no body > 20 m/s; identical replays | 45 |
| T11 | Walker on ml-agents 4.1.0 + Sentis 2.6.1, Burst, deterministic. (a) native overrides; (b) 0.02 s, per-body 1.5 g, DecisionPeriod 3 | No fall in ≥ 9/10 seeds following a 1.5 m/s target for 30 s; no rest jitter (UUM-146852); identical replays | 90 |
| T12 | Walker hazards: 5 cm curb, 5° ramp, 0.3 m box; 10 seeds each | Flat falls ≤ 10% and one hazard adds ≥ 50 pp | 60 |
| T13 | G1 23-DOF PD hold | Stands 30 s at URDF effort limits (else record the multiplier); a 20 kg cart at 2 m/s knocks it over; control stands | 60 |
| T14 | Budget in a furnished room | Warm job ≤ 90 s (timeout 165 s); VRAM ≤ 2 GB | 30 |

| If this fails | Fall back to |
|---|---|
| T1 or T2 | Fork `c66e442`; then hand-build Jackal from xacro numbers, converting STL to OBJ offline (no native STL import [recalled]) |
| T4 (unstable at 0.02 s) | Raise solver iterations (Nav2 used 20/20) → WheelCollider (T6) → NavMeshAgent with slip and tip-over reported N/A |
| T5 (Jackal stalls on the curb) | Husky for family B; make curb height a seeded variable |
| T6 (wheels asleep) | Toggle `enabled` after build; otherwise drop the WheelCollider variant |
| T8 | A CC0 rigged humanoid (Kenney animated characters, untested [recalled]); not Mixamo (no redistribution) |
| T9 (foot-skating ≥ 10%) | Agent follows animation (root motion), then IK foot planting; otherwise report foot sliding as a driver artefact |
| T11a | Drop Walker; G1 under pushes (T13) is the physical-fall subject |
| T11a passes, T11b fails | Humanoid episodes run at 0.01333 s with per-body gravity; log the contract change |
| T12 (not discriminative) | Use Walker only for push tests, or drop it |
| T13 | Raise `forceLimit` and declare it; otherwise ragdoll-on-impact is the only fall evidence |
| T14 | Drop the WheelCollider variant first |

## 7. Open questions

1. Does Starter Assets 2.0.1 ship UCL text, and does it target Cinemachine 2.10 or 3.x? The operator checks this in T8.
2. Will Unitree and Clearpath confirm that BSD-3 covers the meshes (H1 `package.xml` says `TODO`)?
3. Is UUM-146852 fixed in 6000.3.25f1? Which PhysX version does 6000.3 ship (the docs I found do not say)?
4. Will reviewers accept a rule-triggered fall (H3) as evidence, or see it as circular?
5. Is ArticulationBody wheel contact on Terrain colliders stable at 0.02 s?
6. Is a 1-day sim2sim port of the unitree_rl_gym G1 policy worth the risk?

## 8. Sources (all fetched 2026-10-15 unless tagged secondary)

- S1 https://github.com/Unity-Technologies/URDF-Importer (README, /issues, /pulls); tag tarball https://codeload.github.com/Unity-Technologies/URDF-Importer/tar.gz/refs/tags/v0.5.2
- S2 https://package.openupm.com/com.unity.robotics.urdf-importer
- S3 v0.5.2 source (S1 tarball, grep); https://raw.githubusercontent.com/Unity-Technologies/UnityCsReference/6000.3/Runtime/Export/Graphics/GraphicsSettings.bindings.cs; https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Rendering.GraphicsSettings-renderPipelineAsset.html
- S4 https://github.com/Unity-Technologies/URDF-Importer/issues/231 , /issues/228 , /issues/230 , /pull/190
- S5 https://github.com/hijimasa/URDF-Importer/commits/dev-hijimasa ; /commit/39b64faae3c2de5c1c6bc3ad2c04e5769472b711 ; /commit/35e4c9a9880faf24feef0fabe0df547efcd07285
- S6 https://docs.unity3d.com/6000.3/Documentation/Manual/class-ArticulationBody.html ; https://docs.unity3d.com/6000.3/Documentation/ScriptReference/ArticulationDrive.html ; https://docs.unity3d.com/6000.3/Documentation/ScriptReference/ArticulationBody.html
- S7 https://raw.githubusercontent.com/Unity-Technologies/UnityCsReference/6000.3/Modules/Physics/ScriptBindings/Articulations.deprecated.cs (also Rigidbody.deprecated.cs, PhysicsMaterial.deprecated.cs)
- S8 https://github.com/Unity-Technologies/URDF-Importer/forks
- S9 https://github.com/Unity-Technologies/Robotics-Nav2-SLAM-Example (AGVController.cs, ProjectVersion.txt, manifest.json, turtlebot3/model.urdf)
- S10 same repo: TimeManager.asset, DynamicsManager.asset, RobotTires.physicMaterial
- S11 https://docs.unity3d.com/6000.3/Documentation/Manual/WheelColliderTutorial.html
- S12 https://docs.unity3d.com/6000.3/Documentation/ScriptReference/WheelCollider.ConfigureVehicleSubsteps.html
- S13 https://github.com/jackal/jackal (noetic-devel: LICENSE, jackal_description/urdf/jackal.urdf.xacro, package.xml, meshes/)
- S14 https://github.com/husky/husky (noetic-devel: LICENSE, husky_description/urdf/husky.urdf.xacro, package.xml, meshes/)
- S15 https://raw.githubusercontent.com/ROBOTIS-GIT/turtlebot3/main/turtlebot3_description/urdf/turtlebot3_waffle.urdf
- S16 https://github.com/Unity-Technologies/ml-agents/releases (release_23_tag notes; com.unity.ml-agents/package.json; Project/ProjectSettings/ProjectVersion.txt at that tag)
- S17 https://docs.unity3d.com/6000.3/Documentation/Manual/com.unity.ml-agents.html ; https://packages.unity.com/com.unity.ml-agents
- S18 https://docs.unity3d.com/6000.3/Documentation/Manual/com.unity.ai.inference.html ; https://packages.unity.com/com.unity.ai.inference ; https://docs.unity3d.com/Packages/com.unity.ai.inference@2.6/manual/index.html
- S19 https://github.com/Unity-Technologies/ml-agents/tree/release_23_tag/Project/Assets/ML-Agents/Examples/Walker (WalkerAgent.cs, Walker.unity, WalkerRagdoll.prefab, Walker.onnx; SharedAssets JointDriveController.cs, ProjectSettingsOverrides.cs; SentisPolicy.cs); https://docs.unity3d.com/Packages/com.unity.ml-agents@4.0/manual/Learning-Environment-Examples.html
- S20 [secondary] search result for Unity Issue Tracker "the articulation joint drive effect is not being applied … target velocity … less than 1" (page body not readable)
- S21 https://discussions.unity.com/t/wheel-colliders-are-sleeping-by-default-until-disable-enable/1658119
- S22 [secondary] https://discussions.unity.com/t/wheel-colliders-drop-through-the-ground-if-any-settings-on-the-rigidbody-are-changed-in-unity-6/952334
- S23 https://discussions.unity.com/t/simple-rigidbody-suspended-by-configurablejoint-jitters-visibly-and-does-not-sleep-in-unity-6/1724700
- S24 https://github.com/Unity-Technologies/ml-agents/issues/6310 ; /issues/6293
- S25 https://github.com/sergioabreu-g/active-ragdolls ; https://github.com/ashleve/ActiveRagdoll ; GitHub repository search API (queries: active ragdoll, unitree unity)
- S26 https://docs.unity3d.com/6000.3/Documentation/Manual/wizard-RagdollWizard.html
- S27 https://github.com/unitreerobotics/unitree_ros (README, LICENSE, h1_description, g1_description/g1_23dof_rev_1_0.urdf, go2 package.xml)
- S28 https://github.com/unitreerobotics/unitree_rl_gym (deploy/pre_train/, deploy/deploy_mujoco/configs/g1.yaml)
- S29 https://assetstore.unity.com/packages/essentials/starter-assets-thirdperson-updates-in-new-charactercontroller-pa-196526
- S30 https://assetstore.unity.com/packages/essentials/starter-assets-firstperson-updates-in-new-charactercontroller-pa-196525
- S31 https://assetstore.unity.com/packages/slug/267961
- S32 [secondary] web-search snippets of the Starter Assets listings
- S33 https://unity.com/legal/licenses/unity-companion-license
- S34 https://unity.com/blog/games/say-hello-to-the-new-starter-asset-packages
- S35 https://docs.unity3d.com/6000.3/Documentation/Manual/com.unity.inputsystem.html
- S36 https://docs.unity3d.com/6000.3/Documentation/Manual/com.unity.cinemachine.html
- S37 https://assetstore.unity.com/packages/3d/characters/robots/robot-kyle-urp-4696
