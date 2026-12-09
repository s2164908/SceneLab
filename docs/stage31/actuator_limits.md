# Jackal and car actuator limits (Stage 3.1 lane C, an AI agent; for the K0 preregistration)

The Jackal arm, gripper and wheels (capabilities 2 and 7) and the car (capabilities 8 and 9) are driven by single bounded
commands. **None of these limits is preregistered today**: they live only in code and code comments (the contract's
`ArticulationLink.torque_limit_nm` is not read by the Unity build, and no manifest declares them). This note lists them as the
code has them, with the file and line, a one-line physical reason, and what the bundles log, so the operator can preregister them
at K0 in the way `humanoid_limits.md` does for the humanoid. Sibling of `humanoid_limits.md`. Source of the audit:
`docs/stage31/actuator_audit_jackal_car.md` (lane S2, `s31-s2/actuator-audit` 2ec4d200); line numbers below were re-read on
`int/stage31` 2b5d0dca (integration 72).

**Every value below is read from code, to be preregistered at K0.** The "class of ..." justifications are reasoning by the agent
about plausible hardware, **not measurements and not citations**; the operator must confirm or replace them before the K0
signature.

## Jackal arm (capabilities 2 and 7), `Runtime/Arm/JackalArm5V3.cs`

| DOF | force limit | stiffness / damping | line | physical reason |
|---|---|---|---|---|
| arm yaw | 30 N m | 600 / 45 | :124 | swings a ~4 kg arm about the mount; sized to the arm's inertia, not to a rigid mount |
| shoulder | 50 N m | 1500 / 120 | :125 | worst-case holding torque 11 N m with the 0.4 kg object fully extended (code comment :117-123) |
| elbow | 40 N m | 1000 / 80 | :126 | worst-case holding torque 6 N m |
| wrist pitch | 15 N m | 300 / 25 | :127 | worst-case holding torque 2.2 N m |
| wrist roll | 6 N m | 60 / 8 | :128 | turns the tool about its axis only |
| fingers (2, prismatic) | 20 N each | 4000 / 180 | :568-570 (`ConfigureFinger`), :623-625 (`SetFingerDrive`) | two 20 N pads hold a 0.5 kg object (4.9 N) at a friction coefficient >= 0.12 |

Basis: the limits are "the class of a small research arm" (code comment :122): the holding torques are 4.5x to 6.8x below them
(50/11, 40/6, 15/2.2), so the drives are never limit-bound in a pick-and-place; the whole arm is 4 kg on a 22 kg robot, so a
limit near these keeps the reaction torque on the chassis below what the wheels' friction holds (about 40 N m, comment :117-119).
The holding torques are the comment's own numbers; no run measures them.

## Jackal wheels, `SceneLabV2/Runtime/Jackal/JackalBody.cs`

| quantity | value | line | physical reason |
|---|---|---|---|
| wheel drive (4, velocity drive) | stiffness 0, damping 50, force limit 20 N m, joint friction 0.05 | :90-94 | 4 x 20 N m / 0.098 m wheel radius = 816 N, about 36 m/s^2 on a 22 kg robot: not the binding limit |
| commanded-speed ramp | <= 1.0 m/s^2 up, <= 2.0 m/s^2 down | `JackalBody.AccelerationMS2` / `DecelerationMS2`, used at `JackalDriveV3.cs:104-105` | acceleration is limited by this ramp and by tyre friction, not by the force limit |

## Grasp joint (modelling assumption), `Runtime/Grasp/ContactGatedGraspV3.cs`

