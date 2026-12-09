# Capability 3 hurdle: senior feasibility analysis (lane S1, an AI agent, 29 Oct 2026)

For the operator's K0 decision (readout item 11, `docs/stage31/k0_readout.md`). Read-only on lane B's work; no Unity run was made
for this document.

**Sources.**
- Body and controller: `UnityProjectV3/Assets/SceneLabV3/Runtime/Humanoid/PhysHumanoidV3.cs` (`PhysHumanoidBuilderV3`,
  `ConfigureJointLimits`) and `HumanoidGaitV3.cs` at `int/stage31` 773303f5.
- Limits: `docs/stage31/humanoid_limits.md`.
- Verifier: `src/scenelab/verify_v3/hurdle.py`.
- Lane B's evidence:
  - `origin/s31-b/torque-gait` 3b0b0bdb: `artifacts/stage31-hum-spike-*`, extracted read-only.
  - `origin/s31-b/hurdle-docs` e9687910: `docs/stage31/humanoid_hurdle_fallback.md` (the hur17 and hur18 rows are quoted from it).
  - `origin/s31-b/cap3-stop` 845c1eae: DEC-83, cap 3 ends at landing + 2.5 s.
- Model: `scripts/hurdle_feasibility_model.py` on this branch (standard library only; `python3 scripts/hurdle_feasibility_model.py`,
  about 50 s). Its output is in the appendix.

## The answer in five lines

1. **A clean clear is not excluded by physics at clamp 80 under the preregistered limits, but only with a different gait.** The binding
   constraint is the **hip limit of 260 N m**. It sets a minimum hurdle-crossing swing of **0.30–0.39 s** at 3.0–3.4 m/s, and that swing
   is hip-limited. Fitting a swing that long into a run at ≥ 3.0 m/s needs **flight phases of at least 0.07–0.09 s per step**. The stance
   loads that implies (peak 2.1–2.7 body weights, knee 150–210 N m, centre of pressure within 8–10 cm of the ankle) are inside the knee and
   ankle limits.
2. **Lane B's gait cannot clear at any height, and the evidence shows why.**
   - It is a double-support skim: both feet within 2 cm of the ground in 84–95% of samples, no airborne sample, a 0.14 s step and swing.
   - At 0.14 s the cheapest swing that clears needs about **6× the hip and knee limits**. So the controller lifts the foot by folding the
     knee, which pitches the toe down 45° or more.
   - The toe then strikes the hurdle, the contact sensor takes the hurdle top for ground, and the robot **steps onto the hurdle with both
     feet**.
   - Near the hurdle the pitch demand rises to 200–400 N m. The steady run already uses a median 69 of the 80 N m clamp.
3. **Height is not the lever.** Under the same model a 0.05 m hurdle of the canonical 0.30 m depth still needs a swing of at least 0.24 s.
   That matches hur16: 0 clean clears at every height from 0.05 to 0.25 m.
4. **Promising approach:** a spring-mass (Raibert-style) running controller for the last strides:
   - real flight phases;
   - trunk pitch carried by the stance hip, not by the stabiliser;
   - a "high-knee" swing that keeps the shank within 35° of vertical over the hurdle, so the ±35° ankle can hold the foot level;
   - contact sensing that never takes the hurdle for ground.

   This is a new controller, not more tuning. A bounded plan with a go/no-go at K1 is in §3. My judgement is that success by K2 is
   unlikely, though not hopeless.
5. **Recommendation for K0:** freeze the task truth unchanged (0.25 m canonical, keep the full 0.10–0.30 m range, clamp 80). Make
   "capability 3 fails honestly per plan §10" the plan of record. Optionally authorise the bounded senior experiment. Do **not** narrow
   the height range: it buys no pass and cannot be undone.

## 1. First-principles feasibility

### 1.1 The body (from the builder)

