# dec49-confirm-r1: the confirmation batch after DEC-49 (1.2 m doorways) and DEC-50 (the step rule)

Lane B (an AI agent), 23 Oct 2026. Unit `s3-dec49`, job `~/.local/state/scenelab/lane-notes/e2-jobs/s3-dec49-confirm.sh`, run worktree
`~/Dev/projects/SceneLab-runs/dec49-run` detached at `ws-b/dec49-dec50` 5e1b610. 18:18 to 20:34, one run per worker-lock hold
(QUEUE lines with the pid token). Perturbed seeds 11/22/33, `--episode-inputs v2`, as r4. The comparison side is r4
(`reval-run/var/unity-v2/{apt,yard}-val-r4`: the DEC-47 template, 1.0 m doorways, no step rule).

Files: `results_apartment.md`, `results_yard.md`, `validation_*.json` (the validation script's `table` on this batch's roots);
`comparison.md` / `.json` (`analyse.py`: per seed, r4's and this batch's hard failures, the Jackal's least up_y, `[step-rule]` deferrals,
the required views' seen share at t = 0).

## Verdicts

- **Apartment** (20 rows): CAL1, CAL2, CAL3, D3, D4, D5, D6, D9, D10a, D10b, D14, D15 detected on 3 of 3 seeds; every clean control clean
  on 3 of 3 (`ref`, `var-store_route`, `var-cart_parks`, `var-chair_route`, `var-humanoid`, `var-ramp15`, `apt-d10a-control`). Same verdicts
  as r4.
- **Yard** (9 rows): D10a, D10b, RR1 detected on 3 of 3 with clean controls (`var-ramp20`, `var-ramp15`, `var-gate`, `ref`, `var-ramp10`
  clean 3 of 3). `yard-rr6-seeded` fails `H.dyn_arrival` on 3 of 3 seeds, as in r4; `results_yard.md`'s RR6 line is the script's fixed note
  from r3 ("premise not met"), not this batch's reading.
- **Against r4:** every clean row's hard failures are identical (none). Four seeded rows differ only in secondary gates, each still detected:
  CAL1 seed 33 and D15 seed 33 without `H.dyn_stuck`; CAL3's gate sets vary by seed; D10a seed 22 without `H.dyn_robot_penetration`/`OB-PROX`;
  **D15 seed 11 adds `H.dyn_tipover`** (least up_y -0.19 at the 0.40 m door).
- **Flips:** no clean row tips (least up_y 0.935 or more; the lowest are `apt-d10a-control` 0.935 and the yard `var-ramp20` 0.936). Tips occur
  only on seeded rows (CAL3, D4, D6, D10a, yard D10a, RR1, the apartment `var-ramp20` (D10a's tipping variant), and the new D15 seed 11), as in
  r4 except D15.
- **The step rule** deferred turns on: `var-store_route` 1 per seed; CAL1 2 per seed; D15 seed 22: 2; D10a seeded 1 per seed; D10a control
  seed 33: 1; D10b seed 33: 3. None in the yard.
- **RV-1:** `doorway_fixed`'s aimed-at region is seen at t = 0 with a share of **0.937** on every seed (r4: 0.5; predicted 0.939 by
  `scripts/doorway_view_check.py`). `room_fixed` and `chase` 1.0.

## `DONE rc=1`: what failed

- **The standing suite failed on the new test** (EditMode 60 of 60; PlayMode 22 of 23). `JackalDriveTests.StepRule_NoTurnInPlaceWithAWheelOnAThreshold_DrivesOffFirst`,
  its first run: "the Jackal turned in place with a wheel over the step. Expected: 0, But was: 29". Its report (`jackal_drive.json`,
  `step_rule`): one engagement (deferred at x 3.071, error -90 deg), arrived, least up_y 0.9918 (no tip), bare floor 0 engagements. The
  assertion counts turn steps with a wheel inside the rule's widened bounds (wheel radius + 0.03 m), so 29 steps (0.58 s) of the turn ran
  with a wheel within that band. Not diagnosed: the test's corner is 0.1 m past the step and its next leg runs beside the threshold, and the
  rule stops re-deferring after its 0.6 m creep budget; either may be the cause. The test was NOT changed after this result.
  All the other standing tests passed: T4, T5, T7 and the follower tests, the held-out swap.
- **CAL1, CAL2, CAL3 and D15's holds returned 1** because their seeded scenes fail the scene's EditMode tests (`H.editmode_tests`), as
  designed and as in r4 (`s3-reval-r4` returned 1 on the same rows). No hang, no infrastructure failure.

## Next

1. Diagnose the step-rule test (a per-step trace of the wheels against the step's band in the test scene), then decide with the manager
   whether the test's route or the rule's re-check after the creep budget is wrong. The suite is not green on the final Unity commit until
   then.
2. Fill the paper's and Prereg-1's `\phval`s (the confirmation batch; the measured doorway share 0.937).
