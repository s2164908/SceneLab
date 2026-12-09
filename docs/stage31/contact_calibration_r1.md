# Contact calibration r1 — classes A and B, n = 10 (lane E, 29 Oct 2026, DEC-82)

Data: lane D's `s31-d/calibration` fe075f2c, `artifacts/stage31-contact-calib-r1/{jackal,humanoid}-s1..10` (20 jobs, exit 0, runtime int 113 with the modifier-thread fix, humanoid stand-balance ON). Reader: `scripts/stage31_contact_calibration.py` (this branch), report `artifacts/stage31-contact-calib-r1-report.json`. Class D (pushes) is not in this set: **detection power is not measured.**

| class | A rows | B rows | touch rows (excluded) | N_P (N·s per step) | θ_P (N·s) | set by |
|---|---|---|---|---|---|---|
| jackal wheel → ground | 40 | 0 | 0 | 0.604 | **1.3** | noise → extend to n = 20 |
| humanoid foot → ground | 20 | 0 | 0 | 2.359 | **4.8** | noise → extend to n = 20 |
| humanoid foot → static (furniture) | 0 | 14 | 1 | 0.127 | **0.26** | noise (one 2.65 mm foot–shelf row) → n = 20; r1 scene artefact, see 4 |
| jackal chassis → static (plate) | 0 | 10 | 0 | 0 | **0.02** (floor) | floor |
| humanoid head → static (plate) | 0 | 10 | 0 | 0 | **0.02** (floor) | floor |
| humanoid pelvis → static (furniture) | 0 | 5 | 7 | 0 | **0.02** (floor, thin) | floor |

Resting loads for scale: Jackal wheel 17 kg·g·dt/4 ≈ 0.21 N·s (median measured 0.30, max 0.60); humanoid foot 85 kg·g·dt/2 ≈ 2.1 N·s (median 1.89, max 2.36).

## Findings

1. **Touch rule changed (reader).** A pelvis resting on a shelf read `separation_m` 1e-6 m with 2.9 N·s per step for 30 s; the first reader binned any positive separation as near-touch, so that one row set the pelvis noise ceiling (N_P 2.9, θ_P 5.9). It is a contact. Class B now needs a realised separation of at least 0.1 mm (`TOUCH_SEPARATION_M`); below that a pair is touching. Effect: pelvis θ_P drops from 5.9 to the 0.02 floor; the other classes do not change.
2. **The humanoid pelvis rests on the furniture in 7 of 10 seeds** (peak 0.27–3.0 N·s per step, up to about 600 N, for the full 30 s; seeds 3, 4, 5, 7, 9, 10 on the table, 6 on the shelf at 1e-6 m). That is the scene geometry, not noise. It leaves the pelvis near-touch (class B) with 5 rows (peak 0 in all: gaps 1.3 to 16.6 mm), half the planned n and a thin basis for a pelvis threshold at the floor. Request to lane D: place the humanoid so the pelvis stays clear of the furniture (or add a pelvis-only plate as for the head), so class B has 10 realised gaps.
3. **Three classes are set by noise (θ_P above the floor): Jackal wheel, humanoid foot → ground, humanoid foot → static.** DEC-82 §6.6 requires n = 20 for those; lane D extends to seeds 11..20 (job set r2: Jackal same scene, humanoid on a v2 scene with the furniture 0.8 m back and a pelvis plate).
4. **The foot class is split by what the foot touches (manager, 29 Oct: applying DEC-82 as written).** DEC-82 §1 fixed the allowed kinds in advance (foot–floor, hand or pad–object, object–support, wheel–ground), so a foot on furniture is not a resting contact of an allowed kind; it is judged at its own class threshold. r1 pooled both under `humanoid/foot->static`, which would have let a foot pressing on furniture pass below the floor-contact 4.8 N·s per step. Floor contacts are now `->ground`, furniture `->static`. In r1 the furniture touched the feet at t = 0 (separation about 0.011 m), so the 0.26 for the foot on furniture rests on that artefact (one row at 2.65 mm: 0.127 N·s); the v2 scene removes it and the class may become unmeasured, in which case it takes the family's strictest threshold.
5. **No head, chassis or pelvis contact in a near-touch gap of 1.3 to 16 mm ever read an impulse above 0.** The floor 0.0196 N·s stands for those classes.
6. Unreadable bundles: none. Detection: not measured (no class D).

## Verifier switch (flagged) and what stays open

`src/scenelab/verify_v3/contact_classes.py` holds the classes (shared with the reader) and the calibrated check; the lock table `THRESHOLDS["unintended_contact_class_theta_ns"]` is **empty** (thresholds stay unpinned until n = 20 and RC1; a class without an entry takes the strictest of its family, else the floor `unintended_contact_floor_ns` 0.01962 N·s, and is counted in `unintended_calibrated_uncalibrated_classes`). Cap 2 and 4 verifications now report `unintended_calibrated_violations`, `unintended_calibrated_worst_ratio` and `unintended_calibrated_recorded` from the contact-life rows. `no_unintended_contact` gates on them only after `REQUIRE_CALIBRATED_UNINTENDED_CONTACT` flips at RC0 (then a stream without life rows fails closed). The old `begin`-row rule (0.05 N·s, which cannot fire because `begin` rows read 0) stays in force until then.

**Open for RC1: detection power.** No class D (deliberate pushes at 0.1, 0.3 and 1.0 m/s) has been run, so what size of undeclared contact each threshold actually sees is not measured; for the humanoid it waits on lane B's driven reach (due K1, Mon 2 Nov). The page for the readout must say "detection power: not measured" until then.
