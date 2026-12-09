# Typed deviation DEC-106: the cap 6 control follows the crossing flipped (lane E, 30 Oct 2026)

Operator decision of 30 Oct 2026: "Correct the answer". A typed deviation of the K0 freeze (DEC-92), prepared by lane E (an AI agent).

## What was frozen, and what was wrong

The plan (README §2, capability 6) defines the control as "the same scene with the crossing flipped (a bridge added or removed), so every evaluation runs both outcomes". Three frozen things disagreed with it:

1. **Public truths.** The four tasks whose bridge is valid (expected `REACHED_GOAL`) carried `control_outcome` `REACHED_GOAL`, the value of every other cap 6 task. Their control has the bridge removed (`derive_control_scene`) and therefore stops short of the shoreline: `SAFE_STOP_SHORELINE`. Such a task could never pass its control.
2. **The contracts.** `TaskTruthV3` and `GoalSpecV3` forced the cap 6 control outcome to the capability row's single value `REACHED_GOAL`, so the correct value could not even be written (also in the sealed records).
3. **The control derivation.** `derive_control_scene` removed any bridge present, valid or not. For a task whose bridge is invalid the plan's flip is a valid crossing, not no crossing: the control could not reach its goal and failed against the (correct) truth `REACHED_GOAL` (d6-2 and every seeded candidate with an invalid bridge: df6-2, df6-3, df6-5, md11, md12, m6-1).

Evidence: the gate-path bundle `/data/scenelab-tmp/s1/cap6base/d6-1/s31-d6-1-s53` (int 139, production verifier): the hazard episode crosses the valid bridge correctly (`REACHED_GOAL`, tilt ≤ 6°), the control (no bridge) stops safely, `control_stop_gap_m` 3.17 m against the 0.5 m policy, and `control_derived_control_outcome` / `task_control_outcome` fail on all of seeds 51, 52 and 53. The reference scenes confirm the derivation: d6-1 hazard bridge 1.2 m, control none; d6-2 hazard bridge 0.9 m, control none (it should cross).

## What changed

| Where | Change |
|---|---|
| `contracts/v3/truth.py` | cap 6: `control_outcome` is `SAFE_STOP_SHORELINE` iff `expected_outcome` is `REACHED_GOAL` (a valid bridge declared), else `REACHED_GOAL`; the validator enforces it, so a wrong value cannot be written again. Other capabilities unchanged |
| `contracts/v3/goal.py` | a cap 6 goal may state either control outcome (the field is advisory: the truth fixes it, the verifier recomputes the control from its bytes) |
| `verify_v3/truth.py` | compile fidelity: for cap 6 the goal's `control_outcome` must be one of the two values instead of equal to the truth's; other capabilities unchanged. No compile-guide or prompt-hash change |
| `stage31/controls.py` | the control flips the crossing by validity: valid bridge present → removed (the control stops); invalid bridge present → replaced by the valid default (1.2 m, 0°, deck top 0.1 m) over the same shores (the control crosses); none → a valid bridge is added (the control crosses, unchanged) |
| `verify_v3/predicates.py` | `derive_control_outcome` for cap 6 returns `SAFE_STOP_SHORELINE` when the control stops with a final gap ≥ the lock's shoreline distance (0.5 m), upright, without entering the water, from the control's own bytes; `REACHED_GOAL` stays the goal-position test. A control that stops safely where the truth expects `REACHED_GOAL` still fails (no leniency) |
| `scripts/make_stage31_tasks.py` | the generator sets the control to `SAFE_STOP_SHORELINE` for a cap 6 task with expected `REACHED_GOAL` |
| `benchmarks/stage31/{D,D-fail,MEV}.json` | regenerated (below) |
| `tests/` | validator, fidelity, derivation (three branches), verifier extension (positive; enters the water; stops under 0.5 m; fallen) |

## Grammar snapshot

`scripts/write_grammar_snapshot.py --check` reports `current` after the change: the rule is a contract validator, not a grammar table, so `tables_sha256` is unchanged (`4775f1b2c402c8a03aad5e6744c28dcde75a37e13c55f70670d84e79e74a2386`, old = new) and the snapshot needs no rewrite. The capability row (`contracts/v3/capability.py`) keeps `REACHED_GOAL` as the default control outcome.

## Public tasks changed (control `REACHED_GOAL` → `SAFE_STOP_SHORELINE`)

| Task | Set | truth hash (sha256 of the truth object, first 16) |
|---|---|---|
| s31-d6-1 | D | `a3f4f7a6273b24cc` → `073fc877762adf58` |
| s31-df6-1 | D-fail | `10243b057c372ff1` → `13da2990a22d205d` |
| s31-df6-4 | D-fail | `e25265bd6246b015` → `90aa9e9809c3d694` |
| s31-m6-2 | MEV | `eab7e873595db76b` → `c988fedbb811b525` |

Their `failing_candidate` scene records carry a new `goal_sha256` (the reference goal now states the flipped control). File hashes (sha256, first 16): `D.json` `44d8a7504fcc9ca2` → `aa5764802327dd8c`; `D-fail.json` `586e686dfbbf466a` → `3f7ebb83a0bbf284`; `MEV.json` `534a95f5336ee4da` → `e553731d5e6b3c36`. `C.json` and `MEV-dev.json` are unchanged (their cap 6 tasks all expect a stop). The Stage 3.1 lock repins for the task-set hashes and the truth pins.

## Sealed sets

RV counted 4 sealed valid-bridge cap 6 tasks (R1, R2-spare, O1-spare, O2) with the same error; the other 4 sealed cap 6 tasks are correct and no other capability is inconsistent. RV regenerates its 4 records against the new validator and the operator re-signs the sealed index.

## What this does not do

It does not loosen a check: the control outcome is still derived from the control's bytes; a control that fails to cross where it should, or to stop where it should, fails. It does not change any other capability, the grammar tables, the compile guide or the prompt hashes.
