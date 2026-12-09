# S3-B35: the swapped Jackal on a 0.7 m/s spec (r1)

The S3-B35 lane (an AI agent) ran this on the Linux worker on **2026-10-22, 11:51 to 11:52 AEDT**, under the worker lock:

* Unity 6000.3.25f1 on Vulkan.
* Commit `4e256b6`.
* `scripts/unity_v2_playmode.py --assembly SceneLab.V2.PlayModeTests --test-filter JackalDriveTests` (job script
  `e2-jobs/s3-b35-jackal.sh`).

**Why it was run.** The manager asked that seed 66's swapped controller keep the speed and turn limits the reference
follower uses in the same scene. The reference yard runs the Jackal at 0.7 m/s because at 1.0 m/s it flips backward on a
5 cm curb (S3-B25).

**The change.** Both controllers now read one property, `JackalDriver.SpeedLimitMS`: the spec's `max_speed_m_s` capped at
1.0 m/s. The yaw-rate limit is the template's 1.5 rad/s for both.

**The new test.** `HeldOutSwap_KeepsTheSpecsSpeedLimit_AndArrives` drives the swapped controller through the follower test's
1.0 m doorway on a 0.7 m/s spec.

## Result

7 of 7 tests passed (`playmode.xml`). Besides the new test, these re-ran unchanged after the refactor:

* the free-spin calibration;
* T4, T5 and T7;
* the friction test;
* the reference follower's doorway test.

The reference follower's doorway test shows the same behaviour as before: it arrives, stops to rotate (90 steps), keeps the
0.05 m margin, and its two replays are identical.

`jackal_drive.json` → `heldout_swap_speed_limit`:

| Quantity | Value |
|---|---|
| spec speed | 0.7 m/s |
| agent speed | 0.7 m/s (asserted) |
| 95th percentile of the measured speed | 0.702 m/s (limit 0.72) |
| largest measured speed | 0.744 m/s (limit 0.78) |
| arrived | yes, in 483 steps (9.66 s) |
| in-place rotation steps | 8 (0.16 s, the turn towards the first leg at the start; none at the door) |
| footprint within 0.05 m of a wall | 0 steps |

The held-out dry run shows the same on the reference yard at 0.7 m/s (`../heldout-dry-run-r2/README.md`): seed 66's median
speed was 0.68 m/s and its 95th percentile 0.703 m/s.
