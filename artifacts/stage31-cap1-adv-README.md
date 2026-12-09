# Capability 1 adversarial builds (lane D, 28 Oct 2026; labelled, never part of a benchmark job)

The job switch `adversarial_build` (Editor/Build/AdversarialBuildV3.cs) makes the builder cheat on purpose while the
manifest still reports what was really built, so a verifier that compares built with declared must catch it.

- `stage31-cap1-adv-material-r1`: the PVC ball's collider carries the **steel** material while its part keeps the declared `pvc`.
  `verify_stage31_job` result: `passed: false`, `built differs from declared: body_bounciness:pvc_ball_v1`. The physics alone
  does not reveal it (restitution still reads 0.5562 because the declared pair table is keyed by the declared part material), which
  is why the check lives on the built-versus-declared comparison.
- `stage31-cap1-adv-ccd-r1`: the ball's continuous collision detection is switched **off** (read from the build manifest's
  `collision_detection`). See the end of this file for its verdict.

## CCD-off verdict (retained: `stage31-cap1-adv-ccd-r1/verification.json`)
`passed: false`, error `built differs from declared: collision_detection:pvc_ball_v1:Discrete!=ContinuousDynamic`. The rebound
itself still reads restitution 0.5562, apex 0.3227 m (so only the built-versus-declared comparison catches the cheat). A first
attempt hit a Unity suite timeout in the EditMode stage (an infrastructure event, retried once per the policy; the failed attempt
is not retained).
