# Humanoid joint-torque audit (lane S2, an AI agent, 29 Oct 2026)

For the manager and the operator's K0 decision on whether the counted humanoid capabilities (4, 5, 6) stay counted. It follows
S1's finding (`docs/stage31/hurdle_feasibility_senior.md` §2.5): the logged hurdle-run joint torques exceed the preregistered limits
(`docs/stage31/humanoid_limits.md`: hip 260, knee 240, ankle 160 N m; shoulder pitch / abduction / axial 55 / 45 / 45, elbow 45,
wrist 20). This audit is read-only. No Unity run was made and no lane's code was changed.

**Sources.**
- Code: `int/stage31` d91ed9ce (integration 67). `UnityProjectV3/Assets/SceneLabV3/Runtime/Humanoid/` is byte-identical at
  d9aa184a (the cap-4 r6 code commit). Since 024d8207 (the counted 5/6 checkout) it differs only by the cap-4 arm files
  (`StandingReachV3.cs`, `HumanoidArmKinematicsV3.cs`) and an audit-logging change in `PhysHumanoidV3.cs` (`side_contact_normal_ns`); `HumanoidGaitV3.cs` is unchanged.
- Counted bundles:
  - cap 4: `artifacts/stage31-cap4-merged-r6/seed{11,22,33}` (on int);
  - caps 5 and 6: `artifacts/stage31-hum-counted-cap{5,6}-s{11,22,33}` (each with `control/`) on `origin/s31-b/counted-56` 3eaa74c5.
- S-HUM2 and the hurdle spikes: `artifacts/stage31-hum-spike-{run8,run9,fresh1..5,hur*,r31..r44}` on `origin/s31-b/torque-gait` 3b0b0bdb.
- Reconstruction: `scripts/stage31_joint_torque_recon.py` on this branch. It uses only the standard library. The inputs were
  extracted with `git archive origin/s31-b/counted-56 …`, and its output is in §3.

## The answer in five lines

1. **The joint torque is not bounded by the preregistered limit wherever the gait adds a `jointForce` to a drive.** Each joint gets an
   `ArticulationDrive` (PD, `forceLimit` = the limit) plus a separately clamped `jointForce`:
   - stance hip: up to 2 × 260 = 520 N m;
   - stance ankle: 160 + 60 = 220 N m (walk) or 160 + 150 = 310 N m (run profile);
   - stance knee: 240 + 2.6 N m (run profile) or 240 + 312 N m (hurdle jump).

   Only the stand path, the swing leg and the arms are single drives bounded by `forceLimit`. `verify_v3` does not check joint
   torque at all.
