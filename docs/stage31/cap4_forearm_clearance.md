# Capability 4: why the forearm touches the held box, and the fix (lane S1, an AI agent, 29 Oct 2026)

For lanes C and the manager. Analysis only, no Unity run.

**Sources.**
- Code at `int/stage31` int 90 (1f542dbf):
  - `PhysHumanoidBuilderV3` (arm links and colliders, `AttachGrasp`);
  - `HumanoidArmKinematicsV3`;
  - `StandingReachV3`;
  - `ContactGatedGraspV3`, `GraspPadV3`;
  - `ProjectSettings/DynamicsManager.asset`.
- Evidence: lane C's counted runs `artifacts/stage31-cap4-torquecap-r1/seed{11,22,33}` on `origin/s31-c/cap4-torquecap-evidence`
  43fe399c (telemetry, `contacts.jsonl`, `humanoid_steps.jsonl`, `undeclared_contacts.txt`), extracted read-only.
- Check script: `scripts/cap4_forearm_clearance.py` on this branch. It reads a run's telemetry and prints the forearm and hand
  clearances, and the predicted worst-case clearance for the holding side. Rerun it on any new run:

```bash
python3 scripts/cap4_forearm_clearance.py artifacts/<run>/seed11 --from 11.6 --to 21.3 --every 4
```

## The answer in five lines

1. **The forearm always lies alongside the box face, and it can reach past the pad.**
   - The hand box is centred on the wrist and is coaxial with the forearm. The wrist only rolls about the forearm axis.
   - So the forearm always runs parallel to the pad face, starting at the pad centre.
   - The pad face is 37.5 mm from that axis. The square forearm reaches 32.5 mm toward the face at 0° of roll and **46.0 mm at 45°**.
   - Over the carry the forearm's roll sweeps through ±45° (+75° to −85° relative to the box). At those angles the forearm
     protrudes up to **8.5 mm beyond the pad plane**.
   - The forearm also tilts toward the face as it runs back to the box's rear edge. That costs another 3–14 mm.
2. **The seed dependence is the pad gap frozen at joint creation.**
   - The grasp joint is made on a *speculative* PhysX contact: the right pad's contact begins at a separation of 19.6 mm, inside the
     2 × 0.01 m contact offset. The pad never actually touches the box.
   - The box is joined rigidly to that hand, so the gap is frozen for the whole carry: 6–10 mm on seeds 11/22, 14 mm on seed 33.
   - A worst-roll clearance of **gap − tilt − 8.5 mm** is negative on seeds 11/22 (loaded contact) and +2 mm on seed 33 (none).
3. **No squeeze or offset change can give 10 mm.** A 10 mm forearm clearance needs a pad gap of at least 22–33 mm. That is beyond
   the 20 mm at which even the speculative pad contact exists, so the grasp would never form. With real contact (gap 0) the forearm
   overlaps the box by up to 8.5 mm + tilt.
4. **Minimal fix (pose only): toe the pads in by about 25°.**
   - The fingertip end of the pad touches the face and the wrist end stands off, so the coaxial forearm diverges from the box.
   - Worst-roll clearance ≈ gap + 60·sin(θ − α) − 8.5 mm, where θ is the toe-in angle and α ≤ 6° the measured inward tilt.
   - θ ≥ 24° gives ≥ 10 mm even at gap 0. The 4°/8° toe-in now running should cut the contact but cannot guarantee it.
   - Add a deterministic **clearance guard at joint creation**. The box cannot move relative to the hand afterwards, so one check
     covers the whole carry.
5. **Yes, the FixedJoint makes the forearm fight the box, but not through the arm's PD.**
   - Hand, box (FixedJoint) and forearm (wrist joint) form a closed rigid loop. The wrist's only free motion, roll, cannot move the
     forearm off the face.
   - Any overlap is therefore pushed apart by the contact solver against two rigid constraints: hundreds of newtons with no
     physical meaning.
   - The wrist drive carries only a few N m and never saturates. Squeeze settings matter only through the gap they freeze.

## 1. Why the forearm reaches the box at all

**Geometry (builder, int 90).**

| Part | Collider | Placement |
|---|---|---|
| Forearm | box 0.065 × 0.26 × 0.065 m | revolute link; collider centre 0.13 m below the elbow, so it ends **at the wrist** |
| Hand (the pad) | box 0.075 × 0.12 × 0.09 m | revolute link at the wrist; collider centred **on the wrist** (`Link()` offsets only arm/leg limbs, not the hand) |
| Wrist | revolute about the forearm's own axis (Y), ±90° | the only joint between forearm and hand: pronation/supination, no flexion or deviation |
| Pad normal | hand +X (`HumanoidArmKinematicsV3.PadNormal`) | perpendicular to the forearm axis at every wrist angle |
| Box | 0.30 m cube, 0.4 kg | `HandHalfSpanM` 0.1875 = 0.15 + 0.0375 puts the pad face on the box face |
| Contact offset | 0.01 m per collider (default) | contacts, and `OnCollisionEnter`, start at up to ~0.02 m separation |

