# DIGEST: single_agent_failure_theory.md ("why a single agent is insufficient")

Source: `notes/single_agent_failure_theory.md` (~9.5k words). Feeds mainly 01 (hypotheses), 04 (failure taxonomy/ablations), 06 (confounds/stats), 02 (Nature-paper methods), 08 (story). Confidence flags as in note: **V-abs** = arXiv/publisher abstract fetched; **V-html** = paper body fetched; **Sec** = secondary/search summary, re-check before manuscript; **Rec** = recalled, not re-verified. **[inf]** = note author's inference. SceneLab facts come from planning docs + PM report 09 Oct 2026 + `scenelab_stage2_map.md`.

## 0. Framing (note §0)
- UniGen (arXiv:2509.26161, V-abs) calls *itself* "first end-to-end coordinated multi-agent framework" (4 agents: Planning, Generation, Automation, Debugging); SceneLab plan §6 calls A a "controlled sequential baseline inspired by UniGen". => role-prompt count is NOT the variable [inf].
- Four variables that actually differ A->F [inf]:
  1. **Grounding of feedback** (A: compiler diagnostics only; B+: hard-gate results + telemetry; C+: frames).
  2. **Independence of verification** (separate critic context, must cite evidence; "a model can never mark a failed gate as passed").
  3. **Breadth + selection** (multiple immutable candidates with lineage; hard gates first, then Q + pairwise tournament) (D+).
  4. **Cross-round memory/steering** (meta-review; cited external search) (E, F).
- "Single agent" = one inference context that plans, implements, judges, repairs its own work.
- Six SceneLab mechanisms (execution feedback, independent critic, branching/tournament, search, ensemble/meta-review, role decomposition) each bet on one of four failure reasons M1-M4 (§2). Stage 3 job: make each bet falsifiable.

## 1. Evidence by theme (note §1)

### 1.1 Self-verification limits vs grounded critique (§1.1) -> M1
| Source | Finding | Flag |
|---|---|---|
| Huang et al. ICLR'24 2310.01798 | intrinsic self-correction fails; performance "even degrades" | V-abs |
| Stechly/Marquez/Kambhampati 2310.12397 | GPT-4 no better at verifying than solving graph colouring; critique content "largely irrelevant"; gains = correct answer in top-k + external verifier | V-abs |
| Stechly/Valmeekam/Kambhampati 2402.08115 | Game of 24, colouring, STRIPS: collapse with self-critique, gains with sound external verifier; re-prompting with verifier keeps most benefit | V-abs |
| CRITIC (Gou) ICLR'24 2305.11738 | self-correction works when tool-grounded | V-abs |
| Self-Refine (Madaan) 2303.17651 | ~20% abs gain, 7 tasks; [inf] gains on style/preference tasks, not hidden-ground-truth | V-abs |
| Reflexion (Shinn) 2303.11366 | 91% pass@1 HumanEval, uses unit-test execution; [inf] evidence FOR execution-grounded repair | V-abs |
| Song "Mind the Gap" ICLR'25 2412.02674 | generation-verification gap; scales monotonically with pretraining flops | V-abs |
| Saunders 2022 2206.05802 | models hold knowledge they can't articulate as critiques | V-abs |
| Lightman 2305.20050 | separate process verifier: 78% on MATH subset | V-abs |
| Panickssery/Bowman/Feng 2404.13076 | self-preference bias; linear corr. with self-recognition | V-abs |
| Zheng MT-Bench 2306.05685 | position, verbosity, self-enhancement biases | V-abs |
- Nature papers: Co-Scientist — search access for Reflection agent prevented hallucinated implausible hypotheses (paper2 line 96). Robin — bare o4-mini replacing literature agents: **44.5 ± 6.37%** refs hallucinated vs none with tool agent (paper3 line 138). AI Scientist — failure modes incl. incorrect implementations, experimental errors, hallucinated citations; authors "manually filtered the most promising outputs at each stage" (paper1 lines 86, 97).
- SceneLab: A vs B first-pass 6/12 each; hard-failure repairs **0/6 vs 6/6** (PM report slide 7) = Stechly pattern. Prediction [inf]: A+self-review w/o new evidence won't reproduce B, may degrade.

