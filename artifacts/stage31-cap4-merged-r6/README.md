# Cap 4 (humanoid pick-place) seeds 11/22/33 on the merged head (lane C, 29 Oct 2026)

Code: s31-c/cap4-manip d9aa184a (= int/stage31 f016914f + lane E's verify-closure 0d21f8bc + lane B's torque-gait
via int + the cap-4 manipulation: StandingReachV3, 5-DoF IK, holder = right hand). One Unity launch per seed with the
seeded perturbation; the seed-11 launch is the full V3 suite (EditMode 90/90, PlayMode 27 passed / 0 failed /
15 skipped). verification.json = scripts/verify_stage31_job.py of the merged tree (97297a4d + the cap-4 commits).
All three: PLACED, passed, no failed predicate. Holder-frame held error 13.0 / 10.9 / 1.0 mm (limit 20),
one joint lifecycle (hand_r), placement error 0.0 m, angle error 1.67 / 1.03 / 2.45 deg (limit 5),
cumulative vertical momentum residual 0.291 / 0.269 / 0.264 N.s (limit 2.0); allowance totals 1.99 / 6.84 / 1.78 N.s.
