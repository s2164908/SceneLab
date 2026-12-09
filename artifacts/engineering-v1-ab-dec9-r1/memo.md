# DEC-9 clean re-run of the engineering A/B (S3-B41)

**Who and when.** The stage 3 carry-over lane, an AI agent lane working for the operator (DEC-30), ran this and wrote this memo on 2026-10-15. The operator approved the run under DEC-29 (OD-3). The run is judged by the frozen agent-calibrated V and reported as agent-calibrated (DEC-25).

## Why it ran

The stage 1 engineering A/B (`artifacts/engineering-v1/`, 2026-10-06/07) found that in condition B the winner reached the designated metric's target in all six hard-failing defect runs, and in condition A in none ("0/6 vs 6/6").

That A/B had three weaknesses:

- **The leak.** It ran with the old evolution prompt, which stated the seeded defects' hidden targets (DEC-9).
- **The worker.** It ran on the retired Windows worker.
- **The evidence.** Its raw evidence was lost in DEC-14's reinstall.

A3-003 removed the targets on 2026-10-13. This re-run repeats the six hard-failing blocks (geometry and motion × seeds 11, 22 and 33) for A and B, without the leak, on the stage 2 tag and the Linux runtime lock. The paper cites 0/6 vs 6/6 only together with this re-run (`docs/stage3/08_paper_plan.md`, Supp. 12).

## What ran

| Item | Value |
|---|---|
| Code | tag `v0.1.0-research-prototype` (`5a47730`), a detached checkout outside every worktree, `uv sync --frozen` |
| Command | `uv run --frozen --env-file .env scenelab benchmark --executor unity --live --conditions A,B --cases eng-geometry-short-pipe,eng-motion-short-route --replicates 3 --budget-usd 1.0 --out artifacts/engineering-v1-ab-dec9-r1` (the tag's `benchmark` has no `--env-file` of its own; uv's flag supplies `DATABASE_URL` and the model key) |
| Where and when | systemd user unit `s3-co-dec9-rerun` under the worker lock, 2026-10-15 17:38 to 19:03 AEDT (06:38 to 08:03 UTC) |
| Schedule | suite `engineering_v1-subset` (`b5cbaa75...`), 6 matched blocks × A and B = 12 slots, evaluation seed 20261004 |
| Runtime lock | `config/runtime.lock.json` (`1f2985d0...`): Ubuntu, Unity 6000.3.25f1 on Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU, driver 595.99.02, Personal licence. `scripts/verify_runtime.py` returned `valid: true` against the worker before the run. This is the same lock as `engineering-v1-df-r2` and the pilot |
| Frozen V | `visual-gate-v1`, rubric `1756d302...`, calibration `5349fed2...` (X1, agent-calibrated; DEC-17, DEC-25); every row has `v_calibrated: true` |
| Evolution prompt | template hash `adb616d5...`, the post-A3-003 prompt without the targets (`tests/agents/test_evolution_prompt.py`), equal to `engineering-v1-df-r2`'s header. The stage 1 A/B header records no prompt hashes; it ran the earlier prompt that stated them |
| Models | models lock `d6caf4cf...` (DeepSeek V4 Flash, as in stage 2), policy `policy_v1` |

## B's debug-children cap

**The cap is 2 debug children per run, not 6.** At the tag, `config/policy.yaml` (`policy_v1`) sets `debug_descendants_per_root: 2`, both as the default and as the ceiling. The pipeline refuses a debug child once the candidate's root already has that many debug descendants (`orchestration/pipeline.py`, the check against `budget.debug_descendants_per_root`). Condition B has one initial candidate, so a B run can make at most 2 debug children. The candidate cap of 12 also applies.

**The stage 1 A/B ran under the same cap.** The policy file has not changed since `de15ec1` (2026-10-05), before that A/B.

**The plan text needs a correction.** `docs/stage3/01_research_framing.md` (the DEC-9 row) says stage 2's B "allowed up to 6 debug children". The code at the tag does not.

**What the runs used.** Every B run here made exactly one debug child (debug depth 1), as in the stage 1 A/B.

## Results, counted as stage 2 counted them

