# S3-B26 / S3-B33: A02 (Unity Starter Assets) as the humanoid's body in a build, its step offset, and the runs behind both (r1)

Run on the Linux worker between 2026-10-19 18:00 and 2026-10-20 07:27 local time (under the worker lock) by the E2 lane, an AI agent session. The project is `ws-a/a02-build` (`UnityProjectV2/`, main `11872b7`, #82, contained), run by `scripts/unity_v2_suite.py` and `scripts/unity_v2_playmode.py` under `config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU).
A02 is Tier 2 (bytes outside git): the operator's 20 files (11,271,681 bytes, tree sha256 `0fca9537...`) were staged into each disposable workspace against the hash record (checked in both directions, recorded in every `summary.json` under `staged`). **No asset byte is in this directory or in the repository: only numbers and names.**

## What changed

DEC-40 (19 Oct) made A02 the template humanoid for the apartment and yard families and said that a job stages it read-only with a hash record and that a placeholder is used only where the bytes cannot be present. Until now a build of a humanoid scene always made the placeholder capsule rig; A02 was measured (r_h 0.4004 m, T9 8.5 percent under the whole-walk minimum, 14.13 percent under the steady-steps definition the operator adopted on 20 Oct, DEC-42) only in the diagnostic assembly.

* **The suite stages the bytes** (`scripts/unity_v2_suite.py --stage SRC=Assets/SceneLabV2/Catalogue/A02 --stage-hashes HASHES.json`): the copy is checked against the record, one editor import pass imports it (so that the later launches do not rewrite metas mid-run), and the **spec pins the staged workspace's template hash** (`template_sha256`: a build with A02 and a build without it are different templates and say so). `tests/unity_v2/test_suite_staging.py` runs the staging against a fake Unity.
* **`HumanoidAvatarBuild`** (editor, `UnityProjectV2/Assets/SceneLabV2/Editor/Build/`) builds the humanoid as A02 when `Assets/SceneLabV2/Catalogue/A02` is staged: the skinned armature (found by the same rules as the radius measurement), scaled to the template's 1.8 m by its visible skinned bounds (scale 1.0216, 47,884 triangles), its own Humanoid Avatar, a locomotion controller (`Assets/SceneLabV2/Scenes/A02_locomotion.controller`, a blend tree Idle / Walk / Run on the `Speed` parameter at the package's own clips' thresholds, walk 2.0 m/s) made from the package's own tree, an owned material, the twelve limb capsules and the body mirror bound to its bones (`HumanoidAvatarBinding.Bind`), and a receiver for the clips' `OnFootstep` and `OnLand` events (`HumanoidAnimationEvents`). The P5 record says which body was built (`humanoid_body: "A02 (Unity Starter Assets)"`). Without the staged bytes the placeholder is built as before (CI's offline tests, a worker without the bytes).
* **Two determinism fixes the avatar needed** (found by the runs below): the Animator evaluates once per physics step (`AnimatorUpdateMode.Fixed`), and `EpisodeRunner` rebinds every robot's Animator and evaluates it once at zero time after the episode's first yield, so that two episodes of one editor session start from the clips' first frame (without it, two runs of a session differed by up to 4 mm in the avatar's pose).
* **The controller's step offset and the NavMesh agent's climb are 0.20 m** (were 0.30 m): see below.
* The humanoid driver logs the first twelve controller contacts of a run (`HUMANOID_HIT`: the collider's box, the contact point and normal, the controller's box): the diagnostic that found the step-offset problem; capped, so that it costs nothing in a campaign.

## The runs, in order (every one is kept, the failures too)

Yard = `fixtures/v2/scenes/street_yard_canonical.json` (in main), with A02 staged; apartment = the draft apartment's humanoid reference variant and its D9 task (in the S3-B33 branch, see `apartment_humanoid/humanoid_apartment_runs.json`).

| # | when (local) | what changed since the run before | result | directory |
|---|---|---|---|---|
| 1 | 19 Oct 18:00 | first run: A02 staged and built | Build and P0 pass (the staged hash matches after the import pass), EditMode 50 of 50, **PlayMode 12 of 17: five episode tests failed** (`Episode_WritesTelemetryV2_ForEveryRobot`, `Episode_ReplaysAreIdentical`, `Episode_MoversFollowTheirKeyframes`, `Episode_HingedMoversCarveWhereTheirLeafIs`, `Episode_LightsAttachedToARobotMoveWithIt`): the clips' `OnFootstep` events had no receiver and Unity logs that as an error, which fails any test; the humanoid episode itself was clean (arrival 10.42 s) | `yard/a02build-yard/` |
| 2 | 19 Oct 18:40 | the event receiver; the Animator in `Fixed` mode | 16 of 17: only **`Episode_ReplaysAreIdentical` failed**: two episodes of one session differ in the avatar's pose by up to 4 mm (yard and apartment) | `yard/a02build2-yard/`, `yard/a02build2-apt-humanoid/` |
| 3 | 19 Oct 22:03 | the `Fixed` mode alone | the same one failure: the update mode was not the cause | `yard/a02build3-yard/` |
| 4 | 20 Oct 01:12 | `Rebind` and an evaluation at zero time at the episode's start | **17 of 17**: replays identical with A02 in an episode | `yard/a02build4-yard/` |
| 5 | 20 Oct 04:15 | step offset 0.25 m (first correction, below) | 18 of 18 (`Placeholder_ClimbsA3cmThresholdAndA5cmCurb_WithoutAContactOrADetour` added; the doorway test now asserts that the controller reports no contact) | `yard/a02build5-yard/` |
| 6 | 20 Oct 07:20 | **step offset 0.20 m**; a thresholded door under a 2.1 m lintel, a 3 cm threshold, a 5 cm curb and a 15 degree ramp walked | **19 of 19**; EditMode 50 of 50 (`Placeholder_PassesAThresholdedDoorUnderA2p1mLintel_WithoutAContact` added, and the curb test extended by the ramp: `Placeholder_ClimbsAThresholdACurbAndARamp_WithoutAContactOrADetour`) | `yard/a02build6-yard/` |

