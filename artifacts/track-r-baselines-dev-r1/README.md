# The Track R baselines A and Bx3: first dev runs on real Unity (r1, 23 Oct 2026)

**What this is.** The first end-to-end runs of S3-B16's two Track R cells (`runs_v2.baselines`, contract §18):

* **A**: UniGen's debugging stage, evolution-only on the failed gates' names;
* **Bx3**: three independent chains of Stage 2's condition B, MA's functional critic and evolution without vision.

It is development evidence, not campaign data: the development fixture `fixtures/v2/defects/dev-d15-apartment` (D15:
the kitchen door narrowed to 0.40 m, in the canonical apartment) and no preregistered analysis. The design judgments
the runs exercise are the manager's of 23 Oct (contract §18; Prereg-1 checklist §5).

**How it ran.** The audit lane (an AI agent) ran this on the Linux worker on 2026-10-23 between **02:21 and 05:44** AEDT:

* Unit `s3-track-r-dev-r1`, job script `~/.local/state/scenelab/lane-notes/e2-jobs/s3-track-r-dev-r1.sh`, from the
  run worktree `~/Dev/projects/SceneLab-runs/reval-run` detached at `b4fcc95` (branch `claude/track-r-baselines`, on the
  23 Oct train).
* The executor takes a fair turn on the worker lock for every execution and replay. The model is Claude Haiku 5.5
  (DEC-43), behind the monthly spend guard, with every call logged.
* `scripts/stage3_dev_run.py --track R --seeded-root-store var/stage3-track-r --replays`, with `--cell A`, then
  `--cell B3`.

## The shared seeded root (`seeded_root_store/`)