The grasp is a `FixedJoint` created only on two-pad contact (:200) with **`breakForce` and `breakTorque` = infinity (:253-254)**:
the pad-object bond is a perfect grip, not limited by the 20 N fingers. This is a **modelling assumption**, valid for an object of
at most 0.5 kg (the benchmark's boxes are 0.4 kg): the grip check is 2 x 20 N x mu >= m (g + a), which at 0.5 kg and
g + a = 9.81 m/s^2 needs mu >= 0.12. The load itself goes through the arm drives, which are bounded.

## Car (capabilities 8 and 9), `Runtime/Vehicle/CarControllerV3.cs`

Four `WheelCollider`s of 0.35 m radius, 25 kg each (:169-171); chassis mass 1,350 kg (:20, :117; the plan allows 1,200 to 1,500 kg).
Torques scale with the mass `m` of the actor.

| quantity | bound | line | physical reason |
|---|---|---|---|
| motor torque, per wheel, all 4 | <= 0.267 m N m (320 / 360 / 400 N m at 1,200 / 1,350 / 1,500 kg) | :694-699: `clamp(a, +-calibratedDecel 6.1) x m x 0.35 / (2 x 4 wheels)` | 3.05 m/s^2 of drive (a mid-sized car's 0 to 100 km/h in about 9 s); about 49 kW at 12 m/s |
| brake torque, per wheel | <= 0.569 m N m (683 / 768 / 853 N m): a 6.5 m/s^2 request, slip-limited by a simple ABS | :712-733: `m x brakeDecel 6.5 x 0.35 / 4 x scale <= 1` | dry-asphalt passenger-car braking is of the order of 8 to 9 m/s^2; the measured, frozen a_cal is 6.182 m/s^2 (`config/stage31_vehicle_envelope.json`) |
| steering | +-10 deg at the two front wheels, from a lateral-acceleration command clamped at +-2.8 m/s^2 | :779-796 | a 3 m/s^2 lane change needs a few degrees at 8 to 12 m/s (atan(a x 2.7 m / v^2): 6.7 deg at 8 m/s) |
| **steering rate** | **no limit today; proposed 30 deg/s at the road wheels (implemented by K2, see below)** | (new) | the planned quintic needs at most about 19 deg/s at 8 m/s; a passenger car's road wheels turn at tens of degrees per second |
| parking brake | 6,000 N m per wheel, **pre-roll only**, released at t = 0 | :75, :289 | holds the car still while the episode is not running (DEC-81 rolling start); not an actuator of the episode |
| tyres | forward: peak mu 1.0 at slip 0.4, asymptote 0.8; sideways: 1.0 at 0.2, asymptote 0.8 | :179-195 | dry asphalt |

Forces that are not the car's actuators: the **rolling start** gives the car 1/2 m v^2 once at t = 0 (`CarRollingStartV3.cs`, one
velocity write, allowlisted by the gate scan, recorded in `episode_receipt.rolling_starts`); the labelled interim pedestrian
(`ScriptedCrossingV3.cs`) sets its planar velocity every step and is not part of the car.

## What the bundles log, and what changes by K2 (Thu 5 Nov)

Today the bundles log the pose and velocity of every link and wheel at 50 Hz, the grasp joint events and some metrics; **no drive
force, no wheel torque and no steering angle**, so no run can show it stayed within the limits above. By K2, runtime:

1. **Jackal:** log `driveForce` per DOF per step for the arm joints, the two fingers and the four wheels (as the humanoid change on
   `s31-b/joint-torque-cap` does), with the declared limits in the actor manifest; lane E adds a fail-closed
   `actuator_within_limits` predicate.
2. **Car:** log the four wheel motor and brake torques and the steering angle per step; the same predicate checks them against
   the table above and the steering **rate** against the proposed 30 deg/s.
3. **Steering-rate limit:** 30 deg/s at the road wheels, applied where the steering is written (:793-796); the executed lateral
   acceleration stays verified by the verifier (<= 3 m/s^2) and the limit is checked on a lane-change run (it must not turn a clear
   quintic into a late one).
4. **Metrics:** `max_forward_slip` becomes an episode maximum (today it is the last braking step's value, :732);
   `lateral_acceleration_m_s2` is renamed `planned_lateral_acceleration_m_s2` (it is the planned quintic peak, a constant;
   the measured acceleration is recomputed by the verifier from telemetry).
