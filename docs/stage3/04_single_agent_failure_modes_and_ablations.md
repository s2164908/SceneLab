# 04. Single-agent failure modes and ablations: why multi-agent, tested

## In plain terms

The brief asks why one capable language-model agent is not enough to build Unity scenes. This file answers by naming, in advance, the specific ways a single agent is expected to fail, and by pairing each failure with an experiment that removes one ingredient of the multi-agent system and checks whether that failure reappears. It separates two explanations that are usually blurred: the system may succeed because it watches the scene move (better evidence), or because the work is split among agents that each see only their own slice (better organisation). The key comparison gives both sides the same tools, the same evidence and the same limits on scene executions, machine time and wall-clock time (language-model token use is reported, not equalised), so "more tools" cannot pass for "more agents". The file closes with a worked example (a sun that turns with a walking figure, and a hand that clips a table during a tight turn) and with the results we expect if multiple agents do not help.

## In this file

- [Short answer](#short-answer)
- [Key terms used in this file](#key-terms-used-in-this-file)
- [1. Assumed, built and claimed](#1-assumed-built-and-claimed)
- [2. What single-agent and multi-agent mean here](#2-what-single-agent-and-multi-agent-mean-here)
- [3. The literature case](#3-the-literature-case)
- [4. Failure-mode taxonomy](#4-failure-mode-taxonomy)
- [5. The why-multi-agent argument as a chain of tests](#5-the-why-multi-agent-argument-as-a-chain-of-tests)
- [6. The case for each Nature-paper element](#6-the-case-for-each-nature-paper-element)
- [7. Hierarchical vs functional vs hybrid construction (Study 2)](#7-hierarchical-vs-functional-vs-hybrid-construction-study-2)
- [8. Fairness and confound controls](#8-fairness-and-confound-controls)
- [9. Worked example: shadows and collisions under motion](#9-worked-example-shadows-and-collisions-under-motion)
- [10. Preregistered negative predictions](#10-preregistered-negative-predictions)
- [11. Decisions and open items](#11-decisions-and-open-items)

The authoritative design source is the plan spine ([design history](research/design_history/spine_v2.md), section S4). Hypotheses and their statistics are owned by [01](01_research_framing.md#hypotheses-nulls-and-preregistered-readings) and [06](06_evaluation_protocol.md#5-confirmatory-contrasts-and-multiplicity); the roles and Unity contracts by [03](03_agent_architecture.md#6-role-catalogue); the defect library and metrics by [05](05_environments_assets_and_benchmarks.md#9-seeded-defect-library). Every ID below is also in the [glossary](01_research_framing.md#glossary).

## Short answer

We expect a single agent's failures in these scenes to be mostly **static reasoning about dynamics** (failure mode FM3: judging a moving scene from its t = 0 state) and **unverified self-assessment** (FM1: trusting its own claim that a scene is valid). The cure for both is engine evidence (measured values, the time a violation first occurs, frames captured while things move), and a single agent can use that evidence as well as a team can; the first confirmatory test, C1 (the full multi-agent cell MA against MA-static, the same system limited to plan-time evidence), asks whether motion-time evidence is needed at all. The claim that is specific to multiple agents is the second confirmatory test, C2 (MA against S\*-struct, one language-model context forced through MA's exact workflow with the same evidence), which isolates separate contexts. Under the budget-matched literature (Kim et al. 2025; Tran & Kiela 2026) the likeliest preregistered C2 outcome is "inconclusive", and the paper says so in advance ([§3.8](#38-synthesis)). The argument is a chain of ablations ([§5](#5-the-why-multi-agent-argument-as-a-chain-of-tests)), and the results that would count against multiple agents are written down before the data ([§10](#10-preregistered-negative-predictions)).

| The brief asks (verbatim, [brief](research/BRIEF.md)) | Answered in |
|---|---|
| "why using a single agent is insufficient" | [§2](#2-what-single-agent-and-multi-agent-mean-here)–[§5](#5-the-why-multi-agent-argument-as-a-chain-of-tests) |
| "identify the failure modes of a single agent" | [§4](#4-failure-mode-taxonomy) |
| "similar to conducting ablation tests for our multi-agent components" | [§5](#5-the-why-multi-agent-argument-as-a-chain-of-tests), [§5.2](#52-component-ablation-ledger) |
| "build the cases for why you need to add those elements from the three Nature papers, for example, why we need interactive refinement" | [§5](#5-the-why-multi-agent-argument-as-a-chain-of-tests) (one-sentence case), [§6](#6-the-case-for-each-nature-paper-element) |
| "whether the shadows still make sense or whether there are collisions" | [§9](#9-worked-example-shadows-and-collisions-under-motion) |
| "organize agents hierarchically to control different objects" / "assign agents by function" | [§7](#7-hierarchical-vs-functional-vs-hybrid-construction-study-2); role design in [03](03_agent_architecture.md#4-by-object-or-by-function-the-answer) |

## Key terms used in this file

| Term | Meaning |
|---|---|
| **Study 1** | The "why multi-agent" study; its experimental conditions are called cells. **Study 2** compares organisations of construction agents ([section 7](#7-hierarchical-vs-functional-vs-hybrid-construction-study-2)); **Study 3a/3b** test asset scouting and template exemplars ([06](06_evaluation_protocol.md#11-study-3-protocol)) |
| **Track G** | Generation track: 32 non-seeded, hazard-dense robot-scene prompts at the default design size, S-full (design sizes, S-plus down to S-min, are the preregistered campaign scales; [06](06_evaluation_protocol.md#23-design-sizes-runs-demand-and-test-sizes)) |
| **Track R** | Repair track: 16 tasks R01–R16, each a clean reference scene plus one hidden seeded defect |
| **Block** | One task run under every cell of its track; the unit of paired analysis |
| **MA** (multi-agent cell) | Stage 2's configuration D (three planners, candidate tree, tournament, one vision trajectory) plus motion-time evidence, invalidation events and three planner strategies; planners, functional critic, vision critic, evolution and ranker each run in their own language-model context |
| **MA-static** | MA that sees only plan-time (t = 0) evidence: static checks plus a 2 s settle pre-roll ("prior-practice verification") |
| **MA-verdict** | MA that also sees the names and pass/fail of dynamic gates, but no values, times or later frames (Track R only) |
| **MA-1shot** | Replay-only arm: MA's best round-0 root replayed without refinement |
| **S\*** | One free tool-using context; its nine tools return the same evidence MA's roles receive, pulled when it chooses |
| **S\*-struct** | One context forced through MA's exact workflow (three strategy prompts, rounds, pushed critic evidence, stop rule); the matched control for context separation |
| **A** | UniGen-like sequential role chain that sees only compile errors and the names of failed gates (Stage 2's A1; Track R only) |
| **B×3** | Three independent execution-feedback chains (values, no vision, no tournament) of at most 3/3/2 executions; best chain selected (Track R only). **B(k = 1)** is chain 1 read alone |
| **DVC** (dynamic-valid completion) | Primary outcome: the selected candidate passes every static and dynamic hard gate and every scenario obligation on three jittered replays (seeds 11, 22, 33), recomputed by non-model code; all started runs count. **DVC-heldout**: seeds 44, 55, 66, wider jitter, a swapped controller on seed 66 |
| **Scenario obligations (OB-\*)** | Hard gates compiled from the prompt so a hazard cannot be "repaired" by deleting it: OB-MOVE (requested movers keep moving across the corridor), OB-PROX (route–object proximity), OB-LIGHT (light poses), OB-SHADOW (requested shadows; hard only if validated), OB-ROBOT (robot, start, goal) |
| **GoalSpec / SceneSpec v2** | The frozen, human-reviewed task specification, and the typed scene specification every agent edits through patches ([03](03_agent_architecture.md#7-scenespec-v2-goalspec-v2-and-the-typed-patch-protocol)) |
| **DM1–DM6** | Motion-time metrics: DM1 shadows (DM1a presence, DM1b ghost, DM1c bearing), DM2 collisions (DM2a robot–obstacle, DM2b limb or hand–prop), DM3 navigation, DM4 feet, DM5 Jackal tip-over, DM6 wheel slip ([05](05_environments_assets_and_benchmarks.md#11-motion-time-metric-algorithms)) |
| **LPI** (light-pose invariance) | Hard gate: every light the GoalSpec fixes in the world moves less than 0.01 m and rotates less than 0.5° during the episode (thresholds are a design judgment, preregistered with ±50% sensitivity). A transform check, never called a shadow metric |
| **Visible gates / visible-valid** | The gates a cell can see: static, dynamic and obligations for MA, S\*, S\*-struct and B×3; static plus the names and pass/fail of dynamic gates and dynamic obligations for MA-verdict; static and the t = 0 part of obligations for MA-static; compile errors and failed-gate names for A. A candidate is visible-valid if it passes every gate its cell can see; the stop rule, `submit_final` and selection use visible gates, while the verifier always scores full DVC ([03](03_agent_architecture.md#92-stop-rule-and-visible-gates)) |
| **Manipulation check** | Passes if burn-in shows g ≥ 0.20, i.e. at least 20% of MA-static's statically valid first candidates fail dynamically, so the prompts create a gap to close. It decides how a C1 null is read; it is applied at operator decision OD-14 and recorded in the first preregistration, Prereg-1 ([06](06_evaluation_protocol.md#52-c1s-status-is-decided-before-the-data)) |
| **Pointer hint / blame map** | The blame map is a deterministic table that routes each finding to its owning role and supplies a pointer hint: the spec path most likely to fix it ([03](03_agent_architecture.md#85-blame-map-and-attribution-correctness)) |
| **Stale mark / assumption ledger** | The assumption ledger records which spec fragments each finding depends on; when a child changes one of those fragments, the finding is marked stale and never feeds the ranker, evolution or meta-review again. Shared by every cell ([03](03_agent_architecture.md#84-assumption-ledger)) |
| **Lintability classes** | **VIS-0**: visible in MA-static's own t = 0 evidence (negative control); **LINT-spec**: caught by a spec-structure lint; **LINT-geom**: caught by a geometric or kinematic forward lint; **EMERGENT**: depends on physics or animation outcomes not stated in the spec. Expected repairers per class are in [05](05_environments_assets_and_benchmarks.md#91-lintability-classes-and-expected-repairers) |
| **C1 = H-E** (evidence) | Confirmatory test: MA beats MA-static on DVC on Track G |
| **C2 = H-O** (organisation) | Confirmatory test: MA beats S\*-struct on DVC on all blocks, with the same sign in both tracks |
| **FM1–FM12** | This file's single-agent failure modes ([section 4](#4-failure-mode-taxonomy)). Not to be confused with MAST codes, which are always written with their prefix, MAST FM-1.1 to MAST FM-3.3 |
| **MECH-1..MECH-4** | The four failure mechanisms: verification gap; compounding error and forgetting; under-exploration; facts that exist only after execution |
| **MAST** | Multi-Agent System failure Taxonomy (Cemri et al. 2025) |
| **Model scope** | Every LLM role in every cell uses `deepseek-flash`, served as DeepSeek-V4.1-Flash, and every claim is scoped to it (key decision KD13); Claude Haiku 5.5 is used only offline and in extension EXT-0 |

---

## 1. Assumed, built and claimed

| Layer | What it contains | Status |
|---|---|---|
| **Assumed from Stage 2** (exit gates X1–X6 closed, audited in week W0, from Mon 26 Oct 2026) | One procedural pipe-inspection family (`pipe_v1`); typed SceneSpec and owned C# builder in Unity 6000.3.25f1 with the Universal Render Pipeline (URP) 17.3 on one RTX 3060 laptop; 14 byte-recomputed hard gates; critics, evolution, pairwise ranker, immutable candidate tree, 3-seed replay, verifiable bundles ([research note](research/notes/scenelab_stage2_map.md) §1, §10). The 24-run A/B: first-pass 6/12 for both A and B; hard-failure repairs 0/6 (A) vs 6/6 (B); US$0.170 vs US$0.397 ([research note](research/notes/scenelab_stage2_pm_report_2026-10-09.md)) | Taken as given, except that the confound from Stage 2 decision DEC-9 (seeded-defect target constants leaked into the evolution prompt) is removed in W0 and the six hard-failing pipe blocks are re-run clean before the 0/6 vs 6/6 result is cited |
| **Built in Stage 3** | Motion-time gates (DM1–DM6, LPI) and scenario obligations; MA-static and MA-verdict information filters; the S\* and S\*-struct harness; B×3; replay-only arms (MA-1shot, DVC-heldout, execution-matched replays); the seeded-defect library with lintability labels; the frozen lint suite and kinematic simulator used as a competitor; FM and MAST coding; Study 2 orchestrators | Engineering deliverables with acceptance tests ([07](07_work_plan_timeline_and_risks.md#3-task-backlog-with-acceptance-tests)) |
| **Research claims to be tested** | C1 and C2 (confirmatory); H-T (MA beats MA-verdict) and H-SA (MA beats S\*), tested only if every confirmatory test rejects (after a C1 demotion, Prereg-1 states whether the gate opens on C2 alone; recommended, design judgment); secondary estimates; Study 2 (descriptive) | Preregistered before any confirmatory run (Prereg-1, Fri 11 Dec 2026; Prereg-2 for Studies 2 and 3, Fri 8 Jan 2027) |

## 2. What single-agent and multi-agent mean here

**The question is ill-posed until the varied thing is named.** UniGen calls itself a multi-agent framework, yet its four role prompts (planning, generation, automation, debugging) run in sequence (UniGen 2025; [research note](research/notes/unigen_baseline.md) §5.2), and SceneLab's cell A reproduces that information flow; counting role prompts measures nothing. What actually differs between SceneLab's Stage 2 cells is grounding of feedback, independence of verification, breadth with verifier-gated selection, and cross-round steering ([research note](research/notes/single_agent_failure_theory.md) §0).

**The operational definition (key decision KD3).** Stage 3 holds grounding constant: every deterministic tool, summariser and evidence stream is shared by the single- and multi-agent cells. The **treatment** is the use of separate language-model (LLM) contexts, each with its own role prompt and information scope; a "context" is one conversation history that a model call conditions on. In MA, the three planners, the functional critic, the vision critic, evolution and the ranker each get a curated slice through a per-role `InvocationContext` and none sees another's reasoning. In S\*-struct, one context receives everything those roles receive. The workflow (round 0 of three roots from three strategy prompts, at most three children from the top two parents per round, the same stop rule), the pushed critic evidence, the caps and the model are identical.

| Dimension | MA | S\*-struct | S\* | MA-static / MA-verdict | B×3 | A |
|---|---|---|---|---|---|---|
| LLM contexts | Separate per role | One | One | Separate per role | Per chain: one generator context plus a functional critic; 3 independent chains | Sequential role chain |
| Evidence | Full: values, `t_first` (time of first violation), pointer hints, violation-time frames | Same, critic bundle pushed after each execution | Same, pulled through nine tools | t = 0 only / plus dynamic names and pass/fail | Full values, no vision | Compile errors and names of failed gates |
| Workflow | Rounds, three strategies, stop rule | Same, imposed by the harness | Free lineage within the same caps | As MA | Debug chains, no tournament | Fixed chain |
| Selection | Gate-filtered Bradley–Terry–Luce (BTL) ranker | Its own `submit_final`, else best deterministic score | Its own `submit_final` | As MA | Best of 3 chains by gates | Last visible-valid candidate |
| Tracks | G and R | G and R | G (if capacity) and R | G and R / R | R | R |
| Single-context under KD3? | No | **Yes** | **Yes** | No | No (separate generator and critic calls per chain) | No (sequential role chain, UniGen-like) |

Only S\* and S\*-struct are single-agent controls. A and B×3 are inherited baselines that test grounding (H-G: B(k = 1) beats A) and breadth (H-S: MA beats B×3), not context separation; neither contrast is a single-versus-multi-agent test.

**Why two single-agent controls.** S\*-struct lets C2 isolate context separation alone. MA vs S\* compares a bundle (separate contexts, imposed workflow, pushed evidence) with the free agent a reviewer would build, and is the gated test H-SA; S\*-struct vs S\* isolates the workflow inside one context (H-W). The exact harness is specified in [03](03_agent_architecture.md#62-role-cards) and hashed into Prereg-1.

**Deterministic context management only.** When the next request would exceed 200k tokens or 40 MiB, a single-context cell masks old tool outputs and frames to re-fetchable identifiers and logs the event. It never has an LLM summarise its history, because a summariser is a second context and would make the control multi-agent. Results are worded "a single agent under deterministic context management"; the per-request input cap is 256k tokens (operator decision OD-17).

**Construction stays single-context in Study 1:** one planner context per root in every cell. Study 1 varies verification, selection and context separation; Study 2 varies construction, so a null on one axis cannot sink the other (key decision KD5).

**Shared non-model components.** All deterministic components are shared by every cell, and none calls a model ([03](03_agent_architecture.md#63-non-model-components-and-what-separates-ma-from-s-struct)). Two recur in this file: the DiffEngine, which computes a patch's true invalidation events (for example `LIGHT_CHANGED` or `PLACEMENT_CHANGED`), and the blame map, which assigns each finding a responsible spec pointer.

## 3. The literature case

Four strands explain why a single agent fails, one shows that multi-agent systems fail too, and the only budget-matched studies mostly favour single agents. Sources are summarised in the [single-agent failure note](research/notes/single_agent_failure_theory.md) §1 and the [organisation-structures note](research/notes/gap_org_structures.md) §1–§2.

### 3.1 Self-correction has limits; grounded critique does not (MECH-1)

Intrinsic self-correction does not reliably help and can degrade reasoning (Huang et al. 2023); self-critique collapses where a sound external verifier helps (Stechly et al. 2024); tool-grounded critique works (CRITIC, Gou et al. 2023); and models prefer their own outputs when judging (Panickssery et al. 2024). The Nature ablations agree: grounded review cut Co-Scientist's hallucinated novelty from 6.14 to 2.38, and replacing Robin's literature agents with the bare model raised hallucinated references from 0% to 44.5 ± 6.37% (Gottweis et al. 2026; Ghareeb et al. 2026). SceneLab's 0/6 vs 6/6 fits the pattern. **Prediction:** execution feedback matters (H-G: B(k = 1) beats A), but grounding is a tool property that S\* shares; the open question is whether an *independent* critic adds anything once the evidence is shared.

### 3.2 Errors compound and long contexts degrade (MECH-2)

Errors already in a model's context make further errors likelier, a self-conditioning effect that scaling does not remove (Sinha et al. 2025); information in the middle of long contexts is used poorly (Liu et al. 2023); reliability falls with input length even on simple tasks (Chroma 2025). A scene is a conjunction of constraints, so one forgotten constraint invalidates it (Stage 2 run r1-D; FM5 below). **Prediction:** in one context, regressions per step rise with depth (H-R) and visible failures go untargeted (H-N), both analysed conditional on masking so the harness cannot manufacture them.

### 3.3 Under-exploration and mode collapse (MECH-3)

With an automatic verifier, coverage rises log-linearly with samples, while voting without one plateaus (Large Language Monkeys 2024); compute-optimal allocation beats best-of-N (Snell et al. 2024); unverified aggregation is non-monotone (Chen et al. 2024); one context re-emits the same idea in new words, "degeneration of thought" (Liang et al. 2023). Co-Scientist's quality-versus-compute curve rests on an auto-evaluated Elo score (Gottweis et al. 2026). **Prediction:** independent strategies and gate-filtered selection help hard validity; judge-only selection does not scale (H-Sel, tested by the offline counterfactual-selection study O2).

### 3.4 Spatial and physical facts are invisible in text (MECH-4)

Models can fall below random on text spatial reasoning, and vision-language models (VLMs) lean on text when it is available (SpatialEval 2024); GPT-4V scored 51.26% against 95.70% for humans on classic perception tasks (BLINK 2024); generated images violate shadow geometry that geometric checks detect (Shadows Don't Lie 2023); none of 10,400 single-pass Unity scenes from open-weight models compiled (Unity compiler census 2026). Working scene systems moved spatial decisions into solvers or engines (Holodeck 2023; LLMR 2023). **Prediction:** whether a shadow is coherent at t = 10 s or a hand clears a table at t = 14 s is a fact only the engine produces. This argues for better **evidence** rather than more agents; C1 tests it.

### 3.5 Multi-agent systems have their own failures (MAST)

MAST was built from 150 traces of five frameworks and then applied to 1,642 traces from seven systems, with 14 failure modes in three categories (inter-annotator κ = 0.88), with failure rates of 41% to 86.7% (Cemri et al. 2025). The paper's per-mode figures sum to ≈ 44.2% system design issues, ≈ 32.4% inter-agent misalignment and ≈ 23.5% task verification; secondary sources quote 41.77/36.94/21.30 (to verify against the released dataset). Stage 2's own multi-agent defects fit MAST: the vision critic received nine unlabelled images and no prompt, and evolution was never told the goal's constraints ([research note](research/notes/scenelab_stage2_map.md) §8). **Consequence:** every non-DVC run in every cell gets a MAST code beside its FM code (FM12).

### 3.6 Counter-evidence: a tool-equipped single agent may suffice

A production multi-agent research system beat a single agent by 90.2% on an internal evaluation but used about 15× the tokens of chat; token usage explained about 80% of BrowseComp variance, and shared-context tasks were judged unsuitable (Anthropic 2025). Practitioners advise the simplest workable design (Anthropic 2024) and single-threaded agents, because parallel agents make conflicting implicit decisions (Cognition 2025). Retry loops match complex agents cheaply (Kapoor et al. 2024). Robin's tool-equipped analyst scored 22.8 ± 1.7% on BixBench against 1.6 ± 1.2% for the bare model: a harness effect, not a multiplicity effect (Ghareeb et al. 2026). **Consequence:** S\*, S\*-struct and B×3 are mandatory, and "tools and evidence, not separate contexts" is a preregistered reading (result story Story-2 in [08](08_paper_plan.md#7-result-patterns-and-pre-written-framings)).

### 3.7 Budget-matched organisation studies favour single agents

Only two studies match budgets. Kim et al. (2025; arXiv v3, 8 April 2026: 260 configurations, 6 benchmarks, total reasoning tokens matched at a mean of 4,800 per trial) found every multi-agent architecture 39% to 70% worse on the sequential PlanCraft task, while centralised coordination gained 80.8% on the decomposable Finance-Agent task; trace-level error amplification was 17.2× for independent agents and 4.4× for centralised ones; the hybrid was least efficient (13.6 successes per 1k tokens against 67.7 for a single agent); and above about 45% single-agent success, adding agents has negative returns (β = −0.236, p = 0.004) (Kim et al. 2025). They did not test embodied, multimodal or real-feedback settings, so their results are a prior here. Tran & Kiela (2026) split one thinking budget across agents: the single agent was at least as good from 500 to 10k tokens, and multi-agent designs won only at 100 tokens or with heavily corrupted context, without tools or vision.

### 3.8 Synthesis

| Mechanism | Literature anchors | SceneLab component that bets on it | Counter-evidence to watch |
|---|---|---|---|
| MECH-1 verification gap | Huang; Stechly; CRITIC; Panickssery; Robin and Co-Scientist ablations | Execution feedback; byte-recomputed gates; independent functional and vision critics | Grounding is a tool property S\* also has; a same-model critic inherits self-preference |
| MECH-2 compounding error and forgetting | Sinha; Liu; Chroma | Immutable candidates; every gate on every child; short role contexts; assumption ledger | Splitting roles loses history (MAST); sequential chains degrade with more agents (Kim) |
| MECH-3 under-exploration | Large Language Monkeys; Snell; Liang; Co-Scientist Elo | Three planner strategies; branching; gate-filtered BTL ranking | Retries match (Kapoor); unverified voting non-monotone (Chen); debate ≈ voting (Choi et al. 2025, secondary source) |
| MECH-4 facts that exist only after execution | SpatialEval; BLINK; Shadows Don't Lie; Unity census | Unity PlayMode (run-time) episode; DM1–DM6 and LPI; violation-time frames; frame-first vision critic | VLMs ignore frames when text is rich; a same-family VLM shares blind spots |

Role decomposition is deliberately not a fifth mechanism in this table: it is the means by which the four mechanisms are delivered, and it has documented costs (Cemri et al. 2025; Kim et al. 2025). With this prior (Tran & Kiela 2026; Kim et al. 2025), "inconclusive" is the most likely C2 outcome, and the paper says so in advance. Multi-agency can win here only through what Unity provides and the surveyed studies lacked: engine feedback, rendered frames, critics independent of the generator, parallel immutable candidates and disjoint state ownership (design judgment).

## 4. Failure-mode taxonomy

The taxonomy adapts the research note's twelve failure modes ([research note](research/notes/single_agent_failure_theory.md) §3) to the new families `apartment_v1` (indoor) and `street_yard_v1` (outdoor), each with a Clearpath Jackal wheeled robot and a kinematic humanoid avatar standing in for a humanoid robot. The mechanism column links each mode to MECH-1..MECH-4 ([§3](#3-the-literature-case)); FM12 is a multi-agent failure, included for fairness. Seeded defects (D-numbers) are defined in the [defect library in 05](05_environments_assets_and_benchmarks.md#9-seeded-defect-library).

| ID | Failure | Mechanism | Unity symptom in the new families | Component hypothesised to fix it | Ablation cell or analysis | Metric | Seen in Stage 1/2 runs? |
|---|---|---|---|---|---|---|---|
| FM1 | Unverified self-assessment | MECH-1 | Planner reports a route clear while treating a 0.40 m door as passable for the ≈ 0.42 m Jackal (D15) | Execution feedback with measured values; byte-recomputed gates; a critic can never pass a failed gate | B(k = 1) vs A on Track R (H-G) | Track R repair rate | **Yes**: in the Stage 2 A/B, A (compiler diagnostics only) repaired 0/6 hard failures and B (measured gate values and telemetry) 6/6. Stage 3's A also sees failed-gate names, so step 1 of [§5](#5-the-why-multi-agent-argument-as-a-chain-of-tests) re-tests the contrast. This was an engineering A/B with the DEC-9 confound and is cited only after the clean 12-run re-run in W5, on the Stage 2 build tag, once the DEC-9 constants are removed in W0 ([§1](#1-assumed-built-and-claimed)) |
| FM2 | Text-blind defects | MECH-1, MECH-4 | Window-lit living room 3.5 EV (exposure value) over-exposed yet luminance ratios pass; robot out of frame in the yard camera at t = 20 s | Vision critic in its own context, frame-first; deterministic exposure window (hard only if calibrated) | Offline study O4 (vision recall, H-V); offline detection ladder O1, rung DL3 (one vision trajectory); extension EXT-8 (MA without the vision critic) | Recall vs metric and rater ground truth | **Yes**: ±3.5 EV defects passed ratio checks and fooled the critic; the only vision-dependent repair was Stage 2 run r5-F |
| FM3 | Static reasoning about dynamics | MECH-4, MECH-2 | Sun parented to the walking avatar rotates every shadow after its turn (D3); cart parks on the route at t = 5 s with navigation-mesh (NavMesh) carving off (D6); a hand clips the table during a hairpin turn at t ≈ 13.8 s (D7); robot shadow fades past an 8 m shadow distance (D2) | Motion-time gates; time-indexed findings with `t_first` and pointer hints; violation-time frames; invalidation events | **C1** (MA vs MA-static); PC-R (positive control on Track R); H-T (MA vs MA-verdict); H-L (offline lint competitor O7) | DVC; static–dynamic gap; `t_first` | **No**: pipe motion was checked only as waypoint arrival and contact counts; the class is new in Stage 3 |
| FM4 | API, asset or licence hallucination | MECH-4 | Patch on an off-allowlist pointer; invented catalogue id; a scout claims a non-redistributable pack is public-domain (CC0) | Typed spec and admitted catalogue (every cell); grounded Asset Scout and Asset Surveyor | Study 3a (three arms) | Wrong-licence-claim and unverifiable-claim rates; spec-invalid rate | **Partly**: an off-allowlist pointer was denied in Stage 2 run r6; licence claims not yet exercised |
| FM5 | Constraint forgetting and regression | MECH-2 | Fixing the cart's carving moves the table and breaks "table beside sofa"; raising the sun to restore a shadow over-exposes the kitchen | Immutable children; every gate re-run on every child; assumption ledger (stale findings never reused) | H-R (regressions vs depth, conditional on masking); inside C2 | Regressions per step vs depth | **Yes**: in Stage 2 run r1-D a refinement child moved the route end 21 → 20 m, breaking the length constraint evolution had not been told |
| FM6 | Mode collapse | MECH-3 | Three roots differ only in light intensity; same furniture layout under every strategy | Three planner strategies; exploration children | Winner share (descriptive: the fraction of selected candidates descending from each planner strategy's root); EXT-7 (MA-1strat: three roots from one strategy) | Spec diversity; coverage | Not observed (one pipe parameterisation) |
| FM7 | Selection failure, judge bias | MECH-3, MECH-1 | Ranker prefers a well-lit scene in which the Jackal is stuck; preference flips with presentation order | Gate filter before ranking; both orders; BTL | Offline counterfactual selection O2 (H-Sel: gate-filtered BTL beats numeric-only, random-eligible and LLM-only selection); ledger analyses O6 (H-SR3: BTL leaders pass DVC above the MA-1shot reference) | Agreement with raters; order consistency | **Yes**: the ranker's reversed repeat did not actually swap sides |
| FM8 | Premature termination, reduced to **neglect** | MECH-1 | Fixes the shadow and stops, leaving a visible stuck-at-curb failure that no patch targeted | Deterministic stop rule in every cell; `submit_final` accepted only on visible-valid candidates | Premature stopping is blocked by construction in every cell; residual neglect is H-N | Neglect rate (a visible failure reported ≥ 1 cycle before the end that no later patch targeted, judged by the blame-map pointer) | Not observed (Stage 2's policy-gated stop already blocked it) |
| FM9 | Degeneration of thought | MECH-3 | The same `nav.role` patch proposed three times with new wording | Shared patch ledger (repeats denied and counted, every cell); independent critic | Inside C2 | Denied-repeat attempts | Not observed |
| FM10 | Context overflow | MECH-2 | At 30 objects a later placement forgets door clearance; the S\* context crosses 200k tokens | Typed spec as the only shared state; scoped owners | Study 2 across object count N; S\* and S\*-struct context and masking logs | DVC vs N; masking events | Not observed (pipe scenes hold few objects) |
| FM11 | Reasoning–action mismatch | MECH-1 | Hypothesis "raise the shadow distance", patch moves a light | Conformance check: predicted vs measured metric; declared vs computed events | Diagnostic, every cell | Mismatch share | Not recorded |
| FM12 | Information isolation (multi-agent) | MAST | Critic shown unlabelled frames; evolution not told the constraints; a zone owner not notified that a light changed | Role contracts (`InvocationContext`); prompt-leakage audit | MAST codes MAST FM-2.4 (information withholding) and MAST FM-2.5 (ignored other agent's input), counted per multi-context cell (single-context cells cannot receive them) | Counts per cell | **Yes**: the vision critic received nine unlabelled images and no prompt; evolution was not told the goal's constraints |

Stage 2 observations are from its real runs and engineering A/B ([research note](research/notes/scenelab_stage2_map.md) §8; [PM report note](research/notes/scenelab_stage2_pm_report_2026-10-09.md)). Only FM1, FM2, FM5, FM7 and FM12 have been seen, and FM4 in part (an off-allowlist pointer in run r6); FM3, the failure the brief's shadow-and-collision example describes, has never been exercised, which is why the defect library ([05](05_environments_assets_and_benchmarks.md#92-library)) labels 15 of the 16 Track R tasks FM3, 14 of them invisible at t = 0.

**MAST cross-walk (design judgment).** Each FM maps to the closest MAST code, so single- and multi-agent failures share one vocabulary; FM3 and FM6 have no direct MAST analogue and get the conditional rules shown. MAST codes carry the "MAST" prefix to avoid confusion with FM1–FM12. Shares of all MAST failures are from Cemri et al. (2025).

| SceneLab FM | Closest MAST code (share of MAST failures) | Deterministic proxy |
|---|---|---|
| FM1, FM2 | MAST FM-3.2 no or incomplete verification (8.2%) | `submit_final`, or a critic "pass", on a candidate with a failing visible gate (rejected and counted) |
| FM3 | MAST FM-3.2 when the cell's visible evidence contained the dynamic failure and the run ended without targeting it; otherwise no MAST analogue ("evidence-limited") | Neglect of a visible dynamic failure; otherwise a selected candidate flagged `St3_INVALIDATES_St2` (passed static, failed dynamic gates) |
| FM4 | MAST FM-1.2 disobey role specification (1.5%) | Out-of-prefix or off-allowlist patch |
| FM5, FM10 | MAST FM-1.4 loss of conversation history (2.8%) | Regression: a gate the parent passed fails in the child |
| FM6 | No MAST analogue; MAST FM-1.3 only when roots are near-duplicates | Spec diversity among roots; winner share |
| FM7 | MAST FM-3.3 incorrect verification (9.1%) | Pairwise preference that flips when presentation order is reversed |
| FM8 | MAST FM-3.1 premature termination (6.2%) | Neglect |
| FM9 | MAST FM-1.3 step repetition (15.7%) | Denied repeat |
| FM11 | MAST FM-2.6 reasoning–action mismatch (13.2%) | Conformance mismatch |
| FM12 | MAST FM-2.4 information withholding (0.85%); MAST FM-2.5 ignored other agent's input (1.9%) | Ignored invalidation event followed by a regression; role input missing in the contract audit |

Single-context cells (S\* and S\*-struct) receive only MAST category 1 and 3 codes and MAST FM-2.6, the codes that apply to one agent ([06](06_evaluation_protocol.md#12-failure-coding-per-run-fm-and-mast)); FM12 is counted only in multi-context cells. The FM3 and FM6 rules are frozen in the Prereg-1 codebook.

**Coding protocol (preregistered; full procedure in [06](06_evaluation_protocol.md#12-failure-coding-per-run-fm-and-mast)).** Every non-DVC run receives one primary FM code and one MAST code. Deterministic proxies (neglect, regressions per step, denied repeats, conformance mismatches, masking at the failure) are the primary evidence; Claude Haiku 5.5, a model family other than the generator's, annotates all non-DVC runs plus a random 20% of DVC-valid runs, to see process failures that did not cost validity (design judgment, [06 §12](06_evaluation_protocol.md#12-failure-coding-per-run-fm-and-mast)); raters RB and RC (two of the study's raters, neither of whom built the system) double-code 20% from cell-agnostic candidate → evidence → patch timelines, with Cohen's κ reported. Single- and multi-agent distributions are reported side by side ([research note](research/notes/single_agent_failure_theory.md) §1.6).

**Primary code when modes co-occur (proposed; design judgment).** Several modes often co-occur, in multi-hazard Track G scenes and in the composite of [§9](#9-worked-example-shadows-and-collisions-under-motion) (FM5 with FM8), so κ would otherwise measure disagreement about the rule rather than about the failure. Proposed rule: the primary code is the mode that explains the first DVC gate the selected candidate fails on replay seed 11 (static gates first, then dynamic gates by `t_first`), judged from the deterministic proxies and the blame-map pointer; other modes present are recorded as secondary labels and reported separately. The rule is frozen in the Prereg-1 codebook ([§11](#11-decisions-and-open-items)).

## 5. The why-multi-agent argument as a chain of tests

The brief asks for something "similar to conducting ablation tests for our multi-agent components". The argument is a chain of questions; each removes one ingredient and states the result that would defeat that link of the argument. Every step is run and reported regardless of earlier results. Status codes: **C** confirmatory (Holm correction at familywise α = 0.05 over C1 and C2); **G** family-2 test, run under Holm at α = 0.05 only if every confirmatory test rejects (after a C1 demotion, Prereg-1 states whether the gate opens on C2 alone; recommended, design judgment), otherwise an estimate (serial gatekeeping); **PC** positive control; **S** secondary estimate, no significance language. Statistics and design sizes are in [06](06_evaluation_protocol.md#5-confirmatory-contrasts-and-multiplicity); null readings in [01](01_research_framing.md#hypotheses-nulls-and-preregistered-readings).

| Step | Question | Contrast and data | Hypothesis (status) | If supported | If not |
|---|---|---|---|---|---|
| 1 | Is execution evidence needed at all? | B(k = 1) vs A, Track R; compared with Stage 2's 0/6 vs 6/6 after the DEC-9-clean re-run | H-G (S) | Grounding transfers to the new families | Stage 2's result was pipe-specific or inflated by DEC-9 |
| 2 | Is **motion-time** evidence needed? | MA vs MA-static, Track G (32 blocks). Estimands first: prevalence of the static–dynamic gap among MA-static winners (claimed only if its 95% lower bound ≥ 0.10) and MA's repair rate of dynamic failures; on DVC and DVC-heldout; execution-matched sensitivity; a 16-prompt prevalence arm outside the hazard template | **C1 = H-E** (C) | Plan-time validity does not imply run-time validity for hazard-dense robot prompts | With the manipulation check failed: inconclusive. With it passed: static evidence suffices here, and the multi-agent argument has no foundation in these families |
| 2b | Positive control | MA vs MA-static on Track R LINT and EMERGENT tasks; no difference on the 2 VIS-0 tasks | PC-R (PC) | Harness and agents work as designed | Harness or agent defect, investigated and disclosed |
| 3 | Does refinement itself help? | MA vs MA-1shot (replay-only), Track G | H-I (S) | Refinement adds value beyond choosing among three roots | One-shot generation plus selection suffices |
| 4 | Time-resolved evidence or a verdict? | MA vs MA-verdict on the 14 non-VIS-0 Track R tasks, by lintability class; offline study O7 applies a frozen lint suite and the L-sim kinematic simulator to every Track G MA-static winner | H-T (G, child of C1); H-L (S) | Values, times and frames matter, most on EMERGENT tasks; the lint suite catches < 80% of dynamic failures | Verdicts suffice (result story Story-6); a cheap linter suffices and H-E narrows to what it misses |
| 5 | With identical evidence, tools and workflow, do **separate contexts** matter? | MA vs S\*-struct, all 48 blocks; same sign required in both tracks | **C2 = H-O** (C) | "Context separation adds Δ (with DeepSeek-V4.1-Flash)"; no single role credited | 90% interval inside ±15 points: "no organisational effect of 15 points or more"; S\*-struct ahead with a two-sided rejection: "coordination tax"; otherwise "inconclusive" |
| 6 | Does a free single agent do as well; does forcing the workflow help it? | MA vs S\*; S\*-struct vs S\*; single-context signatures (regressions vs depth, neglect, denied repeats, context at failure), conditional on masking | H-SA (G, child of C2); H-W, H-R, H-N (S) | MA beats the practical single agent, and the signatures say why | A free agent matches MA; if S\*-struct > S\*, the workflow, not the contexts, helps |
| 7 | Better than cheap breadth? | MA vs B×3 at matched executions, Track R | H-S (S) | Structure beats sampling | Retries suffice (Kapoor et al. 2024) |
| 8 | Worth the cost? | Pareto plots of DVC vs worker-minutes and tokens | H-C: coordination tax on easy blocks (S, negative); H-K: gap shrinks above Kim's ≈ 45% ceiling (S) | MA pays a coordination tax on easy blocks (≥ 2× tokens or worker-minutes, no DVC gain) and its advantage shrinks where S\*-struct's first-candidate visible-valid rate exceeds 45%; reported as such | Gains survive cost across difficulty strata; Kim's ceiling does not transfer |
| 9 | How should construction be organised? | Study 2, separately ([section 7](#7-hierarchical-vs-functional-vs-hybrid-construction-study-2)) | Q2-H1..Q2-H3 (descriptive), Q2-H4 (S, negative), Q2-H5 (exploratory) | Ownership-aligned construction has fewer dynamic conflicts | Organisation is a cost choice |

C1 has a pre-data status rule: if burn-in projects the effect s·g·r below 0.20 (s = MA-static's first-pass static-valid rate, g = share of those that are dynamic-invalid, r = MA's repair rate) after one template-hardening pass, C1 becomes an estimate and C2 is tested alone at α = 0.05 ([06](06_evaluation_protocol.md#52-c1s-status-is-decided-before-the-data)). The steps are not a stopping sequence: a null at step 2 does not prevent step 5, and Study 2 is reported whatever Study 1 shows.

**Manipulation check versus status rule.** The two rules are separate and both are applied at operator decision OD-14 (Thu 10 Dec 2026) and recorded in Prereg-1. The **manipulation check** passes if g ≥ 0.20; it governs only how a C1 null is read (check failed: "inconclusive", not "static evidence suffices"). The **status rule** (s·g·r ≥ 0.20) governs whether C1 is confirmatory at all ([06](06_evaluation_protocol.md#52-c1s-status-is-decided-before-the-data)).

**C2's same-sign condition.** A C2 rejection with the two tracks disagreeing in sign yields no C2 claim, and both track estimates are reported ([06](06_evaluation_protocol.md#53-holm-procedure-and-readings)). This matters because [§10](#10-preregistered-negative-predictions) predicts MA ≈ S\*-struct on single-defect Track R tasks, so the Track R estimate may be exactly zero. Whether a zero estimate counts as agreement in sign is not yet fixed; it is an open item for Prereg-1 ([§11](#11-decisions-and-open-items)).

**The interactive-refinement case in one sentence.** A planner can specify a light pose and spatial relations exactly and pass every t = 0 check, yet only an episode shows that a sun parented to the walking avatar rotates every shadow after its turn, that a cart parks on the route at t = 5 s, and that a hand clips the table during a hairpin turn at t ≈ 13.8 s ([section 9](#9-worked-example-shadows-and-collisions-under-motion)).

### 5.1 What each contrast isolates

| Contrast | Held equal | Varied | Isolates |
|---|---|---|---|
| MA vs MA-static | Roles, caps, tasks, model, stop rule on visible gates; full DVC scored for both | t = 0 evidence only | Motion-time evidence (C1, PC-R). MA-static stops earlier, so an execution-matched sensitivity truncates MA's ledger at MA-static's execution count and re-applies MA's selection, replaying where the selection changes |
| MA vs MA-verdict | Same | Dynamic gate names and pass/fail only | Time-resolved evidence vs verdicts (H-T) |
| MA vs MA-1shot | Same tasks; identical round 0 | No refinement rounds | Interactive refinement (H-I) |
| **MA vs S\*-struct** | Evidence, summarisers, tools, pointer hints, strategies, rounds, stop rule, caps, model | Separate scoped contexts vs one | **Context separation (C2)** |
| S\*-struct vs S\* | One context, tools, caps, model | Imposed workflow and pushed evidence vs free pulling | Workflow in one context (H-W) |
| MA vs S\* | Tools, evidence, caps, model | Contexts + workflow + push | Practical single agent (H-SA) |
| MA vs B×3 | ≤ 8 executions, full evidence | Vision, cross-lineage evolution, tournament, strategies | Structure vs sampling (H-S) |
| B(k = 1) vs A | ≤ 3 executions | Measured values vs failed-gate names | Grounding (H-G) |

### 5.2 Component ablation ledger

Every MA component, the ablation that removes it, and the claim it can support. Where no ablation exists, the ledger says so.

| MA component | Ablation | Kind | Still confounded | Claim allowed |
|---|---|---|---|---|
| Separate contexts for critique, evolution, ranking | MA vs S\*-struct (C2) | In-run, confirmatory | Critic concurrency (wall clock only) | "Context separation adds Δ" (joint; no role credited) |
| Motion-time evidence | MA vs MA-static (C1); vs MA-verdict (H-T) | In-run | Search effort (execution-matched sensitivity) | "Evidence needed"; "time-resolved vs verdict" |
| Iterative refinement | MA vs MA-1shot (H-I) | Replay-only | Selection among three roots | Estimate |
| Imposed workflow | S\*-struct vs S\* (H-W) | In-run | Push vs pull | Estimate |
| Three planner strategies | EXT-7 (MA-1strat) | Extension | n/a | **Not identified** unless EXT-7 runs |
| Vision critic in the loop | EXT-8 (MA without vision, Track R); O4 recall | Extension / offline | n/a | **Not identified in-loop** unless EXT-8 runs |
| Functional critic | None (S\*-struct receives the same input) | n/a | n/a | None |
| BTL ranker | O2 counterfactual selection on frozen pools | Offline | Pools generated with the ranker in the loop | Selection-rule effect on fixed pools |
| Immutable children, tree | None (every cell except A) | n/a | n/a | None |
| Events and notifications | Study 2 hybrid with vs without notifications (stale-marking always on) | Study 2 | Construction organisation | Descriptive |
| Cross-lineage breadth | MA vs B×3 (H-S) | In-run | Vision, tournament, strategies bundled | Estimate |
| Measured feedback values | B(k = 1) vs A (H-G) | In-run | n/a | Estimate |
| Ensembles and meta-review | O1 rung DL4 (three vision trajectories plus meta-review); O8 (ensemble size 1/3/5); EXT-2 (stretch cell F: Stage 2's configuration with three vision trajectories and meta-review) | Offline / extension | n/a | Variance vs recall |
| Insights to the next round | EXT-5 (insights vs scores-only vs none; builds only) | Extension | n/a | Estimate |
| Grounded retrieval; exemplars | Study 3a; Study 3b | Separate studies | n/a | Estimates |

Offline studies O1–O8 reuse stored evidence. Extensions EXT-0..EXT-8 (EXT-6 retired) run only if measured capacity remains at the checks on Mon 4 Jan and Fri 15 Jan 2027, in the proposed order EXT-0 (a C2 replication with Claude Haiku 5.5 as generator), EXT-8, EXT-7, EXT-5, EXT-1 (Study 2 outdoors with the humanoid), EXT-2, EXT-3 (S\*-static: S\* limited to MA-static's t = 0 evidence, on Track R), EXT-4 (robot demonstrations and video), which Prereg-1 fixes ([07](07_work_plan_timeline_and_risks.md#95-extensions-capacity-triggered-checked-mon-4-jan-and-fri-15-jan)). Whether the vision critic and the three planner strategies are ever identified in-loop therefore depends on the second and third extensions (EXT-8 and EXT-7).

## 6. The case for each Nature-paper element

[02](02_inspirations_nature_papers.md#54-fate-summary-of-the-29-mechanisms) lists 29 mechanisms (AIS-1..AIS-12 from The AI Scientist, Lu et al. 2026; COS-1..COS-9 from Co-Scientist, Gottweis et al. 2026; ROB-1..ROB-8 from Robin, Ghareeb et al. 2026), each with one fate: **CONF-C1** (isolated by C1), **CONF-C2** (part of the treatment C2 tests as a whole), **BUNDLE** (inside MA, never isolated), **SEC** (secondary estimate), **OFF** (offline only), **EXT** (extension only), **INFRA** (shared infrastructure, no claim) or **NOT** (not copied). None of the three papers compared its system with a single agent given the same tools, evidence and budget; C2 is that test. Signatures below are design judgments.

### 6.1 Interactive refinement and execution feedback

- **Borrowed:** AIS-2 (an LLM-judged staged progress manager) becomes deterministic evidence stages (structural → static → dynamic → replay), flagging `St3_INVALIDATES_St2` on any candidate that passed static and failed dynamic gates; COS-3 (simulation review) becomes the PlayMode episode. CONF-C1. AIS-3's tree search is in MA and S\*-struct alike (BUNDLE).
- **Answers:** FM3; FM1 at step 1.
- **Removed by:** MA-static (C1), MA-verdict (H-T), MA-1shot (H-I), A vs B(k = 1) (H-G); lint competitor O7 (H-L).
- **Signature:** MA-static winners carry `St3_INVALIDATES_St2` on replay; MA's repairs cite `t_first` and touch the blamed pointer (high attribution correctness, AC: the share of findings whose next patch touches the pointer the blame map assigned); the gap sits in LINT-geom and EMERGENT tasks, zero on VIS-0. **Refuted** if MA ≈ MA-static with the manipulation check passed (g ≥ 0.20).

### 6.2 Independent critics and reviewer ensembles

- **Borrowed:** AIS-4 (a VLM critic of figures) becomes the vision critic with violation-time probe frames; AIS-6 (each role sees a curated slice) is the C2 treatment itself; both CONF-C2. AIS-5 (five reviews plus an area chair; ensembling cut variance, not error) is OFF.
- **Answers:** FM1 inside one context (the generator grading itself), FM8, FM9, FM2.
- **Removed by:** C2 (contexts as a whole); H-N; EXT-8; O4 (H-V: vision recall of dynamic violations below 50%); O8 (H-En: ensembles of 1, 3 or 5 vision trajectories cut decision flips, not misses); O1 rungs DL3 (one vision trajectory) vs DL4 (three plus meta-review).
- **Signature:** at equal evidence MA shows less neglect and fewer denied repeats than S\*-struct; ensembles reduce flips but not misses and leave the ±3.5 EV blind spot, which only the deterministic exposure window closes. **Refuted** if C2's 90% interval lies inside ±15 points.

### 6.3 Tournament ranking and evolution

- **Borrowed:** COS-4 (Elo tournament of pairwise debates) and ROB-4 (pairwise judge with BTL) become a gate-filtered pairwise ranker in its own context, both orders, BTL and **no debate**, since voting explains most debate gains (Choi et al. 2025, secondary source); CONF-C2. COS-5 (evolution never overwrites) becomes immutable children and COS-2 (several generation strategies) three planner strategies; both BUNDLE.
- **Answers:** FM5, FM6, FM7.
- **Removed by:** O2 (BTL vs numeric-only vs random-eligible vs LLM-only without the gate filter; H-Sel); O6 (H-SR2: self-ranked BTL scores outrun grounded quality; H-SR3: BTL leaders pass DVC above the MA-1shot reference); H-R, H-S; EXT-7.
- **Signature:** single-context regressions rise with depth (conditional on masking) while MA's stay flat; BTL beats numeric and random selection on fixed pools; self-ranked scores keep rising after grounded quality flattens, as Co-Scientist's own Elo caveat warns. **Refuted** if regressions are flat, BTL ≈ random and B×3 ≈ MA.

### 6.4 Grounded search and scouts

- **Borrowed:** ROB-1 (concise cited answers that may abstain) becomes the Asset Scout (≤ 3 cited records per asset need, or "insufficient evidence"); ROB-2 (a deep report that re-checks citations) becomes the Asset Surveyor; AIS-1 (template-based generation) becomes exemplar retrieval. All SEC. Robin's 44.5% is an analogy, not a prior effect size.
- **Answers:** FM4; FM6 for templates.
- **Removed by:** Study 3a on 40 asset needs (10 unsatisfiable): no tools vs ungrounded-but-told-to-cite (Robin's ablation) vs grounded Scout and Surveyor; primary outcome licence-claim accuracy against hashed licence texts. Study 3b: no exemplars (EX-none) vs four random (EX-rand) vs four retrieved (EX-ret). Study 1 has no documentation search (no seeded defect needs an engine fact the typed spec leaves open), and no agent touches the Unity Asset Store ([03](03_agent_architecture.md#111-the-asset-store-boundary)).
- **Signature:** the told-to-cite arm makes more wrong licence and unverifiable claims; grounded scouts abstain correctly; EX-ret raises first-pass static, not dynamic, validity; EX-rand does not. **Refuted** if arms are equal.

### 6.5 Meta-review and the supervisor

- **Borrowed:** COS-1 (an asynchronous Supervisor with undisclosed, never-ablated weighting) and ROB-6 (Robin's orchestrator, rewritten as a deterministic notebook because it almost always called tools in the same order) become a deterministic scheduler and event router (INFRA; LLM scheduling NOT copied). COS-6 (meta-review; it moved the area under the curve on the GPQA question benchmark only from 0.629 to 0.634) is OFF; ROB-5 (insights passed forward) is EXT.
- **Answers:** FM9 and FM5 (recurring defects); FM12 (findings reaching the wrong role).
- **Removed by:** no LLM supervisor exists to ablate. Meta-review: O1 (DL4 vs DL3) and EXT-2. Event-chained supervision survives as invalidation events: Study 2's hybrid with vs without notifications, and AC. Insights: EXT-5.
- **Signature:** meta-review barely moves recall; notifications reduce invalidation misses. **Refuted** if notifications change nothing (Study 2 pattern Q2-ζ, [section 7](#7-hierarchical-vs-functional-vs-hybrid-construction-study-2)).

### 6.6 Independent analysis trajectories

- **Borrowed:** ROB-3 (a code-writing analyst run as eight trajectories with an un-ablated > 50% consensus) is NOT copied as an agent: the owned, deterministic DM1–DM6 library replaces agent-written analysis, which Stage 3 excludes anyway by extending Stage 2's rule against model-written C# (decision DEC-4) to agent-written analysis code. Judge ensembles (AIS-5) are OFF.
- **Answers:** read-out errors behind FM2 and FM3; FM7 variance.
- **Removed by:** O8; O1 (DL3 vs DL4); O3, a judge-family swap to Claude Haiku 5.5 (H-J).
- **Signature:** ensembles cut flips (Stage 2 saw one flipped decision on a repeated identical input) but not systematic misses; deterministic metrics make analysis consensus unnecessary for hard gates. **Refuted** if ensembles raise recall materially.

### 6.7 Hierarchical and hybrid organisation

- **Borrowed:** none of the three papers organises agents by object. The AI Scientist splits roles by verifier ([research note](research/notes/paper1_ai_scientist.md) §8–§9), as MA does with two critics split by evidence type; Co-Scientist chains tasks by events, as the hybrid does.
- **Answers:** FM10, FM12, FM5 across owners.
- **Removed by:** Study 2 ([section 7](#7-hierarchical-vs-functional-vs-hybrid-construction-study-2)); coupling metrics in every Study 1 run: **CM1**, the share of accepted patches whose events land in domains no object owner would hold (lighting, render, navigation), and **CM2**, the share that flip a gate outside the patch's own domain.
- **Signature:** high CM1 and CM2 in Study 1; more dynamic than static conflicts under by-object ownership in Study 2. CM1 and CM2 are descriptive shares reported per cell, with no preregistered threshold (design judgment).
- **Refuted if** CM1 and CM2 are near zero in Study 1 and Study 2 shows pattern Q2-β (no differences between organisations).

## 7. Hierarchical vs functional vs hybrid construction (Study 2)

The brief offers agents organised "hierarchically to control different objects" or assigned "by function". Study 2 runs both, plus a one-owner-per-object variant and a hybrid that follows how Unity stores state, against a single construction context. It is **descriptive**: the primary contrast rests on at most 9 paired instances (9 at the design sizes S-full and S-plus, 3 at S-mid and S-lean, 2 at S-min; design sizes are the preregistered campaign scales chosen by an outcome-blind capacity rule, [06](06_evaluation_protocol.md#23-design-sizes-runs-demand-and-test-sizes)), which cannot refute anything, so every instance is shown (design judgment). Write maps and events are in [03](03_agent_architecture.md#74-write-maps); the orchestration protocol in [03](03_agent_architecture.md#45-study-2-orchestration-protocol).

| Condition | Agents (6 in every decomposition, because agent count predicts outcomes in Kim et al. 2025) | Protocol |
|---|---|---|
| **SC** (single construction context) | One context writes everything | Drafts, pre-checks, self-revises within the call cap |
| **Fn** (by function) | Layout, Placement, Motion, Physics, Lighting and Camera roles in sequence (fixed blackboard order, [03 §4.5](03_agent_architecture.md#45-study-2-orchestration-protocol)) | Sequential blackboard (a shared spec draft each role edits in turn); ≤ 2 pre-check bounce calls |
| **Hi** (by object group) | Supervisor, robot owner, lights owner, three zone owners Z1–Z3 (about 10 objects each at N = 30 objects) | Owners in parallel from one snapshot; union merge (owners' disjoint patches applied together); ≤ 1 Supervisor review |
| **Hi-obj** (one owner per object; N = 5 only) | Supervisor owning shell, robot, lights and navigation, plus 5 object owners | As Hi |
| **Hy** (hybrid along Unity's state ownership) | Composition planner, lighting service, robot owner, three zone owners | Deterministic invalidation events notify owners and services; ≤ 2 event calls |
| **Hy−inv** | As Hy, notifications off (re-verification and stale-marking stay on) | As Hy |

- **Information equalised.** Every owner reads, read-only, the route corridor, all light poses and all other objects' boxes; the source design withheld the route from Hi owners ([research note](research/notes/gap_org_structures.md) §3.2), which would have manufactured the predicted result. Every decomposition has one top-level planner, deterministic merges and routing, and matched coordination calls. What differs is **who owns global state and whether owners are notified**.
- **Held constant.** Goal compiler, spec, pre-check; verification by deterministic gates, the motion-time functional critic and the ranker (no vision critic anywhere); 8 in-loop executions + 3 replays; construction caps of 8 calls per root, 4 per child, 500k input and 80k output tokens; US$10. The in-loop wall is max(100 min, burn-in p90 of the slowest organisation × 1.15), fixed by a rule in Prereg-2 and applied to the Study 2 burn-in runs; replays run outside it, and the cap-bound rate is reported per organisation, because Fn's sequential chain is the most exposed to the wall ([06](06_evaluation_protocol.md#3-equal-budget-definitions)). Derived serial call slots per run (≈ 50 s each): SC ≈ 22, Fn ≈ 38, Hi and Hi-obj ≈ 33, Hy ≈ 36, Hy−inv ≈ 34.
- **Instances.** `apartment_v1` with the Jackal; 3 base prompts × N ∈ {5, 30}, each with a reference partition into Z1–Z3, robot and lights (30 core runs); Hi-obj at N = 5 (3 runs); at the two largest design sizes (S-full, S-plus), 2 extra seeds for Hi, Hy and Hy−inv at N = 30 (18 runs), so the primary estimate rests on 9 paired runs; S-mid and S-lean drop the extra seeds (3 paired runs) and S-min uses 2 base prompts (2 paired runs). Outdoor and humanoid replication is extension EXT-1.
- **Metrics.** OC1 cross-group conflict rate, split static vs dynamic; OC2 invalidation-miss rate (children that fail, in another domain, a gate their parent passed); OC3 cost per DVC-valid scene and successes per 1k tokens; OC4 MAST codes; OC5 slopes with N; AC; DVC.
- **Single primary estimate (Q2-H1):** OC1-dynamic, Hi vs Hy at N = 30, every instance shown; a directional sentence only if all instances agree in sign.

**Predicted signature (design judgment).** Envelopes keep static placement disjoint, but a robot's swept volume, shadows and mover schedules cross every envelope. Hence Hi ≈ Hy on static and Hi > Hy on dynamic conflicts even with the corridor visible (Q2-H1); Hy < Hy−inv ≈ Hi on invalidation misses (Q2-H2); tokens per valid scene rising fastest with N under Fn and SC (Q2-H3); SC at least as good as every decomposition at N = 5 (Q2-H4, negative, after Kim et al. 2025); Hy best at N = 30 (Q2-H5, exploratory). Hierarchies have won on disjoint work units (CraftUtopia 2026; HDSL 2026) and lost on shared state (MineCollab 2025; PlanCraft in Kim et al. 2025).

| Pattern | Result | Reading |
|---|---|---|
| Q2-α | Hi far more dynamic conflicts, static similar; Hy lowest OC2, best at N = 30 | Organise along Unity's ownership boundaries |
| Q2-β | No differences | Typed spec and gates contain error amplification; organisation is a cost choice |
| Q2-γ | SC ≥ all at every N | Construction needs no team; the multi-agent case rests on critics and selection |
| Q2-δ | Hi cheapest at N = 30 but most conflicts | Report the Pareto front; services only for lighting and navigation |
| Q2-ε | Hy most expensive, no gain | Replicates Kim's hybrid inefficiency; recommend Fn |
| Q2-ζ | Hy−inv ≈ Hy | Remove notifications from the design |

## 8. Fairness and confound controls

All controls are preregistered. Following Robin's ablation rule, every ablation preserves prompts and caps; where possible a component is **replaced** rather than deleted (S\*-struct is the matched replacement for separate contexts), while EXT-8 and MA-1shot remove the vision critic and the refinement rounds outright (Ghareeb et al. 2026).

| # | Threat | Control |
|---|---|---|
| 1 | Budget | Identical caps on executions (8 in-loop + 3 replays), Unity worker-seconds and in-loop wall clock (key decision KD7); tokens (cache hit and miss, output, reasoning), US$ and the binding cap reported, not matched (S\* and S\*-struct are expected to read 6–10× MA's input tokens; [research note](research/notes/gap_single_agent_control.md) §5); a reasoning-token-matched sensitivity on anytime curves (Tran & Kiela 2026). Wording: "matched on executions, worker-seconds and wall clock; tokens reported", never "compute-matched" |
| 2 | Information | S\* and S\*-struct use MA's deterministic functions, including pointer hints and stale marks; S\*-struct receives MA's critic inputs pushed. Masking only on overflow, never LLM summarisation; every masking event logged; H-R and H-N analysed conditional on masking |
| 3 | Model and prompts | Same alias, effort and caps per role; served model version logged per call; S\* and S\*-struct prompts built from MA's frozen role prompts and rubrics; engineering hours logged per cell; burn-in picks S\*'s stronger variant (native tools vs JSON actions) |
| 4 | Leakage | Binary constant scan of every prompt (L-gate); differential canary (each role names the defect in defective and clean specs under its study prompt and a neutral prompt; fails if the study prompt raises accuracy by ≥ 10 points); rubric-to-defect-class audit (a published table of which rubric item could reveal which defect class); held-out defect classes D11 (unbaked obstacle inside a turn sweep) and D12 (curb or threshold above wheel reach), never seen in development; Track R GoalSpecs compiled from clean prompts and reviewed by a defect-blind rater (details of each check in [03](03_agent_architecture.md#103-prompt-leakage-audit)) |
| 5 | Order and drift | Randomised within blocks (seed 20261004); families, tracks and cells interleaved; complete blocks; one warm Library snapshot (a pre-imported copy of the Unity project's Library cache folder); operating-system updates only in planned windows |
| 6 | Denominators | All started runs; infrastructure failures re-run once; a capped run keeps its best visible-valid candidate and is replayed; sensitivity excluding cap-bound blocks; wall-, turn- and cap-bound rates per cell |
| 7 | Difficulty | Feature strata; preregistered moderators for H-C and H-K; the confound between EMERGENT class and robot stated (indoor EMERGENT mixes robots; outdoor EMERGENT is 3 of 4 Jackal tasks) |
| 8 | Freeze and judges | Study 1 runs from the Prereg-1 build tag, Studies 2–3 from a separate tag, with a continuous-integration check that shared modules are byte-identical; no model judge inside DVC; any manual edit disqualifies a run; human minutes logged |

## 9. Worked example: shadows and collisions under motion

The brief's own example ("whether the shadows still make sense or whether there are collisions") made concrete; it becomes Fig. 2 of the paper ([08](08_paper_plan.md#5-figures-tables-video-and-supplement)) and uses Track R tasks R09 and R01.

**Scene.** `apartment_v1` living room, 4 × 6 m, with a table, a sofa and a shelf; relation "table beside sofa". The prompt asks for "late-afternoon sun through the west window" (azimuth 250°, elevation 30°) and says nothing about how the sun is attached; the GoalSpec fixes the sun's pose (OB-LIGHT at t = 0, LPI over the episode). The kinematic humanoid avatar (NavMesh radius r_h = measured walking envelope + 0.05 m, ≈ 0.40 m, an estimate fixed at smoke test T9) walks at its clip's natural speed from the hall towards the window, turns 90° at t ≈ 9 s, then makes a hairpin turn around the table end at t ≈ 13–15 s, forced by the shelf. Each job records a 2 s frozen pre-roll, a 30 s episode at 0.02 s steps, nine canonical frames (t = 0, 10, 20 s from `room_fixed`, `doorway_fixed`, `chase`), probe stream A (chase camera every 0.5 s, 61 samples) and probe stream B (a fixed shadow-reference camera every 1 s).

**Seeded defects (one per task, hidden from every prompt).**

| Task | Defect | Class | Injection | Detecting gate | Clean control |
|---|---|---|---|---|---|
| R09 | D3: sun parented to the avatar | LINT-spec | `/lighting/sun/attach_to = humanoid_0` | LPI (hard); DM1c bearing (soft) | `attach_to = world` |
| R01 | D7: hairpin-turn hand sweep | EMERGENT | Table end r_h + 0.05 m from the hairpin's inside vertex | DM2b (≤ 0.01 m) | Table 0.30 m further away |

In R01 the body capsule clears the table, but the turning animation's hand sweep exceeds r_h by ≈ 0.05–0.10 m (estimate, measured at T9). The table end sits r_h + 0.05 m from the inside vertex, so penetration is 0–0.05 m: DM2b of up to ≈ 0.05 m, first exceeding the 0.01 m gate at t ≈ 13.8 s, and zero at the low end of the T9 estimate, which is why D7 must pass the validation rule below. The geometry forces the hairpin, so replanning the route cannot avoid it; furniture must move. D7 stays only if it fails DM2b on every development path while its control keeps a ≥ 0.05 m margin over 3 seeds in both families; otherwise R01 becomes reserve RR5 (fallback FB11). Each campaign task carries one defect; the walk-through also describes the **composite** scene with both, which Fig. 2 illustrates and which exposes FM5 and FM8. The composite is an illustration, not a Track R task (design judgment).

**What the evidence shows over time.**

| Time | Avatar | R09 (D3) | R01 (D7) |
|---|---|---|---|
| Pre-roll and t = 0 | Frozen, then in the hall | Relations, oriented-box (OBB) pre-check, straight-corridor clearance, OB-LIGHT, shadow directions, foot height: all pass | Same: all pass |
| 0–9 s | Walks straight | LPI's displacement term trips within the first steps, since by the LPI definition any translation above 0.01 m fails and the sun's transform translates with the avatar; nothing visible changes, because a directional light's direction comes from its rotation alone (cf. the shadow raycast along `-light.transform.forward` in the [research note](research/notes/unity_mechanics.md) §5; design judgment, to verify in burn-in) | Nothing |
| ≈ 9 s | 90° turn | Sun yaw rotates ≈ 90°; LPI's rotation term fails; DM1c bearing error jumps from 0° to ≈ 90° from the 9.5 s stream-A sample | Nothing |
| t = 10 s frames | Past the turn | Furniture shadows in `room_fixed` and `doorway_fixed` point ≈ 90° away from the window direction | Normal |
| ≈ 13–15 s | Hairpin | Sun sweeps a further ≈ 180°; LPI rotation peaks at ≈ 180° from the GoalSpec pose if the hairpin turns the same way as the first turn, ≈ 90° (passing through 0°) otherwise | Hand enters the table's box: `limb_max_pen` first exceeds the 0.01 m gate at `t_first` ≈ 13.8 s, pair (hand_r, table_01), and peaks at up to ≈ 0.05 m; the 13.5 s and 14.0 s stream-A samples bracket the onset |
| t = 20 s frames | Near the window | Shadows still ≈ 90° off, mirrored relative to t = 10 s (a 90° turn followed by a 180° hairpin leaves the sun 90° off on the opposite side, whatever the turn directions) | Contact over; nothing visible |

D7 is invisible in all nine canonical frames: only telemetry and the 0.5 s probe stream around `t_first` show it. That is the concrete reason time-resolved evidence, not a frame at t = 0 or a verdict, is needed for EMERGENT defects.

**Which evidence each cell receives.** From the information policy in [03](03_agent_architecture.md#101-what-each-role-sees); on Track R the seeded root's seed-0 execution is precomputed once per task, shared by all cells and not counted against caps, and each cell sees it only through its own filter.

| Cell | Static values and t = 0 frames | t = 10 s and t = 20 s canonical frames | Probe frames (stream A, 0.5 s; stream B, 1 s) | Telemetry values with `t_first`, pair ids, pointer hints | Dynamic gate verdicts (names, pass/fail) |
|---|---|---|---|---|---|
| MA | Yes | Yes (vision critic) | Violation-time frames (vision critic) | Yes (functional critic) | Yes |
| S\*-struct | Yes | Yes, through `view_frames` | Violation-time frames pushed after each execution | Yes, pushed critic bundle | Yes |
| S\* | Yes, pulled | Yes, pulled through `view_frames` | Yes, pulled through `view_frames` | Yes, pulled (`read_gate_report`, `read_telemetry_summary`) | Yes |
| B×3 | Static values only, no frames | No | No | Yes | Yes |
| MA-verdict | Yes | No | No | No | Yes |
| MA-static | Yes, plus the t = 0 probe sample and the 2 s settle pre-roll | No | t = 0 sample only | No | No |
| A | Compile and import errors only | No | No | No | Names of failed gates only |

**What each cell sees and is expected to do (design judgment).**

| Cell | Sees | R09 | R01 | Composite |
|---|---|---|---|---|
| A | R09: `H.light_pose_invariance` FAIL; R01: `H.dyn_limb_prop_penetration` FAIL; composite: both; no values | Rarely finds `attach_to` | Guesses | Rarely both |
| MA-static | All static gates pass; correct t = 0 frames and a clean 2 s settle pre-roll; no later frames | Nothing in its evidence; repairs only if its own reasoning lints `attach_to = humanoid_0` (LINT-spec); otherwise stops early and DVC fails on replay | Nothing to fix; stops early; DVC fails on replay | As R09 for D3, as R01 for D7 |
| MA-verdict | Static values and t = 0 frames, plus the failing dynamic gate's name and FAIL (R09: LPI; R01: DM2b; composite: both) | Probably repairs: gate name plus the spec field suffice | Guesses which prop, or slows the avatar | At most one repaired |
| B×3 | Values, `t_first`, pair ids, pointer hints; no frames; ≤ 3/3/2 executions per chain | Likely repairs | Likely repairs in some chain | Short chains limit two fixes |
| S\* / S\*-struct | Pulled (S\*) or pushed (S\*-struct): light yaw drifts ≈ 90° after t = 9 s; DM1c 0° → ≈ 90°; `limb_max_pen` above the gate from t ≈ 13.8 s, up to ≈ 0.05 m, pair (hand_r, table_01), hint `/objects/table_01/transform`; violation-time probe frames (pushed to S\*-struct, pulled by S\*) and canonical frames through `view_frames` | Expected to repair | Expected to repair | Must fix both in one thread while keeping obligations; risks breaking "table beside sofa" (FM5) or neglecting one defect (FM8) |
| MA | Functional critic cites both findings with `t_first` and hints; vision critic sees chase probe frames around 9.5 s and 13.8 s; evolution emits `/lighting/sun/attach_to: world` and `/objects/table_01/transform/position/x: +0.30`; the DiffEngine's `LIGHT_CHANGED` event voids the stale LPI, DM1, OB-LIGHT and luminance findings and `PLACEMENT_CHANGED` voids the stale route and contact critiques; the child re-runs every gate. D7 is expected to be detected from DM2b telemetry by the functional critic; the vision critic is not expected to flag a 0.05 m hand clip (H-V predicts recall below 50%), though it may flag the shadow direction for D3 in the t = 10 s frames | Repairs | Repairs | Valid child, preferred by the BTL ranker in both orders |

The organisational contrast should show, if anywhere, in multi-hazard scenes like the composite and the Track G prompts ([section 10](#10-preregistered-negative-predictions)).

**Metric traces (Fig. 2).**

| Trace | Defective scene | After MA's repair |
|---|---|---|
| LPI | Displacement > 0.01 m from the first walking steps; rotation ≈ 90° from t ≈ 9 s; during the hairpin up to ≈ 180° if it turns the same way as the first turn, ≈ 90° otherwise (estimate; depends on the turn directions in the R09 fixture) | < 0.01 m and < 0.5° throughout |
| DM1c bearing error (61 stream-A samples) | ≈ 0° until t ≈ 9 s, ≈ 90° after, sweeping during the hairpin | Within the 15° soft tolerance |
| DM2b `limb_max_pen` | 0 until just before 13.8 s; exceeds the 0.01 m gate at `t_first` ≈ 13.8 s and peaks at up to ≈ 0.05 m; 0 again after the turn | No contact; ≈ 0.25–0.30 m clearance at the hairpin (estimate; follows from the 0.05–0.10 m sweep range) |
| DVC | MA-static fails both tasks on replay; its selected candidate carries `St3_INVALIDATES_St2` (the static–dynamic gap estimand itself is computed on Track G) | MA, and probably S\*, S\*-struct and B×3, pass on seeds 11, 22, 33 |
| AC | n/a | MA's first patch after each finding touches the blamed prefix (`/lighting/sun/attach_to`; `/objects/table_01/transform`) |
| O7 lint competitor | The spec rule "light attached to a moving body" catches D3; the physics rule's straight-walk swing envelope is already covered by r_h, so it misses D7, as does L-sim unless it models the turning sweep | n/a |

**Claim boundary.** LPI is a transform check. Rendered shadow presence (DM1a) enters DVC only if promoted: 100% recall on defects D1 (robot shadow off), D2 and D16 and no false positives on clean controls over 3 seeds in both families ([05](05_environments_assets_and_benchmarks.md#96-substitution-rules-decided-at-g2b-recorded-in-prereg-1)). If promoted, Fig. 2 adds an outdoor panel: D2 (R07; the Jackal drives from 5 to ≈ 18 m from the elevated `yard_fixed` camera with an 8 m URP shadow distance, control 25 m, so its shadow fades in that view but not in the chase view) and D16 (R08; a cart with shadow casting off crosses the sunlit route at t ≈ 8–12 s), onset reported at stream B's 1 s resolution. If not, Fig. 2 shows LPI and DM2b only, and its caption says shadow validity is outside the primary outcome.

**Study 2 relevance.** The two fixes cross ownership (the sun belongs to the lighting service, the table to a zone owner, the passage to composition), so a by-object team can repair them only if the motion-time finding is routed through the blame map.

**More complex setups.** The brief asks about collisions "in more complex setups". The worked example has one or two hazards; complexity enters the design in four places. (1) Every Track G prompt is hazard-dense by construction: 8–20 catalogue objects, 1–3 lights with at least one shadowing the route, 3–6 spatial relations, a route within 0.5 m of at least two objects and at least one scripted mover crossing it ([05 §8.2](05_environments_assets_and_benchmarks.md#82-how-track-g-prompts-are-written)). (2) Each task records its hazard load (movers 1 vs ≥ 2, objects 8–13 vs 14–20, shadow requirement, curb or ramp); analyses are stratified by these features, descriptive only where a stratum has four or fewer blocks, and the same bins define the easy blocks of the coordination-tax estimate H-C (bins are a design judgment frozen in Prereg-1; [05 §8.3](05_environments_assets_and_benchmarks.md#83-difficulty-strata), [06 §6.3](06_evaluation_protocol.md#63-strata-moderators-sensitivities-interim)). (3) Study 2 scales the scene from N = 5 to N = 30 objects and reports slopes with N (OC5) and DVC against N, the test bed for FM10, context overflow ([§7](#7-hierarchical-vs-functional-vs-hybrid-construction-study-2)). (4) The prevalence arm measures the static–dynamic gap on 16 prompts written without the hazard template, so the gap is not only a property of prompts built to be hard ([05 §8.1](05_environments_assets_and_benchmarks.md#81-counts)). The **spatial relations** a prompt specifies are a static hard gate at t = 0; during the episode, the hard gate "no unscripted prop displaced > 0.1 m" fails any run in which a collision pushes an object out of place, and every child re-runs all gates, so a repair that breaks a relation (FM5) is caught ([05 §10.1](05_environments_assets_and_benchmarks.md#101-the-test_profile-registry), [§10.2](05_environments_assets_and_benchmarks.md#102-static-hard-gates-t--0-and-the-2-s-pre-roll)).

## 10. Preregistered negative predictions

Stating where multiple agents should **not** help makes a mixed outcome publishable and guards against reading every difference as support. Each prediction belongs to an existing hypothesis or analysis and is preregistered; result stories are in [08](08_paper_plan.md#7-result-patterns-and-pre-written-framings).

| Prediction (where multi-agent should not help) | Tested by | Reading if it holds |
|---|---|---|
| On the two VIS-0 tasks (D9 foot offset, D15 narrow door) MA ≈ MA-static, and every cell repairs them | PC-R negative half | The harness is not inventing a motion-time advantage |
| On single-defect Track R tasks with explicit pointer hints, MA ≈ S\* ≈ S\*-struct ≈ B×3 in repair, at lower worker-minutes and US$ for the single-context and retry cells, though S\* and S\*-struct read more input tokens (design judgment; after the research note's "S\* ≥ MA in repairs per dollar on a single named defect", [research note](research/notes/single_agent_failure_theory.md) §6) | H-S, H-SA estimate, cost table | Retries and one context suffice for one named defect (Kapoor et al. 2024) |
| On easy blocks MA costs ≥ 2× S\*-struct (tokens or worker-minutes) with no DVC gain | H-C | Coordination tax, reported as such |
| The MA − S\*-struct gap shrinks where S\*-struct's first-candidate visible-valid rate exceeds 45% | H-K | Kim's ceiling transfers to engine-grounded construction |
| C2 overall: inconclusive is the most likely outcome; equivalence is claimed only if the 90% interval falls inside ±15 points (attainable with probability ≈ 0.57 at 48 blocks and 20% discordance) | C2 | "Tools and evidence, not separate contexts" (Story-2) or "inconclusive", never "not agents" |
| For lintable defects verdicts suffice: MA ≈ MA-verdict on LINT tasks, and the lint suite and L-sim catch ≥ 80% of Track G dynamic failures (H-L fails) | H-T by class; H-L | Time-resolved evidence matters only for EMERGENT defects (Story-6) |
| The vision critic recalls fewer than half of dynamic violations; a same-family vision ensemble does not remove the exposure blind spot | H-V (O4); O8 | Deterministic metrics, not more vision agents, carry motion-time validity |
| Ensembles and meta-review reduce flips, not misses; meta-review barely moves recall | H-En (O8); O1 DL4 vs DL3 | Stage 2's cell F mechanisms stay offline |
| LLM-only selection without the gate filter does not beat gate-filtered BTL and may degrade as pools grow | H-Sel (O2) | Selection works through the gates, not the judge (Chen et al. 2024) |
| At N = 5 objects, single-context construction is at least as good as every decomposition, one owner per object included | Q2-H4 | Decomposition pays, if at all, only at larger N |
| The hybrid organisation is the most expensive without a validity gain | Q2-ε (pattern) | Replicates Kim's hybrid inefficiency; recommend by-function |
| The static–dynamic gap is smaller on prompts written outside the hazard template (design judgment) | Prevalence arm (estimate, no test) | Claims stay scoped to hazard-dense robot prompts |

For the estimate-only predictions, "≈" means that the paired difference's 95% confidence interval includes 0; it is reported as an estimate, never as a test (design judgment).

Two design choices follow from the same literature and are not tested: there is no debate stage (debate gains are largely explained by voting; Choi et al. 2025, secondary source), and there is no LLM supervisor (all three Nature papers moved control flow toward code).

## 11. Decisions and open items

**Decisions taken in this file (from the spine).**

1. "Multi-agent" means separate LLM contexts with role prompts and information scopes; tools, evidence and workflow are shared (KD3). C2 is MA vs S\*-struct; MA vs S\* is the gated H-SA.
2. Every component has a named ablation or is declared "not identified" ([section 5.2](#52-component-ablation-ledger)).
3. FM coding: deterministic proxies first, a second-family annotator, 20% blinded double-coding; single-context controls use overflow-only masking.
4. No debate stage and no LLM supervisor (design judgment).
5. The two-defect composite in [section 9](#9-worked-example-shadows-and-collisions-under-motion) is an illustration; confirmatory Track R tasks carry one defect each (design judgment).

**Open items.**

| Item | Decided by |
|---|---|
| C1 status from burn-in estimates s, g, r (confirmatory only if the projected effect is ≥ 0.20) | Operator decision OD-14, Thu 10 Dec 2026 |
| r_h (the humanoid's NavMesh radius) from smoke test T9 | Gate G1c (apartment reference), Fri 20 Nov 2026 |
| Whether D7 validates (otherwise reserve RR5, fallback FB11) | Gate G2b (yard-family validation), Wed 2 Dec 2026 |
| Whether DM1a (rendered shadow presence) is promoted to a hard gate; this decides whether "shadows" can be claimed | Gate G2b |
| S\*'s stronger variant (native tools vs JSON actions) and the masking policy | Burn-in W5–W6 (30 Nov–11 Dec 2026); decided at operator decision OD-14, Thu 10 Dec 2026 |
| MAST category shares (≈ 44.2/32.4/23.5 vs 41.77/36.94/21.30): to verify against the released dataset | Before the manuscript |
| Choi et al. (2025) was read only through a secondary summary: to verify before citing | Related-work check, W1 |
| Kim et al. and Tran & Kiela did not test embodied, multimodal, real-feedback settings; treated as priors, and EXT-0 tests generator dependence only if capacity allows | Prereg-1; extension checks |
| LPI's displacement term trips within the first steps for D3, earlier than the visible rotation at the turn; the paper should report both `t_first` values so Fig. 2 is not misread (raised in this file; design judgment) | Analysis code, W6 |
| Primary-code rule when several failure modes co-occur ([§4](#4-failure-mode-taxonomy); raised in this file) | Prereg-1 codebook, Fri 11 Dec 2026 |
| Whether family 2 (H-T, H-SA) opens on C2 alone if C1 is demoted to an estimate at OD-14 (recommended; design judgment); the spine fixes only the case where every confirmatory test rejects ([§5](#5-the-why-multi-agent-argument-as-a-chain-of-tests)) | Prereg-1, Fri 11 Dec 2026 |
| Whether a Track R C2 estimate of exactly zero counts as agreement in sign ([§5](#5-the-why-multi-agent-argument-as-a-chain-of-tests); raised in this file) | Prereg-1, Fri 11 Dec 2026, with the PI |
| FM3 and FM6 MAST cross-walk rules ([§4](#4-failure-mode-taxonomy); design judgment) | Prereg-1 codebook |
| That translating a directional light leaves its shadows unchanged, as the R09 walk-through assumes for t = 0–9 s ([§9](#9-worked-example-shadows-and-collisions-under-motion); design judgment) | Burn-in check on the R09 fixture, W5–W6 |
