# Evaluation harness and benchmark (plan T19)

This document explains what the harness measures, what is frozen, how to run it, and what it does
**not** yet establish. The engineering A/B comparison is a baseline sanity check on four fixtures. It
is not an A-F result and says nothing about generalisation; the held-out A-F pilot is a separate,
optional, preregistered study (plan sections 6 and 7, S7-S8).

## What exists

| Piece | File | Notes |
|---|---|---|
| Condition flags and shared profile | `src/scenelab/eval/conditions.py` | A-F exactly as plan section 6; one resource profile for every condition |
| Suites, schedule, ledger, runner | `src/scenelab/eval/harness.py` | frozen JSONL suites, matched randomised blocks, resumable ledger |
| Outcomes and paired differences | `src/scenelab/eval/metrics.py` | recomputable from raw `CaseResult` rows |
| Reports and pilot admission | `src/scenelab/eval/report.py` | `runs.csv`, `summary.json`, `summary.md`, `verify_report`, `estimate_pilot_capacity` |
| Usage accounting | `src/scenelab/eval/usage.py` | settled model spend and tokens, executor wall time |
| Command | `scenelab benchmark` | schedule, run and report |
| Tests | `tests/eval/test_conditions.py` | flags, schedule counts, ledger resume, metrics, admission, an offline A/B slice |

## Frozen inputs

* `benchmarks/engineering_v1.jsonl`: four cases that share one prompt (the reference goal in
  `fixtures/goals/pipe20.json`): the clean reference and the three seeded defects (18 m short pipe,
  entry-proxy intensity 0, last waypoint z18). The defect label is a hidden evaluation field that is
  injected into the initial typed spec before candidate creation; it never appears in a prompt, and a
  test fails if a defect id, "18 m", "waypoint" and similar words show up in any prompt.
