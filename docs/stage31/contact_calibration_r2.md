# Contact calibration r2 — classes A and B, n = 20 (lane E, 29 Oct 2026, DEC-82)

Data: lane D's `s31-d/calibration` 8bf2dff8: `artifacts/stage31-contact-calib-r2h` (humanoid scene v2, seeds 1..20: furniture moved back 0.8 m, pelvis plate behind the pelvis, gap sweep 2..13.7 mm) and `-r2j` (Jackal seeds 11..20, r1's scene); the Jackal set is r1 seeds 1..10 + r2j 11..20, the humanoid set is r2h 1..20 alone (r1's humanoid scene had the furniture touching at t = 0). All 30 jobs exit 0; runtime int 113 + D's scripts (not int 121: a confirmatory run at RC0 is open). Reader `scripts/stage31_contact_calibration.py`, report `artifacts/stage31-contact-calib-r2-report.json`. Class D is not in this set: **detection power is not measured.**

| class | A rows | B rows | touch (excluded) | N_P (N·s per step) | θ_P (N·s) | r1 (n = 10) |
|---|---|---|---|---|---|---|
| jackal wheel → ground | 80 | 0 | 0 | 0.612 | **1.3** | 1.3 |
| humanoid foot → ground | 40 | 0 | 0 | 2.321 | **4.7** | 4.8 |
| jackal chassis → static (plate) | 0 | 20 | 0 | 0 | **0.02** (floor) | 0.02 |
| humanoid head → static (plate) | 0 | 20 | 0 | 0 | **0.02** (floor) | 0.02 |
| humanoid pelvis → static (plate) | 0 | 12 | 0 | 0 | **0.02** (floor) | 0.02 (5 rows) |
| humanoid foot → static (furniture) | 0 | 0 | 0 | none | unmeasured → family-strictest (0.02) | 0.26 (r1 artefact) |

The two noise-set classes (wheel, foot → ground) now rest on n = 20 and moved by 0.1 N·s at most (1.3 unchanged; 4.8 → 4.7), so DEC-82 §6.6 is met for them. No touch row remains: the v2 scene has no furniture contact.

## Limits

1. **Pelvis near-touch is thin and short.** 12 of 20 seeds produced a pelvis–plate contact (seeds 3, 4, 6, 10, 16, 17, 19, 20 produced none: the gap was already open when the first step ran), and those contacts lasted 0.16–0.38 s (median 0.30 s), not the protocol's 5 s hold: the pelvis creeps away from the plate in stand mode. The measured peak is 0 in every row (realised gap 1.9–20 mm), so the pelvis floor rests on 12 brief near-touches. The protocol's pelvis class B is **met only partly**; a held-gap pelvis scene needs lane B's driven stand (K1/K2).
2. **Foot on furniture has no data.** The v2 scene removed every foot–furniture contact, so `humanoid/foot->static` is unmeasured and takes the family's strictest threshold (the 0.02 floor) until a scene puts a foot within the contact offset of furniture.
3. **Head and Jackal chassis** held 30 s at realised gaps of 4.9–16.6 mm and 2.0–13.7 mm: every peak is 0.
4. **Detection power** (class D, deliberate pushes at 0.1, 0.3 and 1.0 m/s) is still not measured; for the humanoid it waits on lane B's driven reach (due K1, Mon 2 Nov). Open for RC1.

The thresholds stay unpinned in the lock (`unintended_contact_class_theta_ns` is empty) until RC1; this page gives the values to freeze there.
