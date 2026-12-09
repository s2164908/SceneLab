# S3-B30, the rest: DM1a's caster proxy, the canonical triplets, D1 and D17, the camera rule, the Jackal's visuals and the spec's URP shadows on real Unity (r1 to r5)

Run on the Linux worker on **2026-10-22 between 10:17 and 11:13 local time (r1)** and **from 11:18 (r2)**, under the
worker lock, by the S3-B30 lane (an AI agent). Environment: Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop
GPU. The runs used:

- **Commits:** cbe1651 for r1; 9dd5281 for r2 (the warm-up render).
- **Run worktree:** the detached `~/Dev/projects/SceneLab-runs/s3b30-rest`.
- **Suite:** `scripts/unity_v2_suite.py --goal ... --seeds ...` with the PlayMode filter
  `Episode_UnityGateMirrors_ProduceAVerdictForEveryGateThatApplies`.
- **Job scripts:** `~/.local/state/scenelab/lane-notes/e2-jobs/s3-b30rest-r1.sh` and `-r2.sh`.
- **Analysis:** every number below comes from `scripts/r1_analysis.py` (copy here), which writes `analysis_r1.json`.

## Runs (r1)

| Run | Spec, goal | Robot | Seeds | Injection | Suite |
|---|---|---|---|---|---|
| `yard-ref` | `catalogue/street_yard_v1/reference/` | Jackal | 11, 22, 33 | none | passed, EditMode 51 of 51 |
| `yard-ref-d1` | same | Jackal | 11, 22, 33 | `d1` (the robot's renderers' shadows off) | passed |
| `yard-ref-d17` | same | Jackal | 11, 22, 33 | `d17:10,17` (1.0 x 1.5 x 1.0 m shadows-only box) | passed |
| `yard-canon` | `fixtures/v2/{scenes,goals}/street_yard_canonical.json`, A02 staged | humanoid (A02 avatar) | 11, 22, 33 | none | passed |
| `yard-canon-d1` | same | humanoid (A02) | 11, 22, 33 | `d1` | passed |
| `apt-ref` | `catalogue/apartment_v1/reference/` | Jackal | 11 | none | passed |

Every episode is DVC-valid with no hard gate failing (`episode_check/`, E1's verifier on the run's telemetry). Capture
problems: none. Capture wall time: 7.4 to 12.3 s per episode (8.0 s before the triplets). Each episode's canonical
directory holds 20 MB of EXRs in the yard and 12 MB in the apartment, 31 MB in all with the PNGs, masks and probes.

## 1. DM1a's caster proxy

**The problem (offline first, on the manager's clean yard captures `yard-val-r1/ref`, which predate this change).**
Against the catalogue box, the clean Jackal reads 0.475 to 0.497 at the lowest over 3 seeds (chase median 0.62),
below the plan's 0.6. Solid boxes in the same frames read 0.96 to 1.0, so the registration is right:

- the van 0.96;
- the dumpster 0.98;
- the pedestrian box 1.0.

The Jackal's own shadow does not fill its box. Its imported visual meshes are broken, which the beauty frames show
(`figures/yard_ref_triplets_t10_t20.png`):

- the base mesh lies on its side over the left wheels, half below the floor;
- the fenders are slanted plates.

The URDF's chassis collider does no better (offline, seed 11): 0.517 at the lowest, chase median 0.575. The chassis
with the four wheel colliders gives 0.469 and 0.692.

**The fix (implemented).** Unity logs each robot's shadow proxy in every capture sample (`frames.json`'s `casters`).
DM1a's core footprint is the union of the parts' footprints, each shrunk 30% about its own centroid. The parts are:

- **Jackal:** the box of every mesh it renders, whatever its shadow mode; 7 parts (the base, two fenders, four wheels).
- **Avatar:** its 12 limb capsules plus a torso capsule (hips bone to neck bone, radius 0.12 m) and a head sphere
  (0.10 m, 0.10 m above the head bone); 14 parts.

The robot's full footprint (step 1 for others, DM1b's excused set) is the union of its catalogue box and its parts.

**Results: presence of the robot's shadow per camera, lowest and median over the measured samples (all three seeds
identical).**

