# DIGEST: assets_robots_environments.md (indoor Family A, outdoor Family B; assets, robots, licences, asset-search agent)

Source note written 2026-10-15. Worker baseline: Unity 6.3 LTS `6000.3.25f1`, URP 17.3.0, Unity Personal, RTX 3060 Laptop 6 GB, 16 GB RAM, one worker.
Confidence labels kept as in the note: **[V]** verified (fetched from a URL on 2026-10-15), **[M]** moderate (partly confirmed or well-known behaviour that was not re-fetched), **[U]** unverified (needs a worker probe), **[I]** the note author's inference.

## 1. Stage 2 constraints that shape assets (note §1)
- SceneSpec is closed and typed: `EnvironmentSpec.preset="maintenance_yard_v1"`, `owned_asset_ids: list[str]` drawn from a fixed catalogue; `RobotSpec.prefab_id="inspection_robot_v1"`, `controller="waypoint_v1"`; `PipeSpec` allows "no arbitrary paths/meshes". "Arbitrary third-party assets" were outside the MVP, and T03 says the builder must "avoid nondeterministic asset downloads".
- The hard gates belong to the family: `evaluate_hard_gates` is frozen for the pipe family, so each new family needs new gates recomputed from bytes (telemetry CSV, hierarchy JSON, masks).
- Motion is kinematic: "no wheel-ground physics, no slip, no sensing and no control loop"; contact comes from capsule envelopes. The Stage 3 question about collisions and shadows under motion therefore **needs a different motion driver**, not only new scenery.
- Evidence budget per job: 9 frame triplets at 1280×720; 1,501 telemetry rows over 30 s; 180 s job timeout (165 s policy); 512 MiB upload cap; `template_sha256` pinned and byte-stable under copy. The S0 smoke test measured about 0.9 GB VRAM and 2.8–4.2 GB peak RSS for the pipe scene.
- The `SearchQuery/SearchResult` contract records `url, retrieved_at, content_sha256, publisher, citation_id`. Rule: "search accepts no executable downloaded assets". `human_review_checklist.md` U2: any new third-party asset needs its owner's permission and a licence record.
- Implications **[I]**:
  1. Assets are imported into the owned URP template at catalogue-build time, hashed, and referenced by `owned_asset_ids`. Nothing is downloaded during a run.
  2. Each family gets a frozen catalogue of a few dozen prefabs.
  3. The licence must allow the asset bytes in the `export-bundle` research bundle; otherwise the bundle ships only a download recipe and hashes.
  4. Because critics view renders, AI/ML "inputs" clauses matter even for free assets.
  5. Prefer low-poly assets and 1K–2K textures.

## 2. Licence landscape (note §2): the decisive filter
| Licence | Examples | Redistribute source in bundle? | Attribution | AI/ML clause | Conf. |
|---|---|---|---|---|---|
| CC0 1.0 | Kenney kits; Poly Haven models, textures and HDRIs; Sketchfab results filtered `license=cc0` | Yes | None (Kenney: "not mandatory"; Poly Haven: never required) | None | [V] |
| MIT-0 | AWS RoboMaker Small Warehouse / Small House (SDF + meshes) | Yes | None | None | [V] raw LICENSE on `ros1`; repos archived 2025-09-10, "do not use in production" |
| Apache-2.0 | TurtleBot3, Unity-Robotics-Hub, URDF-Importer, ROS-TCP-Connector, Robotics-Warehouse, Nav2-SLAM example, Object-Pose-Estimation, ML-Agents, AI2-THOR, ProcTHOR/ProcTHOR-10K, ROBOTIS-OP3-Common | Yes, with LICENSE + NOTICE | Keep notices | None | [V] |
| BSD-3-Clause | Clearpath husky, jackal; Unitree `unitree_ros` (Go1/Go2/H1/G1, among others) | Yes, with licence text | Keep notices | None | [V] |
| Unity Companion License v1.4 (dated 10.29.2024) | Starter Assets ThirdPerson/FirstPerson; John Lemon project (deprecated) | Yes, "in connection with" applications under a valid Unity Engine licence; Unity owns derivative works | Keep text | None in the UCL text | [V] |
| Standard Asset Store EULA | Every Asset Store package not marked UCL, including free Unity packs (Terrain Sample Asset Pack and URP Terrain Demo are "Extension Assets") | **No**: only "as incorporated and embedded" in a Licensed Product (2.2.1(b)), which must have functions beyond displaying Assets | n/a | **Yes**: 2.2.1.1(g) forbids use "for data sets ... or as inputs for artificial intelligence or machine learning model programs", commercial or not, without consent | [V] |
| Quaternius Asset License v1.0 | All quaternius.com packs | **No** standalone redistribution; free commercial/educational use; no attribution. Often described online as CC0, but the current licence page says otherwise | None | Not mentioned | [V] |
| Mixamo (Adobe) | Characters and animations | **No** raw files; fine when embedded in a game or video | Not required | FAQ: the one research use excluded is "training machine-learning models" | [M] helpx returned 403; wording from a 2022 community copy; service online but unmaintained (2026 third-party guide) |
| Research-only | HM3D/Matterport, Habitat | Not for a public bundle; not in Unity formats | n/a | n/a | [V] |
| Sketchfab CC family | Per-model CC0/BY/BY-SA/BY-NC...; Objaverse records each object's CC licence, and the dataset is ODC-By 1.0 | Per model; BY needs an attribution file; NC variants exclude commercial reuse | Per model | None | [V] |

