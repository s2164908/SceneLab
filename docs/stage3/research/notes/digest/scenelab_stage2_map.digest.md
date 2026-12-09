# DIGEST — scenelab_stage2_map.md (SceneLab state at end of Stage 2)

Source note: `notes/scenelab_stage2_map.md` (~7,500 words). Based on repo documents dated **2026-10-05/06** (`scenelab_plan.md`, `scenelab_docs_status.md` = ledger that "wins on any disagreement", README/limitations, `scenelab_evidence_summary.json` @ commit `a60799ab…` of `s2164908/SceneLab_Prototype`, `scenelab_review.md`). Code was NOT inspected. **[inf]** = the note author's inference, not a source statement.

**Dating caveat (digest author):** the note predates the 24-run A/B (it lists T19 as "not started", note §9) and does not mention DEC-9. The project context says the A/B is done (A repaired 0/6 hard failures vs B 6/6; first-pass 6/12 both) and DEC-9 (evolution prompt leaked seeded-defect target constants) is a known confound. Use `scenelab_stage2_pm_report_2026-10-09.md` for later state.

**One-line state:** the mechanism is built and has run for real, but nothing has been accepted: V is uncalibrated (no human raters) and its interim rule makes every critic caveat a blocking disagreement. README: "No accepted real end-to-end result exists yet." (note §0)

---

## 1. Architecture (note §1)

| Layer | Facts | Status |
|---|---|---|
| n8n (T15) | `Webhook → ValidateInput → CreateRun → WaitForTerminalCallback → FetchResult → PresentArtifacts` + failed/stopped/operator branches; signed callbacks only to pre-registered `callback_id`s; does not own candidate state | JSON statically verified; n8n 2.41.6 boots; import/activation needs operator creds (U5). **n8n not in the loop** |
| FastAPI + PostgreSQL (T02/T05/T06) | PG authoritative, Redis transport only. Tables: runs, candidates (immutable, parent/root ids, update trigger rejects), jobs (fencing tokens), tasks, scheduler_leases, workers, artifacts (content-addressed), agent_invocations (RESERVED→SENT→SUCCEEDED/FAILED, INDETERMINATE on crash), critiques, rankings, events (unique run_id,revision), outbox, callback_deliveries, consumer_receipts (mig 0002), visual_gate_reports (mig 0003). Every change: idempotency key/immutable event id + transaction + permitted transition | Endpoints `POST /v1/runs`, `GET /v1/runs/{id}`, `/candidates`, `/events`, `/cancel`, worker claim/heartbeat/uploads/complete/fail, `/result`. **No scheduler daemon**: runs driven by `scenelab run` or `scenelab recover-run` |
| State machines | Run: CREATED→PLANNING→EXPLORING→REPLAYING→ACCEPTED; terminals FAILED, STOPPED_BUDGET, CANCELLED, NEEDS_OPERATOR. Candidate: PROPOSED→VALIDATED→QUEUED→EXECUTING→EVIDENCE_READY→CRITIQUED→ELIGIBLE/INELIGIBLE→RANKED→SELECTED/DISCARDED (ELIGIBLE = H pass; acceptance also needs V). Job: READY→LEASED→RUNNING→SUCCEEDED/FAILED/TIMED_OUT/CANCELLED; 30 s leases, 5 s heartbeats, monotonic fencing, 1 infra retry | |
| Unity workspaces (T00/T03/T04) | Baked hash-stable URP template (`UnityProject/`, URP 17.3.0, Test Framework 1.6.0, `template_sha256` in `config/runtime.lock.json`) copied to `E:\SceneLabRuntime\var\ws\<8-hex>`; Windows Job Object (kill-on-close, no breakaway, orphan check); 3 batch launches/job: build (`-executeMethod SceneLab.Editor.SceneBuildEntry.Build -sceneLabSpec … -sceneLabOut …`), EditMode, PlayMode (`-runTests`); GPU launches omit `-nographics`; `run_smoke` fails any change to Assets/Packages/ProjectSettings hashes | |
| SceneSpec → C# builder | Python writes `in/spec.json`, `in/episode.json`; `SceneBuilder.Build(SceneSpecDto)`: `PipeMeshBuilder` (81 rings / 80 tagged `PipeWall` colliders), owned `InspectionRobot.prefab` + `RobotController` (waypoint kinematics), `WallContactRecorder`, `TelemetryRecorder`, `ChaseCamera`, 3 cameras, lights per photometric model, saves `Pipe20.unity`. "No Python module or model writes Unity scene YAML" | |
| Evidence | Exactly **9 frame triplets** (1280×720 PNG + float linear EXR + label mask) from chase/interior_fixed/exterior_fixed at t=0/10/20 s; telemetry CSV (`step,sim_time_s,robot_x,y,z,robot_v_m_s,envelope_clearance_m,wall_penetration_m,wall_contact_count,goal_reached,frame_ms`), 0.02 s × 30 s → **1,501 rows**; Edit/PlayMode XML, `hierarchy.json`, `gate_report.json`, logs, `EvidenceManifest` (hashes, episode_inputs, hardware_profile; `simulated=true` rejected). Python verifier recomputes **14 hard gates** from bytes; Unity's own `passed` is diagnostic only | |
| Critics→evolution→ranking→meta-review (T09/T11/T13/T14) | Failed gates → functional critic; valid → vision critic; EvolutionAgent → `MutationProposal` of `ScenePatch` JSON-pointer ops applied to copy + revalidated; immutable children; D–F rank by Q + bounded pairwise tournament; F adds 3 vision trajectories + meta-reviewer | |
| Replay/bundle (T16) | Best replayed in fresh workspaces, seeds [11,22,33], EpisodeProtocol v1; ACCEPTED only if every seed passes recomputed H **and** stored complete V pass; else FAILED(REPLAY_FAILURE). `export_bundle` per-file + root hashed; `verify_bundle` offline, zero model calls | |