* `benchmarks/heldout_v1.jsonl`: ten previously unused prompt variants of the same task family. Each
  keeps the 20 m target, dark metallic interior, weak robot headlights, bright exterior, autonomous
  motion without wall contact (5 cm clearance) and the three required views, and none shares text with
  an engineering prompt. **Frozen on 2026-10-14** (WS4 item 3) by `benchmarks/heldout_v1.lock.json`,
  which `scripts/freeze_heldout.py` writes and `--check` verifies: the ten prompts' hashes, the 180-run
  schedule and the preregistered 90-run fallback (heldout-01 to 05) by their order's hash, the seeds, the
  conditions, the admission rule and the inputs every run would depend on, including the frozen V's
  rubric and calibration hashes (X1). Changing a prompt afterwards is a protocol deviation and fails
  `tests/eval/test_heldout_lock.py`. The freeze is a preregistration, not an opt-in: the pilot needs its
  own operator decision, capacity and budget (DEC-10). The operator opted in on 2026-10-15 (DEC-24);
  the opt-in is recorded in `config/pilot_v1.json` and the run path executes the suite only through it
  ([Held-out pilot](#held-out-pilot-ws8)).
* Generation seeds `[11, 22, 33]` (`--replicates N` takes the first N) and the evaluation seed
  `20261004`. Final replay always uses the locked EpisodeProtocol seeds `[11, 22, 33]`; generation
  seed is separate provenance even though the numbers coincide.
* Each ledger header also records the policy version, the models-lock hash and the runtime-lock hash
  that were in force.
* `benchmark --search` records the query mode (deterministic question text or the locked live search
  role), the query-template hash for model queries, the allowed domains, the result cap and the
  effective discovery backend. DuckDuckGo alone and SearXNG with DuckDuckGo fallback are distinct;
  the normalized SearXNG endpoint is represented only by its SHA256, so the URL is not archived.
  Invalid SearXNG configuration disables that backend and records DuckDuckGo alone. Custom fetchers
  may provide a stable sanitized `discovery_identity()` descriptor, otherwise their qualified type
  identifies them. A resume refuses to enable, disable or change that setup. The SearXNG endpoint
  comes from `SCENELAB_SEARXNG_URL` in `.env`, so adding, changing or removing it between reruns of a
  searched campaign is refused like a changed flag (the CLI-level test is A3-005). Without `--search`,
  the legacy header stays unchanged, including the paused D/F campaign's header.

## Schedule

`build_schedule` produces matched blocks: for each case and generation seed, every requested condition
runs once with the same initial scene and seed. The order of conditions inside a block is drawn from
the evaluation seed and the block identity, so it is reproducible, independent of the order the
conditions are listed, and different across blocks. Slot counts are asserted by tests:

| Schedule | Slots |
|---|---|
| Engineering A/B: 4 cases x 3 seeds x 2 conditions | 24 |
| Held-out A-F: 10 prompts x 3 seeds x 6 conditions | 180 |
| Preregistered fallback: first 5 prompt ids x 3 seeds x 6 conditions | 90 |

## What each condition does in the run pipeline today

The executor captures identical evidence for every condition; the flags decide what reaches later
agents.

* **A** (sequential baseline): compiler-class failures (stage import, compile or build) still reach
  the repair stage, but a failed EditMode or PlayMode test is recorded and judged by the hard gates
  alone. The functional critic is not called, no repair child is requested, and the pipeline notes one
  `feedback-withheld:A` step per candidate. Before commit `4d8d675` the pipeline ignored this flag and
  A behaved exactly like B.
* **B**: adds the measured functional state (critic findings from verified evidence) to the repair
  loop.
* **C**: adds a candidate-level vision critique; a failed visual decision, or a measured luminance
  ratio below its frozen minimum (a cited, deterministic finding), requests a refine child.
* **D**: three initial candidates (the planner is asked for variant i of 3), then exploration rounds:
  the round's eligible candidates plus the previous winner are ranked by the bounded tournament (6
  pairwise comparisons per round, 18 per run, one reversed repeat), up to three children of the
  top-ranked parents of the round are requested for the next round, and exploration stops at the round
  cap (3), the candidate cap (12) or after two completed rounds that improved the numeric score by
  less than 0.02, when the global best is replayed.
* **E**: adds targeted search: one cited retrieval per concrete clarification question, once per run,
  through an injected search port (without one the step is recorded as `search-unavailable`), and
  children may cite only what was retrieved.
* **F**: adds three independent vision trajectories per candidate (separate inference contexts, the
  same frames) and a meta-review each round that can only be stricter than the deterministic policy.

These D-F mechanisms (`orchestration/exploration.py`) are verified offline with scripted roles and
disposable PostgreSQL. They have run with real models and Unity in single prompt runs (`run-r1-D`,
`run-r2-F`, `run-r3-E-search` and the F demos; see `status.md`) and in seven slots of a paused D/F
comparison (below), not in a completed comparison. Runs recorded before that wiring (the `mvp-demo-r2`
to `r4` artifacts) used the earlier pipeline, where "F" meant "B plus one vision critique per
candidate".

Every condition then gets the same post-generation final assessor (hard gates plus the frozen V
predicate on three replay episodes). Its usage counts against the run, and A and B never see its
output as generation feedback.

## Outcomes

All rates use every started run as the denominator, so failures, crashes, budget stops and
operator-required outcomes count against a condition. A run that raises is stored as an `ERROR` row.

| Outcome | Definition in `metrics.py` |
|---|---|
| Autonomous accepted completion | accepted runs / started runs |
| First-pass hard success | run level: runs whose any initial candidate passed every hard gate before repair; candidate level: initial candidates that passed, so D-F carry no hidden multi-try advantage |
| Repair efficacy | repaired runs / seeded-defect runs (the clean control is not in the denominator); per-defect before/after deltas keep every seed, non-repairs included |
| Compute efficiency | model USD, tokens, executor wall time and wall time per run, totals over all runs including failed ones, then per accepted run |
| Interaction behaviour | candidates, children, debug depth, exploration rounds |
| Paired differences | treatment minus control over matched (case, seed) blocks only; a block that exists for one condition only is counted as unmatched, not imputed |

Not collected yet: the soft-quality blinded human rating (it needs the T11 raters), and the counts of
targeted searches, pairwise comparisons, critic disagreement and meta-review actions: the rows exist
in the database (rankings, tasks) but the report does not aggregate them. Do not read the absence of
those columns as zeros.

Summaries are descriptive. With four fixtures and three seeds there is nothing to support a
significance claim or a generalisation claim, and the report says so.

## Running it

```powershell
# the frozen order of the held-out pilot, without running anything
uv run --frozen scenelab benchmark --suite benchmarks\heldout_v1.jsonl --conditions A,B,C,D,E,F --schedule-only --out artifacts\heldout-schedule

# offline mechanism run (simulated executor, offline evidence-reading model; needs DATABASE_URL)
uv run --frozen scenelab benchmark --suite benchmarks\engineering_v1.jsonl --conditions A,B --replicates 3 --out artifacts\engineering-v1-offline

# the real engineering comparison (real Unity worker, locked DeepSeek roles); costs real money
uv run --frozen scenelab benchmark --executor unity --live --conditions A,B --replicates 3 --out artifacts\engineering-v1

# the same suite for conditions D and F, run from its first slot on the Linux worker (DEC-16);
# --budget-usd is a per-run inference cap (the policy default and ceiling apply without it)
uv run --frozen --env-file .env scenelab benchmark --executor unity --live --conditions D,F --replicates 3 --budget-usd 1.0 --out artifacts/engineering-v1-df-r2
```

The command is resumable: rerun the same command and finished slots are skipped (`--max-runs N` stops
after N new runs). The ledger (`ledger.jsonl`) is append-only, one fsynced line per finished slot. A
line cut off by a crash is discarded and its slot reruns, a corrupt line elsewhere is a hard error,
and a ledger written under different frozen inputs (suite, conditions, seeds, evaluation seed, hashes)
is refused instead of continued. `summary.json` and `runs.csv` are derived from the ledger, and
`verify_report` recomputes them from it so a hand edit or a stale summary is reported.

Each run's evidence lives in memory for that run only, unless `--keep-evidence` keeps it on disk in
`<out>/store` (always on for the held-out pilot). A campaign the stage 3 daemon runs passes it, so its
integrity report can re-hash every job's evidence afterwards ([`operator_guide.md`](operator_guide.md)
section 10). The flag changes nothing a run does or records in the ledger.