**Recommended tier policy [I]:**
- **Tier 1** (CC0, MIT-0, Apache-2.0, BSD-3): the default for anything a critic sees. Can go in the repo and the bundle.
- **Tier 2** (UCL): may ship inside the Unity project bundle with the licence text.
- **Tier 3** (Asset Store EULA, Quaternius, Mixamo): excluded from critic-visible scenes and from the bundle. Allowed at most as a reference, via a recipe plus hashes.
- Reading VLM critique of renders as covered by the EULA's "inputs" clause is the conservative choice; a legal opinion could relax it.

## 3. Family A candidates: indoor (note §3)
| Asset | Licence | Format / size | Notes | URP / Unity 6 confidence |
|---|---|---|---|---|
| Kenney Furniture Kit (kenney.nl/assets/furniture-kit) | CC0 [V] | OBJ + PNG (mirror also lists a Unity package); newer kits ship OBJ/FBX/DAE/STL/glTF [M]. 120 objects (mirror) or 140 files (kenney.nl); mirror zip 5.6 MB; low-poly, flat-shaded | Stylised scale: check chair seat ≈ 0.45 m and set import scale; one URP/Lit material per palette texture | High (Built-in Standard materials need the RP Converter or a fresh URP/Lit) |
| Poly Haven models (furniture 85, seating 34, table 27, shelves 16, office 12, appliances 22, lighting 29) | CC0 [V]; API ToS asks for a "Powered by Poly Haven" credit | blend/gltf/fbx/usd, 1K–8K textures. Example `ArmChair_01`: polycount 5,626, 4K textures, 848×766×1065 mm [V] | Download FBX at 1K/2K. Dimensions are in mm, so check unit scale. PBR maps go to URP/Lit (base, normal, mask) | High for geometry; materials wired manually or by script |
| AWS Small House World (`ros1` branch) | MIT-0 [V]; archived | SDF + DAE/OBJ [M] | No SDF importer for Unity; the pose list needs a conversion script | Medium |
| AWS Small Warehouse World | MIT-0 [V] | SDF + meshes | Shelving and pallets for a warehouse variant | Medium |
| Unity Robotics-Warehouse | Apache-2.0 [V] | URP/HDRP projects; `WarehouseManager` (default floor 50×50 m, shelf rows/cols, box randomizers, `SunAngleRandomizer`) [V] | Minimum editor 2020.3; depends on `com.unity.perception 0.9.0-preview.2` and `com.unity.postprocessing 3.0.3` [V]; Perception has no Unity 6 statement | Low–medium; shelf and box prefabs are salvageable |
| AI2-THOR/iTHOR (`unity/`) | Apache-2.0 [V]; README asks for a citation; provenance of third-party assets inside [U] | Full project, `m_EditorVersion 2020.3.25f1` [V]; multi-GB | Built-in RP with custom shaders, so migration is a large job | Low; use as a layout reference. ProcTHOR-10K houses are JSONL, Apache-2.0 [V] |
| John Lemon's Haunted Jaunt (Asset Store 143846) | UCL (earlier listing) | — | Deprecated; Learn page gone [V]. Successor course "3D Stealth Game: Haunted House" targets Unity 6.3, but its asset location and licence are not stated [V] | Only if already owned |
| Starter Assets – ThirdPerson (196526) | UCL [V] | 76.7 MB, v2.0.1 (2026-09-17); URP compatible with 6000.3.0f1 [V] | Needs Input System and Cinemachine; the greybox test environment can serve as a neutral room shell | High |
| Universal 3D Sample (Terminal, Garden, Oasis, Cockpit; Hub template) | Licence not published [U] (FPS Sample precedent was UCL) | Large | Heavy for 6 GB; check the LICENSE inside | Low priority |

