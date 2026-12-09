# Jackal arm, gripper, wheels and the car: actuator audit (lane S2, an AI agent, 29 Oct 2026)

Sibling of `docs/stage31/joint_torque_audit.md` (the humanoid), using the same method: read the actuation code, check what the
bundles log, and give a verdict per capability. Read-only: no Unity run, no lane's code changed.

**Sources.**
- Code: `int/stage31` 68d003d1 (integration 71). `Runtime/Arm`, `SceneLabV2/Runtime/Jackal`, `Runtime/Water` and `Runtime/Grasp` are
  byte-identical to f2a3217f (the counted cap-2 code). Since 5ec24a05 (the counted cap-7 code) they differ only by the grasp
  closing-stroke files and 2 lines of `JackalArm5V3.cs`, neither of which touches a drive.
- Counted bundles:
  - cap 2: `artifacts/stage31-cap2-counted-f2a/c_seed{11,22,33}`;
  - cap 7: `artifacts/stage31-cap7-seed{11,22,33}-int21`.
- Caps 8 and 9 are **not counted** (`docs/stage31/k0_readout.md` rows 8–9). I read the latest reference runs read-only:
  `artifacts/stage31-ref-veh-c-r4/s31-c{8,9}-s{11,22,33}` in lane E's worktree (`lane-e-a1024c`, head 86f397ce). Their
  `summary.json` lists only 4 of the 6 runs.

## The answer in five lines

1. **Jackal arm, gripper and wheels: one drive per DOF, nothing added.** Every DOF is a single `ArticulationDrive` bounded by its
   own `forceLimit`:
   - arm yaw / shoulder / elbow / wrist pitch / wrist roll: 30 / 50 / 40 / 15 / 6 N m;
   - fingers: 20 N;
   - wheels: 20 N m, as velocity drives.

   No `jointForce`, `AddForce` or velocity write reaches the Jackal in a benchmark build. So the total per DOF is the drive,
   bounded by construction (assuming PhysX honours `forceLimit`, as in the humanoid audit).
2. **None of these limits is preregistered.** They live only in code and code comments. The contract's
   `ArticulationLink.torque_limit_nm` (`src/scenelab/contracts/v3/actors.py:117`) is not read by the Unity build, and no bundle
   manifest declares the values. No cap 2/7 bundle logs drive force. Telemetry has per-link pose and velocity only.
3. **The grasp joint is unbreakable.** `breakForce` and `breakTorque` are both ∞ (`ContactGatedGraspV3.cs:253–254`). The held
   object's load goes through the arm drives (bounded), but the pad–object bond is a perfect grip, not limited by the 20 N
   fingers. For a ≤ 0.5 kg object this is plausible: two 20 N pads hold 4.9 N of weight at μ ≥ 0.12.
4. **Car: motor and brake torque are bounded by formulas.**
   - motor: ≤ 0.267 × m N m per wheel (360 N m at the default 1,350 kg; 3.05 m/s² of drive);
   - brake: ≤ 0.569 × m N m per wheel (768 N m; a 6.5 m/s² request);
   - steering: ±10°, **with no rate limit**;
   - parking brake: 6,000 N m, during the pre-roll only.

   None of these is a documented limit. The documented and checked quantities are the measured a_cal 6.182 m/s² and t_lat 0.03 s
   (`config/stage31_vehicle_envelope.json`) and the executed lateral acceleration ≤ 3 m/s², which the verifier recomputes from
   telemetry (`predicates.py:1541`). The telemetry agrees with the motor bound: the two runs that start from rest reach
   +3.03 / +3.04 m/s².
5. **Forces outside the actuators in caps 8 and 9.**
   - **The rolling start** (DEC-81, `CarRollingStartV3.cs:14–15`): one velocity write at t = 0, which gives the car ½mv² (67.5 kJ
     at 10 m/s). It is declared, allowlisted, and recorded in `episode_receipt.rolling_starts`. It loses 3% of the speed in the
     first 0.08 s (10.0 → 9.70 m/s).
   - **The scripted pedestrian placeholder:** its velocity is rewritten every step (`ScriptedCrossingV3.cs:98–108`). That is an
     unbounded drive if anything strikes it.
   - **A WheelCollider artefact at standstill:** a final 20 ms deceleration of 9.0–12.7 m/s², above μg ≈ 9.8 m/s², while the
     speed falls from 0.2–0.35 m/s to 0. It changes the stopping distance by a few millimetres.

## 1. Jackal (caps 2 and 7)