The held-out suite runs only through the pilot's opt-in gate ([Held-out pilot](#held-out-pilot-ws8));
without it the command writes its schedule (`--schedule-only`) and refuses to execute it.

`--search` now passes the cited search port to every slot; condition flags still restrict retrieval
to E and F. Offline tests exercise both conditions with a goal that raises a concrete clarification
question and verify that D never searches. The engineering runner still uses the deterministic
reference goal, even with `--live`, and that goal contains only assumptions, so the current
engineering suite raises no searchable clarification question. A search-enabled engineering
campaign therefore does not by itself establish X3; the real prompt-run path remains the proposed
route to retrieve a cited source inside an E/F bundle. Do not add `--search` when resuming the paused
`engineering-v1-df` ledger: that would change the treatment and is refused. For its restart as
`engineering-v1-df-r2` (DEC-16), `--search` would not change what any slot does (no slot has a
question to search) but would freeze the discovery setup into the header, so a later change of
`SCENELAB_SEARXNG_URL` would stop the campaign from resuming; leave it off.

The cheaper prerequisite is `scenelab search-canary --live --budget-usd 0.50 --question "Which URP
API captures a camera frame to a texture?" --out artifacts/search-canary-live-r1`, run with
`uv run --frozen --env-file .env` so that it reads `DATABASE_URL` and, under DEC-18,
`SCENELAB_SEARXNG_URL`. It makes one budgeted locked search-role query, followed by the existing
bounded retrieval. Since A3-004 the call reserves against a never-driven ledger run whose budget is
`--budget-usd`, so its spend is in the database's `agent_invocations` like any live command's. The
report records the query setup, the model-lock hash, that `ledger_run_id`, the invocations and the
settled spend, and (A3-006) the query sent and which discovery transport answered; a denied
reservation is `budget_stopped` with the cap, and a retrieval failure is `unavailable`. Without
`--live` it sends the question text and needs no model or database. These options were tested with
fake model and fetch clients and disposable PostgreSQL, then live on 2026-10-14 through SearXNG on
the Linux worker (`artifacts/search-canary/linux-live-r1/`, US$0.000417). The operator must approve
any live call and its spend before use.

