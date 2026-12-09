# S3-B33: the apartment validation with perturbations (r3)

**Why it was run.** Apartment r2 (`artifacts/apartment-validation-r2/`) ran its three seeds nominally: Unity had never
applied EpisodeInputsV2's perturbations (fixed in PR #108). Every "3 of 3 seeds" there is therefore three identical
launches, not the perturbed episodes that instrument validity asks for (05 §3). r3 re-runs every registry-gate row of the
apartment with the whole EpisodeInputsV2, before G1c. **r1 and r2 stay as they were**: they are the nominal evidence at
the 0.36 m and 0.455 m radii.

**What was run.** The E2 lane (an AI agent) ran this on the Linux worker on 2026-10-22, from **16:47 to 18:17**, with two
unchanged repeats from **18:52 to 18:59** (local time):

* Units `s3-reval-r1` and `s3-reval-r2`, job scripts `s3-reval-r1.sh` and `s3-reval-r2.sh` in
  `~/.local/state/scenelab/lane-notes/e2-jobs/`, under the worker lock, one run per lock hold.
* The detached run worktree `~/Dev/projects/SceneLab-runs/reval-run` at `7cc47dc`, on top of `main` 3e9fedc. That `main`
  includes PR #112 (`H.goal_relations`, the per-robot arrival deadline), PR #114 (the loaded centre of mass) and PR #115
  (the humanoid replay fix).
* Command: `scripts/stage3_apartment_validation.py run --runs <run> --root var/unity-v2/apt-val-r3 --episode-inputs v2`.
* Each run is a Build, one EditMode pass and three fresh PlayMode launches. Software and hardware: Unity 6000.3.25f1,
  Vulkan, RTX 3060 Laptop.
* The machinery and verdict rules are r1's.
* As planned, the held-out D12b (`validation-d12b-apt`) is not run. D1 and D17 are not in the plan (not built).

**The inputs.** Each seed's `in/episode.json` is the whole EpisodeInputsV2 for the DVC seeds (05 §13). The draws are the
same in every run of a seed, and the same as the yard's:

| Seed | Spawn (lateral, yaw) | Light gain | Cart's start | Store door's start |
|---|---|---|---|---|
| 11 | -4.8 mm, +0.36° | 1.042 | -0.017 s | +0.004 s |
| 22 | +45.8 mm, -2.16° | 0.952 | +0.249 s | -0.158 s |
| 33 | +7.0 mm, +0.79° | 1.032 | -0.111 s | +0.076 s |

**Unity applied them.** On all 69 episodes of the 23 judged runs, the receipt
(`runs/judged/<run>/seed_<n>/episode_receipt.json`) records exactly the spawn offsets, gain and mover offsets that were given
(checked per episode). The table records each run's inputs (`episode_inputs` in each fixture and row).

## Results (`validation_apartment.json`, `results.md`, `comparison.md`)

**No stop condition. Every row keeps its r2 verdict under perturbation.** Each defect the registry gates detect is detected
on 3 of 3 perturbed seeds, and its clean control is clean on 3 of 3:

* the calibration rows: CAL1, CAL2, CAL3;
* D3, D4, D5, D6, D9, D10a, D10b, D14, D15;
* D8, by DM4a: separated from its control on 3 of 3 seeds, by a factor of 4.29 to 5.37.

No hard gate fails on any clean control. `comparison.md` lists, against r2, every row's verdict, detecting values and the
clean runs whose hard failures changed: **none**.

The rest are as in r2:

* CAL4 and D16 are "not evaluated" (CAL4 needs the canonical EXR; D16 needs a GoalSpec whose OB-SHADOW names the cart).
* D7's premise is not met on A02.
* D1, D2, D11, D12a and D17 are not built in the apartment.

**Where a detection changed its footing** (the verdicts did not change):