| DOF | Drive (stiffness, damping, `forceLimit`) | Other actuation | Where |
|---|---|---|---|
| Arm yaw | 600, 45, **30 N m** | none | `JackalArm5V3.cs:124`, `SetDrive` 599–615 |
| Shoulder | 1500, 120, **50 N m** | none | :125 |
| Elbow | 1000, 80, **40 N m** | none | :126 |
| Wrist pitch | 300, 25, **15 N m** | none | :127 |
| Wrist roll | 60, 8, **6 N m** | none | :128 |
| Fingers (prismatic, 2) | 4000, 180, **20 N** | none | `ConfigureFinger` 555–572, `SetFingerDrive` 618–627 |
| Wheels (4) | velocity drive: stiffness 0, damping 50, **20 N m**, `jointFriction` 0.05 | none; `JackalDriveV3` ramps the commanded speed at ≤ 1.0 m/s² up and ≤ 2.0 m/s² down | `SceneLabV2/Runtime/Jackal/JackalBody.cs:90–94`, `JackalDrive.cs:127–138`, 163–178; `JackalDriveV3.cs:102–116` |

**Sizing in the code comment** (`JackalArm5V3.cs:117–123`): worst-case holding torques are 11 / 6 / 2.2 N m (shoulder / elbow /
wrist pitch) with the 0.4 kg object, fully extended, against limits of 50 / 40 / 15. These are the comment's numbers; no run
measures them.

**Wheel torque is not the binding limit.** 4 × 20 N m / 0.098 m is 816 N, about 36 m/s² on a ~22 kg robot. Acceleration is limited
by the command ramp and by tyre friction, not by the force limit.

**Other force paths, searched in every runtime file under `Runtime/` and `SceneLabV2/Runtime/Jackal`:**
- **`WaterEntryControllerV3`** applies planar `AddForce` and `AddTorque` (`WaterEntryControllerV3.cs:460–497`). It is attached
  only by the PlayMode tests (`WaterEntryPlayModeTests.cs`), never by `SceneBuilderV3`, so no benchmark build contains it. The gate
  scan allowlists it as a "placeholder-body water-entry controller" (`HumanoidGateCoverageV3Tests.cs:130`).
- **`BuoyancyV3`** applies buoyancy and drag (`AddForceAtPosition`, `AddTorque`, `BuoyancyV3.cs:181–197`). This is the declared
  water model, validated by S-BUOY (still open at ±3% per the runbook), not an actuator.
- **The grasp `FixedJoint`** (`ContactGatedGraspV3.cs:200`, `breakForce` and `breakTorque` = ∞ at 253–254).
- **Per-link damping on the arm:** `linearDamping` 0.2 and `angularDamping` 0.8.

**What the counted bundles log.**
- Cap 2: `telemetry/actors.csv` has the pose and velocity of the chassis, the wheels, every arm link and both pads at 50 Hz;
  `joint_events.jsonl` has the grasp; `metrics.json` has `arm_elbow_lower_limit` and `arm_elbow_upper_limit` (range, not force).
  No drive force, no limit declaration.
- Cap 7: `metrics.json` has the route, water and goal fields. No actuator field.

## 2. Car (caps 8 and 9)

| Quantity | Code | Bound | Documented? |
|---|---|---|---|
| Mass | `body.mass = FloatAt(actorSpec, "mass_kg", 1350)` (`CarControllerV3.cs:117`) | 1,350 kg in the reference runs (no `mass_kg` in the car actor spec) | plan: 1,200–1,500 kg |
| Motor torque, per wheel, all 4 wheels | `clamp(a, ±6.1) × m × 0.35 / 8` (682–705); negative when over speed | ≤ 0.267 m: 320 / 360 / 400 N m at 1,200 / 1,350 / 1,500 kg, i.e. 3.05 m/s² of drive | no |
| Brake torque, per wheel | `m × 6.5 × 0.35 / 4 × ABS scale ≤ 1` (710–733); holds without ABS below 1 m/s | ≤ 0.569 m: 683 / 768 / 853 N m (a 6.5 m/s² request) | the measured a_cal 6.182 m/s² only |
| Parking brake | 6,000 N m (75), pre-roll only (284–290) | released at t = 0 | DEC-81 |
| Steering | front wheels, ±10° (791), from a lateral-acceleration command clamped at ±2.8 m/s² (783), written every step | **no rate limit** | the task limit of 3 m/s² lateral acceleration, recomputed from telemetry (`verify_v3/predicates.py:1541`) |
| Tyres | forward curve: extremum μ 1.0 at slip 0.4, asymptote 0.8; sideways: 1.0 at 0.2, asymptote 0.8 (179–195) | | no |

**Logs and metrics.**
- The bundles log no wheel torque and no steering angle.
- `metrics.json` has:
  - `brake_decel_target_m_s2` (the request);
  - `max_forward_slip`: **the last braking step's value, not an episode maximum** (`MaxForwardSlip = maxSlip` at 732);
  - `lateral_acceleration_m_s2`: **the planned quintic peak, 2.245, a constant** (`LateralAccelerationPeak`, 890), not a
    measurement;
  - `rolling_start_*`.
