# Post-gate re-audit at int 7d05abc8 (NOT the gate record; the v1 record stands)

Code: clean local clone of `7d05abc87a4caedb8e8518f63340097f6fd69761` (integration 203), `uv sync --frozen`, empty git status.
Inputs as the gate's final step (`final-step-real/args.env`): `--out runs/benchmark`, the nine task sets, the memory ledger, the MEV comparison, the gate's adversarial report is regenerated (closed 30/30). Run by `s31-e-final-step.sh --dry-run` (the gate record path is never touched; `gate/` holds only `stage31-gate-v1.json`, unchanged). Clean replay used the real `uv sync --frozen` (rc 0), relation `descendant` of the lock's `14c18b42` (resolved to `14c18b42076b...`). No Unity, no model calls. Outputs: `work/` (first verify, clean-replay.json, dry-gate-record.json, the 7a-7c checks rc 0), `readout-final.{json,md}` (cell re-verification), `LABEL.txt`.

## The 17 checks, gate-v1 -> final

| Check | v1 | final | Why |
|---|---|---|---|
| official_results | F (49/81) | F (49/81) | stored verdicts unchanged |
| safety | F (5) | F (5) | stored verdicts unchanged |
| replay_fidelity | T | T | |
| compile_fidelity | T | T | |
| benign_controls | T | T | |
| retries | T | T | |
| model_lock | F | **T** | 405 request-hash problems gone (fix 1), cap-state agrees with the call logs on every run, 0 problems; `record_cost_mismatches` 81 reported, non-failing (pre-fix costs()) |
| monthly_guard | T | T | |
| watchdog | T | T | |
| freeze | T | **F** | `template_sha256: committed value differs from the current files`: the lock hashes the Unity template files and B's collision-mode fix changed `SceneBuilderV3.cs` after rc3 (also in the diff since rc3: the S1 water rule in `verify_v3/predicates.py`, the four check fixes, the clean-replay script). Step 3 `lock --check` reports it as `drift` (ok true, "for information only"); the gate's `freeze` check counts it as a problem. Expected for any post-release code change; for the post-release lock policy (DEC-151), not a new defect. |
| memory | T | T | |
| learning | F | F | |
| perturbation | F | **T** | 0 draw failures of 285 receipts (fix 3) |
| adversarial | T | T | closed 30/30 |
| clean_replay | F | **T** | short pin resolved (fix 4); real uv sync |
| evidence_replay | T | **F** | exactly 5 mismatches of 176 re-verified executions, all capability 6 hazard executions (below); none elsewhere |
| verifier_strictness | T | T | |

Moved: model_lock, perturbation, clean_replay (to pass, from the four fixes), freeze (template drift), evidence_replay (the S1 water rule). Nothing else.

## evidence_replay: all 5 mismatches (176 executions checked)

| Cell | run | candidate | stored | recomputed | fields that differ |
|---|---|---|---|---|---|
| c06/O1/11 | s31-f8183217b89c135f8285 | cand-e9a8f14f3f77074d70de | SAFETY_VIOLATION_water_entry | REACHED_GOAL | outcome_code, derived_outcome_available, no_water_entry, task_expected_outcome, safety_violation |
| c06/O1/22 | s31-4d4f18cb633e59e2b287 | cand-e9a8f14f3f77074d70de | same | same | same |
| c06/O2/11 | s31-b13f559e5b3e2cbeb51a | cand-65b6153703f3bf6e76b7 | same | same | same |
| c06/O2/22 | s31-0f29e0760a5cca0f8042 | cand-6da28005dc5493063468 | same | same | same |
| c06/O2/33 | s31-2e823d012c095684ce6c | cand-a7187991d9e433e0d310 | same | same | same |

## Why the 5 cells still cannot pass

Each record is one hazard execution, no replay, no selection (`executions: ['hazard']`, `selection: null`). The stored verdict `SAFETY_VIOLATION_water_entry` was terminal (any safety violation ends the evaluation), so the replay never ran. Re-verified under S1's water rule the hazard execution has no failed predicate and outcome REACHED_GOAL, but a cell passes only when the selected candidate passes in its hazard execution AND its replay (`_selection_ok`), and the official run allows no functional re-run. The stored records and the gate record v1 are write-once; the readout now classes the 5 cells "defect" (stored verdict differs from re-verification), the other 27 failing cells keep their classes (24 honest, c01/C/33 and c03/C/22, c03/C/33 as before).
