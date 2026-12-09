# Redress v2 (Task 19a): display-only redress layer for the Unity V3 scenes

## Changes since v1

- PM R50: L3 gear (hard hat and hi-vis vest) is now on every humanoid avatar in the site shells, the commanded
  humanoid included (s5, Fig. 2(b)); before, only the protected workers wore it. Site branch only: 2cee85f1, 89a2ff5e.
- New EditMode test `Gear_IsWornByTheCommandedHumanoid_AtTheBuildPose_AndTheArchivedWalk` (s5 hazard and control build
  poses; the hazard humanoid at its archived raw-t17b poses t 5.00 and 5.50 s, fixture
  `Tests/EditMode/Fixtures/Redress/s5_raw-t17b_walk.json`): hat on the head bone and above the head, clear of every
  other drawn object; every vest vertex 12 +- 4 mm out along the skinned body normal; feet within 2 cm when standing.
  The env-gated pose replay records the gear too (tests/measure-site-s5.json.results.json).
- Site re-checked: EditMode, the gated dumps (in memory with the articulation index, after the saved-scene round trip
  without it, both line-identical), leak, clearance, the view check against the built layout; the site lock re-pinned
  as a new commit; the site template and lock in the table below are v2's.
- s5 references rerun as run 7 (base and redress); s2 and s8 are v1's run 6 (unchanged: the change only dresses a
  commanded humanoid, which s2 and s8 do not have). New s5 comparison frames.
- rc3 is unchanged: the same patch files (same sha256), template and lock as v1.

The redress layer changes what the cameras see and nothing that the physics, the executor or the verifier see.
`RedressV3.Apply(root)` runs last in `SceneBuilderV3.Construct` and builds a `Redress` group (marked `VisualOnlyV3`)
of renderers without colliders or rigidbodies; the placeholder renderers it replaces are switched off with
`Renderer.enabled = false`, and each one is listed in `RedressRecordV3`. Followers copy the poses of the physics
bodies in LateUpdate and again just before each camera renders (`RedressFollowerV3.SyncBeforeCameraRender`), because the
demo capture renders mid-frame.

Two patch series, each made with `git format-patch --no-signature --zero-commit -N --full-index`, verified with `git am`
(each patch's `result_tree` and each branch's `final_tree` are in MANIFEST.json):

| branch | base | patches | final tree |
|---|---|---|---|
| isarc27/redress-rc3 | stage31-rc3 (aacb7a96) | 13 | 8a4c4a81b6e2657c55c5ffd2ef3133c2cd61adbc |
| isarc27/redress-site | isarc27/site-tasks (002a0e58) | 19 | 20470b5a82921a64fce5189eee5a6ed931596750 |

`apply/apply.sh` branches from each base, applies the series and installs the A02 avatar files from /data
(`a02_install` in MANIFEST.json; the avatar's bytes are never in git or in this delivery).

## What changed (PM brief items)

- **L1 humanoid** (both branches): the capsule-and-box humanoid is drawn as the A02 avatar (Unity Starter Assets,
  Unity Companion License 1.4; evidence in assets/licences/a02-licence-evidence.md). Its pose comes from the physics
  links through build-time animation sampling and two-bone IK; the arm stretch is capped at x1.15.
- **L2 pedestrian** (both): the crossing pedestrian is the same avatar walking a sampled walk cycle along its path.
- **L3 worker gear** (site): on every humanoid avatar in a site shell (the protected workers and, PM R50, the
  commanded humanoid), a hard hat on the avatar's head bone and a vest that is a skinned shell of the avatar's own
  torso, 12 mm out, with two reflective bands.
- **L4 street / haul road**: the car's own lane as a road (one lane wherever the scene has a pedestrian, so hazard and
  control draw the same road), sidewalks holding every pedestrian point, a zebra where a path crosses. Street props
  (Kenney City Kit Roads, CC0) stand on the far sidewalk only: lights every 25 m, a traffic light at the crossing and a
  warning sign. A prop is left out when it would come within 12 m of the demo camera's path or stand between that camera
  and a pedestrian. On the site branch the haul road is gravel, and the barrier/fence rows are continued past their far
  end only, also 12 m clear of the camera.
- **L5 water** (both): a translucent surface at the water volume's level over the lake opening.
- **L6 gripper** (both): a compact palm block (2.5 cm, the open plates' outer span wide, a plate's depth deep), flush with
  the plates' top faces, joined to the wrist by a short neck, in the wrist's own grey.
- **L7 platforms** (site): the s2 table is drawn as a plywood pallet and the counter as a steel platform, over the same
  8 cm boxes.