- The verifier's own lateral acceleration (executed, from chassis telemetry) is the real check.

**Measured chassis acceleration** (telemetry, 20 ms differences, `stage31-ref-veh-c-r4`):

| Run | Release (commanded → speed at 0.02 / 0.08 s) | Max drive acceleration | Braking (steady) | Last 20 ms before standstill |
|---|---|---|---|---|
| c8 s11 / s22 / s33 | 10.0 → 9.78 / 9.70 m/s | 1.1–1.2 m/s² | −6.4 to −6.5 m/s² | −12.7 / −11.3 / −9.0 m/s² (from 0.32 / 0.29 / 0.20 m/s) |
| c9 s11 | 9.0 → 8.78 / 8.73 m/s | 1.2 m/s² | −6.4 m/s² | −9.0 m/s² (from 0.20 m/s) |
| c9 s22 / s33 | **no rolling start: from rest** (0.06 m/s at 0.02 s); no `rolling_starts` in the episode receipt, no `rolling_start_*` metrics | **3.03 / 3.04 m/s²** (= the motor bound, 3.05) | −6.4 m/s² | −10.1 / −10.9 m/s² |
| controls (6) | as their task run | | −5.2 to −5.4 m/s² | −8.7 to −11.3 m/s² |

- The steady braking matches the 6.5 m/s² request and the measured a_cal.
- The final-step spike is above the tyre curve's μ·g ≈ 9.8 m/s². It is the WheelCollider catching the car at a few tenths of a
  m/s. Over 20 ms from ≤ 0.35 m/s it moves the stop point by at most a few millimetres.
- c9 s22 and s33 of r4 did not get a rolling start. I did not investigate why; that is lane A's or C's run, not a counted bundle.

**Forces outside the car's actuators.**
- **Rolling start:** `CarRollingStartV3.Apply` (`CarRollingStartV3.cs:12–25`) writes the chassis velocity and the wheel spin once,
  at the release (`CarControllerV3.cs:295–306`). It is declared (DEC-81) and allowlisted by the gate scan
  (`HumanoidGateCoverageV3Tests.cs:126`). The verifier's kept-speed rule reads speeds after t = 0 (`predicates.py:1689–1712`), so
  the 3% release loss counts against the car, not for it.
- **`ScriptedCrossingV3`** (the labelled interim pedestrian) sets its planar velocity every step. It is not the car's force. A
  pass requires zero car–pedestrian contact, so it cannot change a pass. In a strike, though, it would behave as an immovable
  driver, so the strike's impulse would not be physical.

## 3. Verdicts

| Capability | Verdict | Why | Fix I would assign |
|---|---|---|---|
| **2** (counted f2a s11/22/33) | **Within the configured limits by construction; cannot be checked against a preregistration, because none exists** | single drives, no added force (§1); limits only in code; nothing logged | (a) Preregister the arm, finger and wheel limits (doc + `build_manifest`/actor manifest, with a source for "small research arm") before RC1, owner C. (b) Log `driveForce` per DOF per step for the Jackal like the humanoid change (B's `s31-b/joint-torque-cap`), plus a fail-closed `actuator_within_limits` predicate, owner C with E. (c) Declare the unbreakable grasp joint as a modelling assumption, with the grip check (2 × 20 N × μ ≥ m(g + a)). |
| **7** (counted int21 s11/22/33) | **Same as 2** | the same Jackal; wheel drives only; the water forces are the declared buoyancy model | as for 2, owner D; keep `WaterEntryControllerV3` out of benchmark builds with a test (it is test-only today) |
| **8** (not counted) | **Motor and brake within code-derived bounds; no documented limit to compare against** | motor ≤ 0.267 m, brake ≤ 0.569 m N m per wheel; steady braking −6.4 to −6.5 m/s²; the rolling start is declared and recorded | (a) Document the car's actuator limits (motor and brake torque per wheel, steering angle and **rate**) in the vehicle envelope, owner A. (b) Add a steering-rate limit, or log the steering angle per step and check its rate. (c) Make `max_forward_slip` an episode maximum and rename `lateral_acceleration_m_s2` to `planned_…`, or drop it. (d) Log wheel motor and brake torque per step. |
| **9** (not counted) | **Same as 8; the executed lateral acceleration is verified (≤ 3 m/s²)** | steering has no rate limit; two r4 runs have no rolling start | as for 8; also find out why r4 c9 s22/s33 started from rest, before any counted run |

**K0 relevance.** No finding here is like the humanoid's summed torque. Every Jackal and car actuator is a single bounded command,
and no counted pass relies on force beyond it. The gap is documentation and evidence: there are no preregistered actuator limits
for the Jackal or the car, no logged actuator effort, and two misleading car metrics.
