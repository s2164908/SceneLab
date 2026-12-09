# Hand-over audit, 2026-10-07

**Scope.** The 22 local commits that were ahead of `origin/feat/windows-worker-m0-m1` (`f1c2700` to
`88737ba`), the two untracked run directories (`run-r3-E-search/`, `engineering-v1-df/`), and every place
where [`docs/status.md`](../../docs/status.md), [`plan.md`](../../plan.md), the README or a commit message
says something is done, verified or complete.

**Method.** The audit trusted none of those statements, nor the colleagues' own review notes. Each claim
was checked against code, tests or recorded bytes: the standing checks were re-run on this worker, numbers
were recomputed from raw ledgers, and the riskiest code (recovery and retention, search, framing and the
vision gate) got independent read-only reviews that wrote probes and experiments. Findings marked ◆ were
confirmed by hand afterwards, by reproducing them or by reading the code; the others come from those
reviews' probes. The audit changed no code. It
corrected the documents where a claim did not hold (section 2) and records the defects it found but did not
fix (section 3).

## 1. Re-run today and passed

| Check | How | Result |
|---|---|---|
| Full test suite | `pytest tests -q`, 843 s, at `88737ba` | 874 passed, 15 skipped (each skip states its reason), 0 failed; the working tree stayed clean |
| Lint, format, types, schemas | `ruff check`, `ruff format --check`, `mypy src` on win32, linux and darwin, `export-schemas --check` | all clean (207 files formatted, 108 source files per platform view, schemas current) |
| Offline model canary | `scenelab model-canary --mock` | `mock_only`, exit 0 |
| Run bundles | `scenelab verify-bundle` on all 16 bundles on this worker (the two simulated n8n loops with `--allow-simulated`) | every one `ok`, no problems, hard gates recomputed from the raw bytes |
| Engineering A/B numbers | independent recomputation from `engineering-v1/ledger.jsonl` | every figure in the docs matches: 24 distinct slots, 12 matched blocks, costs, worker minutes, paired deltas, p90 timings and both admission estimates |
| Run summaries | `run-r1-D`, `run-r2-F`, `run-r3-E-search`, `mvp-demo-r7` and `r8` against their bundles | calls, jobs, cost, wall time and statuses match the docs |
| Framing and captures | the project's own functions over the local masks and EXRs | reference r3 clean (exit/mid 102.656, near/mid 67.724); framing-defect capture 86 robot and 138 opening border pixels with all 14 hard gates passing; r7 framing 0.0 to 1.0 on every child and replay |
| AI visual review | 135 frame hashes recomputed | all match; the pass/fail tables agree across `review.md`, the JSON and the ledger |
| Calibration claims | `vision-calibration/report.json` | V passes 0/4 references and 0/8 defects under the interim rule and 3/4 and 4/8 under amendment 2 (the two exposure defects and the two mild lighting variations), at US$0.124, with no human ratings |
| Schema and pins | schema-set hash recomputed | `2ed29a2c...` equals `index.json`, `H1b-contracts-v1-r6`, `test_determinism` and `release-v1.json` |
| Frozen inputs | `frozen_inputs()` against both ledger headers | equal to today's, so the paused D/F ledger can be resumed |
| Task test files | T04 (22 tests), T17 (94), search (26), release (16) | all pass |
| Cited evidence | 613 paths and every named test cited in the docs | all exist; the unresolved ones are future files in the plan's specification |
| Secrets | the outgoing diff against the local `.env` values and credential patterns | none found; `.env` was never committed |
| Push size | the unpushed objects | the largest new blob is 1.2 MB |

The framing and captures, AI visual review, schema and pins, and T17 test rows come from the independent
reviews; every other row was run by hand during the hand-over.

## 2. Claims that did not hold, and what was done