- Working CLI entry points: `run`, `defect-repair`, `reference`, `benchmark`, `export-bundle`, `verify-bundle`, `bundle-summary`, `recover-run`, `isolation-check`, `capture-calibration`, `rating-package`, `calibrate-vision`, `search-canary`, `model-canary`, `runtime-lock`, `unity-tests`, `execute-fixture`, `verify-evidence`, `verify-release`. Offline = simulated executor (`workers/simulated.py`); real = `--executor unity --live --budget-usd`.
- Tests (2026-10-05): **705 passed, 15 skipped, 0 failed (635 s)**; skips = 13 symlink/POSIX-signal, 1 two-worker isolation, 1 live calibration needing spend.

## 2. Agent roles today (note §2)

All roles: **DeepSeek V4 Flash** (`deepseek-flash`, Anthropic-compatible `https://api.deepseek.com/anthropic`); originally effort=max everywhere, several re-recorded at effort=high with larger caps after truncations (DEC-3, T18). Rates **US$0.30/M in, US$1.20/M out**. Calls via `ModelGateway.quote_call → reserve → generate_text|generate_vision`; 1 schema-repair retry inside reservation, 2nd failure = `MODEL_SCHEMA_INVALID`. Model concurrency 2.

| Role | Contract / behaviour | Conds | Model cfg | Status |
|---|---|---|---|---|
| Goal compiler | `compile(prompt)->GoalSpec` (hard_constraints with metric ∈ global hard-gate metrics; soft_preferences; uncertainties; `test_profile="pipe_v1"`; required_views) | all | high, 8192 (was max/4096, truncated) | VERIFIED + live 10-call calib: 0 truncations, max 4,524 out tokens, US$0.051 |
| Scene planner | `propose(goal, evidence_refs)->SceneSpec`; 1 initial spec A/B/C, 3 in D/E/F; deterministic fallback only if recorded `fallback=true` | all | 8192 | VERIFIED; live in run-r1-D (3 scenes all passed build/Edit/Play/H) |
| Implementation | `prepare(spec,parent)->ImplementationPlan`; bounded C# extension only for explicit hypothesis | all | — | PARTIAL: `extensions_enabled=false` → always deterministic builder |
| Functional critic | `inspect(goal, HardGateReport, EvidenceManifest)`; findings must cite verified evidence; "a model can never mark a failed gate as passed"; uncited blocking claims demoted; bad hash → ARTIFACT_INVALID | all (A: compiler-class only) | cap 2048→4096; **no model call when all gates pass** (fix from r1-D) | PARTIAL; repaired real geometry/lighting/motion defects |
| Vision critic | `inspect(goal, 9 labelled frames, NumericMetrics)`; ordinal 1–5: prompt adherence, expected-view robot visibility, composition, material plausibility; cited frame ids; evidence_sufficiency; decision. Luminance ratio below frozen min = deterministic cited finding that fails decision regardless of model | C,D,E (1); F (3) | high, 8192 | PARTIAL; **calibration BLOCKED (U6)** |
| Vision ensemble (`critic_ensemble`) | same frames/rubric, separate contexts + idempotency keys, cannot see each other; median + range; unresolved dissent = spread ≥ 2 or abstain/fail | F | ×3 | wired; 9 live trajectories in r5-F |
| Evolution | `mutate(parent, critiques, search_results)->MutationProposal` (kind debug/refine/explore, hypothesis, predicted_metric, before/target_value, patches, evidence_ids, search_result_ids); allowlisted JSON-pointer patcher; now told goal hard constraints + parent's current values | all (A: compile repair only) | high, 8192 (was max/4096, truncated motion repair) | PARTIAL; real patches: `/pipe/centreline/1/z` 18→20, entry-light raise, waypoint 18→21 |
| Debug children (policy) | `kind=debug` child from functional blocking findings; **≤ 2 debug descendants per root**; refinement cannot be relabelled to evade | all | — | verified (3rd denied in tests); real in r1-D, r6 |
| Search | `resolve(Question)->≤3 SearchResult`; allowlist `docs.unity3d.com`, `docs.unity.com`, `docs.n8n.io`; ≤ 2000-char excerpts; content hashes; private-address + per-hop checks; no executable downloads; 1 cited retrieval per concrete question, once per run | E,F | flash or deterministic query | unit VERIFIED (live canary 3 docs.unity3d.com hits); **`scenelab run --search` never run on a real bundle** |
| Pairwise ranker | `rank_round`; Q weights adherence 0.35, lighting contrast 0.25, visibility 0.20, composition 0.10, material 0.10; ordinal `(s-1)/4`; lighting `0.5*(min(1,exit/4)+min(1,near/1.5))`; ≤ 6 comparisons/round, ≤ 18/run, 1 reversed repeat/round, terminal tie/abstain; cannot admit failed-gate candidate | D,E,F | max, 1024 (obs 215–454) | PARTIAL; r5-F (both orders chose repaired child), r1-D (4+6 comparisons) |
| Meta-reviewer | `review(...)->continue/redirect/stop/replay`, unresolved_disagreements, next_focus; no budget increases or auto human approval; deterministic policy can only be stricter | F | max, 2048 (obs 365–553) | PARTIAL; 2 live calls (both `continue`) in r5-F; conflict canary open |
| Final visual assessor (frozen V) | same for A–F, separately budgeted; A/B don't get its outputs as feedback; 1 low-confidence reassessment/bundle | all | flash | interim rule only, uncalibrated |

