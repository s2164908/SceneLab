# DIGEST — unigen_baseline (UniGen as closest sequential multi-agent baseline)

Source note: `notes/unigen_baseline.md` (6.5k words, written 2026-10-15). Section pointers = (note §x). **[inf]** = note author's inference; un-tagged = what paper/code says or does.

## 0. Identity and sources (note §0)
- Paper: Yang, Wan, Li, Lyu, "90% Faster, 100% Code-Free: MLLM-Driven Zero-Code 3D Game Development", arXiv:2509.26161v1, 30 Sep 2025; only v1; submitted by Yuxuan Wan; cs.AI (primary) + cs.SE; no Comments field. URLs: https://arxiv.org/abs/2509.26161, https://arxiv.org/html/2509.26161v1.
- Code: https://github.com/yxwan123/UniGen (branch `main`). Only 5 files: `README.md` (3.5 KB), `blue_pipeline.py` (47 KB, 969 lines — whole system), `gpt_interface.py` (1.4 KB), `prompt.txt` (6.4 KB, 3 game descriptions), `requirements.txt`. Created 2025-09-28, last push 2026-02-07, 18 stars, 2 forks, Python, **no license file**; README links missing `docs/unigen_architecture.png`.
- Paper text is CC BY-NC-SA 4.0; that does not cover the code (note §3.2 item 9).
- Venue: arXiv HTML carries ACM metadata "48th ICSE; April 2026; Rio de Janeiro" with placeholder DOI/ISBN = submission template; no acceptance found → **cite as preprint** (note §3.2 item 10, §6 Q3).
- Framing: UniGen = 4 LLM roles called sequentially, each a fresh stateless completion, human operates Unity between pipeline and debug loop → natural "sequential, no-execution-feedback, human-as-critic" control = SceneLab condition A ("controlled sequential baseline inspired by UniGen, not a byte-for-byte implementation", plan §6 *Configuration flags*).

## 1. What UniGen actually does (note §1)
**LLM interface (all roles):** `GPT4Bot.ask()`: OpenAI chat completions, `model="gpt-4.1"`, single user message, no system prompt, no history, `temperature=0`, `max_tokens=4096`, 3 retries w/ exponential backoff. No tool use, function calling or vision input anywhere — "M" in MLLM unused **[inf]**. README mentions Gemini-2.5 as option (note §4).

| Agent (paper §3) | Code (line ≈) | What it does | Notable defects |
|---|---|---|---|
| Planning | `BlueprintGenerator` (339) + `DescriptionGenerator` (405) | One prompt → JSON array of GameObject blueprints (rules: unique names, tag = name; Rigidbody for physics/collision, CharacterController for precise player movement; WinText/FailText/UIManager not generated (fixed templates); `script_fields` pointers e.g. `{"CameraFollow":{"target":{"go":"Player","type":"Transform"}}}`; Vector3 numeric triplets; "if asset_path cannot be found, set create_type to primitive or empty"). Then per-script C# logic descriptions `{script_name: description}` with API hints (`FixedUpdate`+`Rigidbody.MovePosition`, `Vector3.MoveTowards`, `Physics.OverlapSphere`) | JSON parse failure aborts pipeline (no repair call); description JSON error → `{}` → every script gets "No detailed description found."; DescriptionGenerator gets game description + script names but **not the blueprint** → design doc ungrounded in positions/components/fields **[inf, signature + call ≈860]** |
| Generation | `CSharpScriptGenerator` (446) | One call per script; prompt = GO name, script name, description, field declarations synthesised from `script_fields` via `FIELD_TYPE_MAP` (`GameObject, Transform, Animator, AudioSource, AnimationClip, float, int, string`; else → `GameObject`), all script names, hard-coded snippets (UIManager "Do NOT use GameManager"; full `CameraFollow` LateUpdate/`Vector3.Lerp`/`LookAt`; CharacterController loop with `Input.GetAxis`, `Animator.SetBool("IsWalking")`; patrol rules: works without waypoints, Square/Line/Random, ping-pong, `MovePosition` in `FixedUpdate`) | Output raw C#; **appends missing `}` if brace counts differ** (≈540) — syntactic patch, no compile check |
| Automation | `EditorScriptGenerator` (548) + Python-written `AutoAttachAll.cs` (930) + `reorder_autoattachall()` (631) | One call per GameObject → static `{Name}AutoCreator` with `[MenuItem("Tools/Auto Attach/{Name}")]` `Create{Name}GO()`; uses helpers `TagHelper.AddTagIfNotExists`, `UIHelper.CreateText`, `ReflectionHelper.SetValue` ("CRITICAL: MUST use"); refs via `GameObject.Find`/`FindGameObjectWithTag`. `AutoAttachAll` = `EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects)` → UIManager creator → each creator in blueprint order. Reorder = **another LLM call** | Reorder rules hard-coded & game-specific ("JohnLemon before Camera", "Ghost, Gargoyle", "`Level` first"); reply filtered to exact matching lines, dropped calls appended |
| Debugging | `DebugBot.fix_scripts()` (707) + interactive `run_debug_bot_multi()` (782) | Human types problem, #scripts, **pastes Unity compile errors + script paths**; one prompt with all sources + errors + fixed snippet → full corrected files delimited `====== ScriptN ======`; written back (brace hack); "continue? (y/n)" | Paper's "conversational interface" / "simultaneous multi-script modification" |

