# S3-B28: the apartment catalogue bake and the draft reference apartment, at the merged head (r1)

Run on the Linux worker on 2026-10-18 (22:43 to 22:52 local time, under the worker lock; the dev apartment's PlayMode rerun after it) by the E2 lane, an AI agent session. The code is commit `3904377` on `ws-b/catalogue-bake`: main `309d8b5` (the follow-up PR #71 merged) plus the
catalogue bake, run by `scripts/unity_v2_suite.py --playmode` under `config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU). `UnityProjectV2` hashes to `f4229d7fca46a108d3d8543f5125f535cb0c680ebbe5c0a8fa4714316b9f45e8` in every launch.
**Everything here is a draft:** door sizes, the layout and the catalogue (`catalogue_id` `apartment_v1_draft`) are not frozen (the operator decides the doors at G1a, Fri 6 Nov; the catalogue freezes at W4).

## The reference apartment at two door widths (`door_1p0/`, `door_1p3/`, `results.json`)

`catalogue/apartment_v1/reference/{scene,goal}.json` (door 1.0 m, the committed draft) and the same layout with every door 1.3 m (the plan rule's value for the CC0 avatar: `defs.door.width_m` changed to 1.3, the catalogue rebuilt from the committed probe,
`scripts/stage3_apartment_reference.py` run on it, as the offline test `test_the_door_width_is_one_parameter_of_the_reference_apartment` does), each built and run for its episode (Build, EditMode, PlayMode):

| | door 1.0 m | door 1.3 m |
|---|---|---|
| Catalogue sha256 | `c0ec94ccf390...` | `92d86295cb0b...` (only `door_leaf` differs) |
| Spec sha256 (layout hash) | `df19574dd3d0...` | `85bd41ca0bd4...` |
| Build, EditMode, PlayMode | passed, 36 of 36, 14 of 14 | passed, 36 of 36, 14 of 14 |
| Models and owned shapes placed | 24 (13 static, 11 movers or props) and 3 | the same |
| Render bounds against collision box | worst size difference 0.4 mm, centres equal, no placeholder (27 objects) | the same |
| E1 `verify_episode` | **no hard failure**, valid | **no hard failure**, valid |
| `H.dyn_arrival` (Jackal) | 7.06 s | 7.06 s |
| `H.dyn_stuck`, `H.dyn_tipover` | 0.06 s, 11.2 degrees (threshold 45) | 0.06 s, 10.6 degrees |
| `H.static_penetration`, `H.support` | 0 m, 0 m | 1e-6 m, 0 m |
| `OB-LIGHT`, `OB-MOVE`, `OB-PROX`, `OB-ROBOT` | pass | pass |
| Motif members against Python | 13 of 13, worst error 0 m and 0 degrees | the same |

The capture-based gates (`H.exposure_window`, `H.dyn_shadow_presence`, `H.dyn_shadow_ghost`, `OB-SHADOW`) were not evaluated: they need S3-B30's probe streams and canonical frames.

**Motif hashes** (`scripts/stage3_motif_check.py`; sha256 of the canonical JSON of each motif's members, positions rounded to 1e-6 m, the same at both widths because no motif depends on a door): Row `kitchen_chairs` (2 members) `a70f69a19a5b...`, AgainstWall `kitchen_units` (5) `b461bef1ad7f...`,
AgainstWall `living_shelves` (2) `18549c683410...`, TileGrid `store_boxes` (4) `c1fcad952e90...`; all members `fc54c88b90ff...`. Full values in `results.json`. In the Unity build each member is where Python puts it (`motifs.json`, `parity`).

**Dev fixtures (regression).** `dev-yard-r2/`: the yard canonical fixture with its development catalogue builds and runs as before (Build, EditMode 36 of 36, PlayMode 14 of 14). `dev-apartment-r2/`: Build and EditMode (36 of 36) passed, but the PlayMode launch died after 7 s in the editor's build backend (`Request cancelled while reading the binlog`, `Cannot access a closed pipe`, no results: the second occurrence of that flake after the headlamp apartment's in `../jackal-solver-r2/`, on a launch whose project passes elsewhere); a rerun was queued behind the pilot and its result goes on the PR, not here. The development catalogues have no sidecar, so no model is placed on them (the sidecar applies only to the catalogue whose `catalogue_id` it names).

## What the bake did (the probe, `catalogue/apartment_v1/bake_report.json`)

`scripts/unity_v2_catalogue_bake.py` ran twice. **First run (`catalogue-bake-r1`, discarded):** the probe showed the Kenney models at ten times their native size (their file unit scale was ignored, so a fixed import scale of 2.0 gave a 16.8 m table) and the Poly Haven models lying on their backs (the importer leaves a
rotation on such a root, and the measurement and the builder both reset it; keeping it turned them upright). Fixes: the import scale is now the one that brings each model's height to its target's (0.2 for the Kenney models, which is 2.0 on their native sizes), and the model's root rotation and scale are kept. **Second run (`catalogue-bake-r2`):** all 38 models within 2% of their target
size on all three axes, upright, bottom-centre offsets measured (`catalogue/apartment_v1/probe.json`); the catalogue, the sidecar and the report are built from it and `scripts/stage3_catalogue_bake.py check` and the EditMode test `CatalogueBakeTests.BakedModels_MeasureAsTheSidecarSays_WithABottomCentrePivot` agree with them. A first reference build then failed at P0 (the template hash moved) because the sidecar had no `.meta`
and Unity made one with a random guid; the bake now writes it and an offline test requires a `.meta` for every file under `Assets`.

## Door-dependent parts (everything that changes with `defs.door.width_m`)

The three doorways `door_living`, `door_store` and `door_kitchen` (`width_m`) and the threshold `thr_living` (`width_m`) in the reference scene; the catalogue's `door_leaf` asset (`size_m.x` = door width minus 0.10 m, `hinge_offset_x_m` = minus half of that), so the catalogue hash; the layout hash (`spec_sha256`) and `template_ref.catalogue_sha256`; the reference routes pass `door_living` (the Jackal) and `door_store` (the cart) at fixed centres, so a wider door does not move them.
`tests/test_stage3_catalogue_bake.py` shows nothing else in the scene changes (it diffs the specs at 1.0 m and 1.3 m).

Files: `results.json` (per run: hashes, counts, E1 verdict, gates, obligations, motif hashes and parity), `door_1p0/` and `door_1p3/` (`summary.json`, `build_receipt.json`, `build_phases.json`, `hierarchy.json`, `episode_check.json`, `motifs.json`, `replays.json`, `movers.json`, `first_in_session/episode_receipt.json`), `dev-*-r2/summary.json`.