- Non-LLM by design: Unity executor, evidence verifier (`verify_manifest`, `evaluate_hard_gates`, luminance), scheduler/pipeline (`orchestration/{pipeline,exploration,replay,bundle,recovery}.py`), budget permits, allowlisted patcher. Principle: "Agent recommendations are proposals… Critics, retrieved documents and model text cannot rewrite the run budget, security policy, hard gates or database state."
- **[inf]** SceneLab is already a *functional* MAS (split by function); no agent owns an object/sub-scene → the RQ's hierarchical-by-object variant must be built new in Stage 3.

## 3. A–F ladder (note §3)

| Cond | Compile repair | Rich exec feedback | Vision | Branching/tournament | Search | Ensemble/meta |
|---|---|---|---|---|---|---|
| A | yes (in sequential chain) | no | no | no | no | no |
| B | yes | yes | no | no | no | no |
| C | yes | yes | 1 traj | no | no | no |
| D | yes | yes | 1 | yes | no | no |
| E | yes | yes | 1 | yes | yes | no |
| F | yes | yes | 3 independent | yes | yes | yes |

- Compile repair within 2-debug-descendant limit; in A the only repair.
- `rich_feedback` (B+) exposes hard-gate results + telemetry metrics to next planning cycle. **Ledger: until a fix the pipeline ignored the flag, "so A behaved exactly like B"** — key A/B implementation detail.
- D+: 3 initial candidates, ≤ 3 children/round from top parents; stop at 3 rounds, 12 candidates, or 2 rounds improving < 0.02; "A–C never use the tournament" (test).
- E+: search port injected; children may cite only retrieved results. F: 3 trajectories/candidate, meta-review once per continuing round.
- A = "controlled sequential baseline inspired by UniGen, not a byte-for-byte implementation… or a reproduction of its published success percentages". Executor, evidence schema, hard gates identical A–F; flags control evidence exposure.
- Equalisation (§6): identical prompt/initial-scene policy and seeds; same single-job concurrency; equal worker/inference/wall caps; same final H+V and 3 replays; condition order randomised per prompt/replicate, eval seed **20261004**; search caches cleared/warmed identically.
- Actually run (at note date): B-era repairs r2–r4 (then "F" = B + one vision critique); real F r5-lighting and r6-motion; real D r1. "No D, E or F comparison, and no A to F comparison, exists." E never run with live search.

