# S3-B36: the frozen lint suite v1 on the committed fixtures (22 Oct 2026)

**What this is.** The O7 lint suite and L-sim (`src/scenelab/eval_v2/lint.py`, `lsim.py`) were frozen as
`lint_suite_v1` (sha256 `2d7d351214e37cc522be9f24026d714b8bfb2e503df85489c11ca1323f1c1168`,
`config/lint_suite_v1.lock.json`) in commit `36257c5`, before any file under `fixtures/v2/` or any
validation artifact was opened. This check was run afterwards, and **no rule changed after it**. It is a
description of the frozen suite on validation scenes. It is **not O7**: O7's items are Track G MA-static
winners, Track R parents and burn-in failures (06 §10, W13). These are fixtures built from the defect
library, and none of them is a model-built scene.

**How it was produced.** `uv run --frozen python scripts/o7_fixture_check.py` writes `results.json` and
`results.md`; `--check` fails when they differ from what the committed suite and evidence give. No Unity
job and no model call. The script takes three inputs:

- every judged run of the apartment validation at the 0.455 m radius (`artifacts/apartment-validation-r2/`,
  23 runs, 3 seeds each), with the spec, GoalSpec and catalogue the run used and the hard gates that
  failed;
- the draft reference yard (`artifacts/yard-reference-r1/`, DVC-valid on 3 of 3 seeds);
- the development defect fixtures on the canonical scenes (`fixtures/v2/defects/`, 15 tasks, no Unity
  run).

Each Unity-judged run is linted twice: on the spec route, and on the t = 0 path recorded in the run's
seed-11 navtrace.

## Results

**Unity-judged runs.** On the spec route the suite flags 10 of 12 runs with a hard dynamic failure (Wilson
95% 0.55 to 0.95) and 0 of 11 clean runs (0.00 to 0.26). The three readings of "caught" agree on every
run. The t = 0 navtrace path gives the same 10 of 12, and 0 of 10 clean runs (the yard has no navtrace
here).

| Caught | By |
|---|---|
| CAL1, CAL2, CAL3, D15 | the shared pre-check (VIS-0); CAL1 and D15 also by `LG.opening_below_nav_width` on the spec route |
| D3, D14 | `LS.light_on_moving_body` and `LG.sim_light_moves` (L-sim's light parenting) |
| D4, D6 | `LG.sim_contact` (a non-carving mover where its schedule puts it when the robot arrives) |
| D9 | `LS.base_offset_off_floor` |
| D10a, D10b (EMERGENT in the library) | static physics: `LP.static_tip_over` (CoM 0.6 m on the 20 degree ramp) and `LP.traction_below_slope` (wheel friction 0.1 on the 15 degree ramp) |

The suite misses two dynamic failures:

- **D5** (a chair left out of the NavMesh bake) is fixture-injected. Its spec is the clean `chair_route`
  variant's, so no spec lint can see it.
- **`var-ramp20`**, a clean variant, tips over and stalls in Unity on 3 of 3 seeds: a Jackal with its
  centre of mass 0.3 m high on a 20 degree ramp. Its static tip-over angle is 23.6 degrees, so it is
  3.6 degrees from tipping by statics alone, and the suite stays silent. This is the kind of failure H-L
  is about: it depends on dynamics that no static rule states.

D16 and CAL4 have no Unity failure to catch (DM1a and the exposure window are not measured on these runs),
and D8's only failure is the soft DM4a.

**Development fixtures** (no Unity outcome, so these show only whether the suite tells each seeded root
from its one-field control):

- **Separated (8):** CAL2, CAL3, D2 (`LG.shadow_beyond_distance`), D3, D9, D14, D15, and the held-out
  D12b (`LP.step_above_climb`).
- **Not separated (7), each because its premise is absent on the canonical scene:**
  - D10a and D10b: no ramp on the route;
  - D4 and D6: on the canonical layout the door swings away from the route, and the cart crosses after
    the robot has passed at nominal speed;
  - D16: the canonical GoalSpec's OB-SHADOW names only the robot, so the cart is not a required caster;
  - D12a: bound to the humanoid, whose 0.20 m step offset climbs a 0.12 m curb;
  - CAL4: no rule covers exposure.
- `LG.unplanned_mover_crosses_route` (a warning) fires on both the seeded root and the control of most
  canonical apartment tasks, because the canonical cart does not carve. That is why it is a warning and
  not part of the preregistered reading.

## Read with care

- The defect library's EMERGENT label for D10a and D10b assumes no static-physics lint. 06 §10's
  competitor includes static physics, and that part catches both as they are built in the apartment.
  Nothing is relabelled here. Whether PC-R and H-T's reading by class should state this is the
  operator's question for Prereg-1.
- The validation scenes are hand-built to show one defect each, and their outcomes are 3 of 3 seeds. With
  12 failures, the interval is wide and says nothing about H-L's 80% line on Track G.

## Files

- `results.json`: every run and task, with the suite's findings and the three readings.
- `results.md`: the generated tables.
