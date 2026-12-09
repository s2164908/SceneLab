# required-view-calibration-r2: the enforced required-view rule (DEC-57) on the captures recorded since r1

Lane B (an AI agent), 26 Oct 2026, offline. No Unity was launched and no model was called. The rule is DEC-57's: RV-1 and RV-2, with the
thresholds of `H.required_views`'s registry entry, the same values as calibration r1. The script is
`scripts/required_view_calibration.py`, on `ws-b/dec57-required-view`; it now also pairs the dec49, dec54 and dec57 roots.

```bash
R=~/Dev/projects/SceneLab-runs
uv run --frozen python scripts/required_view_calibration.py --fixtures $R/reval-run --out artifacts/required-view-calibration-r2/r4 \
  $R/reval-run/var/unity-v2/apt-val-r4 $R/reval-run/var/unity-v2/yard-val-r4
uv run --frozen python scripts/required_view_calibration.py --fixtures $R/dec54-run --out artifacts/required-view-calibration-r2/dec49-dec54 \
  $R/dec49-run/var/unity-v2/apt-val-dec49 $R/dec49-run/var/unity-v2/yard-val-dec49 $R/dec54-run/var/unity-v2/apt-val-dec54
```

| Set | Captures | Clean roles (reference, variant reference, control) | Seeded |
|---|---|---|---|
| `r4/` (apartment and yard r4, the DEC-47 template) | 126 (1 unpaired: a set-aside hung launch) | 54 pass, 0 fail | 66 pass, 6 fail |
| `dec49-dec54/` (the DEC-49/50 batch, both families, and the DEC-54 rows) | 105 | 45 pass, 0 fail | 48 pass, 12 fail |

**Every failure** is CAL1 or D15, on each seed of each round: `doorway_fixed`'s goal region is walled off (seen 0.000, walls 1.0) by the
0.40 m door. Both rows fail other hard gates as well (`H.editmode_tests`, DM3), so enforcing the rule changes no row's verdict.

The new seeded view defect, CAL5, and the yard CAL4 run are in `artifacts/dec57-confirm-r1/`.

Files per set: `frames.jsonl` (each frame's measures), `summary.json` (the distributions, the exposure spread and the rule's verdicts by
role, with every failure), and `unpaired.txt`.