## 4. Benchmark family `pipe_v1` (note §4)

- Fixture `pipe20.json`: straight centreline (0,0,0)→(0,0,20), inner r 1.0 m, 32 radial × 80 axial, wall 0.05 m, `dark_steel_v1`, `segmented_convex` colliders; robot `inspection_robot_v1` spawn z=1, envelope r 0.25 m, waypoints z 1→21, max 1.0 m/s, `waypoint_v1`, headlight 120; lighting EV 0, auto-exposure off, entry proxy 800, ambient 0.02; cameras chase / interior_fixed (z=2) / exterior_fixed (z=23, yaw 185°), 60° FOV, 1280×720, t=0/10/20; env `maintenance_yard_v1`, `concrete_v1`, sun 1.0, `owned_asset_ids=[]`. Tags: PipeWall, GroundSupport, RobotBody, RobotWheel, ExitZone.
- Seeded defects (T18, labels hidden): `geometry_short_pipe` (end z 18 not 20); `lighting_no_entry` (proxy 0 not 800); `motion_short_route` (last waypoint 18 not 21). `engineering_v1.jsonl` = clean + 3. `heldout_v1.jsonl` = 10 *draft* prompts, "variations of that one task".
- Motion: kinematic waypoints; no wheel-ground physics, slip, sensing, control loop; "motion repair" = moving a waypoint; contact via capsule envelopes. Timestep 0.02 s frozen gate (tol 1e-6).
- Lighting: URP light proxy (inward spot for daylight spill + sun + flat ambient); photometric model maps unitless intensities with 2 constants; "not physically based"; new pipeline needs new constants + calibration. Builder v2 added shadows (`InteriorIsShadedFromTheSun`), 3 emissive robot lamps, `2^EV` exposure on EXR+PNG, occlusion-aware masks, synchronous shader compilation.
- **14 hard gates H**: compiles; 0 missing scripts; required objects/components; EditMode+PlayMode named tests pass; pipe length 20.0 ± 0.05 m; robot z ≥ 20.5 m within 30 sim s; `wall_contact_count==0`; max penetration ≤ 0.01 m; envelope clearance ≥ 0.05 m; 0 unhandled exceptions; complete evidence (9 frames, 1,501 finite rows, tests executed). Engineering thresholds, not from papers.
- **Critical limitation:** "The hard gates are the family's, not the prompt's" — `evaluate_hard_gates` ignores the compiled goal; `Constraint.metric` limited to global gate metrics → `scenelab run` only for pipe-family prompts.
- **V (frozen after S4 calibration — not done):** interior-fixed masked linear-HDR median ratios exit/mid ≥ 4.0 and near-opening/mid ≥ 1.5 over t0/10/20; luminance 0.2126R+0.7152G+0.0722B; ROIs mid z 8–12, opening z 17–20, outdoor ground z 20–24 → widened to z 20–33 (**amendment 1**); denominator floor 1e-4; < 100 px = unmeasurable; VLM adherence + visibility ≥ 3/5; medium/high sufficiency with cited frames; no unresolved disagreement/abstention. Expected visibility: chase t0/10/20, interior t10/20, exterior t20.
- **V calibration status:** numeric half holds (reference exit/mid 102.7, near/mid 67.7; lighting defect near/mid 1.0). Rubric half: 12 real calibration scenes (4 acceptable, 4 lighting defects, 4 camera/exposure defects) captured; blinded package + `calibrate-vision` exist; **zero human ratings**. Interim rule passes 0/4 acceptable. **Amendment 2** (critic's own caveats don't block) → 3/4 acceptable but also 4/8 defective (both ±3.5 EV exposure defects, scored 4/4/3/3 and 4/4/4/4, invisible to ratios; plus 2 mild lighting variants). Repeat run flipped 1 decision, ordinals moved ≤ 1 point. Ledger: need absolute exposure criterion or stricter rubric; absolute radiance medians separate cases (exit 0.241 vs 2.73/0.021/0.018/0.56; mid 0.0023–0.0027 vs 0.027/0.0002/0.046).
- EpisodeProtocol v1: `python_random_mt19937_v1`; lateral x ∈ [-0.05,0.05] m, yaw ∈ [-2,2]°, lamp gain ∈ [0.95,1.05]; geometry/vertical pose fixed; drawn in Python in that order; Unity doesn't resample; seeds [11,22,33]; "a screening check, not a reliability guarantee".
- **[inf]** 9-frame capture set hard-coded in manifest ("exactly nine entries"), verifier, capture profile, vision prompt → any new family hits it immediately.

