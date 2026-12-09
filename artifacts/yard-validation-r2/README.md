# S3-B34: the reference yard's validation with perturbations (r2)

**Why it was run.** Yard r1 (`artifacts/yard-validation-r1/`) ran its three seeds nominally: Unity had never applied
EpisodeInputsV2's perturbations (fixed in PR #108). Every "3 of 3 seeds" there is therefore three identical launches, not
the perturbed episodes that instrument validity asks for (05 §3). r2 re-runs every registry-gate row of the yard with the
whole EpisodeInputsV2. **r1 stays as it was**: it is the nominal evidence.

**What was run.** The E2 lane (an AI agent) ran this on the Linux worker on 2026-10-22 between **18:17 and 18:52** local
time:

* Unit `s3-reval-r1`, job script `~/.local/state/scenelab/lane-notes/e2-jobs/s3-reval-r1.sh`, under the worker lock, one
  run per lock hold.
* The detached run worktree `~/Dev/projects/SceneLab-runs/reval-run` at `7cc47dc`, on top of `main` 3e9fedc. That `main`
  includes PR #112 (`H.goal_relations`, the per-robot arrival deadline), PR #114 (the loaded centre of mass) and PR #115
  (the humanoid replay fix).
* Command: `scripts/stage3_apartment_validation.py --family street_yard_v1 run --runs <run> --root var/unity-v2/yard-val-r2
  --episode-inputs v2`.
* Each run is a Build, one EditMode pass and three fresh PlayMode launches. Software and hardware: Unity 6000.3.25f1,
  Vulkan, RTX 3060 Laptop. The template is `d44bac3d` for all 10 runs.
* The machinery and verdict rules are r1's.

**The inputs.** Each seed's `in/episode.json` is the whole EpisodeInputsV2 for the DVC seeds (05 §13). The draws are the
same in every run of a seed:

| Seed | Spawn (lateral, yaw) | Light gain | Pedestrian's start |
|---|---|---|---|
| 11 | -4.8 mm, +0.36° | 1.042 | -0.017 s |
| 22 | +45.8 mm, -2.16° | 0.952 | +0.249 s |
| 33 | +7.0 mm, +0.79° | 1.032 | -0.111 s |

**Unity applied them.** On all 30 episodes, the receipt (`runs/judged/<run>/seed_<n>/episode_receipt.json`) records
exactly the spawn offsets, gain and mover offsets that were given (checked per episode). The table records each run's
inputs (`episode_inputs` in each fixture and row).

## Results (`validation_yard.json`, `results.md`, `comparison.md`)

**No stop condition.** Every defect the yard's registry gates detect is detected on 3 of 3 perturbed seeds, and each one's
clean control is clean on 3 of 3:

* D3 (sun parented to the robot; LPI);
* D14 (sun attached to the turning pedestrian; LPI);
* D10a (payload centre of mass 0.6 m on a 20° ramp; tip-over);
* D10b (wheel friction 0.1 on a 15° ramp; arrival).

No hard gate fails on any clean run (`ref`, `var-pedturn`, `var-ramp15`, `var-ramp20`, `yard-d2-control`).
`comparison.md` lists, against r1, every row's verdict, detecting values and the clean runs whose hard failures changed:
**none**. D12a is held out and not run (05 §8.4).

**What the perturbations moved.** The verdicts did not change, but the values now differ between seeds; in r1 the three
seeds of a run were identical.

| Clean run | Arrival (s), now | r1 (nominal) | Peak tilt (degrees), now | r1 |
|---|---|---|---|---|
| `ref` | 24.90, 24.90, 24.92 | 24.92, 24.88, 24.92 | 11.5, 11.8, 12.1 | 12.1, 11.9, 12.1 |
| `var-pedturn` | 24.94, 24.90, 24.88 | 24.90 (3 seeds) | 11.6 to 11.9 | 11.5 |
| `var-ramp15` | 23.04, 23.08, 23.06 | 23.08 (3 seeds) | 11.2 to 11.6 | 11.3 |
| `var-ramp20` | 23.18, 23.14, 23.18 | 23.22, 23.18, 23.18 | 11.2 to 11.6 | 11.4 to 12.1 |
| `yard-d2-control` | 24.94, 24.88, 24.86 | 24.86 (3 seeds) | 11.5 to 12.3 | 12.0 |

