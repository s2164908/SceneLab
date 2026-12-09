# S3-B33: the apartment's seeded-defect fixtures, clean controls, calibration fixtures and determinism replays on real Unity (r1)

Run on the Linux worker between **2026-10-19 17:43 and 2026-10-20 10:51 local time** (under the worker lock) by the E2 lane, an AI agent session: 42 run directories (23 judged in the table, 19 set aside and listed in the appendix), each one a Build, one EditMode pass and **three fresh PlayMode launches (seeds 11, 22, 33)**, on Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU (`config/runtime.lock.json`). The runs were made from successive commits of `ws-b/apartment-validation` (the code changes between them are in the PR text; every run's `summary.json` records its template hash and its spec file's hash, and `fixtures/v2/apartment_v1/revisions.json` ties each hash to a fixture revision). Humanoid runs have **A02 (Unity Starter Assets, Tier 2, bytes outside git) staged** (20 files, 11,271,681 bytes, tree sha256 `0fca9537...`, hash record checked); **no asset byte is in this directory**. The humanoid rows are labelled A02 throughout (DEC-40).

## What was run, and by what

The fixtures are E1's: `scenelab.verify_v2.defects` (S3-B13, the injector and the library of 05 section 9.2) bound to the **draft reference apartment** (`catalogue/apartment_v1/reference`, the baked catalogue `apartment_v1_draft`; nothing of it was changed) and to small **reference variants** where a defect needs something the reference does not have (documented diffs, below). `scripts/stage3_apartment_defects.py` writes `fixtures/v2/apartment_v1/defects/<task>/{seeded_root,control}.json`; the verdicts are E1's gates (`scenelab.verify_v2.verifier`, S3-B12) on each seed's first episode, with the suite summary (the named EditMode tests) and the Unity-side mirrors of five gates (`unity_gates.json`; **no disagreement between a Unity mirror and a Python gate on any run**); control bands are E1's `control_band` with the burn-in tolerance tau at **0** (it is set at the burn-in, not here), replays E1's `compare_replays` (the wall-clock column excluded, as E1's determinism hashes do). `scripts/stage3_apartment_validation.py` (`plan`, `run`, `table`) runs and tables them; `scripts/stage3_apartment_evidence.py` keeps the compact evidence (`runs/`). A run keeps its directory even when it fails; **the table judges the run of each fixture's CURRENT revision and every other run is in the set-aside appendix** with its fixture revision, the gates it failed and the documented cause (`revisions.json`). The held-out class run here (D12b, `validation-d12b-apt`) is **generated and NOT run**: held-out fixtures run once, at the end of the validation work, and are never used to tune.

## Results (`validation_apartment.json`; the table below is `results.md`)

A seeded root is **detected** when a gate named for its detecting metric (05 section 9.2, mapped in `scripts/stage3_apartment_defects.py`) fails on a seed; a control is **clean** when no HARD gate fails on the seed (a soft gate that fails is listed apart: the clean humanoid fails the soft DM4a gate, tolerance at the burn-in, DEC-42). A fixture's number of revisions is in the last column; a control that failed before it was fixed is in the appendix.

{{results}}

{{findings}}

## Determinism (`determinism.md`; the first divergent step and the largest deviation per column are in `validation_apartment.json`)

