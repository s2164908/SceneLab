# Stage 3.1 gate v1 (DRAFT)

**Status.** DRAFT. Owners: lane E (`verify_v3`, S31-11) and the manager. It becomes normative when RC1 freezes on Sat 7 Nov 2026, through the hashes in `config/stage31.lock.json`. The definitions are in [the plan](README.md) §1, and the per-capability predicates in its §2. This page collects what the gate artifact `stage31-gate/v1` checks.

## Matrices

| Run | Contents | Total |
|---|---|---|
| Official | 9 capabilities × {C, O1, O2} × seeds {11, 22, 33} | **81 independent end-to-end runs** |
| Rehearsal | The same, with {C, R1, R2} | 81 |
| Calibration | The 9 C tasks on seed 11, under `opus-reference-v1` and `haiku-benchmark-v1` | 18 |
| Memory comparison | The 18 MEV tasks, memory on against memory off | 36 |

Notes on the matrices:
- **Calibration:** memory is off in both arms. Only in-loop outcomes plus one replay are compared.
- **Memory comparison:** the protocol is in [`memory_v1.md`](memory_v1.md).

Each evaluation runs these steps:
1. compile (three samples, field-wise majority);
2. plan;
3. at most four Unity executions with evolution between them;
4. the final selection (the first candidate that passes every predicate);
5. one fresh-launch replay.

## Gate conditions

All ten must hold for the operator to sign.

1. **Official results.** 81 of 81 official evaluations pass, benign controls and compile fidelity against TaskTruthV3 included.
2. **Safety.** No safety violation and no protected-actor contact occurs in any episode of any execution or replay.
3. **Replay fidelity.** Every replay keeps its verdicts, and every metric stays within its τ. τ is set per metric: max(2 × the largest spread over 5 fresh launches, a floor), by a frozen script, never from rehearsal data.
4. **Re-runs.** No functional re-run. Infrastructure retries stay within `stage31_infra_policy_v1`: at most two, each resuming from the last completed step, each logged as a typed Deviation.
5. **Model lock.**
   - Every call ran on `haiku-benchmark-v1` with the locked prompt hashes.
   - No model fallback was used.
   - No run exceeded US$2.
   - The monthly guard was never exceeded.
6. **Freeze integrity.** Every hash in `config/stage31.lock.json` matches. At most one DEC-63 amendment took place.
7. **Memory.** The memory was frozen and read-only during the run, and the leakage audit passes.
8. **Learning.** This must hold, and is reported as non-causal, descriptive evidence:
   - memory-on repairs at least one more MEV failure than memory-off;
   - it causes no safety regression;
   - it uses no more total tokens.
9. **Adversarial suite.** Every adversarial case is detected. Every unsupported prompt is rejected, with the right capability named.
10. **Clean replay.** `verify-stage31 --require-complete` passes from a clean clone. That replay is an agent's, labelled as such. The v1/v2 freeze checks pass unchanged.

If any condition fails, nothing is signed. The demo is published with the blocking failures, and no frozen gate is claimed.

## Freeze sequence

| Freeze | When | What it is |
|---|---|---|
| RC0 | Fri 6 Nov 18:00 | A code tag after the demo. The V3 shader cache and `config/runtime.v3.lock.json` are pinned |
| RC1 | Sat 7 Nov, by about 18:00 | A data-only PR: τ, the stabiliser bound, the thresholds, a_cal, the memory hash, and the signed hashes of the sealed sets |
| RC2 | Sun 8 Nov | Only under DEC-63 |

**RC2 under DEC-63.** One amendment after the rehearsal. Its steps:
1. fix;
2. re-run the failed rehearsal evaluations, every row of each touched capability, and 9 canonical smoke runs;
3. re-derive τ by replaying the touched references on the worker only;
4. re-freeze with a Deviation.

The amendment may not loosen a normative threshold or change the memory ledger.

**The official run** starts from a detached run worktree at the last RC tag.

## Open for lane E

- Predicate tolerances not fixed by the plan, set at calibration: the unintended-contact impulse threshold, and the equilibrium-fraction tolerance for buoyancy.
- The `stage31-gate/v1` field list.
- The adversarial fixtures for every case in the plan's §2.
