# Re-check of the recorded episodes after two gate-value changes (r1, 22 Oct 2026)

**What changed** (E1's verifier, lane A, an AI agent; both proposals approved by the manager on 22 Oct; contract §13):

* **`H.dyn_light_pose` (LPI).**
  * Before: the value was the worst displacement in metres, which is 0 for the sun by design. D3 and D14 therefore read 0 on their seeded roots, inside the clean control's band [0, 0].
  * Now: the value is the worst normalised excess, max(moved / 0.01 m, turned / 0.5°), against 1.0, unit `ratio`.
  * The verdict rule is unchanged.
* **`H.static_penetration`.**
  * Before: the value was the pre-roll's deepest measured penetration, taken after physics had already pushed a built-in overlap apart.
  * Now: the value is the larger of two parts.
    * The built scene's box overlap before any physics step: the shared pre-check's rule (1), with robots at the episode's `effective_spawn`.
    * The measured pre-roll depth.
  * The limit is unchanged: 0.01 m.

**How.** `scripts/stage3_gate_value_recheck.py` loads the verifier of `8781b66` (before) beside the new one (after). It runs both on the same inputs for every recorded episode and lists every value and verdict change of any gate. Nothing under the run roots was written.

* **Inputs.**
  * Spec and catalogue: the versions whose sha256 the suite recorded, found among every version in the repository's history.
  * GoalSpec: the summary's goal path, or for older summaries the validation plan's goal for that run, at the run's commit.
  * Episode inputs: `seed_<n>/episode_inputs.json`.
* **Not evaluated:** DM1a and DM1b (no shadow verdict was passed to either side; neither gate changed).
* **Agreement with the recorded checks:** on 267 episodes the run's recorded `episode_check.json` exists, and its values for both gates equal the old verifier's on all 267, so the inputs are the ones the runs were judged with. The other 20 audit episodes have no recorded check.

```bash
uv run --frozen python scripts/stage3_gate_value_recheck.py --old-commit 8781b66 --out artifacts/gate-value-recheck-r1 \
  --root <runs>/archive/2026-10-22/s3-radius-run/var/unity-v2/val-r455=afedfd6 \
  --root <runs>/archive/2026-10-22/s3-radius-run/var/unity-v2/val-r7=afedfd6 \
  --root <runs>/archive/2026-10-22/s3-radius-run8/var/unity-v2/val-r8=3f29d97 \
  --root <runs>/archive/2026-10-22/s3-radius-run8/var/unity-v2/val-r9=3f29d97 \
  --root <runs>/archive/2026-10-22/s3-radius-run8/var/unity-v2/val-d6=3f29d97 \
  --root <runs>/archive/2026-10-22/s3-radius-run9/var/unity-v2/val-d6b=606ac67 \
  --root <runs>/reval-run/var/unity-v2/apt-val-r3=7cc47dc \
  --root <runs>/archive/2026-10-22/s3-yard-run/var/unity-v2/yard-val-r1=dc7dd3e \
  --root <runs>/archive/2026-10-22/s3-yard-run2/var/unity-v2/yard-val-r1-d14=dfaf92d \
  --root <runs>/reval-run/var/unity-v2/yard-val-r2=7cc47dc \
  --root <runs>/reval-run/var/unity-v2/yard-val-r3=0e43fc7 \
  --root <runs>/archive/2026-10-22/spec-apply-run/var/unity-v2/spec-apply-r1=97e08db \
  --root <runs>/archive/2026-10-22/spec-apply-run/var/unity-v2/spec-apply-r2=97e08db \
  --root <runs>/archive/2026-10-22/spec-apply-run/var/unity-v2/spec-apply-com-r1/apartment_v1=97e08db \
  --root <runs>/archive/2026-10-22/spec-apply-run/var/unity-v2/spec-apply-com-r1/street_yard_v1=97e08db \
  --root <runs>/archive/2026-10-22/spec-apply-run/var/unity-v2/spec-apply-diag-r1=97e08db \
  --root <runs>/archive/2026-10-22/spec-apply-main/var/unity-v2/spec-apply-diag-r1=a17ff4f \
  --root <runs>/archive/2026-10-22/spec-apply-main/var/unity-v2/spec-apply-diag-r2=a17ff4f
```

`<runs>` is `~/Dev/projects/SceneLab-runs`.

The roots cover:

* apartment r2 (`val-*`, nominal seeds);
* apartment r3 (`apt-val-r3`, perturbed);
* yard r1 (`yard-val-r1`, `-d14`, nominal);
* yard r2 (`yard-val-r2`, perturbed);
* the yard root `yard-val-r3` as it stood at 22 Oct evening (9 runs; the run worktree was at `0e43fc7`);
* the spec-apply audit's runs.

Apartment r1 (radius 0.36 m, superseded) was not re-checked.

## Result

287 episodes, 0 errors.

* **Verdict flips: none**, in any gate, clean or seeded. **No value changed outside the two gates.**
* **The over-coverage risk did not materialise:** no clean run has any built box overlap (deepest 0.0 m). Every static-penetration value of a clean run is unchanged (its measured part).
* **LPI** changed value on 24 episodes, all D3 and D14 seeded roots, and every one fails before and after:

  | Fixture | Before | After |
  |---|---|---|
  | apartment D3 | 0 m | 50.0 to 56.6 (the sun turns 25.0 to 28.3°) |
  | apartment D14 | 0 m | 34.6 (17.3°) |
  | yard D3 | 0 m | 82.0 to 87.4 (41.0 to 43.7°) |
  | yard D14 | 0 m | 30.6 (15.3°) |

  Every clean run reads 0 m and 0° on every fixed light. The clean bands stay [0, 0] (now in ratio), and the seeded roots are now outside them.
* **`H.static_penetration`** changed value on 3 episodes, CAL3 in apartment r3 (perturbed): before 0.017572 / 0.132202 / 0.081112 m, now 0.25 m. It fails before and after.
  * The built part is 0.25 m on every CAL3 run, capped by the vertical overlap (the Jackal is 0.25 m high; `cart_01` and `jackal_0`).
  * On the nominal r2 seeds the measured 0.262268 m stays the larger, so the value is unchanged there.

The per-episode list is `changes.md`, and everything is in `recheck.json`: for each episode both reports' changes, the hard failures and DVC before and after, the static parts (built, its pair, measured), LPI's metres and degrees per light, and the agreement with the recorded check.

## Notes

* Three audit runs (`spec-apply-r2`: `apt-canonical`, `apt-headlamp`, `yard-canonical`) recorded a catalogue hash that matches no version of `fixtures/v2/catalogues/*_dev.json` in the history. They were re-checked with the file at the run's commit, `97e08db`, and are flagged in `recheck.json` (`recorded_hashes_matched`). Their values did not change.
* "Clean" is a run whose name does not contain `seeded`. The audit's `apt-d10a` is a seeded root under that name; it has no change either way.
* The committed validation tables (`apartment-validation-r2/-r3`, `yard-validation-r1/-r2`) are not regenerated. Their LPI values are in metres, from the verifier they were judged with. A table rebuilt after this change shows the ratios above and, per seed, `light_pose` (metres and degrees).