For every judged run and robot: whether the three fresh-launch replays are identical (E1's `compare_replays`), the first divergent step, the number of **distinct first-step states** over the three launches and the first row's `robot_z` per launch (a free data point for tau at the burn-in: DEC-39 read T4 as "within tau across fresh launches", the Jackal's first-step state being a finite set).

{{determinism}}

**Reading.** Bit-identical Jackal replays held in every other run, and the first-step state differed once in about 30 runs (the first `apt-d4-seeded` of revision 4: launch 1 started from `robot_z` 0.6 at step -100, launches 2 and 3 from 0.599993, and the difference was amplified by the collision at the closed door into a different tip-over; kept, not repeated). The two humanoid runs of the table (`var-humanoid`, `unity-d8-seeded`) differ between launches in ONE column at the first pre-roll row, `prop_max_pen_m` (9e-06 against 8e-06 m: a micrometre of a resting prop's contact depth); every other column, the toe cells included, is identical, and the earlier humanoid runs (the A02 build verification) were bit-identical.

## The reference variants (documented diffs of the draft reference: `fixtures/v2/apartment_v1/variants/<name>/{scene.json, goal.json, DIFF.json}`)

The draft reference is unchanged. A variant is the reference plus the operations of its `DIFF.json` (each with its reason), and is itself a clean root: the full v2 validation, pre-check included, runs when it is generated. Every fixture below depends on the draft layout and catalogue (their hashes freeze at W4 and G1c) and on the door width fixed at 1.0 m by DEC-40; regenerating after the freeze rewrites them (each manifest entry records the reference hashes it was bound to).

| variant | for | what it changes |
|---|---|---|
| `ramp15`, `ramp20` | D10b, D10a (and their controls) | a ramp on the Jackal's run in the living room (15 and 20 degrees), the goal at the slope's height (the first version had it at floor level: no path, kept in the appendix) |
| `cart_parks` | D6 | the cleaning cart waits beside the route and stops on it at 4 s (on the reference it drives clear of the route, so D6 did not manifest: the first D6 run, kept in the appendix) |
| `humanoid` | D9, D8 (A02) | `hum_0` replaces the Jackal on the same route at 2.0 m/s |
| `chair_route` | D5 | the armchair stands 0.292 m from the Jackal's straight run: outside the pre-check's 0.26 m corridor (a chair ON the route is not a valid root), inside the agent's 0.36 m radius |
| `store_route` | D4 | the Jackal's route runs through the hinged store door, which closes at 1 to 2 s; an opening between the store and the kitchen is the alternative route; the cleaning cart stays put. **Five revisions, the control is not clean (below)** |

## What else is in this PR (besides the fixtures, the runner and the table)

* **The suite** (`scripts/unity_v2_suite.py`): `--seeds 11,22,33` runs Build and EditMode once and one fresh PlayMode launch per seed, `--playmode-filter` runs one named test, the evidence of each launch is collected per seed (`first_in_session`, `unity_gates.json`, `injection.json`, `validation_feet/`), `spec_file_sha256` goes into every summary (the table uses it to tell a run of an earlier fixture version from a run of the current one).
* **The toe-column writer** (`HumanoidTelemetry.Fill`, `Animator.GetBoneTransform` `LeftToes` and `RightToes`; the manager's telemetry v2 contract change of 20 Oct, PR #84, added the nine columns and the soft gate `H.dyn_foot_skating`): the toe bones' world positions, the support surface under each toe and the Animator's `Speed` parameter, read in the runner's row, empty for the Jackal and for a humanoid without toe bones (the placeholder rig). **Verified on real Unity** (`toe_writer/`, 20 Oct 10:51: the yard suite, Build, EditMode 50 of 50 and PlayMode **20 of 20** including the new `Episode_ToeColumns_AreFilledExactlyForAHumanoidWithToeBones`, which asserts that the cells are filled exactly when a humanoid's avatar has toe bones and empty otherwise, with A02 staged (1,601 of 1,601 rows filled, 41 columns, `anim_speed` 1.2 on the walk) and without it (the placeholder: 0 rows filled)).
* **Validation-only hooks in the PlayMode test project** (`Tests/PlayMode/ValidationHooks.cs`, never in the runtime or the spec): the feet side file (the toe bones per step under the contract's future column names, from the runner's `OnStep`, the same instant and bones as the telemetry) and the Unity-side injections of faults the spec cannot express (`SCENELAB_INJECT=d8` and `d5:<object>`; the injection is written to `injection.json`).
* **The episode reading of DM4a** (`scripts/stage3_foot_skating.py`, already in main with the A02 PR) and its use here (`dm4a` per seed in the table; the registry gate next to it for D8).

## Not run, and why

D7, D1, D17, D2, D11, D12a are listed in the table with the reason for each, D7 with the plan's own FB11 rule quoted from the plan; the reserves (R01 to RR5, R02 to RR6) are untouched in every file. The capture-based rows (D3's LPI, D14, D16, CAL4's exposure window, D1, D17, D2) wait for the probe streams (S3-B30).

## Appendix: every set-aside run and the revisions of each fixture (`set_aside_runs.md`)

{{appendix}}

## Files

`validation_apartment.json` (the table: per run and seed the failing gates and values, the detection rows, the gate matrix, the control bands, the replays with their first-step states, `fixture_revisions`, `set_aside_runs`), `results.md`, `determinism.md`, `set_aside_runs.md`, `runs/judged/<run>/` and `runs/set_aside/<root>/<run>/` (compact evidence: `summary.json`, each seed's `episode_check.json`, `unity_gates.json` and `injection.json`; for judged runs seed 11's telemetry CSVs, `navtrace.jsonl` and feet side file; `runs/runs_index.json` has the sha256 of every seed's telemetry), `a02_hairpin/` (D7's premise: `a02_hairpin.json`, `a02_turns.json`), `blocked_clearance.json` (the nearest object to the t = 0 path of every judged run under the fixed DM3 rule), `d4_doorway_flip.json` (the Jackal's flip in the store_route control), `toe_writer/` (the writer's yard suite with and without A02, one humanoid telemetry file and `toe_cells.json`).