2. **No counted bundle logs joint torque.** `humanoid_steps.jsonl` carries the stabiliser, momentum and contact impulses only, and the
   S-HUM2 traces (`run8`, `run9`) have their columns but zero rows. The applied torque cannot be read back from any bundle, but it
   can be logged in future runs. Unity 6000.3.25f1 exposes `ArticulationBody.driveForce`, `GetDriveForces` and `GetJointForces`
   (checked in the editor's `UnityEngine.PhysicsModule.xml`).
3. **Cap 4: within the leg limits by construction. The wrist cannot be certified.** The humanoid stands throughout (pelvis speed
   ≤ 0.064 m/s), so every leg joint is a single drive at its limit. The arms use drives of 45 N m, but the wrist (forearm roll)
   drive is configured at **30 N m against the preregistered 20** (`StandingReachV3.cs:34`). Wrist torque is not logged; the static
   demand of the 0.4 kg box is about 0.75 N m.
4. **Caps 5 and 6: within the limits wherever they can be reconstructed. Double support cannot be.** I reconstructed the torques
   from the 50 Hz link telemetry by inverse dynamics, over the 36–38% of walking frames that are single support with the swing foot
   airborne:
   - stance hip ≤ 160 N m net, ≤ 215 N m allowing the full stabiliser either way (limit 260);
   - swing hip ≤ 163 N m;
   - stance ankle ≤ 140 N m by the code bound on the measured joint rates (limit 160);
   - knee: drive only, ≤ 240 by construction.

   The stance-hip sum could still exceed 260 in double support, which is unobservable here. Old 1.5 m/s runs under the earlier
   150 N m limit exceeded it only there, by ≤ 20 N m, in 6 of 2,295 samples.
5. **S-HUM2 and the run profile exceed.** In the steady run-up, before any hurdle, the same profile and code log stance-hip peaks
   of 317–322 N m in every fresh1–5 and hur13 run, and exceed 260 in 13–14 of 91 hur13 run-up samples. That is **+22% to +24%
   over 260**. The knee logs 242.6 N m (+1%). The ankle logs up to 175 N m while accelerating and 198–227 N m overall in the
   hurdle runs (+24% to +42%). The run8/run9 traces themselves have no
   rows, so S-HUM2's own torques are an inference from the same controller.

## 1. What torque reaches each joint (code at d91ed9ce)

All references are to `UnityProjectV3/Assets/SceneLabV3/Runtime/Humanoid/`.

**Mechanism.** `HumanoidGaitV3.Drive` (`HumanoidGaitV3.cs:883–901`) writes an `ArticulationDrive` with `stiffness = kp`,
`damping = kd` and `forceLimit = limitNm`. PhysX applies that drive implicitly. `Drive` also returns an *estimate*
`clamp(kp(target − q) − kd·w, ±limit)` computed from the pre-step state (line 900): that estimate is what the spike traces log, not a
read-back. Separately, `jointForce` (an `ArticulationReducedSpace` generalised force) is added to the joint. Nothing clamps the
**sum** of the drive and the joint force.

| Joint, phase | Drive (`forceLimit`) | Added `jointForce` | Worst case of the sum (code) | Lines |
|---|---|---|---|---|
| Hip pitch, swing | PD, 260 (`swingHipLimitNm`) | 0 | 260 | 667–668 |
| Hip pitch, stance | damping only (kd 15), 260 | `clamp(hipTau + cancel + pitchFeedback, ±260)`, where `cancel = −1.0 ×` the swing-hip estimate (`reactionCancel`, line 97) | **520** | 704–714 |
| Hip yaw, stance | damping only (kd 80), 80 | `stanceYawTau`, ±80 | 160 (no preregistered hip-yaw limit) | 657–664, 713 |
| Knee, swing / stand / flight | PD, 240 | 0 | 240 | 669–670, 365–366, 836–844 |
| Knee, stance | PD, 240 | `−push`: `kneePushNm` (0 by default; **2.607** in the run profile, line 153) or `jumpKneePushNm × jumpScale` (240 × ≤ 1.3) | 240 walk; **242.6** run; **552** jump | 716–736 |
| Ankle, swing / stand / flight | PD, 160 | 0 | 160 | 672–673, 842–843, 367–374 |
| Ankle, stance | damping only (kd 6), 160 | `ankleTau`: ≤ `ankleThrustMaxNm` (60 walk; **150** run), ≤ `ankleBrakeMaxNm` 60, `pushoffNm` (0 walk; 106.5 run), or `jumpAnklePushNm × jumpScale` (160 × ≤ 1.3) | **220** walk; **310** run; **368** jump | 694–702, 737–743 |
| Shoulder / elbow / axial / wrist (gait arms, caps 5/6) | 45 / 45 / 45 / 20 | 0 | within | 748–776, 849–879 |
| Shoulder / elbow / axial (cap 4, `StandingReachV3.DriveArm`) | 45 | 0 | within (shoulder pitch limit 55) | `StandingReachV3.cs:32`, 603–633 |
| **Wrist roll (cap 4, `StandingReachV3.DriveWrist`)** | **30** | 0 | **30 > 20** | `StandingReachV3.cs:34`, 588–600 |

**What else acts at a joint.** None of the following is actuator torque.
- **Joint-range constraint reactions:** hip pitch −100°/+35°, hip yaw ±25°, knee 0–140°, ankle ±35°
  (`PhysHumanoidV3.cs:1469–1532`). Their reaction torques are unbounded.
- **The locked hip abduction:** a constraint torque.
- **Per-link `angularDamping` 1.0 and `linearDamping` 0.05** (`PhysHumanoidV3.cs:1155–1156`, 1306–1307): a small velocity drag on
  each link, not a joint torque.
- **The DEC-61 pelvis stabiliser:** `AddTorque` on the pelvis, separately bounded.

Whether `forceLimit` is a hard cap is taken from Unity's documentation ("the maximum force this drive can apply"). No run in the
evidence measures it.

**Which path each capability runs.**
- **Cap 3** uses `ApplyRunProfile` when commanded ≥ 2 m/s (`PhysHumanoidV3.cs:398–401`).
- **Caps 5 and 6** walk at the default parameters, commanded at 1.2 m/s (each counted `job.json`, `command.speed_m_s`), with no
  gait override.
- **Cap 4** calls `gait.Step(dt, 0)` (`PhysHumanoidV3.cs:241`). It stays in `Stand` while the forward speed is ≤ 0.25 m/s
  (`HumanoidGaitV3.cs:261–265`), and the measured pelvis speed never exceeds 0.064 m/s in any of the three r6 seeds
  (`speed_m_s` in `humanoid_steps.jsonl`). `Stand` sets every leg `jointForce` to 0 (lines 826–846).

So the summed-torque problem is confined to the stance hip and stance ankle in caps 5 and 6 (walk), and to the stance hip, knee and
ankle in cap 3 (run and jump).

## 2. What the bundles log

| Bundle | Per-joint torque logged? | What is there |
|---|---|---|
| cap 4 r6 s11/22/33 (`artifacts/stage31-cap4-merged-r6/seed*`) | **No** | `humanoid_steps.jsonl` per 5 ms: `stabiliser_nm`, `momentum_ns`, `contact_impulse_ns`, speed, tilt; `telemetry/actors.csv` and `rotations.csv`: per-link pose, COM velocity, world angular velocity and rotation at 50 Hz; `contacts.jsonl` begin/end events; `humanoid_manifest.json` declares `joint_torque_limits_nm` |
| cap 5 / cap 6 counted s11/22/33 and their `control/` (`origin/s31-b/counted-56`) | **No** | the same fields |
| S-HUM2 `run8` (160 traces), `run9` (48 traces) | **No**: each `trace_*.json` has the columns `hipT0`, `kneeT0` but **0 rows**; `shum1_summary.json` has no torque field | summaries only (speed, falls, stabiliser mean/p99/max) |
| hurdle spikes `fresh1..5` | leg 0 only (`hipT0`, `kneeT0`), 0.1 s sampling | estimate (drive PD estimate + `jointForce`), not a read-back |
| hurdle spikes `hur2`, `hur4`, `hur6`, `hur8`, `hur10`, `hur13` | both legs, hip, knee and ankle, 0.02 s sampling (`series_*.csv` in hur13) | estimate as above |

**What is missing.**
- The applied drive force and the applied `jointForce` per DOF per physics step, for both legs, the hips' yaw and the arms.
- The verifier predicate that would compare them with `joint_torque_limits_nm`.

**Recovery.**
- *From future runs:* `ArticulationBody.driveForce` (the drive force in reduced coordinates from the last step) plus the
  `jointForce` the gait set gives the actuator torque per DOF. `ArticulationBody.GetDriveForces` reads the whole tree in one call.
  Both exist in 6000.3.25f1 (`…/Editor/Data/Managed/UnityEngine/UnityEngine.PhysicsModule.xml`, lines 57 and 364).
- *From the existing bundles:* only by inverse dynamics on the telemetry (§3). This recovers the net joint torque (actuator plus
  any range-limit reaction) averaged over 40 ms. It works only where the subsystem has no unknown external force.

## 3. Caps 5 and 6: reconstruction from the counted telemetry

**Method** (`scripts/stage31_joint_torque_recon.py`):
- **Link model.** Link masses, box sizes and centres of mass are taken from the builder (`PhysHumanoidV3.cs:1150–1270`, collider
  centres at 1360–1366). Box inertia is used; the pelvis is a 25 kg sphere of r 0.17 m.
- **Kinematics.** Accelerations are central differences of the logged COM velocities (velocity convention checked: residual
  0.18 m/s against the COM derivative, 0.40 m/s against the pose derivative). Swing and stance come from the foot contact intervals
  in `contacts.jsonl`, with a 20 ms margin.
- **Swing hip and knee.** Newton–Euler on the swing leg (thigh, shin, foot) about the hip joint, projected on the pelvis lateral axis,
  for frames where the swing foot has no contact.
- **Stance hip.** Newton–Euler on the upper body (pelvis, torso, head, both arms) about the hip axis. Both hip joint forces act on
  that axis, so in the pitch component the two hips' torques sum to that dynamics minus the stabiliser's pitch part. Subtracting the
  swing-hip torque leaves the stance hip. The stabiliser's direction is not logged, so its logged magnitude (≤ 80 N m) is added as
  an uncertainty band.
- **Stance ankle.** The code bound `min(160, 6·|ω_ankle|) + 60` evaluated on the measured foot-shin joint rate (default walk
  parameters: kd 6, ankle thrust and brake ≤ 60).
- **Self-check.** The swing hip and swing knee are pure drives, so they must stay ≤ 260 and ≤ 240. They do: ≤ 163 and ≤ 67 N m.

**Results** (maximum magnitude per episode, N m):

| Episode | Walking frames | Stance-hip frames reconstructed | Swing hip | Swing knee | **Stance hip, net** | Stance hip, with the ±stabiliser band | Stance ankle bound |
|---|---|---|---|---|---|---|---|
| cap5 s11 | 580 | 215 (37%) | 95.3 | 39.9 | **117.5** | ≤ 170.0 | ≤ 119.3 |
| cap5 s22 | 597 | 216 (36%) | 101.5 | 41.3 | **143.0** | ≤ 194.0 | ≤ 121.7 |
| cap5 s33 | 606 | 217 (36%) | 111.9 | 45.3 | **147.2** | ≤ 202.7 | ≤ 128.2 |
| cap6 s11 | 721 | 259 (36%) | 100.5 | 40.8 | **130.2** | ≤ 176.6 | ≤ 122.9 |
| cap6 s22 | 692 | 246 (36%) | 98.5 | 37.0 | **105.1** | ≤ 167.0 | ≤ 116.8 |
| cap6 s33 | 722 | 275 (38%) | 136.3 | 53.4 | **160.3** | ≤ 195.1 | ≤ 117.4 |
| cap5 s11 control | 1,331 | 480 (36%) | 112.6 | 46.7 | 122.9 | ≤ 187.2 | ≤ 139.6 |
| cap5 s22 control | 1,327 | 477 (36%) | 107.4 | 44.5 | 125.5 | ≤ 198.4 | ≤ 122.9 |
| cap5 s33 control | 1,317 | 483 (37%) | 111.9 | 47.6 | 145.4 | ≤ 187.5 | ≤ 128.3 |
| cap6 s11 control | 1,431 | 542 (38%) | 112.2 | 46.6 | 151.9 | ≤ 198.4 | ≤ 128.5 |
| cap6 s22 control (bridge) | 1,425 | 534 (37%) | 163.1 | 66.6 | 149.2 | ≤ 215.0 | ≤ 128.1 |
| cap6 s33 control | 1,446 | 544 (38%) | 108.6 | 42.3 | 150.5 | ≤ 199.8 | ≤ 122.8 |
| **limit** | | | 260 | 240 | **260** | 260 | **160** |

**What this does not cover.**
- **Double support and the 20 ms around each touch-down and lift-off** (together 62–64% of walking frames). There the trailing leg's swing
  PD can push against the ground, and the stance hip's `cancel` follows it (up to 260 + damping). The two hips' torques cannot be
  separated there.
- **Peaks shorter than the 40 ms difference window.**

**Old walking evidence.** The only walking-speed traces with torque columns use the earlier 150 N m limits (`r31`, `r40`, 1.5 m/s,
0.1 s sampling). They exceeded 150 only on the stance leg, in double support (`contacts` = 2–3) near the stop: 4 of 812 samples in
r31 (max 163) and 2 of 1,483 in r40 (max 170).

**Lane B's answer (29 Oct).** No walking run at 260/240/160 logs joint torque. `artifacts/stage31-hum-spike-lim1` (walking at
0.8–1.5 m/s at those limits) has `trace_*.json` files with empty `rows`. Lane B is adding `joint_torque_nm` (estimate) and
`joint_torque_readback_nm` (per DoF) to every `humanoid_steps.jsonl` row on `s31-b/joint-torque-cap`, which is not pushed yet.

