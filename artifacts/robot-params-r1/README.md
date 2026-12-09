# S3-B29 remainder: the template floor's physics material, catalogue physics materials, material variants and the friction ramp, in real Unity (r1)

Run on the Linux worker on 2026-10-19 (08:20 to 08:26 local time, under the worker lock) by the E2 lane, an AI agent session. The project is `ws-b/robot-params` at its last change to `UnityProjectV2`, commit `95766c0` (`ece12c9` is the feature; `95766c0` only recalibrated the friction test's thresholds; the commit above it,
`5b65488`, touches only `scripts/` and `tests/`), run by `scripts/unity_v2_suite.py --playmode` under `config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU). `UnityProjectV2` hashes to `f891826b5ec5...` in all three launches.
**The draft reference apartment is a draft** (door 1.0 m, catalogue `apartment_v1_draft`; the layout and the doors are not frozen before G1a, Fri 6 Nov).

**Every launch passed:** Build, EditMode 43 of 43 and PlayMode 16 of 16, `ProjectSettings` unchanged, E1's `verify_episode` with no hard failure and no problem (`episode_check.json`), on the draft reference apartment and on both development fixtures.

| | reference apartment | dev apartment | dev yard |
|---|---|---|---|
| Build, EditMode, PlayMode | passed, 43 of 43, 16 of 16 | the same | the same |
| Physics materials put on colliders (P2, P5) | 13, 14 | 5, 4 | 4, 6 |
| Placeholder boxes painted with a variant colour (P2, P5) | none (models) | 5, 4 | 3, none |
| `H.dyn_arrival`, `H.dyn_stuck`, `H.dyn_tipover` | 7.06 s, 0.06 s, 10.8 degrees | 6.44 s, 0.06 s, 10.2 degrees | 10.42 s (humanoid), 0.02 s, - |
| `H.static_penetration`, `H.support` | 1e-6 m, 0 m | 0 m, 0 m | 0 m, 0 m |
| `OB-LIGHT`, `OB-MOVE`, `OB-PROX`, `OB-ROBOT` | pass | pass | `OB-MOVE`, `OB-PROX`, `OB-ROBOT` pass |
| Friction ramp, wheel 1.0: furthest, at the end (of 1.9 m commanded) | 1.895, 1.887 m | 1.895, 1.887 m | 1.895, 1.887 m |
| Friction ramp, wheel 0.1: furthest, at the end | 0.965, 0.643 m | 1.017, 0.822 m | 0.997, 0.653 m |

`OB-SHADOW` was not evaluated (S3-B30). The floor and every wall, curb, ramp and the yard's ground carry the template's floor material (friction 0.8, bounce 0, both combined by the minimum), and an object's collider the catalogue's `physics_materials` entry its `physics.material` names
(`PhysicsMaterialTests`, `SavedScene_KeepsTheFloorAndObjectPhysicsMaterials`).

## The friction ramp (`*/jackal_drive.json`, `friction_ramp`)

`JackalDriveTests.Friction_OnTheTemplateFloor_DecidesWhetherA15DegreeRampIsClimbed` drives a 15 degree ramp that carries the floor material with a wheel friction of 1.0 and of 0.1 (the Jackal's wheels combine by the minimum, so the effective friction is the lesser of the wheel's and the floor's: 0.8 and 0.1).
With 1.0 the Jackal covers the whole commanded distance and holds it (1.895 m at the furthest, 1.887 m at the end, in all three launches); with 0.1 it climbs about one metre on its momentum and slides back (0.965 to 1.017 m furthest, 0.643 to 0.822 m at the end, 0.19 to 0.34 m of slide-back). The test's
thresholds were set from the first run: the test as first written (a guess: more than 2.0 m climbed with 1.0, less than 0.6 m with 0.1) failed on both, and the run that measured these numbers is kept out of this folder; the thresholds now say what the numbers show (a grip that ends beyond 1.7 m within 0.05 m of its furthest; a slip whose furthest is at least 0.5 m below the grip's, which slides back by more than 0.1 m and ends below 1.2 m). They were calibrated on these three launches, so this run is the test's calibration, not an independent check of it.

## What the floor's 0.8 did to the Jackal (`dev-apartment/jackal_vs_0_6_floor.json`)

Before this change the floors had no material, and Unity's default 0.6 capped every wheel friction at 0.6. The dev apartment's Jackal on the 0.8 floor against the five fresh launches of the follow-up PR on the 0.6 floor (`../jackal-solver-r2/`), the same spec and the same Jackal, 1,601 rows each:
the largest planar difference is **15.9 to 28.4 mm** and the largest yaw difference **2.0 to 3.7 degrees**, with the pre-roll at most 0.03 mm; the five launches on the 0.6 floor differ among themselves by up to 43.4 mm and 3.4 degrees (the Jackal's first-step randomness, S3-B25). The arrival from the telemetry is 6.60 s on the 0.8 floor and 6.60 to 6.64 s on the 0.6 floor, and E1's
`H.dyn_arrival` is 6.44 s against 6.44 to 6.48 s. **So the floor's friction moved the Jackal's path no more than a fresh launch does.** This is one launch on the 0.8 floor, so it says the change is inside the observed scatter, not that the scatter is the same; the plan's burn-in measures tau again at the floor's final value. (The reference apartment's 7.06 s and its 0.06 s and 10.8 degrees equal the numbers
of `../apartment-reference-r1/` at door 1.0 m, 7.06 s, 0.06 s and 11.2 degrees, within the same scatter.) The drive tests (`jackal_drive.json`): T4's numbers are identical to the follow-up PR's launch; T5's differ by at most 0.047 m and 0.01 degrees (the 20 degree ramp with the centre of mass at 0.60 m ends 0.047 m further up the ramp; the curb and the 0.15 m ramp by at most 0.001 m and 0.01 degrees).

## The kinematic robot is unaffected (`results.json`, `yard_humanoid_against_0_6_floor`)

The yard's humanoid telemetry (1,601 rows, `hum_0.csv`) on the new floor against the follow-up PR's yard run on the 0.6 floor (`../jackal-solver-r2/runs/final-yard/`): **every column is identical in every row except `metric_us`**, the wall-clock timing of a physics step (1,535 of 1,601 rows differ; it is emptied in the receipt's hashes).

## Not covered

The friction ramp is one measurement at one slope and two wheel values; the floor's 0.8 is a design judgment (05 D10b) re-checked at burn-in. No run on a spec that sets `params.base_offset_m` or `render.material_variant` other than `default` (those are EditMode-tested on the loaded spec: `HumanoidBaseOffset_IsTheSpecsAndMovesTheBodyNotTheHolder`,
`MaterialVariants_PaintTheObject_InTheTemplatesColourOfTheVariant`). A look at the rendered variants is S3-B30's. `mover_time_offsets_s` is S3-B35's.

Files: `results.json` (per launch: hashes, counts, E1's verdict and gate values, obligations, materials and variants applied, the friction ramp; the yard comparison), `reference/`, `dev-apartment/`, `dev-yard/` (`summary.json`, `build_receipt.json`, `build_phases.json`, `episode_check.json`, `replays.json`, `movers.json`, `jackal_drive.json`, `first_in_session/episode_receipt.json`), `dev-apartment/jackal_vs_0_6_floor.json`.