| Claim (where) | Finding | Correction |
|---|---|---|
| `release-v1.json` verifies with `ok=true` (ledger T20) | At `HEAD` 3 of 32 checks failed: `docs/status.md`, `docs/benchmark.md` and `plan.md` were edited after the manifest was built. No test catches this, because `test_the_repository_itself_has_no_failed_check` builds a fresh manifest instead of reading the committed one | manifest rebuilt and verified; the rule is now in `docs/dev_conventions.md`; the test gap is open (section 3) |
| "Docker Desktop is installed and running; it hosts Redis" (README) and "no Docker CLI/daemon" (ledger) | The CLI (29.8.0) is installed but the engine is not running: no pipe, the WSL distro is stopped, no Docker process, nothing listening on any service port | README, ledger and blockers corrected |
| n8n import "pending" (README, ledger infrastructure row and blocker 4, protocol, checklist U5) | Imported and active since 2026-10-06, with a mock loop and a real-Unity loop | corrected everywhere; the operator's authorization of the import is not recorded, so the checklist asks the operator to confirm it |
| Test counts 705 (README, plan, ledger) and 866 (ledger) | 874 passed today | one figure, in the ledger's "Commands that work today", with the README and plan pointing to it |
| README clone instructions use `main` | `main` is the 2026-10-04 macOS-era head and lacks all Windows work | README points to `feat/windows-worker-m0-m1` |
| "B repaired all six hard-failing defect runs" (ledger, plan, benchmark) | True for the designated metric (6/6 for B, 0/6 for A, recomputed), but the report's own `Repaired` column is 0/9 for both conditions because `eval/mvp.py` counts only accepted runs | docs state both readings and the cause |
| Open item "the admission estimate" (benchmark, plan) | already done (`admission-40h.json`, `admission-168h.json`) | removed from the open lists |
| T04 "the test files do not exist yet" (plan) | `test_runner.py` and `test_metrics.py` exist and pass | corrected; cancelling an in-flight editor stays open |
| T14 "an F canary on a real bundle is still open" (plan) | the canary test exists | box ticked with its test name |
| T15 "VERIFIED ... no item remains open" (ledger) | only the accepted branch has run in live n8n; delivery needs an undocumented environment variable and is skipped silently without it; its retry sleeps run inside `finalize_result`; `retry_failed` has no caller; a delivery during an n8n restart was marked delivered with no execution | limits recorded in the ledger, protocol and plan; `SCENELAB_API_BASE_URL` documented in `.env.example` |
| T12 "VERIFIED" (ledger, plan) | "private-address checks on every hop" and "an unavailable search never stops a run" hold only in part, the model-written query is clamped by domain only, and the excerpts are mostly cookie-consent script | downgraded to PARTIAL, findings in its row |
| Search timeline (ledger, artifacts index) | the canary JSON says 21:00:02 UTC, not 21:02; 5 h 15 min, not "roughly six hours"; no HTTP status is stored, so "answered 202" is unsupported; the E run started at about 08:00, before commit `88737ba`, so the model-written query has never run live | corrected to the files |
| T17 "VERIFIED on the real host" (ledger) | worker-loss recovery is verified, but retention and recovery ownership have important defects (section 3) | downgraded to PARTIAL with the findings; a warning in the operator guide |
| "Recovery refuses to run against a live scheduler" (ledger T17) | true by construction, but the real driver never takes a scheduler lease and nothing calls `Scheduler.tick` ◆, so it protects no real run | recorded in T17 |
| "The repair came from the cited framing findings alone" (ledger, artifacts index, commit message) | `prompts/evolution.md` states the exterior camera's baseline (height 0.4, yaw 185, pitch +8) and the other defects' target constants (z 20.0, 21.0, proxy 800.0); r7's first patch equals them ◆ | claim removed; caveat added to T09, T11 and T18; the design decision is the operator's |
| "A violation fails V exactly like luminance"; amendment 3 "passes the four acceptable captures and fails the camera-broken ones" (ledger, contract) | the metric does; V does not always (`not_applicable` wins, unmeasurable luminance abstains first), and no committed artifact runs amendment 3 over the calibration set | limits recorded in T11 |
| "A run that used simulated evidence can never be ACCEPTED" (ledger legend) | `mvp-demo-offline` and the mock n8n loop were ACCEPTED with `simulated=true` | legend corrected |
| Latest H1b record is `-r5` (ledger) | `-r6` is latest (added with the framing commit); its `source_revision` names the commit before the change it pins; no H2a record pins the r3 reference or the framing-defect capture | handoff rows corrected |
| T06 "open: wiring the agents into the tick"; T09 "the real repair run is open" (ledger) | the pipeline drives the scheduler and real repairs have run, with bundles that re-verify | rows corrected |
| T10 "a plain S0 smoke run immediately afterwards still passed" (ledger) | no artifact of that run exists; no outbound firewall rule was created ◆ | annotated as unevidenced |
| Operator checklist: URP "not pinned", template "TBD", credential "TODO", "blocker = Job Object supervisor" | all long resolved (URP 17.3.0, Test Framework 1.6.0, `UnityProject/`) | updated; operator-owned bookings and sign-offs were left alone |
| `limitations.md`: no real A/B, E has no search port, n8n not wired in | all three out of date | rewritten |

## 3. Defects found and not fixed

**Recovery and retention (T17), important.** Do not run `scenelab watchdog` while a real run is in flight
until the first three are fixed.

