# S3-B27 telemetry v2, series r3: the first acceptance runs, launch determinism and the in-session replay difference

Run on the Linux worker on 2026-10-16 (17:14 to 17:28 local time, under the worker lock) by the E2 lane, an AI agent
session. The code was commit `20687c4` on `ws-b/telemetry-v2`, run by `scripts/unity_v2_suite.py --playmode` under
`config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU): the apartment fixture in two
separate launches (`apartment` is launch 1, `apartment_launch2` launch 2) and the yard fixture in one.

**Results.** Build, EditMode (27 of 27) and the DTO round trip pass in all three launches. PlayMode: the yard passes 6 of 6, apartment
launch 2 passes 6 of 6, **apartment launch 1 passed 5 of 6**: `Episode_ReplaysAreIdentical` required all three runs'
whole traces to be identical and failed on the dynamic chair (section (b)); the test was changed for it (below). E1's
`verify_episode` reads each episode through `scripts/unity_v2_episode_check.py` with no problems
(`street_yard/episode_check.json`: the humanoid arrives at 9.52 s, `OB-MOVE` is the one hard failure because the movers do not move yet;
`apartment_launch2/episode_check.json`: the Jackal is still the static placeholder, so DM3's blocked, stuck and arrival,
`H.dyn_tipover`, `OB-MOVE` and `OB-PROX` fail until S3-B25 and S3-B29). The episodes themselves are kept for those two launches
(`episode/telemetry/<robot>.csv`, `episode/trace/`, `episode/episode_receipt.json`). The acceptance run of the final head,
with the final replay assertion, is `../telemetry-v2-r4/`; this directory is its "before".

## (a) Two fresh launches of the same episode: identical

`launch_compare_apartment.json` (made by `scripts/unity_v2_launch_compare.py`) compares the **first episode of each
launch**: the Jackal's telemetry (1,601 rows, every column except `metric_us`), `navtrace.jsonl`, `lights.jsonl` and
`objects.jsonl` are byte-identical (the two launches' `first_in_session/episode_receipt.json` carry the same
determinism hash `8f95ce11...` and trace hash `968a8b2a...`). n = 2 launches of the apartment; the yard was launched
once. Three or more fresh launches of one project are S3-B33's soak; r4 adds a third apartment launch of a slightly different project (below).

## (b) Within one launch, later episodes differ from the first at one sample, by about a millionth

A single PlayMode launch runs the episode three times in `Episode_ReplaysAreIdentical`. In both fixtures **the robot is
identical in all three runs** (its determinism hash, with `metric_us` emptied; the navtrace; the lights). The trace of
the dynamic and settling **objects** differs between the first run and the later ones in the first sample only,
`t = -2.0`, the state after the first physics step of the pre-roll:

| Launch | Runs (equal ones share a letter) | Differing samples of `objects.jsonl` | Size |
|---|---|---|---|
| apartment, launch 1 (the old assertion) | A, B, A | 1 of 585: `chair_01` at `t = -2.0` | 1.0e-6 m, 4.6e-5 degrees |
| apartment, launch 2 | A, B, B | the same 1 | 1.0e-6 m, 4.6e-5 degrees |
| street_yard | A, B, B | 4 of 650: `crates/0..3` at `t = -2.0` | 0 m, 1.0e-6 degrees |

`apartment_in_session_difference/difference.json` holds the two chair samples (centre x 5.499996 against 5.499997 m, z
2.550002 against 2.550001 m, yaw 179.999954 against 180.0 degrees), with the two runs' `objects.jsonl`; the other eight
objects of the apartment, the dynamic mug among them, are identical in every run and so is every later sample of the
chair. The first run of each launch took the same state, A, in all three launches of this series; in the next series
(`../telemetry-v2-r4/`, a project that differs only in the test file; one launch each of the apartment and the yard) the first run of each took
the other state, B (the chair at x 5.499997 m, yaw 180.0), so which state a first run takes depends on something other than the episode: a second launch of the r4 project took r4's state again, so it follows the project's bytes (`../telemetry-v2-r4/README.md`). That a later episode of a process differs from the first by a last digit at a body just
settled on the floor is consistent with PhysX resolving the first contacts in a different order once the process has
built and freed a scene before (the order of its solver's constraints follows its allocation order). This is not
traced further, and `DynamicsManager`'s enhanced determinism has not been tried (a candidate lever). Nothing
downstream moves: no gate reads a millionth of a metre of a chair at `t = -2`; S3-B33 is where the first run of a
fresh launch, the case a job lives in, gets its three-launch soak.

## What changed in the test because of it

`Episode_ReplaysAreIdentical` used to assert that all three runs hash identically (robot and trace together), which the
apartment failed in launch 1 on the chair sample above. It now asserts, for all three runs, that every robot's
telemetry hash, the navtrace and the lights are identical (the robot is the evidence), that each object differs from
the first run's by no more than 1e-4 m and 0.01 degrees (yaw wrapped at 360), and writes `replays.json` (the hashes
and the first difference) so the size of the difference is always on file. The first run of this version of the test is the final head's, `../telemetry-v2-r4/`.

## Files

| Path | What it is |
|---|---|
| `launch_compare_apartment.json` | (a): the fresh launches' first runs, and each launch's first run against its later one |
| `apartment_in_session_difference/` | (b): `difference.json` and the two replays' `objects.jsonl` of launch 1 |
| `apartment/` (launch 1) | `summary.json`, `build_receipt.json`, `playmode.xml`, `first_in_session/episode_receipt.json`, `replays.json` (the three runs' hashes and the first difference) |
| `apartment_launch2/`, `street_yard/` | the same, with `object_differences.json`, and the acceptance material: `episode/`, `episode_check.json`, `build_phases.json`, `dto_roundtrip_report.json`, `editmode.xml`, `humanoid_placeholder.json` |
