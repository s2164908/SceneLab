# Cap 5 control: the backward recoil after the latched goal stop (lane S1, an AI agent, 29 Oct 2026)

For lane B and the manager. This follows `docs/stage31/cap5_control_arrival.md`. It is offline: no worker time.

**Evidence** (B's runtime 8c724be6: latched goal stop, cross-track steering):
- `goalstop/artifacts/stage31-goalstop2/{cap5-s11,s22,s33,s41,s42,s43,s44, cap6-s11,s22,s33}/control`, stand-balance ON;
- `goalstop-off/artifacts/stage31-goalstop-off/cap5-s22/control`, stand-balance OFF.

Both folders are under `/data/scenelab-tmp/lane-b/`.

**Method.** The whole-body centre of mass (CoM) is computed from the 15 link poses in `telemetry/actors.csv` and `rotations.csv`. It uses the builder's masses and collider centres: the foot centre is (0, −0.0375, +0.045), the shin's −0.175 and the forearm's −0.13; every other link is centred on its origin. The CoM velocity is a central difference at 50 Hz.
- The capture point is CoM + v/ω, with ω = √(g/h) and h the CoM height above the ankles, as in the gait's own `CapturePointX`.
- Ankle and hip torques come from `humanoid_steps.jsonl`.

The tables are saved in the shared notes folder: `s1-goalstop2-recoil-2026-10-29.txt` and `s1-goalstop2-s22-trace-2026-10-29.txt`.

## Answer in brief

**The recoil starts in the walk's last braking step, before the stand takes over.**
- The swing foot's target is planned once, at lift-off, from the speed at lift-off: x = v/ω ahead of the hip.
- The stance brake keeps slowing the body during the swing. So the foot lands **beyond** the capture point the body has at touchdown.
- The body stops short of its own stance foot, with the CoM 0.04–0.16 m behind the ankles, and falls backward.
- The walk, still running at zero command, needs 2–3 backward catch steps. Over that time the body travels 0.04–0.29 m.
- Stand balance takes over only after the catch: its entry gate correctly refuses a capture point behind the heel.
  - It then adds a smaller drift of −0.08 to +0.07 m while it brings the capture point to its own reference (the foot centre).

**The fix is in the hand-over, not in the stand law.** While the walk's command is zero, re-aim the swing foot at **every** step of the swing so that the **foot centre lands under the current capture point**.
- This is the step that brings a linear inverted pendulum to rest over the foot.
- The body then arrives in the stand with the capture point at the stand's own reference. That is inside the entry gate, so the stand has nothing to correct.
- No tuned constant and no stop-offset change.

## 1. The s22 recoil, step by step

Stand-balance ON, goalstop2:

| t (s) | CoM z | CoM v (m/s) | CP − ankle midpoint | Feet | Event |
|---|---|---|---|---|---|
| 26.54 | 29.883 | +0.73 | +0.21 | split 0.47 m, right foot ahead | Last full step, planned at about 0.85 m/s |
| 26.65 | 29.945 | +0.42 | +0.05 | closing | **Goal stop latched**; ramped command → 0 |
| 26.74 | 29.968 | +0.13 | **−0.12** | together (0.01) | CoM **0.155 m behind** the ankles; the capture point is past the heel (heel −0.065), so no ankle torque can hold it |
| 26.80 | 29.974 | ≈ 0 | −0.18 | together | CoM peak, 0.026 m before the goal |
| 26.82–27.34 | → 29.768 | −0.07 → −0.51 | −0.21 → −0.15 | backward catch steps | Walk at zero command. The stance ankle pushes forward at its 60 N m clamp, a knee reaches −240 N m and the stabiliser saturates at 80 N m (27.10–27.18). The body still falls back |
| 27.58 | 29.694 | −0.22 | +0.03 | caught | Capture point back over the feet |
| 27.63 | 29.686 | −0.06 | +0.08 | 0.14 m split | **Stand-balance entry** (both ankles' torques equal from here on) |
| 27.63–29.0 | → 29.608 | −0.05 to −0.10, → −0.01 | +0.08 → +0.02 | — | The stand brings the capture point to its reference; 0.08 m more drift |
| 30.0 | 29.604 | — | — | — | End: the pelvis is 0.40 m short |

- **Recoil from the peak to stand entry:** −0.288 m.
- **Drift inside the stand:** −0.082 m.

## 2. All ten runs: the touchdown error predicts the recoil

"At v ≤ 0.15" is the first frame after the stop command where the CoM speed is ≤ 0.15 m/s, i.e. the end of the walk.

| Run | CoM − ankle at v ≤ 0.15 | CP − ankle | Lowest CoM v | Recoil, peak → stand entry | Drift in the stand | Final along error |
|---|---|---|---|---|---|---|
| cap5 s22 | **−0.155** | −0.117 | −0.51 | **−0.288** | −0.082 | −0.398 |
| cap5 s44 | −0.102 | −0.073 | −0.44 | −0.202 | −0.048 | −0.236 |
| cap6 s22 | −0.097 | −0.068 | −0.43 | −0.172 | −0.042 | −0.075 |
| cap6 s11 | −0.087 | −0.046 | −0.38 | −0.154 | −0.044 | −0.070 |
| cap5 s11 | −0.073 | −0.044 | −0.42 | −0.150 | −0.032 | −0.121 |
| cap6 s33 | −0.036 | +0.005 | −0.26 | −0.140 | −0.001 | −0.061 |
| cap5 s43 | −0.086 | −0.048 | −0.19 | −0.063 | −0.031 | −0.146 |
| cap5 s41 | −0.005 | +0.033 | −0.20 | −0.066 | −0.007 | +0.002 |
| cap5 s33 | +0.005 | +0.046 | −0.02 | −0.065 | +0.065 | +0.140 |
| cap5 s42 | −0.010 | +0.026 | −0.03 | −0.036 | +0.015 | +0.081 |

- **Seven of the ten end the walk with the CoM more than 3 cm behind the ankles.** The four largest touchdown errors give the four largest recoils. s43 is the one exception: −0.086 m gave only a 0.063 m recoil.
- **When the capture point is over the feet at the end of the walk** (s33, s41, s42), the recoil is at most 0.07 m and the run ends within ±0.14 m.

**Stand-balance OFF, s22 (goalstop-off):** it ended the walk the same way.
- CoM 0.096 m and capture point 0.072 m behind the ankles; recoil 0.13 m to a final along error of −0.177 m.
- That fits the ON relation above (cap6 s11: −0.087 → −0.154).
- The OFF run stopped from 0.28 m/s instead of 0.38, because the runs diverge from the pre-roll on. So this one sample does not show stand balance making the recoil larger.
- The old stiff stand also drifted backward at up to 0.16 m/s after entry (27.4–27.9).

**Verdict:**
- Stand balance does not cause the recoil.
- Its entry gate is right to refuse a capture point behind the heel: no stand can hold that.
- Its later drift is the second-order part.

## 3. Mechanism in the code (`HumanoidGaitV3.Walk`, 8c724be6)

**The plan.**
- `footTargetM` is planned **once per step**, at lift-off (`if (!_stepPlanned)`):
  - `x = sign(v) · √(max(0, v² − va²) · legLength / g)`;
  - `va = apexFraction · desiredSpeed`;
  - `footSpeedGainS = 0` for the walk.
- With a zero command, `x = v/ω`. That is the linear-inverted-pendulum step that brings the body to rest over the foot, **for the speed at touchdown**.

**What happens during the swing.**
- The stance leg keeps braking: thrust = −v · 150, clamped at −60 N m on the ankle, plus the hip. A swing lasts 0.22–0.70 s.
- The touchdown speed is therefore well below the lift-off speed. In s22 the speed fell from 0.73 to 0.13 m/s between 26.54 and 26.74.
- The foot lands at the capture point of the lift-off speed: about 0.1 m too far forward.

**The hand-over.**
- With the command at zero and the speed under 0.15 m/s, `Step()` asks the stand-entry gate (`StandGate`).
- The gate refuses a capture point below −0.03 m, so the walk goes on stepping at zero command.
- The signed placement (`v < 0` → foot behind) catches the backward fall only one step later, by which time the body has picked up 0.2–0.5 m/s.

## 4. The fix: re-aim the stopping step at the capture point every step

In `Walk`, after the lift-off plan block and before `targetRel` is used:

```csharp
// Stopping (zero ramped command): the swing foot goes where the body comes to rest. The foot centre lands
// under the current capture point, re-aimed every step of the swing: the stance brake keeps slowing the body
// during the swing, so a target planned once at lift-off lands beyond the touchdown capture point and the
// body falls back off its own stance foot (S1, goalstop2 s22: CoM 0.155 m behind the ankles, 0.29 m recoil).
if (desiredSpeed < 0.05f && comValid && jumpState == 0 && !_landWorldSet)
{
    float hipX = Vector3.Dot(hip[swing].transform.position, _heading);
    footTargetM = Mathf.Clamp(CapturePointX() - p.standFootCentreM - hipX, -p.footMaxM, p.footMaxM);
}
```

**Why this is the principled hand-over:**
- It places the foot centre (ankle + `standFootCentreM`, 0.045 m) under the capture point. That is the stand law's own reference `cRef`, and +0.045 m lies inside the entry window [−0.03, +0.10].
- So the stand starts where it wants to be. It has nothing to correct, which also removes most of the 0.03–0.08 m stand drift.
- It is the same rule the walk already uses at lift-off (x = v/ω), applied to the live state instead of a stale one.
- **No new constant.** It uses `CapturePointX()` and `Omega()` from the stand balance and the existing `standFootCentreM`.
- **No change to the stop trigger or the offset.**
- **Scope:** only steps with a zero ramped command. That means goal stops, and the end of cliff and shoreline stops after the brake ramp reaches zero. Walking at speed is unchanged.

**What to log** (one field each in `humanoid_steps.jsonl`, so the next bundle shows the hand-over directly instead of through a reconstructed CoM):
- `foot_target_m`;
- `capture_point_m` (CP − ankle midpoint);
- `gait_mode` (walk / stand / stand_balance);
- the step count.

## 5. Acceptance

**Same ten evidence runs, then the hazard runs** (the cliff and shoreline stops end through the same zero-command steps):
- At the end of the walk (CoM v ≤ 0.15), CP − ankle midpoint in [−0.03, +0.10] in every run. Today 6/10 fall outside.
- Recoil from peak to stand entry ≤ 0.07 m (today up to 0.29 m).
- End-position spread well below today's sd of 0.15 m; every control within 0.25 m.
- Hazard runs: stop gaps and the upright-for-3-s check unchanged; no new stand-gate give-ups (`standGateGiveUpS`).

**If the touchdown error stays negative:** the swing cannot reach a target that moves within one swing (the IK lerp from `_swingStartX`). Then also hold the final swing open until the foot is within 0.02 m of the target: `minStepS` is the floor today. Change this only if the logged `foot_target_m` against the actual ankle shows it.

## Model oddity (not a cause; for the manager)

**The thigh and upper-arm boxes are centred on their joints, not hung below them.**
- In `PhysHumanoidV3.Link` the rule "limbs hang below their joint" (`box.center = (0, −size.y/2, 0)`) applies only when `joint == RevoluteJoint`.
- The thighs and upper arms are spherical joints, so their boxes are centred on the joint. The saved `episode.unity` confirms it: `link:thigh_l` has m_Center (0, 0, 0) and size 0.37 m. `shin_l` is (0, −0.175, 0).

**The effect:** the 7.5 kg thigh's centre of mass and collider sit at the hip, half inside the pelvis. The lower half of the thigh has no collider. The same holds for the upper arm.

**Every calibration and the signed limits used this body,** so changing it is a re-sign, not a fix for K1. It should be recorded as a known model property: it shifts the leg's inertia and puts the CoM about 3.5 cm higher than hung thighs would (15 kg × 0.185 m / 78.4 kg), plus about 0.7 cm from the upper arms. It is not the cause here.
