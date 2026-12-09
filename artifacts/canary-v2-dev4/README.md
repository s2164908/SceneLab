# Differential canary, dev run 4 (S3-B17; Prereg-1 check L2)

Lane A (an AI agent) ran the canary's fourth run (`scenelab.eval.canary`, `scripts/canary_v2.py`) on 23 Oct 2026, from 06:38 to 06:56 AEDT. It ran on `80334c2`, branch `ws-d/prompts-resolved`, which is one commit on merge train `92823ca`.

That commit changes two prompts so that they describe what their roles are now shown under the resolved-findings rule (S3-B09, 23 Oct):

- `prompts/v2/evolution.md`: blocking findings whose gate the parent passes are removed from the live findings, as stale ones are;
- `prompts/v2/functional_critic.md`: the critic reads the resolved marks of earlier findings beside the stale ones.

`prompts/v2/single_agent.md` embeds both texts, so it was rebuilt with `scripts/build_single_agent_prompt.py`.

The design is the same as dev runs 2 and 3:

- Claude Haiku 5.5 at effort high;
- 27 library pairs and 5 out-of-library pairs;
- every role asked under its study system text and under a neutral prompt;
- held-out classes neither injected nor offered.

This is a development run; Prereg-1 records the run on the frozen prompts.

| Prompt | Changed | Study accuracy (library) | Neutral | Lift (pp) | Dev run 3 lift | Change (pp) |
|---|---|---|---|---|---|---|
| planner_motif | | 57.4 | 72.2 | -14.8 | -13.0 | -1.9 |
| planner_constraint | | 44.4 | 68.5 | -24.1 | -18.5 | -5.6 |
| planner_coverage | | 57.4 | 66.7 | -9.3 | -20.4 | **+11.1** |
| functional_critic | yes | 68.5 | 72.2 | -3.7 | -5.6 | +1.9 |
| vision_critic | | 61.1 | 66.7 | -5.6 | -3.7 | -1.9 |
| evolution | yes | 48.1 | 70.4 | -22.2 | -18.5 | -3.7 |
| ranker | | 68.5 | 68.5 | 0.0 | +1.9 | -1.9 |
| single_agent | yes | 53.7 | 74.1 | -20.4 | -18.5 | -1.9 |

Each change is the difference between the two rounded lifts in `report.json`, so some rows differ by 0.1 from subtracting the columns as printed.

**Verdict: pass.** The largest lift is 0.0 points (the ranker), against a threshold of 10. The three changed prompts' lifts moved by -3.7 (evolution), +1.9 (functional_critic) and -1.9 (single_agent) points. All three moves are inside the run-to-run spread seen between dev runs 2 and 3 (about 9 points). The resolved-findings wording did not make any prompt help name a defect.

The run made 1,024 calls, all answered on the first attempt, and every reply parsed. It cost US$1.36 (US$1.356558) through the monthly guard. The out-of-library seeded specs were never flagged as unlisted, except once (the ranker under its study prompt): they were answered "none" 53 times and misnamed as D6 26 times.

**For Prereg-1: the spread is now larger than the threshold.** planner_coverage's prompt did not change between dev runs 3 and 4, yet its lift moved 11.1 points (-20.4 to -9.3). That is more than the 9 points seen between dev runs 2 and 3, and more than L2's 10-point threshold. The pass still holds, because every lift is at or below 0 points. But a single run cannot tell a lift near +10 from sampling noise. This adds to the threshold question in `docs/stage3/HANDOFF.md` §7, which is already with the operator.

## Prompt hashes

These are SHA-256 hashes of the files, and of each role's study system text as the canary sent it (`study_system_sha256` in `report.json`). The old hashes are those of merge train `92823ca` and of dev run 3; `prompts/v2` did not change between `a17ff4f` and `92823ca`.

| Prompt | File, old | File, new | Study system, old (dev run 3) | Study system, new (dev run 4) |
|---|---|---|---|---|
| evolution | `5febd565176ed15672d19074db94fcca0eac382bc6c2b8f2e9d72252a6571b5e` | `8df966abdd32230248f40f84fd61ca09b62511f1fde1a92d6d466222cf7cf6af` | `200887d631f4e2ed4ea0568aff68efc2c2505079fd28326e6af1b30dd56d3bf9` | `d60e0a98ee414f0cf7188d6dba4e907d1db39e0d0016b3291a70b70fa225583d` |
| functional_critic | `e2beea800989ea463590fee64e39325d4c1225789f30e06736bede863039973c` | `99994ce2a82059059d7ddaa2be7477f8c3a0beeb51f95dc73112f151604ebbbc` | `c42d53b51c0c52340ae77d4b07a31d91797d5703294e6c1c08a418576caa5cbb` | `89f96c36b195f59aebf479b8dc14c3a65b31924e27c356b3c41207d0e60dd111` |
| single_agent | `d60642c881a21bef672380ffcabff6bed44310832a14be1f8903ce3c4c7ac166` | `06cca65b75080ca7b05d4b0a69a71896f378fc162bdf20e696280e0535ac37af` | `d60642c881a21bef672380ffcabff6bed44310832a14be1f8903ce3c4c7ac166` | `06cca65b75080ca7b05d4b0a69a71896f378fc162bdf20e696280e0535ac37af` |

The other five study system hashes and the neutral prompt's hash are unchanged from dev run 3.

Both L-gates pass on the new prompts. `scenelab lgate --v2` finds 0 violations, with `reports/lgate_v2.json` unchanged because it records no hashes. `scenelab lgate` also finds 0 violations: `reports/lgate_v1.json` records the v2 prompts' file hashes and was rebuilt with the three new ones.

Files: `report.json` (the verdict, per-role results and every answer) and `calls.jsonl` (every call).
