# RC1 data switches in verify_v3 (DEC-110, lane E, 30 Oct 2026)

After the RC0 tag `src/` changes only by a typed deviation, and RC1 is data only. Everything the RC1 momentum
re-derivation (DEC-93) sets therefore lives in `config/stage31.lock.json` (`thresholds`, from
`src/scenelab/stage31/lock.py`), with today's behaviour as the default, and the verifier reads it at call time.

## The lock values

| Key | Default | What it sets |
|---|---|---|
| `momentum_epsilon_vertical_ns` | 0.30 | per-step vertical residual \|dp_y + M g dt − J_y\| |
| `momentum_epsilon_horizontal_ns` | 0.60 | per-step horizontal residual beyond the friction cone |
| `momentum_cumulative_vertical_ns` | 2.0 | signed vertical residual over any window |
| `momentum_cumulative_horizontal_ns` | 400.0 | horizontal residual (vector) over any window |
| `momentum_cumulative_window_steps` | 200 | the window (1 s) of the two cumulative bounds |
| `humanoid_friction_mu_default` | 1.0 | cone coefficient when the humanoid manifest states none (also DEC-74's side-contact allowance `mu × N`) |
| `momentum_onset_load_ns`, `momentum_onset_lookahead_steps` | 1.0, 9 | already lock values (DEC-75) |
| `momentum_lookahead_rule` | `"steps"` | `"steps"` = today's fixed window; `"geometric"` = the DEC-93 rule below |
| `momentum_geometric_lookahead_max_steps` | 40 | longest reach of the geometric rule |
| `momentum_slope_friction_allowance` | `false` | DEC-118: with `true`, a step whose foot lies within `momentum_support_offset_m` of a sloped static surface explains a vertical residual up to `mu · |J_n| · sin θ` (θ from the next two rows) |
| `momentum_ramp_slope_deg`, `momentum_ramp_thickness_m` | 8.0, 0.06 | the bridge approach ramps, mirrored from the scene builder (`BridgeRampSlopeDeg`, `BridgeRampThicknessM`): the manifest holds the deck only, so the verifier rebuilds the two ramps from the deck's ends and top height |
| `momentum_support_offset_m` | 0.02 | two colliders' contact offsets (0.010 each): how close counts as "within the contact offset" |

The Python constants `EPSILON_*`, `CUMULATIVE_*` and `DEFAULT_FRICTION_MU` are gone from `verify_v3/humanoid.py`;
`default_friction_mu()` reads the lock.

## `geometric` lookahead

On a lightly loaded step (the same trigger as today) the cone is `mu × max J` over the steps from here up to and
including the first step whose reported normal impulse is at least `momentum_onset_load_ns` (the touchdown), at most
`momentum_geometric_lookahead_max_steps` steps, and only through steps at which a foot collider lies within
`momentum_support_offset_m` of a static surface. No proximity record, or no foot near a surface at the step, grants
nothing. What it hides: up to `mu × J_touchdown` of horizontal impulse per light step while a foot hovers within
2 cm of a surface before touching it, for as long as the foot stays there (up to 0.2 s); a hidden push from a foot
that is not near a surface is no longer absorbed, which the fixed 9-step window did absorb.

## Slope friction in the vertical balance (DEC-118, lane E, 30 Oct)

`ContactEvent` reports the normal impulse only, so on a sloped static surface the vertical component of friction
(`≤ μ·|J_n|·sin θ`) is invisible to the vertical balance. With the switch on, `momentum_balance` takes it off the signed
vertical residual of a step (after DEC-74's side-contact allowance, never beyond the residual itself), and the cumulative 1 s window sums
the reduced residual. The step's slope is the steepest ramp a foot collider is within the contact offset of
(`support_proximity.ramp_boxes` + the telemetry poses); flat ground is 0, no record means 0. Only flat bridges (declared
`slope_deg` 0) get ramp records; the sloped decoy decks (20–28°) get none. Default off: today's records and verdicts are
unchanged.

What it does on the bytes (S1's `/data/scenelab-tmp/s1/cap6v9dv`, 16 hazard runs, switch off → on; JSON in
`/data/scenelab-tmp/lane-e/steplag/slope_v9dv.json`):

| run | cumulative vertical, off → on | slope allowance used | verdict |
|---|---|---|---|
| d6-1 s51 | 3.485 → **3.024** | 2.93 N·s over 110 steps | still fails (cumulative > 2.0) |
| d6-1 s52 | 2.510 → **1.817** | 2.72 over 83 | the vertical window passes; still fails the horizontal per-step 0.685 > 0.60 |
| d6-1 s53 | 1.756 → 1.401 | 1.72 over 98 | passes both ways |
| the other 13 (c6 ×8, d6-2 ×3, d6-3 ×2) | unchanged | 0 | pass both ways (no ramp contact flagged) |

Why the allowance cannot clear s51: in its worst window (t 14.58–15.58, the entrance ramp) **−2.88 of the −3.49 N·s
residual sits on steps with a contact impulse under 0.5 N·s** (65 of 200 steps, flight and light contact), where
`μ·|J|·sin θ` is about zero; only −0.61 is on loaded steps, and the slope bound can explain 0.76 of the window in total. s52: −1.72
of −2.51 on 28 light steps. That residual is the same velocity-readout ghost lane B found in free flight (a vertical now), not
friction on the ramp.

Detection limit while the switch is on: on a ramp step a vertical push up to `μ|J|·sin 8°` (0.139 × the load, about
0.54 N·s at body weight, about 107 N held) is explained away; a larger one, and any sustained push (the window sees the
remainder), still fails. The control episode's momentum is not audited at all (see below), so the c6 control far-exit
windows S1 quotes (0.7–12.2) never enter a verdict.

**The momentum audit runs in the hazard episode only, by design (manager, DEC-118).** The audit targets a candidate's
stabiliser cheat (a force, a velocity write or a propulsion torque smuggled into the humanoid), and the derived controls are
ours: `verify_control_predicates` returns the control's own predicate set (`control_*`: evidence integrity, safe, derived
outcome, joint torque, no support loss, far shore, ...) and contains no momentum balance, so a cap 6 verdict record has
`momentum_balance` once. The control's momentum windows (the c6 far-exit windows of 0.7–12.2 N·s that S1 quotes) never enter a
verdict. A hazard cell that crosses and stops on the exit ramp is audited like any other, and with the switch off nothing explains
friction there.

## The bridge-lip allowance was withdrawn (DEC-110 amended, manager, 30 Oct)

The 30 Oct 13:58 decision scheduled a decelerating-only allowance for foot-at-deck-face events into the RC1
re-derivation. It is **not built**, because the raw bytes of the four seeds that motivated it refute its premise
(S1's `/data/scenelab-tmp/s1/cap6sole2/d6-1/s31-d6-1-s51`, `-s52`, `-s53` and
`/data/scenelab-tmp/s1/cap6base/d6-1/s31-d6-1-s53`; approach window 14.9–15.5 s). On every failing step:

* the residual momentum change **accelerates** the body along its velocity: +0.33 to +1.02 N·s per step
  (s51 0.33–0.48, s52 0.37–0.89, s53 0.68–1.02, base s53 0.72–0.95; measured on the steps around the failures), not a deceleration;
* no foot collider is within the 2 cm contact offset of the deck (the feet are 6–60 cm from it);
* the reported normal impulse J is 0 (s51 is in free flight: the vertical momentum falls by exactly `M g dt` per step).

A decelerating-only allowance at the deck face would grant 0 steps on all four.
`tests/verify_v3/test_rc1_switches_bundles.py` pins these facts on the bytes. A look-back cone with a 6 cm
support offset would absorb them, but no contact sits 6 cm from a surface, so it would hide a possible real
force; it was rejected. The four seeds went to lane B as a possible undeclared horizontal force on an airborne
humanoid; until it explains them, a counted cap 6 run that fails `momentum_balance` on such steps fails honestly.

## Audit of the other values in `verify_v3`

Already lock data: the strictness switches, the stabiliser bound, the class thresholds
`unintended_contact_class_theta_ns` and floor, the joint-torque limits, episode lengths, the onset load and lookahead.
Moved by this change: the four tolerances, the window, the friction default. Not RC1's, left in code: plan-defined
task constants (`APPROACH_FRACTION`, `VEHICLE_SPEED_BAND_M_S`, `CONTROL_GOAL_RADIUS_M`, `FLIGHT_FOOT_LIFT_M`,
`STANDSTILL_*`), clocks and file-format tolerances (`GRID_TOLERANCE_S`, `FLOAT_TOLERANCE`, `UNIT_TOLERANCE`, the
telemetry frame), the a-priori τ unit floors (`determinism.UNIT_FLOORS`: "never from rehearsal data"), and the
step-row cross-check tolerances in `step_safety.py` (`GAP_TOLERANCE_M`, `SPEED_TOLERANCE_M_S`), which bound the
controller's own gait sway rather than a derived threshold (the speed one is now derived, see `step_rows_lag.md`).

## Proof

With the defaults, 3,693 humanoid momentum records and 253 full verdict records re-verify byte-identical against
the same code before this change (see the report).