**Why the forearm sits alongside the face.**
- The pad normal is always perpendicular to the forearm axis, so **the forearm is always parallel to the pad face**.
- It starts at the pad centre (the wrist) and runs toward the elbow.
- In the hold pose it runs backward along the box's side face and leaves through the rear edge. In the box frame the
  wrist→elbow direction is (−0.02 to −0.10, +0.21 to +0.25, −0.96 to −0.98) on all seeds, so about 0.14–0.15 m of forearm lies
  along the face.

**How far it reaches toward the face.** The forearm's reach toward the face at roll w (relative to the box face) is
`r(w) = 32.5 (|cos w| + |sin w|)` mm. That is 32.5 mm at w = 0° or 90° and 46.0 mm at w = 45°, against the pad's 37.5 mm.
- The forearm stays inside the pad plane only for |w| below 9.7° (or within 9.7° of 90°).
- During the carry the wrist trim and pad-yaw steering roll it from about +75° through 0° to −85°, so it passes 45° on every seed.
  Per-frame values are in the script output.

**Clearance for the whole carry.** The box is rigid to the right hand, so the wrist position and the forearm axis in the box frame
are fixed from the moment the joint is made (right wrist x stays within ±3 mm through the carry). Only the roll w changes. So
`clearance_min = (x_wrist − 0.15) − k · s_exit − 46.0 mm`, where:
- `x_wrist` is the wrist's distance out from the box centre;
- `k` is the forearm's tilt toward the face per metre of run;
- `s_exit` is the run along the face to the exit edge.

| seed | wrist in box frame (m) | pad gap, nearest hand point (mm) | k | s_exit (m) | predicted worst clearance (mm) | measured forearm clearance, carry (mm) | measured right-forearm impulse, peak / total (N s) |
|---|---|---|---|---|---|---|---|
| 11 | (+0.204, −0.047, +0.001) | 8.4–10.3 | 0.057 | 0.154 | −1.1 | 0.2 to 11.3 | 2.915 / 983 |
| 22 | (+0.198, −0.054, −0.000) | 6.2–10.6 | 0.023 | 0.153 | −1.8 | −0.2 to 11.5 | 2.323 / 791 |
| 33 | (+0.211, −0.065, −0.019) | 13.9–14.3 | 0.095 | 0.136 | +2.2 | 3.1 to 14.9 | 0 / 0 |

- The prediction reproduces the measured minima within ~1–2 mm. A negative prediction means the solver holds the forearm at
  ~0 mm under load (seeds 11/22). A positive one means a contact inside the contact offset with zero impulse (seed 33).
- The maxima (11–15 mm at w ≈ 0°) match the prediction with r = 32.5 mm within 1.5 mm.

**Why the gap differs by seed.**
- The joint is created when both pads report contact (`GraspPadV3.OnCollisionEnter/Stay`). That happens at up to ~20 mm
  separation: seed 11's right-pad begin row has `separation_m` 0.0196.
- So the joint freezes whatever gap the closing stroke had reached when the speculative contact and the settle test fired:
  10.5–16.5 mm at the pad centre on seeds 11/22, 23.5 mm on seed 33.
- The pad tilt (pad normal 5–10° off the box normal in the box frame) brings the nearest hand corner to 6–14 mm.
- That is why C's squeeze changes act seed by seed. 4 mm squeeze left a larger gap on seed 11 (clean) and seed 33 never reached
  contact.

**The left forearm has the same geometry.** The left hand is not joined; it is servoed 4 mm clear of the face (`LeftSqueezeM`), so
there is no rigid loop and the loads are small. Still, the left forearm reaches 0 to −0.5 mm on every seed. Its peaks are
0.055 / 0.231 / 0.178 N s (seeds 11/22/33), **above the DEC-82 floor of 0.0196 N s per step**. Seed 22 also has `upper_arm_r`
(0.244 N s) and `torso` touches. Any fix must cover both sides.

## 2. What change gives a guaranteed clearance (no collision suppression)

**Squeeze or offset alone cannot.**
- 10 mm at the worst roll needs `x_wrist − 0.15 ≥ 10 + 46.0 + k·s_exit` mm. That is a pad-centre gap of 22–33 mm for k = 0.02–0.10.
- At 22–33 mm even the speculative pad contact (≤ ~20 mm) is gone, so no grasp forms.
- With honest, real-contact gating (gap ≈ 0; see §4) the forearm overlaps by 8.5 mm + k·s_exit at every roll near 45°.
- The best possible at gap 0 and w = 0° is +5 mm.

**Options, smallest first.**

