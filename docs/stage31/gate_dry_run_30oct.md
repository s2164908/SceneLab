# `verify-stage31 --require-complete` dry run (lane E, 30 Oct 2026)

Command: `scenelab verify-stage31 --out <empty raw dir> --require-complete` on the current tree (int 129, df1f2f9b), with the lock as committed. It exits 1 (`complete: false`); the point is the list of what the gate artifact still lacks. Nothing is fabricated: absent inputs show as failed or `error: no --… supplied`.

| Check | State | What is missing |
|---|---|---|
| `official_results` | FAIL: 0 of 81 cells | the 81 official run records (C/O1/O2 × 9 capabilities × seeds 11, 22, 33) in the benchmark raw directory |
| `safety`, `compile_fidelity`, `benign_controls`, `evidence_replay` | FAIL: 0 episodes | follow from the official records (they read their executions) |
| `replay_fidelity` | FAIL | passed runs with a selected candidate and a clean fresh-launch replay: none yet |
| `retries` | pass | (no retries recorded; the frozen policy is loaded) |
| `model_lock` | FAIL | `prompt_hashes_match_lock` false only because there is no ledger header; the official run's `ledger.jsonl` header must carry `prompt_hashes` equal to `config/stage31.model.lock.json`; 0 recorded calls (the call log arrives with the run). All-Haiku and the US$2 per-run cap pass |
| `monthly_guard` | pass | cycle total US$13.58 of the US$100 cap (17 Oct cycle) |
| `watchdog` | FAIL (`provisional`) | `job_timeout_s` is null: the watchdog is derived and frozen at K2 (`scripts/stage31_derive_watchdog.py`, p99.9 × 1.5) |
| `freeze` | FAIL (`draft_k0`, no problems) | pending: `runtime.v3.lock.json` (RC0), sealed rehearsal and official hashes O1, O2, R1, R2, per-metric τ (RC1), DEC-61 stabiliser bound (K2/RC1), per-actor 5th-percentile deceleration `a_cal` for `jackal_arm_v1` (K2), memory freeze (RC1) |
| `memory` | FAIL | `--memory-ledger`: a frozen, audited ledger (freeze at RC1) |
| `learning` | FAIL | `--memory-comparison`: the MEV comparison summary (36 runs, memory on vs off) |
| `adversarial` | FAIL | `--adversarial-report` (`scripts/stage31_adversarial_report.py`) |
| `clean_replay` | FAIL | `--clean-replay-report`: the clean-clone replay rehearsal |
| `perturbation` | pass, 0 receipts | per-episode perturbation receipts arrive with the official records |

Inputs the real run has to supply, in order of their dates: K2 (Thu 5 Nov): watchdog, `a_cal`, stabiliser bound, MEV-dev trial; RC0: `runtime.v3.lock.json`; RC1 (Sat 7 Nov): τ, thresholds (including the DEC-82 per-class θ_P table), memory ledger freeze and audit, sealed hashes; gate week: the 81 official rows, the MEV comparison, the adversarial report, the clean-replay report.

## Refreshed on d65f630c (H4 in): what refuses, by whom, and when it can be satisfied

`verify-stage31 --require-complete --write` now stops before writing, and reports `error: gate record not written: …` with exactly these ten reasons (all nine switches are lenient or pending, plus the Jackal envelope), which is the intended refusal:

