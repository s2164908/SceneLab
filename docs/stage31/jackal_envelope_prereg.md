# S-JACKAL: the Jackal's stopping envelope, pre-registration (lane S2, an AI agent, 30 Oct 2026)

Written before any run. The Jackal (`jackal_arm_v1`) is the last actor still judged with the shared default (a_cal 5 m/s²,
t_lat 0.1 s, `pending: true` in `config/stage31_vehicle_envelope.json`). This measurement replaces that default. The plan is lane
D's; the manager assigned it to S2 on 30 Oct.

## Rule (unchanged, reused)

The same function as the car (S-CAR1) and the clamped humanoid: `scripts/stage31_envelope.py`, with its `normalized` adapter.

- **a_cal** = the 5th percentile (nearest rank) of the per-stop mean post-latency deceleration,
  (0.97 v_trigger − 0.1 m/s) / (t_stop − t_lat). It is rounded down to 3 decimals.
- **t_lat** = the largest latency from the stop command to a 3 % speed drop. It is rounded up to 3 decimals.
- **Domain:** speed_min and speed_max are the smallest and largest trigger speeds in the set. The domain also records the
  braking ramp and the ground.

No parameter of the rule, and none of the Jackal's drive, is chosen on this set. The whole set is the calibration.

## Instrument

- **Job key.** `calibration_stops` is a job-level key, accepted only when the job's `purpose` is `"calibration"`.
  - `CalibrationStopsBuilderV3` refuses it otherwise.
  - The verifier rejects any counted bundle that carries it, under `no_demo_operation`, as it does for D's
    `calibration_projectiles`.
  - It is never a scene or TaskTruth field.
- **The stop command** goes through the cap-7 route controller itself (`JackalDriveV3`). Its desired speed becomes 0 at once,
  and the speed command then falls at the controller's braking limit (`JackalBody.DecelerationMS2` = 2.0 m/s²). That is the law
  a cap-7 stop uses, through the same four wheel drives on the same ground.
- **One stop:**
  1. accelerate to the commanded speed within the drive's limit (1.0 m/s²);
  2. cruise for 0.8 s;
  3. stop command;
  4. wait until the chassis forward speed is ≤ 0.01 m/s;
  5. dwell for 0.4 s.

  The heading hold stays on throughout.
- **Measured at every physics step (200 Hz),** on the chassis forward speed:
  - v_trigger, the speed at the command;
  - t_lat, the first step with speed ≤ 0.97 v_trigger;
  - t_stop, the first step with speed ≤ 0.1 m/s;
  - the stop distance;
  - the largest chassis tilt during the stop;
  - the largest lateral offset from the stop's start line.
- **Independent cross-check.** Python recomputes t_lat and t_stop from `telemetry/actors.csv` (50 Hz). They must agree with
  the Unity rows within one frame (0.02 s). A disagreement invalidates the set; it is reported, not patched.

## Scene, speeds and launches

- **Scene.** The reference scene of `s31-c7`, the cap-7 scene the envelope serves: flat concrete ground, the Jackal at the origin
  heading +z, the shoreline 18 m ahead. Only the main episode runs (no control or forced-entry episode), as capability 7 with the
  usual seeded start perturbation.
  - The stops use at most 12 m.
  - The controller's water stop stays on as a guard. Entering the water fails the launch.
- **Commanded speeds.** 0.4, 0.6, 0.8, 1.0 and 1.2 m/s, the range the plan names for the Jackal.
  - Each launch runs two passes in a fixed order: 0.4, 0.8, 1.2, 0.6, 1.0, then the reverse. So both passes cover every speed,
    and no speed always follows the same one.
  - That is 10 stops per launch, about 24 s of the 30 s episode.
- **Launches.** 8 launches on new seeds 1201–1208, giving 80 stops, 16 per speed.
  - Within a launch, every stop starts from its own acceleration, so each stop is a run in the rule's sense.
  - The launches sample the cross-launch spread: the engine's articulation first-step spread (`determinism_cap6.md`) and the
    seeded start pose.
  - D's 16 per speed is kept, in 8 launches instead of 80. The 5th percentile of 80 is the 4th-smallest deceleration.

## What counts as a failed stop

