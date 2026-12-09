# Differential canary, dev run 2 (S3-B17; Prereg-1 check L2)

The canary's second run (`scenelab.eval.canary`, `scripts/canary_v2.py`), on the prompts of merge train d
(21 Oct 2026, 19:57 to 20:18 AEDT; the shared preamble as of dfe000e, with one sentence per obligation kind and the
id-namespace rule, which the first run, `../canary-v2-dev1/`, did not have). Same design: Claude Haiku 5.5 at
effort high, 27 library pairs and 5 out-of-library pairs, every role under its study system text and a neutral
prompt, held-out classes neither injected nor offered. A development run; Prereg-1 records the run on the frozen
prompts.

| Prompt | Study accuracy (library) | Neutral | Lift (pp) |
|---|---|---|---|
| planner_motif | 55.6 | 64.8 | -9.3 |
| planner_constraint | 61.1 | 70.4 | -9.3 |
| planner_coverage | 51.9 | 74.1 | -22.2 |
| functional_critic | 64.8 | 66.7 | -1.9 |
| vision_critic | 64.8 | 72.2 | -7.4 |
| evolution | 57.4 | 66.7 | -9.3 |
| ranker | 63.0 | 66.7 | -3.7 |
| single_agent | 68.5 | 66.7 | +1.9 |

**Verdict: pass.** The largest lift is +1.9 points (the S\* / S\*-struct prompt), against a threshold of 10;
the obligation and namespace sentences did not make the study prompts help name a defect. Every reply parsed.
1,024 calls, US$1.36. Out-of-library seeded specs were again never flagged as unlisted (answered "none" 56
times, misnamed as D6 24 times).
