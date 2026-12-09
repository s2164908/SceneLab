# Assets, robots and environments for two new SceneLab benchmark families

Research note for the Stage 3 plan. Written 2026-10-15. Covers (A) an indoor room with a wheeled and/or humanoid robot and (B) an outdoor environment with a wheeled or humanoid robot, under the Stage 2 worker constraints (Unity 6.3 LTS `6000.3.25f1`, URP 17.3.0, Unity Personal, RTX 3060 Laptop 6 GB, 16 GB RAM, one worker). Everything marked **[verified]** was fetched from the named URL on 2026-10-15; **[moderate]** means a page confirmed part of a claim or the claim rests on well-known behaviour I could not re-fetch; **[unverified]** means it needs a probe on the worker; **[inference]** is my own reasoning, not a source statement.

Sections: 1 constraints inherited from Stage 2 · 2 licence landscape (the decisive filter) · 3 Family A candidates · 4 Family B candidates · 5 robot options and how motion is driven · 6 two recommended minimal bundles · 7 the asset-search agent (sources, endpoints, provenance) · 8 risks · 9 open questions · 10 sources.

---

## 1. What Stage 2 already fixes, and what it implies for assets

From `scenelab_plan.md` §2.1 and `docs/limitations.md` (source files in the brief):

- `SceneSpec` is a closed, typed contract: `EnvironmentSpec.preset="maintenance_yard_v1"` and `owned_asset_ids: list[str] from a fixed catalogue`; `RobotSpec.prefab_id="inspection_robot_v1"`, `controller="waypoint_v1"`; `PipeSpec` admits "no arbitrary paths/meshes". The plan's Global Constraints list "arbitrary third-party assets" as outside the six-week MVP, and T03 required the builder to "avoid nondeterministic asset downloads".
- The hard gates are "the family's, not the prompt's": `evaluate_hard_gates` is frozen for the pipe family, so new families need new gate sets recomputed from bytes (telemetry CSV, hierarchy JSON, masks).
- Motion is kinematic: "there is no wheel-ground physics, no slip, no sensing and no control loop"; contact is detected with capsule envelopes. The brief's Stage 3 question (collisions and shadows under motion in more complex setups) therefore needs a different motion driver, not only different scenery.
- Evidence budget per job: nine 1280×720 frame triplets, 1,501 telemetry rows over 30 s, 180 s job timeout (165 s policy), 512 MiB upload cap, template `template_sha256` pinned and byte-stable under copy; the S0 smoke measured ≈0.9 GB VRAM and 2.8–4.2 GB peak RSS for the pipe scene.
- The `SearchQuery/SearchResult` contract already records `url, retrieved_at, content_sha256, publisher, citation_id` and states "search accepts no executable downloaded assets". `human_review_checklist.md` U2 says "Any new third-party asset requires its owner's permission and licence record; none is required by the planned MVP."

**Implications [inference].** (1) Assets must be imported into the owned URP template at catalogue-build time, hashed, and referenced by `owned_asset_ids`; nothing is downloaded during a run. (2) Each family needs a frozen catalogue of a few dozen prefabs, not an open-ended asset store. (3) The licence must allow us to put the asset bytes into the research bundle that `export-bundle` produces and a reviewer replays; otherwise the bundle can only carry a download recipe plus hashes. (4) Because model critics look at renders of the assets, licences that restrict use "as inputs for AI/ML model programs" matter even for free assets (see §2). (5) Disk and VRAM budgets favour low-poly kits and 1K–2K textures.

---

## 2. Licence landscape: what can go into a research bundle

| Licence family | Where it shows up | Source form redistribution in a research bundle | Attribution | AI/ML clause | Status |
|---|---|---|---|---|---|
| CC0 1.0 | Kenney kits; Poly Haven models/textures/HDRIs; Sketchfab models filtered `license=cc0` | Yes | None (Kenney: "not mandatory"; Poly Haven: "never require attribution") | None | **[verified]** kenney.nl pages, Poly-Haven/Public-API README, api.sketchfab.com result |
| MIT-0 (MIT No Attribution) | AWS RoboMaker Small Warehouse / Small House worlds (Gazebo SDF + meshes) | Yes | None (notice clause absent) | None | **[verified]** raw LICENSE files on `ros1` branches; repos archived 2025-09-10, "do not use in production" |
| Apache-2.0 | TurtleBot3 (ROBOTIS), Unity-Robotics-Hub, URDF-Importer, ROS-TCP-Connector, Robotics-Warehouse, Nav2-SLAM example, Object-Pose-Estimation, ML-Agents, AI2-THOR, ProcTHOR / ProcTHOR-10K, ROBOTIS-OP3-Common | Yes, with LICENSE + NOTICE | Keep notices | None | **[verified]** repo pages |
| BSD-3-Clause | Clearpath `husky`, `jackal`; Unitree `unitree_ros` (Go1/Go2/H1/G1 and more) | Yes, with licence text | Keep notices | None | **[verified]** repo pages |
| Unity Companion License v1.4 (UCL) | Starter Assets ThirdPerson/FirstPerson ("Asset is under Unity Companion License" on the listing); John Lemon complete project (now deprecated) | Yes, "in connection with the authoring and/or distribution of applications ... under a valid Unity ... Engine License"; Unity owns derivative works of the Work | Keep licence text | None in the UCL text | **[verified]** unity.com/legal/licenses/unity-companion-license (v1.4, 10.29.2024) |
| Standard Unity Asset Store EULA | Every Asset Store package not marked UCL, including free Unity Technologies packs (Terrain Sample Asset Pack and URP Terrain Demo are "Extension Asset" under this EULA) | **No.** Distribution only "as incorporated and embedded in that Licensed Product" (EULA 2.2.1(b)); Licensed Product must have "purpose, features, and functions beyond the display ... of Assets" | n/a | **Yes:** 2.2.1.1(g) forbids using Assets "for data sets, in the creation process, or as inputs for artificial intelligence or machine learning model programs, whether for commercial or non-commercial purposes" without consent | **[verified]** unity.com/legal/as-terms |
| Quaternius Asset License v1.0 | All quaternius.com packs (Modular Streets, Furniture, Animated Robot Pack, Universal Base Characters ...) | **No** standalone redistribution ("may not extract, repackage, sublicense, sell, or otherwise redistribute the Assets"), but free use in commercial/educational projects, no attribution | None | Not mentioned | **[verified]** quaternius.com/license.html. Note: Quaternius is often described as CC0 online; the current licence page says otherwise |
| Mixamo (Adobe) | Mixamo characters and animations, free with an Adobe account | **No** raw character/animation files ("the only thing you can't do is distribute the raw character and animation files"); embedded in a game/video is fine; team members may share | Not required | FAQ copy: "The only research application Mixamo content can't be used in is training machine-learning models" | **[moderate]** the live helpx FAQ returned 403; wording is from a 2022 Adobe Community copy of the FAQ, and a 2026 third-party guide says the service is online but unmaintained |
| Research-only | HM3D / Matterport ("free for academic, non-commercial research"), Habitat assets | Not for a public bundle; not Unity formats anyway | n/a | n/a | **[verified]** aihabitat.org/datasets/hm3d |
| Sketchfab CC family | Individual models carry CC0/BY/BY-SA/BY-NC/... ; Objaverse metadata records each object's CC licence; dataset-as-a-whole ODC-By 1.0 | Per model; BY needs attribution file; NC variants exclude commercial reuse | Per model | None | **[verified]** HF `allenai/objaverse` page; api.sketchfab.com returns `license` label per result |

