# Unity worker I/O contract (v1)

This is the binding interface between three independently written parts:

* the **C# Unity project** (`UnityProject/`, writes the outputs),
* the **Python process supervisor** (`src/scenelab/workers/`, launches Unity and reads nothing but paths),
* the **Python evidence layer** (`src/scenelab/evidence/` + `workers/simulated.py`, both still to be written,
  plan T05 and step B1; reads and verifies the outputs; the simulated executor *writes* the same layout so
  one collector handles both).

Python constants live in `src/scenelab/contracts/evidence.py` (frame ids, telemetry columns, `MaskLabel`,
`REQUIRED_SCENE_OBJECTS`, `UNITY_TAGS`, `REGION_Z_RANGES_M`). JSON shapes are in `schemas/v1/`
(`SceneSpec`, `SceneInspection`, `EpisodeInputs`). C# DTO class names are `<SchemaName>Dto`
(`SceneSpecDto`, `PipeSpecDto`, `RobotSpecDto`, `SceneInspectionDto`, ...) and JSON field names are the
schema field names verbatim (snake_case).

Nothing here has been run against a real Unity editor yet. Unity 6000.3.25f1 and an RTX 3060 Laptop GPU are
installed on the Windows worker, but the owned template, the Windows launch supervisor and the S0 gate are
pending (plan T00).

## 1. Workspace layout

```
<workspace>/                       disposable copy of UnityProject/ (never Library/ or Temp/ from the template)
  in/spec.json                     canonical SceneSpec bytes; sha256(file) == spec_sha256
  in/episode.json                  EpisodeInputs (canonical JSON); Unity never resamples
  in/extension/GeneratedExtension.cs   optional; the worker copies it to Assets/SceneLab/Generated/
  out/                             every output below; its absolute path is passed as -sceneLabOut
```

Paths may contain spaces. All launches are argument arrays (no shell).

## 2. Launches

1. **Build** (editor method; exits non-zero on compile/build failure):
   `[UNITY, -batchmode, -quit, -projectPath, WORKSPACE, -executeMethod, SceneLab.Editor.SceneBuildEntry.Build,
   -sceneLabSpec, <abs in/spec.json>, -sceneLabEpisode, <abs in/episode.json>, -sceneLabOut, <abs out>,
   -logFile, <abs out/editor.log>]`
2. **EditMode tests**: `[UNITY, -batchmode, -runTests, -projectPath, WORKSPACE, -testPlatform, EditMode,
   -testResults, <abs out/editmode.xml>, -sceneLabOut, <abs out>, -logFile, <abs out/editmode.log>]`
   (`-sceneLabOut` lets the DTO parity test write `out/dto_roundtrip.json`; the Python runner compares
   it with the canonical fixture.)
3. **PlayMode tests** (also runs the telemetry/capture fixture): `[UNITY, -batchmode, -runTests, -projectPath,
   WORKSPACE, -testPlatform, PlayMode, -testResults, <abs out/playmode.xml>, -sceneLabOut, <abs out>,
   -sceneLabEpisode, <abs in/episode.json>, -logFile, <abs out/playmode.log>]`

`-nographics` is never passed (rendering needs a GPU device). The combined deadline for the launches is 180 s;
on expiry the whole process group is terminated (15 s grace). Tests read their arguments with
`Environment.GetCommandLineArgs()`.

## 3. Outputs (`out/`)

