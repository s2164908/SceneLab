# The stage 3 campaign harness, `scenelab campaign-v2`: the contract

This harness runs Study 1 at scale under the campaign daemon: burn-in in W5–W6, then the campaign from W7, with Study 2
joining 1:1 by worker-hours from Mon 11 Jan and Study 3b after Study 1 (06 §2.4).

- **Code:** `src/scenelab/runs_v2/campaign.py` (the core), `src/scenelab/contracts/v2/campaign.py` (the frozen
  contracts and the infrastructure policy), `src/scenelab/runs_v2/campaign_runners.py` (the slot runners and their TODO
  list), `src/scenelab/commands/campaign_v2.py` (the command).
- **Tests:** `tests/runs_v2/test_campaign.py`.
- **Design:** lane C's proposal, accepted by the manager on 23 Oct as design judgments (a) to (l) below. They are
  listed for the operator in [`prereg1_checklist.md`](prereg1_checklist.md) §6.

## Commands and exit codes

| Command | Does |
|---|---|
| `scenelab campaign-v2 order --task-set T --seed 20261004 [--super-blocks N \| --burn-in] --write ORDER` | Builds 06 §7's order file: Track G as permuted super-blocks (one prompt per family × robot stratum); Track R at evenly spaced positions along the retained Track G prefix, alternating families; each block's cells in a random order; the prevalence prompts after Study 1. Every draw comes from the seed. The order file's sha256 is frozen in Prereg-1. `--burn-in` builds burn-in's order instead (see Burn-in) |
| `… schedule --config C --out RAW` | Writes `RAW/schedule.json` and runs nothing |
| `… run --config C --out RAW --max-runs 1` | The daemon's chunk: one slot |
| `… status --config C --out RAW` | Outcome-free status |
| `… timing --config BURN_IN --out BURN_IN_RAW --campaign-config C` | Burn-in's caps and the disk projection |

**Exit codes:**

- **0:** the schedule is complete.
- **1:** slots remain; the daemon runs the next chunk.
- **2:** an invalid configuration; the daemon pauses the campaign. `run` also exits 2, before touching the ledger, while
  any scheduled slot has no runner, and while another process owns the campaign (see The owner lock).
- **3:** ATTENTION (`contracts.v2.campaign.EXIT_ATTENTION`): stop and decide.

## Files

**Config.** `CampaignConfig` (JSON) holds:

- `mode`: `campaign` or `burn-in`;
- the task set (`TaskSet`) and the order file (`CampaignOrder`), each a path that is absolute or relative to the
  repository;
- `design_size` (KD10);
- `caps` (the job timeout and in-loop wall from burn-in; `study2_wall_s`, Study 2's wall from its own burn-in, which a
  campaign with Study 2 blocks requires);
