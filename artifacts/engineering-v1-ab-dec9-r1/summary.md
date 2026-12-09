# Benchmark report: engineering_v1-subset

> real executor evidence; descriptive summaries over matched blocks, with no significance claim and no generalisation beyond the engineering fixtures

Suite hash `b5cbaa75fe3a6212`, evaluation seed 20261004, conditions A, B, generation seeds [11, 22, 33]. 12 runs are recorded; every started run is in each denominator.

| Condition | Started | Accepted | Rate | Repaired | Repair efficacy | First-pass (run) | First-pass (candidate) | Failed | Budget stops | Errors | USD | Worker min | USD per accepted |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 6 | 0 | 0% | 0/6 | 0% | 0/6 | 0/6 | 6 | 0 | 0 | 0.0000 | 10.5 | n/a |
| B | 6 | 6 | 100% | 6/6 | 100% | 0/6 | 0/6 | 0 | 0 | 0 | 0.2131 | 59.6 | 0.0355 |

Paired differences (treatment minus control) over matched case and seed blocks; correlated runs are shown as blocks, not as independent samples.

| Pair | Matched blocks | Unmatched | Accepted delta | Repaired delta | USD delta | Worker s delta |
|---|---|---|---|---|---|---|
| B - A | 6 | 0 | +1.00 | +1.00 | +0.0355 | +491.1 |

| Case | Condition | Started | Accepted | Repaired |
|---|---|---|---|---|
| eng-geometry-short-pipe | A | 3 | 0 | 0 |
| eng-geometry-short-pipe | B | 3 | 3 | 3 |
| eng-motion-short-route | A | 3 | 0 | 0 |
| eng-motion-short-route | B | 3 | 3 | 3 |