| Reason | Owner | Satisfiable |
|---|---|---|
| `ALLOW_PENDING_ENVELOPES` lenient, `envelope pending: jackal_arm_v1` | D (S-JACKAL: the Jackal's measured stopping envelope; a_cal, t_lat), then the lock flip | K2 Thu 5 Nov for the envelope; the flip is data-only at RC1 |
| `REQUIRE_RUNTIME_PHYSICS_SETTINGS` | D (runtime writes the receipts; grasp read-back landed on int 123), E flips | RC0 Fri 6 Nov 18:00 |
| `REQUIRE_GRASP_SEPARATION` | C (gate rows; cap 2/4 counted bundles pass at 2 mm), E flips | RC0 Fri 6 |
| `REQUIRE_JOINT_TORQUE_LOG`, `REQUIRE_PREROLL_IMPACT_METRIC`, `REQUIRE_LIBRARY_CACHE_RECORD` | A (summary cache fields), B (torque log), E flips | RC0 Fri 6: bundles counted before int 48 lack them, so a re-count on the final runtime comes first |
| `REQUIRE_PART_MATERIALS`, `REQUIRE_COVERAGE` | E (obligation coverage of every pinned number; D for part materials of the scenes) | RC1 Sat 7, after the last scene/truth change |
| `REQUIRE_CALIBRATED_UNINTENDED_CONTACT` | E (θ_P table from calibration r3 at n = 20, DEC-82), manager approves | RC1 Sat 7; detection power (class D) stays an open limit |

The checks the official run itself produces cannot be satisfied before it: `official_results`, `safety`, `replay_fidelity`, `compile_fidelity`, `benign_controls`, `evidence_replay`, `perturbation` (needs the per-episode draw receipts) and `model_lock` (needs the ledger header with prompt hashes and the call log). Owner A; rehearsal Sat 7 19:00 → Sun 8, official run from Sun 8 21:00 (Mon 9 morning), `--require-complete` from a clean clone Tue 10.

| Other open check | Owner | Satisfiable |
|---|---|---|
| `watchdog` provisional (`job_timeout_s` null) | C derives (`scripts/stage31_derive_watchdog.py`, p99.9 × 1.5) | K2 Thu 5; also unblocks any live `stage31 mev`/benchmark run |
| `freeze`: `runtime.v3.lock.json` | manager/D | RC0 Fri 6 |
| `freeze`: sealed O1, O2, R1, R2 hashes | RV; the operator signed the index (DEC-97, 30 Oct) | the pending line clears when the lock records them (manager) |
| `freeze`: per-metric τ | E (S-DET report, DEC-96 acceptance) | RC1 Sat 7 |
| `freeze`: DEC-61 stabiliser bound | B | K2 Thu 5 / RC1 |
| `freeze`: a_cal jackal_arm_v1 | D | K2 Thu 5 |
| `freeze`: memory freeze | E | RC1 Sat 7, after the leakage audit |
| `freeze`: `thresholds: committed value differs` | manager repin | clears at int 135 (new keys: `water_physics`, `strictness`, the unintended-contact keys) |
| `memory`, `learning` | E | ledger freeze RC1; MEV comparison Mon 9 |
| `adversarial` | E (`scripts/stage31_adversarial_report.py`; 10 route and water cases added 30 Oct) | runnable now as a rehearsal; final on Tue 10 |
| `clean_replay` | E | clean-clone rehearsal Sat 7 night / Tue 10 |

## MEV-dev trial: what it needs (K2 item)

Documentation difference: README line 327 says MEV-dev has 6 tasks; the task set and `memory_v1.md` have 18 (two per capability). The 18 are run (manager, 30 Oct); the README's intent, trying the protocol before the final 18 MEV tasks, holds.

`scenelab stage31 mev --validate-only` on this tree passes with a frozen ledger copy (18 tasks, 23 records, threshold 0.45) and a live start refuses for exactly two things:
1. **The ledger must be frozen and clean.** The draft ledger `/data/scenelab-stage31/memory/dev-memory-v2.jsonl` (23 Stage 2 and Stage 3 v2 records) must not be frozen before RC1 (freezing is once). The trial therefore runs on a **frozen copy** (`memory freeze --ledger <copy>` writes the freeze next to the copy; audit valid). It should be enlarged with the D-fail and D repairs the memory-source runs produce (unit `s31-e-dfail-r1` running; the 54 D evaluations wait for DEC-98's parser heal, int 133).
2. **The watchdog must be derived** (`the Stage 3.1 watchdog is not frozen; derive load_s and job_timeout_s at K2`): owner C, K2 Thu 5.

Also needed and in place: `haiku-benchmark-v1` is operator-verified in the model lock; the spend guard is shared (US$86.4 left of the cycle on 29 Oct; the trial ≈ US$3). Not needed from anyone else: the 600-token block is rendered by retrieval from the ledger.

## Leakage-audit prep (Sat 7)

`scenelab memory audit --ledger L --sealed-fingerprints FP.json --sealed-texts T.json --rendered-memory R.txt` was run end to end on the frozen trial copy with dummy sealed inputs: a clean fingerprint file passes; a fingerprint equal to a ledger record's task hash is reported with its set name and fails; the rendered-block surface audit against the public C, MEV-dev and MEV prompts passes. The sealed side belongs to RV: RV supplies `FP.json` (rows `set_name`, `task_sha256`, `layout_sha256`, `feature_vector`) and the sealed prompt texts `T.json`, and runs the command (E never reads the sealed sets). Open for Sat 7: the final ledger (after the D/D-fail runs), the rendered blocks for the MEV tasks (one per retrieval), and RV's two files.
