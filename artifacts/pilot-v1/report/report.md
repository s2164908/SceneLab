# pilot-v1: held-out A-F pilot report

> Held-out A-F pilot (WS8, DEC-24), judged by the frozen agent-calibrated visual gate V (visual-gate-v1; DEC-17, DEC-25): every acceptance here is agent-calibrated. Descriptive summaries of ten prompts from one task family and three generation seeds; no hypothesis is tested and nothing here generalises beyond this task family.

Admission: **full**. Recorded 180 of 180 admitted runs; 30 of 30 prompt and seed blocks hold all six conditions. The preregistered five-prompt fallback: 90 of 90 runs, 15 of 15 blocks complete. Simulated runs: 0; runs not judged by the frozen V: 3.

## Outcomes per condition

Every started run is in each denominator; a slot that never ran counts against its condition in the admitted column.

| Condition | Admitted | Started | Not run | Accepted | Over started | Over admitted | First-pass (run) | First-pass (candidate) | Target adherence | Q accepted (mean, n) | Q not accepted (mean, n) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 30 | 30 | 0 | 6 | 20.0% | 20.0% | 30/30 | 30/30 | 30/30 | 0.2500, 6 | 0.0521, 24 |
| B | 30 | 30 | 0 | 5 | 16.7% | 16.7% | 30/30 | 30/30 | 30/30 | 0.2500, 5 | 0.0700, 25 |
| C | 30 | 30 | 0 | 14 | 46.7% | 46.7% | 27/30 | 27/27 | 27/30 | 0.7821, 14 | 0.5087, 13 |
| D | 30 | 30 | 0 | 23 | 76.7% | 76.7% | 30/30 | 87/87 | 30/30 | 0.8315, 23 | 0.7839, 7 |
| E | 30 | 30 | 0 | 23 | 76.7% | 76.7% | 30/30 | 85/87 | 30/30 | 0.8255, 23 | 0.8161, 7 |
| F | 30 | 30 | 0 | 16 | 53.3% | 53.3% | 30/30 | 87/89 | 30/30 | 0.8016, 16 | 0.7915, 14 |

## Statuses

| Condition | ACCEPTED | FAILED | STOPPED_BUDGET | NEEDS_OPERATOR | CANCELLED | ERROR | Other | Errors |
|---|---|---|---|---|---|---|---|---|
| A | 6 | 24 | 0 | 0 | 0 | 0 | 0 | 0 |
| B | 5 | 25 | 0 | 0 | 0 | 0 | 0 | 0 |
| C | 14 | 13 | 0 | 0 | 0 | 3 | 0 | 3 |
| D | 23 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| E | 23 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| F | 16 | 5 | 9 | 0 | 0 | 0 | 0 | 0 |

## Compute

Totals include failed, stopped and errored runs.

| Condition | USD | USD per run | USD per accepted | Input tokens | Output tokens | Worker min | Wall min | Worker min per accepted | Accepted per USD | Accepted per worker-hour |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 1.9267 | 0.0642 | 0.3211 | 1475774 | 1236595 | 237.3 | 349.5 | 39.6 | 3.11 | 1.52 |
| B | 1.8034 | 0.0601 | 0.3607 | 1411690 | 1149799 | 241.8 | 345.8 | 48.4 | 2.77 | 1.24 |
| C | 2.6260 | 0.0875 | 0.1876 | 2020791 | 1654009 | 263.8 | 452.8 | 18.8 | 5.33 | 3.18 |
| D | 8.5919 | 0.2864 | 0.3736 | 6759854 | 5445289 | 784.2 | 1293.4 | 34.1 | 2.68 | 1.76 |
| E | 8.7250 | 0.2908 | 0.3793 | 7226499 | 5410264 | 749.4 | 1259.7 | 32.6 | 2.64 | 1.84 |
| F | 15.6607 | 0.5220 | 0.9788 | 13851031 | 9516278 | 701.2 | 1597.6 | 43.8 | 1.02 | 1.37 |