### 1.2 Compounding error, context degradation, forgetting (§1.2) -> M2
- Ross/Gordon/Bagnell AISTATS'11 1011.0686 (V-abs): non-i.i.d. sequential prediction; O(T²ε) cost (Rec).
- Sinha "Illusion of Diminishing Returns" ICLR'26 2509.09677 (V-abs): long-task failures are execution failures; "self-conditioning effect" (errors in own context -> more errors); scaling doesn't remove; thinking helps.
- Liu "Lost in the Middle" TACL'23 2307.03172 (V-abs).
- Chroma "Context Rot" Jul 2025 (V-page): 18 models; unreliable as length grows even on simple tasks; one distractor hurts; coherent haystacks worse than shuffled; LongMemEval focused **~300-token** prompts beat **~113k-token** prompts.
- τ-bench 2406.12045: gpt-4o <50% tasks, pass^8 <25% retail. WebArena 2307.13854: GPT-4 14.41% vs human 78.24%. SWE-bench 2310.06770: Claude 2 1.96% of 2,294 issues. (V-abs)
- METR Kwa NeurIPS'25 2503.14499: 50% time horizon ~50 min (Claude 3.7 Sonnet), doubling ~7 months. Ord 2505.05115: constant per-minute failure rate -> exponential decay with task length. (V-abs)
- Anthropic "Building effective agents" Dec 2024 (V-page): higher costs, compounding errors.
- SceneLab [inf]: scene = conjunction of constraints -> Ord model applies. Observed defect 12: refinement child moved route end 21->20 m, broke length because evolution "was never told the goal's constraints"; fixed by telling it hard constraints + parent's current values. Supported counters: immutable candidates, re-verify every gate on every child, short role contexts.

### 1.3 Mode collapse; sampling + selection (§1.3) -> M3
- Self-Consistency 2203.11171: +17.9% GSM8K, +11.0% SVAMP, +12.2% AQuA.
- Large Language Monkeys 2407.21787: coverage log-linear over 4 orders of magnitude; SWE-bench Lite DeepSeek-Coder-V2 15.9% (1 sample) -> 56% (250); without automatic verifier, voting/RMs plateau beyond several hundred samples.
- Snell 2408.03314: compute-optimal >4x better than best-of-N; can beat 14x larger model; depends on difficulty.
- More Agents (Li, TMLR) 2402.05120: scales with agent count, correlated with difficulty. MoA 2406.04692: 65.1% AlpacaEval 2.0 vs 57.5% GPT-4o.
- Chen "Are More LLM Calls All You Need?" 2403.02419: Vote/Filter-Vote non-monotone (up on easy, down on hard) — central caveat: unverified aggregation non-monotone.
- Verbalized Sampling 2510.01171: typicality bias; 1.6–2.1x diversity. Liang EMNLP'24 2305.19118: Degeneration-of-Thought (DoT). (all V-abs)
- Co-Scientist (paper2 lines 100–113): Elo rises across 10 compute buckets, 203 goals, "no evidence of performance saturation"; Evolution "does not modify or replace existing" hypotheses -> must compete in tournament. Caveat: Elo is auto-evaluation; authors call for more objective metrics (line 204).
- SceneLab predictions [inf]: (1) N independent planners > N sequential retries in coverage + diversity (DoT predicts cosmetic re-emission). (2) Hard gates recomputed from bytes => favourable side of Brown for hard validity; LLM judges => soft quality should plateau/non-monotone. Measure both curves separately.

