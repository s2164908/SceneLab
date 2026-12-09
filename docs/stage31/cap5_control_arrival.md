# Cap 5 control arrival: why seed 22 missed the goal, and the smallest fix (lane S1, an AI agent, 29 Oct 2026)

For lane B and the manager. This analysis is offline: no worker time was used.

**Evidence:**
- The counted int 113 bundles: `/data/scenelab-tmp/lane-b/counted113/artifacts/stage31-counted-int113/{cap5,cap6}-s{11,22,33}`. Each has `control/telemetry/actors.csv`, `control/telemetry/rotations.csv`, `control/humanoid_steps.jsonl` and `job.json`.
- The code at tree HEAD 9d65f845 (int 113), files `PhysHumanoidV3.cs` and `HumanoidGaitV3.cs`.
- The verifier predicate `_control_reached_goal`. It measures the pelvis on the last telemetry row against (declared start + 30 m along the declared yaw) = (0, 30), with a tolerance of 0.25 m. It does not check speed.

**Reproduce:**
```bash
python3 scripts/cap5_arrival_analysis.py <bundle> cap5-s11 cap5-s22 cap5-s33 cap6-s11 cap6-s22 cap6-s33
```

## Answer in brief

- **Seed 22 missed because the walk restarted after it had stopped.**
  - The route stop has no latch.
  - After the stop command, the body rocked back about 0.1 m. That is normal: three of the six int 113 controls rock back 0.12–0.15 m.
  - The rock-back put the body outside the 3 cm settle band, so `AllowedSpeed` asked to walk again, at up to 0.6 m/s.
  - The second approach overshot by 0.28 m. It began only 1.65 s before the end, so the body was still settling at t = 30 s.
- **The lateral offset is never corrected.** The gait holds yaw but has no cross-track term.
- **Smallest fix: latch the route stop at the existing trigger point.** This costs no time.
- **Second fix: B's bounded cross-track steering, as written.**
- **Do not use the latency term in B's WIP** (`s31-b`, commit 46388c36, the `goalstop` tree). It moves the stop 0.2–0.5 m short of the goal (§4).

## 1. The lateral offset

- **The perturbation did not cause it.** The control starts with the seed's perturbation (pelvis −0.013, 0.059, yaw −0.86°; first telemetry row). The gait then holds a heading of about 0°: the mean pelvis yaw is within ±0.7° in every 2 s window.
- **There is no lateral feedback anywhere.**
  - The heading hold acts on yaw only (`headingErrorRad`, swing-hip yaw drive).
  - Hip abduction is locked.
  - Nothing reads the pelvis x position.
- **So the lateral position is a random walk.** The path direction varies by ±0.1–3.2° per 2 s window.
- **Seed 22 pelvis x:**
  - +0.06 at t = 20 s;
  - +0.074 at t = 24 s;
  - +0.147 at t = 25 s;
  - +0.197 at t = 26 s;
  - +0.173 at the end.
- **More than half of the offset came in the last 2.9 m** (+0.123 m between t = 24 and 26 s). It built up during a speed surge (1.39 m/s against the commanded 1.2) and the braking.
- **The other seeds:** s11 reached +0.136 at t = 20 s and ended at −0.056; s33 ended at +0.113.

## 2. When the stop starts, and why seed 22 never stood still

**The route law (`AllowedSpeed`):**
- `remaining = 30 − along − 0.05` (`RouteStopBiasM`).
- The speed is `min(1.2, max(0.25, √(2·0.751·remaining)))`.
- The command is 0 once `remaining ≤ 0.03`, which is at 29.92 m. There is **no latch**.

**Seed 22 control timeline:**

| t (s) | along (m) | Event |
|---|---|---|
| 25.66 | ≈ 29.0 | The braking profile starts. The body is at 1.12–1.34 m/s, 0.2–0.45 m/s above the profile for the next 0.9 s |
| **26.56** | 29.923 | **Stop command** (3.44 s before the end). Speed 0.66 m/s; s11 and s33 were at 0.25 here |
| 26.8 | 30.035 | Peak: 0.11 past the trigger point |
| 27.19 | 29.917 | Rock-back puts the body below 29.92: **walking restarts** at 0.25 m/s, rising to 0.6 m/s |
| 27.8 | 29.71 | The restarted walk first keeps sliding back, then walks forward |
| **28.35** | 29.924 | **Second stop command** at 0.59 m/s, 1.65 s before the end |
| 29.0 | 30.111 | Standing; the body settles forward |
| 30.0 | 30.201 | Still moving at 0.03 m/s (the last step at ≥ 0.05 m/s was at t = 29.92) |

**It is a late stop, not stand balance holding a creep.**
- A stop needs about 2 s to settle: 1.96 s (s11), 2.04 s (s33), and 1.66–2.07 s for cap 6.
- Seed 22's second stop began 1.65 s before the end. The 0.09 m of movement after t = 29 s is the normal settling travel.
- In s11 and s33 the same phase ended 0.8–1.2 s before t = 30 s.

## 3. Margins

All six int 113 controls; caps 5 and 6 use the same route law:

| Run | Along (m) | Lateral (m) | Distance (m) | Margin to 0.25 | Stop command: t, speed | Settle (s) | Last movement before the end (s) |
|---|---|---|---|---|---|---|---|
| cap5 s11 | +0.125 | −0.056 | 0.138 | **+0.112** | 27.23 s, 0.26 m/s | 1.96 | 0.81 |
| cap5 s22 | +0.201 | +0.173 | 0.266 | −0.016 | 26.56 s, 0.66 m/s (+ restart) | 3.35 | 0.08 |
| cap5 s33 | +0.039 | +0.113 | 0.119 | **+0.131** | 26.80 s, 0.25 m/s | 2.04 | 1.16 |
| cap6 s11 | +0.107 | −0.087 | 0.138 | +0.112 | 27.83 s, 0.40 m/s | 1.66 | 0.51 |
| cap6 s22 | −0.045 | +0.046 | 0.065 | +0.185 | 27.79 s, 0.72 m/s | 1.78 | 0.43 |
| cap6 s33 | −0.074 | +0.047 | 0.087 | +0.163 | 27.72 s, 0.59 m/s | 2.07 | 0.20 |

