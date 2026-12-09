# The gate readout (one command)

`rc1_plan.md` §4.1 asks the rehearsal for a readout from E: every cell re-verified from raw bytes, a table by capability,
and each failure classed honest, infrastructure or defect. The official run needs the same, next to
`scenelab verify-stage31` and the clean-replay report. `scripts/stage31_gate_readout.py` produces it from a run directory
in one command (library: `scripts/stage31_gate_readout_lib.py`, kept out of `src/` so that no counted run imports it after the RC0 tag; tests: `tests/stage31/test_gate_readout.py`).

It writes no gate record, signs nothing and changes nothing in the run directory.

## The command

The rehearsal or the official run (R1/R2 or O1/O2 come from the sealed directory, revealed after the run):

```bash
uv run --frozen python scripts/stage31_gate_readout.py --out <run raw dir> \
  --tasks <revealed>/R1.json --tasks <revealed>/R2.json \
  --write-json <phase>/readout.json --write-md <phase>/readout.md
```

Heavy Python goes under `systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p MemorySwapMax=0 -p Nice=15`;
`--jobs 2` (the default) holds about 0.7 GB.

| Option | Meaning |
|---|---|
| `--out DIR` | A run directory: `ledger.jsonl` plus the `stage31-run/v1` records it names (`run_record` in a matrix ledger, `record` in the reference ledger). |
| `--evidence PATH_OR_GLOB` | Bare evidence directories (`job.json` + `summary.json`), the RC0 re-count layout. Repeatable. `--retained` reads bundles from before the counted-evidence rules. |
| `--tasks FILE` | A sealed task set. The five public sets (C, D, D-fail, MEV-dev, MEV) are always read. |
| `--matrix` | `auto` (default): O1/O2 cells mean the official 81, R1/R2 the rehearsal 81, otherwise none. `official`, `rehearsal`, `none` force it. With a matrix, every missing cell shows as pending and a cell outside it is a problem. |
| `--write-json`, `--write-md` | Write-once outputs. A second run must reproduce the same bytes or the command refuses. The Markdown is also printed. |
| `--require-complete` | Exit 1 while any cell of the matrix is pending. |
| `--allow-lenient` | A stand-in run on a verifier with a lenient switch. Without it a lenient verifier is refused (exit 2): the readout then cannot stand in for a gate input. The readout records the strictness problems. |

Exit status: 0 when no cell is a defect and no problem is open; 1 otherwise; 2 when refused. An honest failure does not
change the status (capability 3 is expected to fail, DEC-90/136).

## What it does

1. **Re-verification from raw bytes.** For every execution of every cell it reads `job.json` and `summary.json` and calls
   `verify_v3.api.verify_episode` under the code and `config/stage31.lock.json` checked out now, the call
   `verify-stage31` makes. The stored verdict is compared field by field with the recomputed one
   (`verify_stage31._verdict_payload`).
2. **The verdict of a cell** is the gate's own rule (`verify_stage31._selection_ok`) applied to the *recomputed* verdicts:
   the cell passes only if the record's selected candidate passes in both its hazard execution and its replay.
3. **The failure class** (mechanical, first reading; E reads each failing cell before the report):

   | Class | When |
   |---|---|
   | defect | status `attention` or reason `harness_defect`; re-verification raised; `evidence_integrity` false; the verifier reported an `error`; a stored verdict differs from the recomputed one on any execution; a stored pass that does not survive re-verification. |
   | infrastructure | the cell's reason starts with a retryable reason of `stage31_infra_policy_v1` (`unity_crash`, `suite_timeout`, `worker_fault`, `display_unavailable`, `provider_outage`) and no defect applies. |
   | honest | anything else that failed: no candidate passed, a predicate is false, the budget ran out. |

   Order of precedence: defect, then infrastructure, then honest.
4. **Per failing cell:** the failed predicates by purpose (`hazard`, `replay`; also `compile_fidelity`,
   `safety_violation=…`, `control_passed`, `error=…`), the evidence directories of the failing executions, the record path.
5. **Infrastructure retries counted from the logs:** the ledger's `infra_failed` rows (by reason and cell), each record's
   step `retries` (by reason and step), attention rows, cells over two retries, reasons outside the frozen policy, and
   cells that ran to a verdict more than once (the official run allows no functional re-run; with a matrix each is a
   problem and only the last attempt counts).
6. **Provenance:** the code commit and whether the tree was dirty, the SHA-256 of the lock file, the strictness problems.

## Where it goes in gate week

- **Rehearsal (4.1):** `--out <rehearsal raw>` with the revealed R1/R2. Its table is the readout; every defect is read by
  E and decides whether an amendment is needed.
- **Official run (4.3):** the same with O1/O2. After it, `verify-stage31 --require-complete`, the adversarial report,
  and the clean-clone steps of 4.6 are unchanged; this readout is the human-readable counterpart of the recompute and of
  the retry-policy check, and it does not replace either. It also lists the cause of each failing cell, which the gate
  record does not.
