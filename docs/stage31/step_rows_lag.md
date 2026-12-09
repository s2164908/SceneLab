# The step-row speed check compares like with like (lane E, 30 Oct 2026)

`verify_v3/step_safety.step_rows_match_telemetry` cross-checks the controller's 5 ms safety decision rows against the
20 ms telemetry. The speed leg failed three honest cap 6 flat-shoreline-stop runs of S1's v8 build
(`/data/scenelab-tmp/s1/cap6v8r/c6a/s31-c6-s52`, `c6b/s31-c6-s58`, `c6b/s31-c6-s61`): `step_speed_max_error_m_s`
0.418, 0.423, 0.423 against a 0.40 tolerance.

## Root cause (from the raw bytes)

* The worst frame of each run is the heel strike of the stop (s52 t = 13.46 s, s58 13.44, s61 13.72). In s52 the vertical
  contact impulse is 31.4 N·s in one 5 ms step, then 27.7 and 16.2; the pelvis planar speed drops 0.92 → 0.44 m/s in
  about 10 ms (about 45 m/s²).
* **There is no speed filter.** The row speed is the raw `ArticulationBody.linearVelocity` projected on the ground plane
  (`SafetyStepControllerV3.PlanarSpeed`), the same quantity as the audit's `speed_m_s` and the telemetry `vx, vz`.
* The rows are **one 5 ms step stale**: the safety controller reads the velocity before the body's own step, so the row
  stamped `t` equals the audit's speed of the step before it (row 13.4553 = 0.692 = audit 13.4503), and the telemetry
  sample of the frame stamped `T` is the audit's step at `T` (0.437 at 13.46). The old check averaged the four rows of
  a frame, which lie 10–25 ms before the telemetry sample, and compared that mean with the sample: harmless on a gait
  ripple, 0.42 m/s wrong across an impulsive stop. The manager's "lag" reading was right; the mechanism is the sample
  order and the frame averaging, not a declared or hidden filter, so there is nothing to filter the telemetry with.

## The change

Each row's speed is compared with the telemetry speed **interpolated linearly to the row's own state time**
`t − ROW_STATE_LAG_S` (5 ms), and the mean of a frame's rows is compared with the mean of those interpolated speeds.
Which lag: 0, 2.5, 5, 7.5, 10 and 12.5 ms over the 142 honest bundles held give maximum errors 0.144, 0.108, **0.099**,
0.119, 0.150, 0.184 (medians 0.072, 0.047, 0.028, 0.040, 0.064, 0.092): one audit step is the minimum, as the code says.

Tolerance (`SPEED_TOLERANCE_M_S`) by a stated rule instead of a chosen number: **1.25 × the largest aligned error over every
honest bundle held** (0.099 m/s) = 0.124, written 0.125. It was 0.40, set from a gait ripple of 0.30; the unaligned honest
maximum was already 0.392 before the three runs. The aligned errors of the eight v8 runs are at most 0.061 (median 0.046).

A forged row is not helped: the check still fails a +1 m/s offset (error ≈ 1.0), and now also a +0.25 m/s offset, which
passed the old 0.40. The gap leg (`GAP_TOLERANCE_M` 0.15) is unchanged. The predicates of the clearance (`step_safety`)
never used the row values when the telemetry frames exist, so no margin changes.

Tests: `tests/verify_v3/test_step_rows_lag.py` (the heel-strike frame, the forged offsets, the three real bundles passing
for the right reason, a forged copy of each failing).

## Proof (261 bundles, before = HEAD `59674926` in a separate worktree, after = this change)

The 253 verdict-set bundles of DEC-110 plus the eight v8 runs: full verdict records compared. 152 records differ, and only in
`step_speed_max_error_m_s` (the metric now reports the aligned error) except three: the predicate `step_rows_match_telemetry`
flips False → True on `s31-c6-s52`, `-s58` and `-s61`; the verdict `passed` flips False → True on s52 and s58 (s61 still
fails `momentum_balance`). No other predicate, outcome code, control outcome or safety violation changes. The two legacy
rehearsal bundles (`stage31-hum-cap5-r8`, `-cap6-r3`, gap error 2.7 m) and `dvariants-567` (the bridge sentinel gap) still fail the
gap leg. Adversarial closure: 30/30 (`scripts/stage31_adversarial_report.py`).