| Item | Value | Source / note |
|---|---|---|
| Total mass | 78.4 kg | builder; manifest `mass_kg` |
| Rigid trunk (pelvis 25 + torso 19 + head 4.5, fixed joints) | 48.5 kg (62%) | the trunk cannot bend; pitch inertia of trunk + arms about its COM 3.15 kg m² (model) |
| One leg (thigh 7.5, shin 3.1, foot 0.9) | 11.5 kg | |
| Hip → knee → ankle → sole | 0.37 / 0.35 / 0.075 m | standing pelvis origin 0.875 m, hip 0.795 m, whole-body COM 0.903 m |
| Foot box | 0.28 m long: toe 0.185 m ahead of the ankle, heel 0.095 m behind; 0.19 m wide | collider centre 0.045 m ahead |
| Thigh centre of mass | at the hip joint | the thigh is a spherical-joint link whose box collider is centred on the joint, so Unity's automatic COM puts the mass there. **Assumption: automatic COM is on** (no code sets it). Sensitivity below |
| Joint ranges | hip pitch −100° (flexion) to +35°, hip yaw ±25°, **hip abduction locked**; knee 0–140°; **ankle ±35°, pitch only** | `ConfigureJointLimits` |
| Joint torque limits | hip 260, knee 240, ankle 160 N m | preregistered |
| Stabiliser | pitch/roll torque on the pelvis, clamp 80 N m (ceiling 100) | DEC-61 |

Two structural facts matter later:
- **No hip abduction.** Feet cannot be placed sideways, so lateral balance in single support rests on the foot width and the stabiliser's
  roll torque.
- **Ankle range ±35°.** The foot can be held level only while the shank is within 35° of vertical.

### 1.2 Geometry of a clean clear

- **Sole height.** The sole must be ≥ 0.30 m (0.25 m + 0.05 m margin) whenever the foot box overlaps the 0.30 m hurdle depth. With a level
  foot that needs the ankle at ≥ 0.375 m. If the foot is pitched toe-down it needs more (model):

  | toe-down pitch | 0° | 10° | 20° | 30° | 45° |
  |---|---|---|---|---|---|
  | ankle height needed | 0.375 | 0.406 | 0.434 | 0.457 | 0.484 m |

  The foot pitches toe-down by however far the shank is swung back beyond 35° from vertical. Lifting the foot by folding the knee (heel to
  buttock) is fast but swings the shank far back. Lifting the knee in front keeps the shank near vertical but needs a large, slow hip
  flexion of the whole leg.
- **Centre of mass.** A jump is not needed. A hip at 0.70–0.76 m, the measured running height (pelvis 0.80–0.83 m in hur13), reaches every
  required foot pose within the joint ranges. The flight phases in §1.4 lift the COM by only 0.6–1.1 cm.
- **Footprint.** The foot must pass a ground span of 0.30 + 0.28 m (hurdle depth + foot length) above the clearance height. That span is
  fixed by the depth (grammar range 0.20–0.40 m), not by the height.

### 1.3 Minimum swing time under the torque limits

The model is a planar two-link swing leg (thigh; shank + foot). It hangs from a hip moving at constant speed v and constant height. The foot
leaves the ground at rest and lands at rest. The model searches 4,860 trajectory shapes (stride, ground-speed profile, lift height, rise
and fall timing) and, for each, bisects for the shortest swing that clears the hurdle (foot box with the ankle-range pitch, and shin)
with hip ≤ 260 N m and knee ≤ 240 N m.

| v (m/s) | hip height (m) | minimum swing (s) | peak hip / knee (N m) | peak hip power (W) |
|---|---|---|---|---|
| 3.0 | 0.70 | 0.391 | 253 / 60 | 2,002 |
| 3.0 | 0.73 | 0.351 | 251 / 116 | 1,979 |
| 3.0 | 0.76 | 0.295 | 260 / 143 | 2,495 |
| 3.4 | 0.70 | 0.374 | 242 / 81 | 2,685 |
| 3.4 | 0.73 | 0.316 | 254 / 134 | 2,363 |
| 3.4 | 0.76 | 0.318 | 260 / 69 | 1,795 |

