# Class-D detection readout, runs r1 and r2 (1 Nov 2026)

Lane D. Plan: `contact_detection_plan.md`. Run: `scripts/stage31_run_class_d.py r1 --seeds 1..10`, 10 seeds x 5 levels
(k = 0.3, 1, 2, 3, 10) x 7 classes = 350 boxes, in 60 Unity bundles (30 per family: 10 seeds x 3 lots) on the RC0 tree (head
`14c18b42`, Unity project tree `2e5489f2`), θ from E's r3 calibration table with the unrounded floor (`calib-floor`,
78e596bd). Read: `scripts/stage31_class_d_read.py ... --theta-report r3`. Bundles stay on the worker
(`artifacts/stage31-class-d-r1`); the per-level table is `class_d_r1_summary.json`.

θ is the lock's value (`unintended_contact_class_theta_ns`, RC1): foot 4.3, wheel 1.2, head, pelvis, chassis 0.01962;
the jackal arm and pad have no calibrated class and take the family's strictest, 0.01962. A detection run never
retunes θ (DEC-82), and nothing here asks to.

| class | θ (N s) | boxes that hit | median logged/true, k>=1 | k* | false alarms at k=0.3 | detected at k = 0.3 / 1 / 2 / 3 / 10 | peak/total, k=3 | verdict |
|---|---|---|---|---|---|---|---|---|
| humanoid.foot | 4.3 | 50/50 | 1.0000 | 2 | 0/10 | 0/10 / 0/10 / 10/10 / 10/10 / 10/10 | 0.64 | PASS |
| humanoid.head (r2) | 0.01962 | 50/50 | 0.9999 | 3 | 0/10 | 0/10 / 0/10 / 7/10 / 10/10 / 10/10 | 0.45 | PASS |
| humanoid.pelvis | 0.01962 | 50/50 | 0.9986 | 2 | 0/10 | 0/10 / 0/10 / 9/10 / 10/10 / 10/10 | 0.60 | PASS |
| jackal.arm | 0.01962 | 50/50 | 0.9999 | 2 | 0/10 | 0/10 / 0/10 / 10/10 / 10/10 / 10/10 | 0.43 | PASS |
| jackal.chassis | 0.01962 | 50/50 | 0.9999 | 2 | 0/10 | 0/10 / 0/10 / 9/10 / 10/10 / 10/10 | 0.59 | PASS |
| jackal.pad | 0.01962 | 50/50 | 0.9992 | 2 | 0/10 | 0/10 / 0/10 / 10/10 / 10/10 / 10/10 | 0.55 | PASS |
| jackal.wheel | 1.2 | 50/50 | 0.9999 | 3 | 0/10 | 0/10 / 0/10 / 7/10 / 10/10 / 10/10 | 0.48 | PASS |

Pass criteria (plan): ratio in 0.75-1.25, k* <= 3, at most 1 false alarm in 10 at k = 0.3.

## Reading

- All seven classes pass (six from r1, the head from the r2 rerun below): the logged impulse equals the true impulse to within 0.2 % per class (per-level medians within 0.8 %), k* is 2 for five of them and 3 for the Jackal wheel and the head, and no box at k = 0.3 or k = 1 is flagged.
- k = 1 is never detected, by design of the strict ">" on a per-step peak: the largest single-step peak is 0.4-0.65 of
  the logged total, so a hit of J = θ reads 0.4-0.65 θ. The practical detection limit of each class is J ~ 2θ
  (the Jackal wheel 3θ = 3.6 N s: 7 of 10 at 2θ, 10 of 10 at 3θ; the head 7 of 10 at 2θ). Stated blind spot band: impulses from θ up to ~2θ
  (~3θ for the wheel and the head) are logged in the total but stay under the per-step test.
- Pelvis: detection limit about 0.039 N s (9/10 at 2θ, 10/10 at 3θ). Chassis likewise (9/10 at 2θ).

## humanoid.head: r1 missed, r2 measured it

r1: all 50 head boxes, launched sideways (±x at the head's height), hit the upper arm first (`upper_arm_l` 30 times,
`upper_arm_r` 20) and never the head. The all-parts logged total still equalled the true impulse (e.g. 0.03986
against 0.04001 N s), so the logger was fine: a launch-geometry defect. The arms hang at |x| 0.21 beside a head link
that is 0.18 m wide.

r2 (head only, `stage31_run_class_d.py r2 --classes humanoid.head`, 10 seeds x 3 launches = 30 Unity runs, all exit 0):
the boxes now come along z, from the front (`head_f`, travelling -z) and the back (`head_b`, +z), 0.10 m wide. Why ±z
and not from above: it is the pelvis pattern (50 of 50 hits in r1), it needs no new launch mechanics (a box dropped from
above would need a vertical start and a gravity-off hold that the generator does not have), and the head link is as
deep as it is wide, so a front/back box meets it squarely between the shoulders. Result: 50 of 50 boxes hit the head,
no collateral part touched, logged/true 0.9999, k* = 3 (7 of 10 at 2θ, 10 of 10 at 3θ), no false alarm at k = 0.3,
peak/total 0.45 at k = 3. θ = 0.01962 was not touched.

Runtime of the two runs. r1: RC0 head `14c18b42` (merge of PR #129). r2: `79df7095` on `s31-d/rc1-classd`
(main `aacb7a96` plus the generator change and its tests). Between them `UnityProjectV3`, `UnityProject` and
`UnityProjectV2` are byte-identical (`git diff 14c18b42 79df7095` is empty for them), and so are the logger and reader
code (`src/scenelab/verify_v3/contacts.py`, `contact_classes.py`, `scripts/unity_v3_suite.py`). What differs under
`src/` is the verifier (`obligations.py`, `support_proximity.py`), the memory and plan code and the lock values, none of
which a class-D bundle's contact log depends on; under `scripts/` the class-D generator and runner (this change) and the
calibration script (the unrounded floor, which the reader's θ file already used for both runs). The two runs read the
same θ file (head, pelvis, chassis, arm, pad 0.01962; foot 4.3; wheel 1.2).

## Not covered

Limb-driven detection (a humanoid limb pushing a body, instrument 2, B's `calibration_reach`): not measured here.
Class-D boxes are dynamic projectiles with a known impulse; the stated blind spot band above applies to them.