**Policy I recommend for Stage 3 [inference].** Tier 1 (CC0, MIT-0, Apache-2.0, BSD-3) is the default for anything a critic can see; it can be committed to the repository and the bundle. Tier 2 (UCL) may be shipped inside the Unity project bundle with the licence text, which fits `export-bundle`. Tier 3 (Asset Store EULA, Quaternius, Mixamo) is excluded from critic-visible content and from the bundle; if used at all (for example the Terrain Sample Asset Pack as a visual reference), the bundle carries a download recipe and hashes, and the AI/ML clause is noted as the reason the pack is not in the evaluated scenes. The Asset Store EULA clause is written around "training" but explicitly extends to "inputs for ... model programs", so treating VLM critique of renders as covered is the conservative reading; a lawyer's view could relax it.

---

## 3. Family A: indoor room with a wheeled and/or humanoid robot

Candidate scenery and props. Size figures are download sizes stated on the source page unless noted.

| Asset | Source | Licence | Format | Approx size / poly | Import notes | URP / Unity 6 confidence |
|---|---|---|---|---|---|---|
| Kenney **Furniture Kit** | https://kenney.nl/assets/furniture-kit | CC0 **[verified]** | OBJ + PNG (OpenGameArt mirror lists OBJ + Unity package); current kenney.nl kits generally ship OBJ/FBX/glTF (City Kits list OBJ, FBX, DAE, STL, glTF) **[moderate]** | 120 objects (mirror), 140 files (kenney.nl); mirror zip 5.6 MB; low-poly, flat-shaded | Import FBX/OBJ; assign one URP/Lit material per palette texture; stylised scale (check a chair ≈ 0.45 m seat height and set import scale) | High: untextured low-poly meshes convert trivially; built-in Standard materials need the RP Converter or a fresh URP/Lit |
| Poly Haven **models** (furniture 85, seating 34, table 27, shelves 16, office 12, appliances 22, lighting 29 ...) | https://api.polyhaven.com/assets?type=models&category=furniture ; files at https://api.polyhaven.com/files/{id} | CC0 **[verified]**; API ToS asks for "Powered by Poly Haven" credit when building on the API | blend, gltf, fbx, usd, per resolution (1K–8K textures) | Example `ArmChair_01`: `polycount` 5,626, 4K textures, `dimensions` 848×766×1065 (mm) **[verified]** | Download the FBX at 1K or 2K to keep VRAM down; dimensions field is in mm, so check FBX unit scale after import; PBR maps map onto URP/Lit (base, normal, mask) | High for geometry; material hookup is manual or scripted |
| **AWS RoboMaker Small House World** | https://github.com/aws-robotics/aws-robomaker-small-house-world (branch `ros1`) | MIT-0 **[verified]** | Gazebo SDF world + DAE/OBJ meshes **[moderate]**; repo archived, read-only | Not stated | SDF has no Unity importer; meshes import as DAE/OBJ and the SDF pose list can be converted by a short script to a Unity layout; expect Built-in-style materials | Medium: mesh import is routine, world layout conversion is engineering work |
| **AWS Small Warehouse World** | https://github.com/aws-robotics/aws-robomaker-small-warehouse-world | MIT-0 **[verified]** | Gazebo SDF + meshes | Not stated | As above; useful shelving/pallet props for a warehouse variant | Medium |
| Unity **Robotics Warehouse** (procedural warehouse, URP and HDRP projects) | https://github.com/Unity-Technologies/Robotics-Warehouse | Apache-2.0 **[verified]** | Unity project/packages; `WarehouseManager` with floor size (default 50 m × 50 m), shelf rows/columns, floor-box and shelf-box randomizers, `SunAngleRandomizer` **[verified]** | Not stated | Minimum editor 2020.3; depends on `com.unity.perception 0.9.0-preview.2` and `com.unity.postprocessing 3.0.3` **[verified]**; Perception has no Unity 6 statement I could find | **Low–medium**: Unity 6 import of a Perception 0.9 preview dependency is unverified; the shelf/box prefabs and materials are reusable even if the randomizers are dropped |
| **AI2-THOR / iTHOR** Unity project (kitchens, living rooms, bedrooms, bathrooms) | https://github.com/allenai/ai2thor (`unity/`) | Apache-2.0 **[verified]**; README asks for citation; third-party asset provenance inside the project **[unverified]** | Full Unity project, `m_EditorVersion 2020.3.25f1` **[verified]** | Multi-GB project (not stated) | Built-in RP, 2020.3 → Unity 6 URP migration is a large job; many custom shaders | Low for direct reuse; useful as a layout reference and as a source of room templates (ProcTHOR-10K houses are JSONL, Apache-2.0 **[verified]**) |
| **John Lemon's Haunted Jaunt** complete project (house interior, humanoid character, ghosts, gargoyles) | Asset Store slug 143846 | UCL (earlier listing) | Unity package | — | **Deprecated on the Asset Store and the Unity Learn project page is gone** ("no longer available") **[verified]**; existing owners keep access. Successor course "3D Stealth Game: Haunted House" targets Unity 6.3 and builds from an empty scene; its asset download location and licence are not stated on the course page **[verified]** | Only if someone on the team already owns it; otherwise drop |
| Unity **Starter Assets – ThirdPerson** (test environment + humanoid armature) | https://assetstore.unity.com/packages/essentials/starter-assets-thirdperson-...-196526 | UCL ("Non standard EULA" on the listing; "Asset is under Unity Companion License") **[verified]** | Unity package, 76.7 MB; v2.0.1 (2026-09-17) | — | URP marked compatible for 6000.3.0f1 **[verified]**; needs Input System and Cinemachine; the test environment is a greybox, useful as a neutral room shell | High |
| Unity "Universal 3D Sample" (Terminal/Garden/Oasis/Cockpit) | Unity Hub template | Licence not published on the demo page; FPS Sample precedent was UCL **[unverified]** | Hub template | Large (not stated) | Heavy scenes for a 6 GB GPU; check the LICENSE file inside the template | Low priority |

