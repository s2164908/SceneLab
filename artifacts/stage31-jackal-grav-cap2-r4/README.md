# Capability 2 on the as-built wheeled Jackal with gravity on every link (lane C, 28 Oct 2026)

Real Unity runs of `fixtures/stage31/capability-jobs/capability-2.json` (seed 11 here, seeds 22 and 33
in `../stage31-jackal-grav-cap2-seed22`, `-seed33`) from branch `s31-c/jackal-gravity`. Work by an AI
agent (Claude, lane C). Every Jackal link carries gravity (EditMode asserts `useGravity` on every link);
the arm drives hold the 4 kg arm and the 0.4 kg object (shoulder 1500 N.m/rad, force limits 50/40/15
N.m; worst-case holding torques 11/6/2.2 N.m). The arm moves by joint drive targets only, the wheels by
wheel drives; no external force.

## Verdict (recomputed from the raw bytes, `scripts/verify_stage31_job.py`)

| Seed | verify_v3 | grasp -> release | orientation error | S-ARM1 carry / whole | chassis drift |
|---|---|---|---|---|---|
| 11 | PLACED, every predicate true | 4.74 -> 12.58 s | 0.88 deg | 0.82 / 1.27 mm | 3.14 mm |
| 22 | PLACED, every predicate true | 4.74 -> 12.58 s | (see json) | 0.66 / 1.21 mm | 3.03 mm |
| 33 | PLACED, every predicate true | 4.74 -> 12.58 s | (see json) | 0.60 / 1.19 mm | 3.11 mm |

`verification.json` in each directory is the verifier's full output; `s_arm1_seeds_11_22_33.json` the
S-ARM1 readout (`scripts/s_arm1_report.py`: the object-to-pad-midpoint offset change relative to the
grasp, over the carry [lift-off to touch-down] and over the whole grasp-to-release interval, which
includes the set-down). Both windows are under the 2 mm criterion. These are single evaluations on
three seeds, not the S-ARM1 spike (10 trials plus 3 fresh launches) nor the 81-run gate.

## Why the earlier version of this rig failed with gravity on, and what fixed it

1. The stowed arm hung (drives had no stiffness before the first target): holding gains from build time.
2. The yaw sweep from the stowed pose brushed the box with the pads: the arm folds above the chassis
   first, then sweeps.
3. The descent grazed the box (13 mm clearance once contact offset counts), which the verifier reads as
   an early release: the open gripper now clears the object by 41 mm per side.