Set aside: Habitat/Matterport (research-only); Synty POLYGON City/Town (paid, US$10–20 on sale, EULA AI clause) [V price snapshot]; Quaternius Ultimate House Interior/Furniture (no redistribution) [V].

## 4. Family B candidates: outdoor (note §4)
| Asset | Licence | Format / size | Notes |
|---|---|---|---|
| Kenney City Kit Roads + Suburban + Commercial + Industrial | CC0 [V] | OBJ/FBX/DAE/STL/glTF [M]; Roads has 90 files / 65+ models; Suburban zip ≈ 1.9 MB | Grid-snapping tiles; buildings, signs, traffic lights, dumpster. High |
| Kenney Nature Kit / Car Kit | CC0 | Small | Trees, rocks, fences; low-poly cars as moving obstacles. High |
| Poly Haven nature (110), rocks (37), ground cover (32), trees (20) + ground textures | CC0 [V] | fbx/gltf; PNG/EXR textures; typically 5–50k tris | Use 1K/2K; ground textures become Terrain layers. High |
| Unity Terrain + Terrain Tools 5.2.1 | Engine | Package | 2021.2+; Toolbox builds terrain from presets or heightmaps [V]; the heightmap can be a deterministic function of the seed. High |
| Terrain Sample Asset Pack (145808) | Standard EULA, Extension Asset (2-seat rule) [V] | **1.6 GB**, v2.1.0 (2026-09-17), URP 6000.3.0f1 | Reference only |
| URP Terrain – Terrain Sample Project (213197) | Standard EULA [V] | **2.8 GB**, v1.1.0 (2026-09-14) | Reference only; VRAM risk |
| AWS Warehouse / Racetrack / Hospital worlds | MIT-0 (warehouse and house [V]; others [M]) | SDF | The outdoor yard is minimal. Medium |
| Quaternius Modular Streets, Downtown City MegaKit | Quaternius licence [V] | FBX/OBJ/glTF/Blend | Internal visuals only; not for the bundle |
| Synty POLYGON City Pack (95214) | EULA; US$20 list / US$10 sale [V] | 331 assets | Not for the bundle |

