# steprule-diag-r1: the DEC-50 step-rule test failure, diagnosed on Unity

Lane B (an AI agent), 25 Oct 2026.

- **The preliminary analysis:** written first, while Unity was on hold. The worker's display `:2` was removed at 13:19 and restored by the
  operator the same afternoon. That analysis is kept below as written.
- **The trace run:** unit `s3-laneb-steprule-d1`, worker lock 14:16:48 to 14:19:13. It ran from the run worktree
  `~/Dev/projects/SceneLab-runs/steprule-run`, detached at `0c91e8d` (`main` a56747e3 plus the trace in the test), and the test alone was
  run (`--playmode-filter`).
- **Software and hardware:** Unity 6000.3.25f1, Vulkan, RTX 3060 Laptop.
- **Files:** `runs/d2/` holds the same for run d2 on DEC-54 (below). `runs/d1/` holds `jackal_drive.json` (the test's report with `step_rule.trace`), `summary.json`, `playmode.xml`, the
  `[step-rule]` log line, and `analysis.json` (`python3 analyse.py runs/d1/jackal_drive.json`).

## Result (the trace)

The test fails again: **26** counted turn steps (dec49-confirm-r1 counted 29; the Jackal's telemetry differs between fresh launches, S3-B25).
There is one engagement, no tip (least up_y 0.9911), and the robot arrives.

**Confirmed: the creep clears the rear axle, not the turn.** The deferral starts at x 3.078. The turn first starts at x **3.320**, when the
rear wheels leave the band; the prediction was 3.309. About 13° into the turn (heading 77.7°), the sweep brings the rear-left wheel back to
the band's edge.

**Refuted: the wheel does not go deep, and the budget does not run out.**

- **No wheel comes near the step.** After the turn begins, no wheel is closer than **0.1257 m** to the step's bounds, at most **2.3 mm**
  inside the 0.128 m band. That is well outside the tyre's reach of the step's edge (0.071 m), so the step is never touched in the turn.
  The prediction of a wheel 0.03 m from the edge assumed the turn runs on; it does not.
- **The budget is not spent.** The creep while deferring is about **0.26 m** of the 0.6 m.

**The mechanism: chatter at the band's edge.** From heading 77.7° to 38.1°:

- **The rule toggles 52 times** between deferring (a creep of a few millimetres) and turning, while the rear-left wheel sits within
  2.3 mm of the band's edge.
- **Each re-entry is seen on a step where the chassis still yaws** above 15°/s. These are the 26 counted steps.
- **The turn then completes undisturbed** once the sweep carries the wheel away.
- **The cost is time.** The 90° turn takes 151 steps (3.0 s), about 1.8 times an uninterrupted 90° turn at the measured 53 to 55°/s (about 1.7 s). The robot
  ends at x 3.415, so the chatter added the creep that a swept-circle clearance (x ≥ 3.407) would have asked for up front.

**What this means.**

- **The rule does what it was built to do.** No turn begins with a wheel in the band, and no wheel reaches the step.
- **The rule does not meet DEC-50's wording.** It cannot keep a wheel out of the band through a turn, so the test's reading ("never turns
  in place while a wheel is on a step") fails, by millimetres, as stop-start chatter.
- **Neither candidate cause in dec49-confirm-r1 was the whole story.** The corner geometry produces the sweep, and the 0.6 m budget is
  not involved.

## The decision and run d2 (DEC-54)

**The decision.** The operator chose (a), the swept circle, recorded as **DEC-54** (25 Oct). It amends how DEC-50 is implemented, not its
wording. The code is `40f0a239` on `ws-b/steprule-fix`:

- `JackalDriver.TurnSweepsAStep`: true while the chassis centre is within the wheel circle of a step's footprint, widened as `WheelOnStep`
  widens it. The wheel circle is the farthest wheel centre from the chassis, measured at `Begin`.
- A deferred turn creeps while that holds, within the same 0.3 m/s and 0.6 m budget. Once the turn starts it is not re-checked.
- The test is unchanged. It still asserts DEC-50 as worded: no turn step with a wheel in the band.

**Run d2:** the test alone on `40f0a239`, unit `s3-laneb-steprule-d2`, worker lock 19:32:46 to 19:34:58; files in `runs/d2/`. **It passes:**

| | d1 (DEC-50 as first built) | d2 (DEC-54) |
|---|---|---|
| Turn steps with a wheel in the band | 26 | **0** |
| Toggles between creeping and turning after the turn starts | 52 | **0** |
| Closest wheel to the step after the turn starts | 0.1257 m (2.3 mm inside the band) | **0.1643 m** (36 mm outside it) |
| Travel from the deferral to the turn's start | 0.242 m | 0.342 m (budget 0.6 m) |
| The 90° turn | 152 steps (3.0 s) | **98 steps (2.0 s)** |
| Engagements, least up_y, arrived | 1, 0.9911, yes | 1, 0.9911, yes |

The standing suite and the rows the rule engaged are in `artifacts/dec54-confirm-r1/`.

## Options (DEC-50 is the operator's; sent to the manager on 25 Oct)

- **(a) Swept-circle clearance (recommended).** Before a deferred turn starts, creep until the turn's swept circle clears the band: the
  centre is farther than the wheel circle (0.229 m) plus the band from every step's bounds. Then turn without re-checking, with the same
  0.3 m/s creep and 0.6 m budget.
  - This meets DEC-50 as worded and removes the chatter.
  - In this scene the extra creep is about 0.1 m, which the chatter spent anyway.
  - The standing suite and the 6 rows that engaged in dec49-confirm-r1 would be re-run (var-store_route, CAL1, D15, D10a seeded and
    control, D10b).
- **(b) Hysteresis.** Keep the rule's check, but once a turn starts, re-defer only when a wheel comes within the tyre's reach (0.071 m),
  and give the test the same reach.
  - This removes the chatter with the least change to the rule's behaviour.
  - The rule then reads "no turn begins on the step, and none continues into contact". That is a narrower reading of DEC-50, so it is the
    operator's to accept.
  - The same re-runs as (a).
- **(c) The test only.** Count only turn steps with a wheel within the tyre's reach (here 0), or only turn starts. The rule is unchanged,
  so no rows are re-run.
  - DEC-50 is then tested at the reach, not at the band.
  - The chatter, which makes this turn about 1.8 times slower, stays.

## The preliminary analysis (written before the trace; kept as written)

### The failure being diagnosed

From `artifacts/dec49-confirm-r1/`, on the DEC-50 commit, PlayMode 22 of 23:

- **The failing test:** `JackalDriveTests.StepRule_NoTurnInPlaceWithAWheelOnAThreshold_DrivesOffFirst`.
- **The assertion:** "the Jackal turned in place with a wheel over the step. Expected: 0, But was: 29".
- **Its report:** one engagement, deferred at x 3.071 with an error of −90°. The robot arrived, and its least up_y was 0.9918 (no tip). The
  bare-floor run had 0 engagements.

### The test's scene and the rule

- **The threshold:** 3 cm high and 0.1 m deep, at x 2.95 to 3.05, spanning z ±0.6 m. The Jackal drives +x from x 1.5 to a corner 0.1 m
  past the far edge (3.15, 0), then turns 90° to +z.
- **The rule's band:** `JackalDriver.WheelOnStep` counts a wheel as on the step while its centre is within the step's plan bounds widened
  by `WheelRadiusM + StepClearanceM` = 0.098 + 0.03 = 0.128 m. Along +x the band ends at x 3.178.
- **The deferral:** while a stop-and-rotate is pending and a wheel is in the band, the follower creeps straight at 0.3 m/s. It re-checks
  every step and stops deferring after `StepCreepMaxM` = 0.6 m of creep.
- **The wheels:** at ±`WheelbaseM`/2 = ±0.131 m along the body and ±`TrackM`/2 = ±0.188 m across it, so each wheel centre is 0.229 m from
  the chassis centre.

### The hypothesis

1. **The creep clears the rear axle, not the turn.** The rule's check passes once every wheel is out of the band, that is once the rear
   axle passes x 3.178. That puts the centre at about x 3.309, after about 0.24 m of creep from x 3.071.
2. **The turn sweeps a wheel back in.** In a 90° turn on the spot, the wheel nearest the step reaches 0.229 m behind the centre at about
   55° into the turn, at x ≈ 3.08. That is inside the band (to 3.178), about 0.03 m from the step's edge. It is also within the tyre's
   horizontal reach at 3 cm height, √(0.098² − 0.068²) ≈ 0.071 m, so the tyre can touch the step's edge.
3. **The rule re-defers mid-turn until its budget runs out.** The check sees the wheel and creeps again, along the half-turned heading. The
   engagement counter does not rise, because the creep is not reset. Once the remaining 0.36 m of budget is spent, the turn runs with the
   wheel in the band, which is the 29 counted steps.
4. **A full turn clear of the band needs about 0.1 m more creep:** the centre must reach x ≥ 3.178 + 0.229 = 3.407.

If this holds, the test is right to fail. DEC-50 says the follower "never turns in place while a wheel is on a step", and the rule as built
guarantees only that no turn *begins* with a wheel on the step. Step 3's re-deferral is also a guess: the alternative is that the residual yaw
of each interrupted turn alone makes the 29 steps.

### How it will be tested (ready, not run)

- **The trace:** commit `0c91e8d` on `ws-b/steprule-fix` adds a per-step trace to the test, written to `jackal_drive.json` under
  `step_rule.trace`. Each row holds each wheel's plan distance outside the step's bounds, the centre, the heading, the forward speed, the
  yaw rate, `Rotating`, `WheelOnStep` and up_y.
- **The job:** `s3-laneb-steprule.sh` with `FILTER` set to the test's full name, under the worker lock, from a detached run worktree.
- **What it decides:** whether a wheel re-enters the band during the turn, where, and whether the 0.6 m budget is spent before the counted
  steps.

### Options once the trace is read (DEC-50 is the operator's, so the manager decides)

- **(a) Change the rule:** keep deferring while the turn's swept circle reaches a step. That means centre distance to every step's bounds
  ≤ wheel-circle radius (0.229 m) + the band, with the same 0.3 m/s creep and 0.6 m budget. This matches DEC-50's wording. It costs about
  0.1 m more creep per engagement, and the rows that engaged in dec49-confirm-r1 would be re-run: var-store_route, CAL1, D15, D10a seeded
  and control, D10b.
- **(b) Change the test:** assert only that no turn begins with a wheel in the band. The rule is unchanged, but the test is weaker than
  DEC-50's wording.
- **(c) Change the test:** count only wheels within the tyre's reach of the edge (0.071 m). By step 2's numbers this probably still fails,
  so it is not useful alone.
