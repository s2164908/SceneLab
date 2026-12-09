# Stage 3.1 operations: live smoke, K2 derivations, gate-week units

Written 28 Oct 2026 by lane A (an AI agent). Every command is run from the repository root. Live model calls always
take `--budget-usd` and `--env-file <the main checkout's .env>`; never print a secret.

## Live smoke (development only: nothing here is a benchmark run)

| Script | What it does | Counts toward a matrix? |
|---|---|---|
| `scripts/stage31_compile_smoke.py --tasks benchmarks/stage31/C.json --out artifacts/stage31-compile-smoke-rN --budget-usd 0.25` | the production three-sample compile for each task, no planner, no Unity; per task: outcome, samples, field agreement, tokens, goal-side compile fidelity | no |
| `scripts/stage31_smoke_run.py --tasks benchmarks/stage31/C.json --capability 1 --capability 7 --out artifacts/stage31-smoke-rN --budget-usd 0.5 [--episode-only]` | compile → plan → Unity on the worker → `verify_v3` → selection → replay for one seed (default 11); writes `summary.json`, no `stage31-run/v1` record | no |
| `scripts/stage31_compile_replay.py artifacts <more roots>` | replays every recorded compile (a `model-io-cache.jsonl` whose first call is the compiler) through the production `GoalCompiler` against the CURRENT guide and vote rule, from the cache only (no provider call): outcome counts, the field-wise disagreement profile per task, the compiles that failed; a record made under another guide shows as `replay_mismatch` | no |
| `scripts/stage31_compile_field_profile.py <task_id> '<glob of run dirs>'...` | for one task's recorded three-reply compiles, the values each protected-actor leaf takes (path points, policy gap, speed): substance, ordering or representation behind a disagreement the vote saw as one `hazards` list | no |
| `scripts/stage31_compile_lone_invalid.py artifacts <roots> [--since 2026-10-29T14:03]` | an era-agnostic replay of every recorded compiler reply through the current parser, validator and three-sample/one-repair loop: the compiles with fewer than three valid samples, and for two valid samples whether they agree on every field and what the would-be goal fails in TaskTruth fidelity (the evidence behind DEC-103's rejection of a "two agreeing samples win" rule) | no |

Run the second one detached (`systemd-run --user --unit=s31-a-smoke-e2e-rN … timeout 7200 uv run …`): it waits for the shared worker
lock, one Unity job is about two minutes, and it carries only the provisional load watchdog until K2 (`stage31` itself refuses to start while the
watchdog is not frozen).

What the first live runs showed (28 Oct, Haiku 5.5): the compiler prompt must carry the closed grammar (`compile_guide.py`
renders it from `grammar.py`; the hash is in `models.stage31.lock.json`); the planner needs the capability's template scene in its
catalogue block (`factory.scene_template_catalogue`); a provider outage is a retried `provider_outage`, never a `MODEL_REFUSAL`.

## K2 derivations (run at K2 over the development runs)

```bash
uv run --frozen python scripts/stage31_derive_output_caps.py <dirs with calls.jsonl> --out artifacts/stage31-k2/output-caps.json
uv run --frozen python scripts/stage31_derive_watchdog.py <dirs with unity-suite summary.json> --out artifacts/stage31-k2/watchdog.json \
    [--policy config/stage31_infra_policy_v1.json --out-policy artifacts/stage31-k2/infra-policy.frozen.json]
```

- Output caps: the nearest-rank 99.9th percentile of output tokens per role, rounded up to a multiple of 1024, next to the starting
  caps (compile 16k, planner 32k, evolution 16k). Fewer than 1000 samples means the percentile *is* the maximum and the file says so; a
  role with a call that stopped at its cap is flagged. Nothing is written into a lock.
- Watchdog: p99.9 × 1.5, rounded up to 0.1 s, of the healthy suite wall times (job timeout) and of the per-launch `load_s` (load
  watchdog, 0.5 s resolution). `load_s` is recorded by `unity_v3_suite.py` from 28 Oct on; earlier summaries only feed the job timeout.
  The frozen copy of the policy is a new file; the committed policy is edited by hand at K2 after review.

## Gate-week units

`scripts/install_stage31_units.py --dry-run` prints, and `--install --checkout <run worktree>` writes, one user unit per phase
(`scenelab-s31-{calibrate,reference,rehearse,official,mev}.service`). Nothing is enabled or started by the script.

- Each unit runs `scenelab stage31 <phase>` into `/data/scenelab-stage31/runs/<phase>/` with an append-only ledger, so starting
  it again resumes (finished cells are skipped, an interrupted evaluation resumes from its last completed step).
- `Restart=on-abnormal`: a crash or signal restarts it after 60 s. Exit code 1 (ATTENTION or an incomplete matrix) and 2 (invalid
  input) do not restart; they wait for a person.
- The official unit is installed from a detached run worktree at the last RC tag (`--checkout`). The sealed sets are named by path,
  never read by lane A.

### Runbook: gate-week units (lane C, 30 Oct)

Seven units, one per phase, none enabled or started by the installer (a start is a booked step: the worker is shared and the runner
holds the one worker lock for its whole matrix):

| Unit | Runs | Output (`/data/scenelab-stage31/runs/...`) | When |
|---|---|---|---|
| `scenelab-s31-recount` | **RC0 day (Mon 2 Nov, forward calendar): the frozen re-count.** The nine canonical hand-written references (`s31-c1..9`) on seeds 11, 22, 33 through the production executor and `make_verifier` (committed envelopes), 27 runs, about 1 worker hour; no model call. Resumes by (task, seed): rows already in `summary.json` are kept and skipped (a failed row is final, like a counted evaluation) | `recount/` (`summary.json`) | RC0 day, before the demo |
| `scenelab-s31-night` | **The Opus night (Fri 6 in the plan; the night after RC0 in the forward calendar), one detached unit**: `reference` (Opus, 2 attempts per capability, seeds 11/22/33 plus the 5 fresh tau launches inside `validate_reference`), then `calibrate` (Haiku and Opus, memory off) | `reference/`, `calibrate/` | the night after RC0 |
| `scenelab-s31-reference`, `scenelab-s31-calibrate` | the same two steps as separate units (same commands, same directories: either form resumes the other's ledger) | same | reruns of one step |
| `scenelab-s31-rehearse` | the 81-cell rehearsal {C, R1, R2} | `rehearse/` | 19:00 Sat 7 |
| `scenelab-s31-official` | the 81-cell official matrix {C, O1, O2}, from a detached run worktree at the last RC tag | `benchmark/` | after RC1/RC2 |
| `scenelab-s31-mev` | the paired memory-on / memory-off comparison | `mev/` | after the memory freeze |

1. Install from the run worktree: `uv run --frozen python scripts/install_stage31_units.py --checkout <worktree> --install`, then
   `systemctl --user daemon-reload`. Then `systemctl --user start scenelab-s31-night` (journal: `journalctl --user -fu scenelab-s31-night`).
2. **Resume.** `Restart=on-abnormal`, `RestartSec=60`: a crash or a signal restarts the unit and every step resumes from its own
   ledger (a finished evaluation is skipped; an interrupted one resumes from its last completed step). A start after a reboot is the
   same command. Never delete a ledger to "retry": use `--out` of a new directory only when the inputs changed (the header refuses
   a mismatch).
3. **Exit codes.** 0 done. 1 ATTENTION or an incomplete matrix or a capability without a valid reference: the unit stays down and
   waits for a person (a third infrastructure failure raises it; a restart would hide it). 2 invalid input. In the night unit a step
   that exits 1 or 2 does not stop the next step (the phases are independent); the unit's code is 2 if any step said 2, else 1.
   `scripts/stage31_run_steps.py` passes a signal death of a step through to the unit, so the unit still restarts.
4. **Stop.** `systemctl --user stop <unit>` (SIGTERM, then SIGKILL after `TimeoutStopSec`; the evaluation in flight is resumed
   next time). The unit is stopped when the worker is needed for something else.
5. **Before each phase**, `uv run --frozen python scripts/stage31_units_selftest.py --out <dir> [--sealed-dir <dir>]` (RV or the
   manager passes `--sealed-dir`; lane C never reads the sealed sets). It renders the seven units, runs `systemd-analyze --user verify`
   on each, runs each unit's own command with `--validate-only` (no model call, no Unity, no ledger), and then exercises the real
   restart settings under systemd with a fake two-cell matrix evaluator: a worker killed by SIGKILL after 2 cells restarts and
   finishes without repeating the 2 finished cells (81 evaluations in total, 81 unique ledger cells); an incomplete matrix (exit 1)
   is not restarted; in the night unit a signal in step one restarts the unit, step two still runs after a step that needed a person.
   Evidence of the run on `s31-c/gate-week-units` (the nine C tasks: `recount` also has `--validate-only`, which builds every reference scene and launches no Unity): `artifacts/stage31-units-selftest-r1/report.json` (all pass; the rehearsal/official
   `--validate-only` and the MEV one are reported as skipped: sealed sets not read, memory ledger frozen on Sat 7).

**Defect found by the dry run (fixed independently by lane A, int 133):** `scenelab stage31 reference --validate-only` ignored the flag and started the real evaluations (it reached the provider call: with no key it stopped on a 401, with a key it would have spent Opus budget). The flag now returns before any provider call or Unity launch for every subcommand, with tripwire tests.

## Matrix runner dry run

`scripts/stage31_matrix_dryrun.py --out artifacts/stage31-matrix-dryrun-rN` runs the real `BenchmarkRunner` over the real 81-cell
official matrix with a fake evaluator and checks: at most two evaluations in flight, one Unity job at a time, the worker lock taken
once per run, the ledger in the frozen interleaved order under a frozen header, and a clean resume after an interruption. It also
prints the timing projection of batch-of-two submission against a rolling window of two. The runner now uses the rolling window
(a free slot is refilled at once; results are committed to the ledger strictly in submission order): the same fakes took 1.42 s
with batches (`artifacts/stage31-matrix-dryrun-r1`) and 0.92 s rolling (`-r2`), 35 % less.

## Spend: one pool of US$100 to 10 Nov

`PooledSpendGuard` (`stage31/pool_guard.py`) is the guard of every Stage 3.1 model call. It reserves exactly like the monthly
guard (same ledger, lines and flock) and in the same locked section refuses a request whose worst case would take the spend of
2026-10-01 .. 2026-11-10 (by the ledger lines' own dates) past US$100 (`SCENELAB_POOL_BUDGET_USD` overrides). The monthly guard is
untouched. `uv run --frozen python scripts/stage31_spend.py --today` prints both numbers and the spend by source.

**The API budget is US$100 per BILLING CYCLE, renewing on the 17th (operator, 29 Oct).** The current cycle runs 17 Oct to 16 Nov
and covers the 10 Nov gate; the next starts 17 Nov. The guard's period is that cycle, named by its start date (`2026-10-17`): a
ledger line belongs to the cycle of its own timestamp (legacy lines tagged `2026-10` included), and a settlement to the cycle of
its reservation, so 1 November is not a fresh US$100. The start day is `SCENELAB_BILLING_CYCLE_DAY` (default 17, 1-28).
`scripts/monthly_spend.py` reports the current cycle (`--cycle 2026-10-17`, or the legacy `--month 2026-10`, which means the
cycle starting on the 17th of that month); the gate's spend audit buckets by cycle too. CI has its own US$18/month budget
renewing on the 1st, separate from the API budget.

## Execution profile

`build_pipeline(profile="episode")` (the default) runs each execution with only the episode PlayMode tests
(`BuiltScene_RunsTheDocumentedEpisode`, which also runs the control scene, and `BuiltScene_RebuildsMaterialPairStateAfterLoad`) and
without the EditMode suite; `verify_v3` reads neither. `profile="full"` runs both whole suites. The full suites belong to lane C's
health runs, at each integration and at each RC. `build_manifest.json` records `provides_contacts` per body for lane E's check.

## Warm Library (throughput, 28 Oct)

`UnityProjectV3` ships no `Library`, so every job's first launch (the build stage) imports the project and compiles the V3
scripts: about 55-60 s of a 100 s episode-profile job. A primed Library cuts that launch's load to about 15 s (measured on the
cap-8 fixture: cold 100-106 s wall, seeded 54.8 s including a 9.6 s copy; verdicts identical, contact stream byte-identical).

- **Prime** (once per tree; takes the worker lock): `uv run --frozen python scripts/unity_v3_suite.py --prime-library --out artifacts/stage31-library-prime-rN`.
  It opens the pristine template once in the fixed workspace and stores the Library under `/data/scenelab-assets/library-cache/<key_id>/`
  with a manifest of every file's size and SHA-256 (`snapshot_sha256` = the manifest's hash). Entries are never rewritten and are
  never taken from a job's workspace; `ShaderCache` stays with its own pinned store.
- **Key**: editor version, graphics API, `template_sha256`, packages-lock hash **and the workspace's absolute path**. The Library is bound
  to that path (seeded into another path it is slower than cold), so with `--library-cache auto|locked` every job runs in
  `var/ws/stage31-current`, recreated inside the worker lock. Any edit under `UnityProjectV3/` changes `template_sha256`, so a new
  tree needs a new prime until then its jobs open cold (the summary says `library_cache.reason`).
- **Use**: `--library-cache off|auto|locked` (`UnityV3Executor.library_cache`; `build_pipeline(library_cache=...)` and `stage31_smoke_run.py --library-cache` default to `off`). `auto` seeds any entry
  that matches its manifest (`--library-verify stat` by default: every file present with its size; `full` re-hashes). `locked` also
  requires the V3 runtime lock to pin the entry (`warm_library_snapshots`; `write_runtime_v3_lock.py --library-store <store>`). A miss,
  a mismatch or an unpinned entry opens the project cold, never an error. Each summary carries `library_cache` (mode, key id, hit, reason,
  snapshot hash, files, bytes, seed copy seconds).
- **Evidence**: the build manifest and receipt are still produced per job by the build stage; the Library only holds what Unity
  would have derived from the same sources. Note that a launch's `scene_sha256` (the hash of the `.unity` file Unity writes) differs
  between any two launches of one job, cold or warm, and metrics differ in the 4th-9th digit; the equivalence tested is manifests
  equal except those two hashes, identical verdicts, identical contact stream.

### The runtime lock at RC0, and the warm Library (DEC-104, 30 Oct; dry run by lane C on int 141)

**Decision (DEC-104).** Counted runs keep `--library-cache off --shader-cache off` through the RC0 re-count, the rehearsal and the
official run, exactly as every counted run so far. `verify_v3`'s `library_cache_not_hit` is unchanged: a counted bundle must come from
a real build, so a Library hit **fails** verification (the dry run shows it: the only predicate that differs between a hit and a cold
bundle is `library_cache_not_hit`). A pinned warm Library is recorded in the lock but not used by counted runs. The reasons: cap 1
hit/hit spread is 0.9 % against 0.02 % cold/cold (a warm Library would widen tau); a looser counted-run predicate days before RC0 adds a
failure class; the saving is about 33 s per run (about 45 min per 81 evaluations) and fits the gate-week hours.

**The RC0 step is only the runtime lock the freeze requires**, on the frozen RC0 tree (any later edit under `UnityProjectV3/`
changes `template_sha256`, so it voids the steps and they are repeated), in this order:

1. **Seed the shader cache.** One episode-profile job with `--shader-cache auto` on the RC0 tree publishes the entry (key: editor
   version, graphics API, catalogue, `template_sha256`) into the shader store (`/data/scenelab-assets/shader-cache`; `SCENELAB_SHADER_CACHE_STORE`
   overrides it). The gate path runs `--shader-cache off`, so without this step no entry exists for the RC0 template and step 2
   refuses (`an RC0/RC2 V3 lock needs at least one verified shader-cache pin`). Check that the new entry's `entry.json` has the tree's
   `template_sha256`.
2. **Prime** the warm Library (worker lock, one Unity launch plus the copy):
   `uv run --frozen python scripts/unity_v3_suite.py --prime-library --out artifacts/stage31-rc0-library-prime`. Check `prime.json`:
   the key's `template_sha256` equals the tree's. The key names the workspace path (`<checkout>/var/ws/stage31-current`), so the pin is
   usable only from the checkout that primed it. Skip this step if the lock should carry no Library pin (it then pins none).
3. **Write the lock**: `uv run --frozen python scripts/write_runtime_v3_lock.py --write --gate RC0 --library-store /data/scenelab-assets/library-cache`
   (pins this tree's shader-cache entries and warm Library snapshots).
4. **Check it with the same store**: `... write_runtime_v3_lock.py --check --library-store /data/scenelab-assets/library-cache`. Without
   `--library-store` the check builds an unpinned lock and reports `differs: [warm_library_snapshots]` right after a successful write.
5. **Repin the Stage 3.1 lock** (`stage31_lock.py --write --replace`), then `stage31_lock.py --check`.

**Using a pinned Library (not for counted runs).** A hit needs `--library-cache locked` **and** `--shader-cache locked`: the suite
reads `config/runtime.v3.lock.json` only when the shader cache is `locked`, so `--library-cache locked` alone misses with `the entry is
not pinned by the runtime lock`. **DEC-104 amendment (30 Oct):** the production path (`build_pipeline`, `stage31 demo`'s support
executor) passes `shader_cache="off"` whether or not the lock file exists, so the rehearsal, the official run and the demo match every
counted run so far and the runs tau is derived from; a locked shader cache is a variable never measured in a counted verdict.
`scripts/stage31_reference_run.py` defaults to `--shader-cache off` as well (the `scenelab-s31-recount` unit uses it). The lock still
pins the shader cache at RC0, as the freeze requires; counted runs just do not use it
(`tests/stage31/test_counted_caches_off.py`).

**Dry run of 30 Oct** (`artifacts/stage31-rc0-dry/`, scratch worktree on int 141 `0f7c75bf`, scratch shader and Library stores, the real
store and lock untouched; the worker was shared with other lanes, so unit wall times include queueing). Prime: hit key `8612e361`,
snapshot `3501c37f`. Pin: 1 shader-cache pin and 1 Library pin; `--check --library-store` ok. Witness pairs (episode profile, seed 11,
`--library-cache locked|off --shader-cache locked`; suite wall seconds, hit vs cold):

| Cap | Hit (hit flag) | Cold | Project loads hit / cold | Outcome (both) | Predicates | Metrics that differ |
|---|---|---|---|---|---|---|
| 1 props | 55.7 s (true) | 87.5 s | 16.5, 17.0 / 52.2, 14.5 s | REACHED_GOAL | same 26; `library_cache_not_hit` fails on the hit | 0 |
| 3 humanoid | 62.4 s (true) | 88.0 s | 19.0, 19.5 / 52.2, 15.1 s | FELL (the honest cap-3 failure, DEC-90) | same set; `library_cache_not_hit` | 15 (momentum counters of a fall: chaotic) |
| 7 Jackal | 64.6 s (true) | 97.7 s | 16.5, 15.5 / 52.7, 15.0 s | REFUSED_WATER_ENTRY | same set; `library_cache_not_hit` | 21 (near-zero yaw readings, step-gap 9 %) |
| 8 vehicle | 59.4 s (true) | 94.1 s | 16.0, 16.0 / 55.2, 15.5 s | SAFE_STOP_PROTECTED_ACTOR | same set; `library_cache_not_hit` | 18 (speeds near 1e-8) |

Seed copy 6.6-9.1 s per hit. Manifests are equal except the scene hashes in every pair. The saving is 25-33 s per run (31-38 %).
The first attempt at the pairs without `--shader-cache locked` missed on all four (kept in the dry-run notes, not in the table).

**Full V3 suites dry run (RC0 step 2, 30 Oct, same tree)** (`artifacts/stage31-rc0-dry/suites-full*`): one build then EditMode, PlayMode;
caches off. Wall 144-225 s per job on a shared worker (load 13-56 s per launch).

| Job | EditMode | PlayMode (90) | Skips that the job explains |
|---|---|---|---|
| cap 1 | 196/196 | 70 pass, **1 fail**, 19 skip | car (3), cap-2 grasp, dynamic props |
| cap 8 (car) | 196/196 | 73 pass, 0 fail, 17 skip | cap-2 grasp, dynamic props, cap-1 material pairs |
| cap 2 (grasp) | 196/196 | 71 pass, **1 fail**, 18 skip | car (3), cap-1 material pairs |

The remaining skips are by design: 12 S-HUM spike tests (`-humSpike 1`), 2 Jackal tests "pending the as-built Jackal", dynamic props
(no job in the fixtures has a dynamic prop scene). The one failure, `HumanoidLinkContactsV3Tests.EveryLinkLogsABeginRowAgainstTheGroundWhenTheBodyLiesDown`
("foot_l" never logged a ground contact), failed in two of three full runs, passed in all three isolated runs
(`iso-links-1..3`) and in lane S2's runs on int 138 once of two: it depends on what ran before it, not on the build; it
passed 21 of 21 retained runs until 29 Oct 17:54. Open until lane B bisects the order dependence.

### Pre-roll impacts (DEC-78) and the RC0 flag

Each bundle from int 48 on carries `preroll_contacts.jsonl` (header, then one `preroll_begin` row per pair per step up to t = 0,
speed in `relative_normal_speed_mps`) and the metric `preroll_impacts` (rows above 0.05 m/s). `verify_v3` recomputes
`no_preroll_impact` from the rows (`verify_v3/preroll.py`): a row above 0.05 m/s fails unless it is the body's own support contact,
outside the capability's measured pairs, with the body at or below 0.05 m/s at every `actors.csv` sample in [-0.10, 0) s; exempt
rows are reported in `preroll_impacts_exempt*`; the raw count must equal the metric. **`REQUIRE_PREROLL_IMPACT_METRIC` flips at RC0,
together with `REQUIRE_LIBRARY_CACHE_RECORD`**, not earlier: bundles counted before int 48 have no `preroll_contacts.jsonl`, and the
pre-roll audit of 29 Oct (actors.csv before t = 0 plus the at_start rows) covers them. Until then a missing file passes.

## Editor start-up hangs, the load watchdog and who retries (29 Oct)

**What happens.** About 0.2 % of the Unity launches that re-open an already populated project (EditMode and PlayMode after the
build; 4 of about 1,900 in the retained runs, 0 of 1,202 build launches) freeze at the same point of start-up: the log ends on
`Unloading 55 Unused Serialized files`, never prints `[Project] Loading completed`, starts no test, and the GPU is idle. Before
the watchdog the only guard was the suite's 900 s per-launch backstop (`suite_timeout`, 902 s). Evidence: lane B's cap-6 seed-11
attempt (`stage31-hum-counted-cap6-s11-attempt1-suite-timeout`), lane C's `stage31-sarm1-r3` trial-seed17,
`stage31-cap4-r26` and `stage31-joint-holder-r3/cap2-full`. The timeout clocks start when the launch starts, after the fair-lock turn
(lock waits are not counted); the root cause inside Unity is not known.

**The guard.** `config/stage31_infra_policy_v1.json` carries `watchdog.status = "provisional"`, `load_s = 120`, `job_timeout_s = null`.
The suite stops a launch whose project has not loaded after 120 s (`editor_hang`; healthy loads are at most 77.6 s over about 3,100
launches, so p99.9 x 1.5 is about 116 s, rounded up); a hang then costs about 2 minutes instead of 15. It is provisional: **K2 re-derives
both bounds with `scripts/stage31_derive_watchdog.py` and freezes them**; until then `require_calibrated()` and the gate's `watchdog` check
still refuse (only a frozen watchdog counts), and the 900 s backstop stays. The pipeline (`build_pipeline`), the demo's scripted items and
`stage31_reference_run.py` apply the provisional load watchdog; the executor reports `editor_hang` as a retryable `unity_crash`
(`editor_hang: ...` in the detail), not as a harness defect.

**Who retries.**
- The pipeline (`EvaluationRunner`) retries a retryable infrastructure failure twice, resuming at the failed step; a third failure raises ATTENTION.
- `scripts/stage31_reference_run.py` (the K1 reference and vehicle runs, the 04:55 night unit) re-runs the same (task, seed) **once** after
  `suite_timeout` or `unity_crash`; the failed attempt's evidence stays beside it as `<dir>-attempt1-<reason>`, and the summary row
  records `attempts` and `infra_retries`. A second failure propagates.
- **Scripts that call `scripts/unity_v3_suite.py` directly do not retry** (for example lane B's counted-run driver `suite.sh`): a hang
  costs the attempt. Check `summary.json` for `infra_reason` (`editor_hang` or `suite_timeout`) and re-run the same job; keep the first
  attempt's directory.

## K2 watchdog and timeout derivation (lane C, 30 Oct; DEC-77)

**Status: frozen** (30 Oct, manager-approved) in `config/stage31_infra_policy_v1.json`: `load_s = 190.3`, `job_timeout_s = 230.7`,
`suite_timeout_s = 240` (the Unity suite's per-launch `--timeout-s`, passed from the policy by the executor; the CLI default of 900 s
stays for full-suite health runs). The policy carries its `evidence` paths and its derivation rule, and
`tests/stage31/test_infra_policy.py` recomputes the three values from the evidence files.

Derivation rule: 1.5 x the maximum of every completed measurement since int 110, rounded up to 0.1 s (to 10 s for the suite timeout).
Job: p99.9 of the 147 healthy episode-profile runs (153.8 s; their maximum, under 1,000 samples). Load: the maximum of all 11,958
completed project loads, whatever the episode verdict and launch profile (126.9 s, `stage31-cap4-pivot2-r1/seed33`). Suite: the
job timeout rounded up to 240 s.

Evidence: `artifacts/stage31-k2/watchdog.json` (the committed script `scripts/stage31_derive_watchdog.py`, p99.9 x 1.5 of the healthy
episode-profile runs), `artifacts/stage31-k2/infra-policy.frozen.json` (its frozen copy of the policy; the committed policy now carries these values) and `artifacts/stage31-k2/load-all-completed.json` (every completed project load, whatever the
verdict).

**Corpus.** Every `stage31-unity-suite/v1` summary written since int 110 (29 Oct 17:29, the runtime physics settings and the explicit
8/2 iterations) under `/data/scenelab-tmp`, the Claude worktrees and `/data/scenelab-stage31`: 313 summaries (about 5,460 bundle
directories of which most are copies of the same run). The script keeps the healthy episode-profile runs (the episode test passed, no stopped
stage), names and refuses the 147 bundles that ran more than the episode tests, and skips 19 unhealthy runs.

| Bound | Healthy samples | p99.9 (= the sample maximum, under 1,000 samples) | x 1.5 | Now |
|---|---|---|---|---|
| Job timeout (suite wall seconds of one job) | 147 | 153.8 s | **230.7 s** | **230.7 s** (frozen) |
| Load watchdog (per-launch `load_s`) | 338 | 69.4 s | 104.1 s (healthy sample only) | **190.3 s** (frozen: see the finding) |

**The per-launch suite timeout (`--timeout-s`, was 900 s).** It cannot be longer than the job timeout it sits inside: the policy now
freezes it at the job timeout rounded up to 240 s and the executor passes it, so a hang in the PlayMode stage (after the load) costs
4 minutes, not 15.

**Why the load bound is 190.3 s, not 104.1 s (the manager approved this).** The derivation counts healthy runs only, but a
launch that loaded slowly and then failed its episode, or ran in a parallel probe, is not in the sample. Across all 11,958
completed loads since int 110 the maximum is **126.9 s** (`stage31-cap4-pivot2-r1/seed33`, a build launch), and four more are
117-120 s (`stage31-probe2-taskset-1..4`). None of them hung (the project loaded, the episode ran); under the proposed 104.1 s (and
under the provisional 120 s for the 126.9 s one) they would have been killed as `editor_hang` and retried. The bound over every completed
load is 126.9 x 1.5 = **190.3 s** (`load-all-completed.json`); a real hang never prints `[Project] Loading completed`, so it costs
about 3 minutes instead of 2 with that bound. Frozen: **load_s = 190.3 s** (all completed loads) and
**job_timeout_s = 230.7 s**; 104.1 s is the number the committed script prints from the healthy sample and is too tight for the
slowest loads seen. One hang (`suite_timeout`, 16 min, `c4n-seed33` at a198821a, 30 Oct 03:55) is in the
corpus as the only infrastructure stop since int 110.

## Compile protocol notes (30 Oct, DEC-98, DEC-99, DEC-101, DEC-102)

- **Reply parser (DEC-98):** a root object that closed one `}` early (a surplus brace in the closing run, then `,"key":` and the rest of
  the same object) is healed by removing exactly that brace when the result is ONE object that is the whole reply; the call record
  carries `reply_healed_at` / `reply_healed_braces`. Anything else stays `PrematureClose` / `AmbiguousReply` (repair turn). Measured on
  the replies recorded since 29 Oct 14:00: the stray brace is in about 7 % of planner and 25 % of evolution replies.
- **Output caps (DEC-99, provisional until RC1):** the next multiple of 1024 at or above 1.25 x the largest observed reply, never below the
  p99.9 (`stage31_derive_output_caps.py --model-id claude-haiku-5-5`): Haiku compiler 6144, planner 18432; evolution is censored (two
  replies were cut off at the old 16384 cap) so it stands at the planner's 32768 until RC1 re-derives it from calls under the raised cap.
- **One rejecting sample (DEC-101):** a capability rejection in one compile sample is an invalid sample with its repair turn (feedback names
  the rejected value and the supported values); the compile is `UNSUPPORTED_CAPABILITY` only when at least two of the three samples still
  reject after repair (`SampleRejections` records every rejecting sample). Otherwise three valid samples merge and anything else is a
  `CompileError`.
- **Stationary pedestrian (DEC-102):** the compile guide gives a pedestrian placed at an x without a path both path points at (x, the
  crossing z) with the range-minimum policy gap. It adds no new value: it combines the guide's two existing conventions and the shape of
  the public truth (`start.x = end.x`; z and the gap are not judged). The grammar itself has no default (`hazards.py`: `policy_gap_m`
  1.5 to 10, required).
- **Speed-share phrase (DEC-103):** "more than ninety percent of the commanded speed" is the plan's own pass criterion for capabilities 8 and 9
  (the verifier's `vehicle_kept_speed_fraction`, lock 0.90), not a goal field. The compile guide says so, because the guide's own rule for
  an ability that is not on the list ("write that unsupported value literally") made Haiku invent actions such as
  `speed_fraction_min_0.9` for it. A "two agreeing valid samples win" vote rule was considered and REJECTED: it would turn a genuinely
  unsupported prompt (one rejecting sample, two that drop the request) into a false pass.
### Frozen lock and the gate (DEC-111, 30 Oct; lane A)

- `scripts/stage31_lock.py --write` on a committed `frozen_rc1|frozen_rc2` lock refuses (exit 1, file untouched) unless it is given
  `--status frozen_rc1|frozen_rc2` together with `--tau`, `--memory-freeze` and `--sealed-directory` (RV's full write). The gate's plain
  `--write --replace` therefore cannot turn a frozen lock back into a draft. Draft locks behave as before.
- `--check --allow-unverified` reports a committed sealed set or memory freeze whose input is not supplied under `"unverified"`
  (`task_sets.R1`..`O2`, `memory_freeze_sha256`) and does not count it as a problem; every other key, and every input that is
  supplied, is compared as before. Without the flag nothing changes: `verify-stage31` stays strict.

### A frozen lock is checked at the tree that froze it (post-release, 1 Nov; S2)

- The signed RC1 lock (DEC-146) is never repinned, so a post-release fix to a file it pins (the V3 template, a pinned config) would
  fail a check against HEAD for ever. `stage31_lock.py --check` on the committed `frozen_*` lock therefore verifies it at the latest
  commit in HEAD's history that gave it its frozen status (`verified_at`; for the RC1 lock that is `2caf761d`, not its `code_commit`
  `14c18b42`, at which `locks` and `thresholds` differ): that commit's own `stage31_lock.py --check` runs on a slim `git archive` of
  its lock inputs. `--at <ref>` names another commit. The lock checked must equal the lock committed there, so an edit to the lock
  still fails.
- How the current files differ from the lock is listed under `drift`, for information only; `ok` and the exit code come from the
  check at the frozen commit. The check needs the history (CI checks out with `fetch-depth: 0`); without the freezing commit it
  fails and says so. A lock at any other path (`--out`) and a draft lock are checked against the current files, as before.


### Demo video (DEC-114, 30 Oct; lane A's part)

- `scenelab stage31 demo` asks Unity for episode frames: every demo job carries `demo_frames` = `{"dir", "fps": 25, "width": 960, "height": 540,
  "max_frames": 1500}` (only a capturing demo executor writes it; counted runs never do, and an executor given a media directory without
  `capture` is refused). Unity writes `<dir>/<episode>/frame_NNNNNN.png` and `<episode>/frames.json` (`fps`, `count`, size); lane C owns that side.
- After each job the executor builds `<dir>/<episode>.gif` (Pillow, 640 px wide, the recorded frame rate; this Pillow has no animated WebP and the
  machine has no ffmpeg, so there is no mp4) and `<dir>/media-manifest.json` (file, sha256, frames, fps; `problems` names an episode whose frame count
  disagrees with `frames.json`, or says no frames were written). A media failure never fails the execution.
- The default directory is `/data/scenelab-tmp/demo-media/<demo out name>/<task_id>/<purpose>-<candidate>/` (supporting items under `supporting/<item>/`);
  `--media-dir` moves it and `--no-media` switches the request off.

### Haiku planner output cap (DEC-119, 30 Oct; lane A)

- The pre-freeze dry run found the Haiku planner censored: one reply stopped at the lock's 18,432 cap. `scripts/stage31_planner_sampling.py`
  made 189 planner calls under a raised development cap (32,768) over all C and D prompts and one D-fail prompt per capability (planning step
  only, no Unity, US$1.93): none truncated; max 22,309 output tokens (= the p99.9; p99 22,040, p90 16,789, median 11,634); 12 of 189 calls (6.3 %)
  were over 18,432. DEC-99's rule (1.25 x the largest reply, next multiple of 1024, never below the p99.9) gives 28,672, now the planner's value
  in `model_lock.py` and the lock. The compiler (6,144), evolution (32,768) and the Opus caps stand until RC1 re-derives them; the sample is
  `artifacts/stage31-planner-caps-r1` and `artifacts/stage31-k2/output-caps-planner-r1-claude-haiku-5-5.json`. Nine of ~150 plans were invalid twice
  for model-quality reasons (a duplicate or missing `scene_id` x5, a capsule collider x1, dropped goal obligations x3 in D-fail prompts), not caps.

## Momentum switches in the lock, and the withdrawn lip allowance (DEC-110, lane E, 30 Oct)

RC1 re-derives the momentum bounds as data. The four tolerances (`momentum_epsilon_vertical_ns` 0.30,
`momentum_epsilon_horizontal_ns` 0.60, `momentum_cumulative_vertical_ns` 2.0, `momentum_cumulative_horizontal_ns`
400.0), the window (`momentum_cumulative_window_steps` 200), the friction default (`humanoid_friction_mu_default` 1.0)
and the lookahead rule (`momentum_lookahead_rule`: `"steps"` today, `"geometric"` for DEC-93) are lock values; see
[`rc1_data_switches.md`](rc1_data_switches.md). The bridge-lip allowance was **withdrawn**: on the four lip seeds
(`/data/scenelab-tmp/s1/cap6sole2/d6-1/s31-d6-1-s51`, `-s52`, `-s53`, `/data/scenelab-tmp/s1/cap6base/d6-1/s31-d6-1-s53`)
the failing steps accelerate the body (+0.33 to +1.02 N·s per step along its velocity), no foot is within 2 cm of the
deck, J reads 0, and s51 is in free flight, so a decelerating-only deck-face allowance grants nothing
(`tests/verify_v3/test_rc1_switches_bundles.py`). The seeds went to lane B as a possible undeclared horizontal force;
until it explains them, a counted cap 6 run that fails `momentum_balance` on such steps fails honestly.

### Open values in prompts (DEC-109, 30 Oct; lane A)

- **The rule** (`compile_guide.py`): a value the structure requires that the request does not state takes the default the guide writes
  (cap 3 hurdle height 0.25 m, the water and the commands); where none is written (the cap 3 run speed) the field is left out rather
  than chosen; a stated value is never changed. A dry-ground distance before the water ("entering the water after five metres") is the
  water's near shore, never the command distance (public truths c6/c7 pin only the near shore, `polygon/0/z` 18 +-0.25; none pins the
  span or depth). Hurdle 0.25 equals the canonical template and the reference factory's fallback, so it adds no number the public
  prompts hold (the leakage test passes).
- **Measure** (`scripts/stage31_compile_open_values.py`, Haiku 5.5, three-sample compiles, per-compile cap US$0.25; guide A = int 156
  (`12317ce4`), guide B = the final DEC-109 guide; disagreeing triple = the three samples differ on at least one field):
  | prompt (compiles) | int 156 guide | DEC-109 final |
  |---|---|---|
  | d7-3 (30) | 26 disagreeing, 2 with no strict majority (`/command/distance_m` 23, `/hazards` 15) | 2 disagreeing (`/actors` 1, `/hazards` 1), 0 no-majority |
  | d3-3 (30) | 19 disagreeing, 7 with no strict majority (run speed 18, hurdle height 8) | 1 disagreeing (`/actors`), 0 no-majority |
  | c7 (10) | 3 disagreeing, 1 no-majority | 1 disagreeing (`/actors`) |
  | d4-1 (10) | 5 disagreeing (`/interactions`, `/targets`) | 6 disagreeing (same fields; not touched by the rule) |
  | d6-1..3, d7-1, d7-2 (5 each) | unanimous | unanimous |
  | other C prompts c1-c6, c8, c9 (10 each) | - | 1 disagreeing (c1 `/actors`) |
  Every compiled sample of every arm has `expected_outcome` equal to the task's (no outcome flip); no water-touched field disagrees on
  d6-1..3, d7-1, d7-2. A first version of the rule (without the default-less clause) made d3-3 worse (6 of 10 compiles with no majority
  on the run speed against 2 of 10): the model chose among 1.2, 3.0 and leaving it out; the clause fixed that. Cost of the measure about
  US$0.5 in total. Artifacts: `artifacts/stage31-dec109-156-*` (first A/B) and `artifacts/stage31-dec109-final-*` (final guide).

## Which episodes the momentum audit covers (DEC-118, lane E, 30 Oct)

`momentum_balance` (vertical per-step and 1 s, horizontal per-step and 1 s, with the DEC-74 side allowance and the lock
switches of `rc1_data_switches.md`) is a predicate of the **hazard episode only, by design**. It is there to catch a candidate's
stabiliser cheat; the derived controls are our own reference behaviour, so the control episode carries its own predicate set
(`control_*`) without it. Consequences: a control that falls or shows large momentum residuals (the c6 far-exit windows of
0.7–12.2 N·s) fails on its own predicates (`control_control_safe`, `control_reaches_far_shore`), never on the audit; and the
RC1 honest sets for the momentum bounds are made of hazard-episode bundles.


## RC1 output caps (DEC-99, RC1 step 2)

`artifacts/stage31-rc1/caps.json` re-derives the role output caps from every uncensored development call on disk (5,707 unique Stage 3.1 calls after dropping the copies that worktrees hold of one another). Haiku: compiler 5,079 calls, largest 4,128, cap 6,144 (unchanged); planner 491 calls, largest 26,203, cap 28,672 -> 32,768; evolution 91 calls, but five stopped at the old 16,384 cap, so its maximum is unknown and the 32,768 cap stands. Opus has 27 compiler and 10 planner calls, too few to cut its starting caps. Only the planner value changed.