- Pipeline (`__main__` ≈959): `run_full_pipeline()` → `reorder_autoattachall()` → `run_debug_bot_multi()`. Calls/game ≈ 2 + #scripts + #GameObjects + 1 + debug rounds ≈ a dozen stateless calls before debugging for John Lemon **[inf]**.
- Paper claim "predefines uniform function names and component configurations" = prompt text + fixed templates only.

**Blueprint schema (note §1.2):** `name`, `create_type` (`module|primitive|empty`), `asset_path`, `primitive_type`, `position`, `rotation`, `scale`, `tag`, `layer`, `components`, `scripts`, `script_fields`. Post-proc: `legalize_name()` (non-`[0-9a-zA-Z_]`→`_`), default `script_fields={}`, filter WinText/FailText/UIManager (≈848); saved `gameobject_blueprints.json`.
- Flat list of GOs with components + typed field refs ≈ isomorphic to a Unity scene.
- **Canonical only until debugging**: DebugBot rewrites C# only, never blueprint or editor scripts → blueprint/runtime scripts/construction scripts can diverge unchecked **[inf, high confidence]**.

**ReflectionHelper (note §1.3):** ~40-line editor util; `SetValue` uses `GetField(Instance|Public|NonPublic)`; **field not found → returns silently** (comment claims warning; nothing logged); `UnityEngine.Object` type mismatch → logs error; value types via `Convert.ChangeType` in try/catch. Paper: "key innovation ... prevents common runtime errors caused by null references or type mismatches". Reality: binding is non-throwing; failures discoverable only by playing **[inf]**.
- Other fixed helpers (≈24–280): `TagHelper` (edits `ProjectSettings/TagManager.asset` via `SerializedObject`; works, high conf.), `UIHelper.CreateText` (legacy `UnityEngine.UI.Text`, `Resources.GetBuiltinResource<Font>("Arial.ttf")`), `UIManager` (`GameObject.Find("WinText")` in `Awake`), `UIManagerAutoCreator` (Canvas + `CanvasScaler` + `GraphicRaycaster`). **Never creates EventSystem** though prompts #1, #3 request one (harmless for text-only UI).

**Three principles (paper §3 Implementation; note §1.4):** (1) primitive-first 3D (cubes/spheres for evaluability/controllability); (2) functional grounding (deterministic NL→Unity mappings, e.g. "press W"); (3) scene coherence (naming, dependency resolution, hierarchy). All 3 prompts start "All GameObjects must be created using Unity's basic primitive shapes" — including John Lemon, which also supplies FBX paths (reconciled via `create_type: module`). "Hierarchy management" = creation order only; **no parent field → every object is a scene root** **[inf]**.

**Statefulness (note §1.5):** coherence rests on blueprint names, script-name list, fixed snippets; `temperature=0` but no seed, GPT-4.1 not guaranteed deterministic; one number per game, no repetition.

