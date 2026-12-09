# Capability 4: a grasp geometry that reaches, stays clear and lands the box level (lane S2, an AI agent, 29 Oct 2026)

For lane C and the manager. Offline analysis only, no Unity run.

> **Final status (30 Oct 2026).** This document records the analysis in the order it was done, including recommendations later
> withdrawn. The design adopted for capability 4 is:
> - the int-81 **centre grip** with a **capsule forearm** collider (§7);
> - the six-residual reach IK (§1);
> - a contact target with the follower 30 mm clear, and the release along each hand's own pad normal (§8);
> - the **arch carry** (§9);
> - the **set-down pivot**, adopted by the operator as **DEC-95**: a declared simplification, introduced after the set-down failure
>   was seen (§12). It stays as adopted, with the pivot free within 2 cm of the support. A provisional amendment of 30 Oct (free from
>   the start of the Lower) was tried in recipe A and **withdrawn** the same day after 0/3 (§12, §14);
> - the box-loop anti-windup and settle-before-lower (§13). Integration 124 (pivot + wrist cap) stands at 2/3.
>
> Cap 4 by variant (dev runs, lane C): config A 2/3, pivot + wrist cap 2/3 (int 124), §13 1/3, recipe A 0/3. The base cause is the
> outboard holder's reach at the place (§15).
>
> Withdrawn:
> - the rear-edge grip of the opening recommendation and §2 to §5 (§6, §7);
> - the stance-based holder toe-in rule (§10);
> - the torsion-limited two-hand pinch (§11, §12).
>
> The model scripts named here (`scripts/cap4_grasp_model.py`, `cap4_capsule_check.py`, `cap4_arch_carry.py`) are on branch
> `s31-s2/cap4-reach` and are not integrated.

**Sources.**
- Code at `int/stage31` int 98 (78207253): `HumanoidArmKinematicsV3`, `StandingReachV3`, `PhysHumanoidBuilderV3` (colliders).
- Lane C's runs `/data/scenelab-tmp/lane-c/i95-run/artifacts/stage31-cap4-{clearance-r1,diag-*,diag3-*}`: scene poses, logged
  reach poses, reach errors.
- S1's `docs/stage31/cap4_forearm_clearance.md`.
- Model: `scripts/cap4_grasp_model.py` (numpy; project venv).
  - `--table` prints every number in §3.
  - `--fk-right "<logged pose>"` evaluates a logged pose.
  - Plain flags evaluate any other design.

## Recommendation in six lines

1. **Fix the reach IK's pad-normal sign.** `Solve` constrains only pad.y and pad.z, so with any toe-in the x-mirrored normal also
   fits, and that is a toe-*out*. Lane C's int-95 Close pose (abd90/toe25, seed 11) has the right pad at (−0.963, 0.017, 0.269)
   against a wanted (0.906, 0, 0.423).
2. **Use a rear-edge grip with the pad normal straight across, and drop the 25° toe-in.**
   - Each hand's wrist goes **30 mm behind the box's rear face** (hand target z = box centre − 0.18 m), **0.02 m below the box
     centre**. Laterally it stays as now (`HandHalfSpanM` 0.1875, squeeze as now).
   - The pads touch a **35 mm × 93 mm strip at the rear edge** of each side face.
   - The forearms lie wholly behind the box: **≥ 26 mm clear at every wrist roll, ≥ 24 mm over the whole carry**, both hands.
