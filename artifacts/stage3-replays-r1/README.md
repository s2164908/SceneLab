# The first stage 3 run with replays on the real worker (r1, 22 to 23 Oct 2026)

**What it checks.** Until 22 Oct nothing in stage 3 executed a replay (contract §16, "The cells' replays"). This is one MA dev run, Track G, on the canonical dev apartment (the setup of dev runs r4 to r14), with `--replays`. After the in-loop run, the selected candidate was replayed on seeds 11, 22, 33 (DVC) and 44, 55, 66 (DVC-heldout). One suite call did one build and EditMode run, then a fresh PlayMode launch per seed, each with its seed's `make_episode_inputs_v2` perturbations (05 §13). DM1a is not promoted, so seed 66 swaps the controller and has no held-out camera.

**How it ran.**
* Lane A (an AI agent), on the Linux worker from 22 Oct 22:56 to 23 Oct 01:09 AEDT, interleaved with the campaign daemon's soak rehearsal and two other lanes (the manager's decision).
* The run worktree was `~/Dev/projects/SceneLab-runs/lanea-replay` at `ba19a6d` (branch `ws-d/replay-episode-inputs`). The job script is `~/.local/state/scenelab/lane-notes/e2-jobs/s3-lanea-replay-r1.sh`; it yielded to queued lanes first.
* Claude Haiku 5.5 behind the monthly guard: 12 calls, US$0.081181 (the month stood at US$7.97 before).

Development evidence only, not campaign data.

## Result

**In-loop** (`summary.json`, `run_record.json`):

* Three planner roots: one executed, two refused before execution (`PRECHECK_FAIL:support`; a third reply was a `REPEAT`). The executed root failed `H.editmode_tests`, `H.dyn_blocked_at_start`, `H.dyn_stuck` and `H.dyn_arrival`.
* Its two round-1 debug children passed every hard gate, as did the three round-2 refines.
* The ranker's winner among the visible-valid candidates, `bfcf9abd`, a debug child, was selected.
* The run stopped on the wall cap (6,286 s for 6 executions and 943 worker-seconds). Most of the wall was waiting for the worker lock behind the rehearsal and the other lanes (one wait was 49 minutes), a cost of the shared worker that the campaign, which runs one job at a time, does not pay.

**Replays** (`candidates/bfcf9abd-.../replays/`, `replay_<seed>_gate_report.json`):

* All six built, and all six passed every hard gate: **DVC 1, DVC-heldout 1**.
* Each PlayMode launch ran the full PlayMode suite: 22 of 22 passed on every seed, `Episode_AppliesTheEpisodeInputs` included.
* Every receipt is `form: episode_v2`, echoes its seed's inputs and records the built spawn's error as 0.0 m and 0.0°.

| Seed | Set | Lateral (m) | Yaw (°) | Light gain | Controller applied |
|---|---|---|---|---|---|
| 11 | dvc | -0.0048 | 0.359 | 1.0424 | reference |
| 22 | dvc | 0.0458 | -2.158 | 0.9524 | reference |
| 33 | dvc | 0.0070 | 0.793 | 1.0317 | reference |
| 44 | heldout | -0.0366 | 0.839 | 1.0724 | reference |
| 55 | heldout | -0.1639 | 9.013 | 0.9300 | reference |
| 66 | heldout | -0.1717 | -1.308 | 0.9492 | **swapped** |

**Extra worker time for the replays:** the lock was held for 7 min 39 s (01:01:16 to 01:08:55). That is one build (62.4 s), EditMode (22.4 s) and six PlayMode launches of 61.9 to 62.6 s each. Before that the job waited 20 minutes in the queue behind the rehearsal. The replays made no model call.

**Recompute** (`recheck.json`):

* **As stored** the record lists six problems, one per replay: the inputs are not `make_episode_inputs_v2`'s. That was the check's fault, not the run's. `scripts/unity_v2_suite.py` pins the spec's `template_ref.template_sha256` to the template's hash before it builds (this candidate carried the dev fixture's placeholder `a1b2c3d4…`, pinned to `d44bac3d…`). So the inputs and Unity's receipts carry the hash of the spec as built (`1bea5778…`). The check rebuilt them from the record's unpinned spec (`35a2502f…`). Every other field matched.
* **The fix**, made after this run (on top of `ba19a6d`): the record keeps the template hash the replays were built with (`replay_template_sha256`), and recompute rebuilds each input from the spec as built (`record.as_built`).
* **With the replay build's template hash**, the same record recomputes as final with **no problem**: every input equals `make_episode_inputs_v2` of the spec as built, and every receipt check passes. The stored record is kept as written: records are written once, and it predates the field.

## Files

* `summary.json`, `run_record.json` and `calls.jsonl`. The model I/O log (`io.jsonl`, 22 MB) stays in the run worktree.
* Per candidate: `spec.json` and `gate_report.json`. For the selected one, also `replay_<seed>_gate_report.json`, and under `replays/` the suite's `summary.json` and, per seed, `episode_inputs.json`, `episode_inputs_applied.json` and `episode_receipt.json`.
* `recheck.json`: `recompute(final=True)` as stored, and with the replay build's template hash (from `replays/summary.json`).

## The first derived replay: MA-1shot of this run (23 Oct, 02:07 to 02:24 AEDT)

`scripts/stage3_derived_replay.py --arm MA-1shot` (`runs_v2/derived.py`). The run worktree was at `3dee9bb` (branch
`ws-g/derived-ma-1shot`); the job script is `~/.local/state/scenelab/lane-notes/e2-jobs/s3-lanea-derived-r1.sh`. No model
call.

* **The leader** (`ma_1shot_of`): this run's ranker produced no round-0 ranking (`first_rank` is empty), so the leader is
  the executed round-0 root with the highest Q_det. That is the one executed planner root, `799fba06`, which failed
  in-loop. It is not MA's selected candidate (`same_as_parent_selection: false`).
* **The replays:** three fresh launches on seeds 11, 22 and 33 with their EpisodeInputsV2, in `replays_MA-1shot/`.
  * The job queued at 02:07, waited its fair turn behind the soak rehearsal and an earlier lane, and held the lock from
    02:18:37 to 02:23:35 (4 min 58 s): build 61 s, EditMode 27 s, PlayMode 67 to 73 s per seed, 22 of 22 per seed.
  * The suite's exit code is 1 because this root fails the EditMode test
    `RobotPath_ExistsFromSpawnThroughTheWaypointsToTheGoal_AtT0`, as it did in-loop.
* **Receipts:** all three are `episode_v2`, echo the seed's perturbation (lateral -0.0048, 0.0458, 0.0070 m) and give
  the built spawn's error as 0.
* **Outcome:** MA-1shot's DVC is 0 on all three seeds. It fails `H.editmode_tests`, `H.dyn_blocked_at_start`,
  `H.dyn_stuck` and `H.dyn_arrival`, the same gates as in-loop. MA's selected candidate (DVC 1) came from round-1
  refinement. Development evidence, one block: not an H-I estimate.
* **Recompute:** `recheck_derived.json`: `recompute_derived` against the parent record gives no problem.
* **Template:** the derived replays were built at `3dee9bb`, whose template hash (`aad72b04…`) differs from the parent's
  replay build (`d44bac3d…`): main's template changed between the two (PR #117's capture changes). In a campaign every
  job runs at one build tag; here the derived record keeps its own template hash, so its check stays exact.

Files: `derived_MA-1shot.json`; under `candidates/799fba06-…/`, `replays_MA-1shot_<seed>_gate_report.json` and
`replays_MA-1shot/` (the suite's `summary.json` and, per seed, the inputs, the applied inputs and the receipt).
