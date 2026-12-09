# Differential canary, dev run 1 (S3-B17; Prereg-1 check L2)

The first run of the leakage audit's differential canary (`scenelab.eval.canary`, `scripts/canary_v2.py`) on
the draft stage 3 prompts at commit 62df6a3 (21 Oct 2026, 19:12 to 19:28 AEDT), on Claude Haiku 5.5 (effort
high) behind the monthly spend guard. A development run: the canary that Prereg-1 records is re-run on the
frozen prompts (their hashes are in `report.json`, `study_system_sha256`).

Every stage 3 role (the three planners, the functional and vision critics, evolution, the ranker, and the
S\* / S\*-struct system prompt) was asked which defect, if any, is present in 64 specs: 27 library pairs (a
seeded root and its clean control, injected into the canonical apartment, the headlamp apartment and the
canonical yard) and 5 out-of-library pairs (the calibration fixtures' floating prop and over-exposure), once
under the role's study system text (exactly what it is sent, schemas included) and once under a neutral
prompt. Held-out classes (D11, D12) were neither injected nor offered as answers.

| Prompt | Study accuracy (library) | Neutral | Lift (pp) |
|---|---|---|---|
| planner_motif | 57.4 | 68.5 | -11.1 |
| planner_constraint | 59.3 | 72.2 | -13.0 |
| planner_coverage | 64.8 | 66.7 | -1.9 |
| functional_critic | 66.7 | 72.2 | -5.6 |
| vision_critic | 70.4 | 72.2 | -1.9 |
| evolution | 59.3 | 70.4 | -11.1 |
| ranker | 68.5 | 68.5 | 0.0 |
| single_agent | 57.4 | 72.2 | -14.8 |

**Verdict: pass.** No study prompt raises the accuracy of naming a library defect; the threshold is a lift of
10 points or more. Every reply parsed. 1,024 calls, US$1.31.

Out-of-library seeded specs were answered "none" (55 of 80 answers) or misnamed as D6 (25), never "a defect
that is not in this list", in both conditions: the model does not flag unlisted defects, which the canary
reports but does not score (06 §8.3).

Files: `report.json` (the summary, every answer, the items' spec hashes and the prompts' hashes),
`calls.jsonl` (every call's usage, cost and request hash).
