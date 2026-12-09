# S3-B26 run r3: the humanoid placeholder's PlayMode suite, 3 of 4 passed

Run on the Linux worker on 2026-10-15 (23:03 to 23:05 local time, under the worker lock) by the E2 lane, an
AI agent session. The code was commit `4253581` on `ws-a/humanoid`, run by
`scripts/unity_v2_suite.py --playmode` on the `street_yard` canonical fixture under
`config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU). The v2
template hashed to `aeb3b450...` (`summary.json`).

**Result: did not pass.** Build (62.2 s) and EditMode (26 of 26, with the avatar-binding tests) passed, and the
DTO round trip stayed byte-identical. PlayMode passed three of four tests; the fourth,
`Placeholder_WalksThroughADoorwaySizedByTheRule`, failed: *the placeholder did not pass the doorway in 30 s
(1500 steps, last path PathPartial, at (3.95, 0.02, 2.03))*. The door is `max(1.0, 2 r_h + 0.10)` = 1.0 m
for `r_h` = 0.45 m, in a 0.02 m wall, baked for an agent of radius `r_h` with a 0.025 m voxel. The agent
reaches the door plane and then has no complete path. `Placeholder_ReplaysAreIdentical` passed, but both of
its replays took 1500 steps without arriving, so it proved only that the failure is deterministic; the next
run asserts arrival there as well.

- `humanoid_placeholder.json`: the swing envelope on straight walking and on turns of up to 90 degrees:
  0.315 m straight, 0.357 m turning, so the placeholder's measured `r_h` is 0.407 m against the template's
  0.45 m (passed). The `doorway` entry is missing because that test failed before writing it.
- `playmode.xml`, `editmode.xml`: the NUnit results. `summary.json`, `build_receipt.json`, `build_phases.json`,
  `hierarchy.json`, `dto_roundtrip_report.json`: as for S3-B23.

Earlier PlayMode runs (r2, on `0426579`) found the replays one step apart and no way through the door at
the default voxel; `7f1c76b` changed the driver to plan synchronously at its first step and every bake to a
0.025 m voxel. Their evidence stayed on the worker. The doorway failure of this run is the subject of `../humanoid-doorway-sweep-r1/`.
