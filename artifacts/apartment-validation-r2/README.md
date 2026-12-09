# S3-B33: the apartment validation at the Jackal's NavMesh radius of 0.455 m (r2, DEC-46)

Run on the Linux worker between **2026-10-21 23:17 and 2026-10-22 01:03 local time** (under the worker lock) by the manager session, an AI agent, after the operator's DEC-46 (21 Oct): the Jackal's NavMesh radius is 0.455 m instead of 0.36 m, and D4's clean control routes through the closing door's swing. Every run is a Build, one EditMode pass and three fresh PlayMode launches (seeds 11, 22, 33) on Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU, as in r1. The machinery, the fixtures' origin and the verdict rules are r1's (`artifacts/apartment-validation-r1/README.md`, "What was run, and by what"); **r1 is the 0.36 m evidence and stays as it was**. The radius is a template change, not a fixture change, so the revision registry does not tell the two apart: every run here carries its template hash in `summary.json` (below).

## Results (`validation_apartment.json`; `results.md`)

**Every defect the registry gates detect is detected on 3 of 3 seeds with a clean control clean on 3 of 3 seeds**: CAL1 to CAL3, D3, D4, D5, D6, D9, D10a, D10b, D14, D15, and D8 by DM4a (separated from its control on 3 of 3 seeds). No gate gives a false positive on a clean control (`gate_matrix`). **D4 is validated for the first time** (r1 left its control unclean after six revisions). **D3 and D14 are validated by LPI** (`H.dyn_light_pose`, the sun's displacement from its GoalSpec pose): r1 had listed LPI as capture-based and left the two rows "not evaluated" although the gate failed on 3 of 3 seeds of each; LPI is a transform check on the logged light poses (05 §11.2, §9.7), so `scripts/stage3_apartment_defects.py` now maps it to its registry gate. Still open: D16 (DM1a) and CAL4 (the exposure window) need the capture, which is in `main` since PR #102, and D16 also needs a GoalSpec whose OB-SHADOW names the cart (DM1a's required casters are the robots and the OB-SHADOW subjects, and the reference names only `jackal_0`); CAL4 needs the canonical EXR and the label masks, not built yet. D1 and D17 are not built, D7's premise is not met on A02, and the held-out D12b is generated and not run, all as in r1.

