# Required-view calibration r1 (lane B, 23 Oct 2026; operator item 5)

**What it is.** The offline measurement behind
[`docs/stage3/required_view_gate_proposal.md`](../../docs/stage3/required_view_gate_proposal.md). It reads label masks
already on disk; no Unity job and no model call was made. The bundles were only read; the r4 run was in progress and was
not touched.

**Command (12:00 AEDT, 23 Oct; about 1 min):**

```bash
R=~/Dev/projects/SceneLab-runs
uv run --frozen python scripts/required_view_calibration.py --fixtures $R/reval-run --out artifacts/required-view-calibration-r1 \
  $R/reval-run/var/unity-v2/apt-val-r3 $R/reval-run/var/unity-v2/apt-val-r4 $R/reval-run/var/unity-v2/yard-val-r2 \
  $R/reval-run/var/unity-v2/yard-val-r3 $R/reval-run/var/unity-v2/yard-val-r4 $R/reval-run/var/stage3-dev \
  $R/lanea-replay/var/stage3-dev /data/scenelab-evidence/stage3-burnin-smoke-2026-10-23 \
  /data/scenelab-evidence/stage3-burnin-smoke2-2026-10-23
```

`--fixtures` is the r4 run worktree, detached at `d54566c`. The validation runs' GoalSpecs are read from it through
`scripts/stage3_apartment_validation.py`'s `plan()`. Each campaign candidate's GoalSpec is its own `goal.json`.

**Files.**

| File | What |
|---|---|
| `frames.jsonl` | One row per canonical frame (2,304), from 256 captures. Each row has its source (round, run, role, seed, GoalSpec path) and the view's measures: the aimed-at region's pixels, the seen, wall, object and none shares, the robot's pixels and whether they touch the border, the mover and `other` pixels, `exposure_ev`, and the floor and floor-and-feature median luminance |
| `summary.json` | Distributions per family × scope (all, clean) × camera × time; the implemented `required_views_verdict` per capture, with every failure; the exposure statistic's spread against CAL4 |
| `unpaired.txt` | Six captures with no current plan entry: yard r3's set-aside `rev1-fence-at-z10.5` revisions |

**Scope and limits.**
- r4 was read part-way through: 49 apartment captures, no yard rows yet.
- No seeded fixture targets a view on purpose (proposal §2).
- The yard has no CAL4 (proposal §4).
- Paths start with `~` for the worker's home.
