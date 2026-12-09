# Why the Jackal does not slip at wheel friction 0.1 (S3-B25 diagnostic, 22–23 Oct 2026)

Lane B (an AI agent lane), for the manager and the operator's G2b reserve choice (yard RR6, D10b). Unity diagnosis only. No fixture,
template behaviour or model call changed. One PlayMode launch of `SceneLab.V2.DiagnosticTests.JackalTractionTests`
(`UnityProjectV2/Assets/SceneLabV2/Tests/Diagnostics/JackalTractionTests.cs` and `TractionContactProbe.cs`, branch
`ws-b/jackal-traction`, commit `308f27b`) on the worker:

- 6000.3.25f1 on Vulkan, RTX 3060, unit `s3-traction-r1`, under the worker lock;
- 22 Oct 2026, 23:56:58 to 23:58:41 AEDT, 101 s, 3 of 3 tests passed;
- template sha256 `093b92da…`, runtime lock `3d04077b…` (`summary.json`).

**Why this was run.** RR6 (wheel friction 0.1 on a 10° ramp, tan 10° = 0.18 > 0.1) was detected on 0 of 3 perturbed yard seeds.
The Jackal climbed at 0.66–0.68 m/s and held at the goal. D10b (0.1 on 15°) was caught only by arrival, with the Jackal creeping up
at 0.12–0.15 m/s. Coulomb friction allows neither.

**What it measures.** Every scene is built from template code: `JackalAssembler`, the builder's own path. That gives wheel friction
on `Minimum`, the reference yard's payload of 2 kg at 0.15 m and its 0.7 m/s. Every surface is `TemplatePhysics.Floor()` (0.8 on
`Minimum`, Support layer). No fixture is read. The launch ran four parts:

- **Readback.** The reference follower drives up a 10° ramp at 0.1 for 20 s while `Physics.ContactModifyEvent` reads the friction
  PhysX puts on each contact.
- **Follower sweep.** The reference follower (`JackalDriver` on a baked NavMesh) drives up a D10b-style ramp, as
  `FeatureMeshes.Ramp` builds it: 1.4 m wide, 2.4 m of run, the goal 0.5 m below the top edge.
- **Incline.** On an endless tilted plane (no ramp foot, no top edge), a static hold with the wheels commanded still (1 s settle,
  then 4 s) and a driven climb at 0.7 m/s for 6 s, read over its last 2 s.