## Interaction behaviour

| Condition | Candidates | Initial | Children | Max debug depth | Exploration rounds | Rankings | Goal fallbacks | Scene origins | Searches (questions, with sources, failed, skipped) | Visual-gate verdicts | Decision tasks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 30 | 30 | 0 | 0 | 0 | 0 | 0 | {"fallback": 2, "model": 28} | 0, 0, 0, 0 | {"abstain": 59, "fail": 4, "pass": 26} | {} |
| B | 30 | 30 | 0 | 0 | 0 | 0 | 0 | {"fallback": 3, "model": 27} | 0, 0, 0, 0 | {"abstain": 56, "fail": 6, "pass": 28} | {} |
| C | 51 | 27 | 24 | 0 | 0 | 0 | 0 | {"fallback": 3, "model": 24} | 0, 0, 0, 0 | {"abstain": 26, "fail": 5, "pass": 50} | {} |
| D | 301 | 87 | 214 | 1 | 86 | 116 | 0 | {"fallback": 9, "model": 78} | 0, 0, 0, 0 | {"abstain": 5, "fail": 2, "pass": 82} | {} |
| E | 292 | 87 | 205 | 1 | 82 | 111 | 0 | {"fallback": 13, "model": 74} | 32, 30, 0, 2 | {"abstain": 4, "fail": 4, "pass": 80} | {"search": 32} |
| F | 269 | 89 | 180 | 0 | 79 | 109 | 0 | {"fallback": 11, "model": 78} | 30, 29, 0, 1 | {"abstain": 3, "fail": 3, "pass": 58} | {"meta_review": 80, "search": 30} |

## Marginal differences over matched blocks

Treatment minus control, averaged over the prompt and seed blocks where both ran; the blocks are correlated runs, shown as blocks rather than independent samples, and a block missing either condition is counted as unmatched.

| Pair | Matched | Unmatched | Accepted | First-pass | Target adherence | USD | Worker s |
|---|---|---|---|---|---|---|---|
| B-A | 30 | 0 | -0.033 | 0.000 | 0.000 | -0.0041 | 9.0 |
| C-B | 30 | 0 | 0.300 | -0.100 | -0.100 | 0.0274 | 44.0 |
| D-C | 30 | 0 | 0.300 | 0.100 | 0.100 | 0.1989 | 1040.8 |
| E-D | 30 | 0 | 0.000 | 0.000 | 0.000 | 0.0044 | -69.6 |
| F-E | 30 | 0 | -0.233 | 0.000 | 0.000 | 0.2312 | -96.3 |

## By model epoch

The provider's alias moved to a new model version during the pilot, so the tables above mix two versions. The split was declared before any outcome was read (see Definitions); a block lies inside one epoch, so each paired difference below uses blocks of one epoch only.

### V4.1-Flash (before the 17 Oct pause): blocks 0 to 10

Recorded 66 of 66 admitted runs.

| Condition | Admitted | Started | Accepted | Over started | First-pass (run) | Target adherence | USD |
|---|---|---|---|---|---|---|---|
| A | 11 | 11 | 6 | 54.5% | 11/11 | 11/11 | 0.6641 |
| B | 11 | 11 | 5 | 45.5% | 11/11 | 11/11 | 0.6481 |
| C | 11 | 11 | 9 | 81.8% | 10/11 | 10/11 | 0.8248 |
| D | 11 | 11 | 10 | 90.9% | 11/11 | 11/11 | 2.9279 |
| E | 11 | 11 | 9 | 81.8% | 11/11 | 11/11 | 2.9675 |
| F | 11 | 11 | 8 | 72.7% | 11/11 | 11/11 | 5.0937 |

