# Study 2 at N = 30: the D1 budget check (dev only, 23 Oct 2026)

The manager approved this check of D1's 640k construction output budget on 23 Oct (about US$1 under DEC-45). It ran on
a **development** N = 30 instance: never a reported task and not a base prompt. It is development evidence, never
reported.

- **The instance** is `seed_n30.json`, made by `scripts/study2_dev_instance.py`'s written rule, with the report in
  `instance_report.json`.
  - It is the canonical apartment plus 3 mugs on the table and alternating planters and chairs on a 0.55 m grid.
  - Each added object is kept only if the shared pre-check stays clean, it is at least 1.0 m from openings, spawn,
    goal and the door leaf, and it is at least 0.6 m from the robot's route and the cart's path.
  - 30 objects fit, and `validate_root` passes with the GoalSpec.
  - The zones are uneven: hall 8, kitchen 20, store 2. A frozen reference partition would balance them at about 10
    each.
- **The runs:**
  - Unit `s3-lane-a-n30`; `scripts/study2_dev_run.py --construction-output-tokens 640000`, a dev-only flag.
  - Code: `runs_v2/study2.py` as on `ws-g/study23-analysis`, i.e. before lane C's D7 fixes and their 640k constant
    (f6411a4f and fe4c709d).
  - The real Unity worker, under the fair lock; Claude Haiku 5.5 behind the monthly guard.
  - No replays: this checks the budget, not DVC.
- **What is kept:** each run's `summary.json`, `run_record.json` (it recomputes), `calls.jsonl`, and each candidate's
  spec and gate report. Left out:
  - the model I/O (`io.jsonl`, 93 MB each);
  - the Unity evidence (about 230 to 260 MB each).
  Both stay in `var/study2-dev/` on the workstation.
- **Per-unit outputs:** `units.json`, computed with `scripts/study2_design_check.py`'s unit mapping. The calls and
  the steps match in both runs.

| Run | Wall (AEDT) | Calls | Executions | Construction in / 2M | Construction out / **640k** | Largest call in | US$ | Stop |
|---|---|---|---|---|---|---|---|---|
| `hi-n30-r1` | 18:33 to 19:16 | 28 | 5 (2 roots, 3 refine children) | 502k (25%) | **240k (37%)** | 26.5k | 0.194 | MA's stop rule after round 1 |
| `hy-n30-r1` | 19:16 to 19:50 | 28 | 4 (2 roots, 2 refine children) | 504k (25%) | **170k (26%)** | 26.5k | 0.162 | MA's stop rule after round 1 |

**Per unit** (thousands of output tokens):

| Run | Roots | Children |
|---|---|---|
| Hi | 60.1, 79.5 | 32.7, 33.3, 34.1 |
| Hy | 36.9, 45.1 | 19.9, 33.8, 33.9 |

**The conservative full run** is 2 roots and 6 children, the 8-execution cap: 2 × the largest root + 6 × the largest
child. That is 363k for Hi and 293k for Hy.

**What it shows:**

- **N = 30 fits, and 640k does not bind.**
  - Both runs ended on MA's stop rule with no cap bound.
  - Their conservative full runs are 57% (Hi) and 46% (Hy) of 640k.
  - D1's rule (the smallest multiple of 160k at or above 1.25 × the costliest conservative full run) stays at 640k.
    The costliest is still Hi-obj's 477k at about 6 objects; Hi at N = 30 is 363k.
- **Input stays far below 2M:**
  - about 504k per run;
  - the largest call 26.5k tokens, against about 20k at 6 objects;
  - every call under 100k, so the long-context price tier never applied.
- **Every candidate of both runs passed every hard gate.** The instance is valid by construction, so this shows the
  protocol runs at N = 30, not that construction repairs anything.
- **One Hi Supervisor call stopped at its 32,768-token output cap.** It is the summary's one role failure (an
  unparsed review), and it counts toward the budget like any call. Hy had none.
- **Spend:** US$0.36 for both runs.