## 5. Robots and motion drivers (note §5)
### 5.1 Wheeled
| Robot | Licence | Format | Key numbers | Driver | Evidence |
|---|---|---|---|---|---|
| TurtleBot3 burger/waffle/waffle_pi (`turtlebot3_description`) | Apache-2.0 [V] | URDF/xacro; `.stl` meshes [V] | From Unity's Nav2 example `AGVController.cs` [V]: wheelRadius 0.033 m, trackWidth 0.288 m, maxLinearSpeed 2 m/s, maxRotationalSpeed 1 rad/s, xDrive forceLimit 10, damping 10 | ArticulationBody wheels via URDF-Importer with `xDrive.targetVelocity` (deg/s); or a kinematic NavMeshAgent baseline | Wheel slip (wheel ω×r vs chassis velocity), contact loss, furniture collisions, reach time; small enough for indoor rooms |
| Clearpath Husky | BSD-3 [V] | URDF/xacro; `.dae` visual + `.stl` collision [V] | 4-wheel skid-steer, ≈ 0.99×0.67 m, wheel radius ≈ 0.165 m [M, from memory] | ArticulationBody or Rigidbody + 4 `WheelCollider` | Skid-steer slip on turns, suspension travel, tip-over on slopes, `WheelHit.forwardSlip/sidewaysSlip` [V fields] |
| Clearpath Jackal | BSD-3 [V] | URDF + meshes [M] | ≈ 0.51×0.43×0.25 m, wheel radius ≈ 0.098 m [M] | As Husky | Fits indoor doors, so usable in both families |
| Unitree Go2/Go1 (12 DOF quadruped) | BSD-3 [V] | URDF + `.dae` (base/hip/thigh/calf/foot) [V]; MJCF too | 12 revolute joints | ArticulationBody; no gait controller ships ("Gazebo simulation cannot do high-level control, namely walking") | Falls under a naive gait; legged-vs-wheeled contrast at extra control effort |
| Unity Simulation Pro AMR | Requires a **Unity Industry** licence, Unity 6.3+, early access [V] | — | — | — | Excluded (Personal licence) |

### 5.2 Humanoid
| Robot | Licence | Key facts | Driver | Evidence |
|---|---|---|---|---|
| Starter Assets ThirdPerson armature (196526) | UCL [V] | Humanoid rig with custom animations; CharacterController-based | NavMeshAgent → Animator ("animation follows agent", fed by `agent.velocity`), or root motion with `updatePosition=false` ("agent follows animation") [V] | Foot sliding, blocked doors/stairs, step and slope limits, a shadow-casting body; no fall-over (kinematic) |
| Mixamo characters | Adobe; FBX in cm | ≈ 10–20k tris [M] | As above | More variety, but **not redistributable and has the ML exclusion**: keep out of the bundle and critic-visible scenes |
| Unitree H1 (19 DOF: 5 per leg, 1 torso, 4 per arm) | BSD-3; `.STL` + `.dae` [V] | `h1.urdf`, `h1_with_hand.urdf`, MJCF | ArticulationBody; PD drives hold a pose; walking needs a policy | **Fall-over** (pelvis height, torso tilt): the natural "physics agent" test; joint-limit violations, self-collision |
| Unitree G1 (23/29 DOF, with or without hands) | BSD-3 [V] | URDF + MJCF; ≈ 1.3 m tall, suits rooms | As H1 | As H1 |
| ROBOTIS OP3 | Apache-2.0 [V] | ≈ 0.5 m, 20 DOF [M] | ArticulationBody | Table-top scale; less relevant |
| ML-Agents Walker | Apache-2.0; Release 23 (2025-08-28), 2020.1+ [V] | 26 DOF, 39 continuous actions, 243 observations [V]; pre-trained ONNX ships [M] | Joint-drive ragdoll balanced by the policy | Physical falls, foot contact, pushes; Unity-native alternative to URDF humanoids |
| Boston Dynamics Spot/Atlas | Wrapper repo licences MIT/BSD-3 [V]; mesh rights [U]; no public Atlas model | — | — | **Avoid** |
| Robot Kyle (4696) | Deprecated [V] | — | — | Existing owners only; prefer Starter Assets |