| Change at 0.455 m | What the runs showed | Fixture revision |
|---|---|---|
| Reference apartment | DVC-valid on 3 of 3 seeds through its 1.0 m hall-living door (the feasibility run `val-r455`, 21 Oct 23:08, and `ref` here) | unchanged |
| D4, `store_route` and `apt-d4-seeded` | Revision 7 (the door's leaf opens into the store, the goal inside its swing) had no route at t = 0: a 1.0 m doorway leaves 0.09 m of corridor and a leaf hinged at its jamb carves about 0.07 m of it. Revision 8 (store door and store-kitchen doorway 1.2 m, the westmost kitchen cabinet left out) planned at t = 0 but its detour was cut at the 1.0 m living-kitchen doorway (found by two closed-door diagnostics, `diag-r8`, not fixtures). Revision 9 (that doorway 1.2 m too): **the control is clean on 3 of 3 seeds (arrival 18.8 s through the kitchen, OB-MOVE holds) and the seeded root is detected on 3 of 3** | 9 and 9 |
| D6, `cart_parks` and `apt-d6-seeded` | Revision 1's control (clean at 0.36 m) flipped on 3 of 3 seeds: with the cart parked at (4.7, 1.8) no route around it remained, and the robot turned in place just past the 3 cm living-room threshold. Revision 2 (parked at (4.7, 2.2)) had a route south of the cart, but the cart's carve settled at 3.0 to 3.5 s while the Jackal was on the threshold and the replan flipped it there. Revision 3 (the cart parks at 1 to 2 s): **the control is clean on 3 of 3 seeds (arrival 12.0 s, OB-MOVE holds) and the seeded root is detected on 3 of 3** | 3 and 4 |

**Findings for the operator** (in `docs/stage3/HANDOFF.md` §6 item 9 and the S3-B25 and S3-B33 ledger rows):

1. **A 1.0 m doorway is not a reliable passage for the Jackal at 0.455 m.** The bake leaves about two 0.025 m voxels of corridor, and whether a doorway stays open depends on where its jambs fall on the voxel grid: in the same flat the 1.0 m hall-living doorway stays open and the 1.0 m living-kitchen doorway is cut. A doorway with a hinged leaf closes outright. The reference's door width (1.0 m) is the operator's decision at G1a with S3-B28; the manager recommends 1.2 m on every doorway a Jackal route uses (1.1 m at the least).
2. **The Jackal flips when a replan turns it in place on the 3 cm threshold**, now on 3 of 3 seeds in two separate D6 revisions (r1 saw the threshold tilt it once in five). The fixtures avoid the coincidence (D6 revision 3 moves the cart's timing, not the threshold), but the weakness is the Jackal's and stays open in S3-B25.

## Determinism (`determinism.md`)

20 of the 23 run-robots give identical replays over their three fresh launches (one first-step state); 3 (`apt-d9-seeded`, `var-chair_route`, `var-humanoid`) take one of two first-step states and differ from step 0, the launch-to-launch spread already recorded in r1 and S3-B25 (DEC-39's tolerance tau is set at the burn-in).

## What each judged run ran on

| Runs | Template (sha256, first 8) | Notes |
|---|---|---|
| 18 Jackal runs (`ref`, the calibration fixtures, D3, D4, D5, D10a, D10b, D14, D15, D16 and their controls) | `2cc14b01` | the v2 template at the 0.455 m radius (commit `7f2e6ff` onwards); runs `val-r7` (commit `afedfd6`) and `val-r9` (D4 pair, `cb88353`) |
| D6 pair (`var-cart_parks`, `apt-d6-seeded`) | `647e62bf` | the same template with S3-B30's capture merged from `main` (`606ac67`); the suite staged the capture profile, so these two runs also recorded the canonical frames and probes (the capture leaves telemetry untouched) |
| 3 humanoid runs (`var-humanoid`, `apt-d9-seeded`, `unity-d8-seeded`) | `873563b0`, `91b55c00`, `b251cca2` | A02 staged into the template (DEC-40), so each run's template hash includes the imported avatar |

## Set aside (`set_aside_runs.md`)

Seven runs of older fixture revisions, each with the gates it failed per seed and the cause written in `fixtures/v2/apartment_v1/revisions.json`: D4's pair at revisions 7 and 8, D6's pair at revisions 1 and 2 (the seeded root at revision 3 was not run: the job was stopped before it once revision 4 existed). Their episode checks use the spec of their own revision (taken from the commit the registry names), so their failing gates are the verdict of the scene that ran.

## Not in this artifact

The feasibility runs (`val-r455`: the reference and D4's revision 6 at 0.455 m, 21 Oct) and the closed-door diagnostics (`diag-r8`) are described above and in the registry, not copied. The 0.36 m runs are r1's.

## Files

`validation_apartment.json` (the table), `results.md`, `determinism.md`, `set_aside_runs.md`, and `runs/judged/<run>/` and `runs/set_aside/<root>/<run>/` (compact evidence as in r1: `summary.json`, each seed's `episode_check.json`, `unity_gates.json` and `injection.json`; for judged runs seed 11's telemetry CSVs, `navtrace.jsonl` and feet side file; `runs/runs_index.json` has the sha256 of every seed's telemetry). Reproduce the table from the run directories with `scripts/stage3_apartment_validation.py table` (the roots in the order `val-r7`, `val-r9`, `val-d6b`, `val-r8`, `val-d6`) and the copy with `scripts/stage3_apartment_evidence.py`.
