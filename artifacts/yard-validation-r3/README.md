# S3-B34: the reference yard's validation, completed (r3)

**Why r3 and not r2 extended.** r2 (`artifacts/yard-validation-r2/`) is the perturbed re-validation of the yard's first fixture
set: it was pushed for G1c on its own and stays as it was. r3 adds the rest of S3-B34:

* D16;
* the reserves the yard can host;
* R13's humanoid task.

Its table is built from both run roots (`yard-val-r3` for the new fixtures, then `yard-val-r2`), so `validation_yard.json` here is
the whole yard table. Every r2 row is the same runs, read again.

**What was run.** The E2 lane (an AI agent) ran this on the Linux worker on 2026-10-22 between **19:35 and 22:56** local time:

* Units `s3-yard-complete-r1` to `-r4`, job script `~/.local/state/scenelab/lane-notes/e2-jobs/s3-yard-complete-r1.sh`, under the
  worker lock. One run per lock hold, yielding first; the runs interleaved with the operator's soak rehearsal, about 16 minutes a chunk.
* The detached run worktree `~/Dev/projects/SceneLab-runs/reval-run`, checked out at each launch's commit: `8d377c7` (RR6), `f9e9eb5`
  (the humanoid, RR7, D16), `0e43fc7` (RR1 revision 1) and `c7e79aa` (RR1 revision 2), all on branch `claude/yard-completion`.
* The whole EpisodeInputsV2, as in r2: DVC seeds 11, 22 and 33, with the same draws.
* Unity 6000.3.25f1, Vulkan, RTX 3060 Laptop.
* Templates: the Jackal runs are on `d44bac3d`, r2's template. Each humanoid run has its own hash, because A02 is staged into it.

Every fixture decision below is the manager's, of 22 Oct. Each one is recorded in the fixture scripts' docstrings and in each
variant's `why` (`scripts/stage3_yard_variants.py`, `scripts/stage3_yard_defects.py`).

## Results (`validation_yard.json`, `results.md`, `comparison.md`)