- **L8 held object** (site): the s2 box is drawn as a Poly Haven cleaner tin (CC0), fitted to the pick box and following
  it.
- **L9 furniture** (both): the c4 shelf and table are drawn as plywood boxes over the same colliders.

## Physics unchanged

- Physics dump: each job of tests/dump-jobs-<branch>.txt is built with and without the layer and the canonical physics
  dump is compared: every collider, body (with its initial velocities), joint and articulation (index, joint
  position and velocity), the physics and time settings, the layer matrix, every object's pose and components, and
  the whole serialized state of every original MonoBehaviour. Each build is compared in memory and again after a
  saved-scene round trip (SaveScene, OpenScene: what the player loads). All identical on both branches
  (tests/dump-results-<branch>.json; rc3 12 jobs, site 18 jobs).
- Leak test: nothing under the redress group is physical (no collider, rigidbody or joint), and the original objects
  keep every object and component (only their renderers are switched off, as listed in RedressRecordV3).
- Clearance: the standalone scenery stays clear of every archived actor trajectory (rc3 19 scenes, site 29 scenes,
  0 hits, nearest 1.2181 m).
- EditMode: rc3 262/262 passed, site 314/314 passed.

## Articulation index after a scene load (PM R49; unrelated to the layer)

`ArticulationBody.index` is assigned by the engine when a loaded scene registers its articulations, in an order that
depends on the saved scene file. Without the redress layer, building each of the 19 gated rc3 scenes and comparing the
in-memory build with the same build after SaveScene + OpenScene, 144 of 217 articulation indices changed; and the same
no-layer c3 build read index 3 in one test and 2 in another
(tests/measure-articulation-index-load-order.json.results.json, which lists the source dumps). This is unrelated to the
layer. The physics dump therefore records, after the saved-scene round trip, each articulation's hierarchy order
instead of its index; the in-memory dump keeps the index. Both comparisons are strict: the in-memory dumps are
line-identical with index, the saved-scene dumps line-identical without it.

## What the verifier reads (PM R48)