### 1.4 Role specialisation: claims and critiques (§1.4)
- Frameworks (V-abs): MetaGPT 2308.00352 (SOPs vs cascading hallucinations); ChatDev ACL'24 2307.07924 (chat chain, communicative dehallucination); CAMEL 2303.17760 (role flipping, loops — body Rec); AgentVerse 2308.10848; AutoGen 2308.08155; Magentic-One 2411.04468 (lead agent re-plans; competitive on GAIA/AssistantBench/WebArena).
- Critiques: MAST (Cemri NeurIPS'25 2503.13657, V-html v3): gains "often minimal"; failure rate **41%–86.7%** across 7 MAS. Kapoor "AI Agents That Matter" TMLR 2407.01502 (V-abs + Sec): simple Retry/Warming/Escalation match LATS/Reflexion on HumanEval; LATS >50x cost. Kim et al. "Towards a Science of Scaling Agent Systems" 2512.08296 (**Sec**, Google blog Jan 2026): 180 configs; centralised +80.9% on parallel Finance-Agent; every MAS variant −39 to −70% on sequential PlanCraft; independent MAS amplify errors up to **17.2x**, centralised **4.4x** (orchestrator = validation bottleneck); predictor picks right architecture 87% of unseen tasks.
- SceneLab [inf]: parallelisable parts (alternative layouts, frame critique, doc fetch) vs strictly sequential (repair->re-run). Prediction: MAS gains in first-pass coverage, defect detection, selection; NOT in per-repair chain. Hierarchical-by-object without central validator = 17.2x hazard.

### 1.5 Debate (§1.5)
- Positive (V-abs): Du 2305.14325; Khan 2402.06782 (asymmetric info: judges 76% LLM / 88% human vs 48%/60% baselines); Kenton 2407.04622 (debate > consultancy; mixed without asymmetry); Liang (counters DoT; judge may be unfair; moderate tit-for-tat). Co-Scientist: debate prompt in Ranking improved ranking, reduced positional bias (line 96).
- Negative: Smit "Should we be going MAD?" 2311.17371 (V-abs) not reliably better than self-consistency, hyperparameter-sensitive; Wang "Rethinking the Bounds" 2402.18272 (V-abs) single strong prompt ≈ best discussion; Choi "Debate or Vote" NeurIPS'25 2508.17536 (**Sec**) majority voting explains most MAD gains; debate = martingale; SPP 2307.05300 (V-abs) persona synergy only in GPT-4.
- Recommendation [inf]: **do NOT add a debate stage.** Keep pairwise comparison over measured evidence + independent sampling/median (F ensemble). Test 3-trajectory median vs 1; ranker vs blinded humans (only escape from martingale objection). Defect 8: ranker's reversed repeat did not actually swap sides.

### 1.6 MAS failure taxonomy — MAST (§1.6)
- 150+ traces, 7 frameworks (MAST-Data later 1600+), κ = 0.88, 14 modes, 3 categories (note's sums from paper; secondary sources quote 41.77/36.94/21.30 — re-check vs dataset):
  - **Spec/system design ~44.2%**: disobey task spec 11.8, disobey role spec 1.5, step repetition 15.7, loss of conversation history 2.8, unaware of termination 12.4.
  - **Inter-agent misalignment ~32.4%**: conversation reset 2.2, fail to ask clarification 6.8, task derailment 7.4, information withholding 0.85, ignored other agent 1.9, reasoning–action mismatch 13.2.
  - **Task verification ~23.5%**: premature termination 6.2, no/incomplete verification 8.2, incorrect verification 9.1.
- Interventions modest: ChatDev CEO final say +9.4%; high-level objective verification +15.6%.
- SceneLab defect -> MAST mapping [inf]: vision critic got 9 anonymous images, no prompt (information withholding); functional critic abstained when nothing failed, ranker read it as decision (reasoning–action mismatch / incorrect verification); evolution not told constraints (loss of context / disobey spec); reversed repeat didn't swap (incorrect verification).
- Recommendations: (a) label every failed/non-accepted run with MAST code + SceneLab code; (b) report MAS failure distribution beside single-agent; (c) "did mechanism X introduce new MAST failures?" = first-class result. Paper reporting only SA failures + MAS successes "will not survive review".

### 1.7 Counter-position: strong single agent + tools (§1.7)
- Anthropic "Building effective agents" (V-page): simplest solution; evaluator–optimizer good with clear criteria.
- Anthropic multi-agent research system Jun 2025 (V-page): +90.2% over single Opus 4 internal eval; **~15x tokens** vs chat; token usage explains **80%** of variance (BrowseComp); unsuitable for shared-context / many-dependency / most coding tasks; failures: 50 subagents for simple queries, duplicated searches.
- Cognition "Don't build multi-agents" (V-page): share full traces; "Actions carry implicit decisions"; Flappy Bird mismatch; recommend single-threaded agent + context compression.
- Robin (paper3 line 144): Finch with tools 22.8 ± 1.7% on 170 BixBench Qs vs 1.6 ± 1.2% Sonnet 3.7 alone — harness matters, not multiplicity. Robin vs OpenAI Deep Research: 0 assay hits from 17 unique candidates, never proposed ROCK inhibition (line 146) — single data point.
- **Decision/recommendation: add S\*** = strong single-agent control: one context, same model, same tools (compile, run, telemetry, frames, patch spec), F's budget and wall cap, free to loop. A alone is a straw man to reviewers. Expected [inf]: S\* recovers most of B−A (grounding = tool property), less of D−B and F−E (independent sampling). If S\* ≈ F at lower cost, paper must say "tools, not agents". Cognition argument is sharpest against hierarchical-by-object (H12).

### 1.8 Embodied/3D (§1.8) -> M4
- Text spatial: Yamada TMLR'24 2310.14540; SpatialEval NeurIPS'24 2406.14852 (models below random; VLMs often underperform LLMs; less reliant on vision when text clues sufficient). (V-abs)
- Perception: BLINK ECCV'24 2404.12390: humans 95.70%, GPT-4V 51.26%, Gemini 45.72% (13.17 / 7.63 pts above random). VSI-Bench 2412.14171: CoT/SC/ToT fail; explicit cognitive maps help. (V-abs)
- Physics: PhysBench ICLR'25 2501.16411: 10,002 items, 75 VLMs; +18.4% GPT-4o with specialist vision models. (V-abs)
- Shadows: Sarkar "Shadows Don't Lie" 2311.17138 (V-abs): generated images violate projective geometry; geometric classifiers detect. [inf] shadow consistency is both a generator weakness and deterministically measurable.
- Engine/API hallucination: Liu & Tatar Unity census 2607.10187 Jul 2026 (V-abs): 10,400 single-pass generations, 4 open-weight 7B–30B models, **0 compiled**; 90,673 compiler-error occurrences, 99 error codes; Grounding vs Hygiene split; "bottleneck is missing engine-specific knowledge" (caveat: small models, first-draft only). Spracklen USENIX Sec'25 2406.10279: ≥5.2% commercial, 21.7% open-source package hallucination; 576,000 samples; 205,474 unique names.
- Execution-grounded scene systems (V-abs): LLMR CHI'24 2309.12276 (Unity; 4x lower error than GPT-4); SceneCraft 2403.01248 (Blender, VLM reviews renders); Holodeck CVPR'24 2312.09067 (LLM constraints, optimiser layouts); LayoutVLM CVPR'25 2412.02193; SceneGenAgent ACL'25 2410.21909 (C#, layout verification, up to 81.0%); RoboGen ICML'24 2311.01455.
- [inf]: all moved spatial/physical decisions out of LLM text into solver/renderer/engine. Planner may *specify* light pose/relations; shadow at t=10 s and arm clearance at t=14 s only engine can produce, only a time-aware critic can check. Instrument SpatialEval hazard: keep vision prompt frame-first, numeric metrics as cited findings.

### 1.9 Nature papers as method templates (§1.9)
- **AI Scientist**: tree search, nodes buggy/non-buggy, buggy prioritised for debug with predefined probability; VLM critiques figures; separate reviewer model. Template: named failure-mode table with counts (Supp A.4/C.2/C.3); disclose human filtering. Keep SceneLab's stricter rule: manually edited scene ≠ autonomous accepted result.
- **Co-Scientist**: ablation names component -> symptom (search -> hallucination; debate in ranking -> positional bias; evolution -> quality). Elo-vs-compute (10 buckets, 203 goals) = template for quality vs candidates/rounds (with auto-eval caveat). Meta-review rationale: "only 90% of individual reviews" catch BBB permeability; meta-review ensures future reviews address it (line 309) -> test recurrence (H9).
- **Robin**: cleanest ablation — replace agent with bare model call, "the same system and user prompt" (line 202); blind human; count hallucinated refs; agent vs bare on public benchmark; strong external single-agent baseline. Template: every SceneLab role ablation = **replacement preserving prompt + budget, not deletion**; S\* = Deep Research analogue.

### 1.10 SceneLab evidence already usable (§1.10)
- A vs B: 12 matched blocks each; first-pass 6/12 vs 6/12; hard-failure repairs 0/6 vs 6/6; cost **US$0.170 vs US$0.397**.
- Offline 24-slot harness: neither A nor B repairs lighting defect ("needs vision feedback").
- Only real vision-dependent repair: **r5-F (near/mid 1.0 -> 89.6)**.
- **13 real-run defects, none caught by 705 offline tests.**
- **DEC-9**: evolution prompt "includes target constants for the seeded defects" — leakage; must be removed before any Stage 3 repair claim.
- Critic repeatability: repeat on identical input flipped one decision, moved ordinals up to 1 point.
- V uncalibrated: interim rule passes 0/4 acceptable scenes; amendment 2 passes 3/4 acceptable but also 4/8 defective.
- [inf] => V-acceptance cannot be primary outcome unless X1 done; hard gates, measured deltas, blinded human ratings carry argument; V descriptive.

## 2. Synthesis map M1–M4 (note §2) [inf]
| Mechanism | Anchors | SceneLab component | Counter-evidence to watch |
|---|---|---|---|
| **M1 Verification gap** | Huang; Stechly; CRITIC; Song; Saunders; Panickssery; Co-Sci & Robin ablations | Execution feedback (B); independent functional + vision critics (B/C); byte-recomputed hard gates | Grounding is a tool property (S\* may recover it); same-model critic inherits self-preference |
| **M2 Compounding/forgetting** | Ross; Sinha; Liu; Chroma; τ-bench; METR/Ord | Immutable candidates + lineage; re-verify all gates per child; short role contexts; meta-review (F) | Role splitting causes loss of history / conversation reset (MAST); sequential chains degrade with more agents (Kim) |
| **M3 Under-exploration** | Brown; Snell; Wang; Li; Liang DoT; Zhang; Co-Sci Elo | 3 initial planners; exploration children; Q + bounded tournament (D) | Unverified voting non-monotone (Chen); cheap retries match (Kapoor); debate ≈ voting (Choi, Smit) |
| **M4 Unmeasured facts** | SpatialEval; BLINK; VSI; PhysBench; Shadows; Unity census; LLMR/SceneCraft/Holodeck/LayoutVLM/SceneGenAgent | Engine execution + deterministic metrics (luminance ratios, penetration, clearance); frame-first vision critic; cited search (E) | Vision critic ignores frames when text rich; same-family VLM equally blind; retrieval only helps for concrete questions |
- Role decomposition deliberately NOT a row: delivery vehicle for M1–M4, with documented costs. Reframe RQ: "which of M1–M4 bind in Unity scene generation, and does MAS delivery beat a tool-equipped single agent at matched cost".

## 3. Failure taxonomy S1–S12 (note §3)
Cells: A–F ladder; S\*; "F−X" = leave-one-out via existing independent `ConditionConfig` booleans. Families: pipe robot; indoor room w/ wheeled or humanoid; outdoor yard.
| # | Failure | M | Unity symptom (obs = observed) | Fix component | Ablation | Primary metric |
|---|---|---|---|---|---|---|
| S1 | Unverified self-assessment | M1 | pipe 18 m reported 20; goal not reached; collider/`Rigidbody` omitted; unexecuted test "passed" (obs: A 0/6) | Exec feedback + byte-recomputed gates (B); critic can't pass failed gate | A vs B (done n=12); A+ (self-review, no new evidence) vs B; S\* vs B | hard-failure repair rate; false-pass rate; first-pass H |
| S2 | Text-blind defects | M1,M4 | entry light 0; flooded interior; robot out of frame t=20 s; ±3.5 EV exposure passes ratio checks (obs: lighting only repaired in F; exposure fools critic) | Frame-first vision critic + deterministic luminance/exposure; absolute exposure criterion (C) | B vs C on lighting/framing fixtures; C frames-only vs text-summary+frames | lighting repair rate; blinded human visual score; critic P/R vs human labels on 12-scene calibration set |
| S3 | Static reasoning about dynamic constraints | M4,M2 | shadows fine t=0, robot in own shadow / camera blinded t=10 s; humanoid arm collides t=14 s; wheeled robot clips doorframe | Motion-aware critic over pose tracks + per-time gates; NEW metrics: dynamic penetration, shadow-consistency; multi-time capture (t=0/10/20 exists) | t=0-only vs t=0/10/20 evidence; spawn-only vs episode gates | dynamic-collision rate; shadow-consistency score (mask-based direction/presence vs light pose); time-to-first-violation |
| S4 | API/schema hallucination | M4 | off-allowlist pointer (obs r6); non-existent URP light property; wrong `Light.type` string; `MODEL_SCHEMA_INVALID` after one retry | Typed SceneSpec + allowlisted patcher; cited retrieval (E); allowlist in evolution prompt | D vs E on unfamiliar-engine-fact fixtures; E search vs E allowlist-text only | schema-invalid rate; off-allowlist rate; cited vs uncited patch pass |
| S5 | Constraint forgetting / regression | M2 | motion repair breaks pipe length (obs r1-D); light raise over-exposes exterior | Immutable children + all **14 gates** recomputed per child; constraints re-injected; meta-review (F) | single-thread mutable chain (S\* or A+) vs branch-per-repair, equal repair budget | regression rate per repair (pass->fail); success vs depth (exponential test) |
| S6 | Mode collapse | M3 | 3 planner specs differ only in light intensity; same layout across seeds; DoT retries | 3 independent planners; explore children (D) | 1 candidate + N retries (Kapoor Warming) vs N independent, equal planner calls | pairwise SceneSpec distance (placement, light pose, route); coverage; unique-patch rate |
| S7 | Selection failure / judge bias | M3,M1 | ranker prefers well-lit scene that misses goal; position bias (obs defect 8) | Hard-gate filter before judge; reversed repeat; ensemble median (F) | random vs Q-only vs Q+tournament; 1 vs 2 orders; 1 vs 3 vision trajectories | winner agreement w/ blinded humans; flip rate on identical input; order-consistency |
| S8 | Premature termination | M1 | stops after compile; unexecuted PlayMode tests (MAST 6.2%) | Deterministic terminal policy (gates + replay) "can only be stricter than the model"; meta-review continue/redirect/stop | model stop vs policy-gated stop | premature-stop rate; wasted-budget rate |
| S9 | Degeneration of thought | M3 | same patch 3x reworded (MAST step repetition 15.7%) | Independent critic; tournament rejects non-improving; two-debug-descendant cap | self-critique vs independent critic, equal calls | unique-patch rate; Q delta/round; rounds to first H pass |
| S10 | Context overflow, large scenes | M2 | 40-object room overlaps; forgotten door clearance; camera visibility lost | Shared typed SceneSpec as only state; per-object/zone sub-planners via validator | monolithic vs functional vs object-owning, scaled by object count | success vs object count; inter-object penetration; MAST conflicting-decision count |
| S11 | Reasoning–action mismatch | M1 | hypothesis "entry light 800", patch sets headlight; predicted 1.5 measured 1.0 (MAST 13.2%) | `MutationProposal` `predicted_metric`/`target_value` checked vs measured child | report-only vs prediction check + reject unexplained misses | predicted-vs-measured error; hypothesis/patch match share |
| S12 | Information isolation (MAS failure, fairness) | MAST | critic 9 unlabelled images no prompt (obs); evolution not told constraints (obs); meta-review not told budget | Role contracts (`InvocationContext`, evidence ids); prompt-leakage audit; DEC-9 removal | pre-campaign audit of every role prompt | MAST counts/condition; leakage audit (binary, pre-registered) |
- Groups: S1–S4 detection; S5–S9 search; S10–S12 coordination.
- S3 metrics don't exist yet: need deterministic owned C#/Python (pose tracks + collider queries; mask-based shadow test vs light pose) BEFORE any agent reads them.

## 4. Hypotheses H1–H12 (note §4)
All matched per §5; all-run denominator (plan §6).
| H | Claim (cells) | Null / reading of null |
|---|---|---|
| H1 grounding M1 | B > A on hard-failure repair; A+ ≈ A | A≈A+≈B. Supported descriptively (0/6 vs 6/6); extend to new families + add A+. If A+≈B, Huang/Stechly don't transfer |
| H2 tool-equipped SA | S\* closes most of B−A, less of D−B (coverage) and F−E (judge consistency) | S\*≈F at lower cost => "tools, not agents". **Paper credibility rests on this** |
| H3 perception-gated M4 | lighting/exposure/framing repaired only with vision (C ≥ B ≈ A); geometry/motion B≈C | B = C on lighting. Partially supported offline |
| H4 dynamic M4 | t=0-only critics miss dynamic collisions/shadow incoherence that t=0/10/20 catch; gap grows with motion complexity (speed, articulated limbs) | equal detection. RQ's own example |
| H5 regression M2 | S\* mutable chain: regression rises with depth, exponential success decay (Ord); D+ flat | regression independent of mechanism/depth |
| H6 diversity M3 | N independent planners > N retries in coverage + SceneSpec distance at equal planner calls; gap widens on hard prompts | equal => Kapoor transfers; with H1 positive => "retry with verification", not branching |
| H7 verified vs unverified selection M3 | hard-validity acceptance monotone in candidates (gate-filtered); soft-quality human agreement plateaus/non-monotone (LLM-only) | both monotone, parallel |
| H8 ensemble M1/M3 | 3-trajectory median lower flip rate than 1; cross-family ensemble lower agreement with planner model than same-family | equal; no family effect. Needs 2nd vision-capable family (Stage 2 map decision 6) |
| H9 meta-review M2 | P(defect class in round r recurs r+1) lower with F than F−meta, equal rounds | equal recurrence |
| H10 cited retrieval M4 | E < D and < info-matched D (allowlist text, no retrieval) on schema-invalid/off-allowlist | no diff, or info-matched D ≈ E => prompt content, not search |
| H11 coordination tax (pre-registered negative) | on clean fixture / first-time-pass prompts, F ≥ **2x** B tokens + wall, no acceptance gain, more MAST failures | F as cheap as B or helps |
| H12 hierarchical vs functional (exploratory) | object-owning agents w/o shared validated SceneSpec -> more conflicts (penetration, blocked routes, style mismatch); central validator closes gap | equal. Exploratory: hierarchical design doesn't exist; needs own discovery phase |

## 5. Confounds and controls (note §5)
Inherited from plan §6: identical prompt/initial-scene policy + seeds; single-job concurrency; equal worker/inference/wall caps; same final H+V assessor + 3 replays; randomised condition order per block, evaluation seed **20261004**; search caches cleared/warmed identically. Gaps:
1. **Compute matching**: log tokens, US$, worker-min, wall, # candidate executions; Pareto frontiers (Kapoor). H6 retry gets same planner calls AND executions; S\* gets F's budget/cap. Show MAS gain persists conditioning on tokens (Anthropic 80%).
2. **Model matching/self-preference**: all roles one DeepSeek family; min: fix model, state limitation; better: 2nd family for critic/judge only (H8). Fix effort/output caps per role across conditions — ledger shows caps raised **4096 -> 8192** after truncations; asymmetric truncation is a confound.
3. **Information matching**: (a) A+ with B's hard-gate report in own context (independence) vs A+ no report (grounding); (b) D with static allowlist/doc excerpts vs E retrieving. Log prompt tokens per role per condition.
4. **Leakage**: remove DEC-9; audit all role prompts vs defect fixtures; pre-registered binary gate.
5. **Verifier independence**: final assessor separate ("A/B do not receive its visual outputs as generation feedback"); V frozen + calibrated (X1) before held-out; else H-only + blinded human primary, V descriptive.
6. **Order/position bias**: verify reversed repeat swaps sides (defect 8); report order-consistency.
7. **Repetition/denominators**: 3 generation + 3 replay seeds = screening; per-block paired differences; failed/stopped/operator runs in denominator; children/frames not independent; report **pass^3** per prompt.
8. **Difficulty stratification**: pre-register difficulty label (e.g. planner first candidate passes H under B); report within strata.
9. **Survivorship/discovery separation**: keep real-run discovery phase separate (expect defect rate ~ the 13 so far); freeze code hashes between phases.
10. **Wall-cap asymmetry**: 60-min cap truncates F more; report `BUDGET_EXHAUSTED` by binding cap per condition; failures primary, censored secondary.
11. **Multiple comparisons**: 12 hypotheses; one pre-registered primary metric each; rest exploratory; plan stance "do not claim statistical significance"; paired block differences + exploratory block-resampled intervals.
12. **Human effort**: log all manual intervention (asset admission, prompt edits, re-runs); keep "manually edited scene ≠ autonomous" rule.

## 6. Pre-registered negative predictions (note §6)
(plan §6: "A null or negative result is a valid research outcome")
- Clean fixture / first-time-pass: B≈C≈D≈E≈F acceptance; cost rises A->F.
- Sequential single-defect repair: S\* ≥ F repairs per dollar.
- LLM judging without hard-gate filter doesn't improve, may worsen, selection as candidates grow.
- Same-family vision ensemble reduces variance but not the ±3.5 EV exposure blind spot; only deterministic absolute-exposure criterion fixes it.
- Free-form critic debate adds cost without beating median of independent trajectories.
- Hierarchical object-owning agents without central validator increase conflicts on small scenes; pay off, if at all, past an object-count threshold.

## 7. Open questions (note §7)
1. Does Stechly "critique content irrelevant" hold when critique = typed patch target? Test via `MutationProposal.predicted_metric` (S11).
2. Right SceneSpec diversity metric across families (placement, light pose, route, material)? Without it H6 unmeasurable.
3. Deterministic shadow consistency from label masks + light poses in URP for moving objects, or ray-cast in owned C#? **Medium** confidence masks suffice for directional lights, **low** for area/spot.
4. Is Unity PhysX replay deterministic enough on one machine for physics motion as a hard gate over 3 seeds? Never measured (Stage 2 map decision 2).
5. How large must 2nd model family's role be for H8 (critic, judge, both)?
6. Does Unity census (0/10,400) transfer to frontier models + typed-spec design (model never writes C#)? [inf] probably not in magnitude; Grounding/Hygiene split useful coding scheme for S4.
7. If X1 slips: H1, H3–H7, H10–H12 runnable on H + deltas + blinded ratings; H8 and soft half of H7 need calibrated raters.

## 8. Sources (note §8)
Local: `sources/BRIEF.md`; paper1 txt (lines 86, 97, 134–166); paper2 txt (61–113, 196–204, 231–315); paper3 txt (52, 136–146, 202); `notes/scenelab_stage2_map.md`; `notes/scenelab_stage2_pm_report_2026-10-09.md`. All arXiv IDs above resolve as https://arxiv.org/abs/<id>; MAST body https://arxiv.org/html/2503.13657v3; Chroma https://www.trychroma.com/research/context-rot; Kim blog https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/; Anthropic https://www.anthropic.com/research/building-effective-agents and https://www.anthropic.com/engineering/built-multi-agent-research-system; Cognition https://cognition.com/blog/dont-build-multi-agents; Kapoor detail https://agents.cs.princeton.edu/. Secondary-only: Kim 2512.08296, Choi 2508.17536, Kapoor HumanEval detail.