Lane B's read-back uses `GetJointForces`. That should be checked: `GetJointForces` reads the generalised joint forces and may not
include the implicit drive force. The drive part is `driveForce` / `GetDriveForces`, so the applied torque is drive force plus joint
force per DoF.

## 4. Cap 3 run profile and S-HUM2 (evidence on `origin/s31-b/torque-gait`)

Logged values are the gait's estimates (§1), sampled at 0.1 s (fresh) or 0.02 s (hur13). Physics runs at 5 ms, so these maxima are
lower bounds of the estimate's own peak.

| Run | Hip (limit 260) | Knee (240) | Ankle (160) | When |
|---|---|---|---|---|
| fresh1..5 (`trace_f*_20*.json`, leg 0) | 316.8 / 321.6 / 319.4 / 316.8 / 321.6 | 240.4 – 242.6 | not logged | these peaks are at t = 2.0–3.7 s (3.3–8.9 m), in the steady run-up before take-off (3.39 m/s); every exceedance is on the stance leg |
| hur13 r41 / r79 / r136 (`series_*.csv`) | 396.3 / 404.5 / 352.1 overall; **≤ 320.8 in the run-up** (2.0–3.8 s: 14, 14, 13 of 91 samples > 260) | 242.6 / 242.6 / 242.3 | 198.0 / 186.1 / 186.5 overall; ≤ 142.7 in the run-up; > 160 while accelerating (t ≤ 1.94 s, ≤ 175) and at the hurdle (t 4.56–4.82 s) | |
| hur2 / hur4 / hur6 / hur8 / hur10 | 327 / 370 / 372 / 335 / 375 | **530** (hur2, jump push) / 243 / 243 / 243 / 243 | 205 / 167 / 195 / 227 / 218 | whole series |
| run8 / run9 (S-HUM2) | **not logged** (0 rows) | not logged | not logged | the gait at the run9 commit (581df24b) has the same stance sum and the same profile values (`thrustMaxNm` 345.2, `ankleThrustMaxNm` 150) |