| File | Writer launch | Content |
|---|---|---|
| `build_receipt.json` | Build | `{"schema_version":"1.0","success":bool,"scene_path":"Assets/SceneLab/Scenes/Pipe20.unity","spec_sha256":"<hex>","builder_version":"...","unity_version":"...","object_count":int,"errors":[str],"warnings":[str]}` |
| `hierarchy.json` | Build | `SceneInspection` (`schemas/v1/SceneInspection.json`): objects (except children of `PipeColliders`, which are counted in `tag_counts`), `missing_script_count`, `camera_ids`, `pipe` (ring centres measured from the built mesh, `measured_length_m`, collider counts), `fixed_timestep_s` |
| `telemetry.csv` | PlayMode | header exactly `TELEMETRY_COLUMNS`; **1501** rows (step 0..1500, one per 0.02 s through 30 s); finite numbers; `goal_reached` is 0/1 and sticky |
| `frames/<camera>_t<N>.png` | PlayMode | RGB, 8-bit, 1280x720, display-referred (`clamp01(x)^(1/2.2)`) from the same fixed-exposure linear render |
| `frames/<camera>_t<N>.exr` | PlayMode | linear scene-referred RGB, 1280x720, float16 or float32, scaled by `2^fixed_exposure_ev` (identity at EV 0); the PNG is derived from these same scaled pixels, so the two always agree. No tonemapping, auto exposure or post-processing touches this path |
| `frames/<camera>_t<N>_mask.png` | PlayMode | 8-bit grayscale label image (`MaskLabel` values), 1280x720, nearest-neighbour (no anti-aliasing). **Occlusion-aware** (builder v2): a pixel carries the label of the first surface the camera sees, never a silhouette painted over a nearer object. The mask proxies cover the pipe wall segments (`PIPE_OTHER`/`PIPE_MID`/`PIPE_OPENING`), the support deck (`SUPPORT_DECK`), the robot's body, wheels and lamps (`ROBOT`) and the outdoor ground (`OUTDOOR_GROUND`); anything else is `BACKGROUND` |
| `frames/frames.json` | PlayMode | `{"schema_version":"1.0","frames":[{"camera_id","sim_time_s","rgb","linear_hdr","mask","camera_matrix"[16],"projection_matrix"[16],"camera_pose"{x,y,z,yaw_deg,pitch_deg,roll_deg},"robot_pose"{...},"fixed_exposure_ev","width":1280,"height":720}]}` (file names relative to `frames/`) |
| `editmode.xml`, `playmode.xml` | tests | NUnit 3 XML written by the Unity Test Framework (`<test-run total= passed= failed= inconclusive= skipped=>` with one `<test-case name= fullname= result=>` per test) |
| `editor.log`, `editmode.log`, `playmode.log` | all | Unity logs |
| `gate_report.json` | PlayMode | `{"passed":bool,"checks":{name:bool}}` — Unity's own diagnostic opinion; **never trusted** by Python |

`<camera>` is `chase`, `interior_fixed` or `exterior_fixed`; `<N>` is `0`, `10` or `20` (nine triplets).
Matrices are row-major: `m00,m01,m02,m03,m10,...` of `worldToCameraMatrix` and `projectionMatrix`.

## 4. Scene contract

* The built scene is saved at `Assets/SceneLab/Scenes/Pipe20.unity` (fixed name; never derived from `scene_id`).
* Tags/layers: `PipeWall`, `GroundSupport`, `RobotBody`, `RobotWheel`, `ExitZone`.
* Hierarchy: root `SceneLabRoot` containing `Pipe` (MeshFilter+MeshRenderer), `PipeColliders` (convex
  `MeshCollider` pieces tagged and layered `PipeWall`), `SupportDeck` (BoxCollider, top surface y=-0.25 m,
  `GroundSupport`), `ExitZone` (trigger BoxCollider), `Robot` (the `InspectionRobot` prefab instance with
  `Rigidbody`, `RobotController`, `WallContactRecorder`, `TelemetryRecorder`; tag `RobotBody`; child
  `Headlight` Light), `EntryProxyLight` (always present; disabled when `entry_proxy_enabled=false`), `Sun`,
  `Ground`, the three cameras named `chase`, `interior_fixed`, `exterior_fixed`. These names are the
  `REQUIRED_SCENE_OBJECTS` the Python verifier checks.