## 5. Outcome metrics & statistics (note §5)

1. Autonomous accepted completion = accepted / all started runs (H + same frozen V on all 3 replays).
2. First-pass hard success; D–F report "any initial candidate" and per-initial-candidate rates (avoid hidden multi-try advantage).
3. Soft quality: metric vector, Q, blinded calibrated human rating of balanced subset; invalid candidates can't count — currently **unmeasured**.
4. Repair efficacy: before/after delta + proportion repaired incl. non-repairs (motion = arrival/reach; geometry = length/validity; lighting = opening/mid ratio + blinded visual score).
5. Compute efficiency: US$ incl. failed/repair/ranker/ensemble calls, tokens, worker-min incl. retries/replay, wall time, quality per $ and per worker-min; capped + uncapped.
6. Interaction behaviour: candidates, child kinds, debug depth, rounds, searches, comparisons, critic disagreement, meta actions; lineage-paired deltas.
7. Human effort: interventions, calibration time; manually edited scene ≠ autonomous success.

- Stats: paired prompt/replicate differences + descriptive; 10 prompt blocks (or preregistered 5-prompt fallback) × 3 replicates; CIs only by resampling whole blocks, exploratory; **no significance, broad generalisation, or 3-seed reliability claims**; report B−A … F−E marginals with cost and interactions; successive ablation ≠ isolated causal effect.
- Prereg: freeze 10 prompts, model ids, temperature, prompts, rubric, rates, template, hardware, policy hashes before held-out outcomes; choose 90-run fallback before pilot outcomes; never drop only expensive/unsuccessful condition; null/negative results publishable with raw artifacts.
- **[inf]** Ladder is successive, not factorial (§8 lists factorial critic/search study as follow-up). Stage 3 "why multi-agent" likely needs factorial/leave-one-out cells; `ConditionConfig` flags are independent booleans → feasible.

## 6. Hardware, budget, licence (note §6)

- Worker: Lenovo Legion 5 82JU, Ryzen 7 5800H, 16 GB, RTX 3060 Laptop 6 GB, driver 546.30, **Windows 11 Home** (no Sandbox/Hyper-V), external SSD E:; also hosts PostgreSQL 16.15, Redis 7.4.11 (Docker/WSL2), n8n 2.41.6, API.
- Unity 6.3 LTS `6000.3.25f1`, URP 17.3.0, TF 1.6.0, **Personal, one seat**, D3D11. One Unity job at a time; `concurrent_worker_allowance=1`; two-worker isolation BLOCKED.
- n8n Assistant also uses DeepSeek key **outside** per-run caps.
- `BudgetLimits`: candidate_cap 12, debug_descendants_per_root 2, exploration_rounds 3, wall_time_s 3600, inference_usd 10, unity_worker_s 2700 (45 min incl. replay), model_concurrency 2; callers may lower, raises need operator policy.
- DEC-2 timing: job_timeout_s 165; replay reserve 180 s each; 15 × 180 = 2700. S0 cold **149.984 s** / warm **70.219 s** (EditMode+PlayMode+capture); peak RSS 4.24 GB cold / 2.79 GB warm; VRAM ≈ 0.9 GB; warm persistent workspace PlayMode-capture only ≈ 30 s vs ≈ 160 s cold full.
- Observed real runs: r1-D 10 jobs / 34 calls / US$0.188 / 51.0 min; r5-F-lighting 5 / 17 / $0.127 / 20.8 min; r6-F-motion 6 / 19 / $0.122 / 28.2 min; r3-geometry 5 / 7 / $0.057 / 17.4 min.
- Storage: `LocalArtifactStore` at `E:\SceneLabRuntime\var\store` (DEC-1); raw evidence 14 days; accepted bundles until manual deletion; no off-machine copy.
- Plan: worker-second cap binds before candidate cap at 180 s; US$10 far from binding. **[inf]** Full 12-candidate 3-round run + replay ≈ 15 jobs × 70–165 s + sequential model latency → **60-min wall cap is the binding constraint**; bigger scenes/asset import/longer physics reduce candidates per run or force cap increase.
- DEC-6 host config accepted but "not verified" (symlink WinError 1314).

