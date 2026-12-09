# S3-B25 Jackal import, drive and follower: the acceptance run on the Jackal head (r4)

Run on the Linux worker on 2026-10-16 (22:43 to 22:46 local time, under the worker lock) by the E2 lane, an AI agent session. The code is commit `24d5fa8` on `ws-b/jackal`
(the PR's code; later commits are documentation and one option of the suite runner), run by `scripts/unity_v2_suite.py --playmode` under `config/runtime.lock.json`
(Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU) on the apartment canonical fixture and its development catalogue.

**Result.** Build 67.9 s; EditMode 31 of 31 (the 27 of earlier plus the Jackal's: the agent registry, the prefab is an articulation chain of built-in components, the drive binds by name, the
skid-steer kinematics); PlayMode 11 of 11, `ProjectSettings` unchanged.

| Test | Result (`apartment/jackal_drive.json`) |
|---|---|
| free spin (units of `ArticulationDrive.targetVelocity`) | deg/s: measured 4.995 rad/s for 5 commanded (ratio 0.999) |
| T4 straight 5 m at 0.5 m/s, then a 90 degree turn | distance 4.860 m (error 2.8%, below 5%), wheel slip 0.98% (below 5%), heading drift 0.02 degrees, **turn error 1.94 degrees (below 3), rest drift 0.0001 mm/s (below 1)**, three identical replays |
| T5 | a 5 cm curb climbed, a 12 cm one not, the chassis never inside a curb; a 20 degree ramp: centre of mass 0.15 m high stays up (max tilt 12.2 degrees), 0.60 m high tips |
| T7 | a 0.40 m door is flagged (`PathPartial`), a 1.00 m door is not (`PathComplete`), identical paths over three replays; agent radius 0.36 m |
| follower, doorway | arrives in 496 steps, 0 margin violations (0.05 m), rotates in place for 136 steps, three identical replays |
| the episode (`apartment/episode/`) | E1's `verify_episode` (`episode_check.json`) reads it with no problems; the Jackal arrives at 6.68 s with no contact and no penetration; `OB-MOVE` is the one hard failure because the movers are not in this build (they are on `ws-b/movers`) |

**Before** (`../jackal-drive-r2/`, commit `c154699`): T4's turn ended 45.26 degrees off after 600 steps with a rest drift of 2.79 mm/s and the doorway follower never arrived
(rotating for all 1,500 steps): the wheels stick at low commanded yaw rates (`../jackal-rotation-r1/`, a 50-configuration sweep), so the follower's proportional law stalled before arriving;
it now turns in place at the full yaw rate with a brake lead, and `../jackal-rotation-law-r1/` shows the closed-loop law settling in all 24 friction x turn configurations (final error at most 2.0 degrees; a 90 degree turn takes
2.3 to 3.9 s, 180 degrees 4.1 to 7.7 s; the sweep's overshoot column is meaningless for the 180 degree turns, where the error flips sign at 180).

**Import and bake** (`../jackal-import-r4/`, T1 to T3): the bake equals the committed assets (`equals_the_committed_assets`, 18 files) and two bakes are identical after normalisation; footprint with the wheels
0.4156 x 0.4569 m, half-diagonal 0.3088 m, so the navigation radius is 0.36 m; mass 18.431 kg.

**Not verified.** The Jackal's telemetry is not reproducible between two fresh launches of identical bytes in the apartment (centimetres): `../jackal-reproducibility-r1/`.
