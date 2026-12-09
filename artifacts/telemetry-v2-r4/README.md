# S3-B27 telemetry v2, series r4: the acceptance run of the final head

Run on the Linux worker on 2026-10-16 (19:25 to 19:29 local time, under the worker lock) by the E2 lane, an AI agent
session. The code was commit `402c987` on `ws-b/telemetry-v2` (the replay assertion as the PR has it; the later commits
of the PR are documentation, evidence and one formatted line of `scripts/unity_v2_suite.py`), run by
`scripts/unity_v2_suite.py --playmode` under `config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060
Laptop GPU), the apartment and street_yard canonical fixtures with their development catalogues, one launch each.
It supersedes `../telemetry-v2-r3/` (`20687c4`, the previous replay assertion) as the acceptance run.

**Result: passed, for both fixtures.**

| Fixture | Build | EditMode | PlayMode (6 tests) | `ProjectSettings` changed by the job |
|---|---|---|---|---|
| street_yard | 56.4 s, success | 27 of 27, none skipped | 6 of 6 passed (31.9 s) | none |
| apartment | 61.2 s, success | 27 of 27, none skipped | 6 of 6 passed (31.8 s) | none |

E1's `verify_episode` (strict readers, `scripts/unity_v2_episode_check.py`, `episode_check.json`) reads both episodes with no
problems: 1,601 rows a robot (100 pre-roll, 1,501 episode), every row one physics step (`step_violations` 0 in
`episode_receipt.json`), 32 columns. On `street_yard` the humanoid arrives at 9.52 s and passes every dynamic gate; `OB-MOVE`
is the one hard failure (the movers do not move yet: S3-B29). On `apartment` the Jackal is still the static placeholder, so
`H.dyn_arrival`, `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_tipover`, `OB-MOVE` and `OB-PROX` fail until S3-B25 and
S3-B29 land. An episode takes 1.09 s (apartment) and 1.26 s (yard) of wall time.

## The final replay assertion on real Unity

`Episode_ReplaysAreIdentical` (three runs in one launch) passed on both fixtures. Every robot's telemetry hash, the navtrace and
the lights were identical in all three runs. The yard's objects were byte-identical in all three runs. The apartment's run 2
differed from run 1 at one object sample, `chair_01` at `t = -2.0`, by 1.4e-6 m (the norm over x, y, z) and 4.6e-5 degrees, inside the
test's bounds (1e-4 m, 0.01 degrees), and run 3 equalled run 1 (`apartment/replays.json`; the two traces are in
`apartment/replay_first/`, `apartment/replay_second/`).

## Fresh launches, first runs (`launch_compare_*.json`)

`scripts/unity_v2_launch_compare.py` compares this series' first runs with series r3's:

| Pair | Robot telemetry, navtrace, lights | Objects |
|---|---|---|
| apartment r3 launch 1 against r4 | identical | differs: `chair_01` at `t = -2.0`, 1.4e-6 m and 4.6e-5 degrees |
| apartment r3 launch 2 against r4 | identical | the same |
| street_yard r3 against r4 | identical | differs: `crates/0..3` at `t = -2.0`, yaw 1e-6 degrees |
| apartment r4 against its second launch | identical | **identical** |
| street_yard r4 against its second launch | identical | **identical** |

The two r3 apartment launches were identical to each other in everything (`../telemetry-v2-r3/launch_compare_apartment.json`), and **a second launch
of this series' exact project bytes (`launch2_apartment/`, `launch2_street_yard/`, 20:23 to 20:27) gave first runs identical to r4's in both fixtures:
robot telemetry, navtrace, lights and objects byte for byte** (`launch_compare_*_r4_vs_r4b.json`), and the same pattern of in-session differences (the
apartment's run 2 differing from run 1 at the chair by 1.4e-6 m, run 3 equal to run 1; the yard's three runs identical). So across the launches measured
the robot, its navigation and the lights reproduce in every one, and the whole trace reproduces for identical project bytes (apartment r3 pair, apartment
r4 pair, yard r4 pair); what changed between r3 and r4 is the project (`EpisodeTelemetryTests.cs`), after which the settling of a dynamic prop at the first
pre-roll sample took the other of its two states, which differ in the last digit. The state is therefore a deterministic function of the project's bytes
and the session's history, not random. Nothing downstream reads that sample.

## Files

Per fixture: `summary.json`, `build_receipt.json`, `build_phases.json`, `dto_roundtrip_report.json`, `editmode.xml`, `playmode.xml`,
`humanoid_placeholder.json`, `replays.json`, `episode/` (`episode_receipt.json`, `telemetry/<robot>.csv`, `trace/`),
`first_in_session/episode_receipt.json`, `episode_check.json`, and for the apartment `replay_first/`, `replay_second/`.
`launch_compare_*.json`: the comparisons above; `launch2_*/`: the second launches (`summary.json`, `replays.json`, `playmode.xml`, `first_in_session/episode_receipt.json`).
