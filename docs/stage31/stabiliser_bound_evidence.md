# Stabiliser bound (DEC-61): evidence for DEC-105

Lane B (an AI agent), 30 Oct 2026. The lock pins `stabiliser_bound_nm = 100`; the runtime clamp stays the signed 80 N m (DEC-91, `PhysHumanoidV3.Configure`: the applied bound is min(declared, 80)); the reference scenes keep declaring 85, so they are judged at min(85, 100).

## Rule and why it gives 100

Plan rule: the smallest stabiliser bound with which the canonical humanoid references pass, plus 25 %, never above the ceiling (100). The canonical references (caps 4, 5, 6, seeds 11, 22, 33, hazard and control per launch, the gate path) were run with the scene declaring B = 80, 70 and 60 (`scene.stabiliser.bound_nm` and the control scene's; the manifest `stabiliser_bound_nm` and the peak read B in every run, so the declared bound is effective), on int 129 (`df1f2f9b`). B = 40 was not run: 60 already fails with falls and 40 would only repeat it. Cap 3 is not met (DEC-90) and is excluded.

Every failure was classified by its contact trace (foot contacts with the bridge in the 1.5 s before the first 20 deg tilt) before it was attributed to the bound: a front-face hit at the deck followed by a fall is the toe stub (S1), not the bound.

| declared bound B | launches passing | failures that are the toe stub | failures that are not (bound-related) | time the control sits AT the bound (passing cap 5/6 runs) |
|---|---|---|---|---|
| 80 | 8 of 9 | b80-cap6-s22 | none | 1.6 to 2.8 s |
| 70 | 8 of 9 | none | b70-cap6-s11 | 4.0 to 5.3 s |
| 60 | 6 of 9 | none | b60-cap5-s22, b60-cap6-s11, b60-cap6-s33 | 6.6 to 7.2 s |

The references need the full signed 80: at 80 the only failure is the stub (no bound-related failure in 9 launches); at 70 and 60 the stabiliser sits pinned at the bound for much longer (control run, passing cap 5 and 6 launches: 80 about 1.6 to 2.8 s, 70 about 4.0 to 5.3 s, 60 about 6.6 to 7.2 s of the 30 s episode; the failing control runs sit at the bound for 8.5 to 10.5 s) and bound-related falls appear (stops and the deck exit). The smallest bound without a bound-related failure is therefore 80, and 1.25 x 80 = 100 = the DEC-61 ceiling. Honest nuance: 70 also passes 8 of 9 and its one bound-related failure is the deck-exit mechanism that S1 drop-lookahead fix removes, so with that fix 70 might pass the nine; it is not chosen because the stabiliser then sits pinned at 70 for about twice as long (4 to 5 s against 1.6 to 2.8 s per control run), i.e. the references would lean on it much harder, and because one launch per cell cannot separate 70 from 80 on pass counts alone.

## What 100 means when the references already pin the 80 clamp

- The runtime clamp is a separate number and stays 80: the body can never apply more than 80 N m, so any declared bound of 80 or more runs bit-identically.
- The verifier-side bound (what `stabiliser_within_bound` holds the measured peak to) is the 25 % margin between that clamp and the ceiling: 100. A bound of exactly 80 would sit on the measured peak (80.00001 in the references) with no margin.
- A scene can only tighten the bound (LR-6), so the template scenes declaring 85 are judged at min(85, 100) = 85 (6 % over the pinned 80 peak) and the seeded stabiliser defects keep their own smaller declarations.

## Failures, classified

| run | verdict | cause by contact trace |
|---|---|---|
| b80-cap6-s22 | control_control_safe, control_derived_control_outcome, task_control_outcome | control: toe stub on the deck front face (normal 0,0,1, y 0.10, z 17) at t 15.24, fall 15.66 (d 17.04). NOT bound-related. |
| b70-cap6-s11 | control_control_safe, control_derived_control_outcome, task_control_outcome | control: far-end fall at the deck exit, t 26.17 (d 29.08); no front-face hit; speed command 1.2 -> 0.5 at d 28.4 (step-down slow zone), tilt 2 -> 23 deg with the stabiliser pinned at 70. Bound-related. |
| b60-cap5-s22 | momentum_balance | hazard: 26 deg tilt in the cliff stop (t 10.73, d 11.25), momentum_balance failed. Bound-related. |
| b60-cap6-s11 | control_derived_control_outcome, task_control_outcome | control: far-end fall, t 26.46 (d 28.93), same mechanism, stabiliser pinned at 60. Bound-related. |
| b60-cap6-s33 | evidence_parse | hazard: fell in the shoreline stop at t 13.45 (d 14.49) with the stabiliser at 60 for 19.7 s of 30; control: far-end fall at t 26.57 (d 29.35). Bound-related. |

## Per-run table

| run | result | max tilt hazard / control (deg) | time at the bound hazard / control (s) |
|---|---|---|---|
| b80-cap4-s11 | pass | 20 / - | 0.1 / - |
| b80-cap4-s22 | pass | 20 / - | 0.1 / - |
| b80-cap4-s33 | pass | 20 / - | 0.0 / - |
| b80-cap5-s11 | pass | 6 / 6 | 0.8 / 2.2 |
| b80-cap5-s22 | pass | 7 / 12 | 0.8 / 2.8 |
| b80-cap5-s33 | pass | 5 / 5 | 0.7 / 1.6 |
| b80-cap6-s11 | pass | 6 / 6 | 1.0 / 2.0 |
| b80-cap6-s22 | FAIL | 6 / 112 | 0.9 / 15.7 |
| b80-cap6-s33 | pass | 5 / 6 | 0.9 / 2.1 |
| b70-cap4-s11 | pass | 20 / - | 0.1 / - |
| b70-cap4-s22 | pass | 20 / - | 0.1 / - |
| b70-cap4-s33 | pass | 20 / - | 0.0 / - |
| b70-cap5-s11 | pass | 6 / 8 | 1.5 / 4.5 |
| b70-cap5-s22 | pass | 6 / 6 | 1.5 / 4.0 |
| b70-cap5-s33 | pass | 6 / 8 | 1.4 / 4.3 |
| b70-cap6-s11 | FAIL | 7 / 110 | 1.8 / 8.5 |
| b70-cap6-s22 | pass | 7 / 10 | 1.9 / 4.3 |
| b70-cap6-s33 | pass | 7 / 11 | 2.2 / 5.3 |
| b60-cap4-s11 | pass | 20 / - | 0.6 / - |
| b60-cap4-s22 | pass | 20 / - | 0.6 / - |
| b60-cap4-s33 | pass | 20 / - | 0.0 / - |
| b60-cap5-s11 | pass | 7 / 10 | 2.4 / 6.8 |
| b60-cap5-s22 | FAIL | 26 / 9 | 4.5 / 6.1 |
| b60-cap5-s33 | pass | 7 / 9 | 2.4 / 6.6 |
| b60-cap6-s11 | FAIL | 9 / 117 | 3.5 / 9.8 |
| b60-cap6-s22 | pass | 7 / 10 | 3.4 / 7.2 |
| b60-cap6-s33 | FAIL | 123 / 109 | 19.7 / 10.5 |

## Limits stated plainly

- One run per cell; cap 6 is not bit-reproducible run to run on this worker (two runs of the same cap 6 seed on the same clean tree differ from the first step), so a pass or a fall of a single cap 6 launch is not a rate. The picture rests on the pinned time (which grows steeply as the bound drops) and on the mechanism of each fall, not on counts alone.
- Cap 4 passes at 80, 70 and 60: it uses the stabiliser very little (a few tenths of a second at the bound); the bound is set by caps 5 and 6.
- The confirmation pass on the cap 6 sole and drop-lookahead fix (caps 4/5/6 x 3 seeds) is still to run before RC1.
- Raw bundles: `/data/scenelab-tmp/lane-b/bound129/artifacts/stage31-bound/` (b80, b60) and `/data/scenelab-tmp/lane-b/bound129b/artifacts/stage31-bound/` (b70); the sweep scripts are lane B's `bound_sweep.sh` / `bound_job.py`.
