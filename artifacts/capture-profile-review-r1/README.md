# capture-profile-review-r1: the capture profile's three open points, re-read on the current template (before G1c)

Lane D (an AI agent), Sun 25 Oct 2026. **Offline: no Unity launch.** The review reads recorded clean episodes, namely
lane B's DEC-49/50 confirmation batch (`artifacts/dec49-confirm-r1/`):

- **Runs:** run worktree `~/Dev/projects/SceneLab-runs/dec49-run` at 5e1b610, perturbed seeds 11, 22 and 33.
- **Template:** `template_sha256` 387673dd…, the same as `main` a56747e3. No Unity file changed between the two.
- **Script:** `scripts/review.py`, which writes `review.json`.
- **Runs read:**
  - apartment: `ref`, `var-cart_parks`, `var-chair_route`, `var-humanoid`, `var-ramp15`, `var-ramp20`,
    `var-store_route` and `apt-d10a-control`;
  - yard: `ref`, `var-gate`, `var-ramp10`, `var-ramp15` and `var-ramp20`.
- **What it measures:** for each canonical frame, the whole frame's label shares (also per half for walls) and the
  robot's pixels. For each run, `verify_v2.capture_frames`' required-view measurements and the proposed RV-1/RV-2
  verdict (operator item 5, not enforced).

S3-B30 left three points for this review (HANDOFF §1, contract §15).

| Point (as found 21 Oct) | Now | Evidence |
|---|---|---|
| `doorway_fixed` half-blocked by a jamb (aimed-at region seen 0.5) | **The region is fixed; the frame is not.** With DEC-49's 1.2 m doorways the goal region is seen at 0.937 at t = 0, on every seed of every apartment run except `var-store_route` (whose goal region is in the store room: 1.0), and RV-1 passes. But the frame is still about 70% wall: 0.688 to 0.718 over those runs (`var-store_route`: 0.40 to 0.47), with the right half 0.94 to 0.95 wall (the jamb and the hall wall beside the camera). The robot fills 2,400 to 10,400 px of the 921,600 at t = 10 and 20 | `figures/apt_ref_chase_doorway_t0_t10.jpg` (bottom row); `review.json` |
| The chase rig outside the hall wall at the spawn | **Fixed by the operator's rig (a)** (22 Oct, high and steep). The robot shows in all 9 chase frames of every reference-goal run (7,607 to 7,707 px; A02 12,061 to 12,069), and in every yard run | `figures/apt_ref_chase_doorway_t0_t10.jpg` (top row) |
| The Jackal's "slanted yellow quads" | **Fixed** (the URDF visual-origin fix, 0d29c713, PR #113). The yellow plates are the Jackal's real fenders over the wheels, beside a dark chassis | `figures/jackal_chase_t10_x4.jpg` (chase t = 10, 4x) |

## Found in this review

1. **`var-store_route`: chase shows no robot at t = 0** on 3 of 3 seeds (0 px). The cleaning cart parked by the spawn
   fills the top-down view's centre where the robot is (the mover label is 0.12 of the frame).
   - The robot shows at t = 10 and 20 (about 7,630 px), so the proposed chase rule ("enough canonical frames show the
     robot", RV-2) passes with 2 of 3.
   - Its `doorway_fixed` never shows the robot (9 of 9 frames at 0 px): the store route leaves the doorway camera's
     room. RV-1 judges the aimed-at region only, and it passes (seen 1.0).
2. **The yard's `yard_fixed` sees the robot only late** (6 of 9 frames at 0 px in every yard run). This is stream B's
   design for D2: the camera stands above the route's far end.
3. **The canonical EXR and label mask are written on every clean episode:**
   - 9 EXRs, 9 masks and 9 PNGs per seed, in both families;
   - `frames.json` lists no problem.

   So S3-B30's open item "the canonical EXR and label mask" is closed by its r1 (PR #109) and holds on the current
   template. CAL4 can therefore be judged from these files (the exposure medians per required view; lane D's CAL4 runs).

## For the operator's review (item 5, G1c)

- **`doorway_fixed`:** its aimed-at region passes RV-1 (0.937). A frame that is 70% wall still gives the vision critic
  and MA little: only the region is measured.
  - Option 1: keep RV-1 as proposed and note it.
  - Option 2: also bound the frame's wall share.
  - Option 3: move the camera off the jamb's line, a template change re-run with the apartment rows.

  The manager decides whether this goes into item 5's options.
- **Chase at t = 0 behind a mover:** RV-2's "enough frames" absorbs it. No change is proposed.

## Files

- `review.json`: per run and seed, the frames' label shares, wall shares per half, robot pixels, `view_regions` and
  `required_views_verdict`.
- `scripts/review.py`: the reader, offline.
- `figures/`: the three images named above. They are JPEG copies of the canonical PNGs, of seed 11.
