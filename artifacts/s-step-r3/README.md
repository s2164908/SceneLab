# Spike S-STEP (S3-B24), run r3: one physics step per frame under `Time.captureDeltaTime`

Run on the Linux worker on 2026-10-16 (05:14 to 05:16 local time, under the worker lock) by the E2 lane, an AI agent
session, from commit `ff0a3c2` on `ws-b/s-urp-step`, with `scripts/unity_v2_playmode.py --assembly SceneLab.V2.SpikeTests
--test-filter ...StepSpikeTests` (Unity 6000.3.25f1, Vulkan, RTX 3060). It follows two attempts that left no
complete data and the incomplete run `../s-step-r2/` (a test defect, fixed).

**Result: passed; the stepping route holds.** The PlayMode phase of a job runs with `Time.captureDeltaTime = 0.02 =
fixedDeltaTime` (05 §11, "Time origin"), so that every frame advances exactly one physics step and the telemetry and
the probes land on exact steps. Counting `FixedUpdate` calls per frame over 1,600 frames (a 2 s pre-roll and a 30 s
episode) in each scenario (`s_step.json`):

| Scenario | Frames with exactly one physics step | Fixed time elapsed | Frame wall time |
|---|---|---|---|
| plain frames | 1600 of 1600 | 32.0 s (expected 32.0 s) | 0.55 s |
| a camera rendering into a render target and reading it back every frame | 1600 of 1600 | 32.0 s | 4.6 s |
| every 10th frame held up 60 ms (a frame three times the step) | 1600 of 1600 | 32.0 s | 10.3 s |
| the `WaitForFixedUpdate` loop the telemetry and probes use | 1600 of 1600 waits advanced one step (1,600 steps, 1,599 `Update` calls) | | |
| `Time.timeScale = 0.5` (the replays never set one) | 800 of 1600, the rest 0 | 16.0 s | 0.54 s |

`Time.deltaTime` was exactly 0.02 s in the first three scenarios. **The route is `Time.captureDeltaTime =
fixedDeltaTime`, with no `Physics.Simulate` fallback needed;** a time scale other than 1 breaks it (a step every
other frame), so no job may set one, and the step column of the telemetry (`physics_steps`) is the place to assert
it. Limits: this is the editor's PlayMode on the worker under batchmode with Vulkan, as every job runs; a heavier
scene (the apartment with probes) is covered by the step column asserted in every job, not by this spike.