| Pair | Matched | Unmatched | Accepted | First-pass | Target adherence |
|---|---|---|---|---|---|
| B-A | 11 | 0 | -0.091 | 0.000 | 0.000 |
| C-B | 11 | 0 | 0.364 | -0.091 | -0.091 |
| D-C | 11 | 0 | 0.091 | 0.091 | 0.091 |
| E-D | 11 | 0 | -0.091 | 0.000 | 0.000 |
| F-E | 11 | 0 | -0.091 | 0.000 | 0.000 |

### V4.1-Flash-1017 (after the 18 Oct restart): blocks 11 to end

Recorded 114 of 114 admitted runs.

| Condition | Admitted | Started | Accepted | Over started | First-pass (run) | Target adherence | USD |
|---|---|---|---|---|---|---|---|
| A | 19 | 19 | 0 | 0.0% | 19/19 | 19/19 | 1.2626 |
| B | 19 | 19 | 0 | 0.0% | 19/19 | 19/19 | 1.1553 |
| C | 19 | 19 | 5 | 26.3% | 17/19 | 17/19 | 1.8013 |
| D | 19 | 19 | 13 | 68.4% | 19/19 | 19/19 | 5.6640 |
| E | 19 | 19 | 14 | 73.7% | 19/19 | 19/19 | 5.7575 |
| F | 19 | 19 | 8 | 42.1% | 19/19 | 19/19 | 10.5670 |

| Pair | Matched | Unmatched | Accepted | First-pass | Target adherence |
|---|---|---|---|---|---|
| B-A | 19 | 0 | 0.000 | 0.000 | 0.000 |
| C-B | 19 | 0 | 0.263 | -0.105 | -0.105 |
| D-C | 19 | 0 | 0.421 | 0.105 | 0.105 |
| E-D | 19 | 0 | 0.053 | 0.000 | 0.000 |
| F-E | 19 | 0 | -0.316 | 0.000 | 0.000 |

## Accepted runs per prompt (of the runs started for it)

| Prompt | A | B | C | D | E | F |
|---|---|---|---|---|---|---|
| heldout-01 | 2/3 | 2/3 | 3/3 | 3/3 | 2/3 | 2/3 |
| heldout-02 | 2/3 | 1/3 | 3/3 | 2/3 | 3/3 | 2/3 |
| heldout-03 | 2/3 | 1/3 | 3/3 | 3/3 | 2/3 | 2/3 |
| heldout-04 | 0/3 | 1/3 | 0/3 | 2/3 | 3/3 | 3/3 |
| heldout-05 | 0/3 | 0/3 | 2/3 | 2/3 | 2/3 | 3/3 |
| heldout-06 | 0/3 | 0/3 | 0/3 | 2/3 | 3/3 | 2/3 |
| heldout-07 | 0/3 | 0/3 | 0/3 | 3/3 | 3/3 | 0/3 |
| heldout-08 | 0/3 | 0/3 | 1/3 | 1/3 | 0/3 | 0/3 |
| heldout-09 | 0/3 | 0/3 | 1/3 | 3/3 | 2/3 | 1/3 |
| heldout-10 | 0/3 | 0/3 | 1/3 | 2/3 | 3/3 | 1/3 |

## Admitted runs without a result

None: every admitted run has a recorded result.

## Definitions

- **target_adherence**: winner pipe_length_m within 0.05 m of 20.0 m
- **q**: the winner's rank score; accepted and not-accepted runs summarised apart
- **denominators**: started runs, and admitted runs where named; NOT_RUN slots are listed
- **paired**: treatment minus control over matched prompt and seed blocks only
- **model_epochs**: declared 2026-10-19 before any outcome was read: blocks 0 to 10 (the first 66 runs, before the 17 Oct pause) ran on DeepSeek-V4.1-Flash and blocks 11 on (after the 18 Oct restart) probably on DeepSeek-V4.1-Flash-1017, the version DeepSeek announced for the alias on 17 Oct; the provider reports no per-call version, so the split is probable, not provable