* Physics timestep 0.02 s; the simulation is stepped manually and deterministically (no wall-clock
  dependence); auto exposure is disabled; URP is the only render pipeline.
* **Photometric model (builder `scenelab.builder.v2`).** The spec's intensities are authored numbers with
  ranges up to 5000, while a URP `Light.intensity` is a unitless multiplier with inverse-square falloff next
  to a sun of 1.0, so `intensity_unit="unity_urp_light"` is realised by two documented constants in
  `Photometry` (`SceneBuilder.cs`): the **headlight** is a direct lamp, `URP = spec / 20` (120 gives 6), and
  uses the *episode's* effective intensity (`effective_lamp_intensity`, i.e. the sampled lamp gain); the
  **entry proxy** stands in for a diffuse daylight bounce, `URP = spec / 200` (800 gives 4), because URP
  real-time lighting has no global illumination. The sun is used as given; the spec ambient is read as a
  *linear* irradiance like the sun (Unity takes a script-set ambient colour as gamma, so it is converted).
  Nothing else lights the inside: the sun casts soft shadows, the pipe casts two-sided shadows (only the open
  ends admit daylight), and environment reflections are off (`RenderSettings.reflectionIntensity = 0`; the
  default probe would reflect the sky into the pipe with no occlusion). The entry proxy is an inward-facing
  spot (170 degrees) at the end of the spec's centreline, so it brightens the wall near the opening and lights
  nothing outside it; with `entry_proxy_intensity=0` the opening is not lit and `near/mid` is about 1. The
  robot also carries three emissive-only lamps (`Beacon`, `TailLampLeft`, `TailLampRight`) that light nothing
  else. Builder v1 passed the spec numbers through raw (a "weak" 120 headlight about a hundred times brighter
  than daylight, an unshadowed sun, the proxy at the pipe's start), which flooded the tunnel: the interior
  median was 0.104 against 0.090 for the exterior. The approximation is recorded in
  `lighting.approximation_notes` and the build receipt's `builder_version`.
* The robot is a kinematic waypoint follower (`waypoint_v1`): it starts at the episode's effective pose and
  moves at `max_speed_m_s` along the waypoints, stops at the final one, and the simulation continues to 30 s.

## 5. Measurement semantics (what the Python verifier recomputes)

* **Clearance** is the surface-to-surface distance between the 0.25 m envelope sphere centred at the robot
  and the nearest `PipeWall` collider piece (capped at 10.0 when none is within 10 m); **penetration** is
  `max(0, -clearance)`; `wall_contact_count` is cumulative and increments when clearance becomes <= 0 after
  being > 0. `GroundSupport` and wheel contacts never count.
* `goal_reached` becomes 1 at the first step with `robot_z >= 20.5` and stays 1.
* `frame_ms` is the wall-clock milliseconds of that step (diagnostic only).
* **Pipe length** is recomputed from `hierarchy.json` ring centres (sum of consecutive distances) and
  cross-checked against the spec.
* **Luminance** (Rec.709 weights 0.2126R+0.7152G+0.0722B on the linear EXR) uses the `interior_fixed` frames
  at t=0/10/20 and the `MaskLabel` regions `PIPE_MID` (mid-pipe, z 8..12), `PIPE_OPENING` (opening zone,
  z 17..20) and `OUTDOOR_GROUND` (the outdoor ground beyond the exit, z 20..33): ratios `exit/mid` and
  `opening/mid` use the median over all valid masked pixels pooled across the three times; a denominator
  below 1e-4 is floored and flagged, and a region with fewer than 100 pixels is unmeasurable (never a
  favourable infinite ratio). The thresholds are unchanged (exit/mid >= 4.0, near/mid >= 1.5).
* **Calibration amendment 1 (builder v2; for the operator to ratify when V is frozen at T11).** Two defects
  made the plan's V unmeasurable on real frames. (a) The v1 mask painted each label's *silhouette* and let
  higher labels overwrite lower ones, so the ground band overwrote interior wall pixels as `OUTDOOR_GROUND`
  (6,238 pixels per frame, mostly wall); with occlusion-aware masks the plan's exit band z 20..24 is a
  ~0.65 degree tall sliver from the interior camera 18 m away through a 1 m-radius opening, **8 pixels per
  frame (24 pooled) against the 100-pixel minimum**. (b) The v1 scene was lit so the pipe interior (0.104)
  was brighter than the exterior (0.090). The exit ROI is therefore the whole visible outdoor ground
  (z 20..33, about 300 pixels per frame) and the photometry above makes the reference meet the thresholds
  with margin: exit/mid 102.7 and near/mid 67.7 for the reference, and near/mid 1.0 for the
  `lighting_no_entry` defect. Evidence: `artifacts/execution-reference-r2/numeric_metrics.json` and the
  old `artifacts/execution-reference/` capture it supersedes.
* **Calibration amendment 2 (proposed; for the operator to decide when V is frozen at T11).** The interim
  rule in `evaluate_visual_gates` treats every entry of the critic's `uncertainties` as an unresolved visual
  disagreement, so one caveat turns an otherwise passing assessment into `abstain`. On real builder-v2 frames
  that rule made V unsatisfiable. Across fifteen real replays (nine of the repaired geometry scene in three
  runs, three of the repaired lighting scene in the condition-F exploration run, and three of the
  unrepaired lighting scene; live DeepSeek V4 Flash as the critic) **every replay abstained or failed**.
  For the twelve replays of repaired scenes the numeric half of V passed with large margins (exit/mid
  68.1 to 103.8, near/mid 67.7 to 90.0) and the critic's ordinal scores met the floor of 3 in eleven (the
  exception, robot visibility 2, came from an input that left the frames unlabelled, since fixed), so
  caveats alone blocked them; the three unrepaired lighting replays correctly fail the numeric half
  (near/mid 1.0) and also carry caveats. Fixing the critic's input removed the avoidable caveats (frame identity, the missing
  prompt, requirements that deterministic gates own); what remains is honest uncertainty about what the
  images show ("is that few-pixel speck the robot or a highlight", "is the grey wedge geometry or a
  headlight pool"), which a still-image critic will always have. The plan's wording is "no unresolved visual
  acceptance disagreement or abstention", which reads as disagreement *between assessments* (the second
  assessment, F's three trajectories) and an `abstain` or `fail` decision. Proposed rule: block V on a
  decision of `abstain` or `fail`, on insufficient evidence, on no cited assessment and on disagreement
  between assessments, and record the critic's other caveats without blocking. `scenelab bundle-summary`
  reports, per replay, whether it would pass under that reading (`diagnostic_caveats_not_blocking`); the
  field is analysis and never changes a recorded status. Until the operator decides, acceptance of a real
  run stays blocked by the interim rule. Evidence: `artifacts/mvp-demo-r2-geometry`,
  `artifacts/mvp-demo-r3-geometry`, `artifacts/mvp-demo-r4` and `artifacts/mvp-demo-r5-F-lighting` (each with an
  `analysis.json`). The three replays of the motion run of 2026-10-06 (`artifacts/mvp-demo-r6-F-motion`)
  abstained the same way, with exit/mid 130.4 to 132.5, near/mid 48.7 to 49.4, prompt adherence 4 and robot
  visibility 4, 4 and 5, and two or three caveats each. `scenelab
  calibrate-vision` evaluates both rules on the twelve calibration scenes so the decision can rest on
  scenes of known quality. First result (`artifacts/vision-calibration/report.json`, critic alone, no raters yet): the interim rule passes none of the four acceptable scenes; the proposed rule passes three of four but also four of the eight defective ones, namely both exposure defects (plus and minus 3.5 EV leave the luminance ratios untouched) and two mild lighting variations. The proposed rule is therefore necessary for any acceptance but not sufficient: an absolute exposure criterion or a stricter rubric is the other half. The report also records the absolute radiance medians of the exit and mid regions, which do separate those variations from the acceptable scenes (exit median 0.241 for all four acceptable scenes against 2.73 at +3.5 EV, 0.021 at -3.5 EV, 0.018 for the dark yard and 0.56 for the washed-out interior), and a repeat on identical captures flipped one of the twelve critic decisions (`report-repeat.json`).
* The robot is expected visible only in `chase@t0/t10/t20`, `interior_fixed@t10/t20`, `exterior_fixed@t20`
  (`EXPECTED_ROBOT_VISIBLE`); `MaskLabel.ROBOT` pixels must be present in those frames.
* **Framing (calibration amendment 3, engineering; for the operator to ratify when V is frozen at T11).**
  The AI engineering review of 2026-10-06 (`artifacts/ai-visual-review-2026-10-06/review.md`) found that the
  latest F winner's exterior camera crops the bottom of the pipe mouth and most of the emerging robot, and
  asked for that framing defect to be repaired and re-captured. The verifier therefore measures containment
  from the same label masks and records it in `NumericMetrics.framing`: for every frame in
  `EXPECTED_ROBOT_VISIBLE` the count of `ROBOT` pixels and how many of them lie on an image border, and for
  `exterior_fixed@t20` the count of `PIPE_OPENING` pixels and how many of them lie on an image border (any of
  the four edges; a pixel in a corner counts once). The measured rule is not tunable: the robot must be
  present and fully inside every expected-visible frame, and the whole mouth of the far opening must be
  inside the exterior view (no opening pixels on any border).
  A violation is a cited deterministic finding that fails the critic's decision and the visual gate exactly
  as an under-threshold luminance ratio does, whatever the critic decided; framing that cannot be measured
  makes V abstain, never pass.
  This passes all four acceptable calibration captures and fails the F winner and the deliberately
  camera-broken captures (`fixtures/defects/camera_framed_out.json` reproduces the F winner's camera); it is
  an engineering amendment in the same sense as amendment 1 and does not choose any new numeric threshold. Audit, 2026-10-07: the metric behaves as described, but V does not always fail on it (a model
  verdict of `not_applicable`, or unmeasurable luminance, is decided first), the mouth is checked on the bottom
  edge only, and amendment 3 has not yet been run over the calibration set; see the T11 row of
  [`status.md`](status.md). Fixed 2026-10-08 (roadmap WS1 items 1 to 3): the mouth is checked on all four
  borders and a corner pixel counts once; V decides a measured violation (a luminance ratio below its
  minimum, a cropped or missing subject) and a failed critique before the critic's `not_applicable` and
  before anything it cannot measure; and its list of unresolved disagreements stays within the report's 16
  entries. Re-measured with the new rule, read-only, from the masks (the reference and framing-defect masks
  are committed; the twelve calibration captures' masks exist only in the worker's git-ignored store), every
  capture keeps its framing result: the reference r3 and all four acceptable calibration scenes are clean,
  and the defect capture has 138 opening and 86 robot border pixels, all on the bottom edge. Amendment 3 has
  still not been run over the calibration set with the critic (WS1 item 7).
* **Offline freeze preparation (WS1 item 9; not enabled).** `evaluate_visual_gates` keeps the interim
  rule by default. Its opt-in amendment-2 path leaves diagnostic caveats in the unchanged critique,
  while explicit `acceptance_disagreements` between assessments still prevent a pass. Both paths
  retain the widened exit ROI of amendment 1 and the measured framing failures of amendment 3.
  `scenelab calibrate-vision --exposure-window EXIT_MIN EXIT_MAX MID_MIN MID_MAX` optionally evaluates
  an inclusive window on the measured absolute exit and mid radiance, alongside the interim and
  amendment-2 results. All four bounds are required; non-finite, negative or reversed bounds are
  refused before live setup. A measured value outside either interval fails V; a missing or
  unmeasurable absolute input prevents a pass. The report records the supplied window and remains
  `frozen=false`; the calibration diagnostics use placeholder rubric/calibration hashes. No window
  is selected, no threshold is changed, and the runtime pipeline still uses the interim rule and
  records `v_calibrated=false`. DEC-7, DEC-8 and two human raters remain prerequisites for enabling V.
* **The frozen V (X1, 2026-10-14).** Amendments 1 to 3 and DEC-8's inclusive window (exit 0.060..0.965,
  mid 0.00059..0.0094) are the frozen rule, `visual-gate-v1` (`config/visual_gate_v1.json`), decided by
  DEC-7 and DEC-8 and re-ratified unchanged by DEC-19 after two AI agent raters (DEC-17) judged the
  Linux calibration set. On those twelve scenes it passes the four acceptable ones and none of the eight
  defects. Every real run is judged by it and records `v_calibrated=true` with the rule's and the
  calibration report's hashes; simulated rehearsals keep the interim rule above and record
  `v_calibrated=false`. The calibration is against model raters, not people.

## 6. Test names (the verifier counts executed tests; simulated XML uses the same names)

EditMode (`SceneLab.EditModeTests`): `PipeMeshTests.CentrelineLength_Is20m_Within5cm`,
`PipeMeshTests.RingCount_Is_AxialSegmentsPlusOne`, `PipeMeshTests.Normals_Point_Inward`,
`PipeMeshTests.ColliderSegments_AreNonNull`, `SceneBuilderTests.NoMissingScripts`,
`SceneBuilderTests.ExactlyThreeNamedCameras`, `SceneBuilderTests.RebuildTwice_NoDuplicates`,
`SceneBuilderTests.RequiredObjectsPresent`, `RuntimeSmokeTests.EditMode_Smoke`.

PlayMode (`SceneLab.PlayModeTests`): `RobotNavigationTests.ReachesGoalWithin30s`,
`RobotNavigationTests.NoPipeWallContacts`, `RobotNavigationTests.PenetrationAtMost1cm`,
`RobotNavigationTests.ClearanceAtLeast5cm`, `RobotNavigationTests.TelemetryHas1501Rows`,
`EvidenceCaptureTests.CaptureNineFrames`, `RuntimeSmokeTests.PlayMode_Smoke`.

A defective scene makes the corresponding test fail (for example a pipe that is not 20 +/- 0.05 m fails
`CentrelineLength_Is20m_Within5cm`; a robot that stops short fails `ReachesGoalWithin30s`); the evidence is
still complete and valid, and the hard-gate report records the failure. Zero executed tests in either suite
is an evidence-completeness failure.

The suites run against whatever spec the job supplies: the canonical fixture for reference and seeded-defect
runs, a planner-written scene otherwise. A test may therefore encode a requirement of the prompt (the 20 m
pipe, reaching the goal within 30 s) or a value of the spec under test, never a value of the fixture. The
first live planner run found the opposite: `SceneSpecDto_RoundTrips_CanonicalFixture` asserted the fixture's
scene id and segment counts, so a scene that differed only in its id failed EditMode and could not be
repaired (the scene id is immutable). The test now checks that the DTO kept its fields, and the runner
compares `dto_roundtrip.json` with the spec's canonical bytes. `tests/workers/test_unity_suite_is_spec_agnostic.py`
guards the source.

## 7. Extensions

When `in/extension/GeneratedExtension.cs` exists the worker copies it to
`Assets/SceneLab/Generated/GeneratedExtension.cs` before the Build launch. The Build launch runs
`ISceneExtension.Apply` (API: `Assets/SceneLab/Runtime/Extensions/ExtensionApi.cs`) after the deterministic
builder, so its effects are saved into the scene. Extensions are only run when the extension policy and the
containment gate allow it (`config/policy.yaml: security.extensions_enabled`).