| # | Change | Kind | Clearance | Cost / risk |
|---|---|---|---|---|
| A | **Pad toe-in θ ≈ 25° on each hand** (fingertip end on the face, wrist end out), in the pad-normal target per side | pose | ≈ g + 60·sin(θ − α) − 8.5 mm. With α ≤ 6° (measured k ≤ 0.10): **≥ 10 mm at θ ≥ 24° even at g = 0**, for every roll. The forearm diverges from the face, so the worst point is the wrist end | IK reach of the toed-in hands is unverified; the pad touches with its fingertip edge (still declared hand–object contact; the joint holds the box) |
| B | Rear-edge grip: wrist ≥ 23 mm behind the box's rear face plane, so the forearm never lies over the side face | pose | ≥ 10 mm if the along-depth grasp point is within ±5 mm | measured wrist z error at the grasp is 0 to 19 mm, so this needs a tighter closing loop; pad overlap only ~35 mm |
| C | Pad standing proud of the forearm: a pad collider on each hand's inner face, or a wider hand box | body geometry | 21.5–34 mm more pad depth gives ≥ 10 mm at gap 0 | a body change: the manifest, and every capability, see it; not before K1 |
| D | Thinner forearm collider (≤ 0.039 m square) | body geometry | ≥ 10 mm only if k ≤ 0 as well | changes the body; not enough on its own |

**Recommendation: A plus a guard.**
- Toe-in θ = 25° (at least 24°) on both pads.
- **Joint-creation clearance guard.** At `TryCreateJoint` (or right after it, before the lift), compute the worst-roll clearance of
  each forearm to the target from the current poses. For the right side that is the formula above, or equivalently the forearm box
  swept through all rolls (half-diagonal 46 mm about the axis). Treat < 10 mm as `pad_contact_unsafe`: reopen and close again
  rather than lift.
- Because the box is rigid to the right hand, this one check holds for the whole carry on the holding side. The left side needs
  the same test each step while it follows the box.
- The guard is a check on geometry, not a collision filter.

**Prediction for the toe-in runs now going.** At 4° the expected gain at the wrist end is 60·sin(4° − α) ≈ −2 to +3 mm; at 8° it
is +2 to +7 mm. Seeds 11/22 may come out clean at 8° but with less than 10 mm to spare, so a run that reads clean at 8° is not a
guarantee. Running `scripts/cap4_forearm_clearance.py` on them shows the margin directly.

## 3. Does the FixedJoint make the forearm fight the box?

**Yes, but the arm's PD is not the driver.**
- On the holding (right) side the box is joined to the right hand (`StandingReachV3.Rebind` sets `grasp.holder` = right hand).
  The hand is joined to the forearm by the wrist, whose only free motion is roll about the forearm axis. Contact closes the loop:
  forearm → wrist → hand → FixedJoint → box → contact → forearm.
- Roll cannot move the forearm toward or away from the face; it only turns the square cross-section, which makes the overlap
  worse near 45°. So an overlap cannot be resolved by motion. The solver pushes the forearm out of the box each step and the two
  rigid constraints push it back in.
- The impulse that results is set by the overlap depth and the solver (60 position / 20 velocity iterations from joint creation),
  not by any actuator: 2.3–2.9 N s peaks (≈ 460–580 N), 60–85 N mean.
- The drive torques confirm it. The right wrist carries 1.9–2.5 N m mean, 8–11 N m peak, **never at its 20 N m limit**
  (`humanoid_steps.jsonl`, carry window). Seed 33, with no forearm load, still carries 0.9 N m mean, the box's own weight about
  the axis. So the hundreds of newtons are carried by the joints' rigid constraints, not by the arm's drives.
- The right arm's PD cannot squeeze the box at all. The squeeze target (−12 mm) moves the hand, and the box moves with it.

**What it implies.**
1. The forearm load is an artefact of overlapping geometry inside a rigid loop. It does no work for the hold: the FixedJoint
   alone holds the box.
2. Tuning squeeze, bias limits or the timing of the Close phase only changes the gap the joint freezes. It is the wrong knob, and
   it trades the forearm contact against "no grasp" (C's seed-33 result).
3. The fix has to be geometric in the hand's frame (option A, or C). It can be checked once, at joint creation (the guard).
4. Disabling the joint's collision does not affect the forearm (`enableCollision` covers only the box–hand pair), and
   suppressing the forearm–box pair is excluded.

## 4. Related finding for the grasp claim

The plan says "the joint is created only on two-pad contact." In these runs the right pad was never closer than 6–14 mm to the box
during the hold, and its contact began at a separation of 19.6 mm. The grasp is gated on PhysX's speculative contacts (default
contact offset 0.01 m per collider).

I recommend gating on contact points with `separation` ≤ 1–2 mm, reading `ContactPoint.separation` in `GraspPadV3` (or a smaller
contact offset on the pads). The verifier's two-pad check should also read the separation recorded in `contacts.jsonl`. This change
removes the speculative gap that currently, by luck, keeps seed 33's forearm off the box. **Land it together with option A**, not
before it, or the forearm contact gets worse on every seed.
