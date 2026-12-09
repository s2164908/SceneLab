# Capability 2 canonical pick-place, seed 11 (lane C, run c-r7, 28 Oct 2026)

Real Unity run of `fixtures/stage31/capability-jobs/capability-2.json` (Jackal 5-DoF arm takes the
0.4 kg box from the table and places it on the counter), built from branch `s31-c/cap2-grasp`.
Work by an AI agent (Claude, lane C). PlayMode was filtered to `ManualEpisodeTests` (5 tests, 0 failed,
1 ignored); EditMode 45/45 is in `editmode-results.xml`.

## What `verify_v3` says (recomputed from the raw bytes)

- With the verifier on the integration base (`verification.json`): passed = false, only
  `placement_holds`, because its support-contact clause counted contact events at or after the
  release and this contact began at t = 8.88 and never ended.
- With lane E's repaired verifier (`origin/s31-e/verify-closure` @ `d8a0bb4d`, which counts a
  resting support that covers the final 2 s window, on the target's top face, with the pads clear
  first): `verification-verifier-d8a0bb4d.json`, **passed = true, outcome `PLACED`**, every
  predicate true (placement error ~0 m, orientation error 1.74 deg, tolerance 5; stable for 20 s;
  carry tracking max 7.5 mm). Recomputed by lane C from this directory's bytes on 28 Oct 2026.
  The metric `placeholder_body_count` = 1 is the Jackal chassis box (declared placeholder in the
  build manifest); this is a single seed-11 evaluation, not the 81-run gate.

## Numbers

| Quantity | Value |
|---|---|
| Joint created at | t = 3.22 s, both pads in contact |
| Released at | t = 9.74 s |
| Carry tracking (object vs gripper) | max 7.5 mm |
| Object rotation in the hand during the carry | max 9.6 deg (diagnostic) |
| Release yaw / tilt (Unity pose) | 0.02 deg / 0.42 deg |
| Orientation error (verifier, from telemetry) | 1.88 deg |
| Teleport, unintended contact | none |

## Why earlier runs failed (r46 in the integration worktree and c-r1..c-r6, not kept)

1. Pads hung sideways of the wrist, not along the tool axis: the r46 "grasp" pinched the box's top
   edge and tore a finger off.
2. The wrist cube rested on the box top (tool centre too close to the wrist).
3. The 180 deg swing carried the box through the chassis (top at 0.45 m).
4. The box turned in the hand (soft FixedJoint to an articulation link) and the logged
   instantaneous angular velocity aliased solver jitter, so telemetry integrated to a yaw ~50 deg
   away from the real one. Telemetry now logs the mean rate over the frame for free rigid bodies.
