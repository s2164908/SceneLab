# S3-B34: the reference yard's validation on the DEC-47 template (r4)

**Why it was run.** DEC-47 (PR #120, `main` d54566c) turns on the improved patch friction in the v2 template. The template
hash moves from **d44bac3d** (r3) to **5bd71117** (`5bd71117371e96dac64198d6ab5f53518140ea0d180bf870976fdb12d0c4b947`).

- **Re-run:** every yard row that r3 ran, on that template, with r3's plans and r3's perturbed inputs.
- **RR6 as built:** it is run without retuning.
- **Held out, as in r3:** D12a (`validation-d12a-yard`) and RR2 (`validation-rr2-yard`).
- **Unchanged:** r1 to r3 stay as they were.

**What was run.** The audit lane (an AI agent acting as E2) ran this on the Linux worker on 2026-10-23. The batch
ran from **12:25 to 14:06**, and two repeats from **15:55 to 16:30** (local time).

- **Units and job script:** unit `s3-reval-r4`, then `s3-reval-r4-repeat` for the repeats, both from job script
  `s3-reval-r4.sh` in `~/.local/state/scenelab/lane-notes/e2-jobs/`. They ran under the worker lock, one run per hold,
  interleaved with the other lanes.
- **Run worktree:** the detached `~/Dev/projects/SceneLab-runs/reval-run` at **d54566c**.
- **Command:** `scripts/stage3_apartment_validation.py --family street_yard_v1 run --runs <run> --root var/unity-v2/yard-val-r4 --episode-inputs v2`.
- **Software and hardware:** Unity 6000.3.25f1, Vulkan, RTX 3060 Laptop.
- **Templates:** the Jackal runs are on 5bd71117. Each humanoid run has its own hash, because A02 is staged into it.

**Two launches hung and were repeated unchanged.** Both are documented in `fixtures/v2/street_yard_v1/revisions.json`
(`aside_runs`), and both are kept, with their workspace logs, under `runs/set_aside/yard-val-r4/`.

- **`var-humanoid.build-hang-first-attempt`** (12:34): the Build editor stalled after its initial asset refresh until the
  suite's 900 s timeout. No scene was built.
- **`yard-d2-control.playmode-hang-first-attempt`** (13:30): seed 11's episode ran, then seed 22's PlayMode editor stalled
  the same way until 900 s.
- **The cause:** the same hang as r3's apartment `var-ramp15` (the editor stops after "Unloading N Unused Serialized
  files" and never starts its task). It is the editor, not the scene: the fixtures were not changed, and both repeats
  passed. Lane C is making these hangs a counted infrastructure reason, with a watchdog.

**Unity applied the inputs:** on all 57 episodes of the 19 judged runs, each seed's receipt records exactly the spawn
offsets, light gain and mover offsets in its `episode_inputs.json`.

## Results (`validation_yard.json`, `results.md`, `comparison.md`)

**No stop condition. Every row keeps its r3 verdict except RR6, which is now detected.** Against r3 (`comparison.md`),
**0** clean runs changed their hard failures.

| Row | Fixture | r4 | r3 |
|---|---|---|---|
| D3, D14, D10a | | recall 3 of 3 seeds; controls clean 3 of 3 | the same |
| D10b | `ramp15` | recall 3 of 3 seeds (`H.dyn_arrival`) | the same |
| RR1 (D4's mechanism) | `gate` | recall 3 of 3 seeds; control clean 3 of 3 | the same |
| **RR6** (D10b's mechanism) | `ramp10` | **recall 3 of 3 seeds** (`H.dyn_arrival`); control clean 3 of 3 (arrival 23.08 to 23.12 s) | premise not met: recall 0 of 3 |
| D2, D16 | | not evaluated (DM1a soft); the seeded value is 0.0 on 3 of 3 | the same |
| RR7 (D2's mechanism) | `humanoid` | blocked, not validated: the humanoid host's clean control fails the feet gates | the same |
| D6 / R13, RR3 | | not built: blocked (the humanoid host) | the same |
| D12a, RR2 | | held out, not run | the same |

**RR6 is detected on the DEC-47 template.** RR6 is wheel friction 0.1 on the 10° ramp.

- **r3, on d44bac3d:** the Jackal out-climbed friction 0.1 at full speed, so the row was recorded as "premise not met"
  and counted in no gate's recall (the manager's decision (a) of 22 Oct: no fixture change, no tuning).
- **r4, with the improved patch friction:** on all three seeds the seeded Jackal never reaches the goal
  (`H.dyn_arrival`). Because it never climbs, its OB-MOVE and OB-PROX fail too. Its clean control, `var-ramp10` (friction
  1.0), arrives at 23.1 s on every seed.
- **The note is gone:** the `premise_not_met` note is removed from `scripts/stage3_yard_defects.py` and from the
  fixtures manifest. No fixture changed: `--check` passes, and only that manifest line went. RR6 now counts in the gate
  matrix's recall. Lane B's flip experiment predicted 3 of 3.

**What else moved, without a change of verdict:**

- **D10b (15°):** never arrives, as in r3. Its longest stall is now 0.22 to 0.48 s (r3: 0.88 to 0.92 s). It now also
  fails OB-MOVE and OB-PROX, as RR6 does, because it never gets far enough up to meet them.
- **RR1:** the closing gate still stops the Jackal: `H.dyn_arrival`, `H.dyn_robot_penetration` and `H.dyn_tipover` fail on
  3 of 3. It no longer stalls for 9 to 11 s, though: its longest stall is 0.98 to 1.22 s, so `H.dyn_stuck` no longer
  fails.
- **D3 and D14:** `H.dyn_light_pose` now reports its excess. It was 82 to 86° (D3) and 30.6° (D14), where r3 reported 0
  while the gate failed. This is the measurement change in 11df477d, as in the apartment.

**The humanoid curb rows are a known open item, unchanged.** On 3 of 3 perturbed seeds the humanoid host's clean control
(`var-humanoid`, and `yard-rr7-control` on the same scene) fails two hard gates, with the same values as r3 to the
micrometre:

- `H.dyn_foot_penetration`: 0.0646, 0.0614 and 0.0648 m;
- `H.foot_floor_contact`: 0.02135 m.

DEC-47 does not touch it: A02 is kinematic. It stays blocked and with the operator (the manager's decision of 22 Oct).

## Files

- `validation_yard.json` (the table), `results.md`, `determinism.md`, `set_aside_runs.md`.
- `comparison.json` and `comparison.md`: r4 against r3, from `scripts/stage3_validation_compare.py`. The script's column
  header calls the old table "nominal"; here the old table (r3) is perturbed too.
- `runs/judged/<run>/`, as r3's, and `runs/set_aside/yard-val-r4/<run>/`, the two hung first attempts with their
  `workspace_out/` logs.
- `runs/runs_index.json`: the sha256 of every seed's telemetry.

The full run directories stay in the run worktree, under `var/unity-v2/yard-val-r4/`.

**Reproduce:**

```
scripts/stage3_apartment_validation.py --family street_yard_v1 table --root <run worktree>/var/unity-v2/yard-val-r4 ...
scripts/stage3_apartment_evidence.py --family street_yard_v1 --table validation_yard.json --root <run worktree>/var/unity-v2/yard-val-r4 --out runs
scripts/stage3_validation_compare.py --old artifacts/yard-validation-r3/validation_yard.json --new artifacts/yard-validation-r4/validation_yard.json
```