Also considered and set aside: Habitat/Matterport (research-only, not Unity); Synty POLYGON City/Town packs (paid, US$10–20 on sale; Asset Store EULA, so the AI/ML clause applies) **[verified price snapshot]**; Quaternius Ultimate House Interior / Furniture packs (free, good quality, but no redistribution and the licence is not CC0) **[verified]**.

---

## 4. Family B: outdoor environment with a wheeled or humanoid robot

| Asset | Source | Licence | Format | Approx size / poly | Import notes | URP / Unity 6 confidence |
|---|---|---|---|---|---|---|
| Kenney **City Kit (Roads)** + **(Suburban)** + **(Commercial)** + **(Industrial)** | https://kenney.nl/assets/city-kit-roads and siblings | CC0 **[verified]** | OBJ, FBX, DAE, STL, glTF (itch listings) **[moderate]** | Roads: 90 files / 65+ models; Suburban zip ≈1.9 MB (itch) | Tile-based (road tiles snap on a grid); buildings, signs, traffic lights, dumpster | High |
| Kenney **Nature Kit** / **Car Kit** | https://kenney.nl/assets | CC0 | OBJ/FBX/glTF **[moderate]** | small | Trees, rocks, fences; low-poly vehicles as moving obstacles | High |
| Poly Haven **nature (110), rocks (37), ground cover (32), trees (20)** models and **ground textures** | https://api.polyhaven.com/assets?type=models&category=nature ; textures `type=textures` | CC0 **[verified]** | fbx/gltf; textures as PNG/EXR per resolution | Per asset; typical 5–50k tris | Use 1K/2K; Terrain layers from Poly Haven ground textures | High |
| Unity **Terrain** (built-in) + **Terrain Tools 5.2.1** package | https://docs.unity3d.com/Packages/com.unity.terrain-tools@5.2/manual/index.html | Unity engine | Package Manager | — | 2021.2+ recommended; Toolbox creates terrain from presets/heightmaps **[verified]**; heightmap can be a deterministic function of the seed | High |
| **Terrain Sample Asset Pack** (Unity Technologies) | Asset Store 145808 | **Standard Asset Store EULA, "Extension Asset"** (2-seat rule) **[verified]** | Unity package, **1.6 GB**, v2.1.0 (2026-09-17); URP compatible for 6000.3.0f1 | — | Too large for the bundle and the EULA blocks redistribution and critic use | Reference only |
| **Unity URP Terrain – Terrain Sample Project** | Asset Store 213197 | Standard Asset Store EULA, Extension Asset **[verified]** | **2.8 GB**, v1.1.0 (2026-09-14); URP compatible for 6000.3.0f1 | — | Same issues; also VRAM risk on 6 GB | Reference only |
| **AWS Small Warehouse / Racetrack / Hospital worlds** | aws-robotics GitHub (archived) | MIT-0 (warehouse, house verified; others **[moderate]**) | SDF + meshes | — | Outdoor-ish yard around the warehouse is minimal | Medium |
| Quaternius **Modular Streets**, **Downtown City MegaKit** | https://quaternius.com | Quaternius Asset License (no redistribution) **[verified]** | FBX/OBJ/glTF/Blend | — | Fine for internal visuals, excluded from bundle | Not for bundle |
| Synty POLYGON City Pack | Asset Store 95214 | Asset Store EULA; US$20 list / US$10 sale snapshot **[verified]** | Unity package, 331 assets | — | Paid, EULA AI clause | Not for bundle |

