# Enhanced Determinism trial on the S3-B27 bytes (r1)

Run on the Linux worker on 2026-10-16 (20:35 to 20:41 local time, under the worker lock) by the E2 lane, an AI agent session. Question: the
plan lists Enhanced Determinism as template-owned (05 "Template-owned determinism", 03 §2, 06), but `UnityProjectV2/ProjectSettings/DynamicsManager.asset`
(and the stage-2 `UnityProject/`) have `m_EnableEnhancedDeterminism: 0`. Does switching it on remove the last-digit difference of settling props between runs
(`../telemetry-v2-r3/`, `../telemetry-v2-r4/`)?

The code is commit `402c987` (the S3-B27 acceptance code) plus that one setting, in a disposable branch that is not merged (`ws-b/determinism-trial`, kept as the tag `archive/ws-b/determinism-trial`, commit
`b55dccf`); the suite is `scripts/unity_v2_suite.py --playmode` under `config/runtime.lock.json`. The apartment ran in two fresh launches and the yard in one.
All three launches pass (EditMode 27 of 27, PlayMode 6 of 6, each).

**Result: it does not.** With the setting on:

| | First run of a fresh launch | In-session replays |
|---|---|---|
| apartment, launch 1 and launch 2 | identical to each other, whole trace byte for byte (`compare_trial_launch1_vs_launch2_apartment.json`) | run 2 differs from run 1 at `chair_01`, `t = -2.0`, by 1.4e-6 m and 4.6e-5 degrees; run 3 equals run 1 (`replays.json`) |
| street_yard | whole trace equals r3's first run (the state r3 took) | all three runs identical |

Against r4 (setting off) the robot telemetry, navtrace and lights are identical and the objects differ at the same first sample by the same amounts
(`compare_r4_vs_trial_*.json`). The first-run state is again fixed by the project's bytes (the setting is one of them): the trial's bytes took the state of r3's
(chair x 5.499996), r4's the other. So the setting changes which of the two last-digit states a given project takes, and not that there are two; it is not the lever.
Two fresh launches of identical bytes agree here too (the apartment pair). This was measured on the placeholder Jackal (no articulation): whether it
changes the articulation Jackal's replays is a separate run (S3-B25).

Files: per run `summary.json`, `replays.json`, `playmode.xml`, `first_in_session/episode_receipt.json`; `compare_*.json` from `scripts/unity_v2_launch_compare.py`.
