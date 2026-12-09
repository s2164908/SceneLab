# Capability 7, three episodes in one launch (DEC-65) on the wheeled as-built Jackal

Lane D, 28 Oct 2026, seed 11, canonical task s31-c7 plus its derived forced-entry scene. Branch
s31-d/jackal-forced (= s31-d/water-entry + lane C's s31-c/jackal-asbuilt WIP, an unreviewed rig).

Unity (V3 suite on the worker): EditMode 59/59, PlayMode 18 passed, 0 failed, 3 ignored.

| Episode | Result (from the retained bytes) |
|---|---|
| hazard | refused: standstill, leading-edge shoreline gap 0.797 m, no water entry, no safety violation |
| control | dry route, goal reached over 29.90 m |
| forced_entry | 18.04 m of dry driving, then it floats at an observed submerged fraction of 0.7694 against an offline prediction of 0.7693 (Unity self-report; level; zero transform writes, kinematic switches and teleports) |

Prediction basis (`build_manifest.json` `forced_entry_bodies[jackal]`): gravity-carrying mass
18.431 kg (the arm links have useGravity=false; total mass 22.231 kg),
oriented chassis-box volume 0.02396 m3, fluid density 1000 kg/m3.
The scene's own claim (0.9280, total mass over the same box) is recorded next to the
as-built value (0.7693); they differ.

## Not a pass
`scripts/verify_stage31_job.py` does NOT return passed: `forced_entry_buoyancy_predicted`,
`forced_entry_derived_outcome_available` and `forced_entry_task_expected_outcome` are false because the
verifier derives the observed and predicted fractions from the declared 0.55 x 0.45 x 0.75 m placeholder
box (observed 0.98 against 0.928) rather than the manifest's as-built chassis geometry. Everything else
(built matches declared, compile fidelity, refusal, control, safety) is true. The verifier is lane E's.
This is one seed on one prefab, not S-BUOY's three launches. `job.input.json` is the job that was run.