1. Retention can delete a content-addressed key that a still-running commit with a lapsed lease is about to
   reference. The `SHARE` table lock (`recovery.py:189-190`) does not conflict with the writer's
   `SELECT ... FOR UPDATE` ◆, and `commit_result` checks its lease once, before verification. Reproduced:
   11 keys deleted, then the commit succeeded with all 11 missing.
2. Recovery keeps and renews its 30 s scheduler lease (no release in `recovery.py`, `watchdog.py` or the
   routes ◆), so `scenelab run --resume` fails with `STALE_LEASE` for 30 s after every watchdog cycle or
   HTTP recovery, and permanently when `--interval-seconds` is under 30. Reproduced.
3. Nothing keeps recovery or the watchdog off a run that `scenelab run` is driving: only recovery takes a
   scheduler lease and nothing calls `Scheduler.tick` ◆. A shared event-receipt key could then collide
   (inferred, not reproduced).
4. Minor: a lease that lapses before the failure diagnostic is published leaves the job RUNNING; batch
   cursors live in process memory; artifact refs in `JobRow.error_json` are never collected; the default
   `--store` is not where `scenelab run` writes (`<out>/store` ◆); the retention tests assert deletion and
   preservation separately and dropping the active and recent protections still passes all of them.

**Search (T12), important.**

5. Untyped errors abort the run. `_resolve_link` raises `ValueError` for a link such as `https://[broken`,
   and `httpx.InvalidURL` is neither an `httpx.HTTPError` nor a `ValueError`, so the guards in
   `agents/search.py` miss both; `orchestration/exploration.py` catches only `SceneLabError` ◆, so the run
   fails instead of recording `SEARCH_UNAVAILABLE`, and `--resume` repeats it.
6. The private-address check inspects the host string, never resolves DNS, and with it disabled all 26
   search tests still pass ◆. The allowlist is the only guard that is both effective and tested.
7. Retrieved excerpts are boilerplate ◆. `strip_html` keeps `<script>` and `<style>` bodies, so the
   2,000-character excerpt of all six committed canary sources opens with cookie-consent and tag-manager
   code.
8. Minor: the model-written query is clamped only by domain (`site:` operators pass, `question_id` is not
   checked); the cache key ignores the domain subset and question; results are not de-duplicated; a failed
   attempt stores neither query nor HTTP status, so throttling cannot be told from a bad query; a budget
   denial is reported as `SEARCH_UNAVAILABLE`; redaction misses a bare `sk-` key; `SCENELAB_SEARXNG_URL`
   is not validated; commit `88737ba` cites a "300-character" sentence (it was 229) and a "live probe"
   with no artifact.

**Vision gate and framing (T11).**

9. Minor: the pipe mouth is checked on the bottom edge only (a mouth cut off at the left or top edge counts
   as clean) and corner pixels count twice; a model verdict of `not_applicable` survives and wins in V, and
   unmeasurable luminance abstains before framing is considered; more than 16 critic uncertainties plus a
   framing finding overflow a cap of 16 and raise an unhandled `ValidationError` in the replay step; the
   simulator ignores the mouth's horizontal position; `scene_planner.md` omits `interior_fixed@t10` from
   the robot-visible frames; and nothing tests unmeasurable framing, a missing robot or mouth, the
   `calculate_framing` flags or an offline framing repair loop.

**Research validity.**

10. The evolution prompt states the canonical constants that are the seeded defects' targets ◆, so none
    of the four repair classes is "from evidence alone". Removing them, or saying so wherever the results
    are reported, is the operator's decision.

**Control plane and release.**

11. `CallbackDispatcher.retry_failed` has no caller outside tests ◆, and recovery and the watchdog never
    touch deliveries, so a failed or never-attempted terminal callback is not retried; the hook in
    `finalize_result` catches only `SceneLabError` ◆.
12. Nothing tests the committed `artifacts/release-v1.json` ◆.
13. No code path stops an in-flight editor process when a run is cancelled ◆ (the scheduler only closes the
    run record; the README and `limitations.md` already say so).

## 4. Not verified

* The model-written search query and the SearXNG transport, which have never run live (no artifact exists).
* What DuckDuckGo answered at 08:13:37 on 2026-10-07: neither the query nor the status was stored.
* The real worker kill, Job Object containment and licence behaviour; "no orphaned editor survived" has only
  hand-written support.
* Two-worker isolation, extension containment (it needs an administrator) and the colleague replay.
* Human calibration: there are no human ratings, and the AI review is one unblinded engineering review.

## 5. Reproduce

```powershell
uv run --frozen pytest tests -q
uv run --frozen ruff check src tests scripts migrations
uv run --frozen mypy src
uv run --frozen scenelab export-schemas --check
uv run --frozen scenelab verify-release
uv run --frozen scenelab verify-bundle --dir artifacts\<run>\bundles\<run id>
```