## Proposal for T09's standalone repair evidence

The operator still chooses whether the real A/B engineering evidence stands in for the planned
two-defect standalone B run (WS4 item 5). The ledger's six B runs for geometry and motion show a
failed parent, a debug child and an improved measured metric reaching its target, across three seeds
per class; A produced no repair children for those same matched cases. The committed
`artifacts/engineering-v1/ledger.jsonl`, `runs.csv` and `summary.json` support those functional
outcomes, but they do not archive a per-run reproducible bundle with all before/after raw evidence
and mutation provenance. The existing report counts a repair only if the run is also accepted, so
these functional improvements remain `repaired=false`: the uncalibrated V prevented acceptance.

Two reviewable options remain:

1. Accept the A/B outcomes as T09's functional demonstration, explicitly recording the substitution
   and its evidence limit in the ledger. Before closing T09's archive step, export and verify the
   selected B run's lineage, critiques, mutation, parent failure and child metric evidence from the
   worker's retained database/store, or record that those bytes cannot be recovered.
2. Approve a fresh standalone run with complete evidence, for example
   `scenelab defect-repair --executor unity --live --condition B --defects
   geometry_short_pipe,motion_short_route --seed 11 --budget-usd 1.0 --bundle --out
   artifacts/functional-repair-r1`. That cap is per defect run; two cases reserve at most US$2 in
   inference. Book the single Unity worker, archive both successes and failures, verify the exported
   bundles, and compare each parent failure to its new child's measured gate and immutable lineage.
   This is a proposed command and budget, not permission to execute it.

Neither option is selected here. T09's two open checkboxes stay open pending the operator's choice
and inspectable evidence. This decision also does not close X2: accepted seeded repairs still need
the frozen V and H+V on all three final replays after X1.

