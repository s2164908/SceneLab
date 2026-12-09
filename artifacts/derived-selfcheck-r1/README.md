# The threshold self-check extended to the derived arms' replays (r1, 25 Oct 2026)

Lane A (an AI agent), at the manager's request. Dev data, never reported. It is offline: no model and no Unity, since
re-verification reads the stored episodes.

**Why.** Table 1's derived rows (MA-1shot, B(k = 1)) read the verdicts in the derived records' stored replay reports.
Those verdicts feed DVC per seed and the static-dynamic gap. `recompute_derived` re-derives DVC from the reports and
checks their seeds, inputs and receipts, but cannot re-verify the verdicts themselves. Until now the threshold
self-check (`scripts/stage3_threshold_sensitivity.py`) re-verified only the run records' selected replays
(`artifacts/recompute-equality-r1/`).

**What changed.** Each derived arm's stored replays now pass the same self-check: they are re-verified from their own
job directory, without an override, and must reproduce the stored reports exactly; otherwise nothing is reported
(`eval_v2.threshold_sensitivity.self_check_derived`).

- The job directory is in the derived slot's own run directory, beside `derived_<arm>.json`:
  `candidates/<id>/replays_<arm>/`. It is not in the parent's run directory.
- A record with no replays of its own is counted apart. That covers nothing selected, or C1's arm keeping MA's
  selection.
- The derived arms get no variants.

```bash
uv run --frozen python scripts/stage3_threshold_sensitivity.py --records RAW \
  --task-set INPUTS/task_set.json --after-freeze --out artifacts/derived-selfcheck-r1/thresholds-smokeN.json
```

**Result on the three smokes:**

| Smoke | Run replays reproduced | Derived replays reproduced |
|---|---|---|
| 1 | 3 | 3 (MA-1shot) |
| 2 | 9 | 3 (B(k = 1)) |
| 3 | 6 | none (no derived arm) |

The runs' variant outcomes are identical to `artifacts/analysis-dryrun-r1/thresholds-smoke*.json`. Each file gains
`derived_self_check`.

**A first attempt looked in the parent's run directory.** There every derived replay re-verified as "not built", so
the self-check refused it. That was the script's mistake, not the data's.

`tests/eval_v2/test_threshold_sensitivity.py::test_the_self_check_reverifies_a_derived_arms_replays_and_catches_a_tampered_verdict`
re-verifies a recorded MA-1shot replay job. It shows that a derived record with one flipped stored verdict fails the
self-check, and that `run_variants` then reports nothing.