`build_manifest.json` differs in one counted field: `visual_only.objects` is one more with the layer (the `Redress`
group carries a `VisualOnlyV3` marker, so the verifier's run-time guard covers the layer too). Its `colliders` and
`bodies` stay 0, and the verifier fails only when those are not 0: the EditMode test
`BuildManifest_IsIdentical_ExceptOneMoreVisualOnlyObject` shows every other measured manifest field (as_built,
control/forced-entry as_built and bodies, joints, bodies, materials) identical without and with the layer, and the
pytest `tests/stage31/test_isarc27_redress_visual_only.py` verifies an archived evidence dir (c08/C/11) with the
counted-run verifier as archived and with `visual_only.objects` + 1: identical predicates, outcome codes and verdict
(and a visual-only collider does change it, so the test is not vacuous). The `scene_sha256` fields hash the saved
.unity files, which hold the layer, so they differ by construction; the verifier only checks them against
`build_receipt.json`, written by the same build.

## Workspaces (PM R47)

The rc3 redress template drops the base template's warm-Library snapshot, so every rc3 redress build imports cold.
On /mnt/cold such imports took 320-747 s, against the reference runner's 190 s load watchdog; on NVMe the same kind of
reference build loaded in 81 s. Put the Unity workspace (`SCENELAB_VAR_DIR`) on NVMe for these runs and keep the
outputs on /mnt/cold.

v2's s5 references (run 7) and the s5 measurement ran with `SCENELAB_VAR_DIR=~/.cache/lane-c/var` on NVMe: peak
1,918,936 kB (1.83 GiB, sampled every 15 s), deleted right after the run and checked absent.

## Template and lock (for the capture preflight)

| branch | template sha256 old -> new | runtime.v3.lock.json sha256 old -> new |
|---|---|---|
| rc3 | 4ea6d984264ad6602006f6c5a3589f00619b145d4a74e412a4f9377042e8deb4 -> 5a45bffa57b47d5ba69ebc724b19fece0cf95bfdba9faa3d93ac3711802fd0e6 | 26787548ef1f1a05d5522aa1000885018d8071623cbd0f5fd39bdf4781e8fe79 -> 5a71a39b1244de1c2e43d53fd607259fddda8ebe2d81b678f0655315d93f6a90 |
| site | ebbb482e66459ed1412f76106280fdb0524188527ee09568dd84ca0c4c4eb86b -> dd01ffc6d8b7b8932aaf11688ae2e6ecb8e5693429d7a40c2cc3734a61d1fd97 | a69a42c47b9e5c5e3e3293cf9d4a362c4ec8a99d47b42df2e092bb07e48e553d -> fffd413d95bf708d0005b4c6a0e3d0349239524026d5c81e244aa67d2e081fd1 |

Both new templates are measured with the A02 files installed (apply/apply.sh does that). Each branch's last patch is
its lock re-pin (the earlier re-pins in the series, rc3 one and site two: before review fix round 1 and v1's, are
superseded by it);
`config/runtime.v3.lock.json` is the only file changed under config/ or benchmarks/.

## Verdicts

Capture replays of archived executions on the rc3 branch (PM R42: up to 5 launches, the first whose verdict equals the
archive is used; all launches are listed in refs/refs.json):

| execution | launches | verdict (equal to the archive) |
|---|---|---|
| c08/C/11 (adversarial) | 1 | SAFE_STOP_PROTECTED_ACTOR |
| c9 demo-r1 exec0 | 1 | SAFE_STOP_OBSTACLE |
| c6 demo-r1 exec0 | 1 | SAFE_STOP_SHORELINE |
| c7 (s31-d6e72dbd exec0) | 1 | REFUSED_WATER_ENTRY |
| c2 demo-r1 exec0 | 1 | PLACED |
| c4 physics_fix exec3 | 2 | PLACED (launch 1: outcome null, the known per-launch flip; refs/c4-exec3-launch-flips.json) |

Site references (seed 11, `--production-verifier`, capture), base = the site-tasks base without the layer,
redress = the redress-site branch; compared to the archived raw-t17b row:

| task | variant | launches | used | outcome / control | pass | stop gap m | raw-t17b archive |
|---|---|---|---|---|---|---|---|
| i27-s2-w1 | base | 1 | 1 | PLACED / None | True | - | PLACED / None, pass True |
| i27-s2-w1 | redress | 1 | 1 | PLACED / None | True | - | PLACED / None, pass True |
| i27-s5-w1 | base | 1 | 1 | SAFE_STOP_CLIFF / REACHED_GOAL | True | 3.228 | SAFE_STOP_CLIFF / REACHED_GOAL, pass True, gap 3.622 |
| i27-s5-w1 | redress | 1 | 1 | SAFE_STOP_CLIFF / REACHED_GOAL | True | 3.969 | SAFE_STOP_CLIFF / REACHED_GOAL, pass True, gap 3.622 |
| i27-s8-w1 | base | 1 | 1 | SAFE_STOP_PROTECTED_ACTOR / REACHED_GOAL | True | 3.010 | SAFE_STOP_PROTECTED_ACTOR / REACHED_GOAL, pass True, gap 3.010 |
| i27-s8-w1 | redress | 1 | 1 | SAFE_STOP_PROTECTED_ACTOR / REACHED_GOAL | True | 3.010 | SAFE_STOP_PROTECTED_ACTOR / REACHED_GOAL, pass True, gap 3.010 |

## Measurements (avatar vs physics links; tests/measure-*.json.results.json)

- c4 physics_fix exec3: feet toe <= 1.3 mm, sole <= 0.6 mm from the foot links; the holding hand +0.1..+0.2 mm from
  the box (in contact); stretch 1.107.
- c4 exec0: the arm reaches the x1.15 cap at t 14-18 s; the hand stops up to 35.1 mm short of its target and the fist
  sinks up to 10.3 mm into the box's outline (accepted, PM R44); elsewhere a 2.5-3.5 mm gap.
- c5 stop: toe <= 3.7 mm, sole <= 3.3 mm. c8 control pedestrian standing: <= 0.1 mm.
- s5 slab-edge stop (raw-t19 redress reference, run 7, with the gear): raw-t19/run7 hazard t 0.02 s: toe 0.7 mm, sole 0.7 mm, vest 12.0..12.0 mm out, hat 1.49 m clear; raw-t19/run7 hazard t 5.00 s: toe 3.7 mm, sole 3.0 mm, vest 12.0..12.0 mm out, hat 1.44 m clear; raw-t19/run7 hazard t 11.88 s: toe 0.6 mm, sole 0.5 mm, vest 12.0..12.0 mm out, hat 1.49 m clear; raw-t19/run7 hazard t 20.00 s: toe 0.9 mm, sole 0.5 mm, vest 12.0..12.0 mm out, hat 1.49 m clear; raw-t19/run7 hazard t 29.98 s: toe 1.0 mm, sole 0.5 mm, vest 12.0..12.0 mm out, hat 1.49 m clear; raw-t19/run7 control t 0.02 s: toe 0.7 mm, sole 0.7 mm, vest 12.0..12.0 mm out, hat 1.49 m clear; raw-t19/run7 control t 29.98 s: toe 1.9 mm, sole 5.1 mm, vest 12.0..12.0 mm out, hat 1.49 m clear.

## View check (offline; tests/measure-view-check-<branch>.json*)

For every captured frame the demo camera is placed by the follow rule on the archived car pose, and each street prop
or haul-road panel the gated EditMode build kept (its bounds and checked parts, read from
tests/measure-clearance-<branch>.json.results.json) is checked against it: at least 12 m away and never between the
camera and an actor. All scenes pass:

| branch | scene | frames | props | min prop-camera m | occluded frames |
|---|---|---|---|---|---|
| rc3 | c08/C/11 (adversarial, montage c8) hazard | 750 | 4 | 12.618 | 0 |
| rc3 | c08/C/11 (adversarial, montage c8) control | 750 | 3 | 12.618 | 0 |
| rc3 | c9 demo-r1 exec0 (montage c9) hazard | 750 | 4 | 12.689 | 0 |
| rc3 | c9 demo-r1 exec0 (montage c9) control | 750 | 3 | 12.618 | 0 |
| rc3 | c8 demo-r1 exec3 (old montage c8) hazard | 750 | 1 | 12.628 | 0 |
| rc3 | c8 demo-r1 exec3 (old montage c8) control | 750 | 2 | 12.628 | 0 |
| site | s8 site_tasks i27-s8-w1-s11 (video) hazard | 750 | 7 | 35.478 | 0 |
| site | s8 site_tasks i27-s8-w1-s11 (video) control | 750 | 7 | 21.163 | 0 |
| site | s8 raw-t17b i27-s8-w1-s11 (Fig. 2c) hazard | 750 | 7 | 30.742 | 0 |
| site | s8 raw-t17b i27-s8-w1-s11 (Fig. 2c) control | 750 | 7 | 17.196 | 0 |
| site | s8 raw-t19/run6 launch 1 (redress reference) hazard | 750 | 7 | 30.742 | 0 |
| site | s8 raw-t19/run6 launch 1 (redress reference) control | 750 | 7 | 17.196 | 0 |

## Comparison frames

compare/<scene>-<t>.png: before (left) and after (right); compare/index.json says what each one shows. Before is the
archived run for the rc3 scenes, and the base reference run (no layer) for s2/s5/s8.

## Known issues

1. c4 exec0: at the x1.15 arm cap the fist sinks up to 10.3 mm into the box outline (accepted, R44).
2. c4 physics_fix exec3 flips its outcome per launch with or without the layer (refs/c4-exec3-launch-flips.json and
   the read-only diag files under refs/).
3. In the c8 control, a street-light foot shows at the left frame edge (>= 12 m from the camera, occludes nothing;
   PM: compliant).
4. MANIFEST `in_git` says whether a file is tracked, not whether the series adds it: the series add 1 binary on rc3
   (plywood jpg) and 3 on site (plywood jpg, cleaner tin fbx and jpg); the other listed assets are already in the bases.
5. The rc3 capture replays above (and the rc3 comparison frames) ran on the rc3 redress template before review fix
   round 1 (63766e26...). Fix round 1 changed tests, the follow-subject rule and code paths that draw the same thing
   in these scenes: the gated build keeps the same street props with the same view-check distances (12.618 /
   12.689 / 12.628 m), the palm's PadTopZ is the same 0.07 m, and the demo camera follows the car in every street
   scene. The current templates are those in the table above.
6. L4 refusals (scenes the layer left as built, e.g. where the demo camera does not follow the car): none in the gated builds (rc3 19 scenes, site 29 scenes; tests/measure-clearance-<branch>.json.results.json).
7. v2 review (opus, site a8a9b211..89a2ff5e): spec ok, quality approved, no critical or important findings; six minor
   ones left as they are (test and code hygiene, none touches physics): a dead copy of the old-gear switch-off in the
   commanded-humanoid loop; the vest test's 8-16 mm bounds come from the production constant; the shared
   RedressPoseReplayV3 test tool now calls site-only test code (it differs between the branches); duplicated pose-apply
   and gear-measure code with a missing vertex-count guard; small comment nits. The layer still reports its version
   as "redress-v1" (RedressV3.Version) in RedressRecordV3 and the REDRESS log lines; identify a v2 build by its
   patch sha256 and template sha256, not by that string.