- **The knee's 242.6 N m** is exactly the drive limit plus the run profile's `kneePushNm` 2.607.
- **The hip's ~300–320 N m** matches a saturated swing-hip estimate (260) cancelled on the stance hip, plus about 40–60 N m of
  stance damping (kd 15 × 3–4 rad/s).

## 5. Verdicts

| Capability | Verdict | By how much / why |
|---|---|---|
| **4** (r6 s11/22/33) | **Legs: within by construction. Wrist: cannot tell, and the configured drive limit violates the preregistration.** | Stand only, so each leg joint is one drive with `forceLimit` = its limit. Shoulder, elbow and axial drives are at 45 (≤ 55/45/45/45). The wrist roll is configured at **30 N m against 20**; it is not logged; the static load of the 0.4 kg box is about 0.75 N m |
| **5** (counted s11/22/33) | **Within the limits where reconstructable; cannot be certified.** | Stance hip ≤ 147 N m net (≤ 203 with the stabiliser band); controls ≤ 145 (≤ 198); ankle ≤ 140; knee ≤ 240 by construction. Double support and the transition margins (62–64% of walking frames) are not observable, and the code allows up to 520 N m there |
| **6** (counted s11/22/33) | **Same as 5.** | Stance hip ≤ 160 N m net (≤ 195); controls including the bridge ≤ 152 (≤ 215); ankle ≤ 129 |
| **S-HUM2** (run8/run9) | **Exceeds (inferred; its own traces are empty).** | The same profile and summing code log stance-hip peaks of 317–322 N m in the steady run-up: **+22% to +24% over 260**. The knee is +2.6 N m (+1%). The ankle is ≤ 143 in the steady run, up to 175 while accelerating (+9%) and 198–227 overall in the hurdle series (+24% to +42%) |

## 6. What would close it (for the manager to assign; not done here)

1. **Summed clamp in the gait.** For each DOF: `jointForce ≤ limit − |drive estimate|`, or move the push into the drive target. Where
   the push is part of the profile, re-tune it. This changes cap 3's running (S1 §3 already assumes it). For caps 5 and 6 the
   reconstruction suggests little effect outside double support.
2. **Log the applied torque.** Add per-step `driveForce` and `jointForce` per DOF (legs, hip yaw, arms, wrist) to
   `humanoid_steps.jsonl`. Add a fail-closed predicate `joint_torque_within_limits` in `verify_v3/humanoid.py` against
   `joint_torque_limits_nm`, with an explicit tolerance, and a hip-yaw limit added to the preregistration if the yaw is kept.
3. **Cap 4 wrist:** `WristForceLimitNm` 30 → 20 (lane C's `StandingReachV3.cs:34`), or preregister 30 with a source.
4. **Re-run** the counted 5/6 seeds (and their controls) and the three cap-4 seeds with (2), so the counted claim rests on logged
   torque, not on this reconstruction.
