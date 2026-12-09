# S3-B26 (T9): the radius of Unity Starter Assets (A02) on straight and turning routes, measured on the operator's files (r1)

Run on the Linux worker on 2026-10-19 (08:29 to 08:31 local time, under the worker lock) by the E2 lane, an AI agent session. The code is commit `f93d928` on `ws-a/a02-measurement` (main `8fd99b0` plus the A02 test's last two fixes), run by
`scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A02TurnTests --stage <package>=Assets/SceneLabV2/Catalogue/A02 --stage-hashes <record>` under `config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU).
**This is the first measurement of A02.** The package is the operator's extraction of Unity Starter Assets, ThirdPerson (Tier 2: its bytes stay outside git, in `/data/scenelab-assets/admitted/unity-starter-assets-thirdperson/`, and only numbers and names are recorded here). T8 (the operator's licence and admission record, DEC-39) and T9's foot-skating ratio are not part of it.

**Staged, and checked against the operator's hash record in both directions:** 20 files, 11,271,681 bytes, tree sha256 `0fca9537026286dc1311d9340bd55223a4495b3d1d36526ecfab4b8c2cccfcad` (`summary.json`, `staged`).

## What was found and used (`a02_turns.json`, `notes`)

| | |
|---|---|
| Model | `Models/Armature.fbx`: the only model with a skinned mesh renderer among the package's models (`skinned_models` lists it alone; the animation FBXs gave none), **47,884 triangles**, its `.meta` makes it a Humanoid with its own Avatar (`avatar_is_human` true, `importer_animation_type` Human; the test changed no importer setting) |
| Controller | `StarterAssetsThirdPerson`, two blend trees on `Speed`: the state **'Idle Walk Run Blend'** (Idle 0, `Walk_N` 2.0, `Run_N` 6.0) and the state 'JumpLand' (`JumpLand` 0, `Walk_N_Land` 2.0, `Run_N_Land` 6.0); both are recorded (`blend_trees`), the locomotion one is used (`locomotion_state`) and the landing tree's walk-like clip is excluded |
| Walk clip | `Walk_N` (`Locomotion--Walk_N`), 0.9667 s, two `OnFootstep` events (0.308 s and 0.771 s) |
| Drive speed | **2.0 m/s**, the blend tree's threshold of the walk clip (A03's is 1.2 m/s) |
| Scale | the figure is scaled to the template's 1.8 m by its visible skinned mesh bounds |

## Result (`a02_turns.json`, `runs`; `worst_r_h_m` 0.4004)

| Route | arrived, steps | lateral envelope (straight part, turning part) | **r_h** = envelope + 0.05 m | reach range | clip played (normalised time at the end) | `OnFootstep` events received |
|---|---|---|---|---|---|---|
| straight | yes, 309 | 0.3504 m, - | **0.4004 m** | 0.2806 to 0.3504 m | 6.41 loops | 13 |
| 45 degrees | yes, 311 | 0.3504 m, 0.3194 m | **0.4004 m** | 0.2806 to 0.3504 m | 6.46 | 13 |
| 90 degrees | yes, 306 | 0.3504 m, 0.3504 m | **0.4004 m** | 0.2806 to 0.3504 m | 6.35 | 13 |

**r_h is 0.4004 m**, turns adding nothing (as on A03, the driver turns the body rigidly and the clip has no turn component). That is below the template's placeholder 0.45 m and the plan's 0.50 m trigger (05 §4.2), so the door rule `max(1.0, 2 r_h + 0.10)` gives **1.0 m** (2 r_h + 0.10 = 0.90 m; the 1.0 m floor decides),
against 1.23 to 1.29 m for the CC0 fallback A03 (r_h 0.566 to 0.594 m, `../humanoid-a03-turns-r4/`). Nothing was changed or asserted from this number by this run; the operator then decided (19 Oct, DEC-40) that A02 is the template humanoid, so the doors stay at the 1.0 m floor with no layout change.

## What the first attempt found (`first-attempt-failed/`)

The first run (08:27, at `6cbd037`) failed: the walk clip's `OnFootstep` animation events have no receiver on a model that only has an `Animator`, and Unity logs that as an error, which fails a PlayMode test (`Unhandled log message: ... AnimationEvent 'OnFootstep' on animation 'Walk_N' has no receiver!`). It had measured the straight route (envelope 0.3504 m, r_h 0.4004 m, the same as here: `a02_turns_partial.json`). The test now puts a small receiver on the model (`AnimationEventSink`: `OnFootstep` and `OnLand`, counting them; any other event name is still an error),
and records the clip's events in the notes and how many fired in each run. The blend-tree selection (the locomotion state, not the landing tree) was fixed in `6cbd037`, which both runs have; the first attempt ran at `6cbd037` and this run at `f93d928`.

## Not covered

One clip (`Walk_N`), forward walking only: the run clips (`Run_N`, `Run_S`) and the landing and jump clips are not measured, and the envelope is the lateral reach of the forearm and hand capsules of the procedural driver at 2.0 m/s, as for A03. T9's foot-skating ratio on A02 is not measured (a later item). The figure's height is the template's 1.8 m by construction, so the radius is at that height only. The result stands on one launch.

Files: `summary.json` (the suite record: the assembly, the staged tree, the template hash `3ba02102...`), `a02_turns.json` (the test's report), `first-attempt-failed/{summary.json,a02_turns_partial.json}`.