---

## 5. Robot options and how motion would be driven

### 5.1 Wheeled

| Robot | Source and licence | Format and meshes | Key numbers | Preferred Unity driver | Evidence it enables |
|---|---|---|---|---|---|
| **TurtleBot3** (burger / waffle / waffle_pi) | https://github.com/ROBOTIS-GIT/turtlebot3 (`turtlebot3_description`), Apache-2.0 **[verified]** | URDF/xacro; meshes `.stl` (`bases/`, `sensors/`, `wheels/`) **[verified]** | Unity's Nav2 example drives it as a two-wheel differential drive with `wheelRadius 0.033 m`, `trackWidth 0.288 m`, `maxLinearSpeed 2 m/s`, `maxRotationalSpeed 1 rad/s`, `xDrive forceLimit 10`, `damping 10` (`AGVController.cs`) **[verified]** | ArticulationBody wheels via URDF-Importer, `xDrive.targetVelocity` (deg/s); or a kinematic NavMeshAgent for path-following baselines | Wheel slip (compare wheel angular velocity × radius with chassis velocity), contact loss, collisions with furniture, reach time; small footprint suits indoor rooms |
| **Clearpath Husky** | https://github.com/husky/husky (`husky_description`), BSD-3 **[verified]** | URDF/xacro; meshes `.dae` (visual) + `.stl` (collision) **[verified]** | 4-wheel skid-steer, ≈0.99 × 0.67 m, wheel radius ≈0.165 m **[moderate, from memory]** | ArticulationBody (URDF) or Rigidbody + 4 `WheelCollider` for suspension/friction-curve physics | Slip and skid on turns (skid-steer slips by design), suspension travel, tip-over on slopes, `WheelHit.forwardSlip/sidewaysSlip` **[verified fields]** |
| **Clearpath Jackal** | https://github.com/jackal/jackal (`jackal_description`), BSD-3 **[verified]** | URDF/xacro + meshes **[moderate]** | ≈0.51 × 0.43 × 0.25 m, wheel radius ≈0.098 m **[moderate]** | As Husky; compact enough for indoor doors | Same as Husky; fits both families |
| **Unitree Go2 / Go1** (quadruped, 12 DOF) | https://github.com/unitreerobotics/unitree_ros, BSD-3 **[verified]** | URDF + `.dae` meshes (`base, hip, thigh, calf, foot`) **[verified]**; MJCF also present | 12 revolute joints | ArticulationBody; needs a gait controller (none shipped: "Gazebo simulation cannot do high-level control, namely walking") | Fall-over if a scripted gait is naive; good "legged vs wheeled" contrast but adds control effort |
| Unity **Simulation Pro** AMR prefab | Unity-Robotics-Hub course assets | Requires **Unity Industry** licence, Unity 6.3+, early access **[verified]** | — | — | Not usable on Unity Personal; excluded |

### 5.2 Humanoid

| Robot / character | Source and licence | Format | Key numbers | Preferred Unity driver | Evidence it enables |
|---|---|---|---|---|---|
| **Unity Starter Assets ThirdPerson armature** | Asset Store 196526, UCL **[verified]** | Unity package, Humanoid rig with custom animations ("fully rigged with custom animations that use a humanoid character rig") **[verified]** | CharacterController-based controller | NavMeshAgent → Animator ("animation follows agent", feeding `agent.velocity`) or Animator root motion with `updatePosition=false` ("agent follows animation") per Unity's mixing guidance **[verified]** | Foot sliding (stance-foot velocity ≠ 0), blocked movement at doors/stairs, step/slope limits, shadow-casting humanoid for the lighting checks; no fall-over (kinematic) |
| **Mixamo** characters + animations | mixamo.com (Adobe account) | FBX (cm units; set import scale/Convert Units) | ≈10–20k tris typical **[moderate]** | Animator root motion / NavMeshAgent as above | Same as Starter Assets, more variety; **not redistributable, ML-training exclusion** → keep out of the bundle and critic-visible scenes unless cleared |
| **Unitree H1** (19 joints: 5/leg, 1 torso, 4/arm) | `unitree_ros/robots/h1_description`, BSD-3; meshes `.STL` + `.dae` **[verified]** | URDF (`h1.urdf`, `h1_with_hand.urdf`) + MJCF | 19 DOF | ArticulationBody via URDF-Importer; PD drives hold a pose; walking needs a policy | **Fall-over** under physics is cheap to measure (pelvis height, torso tilt) and is the natural "physics agent" test; joint-limit violations; self-collision |
| **Unitree G1** (23-DOF and 29-DOF variants, with/without hands) | `unitree_ros/robots/g1_description`, BSD-3 **[verified]** | URDF + MJCF; `.STL` meshes | 23/29 DOF | As H1; ≈1.3 m tall suits indoor rooms | Same as H1 |
| **ROBOTIS OP3** (small humanoid) | https://github.com/ROBOTIS-GIT/ROBOTIS-OP3-Common (`op3_description`), Apache-2.0 **[verified]** | URDF + meshes **[moderate]** | ≈0.5 m, 20 DOF **[moderate]** | ArticulationBody | Table-top scale; less relevant |
| **ML-Agents Walker** (physics ragdoll humanoid) | https://github.com/Unity-Technologies/ml-agents, Apache-2.0; Release 23 (2025-08-28), package verified for 2020.1+ **[verified]** | Unity example project | 26 DOF, 39 continuous actions, 243 observations **[verified]** | Joint-drive ragdoll; balanced only with the trained policy (pre-trained ONNX ships with examples **[moderate]**) | Physical falling, foot contact, pushes from moving obstacles; a Unity-native alternative to URDF humanoids |
| **Boston Dynamics Spot / Atlas** | `rai-opensource/spot_description` ships xacro + MIT (RAI) / BSD-3 (Clearpath) licence files **[verified]**; mesh ownership by Boston Dynamics **[unverified]**; Atlas: no public model | — | — | — | Avoid: unclear mesh rights |
| **Robot Kyle** (Unity Technologies) | Asset Store 4696 "Robot Kyle | URP" | **Deprecated** ("no longer available for purchase ... no longer be supported") **[verified]** | — | — | Only for existing owners; prefer Starter Assets |