## 7. Out of scope today (note §7)

| Exclusion | Reason | Stage 3 relevance |
|---|---|---|
| HDRP | photometric constants + V thresholds URP-specific; `render_pipeline="URP"` literal | **[inf]** keep URP; URP has real-time shadows |
| ROS | not needed; planner records ROS requests as uncertainty (T07 test) | robots use Unity-internal controllers |
| Arbitrary third-party assets | hash-stable template; owned material allowlist; fixed `owned_asset_ids`; `prefab_id="inspection_robot_v1"`; no executable downloads; cold import on external SSD = risk R4 | **biggest deliberate contract break** (Asset Store RQ) |
| Generated C# | DEC-4: Win Home, no Sandbox; T10 layered containment (low-priv account, firewall, NTFS ACLs, Job Object) not probed; "Roslyn allowlists or validator tests alone do not pass this gate" (G1). `tools/ExtensionValidator` works: ≤ 200 lines, ≤ 10,000 bytes, bans IO/Net/Process/reflection/unsafe/threading/Editor | physics/humanoid controllers must be owned template code |
| Direct `.unity` YAML | determinism + DTO round-trip test | agent edits via typed spec→builder or new typed ops |

Also not present: scheduler daemon (`scenelab scheduler`/`worker` future), n8n loop, second worker, in-flight editor kill on cancel, recovery HTTP endpoints, S3/off-machine storage.

## 8. Real-run evidence (note §8)

- Builder v1 `artifacts/mvp-demo`: geometry repaired, H pass, V fail (exit/mid 0.863, near/mid 1.214) — pipeline defects (silhouette masks, flooded scene); superseded.
- Builder v2, 2026-10-05: r2-geometry, r3-geometry, r4 (all 3 classes), r5-F-lighting; "Six real runs cost US$0.34"; geometry repaired 3×, lighting 1× (near/mid **1.0 → 89.6** in F: 3 vision trajectories flagged, evolution raised entry light, ranker preferred child both orders); motion failed once (4096 truncation).
- 2026-10-06 r6-F-motion: 18.0 → 21.0 m via 1 debug child with a refine child ranked above; 19 calls, $0.12, 28 min; 2nd exploration child denied (off-allowlist pointer).
- 2026-10-06 run-r1-D: first real prompt run; 3 planner scenes all pass H; ranking 4 comparisons; 3 refine children, one broke route end (21→20) and was repaired by debug child; 2nd ranking 6 comparisons chose refinement whose vision went fail→pass, Q **0.60→0.76**; 10 jobs, 34 calls, $0.19, 51 min, verified bundle.
- **Acceptance 0.** V abstained/failed every replay ("21 so far" README; 15 in earlier ledger). Evidence JSON: all 4 runs FAILED, accepted false, all visual_gates abstain, `repaired:false` despite metric moves (lighting 1→89.6 vs 1.5; motion 18→21 vs 20.5; geometry 18→20 vs 20). **[inf]** `repaired` tied to acceptance → mechanism repair 4/4, accepted repair 0/4.

**13 defects found only by real runs (none caught by 705 offline tests):** (1) silhouette masks — ground label overwrote 6,238 interior-wall px/frame, exit band shrank to 8 px; (2) flooded scene (raw URP intensities, unshadowed sun, proxy wrong end), interior brighter than exterior; (3) async shader compile → negative radiance on emissive lamps frame 1; (4) timestep tol 1e-9 below float32 round-trip of `Time.fixedDeltaTime`; (5) two verifier label-set copies hard-coded 0..5, rejected `SUPPORT_DECK=6`; (6) vision critic got 9 anonymous images, no prompt; (7) flat-lit scene passed because only critic *decision* triggered refinement (ratio now deterministic finding); (8) ranker reversed repeat didn't swap sides; (9) evolution 4096 cap truncated motion repair, goal compiler 4096 truncated; (10) EditMode test asserted fixture's own scene id/segment counts → no planner scene could pass; (11) functional critic abstained when nothing failed, ranker read as decision; (12) evolution never told goal constraints (refine moved route end below length); (13) builder v1 ignored episode lamp gain → replays identical.

