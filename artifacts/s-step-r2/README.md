# Spike S-STEP (S3-B24), run r2: incomplete (the wait-loop row failed to write)

Run on the Linux worker on 2026-10-16 (03:10 to 03:12 local time, under the worker lock) by the E2 lane, an AI agent
session, from commit `cd8c266` on `ws-b/s-urp-step`, with `scripts/unity_v2_playmode.py --assembly SceneLab.V2.SpikeTests
--test-filter ...StepSpikeTests` (Unity 6000.3.25f1, Vulkan, RTX 3060). It **did not pass**: the test measured the four
frame scenarios and then failed writing the wait-loop row (a test defect: the row reused a result whose delta
extremes were infinity, which the JSON writer rejects); `s_step.json` therefore says `"complete": false` and
`"holds": false`. Two earlier attempts left no data: the first did not compile (the test assembly lacked the
URP reference), and the second failed at the end of the rendering scenario (a render target released while the camera
still held it). All three defects are fixed; the complete run is `../s-step-r3/`.

The measurements that were written stand (1,600 frames each, `Time.captureDeltaTime = fixedDeltaTime = 0.02`):

| Scenario | Frames with exactly one physics step | Fixed time elapsed | Frame wall time |
|---|---|---|---|
| plain | 1600 of 1600 | 32.0 s (expected 32.0 s) | 0.55 s |
| a camera rendering and reading back every frame | 1600 of 1600 | 32.0 s | 4.8 s |
| every 10th frame held up 60 ms | 1600 of 1600 | 32.0 s | 10.3 s |
| `Time.timeScale = 0.5` (not used by the replays) | 800 of 1600 (the rest 0) | 16.0 s | 0.54 s |

`Time.deltaTime` was exactly 0.02 s in the first three. So the stepping route is confirmed for plain,
heavy and stalled frames: every frame advances exactly one physics step. A time scale other than 1 breaks it (a
step every other frame), so no job may set one.
