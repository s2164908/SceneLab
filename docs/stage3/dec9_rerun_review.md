# S3-B05: review of the DEC-9 clean re-run (S3-B41)

**Who and when.** An AI agent (the stage 3 manager-successor session) reviewed the S3-B41 memo and ledger on 2026-10-16. It did not run the re-run and did not write the memo, so this is an independent read of committed evidence, not a re-run. Like the memo, it is agent work (FB12) and its V-based results are agent-calibrated (DEC-25). The operator signs the entry table at G0 (S3-B01).

**What was reviewed.** [`artifacts/engineering-v1-ab-dec9-r1/`](../../artifacts/engineering-v1-ab-dec9-r1/): `memo.md`, `ledger.jsonl` (header and 12 slots), `runs.csv`, `summary.json`, `summary.md`, `benchmark.log`; the Stage 2 tag `v0.1.0-research-prototype`; the current repository.

## Checks and results

| Claim in the memo | How it was checked | Result |
|---|---|---|
| A reached the target in 0 of 6 hard-failing runs; B in 6 of 6, all ACCEPTED, 6 debug children | Recounted from `runs.csv` (status, accepted, repaired, children, debug_depth) | Holds |
| The target was reached: `pipe_length_m` 20.0 m (geometry), `robot_max_z_m` at least 20.5 m (motion) | `after_value` against `target_value` in every B row | Holds (20.0 ×3; 21.0, 20.99991, 21.0) |
| B spent US$0.2131 over 30 model calls; A spent US$0 | Summed `inference_usd` and `invocations` | Holds |
| B used 59.6 worker-minutes and 74.4 wall-minutes; A 10.5 worker-minutes | Summed `worker_seconds` and `wall_seconds` | Holds |
| B minus A is +1.00 accepted, +US$0.0355 and +491.1 worker-seconds per block | Recomputed from the per-run rows; compared with `summary.json` `paired` | Holds |
| `runs.csv` is the ledger | Compared every slot of `ledger.jsonl` with its `runs.csv` row on 13 columns | 12 of 12 slots agree, no mismatch |
| The evolution prompt is the post-A3-003 prompt without the targets | sha256 of `prompts/evolution.md` at the tag against the ledger header (`adb616d5…`); searched that prompt for the constants 18.0, 20.0 m, 20.5 and 21.0 | Hash equal; no target constant in the prompt |
| Other frozen inputs are the pilot's | `scene_planner` and `functional_critic` template hashes at the tag equal the header; the ledger's models-lock hash `d6caf4cf…` is the canonical table hash that `benchmarks/heldout_v1.lock.json` pins and `config/models.lock.json` has not changed since the tag; `config/runtime.lock.json` (`1f2985d0…`) equals the header's | Holds |
| B's cap is 2 debug descendants per root, not 6 | `config/policy.yaml` at the tag (`debug_descendants_per_root: 2`, default and ceiling); its history (newest change `de15ec1`, 5 Oct, before the Stage 1 A/B of 6 to 7 Oct) | Holds |
| The plan text needed a correction | `docs/stage3/01_research_framing.md`, the DEC-9 row | Corrected: it now says B allowed at most 2 and each used 1 |

## The job timings as a first Linux sample for TP1

36 jobs in 12 runs: **117.0 worker-seconds per job** on average (B: 119.3, sd 6.3, range 111.5 to 127.7, over 30 jobs; A: 105.4, range 85.3 to 139.7, over 6 jobs). The plan's reference is about 116 worker-seconds per real Linux job (`00 §1`), so the sample agrees within 1%. B ran five jobs per run (the memo's description fits one initial job, one debug child and three replays). Wall time was 1.25 times worker time for B.

This is a worker-seconds sample only. TP1's acceptance (phase timestamps explaining at least 90% of job wall) needs the `-timestamps` logs of ten warm jobs (S3-B03), which this run did not capture: the tag's benchmark path keeps no per-phase timestamps.

## Observations that do not change the verdict

- **The motion children's value.** All three chose 21.0 m, which is the value the removed hint had stated. The prompt they ran with does not contain it (hash above), and their stated reason is the 20.5 m requirement. The memo says so and says the run cannot explain the choice; this review agrees. The memo also notes that X2's motion repair, run without the hint, picked 22.0.
- **A's low cost is a strategy.** A stops after its first failing job with feedback withheld, so the cost and time gap compares two strategies, not equal work (the memo says this too).
- **Evidence kept outside git.** The raw workspaces (3.9 GB) and the PostgreSQL rows were not available to this review. The committed ledger, table and summary are enough to recompute every number above; the raw evidence is mirrored under `/data/scenelab-evidence/dec9-rerun-r1/` (DEC-34).

## Verdict

**The S3-B41 memo is accepted for S3-B05.** The paper may cite the engineering A/B's 0/6 vs 6/6 together with this re-run, as 08's Supp. 12 requires, scoped as the memo scopes it: two seeded-defect fixtures and three seeds, descriptive, not an A to F result, acceptance under the agent-calibrated V.
