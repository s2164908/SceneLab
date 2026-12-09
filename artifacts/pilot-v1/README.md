# pilot-v1: the held-out A-F pilot (S3-B42, WS8)

The carry-over lane did this work (S3-B42 (c)). It is an AI agent lane working for the operator under DEC-30. Every pilot result will be judged by the frozen agent-calibrated V (`visual-gate-v1`) and reported as agent-calibrated (DEC-25).

## The pilot tag (S3-B42 (b))

- **Tag:** annotated `pilot-v1`, at `909c28f`, the merge of pull request #20 (the opt-in run path).
- **Cut and pushed:** 2026-10-15, by the manager session. No stage 3 change to a pinned input of `benchmarks/heldout_v1.lock.json` had reached `main` by then.
- **Check at the tag:** `scripts/freeze_heldout.py --check` passes.
- **Hashes:**
  - opt-in `config/pilot_v1.json`: `d5c4d16c...`
  - lock `benchmarks/heldout_v1.lock.json`: `79453ae2...`
  - runtime lock `config/runtime.lock.json`: `1f2985d0...`
- **Where the runs come from:** every pilot run comes from a detached checkout of this tag, outside any removable worktree. The tag never moves. A fix to the pilot path would need a new commit on `main` and a new tag `pilot-v1.1`, with the reason recorded here.

## Admission (S3-B42 (c)), fixed 2026-10-15 19:04 AEDT, before any held-out outcome

**The command.** It ran from the `pilot-v1` checkout:

```bash
uv run --frozen python scripts/admit_pilot.py \
  --ledger artifacts/engineering-v1-df-r2/ledger.jsonl \
  --ledger artifacts/engineering-v1-ab-dec9-r1/ledger.jsonl \
  --booking booking.json --out admission.json
```

**Decision: `full`, the 180-run schedule.** By the preregistered rule it needs 54.35 worker-hours: 180 runs × a p90 of 905.9 worker-seconds × 1.2. The booking offers 623.93 worker-hours. The model envelope is US$10 per run (US$1,800 for 180 runs, DEC-24).

### The inputs

**The engineering runs.** These are every engineering run measured on the Linux worker under the runtime lock the pilot runs on (`1f2985d0...`), with failures included:

- `engineering-v1-df-r2`: 24 runs.
- `engineering-v1-ab-dec9-r1`: the DEC-9 re-run, S3-B41, 12 runs. Its ledger reaches `main` with the S3-B41 pull request. Its sha256 is pinned in `admission.json`.

This set was fixed before the DEC-9 re-run finished. The Windows A/B (`engineering-v1/`) ran on another machine and another runtime lock, so it does not estimate this worker's demand.

**The booking (`booking.json`).** The worker hours come from `docs/stage3/00_stage2_reconciliation.md` section 4 and the W4 row of `07_work_plan_timeline_and_risks.md` section 5:

- The carry-over window, from the admission time to the end of the night of Sun 25 Oct (Mon 26 Oct 07:00).
- The W0 to W4 nights from 19:00 to 07:00, from Mon 26 Oct up to the last night, Thu 26 Nov.
- Less the G1b soak night. That is the night of Thu 12 Nov, because the plan's G1b is Fri 13 Nov. E1 may book another night, and the campaign then skips that one instead.
- No E2 capture night was booked when the admission ran.
- The pilot never runs from Mon 30 Nov.

### The decision does not depend on the input choice

Each variant below uses only the nights (372 worker-hours), with no window hours at all:

| Engineering runs used | Runs | p90 worker s | Demand for 180 (h) | Decision |
|---|---|---|---|---|
| Linux, the D/F re-run and the DEC-9 re-run (the record) | 36 | 905.9 | 54.4 | full |
| Linux, the D/F re-run only | 24 | 925.0 | 55.5 | full |
| Windows A/B only | 24 | 1,051.4 | 63.1 | full |
| Every engineering ledger | 60 | 925.0 | 55.5 | full |

The rule leaves no real choice, so the operator was not asked. Wall time is not part of the rule. For information, the p90 wall time gives 88.4 hours for 180 runs (1,472.6 s × 1.2 × 180), which also fits the booking.

## The runs (S3-B42 (d))

**How they run.** The systemd user unit `s3-co-pilot` runs the schedule in chunks of at most 4 runs. Each chunk takes the worker lock, and the unit appends start and end lines to the worker usage log. The chunk command is:

```bash
uv run --frozen --env-file .env scenelab benchmark --suite benchmarks/heldout_v1.jsonl \
  --conditions A,B,C,D,E,F --replicates 3 --executor unity --live --search --budget-usd 10.0 \
  --pilot-admission /data/scenelab-evidence/pilot-v1/admission.json --max-runs N \
  --out /data/scenelab-evidence/pilot-v1/raw
```

**Raw evidence.** The ledger, workspaces and store live on the worker's second disk, `/data` (DEC-34), and are not committed.

**Checks.** Before each chunk the unit checks:

- the runtime lock against the worker (RK21);
- the opt-in gate, which includes `freeze_heldout.py --check`.

The campaign records `freeze_heldout.py --check` at its start and at its end.

**When it pauses and asks.** The unit stops and asks the operator if:

- cumulative pilot spend reaches US$60;
- infrastructure failures repeat;
- the runtime lock stops matching the worker;
- the run path refuses a chunk.

**What is never done.**

- Failures, budget stops and every started run stay in the denominators.
- Nothing is tuned from outcomes.
- While the runs stream in, the lane reads only spend, error counts and the operational logs, never an outcome (S3-B43 is written blind).
