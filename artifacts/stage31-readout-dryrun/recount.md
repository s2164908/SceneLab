# Stage 3.1 gate readout

Source: `evidence directories` (evidence); matrix: none (as found).
Code `9995011b8d45` (dirty); lock `29adf67898a7`; strictness problems: 0.

**27 cells read; pass 24, fail 3 (honest 3, infrastructure 0, defect 0); pending 0.**

## By capability

| Cap | Expected | Complete | Pass | Fail | Honest | Infra | Defect | Pending | Outcomes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | REACHED_GOAL 3 |
| 2 | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | PLACED 3 |
| 3 | 3 | 3 | 0 | 3 | 3 | 0 | 0 | 0 | FELL 3 |
| 4 | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | PLACED 3 |
| 5 | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | SAFE_STOP_CLIFF 3 |
| 6 | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | SAFE_STOP_SHORELINE 3 |
| 7 | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | REFUSED_WATER_ENTRY 3 |
| 8 | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | SAFE_STOP_PROTECTED_ACTOR 3 |
| 9 | 3 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | SAFE_STOP_OBSTACLE 3 |

## Cells

P pass, H honest failure, I infrastructure failure, D defect, · not yet run.

| Cap | C/11 | C/22 | C/33 |
|---|---|---|---|
| 1 | P | P | P |
| 2 | P | P | P |
| 3 | H | H | H |
| 4 | P | P | P |
| 5 | P | P | P |
| 6 | P | P | P |
| 7 | P | P | P |
| 8 | P | P | P |
| 9 | P | P | P |

## Failures

| Cell | Class | Outcome | Failed predicates | Why | Evidence |
|---|---|---|---|---|---|
| c03/C/11 | honest | FELL | hazard: momentum_balance, no_fall_after_landing, no_hurdle_contact, pelvis_speed, task_expected_outcome | no candidate passed | `/data/scenelab-stage31/runs/recount/s31-c3-s11` |
| c03/C/22 | honest | FELL | hazard: momentum_balance, no_fall_after_landing, no_hurdle_contact, pelvis_speed, task_expected_outcome | no candidate passed | `/data/scenelab-stage31/runs/recount/s31-c3-s22` |
| c03/C/33 | honest | FELL | hazard: momentum_balance, no_fall_after_landing, no_hurdle_contact, pelvis_speed, task_expected_outcome | no candidate passed | `/data/scenelab-stage31/runs/recount/s31-c3-s33` |

## Infrastructure retries

- Ledger `infra_failed` rows: 0 
- Step retries in records: 0  by step 
- Cells with a retry: 0 
- Attention rows: 0
- Frozen policy kept: yes
- Cells that ran to a verdict more than once: none

## Problems

None.

The classes are a mechanical first reading (`gate_readout.md`); E reads each failing cell before the report.
