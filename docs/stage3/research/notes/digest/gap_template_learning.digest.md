# DIGEST: gap_template_learning.md (Q3: learning from templates and open-source projects; Template Scout role; template ablation)

Source note: `notes/gap_template_learning.md` (written 2026-10-15; feeds 03, 05, 06). Tags kept from the note: `[V:Sn]` = verified/fetched 2026-10-15; `[S:Sn]` = secondary (from another scratchpad note); `[R]` = recalled, unchecked; `[I]` = note author's inference/proposal. **Anything without [V] must be checked before going into the paper.** Source URLs: note §8.

## Bottom line [I] (note top)
- Templates contribute 5 kinds of typed structure: **room graphs, motif programs, lighting rigs, camera rigs, controller wiring**.
- They enter SceneLab **only as data**: owned Python/C# extractors turn pinned+hashed sources into SceneSpec v2 fragments or motif parameters; deterministic builder expands them. **No model writes YAML or C#; no role touches the Asset Store.**
- Benefit is cheap to measure: first-pass hard success needs **one build per initial candidate** (no full runs).

## 1. How generators learn from examples (note §1)

| Mechanism / system | Reused | Key numbers | Ablated? | Limits |
|---|---|---|---|---|
| Exemplar retrieval / LayoutGPT | k nearest layouts by room L/W (k=8 bedroom, 4 living), most similar last [V:S1] | Bedroom OOB 43.26% retrieved vs **85.58% with 8 random** exemplars; test 423 bedrooms / 53 living [V:S1] | Yes (random vs retrieved; normalisation) | Copies attribute values across sizes; of 423 outputs **34 near-duplicates, 111 modifications, 278 novel** [V:S1]; rectangular rooms only |
| Skill/function library / SceneCraft | Python scoring+editing functions merged by outer loop [V:S2] | CLIP 69.8 vs 48.3; constraint score 88.9 vs 64.5 w/o library; built on 20 queries, tested on 20 held-out [V:S2] | Yes, 1 run/variant | Learns only from own VLM reviewer; constraint score self-computed [V:S2][S:S20] |
| Skill library / LLMR (Unity, C#) | Human-written skills retrieved by GPT [V:S3] | Error rate 0.379->0.416 (empty scene), 0.412->0.405 (bathroom), 5 runs; "marginal impact", "mixed effects" [V:S3] | Yes | Hand-authored skills; retrieval adds latency |
| Skill library + curriculum / Voyager | Executable JS skills, embedding-indexed [R] | 3.3x more unique items; tech tree up to 15.3x faster; library reusable in new world [V:S4]; plateaus without library [S:S20] | Yes (figure only; numbers not re-read) | Minecraft-specific |
| Motif meta-programs / SceneMotifCoder (SMC) | Python visual programs induced from **1-3 example arrangements** -> meta-programs; HSSD retrieval + geometry optimisation [V:S5] | 202 descriptions, 12 motif types: layout 0.90 vs MVDream 0.64; GPTEval3D overall 1153.67 vs 1095.08 w/o meta-program; **2 min vs 43 min** [V:S5] | Yes (no meta-program / no observations / no program) | Simple motifs; curated assets; 1 manual annotator; no style consistency [V:S5] |
| Hierarchical motifs / HSM | 17 motifs (stack, row, grid, surround, on_top ...) via SMC learning, room + surface scale [V:S6] | 100 SceneEval prompts: obj-obj relations 40.40 vs Holodeck 20.92; human study 25 participants: fidelity 76.6% vs 23.4% [V:S6] | Yes: w/o motifs relations 32.66, object collisions 24.12 vs 16.42 [V:S6] | Library "fixed and manually curated"; no cross-subtree relations; ~8 min and US$0.50/scene [V:S6] |
| Constraint DSL+solver / Infinigen Indoors | DSL constraints, solver "maximally satisf[ies]"; exports Omniverse/Unreal [V:S7]; BSD-3 [V:S8] | No metrics in abstract [V:S7] | Not checked | Blender-bound [R]; DSL is expert work [I] |
| Procedural prior / ProcTHOR | 10,000 sampled houses [V:S9] | SOTA on 6 embodied benchmarks, often 0-shot [V:S9]; humans preferred Holodeck 64.4% overall [S:S20] | Not checked | Recognisable procedural style [I] |
| Hierarchical DSL + subtree RAG / HDSL | XML/CSS tree, local coords; edits retrieve <=8 nodes + ancestors/siblings, rewrite, three-way merge [V:S10] | Editing (8 pairs): 4.1k vs 21.4k tokens; 72 s vs 446 s; valid DSL 100% vs 50%; unrelated objects moved 4.3% vs 23.8%. Generation NObj 58.19 vs Holodeck 43.15 (6 categories x 5 runs) [V:S10] | Yes (hierarchy, force layout; Table 2) | Static only; no significance tests; HSM comparison used 3 prompts [V:S10] |

**Reading for SceneLab [I]:**
- Exemplars help when *relevant*; LayoutGPT's random-exemplar arm = the right placebo control.
- Libraries help when *executable and verified* (SceneCraft, Voyager, HSM); retrieved human snippets can be neutral (LLMR).
- **All gains are on static layouts; none tests dynamics** -> the motion argument remains SceneLab's own.
- HDSL subtree rewrite + deterministic merge is closest to SceneLab `ScenePatch`.

## 2. Template sources by family, licence first (note §2)

| Source (family) | Licence | Format / size | Reusable structure | Conversion to SceneSpec v2 [I] | Effort [I] |
|---|---|---|---|---|---|
| **ProcTHOR-10K** (indoor A) | Apache-2.0 [V:S11] | gzipped JSONL; train 10,000 / val 1,000 / test 1,000 [V:S12]; train file 53,314,510 bytes (LFS) [V:S13]; current revision needs AI2-THOR 5.0+ [V:S12] | Keys: `rooms` (`floorPolygon`, `roomType`, `floorMaterial`); `walls` (`polygon`, `roomId`); `doors`/`windows` (`room0/1`, `wall0/1`, `holePolygon`, `assetPosition`, `openable`); `objects` (`assetId`, `objectType`, `position`, `rotation`, `kinematic`, `children`); `proceduralParameters.lights` (point: `intensity`,`range`,`rgb`,`shadow`; directional: `rotation`,`indirectMultiplier`); `metadata.schema` [V:S14 — checked on a ProcTHOR-format derivative; match to 10K is I] | Rooms->`RoomSpec` polygons; doors/windows->`OpeningSpec` on wall refs; `objectType`->`owned_asset_id` via hand-built table (unmapped dropped + logged); `children`->`MotifCall`/support; lights->`LightRigSpec` after unit conversion. **AI2-THOR `assetId` meshes NOT imported** | Low-medium; best large layout pool |
| **AI2-THOR iTHOR** (A) | Apache-2.0; asset provenance unverified [S:S21] | 120 rooms (4 types x 30) [V:S15]; Unity YAML `unity/Assets/Scenes/FloorPlan*_physics.unity`, 0.6-2.5 MB each [V:S16]; editor 2020.3.25f1 [S:S21] | Hand-authored single rooms: object poses, light placement | Read-only extraction (§3) then ProcTHOR mapping | Medium (nested prefabs, GUID resolution) |
| **AWS RoboMaker Small House** (A) | MIT without notice clause (= MIT-0) [V:S17]; archived read-only (page says 21 Jul 2026; earlier note said 2025-09-10) [V:S18] | `worlds/small_house.world`, SDF 1.6: 87 `<include>`s of 63 models, all static; 8 lights (7 point, 1 spot; 4 cast shadows); DAE+PNG; `maps/turtlebot3_waffle_pi` [V:S18][V:S19]. Defects: stray backtick after `Vase_01_001`; "inconsistent mass and inertia" | Whole-house room graph, lighting rig with shadow choices, robot start area | Parse SDF XML; poses `x y z r p y` Z-up right-handed -> Unity Y-up left-handed; map model names to catalogue | Low (XML) |
| AWS Small Warehouse (A variant) | MIT-0 [S:S21] | SDF + meshes | Shelving aisles | As above | Low |
| **Unity Robotics-Warehouse** (A variant) | Apache-2.0 [S:S21] | Unity packages; params: floor 50x50 m default, shelf rows/cols, floor-box count, shelf-box spawn chance (~half full), shelf rotation jitter, `SunAngleRandomizer` (Play mode) [V:S22]; needs 2021.1+ [V:S22] (earlier note said 2020.3) and Perception [S:S21] | A *parametric generator*: parameters are the template | Re-implement as owned `WarehouseMotif(rows, cols, aisle_m, fill_p)`; **do not import package** | Low |
| **Kenney City Kit Roads** (outdoor B) | CC0, 90 files, v2.2 [V:S23] | Mesh tiles; no sample layouts stated [V:S23] | Grid tile vocabulary only | Owned `TileGridSpec` (cell -> tile id, rotation); layouts authored/generated by us | Low, but no exemplars |
| Kenney Starter Kit City Builder (B) | MIT code, CC0 assets; 1.5k stars; **Godot 4.6**; sample `map.res` [V:S24] | Godot resource | One sample grid map | Possible, low value [I] | Medium |
| **Unity Hub / Learn templates** | MR template: UCL [V:S25]; URP 3D Sample: licence not found online [V:S26] -> read its `LICENSE`; Starter Assets: UCL [S:S21] | Unity projects | Cinemachine camera rigs, controller wiring, URP volume/lighting | Extract params into `CameraRigSpec`/`LightRigSpec` presets; UCL text shipped with any copied bytes | Low-medium |

**Open-source Unity projects (GitHub API, 2026-10-15)** [V:S27][V:S28]:

| Repo | Stars | Licence | Unity | Worth mining / caveat |
|---|---|---|---|---|
| lge-ros2/cloisim | 176 | MIT | 6000.6.5f1 [V:S29] | URP; **builds Unity scenes from SDF at runtime** (visuals, collisions, ArticulationBody joints, lights, heightmaps, roads) [V:S30] — precedent for owned SDF->builder mapping. Sample resources licence "Other" [V:S31] -> exclude |
| hiro-wpi/Gopher-In-Unity-Simulation | 24 | MIT | 2022.3.19f1 [V:S32] | URP hospital, mobile base + arm prefabs, keyboard/ROS wiring; nurse model provenance unstated [V:S33] |
| loongOpen/Unity-RL-Playground | 338 | Apache-2.0 | 2022.3 | Humanoids (G1, H1, T1 ...), stair terrain, AI Navigation, ONNX policies; motions from AMASS/LEFAN1, licences unstated [V:S34]; AMASS research-only [R] -> wiring reference only |
| UnityTechnologies/open-project-1 | 6,105 | Apache-2.0 (repo) | 2020.3.17f1 [V:S35] | Outdoor island game, discontinued; README doesn't separate code/art licences [V:S36] |
| autowarefoundation/AWSIM | 756 | Code Apache-2.0, **assets CC BY-NC** | 6000.0.61f1 | Outdoor urban, HDRP/URP switchable [V:S37]; code/wiring only, assets excluded |
| Unity-Technologies/BoatAttack | 2,797 | UCL [V:S38] | — | URP outdoor water/lighting demo (Tier 2) |
| (also) ZhuoyunZhong/Mobile-Robot-Demo-with-Unity-ROS | 31 | MIT | 2020.3 | listed in §8 only |

**Licence policy for templates [I]:**
- Tier 1 (CC0, MIT/MIT-0, Apache-2.0, BSD-3): mine + ship fragments in bundles.
- UCL: may mine; copied bytes travel with UCL text.
- **Excluded even as parameter sources:** CC BY-NC, Asset Store EULA (has AI-input clause [S:S21]), Quaternius, AMASS motions.
- Copyrightability of numeric layouts unverified -> do not rely on that argument.

## 3. Read-only parsing tools (note §3)

| Tool | Facts | Fit |
|---|---|---|
| `unityparser` (PyPI) = GitHub socialpoint-labs/unity-yaml-parser | v4.0.0 (2024-04-12), MIT, 181 stars, last push 2025-02-27; load/dump Unity YAML, multi-doc, `filter` by class; no Unity-version statement [V:S39-41]; PyPI name `unity-yaml-parser` = 404 [V:S42] | Hierarchy, `Light`, `Camera` in text scenes. **Ban `dump_yaml` via import lint.** Must resolve GUIDs via `.meta` + prefab-instance overrides [R]. Unity 6 behaviour needs probe |
| `UnityPy` | v1.25.4 (2026-10-03), MIT, 1,493 stars, pushed 2026-10-05; reads WebFile, BundleFile, serialized Asset, APK; typetree-based; no Unity 6/YAML statement [V:S43-45] | Binary assets only; **never on third-party builds** (extraction/EULA risk) [I] |
| Unity Manual, UnityYAML page | "Avoid generating or editing Unity YAML files directly. Consider using existing Unity API"; no comments, tags, multi-doc input [V:S46] | Supports SceneLab no-YAML-writing rule |
| **Owned `TemplateExtractor` editor entry** [I] | Opens template scene in disposable workspace, batch mode; serialises hierarchy, Light, Camera, ArticulationBody, WheelCollider, NavMeshAgent settings to JSON (extends existing `hierarchy.json` exporter) | Most faithful (Unity resolves prefabs/upgrades); **one editor job (~150 s cold) per template**. **Preferred for .unity sources**; `unityparser` = cross-check |

## 4. Template Scout role [I] (note §4)

**Lineage:** Robin Precedent role [S:S47]; Co-Scientist retrieval-grounded planning [S:S48]; AI Scientist templated mode [S:S49]; UniGen patterns as owned library [S:S50].

**Phase 1 — operator-time curation (outside runs):**
1. Surveyor collects facts (GitHub/PyPI/HF APIs, kenney.nl, aws-robotics repos) -> cited report: contents, licence, Unity version, pipeline, size, limitations.
2. Operator approves.
3. Source mirrored at commit SHA.
4. Owned extractors/converters produce fragments.
5. Sanitiser + leakage audit.
6. Every fragment passes SceneSpec v2 validator + **one smoke build**.
7. Catalogue frozen as `template_catalogue_sha256` in `runtime.lock.json`.
- **No role touches assetstore.unity.com**; a human may browse for reference only; nothing admitted from it.

**Phase 2 — in-run retrieval (no network):** ranks admitted exemplars.

Schemas (verbatim fields):
- `TemplateQuery { goal_spec_hash, family, room_types[], footprint_m, robot_kind, required_object_types[], lighting_intent, motion_requirements[], k }`
- `TemplateRecord { exemplar_id, kind: layout|motif|light_rig|camera_rig|controller_wiring|episode, source{url, commit|archive_sha256, retrieved_at}, licence{spdx, tier, text_sha256}, extractor{name, version}, fragment_sha256, mapped_coverage, leakage_audit_sha256 }`
- `TemplateRetrieval { exemplars[(exemplar_id, score, rationale)], abstain: INSUFFICIENT_EXEMPLARS? }`

**Information policy:**
- Scout sees GoalSpec only — never gate targets, fixture constants, seeded-defect metadata.
- Evolution agent and critics never see exemplars or ids (see evidence only; avoids "looks like template" bias).
- Exemplar ids recorded on candidate node for contamination tracing.

**Three delivery channels, each separately ablatable:**
- **(a) Few-shot snippets:** 2-4 normalised SceneSpec v2 fragments in planner prompt, nearest by footprint + room graph (LayoutGPT-style); planner still emits typed spec.
- **(b) Motif library:** owned C# motifs `Row`, `Grid`, `AgainstWall`, `TableSet`, `ShelfAisle`, `TileGrid` with typed param schemas; planner emits `MotifCall{motif_id, anchor_ref, params}`; builder expands deterministically under episode seed (LLM never writes member coordinates). Offline SMC-style induction from 1-3 exemplars allowed, but human reviews schema + C# before admission.
- **(c) Templated base:** family ships reference SceneSpec + named tests + capture profile (AI Scientist "focused mode"); planner emits `ScenePatch`es against base.

## 5. Ablation design [I] (note §5)

Host condition **D**; same model, caps, catalogue. Arms:
- **T0** template-free: schema + catalogue + placebo context of equal token count.
- **T-rand**: random exemplars.
- **T1**: retrieval, channels (a)+(b).
- **T2**: templated base, channel (c).

Hypotheses:
- **H-T1:** T1 raises first-pass hard success over T0. Null: no difference. T-rand separates relevance from mere presence.
- **H-T2:** T2 has highest first-pass success and lowest spec diversity (from AI Scientist v2 README: template-free runs "more exploratory", "lower success rates" [S:S49]).

| Study | Design | Unity cost |
|---|---|---|
| S-static (no Unity) | 4 arms x 2 families x 24 prompts x 5 samples. Measures: SPEC_INVALID rate, hallucinated asset ids, exemplar copy rate (spec distance to nearest exemplar; near-duplicate share as LayoutGPT), within-prompt diversity | 0 |
| S-first-pass | 4 arms x 2 families x 12 prompts x 3 initial candidates = **288 builds** | ~7-12 worker-h (70-150 s/job) |
| S-run | T0 vs T1 x 2 families x 6 prompts x 2 seeds = **48 full runs** | <=36 worker-h at 45-min cap |

**Metrics:** first-pass hard success (H recomputed from bytes); candidates to first ELIGIBLE; spec diversity (structured distance over allowlisted paths); prompt adherence (goal-compiled named tests + human-rated subset); cost (tokens, US$, worker-min) — report observed tokens since exemplars inflate input [S:S20].

**Analysis:** paired by prompt; exact McNemar (binary), Wilcoxon (counts), bootstrap CIs.

**Prompt splits:** *Near* = room types in pool, each test prompt's own layout removed by layout-hash; *Far* = types absent from pool (e.g. warehouse when only residential admitted).

## 6. Risks and mitigations (note §6)
1. **Training-data contamination** — ProcTHOR, iTHOR, AWS house, Unity tutorials likely in DeepSeek training data [I]; UniGen evaluated on Unity's own tutorial games [S:S50]; T0 may "retrieve from weights", shrinking gain. Mitigate: self-generated seeded test layouts after model cutoff; paraphrased prompts; **canary probe** (ask T0 to reproduce "FloorPlan1"/"small_house" by name, score similarity).
2. **DEC-9-style leakage** — template carries constants that defects/gates test (lamp intensity = repair target, door width at clearance threshold, gate route). Mitigate: numeric+structural audit from evaluation note [S:S51] on every fragment; design defects on parameters outside exemplar pool; exemplars kept out of evolution prompts.
3. **Copying / lower diversity** — LayoutGPT 8% near-duplicates [V:S1]; measure + report copy rate.
4. **Unit/convention errors** — SDF Z-up right-handed; ProcTHOR light intensities tuned to AI2-THOR built-in pipeline [R], not URP physical units -> convert via owned photometric model; test with bounds + luminance assertions.
5. **Licence creep** via "parameters only" extraction from NC/EULA/research-only sources — blocked by TemplateRecord tier gate.
6. **Version drift** (2020.3 -> 6000.6; no parser states Unity 6 support) — extract in disposable workspaces, probe first.
7. **Injection via text fields** (names, READMEs) — only typed numeric/enum fields pass; reuse Stage 2 injection tests.

## 7. Open questions (note §7)
- CC0 catalogue coverage of ProcTHOR `objectType` vocabulary; set threshold before admission.
- Motif induction in scope, or human-authored motifs only (HSM's curated library suggests the latter)?
- Do TemplateExtractor / `unityparser` handle iTHOR 2020.3 scenes on 6000.3? (worker probe)
- Licence text inside Universal 3D Sample template.
- Legal view on mining layouts from EULA projects.
- Should critics ever see exemplar provenance? (default: no)
- Do 288 first-pass builds fit beside the A-F campaign?

## Drafter pointers
- 03 architecture: §4 (Scout role, schemas, info policy, channels), §3 (TemplateExtractor), §2 licence policy.
- 05 environments: §2 tables (ProcTHOR/iTHOR/AWS house/Robotics-Warehouse/Kenney; repos), §6 risks 4-6.
- 06 evaluation: §5 (arms, H-T1/H-T2, 288 builds, 48 runs, stats, splits), §6 risks 1-3.
- 02 inspirations/prior work: §1 table + "Reading for SceneLab".
- Sources/URLs S1-S51: note §8.