| Run | Proxy | chase | yard_fixed | gate_fixed | DM1a (min) |
|---|---|---|---|---|---|
| yard-ref (Jackal, clean) | catalogue box | 0.489 / 0.619 (44) | 0.476 / 0.560 (3) | unmeasured | 0.476 |
| yard-ref (Jackal, clean) | **parts** | **0.632 / 0.751 (44)** | **0.536 / 0.811 (7)** | 0.730 (1) | **0.536** |
| yard-ref-d1 (Jackal, shadow off) | parts | 0.0 / 0.0 (44) | 0.0 / 0.0 (7) | unmeasured | **0.0** |
| yard-canon (A02, clean) | catalogue box | 0.554 / 0.818 (63) | 0.628 / 0.862 (28) | 0.529 (1) | 0.529 |
| yard-canon (A02, clean) | **parts** | **0.853 / 0.889 (63)** | **0.880 / 0.890 (28)** | 0.718 (1) | **0.718** |
| yard-canon-d1 (A02, shadow off) | parts | 0.0 / 0.0 (63) | 0.0 / 0.0 (28) | 0.0 (1) | **0.0** |
| apt-ref (Jackal, clean) | parts | unmeasured | n/a | n/a | unmeasured (as 05 §11.1 expects indoors) |

Read as:

- **D1 recall:** 100% on both robots, 3 of 3 seeds, every measured sample at exactly 0.0.
- **The humanoid** now clears the plan's 0.6 on every clean sample.
- **The Jackal** clears it on chase but not on one stream-B sample (t = 19 s, 0.536, 425 px). Exact mesh hulls (the
  vertices of the committed mesh assets, offline: `scripts/hullproxy.py`) give the same, 0.632 and 0.541. Per part on
  chase (`scripts/perpart.py`), the base reads 0.92 to 1.0 and the left fender 0.78 to 1.0, but the right fender only
  0.14 to 0.43 and the right wheels 0.32 and 0.38 at the lowest. So the remaining gap is the import, not the proxy:
  probably a single-sided fender plate whose back faces the sun, and wheels that let light through
  (`figures/jackal_parts_footprints_chase_t5.png`).