**Risk implications [inf]:** offline simulated executor verifies control flow, not physics/photometry/prompt semantics → every new capability needs a real-run discovery phase, expect similar defect rate; V calibration is the single blocker for metric 1 in any family → calibrate early OR primary outcome = H + measured deltas + blinded human ratings, V descriptive; defects 6, 11, 12 are "agent not given needed information" — ready case material for "why multi-agent"; r5-F lighting is the only real repair that *required* vision (offline 24-slot: A/B "neither repairs the lighting defect"); runs cheap ($ ≤ 0.19) but 17–51 min each → throughput-bound on one worker.

## 9. Planned-but-unrun experiments (note §9)

| Experiment | Design | Envelope | Status at note date |
|---|---|---|---|
| Engineering A/B (T19, S6) | 4 fixtures × seeds [11,22,33] × {A,B} = 24 runs | ≤ 24 run-hours; ≤ US$240; 18 worker-h at 45-min cap (G4) | Offline 24-slot in 85 s: A 3/12 (clean only), B 9/12 (+geometry, motion), neither lighting — "a check of the harness… not a real A/B result". Real run needed G4. *(Context says now done — see caveat.)* |
| Held-out A–F pilot (opt. S7–S8) | 10 prompts × 3 seeds × 6 = 180; prereg fallback first 5 prompts = 90 | 180: US$1,800, 180 run-h, 135 worker-h; 90: US$900, 90 run-h, 67.5 worker-h; assumed 2 workers × 80 worker-h/wk = 160 over 2 wks; admission = S6 p90 worker-s/run + 20%; 2 optional weeks of 8 + 2 person-days | PENDING; prompts draft (freeze needs T11 rubric hash + real timing estimate); E needs live search; `run` must generalise; blinded rating unbooked; separately opted in |
| Defect-repair repeats (T18) | each class under F on builder v2 | cents, ≈ 20–30 min | geometry ×3, lighting ×1, motion ×1; repeat of each still to run |
| E/F live search | `run --search` real bundle | 1 retrieval/question, ≤ 3 results | never run |
| F conflict canary (T14) | conflicting critiques | — | open |
| T10 containment probes | low-priv, firewall, ACL, egress-blocked render | needs elevation | not run |
| Two-worker isolation (T17) | 2 simultaneous fixtures, cross-kill | 2nd GPU + seat | BLOCKED |
| Colleague clean replay (T20/G5) | documented replay | 1 person, 1 seat | not done |

**[inf]** One-worker throughput: 90 runs ≈ 25–75 worker-h, 180 ≈ 50–150 h; at 20–25 attended h/wk → full pilot alone 3–6 calendar weeks; plan's 2-worker/160-h assumption does not hold.

## 10. Inherit / extend / decide (note §10)

**10.1 Must inherit:** evidence-first invariants (PG sole authority; immutable lineage; reserved/ledgered calls; byte-recomputed gates by non-model code; simulated evidence rejected; all-run denominators; prereg; offline-verifiable bundles); role contracts `Critique`, `Finding`, `MutationProposal`, `ScenePatch`, `ComparisonRecord`, `RankingDecision`, `MetaReviewDecision`, `InvocationContext` (generic; only metric vocabularies family-specific); A–F harness (`ConditionConfig`, `benchmark`, resumable fsynced ledger, randomised blocks, seed 20261004); replay rule + EpisodeProtocol; budget machinery (permits under run-row lock, worker-second feasibility, `BUDGET_EXHAUSTED` naming binding cap); limitation discipline (`v_calibrated=false`, release-verified limitations page).

**10.2 Must extend:**