3. **The box lands level, but it tilts in the carry** (§6, added after lane C's first runs). Predicted tilt at the table
   **0.1°**; on the way it is 25° after a 0.2 m lift and about 44° mid-transfer. In the model every toe-in or tilted grasp I tried lands it 30–56°
   tilted (§2). The holder's rotation about its pad normal is the arm's one free DOF, and this grasp keeps it constant.
4. **Shoulder range: cap the IK at 60° for Stand, as C found, and allow ±90° from Pregrasp on.**
   - The carry needs up to 59° (holder) and 65° (follower).
   - With the stance offset 3 cm toward the shelf, the follower needs up to 79–83°.
   - The smallest joint margin anywhere on the path is 13°.
5. **Stance robustness: set the holder's toe-in from the stance before the reach.**
   - The landing tilt moves about −0.39° per mm of lateral stance offset.
   - The holder's toe-in moves it about +1.9° per degree.
   - θ_R ≈ 0.2°/mm × (stance offset from the canonical stance) nulls it: ≤ 1.4° over ±30 mm, clearance still ≥ 14 mm.
6. **Keep the real-contact gate (≤ 2 mm) and the 10 mm arm-clearance guard unchanged.** This geometry clears the guard by
   ≥ 14 mm at the canonical stance, and by ≥ 4.5 mm at a −30 mm stance.

## 1. What fails now, and why

| Design (model) | Reach (R / L) | Forearm, worst roll at the pick | Box tilt at the table | Note |
|---|---|---|---|---|
| Old grasp (int 81): toe 0, hand at the box centre | 0 / 0 mm | **−8.5 / −8.5 mm** | 0.5° | forearm on the box (S1); placed level |
| Int 95: toe-in 25° both hands | 0 / **42 mm** | not reached | not reached | the outboard (left) hand hits abduction −90° and wrist −90° |
| Toe 20° + pad tilted 40° (upper edge in), wrist −0.09 / +0.03 m | 0 / 0 mm | 41.8 / 23.1 mm | **30°** (40° about the pad normal) | clear, but lands on an edge |

**The outboard hand is the binding constraint, not the inboard one.**
- With the sign fixed, the inboard holder (right) reaches a 20–25° toe-in at the pick: residual 0, 42° from the nearest joint
  limit, worst-roll forearm clearance 15–22 mm.
- The outboard hand (left at the pick, right at the place) needs its elbow further out. With a horizontal toe-in that saturates
  abduction and the wrist even at ±90°.
- The box is joined to the right hand, and inboard and outboard swap between pick and place. So **each hand's grasp must work
  both inboard and outboard**.

**The arm has five joints, so the box tilts with the holder.**
- The IK fixes the hand position (3) and the pad normal (2). The hand's rotation **about its pad normal** is whatever the arm
  configuration gives, and the box is rigid to that hand.
- The old grasp lands level by geometry. With the forearm along z, shoulder abduction and wrist roll turn about the same axis,
  so abduction plus an equal wrist roll moves the hand on a 0.30 m circle about the shoulder without turning it.
- The canonical pick and place hand points lie on that circle to within ~1 cm. That is why int 81 placed at 1.09°.
- Every toe-in or tilt grasp I tried breaks that coincidence, and so does a 15 mm proud pad: the predicted landing tilt is
  20–56° (tables in §3).

## 2. The rear-edge grip

**Geometry** (hand frame as built; pad normal = hand x):
- **Hand target** = box centre + (±(0.1875 + outward), **−0.02**, **−0.18**) in the box/torso frame. The wrist is 30 mm behind the
  rear face (−0.15).
- **Hand box** spans z −0.24 … −0.12 relative to the box centre. Contact strip z −0.152 … −0.116 and y −0.07 … +0.03:
  27% of the pad face, a 35 mm strip at the rear edge.
- **Forearm** points forward (direction (0, ±0.1, 0.99) in the torso frame) and ends at the wrist, 30 mm behind the rear face,
  so no part of it lies over the side face at any roll.
- **Poses** at the pick (deg: pitch, abduction, elbow, twist, wrist):
  - holder R (13.8, −58.8, −98.3, −1.4, −58.8);
  - follower L (8.7, −45.5, −106.1, −9.5, −46.5).

  Twist stays near 0, so the arm stays in the fitted region of `HumanoidArmKinematicsV3` (B's FK check: 1.2–1.3 cm at 75–90°).

**Why it lands level.** The holder's forearm stays near the abduction axis, so the carry is mostly abduction plus wrist roll, which
does not turn the hand. Predicted landing tilt 0.1°, yaw 0.0°.

**Margins along the whole carry** (45 path points: lift 0.2 m, a smooth transfer, lower; the follower 4 mm clear as in `LeftSqueezeM`):

| Quantity | Value |
|---|---|
| Forearm–box, holder / follower | ≥ 27.3 / ≥ 24.0 mm |
| Forearm–box at any wrist roll (pick) | ≥ 27.3 / 26.3 mm |
| Arm links to the shelf / table | ≥ 70.5 / 83.1 mm |
| Box to the torso | ≥ 62.5 mm |
| Smallest joint margin | 13.3° |
| Largest abduction used | 59° (R) / 65° (L) |
| Largest wrist angle used | about 60–66° (the wrist trim adds up to ±34°: watch the ±90° limit) |
| Box deviation from the straight path (open-loop IK) | ≤ 15.7 mm (C's box-position loop removes it) |

**Tolerance to the grip depth.** These are worst-roll forearm clearances, holder / follower:

| Wrist position | Clearance | Landing tilt |
|---|---|---|
| 15 mm forward (z −0.165) | 12.9 / 11.0 mm | 0.6° |
| nominal (z −0.18) | 27.3 / 26.3 mm | 0.1° |
| 15 mm back (z −0.195) | 41.4 / 41.7 mm | −0.4° |

At 15 mm back the contact strip shrinks to 22 mm. **The usable window is −0.20 … −0.163 m.** C measured 0–19 mm z error at the
grasp with the old controller; the free-space bias loop should land the wrist within a few mm before the lateral close.

**Stance robustness and compensation.** The holder's toe-in is set once, before the reach, and is fixed relative to the box after
the grasp:

| Stance offset (humanoid +x) | No compensation: tilt | With θ_R | Tilt | Clearance R / L (carry) | Max abduction R / L |
|---|---|---|---|---|---|
| 0 | 0.1° | 0 | 0.1° | 27.3 / 24.0 mm | 59 / 65° |
| +15 mm | −5.6° | +3° | 0.4° | 29.8 / 27.1 mm | 59 / 60° |
| −30 mm | 11.1° | −6° | 0.7° | 23.6 / 14.5 mm | 59 / 79° |
| +30 mm | about −12° | +6.5° | 1.4° | 33.4 / 28.2 mm | 58 / 56° |

- θ_R ≈ 0.2° per mm of stance offset.
- **Better: let the controller compute θ_R with its own kinematics before the reach.** Run `Solve` on about 12 points of the
  carry for two or three trial values of θ_R, take the predicted rotation about the pad normal at the place, and use a secant
  step to zero.
- The stance is the planner's choice (plan §2: cap 4 "Planner may choose: stance pose"), so a model-compiled scene will not sit
  exactly on the canonical stance.

## 3. Alternatives evaluated

| Option | Result | Verdict |
|---|---|---|
| (a) IK limited to 60° for Stand, wider only from Pregrasp | Needed with any grasp: the rear-edge carry needs 59–65°, and up to 83° at a −30 mm stance | **Adopt** (part of the recommendation) |
| (b) Stance near the box midline | A single stance serves both pick and place, which are 0.48 m apart. Any stance leaves one hand crossing at each end, and the landing tilt is stance-sensitive | Not as the fix. The stance enters only through the θ_R compensation |
| (c) Smaller toe-in + different hand geometry | **Palm pad 25 mm proud on each inner face** with the old grasp: clearance 16.5 mm, landing level only if the stance also moves +31 mm (0.7°); without the stance shift, 14–31° | Works but is a body change (manifest, every capability) plus a stance dependence. Keep as a fallback |
| Toe-in 15–25° + pad tilted 30–40° (upper edge in) | Reachable on both hands with ≥ 18 mm, abduction 70–78°, but the box lands 30–56° tilted | Reject |
| Toe-in alone (25°) | The outboard hand cannot reach (42 mm short) | Reject |
| **(d) Rear-edge grip, toe 0, θ_R from the stance** | Above | **Recommend** |

## 4. What C would change (`StandingReachV3`, `HumanoidArmKinematicsV3`)

1. **`HumanoidArmKinematicsV3.Residuals`:** six residuals. Compare the pad normal with ±padTarget, whichever is nearer, using all
   three components (the model's `solve` does this). `Solve` then has six rows.
2. **`StandingReachV3.DriveHands`:** `handLocal = boxLocal + (sign·(HandHalfSpanM + outward), GripDownM, GripBackM)`, with
   `GripBackM` −0.18 and `GripDownM` −0.02. Keep the follower's box-frame offset logic.
3. **Pad toe:** follower `ToeIn` 0. Holder `ToeIn` = θ_R from the stance (rule or secant above), sign as in `wantedYaw` for side 1.
   The 25° default goes.
4. **IK abduction cap:** 60° in Stand (both stages), 90° from Pregrasp on. Move the Ready target over the new grasp point (z −0.18,
   0.15 m above, 0.05 m outward); at the 60° cap that needs 37–40° (R) and 48–60° (L).
5. **Keep** the real-contact gate (≤ 2 mm), the 10 mm clearance guard with reopen/retry, and the wrist trim (watch its ±0.6 rad
   against a solved wrist of ~60°).
6. **Check each run** with `scripts/cap4_forearm_clearance.py <run>/seedNN` (S1) for the measured forearm clearance, and with
   `metrics.json`'s final box tilt.

## 5. Limits of this analysis

- The model is the fitted FK of `HumanoidArmKinematicsV3` (hands rms ~1 cm, pad normals ~2 cm; B's 90° check 1.3 cm), not the
  articulation. Clearances carry ≥ 14 mm of margin above the 10 mm guard for this reason.
- The landing tilt is the most model-sensitive number: ~0.4° per mm of hand-point error.
- No contact dynamics: squeeze, friction, the pre-grasp approach path through free space, and the box's settling after release
  are not modelled.
- The scene is the canonical cap-4 task (seed 11 poses). Seeds move the box by ≤ 6 mm in x (`reach_pick_x` −0.244 / −0.242 /
  −0.238), which is within the compensation range.

## 6. Correction after lane C's first runs (rear-grip r1, 29 Oct ~16:30)

**What I missed.** §2 checked the box tilt only at the place. On the same straight lift-and-transfer path the model predicts:

| Point on the carry | Predicted tilt (seed-11 stance, θ_R 2.5°) |
|---|---|
| After the 0.2 m lift | 25° |
| Mid-transfer | 44° |
| 0.2 m above the place | 26° |
| At the place | 0.4° |

The old int-81 grasp also tilted in the model (up to 67°) and still placed 3/3.

**Lane C's runs** (`/data/scenelab-tmp/lane-c/c4-rear/artifacts/stage31-cap4-reargrip-r1`) measured 34–41° after the lift, 57–66° mid-transfer
and 12–24° during the lower. Seed 22 released at 18° and the box fell off the table.

**Model against telemetry.**
- The FK of lane C's logged commanded poses reproduces the telemetry box tilt within 2–6°:
  - lift end: 30.3° against 33.8° (seed 11), 32.7° against 38.5° (seed 22);
  - lower end: 18.6° against 12.3° (seed 11), 20.5° against 19.8° (seed 22).
- So the arm model holds. The gap is the controller's path: its lower pose is 18–20° tilted where the ideal place pose is 0.4°.

**Why the controller drifts off the ideal path with this grip.**
- With the rear-edge grip the box centre is 0.18 m off the holder's pad-normal axis, the arm's free rotation.
- So the free tilt moves the box centre. The box-position loop (`_boxBias`, up to 0.20 m) chases that motion:
  `reach_err_lift_r` 0.36 m on seed 11 shows it wound up.
- Pad-yaw steering adds about 1.9° of tilt per degree of pad yaw. Both re-configure the arm, and the tilt follows the
  configuration.
- With the old centre grip the box centre lay on the pad-normal axis, so the tilt never fed back into the box loop.

**What cannot be had.**
- No five-joint pose sequence carries the box level over the 0.48 m transfer. At the grip pose the level-preserving wrist motions
  span a plane that lies 57° from the lateral direction.
- Letting the depth float does not connect pick to place: the box drifts 15–43 cm and runs into the torso.
- A sixth DOF (wrist flexion about the pad normal) holds the box within 1–2° on a 0.08 m lift, but needs 41–70° of flexion and
  swings the forearm to within −11 to +8 mm of the box.

**So: accept the transit tilt, make the landing level, and keep the loops from feeding it.**
1. **Box-position loop.** Close it on the box point that lies on the holder's pad axis, not on the box centre: the grip point
   `box.position + box.rotation · (0, GripDownM, GripBackM)` against its target. That point does not move when the box turns
   about the pad axis. Cap the bias at about 3 cm.
2. **Pad-yaw steering.** Limit it to ±5°. The model's landing yaw error is 0.0°, and every degree of steering is about 1.9° of
   tilt.
3. **Follower.** In Lift, Transfer and Lower, follow that same grip point with a fixed torso-frame offset, at least 10 mm clear.
   Keep the pad across, because the box's x-face plane does not change under the free tilt. The box-frame offset of int 95
   rotates with the tilt, swings the follower's target by up to 0.26 m, and saturated its shoulder pitch (−55 to −86 N m).
4. **Lift height.** 0.12–0.2 m. At 0.08 m the tilted box corner passes within 3 mm of the table/shelf; at 0.05 m it collides.
5. **Release.** Release only when the measured box tilt is ≤ 5°, or after a 2 s hold, rather than on the first corner contact.
6. **Wrist.** Keep stiffness 200 N m/rad. The 20 N m saturation (−20 to −41 N m pre-clamp in the lower) came from a tilted box
   pressed onto the table, not from tracking. A softer wrist only adds roll error.

These are controller changes that I have not modelled with their loops. The model has ideal tracking. The evidence for items 1–3
is the coupling mechanism above and the logged poses.

## 7. Recommendation v2 (29 Oct ~17:15): the int-81 centre grip with a capsule forearm. This supersedes the rear-edge grip

**Why the rear-edge grip is withdrawn.** Lane C's r1 runs (`/data/scenelab-tmp/lane-c/c4-rear/artifacts/stage31-cap4-reargrip-r1`) show two
structural problems:
1. **Tilt feedback.** Its box centre is 0.18 m off the holder's free-rotation axis, so the carry tilt feeds the box-position loop
   and the pad-yaw steering (§6).
2. **Fragile overlap.** Its 35 mm contact strip is smaller than the real z tracking error. On seed 33 the right wrist was 218 mm
   behind the box centre at t = 12.0 s (target 180). The pad's front end met the rear face, pushed the box 27 mm forward and
   8 mm sideways, and no opposing pinch formed. That is the seed-33 no-joint cause.

**What the int-81 centre grip already did** (`stage31-cap4-torquecap-r1`, `origin/s31-c/cap4-torquecap-evidence`; telemetry):
- Max carry tilt 54 / 61 / 54°.
- Tilt at release 8.9 / 6.5 / 15.4°.
- Final tilt 0.0° on all three, final position 2.7 / 2.6 / 3.4 cm from the target, phase Complete ×3.
- The box centre lies on the pad-normal axis, so the tilt never reaches the loops. A box released up to ~15° tilted settles flat
  within the 5 cm tolerance.
- The model's release tilts are 0.5 / 1.3 / 16.0° (seed 33 measured 15.4°).

Its only defect was the forearm: square, 65 mm, 5 mm inside the pad plane at 0° roll and 8.5 mm beyond it at 45°. That loaded the
box (S1). The same forearm stopped the pads 9–12 mm short under the real-contact gate (lane C, IK 60 / toe 0).

**The fix.** A forearm collider that stays inside the pad plane at every roll: a **capsule of radius 0.0225 m** (4.5 cm diameter)
along the elbow–wrist axis, same 1.2 kg. `scripts/cap4_capsule_check.py`, each seed's measured stance, centre grip, toe 0:

| Seed | Forearm clearance, pick (R / L) | Along the carry (R / L) | Landing tilt (model) | Max abduction R / L | Smallest joint margin |
|---|---|---|---|---|---|
| 11 | 15.0 / 15.0 mm | 15.0 / 18.3 mm | 0.5° | 71 / 76° | 3.6° |
| 22 | 15.0 / 15.0 mm | 15.0 / 18.3 mm | 1.3° | 66 / 70° | 12.9° |
| 33 | 15.0 / 15.0 mm | 15.0 / 18.3 mm | 16.0° (int 81 measured 15.4°, placed) | 78 / 64° | 5.4° |

- The clearance is roll-independent: 37.5 mm pad half-depth − 22.5 mm radius.
- The current 65 mm box as a capsule (r 32.5 mm) would give only 5 mm.

**Recipe.**
1. **Body (lane B owns it; not a truth or limit change).**
   - Forearm collider = `CapsuleCollider` radius 0.0225, height 0.26, direction Y, centre (0, −0.13, 0). Mass 1.2 kg unchanged.
   - Keep the forearm inertia tensor at its current value, so the gait's arm swing is untouched. B confirms caps 3/5/6.
   - Declare it in the humanoid manifest (as-built parts).
2. **Grasp (lane C).**
   - Back to the int-81 centre grip: hand target = box centre ± (0.1875 + outward), no y/z offset. Toe-in 0 on both hands
     (θ_R off; at ~6° of landing tilt per degree it is too sharp for open loop).
   - Keep the six-residual IK, IK cap 60° in Stand and 90° from Pregrasp, the ≤ 2 mm real-contact gate and the 10 mm guard
     (15 mm available).
   - Keep the int-81 box loop, pad-yaw steering, lift (0.2 m) and release, which placed 3/3.
3. **Checks per run.**
   - Forearm clearance to the box as distance(axis) − 0.0225 m: expected ≥ 15 mm. S1's script assumes the square collider.
   - Pad separations at the gate ≤ 2 mm.
   - Final tilt 0°, position ≤ 3.5 cm.
   - No forearm–box impulse rows.

**If B declines the body change**, the fallback is the rear-edge grip with §6's loop fixes and a wider overlap (wrist 15 mm behind
the rear face). It is riskier: 11–13 mm clearance, and both seed-33-type failure modes remain.

## 8. v2 seed-11 follow-up (lane C, `s31-c/cap4-v2` 2137e109): holder on its limits, release drags the box

Lane C's v2 run grasps cleanly: pads −0.3 / −0.4 mm, arm clearance 13.0–13.4 mm, seated with 5.3° tilt. But two things fail:
- the holder's commanded poses sit on the abduction and wrist limits (close_r −80 / −89°, lower_r 85.9 / 90°);
- the release/retreat drags the box 0.23 m and 7.7° in angle.

**Cause of the limit poses: the squeeze target.** The model's holder pick pose at the contact point is (−16.2, −70.5, −60.9, 27.0, −75.5),
with margins abduction 19° and wrist 15°. That is the only branch with any margin; the other branch sits at abduction −90°.

| Holder hand target | Pick pose | Margins (abduction / wrist) |
|---|---|---|
| at contact | (−16.2, −70.5, −60.9, 27.0, −75.5) | 19° / 15° |
| 12 mm past contact (`SqueezeDepthM`) | (−7.8, −81.0, −59.7, 39.3, −90.0) | 9° / 0° |

The 12 mm row is what lane C measured: −80° / −89°. The inboard reach at the pick is close to singular, and the contact bias (up to
25 mm) pushes the same way.

**Carry margins at a contact target.** Ideal tracking, smallest margin over the carry, per joint (pitch / abduction / elbow /
twist / wrist):
- holder 28 / 19 / 36 / 73 / 15°;
- follower 4 mm clear: wrist margin 4° at the place. The follower crosses the body there.
- follower 15 mm clear: 28 / 19 / 36 / 61 / 9°;
- follower 30 mm clear: 28 / 25 / 36 / 70 / 19°.

For cap 4 the verifier measures held error on the holder only (DEC-72, `predicates.py` ~2207). The follower's slip is a metric,
so it can stay 30 mm clear.

**Release (box static and level at the place, model):**

| Sequence | Max residual | Smallest joint margin | Forearm–box | Hand–box |
|---|---|---|---|---|
| Holder: open 6 cm along its pad normal, rise 10 cm | 9 mm | 0° (abduction 85, wrist 90) | 20 mm | 5 mm |
| Holder: open 3 cm, rise 10 cm | 5.6 mm | 0° | 20 mm | 5 mm |
| **Holder: open 2 cm along its pad normal, then rise 10 cm, pad orientation free (weight 0.02)** | 0.1 mm | 11° | 18.8 mm | 4.5 mm |
| Follower (30 mm clear): open 6 cm along its pad normal, rise 10 cm | 0 | 24° | 50 mm | 33 mm |

**Recipe additions (lane C):**
1. **Close.** Holder and follower squeeze 2 mm (not 12), contact bias limit 5 mm (not 25). The real-contact gate needs only
   ≤ 2 mm.
2. **After the joint.**
   - Holder target = the hand's box-frame offset at joint creation, no squeeze: the same as the follower's `_leftOffsetBox`
     logic, applied to the right hand.
   - Follower offset 30 mm clear (`LeftSqueezeM` −0.030).
   - Keep the int-81 box loop and yaw steering.
3. **Release/Retreat.** Replace the box-relative "open ±0.09 m then rise 0.12 m".
   - Each hand moves along its own current pad normal, away from the box: holder 0.02 m, follower 0.06 m. Then 0.10 m straight up.
   - Use the pad weight 0.02 for both hands throughout, and targets relative to the hand's own pose at release, not to the box.
   - Then Settle.

## 9. Keeping the box off the body in the carry (29 Oct evening): the "arch" carry

**What the int-112 runs show** (`/data/scenelab-tmp/lane-c/c4-v3/artifacts/stage31-cap4-v4-int112/seed{11,22,33}`, telemetry):
- **Contacts.** Box × torso at 15.4–16.1 s, box × head at 15.3 s, box × upper_arm_r at 17.9–18.4 s, and forearm_l × box at 12.8–12.9 s
  (the Close; the follower closes 6 mm harder). DEC-82 allows none of these. They are not "internal": the momentum audit treats
  humanoid plus box as one system, but the contact predicate has no such pair. That corrects what I told lane C earlier.
- **Mechanism.**
  - The box is carried 5–10 cm higher than planned: 0.36–0.40 m above the torso centre at 15 s, where the plan is 0.31.
  - It is pulled in 5–9 cm: 0.30–0.35 m in front of the torso, where the plan is 0.36–0.38.
  - At 40–50° tilt its rear corners then reach the torso and head.
  - Later the holder's pad normal yaws 35–50° and the box follows: yaw up to 83°, tilt up to 77°.
- **Cause.** The holder runs out of range. The model's FK error, from the logged commanded poses against the telemetry hands, is
  0.6–2.2 cm at the grasp but **3.6–5.2 cm at the lift end** (holder pitch −40°, abduction −85°). The box loop drives the joints to
  their limits chasing that error, and the hand falls short.

**Placement-angle noise.** Final angle error 6.4 / 2.0 / 4.1° (seed 11 fails `final_pose`). It is yaw: tilt is 0 after settling. It
comes from releasing with |yaw| up to the 4.5° settle gate, plus the settling.

**The arch carry** (`scripts/cap4_arch_carry.py`). The box goes up only 0.06 m at the pick and above the place. Mid-transfer it rises
to 0.12 m and comes forward to 0.46 m in front of the torso centre, both on a sin(πs) bump. The holder's toe-in follows the stance.
Centre grip, capsule forearm, follower 30 mm clear. Model, each seed's measured stance:

| Seed (holder toe-in) | Box–torso | Box–head | Box–upper arms | Holder / follower forearm | Box–furniture | Max tilt | Tilt at the place | Smallest joint margin (holder / follower) |
|---|---|---|---|---|---|---|---|---|
| 11 (0.3°) | 97 mm | 109 mm | 99 mm | 15 / 42 mm | 14 mm | 41° | 3° | 18 / 16° |
| 22 (0.8°) | 77 mm | 88 mm | 98 mm | 16 / 43 mm | 17 mm | 35° | 2° | 26 / 28° |
| 33 (2.5°) | 80 mm | 94 mm | 96 mm | 18 / 42 mm | 13 mm | 36° | 0° | 24 / 26° |
| **Current carry** (0.2 m lift, straight; seeds 11 / 22 / 33) | 68 / 44 / 48 mm | 79 / 55 / 61 mm | 42 / 27 / 32 mm | 15 / 43 mm | – | 68 / 67 / 77° | – | 19–29 / 12–27° |

- The holder toe-in is about **0.17° per mm of lateral stance offset**, using lane C's offset measure (`reach_stance_offset_mm`).
- Without it, seed 33 lands 16° tilted, puts a corner into the table and comes 56 mm from the torso.
- Rejected:
  - "Forward first, then sideways" saturates the holder's wrist (margin 0).
  - A constant forward bulge leaves seeds 22 and 33 at 50–60 mm from the torso near the place.

**Recipe (lane C, on `s31-c/cap4-v2`).**
1. **Path:**
   - Lift 0.06 m.
   - Transfer `c(s) = a + (b − a)·s + bump·[0, 0.06, max(0, 0.46 − z)]` in the torso frame, with `bump = sin(πs)` and s the
     smoothstep of the transfer time. a and b are the pick and place centres + 0.06 m up.
   - Lower from 0.06 m.
2. **Holder toe-in** `θ_R = 0.17°/mm × reach_stance_offset_mm`, clamped ±5°. Set before the Pregrasp; it is fixed relative to the
   box after the grip.
3. **Follower:**
   - toe-in 5° in Pregrasp/Close/Lift only (model: forearm 15 → 20 mm at the grasp, joint margin 28°), then 0;
   - squeeze 4 mm, not the extra 6;
   - 30 mm clear after the joint.
4. **Box loop:** cap the bias at 0.08 m (not 0.20). The model's FK error is 3–5 cm at large abduction, so a larger bias only drives
   the joints onto their limits.
5. **Yaw:** settle gate |yaw| ≤ 2° (not 4.5°), and keep the pad-yaw steering active through the whole Lower until release.

**Margin and confidence.** The model gives ≥ 77 mm from the torso and head and ≥ 15 mm for the forearms, with ≥ 16° of joint margin.
The real arm differed from the model by 3–5 cm at large abduction and ran 10–20° further into its range. So the model margins are
not a guarantee. They are roughly the size of the observed real excursions, larger than before (44–68 mm). One run of seed 33, the
worst stance, decides.

**If contacts persist:**
- (a) Turn the torso toward the box with the hip yaw (±25° range; lane B's stand). This removes the cross-body reach that drives the
  holder to its limits. Not modelled yet.
- (b) Record cap 4 as not met on unintended contact.

## 10. The landing tilt (lane C's arch-carry runs `stage31-cap4-v5-r1`, int 115)

The arch carry made the transfer clean: zero box contacts with the arms, torso or head on all three seeds. What remains is the tilt at
the set-down: 15.6° / 25.8° / 31.9° at release (seeds 11 / 22 / 33).

**Model against telemetry.**
- The FK of the logged `close_r` → `lower_r` poses reproduces the release tilt on seeds 11 and 33: 15.0° against 15.6° and 31.9°
  against 31.9°.
- Seed 22 gives 48° against 25.8°. There the arm is on its limits (lower_r 27 / 89 / −76 / −61 / 90) and pressed against the table.
- The model's own arch path for these stances predicts 15° / 5° / 12°, not 0–3°. With holder toe-in 0 the IK changes branch at the
  place: 163° on seeds 11 and 33.
- So the landing tilt is set by **which arm configuration the holder ends in**. That differs by seed: seed 33 ends on a different
  branch, (−8, 39, −95, 12, 37), from seed 11's (−15, 76, −55, −39, 84). It is not a smooth function of the stance, and the
  0.17°/mm rule of §9 holds only near the stances it was fitted on.

**No lever nulls it in the lower.** Sensitivity of the box's rotation about the pad axis at the logged lower poses, per cm of hand
target or per 2° of pad target:

| Lever | Seed 11 | Seed 22 | Seed 33 |
|---|---|---|---|
| Hand x | +3.5 | +0.6 | +1.8 |
| Hand y | −4.6 | −4.3 | −2.1 |
| Hand z | +3.0 | −1.1 | +0.2 |
| Pad yaw | −8.1 | −1.4 | −1.4 |
| Pad pitch | −3.4 | −10.3 | +0.2 |
| Tilt to null | +15° | +46° | −32° |

- Only y has a consistent sign, and y is fixed by the table at the seat.
- ±3 cm of x or z gives ±2 to 10°.

**Releasing on the corner and letting the box fall flat.** A cube on an edge at tilt θ, released, falls onto its face and its centre
moves 0.15 − 0.212·cos(45° + θ) toward the low side: 4.4 cm at 15°, 8.1 cm at 26°, 10.2 cm at 32°. That is beyond the 5 cm
tolerance above ~16°. Lane C's runs pass or fail on this by luck.

**Recommendation: a set-down pivot in the grip.** With the centre grip the holder's pad-normal axis passes through the box centre.
1. Make the cap-4 grasp joint a `ConfigurableJoint`: axis = the holder's pad normal, anchor at the box centre, all motions locked.
   It is created by the same contact gate.
2. **At the set-down** (box lowest point ≤ 0.02 m above the table, or the first box–table contact), set `angularXMotion = Free`.
   Add a small damping (angular X drive damping ~0.05 N m s/rad, no stiffness) so it cannot spin.
3. Keep lowering the hand at the place (x, z held) until the box centre is at the seat (table + 0.15 + 0.004 m) and the measured
   tilt is ≤ 3°. The table turns the box flat about the pad axis while the pads hold it laterally.
4. Then release as now: open along the pad normals 4 cm, rise.

**Why this is honest physics and passes the verifier.**
- Two pads pinching a box form a pivot. A box set down on its edge turns between the fingertips: the torsional friction of a
  two-pad pinch is small against the table's reaction.
- The verifier's cap-4 held error is the box-centre position in the holder's frame (`joint.py` `held_holder_offset`, 20 mm). A
  rotation about an axis through the centre leaves it unchanged; with the centre 1 cm off the axis, a 32° pivot moves it 5.5 mm.
- Yaw stays controlled: the pad-yaw steering still turns the hinge.
- Cap 2 keeps its FixedJoint.

This is a grasp-model change for cap 4: a pivot during the set-down only. **It needs the manager's (or operator's) yes as a
declared modelling decision.**

**Fallback without a model change.** Release at the corner touch, but first move the box target by the predicted fall shift
Δ(θ) = 0.15 − 0.212·cos(45° + θ), against the tilt direction, so that it lands on the target. That is up to 10 cm of z reach for
32°, plus an impact; I rate it less likely to pass.

## 11. The pinch as a torsion-limited pivot (manager, 29 Oct night: the physical form; a HELD branch pending the operator)

**Model.** Two pads pinching an object resist rotation about the pinch axis (the pad normal through both contacts) up to their
torsional friction capacity:

  C = 2 faces × μ_s × F_grip × r_eff

- **μ_s.** Signed materials: hand/pad rubber (static 1.0, dynamic 0.9, combine `maximum`) on box wood (0.7 / 0.55, combine
  `average`). Unity applies the higher-priority combine, `maximum`, so μ_s = 1.0 (μ_d = 0.9). `combined_friction` in
  `contacts.jsonl` records the pair as used.
- **r_eff.** Mean distance from the pad centre over the contact face, uniform pressure:
  - humanoid hand face 0.12 × 0.09 m: **40.5 mm**, so C = 0.081 N m per N of grip;
  - Jackal pad face 0.08 × 0.04 m (`JackalArm5V3.PadSizeM`): **23.8 mm**, so C = 0.0475 N m per N.
- **F_grip.** The squeeze between the two pads:
  - **Jackal:** the finger drive closes against the object up to its force limit, **20 N** (`JackalArm5V3`, `forceLimit = 20`).
  - **Humanoid:** the hand has no finger actuator; the arms pinch. F_grip is a declared grip setpoint (see the demand below).

**Demand in the carry** (telemetry: object angular acceleration about the pinch axis × inertia, plus gravity × the centre's offset from
the axis):

| Run | Max angular acceleration about the axis | Centre off the axis | Max torque demand |
|---|---|---|---|
| cap 4 v5 s11 | 29.2 rad/s² | 5.0 mm | 0.185 N m |
| cap 4 v5 s22 | 11.8 rad/s² | 5.5 mm | 0.081 N m |
| cap 4 v5 s33 | 24.9 rad/s² | 35.1 mm | 0.275 N m |
| cap 2 counted s11 / s22 / s33 (`stage31-cap2-counted-f2a`) | 4.5–7.4 rad/s² | 2.4–9.4 mm | ≤ 0.046 N m |

**Humanoid grip setpoint.**
- F_grip = **6 N** gives C = 0.486 N m (kinetic 0.437). That is 1.8× the worst carry demand (seed 33) and 2.6× / 6× on seeds 11 / 22.
- The floor for no slip is 3.4 N; 6 N is a light pinch, well under adult pinch strength.
- To be physically consistent the follower must actually press: keep it in contact through Lift/Transfer/Lower with a 6 N squeeze,
  not 30 mm clear. The x-face plane does not change under rotation about the pinch axis, so the follower pad can stay on it.
- If that proves unstable, the fallback is the grip abstracted into the joint with the declared 6 N. Say so in the doc.

**Set-down.** The table's push on the box's low edge turns it about the axis with lever d(θ) = 0.212·cos(45° + θ): 0.104 / 0.069 /
0.048 m at the measured release tilts 15.6 / 25.8 / 31.9°. Slip needs F_edge·d > 0.486 N m, so F_edge > 4.7 / 7.0 / 10.1 N. The box
weight gives 3.9 N, so the hand must press down 1–6 N more. Lower the hand target to 2 cm below the seat height until the measured
tilt is ≤ 3°. The box pivots flat (d grows as θ falls), and the flat box on the table resists the kinetic 0.437 N m with
3.9 N × 0.15 m = 0.59 N m, so it stays flat. Then release.

**Unity form (lane C, held branch `s31-c/cap4-pivot` on int 116).**
1. A `ConfigurableJoint` replaces the FixedJoint for cap 4.
   - Linear X/Y/Z and angular Y/Z Locked; **angular X Free**.
   - `axis` = the holder's pad normal in the box's local frame at creation; `anchor` = box centre.
   - `angularXDrive`: positionSpring 0, positionDamper 1000 N m s/rad, **maximumForce = C = 0.486 N m**.
   - The damper sticks below C (creep under 0.275 N m: 2.8×10⁻⁴ rad/s, 0.16° over a 10 s carry) and slips at C above it, with no
     memory of the original angle.
   - Same contact gate, same `joint_events` created/removed.
2. Follower: 6 N squeeze through the carry, the 5° toe at the grasp kept.
3. Lower: target 2 cm below the seat until tilt ≤ 3° (cap 3 s), then the 4 cm along-normal release.

**Why cap 2 keeps its FixedJoint, and why that is consistent.**
- The same pinch physics applies to the Jackal: C = 0.0475 × 20 N = **0.95 N m**, against a measured carry demand of ≤ 0.046 N m.
- The capacity is never approached in cap 2, so its torsion-limited pinch never slips and behaves exactly like the FixedJoint. The
  FixedJoint is the C → ∞ limit of the same model.
- Cap 4 differs only because its set-down presses an edge with a 0.05–0.10 m lever while the box is tilted. That exceeds the
  humanoid's 0.486 N m, as it would for a real hand.
- A reviewer's consistency question is answered by the numbers in this table. If wanted, cap 2 can switch to the same joint with its
  own C; no slip is expected, but that is a rerun.

## 12. Why the torsion-limited two-hand pinch cannot hold (lane C's held variants, 29 Oct night)

**Lane C's held variants.**
- **Height-gated pivot** (`/data/scenelab-tmp/lane-c/c4-pivot/artifacts/stage31-cap4-pivot-r1`): flat release 2–3° on all seeds;
  s11 and s33 pass; s22 fails on a place drift.
- **Torsion-limited at 6 N** (`…/c4-pivot2/artifacts/stage31-cap4-pivot2-r1`): carry slip 123 / 114 / 104° on s11 / s22 / s33, so
  all three fail.

**What the slip shows.** On s11 and s22 the box starts slipping about the pad axis 0.6–0.8 s after the grasp, as the lift begins, and
reaches −20° within 0.4 s. On s22 it then swings back to +3° by 14.2 s. The holder's side cannot drive that swing-back.

**The two hands do not turn together.** In the rigid carry of the height-gated runs (before the pivot frees), relative to the box,
about the pinch axis:

| Seed | Follower hand's roll | Holder's roll |
|---|---|---|
| s11 | −29 to +19° | ≤ 1.4° |
| s22 | −4 to +17° | ≤ 1.4° |
| s33 | −11 to +27° | ≤ 1.4° |

Each 5-DOF arm's rotation about its pad normal is its free DOF (§2), set by its own configuration. The two arms' free rotations do
not match.

**So a two-hand torsion-limited pinch cannot hold by design, whatever the grip force.**
- Both pads carry the same normal force F (Newton's third law), so both faces have the same torsional capacity μ·F·r_eff.
- When the follower turns relative to the box, its face drags the box with up to μ·F·r_eff. The holder's face resists with the same
  μ·F·r_eff at most.
- The demand scales with F exactly as the capacity does: the ratio is at most 1 for every F, and the "×2 demand" rule cannot be met.
  That is what the 6 N variant did.
- The box's own dynamics add to it (rigid carry, 50 Hz lower bound): I·α ≤ 0.195 N m and gravity × centre offset ≤ 0.14 N m.
- **The Jackal is different:** both pads sit on one wrist and cannot roll relative to each other. Its demand ≤ 0.046 N m ×2 =
  0.092 N m needs F ≥ 1.9 N; the signed 20 N finger limit gives 0.95 N m, 10× the rule. Cap 2's FixedJoint stays the exact
  never-slipping limit of the same model.

**s22's place drift (height-gated variant).**
- The holder's wrist is at its +90° limit through the lower and release: lower_r (11.6, 76.0, −59.2, −37.1, 90.0), release_r
  (27.6, 83.7, −53.2, −49.0, 90.0). The model leaves 18° of wrist margin at the place.
- The difference is the wrist trim (`WristTrimLimitRad` 0.6 rad = 34°) stacked on the solved ~72°. Once the wrist saturates, the
  pad orientation is lost, the IK shifts the other joints, and the box drifts +9 cm in x and 15° in yaw.
- **Fix:** freeze the holder's wrist trim at its end-of-transfer value in the Lower (no integration), cap it at ±0.2 rad, and keep
  the yaw correction through the pad-yaw target.
- An inboard place target does not help: model margins unchanged, seat tilt 7–10° at −20/−30 mm.

**What was left for the operator** (decided: option 1, DEC-95).
1. **The height-gated set-down pivot** as a declared idealisation. In a two-hand hold the box's rotation about the pinch axis is
   physically set by the hands' relative roll, so no friction model makes it determinate. "Locked while carried, free once the box
   bears on its support" states that as a rule.
   - 2 of 3 seeds pass cleanly; s22's failure is the wrist-trim saturation above, which is fixable.
   - The gate is geometric, which a reviewer may question.
2. **Record cap 4 as not met** (unintended contact or placement), with this analysis as the reason.

**Why the physical pinch is not the model.** In a two-hand hold the box's rotation about the pinch axis is set by the two hands'
relative roll. Both faces carry the same normal force, so each face's torsional friction can only match, never exceed, the other's.
No grip force and no friction rule makes the box's rotation determinate, so a torsion-limited pinch is not used for capability 4.

**The set-down pivot as an idealisation (option (a); adopted by the operator as DEC-95).**
- The two-hand grip is idealised as rigid while the box is carried.
- When the box is within 2 cm of its support, it may pivot about the pinch axis, which passes through the box centre. The table then
  turns the box flat between the hands. This is extrinsic-contact pivoting: an external contact rotates the object within the grasp,
  a known manipulation primitive.
- This idealisation was introduced after the set-down tilt failure was observed (§10). It is a modelling decision taken post hoc,
  not part of the K0-signed design.
- **Amended 30 Oct, then withdrawn the same day.** The provisional manager amendment freed the pivot for the whole set-down, from the
  start of the Lower (box ≤ 6 cm above its support), not only within 2 cm. The mechanism is unchanged: rigid through the carry, then
  extrinsic-contact pivoting about the pad axis through the box centre. Only the boundary moves, from a 2 cm height to the set-down
  phase. It would have been the second change to the pivot made after a failure (s33 jammed on its corner, a gap in this section's
  analysis, §14). Recipe A, which used it, went 0/3. The manager withdrew the amendment, and int keeps the 2 cm pivot. The failures
  were not in the pivot: the outboard holder ran out of joint range in the Lower (§14 outcome, §15).

## 13. s22's place drift is box-loop windup (held rerun `s31-c/cap4-pivot` 450a0b1b, `…/c4-pivot/artifacts/stage31-cap4-pivot-r1`)

The wrist-trim fix kept the trim ≤ 0.028 rad, but s22's commanded holder wrist still reached 90° in the Lower. The telemetry shows
why: the box overshoots the place point in x during the transfer on every seed.

| Seed | Peak box x (target 0.240) | Box x when the pivot frees | Torso drift in z during the carry | Holder wrist max in the Lower |
|---|---|---|---|---|
| s11 | 0.283 (+43 mm) at 18.40 s | 0.248 | +35 mm | 84° |
| s22 | 0.339 (+99 mm) at 18.60 s | **0.339**: the pivot freed at the overshoot peak | +30 mm | **90°** |
| s33 | 0.291 (+51 mm) at 20.46 s | 0.240 | +41 mm | 50° |

- The hand-to-box offset stays constant (s22: +0.189 m in x throughout), so the hand target itself moves.
- The box lags its moving target in the transfer. The box-position loop integrates that lag (3/s, clamp 0.08 m), and when the path
  stops at the place the stored bias carries the box past it.
- The Lower holds that x/z bias. On s22 the set-down gate (box ≤ 2 cm above the table) fired at the overshoot peak, with the
  outboard holder pushed onto its wrist limit. s11 and s33 had time to come back.
- The torso also creeps 3–4 cm toward the table during the carry (all seeds); worth noting for the stand.

**Fix (box loop, within the signed ranges).**
1. **Anti-windup:** integrate `_boxBias` only while the path target is stationary, after the transfer path has ended. Freeze it
   while the target moves.
2. **Settle before the Lower:** hold the place-above target until the box's planar error ≤ 1.5 cm and |yaw| ≤ 2° for 0.4 s (the
   int-81 settle logic), at most 2 s.
3. **Set-down gate:** the pivot frees only if the box is ≤ 2 cm above the table **and** its planar error ≤ 2 cm. Otherwise hold
   height and keep correcting x/z.

## 14. The set-down after §13: a corner jam (s33) and an uncorrected drift (s11) (dev ×3 `s31-c/cap4-pivot` 9c02926b, `/data/scenelab-tmp/lane-c/c4-pivot3/artifacts/stage31-cap4-pivot-aw-r1`)

The §13 fix passed s22 (angle 2.7°, release tilt 2.9°). s33 and s11 failed in the Lower.

**s33: the box jams on its corner; the pivot axis is right.**
- The pivot axis is the holder pad normal at the grasp, in the box frame (0.998, 0.013, −0.069). It stays horizontal from 20.0 to
  29.5 s (elevation −0.1 to +0.2°). Rotating about it alone would bring the box to 0.5–0.8° of tilt.
- The hinge passes through the box's centre of mass, so gravity puts no torque on it. Only the table turns the box, through its
  low corner K. For the 0.30 m cube (half a = 0.15) at tilt θ, K lies a(cos θ + sin θ) below the centre C and a(cos θ − sin θ) to
  the side. At 12.4° that is 0.1787 m, against the measured centre height of 1.177–1.178 m (box_min_y 0.998).
- So the line from K to C is (45° − θ) from vertical. While it lies inside the friction cone (θ > 45° − atan μ), a straight-down
  push on the hinge is carried by the corner and the box does not turn. For the logged box × table μ of 0.55, that is above 16.2°.
- The box arrived at 25.8°, slid to 8.9° in the drop, and settled back to 12.4°. Something resists below 16°. The likely candidate
  is the holder pad's torsional friction: the hand–box collision stays live (`enableCollision`), rubber μ 0.9, the pad pressed
  0.2 mm. The 0.05 damper adds a little. The logs do not separate the two.
- From 22.0 to 29.5 s the height bias wound up (`reach_err_lower_r` 9.8 cm). shoulder_pitch_r sat at its 45 N·m limit
  (pre-clamp 66–71 N·m), pushing the corner harder.
- §12 assumed the table levels any tilt. That was wrong: a centre-of-mass hinge pushed straight down levels a cube only below
  about 45° − atan μ, here 12–16°.

**s11: a commanded arm drift that nothing corrects in the Lower (joint not pinned).**
- The Lower starts at 17.66 s with the box level (0.5° at 17.9 s, x 0.242).
- From 17.9 to 18.5 s:
  - hand_r moves +5.6 cm in x;
  - the holder pad normal yaws about 11°;
  - the forearm pitches down about 12°;
  - the rigidly held box follows: x 0.294, tilt 11.3°, yaw +7.2°.
- Ruled out: torso and feet static to 0.3 mm, no arm torque clamp before 19.1 s, the x/z box bias frozen, holder wrist trim
  ≤ 0.023 rad. The arm went where it was commanded. The commanded pose is not logged per step.
- Model (`/data/scenelab-tmp/s2/lower_ik.py`): lowering the hand at a fixed horizontal pad rolls it about the pad normal by
  2–2.7° per cm on every seed. This is the 5-DOF free axis again, and while the pivot is locked the box rolls with the hand.
  - On s11's branch (`transfer_r` abd 62, wrist 62) the twist moves −14° → −21° for 3 cm.
  - On s33's branch (abd 42) it moves +5° → +1°.
  - The model-to-arm error measured earlier (3.6–5.2 cm at large abduction) grows where the twist changes fast.
- In contact the hand loop is capped at 5 mm and the box x/z loop is frozen, so nothing corrects the drift.

**Recipe A (approved for development by the manager on 30 Oct with the DEC-95 amendment in §12; ran 0/3, amendment withdrawn).**
1. **Free the pivot at the start of the Lower** (box ≤ 6 cm above the support). The hinge is through the centre of mass, so the
   box then keeps its world tilt while the hand rolls during the descent.
   - Why the phase boundary is the more natural definition of "set-down": the 2 cm height gate was a proxy for "the box is being set
     down". It fired at different points of the same motion depending on tilt and overshoot (§13). The Lower phase is the set-down
     itself.
   - Physically, a pinch that rotates freely about its grasp axis while the box is lowered is closer to a real two-pad pinch than a
     rigid hold.
2. **Roll about the support corner once it touches** (box min y ≤ table + 6 mm, tilt > 2°).
   - Each step: K = the box's lowest collider corner, C = the box centre, θ = the tilt, r = normalize(cross(box.up, up)). r is
     ±(pad normal) by the decomposition above.
   - Hinge target C* = K + AngleAxis(min(θ, 3°), r)·(C − K). C* moves away from the low side and down, so the corner never takes a
     push along KC.
   - Freeze `_boxBias` (x, y and z) at contact. This also ends the 45 N·m windup.
   - At θ ≤ 2°, seat and release with the existing logic.
3. **Pre-offset the place point.** Rolling flat about K moves the centre toward the high side by s(θ) = d(1 − cos θ) + h sin θ.
   For the cube that is 0.15(1 − cos θ + sin θ): 3.6 cm at 12.4°, 7.8 cm at 25.8°, against the 5 cm tolerance. Aim the settle and
   the Lower at place + u·s(θ_settle), with u = the horizontal part of box.up (the low side). This is exact only with step 1,
   because the tilt then does not change between the settle and contact.
4. **Keep the x/z box loop on in the Lower while the box is airborne** (min y > table + 2 cm), same gain and clamp. Freeze it at
   contact.
5. **Optional:** once the pivot is free, set the holder's squeeze to +1 mm. The joint carries the box, and a pressed rubber pad puts
   torsional friction on the free hinge. 1 mm is inside the 20 mm contact offset, so the grasp interval in the contact stream is
   unchanged.

**Time budget.** The Lower becomes about 0.6 s of descent, about 1.3 s of roll and about 0.5 s of seating: about 2.5 s (s22's took
1.76 s). With the 5.2 s release, retreat and settle: s33 ends at about 28.5 s, s11 at about 25.4 s, both within 30 s.

**Fallback B (if the operator vetoes the amendment): steps 2, 4 and 5 only.** This cures the jam. The box still rolls 2–2.7°/cm on
the locked descent, so the pre-offset cannot be predicted. A box that touches at θ lands s(θ) off, within 5 cm only for
θ ≤ about 17°. s33 touched at 25.8°, so under B it would still fail placement.

**Process.** C runs recipe A as an uncounted dev ×3. If it is 3/3 clean, the manager integrates it and C runs the counted ×3.

**Outcome of recipe A (dev ×3, `s31-c/cap4-pivot` 5f07d258, `/data/scenelab-tmp/lane-c/c4-pivot3/artifacts/stage31-cap4-pivot-aw-r1`;
the §13 runs moved to `…-r1-sec13`): 0/3.** Every seed failed where the holder (the right hand, outboard at the place) ran out of
joint range. The pivot was not the cause.
- **s11:** seated and released at tilt 2.6° after a 1.15 s Lower. The holder ended at abduction 76, wrist 89, and in the release at
  abduction 80, wrist 89.
- **s22:** in the Lower trace (0.1 s rows: `reach_lower_trace`), the holder command walks from pitch −13, abduction 54, elbow −85 to
  pitch −77, elbow +5, twist −86, wrist 89. Pitch, elbow and wrist reach their limits, and the arm stops tracking from t + 2.2 s (real
  minus model hand 3–11 cm). The box stalled at 13.9°.
- **s33:** the tilt-dependent pre-offset moved the place target so far that the holder's transfer error was 0.29 m. The Lower started
  with the hand 0.14 m in front of the torso centre. The arm then pinned at pitch 75, abduction 90 and wrist 82–89, and the box
  stalled at 22°.
- While the drives track, the model's forward kinematics match the real hand within 0.8–2.2 cm on s11 and s22 in this trace, so the
  model is fit to design the base fix (§15).

## 15. The base cause: the holder's reach along its pad axis, and a torso lean (model, 30 Oct; manager's last attempt)

**Scripts** (numpy, using `scripts/cap4_grasp_model.py` from int, in `/data/scenelab-tmp/s2/`):
- `fk_check.py`: model forward kinematics against the real hand, from recipe A's `reach_lower_trace`;
- `place_sweep.py`: holder and follower branches through the Lower and the release, per measured stance, with torso lean or yaw
  and ±2 cm target errors;
- `lean_rule.py`: the per-stance lean;
- `arrival_tilt.py`: box tilt inherited from the grasp;
- `s33_offset.py`: the s33 pre-offset check.

**The model is fit for this.** While the drives track, the model hand matches the real hand within 0.8–2.2 cm (s11 and s22,
recipe A trace). With no lean the model predicts s33's arrival tilt as 26.6°; the §13 run measured 25.8°.

**Base cause: the forearm cannot reach along the pad axis.**
- The wrist only rolls about the forearm, so the pad normal is always perpendicular to the forearm. The hand's distance from the
  shoulder along the pad axis, a = (W − S)·n, must come from the 0.30 m upper arm alone.
- The rest of the reach, d⊥ (perpendicular to n), must lie in the ring [|0.26 − r|, 0.26 + r] with r = √(0.30² − a²).
- At the place the holder is outboard. Its hand is 0.4255 m right of the scene centre, and the shoulder is at the torso x
  + 0.21 m:

| stance (torso x, z) | a at the seat | a after opening 3 cm | d⊥ position in the ring (seat / opened) |
|---|---|---|---|
| s11 (−0.011, 1.017) | 0.227 (76 %) | 0.257 (86 %) | 90 % / **100 %** |
| s22 (−0.005, 1.040) | 0.221 (74 %) | 0.251 (84 %) | 84 % / 91 % |
| s33 (+0.008, 1.048) | 0.207 (69 %) | 0.238 (79 %) | 80 % / 85 % |

- The release must open at least 2.5 cm along the pad normal: `joint_removed_at_release` fails on any hand × object contact event
  after the release, and the pair contact offset is 2 cm. That opening puts the holder at full stretch. This is where recipe A
  pinned the arm (pitch −77 or +75, elbow +5, wrist 89, abduction 90).

**What cannot help, and why.**
- **Torso yaw.** It cannot shorten a for the outboard hand: the shoulder's x is the torso x + 0.21 cos ψ, so any yaw brings it
  inward. In the sweep, yaw +15° (toward the table) left 0° margin on all three stances, and yaw −15° left 0° on s11.
- **A stance shift.** Hip abduction is locked and the ankles are pitch-only, so the torso cannot move sideways without stepping.
  The stance comes from the frozen scene.
- **The pre-offset.** s33's low side is −z (toward the body), so a 6 cm pre-offset would put the box into the chest.

**What helps: a forward trunk lean during the place.** It does not change a. It brings the shoulder forward, which takes d⊥ off full
stretch. With no lean, s11 and s22 keep 0° margin under ±2 cm target errors. A fixed lean cannot serve every stance: s11 needs
about 10°, and at 10° s33's chest overlaps the box (−12 mm). Hence a per-stance rule: lean until the shoulder is at a fixed forward
position, lean = asin((z* − torso z) / 0.48), with the shoulder 0.48 m above the hip pivot.

| z* | s11: lean, holder margin, chest gap | s22 | s33 |
|---|---|---|---|
| 1.085 | 8.1°, 7.2°, 41 mm | 5.4°, 15.3°, 43 mm | 4.4°, 25.7°, 37 mm |
| **1.095** | **9.4°, 12.6°, 30 mm** | **6.6°, 18.3°, 32 mm** | **5.6°, 26.6°, 26 mm** |
| 1.10 | 10.0°, 14.3°, 24 mm | 7.2°, 19.4°, 27 mm | 6.2°, 25.7°, 21 mm |

- **What the margins cover.** The holder margin is the smallest distance to any joint limit, in degrees. It is taken over the Lower
  (6 cm), the 3 cm opening along the normal and a 10 cm rise. It is the worst of the nominal targets and four ±2 cm (x, z) target
  errors, which is the size of the gap between nominal and commanded targets in recipe A.
- **No branch change.** The largest joint step between waypoints (5 mm in the Lower) is 7.4–7.8°.
- **The follower** keeps at least 33° of margin.
- **The chest gap** is the torso box to the box, at the seat and 3 and 6 cm above it; z* = 1.095 keeps it above the 2 cm contact
  offset.
- **The stand can hold it.** B's stand law already has a trunk-pitch reference (`standTrunkRefRad` in
  `HumanoidGaitV3.StandBalance`, slewed at 10°/s). A 9.4° lean moves the body's centre of mass about 2.8 cm forward (trunk 55.4 kg
  of 78.4 kg, 0.238 m above the hips), against a centre-of-pressure limit of +0.148 m. The trunk needs about 21 N·m of hip moment,
  against 2 × 247.4 N·m available.

**Recipe (C and B; signed limits and frozen truth unchanged).**
1. **B:** add a commanded lean to the stand's trunk reference (refTarget = lean + the hip-strategy term), at the existing 10°/s slew.
2. **C:** during the transfer settle (box over the place, ≤ 2 s), ramp the lean to asin((1.095 − torso z) / 0.48), measured once
   at the settle start. Ramp it back to 0 in the Retreat, after both hands are 2.5 cm clear.
3. **C:** use the joint-space Lower as a guard. At the start of the Lower, solve the seat pose once on the current branch (warm
   start), require the model margin ≥ 10°, and interpolate the joints. With the lean, the IK continuation and the joint
   interpolation are the same branch.
4. Keep everything else from int 124: the 2 cm pivot, the wrist cap, the §13 anti-windup and settle. Drop recipe A's pre-offset.

**Time budget.**
- Worst measured: grasp at 13.82 s (s33, §13 run), then 7.0 s to the start of the Lower. The lean ramp fits inside the existing
  settle: 9.4° at 10°/s is 0.94 s.
- The Lower takes ≤ 2 s (s22 1.76 s, s11 1.15 s in recipe A when it seated). Release, retreat and settle take 5.2 s.
- That ends at ≈ 28.0 s, within 30 s.

**What this does not fix: the box tilt inherited from the grasp.** The box is rigid in the holder hand, so its tilt at the place is
the hand's roll there minus its roll at the Close. That depends on the stance and on the grasp: s33's Close has the inboard holder
at 92 % of the upper arm's reach along the pad axis. Predicted tilt, box centre 2 cm above the seat (`arrival_tilt.py`):

| | s11 | s22 | s33 |
|---|---|---|---|
| no lean | 1.7° | 3.8° | 18.2° |
| lean rule | 8.5° | 7.5° | **20.2°** |

- s11 and s22 stay below the corner-jam limit of about 12–16° (§14). s33 does not. At 20° a roll about the corner lands the box
  6.1 cm off, against the 5 cm tolerance.
- s33's tilt varies from run to run. It passed in int 124 and jammed at 25.8° in the §13 run, because the box loop moves the
  holder's hand by centimetres at 2–2.7° of roll per centimetre.
- So the lean fixes the holder's range, which is the failure recipe A hit on all three seeds. **s33 can still fail on the inherited
  tilt.**
- The only change I found that removes the inherited tilt is a pivot left free through the carry. A hinge through the centre of
  mass keeps the box's world orientation. That is a larger change than the amendment just withdrawn, so it is not proposed for K1.

## 16. Re-tune on the held stance (B's stand-hold, int 128): a lean at the pick and a tilt-trimmed lean at the place (model, 31 Oct)

**What changed.** B found that the earlier passes leaned on the table. DEC-94's balance stand let the body drift 4–5 cm forward
until the pelvis rested on the table. B's stand-hold keeps the body where it was placed, so the torso is about 5 cm further back:
pelvis z at the grasp is 0.957 / 0.982 / 0.977 (s11 / s22 / s33), against 1.017–1.048 before.

On that stance, with §15's place-only lean, C's jobs went 0/3 (`/data/scenelab-tmp/lane-b/cap4diag/artifacts/stage31-cap4fix20`,
`…-lean12`):
- **The pick.** The holder reached the Close with 0.3–1.7° of margin (logged `reach_lean_log`). In the model, lean 0 does not reach
  the pick at all: the follower misses by up to 98 mm.
- **The place.** The holder's margin was ample (42–48°), but the box arrived tilted 26–31°. A lean only at the place adds about the
  lean angle to the tilt. The lean is a rotation about the world x axis, and that is the pad axis.

**Model.**
- Scripts in `/data/scenelab-tmp/s2/`: `two_lean.py` (pick → arch transfer → place), `rel_test.py` (±2 cm errors),
  `rule18.py` (signed tilt), `tilt_validate.py`.
- Stance: the measured pelvis at the grasp, with the pelvis moving back 1.8 mm per degree of lean (fitted on the six leaned Lowers,
  ±0.8 cm).
- The model's tilt prediction against the nine measured runs (held stance and §13): it overestimates by 1–8.5°, and the cases are in
  the same order.

**Rule (seed-free; arm targets unchanged except the release).**
1. **Pick lean 18°.** Ramp it from the Stand (10°/s, 1.8 s, overlapping the Stand), and hold it through the Close and the Lift.
2. **Transfer.** Ramp the lean toward the place value over the first 80 % of the path.
3. **Place-above settle: trim the lean on the measured box tilt.**
   - Let θ be the box's signed tilt about the pad axis, θ = atan2(box.up.z, box.up.y). In the model one degree of lean changes θ by
     about −1° (−0.85 to −1.15).
   - The 6 cm descent then adds +7.5° (+7.4 to +7.8 on all three seeds).
   - So servo the lean until θ = −7.5° at the place-above, clamped to 8–18°. The tilt is then about 0 when the 2 cm pivot frees.
   - Because θ is measured, the trim also cancels the model's tilt bias.
4. **Release.** The holder opens 2.5 cm along its pad normal while drawing back 4 cm toward the body (−z), then rises 10 cm. The
   follower does the same, mirrored.
   - Opening straight out was what failed at the outboard-far target corner (+x, +z: margin 0).
5. Everything else as int 126: 2 cm pivot, wrist cap, §13 settle and anti-windup, joint-space Lower.

**Predicted per seed** (pick lean 18°; the place lean is where the trim lands in the model):

| | s11 | s22 | s33 |
|---|---|---|---|
| place lean | 15° | 10° | 8° (clamp; the trim wants about 0°) |
| joint margin, nominal | 14.8° | 17.9° | 18.3° |
| joint margin, worst of ±2 cm (x, z) target errors | 9.8° (follower, Lower, +x+z) | 9.9° (follower, Lower, +x+z) | 18.0° |
| largest step between waypoints | 8.2° | 8.7° | 8.2° |
| chest-to-box gap (pick or place) | 47 mm | 23 mm | 24 mm |
| box tilt at the 2 cm pivot, nominal (corners) | 0.0° (3.1–8.5) | 0.0° (2.8–8.1) | 8.5° (0.4–14.3) |
| predicted box angle at the end | ≤ 3° | ≤ 3° | ≤ 3–4° |

- **Margins.** The holder and the follower are both counted, through Pregrasp, Close, Lift, the transfer, the Lower, the release
  and the rise. No IK residual > 5 mm in any case.
- **Corner tilts.** The corner values are before the trim; the trim pulls them toward 0.
- **Box angle.** Below the corner-jam limit (about 12° seen, 16° statics) the table levels the box at the 2 cm pivot. Seated runs
  released at 2.6–2.9°, and the pad-yaw loop holds |yaw| ≤ 2°.
- **s33's margin.** s33 keeps the 8° clamp: at a place lean of 6° its follower margin at the +x+z corner falls to 5.3°.
- **s33's chest gap.** 24 mm at the pick is the tightest gap, above the 20 mm contact offset.

**Time budget.**
- The held-stance grasps were at 11.6–12.0 s. The lean ramp overlaps the Stand.
- Then: about 7.0 s to the start of the Lower (the trim runs inside the ≤ 2 s settle), Lower ≤ 2 s, release/retreat/settle 5.2 s.
  That ends at ≈ 26 s.

**Honest limits.**
- The model's torso is a box, the pelvis-back fit is ±0.8 cm, and the 23–24 mm chest gaps (s22, s33) are the smallest margin in
  the design.
- s33 is the seed closest to the jam: −8.5° in the model at the clamp, or −1 to −6° if the model's usual overestimate holds.
- The 18° pick lean and the 8–18° clamp were chosen on these three stances; that is tuning on the counted seeds, and it must be
  declared so.

## 17. After C's first held-stance run of §16: the lean's start and the retreat (model, 31 Oct)

**C's run:** `s31-c/cap4-retune` a198821a, `/data/scenelab-tmp/lane-c/c4-retune/artifacts/stage31-cap4-retune-r1`. s11 and s22
failed `stable_after_release`; s33 hung in Unity (rc 3) and was not rerun.

**What worked.**
- The pick margin came back (holder 29–32°, against 0.3–1.7° before).
- The trim ran twice and ended at θ = −8.1° / −6.9° at the place-above, with the lean at its 18° clamp. θ at the pivot was −2.5° /
  −4.3°.
- The box released flat (1.6–2.7°).

**What failed.**
1. **Leaning from the Stand.** With the arms raised beside the chest, leaning brought the torso, head and upper_arm_l within 17–20
   mm of the shelf box at 1.5–5 s (impulse 0, inside the 2 cm contact offset). Both arms were near their limits at the end of the
   Stand (holder margin 0.0°).
2. **The retreat.** After the release the lean went to 0 and the stand-hold carried the pelvis back 10–16 cm (s22: z 0.93 → 0.77 at
   23.5 s). The hand targets were still box-relative world points, so the arms ran to their limits and swept the box. On s22:
   - the box went from x 0.24 to 0.105 (24.0 s) and back to 0.165;
   - hand_l ended pressed on it (separation −0.1 mm, a contact that never ends), so the stable window was 0.

**Model update** (`/data/scenelab-tmp/s2/full_path.py`):
- The pelvis moves back 3.35 mm per degree of lean, from C's run: 18° moved it 6.0 cm by the grasp.
- The forearm is the real capsule (r 22.5 mm). The model gives 13 mm forearm-to-box in the carry; C's run measured ≥ 16 mm.
- Every body part is checked against the box: torso, head, both upper arms, forearms and hands.
- **Validation:** the model's tilt at the pivot with the trim landing at 18° is −2.7° (s11) and −5.8° (s22), against −2.5° and −4.3°
  measured.

**Changes.**
1. **Start the lean at the Pregrasp, not the Stand.**
   - Ramp 0 → 18° (10°/s, 1.8 s).
   - The pregrasp hand targets start 12 cm nearer the body (−z) and move out to the normal pregrasp in step with the lean.
   - Close only when the lean is within 1°.
   - Model: every body part ≥ 47 mm from the shelf box during the ramp, both arms reached (no residual), no branch change.
2. **Keep the trim:** θ = −7.5° at the place-above, clamped to 8–18°.
3. **Retreat.**
   - Open 3 cm along each pad normal while drawing back 4 cm (−z).
   - Rise, keeping the lean, until the hand centres are at y = 1.40 m (hand bottoms 4 cm above the box top).
   - Draw back 10 cm (−z) at that height.
   - Only then switch both hand targets to the torso frame (hold their torso-local positions) and ramp the lean to 0.
   - Nothing after the draw uses a box- or world-relative target, so when the body moves back it takes the hands with it.
   - Model: closest body part to the box ≥ 27 mm in the rise and ≥ 38 mm in the draw and the unlean.

**Predicted** (pick lean 18°; the place lean is where the trim lands):

| | s11 | s22 | s33 |
|---|---|---|---|
| place lean | 18° (real) | 18° (real) | 8° (clamp; the model's trim wants ≈ 0°) |
| tilt at the pivot | −2.7° (real −2.5°) | −5.8° (real −4.3°) | −9.5° |
| smallest joint margin (phase) | 12.0° (transfer) | 9.6° (follower, draw) | 14.0° (follower, draw) |
| closest part after release | 27 mm | 28 mm | 28 mm |
| largest step | 10.1° | 10.0° | 11.6° |

- The follower's thin margin on s22 is in free space after the release (38 mm from the box).
- s33 is the seed closest to the jam (−9.5° against about 12°).
- **Box angle:** with no drag after the release, the final angle is the release tilt (1.6–2.7° measured) plus yaw. Predicted ≤ 3° on
  s11 and s22, ≤ 4° on s33.
- **Time:** grasp ≈ 13–14 s with the ramp in the Pregrasp, + 7 s to the Lower, + 0.8 s Lower, then the retreat's hand contacts end
  within about 0.5 s of the release. That leaves ≥ 5 s of stable window before 30 s.
