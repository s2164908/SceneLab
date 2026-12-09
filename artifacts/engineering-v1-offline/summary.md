# Benchmark report: engineering_v1

> simulated evidence: this report exercises the harness mechanics end to end; it is not a real A/B result and cannot support a research claim The frozen V predicate is uncalibrated (T11 is pending), so an acceptance here is a pipeline outcome, not a calibrated research acceptance.

Suite hash `38844c79d0ad6936`, evaluation seed 20261004, conditions A, B, generation seeds [11, 22, 33]. 24 runs are recorded; every started run is in each denominator.

| Condition | Started | Accepted | Rate | Repaired | Repair efficacy | First-pass (run) | First-pass (candidate) | Failed | Budget stops | Errors | USD | Worker min | USD per accepted |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 12 | 3 | 25% | 0/9 | 0% | 6/12 | 6/12 | 9 | 0 | 0 | 0.0000 | 0.3 | 0.0000 |
| B | 12 | 9 | 75% | 6/9 | 67% | 6/12 | 6/12 | 3 | 0 | 0 | 0.0000 | 0.5 | 0.0000 |

Paired differences (treatment minus control) over matched case and seed blocks; correlated runs are shown as blocks, not as independent samples.

| Pair | Matched blocks | Unmatched | Accepted delta | Repaired delta | USD delta | Worker s delta |
|---|---|---|---|---|---|---|
| B - A | 12 | 0 | +0.50 | +0.50 | +0.0000 | +1.1 |

| Case | Condition | Started | Accepted | Repaired |
|---|---|---|---|---|
| eng-clean-reference | A | 3 | 3 | 0 |
| eng-clean-reference | B | 3 | 3 | 0 |
| eng-geometry-short-pipe | A | 3 | 0 | 0 |
| eng-geometry-short-pipe | B | 3 | 3 | 3 |
| eng-lighting-no-entry | A | 3 | 0 | 0 |
| eng-lighting-no-entry | B | 3 | 0 | 0 |
| eng-motion-short-route | A | 3 | 0 | 0 |
| eng-motion-short-route | B | 3 | 3 | 3 |