## 2. How UniGen touches Unity; who observes errors (note §2)
- **No programmatic Unity invocation**: no `-batchmode -executeMethod`, no log parsing, compile detection, test runner or screenshot. Python writes `.cs` into `UnityProject/Assets/Scripts` and `/Editor`, then stops (README: "Open the Unity project, press play").
- Human steps: (1) pre-existing `UnityProject/` with third-party assets (John Lemon paths hard-coded ≈832); `Assets/Editor` and `Assets/Scripts` must pre-exist — module-level `open(...,"w")` at import (≈49, 80, 112, 219, 280) precedes `os.makedirs` → `FileNotFoundError` on fresh checkout (high conf.). (2) Unity compiles `Assembly-CSharp` + `Assembly-CSharp-Editor`; **any runtime-script compile error blocks editor assembly → `Tools/Auto Attach` menu never appears → whole scene assembly blocked** (high conf.); human copies Console errors. (3) Click `Tools/Auto Attach/All`; `NewScene(DefaultGameObjects)` already has Main Camera + Directional Light → possible **duplicate-camera** failure **[inf]**; **no `SaveScene` call** (confirmed). (4) Press Play; runtime misbehaviour (silent unbound refs, barrier across whole runway, ball inside track, wrong camera, `NullReferenceException`) seen only by human, described in NL. (5) Debug rewrites whole files; repeat.
- Conclusion: **compiler is the only automatic critic, and its output reaches the model via a human**. Nothing observes geometry, physics, motion, lighting, shadows or frames. Paper §4 scores judged by people on the final executable after an unreported number of debug rounds.

**Unity 6.3 transplant facts** (SceneLab `6000.3.25f1`, owned URP template):

| Fact | Confidence |
|---|---|
| `FindObjectOfType<T>()` deprecated in 6.3 → `FindFirstObjectByType`/`FindAnyObjectByType`; warning not error | **Verified** (docs.unity3d.com/6000.3) |
| `GetBuiltinResource<Font>("Arial.ttf")` → built-in became `LegacyRuntime.ttf` ~2022.2; Arial lookup fails | **Medium-low** (forum only); test in owned template |
| `Input.GetAxis` needs legacy Input Manager (`activeInputHandler` old/both) else `InvalidOperationException`; check `ProjectSettings.asset` | **Medium** |
| Legacy `UnityEngine.UI.Text` still available in Unity 6 (TMP default) | Works |
| README: "Unity 2021+ (tested with LTS)"; API choices 2019–2021 era (John Lemon 2019) | — |

- Lesson: a transplanted UniGen agent would fail for non-architectural reasons unless given the same owned-template API knowledge as SceneLab's planner (note §5.2).