### 5.3 How each Unity motion driver works and what it can and cannot witness

- **NavMeshAgent** (AI Navigation 2.0.16): the navigation system simulates the agent on the baked NavMesh and moves the transform; it is not driven by physics forces. Unity's guidance: add a Collider and an `Is Kinematic` Rigidbody only if the agent must push or trigger physics; a non-kinematic Rigidbody plus an agent is "a race condition ... undefined behavior"; root motion and the agent must not both move the transform ("Information should always flow in one direction") **[verified]**. Evidence: path feasibility, clearance along the path, reach time, kinematic overlap with furniture (via trigger volumes). Cannot witness slip or falls.
- **CharacterController** (Starter Assets): kinematic capsule with built-in collision resolution, step offset and slope limit. Evidence: blocked movement, sliding on slopes, door clearance. No wheel or balance physics.
- **Rigidbody + WheelCollider**: spring–damper suspension (defaults 35,000 N/m, 4,500 N·s/m, 0.3 m travel) and forward/sideways friction curves (extremum slip 0.4, asymptote 0.8, stiffness multiplier) **[verified]**; `WheelCollider.GetGroundHit` returns `WheelHit.forwardSlip` ("acceleration slip is negative, braking slip is positive") and `sidewaysSlip` **[verified]**. Evidence: wheel slip, loss of contact, tip-over on ramps, chassis collisions through `OnCollisionEnter`.
- **ArticulationBody** (URDF-Importer target): reduced-coordinate chains with Fixed/Prismatic/Revolute/Spherical joints and implicit-spring drives `stiffness × (target − pos) + damping × (targetVel − vel)`; "setting stiffness to zero produces a velocity-seeking drive" (that is how the Nav2 example turns wheels) **[verified]**. Evidence: joint positions/velocities/limits per step, wheel slip, fall-over of humanoids, self-collision; URDF import also supplies inertia from the robot description.
- **Animator root motion**: the Root Transform is the Body Transform projected onto the Y plane and its per-frame delta moves the GameObject; "Bake Into Pose" options control which components become root motion **[verified]**. Evidence: foot sliding (stance foot horizontal velocity), penetration into floors/stairs, mismatched reach when the NavMesh path and the clip disagree.

**Ablation value [inference].** The pipe family's "motion repair means moving a waypoint" limit is exactly what Stage 3 should lift. A kinematic driver (NavMeshAgent/CharacterController) gives deterministic, cheap baselines; a physics driver (WheelCollider or ArticulationBody) is what makes "check whether there are collisions when they are in motion" a non-trivial, evidence-bearing test. Both drivers can share the same telemetry schema (`robot_x,y,z,v`, clearance, penetration, contact count) with added columns (`wheel_slip`, `tilt_deg`, `fallen`, `foot_slide_m`).

---

## 6. Two recommended minimal asset bundles

Design goals [inference]: deterministic (no runtime downloads, fixed seeds, pre-baked NavMesh and lightmaps or realtime-only lighting), small (bundle well under the 512 MiB per-job cap and a few hundred MB on disk), Tier-1 licences only for critic-visible content, URP-native materials, documented scale.

### 6.1 Indoor bundle "apartment_v1" (Family A)

| Component | Choice | Why |
|---|---|---|
| Shell (walls, floors, doors) | Owned primitive builder (extend `SceneBuilder`): a 2–3 room flat on a 1 m grid from a typed `RoomSpec` (room list, door openings, ceiling height) | Keeps geometry deterministic and spec-controlled like `PipeSpec`; doors give collision/clearance tests |
| Furniture | Kenney Furniture Kit (CC0) for ~20 props: bed, sofa, table, chairs, bookcase, kitchen units; 2–4 Poly Haven furniture FBX at 1K (CC0) as high-detail shadow casters | Two visual styles test whether critics are fooled by style; total < 50 MB |
| Lighting | URP directional "sun" through a window opening + 2–3 point/spot lights with shadows on; fixed exposure as in Stage 2 | Supports the brief's shadow-plausibility checks when the robot moves |
| Wheeled robot | TurtleBot3 waffle URDF (Apache-2.0) via URDF-Importer → ArticulationBody wheels; alternative Jackal (BSD-3) | Small, well-documented drive parameters; fits doors |
| Humanoid | Starter Assets armature (UCL) with NavMeshAgent + Animator | Redistributable inside a Unity bundle; Humanoid rig |
| Navigation | NavMesh baked offline into the template for the kinematic variants; waypoint lists in the spec for both | Determinism |
| Capture | Three cameras (room overview, doorway, chase) × t0/10/20 as in Stage 2 | Reuses evidence contract |
| Estimated footprint | < 150 MB on disk, < 1.5 GB VRAM **[inference]** | Fits RTX 3060 6 GB with headroom |

### 6.2 Outdoor bundle "street_yard_v1" (Family B)