- `build_tag` (campaign mode: HEAD must be that tag, on a clean tree);
- `study2_from`;
- `prereg2_sha256` (Study 2 and 3 slots are refused without it; Study 3a's are refused until its runner exists);
- `expected_models`.

**Raw directory** (`/data/scenelab-evidence/stage3-<campaign>/raw`; the nightly mirror copies its small set):

- `ledger.jsonl`;
- `runs/<run_id>/`: the run record (a derived arm's `derived_<arm>.json`), its sidecar and the jobs;
- `seeded_roots/<task>/<spec sha256, 12>/`: Track R's store, `seeded_root.json` (the precompute slot's record) and the
  root's job directory under `candidates/`;
- `aborted/<run_id>/`: the evidence of failed attempts;
- `schedule.json`;
- `ATTENTION` while an ATTENTION stands.

**Ledger** (b). Append-only and fsynced. Its header holds:

- the campaign id, mode and design size;
- the sha256 of the config, the schedule and the infrastructure policy;
- `frozen`: the task set, the order file and `models.v2.lock`; in campaign mode also the build commit and
  `runtime.v2.lock`. Burn-in may fix the harness (06 §8.4), so its commit is not frozen.

A ledger refuses to continue under another header, which is ATTENTION. Records are:

- `attempt`: the slot's identity (study, kind, track, cell or arm, family, robot), the attempt number, `run_id`, the
  status (`completed`, `infra_failed`, `attention`), the reason, the times, wall, worker-seconds, executions, model
  calls, US$, each job's seconds, the binding cap, the evidence bytes, and the run record's path and sha256; since the
  burn-in smoke (the manager's rulings of 23 Oct):
  - `job_seconds`: each job as the suite counts it against the job timeout: an in-loop execution's suite call, and a
    replay seed's shared part (staging, build, EditMode) plus its own PlayMode;
  - `worker_seconds`: complete, every replay call counted once and whole, its shared part included;
  - `replay_shared_s`: each replay call's shared part (the suite's `seeds_shared_s`);
  - `in_loop_wall_s`: a run's in-loop wall, from its record's budget (the replays, and a lock wait when run by hand,
    are outside it, as they are outside the cap);
  - `evidence_bytes`: the run directory's bytes, and for an executed precompute also the root's job in the store;
  - the run records are unchanged (each replay report keeps its own PlayMode seconds);
- `attention`;
- `size_change`: downward only, citing the capacity rule (i).

**No ledger field is an outcome.** `ROW_FIELDS` is the whitelist that status and the integrity report read. Outcomes
live only in the run records, which `analyze_stage3()` reads after the unblinding flag (06 §7).

## Slots and order

The schedule is the order file cut to the design size: a prefix of Track G super-blocks and the size's Track G cells;
all 16 Track R blocks × 7 cells (c). Per block:

- **`precompute`** (Track R first): the shared seeded root, seed 0, uncounted.
- **`run`**: one per cell, in the block's order. A run includes its selected candidate's replays: 11, 22, 33, plus 44,
  55, 66 for Track G cells.
- **`derived`** (after the block's runs): MA-1shot and the execution-matched C1 (Track G), B(k = 1) (Track R).
- **`prevalence`**: after Study 1's blocks.

**Balance pairs** (checklist §4). With `balance_pair` on the Track G tasks, the order puts a pair's two prompts in
consecutive super-blocks, so every even prefix is half shadow per stratum. `status` reports the complete prefix and
the analysable one, rounded down to an even count for a paired order.

**Which slot runs next.** The first slot of a stream with no completed attempt, so a failed slot is retried before the
next one.

- Study 2 joins on `study2_from` and is interleaved 1:1 by the ledger's worker-seconds: the study that has had less of
  the worker goes next, Study 1 on a tie (g). 06 names no mechanism; this is a design judgment.
- **Study 2's own order** (`order --study2`; Prereg-2 checklist §3.2 item 7, pending the operator):
  - rounds of replicates (the base-prompt instances first, then N = 30's extra seeds);
  - within a round, the instances in a seeded order that alternates N;
  - each instance's organisations as one block, in a seeded order, per 06 §2.1's cells;
  - `--after` appends the blocks after Study 1's order, which stays unchanged.
- Study 3b waits until Study 1 is complete.

## Studies 2, 3a and 3b (after Prereg-2)

Every Study 2 and 3 block is refused until `prereg2_sha256` is set (07's package: "the runner refuses Study 2 and 3
configs before Prereg-2 is public").

- **Study 2** (06 §2.1, 03 §4.5). A block is one instance, a Track G task with its `prompt`, its `root_seed` (a
  SceneSpec, the same in every organisation) and its `n_objects` (N), run by the organisations in `cells`
  (`Q2-SC`, `Q2-Fn`, `Q2-Hi`, `Q2-Hi-obj`, `Q2-Hy`, `Q2-Hy-inv`); `campaign.study2_blocks` builds them.
  - The schedule refuses a block without `study2_from` (its slots would never join), a cell that is not an
    organisation, and, in campaign mode, Hi-obj at N other than 5 and a missing `caps.study2_wall_s`.
  - The runner (`study2_runner`) wires `scripts/study2_dev_run.py`'s run into the campaign: the organisation's
    construction roles, the shared verifier without the vision critic, two roots, then the DVC replays (11, 22, 33).
    Its record is a `RunRecordV2` with the construction steps (OC2's input), and it must recompute. Its sidecar
    names the organisation, N and the root seed's hash.
  - **The wall** (06 §8.4, frozen in Prereg-2): `campaign.study2_wall`, max(100 min, the slowest organisation's
    burn-in p90 run wall × 1.15), over the Study 2 runs' in-loop walls only; `timing` reports it under `study2`,
    and Study 1's wall no longer reads Study 2's runs. A Study 2 run's cap is `caps.study2_wall_s`, or in burn-in
    the rule's 100-minute floor.
  - **Burn-in** (06 §8.4, D10: 4 runs "outside the reported base-prompt instances"): each configuration is one
    `study2_blocks` entry, a dev instance and its organisation(s), in a burn-in campaign with `prereg2_sha256` and
    `study2_from` set. Burn-in's rules apply (development tasks only). The configurations come from the prompt
    author.
- **Study 3b** (06 §11, 03 §12). A block is one Track G prompt through the arms in `cells` (`EX-none`, `EX-rand`,
  `EX-ret`). `campaign.study3b_blocks(order, design_size)` builds them from the Track G order: the prompts of its first six
  super-blocks (three at S-mid and below), 24 or 12 prompts, each through the arms in a seeded order (a design judgment
  pending the operator's approval; `study3/README.md` item 10). The runner (`study3b_runner`) runs `runs_v2.study3b.run_instance` for the slot's arm: retrieval from the
  family's pool, MA's planners for two roots, each validated and, if valid, executed once; no replay. Its record is
  a `Study3bRecordV2` (`runs_v2/study3b_record.py`) in `study3b_record.json`, so that Study 1's loaders, which read
  `run_record.json` only, never take it for a run. It holds each build's gate report and validated spec, and
  `recompute_study3b` recomputes the validity flags, the hard failures, the near-duplicate flag and, with the pool,
  the nearest fragment. A slot is 2 jobs in the projection.
- **Study 3a** runs outside the campaign (model calls only, 06 §11). It has no runner yet, so the schedule refuses its
  blocks, before and after Prereg-2, until one exists.

## Failures and ATTENTION

**The infrastructure policy (e), preregistered:**

- `INFRA_REASONS` = `unity_crash`, `suite_timeout`, `worker_fault`, `display_unavailable`, `provider_outage`,
  `harness_defect`;
- `MAX_INFRA_RERUNS` = 2;
- `infra_policy_sha256()` = `277cf33444e425110c76fef5a2469fdd836f16f208dd3392489d176c585c33e7` (since the build watchdog, 23 Oct; was `141e2501…`).

Only a listed reason re-runs a slot. The evidence goes to `aborted/`, and the third failure is ATTENTION. A run that ends
by any cap, with failing gates or with nothing built is complete: its record is the outcome. An unlisted reason, or a
"completed" attempt without a run record, counts as `harness_defect`.

**The job timeout** (06 §3: burn-in p99 × 1.15; decided by the manager on 23 Oct, Prereg-1 checklist §6). A job that
passes it is an outcome: that candidate's execution failed, an unbuilt report whose compile error starts
`job_timeout`, counted against the cell's executions and worker-seconds. The exception is infrastructure evident in
the same job, which stays infrastructure: a Unity crash in a launch that ended before the timeout (`unity_crash`), or
the worker's display unavailable when the timeout is read (`display_unavailable`). How it is enforced:

- the campaign's suite calls pass `--job-timeout-s` (`locked_suite_runners(..., job_timeout_s=caps.job_timeout_s)`);
- the suite gives each Unity launch what is left of the job's budget, counted from the suite's start (staging, build,
  EditMode and PlayMode summed); each replay seed is a job of its own (the shared part before the seeds plus its own
  PlayMode);
- the launch that passes it is stopped with its process tree (`run_owned_process`), recorded `job_timeout` in the
  summary's stages and `job_timeouts`, and the job's later launches do not run; the summary is still written;
- the suite's per-launch `--timeout-s` (900 s) stays a backstop above it;
- the suite call itself has a deadline, its jobs' timeouts plus 300 s (`SUITE_GRACE_S`); a suite that outlives it is
  stopped with its process group and is `suite_timeout` (the harness did not stop its own job);
- burn-in enforces no job timeout: it measures the jobs that set it.

**An editor hang before load** (checklist §6 (r); smoke 2). Two PlayMode launches stalled after the editor's start-up
step ("Unloading N Unused Serialized files") and never logged "[Project] Loading completed". A week's scan found 3
such hangs in 1,808 stage 3 launches (0 in 3,220 stage 2 launches).

- **The rule.** A launch the suite stopped (job timeout, backstop or load watchdog) whose own log shows it never
  loaded is an editor hang: `unity_crash`, with a detail starting `editor_hang`, re-run within the limit and then
  ATTENTION. For a build launch, which has no load marker, that means stalled at its start-up step.
- **The load watchdog.** It stops a test launch that has not loaded by EditMode 215 s or PlayMode 90 s, and a build
  launch whose log still ends on its start-up unload at 123 s (p99.9 × 1.5 of the 564 healthy builds' whole time;
  a build past that line runs on). The bounds and their derivation are `contracts.v2.campaign.LOAD_WATCHDOG_S` and
  `LOAD_WATCHDOG_DERIVATION`, in the policy hash; the hang counts are in `artifacts/editor-hangs-r1/`.
- **The backstop.** It is now `suite_timeout` with a summary; the logs reach the evidence and the workspace goes.
- **Counting.** The integrity report counts editor hangs per campaign-v2 attempt.

**ATTENTION.** Nothing runs until the operator removes `RAW/ATTENTION`. Its sources:

- **Before each slot:** less than 50 GB free on the evidence disk (the pilot's rule); less than a run's US$10 cap left
  in the month's spend guard (f); campaign mode only, HEAD not at the build tag or the tree not clean (h), and the
  committed `runtime.v2.lock` no longer matching the worker, template and store, or the worker failing
  `verify_runtime_v2`.
- **From a runner:** the suite's exit 3 (`--shader-cache locked`), or the monthly guard's refusal (`ProviderAborted`,
  `BUDGET_EXHAUSTED` `monthly_usd`).
- **After a slot:** a served model outside `expected_models` (j; DEC-41's stop-and-decide rule).
- **Always:** the third infrastructure failure of a slot; a ledger-header mismatch.

## Deviations and study versions (06 §8.4; checklist §6 (s))

```
scenelab campaign-v2 deviation  --config C --out RAW --file DEV-001.json [--dry-run]
scenelab campaign-v2 deviations --config C --out RAW
```

A `Deviation` (`contracts/v2/deviation.py`) is appended to the ledger as a `deviation` record.

**What `file_deviation` checks.** It refuses when any of these fails:
- the campaign is not a burn-in;
- the id is new;
- each header change runs from the ledger's effective value to the value the current inputs produce;
- a bumping kind names every changed input (`frozen.<key>` for the frozen inputs);
- reopened blocks exist in the schedule;
- the evidence files match their hashes.

**The split warning** (a warning, not a refusal; lane A's rule, item 16). A bump that leaves an in-progress block
unreopened splits it: some of its slots completed under the current version, the rest would run under the next, and
the analysis leaves a block that is complete in no version out of every version (`study_versions.split_blocks`).
`deviation` (with `--dry-run` and on filing) returns `split_warning`: the blocks per study (`split_blocks`), and the
advice to reopen them with a `v1_disposition`. An event, a `reopen: "all"` and a block not yet started or complete
raise none.

**What filing changes.**
- `CampaignLedger.open` compares the inputs with the *effective* header, the original plus the filed changes, so a
  change resumes once a deviation names it.
- `study_version(study)` counts the bumping deviations for the study.
- Each attempt row and `slot.json` carries the version, and `status` lists the versions and deviation ids.
- A reopened block's slots count as completed only by attempts at or after the version that reopened them. The
  deviation's `v1_disposition` says whether their earlier outcomes stay in the version 1 analysis.
- The infrastructure re-run count is per version, so a harness fix gets its own two re-runs.

The analysis (lane A) groups records by (study, `study_version`) and never pools versions; Table 1 reads version 1.
The supplement prints the deviation log.

## The worker lock (d)

- **Under the daemon:** the daemon takes the worker lock, after its fair turn, for each chunk (one slot), and sets
  `SCENELAB_WORKER_LOCK_HELD` (`contracts.v2.campaign.LOCK_HELD_ENV`) for the chunk's child.
- **The executor:** it runs its jobs without taking the lock only when that token names a lock that is held. Outside
  the daemon it takes the lock per job, as today, and it refuses a held-lock mode without the token. There is no
  silent no-op.
- **Why:** with the lock held for the whole slot, the in-loop wall counts no other lane's jobs.

## The owner lock (X4, S3-B07)

- **One process owns a campaign while it runs.** `run` takes `runs_v2.campaign.campaign_owner(RAW)`, an exclusive
  `flock` on `RAW/.owner.lock`, before it opens the ledger, and holds it until it exits. The file names the holder's pid
  and start time. A filed deviation (not `--dry-run`) is filed under the same lock, re-reading the ledger inside it.
  `status`, `timing`, `deviations` and a dry run read only and take no lock.
- **A second process is refused** with `CampaignBusy`: exit 2 and an error naming the holder, and nothing in `RAW` is
  touched. Without the lock, a second `run` on a campaign whose chunk is mid-slot would take the live attempt for an
  interrupted one (`_recover_interrupted` runs before any worker lock is taken), move its run directory to `aborted/`
  and write a `worker_fault` row for it.
- **The kernel releases the lock however the owner dies** (SIGKILL, the OOM killer, a reboot), so the next `run`
  recovers what the dead owner left as before.
- **The dead attempt's Unity workspaces are reclaimed** (since 25 Oct; the X4 probe found a killed chunk's workspace
  left in `var/ws/`).
  - While a slot's runner runs, the harness sets `SCENELAB_CAMPAIGN_ATTEMPT` (`ATTEMPT_ENV`) to the attempt's run id,
    and every workspace its jobs prepare records it in `.scenelab-workspace.json`.
  - When an attempt is recovered as `worker_fault`, or fails with any infrastructure reason, `reclaim_workspaces`
    takes each workspace that names it. It copies the workspace's marker and its `out/` and `Logs/` `*.log` files into
    `aborted/<run>/workspaces/<id>/`, then removes the workspace.
  - A workspace whose writer (the marker's pid) still runs is kept and named in the row (`workspaces_kept`); a person
    removes it. The row names what was reclaimed (`workspaces_reclaimed`).
  - Workspaces of other attempts, and those prepared outside a campaign attempt (no `attempt` in the marker), are never
    touched.
- **Checked by** `scripts/probe_x4_kill_restart.py` (P1 to P3, on the worker) and offline by
  `tests/runs_v2/test_campaign.py::test_a_second_run_on_an_owned_campaign_is_refused_and_touches_nothing` and
  `tests/runs_v2/test_deviation.py::test_a_deviation_is_filed_only_under_the_owner_lock`.

## Burn-in (06 §8.4)

`mode: burn-in` with `design_size: burn-in` has its own ledger.

- **Tasks:** development tasks only. A validation fixture, a held-out class (D11, D12) or a campaign task is refused,
  and campaign mode refuses development tasks.
- **Order** (`order --burn-in`, `build_order(..., burn_in=True)`): every dev prompt once, because the dev split need
  not be even (RA's is 2/1/1/2) and burn-in is never reported. The Track G super-blocks run as deep as the largest
  stratum, and a super-block past a smaller stratum's last prompt goes without it. Track R takes burn-in's cells (A,
  B×3, MA-verdict). A super-block cut or a non-development task is refused.
- **Shader cache:** `--shader-cache auto`, which builds the entries G3's lock pins.
- **Outcomes** are visible to the people who set s, g, r and p01.
- **`timing`** reports:
  - the job seconds p50, p90 and p99 (the jobs as the suite counts them), and the job timeout = p99 × 1.15;
  - each cell's in-loop wall p99 (the ledger's `in_loop_wall_s`, never the slot's wall) and the in-loop wall =
    max(100 min, the slowest cell's p99 × 1.15);
  - the disk projection: bytes per job × the campaign's jobs (06 §2.2's counts) against the free space above the
    50 GB floor, flagging a shortfall at W5 rather than W9 (the manager's note to (k)).

## Storage and retention (k, l)

- About 3,500 jobs at 60 to 150 MB, so about 0.2 to 0.5 TB of raw evidence. `/data` had about 506 GB free on 23 Oct.
- Every candidate's job directory is kept (verify-bundle, the offline O-studies); workspaces are not.

## Design judgments (a) to (l), as accepted

| | Judgment |
|---|---|
| (a) | A separate `campaign-v2` command; `scenelab benchmark` stays stage 2's (the soak and the pilot run it) |
| (b) | Outcomes only in run records; the ledger is operational only |
| (c) | One slot = one run plus its replays; derived arms in their own slots after the parent block; Track R's precompute as a block slot; one slot per daemon chunk |
| (d) | The daemon holds the lock per slot; the executor's held-lock mode needs `SCENELAB_WORKER_LOCK_HELD` and refuses without it |
| (e) | The closed infrastructure-reason list, at most 2 automatic re-runs, the third failure ATTENTION, aborted evidence kept (frozen, hashed above) |
| (f) | A pre-slot check of the month's remaining spend (≥ US$10); any guard refusal is ATTENTION |
| (g) | Study 2 interleaved 1:1 by ledger worker-seconds, Study 1 on a tie (06 names no mechanism) |
| (h) | The build gate (Prereg-1 tag, clean tree), checked every chunk |
| (i) | `size_change` downward only, by the capacity rule |
| (j) | A served-model change is ATTENTION (DEC-41) |
| (k) | Raw evidence on `/data`; ATTENTION below 50 GB free; the burn-in timing report projects the need |
| (l) | Keep every candidate's job directory; delete workspaces |

## Built so far (23 Oct)

**Piece 1 (ac156e7):**

- the core: order, schedule, ledger, resume, failures, ATTENTION, interleaving, status, timing;
- the command;
- offline tests with fake runners.

**Piece 2:**

- **The executor** (`runs_v2/unity_exec.py`):
  - `strict=True` for campaign jobs. A suite call that is not the candidate's outcome raises instead of becoming an
    "unbuilt" report (`check_suite_run`):
    - exit 3 or an `attention` summary is `Attention`;
    - no summary is `unity_crash`;
    - exit 2 or an `error` summary is `harness_defect`;
    - a build launch without a build receipt is `unity_crash`;
    - an EditMode or PlayMode launch that exited outside 0 and 2, PlayMode without an episode receipt, is
      `unity_crash`.

    A build the builder reported as failed, and failing tests or gates, stay the candidate's outcome. Dev runs keep
    the lenient reading.
  - `locked_suite_runners(lock)` passes `--shader-cache locked --runtime-v2-lock`.
- **The lock:** `ops.worker_lock.held_worker_lock` is the executor's lock under the daemon. It refuses without
  `SCENELAB_WORKER_LOCK_HELD` and when nobody holds the lock.
- **The daemon** (`ops/daemon.py`):
  - `"harness": "v2"`: its args name `--config` and `--out`, and the chunk command is
    `scenelab campaign-v2 run … --max-runs N`;
  - the chunk's child gets `SCENELAB_WORKER_LOCK_HELD=daemon:<pid>`;
  - rc 3 or `summary.attention` pauses the campaign (`paused/<id>`, `ATTENTION: …`), appends to `daemon/ATTENTION`
    and journals `campaign_attention`;
  - no stage 2 run recovery for a v2 chunk.
- **The harness:** every attempt writes `runs/<run_id>/slot.json`. At the next start, an attempt with a directory but
  no ledger row (a stop, a reboot) moves to `aborted/` as a `worker_fault` failure, and its slot re-runs.

**Piece 3:** the runners (`runs_v2/campaign_runners.py`), assembled as `scripts/stage3_dev_run.py` assembles a dev
run, and the job timeout (above). The MA-family runner (`ma_family_runner`), Tracks G and R:

- the campaign's caps (job timeout, in-loop wall);
- the strict executor with `held_worker_lock`;
- in campaign mode, the locked suite runners with the job timeout; in burn-in, `auto` and no job timeout;
- the vision critic on, burn-in included (the manager's call of 23 Oct), since the capture serves frames;
  `scripts/stage3_dev_run.py` now runs MA with it on too (`--no-vision` keeps the earlier dev runs' reading);
- replays on 11, 22, 33, plus 44, 55, 66 where `eval_v2.design.carries_heldout` makes the cell carry them (burn-in
  replays as S-full);
- the final record checked by `recompute(final=True)`; a problem is `harness_defect`;
- `sidecar.json`: the slot, the build commit, the lock sha256s, the model, the replay seeds, the caps.

Run classification:

- a call the provider never answered (an `indeterminate` timeout, or a retryable refusal after every retry) is
  `provider_outage`, and the slot re-runs;
- `ProviderAborted` (the monthly guard, or the provider refusing the credential or account) and `WorkerLockNotHeld`
  are ATTENTION.

Run by hand, `with_slot_lock` takes the harness's fair turn and holds the lock for the slot.

The other runners, on the train's implementations:

- **`precompute`** (`precompute_runner`, `runs_v2.track_r`): the task's seeded root executed once per task and
  template into `seeded_roots/` (seed 0, no model call); a task whose root is stored (another block of the task)
  executes nothing. The root is never counted against a cell.
- **A and B3** (`chain_runner`, `runs_v2.baselines`), Track R: A's one chain of names-only evolution, B3's three
  chains of MA's functional critic and evolution, both without vision; the record's track is R.
- **A Track R run** (the MA family, A, B3) starts from the stored root. None stored, or one of another spec or
  template, is ATTENTION. The root's spec and report are copied, and its job directory linked (a relative link), into
  the run's own `candidates/<root id>/`, so the roles read its evidence as the dev runs' did. A Track R run carries no
  held-out seed. The task's prompt; in burn-in, a Track R task without one gets the dev runs' default. In campaign
  mode the schedule refuses a task without its prompt (exit 2): the campaign's prompts are frozen with its task sets
  (06, S3-B39), and a default would add text no one froze (the manager's ruling of 23 Oct).
- **The derived arms MA-1shot, B(k = 1) and C1's execution-matched MA** (`derived_runner`, `runs_v2.derived`): the
  parent slot's completed record as the ledger names it (no completed attempt, or a record that does not match the
  ledger's sha256, is ATTENTION); for `C1-exec-matched` also the block's MA-static record (`<study>/<block>/MA-static`,
  the same check) as `matched`: MA's ledger cut at its executions (lane A's `replay_derived`), no job when the
  selection is MA's own (it reuses MA's DVC replays), three when it changes;
  the arm's candidate replayed on the arm's seeds into the derived slot's own run directory; `derived_<arm>.json`
  written there once `recompute_derived` passes, so the parent's directory is never written to (the record names
  the parent's run id).

- **S\* and S\*-struct** (`single_agent_runner`), Tracks G and R, as the dev runs' `run_single`: the single-agent
  prompt, the stage 3 lock's context policy and the facts MA's roles get, pinned (`runs_v2.single_agent_facts`, moved
  from the dev-run script). S\* runs its free loop, its `view_frames` tool serving the frames; S\*-struct runs MA's
  rounds in one context, **its critique reading frames as MA's vision critic does** (`vision=True`; approved by the
  manager on 23 Oct, checklist §6 (o): the cells differ in context separation, not in information, 03 §6.2). The
  record keeps S\*'s accepted `submit_final` and its last declared best; the masking log is kept beside it.
- **Prevalence** (`prevalence_runner`; 06 §2.3: "one MA-static root, one execution, 3 replays"): MA-static's planner
  proposes one root (the first strategy), executed once, with no critic, no ranker and no later round, then replayed
  on the DVC seeds. Its record is an MA-static **Track G** record of the prompt's `P` task (approved by the manager on
  23 Oct, checklist §6 (p)), marked in the record by `PREVALENCE_SELECTION_RULE` and `PREVALENCE_STOP_REASON`
  (`contracts.v2.campaign`), by the sidecar's `arm: prevalence` and by the ledger's slot kind; analysis keeps it out
  of MA-static's Table 1 runs. Its one root is the planner's first strategy. A root the validator or the pre-check
  rejects, or a reply that holds no scene, is proposed again, up to 3 proposals, each shown the rejections so far
  (a reply with no scene as `SPEC_INVALID` with its parse error); the record's `root_proposals` says how many (the
  manager's rulings of 23 Oct, after smoke 3; checklist §4, the prevalence arm).

`worker_runners` serves every slot of Study 1.

**Burn-in smoke (23 Oct, 07:01 to 07:56; unit `s3-lanec-burnin-smoke-r1`, run worktree at 304da9c, by hand, the
worker shared with another lane's jobs and the soak's last chunks):** the Track R precompute of `dev-d15-apartment`,
one dev Track G block (the apartment canonical task, MA, vision on) and its MA-1shot. Three slots, three completed
attempts, no infrastructure failure, no ATTENTION, US$0.082 (MA: 4 executions, 13 calls, the vision critic 4 of them).
The MA record recomputes as final with its six replays, MA-1shot's derived record recomputes against it, and the
timing report gave 14 jobs (p99 164.8 s, so a 189.5 s timeout from far too few jobs to use) and 26 MB per job. It
showed three accounting defects, fixed since (above): the run wall read from the slot's wall (1,943 s against a
1,196 s in-loop wall), the replay calls' shared part counted nowhere (worker-seconds 403 s against about 490 s),
and the precompute's root job outside its run directory (388 bytes counted). Evidence:
`/data/scenelab-evidence/stage3-burnin-smoke-2026-10-23/`.

**Next:**

- **Lane C:** a burn-in smoke of the single agents, a Track R block and prevalence, after the manager's go-ahead.
- **After Prereg-2:** Study 2 and 3b run (their runners, 23 Oct); Study 3a's runner.