| Point | Today | Stage 3 change |
|---|---|---|
| SceneSpec | v1.0, `extra="forbid"`, URP literal, mandatory `PipeSpec`, robot/controller/env literals, fixed `owned_asset_ids`, `extension` ref; 39–43 JSON schemas in `schemas/v1/`; additive changes | `schema_version="2.0"` family-parametrised: typed object list (placement, scale, material, physics role); robot prefab/controller catalogue (wheeled, humanoid); lights as posed list; `assets` section with provenance (store id, licence, hash); keep bounds + finite-float validation |
| C# builder | `SceneBuilder`, `PipeMeshBuilder`, `SceneInspector.Inspect()`, `RobotController.Configure/Step`, fixed tags, `EvidenceCapture`, fixed test names (`unity_io_contract.md` §6) | per-family modules (room shell, props, outdoor terrain/yard), prefab catalogue loader, physics controller, per-family inspectors (placements, contacts, shadow coverage), generalised tests |
| Hard gates | frozen `pipe_v1` | `test_profile` registry (e.g. `room_v1`, `yard_v1`) with goal-derived params, still non-model; prompts learn new metric names |
| Capture | 9 frames, 3 cams, t 0/10/20, fixed labels/columns | per-family capture profiles, verifier keyed by profile hash; physics telemetry (contact forces, body/joint states), per-object pose tracks |
| Critics | luminance ROI metrics; 4-dim rubric | deterministic shadow presence/direction consistency (masks + light poses), inter-object penetration, placement satisfaction; family rubrics; **motion-aware critic** over pose tracks (RQ's shadows/collisions in motion) |
| Mutation allowlist | JSON-pointer replace on allowlisted paths | per-schema allowlists; typed add/remove-object op; show allowlist to evolution prompt |
| Asset pipeline | owned allowlist, baked template | **asset admission outside run path**: operator-reviewed catalogue baked into new template version (new `template_sha256`, new S0 gate + cold/warm timing), licence/provenance records; search role may *propose* Asset Store/OSS entries that never enter a run until admitted |
| Extension containment | validator ready, disabled | run T10 probes with elevation / move to VM-Linux host / keep off |
| Model gateway | `ModelPort`, `config/models.lock.json`, provider-neutral | 2nd family = lock edit + adapter + price table; F ensemble could mix models |
| Workers | allowance 1, local store | licence decision, isolation run, shared store (S3 adapter exists, tested with moto) |
| n8n / human | presents only; NEEDS_OPERATOR for licence/runtime/security | Co-Scientist-style expert steering must be budgeted + logged (counts as human effort) |

**10.3 Must decide (open decisions):**
1. **New families (indoor room, outdoor yard):** schema v2, builder modules, gate sets, capture profiles, and a new per-family V with own calibration + raters. Decide if primary outcome = H-only acceptance + blinded human rating, V descriptive.
2. **Physics motion:** owned C# controller; replay-determinism check (PhysX same-machine determinism plausible but never measured — **[inf, medium confidence]**); new telemetry; longer sims vs 165 s timeout; new gates (slip, tip-over, contact forces); decide hard vs soft behaviours.
3. **Humanoid/wheeled robots:** prefab catalogue; animation/articulation (`ArticulationBody`/`WheelCollider` in Unity 6 — **general knowledge, NOT verified in sources**); owned primitives vs imported assets; new visibility profiles.
4. **Third-party assets:** licence/redistribution review before bundles; admission workflow separate from runs; template re-bake per catalogue version (hash + timing); imported packages with scripts treated as generated code under T10; who searches (E/F role vs offline curation agent) and which domains (operator-controlled allowlist, "not a model command").
5. **Generated C#:** (a) probes with elevation, (b) sandboxed host, (c) keep off — (c) compatible with every RQ if creative surface is the typed spec.
6. **Second model family:** vision-capable provider, price table, cap recalibration, budget; pays off only for F-ensemble independence and "single strong agent vs many small agents" ablation.
7. **Second worker / scheduler daemon:** licence (Personal one seat per machine as used), hardware, isolation experiment, finish `scheduler`/`worker`; else bounded by one laptop's attended hours.
8. **V calibration:** book 2 raters for existing 12 bundles, ratify amendments 1 + 2 + absolute exposure criterion *before* new families; else Stage 3 reports H + deltas + blinded ratings only.
9. **"Why multi-agent" design:** add leave-one-out cells (F−search, F−ensemble, D with 1 planner candidate, single-prompt **monolithic agent** doing compile/plan/critique/mutate in one context) under same flags + caps; make the 13 real-run defects documented failure-mode case studies.

**10.4 Read-out:** trustworthy single-family system (20 m pipe, kinematic owned robot, 3 fixed cameras, URP light proxy, 14 byte-recomputed gates, A–F ladder, offline-verifiable bundles); repaired every seeded defect class on real Unity at cents/run; never accepted (V uncalibrated); throughput-bound (17–51 min/run, one editor, 60-min cap); contract-bound to pipe (gates, V, capture, schema, template hash, asset catalogue). Recommendation: **version contracts** (schema v2, test-profile registry, capture-profile registry, template catalogue versions) rather than loosen; decide up front whether Stage 3 acceptance = H + V or H + human rating.
