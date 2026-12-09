# S3-B31: the named EditMode tests that gate, the C# half of the profile registry and the PlayMode gate mirrors, in real Unity (r1)

Run on the Linux worker on 2026-10-19 (12:11 to 12:18 local time, under the worker lock) by the E2 lane, an AI agent session. The project is `ws-b/named-tests` at its last change to `UnityProjectV2`, commit `78ae4ba` (main `947e9eb`, with #77 to #79, merged into it; the first Unity run, below, was at `5574821`), run by `scripts/unity_v2_suite.py --playmode` under `config/runtime.lock.json`
(Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU). `UnityProjectV2` hashes to `311f9836a6ec...` in all three launches. The reference apartment is a draft (door 1.0 m, catalogue `apartment_v1_draft`; nothing is frozen before G1a).

**Every launch passed:** Build, EditMode 50 of 50 (the 43 of #77 and the **7 new named tests**) and PlayMode 17 of 17 (the 16 of #77 and the **new mirror test**), `ProjectSettings` unchanged, E1's `verify_episode` with no hard failure and no problem, on the draft reference apartment and on both development fixtures (6 min 23 s for the three launches).

## The named EditMode tests (`NamedGateTests`; 05 §10.2)

Each takes its spec and catalogue from the job, asserts a rule rather than a fixture's value, and reads its threshold from the same `test_profile` registry entry as its Python gate (`TestProfiles`, generated from `scenelab.verify_v2.registry` by `scripts/unity_v2_profile_registry.py`, checked in CI). All seven passed in all three launches:

| Test | Rule (threshold from the registry) |
|---|---|
| `Catalogue_CoversEverythingTheSpecNames` | every object's asset, material variant and physics material, every robot's prefab, every motif member's asset and every yard tile exist in the catalogue |
| `NoMagentaMaterials_EveryRendererHasMaterialsWithASupportedShader` | every renderer in the built scene has materials with a supported, non-error shader |
| `RobotSpawns_DoNotPenetrateAnything_BeyondTheStaticPenetrationThreshold` | each robot's catalogue footprint at its spawn against every built object body and wall: depth at most `H.static_penetration` |
| `Support_EveryObjectRestsWithinTheSupportThreshold_OnWhatItSupportIsDeclaredToBe` | no `support` finding of the static gates on the built colliders (`H.support`) |
| `RobotPath_ExistsFromSpawnThroughTheWaypointsToTheGoal_AtT0` | each route leg is a complete path on the NavMesh of the robot's agent type |
| `SpecifiedLights_ArePresentAtTheirSpecPoses_WithinTheLightPoseThresholds` | the sun and every spec light exist at their spec pose within `H.dyn_light_pose` (position and `max_deg`) |
| `OneTransformAuthority_PerObjectAndRobot` | an object or robot has at most one of: keyframe playback, a `NavMeshAgent` with `updatePosition`, the humanoid driver, the Jackal articulation, a dynamic `Rigidbody` |

The avatar test (`HumanoidBindingTests`), the round trip (`SceneSpecV2DtoTests`) and the missing scripts (`SceneBuilderV2Tests.NoMissingScripts`) are the plan's other named tests and were already there. `StaticGates` now reads its overlap and support tolerances from the registry too, so the offline parity test against the Python pre-check (3,255 cases) guards the registry as well.

## The PlayMode gate mirrors (`Episode_UnityGateMirrors_ProduceAVerdictForEveryGateThatApplies`)

`GateMirrors` (pure C#) mirrors goal arrival, stuck, robot penetration (DM2a), foot penetration (DM4b, humanoid) and tip-over (DM5, Jackal) over the telemetry rows with the registry's thresholds; offline, `tests/unity_v2/test_gate_mirrors.py` requires its verdict, value and first time to equal Python's on five recorded Jackal launches and 160 synthetic tables. The PlayMode test computes them on the
session's **first episode** (the one written as `first_in_session`, which E1's gates read), requires four verdicts per robot, and writes `unity_gates.json`; `scripts/unity_v2_episode_check.py --unity-gates` compares them with the Python gates and lists the disagreements.

**With the mirrors and the Python gates on the same telemetry there is no disagreement in any of the three launches** (`results.json`, `unity_gates.disagreements` empty), in verdict, value and first time:

| | robot | arrival | stuck | robot penetration | tip-over or foot penetration |
|---|---|---|---|---|---|
| reference apartment | Jackal | 7.06 s | 0.06 s | 0.0 m | 10.54 degrees (threshold 45) |
| dev apartment | Jackal | 6.44 s | 0.06 s | 0.0 m | 10.60 degrees |
| dev yard | humanoid | 10.42 s | 0.02 s | 0.0 m | foot penetration 0.0168 m |

Every verdict is a pass, as E1's own gates say (`episode_check.json`: the same values; `H.static_penetration` 1e-6 m, 0.0 m and 0.0 m, `H.support` 0.0 m in all three).

## The first run, and the defect in the test it found (`first-run/`)

The first Unity run (10:43 to 10:50 the same day, project `5574821`) passed everything but listed **disagreements for the Jackal**: arrival 7.04 s (mirror) against 7.06 s (Python) and tip-over 11.43 against 10.15 degrees on the reference apartment, 6.44 against 6.46 s and 10.63 against 10.57 degrees on the dev apartment, none on the yard. All verdicts agreed. The cause was the test, not a gate: it simulated its own episode, a later run of the editor session, while E1 reads the first one, and the
Jackal's articulation drifts between runs of a session (millimetres, the S3-B25 finding), which moves a time by a step or two and a tilt by a degree; the yard's kinematic humanoid does not drift and showed none. The test now mirrors the first episode (`e4010ce`) and the rerun above is the evidence. `first-run/` keeps that run's `results.json` and its two Jackal `unity_gates.json`.

## Not covered

No negative control for the seven EditMode tests in real Unity: they ran on three specs that satisfy the rules (the shared static-gate logic behind the spawn and support tests has its negative controls offline, in the 3,255-case parity test, and `RobotSpawns` and `Support` reuse it); the lights, path, transform-authority and catalogue tests would need seeded defect specs through the suite to show them failing. The mirrors are diagnostic (05 §10.2: the Python gate decides). `H.editmode_tests` (named EditMode tests executed and passed), which `scripts/unity_v2_episode_check.py` used to assume true, now reads the suite's `summary.json` (`--suite-summary`): true only when the EditMode stage passed with every required test executed (50 of 50 here; `episode_check.json` says where it came from), and the required lists include the new tests; without the option the check still assumes true and says so. The capture-based gates stay S3-B30's.

Files: `results.json` (per launch: the suite record, E1's verdict, the mirror comparison), `reference/`, `dev-apartment/`, `dev-yard/` (`summary.json`, `build_receipt.json`, `build_phases.json`, `episode_check.json`, `unity_gates.json`, `replays.json`, `editmode.xml`, `playmode.xml`, `first_in_session/episode_receipt.json`), `first-run/`.
