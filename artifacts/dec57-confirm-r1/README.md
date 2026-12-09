# dec57-confirm-r1: the required-view gate enforced (DEC-57), its validation rows on Unity

Lane B (an AI agent), 26 Oct 2026.

**Why.** The operator adopted the required-view rule as DEC-57 (26 Oct, bundle item 5: RV-1 and RV-2, the nine labels unchanged, no
template fix). The rule is in `docs/stage3/required_view_gate_proposal.md`.

**The code:** `ws-b/dec57-required-view` **a27e3158**, branched from the manager's train (b) `mgr/stage3-2026-10-26a` dfd49e8c.

- `H.required_views` is enforced. Its registry entry carries the thresholds: share 0.25; `min_region_px` 200; `chase_min_robot_px` 1000;
  `chase_min_frames` 2.
- `capture_frames` reads the rule from that entry, and the switch is gone. `TestProfiles.cs` is regenerated from the registry, so the
  template hash moves (here `57a07387…`).
- `scripts/unity_v2_episode_check.py` computes the gate (it passed True before) and writes each view's verdict.

**What was run.**

- **Unit and job:** `s3-laneb-dec57`, job script `~/.local/state/scenelab/lane-notes/lane-b-jobs/s3-laneb-dec57.sh`.
- **Run worktree:** `~/Dev/projects/SceneLab-runs/dec57-run`, detached at a27e3158.
- **Times:** 06:37 to 06:54, one run per worker-lock hold, every run rc = 0.
- **Software and hardware:** Unity 6000.3.25f1, Vulkan, RTX 3060 Laptop.
- **Seeds:** perturbed seeds 11, 22 and 33 with `--episode-inputs v2`, as r4 and the DEC-49/50/54 batches.
- **The rows** (the ones the proposal named): CAL5, the seeded view defect, which lowers `door_living`'s head from 2.1 m to 1.0 m (one
  field), and the yard's CAL4 (`fixed_ev` 0.5 → 4.0). Each family's clean control is its reference.

**Files.**

- `validation_apartment.json`, `results_apartment.md`, `validation_yard.json`, `results_yard.md`: the validation script's `table`
  (a27e3158's code, the gate enforced) over this batch's roots.
- `required_views_per_seed.json`: each seed's hard failures and `H.required_views` verdict, with every view's measures.

## Results

| Row | Seeds | Hard failures | `H.required_views`, per view |
|---|---|---|---|
| **CAL5** (`apt-cal5-seeded`) | 11, 22, 33 | **`H.required_views` only** | `doorway_fixed` **fails**: seen 0.0 of its 5,984 px goal region, walls 1.0. `room_fixed` passes (seen 1.0 of 66,111 px). `chase` passes (robot 7,629 to 7,632 px in 3 of 3 frames) |
| Apartment `ref` (CAL5's control) | 11, 22, 33 | none | passes: `doorway_fixed` 0.937, `room_fixed` 1.0, `chase` 3 of 3 |
| **Yard CAL4** (`yard-cal4-seeded`) | 11, 22, 33 | none | passes: `gate_fixed` 1.0 of 1,254 px, `yard_fixed` 1.0 of 6,421 px, `chase` 3 of 3 |
| Yard `ref` (CAL4's control) | 11, 22, 33 | none | passes, the same as CAL4 |

**What the rows show.**

- **CAL5 is detected on 3 of 3 seeds with its control clean on 3 of 3** (`results_apartment.md`: "recall 3 of 3 seeds", `ref` 3 of 3).
  - The required-view gate is the only gate that fails, so the robot's route is not blocked. The lowered door head walls off the doorway
    view (the camera's rays cross the doorway at 1.2 to 1.3 m) and leaves the 0.3 m-tall agent's path open, as the proposal predicted.
  - The gate is now validated by a seeded defect that targets it.
- **The yard CAL4 run passes the gate on 3 of 3, as does its control.** Exposure does not hide a view: the mask is drawn by label, not by
  light.
- **CAL4's own gate, `H.exposure_window`, has no window yet** (05 §11.3; its calibration is G2a/G2b), so the row is "not evaluated".
  The canonical medians separate as in `artifacts/capture-rows-r1/`. The seeded run sits at least 3.298 EV (`chase`), 3.427 EV
  (`gate_fixed`) and 3.422 EV (`yard_fixed`) from the control's median, and the control lies within 1.159, 0.073 and 0.078 EV.
- **The apartment reference's `doorway_fixed`** reads 0.937, the DEC-49 doorway's share (`artifacts/dec49-confirm-r1/`), against the 0.25
  threshold.

## The enforced rule on every stored capture since r1 (offline)

`artifacts/required-view-calibration-r2/` applies the same rule with `scripts/required_view_calibration.py`, on a27e3158's code, to every
validation capture recorded since calibration r1. No Unity was launched.

- **The captures:** r4 (`r4/`: 126 captures, both families) and the DEC-49/50 and DEC-54 batches (`dec49-dec54/`: 105 captures).
- **Clean captures:** every reference, variant reference and control passes.
- **Failures:** CAL1 and D15 only, on every seed of every round, with `doorway_fixed` walled off.
- **No verdict changes:** both rows already fail other hard gates (`H.editmode_tests`, DM3), so turning the gate on changes no row's
  verdict.

One capture is unpaired: r4's set-aside `yard-d2-control.playmode-hang-first-attempt`, a hung launch with no plan entry.