## 3. Reported evaluation and weaknesses (note §3)
**Reported (paper §4):**
- Games: Obstacle Run (Unity "Make Your Own Runner Game"); Coin Collection (Medium tutorial, Unity 6 Starter Assets); John Lemon's Haunted Jaunt (Unity Learn 3D Beginner 2019; third-party FBX + `Level.prefab`).
- Functional completeness: per-game matrix of interactions (e.g. "Ball - touch barrier - game over"), binary 1/0 on final executable: **15/15 (100.0%), 15/16 (93.8%), 17/19 (89.5%) → 47/50 = 94.0%** (note author's sum; paper "over 90%", README ">89.5%"). Failing 3 interactions not identified.
- Efficiency (Table 2): one undergrad CS student, >3 yrs experience, following official tutorials (**n = 1**): time **140 → ≤12 min (91.4% ↓, "P-Value <0.001")**; manual operations **75 → ≤5 (93.3% ↓, p "N/A")**. README "<12 mins".
- Paper claims "parallelized architecture" benefits — released code strictly sequential.

**Weaknesses (note §3.2):**
1. No ablation, no single-agent baseline; 4-role contribution unmeasured.
2. No run-to-run variance; no seed, failure rate, cost/token accounting, wall-clock breakdown.
3. Human-in-the-loop debugging inside measured system; #rounds, human descriptions, manual Editor edits unreported; "without manual intervention" contradicts workflow; "≤5 ops" accounting not shown.
4. Prompt = near-complete spec (ends "Each GameObject must clearly specify: name, create_type, ..."); evaluation matrix = same bullets → measures spec-following on self-authored spec.
5. Tutorial targets with public solutions; John Lemon scripts (`PlayerMovement`, `Observer`, `WaypointPatrol`, `GameEnding`) and `IsWalking` widely copied → contamination plausible **[inf]**.
6. Game-specific knowledge in "general" pipeline (reorder rules, patrol rules, debug snippet tuned to John Lemon).
7. Efficiency confounds: n=1 learner vs authors on own tool; p-value on single paired observation, no test named; no accounting of asset import, Unity start-up, compile waits, debug rounds.
8. No spatial/physical/visual assessment ("5-10 cube obstacles ... clear passage paths" never checked); no penetration, floating, reachability, line-of-sight, lighting, shadows; authors score, no blinded rater.
9. Reproducibility: no licence, outputs, matrix, logs, `UnityProject/`; needs `your_openai_key.txt`; one game hard-coded; fresh-checkout crash.
10. Venue unknown (preprint).
- Verdict: small, legible instance of *sequential-pipeline-with-human-critic* → good control.

## 4. Limitations, assets, models (note §4)
- Paper §5 limitations: sophisticated NPC behaviour trees; multiplayer synchronization. README adds "engine-agnostic by design".
- **Assets: no search, no Asset Store, no validation, no download.** `asset_info` hand-written dict (`models`, `map`, `animations: []` in prompt #3) of paths in a pre-prepared project (John Lemon: 3 FBX characters + `Level.prefab`). Model cannot check asset existence. `FIELD_TYPE_MAP` lacks `RuntimeAnimatorController` → how Animator Controller assigned is invisible (human or pre-set on prefab) **[uncertain]**.
- Models: GPT-4.1 all roles ("backbone can be configured ... flexibly"); Gemini-2.5 option; no vision used.

## 5. Lessons for Stage 3 (note §5)
### 5.1 UniGen failure modes → Stage 3 instruments (feeds 04_single_agent_failure_modes)
| # | UniGen behaviour | General failure mode | Stage 3 instrument |
|---|---|---|---|
| F1 | Blueprint once; DebugBot patches C# only | No execution feedback to planner → **plan drift** | A freezes spec after round 0; B+ planner sees `HardGateReport`. Metric **plan–artifact divergence**: hash planned spec vs built `hierarchy.json`; fraction of repairs patching spec (`ScenePatch`) vs code |
| F2 | LLM-guessed transforms; passage/width/camera unchecked | **No verification of spatial/physical/visual properties** | Existing: byte-recomputed hard gates (centreline length, wall contact, clearance, route end), 9 frame triplets + telemetry. Add: collision/penetration *during motion* (`wall_penetration_m`, `wall_contact_count`); shadow/lighting consistency over time (luminance ROIs at t0/10/20; shadow direction vs light direction from masks); placement validity (floating/penetration via bounds overlap EditMode test); reachability. Report **defects caught per verifier class** (compile-/play-/motion-/vision-visible) on seeded defects |
| F3 | Human pastes errors, authors score | **Human as only critic** | Functional + vision critics + meta-review; humans only for calibration (T11 blinded raters). Metrics: **human interventions per run** (must be 0, plan §6 *Human effort*); **critic recall vs human raters** on 12 calibration bundles |
| F4 | One blueprint, temp 0, one chain | **No diversity/branching/selection** | D–F: 3 initial candidates, immutable branches, bounded tournament. Report first-pass hard success **per initial candidate** and **any-of-three**, **winner-is-not-first-candidate rate**; add A-restart |
| F5 | Stateless calls; ReflectionHelper hides mismatches | **Context fragmentation → cross-component inconsistency**, silent binding failure | Typed `SceneSpec` `extra="forbid"`, allowlisted paths removes by construction; still count `MODEL_SCHEMA_INVALID`, one-shot repairs, `ExtensionValidator` rejections/candidate |
| F6 | One compile error blocks build; whole-file rewrites | **Error locality / blast radius**, regressions | `ScenePatch` JSON pointers, validate on copy, `extensions_enabled=false`. Metric **repair regression rate** (child fixes cited gate but worsens another, paired by lineage; plan §6 *Interaction behavior*) |
| F7 | Rules name JohnLemon/Ghost/Gargoyle | **Per-task prompt engineering as generality** | Freeze + hash prompts before outcomes; held-out prompts; no per-prompt edits; `Critique.prompt_template_sha256` in every bundle |
| F8 | One run/game, n=1, no failures/cost | **Evaluation without variance/denominators/cost** | Plan §6: all-run denominators, ≥3 generation seeds, observed US$ + worker-min incl. failed calls, paired differences, no significance claims on this benchmark |

- User's shadows-under-motion example = F2: UniGen can write light + positions, cannot check consequence under motion. SceneLab static evidence (`scenelab_evidence_summary.json`): lighting defect near/mid **1.0 → 89.6** (`mvp-demo-r5-F-lighting`); geometry **18 → 20 m**; motion **18 → 21 m**. Stage 3 job: extend gates/critics to motion-dependent properties and show which conditions catch them.

### 5.2 Fair "UniGen-like" control **[note author's design, building on plan]**
- Plan's A: "compile repair yes, within sequential chain; no rich execution feedback; no vision; no branching; no search; no ensemble"; "A receives compiler diagnostics to its debugging stage" (plan §6, §3 *Scheduler algorithm*).
- Structure: (1) Plan — goal compiler + planner, exactly **one** `SceneSpec`, one shot; (2) Implement — deterministic builder (UniGen Generation+Automation collapse here); (3) Execute — same executor, evidence, hard gates, final H+V assessor as all conditions; (4) Debug — sequential repair, up to `debug_descendants_per_root = 2`, sees only what a UniGen human would paste.
- **A0 (compiler-only, strict analogue):** `ErrorEvidence` for compile/import failures only (`stage`, `error_code`, sanitized `logs`); compiles-but-fails-gate candidates *not* repaired, recorded failed. Isolates "no runtime observation".
- **A1 (compiler + named failures):** + names of failed EditMode/PlayMode tests and gate check IDs, **no observed values** (no telemetry rows, hierarchy measurements, frames, luminance ratios, critique text).
- **B:** + full `HardGateReport` (observed vs expected) + telemetry summary to next planning cycle. Contrasts: **B − A1 = measured feedback; A1 − A0 = any runtime signal.** If budget forces one: **keep A1 as "A"** (more charitable, matches paper).
- A may see: prompt, its `GoalSpec`, own `SceneSpec`, compile/import errors, failed names (A1), own prior repairs, owned template API/asset catalogue docs given to all planners.
- A may not see: telemetry CSV, `hierarchy.json` measurements, frames (RGB/EXR/mask), luminance/`VisualGateReport`, vision `Critique`, other candidates/rankings, search results, meta-review, **final H+V assessor output** (plan §6: failure is recorded result, not invitation to add vision).
- **Equalisation:** same model (`deepseek-flash`, same effort/token caps per role), same shared-role prompts, same template/runtime/policy hashes, same wall/worker/inference caps, same 3-seed replay. Two views: **equal-cap** (primary) and **equal-spend** (D–F truncated to A's observed spend or worker-seconds).
- **A-restart (optional):** A1 restarts with new generation seed on failure, up to D's root count, selection by binary "passed H" only → separates sampling diversity from informed selection/refinement.
- Faithfulness caveats for report: A is UniGen-like in information flow/sequencing, not output surface (spec + owned builder vs C#; generated C# disabled until **T10** containment; if extensions enabled, A gets same path); uses treatment model not GPT-4.1 → *UniGen-architecture control, never reproduction of numbers*; A's debug is automatic → **stronger** than published UniGen (right direction); A gets same evidence and acceptance gates — comparison is about *what agents are told*, not *what is measured*.

### 5.3 UniGen ideas to adopt, made safe (feeds 03_agent_architecture)
1. **Blueprint shape** for multi-object scenes (PipeSpec/RobotSpec insufficient): per-GO schema isomorphic to hierarchy. Add `parent`, stable IDs for binding (not `GameObject.Find` by name), allowlists of component types + owned asset IDs (`EnvironmentSpec.owned_asset_ids`), unit/pipeline fields, `extra="forbid"`; immutable hashed candidates; repairs create child spec (fix for F1).
2. **Reflection binding → verifier**: EditMode test before capture asserting field exists, type assignable, referenced object exists → typed `GateCheck`; assign via `SerializedObject`/`SerializedProperty` (serialized, Undo-safe; high conf.). Consumers: future `GeneratedExtension`, Stage 3 blueprint binder.
3. **Standard patterns → owned tested library**, not prompt snippets. Existing: `RobotController`, `ChaseCamera`, `WallContactRecorder`, `TelemetryRecorder`. Add: waypoint/NavMesh wheeled controller, humanoid locomotion (animation-driven, kinematic per `limitations.md`), door/trigger volumes, light rigs with named anchors, camera rigs. Keeps compile failure out; focuses A–F on scene/property reasoning.
4. **Dependency order deterministic**: Python topological sort over reference graph; cycles → `SPEC_INVALID`.
5. **Primitive-first as debug tier + asset tier under allowlist**: Asset Store idea = retrieval role over pre-imported hashed catalogue (plan `SearchResult`: "search accepts no executable downloaded assets"); measure asset bounds/colliders once, store so placement gates stay byte-recomputable.
6. **Functional matrix generated from goal**: compile `GoalSpec.hard_constraints` into parameterised named tests; closes `limitations.md` gap ("hard gates are the family's, not the prompt's"; `evaluate_hard_gates` ignores compiled goal); prerequisite for held-out prompts in new environments.
7. **Coordinated multi-file fixes**: keep `MutationProposal.patches: list[ScenePatch]` ("one hypothesis, several atomic patches") — UniGen's one real strength.
8. **Simple auditable control**: A0/A1 as thin config of existing `RunPipeline`; add regression test "A sees nothing extra" (ledger: `rich_feedback` was once ignored so A behaved like B).

### 5.4 Experiments (feeds 06_evaluation_protocol)
- **E1 Information-flow ablation A0→A1→B→C**: vary only debugger/planner info. Primary: autonomous accepted completion rate, first-pass hard success. Secondary: repair efficacy per defect class, plan–artifact divergence (F1), repair regression rate (F6).
- **E2 Diversity vs selection**: A-restart ×3 vs D, equal candidate counts. Outcomes: any-of-three success, winner-not-first rate, cost per accepted scene.
- **E3 Critic recall on seeded motion-dependent defects** (compile and play "fine"): object intersecting robot path only after **t = 8 s**; light whose shadow direction contradicts a second light after robot turns; floating prop; occluded required view. Verifier ladder: compile-only (≈UniGen) / H gates / telemetry / single vision trajectory / 3 trajectories + meta-review. Direct test of user's shadows/collisions example.
- **E4 Variance and denominators**: ≥3 generation seeds/prompt, all started runs in denominator, failures + budget stops reported.
- **E5 Human effort**: 0 per-run interventions by construction; T11 calibration hours reported separately.
- All use machinery ledger marks implemented (A–F flags, exploration, critics, replay, bundles, harness). **Gate:** no real run accepted until V frozen (T11; `docs/status.md` blocker 3) → before that, report only H-only and critic-recall results, not accepted-rate comparisons.

## 6. Open questions (note §6)
1. #debug rounds / human description behind 47/50? (Contact listed lead: redacted@example.invalid.)
2. Which 3 interactions failed — spatial, logical or binding (F2/F5)?
3. ICSE 2026 header: acceptance or template? Treat as preprint.
4. Owned Unity 6.3 URP template: new Input System only? Does `Arial.ttf` resolve? Check `ProjectSettings.asset` + one-line EditMode test.
5. Allow A generated C# after T10 containment? If yes, all conditions get it; compile-failure rate becomes an extra outcome.
6. For new environments (humanoid/wheeled, indoor/outdoor), which hard gates can be compiled from prompt vs frozen per family? Without this, held-out prompts unevaluable.
7. Third LLM family for F ensemble worth cost, given 3 trajectories on one model share biases (`limitations.md`)?

## Appendix pointers
- `blue_pipeline.py` map (note App. A): helpers ≈24–283; `FIELD_TYPE_MAP`/`legalize_name`/`generate_field_code`/`get_required_usings` ≈285–337; Blueprint ≈339–403; Description ≈405–444; CSharp ≈446–546; Editor ≈548–629; reorder ≈631–705; DebugBot ≈707–780; debug loop ≈782–827; `run_full_pipeline` ≈829–957; `__main__` ≈959–969.
- Quotable numbers verbatim: note App. B (same as §3 above).
