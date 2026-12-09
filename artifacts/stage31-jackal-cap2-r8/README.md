# Capability 2 on the as-built wheeled Jackal, seed 11 (lane C, 28 Oct 2026)

Real Unity run of `fixtures/stage31/capability-jobs/capability-2.json` from branch
`s31-c/jackal-asbuilt`: the admitted A01 articulated Jackal (aluminium chassis, four rubber wheels as
revolute ArticulationBody joints with velocity drives, the 5-DoF arm joined to the same articulation on
the URDF `mid_mount` frame, no placeholder) takes the 0.4 kg box from the table and places it on the
counter. Work by an AI agent (Claude, lane C). EditMode 49/49 (`editmode-results.xml`); the PlayMode
run is filtered to the documented-episode test (1 passed).

## Verdict (recomputed from the raw bytes)

`scripts/verify_stage31_job.py` with lane E's verifier (`origin/s31-e/verify-closure` @ `fdfec3ef`,
`verification-verifier-fdfec3ef.json`): **passed = true, `PLACED`**, every predicate true, placeholder
count 0. This is one seed-11 evaluation, not the 81-run gate, and it counts once that verifier is on
`int/stage31`.

| Quantity | Value |
|---|---|
| Grasp / release | joint on two-pad contact at t = 2.88 s, released at t = 10.94 s |
| Placement error / orientation error | 0 m / 0.87 deg (tolerance 5) |
| Release yaw / tilt (Unity pose) | 0.27 deg / 1.14 deg |
| Base drift of the chassis | 0.72 mm (S-ARM1 limit 10 mm) |
| Held-object offset change (S-ARM1) | **10.1 mm, limit 2 mm: not met** (`scripts/s_arm1_report.py`) |
| Undeclared external force | none: the arm moves by joint drive targets only, the wheels by wheel drives |

The manifest records the Jackal's per-link masses (22.231 kg), chassis collider and mount heights, and
the world axis of every driven joint (`joint_axes_world`: yaw up, pitch and wheels lateral, roll
forward); `tests/stage31/test_jackal_as_built.py` compares them with `src/scenelab/stage31/jackal_as_built.py`.

## How the sequence works (all by physics, no transform writes)

Orient the stowed arm to the object, fold to a pre-position above the box, approach radially and
descend so the pads straddle it (wrist rolled so the pads close parallel to the box faces), close, lift,
swing 147 deg round the rear of the robot (yaw range +/-270 deg) at a radius that clears the wheels, set
the box down, release when the box is seated, open.