### 5.3 Motion drivers: what each can and cannot witness
- **NavMeshAgent** (AI Navigation 2.0.16) [V]: moves the transform along the baked NavMesh, not by forces. Add a kinematic Rigidbody only if the agent must push or trigger physics; a non-kinematic Rigidbody plus an agent is "a race condition ... undefined behavior"; root motion and the agent must not both move the transform. Witnesses path feasibility, clearance, reach time, overlap via triggers. **Cannot** witness slip or falls.
- **CharacterController**: a kinematic capsule with step offset and slope limit. Witnesses blocked movement, slope sliding, door clearance. No wheel or balance physics.
- **Rigidbody + WheelCollider** [V]: suspension defaults 35,000 N/m spring, 4,500 N·s/m damper, 0.3 m travel; friction curves with extremum slip 0.4, asymptote 0.8 and a stiffness multiplier. `GetGroundHit` → `WheelHit.forwardSlip` (acceleration negative, braking positive) and `sidewaysSlip`. Witnesses slip, contact loss, ramp tip-over, chassis collisions via `OnCollisionEnter`.
- **ArticulationBody** [V]: reduced-coordinate Fixed/Prismatic/Revolute/Spherical joints. Drive force = `stiffness×(target−pos) + damping×(targetVel−vel)`; stiffness 0 gives a velocity-seeking drive, which is how the Nav2 example turns its wheels. Witnesses per-step joint position, velocity and limits, wheel slip, humanoid falls, self-collision; inertia comes from the URDF.
- **Animator root motion** [V]: the root is the body transform projected onto the Y plane; "Bake Into Pose" controls which components become root motion. Witnesses foot sliding, floor/stair penetration, and NavMesh-path vs clip mismatch.
- **Ablation value [I]:** lift the pipe family's limit that "motion repair means moving a waypoint". Kinematic drivers give cheap deterministic baselines; physics drivers make "collisions when in motion" a non-trivial, evidence-bearing test. Both share one telemetry schema (`robot_x,y,z,v`, clearance, penetration, contact count) plus the new columns `wheel_slip`, `tilt_deg`, `fallen`, `foot_slide_m`.

## 6. Recommended minimal bundles (note §6)
Design goals [I]: deterministic (no runtime downloads, fixed seeds, NavMesh and lightmaps pre-baked or realtime-only lighting); well under 512 MiB per job; Tier-1 licences for critic-visible content; URP-native materials; documented scale.

**6.1 `apartment_v1` (Family A)**
- Shell: owned primitive builder that extends `SceneBuilder`. A 2–3 room flat on a 1 m grid, from a typed **`RoomSpec`** (room list, door openings, ceiling height). Deterministic like `PipeSpec`; the doors give clearance tests.
- Furniture: about 20 Kenney Furniture props (bed, sofa, table, chairs, bookcase, kitchen units) plus 2–4 Poly Haven FBX at 1K as high-detail shadow casters, under 50 MB in total. The two visual styles test whether critics are fooled by style.
- Lighting: URP directional "sun" through a window plus 2–3 point/spot lights with shadows; fixed exposure.
- Wheeled robot: TurtleBot3 waffle URDF → ArticulationBody (Jackal as the alternative). Humanoid: Starter Assets armature with NavMeshAgent + Animator.
- Navigation: NavMesh baked offline into the template; waypoint lists in the spec. Capture: 3 cameras (room overview, doorway, chase) × t0/10/20.
- Estimated footprint: < 150 MB on disk, < 1.5 GB VRAM [I].

**6.2 `street_yard_v1` (Family B)**
- Ground: Unity Terrain 100×100 m with a seed-derived heightmap (small ramps, a curb) and 3 Poly Haven ground textures at 1K. The slopes make slip and tip-over measurable.
- Street: Kenney Roads + Suburban tiles (one straight road, a junction, 4–6 buildings, signs). The tile grid is easy for a placement agent to reason about.
- Props: Kenney Nature trees and rocks; Kenney Car Kit cars as static or scripted moving obstacles.
- Lighting: directional sun with configurable elevation/azimuth (a `SunAngle` field), realtime shadows, fixed exposure. Shadow direction vs sun position is a checkable fact.
- Wheeled robot: Husky URDF in two variants, WheelCollider and ArticulationBody. Humanoid: Unitree H1/G1 held by PD drives (balance tests) contrasted with the kinematically walking Starter Assets armature.
- Estimated footprint: < 200 MB on disk, < 2 GB VRAM [I]; avoids the 1.6–2.8 GB demo packs.

**Both bundles ship:**
- `catalogue.json`: id → source URL, SHA-256 of the archive and of each file, SPDX id, licence-text hash, author, retrieval date, import scale/axis, polycount, texture resolution.
- `LICENSES/`: verbatim Apache NOTICE, BSD and UCL texts.
- `ATTRIBUTION.md`: courtesy credits for Kenney and Poly Haven, plus "Powered by Poly Haven" if the tooling uses the API.