The A run executed the seeded root once (`ef9212d0`, the template's source hash `c0c12735`). Its report: blocked at
t = 0, stuck, no arrival, robot penetration, tip-over, the named EditMode test and OB-PROX failed. It was stored at
`dev-d15-apartment/faaebf2e76d1/seeded_root.json`. The B3 run loaded that same candidate and did not execute it
(`seeded_root_executed_now: false`). Each cell saw it only through its own filter.

## Results

| Run | Cell | Executions | Calls | US$ | Stop | Selected | DVC (11, 22, 33) | Recompute (final) |
|---|---|---|---|---|---|---|---|---|
| `a-d15-r1` | A | 1 | 1 | 0.0058 | visible-valid | `c6a3bba1`, its last visible-valid: every hard gate passes | valid on 3 of 3 | none |
| `b3-d15-r1` | Bx3 | 4 | 13 | 0.0732 | cap: wall (in chain 3) | `aba8013f`, chain 1's representative: every hard gate passes | valid on 3 of 3 | none |

The replays are fresh launches, each with its seed's EpisodeInputsV2 (contract §16).

**A.** It was shown only the root's failed-gate names and no compile error. Its one evolution call widened the
kitchen door to 1.0 m; the child passed every gate, and A stopped at its first visible-valid candidate (contract §18).

**Bx3, per chain** (`chain_spend`, `chain_selected` in the record):

| Chain | Executions | Calls | Stop | Representative |
|---|---|---|---|---|
| 1 | 1 | 8 (its 6 and the 2 spare) | call share | `aba8013f`: widened the door and re-timed the cart; every gate passes |
| 2 | 2 | 3 | visible-valid, and no higher `Q_det` in the last step | `ed236655`: widened the door and re-routed the robot through the doorway centre. Its refine child changed only the presentation camera |
| 3 | 1 | 2 | cap: wall | `3e1de630`: widened the door and re-routed; every gate passes |

All three representatives pass every hard gate. The selection is the best chain by visible gates, then `Q_det`, ties
to the lower chain, so chain 1. Each chain critiqued the seeded root in its own context. No chain was refused a repeat
of another chain's scene, and two chains reached the same kind of repair independently.

## Two findings (reported to the manager; nothing changed for them)

1. **A refine request after a repair got "debug" replies.**
   * **What happened:** after chain 1's repair passed every gate, evolution was asked six times for a *refine* child of
     it, and each time replied `"kind": "debug"`. Its hypotheses cited "the live findings" (`io.jsonl` rows 2 to 7).
     Each reply was refused as "names another parent or kind", and the six refusals spent chain 1's call share plus
     the 2 spare calls on one execution.
   * **Why:** the seeded root's critic findings stay live for the child. Their `depends_on` fragments (the route, the
     cart) were not touched by the door fix, although the gates they cite now pass.
   * **Not specific to Bx3:** the same lineage rule (`MARoles.lineage` with `live_findings`) serves MA's evolution.
   * **A possible fix, not made here (it is MA's shared rule):** evolution's live findings would leave out a finding
     whose gate passes on the parent.
2. **The in-loop wall bound in Bx3 because of the worker queue.**
   * The four executions used about 10 minutes of worker time, but waited about 90 minutes for their turn. That was
     overnight, with three other lanes and the campaign daemon on the worker: 26, 17, 26 and 21 minutes, from
     `worker-usage.log`.
   * The 100-minute in-loop wall counts those waits (as the dev executor's fair turn was designed to), so chain 3 ran 1
     of its 2 executions.
   * This is a property of a shared dev worker, not of the cell.

## Files

* `a-d15-r1/` and `b3-d15-r1/`:
  * `summary.json` (with `chains`: per chain, its candidates, spend, stop and representative);
  * `run_record.json` (the final stage 3 record, with each candidate's `chain`, `chain_selected` and `chain_spend`, and
    the replays with their inputs and receipts);
  * `calls.jsonl` (every model call) and `io.jsonl` (each call's blocks and output);
  * `candidates/<id>/` (`spec.json` and `gate_report.json`).
* `seeded_root_store/dev-d15-apartment/faaebf2e76d1/seeded_root.json`: the shared seeded root.

The Unity job directories (builds, telemetry, captures) stay in the run worktree, under `var/stage3-dev/` and
`var/stage3-track-r/`.

## The first B(k = 1) derived replay (lane A, 23 Oct, 05:58 to 06:09 AEDT)

B(k = 1) is chain 1 of a Bx3 run read alone (01 §70, §351; `runs_v2/derived.py`, arm `B-k1`). This one was made from
`b3-d15-r1` with `scripts/stage3_derived_replay.py --arm B-k1`. No model call.

* **The run:**
  * The parent record was copied byte for byte into lane A's run worktree `lanea-replay`, at `2079f35` (branch
    `ws-g/derived-b-k1`), so nothing was written into `reval-run`.
  * The job script is `~/.local/state/scenelab/lane-notes/e2-jobs/s3-lanea-derived-bk1-r1.sh`.
* **The candidate:** chain 1 executed one candidate, `aba8013f`, so that is its representative. It is also Bx3's
  selection, the overlap case (`same_as_parent_selection: true`).
* **The replays:** three fresh launches on seeds 11, 22 and 33 with their EpisodeInputsV2, in `replays_B-k1/`.
  * The job queued at 05:58, waited its fair turn behind lane B, and held the lock from 06:04:11 to 06:09:14 (5 min 3 s).
  * PlayMode passed 22 of 22 on each seed.
* **Receipts:** `episode_v2`, the seeds' perturbations (lateral -0.0048, 0.0458, 0.0070 m), spawn error 0.
* **Outcome:** DVC 1 on all three, the same as Bx3's own replays of the same candidate. It is development evidence, one
  block, not an H-G estimate.
* **Recompute:** `recompute_derived` against the parent gives no problem (a test checks it).
* **Template:** the derived build's template hash is `c2ca9bb7…`, at `2079f35`, not the parent's build at `b4fcc95`. The
  derived record keeps its own hash, so the check stays exact.

Files: `b3-d15-r1/derived_B-k1.json`; under `b3-d15-r1/candidates/aba8013f-…/`, `replays_B-k1_<seed>_gate_report.json` and
`replays_B-k1/` (the suite's `summary.json` and, per seed, the inputs, the applied inputs and the receipt).
