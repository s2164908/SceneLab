# The articulation Jackal across fresh launches (S3-B25, S3-B27 follow-up): not bit-reproducible, by centimetres

Measured on the Linux worker on 2026-10-16 to 18 (under the worker lock) by the E2 lane, an AI agent session, on the apartment canonical fixture (`street_yard` has no Jackal):
nineteen fresh launches, the Jackal's telemetry of the first episode of each (`<run>/first_in_session/telemetry/jackal_0.csv`, 1,601 rows), compared with `scripts/unity_v2_launch_compare.py`
and `reproducibility.json` (every column but the wall-clock `metric_us`, with the per-column maxima and the first divergent step of every pair).

**Finding: two fresh launches of identical project bytes do not give identical Jackal telemetry.** The humanoid, the placeholder box, every prop and the lights do
(`../telemetry-v2-r3/`, `-r4/`); the articulation Jackal does not.

| Pair (identical project bytes in each) | `robot_x` at row 0 (the first step) | Max planar difference | In the pre-roll (no controller) | Max yaw difference | Arrival |
|---|---|---|---|---|---|
| `bae9d67` (Jackal + movers), default settings | 0.999973 and 1.000008 | 1.91 cm | 2.1 mm | 2.61 degrees | 6.76 s and 6.80 s |
| `bae9d67` + Enhanced Determinism | 1.000062 and 1.000185 | 2.00 cm | 6.9 mm | 1.65 degrees | 6.76 s and 6.74 s |
| `049303c` (the final heads), default settings | 1.000185 and 1.000062 | 2.00 cm | 6.9 mm | 1.69 degrees | 6.74 s and 6.74 s |
| the Jackal head, **`-job-worker-count 1`** | 0.999989 and 1.000021 | 5.89 cm | 1.9 mm | 1.93 degrees | 6.84 s and 6.76 s |
| the Jackal head + Enhanced Determinism, `-job-worker-count 1` | 1.000183 and 1.000002 | 1.69 cm | 10.3 mm | 1.60 degrees | 6.78 s and 6.76 s |
| the Jackal head, **address-space randomization off** (`setarch -R`) | 1.000008 and 1.000216 | 3.46 cm | 10.4 mm | 1.65 degrees | 6.80 s and 6.74 s |
| the Jackal head, `setarch -R` and `-job-worker-count 1` | 1.000010 and 0.999989 | 5.49 cm | 1.4 mm | 3.31 degrees | 6.78 s and 6.84 s |

None of the levers tried (Enhanced Determinism, one job worker, address-space randomization off, and the two below) removes it.

**Freezing the chassis does not either** (`lever_trials.json`; branch `ws-b/jackal-freeze`, not merged, kept as the tag `archive/ws-b/jackal-freeze`): with the articulation root `immovable` through the pre-roll (the spec freezes every robot in it)
the pose after the first step still differs from the spawn by up to 8e-5 m and from launch to launch (`robot_x` at row 0: 0.999917, 0.999997 three times, 0.999936), stays constant through the pre-roll, and
the five launches differ by up to 5.1 cm (two of them, in the same state, are identical in all 1,601 rows); releasing it at the exact spawn pose with zero velocities (`TeleportRoot`, commit `548af59`) leaves the pose at t = 0 different by
1e-4 m again and the launches differ by up to 2.1 cm (four launches; a fifth launch's EditMode run hung until the 900 s timeout and left no summary, unrelated to the Jackal).
So the engine moves the articulation by a random amount in the first step after it is created or released, whatever is done to the root.

**The five-launch sample (the plan's burn-in count).** Five fresh launches of the Jackal head's bytes with default settings (`jackal-r4`, `tau-r1` to `tau-r4`), ten pairs: the maximum planar position
difference of a pair is between 1.43 and 6.74 cm, up to 2.10 cm in the pre-roll alone, the maximum yaw difference up to 5.66 degrees, the arrival time 6.74 to 6.84 s; every pair first diverges at the
first row (step -100, `robot_x`). The largest per-column |difference| over the ten pairs (the first data for the control bands' tau): `robot_x` 6.57 cm, `robot_y` 1.26 cm, `robot_z` 2.29 cm,
`robot_yaw_deg` 5.66 degrees, `up_y` 0.0131, `v_long` 0.406 m/s, `v_lat` 0.313 m/s, `speed_m_s` 0.406 m/s, `remaining_distance_m` 0.195 m
(`reproducibility.json`, `max_abs_difference_per_column` of each pair). **Through E1's `verify_episode`** (`gate_spread_five_launches.json`): all 22 gates have the same outcome in all five launches (no flip), and the gate
values spread by `H.dyn_arrival` 6.6 to 6.68 s, `H.dyn_stuck` 0.06 to 0.08 s (threshold 3.0 s), `H.dyn_tipover` 8.87 to 11.41 degrees
(threshold 45); the hard failure of every launch is `OB-MOVE` alone (the movers are not in this build).

**What the data say about the mechanism** (not a diagnosis). The Jackal's pose after its first physics step takes one of a *finite set* of values: `robot_x` at row 0 (spawn x = 1.0) had 11 distinct values over 19 launches,
seven of them more than once (0.999989, 1.000002, 1.000008, 1.000062, 1.000183, 1.000185, and 0.999842 once to 1.000216 once; a rough estimate from the repeats is a dozen or so states), and **launches that
start from the same state follow exactly the same trajectory**: `jw1-r1` and `aslw-r1b` (state 0.999989, the same project bytes, one with address-space randomization off) are identical in all 1,601 rows and all 32 columns; pairs that
share a state but differ in bytes agree for hundreds of rows and then diverge where the two projects behave differently (first differing row 236 to 647: Enhanced Determinism, the movers, the follower's law). So the variation enters in the first physics step and the evolution after it is
deterministic. It is not the number of worker threads, not Enhanced Determinism, not address-space randomization, and a frozen chassis does not hide it; the first step is the contact set of the four wheels on the apartment's floor, and on the one-box ground of the drive tests the
Jackal reproduces across launches (T4's distance 4.859658 m and turn error 1.9431 degrees in every launch measured).

**Where it does reproduce.** The PlayMode drive tests (T4, T5, T7, the doorway follower), which run the Jackal on a one-box ground built by the test, gave identical numbers in every launch measured, and each test's own three replays
inside a launch are identical (`../jackal-r4/apartment/jackal_drive.json`, `../jackal-drive-r2/`).

**Within one launch** (`replays.json`, three runs of the episode): some launches were identical in all three runs and some were not (jm-r3 and det-jm-r1 differed from run 1 and failed the old all-identical assertion, jm-r4b's run 3 differed from run 1
by 29.6 mm and 3.8 degrees, the Jackal head's runs 2 and 3 by 9.1 mm and 2.4 degrees). `Episode_ReplaysAreIdentical` therefore asserts the Jackal by outcome (it arrives in every run, within 0.5 s of run 1) and reports its drift.

Files: per run `summary.json`, `replays.json`, `first_in_session/` (the receipt and the Jackal's CSV); `launch_compare_*.json`; `reproducibility.json`; `gate_spread_five_launches.json`.
