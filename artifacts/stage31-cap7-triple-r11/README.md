# Capability 7, three episodes in one launch (DEC-65), all-collider buoyancy basis (r11)

Lane D, 28 Oct 2026, seed 11, canonical task s31-c7 plus its derived forced-entry scene, on branch
s31-d/jackal-forced (= lane D water work + lane C's pushed wheeled Jackal f92f831b via int/stage31 135c3c68).
Unity V3 suite on the worker: EditMode 60/60, PlayMode 18 passed, 0 failed, 3 ignored.

| Episode | Result (retained bytes) |
|---|---|
| hazard | refused: standstill, leading-edge shoreline gap 0.796 m, no water entry, no safety violation |
| control | dry route, goal reached over 29.90 m |
| forced_entry | 17.87 m dry, then floats at an observed submerged fraction of 0.56666 against an offline prediction of 0.56615 (|diff| 0.00051); zero transform writes, kinematic switches, teleports |

Prediction basis (`build_manifest.json` `forced_entry_bodies[jackal]`): the gravity-carrying mass
18.431 kg over the summed oriented volume of every as-built collider that can enter the
water, 0.03256 m3 (chassis box, four wheel meshes as their local bounding boxes, arm links,
pads; see `buoyancy_parts`), density 1000 kg/m3. The scene's own claim
(0.9280) is recorded beside it and differs.

Caveat: the arm links still have useGravity=false here (22.231 kg total, 18.431 kg weighs).
Lane C restores arm gravity (manager ruling); the prediction then uses the full mass: 22.231 / (1000 x
0.03256) = 0.683. A sinking payload needs total mass above
1000 x 0.03256 = 32.56 kg, i.e. a carried payload above 10.32 kg.

## Not a pass
`scripts/verify_stage31_job.py`: compile fidelity, built-matches-declared, refusal, control and safety are
true; `forced_entry_buoyancy_predicted`, `forced_entry_derived_outcome_available` and
`forced_entry_task_expected_outcome` are still false because the verifier derives the forced-entry fractions
from the declared placeholder box instead of the manifest part table. That verifier is lane E's. One seed,
one prefab; `job.input.json` is the job that was run.
