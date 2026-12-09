# Operator item 5: the new fixtures, prepared (not merged, not run); no template fix needed

**Status: PREPARED** on `ws-b/item5-template-fixes` from `main` at `d54566c`, by lane B (an AI agent) on 23 Oct 2026, at the
manager's request.
- It waits for your yes on item 5 (the required-view gate, [`required_view_gate_proposal.md`](required_view_gate_proposal.md),
  on `ws-b/required-view-gate`), and lands at the G1c freeze (Fri 20 Nov 2026).
- Nothing here ran on the worker. The expected numbers below are predictions from geometry and from the existing masks.

**Contents:**

| What | Status |
|---|---|
| (1) The doorway jamb | **No fix needed** (§1; the GoalSpec shift first prepared here was withdrawn) |
| (2) The Jackal fender fix | **Not needed** (§2) |
| (3) The yard CAL4 fixture | Ready |
| (4) A seeded view fixture, CAL5 | Ready |
| (5) The run plan that verifies (3) and (4) | Ready |

## 1. The doorway jamb: no fix needed

**The cause, from geometry.** `doorway_fixed` stands 1.6 m high at the start region's boundary point nearest the goal-region
centre, and looks at that centre (05 §12.1; `contracts/v2/capture.py`).
- With the robot starting and ending on z = 1.5, the camera stands on z = 1.5 and looks straight along it.
- `door_living` is centred on the route at z = 2.0 and 1.0 m wide, spanning z 1.5–2.5.
- So the sight line runs exactly along the door's lower jamb, and the wall hides the half of the goal region below z = 1.5:
  the measured 0.500.

**Why no fix.** It costs margin, not validity:
- RV-1 is static and deterministic (fixed cameras, t = 0), so 0.5 does not jitter, and it passes RV-1's 0.25 threshold.
- The cameras follow the GoalSpec the task is run with. For Track R that is the bound GoalSpec (operator item 16's
  deterministic binding: the OB-ROBOT start region is a 0.5 m half-size box round the clean spawn, the goal region a 0.25 m
  box round the clean goal).

