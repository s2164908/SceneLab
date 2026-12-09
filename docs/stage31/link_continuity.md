# A flailing humanoid link is not a teleport (lane E, 30 Oct 2026)

`verify_v3/telemetry.Telemetry.parse` refuses a stream whose pose jumps further than the velocity can explain
(`_check_actor`: displacement above `|dv| dt + 0.05` **and** above `dt max|v| + 0.05`). The cap 3 fall
`s31-c3-s33` (`/data/scenelab-tmp/lane-a/stage31-prerc0-dryrun-r1-C/s31-c3-s33`) was rejected with
`humanoid/shin_r: non-continuous pose at t=17.4 (displacement 0.1798 m)`, an `evidence_parse` error, instead of a clean
`FELL` (s11 and s22 of the same task report `FELL`).

## What the gate does with `evidence_parse`

`api.py` returns `Verification(predicates={"evidence_parse": False}, compile_fidelity=False, error=...)`: no outcome
code, `failed = ("compile_fidelity", "evidence_parse")`, and nothing else is evaluated (no safety violation, no
momentum audit, no `FELL`). It is a **fail with the wrong label**, not an infra retry and not ATTENTION. A cap 3 run
fails honestly anyway (DEC-90), but a cap 6 crest roll or any honest run whose shin merely flails would be reported as
a compile/evidence fault.

## Root cause (from the bytes, not a guess)

* The 17.38 → 17.40 s step moves the right knee `(0.111, -0.110, -0.088)` m = 0.18 m = 9 m/s. The same link's COM
  velocity is 6.5 m/s at both ends and `|dv| = 4.0 m/s`, so velocity explains 0.13 m: the displacement exceeds both
  limits by a few centimetres.
* **Pose and velocity are not the same point.** `EpisodeRunnerV3.WritePart` writes `transform.position` (the link
  origin, the joint) and `ArticulationBody.linearVelocity` (the centre of mass). In `PhysHumanoidV3.Link` the shin
  collider hangs below its knee (`box.center = (0, -size.y/2, 0)` = 0.175 m), so a spinning shin moves its origin by an
  extra `omega x r`. The shin spins at 22 rad/s here (`wz = -17.2`, `wy = 13.6`), i.e. 3.9 m/s at the origin.
* Check with the bytes: with the origin velocity `v - omega x (R c)` (rotations from `telemetry/rotations.csv`,
  `c = (0, -0.175, 0)`), the frame error at 17.40 falls from 0.089 m to 0.017 m, and over the whole stream from a
  99th percentile of 0.080 m to 0.029 m (median 0.0042 → 0.0007).
* Fitted for every part over 61 humanoid bundles (`/data/scenelab-tmp/lane-e/linkcont/fit.py`, 1-D scan of the
  local-Y offset): shin −0.175, forearm −0.125 (the capsule centre is −0.13), thigh, hand, upper arm, pelvis, torso and
  head 0, foot −0.025 along Y (the box centre is `(0, -0.0375, 0.045)`, 0.059 m away). It matches the builder.
* Fall spins are real: the maximum `|omega|` over those bundles is 41 rad/s at the shin and 43 rad/s at the thigh
  (S1 measured 26–29 rad/s at the shin and foot). It is **legitimate flailing, not a teleport**.

## The change (one line of physics, one table)

`LINK_COM_OFFSET_M` = `{shin: 0.175, forearm: 0.13, foot: 0.059}` (the origin-to-collider-centre distance in
`PhysHumanoidV3.Link`; every other humanoid link and every other actor: 0). The "instantaneous" leg now compares the
displacement with `dt (max|v| + r max|omega|)`: the fastest a rigid link's origin can move given its own measured
spin. A link whose origin is its centre of mass is unchanged. The `|dv| dt + 0.05` leg is unchanged, so a jump must still
exceed both.

Not a blanket raise: the allowance for a shin at the fastest honest spin (43 rad/s) is 0.15 m per frame, and it
exists only while the link is measurably spinning. A forged jump of 0.35 m on a rotating shin, forearm or foot, a 0.18 m
jump of a resting shin, and any jump of a pelvis, thigh, torso, head, upper arm or hand still fail
(`tests/verify_v3/test_link_continuity.py`), as does a +0.4 m forgery of one frame of the real s33 bytes.

## Proof

* Tests: `tests/verify_v3/test_link_continuity.py` (18; red before the change for the flailing shin and the real s33
  bytes, green after). `tests/verify_v3` + `tests/stage31`: 1,374 passed. Adversarial closure: 30/30.
* Old rule vs new rule over every humanoid bundle under `/data/scenelab-stage31` and `/data/scenelab-tmp`
  (`/data/scenelab-tmp/lane-e/linkcont/ba2.py`, 16,050 bundles): 24 raised before, 16 raise after. The 16 are the
  synthetic forged fixtures that pytest leaves in `pytest-of-user/*/test_humanoid_capability_evide0` (they must
  raise). The **8 real bundles** that raised now parse: `s31-c3-s33` (shin_r, 0.180 m), `b60-cap6-s33` (shin_r, 0.242 m,
  lane B's bound run), lane C's `rc0-dry` `cap3-hit` (shin_l, 0.180 m), `cap5-counted-r2/s33` (shin_l, 0.094 m), `s31-c6-s53/control`
  (shin_r, 0.201 m) and three older-build cap 6 controls (0.113, 0.300, 0.575 m; the last at a COM speed of 26 m/s,
  which the old test only just rejected). A bundle that parses before still parses (the allowance only grows).
* Full verifier on lane A's three cap 3 bundles: `s31-c3-s33` now reads `FELL` with the same failed predicates as
  `s11` and `s22` (`momentum_balance`, `no_fall_after_landing`, `no_hurdle_contact`, `pelvis_speed`,
  `task_expected_outcome`); before: `evidence_parse` / `compile_fidelity`.