## The step offset (why 0.30 m became 0.20 m, and the first correction that was not enough)

The first humanoid validation runs on the draft apartment (clean reference, A02 and the placeholder alike) failed `H.dyn_robot_penetration` (DM2a counts any touch of the controller; the placeholder rig failed it the same way at 0.30 m: `apartment_humanoid/placeholder_rig_check.json`): `contact_count` was 1 for 11 steps at every door, first at t = 1.06 s, and the walking speed dropped from 2.0 to 1.1 m/s. The contact log named the **door's lintel** (`wall:1`, the 2.1 m door's underside at 2.10 m). The cause is the controller's step-up probe: it lifts the capsule by the step offset, so its top reaches the root's height + 1.80 m + the 0.02 m skin + the step offset. The root rests at 0.02 m on the floor and 0.05 m on the draft apartment's 3 cm threshold, so at 0.30 m the probe reached **2.14 m (2.17 m on the threshold)**, above the lintel.

* **0.25 m was the first correction and was not enough**: my arithmetic left out the 3 cm threshold's lift. The probe stood at 2.12 m on the threshold, still above the lintel: the clean humanoid still failed at 7 steps, only on the threshold (`apartment_humanoid/humanoid_apartment_runs.json`, `val-hum3`). **The attempt is kept as a result** (yard run 5 passed with 0.25 m because no test yet put a thresholded door under a 2.1 m lintel; the test that does was added with 0.20 m).
* **0.20 m**: the probe tops out at **2.04 m on the bare floor and 2.07 m on the threshold, 3 cm under the lintel in the tighter case**. A 3 cm threshold and a 5 cm curb are still climbed and a 15 degree ramp is walked without a contact or a detour (`HumanoidPlaceholderTests`, run 6); the agent's climb in `NavMeshAreas.asset` is equal to the controller's (`HumanoidBindingTests`); **the door's height and width are untouched** (DEC-40); `tests/unity_v2/test_humanoid_clearance.py` checks offline that every door of every committed scene has its lintel at least 3 cm above the probe's top.

## The final verification (run 6, 20 Oct 07:17 to 07:27, one job)

| | result |
|---|---|
| yard suite with A02 staged (`yard/a02build6-yard/`) | Build, EditMode 50 of 50, PlayMode 19 of 19 |
| A02's radius, after the change (`radius_skating/step_offset_020/a02_turns.json`) | **r_h 0.4004 m** on the straight, 45 and 90 degree routes: unchanged (also unchanged at 0.25 m, `step_offset_025/`) |
| A02's foot skating, after the change (`radius_skating/step_offset_020/foot_skating.json`) | `Walk_N` **14.13 percent under DM4a's adopted definition** (steady steps, DEC-42: 40 of 283 steady steps) and **8.48 percent under the whole-walk minimum** (24 of 283; the reading T9 was first accepted under), `Run_N` 37.89 percent: all unchanged by the step offset |
| the clean humanoid on the apartment (`apartment_humanoid/`, `val-hum4`) | **no failing gate on 3 of 3 seeds** (robot penetration 0.0 m, foot penetration −0.0086 m, `H.foot_floor_contact` 0.019527 m against its 0.02 m threshold: the same 0.47 mm margin as before the change); the three fresh-launch replays are **bit-identical** (first divergent step none, 1,601 rows); the Unity mirrors agree with the Python gates |
| D9 (feet sunk 5 cm) on A02 (`val-hum4`) | detected on 3 of 3 seeds: `H.dyn_foot_penetration` 0.0305 m and `H.foot_floor_contact` 0.0295 m |

## Not covered

* The build's **navigation radius is still the placeholder's 0.45 m** (`humanoid_navigation_radius_m` in P5), not A02's measured 0.4004 m: the final radius is decided at G1b; this PR changes the body, not the plan's rule.
* One clip set (the package's `Idle`, `Walk_N`, `Run_N`), forward walking; the blend between them is the package's tree. A02's skating is a straight-walk measurement (T9); in an episode with turns the same ratio is not measured here (S3-B33 reads it with the toe-bone side file, DM4a in the adopted definition).
* The yard runs 1 to 6 are on the yard canonical fixture and the apartment runs on the draft apartment's humanoid variant; neither family's final layout is frozen (W4, G1c).
* The `H.foot_floor_contact` margin on A02 (0.47 mm) is thin: the avatar's standing sole is 2.0 cm above the floor, the gate's threshold 2.0 cm (report only; the gate is E1's and unchanged).

## Files

`yard/<run>/summary.json` and `playmode.xml` of each run (run 6 also `replays.json`, `unity_gates.json`, `humanoid_placeholder.json`), `radius_skating/step_offset_025/` and `step_offset_020/` (the radius test's `a02_turns.json`, the skating summary and the per-step toe traces, `summary.json` with the staging record; `foot_skating.json` is `scripts/stage3_foot_skating.py` on the traces, with the adopted reading under `adopted`), `radius_skating/dm4a_adopted_reading.json` (every trace of `artifacts/humanoid-a02-skating-r1/` under DM4a's adopted definition, the whole-walk minimum next to it), `apartment_humanoid/humanoid_apartment_runs.json` (the eight humanoid runs of the apartment: step offset per run, failing gates and values per seed, replays) and `apartment_humanoid/placeholder_rig_check.json` (E1's episode check of the placeholder rig on the same variant at 0.30 m).