**Threshold (a proposal for the operator; the code keeps the plan's 0.6, and DM1 stays soft).** With the Jackal's visual
meshes fixed (r3, below), the clean minimum with the parts proxy is 0.902 for the Jackal (3 seeds) and 0.718 for A02,
and D1 reads 0.0. **The plan's 0.6 then separates the bands without change**, with margins of 0.12 below A02's band
and 0.6 above D1's. On r1's broken import the Jackal's band started at 0.536, so the threshold would have had to move
below it (about 0.3); that is no longer needed.

Promotion (05 §9.6) also needs D2 and D16 recall, which this run cannot give (§4).

## 2. The canonical triplets

Each canonical frame now has:

- **EXR:** half float, ZIP; the linear radiance times 2^EV.
- **PNG:** the same pixels clamped and sRGB-encoded.
- **Label mask:** 8-bit, the profile's `mask_labels`.

Checks:

- **PNG against EXR:** sRGB(EXR) equals the PNG to within 1 level on every frame (max abs difference 1, mean 0.005 to
  0.014).
- **Old PNGs against new:** the yard specs carry `fixed_ev` 0.5, which no frame applied before. Divided by 2^0.5, the
  new EXR reproduces the old LDR PNGs of the same scene (`yard-val-r1/ref`, t = 0) to within 1 level (p99 1, mean
  0.06 to 0.19). The only visible change is the exposure: the yard's canonical PNGs are now 0.5 EV brighter, as the
  spec asks.
- **Labels:** no pixel is `other` in any frame, and the EditMode test passes on all three scenes. Renderer classes per
  scene:
  - reference yard: feature 2, floor 25, mover 1, object 29, prop 5, robot 7;
  - canonical yard: feature 2, floor 1, mover 2, object 4, prop 4, robot 1;
  - reference apartment: feature 1, floor 4, mover 2, object 20, prop 13, robot 7, wall 15.

  See `figures/yard_ref_triplets_t10_t20.png` and `figures/yard_canon_triplets_t10.png`: PNG, EXR luminance and the
  coloured mask.
- **The dark first frame (found here, fixed in r2):** the session's first render by request comes out untextured and
  dark (`figures/first_render_dark_yard_fixed_t0_vs_t10.png`). In r1 that was `yard_fixed_t00` (median luminance 0.055
  against 0.183 at t = 10) and `room_fixed_t00` in the apartment. The old LDR frames of the same scene show it too
  (mean 66.8 against 107.5), so every v2 capture since PR #102 has one such frame. The second render never does.
  `EpisodeCapture.WarmUp` now renders each camera once, beauty and probe, before the first kept shot and discards it.
  r2 checks it (below).

## 3. D17 and DM1b

The shadows-only box at (10, 17), 3 m off the route, gives DM1b ghost shares of 3.6% (chase) and 2.3% (yard_fixed) on
3 of 3 seeds, against 0.0 on the clean reference (0.37% on the canonical yard). So DM1b detects D17
(`figures/d17_ghost_max_share.png`, the unexcused pixels in red). The margin over the 2% threshold is thin on stream B,
because the share is relative to the frame's support pixels, so a smaller ghost would pass. The ghost leaves DM1a as on
the clean run (0.537).

## 4. What this run cannot show

- **D2 was not exercised by the template (fixed in r5, below: D2 now reads 0.0 against its control's 0.943).** `/lighting/urp/shadow_distance_m` is recorded by the builder, but nothing
  applies it at runtime (S3-B24's spike answered how; the runtime override is not built). Every run renders with the
  pipeline asset's 50 m. On the manager's `yard-d2-seeded` capture (spec 8 m), stream B still measures the Jackal's
  shadow 12.3 to 12.7 m from the camera, with presence 0.43 to 0.66 against the catalogue box, as clean. Until the
  override is applied, D2's seeded and control renders are the same scene. Applying it changes every run's shadows (a
  spec's 25 m fades what the 50 m asset keeps), so it is left to the manager.
- **Stream B coverage in the reference yard.** Stream B sees the Jackal only from t = 11 s: it is off-image under the
  camera before that, and in another caster's shadow from t = 21 s. It is measured on 7 of 31 samples with the parts
  proxy.
- **D16** has no yard fixture yet. DM1a remains unmeasured indoors (HANDOFF §6 item 13 (c)).

## 5. The required-view measurements (report only; `docs/stage3/capture_label_masks.md`)

`seen_share` is the aimed-at floor region's share shown as floor or an occupant; `wall_share` the share hidden by walls;
robot px is the robot's pixel count in the whole frame at t = 0, 10 and 20. Seed 11:

| Scene | View | Region | Region px | seen_share (t = 0) | wall_share | robot px |
|---|---|---|---|---|---|---|
| reference yard | yard_fixed | goal | 6,421 | 1.0 | 0 | 0 / 1 / 899 |
| reference yard | gate_fixed | start | 1,254 | 1.0 | 0 | 308 / 866 / 9,486 |
| reference yard | chase | 2 x 2 m | 52,122 | 1.0 | 0 | 5,244 / 5,733 / 4,897 |
| canonical yard | yard_fixed | goal | 3,231 | 1.0 | 0 | 0 / 3,307 / 3,192 |
| canonical yard | gate_fixed | start | 642 | 1.0 | 0 | 1,965 / 0 / 0 |
| canonical yard | chase | 2 x 2 m | 51,590 | 0.997 | 0 | 28,453 / 28,399 / 28,275 |
| reference apartment | room_fixed | goal | 652,146 | 1.0 | 0 | 0 / 118,491 / 117,375 |
| reference apartment | doorway_fixed | goal | 5,984 | 0.5 | 0.5 | 0 / 1,257 / 1,255 |
| reference apartment | chase | 2 x 2 m | 51,559 | **0.076** | **0.924** | **0** / 5,282 / 5,331 |

"Robot visible in every required view at t = 0" fails in 4 of the 9 views. The apartment's chase rig stands outside the
hall wall at the spawn: 92% of its region is wall at t = 0 and the robot is hidden. The jamb hides exactly half of
`doorway_fixed`'s region.

## r2 (the warm-up render; 11:19 to 11:26)

The reference yard and the reference apartment, seed 11 each, at commit 9dd5281. Both suites passed (EditMode 51 of 51)
and both episodes are DVC-valid (`runs/r2-*/`, `episode_check/r2-*`). The first-rendered camera's canonical frame is now
as bright as the same view later:

- **reference yard:** `yard_fixed_t00` median luminance 0.183 (r1: 0.055; t = 10: 0.183); the goal region's floor median
  0.240 (r1: 0.039);
- **reference apartment:** `room_fixed_t00` 0.122 (r1: 0.018; at t = 10, 0.097 with the robot in view); its region's
  floor median 0.131 (r1: 0.022).

The other frames are unchanged (`doorway_fixed_t00` 0.4244 and `chase_t00` 0.7983 in both runs). DM1a and DM1b do not
move: the yard's Jackal reads 0.534 (r1: 0.536; the articulation Jackal varies by launch) and chase 0.639 at the lowest.
Capture wall time is 12.0 s per episode with the warm-up.

## r3 and r4: the camera rule and the Jackal's visuals (11:45 to 12:12)

Asked for by the manager after Study 2's sc-r5 ranker saw the frames:

- **room_fixed** at t = 0 was a dark, empty patch of floor.
- **chase** at t = 0 showed the outside of the hall wall.
- **The Jackal** rendered broken.

r3 is commit 0d29c71 (the reference yard on 3 seeds, the reference apartment and the dev apartment on seed 11). r4 is
commit 93b1cc5 (the chase rig's line of sight; the same scenes on seed 11). Every suite passed, EditMode 51 of 51, and
every episode is DVC-valid (`runs/r3-*`, `runs/r4-*`, `episode_check/r3-*`, `episode_check/r4-*`, `analysis_r3.json`,
`analysis_r4.json`).

**The Jackal's visuals (`scripts/unity_v2_jackal_visual_fix.py`, `tests/unity_v2/test_jackal_visuals.py`).** URDF-Importer
v0.5.2 misassigned the chassis visuals' origins:

- the base kept its translation but lost its rotation (rpy pi/2, 0, pi/2): it stood on end, half below the floor, beside
  the wheels;
- the two fenders got quarter-turn rotations no URDF visual has;
- the wheels got +90° about y instead of -90° about z, so they lay flat.

The script writes each visual's transform from the URDF with the importer's ROS-to-Unity conversion; the test holds the
committed prefab to it. Only rotations changed, and colliders, masses and joints are untouched. Effects:

- **DM1a:** the clean Jackal now reads 0.902 at the lowest with the parts proxy (chase 0.966, stream B 0.950; 3 of 3
  seeds; r4 0.919), against 0.536 before. Under the catalogue box it still reads 0.47 to 0.49.
- **Measured samples:** the real body now hides over half of its shadow core from behind on more chase samples, so 19
  to 20 of 64 chase samples are measured (44 before); the rest abstain as `occluded` (05 §11.1).
- **Figures:** `figures/yard_jackal_before_after.png`; `figures/jackal_fixed_parts_footprints_chase_t5.png` (the parts'
  cores, cyan where shadowed).

**room_fixed (a correction to the rule, awaiting the operator at G1c).** It stays 2.2 m above the goal region's far-edge
midpoint, now with a 70° FOV, aimed back towards the start-region centre, with the frame's lower edge at its own foot.
Reference apartment: at t = 0 the aimed-at region has 66,111 px, all seen, and the robot shows 76 px at the far end of
the approach; at t = 10, 15,206 px. Before, the region covered 71% of a 20° view straight down and the frame was empty.

**chase pull-in (r3 and r4; not adopted: the operator chose the high, steep rig, r5).**

- **Wall:** a Shell wall between the point 1.8 m above the root and the rig brings the rig forward to 0.1 m short of the
  wall.
- **Line of sight (r4):** the rig then steps forward by 0.1 m while a wall or a static object hides the point 0.2 m above
  the root.

| Scene | chase at t = 0 | Robot px at t = 0 | Stream-A samples pulled in |
|---|---|---|---|
| reference apartment | 0.96 m | 23,614 (r2: 0, 92% wall) | 5 of 61 |
| dev apartment | 0.86 m; with the wall step alone (r3) it stood right above the hall's wall shelf, whose top hid the robot | 18,055 (r3: 0) | 5 of 61 |
| reference yard | never pulled in | unchanged | 0 of 61 |

See `figures/apartment_views_before_after.png`.

**Still open:**

- `doorway_fixed` faces away from the spawn, so it cannot show the robot at t = 0 (by design).
- The reference door's jamb still hides half of its aimed-at region (`seen_share` 0.5).
- `yard_fixed` cannot see the robot at the spawn, 1 m below it (stream B's design for D2).

A GoalSpec-only rule cannot see the jamb, so that is a layout or placement question for the profile's review.

## r5: the spec's URP shadow settings applied, D2 against its control, the operator's chase rig (12:28 to 12:45)

Commit 8644499. Every suite passed (EditMode 51 of 51), every episode is DVC-valid, and each `episode_receipt.json`
records the spec's `/lighting/urp` as applied (`runs/r5-*`, `episode_check/r5-*`, `analysis_r5.json`).

**Every run before r5 rendered shadows at the pipeline asset's 50 m and 4 cascades, whatever the spec said.** That covers
r1 to r4 above, the apartment and yard validations and capture-r1, and so every DM1a value measured until r5. The
apartment references ask for 25 m and 2 cascades, the yard reference 40 m and 4, D2's seeded root 8 m and its control
25 m. Since r5, `UrpOverride` makes an in-memory copy of the pipeline asset with the spec's values the run's pipeline
and puts the asset back afterwards; PC_RPAsset is never edited.

**D2 against its control (3 seeds each):**

| Run | Shadow distance (spec, now applied) | DM1a (min) | Stream B (`yard_fixed`) | `gate_fixed` |
|---|---|---|---|---|
| yard-d2-seeded | 8 m | **0.0** on 3 of 3 seeds | 0.0 on all 6 measured samples | 0.0 / 0.008 |
| yard-d2-control | 25 m | **0.943** on 3 of 3 seeds | 0.970 to 0.98 | 0.943 |
| yard-ref (clean) | 40 m | 0.911 | 0.953 to 0.96 | 0.911 |

**DM1a now separates D2 from its control**, at the plan's 0.6 or any threshold between 0.01 and 0.94. Before r5 the two
were the same scene (the manager's yard validation r1: 0.433 against 0.453). D2 stays "not evaluated" in the validation
table until DM1a is promoted.

**The 50 m to 25 m change indoors** (reference apartment, r4 against r5, `figures/apartment_urp_50m_vs_25m.png`) is
nearly invisible. The fixed cameras' PNGs differ by 0.08 to 0.16 levels on average, under 0.2% of pixels by more than 8
levels, and the median luminance moves by at most 0.0003, because everything is within 10 m of the cameras.

**The chase rig (a)** (operator, 22 Oct: high and steep, GoalSpec-only; §12.1 kept): 0.5 m behind, 3.4 m above, aimed
0.5 m ahead (pitch 73.6°). The wall-aware pull-in of r3 and r4 is dropped.

- **Frames:** in the reference apartment (the Jackal 1.0 m from the hall's west wall at t = 0), the dev apartment and the
  reference yard, `chase_t00`, `t10` and `t20` show the robot unoccluded: 7,628 to 7,632 robot pixels in every frame, the
  same at every time from a rigid rig, never touching the frame's edge (`figures/r5_chase_high_rig_t0_t10_t20.png`).
- **Cost for DM1a:** seen from above, the Jackal's own body covers more than half of its shadow core, so on stream A 42
  of 64 chase samples abstain as `occluded` under 05 §11.1's 50% rule and only 2 are measured (r4's low rig: 20).
  Stream B and the canonical probes are unaffected, and so are D1 and D2's detection on stream B. The visible part of
  the core is shadowed (0.985 to 0.995).
- **Possible fix (a DM1a definition change, so not made here):** leave the caster's own silhouette, its parts' boxes
  projected into the probe, out of the 50% visible-share test (05's "robot self-shadow is excluded").

## Files

- `runs/<run>/summary.json`: the suite's summary; `injection_seed_<n>.json` for the injected runs.
- `episode_check/<run>_seed_<n>.json`: E1's verifier, with the DM1 verdict (`shadows`, including `proxies`) and the
  required-view measurements (`capture_masks`).
- `frames/<run>_seed_11.json`: the capture's index with the logged parts (reference yard, canonical yard, reference
  apartment; `r4-apt-dev` with `chase_back_m`).
- `analysis_r1.json`, `analysis_r3.json`, `analysis_r4.json`: per run and seed, both proxies per camera, the triplet
  checks and the region measurements.
- `figures/`: the images named above.
- `scripts/`: the analysis scripts.

The EXRs, masks and probe PNGs are not committed (31 MB per episode). They stay in the run worktree until the PR merges.