## 7. Asset-search agent (note §7)
**7.1 Programmatic sources (verified 2026-10-15):**
- **Poly Haven**: `GET api.polyhaven.com/assets?type=models&category=furniture` returns id → {name, categories, tags, polycount, dimensions, max_resolution, authors, date_published, download_count}. Also `/info/{id}`, `/files/{id}`, `/categories/models` (furniture 85, props 176, nature 110, industrial 97...) and `/search?q=`. No auth; all CC0; credit required by the API ToS.
- **Sketchfab Data API v3**: `/v3/search?type=models&q=...&downloadable=true&license=cc0&count=3` returns {name, uid, license.label, faceCount, vertexCount, isDownloadable, archives{glb,gltf,usdz,source}}. Search needs no auth; **download requires OAuth2**; formats are glTF/GLB/USDZ only (no FBX/OBJ) [V]. Other licence slugs and face-count filters [M]. A sample "Side Chair" had 100,142 faces, so **polycount screening is mandatory**.
- **GitHub Search API**: e.g. `/search/repositories?q=urdf+unity+language:C%23&sort=stars`, plus `/search/code`. Rate limits: 10 req/min unauthenticated, 30 authenticated, code search 10 with auth required; 1,000-result cap [V]. Then fetch raw LICENSE and package.json to classify.
- **OpenUPM**: `package.openupm.com/-/v1/search?text=urdf&size=5` → `com.unity.robotics.urdf-importer` 0.5.2-preview, total 1 [V]; packuments at `/{name}` [M].
- **Raw URDF/meshes** via raw.githubusercontent.com: xacro must be expanded with ROS `xacro`; TurtleBot3 URDFs need mesh-path edits [M].

**7.2 Semi-programmatic sources:**
- **Unity Asset Store**: no public REST API. `/3d/characters/robots?price=0-0` returned a free-only listing, but `/search?q=robot&price=0-0&orderBy=1` ignored the filter [V, one probe each]. URL parameters are unstable, so use browser automation and record the final URL and page hash.
- Editor Quick Search store provider tokens: `store:`, `free:true`, `min_price`, `max_price`, `publisher:`, `version` [V docs]. Scripting those queries through the Search API is [I, M]. Store assets inherit the EULA limits.
- **Kenney**: zips at stable slugs; a hashed CC0 mirror is legitimate.
- **Mixamo**: web UI behind an Adobe login, no API, excluded.
- **Unity Learn / Hub templates**: manual; read the LICENSE inside.

**7.3 Proposed `AssetRecord` contract [I]**, alongside `SearchResult`. Fields:
- `asset_id`
- `source{kind: polyhaven|sketchfab|github|openupm|kenney|assetstore|manual, url, api_request_url, retrieved_at}`
- `archive_sha256`, `files[{path, sha256, bytes}]`
- `licence{spdx_id, url, text_sha256, attribution_required, redistribution: source_ok|embedded_only|forbidden, ai_input_restriction, notes}`
- `author_or_publisher`, `polycount`, `texture_max_px`, `dimensions_m`
- `import{scale_factor, up_axis_fix, material_conversion: urp_lit|rp_converter|manual, importer: builtin_fbx|gltfast|urdf_importer@version}`
- `unity_guids`, `catalogue_sha256`

**Admission gates** before an asset becomes an `owned_asset_id`:
- `redistribution != forbidden` for bundle inclusion.
- `ai_input_restriction == false` for critic-visible scenes.
- `polycount <= cap` and `texture_max_px <= 2048`.
- Licence text hash recorded; attribution entry generated when required.
- Assets are data (meshes, textures, URDF), never scripts. Importers are pinned packages, never downloaded at run time.

**7.4 Tooling to pin in the template:**
- **URDF-Importer** `com.unity.robotics.urdf-importer` v0.5.2 (Apache-2.0; badge "2020.2+"; last push 2023-10; install from git `?path=/com.unity.robotics.urdf-importer#v0.5.2` or OpenUPM) [V]. **Unity 6 compile status [U]**: the Hub now points to Simulation Pro and archives the old packages, so **a worker probe is the first Stage 3 task**. Historical issue: "Invalid AABB" from zero-mass links (fixed in 2020.3+).
- **glTFast** `com.unity.cloud.gltfast` 6.0.1 (URP, 2020.1+) [V]; needed only if glTF is preferred over FBX.
- **Render Pipeline Converter**: scriptable via `Converters.RunInBatchMode`; does not handle custom shaders [V].
- **AI Navigation** 2.0.16: bake offline and commit the NavMesh data [V].

