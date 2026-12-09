# S3-B33: the apartment validation on the DEC-47 template (r4)

**Why it was run.** DEC-47 (PR #120, `main` d54566c) turns on the improved patch friction in the v2 template, which
changes how the Jackal's wheels grip. The template hash moves from **d44bac3d** (r3) to **5bd71117**
(`5bd71117371e96dac64198d6ab5f53518140ea0d180bf870976fdb12d0c4b947`). r4 re-runs every registry-gate row of the
apartment on that template, with r3's plans and r3's perturbed inputs, before Prereg-1.

- **Unchanged:** r1 to r3 stay as they were. r3 (`artifacts/apartment-validation-r3/`) is the perturbed evidence on
  d44bac3d.
- **Held out:** D12b (`validation-d12b-apt`), as in r3.

**What was run.** The audit lane (an AI agent acting as E2) ran this on the Linux worker on 2026-10-23, from **09:06 to
12:25** local time. The worker was shared with the other lanes, one run per lock hold.

- **Unit and job script:** unit `s3-reval-r4`, job script `s3-reval-r4.sh` in `~/.local/state/scenelab/lane-notes/e2-jobs/`,
  under the worker lock.
- **Run worktree:** the detached `~/Dev/projects/SceneLab-runs/reval-run` at **d54566c** (`main` with PR #120, DEC-47).
- **Command:** `scripts/stage3_apartment_validation.py run --runs <run> --root var/unity-v2/apt-val-r4 --episode-inputs v2`.
- **Each run:** a Build, one EditMode pass and three fresh PlayMode launches (DVC seeds 11, 22, 33).
- **Software and hardware:** Unity 6000.3.25f1, Vulkan, RTX 3060 Laptop. The machinery and verdict rules are r3's.

**The inputs** are r3's (the same EpisodeInputsV2 draws per seed; see r3's table).

- **Unity applied them:** on all 69 episodes of the 23 judged runs, each seed's receipt (`episode_receipt.json`) records
  exactly the spawn offsets, light gain and mover offsets in its `episode_inputs.json`.
- **The suite's exit code:** four rows ended with rc = 1, `apt-cal1-seeded`, `apt-cal2-seeded`, `apt-cal3-seeded` and
  `apt-d15-seeded`. These are the same rows as in r3, and the code is the detection itself. The seeded root fails a
  t = 0 EditMode named-gate test: no path from the spawn to the goal for CAL1, CAL2 and D15, spawn penetration for CAL3.
  PlayMode passed on all three seeds.

## Results (`validation_apartment.json`, `results.md`, `comparison.md`)

**No stop condition. Every row keeps its r3 verdict on the DEC-47 template.**

- **Detected on 3 of 3 perturbed seeds**, each with its clean control clean on 3 of 3: CAL1, CAL2, CAL3, D3, D4, D5, D6,
  D9, D10a, D10b, D14 and D15.
- **D8:** separated from its control on 3 of 3 seeds by DM4a.
- **Clean controls:** no hard gate fails on any.
- **Against r3** (`comparison.md`): every row's verdict is unchanged, and there are **0** clean runs whose hard failures
  changed.
- **As in r3:** CAL4 and D16 are not evaluated (they need the probe streams), D7's premise is not met on A02, and D1, D2,
  D11, D12a and D17 are not built in the apartment.

**What DEC-47 changed: D10b's margin is wider.** D10b is wheel friction 0.1 on the 15° ramp.

| | seed 11 | seed 22 | seed 33 | detected by |
|---|---|---|---|---|
| r3 (d44bac3d) | stalls 12.0 s, arrives at 12.1 s | stalls 11.3 s, arrives at 12.9 s | never arrives | `H.dyn_stuck` on 2 seeds, `H.dyn_arrival` on 1 |
| r4 (5bd71117) | never arrives (longest stall 0.38 s) | never arrives (0.88 s) | never arrives (0.26 s) | `H.dyn_arrival` on 3 |

Its clean control, `var-ramp15` (wheel friction 1.0), still arrives at 7.04 to 7.60 s, with no stall. The detection
no longer rests on a stall of a few seconds against the 3 s limit: the low-friction Jackal never reaches the goal at
all.

**Values that moved without a change of verdict** come from the measurement change in 11df477d (between r3's run commit
and d54566c: "LPI reports its normalised excess; `H.static_penetration` reads the built overlap at the effective spawn"):

- **D3 and D14:** `H.dyn_light_pose` now reports its excess. It was 50.5°, 54.9° and 50.0° (D3) and 34.6° (D14), where
  r3 reported 0 while the gate failed. A `light_pose` block (the worst angle and offset per light) is new in each seed's
  row.
- **CAL3:** `H.static_penetration` is 0.25 m on every seed, the built overlap at the effective spawn. r3 had 0.018,
  0.132 and 0.081 m.
- **D15:** the stalls are 3.98, 19.94 and 3.60 s (r3: 3.62, 18.36 and 13.2 s). It is still blocked at start on 3 of 3.

**Set aside:** none. No launch failed on the apartment in r4.

## Files

- `validation_apartment.json` (the table), `results.md`, `determinism.md`, `set_aside_runs.md`.
- `comparison.json` and `comparison.md`: r4 against r3, from `scripts/stage3_validation_compare.py`. The script's column
  header calls the old table "nominal"; here the old table (r3) is perturbed too.
- `runs/judged/<run>/`, as r3's. It holds `summary.json`, and per seed `episode_check.json`, `unity_gates.json`,
  `injection.json`, `episode_inputs.json` and `episode_receipt.json`, plus seed 11's telemetry, `navtrace.jsonl` and
  feet side file.
- `runs/runs_index.json`: the sha256 of every seed's telemetry.

The full run directories stay in the run worktree, under `var/unity-v2/apt-val-r4/`.

**Reproduce:**

```
scripts/stage3_apartment_validation.py table --root <run worktree>/var/unity-v2/apt-val-r4 ...
scripts/stage3_apartment_evidence.py --table validation_apartment.json --root <run worktree>/var/unity-v2/apt-val-r4 --out runs
scripts/stage3_validation_compare.py --old artifacts/apartment-validation-r3/validation_apartment.json --new artifacts/apartment-validation-r4/validation_apartment.json
```