- **Modes and variants.** Every follower and incline run is done twice: once as the project has it (patch friction,
  `Physics.improvedPatchFriction` off) and once with improved patch friction. The incline also compares the wheel shape (the
  baked 30-sided convex cylinder against a sphere of the wheel's radius) and 20 solver iterations against the template's 150.

The full numbers are in `jackal_traction.json`. The follower traces are in `traces/` (every 0.1 s: z, y, the chassis's planar speed
as `EpisodeRunner` writes `speed_m_s`, the commanded speed, the wheel-rim speed, grounded wheels, arrived).

## 1. What friction PhysX uses at the wheel–ramp contact

| Collider | Material | Static / dynamic | Combine |
|---|---|---|---|
| 4 wheels (`Cylinder`, convex MeshCollider, 30 facets) | `jackal_wheel` (made by `JackalDrive.Configure`) | 0.1 / 0.1 | Minimum |
| ramp (convex MeshCollider), ground (box) | `template_floor` | 0.8 / 0.8 | Minimum |
| chassis box | none (Unity's default) | n/a | n/a |

- **Read from PhysX.** `ModifiableContactPair.GetStaticFriction/GetDynamicFriction` give 0.100 / 0.100 on every wheel contact: 12,278
  with the ramp and 3,883 with the ground (minimum = maximum). The combination works as contract §9 says.
- **Chassis.** The chassis never touched the ramp or the ground.
- **Project settings** (read from the editor's `DynamicsManager.asset` and `Physics` at runtime): `m_FrictionType: 0` (Patch),
  `m_SolverType: 0` (PGS). Improved patch friction is off: it is not in the asset, and the runtime value is `false`. The chassis runs
  150/150 solver iterations. The wheel drives are velocity drives (stiffness 0, damping 50, force limit 20 Nm) with joint friction 0.05.
  The total mass is 20.431 kg.
- **Contacts per wheel.** 4 contacts per wheel–surface pair in 99.5% of the pair reports: the facetted cylinder lies on a facet, a
  four-point patch.

## 2. The Jackal's effective traction at μ 0.1

### Follower on the D10b-style ramp (20 s)

Climb speed is the chassis's mean planar speed while on the slope with at least 0.42 m/s commanded. Slip is 1 − along-slope speed / rim speed.

| Slope (tan) | μ | Template (patch friction) | Improved patch friction |
|---|---|---|---|
| 8° (0.14) | 0.1 | climbs at 0.685 m/s (slip 0.7%), arrives 7.3 s, holds | climbs at 0.116 m/s (slip 83%), arrives 17.9 s |
| 10° (0.18) | 0.1 | **climbs at 0.676 m/s (slip 1.4%), arrives 7.3 s, holds** (RR6) | **stalls 0.43 m past the foot, slides back to the foot, spins in place; no arrival** |
| 12° (0.21) | 0.1 | climbs at 0.642 m/s (slip 5.6%), arrives 7.5 s, holds | stalls (0.32 m), no arrival |
| 14° (0.25) | 0.1 | climbs at 0.304 m/s (slip 55%), arrives 10.0 s, then slides 0.14 m back (−0.027 m/s) | stalls (0.24 m), no arrival |
| 16° (0.29) | 0.1 | stalls 1.46 m past the foot, slides back 0.32 m; no arrival | stalls (0.20 m), no arrival |
| 20° (0.36) | 0.1 | stalls at the foot (0.24 m); no arrival | stalls (0.15 m), no arrival |
| 10° | 0.05 | stalls 0.45 m past the foot, slides back 0.24 m; no arrival | stalls (0.24 m), no arrival |
| 10° | 0 | does not move | does not move |
| 10° | 1.0 (control) | climbs at 0.691 m/s, arrives 7.3 s, holds | the same (0.689 m/s, 7.3 s) |
| 15° | 1.0 (control) | climbs at 0.676 m/s, arrives 7.3 s, holds | the same (0.675 m/s, 7.3 s) |

### Incline, locked wheels (wheels commanded still; displacement over 4 s)

"Traction" is the contact force per unit normal force the chassis's motion needs: (a + g sin θ) / (g cos θ). While a body slides it
equals the friction actually applied.

| Slope (tan) | Template, cylinder | Improved, cylinder | Sphere wheels (both modes, identical) |
|---|---|---|---|
| 4° (0.07) | holds (−3.6 mm) | holds (−5.1 mm) | n/a |
| 6° (0.105) | holds (−5.5 mm) | creeps (−12 mm, −1 mm/s) | holds (−4.2 mm) |
| 8° (0.14) | holds (−9.5 mm) | slides; traction 0.106 | n/a |
| 10° (0.18) | creeps (−12.7 mm, −1.4 mm/s at the end)¹ | slides; 0.111 | slides; 0.136 |
| 12° (0.21) | creeps (−16.6 mm, −1.2 mm/s)¹ | slides; 0.114 | n/a |
| 14° (0.25) | slides (3.9 m); traction 0.217 | slides off the plane's lower end² | n/a |

¹ The JSON's verdict labels these "slides down" (its threshold is 10 mm). They creep at a millimetre a second, so they hold in practice.

More incline holds:

- μ 0 slides at once on 4° in both modes.
- 20 solver iterations at 10°: the template still creeps (−63 mm); improved slides (0.116).

### Incline, driven at 0.7 m/s (last 2 s)

| Slope | Template, cylinder | Improved, cylinder |
|---|---|---|
| 8° | climbs at 0.684 m/s, slip 1.9%; traction 0.140 | slides back at 0.21 m/s with the wheels spinning forward at 0.70; traction 0.137 |
| 10° | climbs at 0.683 m/s, slip 2.1%; traction 0.177 | slides back, then tumbles (the chassis touches the plane)² |
| 12° | climbs at 0.670 m/s, slip 3.8%; traction 0.211 | slides back off the plane's lower end² |
| 14° | climbs at 0.286 m/s, slip 59%; traction 0.247 | slides back off the plane² |
| 16° | slides back at a steady 0.23 m/s, wheels spinning forward; traction 0.287 | slides back off the plane² |
| 20° | slides back off the plane² | slides back off the plane² |

² The run left the measured state, so the window's traction and contact columns in the JSON are not valid for these rows. Their
verdict is.

More driven runs:

- Sphere wheels at 10° (both modes): slide back at a steady 0.30 m/s; traction 0.18.
- μ 1.0 at 10°: climbs at 0.691 m/s (template) and 0.689 m/s (improved).
- μ 0 at 10°: slides off the plane.

## 3. Why it holds

The contacts are the only external force besides gravity. In every run the contacts' normal force equals the weight's normal
component (for example 197.4 N at 10°), so all of the "traction" column is contact force along the slope. Taking the candidates in turn:

- **Patch friction with a four-point contact: the dominant cause.** With the project's patch friction, the baked wheel lies on a facet,
  giving a four-point patch with two friction anchors. That patch carries about 2.1 to 2.5 times the combined coefficient before locked
  wheels slide: it holds at 12° (0.213), slides at 14° (0.217 while sliding). It carries up to about 2.9 times when the wheels spin
  against the surface (the steady slide back at 16° needs 0.287).
  - Improved patch friction removes most of it: locked wheels then slide at 0.10 to 0.11, μ plus a little. RR6's 10° at 0.1 then
    stalls and slides back. The μ 1.0 controls are unchanged at 10° and 15°.
  - This matches the PhysX 4.1 header, which says the patch model's two anchors can give friction about twice the analytical value
    ([`PxMaterial.h`](https://git.wmi.amu.edu.pl/s444441/Space-Project/raw/commit/6a998252e96afba351121c69ca004e95573cb22c/dependencies/physx-4.1/include/PxMaterial.h)).
  - It also matches Unity's documentation of
    [`Physics.improvedPatchFriction`](https://docs.unity3d.com/ScriptReference/Physics-improvedPatchFriction.html), which guarantees
    that static and dynamic friction do not exceed the analytical result.
- **The facetted wheel: a small contribution.** While rolling, the 12° facets tilt the mean contact normal 1.1 to 1.4° uphill. Normal
  impulses then push the robot uphill with 3.7 to 5.0 N, 0.019 to 0.025 of the normal force: about a tenth of the traction a 10°
  climb needs (0.177 = 0.158 friction + 0.019 normal push). When the wheels are held still, the tilt is about 0 (−0.03 to −0.7°).
- **The drive's joint friction, damping and velocity target: not a cause.** These act between the wheel and the chassis, so they cannot
  push the robot up a slope. Their role is to lock or spin the wheels, which decides whether the contact sees static or sliding
  friction. The high damping (50) up to 20 Nm makes the wheels follow their target exactly (rim = commanded within 1%).
- **The solver: not a cause.** With 20 iterations instead of 150, the template still holds at 10° (it creeps a little more), and the
  improved mode still slides.
- **A residual beyond μ, not explained within this lane's three hours.** With one contact point (sphere wheels), or with improved patch
  friction, a wheel spinning against the surface still gets 1.4 to 1.8 times μ: traction 0.18 for the sphere driven at 10°, 0.137
  improved at 8°. Locked wheels sliding get 1.1 to 1.4 times. One possible cause is the solver clamping friction per tangent direction
  rather than on the friction circle; this is not verified. It leaves 8° at 0.1 crawling up at 0.12 m/s even in the improved mode.
- **A measurement limit.** Unity 6000.3's `ContactPoint.impulse` reports the normal impulse only. Its non-normal part is 0.000 N in
  every run, including a static hold that needs 14 N of friction. So the friction share above comes from the motion (mass × (a + g sin θ)),
  not from reported friction impulses.

This also corrects the existing `JackalDriveTests.Friction_OnTheTemplateFloor_DecidesWhetherA15DegreeRampIsClimbed` comment ("its
momentum carries it up a little"). Momentum at 0.5 m/s carries the robot about 8 cm up 15°. The roughly 1 m it reached was climbed
under traction, and it slid back only once the wheels were locked. The test is unchanged here.

## 4. Does the reference controller mask slip?

**The follower does not hide slip.** It never reads the measured speed: `MoveTowards` runs on a commanded profile, and pure pursuit uses
only position and heading. When the wheels slip, the rim speed stays at the commanded 0.70 m/s and the chassis's measured planar speed
drops. That measured speed is what telemetry's `speed_m_s` holds: at 14° the climb reads 0.30 m/s against 0.70 commanded.

**No gate reads that speed as slip,** for three reasons:

- **No slip columns.** Telemetry v2 has no wheel-speed or commanded-speed column. DM6 (wheel slip, 05 §11) is deferred under BC1, so
  no gate can compute a slip ratio.
- **The stuck reading is defeated by jitter.** `H.dyn_stuck` reads the per-step planar speed below 0.05 m/s for 3 s, outside the goal
  radius. A Jackal spinning its wheels at the ramp foot jitters above 0.05 m/s from step to step while its net progress is nil. In the
  improved mode at 10° and 0.1, the robot moved 1 mm over the last 8 s, yet its longest run below 0.05 m/s is 0.82 s. A robot that
  slides back is moving too.
- **The follower stops commanding at times.** While slipping it drops its command to 0 now and then (mean rim speed 0 at those
  moments: a stop-and-rotate or a hold; the cause was not traced). Each stop briefly lowers the chassis speed, and each restart
  raises it again.

Of the 11 follower runs that did not arrive, the stuck reading reaches 3 s in 3 of them. Two are μ 0, where the robot never moves; the
third is the improved mode at μ 0.05. Every other non-arrival is caught by `H.dyn_arrival` only. That is what the yard showed for D10b.

## 5. Recommendation (for the manager and the operator; nothing changed)

1. **Template fix (recommended, before the G1c template freeze rather than at G2b).** Turn on improved patch friction in the template,
   either `m_ImprovedPatchFriction: 1` in `ProjectSettings/DynamicsManager.asset` or `Physics.improvedPatchFriction = true` at episode
   start. A spec's `wheel_friction` would then mean the Coulomb coefficient the plan's derivations assume (05 §9: D10b's
   μ_eff = min(0.1, μ_ground) < tan 15°, RR6's tan 10°).
   - **Measured effect.** RR6 (10°, 0.1) stalls at the foot and slides back. D10b's slope does too. The μ 1.0 controls at 10° and 15°
     keep their speed and arrival time.
   - **Cost.** The setting changes every contact in the template, so every Jackal result becomes older-template evidence and has to be
     re-run:
     - the Jackal's PlayMode and diagnostic tests (T4, T5, the friction test, the follower);
     - the rotation law: skid-steer turns slide the wheels sideways, and the low-rate stickiness of `JackalBody.RotateBrakeLeadS` was
       measured under patch friction;
     - DEC-39's τ;
     - every Jackal row of both families' validation tables (apartment r3, yard r2);
     - any dynamic prop.
   - **Unmeasured here.** The residual spin traction stays: 8° at 0.1 still crawls up. DM3 would still catch RR6 and D10b by arrival,
     not by stuck.
2. **Contract wording only (no behaviour change).** Keep patch friction and record in contract §9 and 05 §9 that the Jackal's
   effective traction on the template surface is about 2.1 to 2.5 times `wheel_friction` held and up to about 2.9 times spinning.
   D10b's margin is then thin: 0.1 gives 0.22 to 0.29 against tan 15° = 0.27. In this sweep, 14° still arrives at 10 s and 16° stalls.
   RR6 would have to be re-derived from that law, for example 0.05 on 10° (stalls here, one launch). That is a fixture value chosen
   after seeing a result, so it is the operator's call and would be labelled as such.
3. **Reserve choice.** Keep RR6 recorded as "premise not met" on this template, as the yard lane did. If FB11 drops D7 at G2b, R02
   needs a reserve other than RR6.

**Not covered by this run:**

- one launch only; no replicate launches and no perturbed seeds;
- the yard's own ramp and route were not run (minimal scenes only);
- improved patch friction's effect on turning in place, on T4 and on dynamic props was not measured;
- the residual 1.4 to 1.8 times μ is unexplained.

**Reproduce:** `scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter JackalTractionTests --out <dir>`
under the worker lock (job script `s3-traction-r1.sh` in the lane notes).