`H.goal_relations` (PR #112, not in r1) passes on every episode. Robot and prop penetration are 0 on every clean episode.

**The per-task control bands** are each row's `control_bands`: the raw min and max of each detecting gate over the control's
three perturbed seeds. τ is left at 0 for the burn-in to set (DEC-39). For example, D10b's control `var-ramp15` arrives in
[23.04, 23.08] s, and D10a's control `var-ramp20` tilts at most [11.22, 11.62] degrees, against the seeded root's 180.

**The LPI bands say nothing.** E1's `H.dyn_light_pose` reports as its `value` only the largest translation. For the sun,
the translation is 0 by design (a directional light has no position), so the value is 0.0 on the controls and on the seeded
roots alike. The verdict comes from the turn (`passed`, `t_first_s`: D3 fails at 2.72 s on seed 11). A τ for LPI needs the
verifier to report the turn too. That is reported to the manager; nothing was changed here.

**D2 is now separated by DM1a, and stays "not evaluated"** until DM1a is promoted (05 §9.6). r1's D2 was not applied (the
template ignored `/lighting/urp` until PR #109). Here the spec's shadow settings are applied, and the receipts record them.

| Run | DM1a presence (seeds 11, 22, 33) |
|---|---|
| `yard-d2-seeded` (8 m) | **0.0, 0.0, 0.0** |
| `yard-d2-control` (25 m) | 0.898, 0.908, 0.901 |
| `ref` | 0.920, 0.966, 0.906 |
| `var-pedturn` | 0.915, 0.950, 0.927 |
| `var-ramp15` | 0.955, 0.952, 0.960 |
| `var-ramp20` | 0.950, 0.943, 0.945 |

Every clean yard episode is between 0.898 and 0.966, so the plan's 0.6 separates D2 on 3 of 3 perturbed seeds with no
false positive in the yard. The capture lane's nominal r5 read 0.0 against 0.943
(`artifacts/s3b30-capture-rest-r1/`). The table's wording for the row ("needs the probe streams (S3-B30)") predates PR #102.
What the row actually waits for is DM1a's promotion.

**Not built** (unchanged from r1, queued as the rest of S3-B34): D16 (a GoalSpec whose OB-SHADOW names the pedestrian),
RR1 (a gate in the fence line), and D6's outdoor slot R13 (a humanoid task).

## Determinism (`determinism.md`)

With perturbations, a run's three seeds are three different episodes, not replays. The table therefore reports determinism
as **not applicable** for every run (never "NO"). Determinism is the in-session replay test's
(`EpisodeTelemetryTests.Episode_ReplaysAreIdentical`, in the standing PlayMode suite), which passed on the reference yard in
the spec-apply audit (`artifacts/spec-apply-audit-r1/`).

## Set aside

None: every launch of the 10 runs succeeded first time.

## Files

* `validation_yard.json` (the table), `results.md`, `determinism.md`, `set_aside_runs.md` (empty).
* `comparison.json` and `comparison.md`: r2 against r1, from `scripts/stage3_validation_compare.py`.
* `runs/judged/<run>/`: `summary.json`; per seed `episode_check.json`, `unity_gates.json`, `episode_inputs.json` and
  `episode_receipt.json`; seed 11's telemetry and `navtrace.jsonl`.
* `runs/runs_index.json`: the sha256 of every seed's telemetry.

The full run directories stay in the run worktree, under `var/unity-v2/yard-val-r2/`.

**Reproduce** the table, the copy and the comparison:

```
scripts/stage3_apartment_validation.py --family street_yard_v1 table --root <run worktree>/var/unity-v2/yard-val-r2 ...
scripts/stage3_apartment_evidence.py --family street_yard_v1 ...
scripts/stage3_validation_compare.py --old artifacts/yard-validation-r1/validation_yard.json --new artifacts/yard-validation-r2/validation_yard.json
```
