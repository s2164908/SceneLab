# RC1 prep (lane E, 30 Oct 2026): what is now a script run, and the memory freeze procedure

Everything below is Python only; none needs the worker. Dates are the plan's (they move with the manager's forward calendar; the owner/check mapping does not).

## (a) Per-metric τ: `scripts/stage31_tau.py` (DEC-69, DEC-96)

* `merge --report <stage31_determinism.py analyze --write report.json>…  --write tau.json` writes a `stage31-tau/v1` DOCUMENT (the flat per-metric map under `tau`, its `tau_sha256`, `source_job_of_largest`, `jobs`, `problems`, and `exclusions` only when a DEC-131 exclusion exists), from the S-DET reports of the final runtime. Every job must have its five completed launches, one perturbation draw and a tau; a metric several capabilities measure takes the largest tau (the lock holds one map), with the source job of every value recorded. `scripts/stage31_lock.py --tau` takes the document: it freezes only the `tau` map, checks `tau_sha256` against it, and refuses a document with `problems` or a value that is not finite and non-negative (a flat map still works). The lock does not pin `exclusions`; E's `sdet.json` and `tau.json` are committed as RC1 artifacts. Run on the existing r1 report: 693 metrics, sha `66aa98f9…`, no problems (r1 is the pre-fix runtime, so its values are a rehearsal of the mechanism, not the RC1 values).
* `check --out <S-DET dir> --tau tau.json` is the DEC-96 acceptance on the retained launches: every pair of the five fresh launches differs by at most tau on every scalar they share, and the verifier recomputes the same pass/fail and outcome on every launch (plan §10: verdict invariance). Run on the r1 launches with the r1 tau: 9 of 9 jobs pass (0 pair failures, 0 verdict flips); by construction tau = 2 × spread, so the informative result is the verdict invariance across the 45 launches.
* Exact replay within a launch stays the gate's own clean-replay check.
* At RC1: re-run S-DET on the final runtime (45 launches, ~2 h of worker), `analyze`, `merge`, `check`, `stage31_lock.py --tau tau.json`.

## (b) Threshold scripts

| Threshold | Script | State |
|---|---|---|
| DEC-82 per-class θ_P | `scripts/stage31_contact_calibration.py <bundles> --lock-table table.json` (new) writes `table.json`, the data for `THRESHOLDS["unintended_contact_class_theta_ns"]` (E copies the map into `THRESHOLDS` in `src/scenelab/stage31/lock.py` as an RC1 data edit and regenerates the lock; nothing reads the file by itself), and lists noise-set classes with fewer than 20 rows | On r2 (n = 20): `humanoid/foot->ground` 4.7, `jackal/wheel->ground` 1.3, head, pelvis and chassis at the floor 0.02; no problems. The RC1 table comes from calibration r3 (int 129), same command. Detection power (class D) stays open |
| DEC-76 per-step horizontal momentum limit | `scripts/stage31_momentum_tolerance.py <bundle dirs> --write report.json` | Runs on the six counted caps 5/6 bundles of int 121: ε_h = 0.856 N·s (largest honest horizontal excess 0.428; the lock holds 0.60) and cumulative 274.6 N·s (lock 400). With the friction-cone proxy the smallest undeclared horizontal force caught is 940 N per step or 275 N sustained over a second, so the horizontal audit is a gross-propulsion detector, as DEC-93 records. RC1 re-derives it on the larger jittered set |
| DEC-99 output caps | `scripts/stage31_derive_output_caps.py <roots> --out caps.json` already implements the rule (1.25 × largest reply, never below the 99.9th percentile, rounded up to 1,024; truncated roles flagged) | Re-run at RC1 on uncensored development calls |

## (c) Memory freeze procedure (dry-run on a copy, 30 Oct)

1. **Sources.** The draft ledger `/data/scenelab-stage31/memory/dev-memory-v2.jsonl` (23 records: Stage 2 outcomes and Stage 3 v2 repairs). Never freeze it in place: copy it, append to the copy.
2. **Stage 3.1 repairs.** `scenelab memory ingest --ledger <copy> --stage31-evaluation <dfail dir> --stage31-tasks benchmarks/stage31/D-fail.json --task-set d_fail --policy-sha256 … --root-sha256 …` (and the same with `D.json`, `--task-set development`). This option is new today: the Stage 3.1 adapter existed but had no CLI path. A repair is emitted only where a failed parent is followed by a passing child. The unit logs (`s31-e-dfail-r1`, `s31-e-dev-r1`) are the inputs.
3. **Audit.** `scenelab memory audit --ledger <copy>`: hash chain valid, only "not frozen" outstanding.
4. **Leakage (with RV).** `memory audit --ledger <copy> --sealed-fingerprints FP.json --sealed-texts T.json --rendered-memory R.txt` (RV supplies FP.json and T.json and runs it; E supplies the ledger and the rendered blocks). Dry run with dummy inputs passes a clean file and fails a planted equal task hash (30 Oct, `gate_dry_run_30oct.md`).
5. **Freeze.** `scenelab memory freeze --ledger <copy>` writes `<copy>.freeze.json` (ledger sha, last line sha, record count, freeze line sha). The copy becomes the ledger of record (move it to `/data/scenelab-stage31/memory/`, mode 0600).
6. **Operator.** The freeze manifest hash is what the operator signs.
7. **Lock.** `scripts/stage31_lock.py --memory-freeze <freeze.json> …` records `memory_freeze_sha256`; `--check` then drops "memory freeze (RC1)" from the pending list.
8. After the freeze the ledger is read-only for the whole gate; the MEV comparison uses it (`stage31 mev --memory-ledger`).

## (d) `verify-stage31 --require-complete` from a clean clone of int (gate step 10)

A fresh `git clone` of the repository at `origin/int/stage31` (int 146, `bff4aab0`), `uv sync --frozen`, no untracked files:

* `scripts/stage31_lock.py --check` passes (ok, no problems).
* `verify-stage31 --out <empty> --require-complete --write` runs without any local state. On 30 Oct it refused to write, for the nine strictness switches and the (then) pending envelope; with every switch strict (31 Oct, int 184) it WRITES a record with `complete: false` and `signed: false`, so a dry run needs a throwaway `--write` path (the file is write-once). It fails, for the expected reasons only: 0 of 81 official records and the checks that follow from them, `model_lock` (no ledger header or call log), the missing ledger/comparison/adversarial/clean-replay inputs, and the `freeze` pending list.
* The freeze pending list on int 146 is down to: `runtime.v3.lock.json` (RC0), the sealed O1/O2/R1/R2 hashes, per-metric τ (RC1), the DEC-61 stabiliser bound (K2/RC1) and the memory freeze (RC1). `a_cal` and the watchdog are satisfied since int 132/145.
* Nothing else fails: no missing file, import or lock mismatch appears from the clean checkout. The first real clean-clone run needs the official raw directory and the four report files.
