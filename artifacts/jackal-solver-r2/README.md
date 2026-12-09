# The Jackal at 150 solver iterations, and the two review fixes, at the follow-up PR's final head (S3-B25, S3-B29)

Measured on the Linux worker on 2026-10-18 (20:59 to 21:19 local time, under the worker lock) by the E2 lane, an AI agent session. The code is the PR's last project change, commit `dacae65` on `ws-b/mover-fixes`
(`UnityProjectV2` hashes to `18ff94dd06ba...` in every launch), run by `scripts/unity_v2_suite.py --playmode` under `config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU). That head holds
three change sets: the Jackal's articulation solver at 150 position and 150 velocity iterations (the manager's decision of 18 Oct; `artifacts/jackal-solver-r1/` is the trial that led to it), the two Codex review findings on
#68 and #70 fixed (a hinged mover's navigation obstacle on its leaf; a light attached to a Jackal under its chassis), and the PlayMode tests for those two fixes.

**Every launch passed:** Build, EditMode 33 of 33 and PlayMode 14 of 14, `ProjectSettings` unchanged, in all seven launches (five fresh launches of the apartment canonical fixture, the apartment with a spot attached to the Jackal
(`fixtures/v2/scenes/apartment_headlamp.json`), and the yard). The headlamp apartment's first PlayMode launch died in the editor's build backend (`Request cancelled while reading the binlog`, `Cannot access a closed pipe`) after Build
and EditMode had passed; it was rerun unchanged and passed (the failed attempt's logs are not kept). A first run of this head's parent (`e41c647`) failed one EditMode test, `NavRole_DerivesLayerBakeAndObstacle`, which still looked for a hinged mover's
obstacle on the root; the test was fixed (`dacae65`) and every launch here is at the fixed head.

## Tau at 150: five fresh launches of the apartment, ten pairs (`tau.json`, `gate_spread.json`, `runs/final-r*-apartment/`)

| | 20 (`../jackal-reproducibility-r1/`, five launches) | 150, trial option (`../jackal-solver-r1/`, five launches) | **150, final head (this run, five launches)** |
|---|---|---|---|
| Max planar difference of a pair | up to 67 mm | 24.3 mm | **43.4 mm** |
| In the pre-roll | up to 21 mm | 0.2 mm | **0.042 mm** |
| Max yaw difference | 5.7 degrees | 3.6 degrees | **3.4 degrees** |
| Arrival | 6.74 to 6.84 s | 6.60 s in all five | **6.60 to 6.64 s** |
| Distinct first-step states (`robot_x` at row 0) | 11 over 19 launches | 4 | **2** (`1.000022` in `r1`, `1.000000` in the other four) |
| Bit-identical pairs | none | one | **none** |
| E1 `verify_episode` | no outcome flips | no outcome flips | **no outcome flips, no hard failure**; `H.dyn_arrival` 6.44 to 6.48 s, `H.dyn_tipover` 10.2 to 11.5 degrees (threshold 45) |

Reading. The scatter after the first physics step is smaller at 150 than at 20 in both 150 samples, by far in the pre-roll (500 times here), and the planar spread at the end of the episode is 1.5 times smaller here (43 against 67 mm) and 2.8 times
in the trial sample (24 mm); the two 150 samples together are ten launches, the worst pair 43 mm and 3.4 degrees. The five launches here are two groups: `r1` starts from a different first-step state (row-0 `x` 22 microns off) and sits 33 to 43 mm and
2.2 to 3.4 degrees from the other four, which are within 7 to 18 mm and 1.0 to 2.5 degrees of each other. The follower amplifies a start difference (0.04 mm in the pre-roll is 7 to 43 mm by t = 30), so this is a sample of the engine's random first step,
not a tighter bound than the trial's; the plan's burn-in (five replays at G3) measures tau again. The cost is 2.0 s of wall time per episode instead of 1.8 s. No bit-equality: T4's amended wording (identical within a launch for a kinematic robot,
within tau across fresh launches for the articulation Jackal) is the operator's decision, and 400 stays documented as the next lever (`../jackal-solver-r1/`: three launches, at most 7.6 mm and 1.1 degrees).

In-session replays (`runs/*/replays.json`): the top-level `telemetry_identical` of a run now says what it means (true only when every robot's table is identical across the three runs). The apartment's Jackal drifts 10 to 16 mm between its three runs in
`final-r1-apartment` and `final-r2-apartment` (`telemetry_identical` false, outcome unchanged: arrives in every run), is identical in all three in the headlamp apartment, and the yard's humanoid is identical in all three.

## The two review fixes

- **A hinged mover's obstacle follows its leaf** (#70). `Episode_HingedMoversCarveWhereTheirLeafIs` (PlayMode) records each hinged mover's obstacle centre before the episode, requires the obstacle to be on the swinging leaf, and requires its centre to have moved
  after a swing of 30 degrees or more. It passes in every launch with a subject: the apartment's `door_01` and the yard's `gate_01` are hinged movers with a carving obstacle (`build_phases.json`: `carving_obstacles_movers` 1 and 2, `hinged` 1). The EditMode test
  `HingedMover_CarvesWithItsLeaf` checks the same on the built scene.
- **A light attached to a Jackal moves with it** (#68). `Episode_LightsAttachedToARobotMoveWithIt` (PlayMode) compares the light's pose in the lights trace at t = 0 and t = 30 s with the robot's displacement in its telemetry; it has nothing to check on a spec that attaches no light
  to a robot, which is why the headlamp fixture exists. In the headlamp apartment `lamp_jackal` moved (4.95123, 0.00815) m while the Jackal moved (4.95156, 0.00811) m, 0.3 mm apart (`headlamp/lights.jsonl`: all 1,601 samples of the lamp). The EditMode test
  `LightAttachedToAJackal_FollowsItsChassis` attaches a light to the Jackal in the loaded spec and requires it under `JackalDrive.Root`. Not done: a negative control (the same tests on the code before the fix).

Files: `tau.json` (every pair with the per-column maxima, arrival, first divergent step and column; row-0 states; the maxima), `gate_spread.json` (E1's gate values per launch and their spread), `runs/<launch>/` (`summary.json`, `replays.json`, `movers.json`, `first_in_session/episode_receipt.json`, and
the Jackal's telemetry for the five apartment launches), `headlamp/lights.jsonl`.
