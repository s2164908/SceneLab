# dec54-confirm-r1: the standing suite and the step rule's rows after DEC-54 (the swept circle)

Lane B (an AI agent), 25 Oct 2026.

**What was run.**

- **Unit and job:** `s3-laneb-dec54`, job script `~/.local/state/scenelab/lane-notes/lane-b-jobs/s3-laneb-dec54.sh`.
- **Run worktree:** `~/Dev/projects/SceneLab-runs/dec54-run`, detached at `ws-b/steprule-fix` **40f0a239**. That is `main` a56747e3, plus
  the step-rule test's per-step trace (0c91e8d), plus DEC-54.
- **Times:** 19:35:45 to 20:14:42, one run per worker-lock hold, with QUEUE lines carrying the pid token.
- **Software and hardware:** Unity 6000.3.25f1, Vulkan, RTX 3060 Laptop.
- **Seeds:** the perturbed seeds 11, 22 and 33 with `--episode-inputs v2`, as dec49-confirm-r1 and r4.
- **The comparison side** is dec49-confirm-r1 (`dec49-run/var/unity-v2/apt-val-dec49`: DEC-49, and DEC-50 as first built).

**Why.** The operator chose the swept circle for the step rule (DEC-54, 25 Oct). It amends how DEC-50 is implemented, not its wording.

- **The diagnosis:** `artifacts/steprule-diag-r1/`. The first implementation let a turn sweep a rear wheel back to the band's edge, and the
  rule chattered.
- **What this confirms:** the standing suite on the new rule, and the 6 rows on which the rule deferred a turn in dec49-confirm-r1.

**Files.**

- `suite/`: the standing suite's `summary.json`, `editmode.xml`, `playmode.xml` and `jackal_drive.json` (T4, T5, T7, the follower, the
  held-out swap, and the step rule with its trace). `step_rule_analysis.json` is from `artifacts/steprule-diag-r1/analyse.py`.
- `validation_apartment.json` and `results_apartment.md`: the validation script's `table` on this batch's root.
- `comparison.md` and `comparison.json`: from `analyse.py`. They give, per seed, the hard failures, the Jackal's least up_y and the
  `[step-rule]` deferrals, here and in dec49-confirm-r1.

## The standing suite: green

The suite ran on the apartment reference.

- **EditMode:** 60 of 60.
- **PlayMode:** **23 of 23**, including `StepRule_NoTurnInPlaceWithAWheelOnAThreshold_DrivesOffFirst`. On the DEC-50 commit PlayMode was 22
  of 23, and this test was the failure.
- **The step-rule test's report:** 0 turn steps with a wheel in the band, 1 engagement, least up_y 0.9918, arrived; the bare-floor run had 0
  engagements.
- **The trace:** after the turn starts, the closest wheel is 0.1674 m from the step (the band is 0.128 m), with no toggles. The 90° turn
  takes 94 steps, and the creep before it is 0.336 m of the 0.6 m budget.
- **The other tests:** T4 (turn heading error 1.60°, replays identical), T5, T7, the follower and the held-out swap pass.

## The 6 rows

The rows are those on which the rule engaged in dec49-confirm-r1: `var-store_route`, CAL1, D15, D10a seeded and control, and D10b.

**Every row keeps its dec49-confirm-r1 verdict on 3 of 3 seeds:**

- CAL1, D15, D10a and D10b are detected on 3 of 3 seeds.
- `var-store_route` and `apt-d10a-control` are clean on 3 of 3.

**Hard failures per seed are identical to dec49-confirm-r1 on 17 of 18 seeds.** The exception is **D15 seed 11**, which loses
`H.dyn_tipover`:

- **dec49-confirm-r1:** the Jackal tipped at the 0.40 m door (least up_y −0.19). That tip was new against r4, which ran before DEC-50.
- **Here:** it does not tip (least up_y 0.9998), and the seed's gate set is r4's again.
- **The verdict is unchanged:** D15 is still detected on the seed, by the same DM3 and EditMode gates.

**No clean row tips.** The least up_y on the clean rows is 0.9342 (`apt-d10a-control`, seed 11) and 0.9553 (`var-store_route`, seed 22).
D10a's seeded tip (up_y −1.0) is the defect, as before.

**Fewer deferrals** on CAL1, D15, D10a seeded and D10b:

| Row | Deferrals per seed (11, 22, 33): dec49 | DEC-54 |
|---|---|---|
| `var-store_route` | 1, 1, 1 | 1, 1, 1 |
| CAL1 | 2, 2, 2 | 0, 1, 1 |
| D15 | 0, 2, 0 | 0, 1, 0 |
| D10a seeded | 1, 1, 1 | 1, 1, 0 |
| D10a control | 0, 0, 1 | 0, 0, 1 |
| D10b | 0, 0, 3 | 0, 0, 0 |

**`DONE rc=1` is expected.** CAL1's and D15's holds return 1 because their seeded scenes fail the scene's EditMode tests
(`H.editmode_tests`), by design and as in r4 and dec49-confirm-r1. There was no hang and no infrastructure failure.

**Not re-run:** the rows on which the rule never engaged in dec49-confirm-r1 (the other 14 apartment rows and the 9 yard rows). The rule
changes behaviour only where it defers a turn, and those rows had no deferral.

## Re-judged on the merged head (26 Oct)

The runs were judged with `40f0a239`'s Python. Merging `main` (850e8633) into the branch changed `scripts/stage3_apartment_validation.py`
and `src/scenelab/verify_v2/shadows.py`, though no Unity file, so the stored episodes were judged again offline with `96ffac4a`'s code. No
Unity was launched.

- **How:** a copy of the root, with its `episode_check.json` files removed, went through the validation script's `table` in a checkout at
  `96ffac4a`.
- **Hard failures:** identical to this README's on **all 18 seeds** of the 6 rows.
- **The 6 rows' result lines:** unchanged.
- **What differs:** only the fixed notes of rows not run here. D1, D16 and D17 now cite operator item 4 (indoor shadows) instead of the
  probe streams.

Nothing in this batch's verdicts changes, so `validation_apartment.json` and `results_apartment.md` stay as first written.