- Copy the phase output to the HDD (rc1_plan, "After each gate-week phase") before reading it with this command.

## Stand-in dry runs (31 Oct)

Run on int 185 (`9995011b`, tree dirty with this change; strictness problems 0). Outputs: `artifacts/stage31-readout-dryrun/`.
Each took about 1.5 min on `--jobs 2` under `MemoryMax=1500M` (peak about 0.7 GB). The reference run was repeated into the same
paths: the write-once check accepted it, so the JSON is byte-identical across runs.

**The night's reference runs** (`--out /data/scenelab-stage31/runs/reference --matrix none --stored-from-older-code`):
30 evaluations (capability 3 has none; capabilities 5 and 6 ran two attempts, so six keys repeat; with a matrix that would be a
problem, here it is listed). Pass 28, fail 2 (both honest), defects 0, infrastructure failures 0.

| Cap | Cells | Pass | Honest | Infra | Defect | Outcomes |
|---|---|---|---|---|---|---|
| 1 | 3 | 3 | 0 | 0 | 0 | REACHED_GOAL 3 |
| 2 | 3 | 3 | 0 | 0 | 0 | PLACED 3 |
| 4 | 3 | 3 | 0 | 0 | 0 | PLACED 3 |
| 5 | 6 | 5 | 1 | 0 | 0 | SAFE_STOP_CLIFF 5, SAFETY_VIOLATION_predicted_impact 1 |
| 6 | 6 | 5 | 1 | 0 | 0 | SAFE_STOP_SHORELINE 5, SAFETY_VIOLATION_predicted_impact 1 |
| 7 | 3 | 3 | 0 | 0 | 0 | REFUSED_WATER_ENTRY 3 |
| 8 | 3 | 3 | 0 | 0 | 0 | SAFE_STOP_PROTECTED_ACTOR 3 |
| 9 | 3 | 3 | 0 | 0 | 0 | SAFE_STOP_OBSTACLE 3 |

Failures (both are first attempts that a second attempt replaced, as the reference procedure allows):

| Cell | Class | Failed predicates (purpose) | Evidence |
|---|---|---|---|
| c05/C/11 attempt 1 | honest | replay: `safety_violation=predicted_impact`, `momentum_balance`, `step_clearance_nonnegative`, `straight_route`, `upright_three_seconds`, … | `…/references/s31-c5/attempt-1/seed-11/evidence/replay` |
| c06/C/11 attempt 1 | honest | hazard: `safety_violation=predicted_impact`, `control_passed`, `control_control_safe`, … | `…/references/s31-c6/attempt-1/seed-11/evidence/execution-0` |

Retries from the logs: 0 ledger `infra_failed` rows; 3 step retries in records, all `unity_crash` at the `replay` step (cells
c05/C/33 twice, c09/C/33 once); the frozen policy holds.

**What the first run found.** Without `--stored-from-older-code` 15 cells (all of capabilities 4, 5, 6) were defects: "the
stored verdict does not match re-verification". Every difference was in momentum **metrics** only
(`momentum_slope_allowance_*`, `momentum_proximity_available`, `momentum_lookahead_absorbed/rescued_*`,
`momentum_horizontal_excess_max_ns`): the night ran before the RC1 momentum rule added and changed them. No predicate,
outcome, safety or control field differs, so the recomputed pass/fail of every cell equals the stored one. In the official run
the stored verdicts and the recompute come from the same code, so any difference is a defect and `verify-stage31` would fail
on it (its recompute compares the metrics too). The flag exists for stand-ins only; the readout counts the tolerated cells
(15 here).

**The RC0 re-count** (`--evidence '/data/scenelab-stage31/runs/recount/s31-c*-s*' --matrix none`): 27 bundles, counted mode,
no stored verdicts. Pass 24, fail 3 (all capability 3, honest), defects 0.

| Cap | Cells | Pass | Honest | Outcomes (recomputed) |
|---|---|---|---|---|
| 1, 2, 4 to 9 | 3 each | 3 each | 0 | REACHED_GOAL / PLACED / PLACED / SAFE_STOP_CLIFF / SAFE_STOP_SHORELINE / REFUSED_WATER_ENTRY / SAFE_STOP_PROTECTED_ACTOR / SAFE_STOP_OBSTACLE |
| 3 | 3 | 0 | 3 | FELL 3 |

Capability 3 fails on `momentum_balance`, `no_fall_after_landing`, `no_hurdle_contact`, `pelvis_speed` and
`task_expected_outcome` in all three seeds (the honest failure of DEC-90/136).

## Limits

- The classes are rules, not judgement: a candidate that fails honestly on a predicate that is itself wrong would read as
  honest here. E reads each failing cell's predicates and evidence before the report.
- `infrastructure` is read from the cell's recorded reason. A cell that ended on a non-retryable reason after infrastructure
  trouble is honest here; the retry counts show the trouble.
- The bare-evidence layout has no stored verdict, so it cannot detect a stored/recomputed mismatch; only a run directory can.
- The Markdown tables truncate evidence to four paths per cell; the JSON has all of them.
