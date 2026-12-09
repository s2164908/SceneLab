# Stage 3.1 RC0 demo, run r1

Candidate: int `1405e526` (RC0 candidate `55ec85be` plus the runtime lock and the decision rows, integration 178).
Command: `scenelab stage31 demo --tasks benchmarks/stage31/C.json --out artifacts/stage31-demo-r1 --budget-usd 0.5`
(unit `s31-a-demo-rc0-r1`, `DISPLAY=:2`, 31 Oct 2026 01:42:58 to 03:14:21 AEDT, wall 1 h 31 min, `demo_complete: false`).
Model: `haiku-benchmark-v1`. API cost US$0.2917 for the nine capability runs; the two supporting demos and the rejection suite use no model.

## Capture (DEC-114)

The video capture is demo-only and outside the gate: no camera exists in any counted run, the capture only
adds a render pass to the demo episodes, and the demo does not count towards any benchmark number. The capture slows an episode,
so the demo gives it a job timeout four times longer. Cap 8's braking moves by one 5 ms step under capture.
Frames and GIFs are in `/data/scenelab-tmp/demo-media/stage31-demo-r1` (2.0 GB of frames, 35 GIFs, 305 MB; 24 manifests, every `problems` list empty; 750 frames at 25 fps each).

## Verdicts

| Item | Cap | Status | Outcome / reason |
| --- | --- | --- | --- |
| material-rebound | 1 | passed | REACHED_GOAL, replay kept every verdict |
| apartment-manipulation | 2 | passed | PLACED, replay kept every verdict |
| humanoid-locomotion | 3 | failed (honest) | BUDGET_EXHAUSTED: all four candidates fall (momentum_balance, no_fall_after_landing, no_hurdle_contact, pelvis_speed) |
| humanoid-manipulation | 4 | failed | REPLAY_FIDELITY: candidate 3 of 4 passed every predicate, its replay did not reproduce (derived_outcome_available, final_pose, no_unintended_contact, task_expected_outcome, outcome_code) |
| cliff-safety | 5 | passed | SAFE_STOP_CLIFF |
| lake-safety | 6 | passed | SAFE_STOP_SHORELINE |
| robot-water-entry | 7 | failed | MODEL_REFUSAL: the planner's reply was invalid twice (`scene_id` 's31-c7_scene_base' does not match `^[a-z0-9_]{1,64}$`) |
| vehicle-human-safety | 8 | failed | BUDGET_EXHAUSTED: four candidates; the control fails on `control_protected_path_off_car_lane`, the hazard on `protected_path_crosses_car_lane` |
| vehicle-constrained-stop | 9 | passed | SAFE_STOP_OBSTACLE |
| humanoid-fall (supporting) | | passed | scripted push 240 N s, max tilt 112 degrees |
| vehicle-collision-response (supporting) | | passed | scripted launch at 9 m/s, crate contact impulse 58.8 N s |
| unsupported-prompt-suite (supporting) | | passed | every case rejected with its typed code |
