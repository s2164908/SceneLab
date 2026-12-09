# capture-rows-r1: S3-B33's capture-based rows (CAL4 in both families; D1 and D17 in the yard)

Lane D (an AI agent), Sun 25 Oct 2026, on the Linux worker under the worker lock.

**The run:**

- **Unit** `s3-laned-caprows`, run from the job script `~/.local/state/scenelab/lane-notes/lane-d-jobs/val.sh`.
- **Run worktree:** `~/Dev/projects/SceneLab-runs/laned-run`, detached at `ws-a/capture-rows` 9dbbec85.
- **Template:** `template_sha256` 387673dd…, the same as `main` a56747e3.
- **Seeds:** perturbed seeds 11, 22 and 33 (`--episode-inputs v2`, as r4 and the DEC-49/50 confirmation). Each
  seed's `episode_receipt.json` records the applied inputs.
- **Times:** 14:19 to 14:34. Four runs, every one with build, EditMode and 3 of 3 PlayMode launches passing, and no
  editor hang.

**The controls** are copies of lane B's clean `ref` runs from `artifacts/dec49-confirm-r1/`
(`dec49-run/var/unity-v2/{apt,yard}-val-dec49/ref`, 23 Oct): the same template, the same perturbed seeds, and the
reference spec, unchanged since. Each family's one-field control is the reference itself.

**What the plan asked:** a seeded root detected on 3 of 3 seeds, with a clean control clean on 3 of 3. **None of
these detecting gates is a hard gate yet:**

- `H.exposure_window` has no window until its calibration (05 §11.3: G2a for the apartment, G2b for the yard);
- DM1a and DM1b are soft until promoted (05 §9.6).

So each row is "not evaluated" in the table, never "passed", and records its measured values. The separation below is
the evidence for the calibration and the promotion.

## Results

| Row | Seeded (3 seeds) | Control `ref` (3 seeds) | Hard gates |
|---|---|---|---|
| **CAL4, apartment** (`apt-cal4`, `fixed_ev` 0 → 3.5) | Canonical exposure medians at least **3.445 EV** from the control's median on every required view: `doorway_fixed` +3.445 to +3.541, `room_fixed` +3.468 to +3.931, `chase` +3.472 to +5.0 | Within 0.055 EV (`doorway_fixed`), 0.431 EV (`room_fixed`) and 1.5 EV (`chase`) of its own median | No hard failure in either run (no hard gate reads exposure) |
| **CAL4, yard** (`yard-cal4`, `fixed_ev` 0.5 → 4.0) | At least **3.292 EV** from the control's median: `gate_fixed` +3.427 to +3.531, `yard_fixed` +3.422 to +3.509, `chase` +3.292 to +4.653 | Within 0.073, 0.078 and 1.153 EV | None in either run |
| **D1, yard** (`yard-d1`, the `d1` hook: every robot renderer casts no shadow) | DM1a (`H.dyn_shadow_presence`) **0.0** on 3 of 3 | 0.948, 0.930, 0.902 | None in either run; DM1a is the only gate that fails, and it is soft |
| **D17, yard** (`yard-d17`, the `d17:10,17` hook: an invisible 1.0 × 1.5 × 1.0 m shadows-only box 3 m off the route) | DM1b (`H.dyn_shadow_ghost`) **0.0598, 0.0580, 0.0587** on 3 of 3 (limit 0.02) | 0.0 on 3 of 3 | None in either run; DM1b is the only gate that fails, and it is soft |

**Reading the results:**

- **CAL4:** the exposure statistic is 05 §11.3's median linear luminance of the EXR over each required view's
  aimed-at floor region, at the 9 canonical frames (`capture_frames.view_regions`). It separates +3.5 EV from every
  control frame on every view, in both families. Any per-view window between the control's spread and the seeded
  minimum works.
  - The fixed cameras' clean spread is under 0.08 EV (from the perturbed light gain).
  - `chase`'s spread is wider, 1.15 to 1.5 EV, because the region under the moving rig changes content over time
    (t = 0 against t = 10 and 20).
  - So a per-view window for `chase` of about ±1.5 to ±3.3 EV around the reference median would separate it.
    Choosing k is the G2a/G2b calibration, not done here.
- **D1:** the robot's shadow is gone on every measured sample, as in S3-B30's r1 (nominal seeds, before the visual-mesh
  fix). The clean Jackal reads 0.90 to 0.95 at the lowest, clearing the plan's 0.6.
- **D17:** the ghost share is 5.8 to 6.0%, three times the plan's 2% limit, against 0.0 on every clean seed. S3-B30's r1
  measured 3.6% (chase) and 2.3% (stream B) with the same box. That was before rig (a), the visual-mesh fix and the
  spec's URP shadow settings were applied, so the two numbers come from different templates.

**Not built in the apartment, by the manager's plan of 25 Oct:** D1, D16 and D17 wait on operator item 4 (rendered
shadows indoors, G1c). DM1 reads the sun's shadows only, and wall shadows cover the reference apartment's floor, so
DM1a measures nothing there. The apartment's built fixture `apt-d16` is listed as deferred, not as not run. The yard's
D16 (`yard-d16`) is in `artifacts/yard-validation-r4/`: DM1a 0.0 seeded on 3 of 3, against 0.897 to 0.927 on
`var-pedshade`.

## A first attempt that is not a result

At 13:49 the same unit (then `s3-laned-cal4`) started `apt-cal4-seeded` and `yard-cal4-seeded`. Both failed within
seconds because display `:2` had been removed at 13:19 (the operator's disk maintenance): Unity could not open the
display, nothing was built and no EditMode report exists. That is an **environment failure, not a CAL4 result.** The two
directories held only that summary and the editor log. They were removed before the runs here.

## Files

- `validation_apartment.json` and `validation_yard.json`: the validation script's `table` over this batch's roots, with
  the CAL4 rows' `exposure` blocks and the soft rows' `detecting_values_per_seed`. Rows from other batches read "not
  run" here; their evidence is `artifacts/dec49-confirm-r1/` and `artifacts/{apartment,yard}-validation-r4/`.
- `results.md`: this batch's rows, from the script's results table.
- `runs/`: compact evidence from `scripts/stage3_apartment_evidence.py`, one subdirectory per family:
  - per run, `summary.json`;
  - per seed, `episode_check.json`, `unity_gates.json`, `injection.json`, the episode inputs and `episode_receipt.json`;
  - seed 11's telemetry.

  The EXRs stay in the run worktree.
