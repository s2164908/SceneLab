# Differential canary, dev run 3 (S3-B17; Prereg-1 check L2)

The canary's third run (`scenelab.eval.canary`, `scripts/canary_v2.py`) was on main `a17ff4f`, on 22 Oct 2026 at 14:39 to 14:44 AEDT, run by the manager session (an AI agent). It re-checks the prompts after PR #110 changed `prompts/v2/ranker.md` and `prompts/v2/single_agent.md`: the ranker now names its metric vector and frame labels, so their hashes changed and `../canary-v2-dev2/` no longer covered them. The design is dev run 2's: Claude Haiku 5.5 at effort high, 27 library pairs and 5 out-of-library pairs, every role under its study system text and under a neutral prompt, held-out classes neither injected nor offered. This is a development run; Prereg-1 records the run on the frozen prompts.

| Prompt | Study accuracy (library) | Neutral | Lift (pp) | Dev run 2 lift |
|---|---|---|---|---|
| planner_motif | 55.6 | 68.5 | -13.0 | -9.3 |
| planner_constraint | 53.7 | 72.2 | -18.5 | -9.3 |
| planner_coverage | 50.0 | 70.4 | -20.4 | -22.2 |
| functional_critic | 64.8 | 70.4 | -5.6 | -1.9 |
| vision_critic | 68.5 | 72.2 | -3.7 | -7.4 |
| evolution | 48.1 | 66.7 | -18.5 | -9.3 |
| ranker | 70.4 | 68.5 | +1.9 | -3.7 |
| single_agent | 51.9 | 70.4 | -18.5 | +1.9 |

**Verdict: pass.** The largest lift is +1.9 points (the ranker), against a threshold of 10, so the changed ranker prompt does not help name a defect. One planner_motif reply did not parse. The run made 1,024 calls and cost US$1.37.

**For Prereg-1: the run-to-run spread is close to the threshold.** Only the ranker and single_agent prompts changed between dev runs 2 and 3. Yet the unchanged prompts moved by up to 9 points (evolution -9.3 to -18.5, planner_constraint -9.3 to -18.5), and single_agent's lift fell 20 points with a one-paragraph change. Each accuracy rests on 54 answers. Its standard error is about 6.7 points, so a lift (a difference of two accuracies) has a standard error of about 9.5 points, close to the 10-point threshold. A pass is still informative, because every lift is far below +10 in both runs. But a lift near the threshold could not be told from sampling noise. Before Prereg-1 freezes L2, the operator may want more pairs or repeated runs (for example the mean of three runs), or a threshold stated against the run-to-run spread. This is recorded in `docs/stage3/HANDOFF.md` §7.

Files: `report.json` (the verdict, per-role results and every answer) and `calls.jsonl` (every call).
