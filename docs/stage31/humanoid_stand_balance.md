# Humanoid stand balance after a stop: diagnosis and a joint-torque design (lane S1, an AI agent, 29 Oct 2026)

> **Status (29 Oct, later):** on hold. The tip does not reproduce in the sweep harness (late40: 64 stops, 0 falls). A confirmed
> harness/episode difference comes first: the articulation's solver iterations are not serialized into episode scenes. See
> `docs/stage31/humanoid_scene_vs_harness.md`. Implement this design only if the episode cases still tip after that fix.

For lane B, who implements, and the manager. Code at `int/stage31` int 98 (78207253): `HumanoidGaitV3.Step/Stand`,
`PhysHumanoidV3.ApplyStabiliser`.

**Evidence, read-only, from lane B's bundles under `/data/scenelab-tmp/lane-b/`:**
- `int98/artifacts/stage31-cap5-counted-r2/s33`, analysed in full;
- `envtree/artifacts/stage31-hum-postfix-cap6-s301`, same signature;
- `torque-tree/artifacts/stage31-hum-torquecap-cap5-s11b`, same signature;
- seed 929 and cap 6 s308 not opened.

**Model:** `scripts/humanoid_stand_balance_model.py` on this branch (standard library, about 12 s). It is a planar legs + upper-body
model on fixed feet, with:
- the preregistered limits: 2 ankles × 160 N m, 2 hips × 247.4 N m (the hip-norm cap with 80 N m of yaw reserve);
- the sole's centre-of-pressure limits: toe 0.185 m, heel 0.095 m from the ankle.

It runs the current stand law and the proposed one. No Unity run was made.

## The answer in five lines

1. **What tips is the trunk, folding forward at the hips over legs that stay leaning.** It is not the whole body pivoting on
   vertical legs. The stand is entered with the whole body already leaning about 10° forward and moving: COM ≈ 0.125 m ahead of the
   ankles, capture point ≈ 0.18 m, which is the toe edge. The ankles are at the sole's limit and cannot bring the COM back.
2. **The current stand law then makes it worse.**
   - The hip target `−pitch` holds the thighs vertical, not the trunk. On forward-leaning thighs it pushes them back, and the
     reaction pitches the trunk forward with 20–90 N m.
   - The 80 N m stabiliser is the only thing holding the trunk. It saturates within 0.1 s.
   - B's reading (the hip drive has no stiffness in trunk pitch) is right. What gets the fall going is the stand entry.
3. **No feet-planted law can save the s33 entry state.** The model shows the current law, an ankle-only law and an ankle + hip law
   all fall from it without the stabiliser. So the fix has three parts:
   - **(a) a capture-point gate** for entering the stand, with a catch step when the gate fails;
   - **(b) the stand law below:** ankle torque places the centre of pressure from the capture point, and the hips hold the
     trunk upright by joint torque;
   - **(c) a hip strategy** when the centre of pressure saturates, and a step when even that is not enough.
4. **Ranges** (model, stabiliser off, feet flat with the CoP kept inside 80% of the sole):
   - whole-body lean at rest up to **≈ 10–11°**;
   - pushes up to **≈ 0.46–0.52 m/s forward** (36–41 N s) and **0.24–0.29 m/s backward** (19–23 N s) of COM speed;
   - trunk folding up to **≥ 44° at rest** and **33–40° while falling at 0.6 rad/s**, provided the legs are near vertical.

   Peak joint torques stay at or below 308 of 495 N m for the hips and 114 of 320 N m for the ankles. The feet, not the joint limits,
   bound the ankle strategy: the ground can give only 142 N m (toe) / 73 N m (heel) of the 320.
5. **Tests:**
   - sign unit tests;
   - late40 long stands, plus the five failing cases;
   - stands with the stabiliser OFF;
   - S-HUM0 pushes at 50 / 80 / 100 / 120% of the predicted limits;
   - regressions on S-HUM1, cap 4 (reach while standing) and caps 5, 6 and 8.

## 1. Why the body starts to drift after the stop