| Component | Choice | Why |
|---|---|---|
| Ground | Unity Terrain 100 × 100 m with a seed-derived heightmap (small ramps and a curb), 3 Poly Haven ground textures at 1K as terrain layers | Slopes and curbs make slip/tip-over measurable |
| Street | Kenney City Kit Roads + Suburban tiles (CC0): one straight road, a junction, 4–6 buildings, signs | Tile grid is easy for a placement agent to reason about |
| Vegetation/props | Kenney Nature Kit trees and rocks; Kenney Car Kit cars as static or scripted moving obstacles | Shadows and occlusion for the vision checks |
| Lighting | Directional sun with configurable elevation/azimuth (a `SunAngle` field like the Robotics Warehouse randomizer), realtime shadows, fixed exposure | Shadow direction vs sun position is a checkable fact |
| Wheeled robot | Husky URDF (BSD-3) as Rigidbody + WheelCollider variant and as ArticulationBody variant | Skid-steer slip on turns; suspension on curbs |
| Humanoid | Unitree H1 or G1 URDF (BSD-3) held by PD drives for balance tests; Starter Assets armature for kinematic walking | Physics fall-over vs kinematic walking contrast |
| Estimated footprint | < 200 MB on disk, < 2 GB VRAM **[inference]** | Avoids the 1.6–2.8 GB Unity terrain demo packs |

Both bundles should ship: `catalogue.json` (asset id → source URL, SHA-256 of the downloaded archive and of each imported file, licence SPDX id, licence text hash, author, retrieval date, import scale/axis, polycount, texture resolution), `LICENSES/` with verbatim texts (Apache NOTICE, BSD, UCL), and `ATTRIBUTION.md` (optional courtesy credits for Kenney and Poly Haven; "Powered by Poly Haven" if the API is used by the tooling).

---

## 7. How an asset-search agent could search these sources

### 7.1 Programmatic sources (REST, verified on 2026-10-15)

| Source | Endpoint and example | Auth | Filters available | Notes |
|---|---|---|---|---|
| **Poly Haven** | `GET https://api.polyhaven.com/assets?type=models&category=furniture` → dict of asset id → `{name, categories, tags, polycount, dimensions, max_resolution, authors, date_published, download_count}`; `GET /info/{id}`; `GET /files/{id}` (download tree per format/resolution); `GET /categories/models` (furniture 85, props 176, nature 110, industrial 97 ...); `GET /search?q=` (ranked) **[verified]** | None | type, category, attributes | All CC0; API ToS requires a "Powered by Poly Haven" credit |
| **Sketchfab Data API v3** | `GET https://api.sketchfab.com/v3/search?type=models&q=office%20chair&downloadable=true&license=cc0&count=3` → `results[].{name, uid, license{label}, faceCount, vertexCount, isDownloadable, archives{glb,gltf,usdz,source}}` **[verified, no auth needed for search]** | Search: none; **download requires an authenticated Sketchfab user (OAuth2)**; FBX/OBJ source not provided, only glTF/GLB/USDZ **[verified]** | `license` slug (cc0 verified; by, by-sa, by-nd, by-nc... **[moderate]**), `downloadable`, face-count filters **[moderate]** | Example result "Side Chair" had 100,142 faces: polycount screening is mandatory |
| **GitHub Search API** | `GET /search/repositories?q=urdf+unity+language:C%23&sort=stars`; `GET /search/code` | Unauthenticated 10 req/min; authenticated 30 req/min (code search 10, auth required); 1,000-result cap **[verified]** | qualifiers (`language:`, `repo:`, `in:readme`, `topic:` ...) | Then fetch `LICENSE` and `package.json` raw to classify |
| **OpenUPM registry** | `GET https://package.openupm.com/-/v1/search?text=urdf&size=5` → `{objects:[{package:{name:"com.unity.robotics.urdf-importer", version:"0.5.2-preview", description}}], total:1}` **[verified]**; packuments at `https://package.openupm.com/{name}` **[moderate, npm standard]** | None | npm search text | Gives install coordinates for scoped registries |
| **Raw robot descriptions** | `https://raw.githubusercontent.com/<org>/<repo>/<branch>/<pkg>/urdf/*.urdf` and `meshes/*` for TurtleBot3, Husky, Jackal, Unitree | None | — | Xacro must be expanded with `xacro` (ROS tool) before import; TurtleBot3 URDFs need mesh path edits before Unity import (reported by community guides) **[moderate]** |

### 7.2 Semi-programmatic sources

- **Unity Asset Store website**: no public REST API. The site is JavaScript-rendered, but a fetch of `https://assetstore.unity.com/3d/characters/robots?price=0-0` returned a free-only listing of titles/publishers/prices, while `/search?q=robot&price=0-0&orderBy=1` returned mixed prices with no filter applied **[verified probes, one each]**. Treat URL parameters as unstable; drive it with a browser-automation tool and record the final URL and page hash. Inside the Editor, the Quick Search store provider documents tokens `store: free:true`, `min_price`, `max_price`, `publisher:`, `version` **[verified docs]**, and the Search API can issue such queries from an Editor script **[inference, moderate]**. Any asset found there inherits the EULA constraints of §2.
- **Kenney**: website and zip downloads only; stable slugs (`/assets/<kit-slug>`); CC0 so a cached mirror with hashes is legitimate.
- **Mixamo**: web UI only (Adobe login); no API; excluded from the automated path.
- **Unity Learn / Hub templates**: manual; licence must be read from the LICENSE inside the template.

### 7.3 Provenance and licence recording [inference, building on the existing `SearchResult` contract]

Add an `AssetRecord` contract next to `SearchResult`:

```
asset_id, source: {kind: polyhaven|sketchfab|github|openupm|kenney|assetstore|manual, url, api_request_url|null, retrieved_at},
archive_sha256, files: [{path, sha256, bytes}], licence: {spdx_id, url, text_sha256, attribution_required, redistribution: source_ok|embedded_only|forbidden, ai_input_restriction: bool, notes},
author_or_publisher, polycount, texture_max_px, dimensions_m, import: {scale_factor, up_axis_fix, material_conversion: urp_lit|rp_converter|manual, importer: builtin_fbx|gltfast|urdf_importer@version},
unity_guids: [...], catalogue_sha256
```

Policy gates the planner must pass before an asset becomes an `owned_asset_id`: `redistribution != forbidden` for bundle inclusion; `ai_input_restriction == false` for critic-visible scenes; `polycount <= cap` and `texture_max_px <= 2048`; licence text hash recorded; attribution entry generated when `attribution_required`. This mirrors Stage 2's "search accepts no executable downloaded assets" rule: assets are data (meshes/textures/URDF), never scripts; the URDF-Importer and glTFast are pinned packages in the template, not downloaded at run time.

### 7.4 Import tooling to pin in the template

- **URDF-Importer** `com.unity.robotics.urdf-importer` v0.5.2 (Apache-2.0; badge "2020.2+"; last push 2023-10; installs from the git URL with `?path=/com.unity.robotics.urdf-importer#v0.5.2` or from OpenUPM) **[verified]**. Unity 6 compile status **[unverified]**: the Unity-Robotics-Hub README now points to Simulation Pro (Industry licence) and archives the old packages, so a worker probe is the first Stage 3 task. Known historical issue: "Invalid AABB" from zero-mass ArticulationBody links (fixed in 2020.3+).
- **glTFast** `com.unity.cloud.gltfast` 6.0.1 from the Unity registry by name; URP supported; 2020.1+ **[verified]**. Needed only if glTF is preferred over FBX for Kenney/Poly Haven/Sketchfab.
- **Render Pipeline Converter** (Window > Rendering > Render Pipeline Converter; scriptable via `Converters.RunInBatchMode`) for any Built-in materials; "doesn't support materials that use custom shaders" **[verified]**.
- **AI Navigation** 2.0.16 for NavMesh baking (bake offline, commit the NavMesh data) **[verified version]**.

---

## 8. Risks

1. **Licence restrictions on redistribution.** Asset Store EULA assets (including free Unity Technologies terrain packs) cannot be put in a research bundle in source form and carry an AI/ML "inputs" clause; Quaternius forbids standalone redistribution; Mixamo forbids raw-file redistribution and excludes ML training. Mitigation: Tier-1 only for evaluated scenes; UCL assets only inside the Unity project bundle; recipes + hashes for everything else.
2. **Deprecated or moving upstreams.** John Lemon (Asset Store and Learn page) and Robot Kyle are deprecated; Unity's robotics packages are archived in favour of Industry-only Simulation Pro; AWS worlds are archived. Mitigation: mirror Tier-1 assets with hashes at catalogue-build time; do not depend on live availability.
3. **Unity 6 compatibility of 2020-era robotics code.** URDF-Importer 0.5.2, ROS-TCP-Connector 0.6/0.7, Robotics-Warehouse (Perception 0.9 preview + PostProcessing 3.0.3) and the Nav2 example (2020.3.11f1) have no Unity 6 statement. Mitigation: S0-style gate "URDF import + ArticulationBody wheel drive compiles and runs in 6000.3.25f1 URP"; fall back to a hand-written ArticulationBody/WheelCollider robot built from the URDF numbers if the importer fails.
4. **Asset size vs 6 GB VRAM / 16 GB RAM / 512 MiB upload cap.** Terrain demo packs are 1.6–2.8 GB; Sketchfab CC0 models can exceed 100k faces; Poly Haven defaults to 4K textures. Mitigation: polycount and texture caps in the catalogue gate; 1K/2K downloads; measure VRAM in the gate as S0 did.
5. **Shader and material conversion.** Built-in Standard materials convert via the RP Converter; custom shaders (AI2-THOR, some Asset Store packs) do not; URDF materials come as plain colours. Mitigation: re-author URP/Lit materials from the texture sets; avoid projects with custom shaders.
6. **Scale and axis units.** URDF is metres, Z-up (importer has a mesh-orientation setting); Poly Haven reports dimensions in mm; Kenney kits are stylised and not metric; Mixamo FBX is in cm; Sketchfab scale is arbitrary. Mitigation: record `scale_factor` per asset; a catalogue test asserts bounding boxes against expected metric sizes (a door ≈ 2.0 m, a chair seat ≈ 0.45 m, TurtleBot3 waffle ≈ 0.28 m wide).
7. **Determinism.** Physics drivers (WheelCollider, ArticulationBody) are deterministic under a fixed 0.02 s timestep on one machine but not guaranteed across GPUs/drivers; NavMesh baking must be done offline. Mitigation: keep the three-seed replay and record `hardware_profile` as Stage 2 does; treat physics-driver results as single-worker evidence.
8. **Gazebo-to-Unity conversion effort** for AWS worlds (SDF layouts); and **URDF xacro expansion** needs ROS tooling. Mitigation: use plain `.urdf` files where provided (Unitree H1/G1 ship `.urdf`; TurtleBot3 ships xacro, so pre-expand once and commit the result with its hash).
9. **Mesh rights for Boston Dynamics models** are unclear even where wrapper repos carry MIT/BSD; exclude.

---

## 9. Open questions