**Done 2026-10-14 (option 2, within DEC-15's stage 2 budget; WS4 item 5).** After X1 froze V, the
standalone run went ahead on the Linux worker as `scenelab defect-repair --executor unity --live
--defects geometry_short_pipe,motion_short_route --condition B --bundle --budget-usd 1.0 --out
artifacts/t09-defect-repair-B`. Both parents failed their measured gate and each debug child met it
(geometry 18.0 to 20.0 m, motion 18.0 to 20.5 m). Geometry was ACCEPTED. The motion child failed its
seed-22 replay (PlayMode `ReachesGoalWithin30s`), so that run FAILED. It spent US$0.0648 in all. Both
bundles verified and stay on the worker, and the summary is committed (ledger row T09). Option 1 is
moot.

## Admission

`estimate_pilot_capacity(engineering_results, available_worker_hours)` takes the p90 (nearest rank)
of worker seconds over **every** engineering run, failures included, adds the 20% contingency and
compares the demand with the booked capacity. It selects the full 180-run schedule, or the frozen
90-run set of the first five prompts with all six conditions, or neither. It never drops a condition,
and it refuses to admit anything when no run has measured worker time. The model envelope is
US$10 per run (US$1,800 for 180 runs, US$900 for 90).

**Real estimate (2026-10-07, from `artifacts/engineering-v1/ledger.jsonl`):** p90 worker time is
1,051.4 s and p90 wall time 1,167.8 s per run. The full 180-run schedule needs 63.1 worker-hours and
the frozen 90-run fallback needs 31.5. Against a booked 40-hour worker-week the tool admits the
90-run five-prompt set; against a 24/7 week it admits the full 180-run schedule. Both computations
are written to `artifacts/engineering-v1/admission-40h.json` and `admission-168h.json`; which
capacity is actually booked is an operator/calendar decision. The held-out set was frozen on
2026-10-14 with the frozen V's rubric hash (`benchmarks/heldout_v1.lock.json`, A3-008).

## DEC-9 clean re-run (2026-10-15)

`artifacts/engineering-v1-ab-dec9-r1/` repeats the engineering A/B's six hard-failing blocks
(geometry and motion, seeds 11, 22 and 33, conditions A and B) without the prompt leak (S3-B41, DEC-29):
from the tag `v0.1.0-research-prototype`, on the Linux worker and its runtime lock, with A3-003's
evolution prompt and the frozen V. Counted as stage 2 counted it (the winner reaches the designated
metric's target through a debug child), B repaired 6/6 and A 0/6, as in the stage 1 A/B; all six B
runs were also ACCEPTED, and each used one debug child (B's cap is two per run, `policy_v1`). B spent
US$0.2131 and 59.6 worker-minutes, A nothing and 10.5. Two fixtures and three seeds support no
significance claim, and every acceptance is agent-calibrated (DEC-25); `memo.md` has the detail.

## Held-out pilot (WS8)

The operator opted in to the full held-out schedule on 2026-10-15 (DEC-24); stage 3 runs it as
S3-B42 in the carry-over window and on W0 to W4 nights (`docs/stage3/00_stage2_reconciliation.md`
section 4). `scenelab benchmark` executes `benchmarks/heldout_v1.jsonl` only when three records hold
(`src/scenelab/eval/heldout.py`):

1. **The opt-in.** `config/pilot_v1.json` records DEC-24 for the committed lock: it names
   `benchmarks/heldout_v1.lock.json` by the sha256 of its bytes, the six conditions, the three seeds,
   the evaluation seed and the per-run cap (US$10, the policy ceiling). A re-frozen lock is a new
   preregistration and needs a new opt-in.
2. **The lock still matches the repository.** `scripts/freeze_heldout.py --check` must pass, so a run
   cannot start once a prompt, the policy, the model lock, the runtime lock, a prompt template or V has
   changed. The command checks it at the start of every invocation, so every chunk of a campaign
   checks it again.
3. **The admission.** `scripts/admit_pilot.py` applies the preregistered rule (the section above) to
   the given engineering ledgers and to the worker hours a booking file offers (its intervals less its
   exclusions), and writes a record that admits the full 180-run schedule, the frozen 90-run fallback or
   nothing. It refuses a held-out ledger, so it is fixed before any held-out outcome exists, and it
   never overwrites a record. `--pilot-admission` passes the record to the run.

The run must also name all six conditions, the three preregistered seeds, `--search` (conditions E
and F include targeted search, plan section 6) and a `--budget-usd` no higher than the opt-in's. It
refuses `--cases`: the admission chooses the prompts. The opt-in, lock and admission hashes, the
decision, the cap and the step limit join the ledger header, so a resume under another admission or
cap is refused like any other changed input. Because the fallback is the first five prompts and the
schedule runs in suite order, the full schedule's first 90 slots are the fallback's 90. The search
agent's cache is cleared before every held-out run (plan section 6 clears caches between matched
blocks), and the header records that policy (`search_cache: cleared_per_run`), so whether an E or F
run finds a warm cache never depends on the chunk it ran in.

A held-out prompt goes through the front door, as `scenelab run` does: the live goal compiler reads
the prompt and the planner proposes the initial scenes (three for D to F), then execution, critics,
exploration and the three-seed replay follow, with the same 24-step limit. Nothing is injected. The
ledger row keeps the usual result columns (a held-out prompt has no seeded defect: `defect_id` and
`defect_class` are `none`, nothing counts as repaired, and `after_value` is the winner's measured
pipe length against the 20 m target) and, under `detail`, the run's full report: whether the goal
compiler fell back, where each initial scene came from, rankings, decision tasks, visual-gate
verdicts and the winner's metrics, and every targeted search with its cited sources' retrieval
times and content hashes, for the analysis (S3-B43). The pilot's evidence store is kept on
disk (`<out>/store`), so an accepted run can be exported with `scenelab export-bundle` and published.

```bash
# (c) admission, once, before any held-out outcome
uv run --frozen python scripts/admit_pilot.py --ledger artifacts/engineering-v1-df-r2/ledger.jsonl --booking <booking.json> --out <admission.json>
# (d) the admitted schedule, in resumable chunks (each exits 1 until the schedule is complete)
uv run --frozen --env-file .env scenelab benchmark --suite benchmarks/heldout_v1.jsonl --conditions A,B,C,D,E,F --replicates 3 --executor unity --live --search --budget-usd 10.0 --pilot-admission <admission.json> --max-runs 4 --out <pilot raw directory>
```

Every pilot result is judged by the frozen agent-calibrated V and reported as agent-calibrated
(DEC-25). Failures, budget stops and every started run stay in the denominators, and nothing is tuned
from outcomes.

**The analysis (S3-B43).** `src/scenelab/eval/pilot_report.py` holds `analyze_pilot` and the report
export, written before any held-out outcome was read and tested on synthetic ledgers only
(`tests/eval/test_pilot_report.py`). The plan comes from the lock and the admission record, the report
from the raw ledger alone: coverage (every admitted slot has a result or an explicit `NOT_RUN` row;
complete blocks for the admitted schedule and for the five-prompt fallback), acceptance over started
and over admitted runs with every status kept, first-pass hard success per run and per initial
candidate, target adherence (the winner's pipe length within the EditMode test's 0.05 m of 20 m), the
winner's score Q for accepted and not-accepted runs apart, compute totals and efficiency, interaction
behaviour from each run's recorded report, and the successive B-A to F-E differences over matched
prompt and seed blocks with unmatched blocks counted. `scripts/pilot_report.py --check` renders
every exported file again from the ledger and fails on any difference. The report is descriptive and
labelled agent-calibrated; it makes no significance claim.

```bash
uv run --frozen python scripts/pilot_report.py --ledger <pilot raw>/ledger.jsonl --admission artifacts/pilot-v1/admission.json --out artifacts/pilot-v1/report [--check]
```

## State and what remains

Verified offline, on this Windows host: the flags, the schedule counts, the resumable ledger, the
metrics and the report round trip, the admission rule, and a real-pipeline A/B slice against
disposable PostgreSQL with the simulated executor (`tests/eval/test_conditions.py`).
`artifacts/engineering-v1-offline/` is the full 24-slot offline run; its report is marked
`simulated=true` and is **not** evidence about a real A/B difference.

## Real engineering A/B (2026-10-06/07)

`artifacts/engineering-v1/` is the real run: conditions A and B, 24 slots, live DeepSeek V4 Flash and
real Unity jobs on the RTX 3060 through the fenced job path. All 24 slots are recorded, with no
errors and no budget stops. Condition A (feedback withheld) kept six first-pass hard successes, made
no children, spent US$0.170 and 86.7 worker-minutes; condition B repaired all six hard-failing
defect runs through debug children (geometry deltas +2.0 m and motion deltas +3.0 to +4.0 m),
spending US$0.397 and 170.7 worker-minutes. The paired difference over 12 matched blocks is +US$0.019
and +419.9 worker-seconds, with a zero accepted-delta: **neither condition accepted anything**,
because the frozen V predicate is uncalibrated and blocks every acceptance (T11). The report is
descriptive only; four fixtures and three seeds support no significance or generalisation claim.

**How to read "repaired" (audit, 2026-10-07; every number recomputed independently from the 24 ledger
rows).** The report's `Repaired` column and repair efficacy read **0/9 for both conditions**, because
`eval/mvp.py` counts a run as repaired only when it was also ACCEPTED, and nothing can be accepted
while V is uncalibrated. The sentence above is about the designated hard-gate metric: in B's six
geometry and motion runs the winner reached its target after one debug child (`pipe_length_m` 18.0 to
20.0 m; `robot_max_z_m` 18.0 to 21.0, 18.0 to 21.0 and 18.0 to 22.0 m against 20.5), in A's six it never
did. A stops after its first failing job (one job, no critic call, no child, no replay, US$0), which is
why its cost is lower; the cost and time deltas compare two strategies, not equal work. The lighting
defect passes every hard gate, so neither A nor B has a trigger to repair it (that needs the vision
critic, condition C and above). The formal efficacy column becomes informative only once V is frozen.

## Real D/F engineering run (partial, 2026-10-07)

`artifacts/engineering-v1-df/` is a second real run of the same suite (hash `38844c79...`) for
conditions D and F, three seeds, live models and real Unity jobs. At that revision the benchmark had
no search port; its reference goal also raises no clarification question, so neither condition
retrieved anything. It recorded **7 of 24 slots** between 05:09 and 07:42 local and
no ledger or log says why it stopped; the next recorded work is the E-condition search run
(`artifacts/run-r3-E-search/`, started at about 08:00), which needs the same single Unity seat. Recorded: six
clean-reference slots (three D, three F) and one geometry slot (F, seed 11). All seven ended FAILED
(V is uncalibrated) with nothing accepted; D cost US$0.217 and 0.92 worker-hours over three slots and F
US$0.691 and 1.29 worker-hours over four (US$0.908 and 2.2 worker-hours in all). One F slot (run
`bf01108f`, `benchmark.err.log`) logged two `MODEL_SCHEMA_INVALID` replies from the vision critic and
carries `vision-unavailable` steps. This is **not a comparison**: block 3 holds only its F half and no
defect slot has a D partner. It is a closed stage 1 record (DEC-16): its frozen header pins the
Windows runtime lock, so it is never resumed, and the comparison runs from its first slot as
`engineering-v1-df-r2` on the Linux worker with A3-003's evolution prompt. At this run's averages (0.32
worker-hours and US$0.13 per slot, defect cases cost more) the 24 slots need roughly 8 to 10
worker-hours and US$3 to 4.

Open:

1. ~~freezing `heldout_v1.jsonl` with the rubric, model, runtime and policy hashes~~ (done 2026-10-14,
   A3-008: `benchmarks/heldout_v1.lock.json`);
2. ~~the 24-slot `engineering-v1-df-r2` D/F run~~ (done 2026-10-14: the next section);
3. the blinded human soft-quality rating on a balanced subset (moved to stage 3, WS12, at the stage 2
   close: it needs human raters).

## Real D/F engineering comparison (2026-10-14)

`artifacts/engineering-v1-df-r2/` is the comparison DEC-16 asked for.

- **What ran:** the same suite (hash `38844c79...`), conditions D and F, three seeds, live DeepSeek V4
  Flash and real Unity jobs on the Linux worker, with A3-003's evolution prompt, judged by the frozen V.
- **Search:** F ran without it (`--search` was off, as the roadmap planned), so it differs from D by its
  ensemble and meta-review.
- **When:** all 24 slots ran from 06:07 to 14:27 UTC on 2026-10-14, with no errors and no budget stops.
- **Evidence:** every run is real and has `v_calibrated=true`.

| Condition | Accepted | Repaired | USD | Worker-hours |
|---|---|---|---|---|
| D | 11/12 | 8/9 | 1.174 | 2.52 |
| F | 10/12 | 7/9 | 1.893 | 2.45 |

The clean reference and the geometry defect were accepted in all twelve of their runs. Lighting was
accepted three times under D and twice under F, and motion twice under each. Three runs were not
accepted:

- **F, lighting, seed 22** (`bf9c815c`): the frozen V failed on all three replays.
- **F, motion, seed 11** (`eb73e75d`): the seed-22 replay failed PlayMode `ReachesGoalWithin30s`. T09's
  condition-B run showed the same fragility of the motion repair under that seed's perturbation.
- **D, motion, seed 11** (`d1ce847f`): a replay's build failed inside Unity's build backend ("Internal
  build system error", "Backend did not emit BuildFinishedMessage"), and the log holds no C# compiler
  error. The executor records any failed build stage as `UNITY_COMPILE_ERROR`, so this infrastructure
  fault reads as a compile error, and nothing retries it. It is not an outcome of the scene.

Two evolution replies exceeded the 1,000-character limit of `reason` after one repair
(`MODEL_SCHEMA_INVALID`): D, lighting, seed 22 and F, lighting, seed 33. Each run lost that exploration
step and was still accepted.

**Reading it.**

- **No paired table:** the report pairs only successive conditions (A-B to E-F), so it has none for D
  and F.
- **The matched blocks:** over the twelve case and seed blocks, F minus D is:
  - one acceptance fewer (the lighting block on seed 22);
  - US$0.72 more, which is F's ensemble and meta-review calls;
  - 231 worker-seconds less.
- **What it supports:** twelve runs per condition on four fixtures support no claim that either condition
  is better, since the only difference in acceptances is one lighting run. This is the engineering check
  that DEC-16 asked for, not an A to F result.
