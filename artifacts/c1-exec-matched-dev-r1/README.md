# C1 execution-matched: the synthetic dev check (S3-B18; 23 Oct 2026, 07:22 to 07:50 AEDT)

**This is a synthetic check of the plumbing, not a C1 sensitivity estimate.** No MA-static dev run exists. So the cut was forced
with `--synthetic-executions 1` instead of being read from a block's MA-static run.

The record says so: `matched_run_id` is null and `matched_executions` is 1. `recompute_derived` reports
"no matched run: a synthetic count (dev checks only), never analysed" (`recheck_derived.json`). That problem keeps the record
out of any analysis.

## What ran

Lane A (an AI agent) ran `scripts/stage3_derived_replay.py --arm C1-exec-matched` (`runs_v2/derived.py`,
`unity_exec.replay_derived`), with no model call.

- **Parent:** the replay dev run's MA record, `../stage3-replays-r1/run_record.json`. The run worktree's copy is byte-identical.
- **Run worktree:** `~/Dev/projects/SceneLab-runs/lanea-replay`, at `083e1f8` (branch `ws-g/c1-exec-matched`).
- **Job script:** `~/.local/state/scenelab/lane-notes/e2-jobs/s3-lanea-derived-c1-r1.sh`, run as the systemd user unit
  `s3-lanea-derived-c1-r1`.

**The selection** (`execution_matched_of`, k = 1):

- MA executed 6 times, so the parent is cut. The only candidate kept is execution 0: the planner root `799fba06`, which failed
  a visible gate in-loop.
- With nothing visible-valid kept, the rule is "highest Q_det among the kept candidates (none visible-valid)". The selection
  changes from MA's `bfcf9abd`, so the candidate is replayed.
- This parent has no recorded verdicts (`judgements: null`, written before 23 Oct). Every cut from k = 2 to 5 keeps MA's
  `bfcf9abd` by the latest-ranking rule, and k = 6 is not truncated. Those cuts would run no job.

**The replays:** three fresh launches on seeds 11, 22 and 33 with their EpisodeInputsV2, into `replays_C1-exec-matched/`.

- **Queue and lock:** the job queued at 07:22:46 and waited its fair turn behind a campaign slot and an IPF job. It held the
  worker lock from 07:44:27 to 07:49:31 (5 min 4 s).
- **Timing:** build 57 s, EditMode 27 s, PlayMode 72 to 73 s per seed.
- **Suite exit code 1:** the root fails the EditMode test `RobotPath_ExistsFromSpawnThroughTheWaypointsToTheGoal_AtT0`, as
  it did in-loop and under MA-1shot.

**Receipts:** the input and receipt checks pass, so recompute's only problem is the synthetic count. Each receipt echoes its
seed's perturbation (lateral -0.0048, 0.0458 and 0.0070 m), the same as MA-1shot's replays of this root.

**Outcome:** DVC 0 on all three seeds. The root fails `H.editmode_tests`, `H.dyn_blocked_at_start`, `H.dyn_stuck` and
`H.dyn_arrival` on every seed, the same gates as MA-1shot's replays of it (`../stage3-replays-r1/derived_MA-1shot.json`).

**Template:** `c2ca9bb7…`, recorded in the derived record.

## Files

- `derived_C1-exec-matched.json`.
- `recheck_derived.json`: `recompute_derived` against the parent.
- Under `candidates/799fba06-…/`:
  - `replays_C1-exec-matched_<seed>_gate_report.json`;
  - `replays_C1-exec-matched/`: the suite's `summary.json` and, per seed, the inputs, the applied inputs and the receipt.