| Row | Fixture | Result |
|---|---|---|
| D3, D14, D10a, D10b | r2's runs | recall 3 of 3 seeds, controls clean 3 of 3 (unchanged; `comparison.md`) |
| D2 | r2's runs | not evaluated (DM1a soft): seeded 0.0 on 3 of 3, control 0.898 to 0.908 |
| **D16** | `pedshade` | **not evaluated (DM1a soft): seeded 0.0 on 3 of 3, control 0.905 to 0.957**; control clean 3 of 3 |
| **RR1** (D4's mechanism) | `gate`, revision 2 | **recall 3 of 3 seeds, control clean 3 of 3** (arrival 27.54 to 27.76 s) |
| **RR6** (D10b's mechanism) | `ramp10` | **premise not met**: recall 0 of 3, control clean 3 of 3; counted in no gate's recall |
| **RR7** (D2's mechanism) | `humanoid` | **blocked, not validated**: seeded DM1a 0.0 on 3 of 3, control 0.60 to 0.72; the control fails the feet gates |
| **RR2** (D11's mechanism) | `lamppost` | generated, **held out**, not run |
| **D6 / R13, RR3** (D6's mechanism) | - | **not built: blocked** (the humanoid host) |
| D12a | - | held out, not run |

The table's wording for D2 and D16 ("needs the probe streams (S3-B30)") predates PR #102. What those rows actually wait for is
DM1a's promotion. The gate matrix (`gate_matrix`) counts no false positive on any clean control, and leaves out RR6 (premise not met),
RR7 (blocked) and the not-evaluated rows.

**The reserves, with the plan's text** (05 §9.5), so each binding can be checked. E1's library has no reserve ids, so each
reserve rides on the library entry whose mechanism it is. Its task id names it (`yard-rrN`), and its row carries `reserve`.

* **RR1**, plan: "gate closes at t = 10 s (O, Jackal; LINT-geom)".
  * Bound to D4 (`/objects/{door}/nav/role`, obstacle_static against obstacle_carving).
  * The variant `gate` puts a fence line across leg 2 with a 3 m gate and a 1.35 m gap beside it.
* **RR2**, plan: "unbaked lamp post near a turn vertex (O, Jackal; LINT-geom)".
  * Bound to D11 (`nav.role` ignored against obstacle_static), so it is held out with D11's class (`validation-rr2-yard`).
  * The variant `lamppost` places the post with the plan's D11 numbers.
* **RR3**, plan: "cart enters from the side at t = 10 s (O, humanoid; LINT-geom)".
  * It would be bound to D6, with the wheeled bin as the cart. Not built: blocked.
* **RR4**, plan: "= D14, sun attached to a cart (O, Jackal; LINT-spec)": validated as `yard-d14` (r2, on `pedturn`).
* **RR5**, plan: "humanoid in the run-blend speed range past furniture at r_h + 0.05 m (I, humanoid; LINT-spec)": indoor, not the yard's.
* **RR6**, plan: "wheel friction 0.1 on a 10° ramp, tan 10° = 0.18 (O, Jackal; EMERGENT)".
  * Bound to D10b (`params.wheel_friction` 0.1 against 1.0) on the variant `ramp10`.
* **RR7**, plan: "= D2 with the humanoid (O, humanoid; LINT-geom)".
  * Bound to D2 (`/lighting/urp/shadow_distance_m` 8 m against 25 m) on the variant `humanoid`.

**The yard's "cart" is the wheeled bin.** The yard catalogue has no cart. The manager chose a kinematic `dumpster` (1.1 × 1.48 m)
as the cart for D6/R13 and RR3, so that the catalogue stays unchanged. Neither row was built, because its humanoid host is blocked
(below).

### D16 (`pedshade`)

05 §9.2 says: "the cart starts in shade, so the missing shadow is invisible at t = 0", and it crosses the sunlit route at t ≈ 8 to
12 s. The reference's pedestrian crosses at 1 to 5 s, so the variant re-times it. Its GoalSpec's OB-SHADOW names `jackal_0` and
`pedestrian_01`; the reference's GoalSpec is unchanged. Seeded: `cast_shadows` off. Control: on.

The shade spot and the path were fixed from the sun geometry before any run:

* **The sun.** Azimuth 135 is the bearing towards the sun, clockwise from +z (the template's `Euler(elevation, azimuth + 180, 0)`).
  So the light falls towards (-0.707, +0.707), and shadows run 1.19 m per metre of height.
* **The start, in shade.** The pedestrian waits at (12.8, 5.75), in `house_east`'s shade by the catalogue boxes:
  * the ground under it is shaded at 0.69 m up the building's north face;
  * its head at 2.49 m;
  * the tip of its own shadow, both by the building and by `car_suv`.
* **The walk.** It sets off at 3.9 s and walks at 1.4 m/s, clearing `car_suv` by 0.25 m, `light_east`'s pole by 0.12 m and
  `curb_east` by 0.18 m.
* **On the route at t = 10 s,** at (10.6, 14) next to waypoint 2. It is in sun from z ≈ 8.6 on, and in `yard_fixed`'s view
  10.6 to 12.8 m away from t = 8 to 12 s.
* **Clear of the Jackal:** never within 2.25 m.

**Result.** The control is clean on 3 of 3 seeds. DM1a presence is 0.0 on 3 of 3 seeded episodes, against 0.951, 0.957 and 0.905
on the control's. So DM1a separates D16 on the perturbed seeds. The row stays "not evaluated" until DM1a is promoted (05 §9.6).

### RR1 (`gate`): a sliding gate, revised once

**Why it slides.** The yard catalogue's `gate_leaf` has no hinge:

* `catalogue/street_yard_v1/defs.json` gives it `hinge_offset_x_m` -1.5;
* `scripts/stage3_catalogue_bake.py`'s `model_asset` writes null for every model asset;
* so the builder refuses a `hinge` mover on it.

That is a NOT APPLIED bake defect, recorded in contract §17 and deferred to the catalogue's rebake before G2b (the manager). A
slide carries the plan's mechanism, a gate closing across the route at t = 10 s without carving, and it needs no hinge.

**Revision 1** put the fence line at z = 10.5. The seeded root was detected on 3 of 3, but its clean control missed
`H.dyn_arrival` on seed 11:

* It arrived 0.46 m short of the goal at 30 s; seeds 22 and 33 arrived at 27.32 and 27.92 s, against the reference's 24.9 s.
* The Jackal was about 1 m south of the line when the gate closed, so its replan turned it in place twice.
* It then took an L along the fence to the gap, costing 2.4 to 5.6 s.

Both runs are set aside (`set_aside_runs.md`, with the cause from the registry).

**Revision 2** (approved by the manager):

* The line is at z = 12.5, between `tree_west` and `tree_east`.
* The gate is at x 6.4 to 9.4, and the 1.35 m gap at x 9.65 to 11.0, under waypoint 2.
* The leaf rests 0.35 m south of the line, slides east at 9.0 to 9.8 s and steps into the gate by 10.0 s.

The geometric checks, before the runs:

* The leaf is never within 2.25 m of a 0.455 m square around the Jackal from 9.0 to 10.5 s (the reference's seed 11 route).
* Every gap in the line but the gate's and the 1.35 m one is under 0.91 m.
* The control's way through the gap is about 0.4 to 0.6 m longer than through the gate, which stays the shorter way (7.21 against
  7.78 m from the first waypoint), so the seeded root drives into the gate.

**Result.** The control is clean on 3 of 3 seeds:

* arrival 27.54, 27.76 and 27.76 s, 2.2 s inside the 30 s limit;
* stuck at most 1.6 s.

It arrives 2.6 to 2.9 s after the reference. The path is only 0.4 to 0.6 m longer, but the replan's turn and the turn into the gap
cost more than the distance.

The seeded root is detected on 3 of 3:

* stuck for 9.4 to 11.0 s, and no arrival;
* robot penetration of 0.5 to 1.3 mm against the closed leaf;
* it also tips (98°), pushing against the leaf.

### RR6 (`ramp10`): premise not met on the template's Jackal

At wheel friction 0.1 the Jackal climbs the 10° ramp at full speed (0.66 to 0.68 m/s) and holds at the goal on the slope, as its
control does. No gate fails on any seed: arrival 23.46 to 23.52 s, against the control's 22.2 to 23.0 s.

**The check** (the manager's): friction is applied as contract §9 says.

* The wheels' static and dynamic friction are both 0.1, combined by the minimum (`JackalDrive.Configure`).
* The ground's and the ramp's are 0.8/0.8, also combined by the minimum.
* `PhysicsMaterialTests.JackalWheels_CarryTheSpecsWheelFriction` and `FloorsWallsRampsAndGround_CarryTheTemplateFloorMaterial`
  passed on this seeded root's own build.

**What the simulation does instead.** The effective traction exceeds μN:

* climbing 10° needs 0.17 mg against μN ≈ 0.098 mg;
* at 15° (D10b) the Jackal still creeps up at 0.12 to 0.15 m/s, where it should slide back. That is why D10b is caught by arrival,
  not by stuck.
* Note (23 Oct, the manager's decision): DM3 stuck reads instantaneous speed as 05 §11 defines it, so arrival is D10b's (and
  RR6's) effective detector until DM6 (wheel slip) exists; a 3 s displacement reading would fail clean controls
  (`artifacts/dm3-stuck-offline-r1/`).

So RR6's premise, that the Jackal slides, is not met. The row says so and counts in no gate's recall; its clean control still
counts in the false positives. The fixture and its runs are kept; nothing was tuned. The traction finding is in S3-B25's ledger row.
RR6 is FB11's planned replacement for R02 (HANDOFF §6 item 10), so the reserve chain needs a decision at G2b (the manager).

### The humanoid host: blocked

`humanoid` puts A02 on the Jackal's route at 1.2 m/s, the canonical yard's humanoid speed (`validation-d12a-yard`). That was the
manager's design judgment: at the walk clip's 2.0 m/s the humanoid would pass the crossing pedestrian 0.64 m away and arrive before
RR3's t = 10 s.

**Its clean control fails two hard gates on 3 of 3 perturbed seeds** (`var-humanoid`; `yard-rr7-control` fails identically):

| Gate (limit) | Seed 11 | Seed 22 | Seed 33 | Where |
|---|---|---|---|---|
| `H.dyn_foot_penetration`, DM4b (0.02 m) | 0.0646 | 0.0614 | 0.0648 | the left foot crossing `curb_east` (5 cm) at about 11.4 s: the floor under the foot reads the curb's top (0.05 m) while the foot is at -0.015 m. Crossing `curb_west` (OB-PROX) reads 0.0236 m at about 2.0 s. A02 has no foot IK |
| `H.foot_floor_contact`, static (0.02 m) | 0.02135 | 0.02135 | 0.02135 | A02's idle right foot in the pre-roll; the apartment's `var-humanoid` reads 0.01953 m (perturbed r3) |

**DM4a** (`H.dyn_foot_skating`, soft) on the clean control: **0.5575, 0.5644 and 0.5593** at 1.2 m/s. The apartment's straight
walk at the clip's 2.0 m/s reads 0.186, 0.233 and 0.186 (r3). That is about three times higher. A slower walk blends the clip
differently, and the steady-steps definition (DEC-42) was measured at the clip's speed.

**Decision (the manager, 22 Oct): blocked, to the operator.** No tuning, no route change and no 2.0 m/s re-run. Accordingly:

* RR7's runs are kept as evidence: seeded DM1a 0.0 on 3 of 3, against a control at 0.60 to 0.72 that is unclean only on the feet
  gates. Its row is "blocked, not validated".
* D6/R13 and RR3 are not built. Their not-built rows say why.

The options for the operator (HANDOFF §6) are:

* foot IK or a grounded-foot solver on A02;
* a DM4b rule for step transitions;
* the 2 cm static limit, revisited against A02's idle pose, or the idle foot's offset corrected;
* DM4a's speed dependence, noted for the humanoid tasks' speeds.

### RR2 (`lamppost`): held out

The lamp post's nearest face is 0.30 m from the first turn vertex (6, 8), towards the turn's outside. That is outside both legs'
0.26 m straight corridors and inside the 0.334 m in-place turn sweep: 05's D11 numbers, fixed without any run. The manifest marks it
held out (D11's class), and it is not run before the end, as with D12a.

The variant's `why` records one caveat: the 0.455 m NavMesh radius (DEC-46) came after the plan's numbers. At that radius, a baked
post 0.30 m from the vertex puts the waypoint inside its erosion, and no run has tested what that does.

## Determinism (`determinism.md`)

Every run used the whole EpisodeInputsV2, so a run's three seeds are three episodes, not replays. Determinism is "not applicable"
(r2's rule), and the in-session replay test is the evidence.

## Set aside (`set_aside_runs.md`)

`yard-val-r3/var-gate.rev1-fence-at-z10.5` and `yard-val-r3/yard-rr1-seeded.rev1-fence-at-z10.5`: RR1's revision 1, with the cause
from `fixtures/v2/street_yard_v1/revisions.json`.

## Files

* `validation_yard.json`, `results.md`, `determinism.md`, `set_aside_runs.md`.
* `comparison.json` and `comparison.md`: r3 against r2 (`scripts/stage3_validation_compare.py`).
* `runs/judged/<run>/` and `runs/set_aside/<root>/<run>/`: compact evidence. Each has `summary.json`; per seed `episode_check.json`,
  `unity_gates.json`, `episode_inputs.json` and `episode_receipt.json`; and seed 11's telemetry, `navtrace.jsonl` and, for the
  humanoid, the feet side file.
* `runs/runs_index.json`.

The full run directories stay in the run worktree, under `var/unity-v2/yard-val-r3/` and `yard-val-r2/`.

**Reproduce:**

```
scripts/stage3_apartment_validation.py --family street_yard_v1 table --root <run worktree>/var/unity-v2/yard-val-r3 --root <run worktree>/var/unity-v2/yard-val-r2 ...
scripts/stage3_apartment_evidence.py --family street_yard_v1 ... (the same roots)
scripts/stage3_validation_compare.py --old artifacts/yard-validation-r2/validation_yard.json --new artifacts/yard-validation-r3/validation_yard.json
```