**Travel after the stop command, from 0.25–0.72 m/s:**
- peak +0.14 to +0.20 m;
- final +0.00 to +0.20 m (the faster stops rock back more).

**Time is the tightest budget.** Cap 6 stands still only 0.2–0.5 s before the end. Any change that delays the stop command fails cap 6 first.

## 4. The fix

### 4a. Latch the route stop at the existing trigger (the necessary part)

```csharp
// in AllowedSpeed, the route block
if (remaining <= GoalStopSettleM)      // GoalStopSettleM = 0.03 (today's literal), RouteStopBiasM stays 0.05
{
    _goalStopLatched = true;           // reset in OnEpisodeBegin
}
cruise = _goalStopLatched
    ? 0f
    : Mathf.Min(cruise, Mathf.Max(RouteCreepMps, Mathf.Sqrt(2f * BrakeDecelMps2 * remaining)));
```

- **No change to the profile, the bias, the signed limits or the truth.**
- **It removes seed 22's failure mode.** No restart is possible after the normal rock-back.
- **It costs no time.** The stop command comes at the same step as today.
- **Expected final along error:** the trigger at −0.08 m plus 0.00 to +0.20 m of travel, so −0.08 to +0.12 m.
  - That equals the five int 113 controls that did not restart: −0.074, −0.045, +0.039, +0.107, +0.125.
- **Seed 22 with the latch:**
  - 29.923 m, plus 0.11 m to the peak, less a 0.12–0.15 m rock-back (the cap 6 analogues stopped from 0.59–0.72 m/s) gives about 29.90 m.
  - With a lateral offset of about 0.17 m, the distance is about 0.20 m, which passes.
  - This is an estimate; the rerun decides.
- **Worst case from the observed spreads:** √(0.125² + 0.173²) = 0.213 m, under 0.25 m.

### 4b. Cross-track steering (adds margin; B's WIP as written)

- **The parameters:** heading = base heading rotated by −0.2 rad/m × cross-track error, limited to ±0.05 rad (2.9°), slewed at 0.15 rad/s, and held in the last 1.5 m.
  - The time constant is about 4 s at 1.2 m/s.
  - The ±2.9° range is close to the yaw that the gait already absorbs from the perturbation profile (±2°; seed 33 starts at +1.9°).
- **What it fixes:** the offset built up before the last 1.5 m (s11 0.136 at 20 s; s22 0.074 at 24 s).
- **What it cannot fix:** seed 22's late drift of +0.12 m in the final 2.9 m. Expect seed 22's lateral offset to fall to about 0.10–0.14 m, not to zero.
- **It also helps the hazard run's `straight_route` limit** (≤ 0.2 m), which is not at risk today: hazard s22 is at 0.054.

### 4c. Do not add the decision latency to the goal stop (B's WIP, 46388c36)

The WIP plans the profile on `remaining − v·0.66` and latches at `remaining ≤ 0.03 + v·0.66`.

**DecisionLatencyS is the cliff envelope's upper bound, not the expected travel.**
- From 1.25–1.41 m/s, the int 113 hazard stops travelled 0.59–0.78 m. The envelope says 1.9–2.3 m.
- From 0.25–0.72 m/s, the controls travelled 0.0–0.2 m. The latency term alone says 0.17–0.48 m.

**The stop moves short of the goal:**

| Body speed at the trigger | Trigger position | Final position (+0.0–0.2 m measured travel) |
|---|---|---|
| 0.25 m/s, perfect tracking | 29.755 m | 29.88–29.96 m (along −0.12 to −0.04) |
| 0.59–0.72 m/s (three of the six int 113 controls arrived this fast) | 29.45–29.53 m | 29.45–29.73 m, a **fail** |

A model with a body lag of 0.2–0.4 s puts the WIP's trigger at 29.65–29.73 m.

**The latency term in the profile alone costs about 1.0 s** (same model), which cap 6 does not have.

**Keep from the WIP:** the latch, `_baseHeading` for the route distance and the audit, the steering, and the manifest record. **Drop** `carried` from both the trigger and the profile.

## 5. Rerun and acceptance

Rerun cap 5 s11, s22, s33 **and cap 6 s11, s22, s33**: the route law is shared, and cap 6 is counted.

**Pass criteria:**
- every control within 0.25 m, with no restart (`allowed_speed_m_s` stays 0 after the first 0);
- the last step at ≥ 0.05 m/s at least 0.2 s before the end;
- hazard runs unchanged.

**If a control still lands at 0.20–0.25 m:**
- If it is the along error: raise `RouteStopBiasM` from 0.05 to 0.10. On the five no-restart stops, that moves the mean along error from +0.03 to −0.02 m.
- If it is the lateral offset: shorten the steering hold from 1.5 m to 0.8 m.
- Change one at a time.

## Evidence oddity (not a cause)

`episode_receipt.json` → `start_poses_after_perturbation.humanoid` reads about (0, 0.874, 0) at yaw 0.001° in every int 113 run, hazard and control. But the `perturbation.entities.humanoid` block and the first telemetry row both show the perturbed pose, e.g. s22 (−0.0129, 0.0595) at −0.86°. The field records the pose before the perturbation.