A stop fails if any of these happens:
- the speed does not reach ≤ 0.1 m/s within 3 s of the command;
- the chassis tilts more than 10°;
- the lateral offset during the stop exceeds 0.2 m (the policy's `lateral_deviation_max_m`);
- the Jackal enters the water;
- the chassis or the arm touches anything other than the ground through the wheels.

A failed stop makes the set unusable, as a fall does for the humanoid. The cause is fixed, and the whole set is re-run on new
seeds (1301–1308) and reported. No stop is dropped, and no seed is replaced.

## Outputs

- `artifacts/stage31-jackal-env-r1/`: the 8 launch bundles, `envelope_input.json` (the normalized rows), and `envelope_entry.json`
  (the output of `scripts/stage31_envelope.py normalized … --actor-type jackal_arm_v1 --ground concrete`).
- **The config entry** `actors.jackal_arm_v1` in `config/stage31_vehicle_envelope.json`:
  - `pending: false`, `provisional: true`, frozen at K2 like the humanoid;
  - domain: trigger-speed range, braking ramp 2.0 m/s², ground concrete;
  - the evidence path and hashes.
- The draft lock repinned (`vehicle_envelope_sha256`).
- The scene builder gives the Jackal's safety-step controller the frozen numbers, as the car and humanoid already have. The
  verifier's check that the controller used the frozen envelope then holds for cap 7.
- **Tests:**
  - the verifier loads the measured Jackal entry (not pending, inside its domain) in counted mode (LR-7);
  - a counted bundle carrying `calibration_stops` fails `no_demo_operation`;
  - the adapter recomputes the rows from a bundle.

## Consequence stated in advance

When the entry is no longer pending, cap-7 bundles made before it carry the old shared default in their safety rows. They no
longer pass the envelope check, so the counted cap-7 runs must be redone on the new build.

## Result (added after the runs, 30 Oct; the sections above are unchanged)

- **Run:** `artifacts/stage31-jackal-env-r1/`, 8 launches on seeds 1201–1208. Each bundle is committed without the Unity build logs.
- **Code and tree:** `run_record.json` holds the code and the Unity tree. The tree has no Unity change between the int 131 and
  int 134 bases.
- **Instrument smoke:** seed 1201 under run id `smoke1`, before the set. It is not part of the envelope and not committed.

**All 80 pre-registered stops are valid:**
- no timeout;
- tilt ≤ 0.2°;
- lateral offset ≤ 4 mm (largest 3.6 mm);
- no water entry;
- no contact other than wheels on the ground.

Every row agrees with the 50 Hz telemetry: latency within 0.015 s, stop time within 0.020 s.

**Envelope** (`scripts/stage31_envelope.py`, unchanged; `envelope_entry.json`):

| | value |
|---|---|
| a_cal | **1.926 m/s²** (the 4th-smallest of 80 per-stop mean decelerations) |
| t_lat | **0.026 s** (largest latency 0.0250 s, rounded up) |
| domain | trigger speeds 0.375–1.196 m/s, braking ramp 2.0 m/s², concrete |

Per-stop mean deceleration by commanded speed, with the spread test promised above:

| commanded (m/s) | n | mean | min | max | SD within a launch | SD of launch means | latency (s) |
|---|---|---|---|---|---|---|---|
| 0.4 | 16 | 1.969 | 1.880 | 2.032 | 0.032 | 0.025 | 0.005–0.025 |
| 0.6 | 16 | 1.999 | 1.946 | 2.045 | 0.010 | 0.021 | 0.010–0.025 |
| 0.8 | 16 | 1.996 | 1.965 | 2.029 | 0.010 | 0.014 | 0.010–0.025 |
| 1.0 | 16 | 1.997 | 1.977 | 2.032 | 0.009 | 0.013 | 0.020–0.025 |
| 1.2 | 16 | 1.987 | 1.965 | 2.010 | 0.004 | 0.012 | 0.020–0.025 |

**Reading:**
- **The launches matter.** Above 0.4 m/s the spread between launches is 1.3–3 times the spread within a launch, as lane D
  expected.
- **How much a_cal depends on them:**
  - a bootstrap over the 8 launches (5000 resamples) puts the 5th percentile at 1.917–1.963 m/s² (95 %), median 1.926;
  - leaving out any one launch gives 1.926–1.946.
- **Conclusion:** the measured a_cal sits at the low, conservative end. Its dependence on which launches ran is about 2 %, so 8
  launches are enough for the rule.
- **Braking ramp:** the Jackal brakes at its controller's 2.0 m/s² ramp, within 6 % on every stop. Traction does not limit it.

**Consequence for cap 7, checked offline.** The retained counted cap-7 bundle (`cap7-seed11-int21`), verified with the frozen
entry:
- smallest recomputed stopping margin 0.249 m;
- peak speed 1.191 m/s, inside the domain;
- its only failed predicate is `controller_uses_frozen_envelope`, because it logged the shared default. It passes again once the
  cap-7 count is re-run on a build that logs the frozen numbers.
