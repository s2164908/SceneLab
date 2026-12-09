# Stage 2 roadmap

**Stage 2 is closed** (the ledger's [stage 2 close-out](status.md#stage-2-close-out-2026-10-15)). Stage 3 is
planned in [`stage3_roadmap.md`](stage3_roadmap.md); this page stays as the stage 2 plan, with every item
marked closed, moved to stage 3 or left to the operator.

Stage 1 closed on 2026-10-07, when the Windows-worker branch was merged into `main`. This page plans
what comes next and splits it into workstreams that separate engineers can own on their own branches.
It is a plan, not a record: [`status.md`](status.md) is the ledger of what is verified and wins on any
disagreement, [`../plan.md`](../plan.md) stays the specification (contracts, gates, task acceptance
steps), and [`../CONTRIBUTING.md`](../CONTRIBUTING.md) says how a change reaches `main`.

## Where stage 1 ended

Every task of the six-week MVP (T00 to T20) has been built and tested at least in part: the ledger counts
thirteen as verified and eight as partial, and names what each partial task lacks (T10's containment
probes, for example, are not built). The loop has run end to end on the real worker (Unity 6.3 on the
RTX 3060, live DeepSeek V4 Flash for every role): real runs repaired all four seeded defect classes, ran
a 24-slot engineering A/B and took prompts through planning, ranking, replay and a verified bundle. **No live run has been accepted**: the visual gate V is not calibrated
(freezing it needs two human raters), and with live critics it abstained or failed on every real replay.
The close-out summary, the verification baseline and the per-task state are in
[`status.md`](status.md#stage-1-close-out-2026-10-07).

## Goal and exit criteria

**Goal:** turn the working loop into accepted, calibrated and reproducible results that a second person
can replay, with several engineers working in parallel.

Stage 2 is done when all six hold, each shown by the named evidence:

| ID | Exit criterion | Evidence | Workstream |
|---|---|---|---|
| X1 | V is frozen from two raters (human raters, or since DEC-17 two independent AI agent raters) and the operator's decisions on the calibration amendments | real rubric and calibration hashes judge every real run (`agents/visual_gate.py`) and are recorded in `artifacts/release-v1.json`; with agent raters the release keeps a standing `human_calibration` marker that says so (DEC-17). **Met 2026-10-14** (DEC-19; ledger row T11) | WS1 |
| X2 | At least one real seeded-defect repair is ACCEPTED under the frozen V (H and V on all three replays) | a verified, non-simulated bundle with raw evidence, listed as a demonstration in `artifacts/release-v1.json` and stored where a clean clone can verify it (WS5 item 4). **Met 2026-10-14**: the geometry and motion repairs were ACCEPTED under the frozen V; the geometry bundle is the published demonstration (ledger row T18) | WS1, WS4, WS5 |
| X3 | A real E or F run carries successfully retrieved, cited content | a verified bundle whose search task rows hold the cited sources; **met 2026-10-14** by `artifacts/run-r4-E-search/` (ledger row T12) | WS3 |
| X4 | The live run driver owns its run, so recovery and the watchdog are safe while it runs | tests that fail without the ownership check; the T17 ledger item (3) closed. **Met 2026-10-08** (A2-001), and exercised on the real editor on 2026-10-14 (WS2 items 5, 7, 8 and 9) | WS2 |
| X5 | A second person (or, since DEC-23, an AI agent whose replay the operator accepts) reproduces the reference replay from a clean clone of `main` using only the documents | their bundle and notes; the `colleague_replay` marker is gone, or, with an agent's replay, the release keeps it as a standing marker that says so (DEC-23), as `human_calibration` does for X1. **Open at the close: the operator's step** (DEC-22). An AI agent rehearsed it on 2026-10-14 (`artifacts/x5-rehearsal-2026-10-14/`), and A4-010 fixed the 20 gaps it found. **Met 2026-10-15 by DEC-23:** the operator accepted the agent's clean-clone replay; the release keeps a standing `colleague_replay` marker that says so. | WS5 |
| X6 | Every change reaches `main` through a reviewed pull request with the standing checks green | branch protection on `main` and a CI run on every pull request. **Met 2026-10-13** (DEC-12): every stage 2 change since then reached `main` through pull requests #1 to #15 | WS6 |

The held-out A to F pilot, extension containment and the two-worker isolation run are **not** exit
criteria: each waits on something outside engineering (see [Parked](#parked)).

## Workstreams

| WS | Workstream | Plan tasks | Lane | Needs the GPU worker | Waits on people |
|---|---|---|---|---|---|
| WS1 | [Visual gate and calibration](#ws1-visual-gate-and-calibration) | T08, T11, T18 | Unity and evidence | captures, critic runs, repair runs | two raters (U6); DEC-7, DEC-8, DEC-9 |
| WS2 | [Run ownership, recovery and callbacks](#ws2-run-ownership-recovery-and-callbacks) | T04, T05, T06, T15, T17 | backend | only the final real checks | no |
| WS3 | [Retrieval in real runs](#ws3-retrieval-in-real-runs) | T12 | agents | the real E or F run | no (DEC-18 lets SearXNG run on the worker) |
| WS4 | [Evaluation campaign](#ws4-evaluation-campaign) | T09, T13, T14, T18, T19 | evaluation | most of the GPU time | DEC-10 (spend and GPU time) |
| WS5 | [Release and reproducibility](#ws5-release-and-reproducibility) | T16, T20 | release | the colleague replay | a second person on the worker; DEC-13 |
| WS6 | [Engineering infrastructure](#ws6-engineering-infrastructure) | none (new) | any | no | DEC-12 (repository settings) |

Lanes replace the two staffing labels of stage 1 (E1 backend, E2 Unity): an engineer can own several
workstreams, and DEC-11 records who owns which. Backend, agents and most evaluation work needs no editor:
it runs against the simulated executor, the T01 fakes and embedded PostgreSQL. Only real Unity jobs need
the one GPU worker (the Linux laptop since DEC-14, [`linux_setup.md`](linux_setup.md)).

Each workstream below lists its open items with their source, the starter task for a new owner, the code
it touches and what closes it. The open items are copied from the ledger rows as of 2026-10-07; when they
disagree, the ledger wins.

### WS1 Visual gate and calibration

Make V sound enough to freeze, get it frozen by people, then judge real repairs with it. This is the
critical path of stage 2: X1 and X2 both wait on the rater session.

Open items (ledger rows T08, T11 and T18, audit of 2026-10-07):

1. ~~Only the bottom edge is checked for the pipe mouth (`opening[-1]` in `calculate_framing`,
   `evidence/metrics.py`), so a mouth cut off at the left, right or top edge counts as clean; the robot's
   border count adds the four edges, so its corner pixels count twice.~~ Closed 2026-10-08 (merged in 7eb7b35; ledger row T11).
2. ~~V does not always fail on a framing violation: a model verdict of `not_applicable` survives and wins,
   and unmeasurable luminance returns abstain before framing is considered (`evaluate_visual_gates` in
   `agents/vision.py`).~~ Closed 2026-10-08 (merged in 7eb7b35; ledger row T11).
3. ~~`evaluate_visual_gates` starts its disagreement list from the critique's uncertainties (at most 16) and
   then appends its own (framing unavailable or failed, low evidence sufficiency, no cited assessment), so a
   critique with 16 uncertainties plus any one of those exceeds the 16-entry `unresolved_disagreements` cap
   of `VisualGateReport` and raises an unhandled `ValidationError` in the replay step.~~ Closed 2026-10-08 (merged in 7eb7b35; ledger row T11).
4. ~~The simulator ignores the mouth's horizontal position (`workers/simulated.py`).~~ Closed 2026-10-08 (merged in 7eb7b35; ledger row T11).
5. ~~`prompts/scene_planner.md` omits `interior_fixed@t10` from the frames where the robot must be visible.~~ Closed 2026-10-08 (merged in 7eb7b35; ledger row T11).
6. ~~No test covers unmeasurable framing, a missing robot or mouth, the `calculate_framing` flags or an
   offline framing repair loop.~~ Closed 2026-10-08 (merged in 7eb7b35; ledger row T11).
7. ~~`artifacts/vision-calibration/report.json` predates the framing measurement and the current critic
   prompt, so calibration amendment 3 has never been run over the twelve calibration scenes.~~ Closed
   2026-10-14 (A1-006; ledger row T11): the twelve scenes were captured again on the Linux worker and the
   live critic ran over them with amendment 3 and the DEC-8 window (`artifacts/vision-calibration-linux/`).
8. ~~The rating session (U6): two raters score the twelve blinded bundles, then `scenelab calibrate-vision
   --ratings ...` reports agreement and the critic's bias.~~ Closed 2026-10-14 with agent raters (DEC-17,
   A1-006): two blinded AI agent raters, one fresh session per scene; no person rated the set.
9. ~~Freezing: once DEC-7 and DEC-8 are decided, implement the frozen predicate and replace the placeholder
   `UNCALIBRATED_RUBRIC_SHA256` and `UNCALIBRATED_CALIBRATION_SHA256` hashes, so reports carry
   `v_calibrated=true`.~~ Closed 2026-10-14 (A1-007, DEC-19; X1): `config/visual_gate_v1.json` is the
   rule, real runs are judged by it and carry `v_calibrated=true`, and simulated rehearsals keep the
   interim rule.
10. ~~T08's open step: the plan's formal live vision canary on reference evidence has not been run as such.~~
    Closed 2026-10-14 (A1-005; ledger row T08): `scenelab model-canary` passed live on the Linux reference
    frames.

**Starter task:** items 1 to 6 in one or two pull requests, offline, against the simulator and the
committed masks; each fix with a test that fails without it.
**Code:** `src/scenelab/agents/vision.py`, `src/scenelab/evidence/metrics.py`,
`src/scenelab/eval/calibration.py`, `src/scenelab/eval/calibration_report.py`,
`src/scenelab/workers/simulated.py`, `prompts/vision_critic.md`, `prompts/scene_planner.md`,
`docs/unity_io_contract.md` section 5.
**Done when:** X1, and X2 together with WS4.

### WS2 Run ownership, recovery and callbacks

Make a live run safe to recover and its terminal callback reliable. Everything here can be built and tested
without the editor; the final checks run once on the real worker.

Open items (ledger rows T17, T15, T06, T05 and T04):

1. ~~**The live driver does not own its run** (T17 item 3, the highest-leverage item). `RunPipeline` holds no
   scheduler lease and nothing calls `Scheduler.tick`, so nothing keeps `scenelab watchdog` or
   `scenelab recover-run` off a run that `scenelab run` is driving. Until this is fixed, run those two only
   while no real run is in flight (operator guide section 5).~~ Closed 2026-10-08 (X4, merged in 2c3a4d9; ledger row T17).
2. ~~If a job lease lapses before the failure diagnostic is published, the error is swallowed and the job
   stays RUNNING until an outside reap (T17 item 4).~~ Closed 2026-10-08 (A2-002, merged in 68080cf; ledger row T17).
3. ~~Artifact references in `JobRow.error_json` are never collected by retention (T17 item 6).~~ Closed
   2026-10-08 (A2-002, merged in 68080cf; ledger row T17).
4. ~~The watchdog's default store (`SCENELAB_VAR_DIR\store`) is not where `scenelab run` writes
   (`<out>\store`), and the database does not record where a run wrote its bytes (T17 item 7).~~ Closed
   2026-10-08 (A2-002, merged in 68080cf; ledger row T17); a run from before migration `0005` still needs
   `--store`.
5. ~~Stopping an editor process that is already running when its run is cancelled is neither implemented
   nor tested (T04's open process-test step).~~ Closed 2026-10-14 (A2-002, merged in 68080cf, and A2-005,
   which made the check reach the editor behind every command's timing wrapper; ledger row T04). Cancelling
   a real editor passed on 2026-10-14 (A2-012; `artifacts/ws2-real-checks/cancel/`).
6. Callbacks: ~~`CallbackDispatcher.retry_failed` has no CLI, API or watchdog caller; the 5/30/120 s retry
   sleeps run inside `finalize_result`; without `SCENELAB_API_BASE_URL` in the finalizing process,
   `finalize_result` skips the callback without a message~~ (closed 2026-10-08 by A2-002, merged in 68080cf:
   `scenelab watchdog --retry-callback`, one attempt in finalization and a warning; and 2026-10-14 by
   A2-008, a warning naming the retry command when the receiver does not accept that attempt; ledger row T15); a delivery that
   arrives while n8n restarts can be recorded as delivered with no execution saved (the acknowledgement
   redesign, and with it any automatic retry, moves to stage 3: E-15, DEC-21). ~~Only the accepted branch has run
   in live n8n.~~ Closed 2026-10-14 (DEC-20, A2-013; ledger row T15): the accepted, stopped, cancelled and failed
   branches ran live on the Linux worker; NEEDS_OPERATOR has no producer.
7. T06's open steps: ~~the plan's persistent dependency tasks (`create_task`, `claim_task`,
   `complete_task`) are not built (the pipeline drives runs directly)~~ (closed 2026-10-13 by A2-003 and
   A2-004, merged in 5e7b329; ledger row T06), ~~and the real run after a Redis restart has not been
   exercised (no Redis container runs while Docker Desktop's engine is down)~~. Closed 2026-10-14
   (ledger row T06): a real run went on to ACCEPTED across a Redis flush and restart with one event
   stream; Redis held no hints for it, because the watchdog leaves a driver-owned run alone.
8. ~~T05's open step: a real fixture job with a worker restart after upload but before commit, which must end
   with one committed current-attempt result and no stale overwrite.~~ Closed 2026-10-14: rehearsed offline
   (A2-009), then run with a real Unity job (A2-012; ledger row T05).
9. ~~The real worker-loss demonstration's "no orphaned editor survived" and its before/after job snapshots
   exist only as hand-written text, and the recovered run's bundle records `source_dirty=true`.~~ Closed
   2026-10-14 (A2-012; ledger row T17): repeated on the real editor with recorded evidence and a clean bundle,
   using the guard that stops a Linux launch's editor tree when its driver is killed (A2-006) and the job
   snapshots `recover-run` records (A2-007).

**Starter task:** item 1: the driver takes the run's scheduler lease at start, renews it for the whole run
and releases it at the end, and recovery and the watchdog refuse a run whose lease is live.
**Code:** `src/scenelab/orchestration/{pipeline,scheduler,recovery,watchdog,leases,replay}.py`,
`src/scenelab/callbacks.py`, `src/scenelab/commands/{run,watchdog,recover_run}.py`,
`src/scenelab/api/routes.py`; for the n8n branches `scripts/make_n8n_workflow.py` (the generator is the
source of truth for `n8n/scenelab.workflow.json`).
**Done when:** X4, and items 2 to 8 closed in the ledger, each fix with a test that fails without it.

### WS3 Retrieval in real runs

Get one cited retrieval to work inside a real run, and harden what it found.

Open items (ledger row T12 and "Search availability"):

1. ~~No retrieval has succeeded inside a real run: both attempts (`run-r2-F`, `run-r3-E-search`) recorded
   `SEARCH_UNAVAILABLE`.~~ Closed 2026-10-14 (X3; ledger row T12): the real E run `run-r4-E-search`
   retrieved three cited sources through SearXNG. Their relevance to the question was poor.
2. ~~The model-written retrieval query (commit `88737ba`) and the SearXNG discovery transport have never
   run live.~~ Closed 2026-10-14 (DEC-18; ledger row T12): both ran live in the Linux canaries and in
   `run-r4-E-search`.
   ~~`scenelab search-canary` cannot exercise the model-written query: it builds its agent without a
   model (`SearchAgent(None, ...)`), so it always sends the deterministic query, and only a run with
   `--search` uses the model.~~ Closed 2026-10-14 (A3-004 and A3-006; ledger row T12): `search-canary
   --live --budget-usd` lets the locked search role write the query, with its spend capped and recorded
   in the database ledger, and a passing report shows the query sent and which transport answered.
3. ~~httpx resolves a host again when it connects, so a DNS rebinding between the address check and the
   connection is not caught; the allowlist stays the primary guard.~~ Closed 2026-10-08 (A3-002, merged in 6dd9bc1; ledger row T12).
4. ~~A budget denial while the model writes the query is reported as `SEARCH_UNAVAILABLE`, not as a budget
   outcome.~~ Closed 2026-10-08 (A3-001; ledger row T12).
5. ~~`scenelab benchmark` has no search port, so its E and F slots cannot retrieve ([`benchmark.md`](benchmark.md)).~~
   Closed 2026-10-14 (e381538, merged in 6dd9bc1, and A3-005; ledger row T12): `benchmark --search`
   hands each E and F slot the port `run --search` builds, and a rerun that switches search on or off
   or changes its setup (the SearXNG endpoint included) is refused. The engineering suite's reference
   goal raises no clarification question, so its E and F slots still have nothing to search; X3 goes
   through `scenelab run --search`.

**Starter task:** done (X3). What is left is the relevance of what retrieval finds: the first real
retrieval cited pages that barely touch its question.
**Code:** `src/scenelab/agents/search.py`, `src/scenelab/orchestration/exploration.py`,
`src/scenelab/commands/{search_canary,run,benchmark}.py`, `config/search_domains.yaml`,
`prompts/search_query.md`, `compose.searxng.yaml`, `config/searxng-settings.yml`.
**Done when:** X3.

### WS4 Evaluation campaign

Produce the comparisons stage 1 could not: D against F on the engineering suite, and seeded-defect
repairs judged by the frozen V.

Open items (ledger rows T09, T13, T18 and T19, [`benchmark.md`](benchmark.md)):

1. ~~Run the D/F engineering comparison from its first slot as `artifacts/engineering-v1-df-r2/` on the
   Linux worker (DEC-16; all 24 slots, with A3-003's evolution prompt). `artifacts/engineering-v1-df/`
   stays a closed 7-slot stage 1 record: its frozen header pins the Windows runtime lock, so it is never
   resumed. At stage 1's recorded averages (0.32 worker-hours and US$0.13 per slot, defect slots cost
   more) the 24 slots need roughly 8 to 10 worker-hours and US$3 to 4, within DEC-15's cap. This gives
   T13's open comparison between conditions.~~ Closed 2026-10-14 (ledger rows T13 and T19): all 24
   slots ran in 8.3 hours for US$3.07. D accepted 11 of 12 runs and F 10 of 12 under the frozen V.
2. ~~Repeat the seeded-defect repairs under the frozen V (X2), and again without the canonical constants in
   `prompts/evolution.md` if DEC-9 removes them.~~ Closed 2026-10-14 (X2; ledger row T18): run without the
   constants (A3-003) under the frozen V; geometry and motion ACCEPTED, lighting FAILED on one critic abstention.
3. ~~Freeze `benchmarks/heldout_v1.jsonl` with the rubric, model, runtime and policy hashes (needs X1).~~
   Closed 2026-10-14 (A3-008): `benchmarks/heldout_v1.lock.json` (ledger row T19).
4. ~~The blinded human soft-quality rating on a balanced subset.~~ Moved to stage 3 at the close (stage 3
   WS12): it needs human raters, and WS4's done condition does not include it.
5. ~~T09's open step: the plan's `scenelab defect-repair --defects geometry_short_pipe,motion_short_route
   --condition B` with archived before/after evidence. Condition B of the real A/B repaired the same
   classes through the same pipeline, so either run the step or record in the ledger that the A/B stands in
   for it.~~ Closed 2026-10-14 (ledger row T09): run as `artifacts/t09-defect-repair-B`; geometry ACCEPTED,
   the motion child met its gate but failed the seed-22 replay.

**Starter task:** item 1, after A3-003 is on the branch that runs it (DEC-15 books the spend).
**Code:** `src/scenelab/eval/`, `benchmarks/`, `prompts/evolution.md`, `docs/benchmark.md`.
**Done when:** the D/F comparison is recorded, X2 holds (with WS1) and the held-out set is frozen.

### WS5 Release and reproducibility

Make the release verifiable by someone who did not build it.

Open items (ledger rows T16 and T20, the Handoffs table):

1. ~~No H2a handoff pins the current reference capture (`artifacts/execution-reference-r3/`) or the
   framing-defect capture, and `scripts/make_release_manifest.py` still cites
   `H2a-execution-reference-r2` as the reference evidence; re-record H2a and point the manifest at it.~~ Closed 2026-10-08 (A4-002, merged in c5ba51b; the ledger's Handoffs table).
2. The colleague replay (X5): a second person follows [`linux_setup.md`](linux_setup.md) and
   [`operator_guide.md`](operator_guide.md) from a clean clone of `main` and replays the reference; every
   undocumented step they hit becomes a documentation fix. DEC-11 names the operator for it. The guide was rewritten for the Linux worker on 2026-10-14, so it can
   be followed as written. An AI agent rehearsed the replay the same day (DEC-22,
   `artifacts/x5-rehearsal-2026-10-14/`; ledger row T20): its run was ACCEPTED and verified, and the 20 gaps
   it found were fixed in A4-010. Closed 2026-10-15: the operator accepted that replay as X5 (DEC-23).
3. ~~Teach `scripts/make_release_manifest.py` to record the rubric and calibration hashes once WS1 freezes V.~~
   Closed 2026-10-14 (A1-007): the script takes them from `agents/visual_gate.py`, so every rebuild records
   the frozen V.
4. ~~Decide where a demonstration bundle lives (DEC-13).~~ Closed: DEC-13 (2026-10-13) chose a GitHub release
   asset with a pinned hash, and A4-006 built the fetch: `verify-release --fetch-assets`, which CI runs,
   restores a published bundle on a clone that does not hold it before verifying it with its raw evidence.
5. Tag the internal research-prototype release when X1 to X5 hold; the pilot and containment markers stay
   listed as incomplete, which is what the verifier is for. Done 2026-10-15: tagged `v0.1.0-research-prototype` once
   DEC-23 accepted the agent replay as X5.

**Starter task:** item 2 is the best first task for a new engineer, because it is also their onboarding;
item 1 is a small, self-contained pull request.
**Code:** `src/scenelab/eval/release.py`, `scripts/make_release_manifest.py`, `scripts/record_handoff.py`,
`artifacts/handoffs/`, `docs/operator_guide.md`, `docs/worker_setup.md`.
**Done when:** X5, and the release manifest cites current evidence.

### WS6 Engineering infrastructure

Let several people change the repository safely.

1. ~~**CI:** a GitHub Actions workflow on pull requests that runs the standing checks of
   [`../CONTRIBUTING.md`](../CONTRIBUTING.md) on Linux. Check every skip on the first run: no test carries
   a `unity` marker, so what a Linux runner skips (Windows-only, symlink, Roslyn, live-model) has to be
   read from the skip reasons; the n8n tests need Node and the marked Roslyn test needs .NET. Check out
   with full history, because `verify-release` resolves the manifest's `source_revision` with
   `git cat-file`. Needs DEC-12.~~ Closed 2026-10-13: the first run on `main` passed, and each of its 37 skips is Windows-only code, the second GPU worker or a live spend budget (ledger, DEC-12 row).
2. ~~**Protect `main`:** pull requests only, one approving review, CI required (DEC-12).~~ Closed 2026-10-13: pull requests and CI required, enforced for administrators, with no required approval as DEC-12 decided (ledger, DEC-12 row).
3. ~~**Setup for engineers without the worker:** check that the offline suite passes on a fresh macOS or
   Linux clone and record the result.~~ Closed for Linux: the offline suite passes on Ubuntu 26.04.1 (A4-005,
   2026-10-13) and on a fresh GitHub Linux checkout in every pull request's CI since DEC-12. macOS has not
   been re-checked since stage 1 (no macOS host); that check moves to stage 3.
4. ~~**The worker's services:** start Docker Desktop's engine (Redis hints, SearXNG, the n8n sandbox), and
   apply and verify the DEC-6 host configuration.~~ Closed on the Linux worker (DEC-14): Docker Engine runs as
   a system service, `scenelab-redis` and SearXNG (DEC-18) run there since 2026-10-14, and the n8n sandbox
   stays optional and stopped. DEC-6's Windows host configuration does not apply to Linux, where the
   symlink tests need no privilege and run (the Linux suite skips only Windows-only cases, the second
   worker and the live budget).
5. ~~**Test time:** the full suite takes about 14 minutes on the worker; split or mark it so a pull request
   gets fast feedback, without dropping any test from the full run.~~ Closed 2026-10-08 (A4-004, merged in c5ba51b; ledger "Local test infrastructure"); the two-job CI split is not built (DEC-12 no longer blocks it).

**Starter task:** item 1.
**Done when:** X6.

## Parked

Each item waits on something engineering cannot supply; it stays open in the ledger and the release
manifest until then.

| Item | Plan task | Waits on |
|---|---|---|
| Extension containment: the probe command the plan names (`scenelab containment-check`) and its probes (firewall, ACL, low-privilege account, egress-blocked render) are not built, and running them needs elevation; generated C# stays disabled | T10 | an administrator on the worker (DEC-4); build the probes when one can be booked to run them |
| Two-worker isolation run | T17 | a second GPU worker and a second Unity seat |
| Held-out A to F pilot | S7, S8 | an explicit opt-in with staffing and budget (DEC-10) |

## Decisions and human inputs

Resolved decisions DEC-1 to DEC-6 are in [`../plan.md`](../plan.md) section 0.3. The operator decided DEC-7 to
DEC-13 by 2026-10-13 and DEC-14 to DEC-18 on 2026-10-14, after the Windows worker was retired;
[`status.md`](status.md#resolved-decisions-2026-10-05) records each resolution and what is still to be
built or applied for it.

| ID | Decision | Who | Unblocks |
|---|---|---|---|
| DEC-7 | Ratify calibration amendments 1 (widened exit region), 2 (critic caveats do not veto) and 3 (measured framing rules) when V is frozen | operator; **resolved 2026-10-13**: all three ratified before the ratings, which confirm it or reopen it ([`status.md`](status.md#resolved-decisions-2026-10-05)) | X1 |
| DEC-8 | Add an absolute exposure criterion or a stricter rubric to V: the luminance ratios cannot see a scene 3.5 stops too dark or too bright | operator; **resolved 2026-10-13**: a ±2 EV absolute exposure window ([`status.md`](status.md#resolved-decisions-2026-10-05)) | X1 |
| DEC-9 | Keep or remove the canonical constants in `prompts/evolution.md`, which are the seeded defects' hidden targets; with them a repair cannot be called "from evidence alone" | operator (research design); **resolved 2026-10-13**: remove them before the X2 repairs ([`status.md`](status.md#resolved-decisions-2026-10-05)) | what X2 may claim |
| DEC-10 | GPU time and spend for the remaining D/F slots and the repeat demos; whether to opt in to the S7 and S8 pilot | operator; **resolved 2026-10-13**: about 10 worker-hours and a US$10 cap, no pilot before X1 ([`status.md`](status.md#resolved-decisions-2026-10-05)) | WS4 |
| DEC-11 | Team: who owns each workstream, who reviews pull requests, who does the colleague replay (this reopens DEC-5) | operator; **resolved 2026-10-07** for the team and review ([`status.md`](status.md#resolved-decisions-2026-10-05)); the colleague for X5 was named 2026-10-13 (the operator) | all |
| DEC-12 | Repository settings: branch protection on `main` and GitHub Actions for CI | repository owner; **resolved 2026-10-13**: pull requests and green CI required, no required approval; applied the same day ([`status.md`](status.md#resolved-decisions-2026-10-05)) | X6 |
| DEC-13 | Where accepted demonstration bundles and their raw evidence live, so that a clean clone and CI can verify them (for example Git LFS, a release asset, or a store both can read); DEC-1 keeps raw evidence on the worker's disk | operator; **resolved 2026-10-13**: a GitHub release asset with its hash pinned ([`status.md`](status.md#resolved-decisions-2026-10-05)) | X2 with X5 and X6 |
| DEC-14 | Admit a Linux worker in place of the retired Windows worker | operator; **resolved 2026-10-14**: the same laptop under Ubuntu, Unity 6000.3.25f1 on Vulkan, with its own runtime lock beside the Windows one | every real run |
| DEC-15 | Stage 2 spend | operator; **resolved 2026-10-14**: US$20 in all, replacing DEC-10's US$10 | WS1, WS3, WS4 |
| DEC-16 | What becomes of the paused D/F run on the new worker | operator; **resolved 2026-10-14**: rerun from the start as `engineering-v1-df-r2`; the DEC-9 hold is released | WS4 |
| DEC-17 | Who rates the calibration set when no human raters are available | operator; **resolved 2026-10-14**: two independent, blinded AI agent raters from another model family than the critic, named as agents everywhere | X1, then X2 |
| DEC-18 | Run SearXNG on the worker | operator; **resolved 2026-10-14**: yes, with a pinned image digest | X3 |
| DEC-19 | Freeze V after the agent ratings reopened DEC-7 | operator; **resolved 2026-10-14**: DEC-7 and DEC-8 re-ratified unchanged, V frozen ([`status.md`](status.md#resolved-decisions-2026-10-05)) | X1 |
| DEC-20 | Import and activate the n8n workflow on the Linux worker (U5) | operator; **resolved 2026-10-14**: authorized, local webhooks only | X4 follow-ups (T15) |
| DEC-21 | E-14 schema description; E-15 callback acknowledgement | operator; **resolved 2026-10-14**: E-14 approved; E-15 moves to stage 3 | WS1, WS2 |
| DEC-22 | Who replays for X5, and when | operator; **resolved 2026-10-14**: the operator, after stage 2's engineering closes; an agent rehearsal first | X5 |
| DEC-23 | Whether the agent replay counts as X5 | operator; **resolved 2026-10-15**: yes, recorded as an agent replay with a standing marker | X5, the release tag |
| DEC-24 | The held-out pilot | operator; **resolved 2026-10-15**: the full 180-run schedule in stage 3 | stage 3 WS8 |
| DEC-25 | Calibration for stage 3 | operator; **resolved 2026-10-15**: the agent-calibrated V; human calibration optional | stage 3 WS7, WS8, WS12 |
| DEC-26 | Containment elevation; a second worker | operator; **resolved 2026-10-15**: elevation granted for the probes; no second worker | stage 3 WS9, WS10 |
| DEC-27 | The callback acknowledgement design (E-15) | operator; **resolved 2026-10-15**: n8n replies after processing; SceneLab retries automatically | stage 3 WS13 |

People and access: the two raters and their session (U6, [`human_review_checklist.md`](human_review_checklist.md);
agent raters under DEC-17);
the operator's sign-off of the n8n import (U5); an administrator for the T10 probes; and a booking for the
single GPU worker for every real run.

## Order of work

```text
now --+-- WS6  CI and branch protection, before the team grows
      +-- WS2  driver run lease (X4), then the recovery and callback items (no editor needed)
      +-- WS1  framing and V fixes, calibration report --> raters (U6) --> DEC-7/8 --> frozen V (X1)
      +-- WS4  D/F slots after DEC-10; seeded-defect repairs under the frozen V once X1 holds (X2)
      +-- WS3  live canary --> real E run with search (X3)
      +-- WS5  H2a re-record; colleague replay by a new engineer (X5)
```

The rater session is the critical path: book it now, because X1 and X2 cannot move without it. The single
GPU worker is the scarce resource: real runs from WS1, WS3, WS4 and WS5 run one at a time on it, so book
them, and record each run in the ledger and under `artifacts/` as before.

## Branches

Work branches from `main` and is named `ws<N>/<topic>`, for example `ws2/driver-run-lease` or
`ws1/framing-edges`; one coherent change per pull request ([`../CONTRIBUTING.md`](../CONTRIBUTING.md)).
`feat/windows-worker-m0-m1` is the merged stage 1 branch and takes no new work.

Stage 2 also runs four long-lived agent lanes (DEC-11): `agent/a1-ws1-visual-gate` (WS1),
`agent/a2-ws2-run-ownership` (WS2), `agent/a3-ws3-ws4-search-eval` (WS3 and WS4) and
`agent/a4-ws5-ws6-release-infra` (WS5 and WS6), each worked in its own worktree. A lane reaches `main`
one reviewed increment at a time, merged with a merge commit, and merges `main` back before its next
increment.

## Out of scope for stage 2

- HDRP, ROS, arbitrary third-party assets, unrestricted model-written code and direct edits of `.unity`
  YAML (plan, Global Constraints).
- Scene families other than the 20 m robot-in-pipe benchmark, and any claim of statistical significance or
  generalisation ([`limitations.md`](limitations.md)).
- Remote deployment (topology, TLS, access) and an S3 artifact store (DEC-1 keeps the local store).
- Anything in [Parked](#parked) until its precondition changes.