* **D10b** (wheel friction 0.1 on the 15° ramp):
  * In r2 it was detected by `H.dyn_stuck` alone on all three seeds, at 3.18 s against the 3.0 s limit (a 0.18 s margin).
  * Now seeds 11 and 22 stall for 12.0 and 11.3 s, then arrive (12.1 and 12.9 s, inside the deadline), so `H.dyn_stuck`
    fails.
  * Seed 33 never arrives (`H.dyn_arrival`) and never stalls for more than 0.26 s.
  * So recall holds, but by a different gate on seed 33.
  * Note (23 Oct, the manager's decision): DM3 stuck reads instantaneous speed (05 §11), so a Jackal spinning on the ramp
    is detected by arrival, not stuck. Arrival is D10b's effective detector until DM6 exists (`artifacts/dm3-stuck-offline-r1/`).
* **CAL3** (spawn interpenetration):
  * `H.static_penetration` reads 17.6, 132 and 81 mm, against r2's 262 mm on every seed and the 10 mm limit.
  * E1's gate takes the deepest `robot_max_pen_m` in the pre-roll telemetry. That is measured after physics has started
    pushing the Jackal out of the overlap, not the spec's overlap. So a few millimetres of spawn offset move it by up to
    245 mm.
  * Seed 11 clears the limit by 7.6 mm. `H.dyn_blocked_at_start` and the EditMode tests also fail on every seed, so CAL3's
    recall does not rest on that margin.
* **D15**: still detected on all three seeds by `H.dyn_blocked_at_start`, arrival and stuck. Stuck is now 3.6, 18.4 and
  13.2 s, against r2's 11.4 s.
* **D10a**: it tips over at 180, 180 and 179.9°.
* **D8**: the clean control's DM4a ratio moves on seed 22 (0.233 against 0.186), so the separation factor there is 4.29.

**What the perturbations moved on the clean runs.** The verdicts did not change, but the values now differ between seeds;
in r2 the three seeds of a run were identical. The tip-over limit is 45°.

| Clean run | Arrival (s), now | r2 (nominal) | Peak tilt (degrees), now | r2 |
|---|---|---|---|---|
| `ref` | 7.04, 7.60, 8.36 | 7.04 | 12.4, 10.7, 9.8 | 10.8 |
| `var-cart_parks` (D6's control) | 11.48, 12.96, 11.62 | 12.00 | 14.3, 11.8, 10.6 | 10.8 |
| `var-chair_route` (D5's) | 7.64, 8.18, 7.64 | 7.64 | 11.1, 11.0, 11.9 | 10.5 to 11.6 |
| `var-store_route` (D4's) | 18.86, 16.18, 15.38 | 18.82 | 17.6, 12.9, 9.3 | 9.0 |
| `var-ramp15` (D10b's) | 7.02, 7.54, 8.32 | 7.02 | 10.7, 11.4, 10.9 | 10.4 |
| `apt-d10a-control` | 7.08, 7.62, 8.20 | 7.08 | 10.9, 10.5, 10.6 | 11.1 |
| `var-humanoid` (D8's and D9's) | 2.94 on 3 seeds | 2.94 | - | - |

`H.goal_relations` passes on every clean episode.

**`var-ramp20` fails, as it did nominally.** It fails arrival, stuck and tip-over on 3 of 3 seeds (tilt 168 to 176°,
against 156° in r2). It is the 0.3 m payload variant that tips on the 20° ramp: a known result (S3-B25; the spec-apply
audit's re-run). It is no row's control: D10a's control is `apt-d10a-control`.

**The per-task control bands** are each row's `control_bands`: the raw min and max of each detecting gate over the control's
three perturbed seeds. Each band covers only the gates its row detects by. τ is left at 0 for the burn-in to set (DEC-39).
Examples:

* the reference's arrival: [7.04, 8.36] s;
* D4's control: [15.38, 18.86] s;
* D5's control (`var-chair_route`): [7.64, 8.18] s;
* D10a's control tilts [10.52, 10.92]°;
* D9's control's foot penetration: [-10.2, -8.6] mm.

The LPI rows (D3, D14) have a band of [0, 0] that says nothing. E1's `H.dyn_light_pose` reports as its `value` only the
largest translation, and that is 0 for the sun by design. The verdict comes from the turn. A τ for LPI needs the verifier
to report the turn too; that is reported to the manager, and nothing was changed here.

## Determinism (`determinism.md`)

With perturbations, a run's three seeds are three different episodes, not replays. The table therefore reports determinism
as **not applicable** for every run (never "NO"). Determinism is the in-session replay test's
(`EpisodeTelemetryTests.Episode_ReplaysAreIdentical`, in the standing PlayMode suite):

* it passes on the reference apartment (`artifacts/spec-apply-audit-r1/`);
* it passes on the humanoid variant since PR #115 (`artifacts/humanoid-replay-diag-r1/`).

r2's "NO" for `var-humanoid` and `apt-d9-seeded` was the `prop_max_pen_m` column that PR #115 took out of the hash.

## What each judged run ran on

| Runs | Template (sha256, first 8) |
|---|---|
| The 20 Jackal runs (the reference, the calibration fixtures, D3, D4, D5, D6, D10a, D10b, D14, D15, D16 and their controls) | `d44bac3d` |
| The 3 humanoid runs (`var-humanoid`, `apt-d9-seeded`, `unity-d8-seeded`) | `fec1157f`, `6691d9b4`, `c2c1869f`: A02 staged into the template (DEC-40), so each hash includes the imported avatar |

## Set aside (`set_aside_runs.md`)

Two launches failed on the editor, not the scene. Both were repeated unchanged after the batch, and both are documented in
`fixtures/v2/apartment_v1/revisions.json` (`aside_runs`):

* **`var-ramp15.editmode-hang-first-attempt`:** the Build passed, then the EditMode editor stalled after its initial asset
  refresh until the suite stopped it at 900 s. No test ran, and no other lane held the worker. The directory keeps the
  workspace's build receipt, build phases and `editmode.log`. Since 23 Oct (added after lane C's hang scan) it also keeps
  the rest of the workspace's logs, in `runs/set_aside/apt-val-r3/var-ramp15.editmode-hang-first-attempt/`, as a hung
  launch (`HUNG_LAUNCH.md`), and the workspace has been removed.
* **`apt-d10b-seeded.editor-flake-first-attempt`:** the editor build backend's "closed pipe" flake, 18 s into the Build.

## Files

* `validation_apartment.json` (the table), `results.md`, `determinism.md`, `set_aside_runs.md`.
* `comparison.json` and `comparison.md`: r3 against r2, from `scripts/stage3_validation_compare.py`.
* `runs/judged/<run>/` and `runs/set_aside/<root>/<run>/`: `summary.json`; per seed `episode_check.json`, `unity_gates.json`,
  `injection.json` (the Unity-side faults), `episode_inputs.json` and `episode_receipt.json`; seed 11's telemetry,
  `navtrace.jsonl` and feet side file.
* `runs/runs_index.json`: the sha256 of every seed's telemetry.

The full run directories stay in the run worktree, under `var/unity-v2/apt-val-r3/`.

**Reproduce** the table, the copy and the comparison:

```
scripts/stage3_apartment_validation.py table --root <run worktree>/var/unity-v2/apt-val-r3 ...
scripts/stage3_apartment_evidence.py ...
scripts/stage3_validation_compare.py --old artifacts/apartment-validation-r2/validation_apartment.json --new artifacts/apartment-validation-r3/validation_apartment.json
```