## 8. Risks and mitigations (note §8)
1. **Licences.** EULA, Quaternius and Mixamo restrictions. Mitigation: Tier-1 only in evaluated scenes; UCL only inside the Unity bundle; recipes plus hashes for the rest.
2. **Deprecated or archived upstreams.** John Lemon, Robot Kyle, Unity robotics packages (moved to Industry-only Simulation Pro), AWS worlds. Mitigation: mirror Tier-1 assets with hashes.
3. **Unity 6 compatibility.** URDF-Importer 0.5.2, ROS-TCP-Connector 0.6/0.7, Robotics-Warehouse (Perception 0.9 preview + PostProcessing 3.0.3) and the Nav2 example (2020.3.11f1) have no Unity 6 statement. Mitigation: an S0-style gate, "URDF import + ArticulationBody wheel drive compiles and runs in 6000.3.25f1 URP". **Fallback**: a hand-written ArticulationBody/WheelCollider robot built from the URDF numbers.
4. **Size.** Terrain packs are 1.6–2.8 GB; Sketchfab models exceed 100k faces; Poly Haven defaults to 4K. Mitigation: polycount and texture caps, 1K/2K downloads, VRAM measured in the gate.
5. **Materials.** The RP Converter handles Standard materials but not custom shaders (AI2-THOR, some store packs); URDF materials are plain colours. Mitigation: re-author URP/Lit materials; avoid custom-shader projects.
6. **Scale and axes.** URDF is metres and Z-up; Poly Haven reports mm; Kenney is not metric; Mixamo is cm; Sketchfab is arbitrary. Mitigation: per-asset `scale_factor`, plus a catalogue test on bounding boxes (door ≈ 2.0 m, chair seat ≈ 0.45 m, TurtleBot3 waffle ≈ 0.28 m wide).
7. **Determinism.** Physics drivers are deterministic at a fixed 0.02 s timestep on one machine, but not guaranteed across GPUs or drivers; NavMesh must be baked offline. Mitigation: keep the 3-seed replay and the `hardware_profile` record; **treat physics results as single-worker evidence**.
8. **Conversion effort.** SDF to Unity layout conversion; xacro needs ROS. Mitigation: use plain `.urdf` where shipped (H1/G1); pre-expand TurtleBot3 xacro once and commit it with a hash.
9. **Boston Dynamics mesh rights** are unclear. Exclude.

## 9. Open questions (note §9)
- Does URDF-Importer 0.5.2 compile and import TurtleBot3, Husky and H1 in 6000.3.25f1 URP on the worker? This blocks the ArticulationBody path.
- Does the Robotics-Warehouse base package import without Perception 0.9, or should only its prefabs be salvaged?
- What are the exact current download formats of the Kenney Furniture Kit?
- Is VLM critique of renders "use as inputs for AI/ML model programs" under EULA 2.2.1.1(g)? A legal opinion is needed before any EULA asset appears in an evaluated scene.
- Are the John Lemon / Haunted House assets available under UCL through the new course?
- Do the ML-Agents R23 Walker scenes open in Unity 6, and does the ONNX policy run under Sentis/Inference Engine?
- Do the Clearpath and Unitree repo-level BSD-3 licences cover the meshes, or only the code? Mesh-specific notices were not verified.

## 10. Sources (note §10)
- Stage 2 record: BRIEF.md, `scenelab_plan.md` (§0, §2.1–2.2, §5 T03–T05, §6), `docs/limitations.md`, `scenelab_review.md` U2, evidence summary.
- Web: all pages fetched 2026-10-15; the full URL list is in note §10.
- UniGen abstract (arXiv 2509.26161): four agents (Planning, Generation, Automation, Debugging), three game prototypes, no named Unity assets.