- **The minimum-time swing is hip-limited in every case** (hip at 93–100% of 260 N m; knee at most 60% of 240).
- **Thigh COM sensitivity.** With the thigh COM at mid-thigh (0.185 m) instead of the hip, the minimum swing grows to 0.39 s at both
  speeds (hip 0.73 m).
- **Margin sensitivity.** Without the 0.05 m margin (sole ≥ 0.25 m: the verifier's bare no-contact rule) it is 0.276 s.
- **No power limit is preregistered.** The ~2–2.7 kW peaks are allowed as the limits are written.

**By hurdle height** (v 3.0 m/s, hip 0.73 m, sole ≥ height + 0.05 m):

| height (m) | 0.05 | 0.10 | 0.15 | 0.20 | 0.25 |
|---|---|---|---|---|---|
| minimum swing (s) | 0.242 | 0.251 | 0.262 | 0.276 | 0.351 |

**Lane B's 0.14 s swing.** At hip 0.70–0.73 m no shape clears the hurdle in 0.14 s at all. At 0.76 m the cheapest clearing shape needs hip
1,549–1,560 N m and knee 920–930 N m, **about 6× the limits**.

### 1.4 Stance and flight budget

In a running stride each swing spans the other leg's stance plus the two flights around it: swing = stance + 2 × flight.
- **Stance length.** It is bounded by how far the hip can travel over a planted foot: ≤ 0.44–0.71 m of sweep at hip 0.76–0.70 m, so
  ≤ 0.13–0.24 s at these speeds.
- **Flight needed.** For the minimum swings above: **≥ 0.070–0.094 s per step**, take-off vertical speed 0.34–0.46 m/s.
- **Stance loads.** Mean vertical ground force 1.32–1.72 body weights; half-sine peak 2.07–2.70 bw (1,595–2,077 N).
- **Knee.** At a stance knee flexion of 30° the peak load needs 148–193 N m; at 40° it needs 196–255 N m. So at the fastest/highest case
  (3.4 m/s, hip 0.76 m) stance knee flexion must stay below about 40°.
- **Ankle.** The centre of pressure must stay within 0.077–0.100 m of the ankle at peak load. This is midfoot running: push-off must
  come from the knee and hip, not the forefoot.

All of these are inside the knee and ankle limits, with modest margins.

### 1.5 Trunk pitch and roll at clamp 80

- **Stance.** The swing hip's reaction on the trunk (up to ~260 N m) can be carried by the stance hip into the ground. At the leg length,
  260 N m is ~350 N of force across the leg against 1,400 N or more of friction available at peak load (μ ≈ 0.9). The stabiliser need not carry
  it. This is how Raibert-style runners hold attitude with no external torque.
- **Flight.** There is no ground. In the first and last flight of the minimum swings, one swinging leg puts **3–12 N m s** of angular
  impulse on the trunk. An 80 N m stabiliser supplies **5.6–7.5 N m s** over the same time. So in flight the other leg (and the arms)
  must cancel part of the swing reaction, as human runners do. That is a controller requirement, not a physical limit.
- **Roll (unmeasured risk).** With abduction locked, the stance foot sits under the hip, 0.075 m from the midline. The whole-body COM
  projects only **0.02 m inside the stance foot's inner edge** (half-width 0.095 m). Single support of 0.13–0.24 s with flights has never
  been run on this body. Lane B's roll demand in the present skim gait is ~10 N m mean (fallback doc), but that gait is almost always in
  double support.

### 1.6 Verdict and assumptions

**Physically possible at clamp 80 under the preregistered limits, with thin margins. The hip limit is binding:** it forces a ≥ 0.30 s
swing, and that forces a flight-phase running gait. The model assumes:
- a planar body;
- a hip at constant height and speed during the swing;
- the foot lumped at the ankle for inertia;
- a level foot whenever the shank is within ±35° of vertical (perfect ankle tracking);
- a half-sine stance force;
- the ~1.0 angular damping on every link ignored (estimated a few N m);
- the thigh COM at the hip, an assumption still to confirm.

It gives necessary conditions, not a controller. Nothing here shows that a controller exists that reaches them on this articulation in
the time left.

## 2. Why lane B's attempts touch and fall (from the evidence)

**2.1 The run-up gait is a double-support skim.** In the three hur13 series (`artifacts/stage31-hum-spike-hur13/series_{r41,r79,r136}_101.csv`,
t = 2.0–3.8 s, measurement mode):
- speed 3.31–3.34 m/s, pelvis 0.80–0.83 m;
- **both feet within 2 cm of the ground in 84–95% of samples, never both airborne**;
- step period 0.140–0.142 s, swing-foot sole ≤ 0.024 m, ankle ≤ 0.16 m;
- stabiliser pitch mean −70 to −71 N m.

At clamp 80 the S-HUM2 run (`run9`) uses a stabiliser mean of 54–72 N m (median 69) with p99 = 80. So the steady run leans on the
external torque and leaves about 10 N m for any manoeuvre. The swing (`swingTimeS` = `minStepS` = 0.14 s in the run profile) is less than
half the 0.30–0.39 s a clearing swing needs (§1.3).

**2.2 The lead foot clears with its ankle but strikes with its toe.** At the first hurdle contact in the three near misses:

| case | t (s) | ankle above hurdle front edge (m) | ankle height (m) | lowest foot point (m) | drop below ankle (m) | implied toe-down pitch |
|---|---|---|---|---|---|---|
| r41 | 4.66 | −0.183 | 0.446 | 0.263 | 0.183 | ≈ 45° |
| r79 | 4.66 | −0.171 | 0.437 | 0.236 | 0.201 | ≈ maximum (~68°) |
| r136 | 4.68 | −0.045 | 0.454 | ~0.25 | ~0.20 | ≈ maximum |

- The ankle is 0.06–0.08 m **above** the 0.375 m a level foot would need.
- The lowest point is 0.18–0.20 m below the ankle, which is only possible with the toe pitched down by about 45° or more (the largest
  possible drop is 0.1996 m).
- "Lowest foot point" is the gait's own foot-to-surface ray height (`fh`) plus the 0.25 m hurdle top. It is consistent with a toe on or
  just above the hurdle top. It is not a direct orientation measurement: the series has no foot pitch column.
- **Cause.** In 0.14 s the only way to lift the ankle 0.3 m is to fold the knee, which swings the shank back far beyond 35°. `footFlat`
  then asks for more than the ±35° ankle range. `footFlat` is computed from the commanded, not the measured, hip and knee angles, and the
  swing ankle PD is soft (Kp 140, Kd 8).
- In hur16 the touching link is a foot in 208 of 223 contacts and a shin in 15 (`shum1_summary.json`, `hurdle_link`).

**2.3 The controller then steps onto the hurdle.**
- `SenseFeet` ray-casts with `groundMask` = Support layer, and the harness hurdle is on the Support layer
  (`HumanoidSpikeTests.cs:217` on `s31-b/torque-gait`).
- A toe within 2 cm of the hurdle top therefore counts as foot contact, and `Walk()` makes it the stance foot. In all three near misses
  the stance switches to the lead foot at t = 4.70 s while it is on the hurdle.
- **Both feet then stand on the hurdle top**: lowest foot point 0.249–0.254 m at r41 4.80–4.94 s, r79 4.82–4.92 s and r136 4.80–4.94 s.
  The robot then steps down. The swing planner's `stepUp` logic, written for bridge decks, also plans the hurdle as a step.

**2.4 Why the body falls.**
- In the last two strides the approach logic (stride equalisation, raised swing as soon as the ground probe sees the hurdle) slows the
  body from 3.3–3.4 to 2.0–2.5 m/s.
- The pitch demand rises to **−200 to −400 N m** around the crossing (hur13 `stabPitch`; lane B's fallback doc reports the same 300–400 N m
  near the hurdle).
- At clamp 80 that demand cannot be met, so the trunk pitches forward:
  - hur16 clamp 80: 35 of 35 fall at every height, most before a foot reaches the hurdle span (clearance recorded as 0.000);
  - hur17: falls at 11.3–12.2 m, at the hurdle, before or during the swing over it.
- The route-end stop fall (hur18) is now moot under DEC-83.
- In measurement mode (400 N m) the body survives the step onto the hurdle more often, but the contact has already failed the predicate.

**2.5 Side findings (not blocking this decision, but they affect any capability-3 claim).**
- **Joint torques above the preregistered limits.**
  - The logged commanded joint torques exceed the limits: hip up to 404 N m in hur13 and 316–322 N m in fresh1–5 (`hipT0`/`hipT1`);
    ankle up to 198 N m; knee 242.6 N m.
  - The stance hip adds a drive (force limit 260) to a separately clamped `jointForce` (±260). The stance knee and ankle do the same with
    the push torques.
  - If PhysX adds drive force and joint force (I believe it does; one instrumented run would confirm), the preregistered limits are not
    enforced as joint totals.
  - `verify_v3/humanoid.py` does not check joint torques.
  - This makes lane B's negative result stronger (more torque than allowed did not help). Any future positive result would need a summed
    clamp and an audited torque.
- **The fall-after-landing flag cannot be attributed.**
  - The harness flag (`_groundBodyContact`) is sticky from t = 0 and records no link or time. So "fall after landing" in all 10 no-touch
    0.05 m cases and all 5 fresh launches cannot be attributed.
  - The verifier also counts a non-foot ground contact from t = 0 (`hurdle.py`, fall window `0 <= t <= landing + 2 s`). If the skim gait
    scuffs a shin or knee during the run-up, capability 3 fails even after a perfect clear.

## 3. Most promising approach and a bounded experiment plan

**Approach.** Keep the z58 run for the run-up and switch to a dedicated hurdle-stride controller for the last 2–3 strides and the
crossing:
1. **Spring-mass running with flight.**
   - Hop height, and with it flight time, is set by stance-knee thrust (target flight ≥ 0.08 s, take-off v_z ≈ 0.4 m/s).
   - Speed is set by foot placement.
   - **Trunk pitch is set by the stance hip** (the Raibert three-part controller), so the stabiliser trims instead of carrying the load.
2. **High-knee swing** of ≥ 0.32–0.40 s. The shank stays within 35° of vertical while the foot is over the hurdle, and the ankle target
   uses measured joint angles.
3. **Flight-phase cancellation.** The two hips' torques are scheduled against each other in flight, and the arms counter-swing.
4. **Hazards are never ground.** Hurdle bodies are excluded from `SenseFeet` and from the `stepUp` probe, using the build manifest's
   hazard ids (as int 63 did for the verifier).
5. **Summed torque clamps** per joint (drive + joint force ≤ limit).

**Experiments** (my branch, serial, short Unity runs, each a single launch of the existing sweep harness):

| # | What | Cases | Pass metric | Stop rule |
|---|---|---|---|---|
| E0 | Instrumentation only, no gait change. Log each non-foot Support contact (link, t) and the summed joint torques on the z58 run at clamp 80 | 3 seeds | Know whether the run-up scuffs, and the true torque peaks | If z58 itself touches a non-foot link, report at once: capability 3 would fail regardless of the hurdle |
| E1 | No hurdle. Flight-phase run at clamp 80, summed torque clamps | ≤ 60 search + 3 fresh | ≥ 3.0 m/s over 1 s; flight ≥ 0.07 s per step; swing ≥ 0.30 s; 10 m upright (tilt < 20°); stabiliser mean ≤ 50 N m | **Go/no-go at K1 (Mon 2 Nov 18:00).** If no case reaches flight ≥ 0.05 s with stabiliser mean ≤ 50 N m, stop: not reachable by K2 |
| E2 | Hurdle 0.25 × 0.30 m at 12 m with the E1 gait + high-knee swing; hazard-aware contact | ≤ 20 variants × 5 seeds | Verifier predicates (no contact, speed before take-off, fall window to landing + 2 s); sole and shin clearance ≥ 0.05 m | Stop at K2 (Thu 5 Nov 18:00) or at the first clean clear; then 5 fresh launches (S-HUM3) |

Effort: one senior lane, about three working days, with the Unity worker used serially. My judgement of the chance of an S-HUM3 pass by
K2 is low (well under one in two). The approach is sound, but a running controller with flight on this articulation (no hip abduction,
±35° ankle, 0.02 m roll margin) has never been demonstrated here. Another sweep over the present gait family has essentially no value:
it cannot produce a ≥ 0.30 s swing or a level foot over the hurdle.

## 4. Recommendation for the K0 options

Freeze the capability-3 task truth unchanged at K0: canonical hurdle 0.25 m × 0.30 m, the full 0.10–0.30 m height range, ≥ 3.0 m/s,
clamp 80. Adopt option (a), "capability 3 fails honestly per plan §10", as the plan of record. Narrowing the height range buys no pass:
- hur16 found 0 clean clears at every height down to 0.05 m;
- the first-principles model shows height is not the binding constraint (a 0.05 m × 0.30 m hurdle still needs a ≥ 0.24 s swing against
  the gait's 0.14 s);
- it would weaken the benchmark permanently, because the range cannot be narrowed back after K0.

Raising the clamp to 100 N m does not touch the binding constraint (the hip limit and the swing time). Option (b), more effort until K2,
is worth taking only in the bounded form of §3: a new flight-phase hurdle-stride controller, a go/no-go at K1 on the no-hurdle E1
milestone, and stop at K2. More of the present parameter search is not worth it. Whatever is chosen, fix the two side findings in
§2.5 (summed joint-torque clamps with an audited torque, and attributable non-foot ground contacts), because both bear on any
capability-3 claim in the paper.

## Appendix: model output (29 Oct, `python3 scripts/hurdle_feasibility_model.py`)

```
total mass 78.4 kg; rigid trunk (pelvis+torso+head) 48.5 kg (62%); one leg 11.5 kg
standing pelvis origin 0.875 m, hip 0.795 m, whole-body COM 0.903 m; leg hip->ankle 0.72 m, hip->sole 0.795 m
swing link 2 (shank+foot): m 4.0 kg, COM 0.214 m below knee, I_c 0.0616 kg m2; thigh I_c 0.0946 kg m2 (COM at the hip)
leg inertia about the hip, straight: 1.522 kg m2
upper body (trunk + arms) 55.4 kg, pitch inertia about its COM 3.15 kg m2
minimum hurdle-crossing swing: v 3.0 hip 0.70 0.391 s | 0.73 0.351 s | 0.76 0.295 s; v 3.4 hip 0.70 0.374 s | 0.73 0.316 s | 0.76 0.318 s
lane B's 0.14 s swing: no clearing shape at hip 0.70/0.73; at 0.76 hip 1549-1560 N m, knee 920-930 N m (6.0x the limit)
stance <= 0.130-0.238 s; flight >= 0.070-0.094 s per step; stance GRF peak 2.07-2.70 bw
flight swing-hip impulse 3.1-12.2 N m s against 5.6-7.5 N m s from the 80 N m stabiliser
sensitivity (hip 0.73): thigh COM at mid-thigh -> 0.391 s (3.0 m/s), 0.388 s (3.4 m/s); sole >= 0.25 m only -> 0.276 s
by height (3.0 m/s, hip 0.73): 0.05 m 0.242 s, 0.10 m 0.251 s, 0.15 m 0.262 s, 0.20 m 0.276 s, 0.25 m 0.351 s
```

The height and sensitivity rows come from short driver runs that override `HURDLE_H`, `SOLE_NEEDED` and `THIGH_COM` (the height run also
adds lower lift heights to the shape grid); the full output is in the shared notes folder, `s1-hurdle-model-2026-10-29.txt`.
