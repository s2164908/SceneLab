# Unity worker I/O contract, stage 3 (v2)

This page covers the stage 3 builder: the owned C# builder that reads SceneSpec v2 and runs the
deterministic phases P0 to P9 ([`stage3/03_agent_architecture.md`](stage3/03_agent_architecture.md#81-build-phases-p0-to-p9)).
The stage 2 contract, [`unity_io_contract.md`](unity_io_contract.md), is unchanged and still governs the
`pipe_v1` family. What is verified is recorded in [`status.md`](status.md), which wins over this page.

## 1. Where the v2 builder lives, and why

The v2 builder is a separate Unity project, `UnityProjectV2/`. Its `Packages/` and `ProjectSettings/`
were copied from `UnityProject/`, so the same pinned editor, URP and Test Framework run it; only the
layer names in `ProjectSettings/TagManager.asset` differ (§4). `UnityProject/` stays byte-identical.
Any byte under `UnityProject/{Assets,Packages,ProjectSettings}` changes its template hash, which
`config/runtime.lock.json` pins and `benchmarks/heldout_v1.lock.json` freezes for the held-out pilot.
`tests/unity_v2/test_scenespec_v2_check.py::test_the_stage2_template_is_untouched` guards this.

The template's C# is in `UnityProjectV2/Assets/SceneLabV2/`:

| Folder | Assembly | Contents |
|---|---|---|
| `Runtime/Json` | `SceneLab.V2.Runtime` | the owned strict JSON parser and canonical writer (`JsonValue`, `PythonFloat`, `JsonObjectReader`) |
| `Runtime/Spec` | `SceneLab.V2.Runtime` | the SceneSpec v2 and Catalogue v2 DTOs, motif expansion, the wall layout, the template hash |
| `Runtime/Scene` | `SceneLab.V2.Runtime` | `SceneEntity`, names and layers, floor triangulation, feature solids |
| `Editor` | `SceneLab.V2.Editor` | `BuildEntryV2`, the phase builder `SceneBuilderV2`, `PhaseLog`, `HierarchyLog` |
| `Tests/EditMode` | `SceneLab.V2.EditModeTests` | the EditMode suite (§6) |

`Runtime/Json` and `Runtime/Spec` use no UnityEngine type. `tools/SceneSpecV2Check` compiles them with
the repo-local .NET SDK, and `tests/unity_v2/` checks them against the Python v2 contracts in CI.
The checks cover: the DTOs round-trip every fixture under `fixtures/v2/` byte for byte, the float
formatting reproduces Python's `repr`, motif expansion equals `scenelab.contracts.v2.motifs`, and the
template hash equals `scenelab.workers.runtime.template_sha256`.

## 2. Inputs and launches

The workspace layout is stage 2's (`unity_io_contract.md` §1), with one more input:

```
<workspace>/in/spec.json        canonical SceneSpec v2 bytes (canonical_json_bytes); template_ref filled by the runner
<workspace>/in/catalogue.json   canonical Catalogue v2 bytes; sha256 equals spec.template_ref.catalogue_sha256
<workspace>/in/capture_profile.json  the task's capture profile (§15; optional: without it no camera frames are captured)
<workspace>/out/                every output
```

1. **Build**: `[UNITY, -force-vulkan, -batchmode, -quit, -projectPath, WORKSPACE, -executeMethod,
   SceneLab.V2.Editor.BuildEntryV2.Build, -sceneLabSpec, <abs in/spec.json>, -sceneLabCatalogue,
   <abs in/catalogue.json>, -sceneLabOut, <abs out>, -logFile, <abs out/editor.log>]`. The process
   exits 0 only when every phase succeeded.
2. **EditMode tests**: `[UNITY, -force-vulkan, -batchmode, -runTests, -projectPath, WORKSPACE,
   -testPlatform, EditMode, -assemblyNames, SceneLab.V2.EditModeTests, -testResults, <abs out/editmode.xml>,
   -sceneLabOut, <abs out>, -logFile, <abs out/editmode.log>]`. The tests read `in/spec.json` and
   `in/catalogue.json`.
3. **PlayMode** (P9): `[UNITY, -force-vulkan, -batchmode, -runTests, -projectPath, WORKSPACE, -testPlatform, PlayMode,
   -assemblyNames, SceneLab.V2.PlayModeTests, -testResults, <abs out/playmode.xml>, -sceneLabOut, <abs out>,
   -logFile, <abs out/playmode.log>]`. `EpisodeTelemetryTests` loads the scene the Build launch saved and runs the
   2 s pre-roll and the 30 s episode (§8); it reads `in/spec.json` and, when present, `in/episode.json`: the seed and
   the spec hash it belongs to, or the whole `EpisodeInputsV2`, whose perturbations, controller and held-out camera the
   episode applies (§16).

`scripts/unity_v2_suite.py` runs launches 1 and 2 under the pinned editor until the v2 job runner exists.
It fills `template_ref.template_sha256` from the template it copies, then checks the named tests and the
DTO's byte identity. `--playmode` adds launch 3 and copies the episode's files to `<out>/episode/`. Run it under the
worker lock. `scripts/unity_v2_episode_check.py` then reads an `episode/` directory with E1's strict readers and runs the
v2 verifier on it.

## 3. Outputs

| File | Writer | Content |
|---|---|---|
| `build_receipt.json` | Build | `{"schema_version":"2.0","success","scene_path":"Assets/SceneLabV2/Scenes/SceneV2.unity","spec_sha256","builder_version":"scenelab.builder.spec2.0","unity_version","entity_count","errors":[...],"warnings":[...]}` |
| `build_phases.json` | Build | `{"schema_version":"1.0","builder_version","scene_id","family","spec_sha256","success","phases":[...]}` with exactly ten phase records P0 to P9, in order: `{"phase","name","status","actions","counts","values","pending":[{"what","item"}],"warnings","errors","wall_ms"}`. `status` is `done`, `partial` (it ran; the parts `pending` names wait on a later backlog item), `pending` (not built yet), `skipped` (not this caller's job, or an earlier phase failed) or `failed`. Every field except `wall_ms` depends only on the spec, the catalogue and the template |
| `hierarchy.json` | Build | `{"schema_version":"2.0","builder_version","scene_id","family","spec_sha256","unity_version","fixed_timestep_s","root":"SceneLabRoot","entities":[...],"entity_counts","nodes":[...],"node_count","missing_script_count","camera_ids"}`. `entities` holds one record per spec entity, sorted by pointer: `pointer`, `collection`, `id`, `name`, `role`, `placeholder`, `layer`, world `position`, `euler_deg`, `lossy_scale`, `render_bounds` and `collider_bounds` (world AABBs, `center` and `size`), and `nav` (`obstacle`: `none`, `not_carving` or `carving`; `not_walkable_modifier`). `nodes` lists every GameObject under the root in hierarchy order: `path` (names joined by `/`, with `~` and `/` inside a name escaped as in RFC 6901), `name`, `layer`, `tag`, `active`, `components`, the local transform and `missing_script_count`. Numbers are rounded to 1e-6 |
| `dto_roundtrip.json` | EditMode | the DTO's canonical bytes; equal to `in/spec.json` byte for byte |
| `dto_roundtrip_report.json` | EditMode | `spec_sha256`, `dto_sha256`, `structural_difference` (null when equal), `bytes_identical` |
| `editmode.xml` | EditMode | NUnit 3 XML |
| `episode/telemetry/<robot_id>.csv` | PlayMode | telemetry v2, one file per robot (§8) |
| `episode/trace/trace_header.json`, `objects.jsonl`, `navtrace.jsonl`, `lights.jsonl` | PlayMode | the traces E1's verifier reads (§8) |
| `episode/episode_receipt.json` | PlayMode | row counts, the physics-step check, determinism hashes, the trace's line counts and hash; `capture` (shots, wall seconds) when a profile was staged |
| `first_in_session/capture/frames.json`, `canonical/*.png`, `probe_a/*.png`, `probe_b/*.png` | PlayMode | the session's first episode's canonical frames and shadow probes (§15) |
| `playmode.xml` | PlayMode | NUnit 3 XML |

The saved scene is `Assets/SceneLabV2/Scenes/SceneV2.unity` (fixed name) with its NavMesh data in
`SceneV2_NavMesh_<agent type>.asset`, one per robot agent type.

## 4. Scene contract

- **Names.** The root is `SceneLabRoot`, with groups `Shell`, `Objects`, `Robots`, `Lighting` and `Cameras`.
  Each spec object is `obj:<id>`, and each motif member is `obj:<motif_id>/<k>`. Robots are `robot:<id>`,
  punctual lights `light:<id>` and the sun `light:sun`. Rooms, openings, features and yard tiles are
  `shell:room:<id>`, `shell:opening:<id>`, `shell:feature:<id>` and `shell:tile:<cell>`, the yard ground is
  `shell:ground`, and the presentation camera is `cam:presentation`. Every one of them carries a
  `SceneEntity` with its spec pointer (for example `/objects/cart_01`). A motif member has the
  pseudo-pointer `/motifs/<motif_id>/members/<k>`, because members have no field of their own and
  findings on them are redirected to `/motifs/<motif_id>/params` (03 §7.3).
- **Layers** (template-owned): `Support` (floors, yard ground, thresholds, curbs, ramps), `Shell` (walls),
  `Furniture`, `NavCarving`, `NavIgnored`, `Mover`, `Robot` and `Limb` (humanoid capsules, S3-B26). The spec's
  `navigation.include_layers` values map as `floor` to `Support`, `shell` to `Shell` and `furniture` to
  `Furniture`.
- **nav.role** alone decides layers, bake membership and obstacles (03 §8.1):

  | `nav.role` | Static object (P2) | Mover or dynamic prop (P5, layer `Mover`) |
  |---|---|---|
  | `obstacle_static` | layer `Furniture`, baked as not walkable | `NavMeshObstacle`, carving off |
  | `obstacle_carving` | layer `NavCarving`, outside the bake; carving `NavMeshObstacle` added at P5 | `NavMeshObstacle`, carving on |
  | `ignored` | layer `NavIgnored`, outside the bake, no obstacle | no obstacle |

- **Shell geometry.** Floors are the room polygons, triangulated, with their tops at y = 0. Walls follow
  the pre-check's zero-thickness edges. An exterior wall is 0.1 m thick and lies outside the polygon, so
  its inner face is on the edge. A wall that two rooms share is a 0.02 m partition centred on the line.
  An opening is cut through every collinear wall at `wall_ref`: a door from the floor to its top, a
  window above `sill_m` and below its top. A threshold or curb is a box `width_m × height_m × depth_m`
  on the floor at its pose. A ramp is a wedge that rises along the direction of travel over its run
  `depth_m` (how it meets the ground at its top end is settled at S3-B25 T5 and S3-B34). The yard ground
  is one slab over `[0, x_m] × [0, z_m]`, and tiles are placed transforms until S3-B34.
- **Objects** are the catalogue's box (pivot at its bottom centre) as a placeholder, or, for a catalogue whose models are baked (§11),
  that box as the collision shape (`collider`, no renderer) under a `visual` child. A hinged asset gets a `hinge` child at
  `hinge_offset_x_m`, which S3-B29 rotates.
- **Lights.** Lighting is realtime only. The sun's rotation is `Euler(elevation, azimuth + 180, 0)`, so
  azimuth is the bearing towards the sun, clockwise from +z. A light attached to a body is parented and
  keeps its world pose; for a Jackal it goes under the articulation chassis (`JackalDrive.Root`), because the robot's holder never moves.
- **Determinism.** Every collection is iterated in code point order of its ids. Two builds of one spec
  give the same `hierarchy.json`; `RebuildTwice_GivesOneRootAndAnIdenticalHierarchy` checks this.

## 5. Phases as built (S3-B23)

| Phase | What runs now | Pending (backlog item) |
|---|---|---|
| P0 template | family and shell kind; template hash verified against `template_ref` (Build launch); catalogue hash verified; template timestep, gravity and layers checked; root and groups | Library snapshot hash (S3-B32) |
| P1 shell | floors, walls with openings, feature solids, yard ground and tile transforms | tile meshes (S3-B34), the ramp's top end (S3-B25, S3-B34) |
| P2 static objects, motifs | static objects and motif members on catalogue boxes, nav layers; the baked models and owned shapes of the catalogue as `visual` children (§11) | |
| P3 sync and cross-check | `Physics.SyncTransforms()`; static object pairs and object against wall penetration > 0.01 m; floor and instance support gaps > 0.01 m (logged; the Python pre-check decides) | |
| P4 NavMesh | one `NavMeshSurface.BuildNavMesh()` per robot agent type (`humanoid_kin_v1`, `jackal_ab_v1`; type 0 only when the spec has no robot) over `include_layers` with physics colliders | the humanoid's r_h on the admitted avatar (S3-B26 T9); the Jackal's radius is fixed at G1b |
| P5 dynamic, movers, robots | movers and dynamic props with `Rigidbody` and their obstacles; the humanoid rig; the Jackal prefab with its drive and follower (§9; the catalogue footprint box when the prefab is absent); **the static gates** (§11) on every body as built, once all of them exist | the admitted humanoid avatar (S3-B26) |
| P6 lights | sun and punctual lights, shadow modes, attachment; `/lighting/urp` is left to the episode (`UrpOverride`) and `/lighting/exposure` to the capture (§15, §17) | |
| P7 cameras | the presentation camera (disabled, never read by a gate) | measurement cameras (S3-B30) |
| P8 save | scene and NavMesh data saved (Build launch) | the named gate tests (S3-B31) |
| P9 PlayMode | the 2 s pre-roll and the 30 s episode with telemetry v2 and the traces (`EpisodeRunner`, S3-B27, §8) | keyframe playback of movers (S3-B29); probe streams (S3-B30) |

`pipe_v1` is refused at P0: it builds only through the stage 2 builder in `UnityProject/` (05 §4.4).

## 6. EditMode test names

`SceneLab.V2.EditModeTests`: `SceneSpecV2DtoTests.SceneSpecV2Dto_RoundTrips_CanonicalFixture` (the S3-B23
acceptance test), `SceneSpecV2Dto_CanonicalBytes_EqualTheSpecBytes`, `SceneSpecV2Dto_RejectsAnUnknownKey`,
`Json_RejectsDuplicateKeysAndNonFiniteNumbers`, `Json_WritesFloatsAsPythonRepr` (ten cases),
`Json_CanonicalForm_SortsKeysByCodePointAndEscapesLikePython`; `SceneBuilderV2Tests.Builder_LogsPhasesP0ToP9_InOrder`,
`EveryEntity_IsNamedByItsId_AndCarriesItsPointer`, `RebuildTwice_GivesOneRootAndAnIdenticalHierarchy`,
`NavRole_DerivesLayerBakeAndObstacle`, `NoMissingScripts`, `Sun_PointsAwayFromItsCompassBearing`,
`MotifMembers_AreNamedObjMotifSlashK`, `HingedMover_CarvesWithItsLeaf`, `LightAttachedToAJackal_FollowsItsChassis`, `FeatureSolids_FaceOutward`,
`Floor_TriangulatesAConcaveRoom`; `SpecApplicationTests` (seven read-back tests of the spec on the built scene, §17); `JackalTests.Payload_PutsTheLoadedRobotsCentreOfMassAtComHeight`.
They run against whatever spec the job supplies and never assert a value of a fixture
(`test_no_unity_v2_test_names_a_fixture_value`).

## 7. The humanoid (S3-B26, placeholder until OD-11)

`humanoid_kin_v1` robots are built at P5 with `SceneLab.V2.Humanoid` (`Runtime/Humanoid`), described in
05 §5.2, until the avatar is admitted:

- **Body.** A `CharacterController` (height 1.8 m, radius 0.25 m, step 0.20 m, slope 45°) on the `Robot`
  layer, plus a kinematic mirror capsule on the `Limb` layer, which DM2a's depth query reads (a
  controller slides, so its own penetration stays near zero). Limb capsules for the upper arm, forearm
  and hand, and for the thigh, shin and foot on each side, are named `limb:<segment>_<l|r>` and sit on
  the `Limb` layer, which the controller ignores. `params.base_offset_m` lowers or raises the model
  (DM4b). Until the avatar arrives, the meshes are the capsules themselves, posed by a deterministic
  procedural walk (`HumanoidRig`).
- **Driver** `humanoid_navmesh_cc_v1` (`HumanoidDriver`). A `NavMeshAgent` with `updatePosition = false`
  gives the path and the desired velocity, and the controller moves the body: one transform authority.
  The settings are no local avoidance, `autoRepath` plus an owned replan every 1.0 s, stopping distance
  0.1 m, acceleration 8 m/s², angular speed 120°/s and `autoBraking`. `ApplyHeldOutSwap` makes seed 66's
  two changes (high-quality avoidance, replan every 0.5 s). The route is the waypoints, then the goal.
  The driver steps only in `FixedUpdate`.
- **Swing envelope and r_h** (`SwingEnvelope`): the farthest lateral reach of the forearm and hand
  capsules in the body's frame, split into straight walking and turning (yaw rate above 5°/s);
  r_h = envelope + 0.05 m. The template's placeholder value is 0.45 m (`HumanoidBody.NavigationRadiusM`),
  so the doorway rule gives a 1.0 m door. T9 re-measures r_h on the admitted avatar and G1b fixes it.
- **NavMesh agent type.** The humanoid has its own agent type, `humanoid_kin_v1`, in
  `ProjectSettings/NavMeshAreas.asset`: radius `NavigationRadiusM`, height 1.8 m, step 0.20 m, slope 45°,
  voxel `NavBake.VoxelSizeM` (0.025 m). Bake settings come from that registry, so a `NavMeshSurface` for the
  humanoid sets `agentTypeID = NavBake.AgentTypeId("humanoid_kin_v1")`. `NavMesh.CreateSettings()` does not
  do it: it returns a copy of the defaults (radius 0.5 m, height 2 m) that no surface reads, which is why
  the first doorway runs baked a 0.5 m agent for the 0.45 m body and found no way through the 1.0 m door
  (`artifacts/humanoid-doorway-sweep-r1/`). With the right radius the door rule works: the eroded corridor
  of 2 r_h + 0.10 m is 0.10 m, and a corridor of 0.05 m stays open from a 0.025 m voxel down. P4 now bakes the humanoid's type and the Jackal's, one NavMesh each, saved as `SceneV2_NavMesh_<agent type>.asset` (§9).
- **Limb clearance** (DM2b): the smallest surface distance from any limb capsule to a collider outside
  the Support, Robot and Limb layers, and the penetration depth from `Physics.ComputePenetration` with
  the capsule's current pose.
- **Admitted avatar** (T8): `HumanoidAvatarBinding.Bind` hangs the same capsules between a Mecanim
  humanoid's bones (the hand to the middle finger's first joint, the foot to the toes) and leaves the
  pose to its Animator. It is tested on a synthetic humanoid built with `AvatarBuilder`.

PlayMode tests (`SceneLab.V2.PlayModeTests`, `HumanoidPlaceholderTests`):
`Placeholder_HandsHangOutsideTheShoulders`, `Placeholder_SwingEnvelope_StraightAndTurnsUpTo90Deg`,
`Placeholder_WalksThroughADoorwaySizedByTheRule` and `Placeholder_ReplaysAreIdentical`. They write
`humanoid_placeholder.json` to `-sceneLabOut`. EditMode: `HumanoidBindingTests.Binding_HangsOneCapsuleOnEachArmAndLegSegment`
`Envelope_ReadsTheBoundAvatar` and `NavAgentType_Humanoid_MatchesTheBodyAndTheBake` (the registry agrees with the
body constants). Every number they produce is labelled placeholder. The doorway sweep
(`SceneLab.V2.DiagnosticTests`, run by `scripts/unity_v2_playmode.py`) logs, for each door width and voxel size,
the NavMesh strip across the door plane, the path status and a real walk.

**The avatars' radius measurement (T9).** `SceneLab.V2.DiagnosticTests.AvatarTurnTestsBase` measures an avatar's lateral forearm and hand envelope walking through the driver
(a `NavMeshAgent` plans, the `CharacterController` moves the body, the walk clip plays on the `Animator` through a one-state controller) on a straight route and on turns of 45 and 90
degrees, at the template height of 1.8 m: r_h is the envelope plus 0.05 m and a door is `max(1.0, 2 r_h + 0.10)` m (05 §4.2, §5.2), with nothing asserted (the decision is the operator's, G1a).
`A03TurnTests` measures the committed CC0 avatar (`artifacts/humanoid-a03-turns-r4/`; the refactor reproduces it exactly). **`A02TurnTests` measures Unity Starter Assets, whose bytes (Tier 2) stay
outside git**: `scripts/unity_v2_playmode.py --stage SRC=Assets/SceneLabV2/Catalogue/A02 --stage-hashes HASHES.json` copies the operator's extracted set
(`/data/scenelab-assets/admitted/unity-starter-assets-thirdperson/`, with every `.meta`) into the disposable workspace, checks it against the hash record in both directions and records its file count,
bytes and tree hash in `summary.json`; the test then finds, without fixed names, the skinned armature (the skinned model that defines its own humanoid Avatar, then the one with the most triangles; made Humanoid, and said so in the report, if its `.meta` is not), its Avatar, the
controller's locomotion blend tree (every blend tree is listed in the report; the tree in the state named like walk, else the one with idle and run children, is used; its child named like walk, and not like land, jump, turn, start or stop,
gives the clip, and that child's threshold on a parameter named like Speed the drive speed in m/s) and writes `a02_turns.json`. The model carries a receiver for the animation events a packaged clip may carry (`AnimationEventSink`: `OnFootstep`, `OnLand`),
because Unity logs an unreceived event as an error and a PlayMode test fails on that. A dry run on a stand-in package built from A03's files is in `artifacts/humanoid-a02-prep-r1/`; it is not an A02 measurement.
**A02's measurement** (`artifacts/humanoid-a02-turns-r1/`, 2026-10-19): `Walk_N` at 2.0 m/s from the 'Idle Walk Run Blend' state gives an envelope of 0.3504 m on the straight route and on turns of 45 and 90 degrees, so **r_h is 0.4004 m**, below the placeholder's 0.45 m and the 0.50 m trigger, and the door rule gives 1.0 m (against 1.23 to 1.29 m for A03). The operator decided on 19 Oct (DEC-40) that A02 is the template humanoid for the apartment and yard families, so the doors stay at the rule's 1.0 m floor with no layout change; the template's placeholder radius `HumanoidBody.NavigationRadiusM` (0.45 m) is unchanged by this PR.
**T9's foot-skating ratio** (`artifacts/humanoid-a02-skating-r1/`): `AvatarTurnTestsBase.FootSkating_OnAStraightWalk` walks the avatar 12 m straight through the same driver and writes, for every step, each foot's capsule middle and lowest point, the ankle bone, the toe bone and the agent's speed (`<avatar>_skating_<clip>.csv`) and a summary under the capsule reading (`<avatar>_skating.json`); `scripts/stage3_foot_skating.py` computes DM4a (a foot's horizontal speed above 0.5 m/s while its height above its resting height is below 0.05 m) from the traces for every reading the data allows (the capsule's middle with its sole, the toe bone, the ankle bone; the resting height as the lowest height of the walk or the first step's; all moving or the steady steps; a threshold grid). The plan's 'rest at t = 0' is only meaningful when the clip's first frame has the foot down, which neither A02's nor A03's does. A02 `Walk_N` at 2.0 m/s gives 8.5 percent with the toe bone and the planted rest over the steady steps (11 to 16 percent with the capsule's sole), against T9's 10 percent; A03 gives 55 to 71 percent at 1.2 m/s. The tests assert that the walk arrives and has enough steps, not a ratio. **The pass is narrow and reading-dependent** (11 to 16 percent with the capsule's sole, 3.5 to 36.8 percent across contact heights of 0.03 to 0.08 m): the manager's reading of 19 Oct (reversible, for the operator's next decision bar) is that T9 passes on A02 with the toe bone, the clip's lowest toe height as the resting height and the plan's 0.05 m and 0.5 m/s on the steady steps of a straight walk at the blend tree's 2.0 m/s; DM4a stays a soft gate in the humanoid profile, its tolerance is set above the clean-control value at burn-in, and the plan's fallback chain (root motion, foot IK, a driver artefact) goes to the operator only if the clean controls exceed it; the humanoid driver is unchanged. A02's run clip at 6.0 m/s and A03 at 1.2 m/s are reported as measured, not as pass or fail.
**Correction (20 Oct, the operator's decision DEC-42; the paragraph above is kept as history):** DM4a's definition for the soft gate is the **steady-steps reading**: a foot's resting height is its lowest height above the floor under the toe over the steady steps (`scripts/stage3_foot_skating.py`: `episode_dm4a`, the default; the whole-walk minimum is returned next to it as `alternative`). **T9: 14.13 percent under DM4a's definition (steady steps), 8.48 percent under the whole-walk minimum; the 10 percent limit is not met under the adopted definition; recorded, not a stop (DM4a soft, tolerance at burn-in).** The 8.48 percent is the reading T9 was first accepted under and stays recorded as the sensitivity (it depends on one foot's lowest toe, at the walk's first frames: 0.0245 m against 0.0434 m over the steady steps); `Run_N` and A03 are the same under both readings. DM4a stays a soft gate in the humanoid profile with its tolerance above the clean controls set at the burn-in, and the plan's fallback chain (root motion, foot IK, a driver artefact) goes to the operator only if the burn-in cannot separate D8 from the clean controls.

**A02 as the humanoid's body in a build (2026-10-20, S3-B26, DEC-40; `artifacts/a02-build-r1/`).** DEC-40 made A02 the template humanoid and said that a job stages it read-only with a hash record and that a placeholder is used only where the bytes cannot be present. `scripts/unity_v2_suite.py --stage SRC=Assets/SceneLabV2/Catalogue/A02 --stage-hashes HASHES.json` copies the operator's files into the disposable workspace (checked against the record in both directions; file count, bytes and tree hash in `summary.json` under `staged`), runs one editor import pass, and pins **the staged workspace's template hash** in the spec (a build with A02 and one without it are different templates). When `Assets/SceneLabV2/Catalogue/A02` is in the workspace, `SceneBuilderV2.BuildHumanoid` builds the body with `HumanoidAvatarBuild`: the skinned armature (found by the radius test's rules), scaled to 1.8 m by its visible skinned bounds, its own Humanoid Avatar, a controller `Assets/SceneLabV2/Scenes/A02_locomotion.controller` with a blend tree Idle / Walk / Run on the `Speed` parameter at the package's clip thresholds (walk 2.0 m/s) that `HumanoidDriver` drives from the speed it walks at, an owned material, the twelve limb capsules and the body mirror bound to its bones, and `HumanoidAnimationEvents` (a receiver for the clips' `OnFootstep` and `OnLand`: Unity logs an unreceived event as an error and a PlayMode test fails on that); the Animator updates once per physics step (`AnimatorUpdateMode.Fixed`). P5 records which body was built (`humanoid_body`), the avatar's scale and the walk speed. Without the staged bytes the placeholder rig is built as before. **`EpisodeRunner` rebinds every robot's Animator and evaluates it once at zero time after the episode's first yield**, so that two episodes of one editor session start from the clips' first frame (without it, two runs of a session differed in the avatar's pose by up to 4 mm and `Episode_ReplaysAreIdentical` failed with A02). With A02: the yard suite passes (PlayMode 19 of 19, EditMode 50 of 50), the clean humanoid on the draft apartment passes every gate on three seeds and its three fresh-launch replays are bit-identical, and D9 (feet sunk 5 cm) is detected on three seeds. The build's navigation radius is still the placeholder's `NavigationRadiusM` (0.45 m); the final radius is decided at G1b.

**Body-parameter amendment after T9 (2026-10-20, approved by the manager in two steps, shown to the operator: reversible).** The controller's step offset and the humanoid NavMesh agent's climb were 0.30 m and are now **0.20 m** (`HumanoidBody.StepOffset`, `NavMeshAreas.asset`, one constant each; `HumanoidBindingTests` keeps them equal). Reason: the CharacterController's step-up probe lifts the capsule by the step offset, so its top reaches the root's height + 1.80 + 0.02 skin + the step offset; the root rests at 0.02 m on a floor and stands at 0.05 m on the draft apartment's 3 cm threshold, so at 0.30 m the probe tops out at 2.14 m (2.17 m on the threshold), above the underside (2.10 m) of the lintel of a 2.1 m door; the controller then reported the lintel as a contact (`contact_count`, and slowed from 2.0 to 1.1 m/s) for 11 steps at every door a humanoid walked through, and the clean humanoid failed `H.dyn_robot_penetration` on the draft apartment with the placeholder rig and with A02 alike (first at t = 1.06 s: the first humanoid validation runs, `artifacts/a02-build-r1/`). A first correction to 0.25 m was not enough (7 contact steps, only on the threshold: 2.12 m there); at 0.20 m the probe tops out at **2.04 m on the bare floor and 2.07 m on the threshold, 3 cm under the lintel**. A 3 cm threshold and a 5 cm curb are still climbed (`Placeholder_ClimbsA3cmThresholdAndA5cmCurb_WithoutAContactOrADetour`), the doorway test asserts that the controller reports no contact in a doorway, and the door height and width are untouched (DEC-40).

## 8. The episode: pre-roll, telemetry v2 and traces (S3-B27)

`SceneLab.V2.Episode.EpisodeRunner` (`Runtime/Episode/`) is phase P9. It runs on the scene under `SceneLabRoot`, loaded
from the saved scene, and finds robots, objects, motif members and lights through their `SceneEntity` markers.

- **Stepping.** `Time.captureDeltaTime = Time.fixedDeltaTime = 0.02 s` (spike S-STEP), so every frame is one physics
  step; no job sets a time scale. The runner counts `FixedUpdate` calls and writes the count of each row in
  `physics_steps`; a row whose count is not 1 is a `step_violations` entry and a problem in the receipt.
- **Time origin.** The runner takes the rows after each physics step: 1,601 steps give 1,601 rows. Rows `step = -100 … -1`
  (`t = -2.00 … -0.02`) are the pre-roll, with robots and movers frozen and dynamic props settling under physics. The
  robots' controllers are armed just before the step that yields row `step = 0`: the arming step warps the agent and plans,
  and the body first moves in the step after, so `t = 0` is the robots' start state with its plan made. Rows
  `step = 0 … 1500` (`t = 0.00 … 30.00`) are the 1,501 episode rows. The pre-roll is 101 steps long, one more than the
  plan's 2 s, because the first row follows the first step.
- **Telemetry** is `episode/telemetry/<robot_id>.csv`, one file per robot of the spec, header exactly
  `scenelab.verify_v2.telemetry.COLUMNS` (41 columns since 2026-10-20: 32 at first, plus nine toe columns; the plan's "≈ 60" counted the lights, which are in `lights.jsonl`
  here, and the per-wheel ω of the Jackal, which S3-B25 adds only if a gate reads it). A group that does not apply to the
  robot is empty, never zero. Numbers are finite, rounded to 1e-6 and written as Python's `repr` writes a float;
  the counts and flags are integers; `path_status` and `worst_pair_id` are text (`"idA|idB"` of spec entity ids; a wall piece
  without an entity is named by its GameObject, e.g. `wall:3`).

  | Group | Columns | Source |
  |---|---|---|
  | Time | `step`, `t`, `physics_steps` | the runner |
  | Pose and motion | `robot_x/y/z`, `robot_yaw_deg` (-180, 180], `up_y`, `support_tilt_deg` (the Support surface's angle to up under the root, empty if none within 2 m), `v_long`, `v_lat` (the root's planar displacement over the step, in its own frame, divided by 0.02 s) | the runner, every robot |
  | Wheels | `wheel_grounded_fl/fr/rl/rr` (1 when the wheel touches a Support collider this step) | Jackal only (S3-B25) |
  | Navigation | `path_status` (`complete`, `partial`, `invalid`, `none`), `remaining_distance_m` (from the root to the end of the path the controller follows now, through its remaining corners, as `NavMeshAgent.remainingDistance` counts; not the whole route), `corner_index` (the corner of that path it heads for), `speed_m_s` (planar speed over the step) | the controller; `none` and empty before it starts |
  | Penetration and contacts | `robot_max_pen_m` (the body mirror capsule's deepest `Physics.ComputePenetration` into a collider outside the Support, Robot and Limb layers), `limb_max_pen_m` (the same for every limb and hand capsule), `limb_min_margin_m` (the smallest surface distance from a limb or hand capsule to such a collider, **capped at 0.25**: 0.25 means nothing is nearer, 0 a touching pair), `prop_max_pen_m` (the deepest penetration of any mover or dynamic prop into a collider outside Support, Robot and Limb, hinged leaves also allowed against the Shell; prop against prop on every fifth step only, 05 §11.2; the same value in every robot's file), `contact_count` (distinct non-allowed pairs this step: overlaps plus the CharacterController's own hits, which slide and report no depth), `worst_pair_id` (the pair with the greatest depth, else the first touch, else empty) | the contact probe (`ContactProbe`), `SwingEnvelope`, `HumanoidDriver.StepContacts` |
  | Feet (humanoid) | `foot_l_y`, `foot_r_y` (the lowest point of each foot capsule), `floor_l_y`, `floor_r_y` (the Support surface under it, empty if none), `pelvis_y`, `torso_up_y` (the chest's up vector's y) | the rig (`HumanoidRig.pelvis`, `.chest`; the avatar's bones after T8) |
  | Toe bones (humanoid, DM4a; added 2026-10-20, before the G1c freeze) | `toe_l_x`, `toe_l_y`, `toe_l_z`, `toe_r_x`, `toe_r_y`, `toe_r_z` (world metres, the toe bones at the instant the row is complete), `toe_floor_l_y`, `toe_floor_r_y` (the floor under the toe itself; `floor_*_y` is under the capsule's middle), `anim_speed` (the Animator's Speed parameter of the step; its difference to `speed_m_s` is the clip-versus-path mismatch of 05 section 8) | written by `HumanoidTelemetry.Fill` (20 Oct): the toe bones from `Animator.GetBoneTransform` (`LeftToes`, `RightToes`) in the runner's row, after the step's animation (the same instant and bones as the T9 traces and the validation's feet side file), the support surface under each toe by a downward ray on the `Support` layer (empty where none is under it), and the Animator's `Speed` parameter; **empty for the Jackal and for a humanoid whose avatar has no toe bones or no `Speed` parameter (the placeholder rig)** (`EpisodeTelemetryTests.Episode_ToeColumns_AreFilledExactlyForAHumanoidWithToeBones` asserts exactly that, under whichever body the job built); the verifier's soft gate `H.dyn_foot_skating` (DM4a, the T9 reading: toe bone, rest = the foot's lowest height above the floor under the toe over the steady steps, 0.05 m, 0.5 m/s, steady = 90 percent of the drive speed) reads them and is not evaluated while they are empty |
  | Cost | `metric_us` (wall-clock microseconds this robot's row took) | the runner |

  `metric_us` is the only robot column that differs between replays by design; `TelemetryTable.DeterminismSha256()` hashes the file with
  it emptied (and, since 22 Oct, the scene-wide `prop_max_pen_m`: below). `Episode_ReplaysAreIdentical` runs one scene three times in one editor session and requires every robot's hash,
  `navtrace.jsonl` and `lights.jsonl` to be identical in all three; `objects.jsonl` may differ only by the settling of a dynamic
  prop (bounded at 1e-4 m and 0.01°, and reported in `replays.json`): the real runs showed 1.0e-6 m and 4.6e-5° at the first
  sample (`t = -2.0`) of a chair resting on the floor, and 1e-6° on four crates, between the first run of an editor session and
  later ones (`artifacts/telemetry-v2-r3/`, `-r4/`). The robot's telemetry, the navtrace and the lights were identical in every fresh
  launch measured (`scripts/unity_v2_launch_compare.py`); the whole trace was identical between two fresh launches of identical project bytes
  (three pairs), and the first object sample took the other of its two states in a project that differed only in a test file, so a gate must not read it.
  **Since 22 Oct the determinism hash is the robot's own state:** `DeterminismSha256()` empties `prop_max_pen_m` as well as
  `metric_us`. That column is scene-wide (the deepest penetration of any mover or dynamic prop, the same value in every robot's file)
  and carried the same settling into the robots' hashes: on the apartment's humanoid variant, a dynamic prop (`coat_rack_01`) settles
  into one of two states in the first pre-roll steps, `prop_max_pen_m` differed by at most 2e-6 m on steps -100 to -91, and every
  other cell of the humanoid was bit-identical, so `Episode_ReplaysAreIdentical` failed on a humanoid that replays bit for bit
  (`artifacts/humanoid-replay-diag-r1/`). The test now compares the column apart, within the props' settling bound (1e-4 m), and reports
  its largest difference in `replays.json` (`prop_max_pen_max_difference_m`); E1's `compare_replays` does the same
  (`verify_v2/defects.py: SCENE_COLUMNS`, `scene_columns_within_bound`). **The receipts' `determinism_sha256` changed once with this**:
  a hash written before 22 Oct and one written after it differ for every robot, by construction, and compare only within one template.
  **The first object sample has its own bound (since 22 Oct, the manager's decision).** The props' settling is not always 1e-6 m: at
  the first object sample (t = -2.0) the apartment's `floor_lamp_01` took two states 0.11 mm apart and `coat_rack_01` two states 5 um
  apart (`artifacts/humanoid-replay-diag-r1/`), against the chair's 1e-6 m that set the bound, and every later sample was
  bit-identical. `Episode_ReplaysAreIdentical` therefore bounds the first sample at 1 mm, about 9 times the largest difference seen,
  set before the burn-in and revisited there, and reports it apart (`objects_first_sample_max_centre_difference_m`); every later sample
  keeps 1e-4 m and 0.01 degrees. That is sound because no gate reads a pre-roll object sample (the rule above), which
  `tests/verify_v2/test_gates_ignore_the_pre_roll_object_samples.py` pins. **A verifier-semantics correction came with it: OB-MOVE and
  OB-PROX read the episode's object samples (t >= 0); until 22 Oct they also read the pre-roll** (`verify_v2/obligations.py:
  episode_samples`). The test above caught it (a pre-roll sample on the route flipped both from fail to pass); on 124 recorded
  episodes (the apartment validation r2, the yard validation r1 and the spec-apply audit's runs) no verdict and no value changes
  (`artifacts/humanoid-replay-diag-r1/obligation_recheck.json`), because a mover is frozen at its t = 0 pose through the pre-roll.
- **Script execution order (a latent risk, on the G1c freeze list).** Nothing pins the order of `FixedUpdate` between the humanoid's
  driver (`HumanoidDriver`), a mover's playback (`MoverPlayback`) and the runner's step counter; Unity leaves the order of different
  script types undefined unless `[DefaultExecutionOrder]` or the project settings fix it (only a validation hook sets one). No run so far
  shows an effect (the humanoid's replays are bit-identical, 22 Oct), and pinning it now could change today's behaviour, so it is fixed
  at the G1c freeze with the template, not before (the manager, 22 Oct).
- **Traces** are `episode/trace/`: `trace_header.json` (`spec_sha256` of `in/spec.json`, `episode_seed` from
  `in/episode.json` or 0, `simulated: false`), `objects.jsonl` (every spec object and motif member's world OBB, yaw only,
  every 0.5 s from t = -2 to 30; the first `BoxCollider` under the entity, so a hinged leaf reports the leaf),
  `navtrace.jsonl` (each robot's root, heading, speed, the status and the corners of its remaining route planned from where
  it stands through the waypoints it has not reached, on its own agent type, every 0.5 s; a robot with no controller or no
  route ahead reports `none` and no corners) and `lights.jsonl` (the sun as `sun` and every punctual light, world pose in
  degrees, every step). Shapes are `schemas/v2/{TraceHeader,ObjectSample,NavSample,LightSample}.json`; values outside the
  schemas' ranges (positions beyond 100 m) are clamped and counted in `trace.clamped_values`.
- **Physics-driven robots (the articulation Jackal) are not bit-reproducible.** `IRobotTelemetry.PhysicsDriven` marks them. In the apartment the Jackal's pose after its first
  physics step scatters in a band of about 0.2 mm around the spawn from launch to launch, and two fresh launches of identical project bytes differ by up to 2.0 cm in position and 2.6 degrees in
  yaw over an episode (2 to 7 mm in the pre-roll, arrival within 0.06 s; `artifacts/jackal-reproducibility-r1/`); None of Enhanced Determinism, one job worker, address-space randomization off or a frozen chassis removes it: the pose after the first step takes one of a finite set of values, and the evolution after it is deterministic. In five fresh launches the planar position differs by up to 6.7 cm and the yaw by up to 5.7 degrees (the gate values by 0.08 s of arrival, 0.02 s of stuck, 2.5 degrees of tip-over; no outcome flips). More solver iterations on the Jackal shrink it, and the template uses 150 (`JackalBody.SolverIterations`, `SolverVelocityIterations`; the manager's decision of 18 Oct): at most 24 mm and 3.6 degrees in five launches of a trial option, the pre-roll 0.2 mm (`artifacts/jackal-solver-r1/`), and at most 43 mm and 3.4 degrees in five launches at the final head, the pre-roll 0.04 mm, arrival 6.60 to 6.64 s, no outcome flip (`artifacts/jackal-solver-r2/`); 400 is the next lever. The humanoid, the
  placeholder box, the props and the lights are bit-reproducible across fresh launches. Within one editor session later runs of the Jackal also drift from the first (9 to 30 mm).
  `Episode_ReplaysAreIdentical` therefore asserts a physics-driven robot by outcome (it arrives in every run, within 0.5 s of run 1's arrival), reports its drift in `replays.json`
  and does not compare the navtrace, which holds the robot's pose. Campaign determinism rests on fresh launches: replay hashes, the recompute and the control bands need a
  tolerance above the observed deviation for this robot (05 "Template-owned determinism"), not bit-equality.
- **Not in this item.** Applying `EpisodeInputsV2`'s perturbations (the robots' `effective_spawn`, `light_gain`, mover time
  offsets, the controller swap and the held-out camera: S3-B35, now §16, which also records the seed-66-only reading of
  the held-out camera with both quotes) and the probe streams (S3-B30); mover keyframes (§10) and the
  Jackal (§9) are separate items. A robot with no driver (the Jackal until S3-B25) has pose,
  contacts and `none` navigation, so DM3's `blocked(0)` fails for it; that is the honest answer until it navigates.
- **PlayMode tests** (`SceneLab.V2.PlayModeTests`, `EpisodeTelemetryTests`): `Episode_WritesTelemetryV2_ForEveryRobot` (one table
  per robot of the spec; 100 + 1,501 rows; the header is the contract's; every row one physics step; no clamped trace value) and
  `Episode_ReplaysAreIdentical`. They name no fixture value.
- **Offline checks.** `TelemetryTable.cs` and `TraceLog.cs` have no UnityEngine dependency and compile in
  `tools/SceneSpecV2Check` (`telemetry-columns`, `telemetry-demo`, `path-progress`); `tests/unity_v2/test_telemetry_v2.py`
  compares the column list with E1's, writes an episode through the C# writers and reads it back with E1's strict readers.

## 9. The Jackal (S3-B25)

`jackal_ab_v1` robots are built at P5 from the baked prefab `Assets/SceneLabV2/Catalogue/A01/jackal_ab_v1.prefab` (A01, `jackal_description`
0.8.10, BSD-3-Clause, Tier 1) with `SceneLab.V2.Jackal` (`Runtime/Jackal`), described in 05 §5.1.

- **Import and bake (T1 to T3), offline.** `scripts/unity_v2_jackal_import.py` copies `UnityProjectV2/` to a disposable workspace and
  overlays the URDF-Importer v0.5.2 (commit `90f353e`; only its `Runtime/`, from `/data/scenelab-assets/tools/urdf-importer-v0.5.2/`,
  tarball sha256 checked), `tools/jackal_import/Editor/`, the expanded URDF (`Catalogue/A01/source/jackal.urdf`) and A01's three STL meshes (sha256 checked against
  `docs/stage3/assets/catalogue_manifest_draft.json`), so the run template never contains the importer or its native libraries.
  `scripts/jackal_urdf_expand.py` made `Catalogue/A01/source/jackal.urdf` from the xacro with an `ast`-whitelisted evaluator and the plan's
  reductions: six links (`base_link`, `chassis_link`, four wheels), five joints, 18.431 kg; the sensors, mounts and Gazebo blocks are
  dropped and the two visual-only fenders are merged into the chassis. The Editor script `tools/jackal_import/Editor/JackalImport.cs` imports,
  measures (counts, mass, materials, the collision footprint), strips every `Urdf*` script, copies the meshes and materials into the
  template's folder and saves the prefab, twice. Unity's random GUIDs and file IDs make two bakes differ byte for byte;
  `scripts/unity_v2_normalise_assets.py` replaces them with values derived from asset paths and hierarchy positions, after which they are
  identical, and the committed assets are the normalised ones.
- **Visual origins (S3-B30 r3, 22 Oct).** The importer misassigned the chassis visuals' origins. The effects were visual
  only; colliders, masses and joints were untouched:
  - the base kept its translation but lost its rotation (rpy pi/2, 0, pi/2), so it stood on end, half below the floor,
    beside the wheels;
  - the two fenders got quarter-turn rotations, so they rendered as slanted plates;
  - the wheels got +90° about y where the URDF's rpy (pi/2, 0, 0) is -90° about z, so they lay flat.

  Every frame, mask and robot shadow showed it. `scripts/unity_v2_jackal_visual_fix.py` sets each visual's
  `<link>/Visuals/unnamed` transform from the URDF, using the importer's ROS-to-Unity conversion (-y, z, x).
  `tests/unity_v2/test_jackal_visuals.py` holds the committed prefab to the URDF, so a re-import cannot bring the defect
  back unnoticed (run the script after one).
- **Body.** An ArticulationBody chain: `chassis_link` the root (16.523 kg, the URDF's centre of mass and inertia tensor), four continuous
  wheel joints (0.477 kg each) found by link name. The importer's axis conversion makes the robot face +z. The collision footprint
  with the wheels is 0.4156 x 0.4569 m, half-diagonal 0.3088 m. The navigation radius is 0.455 m (`JackalBody.NavigationRadiusM`;
  DEC-46, 21 Oct, the G1b decision made early: the half-diagonal plus the 99th-percentile tracking error plus 0.10 m, 05 §5.1; it was 0.36 m,
  half-diagonal plus 0.05 m, until then; 05 §5.1's recalled 0.51 x 0.43 m chassis and 0.39 m were not the URDF's).
- **Pose.** The chassis, the ArticulationBody root, is the robot's pose; the `robot:<id>` GameObject above it does not move, so telemetry reads
  `JackalDrive.Root`. The prefab is instantiated at its final pose (an articulation root does not follow a later transform change), turned
  so that the wheels' front-minus-rear direction is the holder's +z, and standing on its wheels (`JackalBody.RootHeightM`).
- **Drive** (`JackalDrive`). Four velocity drives with stiffness 0 (05 §5.1); wheel speeds from a linear speed and a yaw rate (positive to the
  right): left wheels (v + w * track / 2) / r, right wheels (v - w * track / 2) / r. Forward and left come from the wheels' positions and each
  wheel's sign from its joint axis, so nothing depends on how the importer oriented the robot. The wheels carry a `PhysicsMaterial` with
  `frictionCombine = Minimum` at `params.wheel_friction`; the solver runs 150 + 150 iterations (§8) and sleeping is off (a sleeping body raises no
  `OnCollisionStay`). **μ is the effective coefficient under improved patch friction (DEC-47).** Since 23 Oct the template's
  `ProjectSettings/DynamicsManager.asset` sets `m_ImprovedPatchFriction: 1`, asserted on the worker by the required EditMode test
  `PhysicsMaterialTests.Template_RunsImprovedPatchFriction_DEC47` and in CI by `tests/unity_v2/test_template_physics_settings.py`. Measured on it
  (`artifacts/jackal-traction-r2/`, an endless incline): with its wheels held the Jackal holds while tan θ is within about 1.0 to 1.25 times μ (at 0.1 it holds
  at 4° and slides at 6°); with its wheels spinning against the surface a contact still carries up to about 1.45 times μ (at 0.1 it climbs 6° at full
  speed and slides back on 8°), a residual that improved patch friction does not remove (its cause is not established). *History:* until DEC-47 the template ran
  plain patch friction, under which PhysX applied exactly this coefficient at every wheel contact (read back with `Physics.ContactModifyEvent`) but a
  wheel's four-point contact patch carried about 2.1 to 2.5 times it with the wheels held and up to about 2.9 times with them spinning
  (`artifacts/jackal-traction-r1/`): wheel friction 0.1 climbed a 10° ramp at full speed and held on it (reserve RR6). The PlayMode test `JackalDriveTests.Friction_OnTheTemplateFloor_DecidesWhetherA15DegreeRampIsClimbed` asserted that artefact
  ("a wheel friction of 0.1 must slide back more than 0.1 m once the drive stops": under patch friction 0.1 climbed 0.98 to 1.02 m up 15° and slid back
  to 0.65 to 0.82 m; under improved patch friction it reaches 0.176 m and slides back 0.053 m). That one assertion was amended under DEC-47 (23 Oct,
  the manager's decision) to the test's purpose, 0.1 does not climb 15° (maximum progress under 0.5 m, a bound from the test's geometry); its other
  four assertions are unchanged. The payload adds its mass to the chassis and puts the *loaded robot's* centre of mass at `payload.com_height_m` above the ground: 05 §9.2 derives D10a's static tip-over angle
  (about 12 degrees at 0.6 m, about 41 at 0.15 m) from that height; by mass-weighting, a 2 kg payload at 0.6 m would lift an 18.4 kg robot's centre of mass only to about
  0.15 m and D10a would never tip (a design judgment recorded for the operator). The four wheels are bodies of their own, so the chassis takes the height that
  puts the mass-weighted mean of every body there, from the bodies' masses and the wheels' heights; until 22 Oct the chassis's own centre of mass was put there,
  which left the loaded robot's 0.5 to 4.7 cm lower (§17, item 3).
  The units of `ArticulationDrive.targetVelocity` (rad/s per the 6000.3 page, deg/s in the Nav2 example) are settled by
  `JackalDriveTests.WheelDriveUnits_AreSettledByAFreeSpin`.
- **Follower** `jackal_skid_steer_v1` (`JackalDriver`, 05 §5.1): `NavMesh.CalculatePath` corners at t = 0 (in the first step after
  `Begin`, like the humanoid's), a replan every 1.0 s and at once when the next corner is unreachable; at every vertex whose heading change
  exceeds 30 degrees the robot stops and rotates in place; between vertices pure pursuit with a lookahead of at most 0.25 m, v at most 1.0 m/s,
  w at most 1.5 rad/s; no local avoidance. It steps only from `FixedUpdate`. **The in-place rotation runs at the full yaw rate** until the
  heading error is within 2 degrees plus 0.05 s of the measured yaw rate, then stops turning (`JackalDriver.RotationCommand`, used by T4's turn too): the
  wheels stick at low commanded rates, so a proportional law that slows down on approach stalls (`artifacts/jackal-rotation-r1/`, a 50-configuration sweep:
  with an effective friction of 0.8 or more a command of 0.5 rad/s turned the chassis 0.5 degrees in 3 s and a command of 1.5 rad/s 30 to 60 percent of
  itself; the drive's damping, force limit and joint friction barely mattered, more solver iterations helped).
  **The step rule (DEC-50, 23 Oct).** The follower never turns in place while a wheel is on a step. At `Begin` it collects the bounds of every
  shell feature the builder marks as a threshold or a curb (`SceneEntity` role); a stop-and-rotate whose turn would start with a wheel centre within
  a step's footprint widened by the wheel radius plus 0.03 m (`JackalDriver.WheelOnStep`) is deferred, and the Jackal drives straight at 0.3 m/s,
  at most 0.6 m, until the turn's swept wheel circle clears every step, then turns without re-checking (`JackalBody.StepCreepMS`,
  `StepClearanceM`, `StepCreepMaxM`). The swept circle is DEC-54's (25 Oct): the chassis centre must lie farther than the wheel circle (the
  farthest wheel centre from it, measured at `Begin`, about 0.229 m) from each step's widened footprint (`JackalDriver.TurnSweepsAStep`), so
  no wheel enters the band during the turn. Under DEC-50's first implementation the creep stopped once every wheel was clear, the turn swept a
  rear wheel back to the band's edge, and the rule chattered between creeping and turning (`artifacts/steprule-diag-r1/`). Each deferral logs
  `[step-rule]` and counts in `StepRuleEngagements`. On the revision-2 `cart_parks` fixture, a turn begun with the rear wheels on the 3 cm
  threshold rolled the Jackal on 3 of 3 seeds; with the rule, 0 of 3 (`artifacts/threshold-flip-r1/`). PlayMode
  `JackalDriveTests.StepRule_NoTurnInPlaceWithAWheelOnAThreshold_DrivesOffFirst` holds it. The held-out swap's controller (§16) is not the follower
  and has no stop-and-rotate.
- **NavMesh agent type** `jackal_ab_v1` in `ProjectSettings/NavMeshAreas.asset`: radius 0.455 m (DEC-46), height 0.30 m, step 0.06 m, slope 30 degrees,
  voxel 0.025 m (`JackalTests.NavAgentType_Jackal_MatchesTheBodyAndTheBake` keeps the registry and `JackalBody` in step). A 0.06 m step
  lets the path cross the 5 cm curb and not the 0.12 m one.
- **Telemetry.** `JackalTelemetry` fills the wheels (a `WheelContact` on each wheel link reports a contact with a Support-layer collider
  this step), the follower's path and the contacts of the robot's colliders (§8).
- **Tests.** EditMode `JackalTests` (the agent registry, the prefab is an articulation chain of built-in components only, the drive binds by
  name, the skid-steer kinematics). PlayMode `JackalDriveTests` (`WheelDriveUnits_AreSettledByAFreeSpin`;
  `T4_Drives5m_At0_5MPerSecond_ThenTurns90Degrees_AndReplaysAreIdentical`: distance error below 5%, heading error below 3 degrees, slip below
  5%, rest drift below 1 mm/s, three identical replays; `T7_NavMesh_FlagsA040mDoor_PassesA100mDoor_AndReplaysAreIdentical`;
  `T5_Curb5cm_IsClimbed_Curb12cm_IsNot_RampTipsOnlyWithAHighCentreOfMass` (the owned curb and ramp solids of P1: a 5 cm curb is climbed, a 0.12 m one is
  not, a 20 degree ramp does not tip a robot whose centre of mass is 0.15 m high and does tip one whose centre of mass is 0.6 m high, the chassis
  never goes through a curb), `Follower_WalksADoorway_StopsToRotate_KeepsTheMargin_AndReplaysAreIdentical`). Each test first calibrates the drive's units with a
  free spin, so one run answers all of them even if the template's default factor is wrong. T6 (the WheelCollider variant) is built only if T4
  fails (cut BC2). Diagnostics `JackalRotationTests`: the in-place rotation sweep over friction, rate, drive and start, and the closed-loop sweep of the
  rotation law over friction and 45, 90, 180 and -90 degree turns.

## 10. Movers (S3-B29, first part)

A spec object with `motion.kind` of `scripted_path` or `hinge` gets a `MoverPlayback` at P5 (`Runtime/Episode/MoverPlayback.cs`); the episode
starts it (`EpisodeRunner`) together with the robots, so it is frozen at its built pose through the pre-roll. The step that yields
telemetry row k (`t = k * 0.02 s`) puts the mover at nominal(t), so a sample taken after that step sees it exactly. The rule is E1's
(`tests/verify_v2/trace_support._object_pose`): hold the object's own transform before the first keyframe, interpolate position and yaw
linearly between keyframes (yaw by the plain difference), hold the last keyframe after it. `KeyframeMath` (no UnityEngine) implements
it and `tests/unity_v2/test_telemetry_v2.py` compares it with the Python reference on both fixtures.

- **scripted_path** (cart, car, pedestrian): a kinematic `Rigidbody` moved with `MovePosition` and `MoveRotation`; a `NavMeshObstacle`
  (carving per `nav.role`, `carveOnlyStationary` off) follows it.
- **hinge** (door, gate leaf): the `hinge` child of the hinged catalogue asset turns about its local y by the keyframe yaw minus the object's
  own yaw, so the leaf swings about the hinge axis (`hinge_offset_x_m`); its `NavMeshObstacle` (per `nav.role`) is on the `hinge/leaf` child, so a
  carving door carves where the leaf is.
- **Tests.** PlayMode `EpisodeTelemetryTests.Episode_HingedMoversCarveWhereTheirLeafIs` (the obstacle's centre moves with the leaf), `Episode_LightsAttachedToARobotMoveWithIt` (on `fixtures/v2/scenes/apartment_headlamp.json`, the canonical apartment with a spot attached to the Jackal; it has nothing to check on a spec that attaches no light to a robot) and `Episode_MoversFollowTheirKeyframes`, which compares each mover's displacement in `objects.jsonl` with its
  keyframes (within 0.03 m and 1 degree) and requires it frozen in the pre-roll; it writes `movers.json`.
- **Not yet.** Physics materials and material variants, the catalogue meshes (S3-B28), and `mover_time_offsets_s` from `EpisodeInputsV2` (S3-B35).

## 11. The apartment catalogue's models and the reference apartment (S3-B28)

`catalogue/apartment_v1/defs.json` is the hand-curated input (38 admitted models, three owned primitives, the physics materials, the robot
prefabs, and `door`, the one door-width parameter); `scripts/stage3_catalogue_bake.py` and `scripts/unity_v2_catalogue_bake.py` turn it into the
catalogue (`catalogue/apartment_v1/catalogue.json`, validated by the v2 `Catalogue` contract, `catalogue_id` `apartment_v1_draft` until the W4 freeze), the
models' import settings (`.meta`, written by Unity, committed) and the builder's sidecar `Assets/SceneLabV2/Catalogue/apartment_v1.models.json`.

- **Import.** `CatalogueBake` (Editor) sets every model's importer to metres (file unit scale ignored, no cameras, lights, blend shapes or
  animation) and one uniform import scale: 2.0 for the stylised Kenney kit (A05; 05 §6.2) and the scale that matches the published height for a
  Poly Haven model. A second launch measures each model's bounds at its final scale (`probe.json`); the catalogue's `size_m` is the target size, checked
  against the probe within 2%, and the EditMode test `CatalogueBakeTests.BakedModels_MeasureAsTheSidecarSays_WithABottomCentrePivot` re-measures the committed
  models against the sidecar within 1 mm.
- **Builder.** For a catalogue asset with a sidecar entry (and only when the sidecar's `catalogue_id` is the supplied catalogue's, so the development
  catalogues never pick up a model measured for another box), P2 and P5 build `collider` (the catalogue box, `BoxCollider`, no renderer) and `visual` (the model
  at the sidecar's offset, or an owned box or cylinder, with the asset's shadow flags). The collision box, the NavMesh bake (physics colliders) and every
  gate that reads boxes are unchanged. The material is a URP/Lit owned by the build: variant `default` keeps the model's own colour (and the diffuse texture of a Poly Haven
  model), any other variant is the flat colour of `CatalogueModels.VariantColours` (oak, white, black, grey, steel, blue, terracotta). `SceneEntity.placeholder` is false for such an object.
- **Door width.** `defs.door.width_m` is the single number for every door-dependent part (`scripts/stage3_apartment_reference.py`, `DOOR_DEPENDENT`):
  the shell's doorways and the threshold, and the door leaf asset (`size_m.x = width - leaf_clearance_m`, hinge at half of it). **1.2 m since DEC-49** (23 Oct, the
  operator's G1a answer: every doorway a Jackal route uses is 1.2 m; at the 0.455 m NavMesh radius a 1.0 m doorway kept about two voxels of corridor and was cut in
  validation depending on where its jambs fell); the leaf is 1.1 m with its hinge at -0.55 m. It was 1.0 m, the rule's floor (DEC-40), before. The development
  apartment (`scripts/make_v2_fixtures.py`) has its doors and threshold at 1.2 m too. The yard has no shell doorway; its one gate (RR1) is 3 m with a 1.35 m gap. `tests/test_stage3_catalogue_bake.py` checks that changing it changes only those fields.
- **Reference apartment.** `catalogue/apartment_v1/reference/{scene,goal}.json` (a draft): hall, living room, kitchen and store room (8 x 6 m) with one Jackal route
  (hall to living room), a cart crossing the hall, a hinged store door, the sun through the hall window and three lights, and the four motifs
  (two `AgainstWall`, a `Row`, a `TileGrid`).
- **Acceptance** (`artifacts/apartment-reference-r1/`, the merged head, door 1.0 m and 1.3 m): Build, EditMode 36 of 36 and PlayMode 14 of 14 at both; 24 models and 3 owned shapes placed with no placeholder and every model's render bounds equal to its collision box within 0.4 mm; E1's `verify_episode` has no hard failure at either width (the Jackal arrives at 7.06 s); the 13 motif members sit where `scenelab.contracts.v2.motifs` expands them (`scripts/stage3_motif_check.py`; hashes in `results.json`). The capture-based gates wait for S3-B30. The sidecar and every other data file under `Assets` ships with its `.meta` (the template hash covers `.meta` files; `tests/test_stage3_catalogue_bake.py::test_every_template_asset_has_a_meta`).

**The static gates (S3-B28 slice 2).** `StaticGates` (`Runtime/Spec`, no UnityEngine) is a port of the shared t = 0 pre-check (`scenelab.contracts.v2.precheck`, 03 §7.6, 05 §9.1): box overlap above 0.01 m, out of bounds
(every footprint corner and every robot route point inside a room, or the yard's extent), support (floor and instance within 0.01 m and the centre over the supporting box, wall within 0.02 m of an edge of its room) and the straight route
corridor (half-width = robot half width + 0.05 m, against every body and against the walls with the doorways cut out), on the catalogue's collision boxes at their t = 0 poses, movers included. The offline tool compiles the same
source (`SceneSpecV2Check static-gates-batch`) and `tests/unity_v2/test_static_gates.py` requires its findings (code and pointer) to equal Python's on the canonical fixtures, the draft reference apartment, the 30 seeded defect specs and about 3,200
seeded perturbations of them (every kind of finding occurs). The builder runs it at the end of P5 on the bodies it built (`StaticGateCheck`: each object's and motif member's collider box in the world, each robot's catalogue footprint at its holder's pose): the phase record
has `static_findings` (what the built scene contains at t = 0), `builder_placement_mismatches` (bodies placed more than 1 mm or 0.01 degrees from the spec's own body) and `static_bodies_checked`; findings and mismatches warn and never fail the build (the Python pre-check decides).
EditMode: `StaticGatesTests.BuiltBodies_AreTheSpecsBodies_AndFindTheSameProblems` and `ASeededLiftAndAShove_AreFoundInTheBuiltScene_AsTheSpecFindsThem`.

## 12. Physics materials, material variants and robot parameters (S3-B29)

- **The floor's material** is the template's (`TemplatePhysics.Floor()`, `Runtime/Scene`): dynamic and static friction 0.8, bounciness 0, friction and bounce combined by the **minimum**, on every floor, wall, curb, ramp and the yard's ground.
  The Jackal's wheels combine by the minimum too (§9), so a wheel's effective friction is the lesser of its own (`params.wheel_friction`, 0.1 to 1.5) and the surface's: 1.0 gives 0.8 and 0.1 gives 0.1 (05's D10b: mu_eff = min(0.1, mu_ground)); since DEC-47 that is the effective coefficient (§9, improved patch friction; under the plain patch friction before it, the wheels carried about 2.1 to 2.9 times it).
  0.8 is a design judgment from D10b's row (1.0 gives about 0.8 outdoors), used indoors as well so that one number decides the grip in both families, and re-checked at burn-in; the combine modes are the template's and never writable.
  Before this the floors had no material and Unity's default 0.6 capped every `wheel_friction` at 0.6, **so the Jackal's trajectories change slightly**: on the dev apartment one launch on the 0.8 floor sits 16 to 28 mm and 2.0 to 3.7 degrees from each of the five launches on the 0.6 floor of `artifacts/jackal-solver-r2/`, which differ among themselves by up to 43 mm and 3.4 degrees (`artifacts/robot-params-r1/`); the burn-in measures tau again on the final floor.
- **Object materials.** An object's `physics.material` (writable; a motif member takes its asset's default) names a material of the catalogue's `physics_materials` (dynamic and static friction, bounciness), which the builder puts on every collider of the object
  with the template's combine modes (one `PhysicsMaterial` per id); an id the catalogue lacks warns.
- **Material variants.** `render.material_variant` `default` keeps the model's own look; any other variant is the template's flat colour of that id (`CatalogueModels.VariantColours`) on a baked model, an owned shape and a placeholder box alike.
- **Robot parameters.** The Jackal's `params.wheel_friction` is on its wheel colliders (min-combined as above), its payload is §9; the humanoid's `params.base_offset_m` (-0.10 to 0.10 m) lowers or raises its model and its controller's centre
  (D9: the feet sink) while the holder stays on its spawn.
- **Tests.** EditMode `PhysicsMaterialTests`: `FloorsWallsRampsAndGround_CarryTheTemplateFloorMaterial`, `ObjectColliders_CarryTheirCataloguePhysicsMaterial`, `MaterialVariants_PaintTheObject_InTheTemplatesColourOfTheVariant`,
  `JackalWheels_CarryTheSpecsWheelFriction` and `HumanoidBaseOffset_IsTheSpecsAndMovesTheBodyNotTheHolder`. PlayMode: `SavedScene_KeepsTheFloorAndObjectPhysicsMaterials` (the materials survive the save and the load) and
  `JackalDriveTests.Friction_OnTheTemplateFloor_DecidesWhetherA15DegreeRampIsClimbed` (a wheel friction of 1.0 climbs a 15 degree ramp on the template floor, 0.1 does not: D10b).

## 13. The named tests and the test_profile registry, C# half (S3-B31)

- **The registry.** `scenelab.verify_v2.registry` (E1) holds every gate of `room/jackal`, `room/humanoid`, `yard/jackal` and `yard/humanoid` with its metric, kind, hardness, threshold, unit, robots and parameters (05 §10.1, §10.2).
  `Runtime/Spec/TestProfiles.cs` is its C# half, **generated** by `scripts/unity_v2_profile_registry.py` and never edited by hand (`TestProfiles.For(profile)`, `Gate(name)`, `Threshold(name)`, `RobotsOf(spec)`);
  `tests/unity_v2/test_test_profiles.py` fails when it is stale and compares what the C# registry says, compiled by the offline tool (`SceneSpecV2Check profile-registry`), with Python's in every profile. Every named test reads its threshold
  from the same entry as its Python counterpart; `StaticGates` (§11) reads `H.static_penetration` and `H.support` from it, so the parity test against the Python pre-check also guards that the registry and the pre-check's constants agree.
- **The named EditMode tests that gate** (05 §10.2: the static gate covers the EditMode tests; a spec that breaks the rule fails its test, which is what `H.editmode_tests` reads): the round trip (`SceneSpecV2DtoTests`), missing scripts (`SceneBuilderV2Tests.NoMissingScripts`),
  the avatar (`HumanoidBindingTests`) and, in `NamedGateTests`: `Catalogue_CoversEverythingTheSpecNames`, `NoMagentaMaterials_EveryRendererHasMaterialsWithASupportedShader`, `RobotSpawns_DoNotPenetrateAnything_BeyondTheStaticPenetrationThreshold`,
  `Support_EveryObjectRestsWithinTheSupportThreshold_OnWhatItSupportIsDeclaredToBe`, `RobotPath_ExistsFromSpawnThroughTheWaypointsToTheGoal_AtT0`, `SpecifiedLights_ArePresentAtTheirSpecPoses_WithinTheLightPoseThresholds` (the light-pose thresholds of `H.dyn_light_pose`)
  and `OneTransformAuthority_PerObjectAndRobot`. They run on whatever spec and catalogue the job supplies and assert a rule, never a fixture's value (`test_no_unity_v2_test_names_a_fixture_value`).
- **The PlayMode mirrors** (05 §10.2: they must execute, their verdict is diagnostic, the Python gate decides and the disagreement is logged). `GateMirrors` (`Runtime/Episode`, pure C#) mirrors goal arrival, stuck, robot penetration with contacts (DM2a), feet in the floor (DM4b) and
  tip-over (DM5) over the telemetry rows with the registry's thresholds and parameters; `tests/unity_v2/test_gate_mirrors.py` requires its verdict, value and first time to equal the Python gates' on the five recorded Jackal launches of `artifacts/jackal-solver-r2` and on 160 seeded synthetic tables
  (every gate both passes and fails somewhere in the sample). `EpisodeTelemetryTests.Episode_UnityGateMirrors_ProduceAVerdictForEveryGateThatApplies` computes them from the tables of the editor session's first episode, the one written as `first_in_session` and read by E1's gates (a later run of an articulation robot differs from it by the engine's run-to-run drift, which is not a disagreement), and writes `unity_gates.json`;
  `scripts/unity_v2_episode_check.py --unity-gates` compares them with the Python gates on the same telemetry and lists the disagreements (`unity_gates.disagreements` in `episode_check.json`). `--suite-summary` reads the run's suite `summary.json` and makes `H.editmode_tests` true only when the EditMode stage passed with every required test executed (`editmode_tests` in the report gives the source; without the option the gate is assumed true and the report says so).
- **The lists.** `scripts/unity_v2_suite.py` requires every named EditMode and PlayMode test (`REQUIRED_TESTS`, `PLAYMODE_REQUIRED_TESTS`: a run in which one did not execute fails), and `tests/unity_v2/test_suite_required_tests.py` keeps the lists and the C# tests in step.
- **DM3 stuck reads instantaneous speed (23 Oct 2026; the manager's decision, no change).** `H.dyn_stuck` is "speed < 0.05 m/s
  for > 3 s while not arrived" (05 §11), read from `speed_m_s` step by step. A Jackal whose wheels spin on a ramp while it goes
  nowhere jitters above 0.05 m/s, so it is detected by `H.dyn_arrival`, not stuck. That is the case of yard and apartment D10b and
  of lane B's traction runs (`artifacts/jackal-traction-r1/`). A 3 s net-displacement reading at the plan's own bound (0.15 m)
  would catch more of them but fail six clean controls on ordinary corner turns (`artifacts/dm3-stuck-offline-r1/`). The plan
  puts spinning in DM6 ("spinning counts toward stuck"), which is deferred and needs per-wheel ω in telemetry (a G1c item for
  the operator).
- **Resolved findings (23 Oct 2026; the manager's design judgment, Prereg-1 checklist §4).** A blocking finding whose gate
  passes on the parent's report, as the cell sees it (`ledger.resolved` with `visibility.passed_gates`), is resolved for
  that parent.
  - **Where it applies:** it leaves the live findings that evolution (`MARoles._evidence_block`) and Study 2's debug children
    are shown, as a stale finding does (03 §8.4), and the critic bundle marks it beside the stale ones.
  - **What it doesn't touch:** advisory findings, findings naming no gate, and gates the cell does not see or that were not
    evaluated. It is per parent and never erases a finding.
  - **Recorded:** the run record carries the derived `resolved_findings` (candidate → finding ids, recomputed from the
    stored findings and reports), and neglect (H-N) leaves resolved findings out.
  - **Why:** Bx3's dev run spent six refused evolution calls on refine asks shown four such findings
    (`artifacts/stale-findings-r1/`).
- **Two gate values changed meaning on 22 Oct 2026** (E1's verifier, after the perturbed re-validation; the manager approved both; `artifacts/gate-value-recheck-r1/`). Neither verdict rule changed, and the registry entries, `TestProfiles.cs` and the C# tests are unchanged.
  - **`H.dyn_light_pose` (LPI)** reported the worst displacement in metres, which is 0 for the sun by design (a directional light has no position). So D3 and D14, a sun turning with a robot or a cart, read 0 m on their seeded roots, inside the clean control's band [0, 0], and a Track R "metric back in band" check would have passed an unrepaired root. Its value is now the worst normalised excess over the fixed lights, max(moved / 0.01 m, turned / 0.5°), reported against 1.0 with unit `ratio`; its soft margin is 1 − value. The verdict is still the first sample that moves ≥ 0.01 m or turns ≥ 0.5° (computed as before, never from the ratio). `verify_v2.verifier.light_pose_extent` gives the metres and degrees per light, which `episode_check.json` (`light_pose`) and the validation table record beside the value. The ranker's metric vector (PR #110) shows the ratio and its unit; Q_det reads the new margin.
  - **`H.static_penetration`** read the deepest `robot_max_pen_m` or `prop_max_pen_m` over the pre-roll rows. Every pre-roll row follows a physics step (§8), and a body built inside another is pushed out in the first steps. CAL3's Jackal stood 0.28 to 0.31 m from its `effective_spawn` at row −100 on the perturbed seeds, so the gate read 17.6 / 132 / 81 mm of a 0.26 m overlap (0.25 m by the box rule, capped by the Jackal's height). The value is now the larger of:
    - (a) the built scene before any physics step: the shared pre-check's box overlap (rule (1): objects, motif members and robots; depth = min(planar OBB overlap, vertical overlap)), with each robot at the episode's `effective_spawn` (`--episode-inputs`; a nominal run's seed-only file or none leaves the spec's spawn), `contracts.v2.precheck.deepest_overlap`;
    - (b) the pre-roll's measured depth, as before, which still catches a prop that settles into something.
  - (a) is 05 §10.2's "t = 0" read and the rule `RobotSpawns_DoNotPenetrateAnything_BeyondTheStaticPenetrationThreshold` applies at the spec's spawn; the robot-against-wall check stays with that EditMode test (the pre-check's walls have no thickness). The gate is scene-wide now, not one of `TELEMETRY_GATES`.
  - **For the G1c freeze:** the faithful replacement for (a) is a Unity-side read: the runner evaluates `ContactProbe` once with the episode's inputs applied and before the first physics step, at explicit poses (the Jackal's chassis follows a teleport only after a step, §16), and writes it to the receipt. The box rule over-covers real colliders (catalogue boxes), though on the 287 recorded episodes no clean run had any built overlap.

## 14. The apartment validation runs (S3-B33)

`artifacts/apartment-validation-r1/` is the evidence; the machinery is `scripts/stage3_apartment_defects.py` (E1's injector bound to the draft reference and to the reference variants of `scripts/stage3_apartment_variants.py`), `scripts/stage3_apartment_validation.py` (`plan`, `run`, `table`, `revisions`) and `scripts/stage3_apartment_evidence.py`.

* **A run** is `scripts/unity_v2_suite.py --seeds 11,22,33 --playmode-filter <the mirror test>`: Build and EditMode once, then **one fresh PlayMode launch per seed**, the episode of each launch being the session's first (`first_in_session`, the one E1's gates read). Each seed's evidence is collected apart (`playmode.xml`, `playmode.log`, `unity_gates.json`, `injection.json`, `first_in_session/`, `validation_feet/`) and the workspace is cleared between launches; `summary.json` carries `spec_file_sha256`. A spec with a humanoid is run with A02 staged (DEC-40, `--stage`, `--stage-hashes`).
* **A table** judges, per plan item, the run of the fixture's CURRENT revision (the first root whose summary has the current spec file's hash); every other run directory is listed in `set_aside_runs` with its fixture revision, the gates it failed per seed and the cause written in `fixtures/v2/apartment_v1/revisions.json` (a run or a fixture version the registry does not know is listed as undocumented, and `tests/unity_v2/test_apartment_fixtures.py` fails a fixture whose current file is not the registry's last revision). A seeded root is **detected** when a gate named for its detecting metric fails on a seed; a control is **clean** when no HARD gate fails (soft failures are listed apart: `soft_failing_gates`); control bands are E1's `control_band` over the clean runs only, with the burn-in tolerance tau given on the command line (0 until the burn-in); replays are E1's `compare_replays` with the wall-clock column left out, plus the number of distinct first-step states over a run's launches and the first row's `robot_z` per launch.
* **Validation-only hooks** live in the PlayMode test assembly (`Tests/PlayMode/ValidationHooks.cs`) and nowhere else: not in the runtime, not in the spec, not in telemetry v2. `SCENELAB_INJECT` (an environment variable the runner sets for a task that names an injection) selects a **Unity-side fault the spec cannot express**: `d8` (every humanoid walks at 1.6 times the spec's speed, the Animator's `Speed` parameter held at the spec's speed by a component that runs after the driver) and `d5:<object id>` (the object's layer becomes `NavIgnored`, outside every surface's layer mask but still a collider, and every `NavMeshSurface` is rebuilt); what was done is written to `injection.json` (for `d5` with the NavMesh's vertex counts before and after). The **feet side file** (`validation_feet/<robot>.csv`) holds, per physics step of a humanoid whose avatar has toe bones, `step`, `t`, `speed_m_s`, `toe_l_x`, `toe_l_y`, `toe_l_z`, `toe_r_x`, `toe_r_y`, `toe_r_z`, `floor_l_y`, `floor_r_y`: the toe bones read in the runner's `OnStep`, the instant a row is complete; it was written before the telemetry carried the toe columns and is kept as the cross-check of `H.dyn_foot_skating` (`scripts/stage3_foot_skating.py`, `--feet`).
* **The evidence copier** keeps, per run, `summary.json`, each seed's `episode_check.json`, `unity_gates.json` and `injection.json`, and for judged runs seed 11's telemetry, `navtrace.jsonl` and feet file; `runs_index.json` holds the sha256 of every seed's telemetry CSVs.

* **Revision 6 of `store_route` (21 Oct, `val-s3f`).** The control's goal is (1.5, 4.4); it passes every hard gate on 3 of 3 seeds except OB-MOVE: a carving-correct route stops at the closed leaf's carve edge (0.36 m, the agent radius), outside OB-MOVE's corridor half-width (0.258 m), so OB-MOVE holds only when a route crosses the mover's swing positions. **Dynamic props the planner does not see:** a dynamic prop gets a non-carving NavMeshObstacle, so a prop with nav role `obstacle_static` is not baked (the store boxes, `chair_01`); a fixture that puts one on a robot's route needs the carving role or a static body. Evidence: `jackal_tracking/` (the Jackal's tracking error and the NavMesh-radius margin) and `doorway_flip_repeats/` (the 3 cm threshold tilt).
* **Revisions 7 to 9 of `store_route` (21 to 22 Oct, at the 0.455 m radius of DEC-46).** Revision 7 hangs the store door's leaf open into the store, its goal inside the leaf's swing, so a carving-correct route meets the leaf's swing positions and OB-MOVE can hold (the operator's choice over loosening OB-MOVE). At 0.455 m its control had no route at t = 0: a 1.0 m doorway leaves 0.09 m of corridor and a leaf hinged at its jamb carves about 0.07 m of it (`val-r7`). Revision 8 widens the store door and the store-kitchen doorway to 1.2 m and leaves the westmost kitchen cabinet out; its detour was still cut, and two closed-door diagnostics put the cut at the 1.0 m living-kitchen doorway (`val-r8`, `diag-r8`), while the reference's 1.0 m hall-living doorway stays open: at 0.455 m a 1.0 m doorway keeps about two 0.025 m voxels and whether it stays open depends on where its jambs fall on the voxel grid. Revision 9 widens that doorway to 1.2 m and is clean on 3 of 3 seeds (`val-r9`: arrival 18.8 s through the kitchen, OB-MOVE holds). **Doors on a Jackal route need 1.1 m at the least, 1.2 m recommended**: the door-width parameter (S3-B28) is the operator's decision at G1a.

## 15. The capture: measurement cameras, canonical frames and the shadow probes (S3-B30)

**The profile.** `scenelab.contracts.v2.capture.capture_profile(goal)` computes the task's cameras from its frozen
GoalSpec alone (05 §12.1's placement rule). The rule's constants are hashed as `rule_sha256`, so changing an offset is a
new rule. FOVs are vertical (Unity's `fieldOfView`). The cameras:

- `doorway_fixed`: 1.6 m high at the point of the start region's boundary nearest the goal-region centre.
- `room_fixed`: 2.2 m above the midpoint of the goal region's edge farthest from the start, FOV 70°. It is aimed back
  towards the start-region centre, pitched so its frame's lower edge meets the floor at its own foot: the goal region
  fills the lower part of the frame and the approach the upper part.
  - This is a correction made in S3-B30 r3 and awaits the operator's confirmation at G1c (HANDOFF §6 item 13 (d)).
  - 05 §12.1's "FOV chosen so the goal region fills the frame width", aimed at the goal-region centre, framed a 1 m
    goal region with a 20° view straight down from 0.5 m beside it: an empty patch of floor until the robot arrived.
- `yard_fixed`: 6 m above the midpoint of the start region's edge farthest from the goal. With a 40° FOV aimed at the
  goal it cannot see the robot at the spawn, 1 m below it: that is stream B's design for D2.
- `gate_fixed`: the GoalSpec names no gate, so it stands 1.6 m high at the goal region's edge facing the start.
- `chase`: a rigid rig on the robot root, high and steep: 0.5 m behind, 3.4 m above, aimed at the floor 0.5 m ahead
  (pitch 73.6°), FOV 60°, no smoothing.
  - **Decision (operator, 22 Oct): chase rig (a), high and steep, GoalSpec-only; §12.1 kept.**
  - The plan's 2.5 m behind and 1.8 m up stood outside the hall wall at the reference apartment's spawn, 1.0 m from a
    wall the robot faces away from. A wall-aware pull-in (tried in r3 and r4) was not adopted, because it let the
    candidate's walls move a measurement camera.
  - The render has no ceiling. A rig above the 2.6 m walls looks down past a wall's inner top edge, even for a robot at
    its navigation radius from it.

The held-out camera is the stream-B camera mirrored about the start-goal axis. The suite stages the profile as
`in/capture_profile.json` when it is given `--goal`; the stage 3 dev executor and the apartment validation always give
it.

**The episode.** `EpisodeCapture` (in `SceneLab.V2.Runtime`) places one disabled camera per profile camera under
`Cameras/measurement-cameras`. After the telemetry row of each scheduled step it renders by request
(`UniversalRenderPipeline.SingleCameraRequest`). Rendering by request advances no frame and no physics step, so telemetry
is the same with or without a capture. Only the session's first episode is captured (the one a job keeps,
`first_in_session/`). It renders:

- **The nine canonical frames** at t = 0, 10 and 20 s, 1280 x 720, no post-processing. Each is a triplet (05 §12.1),
  plus the same view through the probe renderer (`_probe.png`):
  - **EXR** (`canonical/<camera>_t<tt>.exr`): one HDR beauty render (renderer 0) gives the linear radiance times 2^EV.
    EV is the spec's `/lighting/exposure/fixed_ev`, now applied at capture as the builder's deferral said. The EXR is
    half float with ZIP compression; URP's 32-bit HDR buffer gives about 1.6% relative precision.
  - **PNG** (`.png`): the same pixels clamped to [0, 1] and sRGB-encoded.
  - **Label mask** (`_mask.png`): an 8-bit grayscale PNG of the profile's `mask_labels` (`none` 0, `robot` 1, `floor`
    2, `wall` 3, `feature` 4, `mover` 5, `prop` 6, `object` 7, `other` 8). Each renderer's class comes from the
    builder's `SceneEntity` markers and layers (`EpisodeCapture.LabelClass`; EditMode test `CaptureLabelTests`). Two
    unlit passes draw each class's value in bits, one bit per colour channel, three per pass. The classes and the
    required-view proposal are in [`stage3/capture_label_masks.md`](stage3/capture_label_masks.md).
- **Stream A:** the chase rig every 0.5 s, 61 samples, 640 x 360, through the probe renderer. On the same steps it also
  renders a **beauty frame** of the same view (`beauty_a/<step>.png`, kind `beauty_a`; lane C, 22 Oct): the beauty
  renderer (index 0), an sRGB PNG of the linear radiance times 2^EV, as the canonical PNGs, with no EXR or mask. These are
  the frames the roles see between the canonical times (below). The profile's stream entry says `beauty: true`
  (`RULE["stream_a"]["beauty"]`), so the capture's `rule_sha256` changed (`d8de49ab…` to `377d8262…`; S3-B36's drift
  check reports it against `lint_suite_v1`). The beauty frames follow stream A's period: FB4's first step (05 §12.2,
  "stream A to 1 s") thins them with the probes. Cost: about 4 s of capture wall per launch and 12 to 26 MB per job; a
  beauty frame skips the linear texture's re-upload that only the canonical EXR needs, which saves about 0.3 s per job
  with byte-identical PNGs (`artifacts/capture-cost-r1/`).
- **Stream B:** the family's shadow-reference camera every 1.0 s, 31 samples, 1280 x 720, through the probe renderer
  (index 1, `ProbeRendererSetup`).

A probe pixel is R = the main light's realtime shadow (0 shadowed), G = the shadow-distance fade, B = the cascade
index / 4, and A = 1 on the Support layer.

`capture/frames.json` lists every sample. Each sample has:

- `kind` (`canonical`, `canonical_probe`, `probe_a`, `beauty_a`, `probe_b`, and `probe_heldout` when the held-out
  camera is placed), `camera`, `step`, `t`, `file`, `width`, `height` and `position`;
- `world_to_camera` and `projection`: row-major, `Camera.worldToCameraMatrix` and `Camera.projectionMatrix`. A world
  point's pixel from the PNG's top-left corner is u = (x/w + 1) / 2 * width, v = (1 - (y/w + 1) / 2) * height of its
  clip coordinates;
- `sun_forward`;
- for a canonical sample, also `exr`, `mask` and `exposure_ev`; for a `beauty_a` sample, `exposure_ev`;
- `casters`: each robot's shadow proxy at that step, a list of `{part, center, axes}` boxes (a centre and three
  half-axis vectors in the world). The parts are the box of every mesh the robot renders, through the renderer's
  transform, whatever its shadow mode; for a Mecanim avatar, its 12 limb capsules plus a torso capsule (hips bone to
  neck bone) and a head sphere (`shadow_proxy` constants in the profile).

After the samples come `mask_labels`, the shell's wall boxes (`walls`), the capture's wall seconds and its problems.
`wall_seconds_by_part` and `first_seconds_by_part` (lane C, 23 Oct) split the wall by part: `warm_up`, `casters`, each
sample kind, and inside a canonical triplet `canonical_exr` and `canonical_mask`, with each part's first shot separately.
They are a diagnosis of the capture's cost, never read by a gate. They found that a job's first launch spends about 3 s in
the warm-up compiling five shader variants (URP Lit, SSAO, builtin extra, ShadowProbe, Unlit), because every job's
workspace starts without a `Library`; a seeded shader cache removes it with byte-identical output
(`artifacts/first-launch-r1/`, S3-B32). The suite now does so by default (`--shader-cache auto`,
`workers/shader_cache.py`): one read-only cache per key (Unity version, graphics API, the workspace's template hash, the
catalogue's hash) under `/data/scenelab-assets/shader-cache`, seeded before a job's first launch and published once by the
first passing job of its key; a cache built from one scene served every other scene tried, the A02 humanoid included,
with byte-identical images (`artifacts/shader-cache-r1/`). A missing or damaged entry just compiles.

**Campaign jobs: `--shader-cache locked` and the stage 3 runtime lock (manager's decision, 23 Oct).** A campaign job
runs against `config/runtime.v2.lock.json` (`contracts.v2.runtime_lock.RuntimeLockV2`, schema
`schemas/v2/RuntimeLockV2.json`). It holds the worker facts the v2 suite verifies, `UnityProjectV2`'s template hash and
`shader_caches`, one `{key_id, key, cache_sha256}` per key the campaign uses. `warm_library_snapshots` is reserved for the
full warm `Library`. `config/runtime.lock.json` is not touched: the held-out pilot pins its sha256.

In locked mode the suite:

- verifies the worker against the v2 lock (`workers.runtime_v2.verify_runtime_v2`, the stage 2 checks on `UnityProjectV2`);
- seeds only from the entry whose `cache_sha256` the lock pins for the job's key;
- never publishes;
- stops before any launch with `"attention"` in its summary and exit code 3 when the lock is missing or invalid, the
  worker does not match it, the key has no pin, or the pinned entry is missing or damaged. The campaign runner raises
  ATTENTION. An unseeded job would cost about 8 s more and unbalance KD7's per-cell worker-seconds.

Dev runs and validations stay on `auto`. **The lock is written only at the freezes:**
`scripts/write_runtime_v2_lock.py --write --gate G1c`, then `--gate G3` for Prereg-1, from the stage 2 lock's worker
facts, `UnityProjectV2` and the store's usable entries for that template. `--check` compares the committed lock with one
built now. Until G1c no `runtime.v2.lock.json` is committed.
Python reads the triplets with `scenelab.verify_v2.capture_frames` (`read_exr`, `read_mask`, `mask_stats`,
`view_regions`). The dev executor's `RunEvidence.mask_stats` (the S\* tool `read_mask_stats`) now serves them, and
`H.evidence_complete`'s `frames_complete` requires all 27 files of the nine triplets.

**What the roles are shown (violation-time frames; lane C, 22 Oct).** 03 §5.2, §6.1 and §6.2 give the vision critic (in MA)
and S\*-struct's pushed bundle the frames around each violation's `t_first`; until 22 Oct only the nine canonical frames
were viewable, so a violation at, say, 6.2 s got no frame. `RunEvidence.frames` (`runs_v2/unity_exec.py`) now serves:

- a time on the canonical schedule (0, 10, 20 s): that time's canonical frames, as before (the ranker's fixed set);
- any other time t: the two `beauty_a` frames that bracket it, the last at or before t and the first after it, each within
  one stream period (0.5 s); a t on a sample gets that sample and the next. A bracketing sample on a canonical time is
  replaced by the canonical frame of its camera (1280 x 720, the same instant), so no two frames share a label. Nothing
  is served outside the window (a pre-roll `t_first` more than 0.5 s before t = 0, a time after 30.5 s).
- Labels are `<camera>_t<seconds>` with the frame's own time (`chase_t6`, `chase_t6.5` for t = 6.2), the form the ranker
  and S\* prompts name; the metadata beside each image adds `requested_t_s` and, for a beauty frame, `stream`.
- Probe passes (`canonical_probe`, `probe_a`, `probe_b`, `probe_heldout`) are shadow images and are never served.

`critic_bundle` (the functional critic and S\*-struct) asks for every visible violation's time, re-checks each served frame
against the cell's filter at the frame's own time (fail-closed: no numeric time, or an unknown stream, hides it from
MA-static and MA-verdict, which see t = 0 only), keeps at most 9 frames and, when a violation got no frame, says which
(`violation_frames`: none captured near it, or over the frame cap). The MA vision critic sees the 9 canonical frames and at
most 4 violation-time frames (`VISION_VIOLATION_FRAMES`, `runs_v2/ma_roles.py`), the earliest violations' brackets, so
every call carries at most 13 images (the live lock allows 18), whatever the candidate breaks; a frame it already has is
not sent twice, so MA-static and MA-verdict get nothing more. No prompt changed.

**Validation injections** (`Tests/PlayMode/ValidationHooks.cs`, `SCENELAB_INJECT`, written to `injection.json`):

- `d1` (or `d1:<robot id>`): every renderer of the robot gets `ShadowCastingMode.Off`. The robot still draws, and its
  proxy still has footprints.
- `d17:<x>,<z>[,<sx>,<sy>,<sz>]`: an invisible shadows-only box (1.0 x 1.5 x 1.0 m unless sized) standing on the floor,
  with no collider and no spec entry: a ghost shadow for DM1b.

**The verifier.** `scenelab.verify_v2.shadows.evaluate_shadows` computes DM1a and DM1b (05 §11.1) from the probes:
footprints are the convex hulls of each caster's box projected along `sun_forward` onto y = 0, drawn into each probe
after clipping at the near plane and to the frame. The boxes are:

- objects: from `objects.jsonl`;
- walls: from `frames.json`;
- the spec's shell features, as boxes; a ramp's is as high as its top edge;
- a robot (S3-B30 r1, 22 Oct): its logged proxy parts. DM1a's core footprint is the union of the parts' footprints,
  each shrunk 30% about its own centroid, and corners below the floor are lifted onto it. The robot's full footprint
  (step 1 for the other casters, DM1b's excused set) is the union of its catalogue box's and its parts' footprints. A
  capture without parts (before r1) falls back to the catalogue box at the navtrace pose. `summary()["proxies"]` says
  which proxy each robot got. DM1a's step (1) removes pixels inside another caster's footprint
with the same 10 px margin as DM1b's (design judgment: a rendered shadow edge lies a few pixels off the geometric one);
a sample's status is `measured`, `below_floor` (under 200 support pixels), `occluded`, `overlapped` (the footprint is
entirely inside others') or `off_image`. `verify_episode(shadows=...)` reports both gates, soft until promoted.
**DM1b's occluder** (25 Oct; OC1's party for a ghost, D4): each sample with ghost pixels names the body outside DM1b's
footprint set (`cast_shadows` off: an object, a motif member or a robot) whose 10 px-dilated full footprint covers more
than half of its ghost pixels (`GhostSample.occluder`), the floor projection of a `Physics.Linecast` toward the sun. A
ghost no such body covers, such as D17's, has none. `ShadowVerdict.dm1b_occluder()` is the occluder of the sample that
sets DM1b's value, and `shadows.ghost_occluder` recomputes it from a stored capture. No Unity change; the gate's result
is unchanged.

**First trials** (`capture-r1`, 21 Oct, seed 11, both clean; the trial's files were not kept: they sat untracked in the
branch's worktree, which `gh pr merge --delete-branch` removed with the branch, so the numbers here and in PR #102 are
the record, and the capture is re-run as committed evidence with the apartment validation's capture rows): the reference apartment (Jackal) and the street-yard
canonical fixture (humanoid, A02 staged), 110 samples each in 8.0 and 7.9 s of wall time, no problem. **DM1b** passes on
both: the largest ghost share is 0.0 in the apartment and 0.37% in the yard (the first evaluation left the shell's
features out and counted the ramp's shadow as a ghost, 11.8%; an earlier one clamped off-screen footprint vertices
coordinate by coordinate and found 12.6% in the apartment: both fixed). **DM1a** is unmeasured in the apartment (the
Jackal's footprint lies in the walls' shadow outside the sun patch on every sample, as 05 §11.1 expects indoors, so
D1's recall needs a route through a sun patch); in the yard the humanoid is measured on 92 samples with presence 0.53
at the least (5th percentile 0.57, median 0.83), below the plan's 0.6: the catalogue's box over-covers a walking body's
shadow, so before DM1a can be promoted (05 §9.6: no false positive on a clean control) either the humanoid's caster box
is narrowed or the threshold is set below the clean band at burn-in. Seen in the frames, for the profile's review before G1c: `doorway_fixed`
stands in line with the hall-living doorway's jamb, so half its frame is wall; at the spawn the chase rig stands outside
the hall's west wall and sees the room through the window; the Jackal renders with slanted yellow quads through its
wheels (E2 to check the import's visual meshes).

**The rest of S3-B30** (r1 and r2, 22 Oct; evidence and every number in
[`../artifacts/s3b30-capture-rest-r1/`](../artifacts/s3b30-capture-rest-r1/README.md)). Runs: the reference yard
(Jackal) clean, with `d1` and with `d17:10,17`; the canonical yard (A02 avatar) clean and with `d1`, each on 3 seeds; the
reference apartment clean on 1 seed. Every episode is DVC-valid, with no capture problem.

- **DM1a's proxy.** The catalogue box over-covered both robots: the clean Jackal read 0.476 at the lowest and A02 0.529.
  With the logged parts, the clean minimum is 0.536 for the Jackal (0.632 on chase, 0.536 on one stream-B sample) and
  0.718 for A02 (0.853 on chase, 0.880 on stream B). D1 reads 0.0 on every measured sample of both robots on 3 of 3
  seeds: 51 samples per seed for the Jackal, 92 for A02.
- **The Jackal's gap was its import.** It stayed under 0.6 on one sample in r1, and exact mesh hulls gave the same. The
  misassigned visual origins (§9) cast a different shadow from the geometry. Fixed in r3 (below); the code keeps 0.6,
  and DM1 stays soft.
- **DM1b on D17:** 3.6% on chase and 2.3% on stream B on 3 of 3 seeds (clean 0.0): detected, with a thin margin on
  stream B.
- **D2 (fixed in r5):** until r5 the spec's `shadow_distance_m` was not applied, so D2's seeded and control renders were
  the same scene. With it applied, D2 (8 m) reads DM1a 0.0 and its control (25 m) 0.943, 3 of 3 seeds each.
- **The triplets:** sRGB of the EXR equals the PNG within 1 level. The yard's `fixed_ev` 0.5 now brightens its PNGs, and
  divided out it reproduces the old LDR frames within 1 level. No pixel is labelled `other`.
- **The dark first frame (fixed):** the session's first render by request came out untextured and dark, in every
  capture since PR #102 (`yard_fixed_t00`, `room_fixed_t00`). `EpisodeCapture.WarmUp` renders each camera once before
  the first kept shot (r2).
- **r3 and r4, the camera rule and the Jackal's visuals.** With the visual origins fixed (§9), the clean Jackal reads
  0.902 at the lowest with the parts proxy (chase 0.966; 3 seeds), so both robots clear the plan's 0.6 and D1 reads 0.0.
  The corrected `room_fixed` shows the room from the goal region at t = 0. A wall-aware chase pull-in (r3, r4) put the rig
  inside the hall; the operator chose the high, steep GoalSpec-only rig instead (r5, above). `doorway_fixed` still loses
  half its aimed-at region to the reference door's jamb, a placement question for the profile's review.
- **r5, the spec's `/lighting/urp` is applied** (`UrpOverride`, the manager's decision of 22 Oct). Each run makes an
  in-memory copy of the pipeline asset with the spec's `shadow_distance_m` and `cascade_count` the current pipeline, and
  puts the asset back after; PC_RPAsset is never edited. `episode_receipt.json`'s `urp` records the requested values, the
  values the current pipeline reported after the swap, and the asset's own. The PlayMode test asserts they equal the
  spec's, and `unity_v2_episode_check.py` reports a mismatch as a problem. **Every run before r5 rendered shadows at the
  asset's 50 m and 4 cascades, whatever the spec said.** That covers every capture of this section (capture-r1, r1 to
  r4, the yard and apartment validations) and every DM1a value measured until r5.
- **r5, the operator's chase rig (a).** `chase_t00`, `t10` and `t20` show the robot unoccluded in the reference and dev
  apartments and the reference yard (7,628 to 7,632 robot pixels each). Seen from above, the Jackal's body covers over
  half its shadow core, so stream A measures 2 of 64 samples (05 §11.1's 50% rule); stream B and the canonical probes
  are unaffected.

## 16. The episode's inputs, the controller swap and the held-out camera (S3-B35)

**The input.** `in/episode.json` has two forms (`Runtime/Episode/EpisodeInputs.cs`, a pure reader that
`tools/SceneSpecV2Check episode-inputs` also compiles, so `tests/unity_v2/test_episode_inputs_reader.py` checks it against
Python's bytes for every seed set):

* **Seed only:** `{"seed", "seed_set", "spec_sha256"}` or `{}`. It gives the nominal episode, the reference controller and no
  held-out camera. The stage 2 launches and `scripts/unity_v2_suite.py --seeds` write it by default, so the S3-B33 and S3-B34
  validation runs so far are nominal episodes, and their seeds only label fresh launches.
* **The whole `EpisodeInputsV2`** (`make_episode_inputs_v2`; the suite's `--episode-inputs v2`, with `--dm1a-promoted` for the
  held-out camera). The reader recognises it by `protocol_sha256`, requires every field and refuses a value the episode
  cannot apply: a controller other than `reference` or `swapped`, a non-positive gain, an unknown seed set.

**What the episode applies** (`EpisodePerturbation.Apply`, called by `EpisodeRunner.Run` after the drivers are configured
and before the first counted step, so one saved scene serves every seed):

* **Robots.** Each robot's body moves `lateral_m` along its spawn's right and turns `yaw_deg` about +y. The Jackal's chassis
  moves with `ArticulationBody.TeleportRoot`, because an articulation root does not follow a transform change; its
  `robot:<id>` holder stays at the spec's spawn. The humanoid's `CharacterController` object moves with the controller
  disabled. The pose reached is checked against Python's `effective_spawn`; a difference over 1 mm or 0.01 degrees is a
  problem in the receipt.
* **Lights.** Every light of the spec (the sun and each punctual light, `SceneEntity` collection `lighting`) is multiplied
  by `light_gain`.
* **Movers.** A mover's offset d moves its schedule d seconds later: `MoverPlayback.timeOffsetS = -d`, so its pose at t is
  the keyframes' pose at t - d. `MoverPlayback.HoldAtStart` holds it at that t = 0 pose through the pre-roll; without this, a
  schedule moved earlier (seed 66 moves the apartment's cart 0.11 s and the store door 0.49 s earlier) would jump in one step
  at t = 0.
* **The controller** on `"swapped"` (seed 66, 05 §13):
  * **Humanoid:** `HumanoidDriver.ApplyHeldOutSwap` changes exactly two fields: high-quality avoidance and a replan every
    0.5 s.
  * **Jackal:** `JackalDriver.ApplyHeldOutSwap` gives the steering to a `NavMeshAgent` on a child object of its own
    (`heldout-agent`). The agent runs on the `jackal_ab_v1` agent type at 0.455 m with `HighQualityObstacleAvoidance`, a
    stopping distance of 0.10 m, and updatePosition and updateRotation off. Every step it is put where the chassis is, and
    it follows the path to the next route point (a synchronous `CalculatePath` handed over with `SetPath`, replanned every
    1.0 s). Its desired velocity, avoidance included, becomes the drive's commands. A direction more than 60 degrees off
    the heading is turned to in place at the full rate (`RotationCommand`, because low rates stick); otherwise
    v = |desired| cos(error) and w = 2.0/s x error. Both are clamped to the limits the reference follower uses in the
    same scene: the spec's `max_speed_m_s` capped at 1.0 m/s (`JackalDriver.SpeedLimitMS`, the one property both
    controllers read; the reference yard's 0.7 m/s keeps the Jackal off its backward flip on a 5 cm curb) and 1.5 rad/s.
    There is no stop-and-rotate at path vertices. The drive, the solver, the accelerations and the arrival rule are the
    reference's.
  * In both cases the spec's driver id is unchanged: the swap is the episode's input, never the candidate's, so the spec
    hash does not move.
  * The catalogue's other Jackal drivers (`jackal_wheelcollider_v1`, `jackal_kinematic_v1`) are the FB2 fallbacks, not
    the swap.
* **The held-out camera** when `heldout_camera` is true, which `make_episode_inputs_v2` sets for seed 66 only and only when
  DM1a is promoted. **Reading** (the manager, 22 Oct):
  * 05 §12.1 says the camera is "used only in DVC-heldout replays and only if DM1a is promoted". That also holds under
    seed 66 only, since seed 66 is a DVC-heldout replay.
  * 05 §13's table says "seed 66 swaps the reference controller ... and adds the held-out camera if DM1a is promoted", and
    reports DVC-heldout by component ("seeds 44 and 55 jitter only; 66 swaps the controller"). A camera on 44 and 55 would
    contradict that sentence; seed 66 only contradicts nothing.

  In `EpisodeCapture`, the profile's `heldout_camera`, which is stream B's
  camera mirrored about the start-goal axis): a fixed camera `heldout`, recorded through the probe renderer on stream B's
  schedule (every 1.0 s, 31 samples, 1280 x 720) as `capture/probe_heldout/<step>.png`, kind `probe_heldout` in
  `frames.json`. It is never a canonical frame. DM1a and DM1b (`verify_v2.shadows`) read its samples with the other probes,
  so in a held-out replay the shadow gates are judged from the mirrored view too. Without an `in/capture_profile.json` the
  request is a problem in the receipt. The camera is placed only when asked for, so every other episode captures exactly
  what it did before.

**The receipt.** `episode_receipt.json` gains `episode_inputs`: what the file asked for (`form`, the seed, the per-robot
offsets, the gain, the mover offsets, the controller, the held-out camera) and, for the whole form, `applied` (each robot's
body, the position it was moved to and the built spawn's error against `effective_spawn`, the lights scaled, the movers
shifted, the controller of each robot). The Jackal's chassis transform follows a teleport only after the next physics
step, so the receipt records the target; the telemetry's first pre-roll row is where the body stands.

**The cells' replays (22 Oct 2026, lane A; S3-B18's execution half).** Until 22 Oct nothing in stage 3 executed a replay:
`runs_v2/replay.py` computed DVC from reports it was given, `record.with_replays` was called only by tests, and the dev
runners wrote in-loop records. Now:
- **Execution.** `UnityV2Executor.replay` runs a candidate on a replay set with one suite call (`--seeds ... --episode-inputs v2`,
  `--dm1a-promoted` when set): one build and EditMode run, then a fresh PlayMode launch per seed with that seed's
  `make_episode_inputs_v2`. Each episode is verified with its inputs (`H.static_penetration` places the robots at
  `effective_spawn`, §13). In-loop executions stay nominal (seed 0, no inputs).
- **The record.** `unity_exec.replay_selected` adds the selected candidate's replays to the run record, with each seed's
  inputs (`replay_inputs`), its receipt's `episode_inputs` block (`replay_receipts`), `dm1a_promoted` and the template hash
  the suite pinned into the spec it built (`replay_template_sha256`). The suite sets `template_ref.template_sha256` before it
  builds, so a replay's inputs carry the hash of the spec as built, not of the candidate as recorded (`record.as_built`).
- **The replay set** is a parameter (default: Track G 11, 22, 33, 44, 55, 66; Track R 11, 22, 33). DVC-heldout belongs only to
  the Track G cells that carry it (06 §2.3), and `recompute(heldout=...)` says whether a final Track G record must have it.
- **What recompute checks.** Each replay's inputs equal `make_episode_inputs_v2(selected spec as built, seed, dm1a_promoted)`. The
  receipt of a replay that built echoes them: form `episode_v2`, seed, hashes, gain, mover offsets, perturbation, controller
  and held-out camera, with the built spawn within this section's 2 mm and 0.1°. A replay with no inputs is listed as
  unperturbed.
- **The dev runners.** `scripts/stage3_dev_run.py --replays [--replay-seeds ...]` and `scripts/study2_dev_run.py --replays`
  write a final record. The records stored before (`stage3-dev-runs-r1`, `study2-dry-runs-r1`) have no replays, parse with
  the new fields' defaults and still recompute (`tests/runs_v2/test_record.py`).
- **The derived replay-only arms (23 Oct; 06 §2.3, "no model calls").**
  - **What runs:** `runs_v2/derived.py` and `unity_exec.replay_derived` replay a candidate chosen from an existing run's
    record. Today that is **MA-1shot**: MA's round-0 leader on Track G (`ma_1shot_of`, S3-B18's rule on the stored
    `first_rank`, eligibility and Q_det), always its own three fresh replays on seeds 11, 22, 33 ("MA-1shot adds 3 replay
    jobs"), into `replays_MA-1shot/` beside the candidate's other jobs.
  - **The record:** an arm-generic write-once `derived_<arm>.json` beside the parent's `run_record.json`, which is never
    rewritten. It says whether the leader is MA's selected candidate. `recompute_derived` checks it against its parent
    with the same input and receipt checks as run records.
  - **Running it:** `scripts/stage3_derived_replay.py` prints no outcome (06 §7). `analyze_stage3(derived=...)` makes
    Table 1's derived MA-1shot row.
  - **B(k = 1)** (arm `B-k1`, 23 Oct): chain 1 of a Bx3 run read alone, its representative (`chains.representative`,
    the rule the runner and the record's recompute apply; the seeded root if chain 1 executed nothing), replayed on 11, 22
    and 33 like MA-1shot. Table 1's row carries the difference from MA and, for H-G, from A (DVC until Track R repair's
    control bands exist). The first one (`artifacts/track-r-baselines-dev-r1/b3-d15-r1/derived_B-k1.json`) is the overlap
    case: chain 1's representative is Bx3's selection.
  - **C1 execution-matched** (arm `C1-exec-matched`, 23 Oct; 06 §3). The arm keeps MA's first k in-loop executions,
    where k is the block's MA-static `budget.executions`, build failures included, and re-applies MA's selection to them.
    - **The selection:** BTL refit on the ranker's recorded verdicts between two kept visible-valid candidates; with no
      verdict among them, their highest Q_det; with none visible-valid, the highest Q_det kept.
    - **One-sided:** where MA-static executed at least as many times as MA, MA's selection stands.
    - **Replays:** an unchanged selection reuses MA's own DVC replays and runs no job. A changed one is replayed on 11,
      22 and 33 into `replays_C1-exec-matched/`.
    - **The record:** it carries `matched_run_id`, `matched_executions` and `parent_executions`. `recompute_derived`
      checks them against the MA-static record. A record with no matched run (`synthetic_executions`, for dev checks
      only) never passes recompute, so it is never analysed.
    - **Not a Table 1 row:** `analyze_stage3` reports it beside C1 as `sensitivities.c1_execution_matched`.
    - **The verdicts:** `RunRecordV2.judgements` (since 23 Oct) holds each pairwise verdict of the MA ranker: the pair as
      shown, the winner, the in-loop executions completed when it was asked, and its ranking call. Recompute refits
      every recorded ranking from the verdicts asked by then.
    - **(a)'s caveat:** a record written before has `judgements: None`. Its truncated selection takes the latest
      recorded ranking restricted to the kept visible-valid candidates. This is an approximation of the refit, because
      that order is BTL fitted over every candidate ranked then, kept or not, so a later candidate's verdicts can
      reorder two kept ones. The selection rule string says which was used.
    - **Running it:** the campaign's runner calls
      `replay_derived(parent, execute, "C1-exec-matched", matched=<the block's MA-static record>)`.

- **Task features (23 Oct; 05 §8.3, 06 §6.3).** `scripts/task_features.py` writes each Track G task's hazard-load axes
  from its frozen GoalSpec, before any run, with the easy-block flag for H-C. `analyze_stage3(task_features=...)` reads
  it for H-C and H-K. The rule constants in `eval_v2/task_features.py` (easy block: 3 of 4 lowest bins; H-K: Track G,
  exec_index 0, 0.45) are **PROPOSED, operator decision at G3 (gap 6)**. The file carries the rule's hash.

**The config.** `config/heldout_replay_v1.json` (`scenelab.runs_v2.heldout`, listed in Prereg-1 item 6) is the held-out
replay config. It holds the seeds 44, 55 and 66 with their jitter, the Track G cells it applies to, the components
(44 and 55 jitter only, 66 the controller swap), each robot's swap with its settings, and the held-out camera. **Seed 66
changes the controller and, when DM1a is promoted, adds the held-out camera**, so a seed-66 failure of DM1a or DM1b cannot
be attributed to either change alone; the other gates do not read the camera.
`load_heldout_config` refuses a file that disagrees with EpisodeProtocol v2 or `replay.dvc_heldout`, and
`tests/runs_v2/test_heldout_config.py` holds its settings equal to the C# constants (`JackalBody.Swap*`,
`HumanoidDriver.HeldOutReplanIntervalS`, the two `ApplyHeldOutSwap` methods, `EpisodeCapture.HeldOutCamera`).

**Tests.** PlayMode `EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs` checks whatever `in/episode.json` the job gave:

* each robot's first pre-roll row is within 0.02 m and 1 degree of its spawn (Python's `effective_spawn`, or the spec's);
* every light shines at its spec intensity times the gain;
* every mover carries its offset;
* the controller is swapped exactly on `swapped`;
* the held-out camera recorded stream B's sample count exactly when asked.

PlayMode `JackalDriveTests.HeldOutSwap_KeepsTheSpecsSpeedLimit_AndArrives` drives the swapped Jackal through the follower
test's 1.0 m doorway on a 0.7 m/s spec. The agent's speed must be the spec's, the 95th percentile of the measured speed at
most 0.72 m/s, and the robot must arrive. The margin to the walls and the in-place rotation steps are reported, not
asserted.

`Episode_MoversFollowTheirKeyframes` now expects the keyframes at t minus the mover's offset.

**The dry run** (`artifacts/heldout-dry-run-r2/`, 22 Oct; `scripts/stage3_heldout_dry_run.py`): seeds 44, 55 and 66 with the
whole `EpisodeInputsV2`, DM1a counted as promoted, on three references: the reference apartment (Jackal), its humanoid
variant (A02 staged) and the reference yard (Jackal). It ran before the decision that the camera is for seed 66 only, so
seeds 44 and 55 also recorded it. A capture renders by request and changes no telemetry, so their episodes are otherwise
the jitter-only replays they now are.

* **Passing.** 9 of 9 launches pass `Episode_AppliesTheEpisodeInputs`. E1's verifier finds no hard failure, so DVC-heldout is
  1 on every reference, overall and by component.
* **Spawns.** Each first pre-roll row stands within 0.23 mm and 0.002 degrees of `effective_spawn`.
* **The swapped Jackal.**
  * In the yard it arrives 1.4 s sooner, with no stop-and-rotate at the curbs.
  * In the apartment it is 0.4 to 0.9 s slower.
  * It ends 0.13 m from the goal (its 0.10 m stopping distance).
  * Neither reference has an obstacle that avoidance would meet.
* **The swapped humanoid.** Its two fields change nothing on its clear route (arrival 2.94 s on every seed).
* **The held-out camera.** It records 31 samples in each launch (seeds 44 and 55 included, see above), and DM1a and DM1b
  read them.
* **Finding for the profile review.** The mirror of stream B's camera stands 0.43 m (apartment) and 0.89 m (yard) from it,
  turned 4 to 6 degrees, so it gives nearly the same view (the README's last finding).

**After merging S3-B30's capture work** (#109; `artifacts/heldout-dry-run-r3/`, 22 Oct):

* `EpisodeCapture` takes both `exposureEv` and `heldOutCamera`, and the warm-up render covers the held-out camera.
* The standing suite passes on the merged tree: EditMode 51 of 51, PlayMode 22 of 22.
* Seed 66 is DVC-valid on all three references, with 31 held-out samples beside the canonical triplets.
* With the spec's shadow distance applied and the parts proxy, DM1a on the held-out camera reads 0.935 (humanoid) and
  0.966 (yard Jackal), level with stream B's camera.

## 17. Which spec field Unity applies, and the test that reads it back (the spec-apply audit, 22 Oct)

A DTO round trip proves that the template read the bytes, not that it built them: on 22 Oct two inputs were found ignored
while the round trip passed (EpisodeInputsV2's replay perturbations, applied since S3-B35, §16; `/lighting/urp`, applied since
S3-B30's rest, §15). This section lists every field of SceneSpec v2, GoalSpec v2 and EpisodeInputsV2 that could change what Unity
builds or simulates, where it is applied, and the test that reads the applied value back from the built or running scene and
compares it with the input. `PY` marks a field read in Python only, with the code that reads it. **NOT APPLIED** marks a field
nothing applies, with what was done about it (at the end of the section).

**The read-back tests.** `SpecApplicationTests` (EditMode, one build in `OneTimeSetUp` serves its seven tests) compares the
built scene with the spec: `Shell_FloorsWallsAndOpenings_AreTheSpecs` (each floor's area and extent against its polygon, each
wall's top against `height_m` probed by a downward ray just outside every edge, each opening probed across the wall: open inside
its width and between sill and top, wall beside it, below a window's sill and above its top), `Shell_FeaturesGroundAndTiles_AreTheSpecs`
(each feature's collider vertices in the spec's frame of the feature: width, depth, height or a ramp's rise, rising along
travel; the yard's ground against `extent_m`; each tile at its cell's centre, turned by `rot_deg`, with its texture),
`Objects_PoseBodyShadowsAndPlayback_AreTheSpecs` (pose with the yaw exact, scale, the body `physics.role` gives at `mass_kg`, every
renderer's shadow flags, a mover's keyframes, base pose and hinge; motif members with their asset's defaults),
`Robots_BodyDriverRouteSpeedPayloadAndShadows_AreTheSpecs`, `Lights_TypeIntensityShadowsPoseAndAttachment_AreTheSpecs`,
`Navigation_EverySurfaceBakesTheSpecsLayers` and `PresentationCamera_IsTheSpecs`. Each runs on the candidate's own spec and asserts
template behaviour, never a fixture's value, and each failure names the field. **`REQUIRED_TESTS` grew by these seven and by `JackalTests.Payload_PutsTheLoadedRobotsCentreOfMassAtComHeight` on 22 Oct**, so
the set behind `H.editmode_tests` changed before Prereg-1 (the manager's approval, 22 Oct). On real Unity (`artifacts/spec-apply-audit-r1/`)
all of them pass on seven specs that build every field family of the table (EditMode 59 of 59 on each). Runtime-applied values are read back in
PlayMode: `Episode_AppliesTheEpisodeInputs` (§16; its spawn check tightened to 2 mm and 0.1 degrees, and the perturbed spawn must
be nearer than the nominal one, because seeds 11 and 33 draw 4.8 mm / 0.36 degrees and 7 mm / 0.79 degrees, under the first
tolerance of 0.02 m and 1 degree) and, in the same test so that no extra episode runs, the spec's runtime rendering inputs: the current pipeline's shadow distance
and cascade count at t = 0 and t = 30 s, the template's asset current again and unedited after the run, and `fixed_ev` on every
canonical sample of the session's capture.

### SceneSpec v2

| Field | Applied (where) | Read back by |
|---|---|---|
| `schema_version`, `units`, `render_pipeline` | constants; the DTO refuses any other value | `SceneSpecV2DtoTests` |
| `scene_id` | identity only (the logs: `PhaseLog`, `HierarchyLog`) | n/a |
| `family` | P0: the shell kind; `pipe_v1` refused; the capture profile's family | `Builder_LogsPhasesP0ToP9_InOrder` |
| `seed` | not read: template-owned metadata (`writemap.py` locks it); the episode's seed is `in/episode.json`'s | n/a |
| `template_ref.template_sha256`, `catalogue_sha256` | P0 of the Build launch: a mismatch fails the build | the Build launch |
| `template_ref.library_snapshot_sha256` | **NOT APPLIED**: recorded, `Defer(S3-B32)` | none (item 1 below) |
| `shell.rooms.*` `polygon`, `height_m` | P1: floors (`PolygonMesh`), walls (`WallLayout`; a shared wall stands to the taller room) | `Shell_FloorsWallsAndOpenings_AreTheSpecs`, `Floor_TriangulatesAConcaveRoom` |
| `shell.openings.*` `wall_ref`, `width_m`, `height_m`, `sill_m` | P1: the gaps `WallLayout` cuts through every collinear wall | `Shell_FloorsWallsAndOpenings_AreTheSpecs` |
| `shell.features.*` (rooms: threshold, ramp; yard: curb, ramp) `pose`, `width_m`, `depth_m`, `height_m`, `slope_deg` | P1: `BuildFeatures` (`FeatureMeshes`) | `Shell_FeaturesGroundAndTiles_AreTheSpecs`, `FeatureSolids_FaceOutward` |
| `shell.extent_m` (yard) | P1: the ground slab | `Shell_FeaturesGroundAndTiles_AreTheSpecs` |
| `shell.tile_grid.*` `tile_id`, `rot_deg` (yard) | P1: tile markers, textured quads where the sidecar has the tile | `Shell_FeaturesGroundAndTiles_AreTheSpecs` |
| `shell` of kind `pipe` | refused at P0 (the stage 2 builder only, 05 §4.4) | n/a |
| `zones.*`, `objects.*.zone_id` | PY: Study 2 ownership (`contracts/v2/writemap.py`, `diffengine.py`) | n/a |
| `objects.*.asset_id` | P2, P5: the catalogue box, model, owned shape, hinge | `CatalogueBakeTests.ABuiltBakedObject_IsALookOverTheCataloguesBox`, `StaticGatesTests.BuiltBodies_AreTheSpecsBodies_AndFindTheSameProblems` |
| `objects.*.transform` `position`, `yaw_deg`, `uniform_scale` | P2, P5 | `Objects_PoseBodyShadowsAndPlayback_AreTheSpecs` (yaw exact: `StaticGates` folds yaw by 180 degrees) |
| `objects.*.support` | a declaration, not a build input: P3 and `StaticGateCheck` log it; the pre-check and `H.support` decide | `NamedGateTests.Support_EveryObjectRestsWithinTheSupportThreshold_OnWhatItSupportIsDeclaredToBe` |
| `objects.*.physics` `role`, `mass_kg` | P2 (static: no body), P5 `MakeDynamic` (kinematic mover, dynamic prop) | `Objects_PoseBodyShadowsAndPlayback_AreTheSpecs` |
| `objects.*.physics.material` | `ApplyPhysicsMaterial` | `PhysicsMaterialTests.ObjectColliders_CarryTheirCataloguePhysicsMaterial` |
| `objects.*.render` `cast_shadows`, `receive_shadows` | every renderer of the object | `Objects_PoseBodyShadowsAndPlayback_AreTheSpecs` |
| `objects.*.render.material_variant` | `VariantMaterial` | `PhysicsMaterialTests.MaterialVariants_PaintTheObject_InTheTemplatesColourOfTheVariant` |
| `objects.*.nav.role` | layers, `NavMeshModifier`, `NavMeshObstacle` | `NavRole_DerivesLayerBakeAndObstacle`, `HingedMover_CarvesWithItsLeaf` |
| `objects.*.motion` `kind`, `keyframes` | P5 `MoverPlayback`, played by `EpisodeRunner` | `Objects_PoseBodyShadowsAndPlayback_AreTheSpecs` (EditMode), `Episode_MoversFollowTheirKeyframes`, `Episode_HingedMoversCarveWhereTheirLeafIs` (PlayMode) |
| catalogue `assets.*.hinge_offset_x_m` of a baked model (the yard's `gate_leaf`) | **NOT APPLIED** (a bake defect): `defs.json` gives -1.5 m, but `stage3_catalogue_bake.py`'s `model_asset` writes null for every model asset, so the built gate has no hinge and P5 refuses a `hinge` mover on it; deferred to the catalogue's rebake before G2b (item 8) | none (the builder's refusal) |
| `robots.*.prefab_id`, `driver` | P5 `BuildJackal`, `BuildHumanoid`; the Jackal fallbacks `jackal_wheelcollider_v1` and `jackal_kinematic_v1` refuse to build (FB2 is not built) | `Robots_BodyDriverRouteSpeedPayloadAndShadows_AreTheSpecs` |
| `robots.*.spawn` | the holder's pose; the Jackal's prefab at `RootHeightM` above it | `Robots_…` (yaw exact) |
| `robots.*.goal`, `waypoints` | the driver's route | `Robots_…`, `NamedGateTests.RobotPath_ExistsFromSpawnThroughTheWaypointsToTheGoal_AtT0` |
| `robots.*.max_speed_m_s` | the humanoid's driver and agent; the Jackal's follower at `min(spec, JackalBody.MaxSpeedMS)`, and validation refuses a Jackal above 1.0 m/s (`speed_above_controller_cap`, PR #112) | `Robots_…` |
| `robots.*.payload` `mass_kg`, `com_height_m` | `JackalDrive.ApplyPayload` (a Jackal): the mass on the chassis, and since 22 Oct the chassis's centre of mass placed so that the loaded robot's (every body of the articulation, mass-weighted, masses and wheel heights read from the bodies) is `com_height_m` above the floor (item 3); the humanoid carries none (validation) | `Robots_…`, `JackalTests.Payload_PutsTheLoadedRobotsCentreOfMassAtComHeight` (0.15, 0.3 and 0.6 m, within 1 mm), `Episode_AppliesTheEpisodeInputs` (at t = 0) |
| `robots.*.params.wheel_friction` | the Jackal's wheel material | `PhysicsMaterialTests.JackalWheels_CarryTheSpecsWheelFriction` |
| `robots.*.params.base_offset_m` | the humanoid's model and controller | `PhysicsMaterialTests.HumanoidBaseOffset_IsTheSpecsAndMovesTheBodyNotTheHolder` |
| `robots.*.render.cast_shadows` | every renderer of the robot | `Robots_…` |
| `lighting.mode` | P6 refuses anything but `realtime_only`; every light realtime | `Lights_TypeIntensityShadowsPoseAndAttachment_AreTheSpecs` |
| `lighting.sun` `azimuth_deg`, `elevation_deg`, `intensity`, `shadows` | P6 | `Lights_…`, `Sun_PointsAwayFromItsCompassBearing`, `NamedGateTests.SpecifiedLights_…` |
| `lighting.lights.*` `type`, `pose`, `range_m`, `intensity`, `spot_angle_deg`, `shadows` | P6 | `Lights_…`, `NamedGateTests.SpecifiedLights_…` (pose at the gate's thresholds) |
| `lighting.sun.attach_to`, `lighting.lights.*.attach_to` | `Attach` (a Jackal: its chassis), keeping the world pose | `Lights_…`, `LightAttachedToAJackal_FollowsItsChassis`, `Episode_LightsAttachedToARobotMoveWithIt` (item 4 below) |
| `lighting.urp` `shadow_distance_m`, `cascade_count` | **NOT APPLIED until S3-B30's rest** (P6 recorded it with `Defer(S3-B24)`); now `UrpOverride` for the run: an in-memory copy of the active pipeline asset with the spec's values as the quality level's pipeline, restored after, so the template is never edited (§15) | `Episode_AppliesTheEpisodeInputs` (item 2) |
| `lighting.exposure.fixed_ev` | **NOT APPLIED until S3-B30's rest**; now `EpisodeCapture`: the canonical triplet's linear radiance x 2^EV at capture (§15) | `Episode_AppliesTheEpisodeInputs` (each canonical sample's recorded `exposure_ev`; the pixels' gain itself has no independent test) |
| `navigation.include_layers` | P4: every surface's `layerMask` | `Navigation_EverySurfaceBakesTheSpecsLayers` |
| `motifs.*` | `MotifExpansion` (equal to `contracts/v2/motifs.py`, `tools/SceneSpecV2Check`) | `MotifMembers_AreNamedObjMotifSlashK`, `StaticGatesTests.BuiltBodies_…`, `Objects_…` |
| `presentation_camera` `pose`, `fov_deg` | P7, disabled | `PresentationCamera_IsTheSpecs` |
| `provenance` | PY: records only | n/a |

### GoalSpec v2

Unity reads no GoalSpec. Its family, `goal_id` and OB-ROBOT's `start_region` and `goal_region` reach Unity through the capture
profile (`contracts/v2/capture.py: capture_profile`, staged as `in/capture_profile.json`), which places the measurement cameras (§15).
Everything else is read in Python:

| Field | Read by |
|---|---|
| `hard_constraints` (`required_entity`) | `verify_v2/obligations.py: required_entities_present` (`H.required_entities`) |
| `relations` | `verify_v2/relations.py` (`H.goal_relations`, a static hard gate since PR #112; before it only `validate.reference_errors` checked their references); validation refuses a relation subject of an unsupported kind (`goal.RELATION_SUBJECTS`) |
| `protected_ids`, `protected_feature_ranges` | `contracts/v2/validate.py: protected_errors`, `runs_v2/ma_roles.py`, `verify_v2/idr.py` |
| `dynamic_requirements` of kind `arrival` | `verify_v2/verifier.py: arrival_deadlines` (`H.dyn_arrival`, per robot since PR #112; before it the registry's 30 s applied to every robot). The Unity mirror (`GateMirrors`) has no GoalSpec and keeps 30 s |
| `dynamic_requirements` of kind `light_fixed` | `verify_v2/verifier.py: _fixed_lights` (LPI), `eval_v2/lint.py` |
| `dynamic_requirements` of kind `shadow_visible` | `eval_v2/lint.py` only; DM1a reads OB-SHADOW (item 5 below) |
| `obligations` (OB-MOVE, OB-PROX, OB-LIGHT, OB-SHADOW, OB-ROBOT) | `verify_v2/obligations.py`; OB-SHADOW also `verify_v2/shadows.py` |
| `test_profile` | `verify_v2/registry.py`; Unity derives the profile from the spec (`TestProfiles.RobotsOf`, `FamilyOf`) |
| `required_views` | `H.required_views` (`verifier.py`), not measured yet (HANDOFF §6 item 13d); the proposed rule is implemented behind `capture_frames.ENFORCE_REQUIRED_VIEWS` (off until the operator signs item 5: [`stage3/required_view_gate_proposal.md`](stage3/required_view_gate_proposal.md)) |
| `prompt_sha256`, `goal_id` | records; `goal_id` names the capture profile |

### EpisodeInputsV2 (§16)

| Field | Applied (where) | Read back by |
|---|---|---|
| `robots.*` `lateral_m`, `yaw_deg`, `effective_spawn` | `EpisodePerturbation.MoveRobot` (the Jackal's chassis by `TeleportRoot`, the humanoid's controller); checked against `effective_spawn` | `Episode_AppliesTheEpisodeInputs` (the first pre-roll row within 2 mm and 0.1 degrees, and nearer the perturbed spawn than the nominal one) |
| `light_gain` | every spec light's intensity | `Episode_AppliesTheEpisodeInputs` (exact) |
| `mover_time_offsets_s` | `MoverPlayback.timeOffsetS`, held at its t = 0 pose through the pre-roll | `Episode_AppliesTheEpisodeInputs`, `Episode_MoversFollowTheirKeyframes` (with the shift) |
| `controller` | `ApplyHeldOutSwap` (humanoid, Jackal) | `Episode_AppliesTheEpisodeInputs` |
| `heldout_camera` | `EpisodeCapture`'s held-out stream | `Episode_AppliesTheEpisodeInputs` (sample count) |
| `spec_sha256` | must equal the spec's (`EpisodeTelemetryTests` asserts it) | the PlayMode launch |
| `seed`, `seed_set` | the trace header and the receipt | n/a |
| `protocol_sha256` | its presence selects the full form; the value is checked in Python (`make_episode_inputs_v2` refuses an unlocked protocol) | n/a |

### What was NOT APPLIED, and what was done (22 Oct)

1. `template_ref.library_snapshot_sha256`: a documented deferral to S3-B32 (P0's `Defer`); unchanged.
2. `/lighting/urp` and `/lighting/exposure/fixed_ev`: bugs (the contract said P6 applies them); fixed by S3-B30's rest (PR #109) and read back by the tests above.
3. `robots.*.payload.com_height_m`: a bug. The chassis's own centre of mass was put at the height, so the wheels left the
   loaded robot's 0.5 to 4.7 cm lower than §9 and 05 §9.2 say (0.281 m for 0.3, 0.145 m for 0.15, 0.553 m for D10a's 0.6). Fixed
   in the template (the manager's decision (a), 22 Oct). **Every Jackal run before the fix is older-template evidence** in this
   respect: T4 and T5, the apartment validations r1 and r2 and the yard validation r1 ran with the loaded centre of mass 0.5 to
   4.7 cm below the spec's value. The runs the fix can move were run again (D10a seeded and control in both families, the yard
   reference, the apartment's `var-ramp20`) on nominal seeds 11, 22 and 33: all 18 seeds keep their outcome, D10a seeded still tips
   (3.58 s in the apartment, 3.38 s in the yard), its controls and the yard reference stay clean (arrival within 0.04 s), and the
   apartment's `var-ramp20` still tips, at 5.6 s instead of 5.8 s (`artifacts/spec-apply-audit-r1/`). The registry rows are
   re-validated with perturbations before G1c.
4. A light attached to a hinged mover hangs from the object's root, which does not swing with the leaf: documented only (no fixture
   does it; the manager, 22 Oct).
5. GoalSpec's `shadow_visible` requirement duplicates OB-SHADOW and is read by the lint only: recorded; taken up with DM1 (S3-B30).
6. EpisodeInputsV2: a bug (contract §8 assigned it to S3-B35); fixed by PR #108, read back as above.
7. GoalSpec `relations` and `arrival.within_s`, and a Jackal's `max_speed_m_s` above its controller's cap: Python-side gaps, fixed in PR #112.
8. A baked catalogue model's `hinge_offset_x_m` (found 22 Oct by S3-B34's yard completion, building reserve RR1): `catalogue/street_yard_v1/defs.json` hinges
   `gate_leaf` at -1.5 m, but `scripts/stage3_catalogue_bake.py`'s `model_asset` writes `"hinge_offset_x_m": None` for every model asset, so the
   yard catalogue's gate has no hinge and `SceneBuilderV2` refuses a `hinge` mover on it ("a hinge mover needs a hinged asset"). No yard run was
   affected (no yard spec hinged anything). **Deferred** (the manager, 22 Oct): fixing the script alone would leave the committed catalogue stale
   against its own bake check, and every yard spec embeds the catalogue's hash, so the fix and the re-bake go together at the catalogue's next
   rebake before the G2b freeze (HANDOFF §7). RR1's gate slides meanwhile (a `scripted_path` mover needs no hinge).

## 18. The Track R baselines A and Bx3, and the shared seeded root (S3-B16)

`runs_v2.baselines` (the chain runner and cell A's role), `runs_v2.chains` (the rules the runner applies and the
record's recompute re-applies), `runs_v2.track_r` (the seeded root's store) and `scripts/stage3_dev_run.py --cell A|B3`.
The plan's text: 01's cell table and §15 ("Three independent chains of Stage 2's condition B (execution feedback with
values; no vision, no tournament) of at most 3, 3 and 2 executions; best chain selected. Chain 1 read alone is
B(k = 1)"; "A UniGen-like sequential role chain that sees only compile/import errors and the *names* of failed gates
(Stage 2's variant A1)"), 03 §6.1, §9.1 to §9.4, 04's evidence table and 06 §3. **Manager design judgments of 23 Oct**
where that text leaves the reading open (also in the Prereg-1 checklist, §5):

- **A on Track R.** UniGen's planning, generation and automation stages are carried by the shared seeded root and the
  deterministic builder, so A is UniGen's debugging stage: evolution-only steps (03 §6.1: "A (debug from gate names)")
  on MA's evolution prompt, with a names block in place of the findings: the parent's compile and import errors and
  the names of its failed hard gates (`visible_report` at `names`), and A's own earlier attempts in the chain (each
  patch's operations and the names it produced, or the validator's refusal). No critic, no value, no frame. A and
  B(k = 1) then differ only in information and B's critic, which is H-G's contrast.
- **Stop.** A Bx3 chain ends at its execution cap, at its call share, at any run-level cap, or by 03 §9.2's rule read per
  chain: a visible-valid candidate exists in the chain and the last step raised no `Q_det`. A ends at its first
  visible-valid candidate (with names only there is nothing left to debug), at 3 executions or at a cap.
- **The two-debug-descendants-per-root rule** (03 §9.1, Stage 2's) bounds the scheduler's trees of roots and children;
  it does not bind A's or Bx3's chains, whose own caps are 3, 3 and 2 (Bx3) and 3 (A) executions. On Track R every
  chain hangs from the one seeded root, so the rule would cut each chain at two executions.
- **Order and calls.** The chains run serially, 1 then 2 then 3, with model-call shares of 6, 6 and 4 (two calls per
  execution: the critic and evolution) plus 2 spare calls, first come, within Bx3's 18; A has its 8 calls to itself.
  A run-level cap (wall, worker-seconds, dollars, calls) therefore truncates only the later chains, and chain 1, which
  B(k = 1) reads alone, is never cut by Bx3's caps. Each chain's spend is recorded.
- **Refusals.** A proposal the shared validator refuses costs its call, not an execution, and the chain re-asks the same
  parent with the refusal shown (`refused_proposals` for Bx3; an earlier attempt for A) while its call share lasts. A
  chain's repeat check (`seen_spec_hashes`) covers the seeded root and its own candidates only: the chains are
  independent, so two may reach the same scene.
- **Selection.** A chain's representative is its best executed candidate by visible gates, then `Q_det`, ties to the
  earlier execution, and the seeded root if the chain executed nothing; Bx3 selects the best representative by the same
  order, ties to the lower chain (06 §3: "its best chain by visible gates, then `Q_det`"). A selects its last
  visible-valid candidate, else its last candidate, else the seeded root (03 §9.3).
- **Replays.** A dev run replays the selected candidate only (`--replays`). B(k = 1)'s chain-1 representative is replayed
  by lane A's derived arm when it differs from Bx3's selection.
- **No vision for Bx3.** `visibility.FRAMELESS_CELLS`: Bx3 sees every gate's values and every verdict but no frame of any
  stream at any time (`frame_visible` and `frame_shown`), so its functional critic's bundle carries the gate report and
  the telemetry summary and no image (01: "no vision"; 04: "Static values only, no frames"). Bx3's chains run without
  the vision critic.

**The independence of the chains.** One set of contexts per chain (an `MARoles` per chain, sharing only the run's
budget), so a chain's critic and evolution never see another chain's findings; each chain reviews the seeded root in its
own context. The adapter sends no temperature, so the model samples at its default and three chains given the same
inputs are independent draws.

**The record** (`RunRecordV2`): each candidate's `chain` (A: 1; Bx3: 1 to 3; null for the shared seeded root and every
other cell), `chain_selected` (Bx3: each chain's representative, keyed "1" to "3"; B(k = 1) is "1") and `chain_spend`
(executions, model calls, dollars and the stop reason per chain). `recompute` re-derives, from the stored reports, that
every chain's lineage stays inside the chain from the seeded root, each chain's executions are within its cap and its
spend adds up to the budget, each representative, and the selection. Earlier records parse unchanged (the fields default
to null and empty).

**The shared seeded root** (03 §9.1: "precomputed once per task with one seed-0 execution, shared by all cells and not
counted against caps"). `precompute_seeded_root` executes it once (the executor's seed-0 episode) and stores the
candidate id, the spec's hash, its gate report and the hash of the template source (`workers.runtime.template_sha256`
of the checkout's `UnityProjectV2`, before any avatar is staged) at `<store>/<task_id>/<spec sha256, 12>/seeded_root.json`;
every Track R cell's run with `--seeded-root-store` loads that one candidate, and a stored root of another spec or
template is refused, never reused (a template change, DEC-47's for one, means a new precompute).
