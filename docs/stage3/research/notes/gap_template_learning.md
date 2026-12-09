# Gap note: learning from templates and open-source projects (Q3), Template Scout role and ablation

Written 2026-10-15; feeds 03, 05 and 06. **Tags:** `[V:Sn]` = fetched today from source Sn (URL in §8); `[S:Sn]` = secondary, taken from a scratchpad note that cites Sn; `[R]` = recalled, not checked today; `[I]` = my inference or proposal. Check anything without `[V]` before it goes into the paper.

**Bottom line [I].** A template contributes five kinds of typed structure: room graphs, motif programs, lighting rigs, camera rigs and controller wiring. It should enter SceneLab only as data. Owned Python or C# extractors turn pinned and hashed sources into SceneSpec v2 fragments or motif parameters, and the deterministic builder expands them. No model writes YAML or C#, and no role touches the Asset Store. The benefit is measurable more cheaply than with full runs: first-pass hard success needs one build per initial candidate.

---

## 1. Mechanisms: how generators learn from examples

| Mechanism | System | What is reused | Measured gain (n) | Ablated? | Failure modes |
|---|---|---|---|---|---|
| In-context exemplar retrieval | LayoutGPT | k nearest layouts by room length/width (k=8 bedroom, 4 living), most similar last [V:S1] | Bedroom OOB rate 43.26% with retrieved exemplars vs **85.58% with 8 random exemplars**; test sets 423 bedrooms / 53 living rooms [V:S1] | Yes (random vs retrieved; normalisation) | Copies attribute values across room sizes. Of 423 outputs, **34 near-duplicates, 111 modifications, 278 novel** [V:S1]. Rectangular rooms only |
| Skill/function library | SceneCraft | Python scoring and editing functions merged by an outer loop [V:S2] | CLIP 69.8 vs 48.3 and constraint score 88.9 vs 64.5 without the library. Library built on 20 queries, tested on 20 held out [V:S2] | Yes, one run per variant | Learned only from the system's own VLM reviewer, and the constraint score is self-computed [V:S2][S:S20] |
| Skill library | LLMR (Unity, C#) | Human-written skills retrieved by a GPT [V:S3] | Error rate 0.379 to 0.416 (empty scene) and 0.412 to 0.405 (bathroom), 5 runs; "marginal impact", "mixed effects" [V:S3] | Yes | Skills are hand-authored. Retrieval adds latency |
| Skill library + curriculum | Voyager | Executable JavaScript skills indexed by embedding [R] | 3.3× more unique items, tech tree up to 15.3× faster, library reusable in a new world [V:S4]. Without the library the agent plateaus [S:S20] | Yes (figure only; numbers not re-read today) | Domain-specific (Minecraft) |
| Motif meta-programs | SceneMotifCoder | Python visual programs induced from **1–3 example arrangements**, generalised to meta-programs; HSSD retrieval plus geometry optimisation [V:S5] | 202 descriptions, 12 motif types: layout 0.90 vs MVDream 0.64; GPTEval3D overall 1153.67 vs 1095.08 without the meta-program; 2 min vs 43 min [V:S5] | Yes (no meta-program / no observations / no program) | Simple motifs only. Curated assets. One manual annotator. No style consistency [V:S5] |
| Hierarchical motifs | HSM | 17 motifs (stack, row, grid, surround, on_top …) via SMC's learning phase, applied at room and surface scale [V:S6] | 100 SceneEval prompts: object–object relations 40.40 vs Holodeck 20.92. Human study (25 participants): fidelity 76.6% vs 23.4% [V:S6] | Yes. Without motifs: relations 32.66, object collisions 24.12 vs 16.42 [V:S6] | Library is "fixed and manually curated". No relations across subtrees. About 8 min and US$0.50 per scene [V:S6] |
| Constraint DSL + solver | Infinigen Indoors | DSL constraints and a solver that "maximally satisf[ies]" them; exports to Omniverse/Unreal [V:S7]; BSD-3 [V:S8] | No metrics in the abstract [V:S7] | Not checked | Blender-bound [R]. Writing the DSL is expert work [I] |
| Procedural prior | ProcTHOR | 10,000 sampled houses [V:S9] | State of the art on 6 embodied benchmarks, often 0-shot [V:S9]. Humans preferred Holodeck over it 64.4% overall [S:S20] | Not checked | Procedural style is recognisable [I] |
| Hierarchical DSL + subtree RAG | HDSL | XML/CSS tree in local coordinates. Edits retrieve ≤8 nodes plus ancestors and siblings, rewrite them, and merge back with a three-way merge [V:S10] | Editing (8 pairs): 4.1k vs 21.4k tokens; 72 s vs 446 s; valid DSL 100% vs 50%; unrelated objects moved 4.3% vs 23.8%. Generation NObj 58.19 vs Holodeck 43.15 (6 categories × 5 runs) [V:S10] | Yes (hierarchy and force layout, Table 2) | Static layouts only. No significance tests. The HSM comparison used 3 prompts [V:S10] |

**Reading for SceneLab [I].**
- Exemplars help when they are *relevant*. LayoutGPT's random-exemplar arm is the right placebo control.
- Libraries help when they hold *executable, verified* operations (SceneCraft, Voyager, HSM). Libraries of human-written snippets that are only retrieved can be neutral (LLMR).
- Every gain above is on static layouts; none tests dynamics, so the motion argument stays SceneLab's own.
- HDSL's subtree rewrite plus deterministic merge is closest to SceneLab's `ScenePatch`.

---

## 2. Template sources by family (licence first)

| Source | Licence | Format, size | Reusable structure | Conversion to SceneSpec v2 [I] | Effort [I] |
|---|---|---|---|---|---|
| **ProcTHOR-10K** (indoor A) | Apache-2.0 [V:S11] | gzipped JSONL. Train 10,000 / val 1,000 / test 1,000 [V:S12]; train file 53,314,510 bytes (LFS) [V:S13]; current revision needs AI2-THOR 5.0+ [V:S12] | Keys `rooms` (`floorPolygon`, `roomType`, `floorMaterial`), `walls` (`polygon`, `roomId`), `doors` and `windows` (`room0/1`, `wall0/1`, `holePolygon`, `assetPosition`, `openable`), `objects` (`assetId`, `objectType`, `position`, `rotation`, `kinematic`, `children`), `proceduralParameters.lights` (point: `intensity`, `range`, `rgb`, `shadow`; directional: `rotation`, `indirectMultiplier`), `metadata.schema` [V:S14, checked on a ProcTHOR-format derivative; that 10K lines match is I] | Rooms become `RoomSpec` polygons; doors and windows become `OpeningSpec` on wall refs; `objectType` maps to `owned_asset_id` through a hand-built table (unmapped types dropped and logged); `children` become `MotifCall`/support; lights become `LightRigSpec` after unit conversion. AI2-THOR `assetId` meshes are **not** imported | Low–medium. Best large layout pool |
| **AI2-THOR iTHOR** (A) | Apache-2.0; asset provenance unverified [S:S21] | 120 rooms (4 types × 30) [V:S15], stored as Unity YAML `unity/Assets/Scenes/FloorPlan*_physics.unity`, 0.6–2.5 MB each [V:S16]; editor 2020.3.25f1 [S:S21] | Hand-authored single rooms: object poses, light placement | Read-only extraction (§3), then the same mapping as ProcTHOR | Medium (nested prefabs, GUID resolution) |
| **AWS RoboMaker Small House** (A) | MIT text without the notice clause (= MIT-0) [V:S17]; archived, read-only (page says 21 Jul 2026; earlier note said 2025-09-10) [V:S18] | `worlds/small_house.world`, SDF 1.6: 87 `<include>`s of 63 models, all static; 8 lights (7 point, 1 spot; 4 cast shadows); DAE+PNG meshes; `maps/turtlebot3_waffle_pi` [V:S18][V:S19]. Stray backtick after `Vase_01_001`; "inconsistent mass and inertia" [V:S18][V:S19] | Whole-house room graph, a lighting rig with shadow choices, robot start area | Parse SDF XML; convert poses `x y z r p y` (Z-up, right-handed) to Unity Y-up left-handed; map model names to the catalogue | Low (XML) |
| AWS Small Warehouse (A variant) | MIT-0 [S:S21] | SDF + meshes | Shelving aisles | As above | Low |
| **Unity Robotics-Warehouse** (A variant) | Apache-2.0 [S:S21] | Unity packages. Parameters: floor 50 m × 50 m default, shelf rows/columns, floor-box count, shelf-box spawn chance (~half full), shelf rotation jitter, `SunAngleRandomizer` (Play mode) [V:S22]. Needs 2021.1+ [V:S22] (note said 2020.3) and Perception [S:S21] | A *parametric generator*: its parameters are the template | Re-implement as an owned `WarehouseMotif(rows, cols, aisle_m, fill_p)` in the builder; do not import the package | Low |
| **Kenney City Kit Roads** (outdoor B) | CC0, 90 files, v2.2 [V:S23] | Mesh tiles; the page states no sample layouts [V:S23] | Grid tile vocabulary only | Owned `TileGridSpec` (cell → tile id, rotation); layouts authored or generated by us | Low, but no exemplars come with it |
| Kenney Starter Kit City Builder (B) | MIT code, CC0 assets; 1.5k★; **Godot 4.6**; sample map `map.res` [V:S24] | Godot resource | One sample grid map | Converting a Godot resource is possible but low value [I] | Medium |
| **Unity Hub / Learn templates** | MR template: UCL [V:S25]. URP 3D Sample: licence not found online [V:S26], so read `LICENSE` inside it. Starter Assets: UCL [S:S21] | Unity projects | Camera rigs (Cinemachine), controller wiring, URP volume and lighting setups | Extract parameters into `CameraRigSpec`/`LightRigSpec` presets; UCL text shipped with any copied bytes | Low–medium |

**Open-source Unity projects (GitHub API, 2026-10-15)** [V:S27][V:S28]:

| Repo | ★ | Licence | Unity | Structure worth mining |
|---|---|---|---|---|
| lge-ros2/cloisim | 176 | MIT | 6000.6.5f1 [V:S29] | URP. **Builds Unity scenes from SDF at runtime**: visuals, collisions, ArticulationBody joints, lights, heightmaps, roads [V:S30]. Precedent for an owned SDF-to-builder mapping. Sample resources licence "Other" [V:S31], so exclude them |
| hiro-wpi/Gopher-In-Unity-Simulation | 24 | MIT | 2022.3.19f1 [V:S32] | URP hospital scene, mobile base and arm prefabs, keyboard and ROS wiring. Provenance of the nurse model not stated [V:S33] |
| loongOpen/Unity-RL-Playground | 338 | Apache-2.0 | 2022.3 | Humanoids (G1, H1, T1 …), stair terrain, AI Navigation, ONNX policies. Motions come from AMASS/LEFAN1 with licences unstated [V:S34]; AMASS is research-only [R]. Wiring reference only |
| UnityTechnologies/open-project-1 | 6,105 | Apache-2.0 (repo) | 2020.3.17f1 [V:S35] | Outdoor island game, no longer developed. The README does not separate code and art licences [V:S36] |
| autowarefoundation/AWSIM | 756 | Code Apache-2.0, **assets CC BY-NC** | 6000.0.61f1 | Outdoor urban, HDRP/URP switchable [V:S37]. Code and wiring only; assets excluded |
| Unity-Technologies/BoatAttack | 2,797 | UCL [V:S38] | — | URP outdoor water and lighting demo (Tier 2) |

**Licence policy for templates [I].** Tier 1 sources (CC0, MIT/MIT-0, Apache-2.0, BSD-3) may be mined and their fragments shipped in bundles. UCL sources may be mined; any copied bytes travel with the UCL text. CC BY-NC, the Asset Store EULA (which has the AI-input clause [S:S21]), Quaternius and AMASS motions are excluded even as parameter sources. Whether numeric layouts are copyrightable is unverified, so we do not rely on that argument.

---

## 3. Read-only parsing tools

| Tool | Facts | Fit |
|---|---|---|
| `unityparser` (PyPI) = GitHub `socialpoint-labs/unity-yaml-parser` | v4.0.0 (2024-04-12), MIT, 181★, last push 2025-02-27; loads and dumps Unity YAML, multi-document, `filter` by class; no Unity-version statement [V:S39][V:S40][V:S41]. PyPI name `unity-yaml-parser` returns 404 [V:S42] | Good for hierarchy, `Light` and `Camera` fields in text-serialised scenes. **Ban `dump_yaml`** with an import lint. Must resolve GUIDs through `.meta` files and prefab-instance overrides [R]. Unity 6 behaviour needs a probe |
| `UnityPy` | v1.25.4 (2026-10-03), MIT, 1,493★, pushed 2026-10-05; reads WebFile, BundleFile, serialized Asset and APK; typetree-based; no Unity 6 or YAML statement [V:S43][V:S44][V:S45] | For *binary* assets only. Never point it at third-party builds (extraction and EULA risk) [I] |
| Unity Manual, UnityYAML page | "Avoid generating or editing Unity YAML files directly. Consider using existing Unity API"; no comments, tags or multi-document input [V:S46] | Supports SceneLab's no-YAML-writing rule |
| **Owned `TemplateExtractor` editor entry** [I] | Opens a template scene in a disposable workspace in batch mode and serialises hierarchy, Light, Camera, ArticulationBody, WheelCollider and NavMeshAgent settings to JSON (extends the existing `hierarchy.json` exporter) | Most faithful, because Unity resolves prefabs and upgrades. Costs one editor job (~150 s cold) per template. **Preferred for .unity sources**; `unityparser` serves as a cross-check |

---

## 4. Template Scout role [I]

**Lineage.** Robin's Precedent role [S:S47], Co-Scientist's retrieval-grounded planning [S:S48], the AI Scientist's templated mode [S:S49], UniGen's patterns as an owned library [S:S50].

**Two phases.**

1. **Operator-time curation (outside runs).** The Surveyor collects facts from GitHub/PyPI/HF APIs, kenney.nl and aws-robotics repos and writes a cited report: contents, licence, Unity version, pipeline, size, limitations. The operator approves. The source is mirrored at a commit SHA. Owned extractors and converters produce fragments. A sanitiser and leakage audit run. Every fragment must pass the SceneSpec v2 validator and one smoke build. The catalogue freezes as `template_catalogue_sha256` in `runtime.lock.json`. No role touches assetstore.unity.com; a human may browse it for *reference only*, and nothing from it is admitted.
2. **In-run retrieval (no network).** Ranks admitted exemplars.

```
TemplateQuery  { goal_spec_hash, family, room_types[], footprint_m, robot_kind,
                 required_object_types[], lighting_intent, motion_requirements[], k }
TemplateRecord { exemplar_id, kind: layout|motif|light_rig|camera_rig|controller_wiring|episode,
                 source{url, commit|archive_sha256, retrieved_at}, licence{spdx, tier, text_sha256},
                 extractor{name, version}, fragment_sha256, mapped_coverage, leakage_audit_sha256 }
TemplateRetrieval { exemplars[(exemplar_id, score, rationale)], abstain: INSUFFICIENT_EXEMPLARS? }
```

**Information policy.**
- The scout sees the GoalSpec only. It never sees gate targets, fixture constants or seeded-defect metadata.
- The evolution agent and the critics never see exemplars or exemplar ids. They see evidence, which avoids a "looks like template" bias.
- Exemplar ids are recorded on the candidate node so contamination can be traced.

**Three delivery channels, each separately ablatable.**
- **(a) Few-shot snippets.** 2–4 normalised SceneSpec v2 fragments in the planner prompt, nearest by footprint and room graph (LayoutGPT-style). The planner still emits a typed spec.
- **(b) Motif library.** Owned C# motifs (`Row`, `Grid`, `AgainstWall`, `TableSet`, `ShelfAisle`, `TileGrid`) with typed parameter schemas. The planner emits `MotifCall{motif_id, anchor_ref, params}`; the builder expands it deterministically under the episode seed, so the LLM never writes member coordinates. Offline SMC-style induction from 1–3 exemplars is allowed, but a human reviews the schema and C# before admission.
- **(c) Templated base.** The family ships a reference SceneSpec, its named tests and its capture profile (the AI Scientist's "focused mode"). The planner emits `ScenePatch`es against the base.

---

## 5. Ablation design [I]

Arms (host condition D, same model, caps and catalogue):
- **T0** template-free: schema and catalogue only, plus placebo context with the same token count.
- **T-rand**: random exemplars.
- **T1**: retrieval via channels (a)+(b).
- **T2**: templated base, channel (c).

Hypotheses with nulls:
- **H-T1.** T1 raises first-pass hard success over T0. Null: no difference. T-rand separates relevance from mere presence.
- **H-T2.** T2 has the highest first-pass success and the lowest spec diversity. This follows from the AI Scientist v2 README: template-free runs are "more exploratory" with "lower success rates" [S:S49].

| Study | Design | Unity cost |
|---|---|---|
| S-static (no Unity) | 4 arms × 2 families × 24 prompts × 5 samples. Measures: SPEC_INVALID rate, hallucinated asset ids, exemplar copy rate (spec distance to nearest exemplar; near-duplicate share as in LayoutGPT), within-prompt diversity | 0 |
| S-first-pass | 4 arms × 2 families × 12 prompts × 3 initial candidates = 288 builds | ~7–12 worker-h (70–150 s per job) |
| S-run | T0 vs T1 × 2 families × 6 prompts × 2 seeds = 48 full runs | ≤36 worker-h at the 45-min cap |

**Metrics.**
- First-pass hard success (H recomputed from bytes).
- Candidates to first ELIGIBLE.
- Spec diversity: structured distance over allowlisted paths.
- Prompt adherence: goal-compiled named tests, plus a human-rated subset.
- Cost: tokens, US$, worker-minutes. Report observed tokens, since exemplars inflate input [S:S20].

**Analysis.** Paired by prompt: exact McNemar for binary outcomes, Wilcoxon for counts, bootstrap CIs.

**Prompt splits.**
- *Near*: room types that are in the pool, but with each test prompt's own layout removed by layout-hash.
- *Far*: types absent from the pool, for example warehouse when only residential exemplars are admitted.

---

## 6. Risks

1. **Training-data contamination.** ProcTHOR, iTHOR, the AWS house and Unity tutorials are likely in DeepSeek's training data [I]; UniGen evaluated on Unity's own tutorial games [S:S50]. T0 may "retrieve from weights", shrinking the measured gain. Mitigations:
   - Generate test layouts ourselves, seeded and after the model cutoff.
   - Paraphrase prompts.
   - Run a canary probe: ask T0 to reproduce "FloorPlan1" or "small_house" by name and score the similarity.
2. **DEC-9-style leakage.** A template can carry the constants that seeded defects or gates test (a lamp intensity equal to a repair target, a door width at the clearance threshold, the gate route). Mitigations:
   - Run the numeric and structural audit from the evaluation note [S:S51] on every fragment.
   - Design defects on parameters outside the exemplar pool.
   - Keep exemplars out of evolution prompts.
3. **Copying and lower diversity.** LayoutGPT produced 8% near-duplicates [V:S1]. Measure the copy rate and report it.
4. **Unit and convention errors.** SDF is Z-up and right-handed. ProcTHOR light intensities are tuned to AI2-THOR's built-in pipeline [R], not URP physical units. Convert them through the owned photometric model and test with bounds and luminance assertions.
5. **Licence creep** via "parameters only" extraction from NC, EULA or research-only sources; the TemplateRecord tier gate blocks it.
6. **Version drift** (2020.3 to 6000.6; no parser states Unity 6 support): extract in disposable workspaces, probe first.
7. **Injection via text fields** (names, READMEs): only typed numeric and enum fields pass; reuse Stage 2 injection tests.

## 7. Open questions

- CC0 catalogue coverage of ProcTHOR's `objectType` vocabulary; set a threshold before admission.
- Motif induction in scope, or human-authored motifs only (HSM's curated library suggests the latter)?
- Whether the TemplateExtractor or `unityparser` handles iTHOR's 2020.3 scenes on 6000.3 (worker probe).
- Licence text inside the Universal 3D Sample template.
- Legal view on mining layouts from EULA projects.
- Should critics ever see exemplar provenance (default: no)?
- Whether 288 first-pass builds fit beside the A–F campaign.

## 8. Sources (fetched 2026-10-15 unless marked secondary)

S1 https://arxiv.org/html/2305.15393 · S2 https://arxiv.org/html/2403.01248 · S3 https://arxiv.org/html/2309.12276 · S4 https://arxiv.org/abs/2305.16291 (also https://voyager.minedojo.org/) · S5 https://arxiv.org/abs/2408.02211 and https://arxiv.org/html/2408.02211v2 · S6 https://arxiv.org/html/2503.16848v3 · S7 https://arxiv.org/abs/2406.11824 · S8 https://github.com/princeton-vl/infinigen · S9 https://arxiv.org/abs/2206.06994 · S10 https://arxiv.org/abs/2606.09738 and https://arxiv.org/html/2606.09738v1 · S11 https://github.com/allenai/procthor-10k · S12 https://raw.githubusercontent.com/allenai/procthor-10k/main/main.py · S13 https://raw.githubusercontent.com/allenai/procthor-10k/main/train.jsonl.gz (LFS pointer); tree https://api.github.com/repos/allenai/procthor-10k/git/trees/main?recursive=1 · S14 https://huggingface.co/datasets/spatial-training/objaverse_vida/raw/main/0.json · S15 https://ai2thor.allenai.org/ithor/documentation/scenes · S16 https://api.github.com/repos/allenai/ai2thor/contents/unity/Assets/Scenes · S17 https://raw.githubusercontent.com/aws-robotics/aws-robomaker-small-house-world/ros1/LICENSE · S18 https://github.com/aws-robotics/aws-robomaker-small-house-world/tree/ros1 · S19 https://raw.githubusercontent.com/aws-robotics/aws-robomaker-small-house-world/ros1/worlds/small_house.world · S20 secondary: `notes/prior_work_scene_generation.md` §2.1–2.4 · S21 secondary: `notes/assets_robots_environments.md` §2–4, `notes/unity_mechanics.md` §7 · S22 https://github.com/Unity-Technologies/Robotics-Warehouse/blob/main/Documentation/Usage.md · S23 https://kenney.nl/assets/city-kit-roads · S24 https://github.com/KenneyNL/Starter-Kit-City-Builder · S25 https://docs.unity3d.com/Packages/com.unity.template.mixed-reality@1.0/license/LICENSE.html · S26 WebSearch "com.unity.template.urp-sample license" (no licence page found); https://unity.com/demos/urp-3d-sample · S27 https://api.github.com/search/repositories?q=unity+robot+simulation+language:C%23&sort=stars · S28 https://api.github.com/search/repositories?q=unity+ros2+in:name,description,topics&sort=stars · S29 https://raw.githubusercontent.com/lge-ros2/cloisim/main/ProjectSettings/ProjectVersion.txt · S30 https://github.com/lge-ros2/cloisim · S31 https://api.github.com/repos/lge-ros2/sample_resources · S32 https://raw.githubusercontent.com/hiro-wpi/Gopher-In-Unity-Simulation/main/ProjectSettings/ProjectVersion.txt · S33 https://github.com/hiro-wpi/Gopher-In-Unity-Simulation · S34 https://github.com/loongOpen/Unity-RL-Playground · S35 https://raw.githubusercontent.com/UnityTechnologies/open-project-1/main/UOP1_Project/ProjectSettings/ProjectVersion.txt · S36 https://github.com/UnityTechnologies/open-project-1 and https://api.github.com/repos/UnityTechnologies/open-project-1 · S37 https://github.com/autowarefoundation/AWSIM · S38 https://raw.githubusercontent.com/Unity-Technologies/BoatAttack/master/LICENSE.md and https://api.github.com/repos/Unity-Technologies/BoatAttack · S39 https://pypi.org/pypi/unityparser/json · S40 https://github.com/socialpoint-labs/unity-yaml-parser · S41 https://api.github.com/repos/socialpoint-labs/unity-yaml-parser · S42 https://pypi.org/pypi/unity-yaml-parser/json (404) · S43 https://pypi.org/project/UnityPy/ and https://pypi.org/pypi/UnityPy/json · S44 https://github.com/K0lb3/UnityPy · S45 https://api.github.com/repos/K0lb3/UnityPy · S46 https://docs.unity3d.com/Manual/UnityYAML.html · S47 secondary: `notes/paper3_robin.md` §7.1 · S48 secondary: `notes/paper2_co_scientist.md` §9.1 · S49 secondary: `notes/paper1_ai_scientist.md` §2.1, §8 row 1 · S50 secondary: `notes/unigen_baseline.md` §5.3, `notes/prior_work_scene_generation.md` §2.2 · S51 secondary: `notes/evaluation_methodology.md` §4.6. Also: https://github.com/allenai/procthor; https://github.com/ZhuoyunZhong/Mobile-Robot-Demo-with-Unity-ROS (MIT, 31★, 2020.3).