**The s33 time series** (`humanoid_steps.jsonl` and telemetry; link pitch = forward lean of each link's up axis, roll < 4° throughout):

| t (s) | torso pitch | thighs l / r | shins l / r | feet | speed (m/s) | stabiliser (N m) | hip l / r (N m) | ankle l / r (N m) |
|---|---|---|---|---|---|---|---|---|
| 11.80 | −0.2° | −21.7 / 5.7° | 27.3 / 16.9° | flat | 0.07 | 41 | 59 / −61 | 2 / −5 |
| 11.90 | 1.1° | −1.3 / 5.3° | 19.1 / 18.1° | flat | 0.12 | 61 | −71 / −50 | −4 / **112** |
| 12.00 | 4.5° | 4.4 / 7.8° | 13.7 / 14.5° | flat | 0.14 | **80** | −33 / −49 | 64 / 72 |
| 12.20 | 12.2° | 5.9 / 7.8° | 10.6 / 11.6° | flat | 0.09 | 80 | −28 / −37 | 58 / 52 |
| 12.60 | 24.2° | 2.9 / 5.2° | 6.8 / 8.3° | flat | 0.12 | 80 | −7 / −26 | 33 / 56 |
| 13.00 | 31.0° | 1.7 / 4.0° | 5.6 / 7.2° | flat | 0.08 | 80 | −1 / −20 | 26 / 45 |
| 13.60 | 46.3° | 1.6 / 3.7° | 4.2 / 6.4° | flat | 0.08 | 80 | 8 / −11 | 26 / 44 |
| 14.00 | 67.6° | 4.1 / 6.5° | 6.4 / 8.6° | flat | 0.22 | 80 | 10 / −11 | 46 / 75 |

**The mechanism, step by step:**
1. **The stand is entered while the body is still leaning and moving.**
   - `Step()` switches to `Stand()` when `forwardSpeed < 0.15` and both thighs are within `standLegAngleRad` (0.1 rad = 5.7°) of
     vertical (`StanceAngle` is the thigh's world angle).
   - At 11.9 s the thighs pass (−1.3° / 5.3°), but the **shins lean 18–19° forward**. The legs' ankle-to-hip chords lean about 10°
     (0.17 rad), and the body still moves at 0.12–0.14 m/s.
   - The gate checks the thighs only. It sees neither the shins, nor the COM, nor its velocity.
2. **The stand targets are a step change.** Ankle target 0 (shank square to the foot) on 14–19° shins gives up to 112 N m at once on
   the right ankle (11.90 s). The knee and hip targets also jump. Driving the legs back under a trunk that has forward momentum
   throws the trunk forward (11.9–12.0 s: trunk +3.4° in 0.1 s, about 0.6 rad/s).
3. **The ankles are at the sole's limit.** From 12.0 s the two ankle torques sum to 136–141 N m, which is the most the ground can
   give with the centre of pressure at the toe (M·g·0.185 = 142 N m). The COM is about 0.125 m ahead of the ankles and still moving
   forward, so its capture point (≈ 0.18 m) is on the toe edge. The legs therefore stay leaning (thighs 2–8°, shins 6–14°) for the
   whole fall.
4. **The hip law pushes the trunk over.**
   - `Stand()` drives each hip to `−pitch`, which holds the **thigh** world angle at 0. With the trunk free, its error is zero
     whatever the trunk does.
   - On thighs leaning 2–8° forward the drive rotates them backward, −10 to −50 N m per hip, and its reaction on the pelvis pitches
     the trunk **forward**.
   - Trunk gravity (55.4 kg at 0.238 m above the hips: 129·sin φ N m) plus that hip push exceeds the stabiliser's 80 N m from
     12.0 s on. The trunk folds: 4.5° → 31° in 1 s.
   - The rate slows at 12.6–13.2 s, as the thighs straighten and the hip push fades, then grows again as gravity takes over beyond
     about 35–45°.
5. **The other cases match.** In cap 6 s301 (14.44–14.94 s) and cap 5 s11b (11.66–12.06 s) the pattern is the same:
   - the stand starts with thighs at 4–8° and shins at 8–26°;
   - the ankles at +40 to +80 N m each, the hips at −20 to −60 N m each;
   - the stabiliser at 80 within 0.1 s, and the torso pitch climbing at 3–5° per 0.1 s.

**What the model confirms** (output section (a)). From the measured entry state (legs 0.17 rad, trunk 4.5° at 0.6 rad/s, legs
moving at 0.16 rad/s), the current law falls (trunk 45° in 0.28 s). Every feet-planted law also falls with the stabiliser off: the
capture point (0.184 m) is beyond 80% of the toe (0.148 m), so no ankle or hip torque can bring it back without a step. With
idealised legs at 0.10 rad (capture point 0.139 m, inside the margin) the proposed law with a hip strategy recovers without the
stabiliser.

**So the root cause is the transition into the stand, and the stand law's missing trunk control turns it into a fall.**

## 2. The stand balance (joint torque only; the stabiliser is not needed)

### 2.1 Limits that matter

- **The feet bound the ankle strategy, not the joint limit.** The ground's moment at the ankles is at most
  M·g·0.185 = 142 N m forward (toe) and M·g·0.095 = 73 N m backward (heel), against 2 × 160 = 320 N m of joint limit. Asking for
  more lifts a heel or a toe. Keep the centre of pressure inside 80% of the sole: **p ∈ [−0.076, +0.148] m** from the ankle line.
- **Hips:** 2 × 247.4 = 495 N m, against a trunk gravity moment of at most 129 N m. Ample.
- **Roll:** hip abduction is locked and the ankles are pitch-only, so there is no joint torque in roll at all. In double support,
  roll is passively stable: the feet span ±0.17 m laterally, enough for about 10° of lean. The stand needs no roll control; the
  stabiliser's roll trim can stay.

### 2.2 Controller

All quantities are along the route heading. `c` is the midpoint of the two ankle axes on the ground, `M` = 78.4 kg, `h` ≈ 0.83 m
(COM above the ankle), `ω = sqrt(g/h)` = 3.44 rad/s.

**(a) Entry gate (in `Step()`, replacing the thigh-only `together` test).** Enter `Stand` only when all of these hold:
- both feet are in contact and flat (pitch within 5°);
- `|v_com| < 0.15 m/s`;
- the capture point `ξ = x_com + v_com / ω` lies within **[c − 0.03, c + 0.10] m**. This leaves a third of the toe margin for the
  transition.

Otherwise keep walking at zero commanded speed. The walk's own foot placement (the orbital-energy law) is a capture step and puts
the next foot near ξ. `PhysHumanoidV3` already sums `worldCenterOfMass` and the link velocities for the audit, so x_com and v_com are
available.

**(b) Ankle (centre-of-pressure placement).**
- `p* = c_ref + (1 + k)(ξ − c_ref)`, with `c_ref` = the foot centre (ankle + 0.045 m) and `k` = 1.5. The capture point then
  converges at rate k·ω ≈ 5 s⁻¹.
- Clamp `p*` to [−0.076, +0.148] m from the ankle line.
- Total ankle torque `τ_a = −M·g·(p* − x_ankle)`, split between the feet in proportion to their measured normal load (or equally
  while both are loaded).
- Apply it as each ankle's joint force, with drive stiffness 0 and damping ≤ 5, through `CapTotal` (per foot it stays ≤ 57 N m).
- This replaces the joint-space ankle PD (`standAnkleKp` 420 to angle 0). That PD fights the COM's position on any slope, and it
  yanks the shins at entry.

**(c) Hips (trunk posture).**
- Per hip, joint force `τ_h = −½ [K_t (φ − φ_ref) + D_t φ̇]`, where φ is the pelvis/torso world pitch and φ̇ the pelvis pitch rate.
- `K_t` = 600 N m/rad and `D_t` = 90 N m s/rad in total (300 / 45 per hip). That is 4.6 × the trunk's gravity stiffness
  (129 N m/rad), giving about 8.7 rad/s and ζ ≈ 0.8.
- Drive stiffness 0 on the hip pitch axis, and `CapTotal` with `HipPitchLimit`.
- At entry, set φ_ref to the measured φ and slew it to 0 at ≤ 10°/s, so that nothing steps.
- **This is the change that removes the forward push.** The hips now regulate the trunk against the legs, instead of the thighs
  against the world.

**(d) Knees.** Keep the existing stance PD (`stanceKneeKp`, target `stanceKneeDeg`). At entry, start the target from the measured
angle and slew it at ≤ 20°/s.

**(e) Hip strategy (when the CoP saturates).**
- When `p*` is clamped, the excess `e = p*_wanted − p*_clamped` (m) sets a forward trunk lean `φ_ref = clamp(6·e, ±25°)`. Leaning
  the trunk into the fall puts a backward horizontal force on the feet and moves the capture point back.
- Return φ_ref to 0 at ≤ 10°/s once `e` = 0.
- The 25° cap keeps well clear of the verifier's 45° torso-tilt fall rule.
- The model shows its gain is small (about +1° of lean, +0.06 m/s of push) but real.

**(f) Step (when even that is not enough).** If the capture point stays outside [c − 0.076, c + 0.148] for more than 0.02 s, leave
`Stand` for one recovery step (Walk at zero command). For caps 5 and 6, budget one step (≤ 0.45 m) in the stop margin; s33 stopped
about 4 m (3.96 m at the stop) from the edge; 3.1 m was the pelvis gap mid-fall at 15 s.

**(g) Stabiliser.** Leave it on as specified (DEC-61); the design does not rely on it. Report its stand-phase mean and peak. With
this law both should be near zero in pitch.

**Sign conventions to check first.** The gait's comment: a positive hip or knee angle swings the shank backward, hip flexion is
negative, knee flexion is positive, ankle plantar-flexion is positive. A forward COM needs plantar-flexion (toes down): expect a
positive ankle joint force. A forward-pitched trunk needs hip extension of the trunk relative to the thigh. Verify both with a
±10 N m joint-force unit test (sign of the resulting angular acceleration) before any episode.

### 2.3 Gains and saturation, summarised

| Loop | Gain | Saturation | Notes |
|---|---|---|---|
| Ankle CoP | k = 1.5 (capture point converges at ≈ 5 s⁻¹) | p ∈ [−0.076, +0.148] m; ≤ 57 N m per foot | the sole bounds it; 160 N m never binds |
| Hip trunk | K_t 600, D_t 90 (total) | 247.4 N m per hip via `CapTotal`; peak use 308 total in the 30° case | φ_ref slewed ≤ 10°/s |
| Hip strategy | φ_ref = 6 rad/m × CoP excess | ±25° | returns at ≤ 10°/s |
| Gate / step | ξ ∈ [c − 0.03, c + 0.10] to enter; outside [c − 0.076, c + 0.148] for 0.02 s → step | | the main fix for the observed cases |

## 3. Recoverable range (model) and test protocol

### 3.1 Predicted ranges

Feet flat, 6 s horizon, recovery means trunk < 45° and legs < 30°. Output section (b). The "current" column idealises its legs as
vertical, so it is generous to the current law.

| Disturbance | current law + stabiliser 80 | proposed, ankle + trunk hold, stabiliser off | proposed + hip strategy, stabiliser off |
|---|---|---|---|
| Trunk tilt at rest, legs vertical | 38° | ≥ 44° | ≥ 44° |
| Trunk tilt falling at 0.6 rad/s, legs vertical | 27° | 33° | 40° |
| Whole-body lean at rest | 10.5° | 9.9° | 11.2° |
| Push at upright, forward COM speed | 0.49 m/s | 0.46 m/s (36 N s) | 0.52 m/s (41 N s) |
| Push at upright, backward COM speed | 0.49 m/s* | 0.24 m/s (19 N s) | 0.29 m/s (23 N s) |

\* The current law uses the full heel with no margin and does not watch the centre of pressure. In the real body that lifts a toe.
The proposed law trades about 0.2 m/s of backward push for flat feet. A `c_ref` nearer the ankle (+0.02 m) would balance the margins
if backward pushes matter.

At the limits the proposed law peaks at hip 162–308 N m (of 495) and ankle 114 N m (of 320), and ends with the trunk at 0.0° and
the legs at 3.9° (COM over the foot centre).

### 3.2 Test protocol (lane B; serial, short runs)

| # | Test | Cases | Pass |
|---|---|---|---|
| T0 | Sign unit tests: ±10 N m joint force at an ankle and a hip, standing, stabiliser off | 4 (EditMode/PlayMode) | angular acceleration signs as in §2.2 |
| T1 | The five failing cases rerun: cap 5 s33 and s11b; cap 6 hazard s301 and s308; stop-set 929 | 5 | upright ≥ 3 s after the stop, tilt < 10°, stabiliser pitch mean ≤ 10 N m; count gate refusals and catch steps |
| T2 | late40 long stands: 40 fresh seeds, walk then stop then stand ≥ 20 s | 40 | 0 falls; tilt < 5° from 2 s after entry; stabiliser mean ≤ 10 N m and p99 ≤ 40 N m; estimated CoP inside the 80% margin; catch-step rate reported |
| T3 | Stand with the stabiliser off: 10 s on 5 seeds, from the S-HUM0 start and after a stop | 10 | all upright (tilt < 5°). This reverses S-HUM0's "falls with the stabiliser off" criterion, so record the change honestly in the S-HUM0 row |
| T4 | S-HUM0 push-off, stabiliser off: pelvis pushes forward/backward at 50, 80, 100, 120% of the predicted limits (forward 36 N s, backward 19 N s) | 8 × 3 seeds | recover at ≤ 80%; at ≥ 100% a catch step or a fall, recorded. The 120% case doubles as the plan's demo-only "fall from a push beyond the bound" |
| T5 | Regressions: S-HUM1 walk and stop; cap 4 seeds 11/22/33 (stand + reach: the arms move the COM); caps 5, 6 and 8 counted seeds | ~12 | verdicts unchanged or better; joint torques within limits (readback) |

**Stop rule.** One retune of `k`, the CoP margin and `K_t`/`D_t` after T1–T2. If T2 still shows any fall, stop and report with the
traces instead of tuning further: fresh seeds are the selection data, as in the stop study.

## Appendix: model output (`python3 scripts/humanoid_stand_balance_model.py`, 29 Oct)

```
model: legs 21.2 kg (COM 0.561 m above the ankle), upper body 55.4 kg (COM 0.238 m above the hip, I_c 3.15), total 78.4 kg;
       whole-body COM 0.829 m above the ankle, omega 3.44 rad/s; hip limit (2 hips) 495 N m
feet: ground's largest ankle moment 142 (toe) / 73 (heel) N m in total, against 2 x 160 = 320 N m
(a) legs 0.10 rad (capture point 0.139 m): current no fall (trunk 33.5 deg); ankle only falls; ankle + hip strategy no fall (26 deg)
    legs 0.17 rad, measured (capture point 0.184 m): current falls at 0.28 s; ankle only and ankle + hip strategy fall without the
    stabiliser; proposed + stabiliser 80 survives (trunk 18.9 deg)
(b) see the table in section 3.1
(c) trunk 30 deg at rest: hip peak 308, ankle 114, recovers to 0.0 deg; lean 8 deg: hip 162; push 0.4 m/s: hip 208
```

## Implementation status (lane B, 29 Oct; DEC-94, provisional)

S1's design is built in `HumanoidGaitV3` (`GaitParamsV3.standBalance`, **on by default**; `standBalance:false` in a gait overlay restores the earlier stand). It uses joint torque only, inside the signed limits (`CapTotal`): the ankles place the centre of pressure from the capture point, the hips hold the trunk, and a step is requested when even that cannot hold.

- **Signs, measured** (PlayMode `HumanoidStandBalanceV3Tests`, a 6 N m s pitch kick in both directions, stabiliser off): ankle +1 and hip +1 hold it at 1.8 deg; the other three sign pairs fall (90 to 118 deg), and so does the earlier stand (101.7 deg). The defaults are the holding pair (`StandBalanceIsOnByDefaultWithTheMeasuredSigns`).
- **Paired cap 6 batch, seeds 301 to 308, hazard + control** (int 103 without it against int 106 with it): off 5 of 8 pass, 2 `momentum_balance`-only fails and **1 real fall** (seed 308 control, at the goal stop, max tilt 91 deg); on 6 of 8 pass, 2 `momentum_balance`-only fails (the verifier's touchdown-ramp artefact, which moves between seeds), **0 falls**, max tilt 8.8 deg over the 16 runs, torque predicate clean throughout.
- **What this does not show.** One fall in 16 runs on the off side and one case fixed: runs are not bit-reproducible across builds, so the fall could also have disappeared by chance. The confirmation is the final-runtime regression and the counted cap 5 and cap 6 runs, recorded with their run records.

## The stand at spawn holds its capture point (lane B, 30 Oct; DEC-94 amendment, approved by the manager)

**Found in cap 4** (C's counted runs on int 126, `stage31-cap4-count-int126-r1`): in seeds 22 and 33 (and briefly 11) the pelvis rested on the table and shelf for 19 to 20 s, a contact that is not allowed. The cause was the balance stand's centre-of-pressure reference, not the reach: the capture point is regulated to the ankle midpoint plus `standFootCentreM` (+0.045 m, the foot centre). The pre-roll runs the plain stand (`StepPreRoll` does not compute the centre of mass), so the balance stand took over at the first episode step and moved the body 4 to 5 cm forward from where the scene placed it (pelvis z 1.011 to 1.050 in seed 22, feet fixed). The pelvis collider is a capsule of radius 0.17 m, the table and shelf front faces are at z = 1.22 and the humanoid is declared at z = 1.0, so the new equilibrium put the pelvis surface exactly on the faces.

**Change.** A stand that begins where the body was placed (the spawn: nothing walked since, `_standFromWalk` false) HOLDS the capture point it starts with, clamped to [`standGateLoM`, `standFootCentreM`], instead of moving to the foot centre. After a walk the reference is the foot centre exactly as validated, so the walking stops are untouched. No scene value is read; it applies to every humanoid start including the caps 8 and 9 pedestrian.

**Consequence for the standing reach.** The earlier cap 4 passes had the pelvis resting on the furniture for support. With the stand held at the spawn the torso is about 5 cm further back, so the per-stance trunk lean the reach asks for is 11.5 to 15 degrees (S2's range was 5.6 to 9.4 degrees, computed for the swayed stance); the stand's lean limit (`StandLeanMaxDeg`) was therefore raised from 12 to 20 degrees (at 15 degrees: centre of mass +4.4 cm against the 0.148 m centre-of-pressure limit, hip moment 33 N m against 2 x 247 N m). The reach controller then has to be re-tuned for the new stance (C): with the hold and the 20 degree limit the three cap 4 seeds do not place yet.