**Predicted** with `scripts/doorway_view_check.py`, which places each camera with the capture rule itself and ray-casts through
the shell's walls and openings. Furniture is not modelled; the only object in any task's visible band is a mover (R12's cart),
which counts as seen. The goals are from train (d) (`docs/stage3/tasks_e2/track_r_apartment_draft/compiled/`); each row is
`doorway_view_check.py --goal <slot's goal.json> --scene <its clean scene> --camera doorway_fixed|room_fixed|heldout`.

| Task | Required views | `doorway_fixed` | `room_fixed` | Held-out camera |
|---|---|---|---|---|
| R03, R14 (reference) | `doorway_fixed` (+ chase, + `room_fixed`) | 0.512 | 1.000 | 0.512 |
| R16 (reference), R12 (`cart_parks`) | `room_fixed` | 0.512 | 1.000 | 0.512 |
| R01 (`humanoid`) | `room_fixed` | 0.512 | 1.000 | 0.512 |
| R09, R15 (`humanoid`) | `doorway_fixed`, `room_fixed` | 0.512 | 1.000 | 0.512 |
| R11 (`store_route`) | `room_fixed`, `doorway_fixed` | 1.000 | 1.000 | 1.000 |
| dev-D3, dev-D6, dev-D10b (development controls) | `room_fixed` | 0.512 | 1.000 | 0.512 |
| Reference variants with their own goals: reference, `cart_parks`, `chair_route`, `humanoid`, `ramp15`, `ramp20` | all three | 0.512 | 1.000 | 1.000 |
| `store_route`, `store_route_nothr` | all three | 1.000 | 1.000 | 1.000 |

Two notes on the table:
- The model's 0.512 is the half view (grid points on the jamb line count as seen); the masks measured 0.500 on the reference
  and its variants.
- On the bound tasks the start–goal axis lies on z = 1.5, so the held-out camera, the stream-B camera's mirror about that
  axis, coincides with `doorway_fixed`.

**Every task clears 0.4.** As the manager asked, item 5 then needs no template fix, only CAL5 and `yard-cal4`.

**What was withdrawn.** This branch first moved the reference GoalSpec's goal region 0.25 m along z, which gave 1.000. That
collides with the binding:
- the binding would overwrite a shifted Track R goal region;
- an off-centre goal region would change what OB-ROBOT asks of the task.

The reference and variant goals are back to `main`'s.

**If margin is wanted later:** item 1's 1.2 m doorway gives 0.939 with no other change (`--door-width 1.2`). Any camera-rule
change would have to stay a function of the GoalSpec alone (05 §12.1), and be shown on all 11 tasks and on Track G's
development prompts first.

## 2. The Jackal's fenders: no fix needed

The required-view proposal (§3 (b)) said the fenders still render as slanted plates. That was wrong, and the manager has been
told. The evidence:
- **The prefab already matches the URDF.** `scripts/unity_v2_jackal_visual_fix.py --check` reports 0 mismatches. The import
  defect HANDOFF §6 item 13(d) describes (quarter-turns on the fender visuals that belong to no URDF visual) was fixed by
  `0d29c713` on 22 Oct and merged in #113.
- **The run I cited had the fix.** The yard r2 and apartment r3 runs used `7cc47dc`, which contains it. The A01 assets are
  byte-identical from `7cc47dc` to `d54566c`.
- **The slant is the mesh's own shape.** Clearpath's `jackal-fender.stl` is a band 0.097–0.15 m high whose ends are 45°
  faces: its area-weighted face normals are (0, 0, ±1) and (±0.7, 0, ±0.7) in the ROS frame. The "slanted plates" in the
  side view are the fenders as designed.

Nothing is changed: no visual, collider, mass or physics.

## 3. The yard CAL4 fixture (`yard-cal4`)

- **Change:** the reference yard with `/lighting/exposure/fixed_ev` raised by 3.5 EV, from 0.5 to 4.0. This is the
  apartment's CAL4 applied to the yard (`scripts/stage3_yard_defects.py`, `fixtures/v2/street_yard_v1/defects/yard-cal4/`).
- **Clean control:** the yard reference. The one-field control equals it, so the validation plan runs no separate control.
- **Expected:** the exposure statistic (median luminance over the aimed-at region's floor and feature pixels) sits about
  3.5 EV above the controls' median in every view and at every time. That is outside the proposed ±2.6 EV window by about
  0.9 EV. The yard's controls span −1.74 to +1.19 EV (calibration r1).
- **Masks are unchanged by exposure,** so RV-1 and RV-2 read as for the yard reference.

## 4. The seeded view fixture CAL5 (`apt-cal5`)

- **Field:** `/shell/openings/door_living/height_m`, from 2.1 m to 1.0 m (`verify_v2/defects.py`, `LIBRARY["CAL5"]`; the
  defect id pattern now admits CAL5).
- **Clean control:** the reference, whose head is 2.1 m.
- **Detecting gate:** `H.required_views` (metric `views`).

**Why it isolates the view.**
- The camera's rays to the goal region cross the doorway between 1.2 and 1.3 m high, so the wall above a 1.0 m head hides
  the whole region, with 0.2 m to spare. At 1.4 m the view would be clear.
- The Jackal's NavMesh agent is 0.3 m tall (`NavMeshAreas.asset`), so the route is unchanged. The seeded root passes the
  full root validation, the pre-check included.
- The humanoid cannot pass under it, so CAL5 is Jackal-only. `test_humanoid_clearance.py` exempts this one file, and asserts
  that it holds no humanoid.

**Predicted:** `doorway_fixed` seen share 0.000 (fails RV-1), `room_fixed` 1.000, and the chase rig as in the reference. No
other gate should fire.

**Other edits it needed:**
- `test_defects.py` lists CAL5 among the library entries with no development task: like D7 and D11, it needs the
  reference's geometry.
- The L-gate report is regenerated. CAL5's value 2.1 is a new library constant; the verdict is still pass, with 0 violations.

**While the rule is off,** the verifier passes `H.required_views`, so the validation table will list CAL5 as not detected.
Its verdict is read offline by `scripts/required_view_calibration.py`, on `ws-b/required-view-gate`.

**Why not an object as the occluder.** Every fixed camera looks along the route:
- `doorway_fixed` from the start region towards the goal;
- `room_fixed` back from beyond the goal.

So any object that hides an aimed-at region stands on the route or in the region, and would fire DM3 as well. A head lowered
over the doorway is the one one-field change that hides the view and nothing else.

## 5. The run plan (after r4 and the flip runs, once item 5 is signed and these branches merge)

**Order:** after r4 (in progress) and lane B's threshold-flip runs.
- One run per lock hold, yielding to earlier lanes (`worker_yield.py --only-earlier`).
- Whole EpisodeInputsV2 (seeds 11, 22, 33).
- From a run worktree at the merged commit.
- A draft job script, `s3-item5-verify.sh`, is in the lane notes (`~/.local/state/scenelab/lane-notes/e2-jobs/`). It refuses
  to start without the merged commit.

**The runs:**

| Family | Run | Why |
|---|---|---|
| Apartment | `apt-cal5-seeded` | The view fixture. Its clean control is the reference, already run in r4 |
| Yard | `yard-cal4-seeded` | The exposure fixture. Its clean control is the yard reference, run in r4 |

That is two runs, about 7 worker-minutes at r4's timings (build 62 s, EditMode 27 s, three PlayMode episodes about 45 s
each).

**Then, offline:**

```bash
uv run --frozen python scripts/required_view_calibration.py --fixtures <run worktree> --out artifacts/required-view-calibration-r2 <run roots>
```

**Expected (the acceptance for the fixtures):**

| Run | RV-1 `doorway_fixed` seen | RV-1 `room_fixed` | RV-2 chase | Exposure |
|---|---|---|---|---|
| `apt-cal5-seeded` | 0.000: RV-1 fails | 1.000 | as `ref` (robot at least 1,000 px in 2 of 3) | `doorway_fixed`: no surface pixels |
| `yard-cal4-seeded` | as the yard reference (1.000) | n/a | as the yard reference | About +3.5 EV: fails ±2.6 |

**What the runs must also show:** no gate other than `H.required_views` fails on CAL5.

**If a number misses its expectation,** the run is reported as it is, and the fixture is not tuned to pass.

**An open point for the window.** CAL5's `doorway_fixed` has no surface pixels at all. The exposure rule needs a sentence for a hidden region (proposed: not
  measured for that view, which is already a required-view failure).
