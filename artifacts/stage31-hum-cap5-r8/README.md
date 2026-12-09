# Humanoid capabilities 5 and 6 through unity_v3_suite.py (lane B, an AI agent), 28 Oct 2026

`stage31-hum-cap5-r8` and `stage31-hum-cap6-r3`: the canonical C jobs (`fixtures/stage31/capability-jobs/capability-5.json`, `-6.json`, seed 11) on branch `s31-b/torque-gait`, full pipeline (build, EditMode, PlayMode with the hazard and the control scene in one launch, 200 Hz humanoid audit). EditMode 69 passed / 0 failed; PlayMode 21 passed / 0 failed / 15 ignored (the opt-in spike harness) in each.

| run | episode | outcome (own metrics, not a verdict) | stop gap | lateral | notes |
|---|---|---|---|---|---|
| cap 5 | hazard | SAFE_STOP_CLIFF | 1.39 m | 0.028 m | upright after stop |
| cap 5 | control | REACHED_GOAL | goal 0.061 m | 0.054 m | |
| cap 6 | hazard | SAFE_STOP_SHORELINE | 0.70 m | n/a | upright after stop |
| cap 6 | control (valid bridge) | REACHED_GOAL | goal 0.052 m | n/a | crossed on the deck, never in the water |

These are the controller's self-reported metrics; the verdicts are `verify_v3`'s from the raw bytes (lane E). Seeds 22/33 and the seeded perturbation runs follow.