Stage 2's T19 row counted a hard-failing defect run as repaired when its winner reached the designated metric's target through a debug child, whether or not the run was accepted. Its V was uncalibrated, so the report's own `Repaired` column (which needs ACCEPTED) read 0 for both conditions. The targets are `pipe_length_m` = 20.0 m for geometry and `robot_max_z_m` ≥ 20.5 m for motion.

| Condition | Hard-failing runs | Reached the target through a debug child | ACCEPTED under the frozen V | Report `Repaired` |
|---|---|---|---|---|
| A | 6 | **0/6** | 0/6 | 0/6 |
| B | 6 | **6/6** | 6/6 | 6/6 |

Stage 1's A/B read the same 0/6 vs 6/6 with the leak. Without the leak, on Linux, the count holds. Every B run is now also ACCEPTED: it passed H and V on all three replays (seeds 11, 22 and 33).

| Block | A | B: before, then after (debug child) | B cost and time |
|---|---|---|---|
| geometry, seed 11 | FAILED, 1 job, no critic call, US$0 | 18.0 m, then 20.0 m | US$0.0362, 557 worker-s |
| geometry, seed 22 | FAILED, as above | 18.0 m, then 20.0 m | US$0.0403, 579 worker-s |
| geometry, seed 33 | FAILED, as above | 18.0 m, then 20.0 m | US$0.0354, 639 worker-s |
| motion, seed 11 | FAILED, as above | 18.0 m, then 21.0 m | US$0.0295, 590 worker-s |
| motion, seed 22 | FAILED, as above | 17.99984 m, then 20.99991 m | US$0.0323, 584 worker-s |
| motion, seed 33 | FAILED, as above | 18.0 m, then 21.0 m | US$0.0395, 630 worker-s |

**A.** Every A run stopped after its first failing job ("no eligible candidate: every initial snapshot failed its gates") with the execution feedback withheld (`feedback-withheld:A`). As stage 2 noted, A costs less because it does less: the cost and time differences compare two strategies, not equal work.

**Totals.**

- B spent US$0.2131 over 30 model calls, 59.6 worker-minutes and 74.4 wall-minutes.
- A spent US$0, 10.5 worker-minutes.
- Over the six matched blocks, B minus A is +1.00 accepted, +US$0.0355 and +491.1 worker-seconds per block.
- The run had at most US$12 in caps and spent US$0.2131 in all.
- There were no errors and no budget stops.

**How the repairs were reached.** Each debug child's recorded reason names one of two things:

- for geometry, the failing EditMode test `CentrelineLength_Is20m_Within5cm`;
- for motion, the blocking `robot_max_z_m` gate, observed at 18.0 m against the stated ≥ 20.5 m.

Each child changes the one allowlisted pointer: `/pipe/centreline/1/z` for geometry, `/robot/waypoints/1/z` for motion.

All three motion children chose 21.0 m. That is the value the removed hint had stated. The prompt they ran with does not contain it (the hash above). Their stated reason is the ≥ 20.5 m requirement. This re-run cannot say why the model picked 21.0 rather than another value above 20.5. X2's motion repair, also without the hint, picked 22.0.

## What this supports and what it does not

**It supports** citing the engineering A/B's 0/6 vs 6/6 as reproduced:

- without the prompt leak;
- on the Linux worker;
- with all six B repairs accepted under the frozen agent-calibrated V.

**Its limits.**

- It covers two seeded-defect fixtures and three seeds, and it is descriptive: no significance and no generalisation claim.
- It is not an A to F result.
- Acceptance rests on the agent-calibrated V (DEC-25).

The job timings are a first Linux sample for TP1 (S3-B05), in `runs.csv`.

## Evidence

**Committed here.**

- `ledger.jsonl`, `runs.csv`, `summary.json`, `summary.md`, and the command's `benchmark.log`.
- `verify_report` recomputes the summary from the ledger with no discrepancy, on the worker and on the committed copy.

**Kept on the worker.**

- The raw workspaces (3.9 GB) are on the worker, in the run checkout and mirrored to `/data/scenelab-evidence/dec9-rerun-r1/` (DEC-34).
- The run, candidate and invocation rows stay in the worker's PostgreSQL.

**What is not available.** The tag's benchmark path keeps the evidence store in memory, so no bundle can be exported from these runs.