- Does URDF-Importer 0.5.2 compile and import TurtleBot3/Husky/H1 in Unity 6000.3.25f1 URP on the worker? (Probe; blocks the ArticulationBody path.)
- Does the Robotics-Warehouse base package import without Perception 0.9 preview, or should only its shelf/box prefabs be salvaged?
- Exact current download formats of the Kenney Furniture Kit on kenney.nl (mirror shows OBJ + Unity package; newer kits list FBX/glTF).
- Is a VLM critic reading renders of Asset Store assets "use as inputs for AI/ML model programs" under EULA 2.2.1.1(g)? Legal opinion needed before any EULA asset appears in an evaluated scene.
- Are the John Lemon / Haunted House assets obtainable under UCL through the new "3D Stealth Game: Haunted House" course materials (not stated on the course page)?
- Do ML-Agents Release 23 example scenes (Walker) open in Unity 6, and does the shipped ONNX policy run under Sentis/Inference Engine for a balanced humanoid?
- Clearpath/Unitree mesh licence texts: confirm the repo LICENSE files cover the mesh assets, not just code (BSD-3 repo-level licences were verified; mesh-specific notices were not).

---

## 10. Sources consulted (2026-10-15)

Brief and Stage 2 record: `scratchpad/sources/BRIEF.md`, `scenelab_plan.md` (§0, §2.1–2.2, §5 T03–T05, §6), `scenelab_readme_limitations_status.txt` (README, `docs/limitations.md`), `scenelab_docs_status.md`, `scenelab_review.md` (U2), `scenelab_evidence_summary.json`.

Web: https://github.com/Unity-Technologies/Unity-Robotics-Hub and `/blob/main/ARCHIVE.md`; https://unity.com/blog/unity-simulation-pro-early-access (via search); https://github.com/Unity-Technologies/Robotics-Nav2-SLAM-Example (README, `Nav2SLAMExampleProject/Packages/manifest.json`, `Assets/Scripts/`, `AGVController.cs`); https://github.com/Unity-Technologies/Robotics-Warehouse (README, `Documentation/Usage.md`, `com.unity.robotics.warehouse.base/package.json`); https://github.com/Unity-Technologies/URDF-Importer; https://github.com/Unity-Technologies/ROS-TCP-Connector; https://github.com/Unity-Technologies/Robotics-Object-Pose-Estimation; https://github.com/Unity-Technologies/ml-agents and https://unity-technologies.github.io/ml-agents/Learning-Environment-Examples/; https://github.com/ROBOTIS-GIT/turtlebot3 (+ `turtlebot3_description/meshes/bases`); https://github.com/ROBOTIS-GIT/ROBOTIS-OP3 and ROBOTIS-OP3-Common; https://github.com/husky/husky (+ `husky_description/meshes`); https://github.com/jackal/jackal; https://github.com/unitreerobotics/unitree_ros (+ `go2_description/meshes`, `h1_description`, `h1_description/meshes`, `g1_description`); https://github.com/bdaiinstitute/spot_ros2 and https://raw.githubusercontent.com/rai-opensource/spot_description/main/LICENSE; https://github.com/aws-robotics/aws-robomaker-small-warehouse-world and -small-house-world (+ raw `ros1/LICENSE`); https://github.com/allenai/ai2thor (+ `unity/ProjectSettings/ProjectVersion.txt`), https://github.com/allenai/procthor, https://github.com/allenai/procthor-10k, https://huggingface.co/datasets/allenai/objaverse, https://objaverse.allenai.org/; https://aihabitat.org/datasets/hm3d/; https://github.com/Poly-Haven/Public-API (+ raw `swagger.yml`), https://api.polyhaven.com/categories/models, https://api.polyhaven.com/assets?type=models&category=furniture, https://api.polyhaven.com/info/ArmChair_01; https://api.sketchfab.com/v3/search?type=models&q=office%20chair&downloadable=true&license=cc0&count=3, https://sketchfab.com/developers/data-api/v3, https://sketchfab.com/developers/download-api; https://package.openupm.com/-/v1/search?text=urdf&size=5, https://openupm.com/docs/; https://docs.github.com/en/rest/search/search; https://kenney.nl/assets/furniture-kit, https://kenney.nl/assets/city-kit-roads, https://opengameart.org/content/furniture-kit, kenney-assets.itch.io listings (via search); https://quaternius.com/ and https://quaternius.com/license.html; https://unity.com/legal/as-terms; https://unity.com/legal/licenses/unity-companion-license; Asset Store listings 4696 (Robot Kyle | URP), 196526 (Starter Assets ThirdPerson), 145808 (Terrain Sample Asset Pack), 213197 (URP Terrain Demo), 143846 (John Lemon complete project), category probe `/3d/characters/robots?price=0-0` and `/search?q=robot&price=0-0&orderBy=1`; https://learn.unity.com/project/john-lemon-s-haunted-jaunt-3d-beginner and https://learn.unity.com/course/3d-stealth-game-haunted-house; https://unity.com/blog/games/say-hello-to-the-new-starter-asset-packages; Adobe Community copy of the Mixamo FAQ (community.adobe.com, m-p/13234775); Unity Manual 6000.3: `class-ArticulationBody`, `class-WheelCollider`, `ScriptReference/WheelHit`, `RootMotion`, `urp/features/rp-converter`; AI Navigation 2.0 manual (`index`, `MixingComponents`, `NavMeshAgent`); Terrain Tools 5.2 manual; glTFast 6.0 manual (`index`, `installation`); https://arxiv.org/abs/2509.26161 (UniGen abstract: four agents — Planning, Generation, Automation, Debugging; three game prototypes; no named Unity assets on the abstract page).
