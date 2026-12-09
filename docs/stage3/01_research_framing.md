# 01 Research framing: questions, thesis, hypotheses and glossary

## In plain terms

SceneLab already turns a text prompt into a Unity scene, runs that scene in the real engine, checks the result with ordinary code and repairs it with language-model agents. Stage 3 asks why several cooperating agents should do better than one capable agent, and it separates two possible reasons. The first is about evidence: a robot scene can be correct when it is planned and still fail once things move, for example when a sun attached to a walking figure swings every shadow, or a cart parks across the corridor the robot needs. The second is about organisation: given the same tools, the same evidence and the same budget, does splitting the work among agents with separate memories beat one agent that follows the same steps? This file states the questions, the claims we will test, what every likely result will mean (written before any data exist), what Stage 3 assumes from Stage 2, and the vocabulary used across the whole plan.

## In this file

- [How to read this plan](#how-to-read-this-plan): statement labels, evidence-strength codes, model scope.
- [Background](#background-what-stage-2-established-and-what-it-could-not-answer): what Stage 2 established and what it could not answer.
- [The study at a glance](#the-study-at-a-glance-studies-tracks-cells-and-outcome): studies, tracks, cells and the primary outcome that every later section refers to.
- [Research questions](#research-questions): the user's questions quoted, grouped as Q1–Q6 with a one-line answer each, and mapped to six research questions.
- [Thesis](#thesis) and [Contributions](#contributions).
- [Hypotheses, nulls and preregistered readings](#hypotheses-nulls-and-preregistered-readings).
- [Claim-to-evidence map](#claim-to-evidence-map).
- [Scope, construct and non-goals](#scope-construct-and-non-goals).
- [Stage 2 entry preconditions](#stage-2-entry-preconditions).
- [Decisions and open items](#decisions-and-open-items).
- [Glossary](#glossary): every acronym and ID used anywhere in the plan, alphabetised.

Every internal ID is expanded the first time it appears in this file and is defined in the [Glossary](#glossary). The authoritative design record is the plan spine ([research/design_history/spine_v2.md](research/design_history/spine_v2.md)); this file expands its sections S0 and S1.

## How to read this plan

| Label | Meaning |
|---|---|
| **Assumed from Stage 2** | Exists and works when Stage 3 starts, because Stage 2's six exit gates X1–X6 are closed (see [Stage 2 entry preconditions](#stage-2-entry-preconditions)). Audited in the first week, not re-litigated. Reconciled with the real Stage 2 close in [00](00_stage2_reconciliation.md), which wins where it records a difference. |
| **Built in Stage 3** | New engineering: contracts, scene families, robot drivers, motion-time gates, experimental cells, operations. Scheduled in [07 §3](07_work_plan_timeline_and_risks.md#3-task-backlog-with-acceptance-tests). |
| **Research claim to be tested** | A hypothesis with a stated null, a decision rule and a reading of the null fixed before data exist. |
| **(design judgment)** | A choice the team made on argument, not on a sourced fact. |
| **(estimate)** | A number projected before it can be measured; replaced by the measured value when available. |
| **(to verify)** | A fact not yet verified; it stays marked until checked and does not enter the paper unmarked. |

**Evidence-strength codes** (used in the mapping tables and the hypothesis tables): **C** confirmatory test under familywise error control; **G** gated family-2 test: always estimated, but significance-tested only if every confirmatory test rejects, otherwise reported as an estimate; **PC** positive control; **S** secondary estimate, reported with intervals and no significance language; **D** descriptive study; **DES** design argument; **POL** policy; **O** or **OFF** offline analysis on stored evidence; **EXP** exploratory.

**Model scope.** Every construction role in every confirmatory run uses one model, served through the alias `deepseek-flash`, which has served DeepSeek-V4.1-Flash since 2026-09-10 ([research note](research/notes/gap_single_agent_control.md) §1). Every claim is therefore scoped "with DeepSeek-V4.1-Flash" (key decision KD13). The served version and request id are logged per call, and an alias change is a recorded deviation. A second model family, Claude Haiku 5.5, is used only for offline judging, failure-mode annotation and the first capacity-triggered extension, EXT-0, which replicates the organisation contrast with Haiku as generator.

**Calendar.** Plan weeks run from W0 (Mon 26 Oct 2026) to W17 (Mon 22 Feb 2027); dated gates G0–G8 mark exit evidence, and submission is Fri 26 Feb 2027 ([07 §5.2](07_work_plan_timeline_and_risks.md#52-gates)).

## Background: what Stage 2 established and what it could not answer

**Established (assumed from Stage 2, with exit gates X1–X6 closed).** SceneLab turns a prompt into a typed `SceneSpec` (the scene specification), builds it with an owned, deterministic C# builder in Unity 6000.3.25f1 (Unity 6.3 LTS, the long-term-support release; Universal Render Pipeline URP 17.3) on one laptop with an RTX 3060 graphics card (GPU; under Ubuntu with Unity on Vulkan since 14 Oct 2026, decision DEC-14), and runs three fenced batch launches per job: build, EditMode tests, and PlayMode with frame capture. A Python verifier recomputes 14 hard gates from the raw output bytes, so validity never rests on a model's word. Failures are routed to critics, an evolution role and a pairwise tournament, and the winner is replayed on three seeds [11, 22, 33] and exported as a hash-verified bundle that re-verifies offline with zero model calls ([research note](research/notes/scenelab_stage2_map.md) §1). Real runs repaired geometry, lighting, motion and framing defects for cents per run (at most US$0.19) and 17–51 minutes each, and exposed 13 defects that 705 offline tests had missed (§8 of the same note). The 24-run engineering A/B campaign gave identical first-pass success (6/12 vs 6/12) but repaired 0/6 hard failures in condition A (no execution feedback) against 6/6 in condition B (execution feedback with values), at US$0.170 vs US$0.397 in total ([research note](research/notes/scenelab_stage2_pm_report_2026-10-09.md), section "Engineering A/B campaign (slide 7)"). By the close on 15 Oct 2026, V had been frozen against two AI agent raters (DEC-17), seeded-defect repairs had been accepted under it, and a D/F engineering comparison had run (D 11/12, F 10/12 accepted; four fixtures, no claim) ([00 §1](00_stage2_reconciliation.md#1-what-the-plan-assumed-and-what-stage-2-delivered)).

**Not answerable by Stage 2's design.** Stage 2 has one procedural family, `pipe_v1` (a 20 m pipe), with a kinematic waypoint robot, and its hard gates are "the family's, not the prompt's" ([research note](research/notes/scenelab_stage2_map.md) §4). Its A–F condition ladder adds one mechanism per rung, so it is successive rather than factorial, no component's isolated effect is identified (§3, §5), and its only D/F comparison is an engineering check on four fixtures. There is no single-agent control with the same tools, so "multi-agent" and "more tools" are confounded. Stage 2's evolution prompt contained the seeded defects' target constants when the A/B campaign ran (Stage 2 decision DEC-9; removed on 13 Oct 2026), which confounds condition B's repairs until a clean re-run exists. Motion is checked only as waypoint arrival and contact counts; luminance ratios cannot see exposure errors of ±3.5 EV (exposure value, in stops); and the final visual assessor V was calibrated only against two AI agent raters (DEC-17, DEC-25), so its acceptances are agent-rated. Stage 3 therefore asks the two questions Stage 2 could not: is motion-time evidence needed to make robot scenes valid, and does multi-agent organisation matter once tools and evidence are equal? The sequential multi-role baseline in the literature, UniGen (UniGen 2025), has four stateless roles, a compiler as its only automatic critic and no ablation ([research note](research/notes/unigen_baseline.md) §1–§3), so it cannot answer them either.

## The study at a glance: studies, tracks, cells and outcome

This section defines the conditions that the research questions, thesis and hypotheses refer to. Full designs are in [04](04_single_agent_failure_modes_and_ablations.md), [05](05_environments_assets_and_benchmarks.md) and [06](06_evaluation_protocol.md).

**Studies.** **Study 1** (why multi-agent) is the confirmatory study. **Study 2** (construction organisation) is descriptive. **Study 3a** (asset grounding) and **Study 3b** (template exemplars) are secondary and go to the paper's supplement. **Offline studies O1–O8** analyse stored evidence with no new Unity jobs.

**Families and robots (built in Stage 3).** Two new scene families: indoor `apartment_v1` and outdoor `street_yard_v1`. Each uses a Clearpath Jackal (a wheeled robot with an owned physics drive) and a kinematic humanoid avatar (the Unity Starter Assets rig, or a CC0 fallback decided in week W1) standing in for a humanoid robot. Robot-dynamics claims (tip-over, slip) are made for the Jackal only.

**Tracks.** A *block* is one task run under every cell of its track; blocks are the statistical unit.
- **Track G (generation):** non-seeded, hazard-dense prompts, 32 at the full design size S-full (16 per family; 8 per family × robot combination), 40 at the larger size S-plus, 24 at the minimum size S-min. Every prompt specifies lights at given poses, route–object proximity and at least one scripted mover crossing the robot's route.
- **Track R (repair):** 16 seeded dynamic-defect tasks, each a clean reference scene plus one hidden defect the prompt never mentions. Each defect carries a *lintability* label: **VIS-0** (visible in t = 0 evidence or the shared pre-check; a negative control), **LINT-spec** (catchable by a spec-structure lint), **LINT-geom** (catchable by a geometric or kinematic forward lint), **EMERGENT** (depends on physics or animation outcomes not stated in the spec). Composition: 6 EMERGENT, 8 LINT, 2 VIS-0.
- **Prevalence arm:** 16 robot-scene prompts written by rater RB (defect-blind, did not build the system) *without* the hazard template, to measure the static–dynamic gap outside it.
- **Design size:** an outcome-blind ladder of six sizes (S-plus, S-full, S-mid, S-lean, S-min, S-min/FB5) is applied at gate G3 (11 Dec 2026) from measured job time and unattended capacity; it buys blocks first and drops the secondary free single-agent cell S\* (below) on Track G before it drops blocks ([06 §2.4](06_evaluation_protocol.md#24-capacity-and-the-outcome-blind-size-rule)). Block counts in this file are for S-full unless stated.

**Cells (Study 1 conditions).**

| Cell | What it is | Tracks |
|---|---|---|
| **MA** | The multi-agent system: Stage 2's configuration D (three planners, immutable candidate tree, tournament, one vision trajectory) extended with motion-time evidence, invalidation events and three planner strategies; a functional critic, a vision critic, an evolution role and a pairwise ranker using the Bradley–Terry–Luce model (BTL), each in its own context | G, R |
| **MA-static** | MA restricted to t = 0 evidence: static checks plus a 2 s settle pre-roll ("prior-practice verification") | G, R |
| **MA-verdict** | MA seeing static values plus only the names and pass/fail of dynamic gates and dynamic obligations | R |
| **MA-1shot** | Derived replay-only arm: MA's best round-0 root replayed without refinement; no extra model calls | G (replays only) |
| **S\*-struct** | One context forced through MA's rounds, strategy prompts, pushed critic evidence and stop rule, with the same nine tools and caps as S\*; the comparator for the organisation test C2 (below) | G, R |
| **S\*** | One free tool-using context with the same nine tools, pulling evidence as it chooses | G (dropped at the S-lean size and below), R |
| **B×3** | Three independent chains of Stage 2's condition B (execution feedback with values; no vision, no tournament) of at most 3, 3 and 2 executions; best chain selected. Chain 1 read alone is **B(k = 1)** | R |
| **A** | A UniGen-like sequential role chain that sees only compile/import errors and the *names* of failed gates (Stage 2's variant A1) | R |
| **F**, **S\*-static** | Stretch only: MA plus three vision trajectories and meta-review (extension EXT-2); S\* with t = 0 evidence (extension EXT-3) | R |

**What separates MA from S\*-struct.** Only context separation and information scoping, plus critic concurrency 2 in MA, which affects wall clock only. Tools, evidence, strategies, rounds, stop rule, caps and model are identical (key decision KD3). This answers the "it is the tools or the workflow, not the agents" objection by construction.

**The two confirmatory tests.** **C1** tests hypothesis **H-E** (evidence): MA vs MA-static on Track G. **C2** tests hypothesis **H-O** (organisation): MA vs S\*-struct on all blocks of both tracks. Everything else is a gated test, a positive control, a secondary estimate, an offline analysis or a descriptive study ([Hypotheses](#hypotheses-nulls-and-preregistered-readings)).

**Primary outcome.** **DVC (dynamic-valid completion):** the selected candidate passes every static and dynamic hard gate and every scenario obligation on all three jittered replay seeds [11, 22, 33], with required entities present, recomputed from engine bytes by non-model code, over all started runs (key decision KD2); a run that hits a cap keeps its best visible-valid candidate, one that passes every gate its cell can see (selection rules per cell in [03 §9.3](03_agent_architecture.md#93-selection-and-replays)). The scenario obligations **OB-MOVE** (requested movers keep moving and cross the route), **OB-PROX** (requested route–object proximity holds), **OB-LIGHT** (lights stay at their specified poses), **OB-SHADOW** (requested shadows are visible; hard only if rendered shadow presence is validated) and **OB-ROBOT** (robot type, start and goal regions unchanged) stop a cell from "repairing" a dynamic failure by deleting what the prompt asked for. Secondary outcomes: **DVC-heldout** (held-out seeds [44, 55, 66] with wider jitter; seed 66 also swaps the reference controller) and **DVC-all** (DVC including any gate demoted by the rater acceptance check). A Track R *repair* also requires the defect's detecting metric back in its control band on all replays and the protected objects intact.

**Budget.** Cells are matched on executions (8 in-loop plus 3 replays), Unity worker-seconds and in-loop wall clock; tokens and dollars are reported, not matched (key decision KD7). The paper says "matched on executions, worker-seconds and wall clock", never "compute-matched".

## Research questions

### The user's questions, grouped as Q1–Q6 (design judgment)

The brief ([research/BRIEF.md](research/BRIEF.md)) is quoted verbatim in the spine as fourteen requests, **B1–B14**; the full coverage matrix is in the [README](README.md). The brief does not number its questions: for framing, this file groups the fourteen requests into six questions **Q1–Q6**, by theme and roughly in the order asked (the grouping is this plan's, not the user's). Q2 and Q3 are the questions behind the Study 2 and Study 3 hypothesis names (Q2-H1..Q2-H5, Q3-H1..Q3-H2). The one-line answers are the plan's answers (design judgment); the evidence that backs each is in the research-question table below.

| Q | The user's words (verbatim excerpts) | Brief items | Plan's answer in one line | Research question |
|---|---|---|---|---|
| Q1 | "Learn some inspirations from these papers" | B1 | 29 mechanisms from the three Nature papers, each with one fate; their shared patterns; and the one thing none of the papers showed, a single-agent baseline matched on budget, which the organisation test C2 supplies ([02 §5.4](02_inspirations_nature_papers.md#54-fate-summary-of-the-29-mechanisms)) | RQ1 |
| Q2 | "think how we use multiple agents to add scenes, objects, and their properties. One possibility is to organize agents hierarchically to control different objects, while the other is to assign agents by function, for example, scene generation, object placement, motion, and physics." "We need to design the agent roles based on how Unity actually works." | B2, B3, B6 | Neither pure form: verification is split by evidence type (two critics) and construction follows Unity's state ownership, through typed, ownership-scoped patches to one deterministic builder; Study 2 measures by function, by object group, by object and the hybrid ([03 §4](03_agent_architecture.md#4-by-object-or-by-function-the-answer)) | RQ2 (B2 is a design deliverable in [03](03_agent_architecture.md); B6 is a design deliverable whose consequence RQ2 measures) |
| Q3 | "The agents could also search for suitable models in the Unity Asset Store and learn from templates or existing open-source projects" | B4, B5 | Agents may not query the Asset Store under its terms: scouts query open sources and write Store search strings for a human; owned extractors turn templates and open-source scenes into typed fragments, and Study 3b tests retrieved against random exemplars ([03 §11](03_agent_architecture.md#11-asset-template-and-open-source-scouts-asset-admission)) | RQ3 |
| Q4 | "why we need multi agents, or in other words, why using a single agent is insufficient. To answer this, we need to identify the failure modes of a single agent. Another way to think about it is similar to conducting ablation tests for our multi-agent components. Then we can build the cases for why you need to add those elements from the three Nature papers, for example, why we need interactive refinement." "we can specify the lighting location and the spatial relationships of objects placed in the scene, but then we need to check, when they are in motion, whether the shadows still make sense or whether there are collisions in more complex setups" | B7, B8, B9, B10 | Single-agent failure modes FM1–FM12 are coded per run; evidence (C1) is separated from organisation (C2); a component ablation ledger names what is and is not identified; refinement is tested as MA vs MA-1shot; collisions and light poses under motion are hard gates, rendered shadows only if validated ([04 §5](04_single_agent_failure_modes_and_ablations.md#5-the-why-multi-agent-argument-as-a-chain-of-tests)) | RQ4 (B9 also feeds RQ1) |
| Q5 | "We can use the SceneLab to test a couple of environments. One may have humanoid or wheeled robots, and we can place them in indoor rooms or outdoor environments. There are many assets available online and we can search and get some inspirations." | B11, B12 | A Clearpath Jackal and a kinematic humanoid avatar in both an indoor apartment and an outdoor street-yard family, built from permissively licensed and Unity Companion License assets with provenance; Asset Store packs serve only as human inspiration ([05 §4](05_environments_assets_and_benchmarks.md#4-the-scene-families)) | RQ5 (B12 also feeds RQ3) |
| Q6 | "assume Stage 2 of SceneLab is implemented; make a Stage 3 plan that answers these research questions and reaches a conference-letter level report" "the UniGen repo is at git@github.com:yxwan123/UniGen.git with report at https://arxiv.org/abs/2509.26161" | B13, B14 | A letter for IROS 2027 (the IEEE/RSJ International Conference on Intelligent Robots and Systems), with IEEE Robotics and Automation Letters (RA-L) as fallback, preregistered, with a minimum publishable result; "Stage 2 implemented" means exit gates X1–X6 closed, audited in week W0; UniGen's information flow is reproduced as cell A, never its numbers ([02 §7](02_inspirations_nature_papers.md#7-unigen-as-the-sequential-baseline)) | RQ6 |

### Research questions RQ1–RQ6

| RQ | From | Question | Answered by | Strength |
|---|---|---|---|---|
| RQ1 | Q1, Q4 (B1, B9) | Which mechanisms of The AI Scientist (Lu et al. 2026), Co-Scientist (Gottweis et al. 2026) and Robin (Ghareeb et al. 2026) transfer to engine-grounded construction of Unity scenes, objects and properties, and which survive a matched-cap test? | Mechanism ledger, 29 mechanisms with one fate each ([02 §5.4](02_inspirations_nature_papers.md#54-fate-summary-of-the-29-mechanisms)); confirmatory tests C1 (evidence: MA vs MA-static) and C2 (organisation: MA vs S\*-struct); the component ablation ledger ([04 §5.2](04_single_agent_failure_modes_and_ablations.md#52-component-ablation-ledger)); offline studies O1–O8 ([06 §10](06_evaluation_protocol.md#10-offline-studies-scaling-curves-and-pareto-reporting)) | DES + C |
| RQ2 | Q2 (B3, B6) | How does organising construction agents by function, by object group, by object, or along Unity's state ownership affect static vs dynamic cross-object conflicts, invalidation misses and cost from 5 to 30 objects? | Study 2 (descriptive; [04 §7](04_single_agent_failure_modes_and_ablations.md#7-hierarchical-vs-functional-vs-hybrid-construction-study-2)); coupling metrics CM1 (share of accepted patches whose events land in global domains such as lighting or navigation) and CM2 (share that flip a gate outside the patch's own domain), logged in every Study 1 run | DES + D |
| RQ3 | Q3, Q5 (B4, B5, B12) | Can retrieval agents ground construction in licensed assets and templates without wrong licence or asset claims, within the Asset Store terms, and do retrieved exemplars raise first-pass validity? | Study 3a (asset grounding) and Study 3b (exemplars); the asset admission policy in [03 §11](03_agent_architecture.md#11-asset-template-and-open-source-scouts-asset-admission) | POL + S |
| RQ4 | Q4 (B7–B10) | Which single-agent failure modes occur? Is motion-time evidence needed (hypothesis H-E, "evidence")? With identical evidence, tools and workflow, do separate contexts beat one context (hypothesis H-O, "organisation"), and does the multi-agent system beat a free single agent (H-SA, "practical single agent") and retries (H-S, "sampling")? Which components carry the effect? In the brief's example: do placed lights stay put, do rendered shadows remain valid, and do the robot, its limbs and props collide once things move? | Study 1; failure-mode coding (FM1–FM12, [04 §4](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy)); component ablation ledger. For the example: light-pose invariance (LPI, every light the task fixes stays at its pose) and the collision gates DM2a (robot–obstacle) and DM2b (limb or hand–prop) are hard gates inside DVC; rendered shadow presence DM1a is hard only if validated at gate G2b (Wed 2 Dec 2026), otherwise soft and the shadow claim is withdrawn; worked example in [04 §9](04_single_agent_failure_modes_and_ablations.md#9-worked-example-shadows-and-collisions-under-motion) | C + G + S + OFF; for the example, C (collisions, LPI) + conditional (shadows) |
| RQ5 | Q5 (B11, B12) | Do the answers hold indoors and outdoors, with a wheeled robot and a kinematic humanoid avatar standing in for a humanoid robot, built from online licensed assets? | Family × robot strata of Study 1 ([05 §4](05_environments_assets_and_benchmarks.md#4-the-scene-families), [05 §5](05_environments_assets_and_benchmarks.md#5-robots-and-motion-drivers)) | D (family × robot strata) |
| RQ6 | Q6 (B13, B14) | Can this be reported as a preregistered, cap-matched, offline-verifiable letter produced on one laptop? | Evaluation protocol, work plan and paper plan ([06](06_evaluation_protocol.md), [07](07_work_plan_timeline_and_risks.md), [08](08_paper_plan.md)) | None (a deliverable, not a test) |

B2 ("think how we use multiple agents to add scenes, objects, and their properties") has no research question of its own: it is a design deliverable answered in [03 §5](03_agent_architecture.md#5-how-agents-add-scenes-objects-and-properties), where scenes, objects and properties are added by typed, ownership-scoped patches to one deterministic builder. B6 ("design the agent roles based on how Unity actually works") is likewise answered by design in [03 §3](03_agent_architecture.md#3-how-unity-works-and-what-it-forces-on-role-design): roles follow Unity's split between per-object and global state. Its main consequence, construction along Unity's state ownership, is measured descriptively under RQ2 (Study 2), which is why B6 appears in RQ2's row.

## Thesis

**Thesis (design judgment).** For hazard-dense robot scenes, validity requires motion-time evidence; whether keeping roles in separate contexts adds validity beyond that evidence, at matched executions, is measured rather than assumed.

The thesis has three parts. Each part names the result that would refute or limit it.

| Part | Statement | Refuted or limited by |
|---|---|---|
| **Th-E (evidence)** | Shadows, contacts and route clearance are cross-object, time-dependent properties that exist only after build and PlayMode ([research note](research/notes/unity_mechanics.md) §5, §10). For hazard-dense robot prompts, making a scene valid requires observing it in motion. This is a property of the *evidence*, not of the number of agents. | C1 does not reject (or, if C1 has been demoted to estimation, its 95% interval includes 0) with the manipulation check passed (burn-in shows that at least 20% of statically valid first candidates fail dynamically, so the prompts do create a gap to close). |
| **Th-O (organisation)** | With the same evidence, tools, workflow and caps, keeping planning, critique, evolution and ranking in separate, scoped contexts improves validity, through less self-verification, fewer regressions and less neglect. | The C2 90% interval lies entirely below +15 percentage points (pp), the smallest effect size of interest (SESOI, defined under [C2](#c2-hypothesis-h-o-organisation)). Budget-matched studies favour single agents outside decomposable tasks ([research note](research/notes/gap_org_structures.md) §1; Kim et al. 2025; Tran & Kiela 2026), so "inconclusive" is the most likely C2 outcome under the literature prior, and the paper says so. |
| **Th-C (construction)** | Construction should be decomposed along Unity's state ownership rather than by pure object grouping or pure function. | Descriptive only: not falsifiable at 6–9 paired instances. Reported as a direction with every instance shown. |

## Contributions

1. **Motion-time verification for robot scenes built by large language models (LLMs).** Byte-recomputed dynamic gates (collisions including limbs and hands, navigation staleness, foot–floor penetration, Jackal tip-over, light-pose invariance, and rendered shadow presence once validated), checked against a seeded-defect library with clean controls and lintability labels, plus the measured static–dynamic gap on non-seeded hazard-dense prompts and on prompts written outside the hazard template.
2. **A preregistered "why multi-agent" study** matched on executions, worker-seconds and wall clock (tokens reported, not matched). It separates evidence (MA vs MA-static, MA-verdict) from context separation (MA vs S\*-struct), and adds a free single agent (S\*), retries (B×3) and a one-shot arm, with all-run denominators and held-out replays. No surveyed scene-generation ablation is matched this way ([research note](research/notes/prior_work_scene_generation.md) §1).
3. **A Unity-grounded construction-organisation study (descriptive):** by function vs by object group vs by object vs an ownership hybrid, with and without invalidation notifications, at 5–30 objects with equalised information.
4. **An open, licence-clean benchmark kit:** SceneSpec v2 with per-role write maps, scenario obligations and an invalidation protocol; two scene families; the Track G and Track R tasks; the defect library with lintability labels; a frozen lint suite and kinematic simulator; a catalogue of permissively licensed and Unity Companion License assets with provenance; Robin-style asset-grounding results; offline-verifiable bundles.

**Novelty, narrowed.** The novel element is the *measured evidence ladder* (plan-time vs verdict-level vs time-resolved evidence, labelled by how lintable each defect is) together with the *context-separation control*, for LLM construction of robot scenes. Temporal verification in engine loops already exists: Cutscene Agent (Cutscene Agent 2026) scrubs a cutscene's timeline for collisions in Unreal and dispatches fixes; SceneWeaver (SceneWeaver 2025) resolves collisions and boundary violations by physics-based optimisation inside a reflective loop and evaluates stability with an Isaac Sim settle test; SAGE, PhyScensis and SceneSmith (2026) run a physics simulator inside the generation loop to check that a static scene settles, which is the practice MA-static's settle pre-roll represents; ChatScene (2024) keeps driving scenarios whose simulated rollouts end in collisions; LLMR (LLMR 2023) has a Unity Inspector with compile and runtime checks. So "first to verify over time" is **not** claimed. Also not claimed: refinement with a vision-language model (VLM) in the loop, static collision gates, functional Unity agents, layout motifs, subtree merges, or simulation feedback loops in general ([02 §8.2](02_inspirations_nature_papers.md#82-cited-not-claimed)). The related-work check ([related_work_check](related_work_check.md)) found no work that ablates motion-time evidence for scene validity or compares a budget-matched single-context control with a multi-agent scene builder; novelty sentences for both possible shadow outcomes are pre-written in [08 §3](08_paper_plan.md#3-draft-abstract-and-novelty-sentence).

## Hypotheses, nulls and preregistered readings

Every hypothesis below is a **research claim to be tested**. Block counts are for S-full; [06 §2.3](06_evaluation_protocol.md#23-design-sizes-runs-demand-and-test-sizes) gives every size. Status codes are those of [How to read this plan](#how-to-read-this-plan).

### Testing structure (key decision KD1)

- **Confirmatory family.** Holm's step-down procedure at familywise α = 0.05 over C1 = H-E and C2 = H-O. Each is an exact two-sided sign test on paired block differences in DVC (equivalent to an exact McNemar test on discordant blocks). The effect is the paired risk difference Δ with a Newcombe 95% confidence interval, plus a 90% interval for the ±15 pp reading ([research note](research/notes/evaluation_methodology.md) §3).
- **C1 status rule, fixed before any confirmatory run.** Burn-in on development prompts estimates, with Wilson intervals, **s** (MA-static's first-pass static-valid rate), **g** (the share of statically valid first candidates that fail dynamically), **r** (MA's repair rate of dynamic failures) and **p01** (the share of blocks where MA fails and the comparator passes). The *manipulation check* passes if g ≥ 0.20; it governs how a null on H-E is read. C1 stays confirmatory only if the projected effect Δ1 = s·g·r ≥ 0.20 after at most one template-hardening pass (more hazards per prompt). Otherwise C1 becomes estimation-only and C2 is tested alone at α = 0.05. At g = 0.20, s ≈ 0.75 and r ≈ 0.5–0.7, Δ1 ≈ 0.08–0.11 and C1's power would be below 0.2, which is why the rule exists. The operator and principal investigator (OP) takes this as operator decision OD-14 (Thu 10 Dec 2026), and it is recorded in the first preregistration, Prereg-1 (Fri 11 Dec 2026) ([06 §5.2](06_evaluation_protocol.md#52-c1s-status-is-decided-before-the-data)).
- **Family 2, serial gatekeeping.** H-T (time-resolved motion evidence vs dynamic verdicts: MA vs MA-verdict) and H-SA (MA vs the free single agent S\*) are always estimated, and are tested by Holm at α = 0.05 only if every confirmatory hypothesis has been rejected; otherwise they are reported as estimates and any exact p-value is labelled descriptive. After a C1 demotion, Prereg-1 states whether the gate opens on C2 alone. Passing α from parent to child was considered and rejected because it costs the confirmatory tests power ([06 §5.4](06_evaluation_protocol.md#54-second-family-serial-gatekeeping)).
- **Everything else** is a secondary estimate, an offline analysis or descriptive, with no significance language. Strata of four or fewer blocks are descriptive only.
- **Projected power.** At S-full (32 Track G blocks for C1, 48 blocks for C2), projected Holm power is 0.73/0.81 for Δ1/Δ2 = 0.30/0.25 at p01 = 0.05 (estimate); Prereg-1 replaces these planning values with burn-in projections. The full grid, including C2 tested alone, is in [06 §6.2](06_evaluation_protocol.md#62-power-planning-values-prereg-1-replaces-them-with-burn-in-projections).

### C1: hypothesis H-E (evidence)

| Field | Content |
|---|---|
| Statement | For hazard-dense robot prompts, plan-time (t = 0) validity does not imply run-time validity, so motion-time evidence from a 30 s PlayMode episode raises DVC. |
| Mechanism | Failure mode FM3 (static reasoning about dynamics), through failure mechanism MECH-4 (facts that exist only after execution): contacts, route clearance and shadows are produced by the build and the episode, not by the spec (thesis part Th-E). |
| Cells compared | MA vs MA-static on Track G (32 blocks at S-full; 40 at S-plus; 24 at S-min). |
| Primary metric | DVC. Two estimands are reported first: the prevalence of the static–dynamic gap among MA-static winners (claimed only if its 95% lower bound is at least 0.10) and MA's repair rate of dynamic failures. C1 is also reported on DVC-heldout and with an execution-matched sensitivity (MA's ledger truncated at MA-static's execution count per block, selection re-applied). |
| Expected direction | MA > MA-static. |
| Null | No paired difference in DVC between MA and MA-static. |
| Preregistered reading of a null | Manipulation check failed: *inconclusive* (result story Story-5). Manipulation check passed and the positive control PC-R positive: "static evidence suffices for these prompts", and the paper becomes a benchmark plus a negative result (Story-4). Manipulation check passed but PC-R failed: the harness or agent defect is investigated and disclosed before any reading (PC-R row below). C1 demoted before the campaign: H-E is reported as an estimate with its 95% interval and no necessity claim; if C2 is also null, Story-5. Stories are listed in [08 §7](08_paper_plan.md#7-result-patterns-and-pre-written-framings). |
| Status | C, unless demoted to estimation by the C1 status rule before any confirmatory run. |

### C2: hypothesis H-O (organisation)

| Field | Content |
|---|---|
| Statement | With identical evidence, tools, workflow, caps and model, separating planning, critique, evolution and ranking into scoped contexts raises DVC over one context forced through the same rounds. |
| Mechanism | Thesis part Th-O: less self-verification (MECH-1, the verification gap; FM1 unverified self-assessment), fewer regressions (MECH-2, compounding error and forgetting; FM5 constraint forgetting), less neglect (FM8) and fewer reworded repeats (FM9 degeneration of thought). |
| Cells compared | MA vs S\*-struct on all blocks (48 at S-full: 32 Track G plus 16 Track R). A claim needs the same sign in Track G and Track R. The estimand is MA's advantage over the preregistered mixture of generation and repair tasks (2:1 at S-full; the ratio follows the design size chosen at G3, for example 40:16 at S-plus and 24:16 at S-min). |
| Primary metric | DVC; estimate and 95% interval always reported, overall and by track. Precision target: Newcombe 95% half-width at most 0.15 (expected 0.11–0.15 at n = 48 with 20–30% discordant blocks). A thinking-token-matched sensitivity reads both cells' anytime curves (best-so-far validity against resources spent) at equal reasoning tokens (Tran & Kiela 2026). |
| Expected direction | MA > S\*-struct. Under the literature prior "inconclusive" is the most likely outcome, and the paper says so. |
| Null | No paired difference in DVC between MA and S\*-struct. |
| Preregistered reading of a null | 90% interval inside ±15 pp: "no organisational effect of 15 pp or more", never "not agents". S\*-struct > MA is read as a "coordination tax" (Story-3) only if the two-sided exact test rejects in its favour at C2's Holm level. Otherwise: "inconclusive / no large effect". Equivalence is claimed only when attained (probability about 0.57 at n = 48 with 20% discordance and no true effect). If C2 rejects but Track G and Track R differ in sign: no organisational claim; the by-track estimates are reported as track-dependent. |
| SESOI | ±15 pp, the smallest effect size of interest (design judgment): the smallest difference the design can resolve at n = 48, and the smallest DVC gain that would justify maintaining a separate multi-context orchestration rather than one context with the same tools and workflow. Readers with a smaller SESOI read the interval. |
| Status | C. |

### Gated tests, positive control and secondary estimates (Study 1)

Comparisons on Track R are scored with the repair criterion (DVC plus the detecting metric back in its control band, protected objects intact). Failure modes FM1–FM12 and mechanisms MECH-1..MECH-4 are detailed in [04 §3](04_single_agent_failure_modes_and_ablations.md#3-the-literature-case) and [04 §4](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy).

| ID | Status | Statement | Mechanism | Cells compared (data) | Primary metric | Expected | Null | Preregistered reading of a null |
|---|---|---|---|---|---|---|---|---|
| H-T | G (child of C1) | Time-resolved motion evidence (values, first-violation time `t_first`, violation-time frames) beats dynamic verdicts | A gate name localises a lintable defect, not an emergent one (FM3, MECH-4) | MA vs MA-verdict; Track R non-VIS-0 tasks (14) | Track R repair | MA > MA-verdict, largest on EMERGENT | No difference | "Verdicts suffice; time-resolved evidence adds nothing." If only EMERGENT differs: Story-6, "verdicts suffice for lintable defects" |
| H-SA | G (child of C2) | MA beats a free single agent with the same tools | Context separation, forced workflow and pushed evidence together | MA vs S\*; all blocks where S\* ran | DVC | MA > S\* | No difference | "A free single agent with the same tools matches MA" |
| PC-R | PC | Seeded motion-time defects are repaired only with motion-time evidence | Harness check on known defects (FM3) | MA vs MA-static; Track R LINT and EMERGENT tasks, VIS-0 tasks as negative controls | Track R repair | MA > MA-static on LINT and EMERGENT; ≈ on VIS-0 | No difference where expected, or a difference on VIS-0 | Harness or agent defect: investigated and disclosed |
| H-I | S | Interactive refinement adds validity beyond choosing among three roots | Refinement acts on facts seen only after execution (MECH-4) | MA vs MA-1shot; Track G | DVC | MA > MA-1shot | No difference | "One-shot generation plus selection suffices" |
| H-W | S | Forcing MA's workflow onto one context helps it | Pushed evidence and fixed rounds counter under-exploration (MECH-3) and neglect (FM8) | S\*-struct vs S\* | DVC | S\*-struct > S\* | No difference | "Workflow adds nothing for one context" |
| H-L | S | A frozen lint suite plus the kinematic simulator L-sim (offline study O7) catch fewer than 80% of Track G dynamic failures | EMERGENT failures depend on physics and animation outcomes absent from the spec (MECH-4) | O7 rules on Track G MA-static winners, Track R parents, burn-in failures | Recall with 95% confidence interval (CI); effort stated (2 person-days) | Recall < 0.80 | Recall ≥ 0.80 | "A static linter or cheap kinematic simulation suffices"; H-E is narrowed to what they miss |
| H-S | S | MA beats retries at matched executions | Structure (vision, cross-lineage evolution, tournament, strategies) vs sampling (Kapoor et al. 2024); MECH-3 | MA vs B×3; Track R | Track R repair | MA > B×3 | No difference | "Retries suffice" |
| H-G | S | Execution values beat gate names | Grounded feedback closes the verification gap (MECH-1, FM1; Huang et al. 2023; Stechly et al. 2024) | B(k = 1) vs A; Track R | Track R repair | B(k = 1) > A | No difference | "Stage 2's 0/6 vs 6/6 was pipe-specific or inflated by DEC-9" |
| H-R | S | Single-context regressions per step exceed MA's and rise with depth | Compounding error and forgetting (MECH-2, FM5) | S\*, S\*-struct vs MA; analysed conditional on whether the regressed constraint's evidence had been masked from context | Regressions per step vs depth | Higher and rising in S\*, S\*-struct | No difference | "Branching adds nothing against regression; any effect is the masking harness" |
| H-N | S | Single contexts more often end with a visible failure that no later patch targeted | Neglect (FM8; MECH-1) | S\*, S\*-struct vs MA | Neglect rate, judged by the blame-map pointer | Higher in S\*, S\*-struct | No difference | "No single-context neglect" |
| H-C | S (negative) | On easy blocks MA costs at least 2× S\*-struct (tokens or worker-minutes) with no DVC gain | Coordination overhead (Kim et al. 2025) | MA vs S\*-struct; easy-block moderator (definition fixed in Prereg-1; to define; [06 §6.3](06_evaluation_protocol.md#63-strata-moderators-sensitivities-interim)) | Cost ratio and ΔDVC | Ratio ≥ 2, no gain | Ratio < 2 or a DVC gain | If supported, reported as a coordination tax; if not, MA's overhead is not material on easy blocks |
| H-K | S | MA's advantage over S\*-struct shrinks where S\*-struct's first-candidate visible-valid rate exceeds 45% | Kim's ceiling: adding agents has negative returns above about 45% single-agent success (Kim et al. 2025); mapping Kim's success rate onto S\*-struct's first-candidate visible-valid rate is a design judgment | MA vs S\*-struct, stratified by that rate | ΔDVC by stratum | Smaller above 45% | No moderation | "Kim's ceiling does not transfer" |

### Offline hypotheses (status O; stored evidence, no new Unity jobs)

Each null drops or demotes the corresponding Nature-paper mechanism in the fate ledger of [02 §5.4](02_inspirations_nature_papers.md#54-fate-summary-of-the-29-mechanisms), where AIS-*, COS-* and ROB-* are the mechanism IDs of The AI Scientist, Co-Scientist and Robin. Study designs are in [06 §10](06_evaluation_protocol.md#10-offline-studies-scaling-curves-and-pareto-reporting).

| ID | Study and data | Prediction (expected direction) | Mechanism | Metric | Null | Reading of a null | Status |
|---|---|---|---|---|---|---|---|
| H-V | O4: vision-critic findings from stored runs vs the motion-time metric ground truth | The vision critic recalls fewer than 50% of dynamic violations | FM2 (text-blind defects); violations fall between captured frames; tests the vision critic (AIS-4) | Recall vs metric ground truth | Recall ≥ 0.50 | Vision recall of dynamic violations is adequate; the vision critic's fate is revised | O |
| H-En | O8: stored frames re-judged by ensembles of 1, 3 and 5 vision trajectories | Larger ensembles cut decision flips, not misses | Averaging independent judgements cuts variance, not error: the review ensemble (AIS-5) and meta-review (COS-6) | Flip rate and recall by ensemble size | Larger ensembles also cut misses, or do not cut flips | Ensembles also cut misses; their fate (OFF, stretch EXT-2) is revised | O |
| H-Sel | O2: frozen MA candidate pools (Track G and Track R) re-selected counterfactually | Gate-filtered BTL selection beats numeric-only, random-eligible and LLM-only selection | FM7 (selection failure, judge bias); the pairwise tournament (COS-4) and BTL judge (ROB-4) | DVC of the selected candidate | No difference between selection rules | The selection rule does not matter; the ranker is demoted | O |
| H-J | O3: 48 bundles plus the calibration set re-judged by Claude Haiku 5.5 | Swapping the judge family changes no conclusion | FM7; quality tracks the base model (AIS-10) | Conclusion agreement; Cohen's κ between judge families | At least one conclusion changes | The affected conclusion is reported as judge-dependent | O |
| H-SR2 | O6: MA ranker ledgers ordered by candidate creation | Self-ranked BTL scores rise faster than grounded quality over creation order (the analogue of Co-Scientist's caveat about its Elo ratings) | FM7; Co-Scientist's Elo ratings (a pairwise rating system) rising with compute (COS-8) | BTL vs DVC by creation-order bucket | BTL rises no faster than grounded quality | Self-ranking tracks grounded quality here | O |
| H-SR3 | O6: MA ranker ledgers; BTL leaders vs the MA-1shot arm | BTL leaders pass DVC on replay more often than the single-shot reference | FM7; COS-8 | P(leader passes DVC) by BTL quintile vs MA-1shot | Leaders pass no more often than MA-1shot | Tournament selection adds nothing over one-shot generation; demoted | O |

### Study 2 and Study 3 hypotheses (descriptive or secondary)

Study 2 runs on `apartment_v1` with the Jackal, 3 base prompts at N ∈ {5, 30} objects, information equalised (every owner reads the route corridor, all light poses and all other objects' boxes). Organisations: **SC** (single construction context); **Fn** (by function: Layout, Placement, Motion, Physics, Lighting and Camera roles in sequence, in the fixed blackboard order of [03 §4.5](03_agent_architecture.md#45-study-2-orchestration-protocol)); **Hi** (by object group: a Supervisor, a robot owner, a lights owner and three zone owners Z1–Z3); **Hi-obj** (one owner per object plus a Supervisor, N = 5 only); **Hy** (hybrid along Unity's state ownership: Composition, a lighting service, a robot owner and three zone owners, with event notifications); **Hy−inv** (Hy without notifications). Organisation metrics: **OC1** cross-group conflicts (static vs dynamic), **OC2** invalidation misses, **OC3** cost per DVC-valid scene, **OC5** slopes with N. Design in [04 §7](04_single_agent_failure_modes_and_ablations.md#7-hierarchical-vs-functional-vs-hybrid-construction-study-2) and [06 §2.1](06_evaluation_protocol.md#21-studies-tracks-and-cells-s-full); the Study 3 protocol is in [06 §11](06_evaluation_protocol.md#11-study-3-protocol).

| ID | Status | Statement (expected direction) | Mechanism | Compared | Metric | Null | Preregistered reading of a null |
|---|---|---|---|---|---|---|---|
| Q2-H1 | S, descriptive; **the single Study 2 primary estimate** | At N = 30, dynamic cross-group conflicts are higher by object group than in the hybrid (Hi > Hy); static conflicts Hi ≈ Hy ≤ Fn | Swept volumes, shadows and mover schedules cross every object envelope; global state has no owner in Hi | Hi vs Hy at N = 30 (9 paired runs at S-full) | OC1-dynamic | OC1-dynamic Hi = Hy at N = 30 | "Organisation is a cost choice". A directional sentence only if all instances agree in sign |
| Q2-H2 | S, descriptive | Invalidation misses Hy < Hy−inv ≈ Hi | Silent invalidation: one owner's per-object flag stales a global result such as the NavMesh bake | Hy, Hy−inv, Hi | OC2 | OC2 equal across Hy, Hy−inv and Hi | "Drop the notification bus" |
| Q2-H3 | S, descriptive | Tokens per DVC-valid scene rise fastest with N under Fn and SC | Sequential chains and one growing context (FM10 context overflow) | All organisations, N = 5 vs 30 | OC3, OC5 | Equal cost slopes with N across organisations | "Organisation does not change scaling cost" |
| Q2-H4 | S (negative) | At N = 5, SC is at least as good as every decomposition, Hi-obj included | Strong single-agent prior at small scale (Kim et al. 2025) | SC vs all at N = 5 | DVC, OC3 | At least one decomposition beats SC at N = 5 | "Decomposition pays at small N" |
| Q2-H5 | EXP | Hy is best at N = 30 | Ownership alignment pays only at scale | All at N = 30 | DVC, OC1–OC3 | Hy is not best at N = 30 | "No case for the hybrid" |
| Q3-H1 | S (Study 3a) | An ungrounded model told to cite makes more wrong licence claims (SPDX licence identifier, the standard short licence name such as Apache-2.0; redistribution and AI-input flags; all checked against hashed licence texts) and more unverifiable asset claims than the grounded Asset Scout plus Asset Surveyor | FM4 (API, asset and licence hallucination); Robin's grounding ablation (ROB-1, ROB-2) is an analogy, not a prior effect size | Three arms on 40 asset needs: no tools, ungrounded told to cite, grounded | Licence-claim accuracy (primary); unverifiable-claim rate; abstention correctness | No difference in licence-claim accuracy between the ungrounded-told-to-cite and grounded arms | "Grounding is unnecessary for a curated catalogue" |
| Q3-H2 | S (Study 3b) | Retrieved exemplars (EX-ret) raise first-pass static validity over no exemplars (EX-none); random exemplars (EX-rand) do not; dynamic validity is unchanged | Templates ground layout (template-based generation, AIS-1; FM4, FM6 mode collapse) | EX-none, EX-rand, EX-ret; 24 Track G prompts × 2 roots | First-pass static and dynamic validity | EX-ret first-pass static validity equals EX-none's | "Exemplars add nothing beyond schema and catalogue" |

### Hypotheses considered and dropped (design judgment)

- **Documentation search:** no seeded defect needs an engine fact that the typed spec does not constrain; search survives only in the stretch cell F.
- **Premature termination:** blocked by construction in every cell (deterministic stop rule; final submission gated on visible gates); replaced by H-N (neglect).
- **24-candidate scaling** (the old extension EXT-6, retired): replaced by the generator replication EXT-0.

## Claim-to-evidence map

Rows marked *exploratory estimate* never enter the abstract and use no significance language. Strata of four or fewer blocks are descriptive only. The Strength column uses the codes of [How to read this plan](#how-to-read-this-plan). The collision, shadow, retries and gate-name rows extend the spine's claim map so that the brief's example and Stage 2's 0/6 vs 6/6 result have explicit claim rules (design judgment). Banned wordings are in [08 §12](08_paper_plan.md#12-internal-review-checklist) and the abstract draft in [08 §3](08_paper_plan.md#3-draft-abstract-and-novelty-sentence).

| Paper claim | Evidence | Claimed only if | Strength |
|---|---|---|---|
| Plan-time validity ≠ run-time validity **for hazard-dense robot prompts** | Static–dynamic gap among MA-static winners (Track G); prevalence-arm gap rate (16 prompts outside the template); the per-candidate flag `St3_INVALIDATES_St2` (passed static gates, failed dynamic gates) | Manipulation check passed and the gap's 95% lower bound ≥ 0.10; the prevalence-arm rate is reported beside it | S |
| Motion-time evidence is needed | C1 on DVC and DVC-heldout | C1 rejects under Holm (if C1 is confirmatory) | C |
| … time-resolved evidence, not just verdicts | H-T | Family 2 reached and H-T rejects; otherwise *exploratory estimate* | G |
| … a frozen linter or kinematic simulator would not suffice | H-L (O7), recall with intervals, effort stated (2 person-days) | Recall < 80% with its interval reported; *exploratory estimate* | S (offline data) |
| Collisions under motion are caught and repaired | Hard gates DM2a (robot–obstacle) and DM2b (limb or hand–prop) inside DVC; Track R repair | Gate validated (100% recall, 0 false positives on fixtures × 3 seeds) and accepted by raters | C (inside DVC) |
| Rendered shadows stay valid under motion | DM1a (shadow presence) and OB-SHADOW inside DVC | Only if DM1a is promoted at gate G2b, Wed 2 Dec 2026 (100% recall on defects D1 robot shadow off, D2 shadow distance too short for the camera, D16 shadowless cart crossing the sunlit route, and 0 false positives on clean controls × 3 seeds × both families). Otherwise shadow validity is declared outside the primary outcome; the sun-parenting case is reported as light-pose invariance (LPI), never as a shadow metric | Conditional (C inside DVC only if DM1a is promoted) |
| Separate contexts beat one context with the same workflow | C2; signs by track; cost table | C2 rejects and both tracks agree in sign | C |
| No organisational effect of 15 pp or more | C2 90% interval | Interval inside ±15 pp | C |
| MA beats a free single agent | H-SA | Family 2 reached and H-SA rejects; otherwise *exploratory estimate* | G |
| Refinement beats one-shot generation | H-I | *Exploratory estimate* | S |
| Structure beats retries at matched executions | H-S (MA vs B×3, Track R) | *Exploratory estimate* | S |
| Execution values beat gate names | H-G (B(k = 1) vs A, Track R), with the clean DEC-9 re-run | *Exploratory estimate*; cited beside Stage 2's 0/6 vs 6/6 only with the clean re-run | S |
| By-object construction suffers on dynamic conflicts | Q2-H1 (Hi vs Hy at N = 30) | All instances agree in sign; *descriptive* | D |
| Grounded scouts make fewer wrong licence claims | Q3-H1 | *Exploratory estimate*; supplement | S |
| Metrics are valid; results reproducible | Seeded recall and control false positives; per-gate rater acceptance; `verify-bundle`, recompute-equality of `analyze_stage3()`, clean-clone replay by the independent replayer RP | Validation before Prereg-1; replay before submission | PC + D |

## Scope, construct and non-goals

### Assumed, built and claimed

| Category | Content |
|---|---|
| **Assumed from Stage 2** (X1–X6 closed) | Typed spec → owned deterministic C# builder; fenced batch jobs in disposable workspaces cut from a hash-stable URP template; byte-recomputed hard gates; critic, evolution and tournament roles with their contracts; immutable candidates with lineage; 3-seed replay; offline-verifiable bundles; the `scenelab benchmark` harness (Stage 2's per-cell `ConditionConfig` flags, resumable fsynced ledger, matched randomised blocks, evaluation seed 20261004); the model gateway with per-call ledgers; the `pipe_v1` family and its 14 gates ([research note](research/notes/scenelab_stage2_map.md) §10.1) |
| **Built in Stage 3** | SceneSpec v2 and GoalSpec v2 (scenario obligations, protected ids), the per-role write map RoleWriteMap, deterministic build phases P0–P9, DiffEngine invalidation events, the assumption ledger and blame map ([03](03_agent_architecture.md)); two families, Jackal and humanoid drivers, motion-time gates DM1–DM6 and LPI, probe streams, the seeded-defect library ([05](05_environments_assets_and_benchmarks.md)); cells MA-static, MA-verdict, S\*, S\*-struct, B×3 and MA-1shot; the campaign daemon; the leakage audit; the lint suite and L-sim; Study 2 orchestrators; asset and template scouts; two preregistrations and `analyze_stage3()` ([06](06_evaluation_protocol.md), [07](07_work_plan_timeline_and_risks.md)) |
| **Research claims to be tested** | H-E (C1), H-O (C2), family 2 (H-T, H-SA), the positive control PC-R, the secondary, offline, Study 2 and Study 3 hypotheses above |
| **Design judgments** | The thesis, the SESOI, the deterministic candidate score `Q_det`, gate thresholds (preregistered with ±50% sensitivity), the role decomposition, the asset licence tiers |

### In scope

Two new families; SceneSpec v2 and an owned builder; owned robot drivers; URP realtime lighting; one generator family (DeepSeek-V4.1-Flash) for every confirmatory run; a second family (Claude Haiku 5.5) for offline judging, failure-mode annotation and the EXT-0 replication; operator-time asset admission; a 12-run `pipe_v1` re-run on the Stage 2 build tag to close DEC-9. Stage 2's other carry-over items (the held-out A–F pilot of DEC-24 and the workstreams in [00 §5](00_stage2_reconciliation.md#5-the-repositorys-stage-3-workstreams-ws7ws14-in-this-plan)) are scheduled around Stage 3 but are not in its scope.

### Construct

DVC measures **choreography validity under a fixed reference controller**: for the Jackal, an owned stop-and-rotate path follower with no local avoidance; for the humanoid, a NavMeshAgent-steered kinematic avatar. Some "scene defects" are therefore failures of choreography under that controller; DVC-heldout's seed 66 swaps in a controller with obstacle avoidance to show how many survive. The humanoid is a **kinematic humanoid avatar (Unity Starter Assets rig) standing in for a humanoid robot**; robot-dynamics claims (tip-over, slip) are made for the Jackal only. A frozen, human-reviewed GoalSpec narrows autonomy, and the paper says so.

### Out of scope (non-goals)

- ROS (Robot Operating System); training controllers; model-written C# (Stage 2 decision DEC-4); Unity's High Definition Render Pipeline (HDRP); physical humanoid robots in any confirmatory claim (Walker and Unitree G1 only as exploratory extension EXT-4).
- Asset Store end-user-licence (EULA) assets in scenes or bundles; any agent querying the Asset Store; live web search in confirmatory runs.
- A persistent Unity editor in the evidence path; cross-machine determinism.
- Significance claims outside C1, C2 and a reached family 2; claims beyond the two families, beyond hazard-dense prompts (except the prevalence-arm estimate) and beyond DeepSeek-V4.1-Flash.
- Human edits inside runs: any manual edit disqualifies the run, and the system is never called "autonomous".

## Stage 2 entry preconditions

"Stage 2 implemented" means Stage 2's exit gates X1–X6 are closed ([research note](research/notes/scenelab_stage2_pm_report_2026-10-09.md), sections "Stage 2 exit gates X1–X6 (slide 13)" and "Stage 2 workstreams (slide 10)"). On 9 Oct 2026 only X4 was closed, and only offline; the other five were open and three Stage 2 workstreams were blocked on people or an owner. At the Stage 2 close on 15 Oct 2026 all six were met, X1 and X5 on AI-agent evidence (DEC-17, DEC-23), on a Linux worker (DEC-14). The rows below are updated to that state, and [00](00_stage2_reconciliation.md) gives the evidence and the work that closes each remaining gap. Stage 3 therefore does not take closure on trust: an entry audit in week W0 (backlog item S3-B01, engineers E1 and E2) checks every item below and signs an entry table at gate **G0 (Fri 30 Oct 2026)**. Blocking items must close by the gate named; non-blocking items change only how results are worded. The signed W0 checklist is [07 §1.3](07_work_plan_timeline_and_risks.md#13-w0-entry-checklist-s3-b01-signed-at-g0); this table and that checklist carry the same items, owners and deadline gates, and any change is made in both; where the two word an item's consequence differently, 07 adds the closure route. Where the spine sets no consequence for an item still open at its gate, the consequence is decided by OP at G0 and listed under [open items](#open-items-that-can-change-the-framing).

| Item | What it is | Blocking? | Owner | How it is closed | If still open at the gate |
|---|---|---|---|---|---|
| **DEC-9** | Stage 2 decision on the seeded defects' target constants in the evolution prompt; they were removed on 13 Oct 2026 (A3-003), after the engineering A/B had run with them | **Yes, before any run** | E1 | E1 confirms the removal by prompt hash and adds the binary prompt-leakage gate (L-gate) and a differential canary to continuous integration (CI) (S3-B02, S3-B17; [03 §10.3](03_agent_architecture.md#103-prompt-leakage-audit)); OP approves the clean re-run (operator decision OD-3). A 12-run clean re-run of the 6 hard-failing pipe A/B blocks (S3-B41) runs on the Stage 2 tag `v0.1.0-research-prototype` and the Linux runtime lock, under the Stage 2 configuration as run (its B allowed at most 2 debug descendants per root, the same limit as Stage 3, and each B run used 1: the S3-B41 memo, `artifacts/engineering-v1-ab-dec9-r1/memo.md`), in the carry-over window before W0 or else in W5. The `pipe_v1` regression run under the v2 builder is dropped; only this re-run on the Stage 2 tag remains | No Stage 3 run starts. The paper cites 0/6 vs 6/6 only with the clean re-run |
| **Scheduler/worker daemon** | Stage 2 has `run`/`recover-run` and `scenelab benchmark`, but no unattended daemon ([research note](research/notes/scenelab_stage2_map.md) §7, §10; still true at the close) | **Yes, by gate G1b (Fri 13 Nov)** | E1 | E1 extends `scenelab benchmark` with a daemon run as systemd services in a persistent X11 session on the Linux worker, recovery at boot and a daily integrity report (3.75 person-days, W0–W1; [00 §3.3](00_stage2_reconciliation.md#33-linux-worker-operations)) | Fallback FB6: attended operation (about 20 h/week), with the design size re-applied at that capacity |
| **X4** | Run-ownership lease live-verified: met on 14 Oct 2026 on the real editor (an API cancel, a killed driver, a driver lost before its commit, a Redis restart) | **Re-check by G1b** | E1 | Stage 2's live checks re-run under the new daemon inside the 8 h night soak (W2; S3-B07) | G1b is not signed until the re-check passes |
| **TP1 timing probe** | How Linux job wall splits: real Linux D/F jobs average ≈ 116 worker-seconds (the Windows fit was ≈ 149 s) and the S0 smoke takes 111 s cold (warm unmeasured); whether the warm snapshot is used; per-job Library copy time; bytes per job ([research note](research/notes/gap_unity_throughput.md) §5; [00 §1](00_stage2_reconciliation.md#1-what-the-plan-assumed-and-what-stage-2-delivered)) | **Yes, by G0** | E1 + E2 | Unity `-timestamps` on 10 warm pipe jobs; G0 requires TP1 to explain at least 90% of job wall | TP1 stays an open G0 exit item, repeats in W1 and must close by gate G1a (Fri 6 Nov); until it explains ≥ 90% of job wall, pre-campaign hours and storage are planned at the 200 s/job scenario; the design-size rule is unaffected because it uses the burn-in p50 (median job time) at G3 ([07 §1.3](07_work_plan_timeline_and_risks.md#13-w0-entry-checklist-s3-b01-signed-at-g0); design judgment) |
| **Unity licence plan for every machine that runs Unity** | Worker, E1 and E2 development machines, the replayer's machine. Unity's plans page reads "For gaming and entertainment applications only" and "Industry customers may not use Unity Personal" (fetched 2026-10-15). The Linux worker runs an active Personal licence at the Stage 2 close | **Yes, by G0 (operator decision OD-5)** | OP | Preferred: Unity Student plans for enrolled team members (publication terms to verify) or a university-provided Pro or education licence; recorded in `runtime.lock` and the paper's licence statement; worker re-activation followed by a smoke job and a lock re-run (`scenelab runtime-lock --graphics-api Vulkan`; risk RK16) | G0 is not signed and all Unity work is blocked (OD-5) |
| **Off-machine evidence store** | DEC-13 (13 Oct) publishes only accepted demonstration bundles as GitHub release assets, and DEC-1 keeps raw evidence on the worker's disk, where DEC-14's reinstall destroyed Stage 1's raw evidence | **Yes, by gate G2a (Fri 27 Nov)** | E1 | An Amazon S3-compatible object store or a nightly-mirrored 2 TB solid-state drive (SSD), chosen at operator decision OD-9 | G2a is not signed (OD-9); any further consequence is decided by OP at G0 (open item) |
| **X6** | Reviewed pull request (PR), passing CI, protected main: met since 13 Oct 2026 (DEC-12) | No (confirmed in W0) | E1 | The W0 audit confirms branch protection and the required check | Signed tag plus an archived local CI log, recorded as a deviation |
| **X1** | Visual assessor V frozen after calibration: met on 14 Oct 2026 with two blinded AI agent raters (DEC-17, DEC-19); Stage 3 keeps this agent-calibrated V (DEC-25) | No | OP | Stage 2 calibration (agent-rated); optional human closure (S3-B44) | Fallback FB1's effect holds in any case: V is descriptive only and never part of DVC |
| **X2** | One accepted real defect-repair bundle: met on 14 Oct 2026, published as a release asset and re-verified in CI | No | OP | Stage 2 work | Not applicable (met) |
| **X3** | Cited retrieval inside a real condition E or F run: met on 14 Oct 2026, though the cited pages barely answered the question | No | OP | Stage 2 work | Search stays off in Study 1 in any case; stretch F runs as "F (no search)" |
| **X5** | Independent clean-clone replay: met on 15 Oct 2026 by an AI agent's replay, accepted by OP (DEC-23), not by a second person | Before submission (Stage 3's own replay) | OP, with replayer RP | RP replays at least one bundle per cell from a clean clone in W13, and the Stage 2 reference if S3-B44 runs | FB12: an agent clean-clone replay, labelled as such |
| **Stage 2 D/F comparison** | 17 D/F slots remained on 9 Oct; DEC-16 then re-ran all 24 slots from scratch on the Linux worker (D 11/12, F 10/12 accepted; four fixtures, no claim) | No | OP | Done in Stage 2 | Not cited as evidence (design judgment): configuration D becomes MA; F's ensemble and meta-review are measured offline (O1, O8) and in stretch EXT-2 ([02 §6](02_inspirations_nature_papers.md#6-fate-of-each-stage-2-component)) |
| **Linux worker** | DEC-14: the same laptop under Ubuntu 26.04.1, with Unity on Vulkan in an X11 session; every Windows operation in this plan is restated ([00 §3.3](00_stage2_reconciliation.md#33-linux-worker-operations)) | **Yes, by G1b (OD-8)** | E1 + OP | The Ubuntu unattended settings and systemd services of S3-B06; a valid night soak | FB6 if the soak cannot be made to pass (risk RK20) |
| **Staffing route** | Stage 2 was built by AI agent lanes (DEC-11), with AI agent raters (DEC-17) and an agent's replay (DEC-23); this plan assumes people for E1, E2, RA, RB, RC, RP and the internal reviewer | **Yes, by G0 (OD-19)** | OP | OD-19 confirms each role; bookings by OD-7 (Fri 6 Nov) | FB12: the role is done by agents as in Stage 2, and its results are labelled agent-rated |
| **Held-out A–F pilot** | Stage 2's frozen 180-run pipe pilot, opted in for Stage 3 by DEC-24; not a Stage 3 study | No | OP | Runs in the carry-over window, on W0–W4 nights and after G7; analysed in post-W6 slack (S3-B42, S3-B43; OD-20) | Yields to every Stage 3 gate; any remainder runs after G7 |

## Decisions and open items

### Key decisions this file rests on

The full key-decision table, with rationale and rejected alternatives, is in the [README](README.md). Operator decisions and their deadlines are in [07 §7](07_work_plan_timeline_and_risks.md#7-operator-decisions-and-deadlines).

| Key decision | Choice | Operator sign-off |
|---|---|---|
| KD1 Confirmatory claims | Holm over C1 = H-E and C2 = H-O; C1 demoted to estimation if projected Δ1 < 0.20; family 2 {H-T, H-SA} by serial gatekeeping | OD-1, Fri 30 Oct |
| KD2 Primary outcome | DVC with scenario obligations on replay seeds [11, 22, 33], over all started runs; a capped run keeps its best visible-valid candidate; DVC-heldout secondary | OD-1 |
| KD3 Meaning of "multi-agent" | Separate LLM contexts with role prompts and information scopes; workflow and all deterministic tools shared with S\*-struct | OD-1 |
| KD4 Evidence ladder | MA-static → MA-verdict → MA; lintability labels; frozen lint suite and L-sim as a competitor, never inside a cell | OD-1 |
| KD5 Factorised studies | Study 1 varies verification, selection and context separation; Study 2 varies construction; coupling metrics in every Study 1 run | No separate operator decision; fixed in Prereg-1 (design judgment) |
| KD6 Unity contract | SceneSpec v2, RoleWriteMap, build phases P0–P9, DiffEngine events, assumption ledger, blame map ([03](03_agent_architecture.md)) | No separate operator decision; fixed in Prereg-1 (design judgment) |
| KD7 Caps (Study 1) | 8 in-loop executions plus 3 replays; in-loop wall, worker-seconds and timeout from burn-in; US$10 per run; turn cap 60 for S\* and S\*-struct, 45 calls for the MA family (Glossary, "Caps") | OD-2, Fri 30 Oct (final values Thu 10 Dec) |
| KD8 Robots | Jackal and the kinematic humanoid avatar in both families; robot-dynamics claims for the Jackal only; Walker and Unitree G1 exploratory | OD-11 (humanoid source at G1a, Fri 6 Nov; robot roster at G1b, Fri 13 Nov) |
| KD9 Assets | Licence Tier 1 (CC0, MIT-0, Apache-2.0, BSD-3) plus Tier 2 (Unity Companion License); no agent touches the Asset Store | OD-10, Fri 13 Nov |
| KD10 Sizing | Outcome-blind ladder applied at G3 from burn-in timing and measured capacity | OD-14, Thu 10 Dec |
| KD11 Preregistration | Prereg-1 Fri 11 Dec 2026 (Study 1); Prereg-2 Fri 8 Jan 2027, fixed (Studies 2 and 3) | OD-15 |
| KD12 Venue | IROS 2027, the IEEE/RSJ International Conference on Intelligent Robots and Systems (deadline Mon 1 Mar 2027, verified only on the IEEE Robotics and Automation Society calendar); 6 + 2 page core portable to IEEE Robotics and Automation Letters (RA-L); minimum publishable result checked Fri 22 Jan | OD-16 |
| KD13 Model scope | DeepSeek-V4.1-Flash for all construction roles; every claim scoped to it; EXT-0 first in the extension order | OD-1 |

### Open items that can change the framing

| # | Item | Decided at | Owner | Effect on framing |
|---|---|---|---|---|
| 1 | **C1 status** from burn-in s, g, r and p01 (weeks W5–W6) | OD-14, Thu 10 Dec; published in Prereg-1, Fri 11 Dec | OP | C1 stays confirmatory or becomes an estimate; if demoted, C2 is tested alone at α = 0.05 and the H-E reading for a demoted C1 applies |
| 2 | **Shadow branch**: is rendered shadow presence DM1a promoted to a hard gate? | G2b, Wed 2 Dec (operator decision OD-13) | OP, on E2's validation evidence | If DM1a is not promoted, OB-SHADOW is soft, shadow validity is outside the primary outcome, and no title mentions shadows |
| 3 | **Related-work check**: temporal scenario generation for driving (ChatScene, LCTGen), Cutscene Agent, and the SceneWeaver and Scenethesis loops | W1, gate G1a, Fri 6 Nov (backlog item S3-B38) | OP | Checked 15 Oct 2026 ([related_work_check](related_work_check.md)): novelty stays the evidence ladder and the context-separation control; OP approves the sentences at G1a |
| 4 | **Per-gate rater acceptance**: a dynamic gate stays in DVC only with rater recall ≥ 0.8 and metric–rater Cohen's κ ≥ 0.6 | Rater session 1, W6 (before Prereg-1) | OP, with raters RA, RB, RC | A gate that fails is demoted and DVC-all is reported beside DVC |
| 5 | **Unity licence plan** for every machine, and the Starter Assets licence ambiguity | OD-5 at G0, Fri 30 Oct; humanoid source at G1a, Fri 6 Nov (OD-11) | OP | Without a plan no Unity work runs; the humanoid may switch to the CC0 fallback |
| 6 | **DVC floor** (risk RK19): obligations or new gates could make DVC nearly unattainable (trigger: burn-in DVC below 10% in every cell, or clean references failing their obligations) | Obligation tolerances and per-gate acceptance fixed before Prereg-1, Fri 11 Dec | E1 | Obligation tolerances and per-gate acceptance are settled before any confirmatory run, so a floor is handled before the data, never after |
| 7 | **IROS 2027 rules** (pages, anonymity, preprints, video) remain estimates until the 2027 call for papers appears ([research note](research/notes/gap_venues_2027_deadlines.md) §1) | Venue go/no-go at OD-16, Fri 22 Jan | OP | Page budget, preprint policy and video plan in [08](08_paper_plan.md) may change |
| 8 | **Consequences of entry items still open at their gates** where the spine sets none (the off-machine store; X4 and X5 were met at the Stage 2 close) | G0, Fri 30 Oct | OP | Decides whether a missed gate delays the campaign, shrinks the design or only changes wording |
| 9 | **This file's framing choices**: the Q1–Q6 grouping of the brief and the four claim-map rows added beyond the spine (collisions, shadows, retries, gate names) | Reviewed with OD-1, Fri 30 Oct (design judgment) | OP | Presentation only; no hypothesis, test or decision rule depends on them |
| 10 | **Staffing route** (OD-19): people, as planned, or agent lanes and agent raters, as in Stage 2 (DEC-11, DEC-17) | G0, Fri 30 Oct | OP | Under FB12, metric-validity and agreement results are labelled agent-rated; no hypothesis or confirmatory test changes |

## Glossary

Every acronym and ID used anywhere in the plan, alphabetised; symbols and Greek letters come last. Sibling files link here instead of redefining terms. A *cell* is an experimental condition of Study 1; a *block* is one task run under every cell of its track. Short ranges of IDs name each member; long registers (Nature-paper mechanisms, operator decisions, risks, backlog items, Track R slots) are named by range and linked to the section that lists every member.

- **A**: Study 1 cell, Track R only: a UniGen-like sequential role chain that sees only compile/import errors and the *names* of failed gates (Stage 2's variant A1); selects its last visible-valid candidate.
- **A–F**: Stage 2's successive condition ladder: A compile repair only; B adds execution feedback with values; C one vision trajectory; D three planners, candidate tree and tournament; E cited documentation search; F three vision trajectories and meta-review.
- **AC (attribution correctness)**: share of findings whose first following patch touched the pointer prefix that the blame map assigned; reported for every cell and organisation.
- **ACL**: access-control list; the validator's check of a patch against the cell's RoleWriteMap.
- **AIS-1..AIS-12**: the twelve mechanisms taken from The AI Scientist (Lu et al. 2026), each with exactly one fate ([02 §2.4](02_inspirations_nature_papers.md#24-mechanism-transfer-table)).
- **AMASS**: a human motion-capture dataset licensed for research only; excluded as an asset source.
- **AMR**: autonomous mobile robot (Unity Simulation Pro's AMR sample, rejected because it needs a Unity Industry licence).
- **Anytime curve**: best-so-far validity (DVC or `Q_det`) as a function of executions, rounds, worker-minutes or tokens spent; computed in offline study O6.
- **Apache-2.0, BSD-3, CC0, MIT-0**: permissive licences that form licence Tier 1.
- **API**: application programming interface.
- **ArticulationBody, WheelCollider, NavMeshAgent, CharacterController, Animator**: Unity components used by the robot drivers: ArticulationBody for the Jackal's skid-steer drive (WheelCollider as fallback), NavMeshAgent for paths, CharacterController and Animator for the humanoid avatar.
- **Asset Scout, Asset Surveyor, Template Scout**: offline retrieval roles. The Scout returns at most three cited asset drafts from programmatic sources or abstains; the Surveyor re-verifies each licence, dimension and citation; the Template Scout turns templates and open-source projects into typed fragments through owned extractors.
- **AssetNeed, AssetRecord, SurveyReport, TemplateRecord**: typed records of the asset and template pipeline: an unmet need; an admitted asset with source, hashes and licence; the Surveyor's report; an extracted template fragment with tier, extractor version and leakage hash.
- **Assumption ledger**: per-finding record of the spec fragments (pointer prefix and hash) a finding depends on; a changed hash marks the finding stale, and stale findings never feed ranking, evolution or meta-review.
- **AUC**: area under the curve; used in Co-Scientist's meta-review results.
- **AWSIM, cloisim, Gopher-In-Unity, Unity-RL-Playground, open-project-1**: open-source Unity projects used only as wiring references; code licences only, no bytes imported.
- **B**: Stage 2's condition B: execution feedback with measured values; no vision, no tournament.
- **B×3**: Study 1 cell, Track R only: three independent B chains of at most 3, 3 and 2 executions; best chain selected. **B(k = 1)** is chain 1 read alone; **B×k** denotes sub-sampled chains used for cost–quality curves in O6.
- **B1–B14**: the user's fourteen requests in the brief, quoted verbatim in the coverage matrix of the [README](README.md).
- **Bnn in a dependency column of [07](07_work_plan_timeline_and_risks.md)**: short for backlog item S3-Bnn (for example B09 = S3-B09), not a brief item B1–B14.
- **BC1–BC7**: build cut ladder: BC1 defer DM6 and DM1d; BC2 build the WheelCollider variant only if T4 fails; BC3 motifs reduced to Row, AgainstWall, TileGrid; BC4 no ragdoll, humanoid falls out of scope (BC1–BC4 committed at W0); BC5 skip the runtime URP override; BC6 shadows via the on/off pair only; BC7 single family.
- **Blame map**: deterministic table that routes each finding to its owning role and supplies its pointer hint, the spec path most likely to fix it.
- **Block**: one task run under every cell of its track; the statistical unit of Study 1.
- **BTL (Bradley–Terry–Luce)**: pairwise-comparison ranking model used by the ranker and by Robin.
- **BUNDLE**: mechanism fate: present inside MA (and usually the controls) but never isolated by any contrast; no claim.
- **Bundle**: self-describing, per-file-hashed export of a run (specs, lineage, evidence, ledgers, model I/O) that `verify-bundle` re-checks offline with zero model calls.
- **Burn-in**: pre-campaign runs on development prompts in W5–W6 that set timeouts, caps, the design size and the C1 status; never reported as results.
- **C1, C2**: the two confirmatory tests: C1 = H-E (MA vs MA-static, Track G); C2 = H-O (MA vs S\*-struct, all blocks).
- **Carry-over window**: Fri 16–Sun 25 Oct 2026, between the Stage 2 close and W0, for Stage 2's carry-over runs ([00 §4](00_stage2_reconciliation.md#4-the-stage-2-carry-over-calendar)).
- **CAL1–CAL4**: calibration-only fixtures: 0.40 m door (static), 5 cm floating prop, spawn interpenetration, +3.5 EV exposure.
- **Caps (Study 1)**: 8 in-loop executions plus 3 replays reserved outside the wall; in-loop wall = max(100 min, slowest cell's burn-in p99 × 1.15); worker-seconds = 11 × (timeout + 15); US$10; turn cap 60 for S\* and S\*-struct, 45 calls for the MA family (key decision KD7).
- **Capture profiles (`room_cap_v1`, `yard_cap_v1`)**: per-family camera and capture definitions: nine canonical frame triplets at t = 0/10/20 s plus probe streams A and B; not writable by agents.
- **Cell**: an experimental condition of Study 1 (for example MA or S\*-struct); Study 2's conditions are called organisations.
- **CFP**: call for papers.
- **CI**: continuous integration in the work plan; confidence interval in statistics.
- **CL1–CL4**: campaign cut ladder: CL1 Study 3b to 72 builds; CL2 drop the Study 2 extra seeds; CL3 drop S\* from Track G (= S-lean); CL4 Track G at 24 blocks and Study 2 at 2 prompts (= S-min).
- **CM1, CM2 (coupling metrics)**: CM1 is the share of accepted patches whose events land in domains no object owner would hold (lighting, render, navigation); CM2 is the share that flip a gate outside the patch's own domain. Logged in every Study 1 run.
- **CoG**: IEEE Conference on Games (fallback venue).
- **CoM**: centre of mass.
- **ComparisonRecord**: the ranker's typed record of one pairwise comparison, made in both presentation orders.
- **Composition, Supervisor, zone owner, lighting service, robot owner**: Study 2 construction roles (see Fn, Hi, Hi-obj, Hy); Composition and Supervisor own the shell, zones and navigation, zone owners own the objects in Z1–Z3, the lighting service owns global lighting and shadow flags.
- **ConditionConfig**: Stage 2's per-cell configuration object of boolean feature flags, extended for Stage 3 cells (for example `D_dyn` for MA, `S_star_struct` for S\*-struct).
- **CONF-C1, CONF-C2**: mechanism fates: isolated by C1 (evidence), or part of the context-separation treatment that C2 tests as a whole.
- **Coordination tax**: the reading "S\*-struct > MA", allowed only if the two-sided exact test rejects in S\*-struct's favour at C2's Holm level; also the cost reading of H-C.
- **COS-1..COS-9**: the nine mechanisms taken from Co-Scientist (Gottweis et al. 2026) ([02 §3.4](02_inspirations_nature_papers.md#34-mechanism-transfer-table)).
- **CSV, EXR, FBX, JSON, JSONL, PNG, YAML**: file formats: comma-separated values; OpenEXR float image; FBX 3D model; JavaScript Object Notation and its line-delimited form; Portable Network Graphics; YAML, Unity's text scene format, which no SceneLab component writes.
- **D1–D17**: seeded-defect library ([05 §9.2](05_environments_assets_and_benchmarks.md#92-library)): D1 robot shadow off†; D2 shadow distance too short for the camera; D3 sun parented to the robot; D4 door closes on the route; D5 chair left out of the NavMesh bake†; D6 cart parks on the route; D7 hairpin-turn hand sweep; D8 humanoid faster than its walk clip†; D9 humanoid sunk 5 cm; D10a high payload on a ramp; D10b low wheel friction on a ramp; D11 unbaked planter inside a turn sweep; D12a/D12b 0.12 m curb or threshold; D13 retired; D14 sun attached to a cart; D15 0.40 m door; D16 shadowless cart on a sunlit route; D17 invisible shadows-only proxy†. † = metric validation only.
- **DEC-n**: Stage 1/2 operator decisions: DEC-2 timing caps; DEC-4 no model-written C#; DEC-5 staffing lanes E1 and E2 (reopened by DEC-11: AI agent lanes); DEC-9 removing the seeded-defect target constants found in the evolution prompt (done on 13 Oct 2026); DEC-10 budget and GPU booking for the 17 remaining D/F campaign slots (superseded by DEC-15 and DEC-16, which re-ran the comparison); DEC-13 accepted demonstration bundles as GitHub release assets; DEC-14 the Linux worker; DEC-17 AI agent raters for V; DEC-23 an agent's replay accepted as X5; DEC-24 the held-out A–F pilot; DEC-25 the agent-calibrated V; DEC-26 containment elevation and no second worker; DEC-27 the callback acknowledgement design ([00](00_stage2_reconciliation.md)).
- **Deviation**: typed record of any change after a preregistration; it creates a new study version.
- **DiffEngine**: deterministic code that computes the true invalidation events of a patch; a mismatch with the patch's declared events is logged as a conformance failure, not denied.
- **DL0–DL5**: detection ladder of offline study O1: DL0 compile; DL1 static gates; DL2 deterministic dynamic gates; DL3 one vision trajectory; DL4 three vision trajectories plus meta-review; DL5 time-indexed findings with violation-time frames.
- **DM1–DM6**: motion-time metrics: DM1 shadows (DM1a presence, DM1b ghost shadows, DM1c bearing and temporal ratio, DM1d renderer–geometry agreement); DM2 collisions (DM2a robot–obstacle, DM2b limb or hand–prop); DM3 navigation (blocked, stuck, staleness); DM4 feet (DM4a skating, DM4b floor penetration); DM5 Jackal tip-over; DM6 wheel slip.
- **DM1a promotion (shadow branch)**: DM1a becomes a hard gate only with 100% recall on D1, D2 and D16 and zero false positives on clean controls × 3 seeds × both families, decided at G2b; otherwise shadow validity is outside the primary outcome.
- **DMSO**: dimethyl sulfoxide, the vehicle control in Robin's phagocytosis assay.
- **DP1–DP6**: DeepSeek API probes in W0: image tokens, images inside tool results, reasoning billing, request body size, caching, concurrency.
- **DTO**: data transfer object; the C# mirror of SceneSpec v2 that the builder reads.
- **DVC (dynamic-valid completion)**: the primary outcome: the selected candidate passes every static and dynamic hard gate and every scenario obligation on all three replay seeds [11, 22, 33], with required entities present; computed by non-model code over all started runs.
- **DVC-all**: DVC recomputed with any gate demoted by the per-gate acceptance rule included.
- **DVC-heldout**: secondary outcome: the DVC test on held-out seeds [44, 55, 66] with wider jitter; seed 66 also swaps the reference controller.
- **E&D**: the NeurIPS Evaluations & Datasets track, a fallback venue for a benchmark-led story.
- **E1, E2**: the two engineers: E1 backend, orchestration and agents; E2 Unity, evidence and evaluation (Stage 2 DEC-5). Stage 2 itself was built by AI agent lanes (DEC-11); the Stage 3 route is confirmed at OD-19.
- **EditMode, PlayMode**: Unity's test and play contexts; build phase P8 runs EditMode tests, P9 the PlayMode episode.
- **Elo**: a pairwise rating system, used by Co-Scientist's tournament; SceneLab ranks candidates with BTL instead.
- **EMERGENT**: lintability class: the defect depends on physics or animation outcomes not stated in the spec.
- **EpisodeProtocol**: the episode and replay perturbation contract; v2 runs in-loop episodes on seed 0 without jitter and fixes the replay and held-out jitter magnitudes.
- **EULA**: the Unity Asset Store end-user licence terms; their automated-access (§3.3) and AI-input (§3.8(v), §2.2.1.1(g)) clauses keep agents away from the Store.
- **EV**: exposure value, in stops.
- **Events**: typed invalidation events computed by the DiffEngine: `PLACEMENT_CHANGED`, `SHADOW_FLAGS_CHANGED`, `MATERIAL_CHANGED`, `NAV_ROLE_CHANGED`, `PHYSICS_CHANGED`, `ROBOT_PARAMS_CHANGED`, `MOTION_CHANGED`, `LIGHT_CHANGED`, `ASSET_CHANGED`, `CAMERA_CHANGED`.
- **Evidence-strength and status codes**: C confirmatory test; G gated family-2 test (always estimated, significance-tested only if every confirmatory test rejects); PC positive control; S secondary estimate; D descriptive study; DES design argument; POL policy; O or OFF offline analysis; EXP exploratory.
- **Evolution**: LLM role that proposes immutable child candidates from cited findings as typed patches with a stated operator, declared events and a predicted metric.
- **EX-none, EX-rand, EX-ret**: Study 3b arms: no exemplars; k = 4 random exemplar fragments; k = 4 retrieved nearest fragments.
- **Execution-matched sensitivity**: C1 re-analysis that truncates MA's ledger at MA-static's execution count per block and re-applies MA's selection.
- **EXP**: exploratory status; no claim beyond description.
- **EXT**: mechanism fate: tested only in a capacity-triggered extension.
- **EXT-0..EXT-8**: capacity-triggered extensions, in the fixed order EXT-0, 8, 7, 5, 1, 2, 3, 4: EXT-0 Claude Haiku 5.5 as generator (MA vs S\*-struct, 16 Track G blocks); EXT-1 Study 2 outdoors with the humanoid; EXT-2 cell F; EXT-3 S\*-static; EXT-4 Unitree G1 and Walker demos; EXT-5 insights vs scores-only vs none; EXT-6 retired; EXT-7 MA-1strat; EXT-8 MA−vision.
- **F**: stretch cell (EXT-2): MA plus three vision trajectories and meta-review, plus search only if X3 is closed (otherwise "F (no search)").
- **Family 2 and serial gatekeeping**: H-T and H-SA, tested by Holm at α = 0.05 only if every confirmatory hypothesis rejects; otherwise reported as estimates.
- **FB1–FB12**: fallbacks ([07 §9.1](07_work_plan_timeline_and_risks.md#91-fallbacks)): FB1 V descriptive; FB2 robot-driver ladder; FB3 single family; FB4 capture drop order; FB5 6 + 3 executions in every cell; FB6 attended operation; FB7 reduced rating; FB8 shadow branch; FB9 model-drift deviation; FB10 a dynamic pipe family "pipe_v2-dyn" if no family passes; FB11 humanoid emergent tasks to reserves; FB12 human roles done by agents, with results labelled agent-rated.
- **Feasibility review Fn**: the spine's shorthand for finding FF-Fn of the feasibility-and-facts review (for example "feasibility review F7"); not cell F.
- **FF-F1..FF-F13**: findings of the feasibility-and-facts review of spine v1 (design history).
- **FM1–FM12**: single-agent failure modes ([04 §4](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy)): FM1 unverified self-assessment; FM2 text-blind defects; FM3 static reasoning about dynamics; FM4 API, asset or licence hallucination; FM5 constraint forgetting or regression; FM6 mode collapse; FM7 selection failure or judge bias; FM8 premature termination leading to neglect; FM9 degeneration of thought (the same patch reworded); FM10 context overflow; FM11 reasoning–action mismatch; FM12 information isolation, a multi-agent failure.
- **Fn**: Study 2 organisation by function: Layout, Placement, Motion, Physics, Lighting and Camera roles in sequence on a shared blackboard (fixed blackboard order, [03 §4.5](03_agent_architecture.md#45-study-2-orchestration-protocol)).
- **FOV**: field of view.
- **FP**: false positive.
- **fsync**: a forced write to disk; Stage 2's resumable campaign ledger is fsynced so that it survives a crash.
- **FTE**: full-time equivalent.
- **Functional critic**: LLM role that turns the gate report, motion-metric summaries and stale marks into cited findings with `t_first` and pointer hints; it can never pass a failed gate.
- **G0–G8**: dated gates with exit evidence ([07 §5.2](07_work_plan_timeline_and_risks.md#52-gates)): G0 Fri 30 Oct entry audit; G1a Fri 6 Nov spikes, drivers, related-work check; G1b Fri 13 Nov night soak; G1c Fri 20 Nov apartment reference; G2a Fri 27 Nov apartment validated; G2b Wed 2 Dec yard validated and shadow branch; G3 Fri 11 Dec Prereg-1; G3b Fri 8 Jan Prereg-2; G4 Fri 8 Jan ≥ 50% of Study 1 blocks; G5 Fri 15 Jan ≥ 70%; G6 Fri 22 Jan MPR check; G7 Mon 8 Feb results frozen; G8 Fri 26 Feb submitted. Status **G** in hypothesis tables means a gated family-2 test.
- **G2-slip rule**: if G2a slips past Fri 4 Dec or G2b past Wed 9 Dec, Prereg-1 moves to Fri 18 Dec, the campaign starts Mon 21 Dec and the size rule is re-applied; a slip past Fri 11 Dec drops the slipped family (FB3).
- **GMD**: Guided Motion Diffusion (GMD 2023), source of the foot-skating definition.
- **Goal compiler**: LLM role that compiles the prompt once per task into GoalSpec v2, which a human reviews and freezes.
- **GoalSpec v2**: the compiled, human-reviewed, frozen task specification: hard constraints, per-object relations, `protected_ids`, dynamic requirements, scenario obligations, `test_profile`, required views.
- **GPQA**: a graduate-level question-answering benchmark used in Co-Scientist's evaluation.
- **GPU**: graphics processing unit; the worker's is an RTX 3060 Laptop GPU.
- **H.<name>**: identifier of a hard gate in the gate registry, for example `H.required_entities`, `H.exposure_window`, `H.light_pose_invariance`, `H.dyn_robot_penetration`, `H.dyn_limb_prop_penetration`; not a hypothesis ID (hypotheses use H-).
- **H-C**: secondary (negative) hypothesis: on easy blocks MA costs at least 2× S\*-struct with no DVC gain (coordination tax).
- **H-E**: confirmatory hypothesis C1: motion-time evidence raises DVC on hazard-dense prompts (MA vs MA-static, Track G).
- **H-En**: offline hypothesis (O8): ensembles cut decision flips, not misses.
- **H-G**: secondary hypothesis: execution values beat gate names (B(k = 1) vs A, Track R).
- **H-I**: secondary hypothesis: interactive refinement beats one-shot generation plus selection (MA vs MA-1shot).
- **H-J**: offline hypothesis (O3): swapping the judge family to Claude Haiku 5.5 changes no conclusion.
- **H-K**: secondary hypothesis: MA's advantage shrinks where S\*-struct's first-candidate visible-valid rate exceeds 45% (Kim's ceiling).
- **H-L**: secondary hypothesis: the frozen lint suite plus L-sim catch fewer than 80% of Track G dynamic failures (O7).
- **H-N**: secondary hypothesis: single contexts more often end with a visible failure no patch targeted (neglect).
- **H-O**: confirmatory hypothesis C2: separate scoped contexts beat one context with the same workflow (MA vs S\*-struct, all blocks).
- **H-R**: secondary hypothesis: single-context regressions per step exceed MA's and rise with depth, analysed conditional on masking.
- **H-S**: secondary hypothesis: MA beats retries at matched executions (MA vs B×3, Track R).
- **H-SA**: gated family-2 hypothesis: MA beats the free single agent S\* (all blocks where S\* ran).
- **H-Sel**: offline hypothesis (O2): gate-filtered BTL selection beats numeric, random and LLM-only selection.
- **H-SR2, H-SR3**: offline hypotheses (O6): self-ranked BTL scores outrun grounded quality; BTL leaders pass DVC above the single-shot reference.
- **H-T**: gated family-2 hypothesis: time-resolved motion evidence beats dynamic verdicts (MA vs MA-verdict, Track R non-VIS-0 tasks).
- **H-V**: offline hypothesis (O4): vision recall of dynamic violations is below 50%.
- **H-W**: secondary hypothesis: forcing MA's workflow helps a single context (S\*-struct vs S\*).
- **HardGateReport v2**: verifier output: observed vs expected per gate, `t_first`, pair or caster ids, pointer hints, stale marks.
- **Hazard-dense prompt**: a Track G prompt written from a template that forces hazards (movers crossing the route, shadowing lights, route–object proximity, curbs or ramps); the scope of every H-E claim.
- **HDRP**: Unity's High Definition Render Pipeline (out of scope).
- **Hi**: Study 2 organisation by object group: a Supervisor, a robot owner, a lights owner and three zone owners Z1–Z3 working in parallel from one snapshot.
- **Hi-obj**: Study 2 organisation with one owner per object plus a Supervisor that also owns robot, lights and navigation; run at N = 5 only.
- **Holm procedure**: step-down familywise error control; here over C1 and C2 at α = 0.05 (and over family 2 when it is reached).
- **Holodeck, LayoutGPT, I-Design, LayoutVLM, Scenethesis, PhyScene, SceneCraft, SceneWeaver, LLMR, SceneGenAgent, SceneMotifCoder, HSM, HDSL, Cutscene Agent, RoboGen, Eureka, CRITIC, SWE-agent, SpatialEval, BLINK**: names of prior systems and benchmarks positioned in [02](02_inspirations_nature_papers.md) and listed in [09](09_references.md); the plan uses them as names and does not expand them. ChatScene and LCTGen are driving-scenario generators named in the related-work check (to verify).
- **Hy**: Study 2 hybrid along Unity's state ownership: Composition, a lighting service, a robot owner and three zone owners, with event notifications.
- **Hy−inv**: Hy with notifications off; re-verification and stale-marking stay on.
- **ICBINB**: the ICLR 2025 "I Can't Believe It's Not Better" workshop, where three AI Scientist manuscripts were reviewed without reviewers knowing which submissions were AI-generated; one scored above the acceptance bar.
- **ICLR, ICRA, AAMAS, NeurIPS**: venues: International Conference on Learning Representations; IEEE International Conference on Robotics and Automation; International Conference on Autonomous Agents and Multiagent Systems; Conference on Neural Information Processing Systems.
- **IDR (intent-drift rate)**: field-level share of motion, navigation, render and physics fields of protected objects that differ between the selected candidate and its root.
- **INFRA**: mechanism fate: shared deterministic infrastructure in every cell; no ablation, no claim.
- **InvocationContext**: the per-role context object that scopes what each LLM role sees.
- **IROS**: IEEE/RSJ International Conference on Intelligent Robots and Systems (RSJ: Robotics Society of Japan); the target venue.
- **Jackal**: the Clearpath Jackal wheeled robot (BSD-3 description), driven by an owned ArticulationBody skid-steer drive and stop-and-rotate follower.
- **JSON pointer**: path syntax addressing one field of a spec (for example `/objects/cart_01/nav/role`); patches, pointer hints and write maps use it.
- **Judge-PC, Judge-PI, Judge-Eng**: judge personas that scored the four plan drafts (programme committee, principal investigator, engineering).
- **KC1–KC5**: kill criteria: KC1 no validated family at G2b → FB10; KC2 < 40% of Study 1 blocks at G4 → one size down; KC3 MPR missed at G6 → RA-L or CoG instead of IROS; KC4 leakage or harness defect in > 25% of blocks → new study version; KC5 < 60% of blocks on Fri 15 Jan → analyse the balanced prefix.
- **KD1–KD13**: key decisions: KD1 confirmatory claims; KD2 primary outcome; KD3 meaning of "multi-agent"; KD4 evidence ladder; KD5 factorised studies; KD6 Unity contract; KD7 caps; KD8 robots; KD9 assets; KD10 sizing; KD11 preregistration; KD12 venue; KD13 model scope (full table in the [README](README.md)).
- **Kim's ceiling**: the finding of Kim et al. (2025, v3) that adding agents has negative returns once single-agent success exceeds about 45%.
- **Kinematic humanoid avatar**: the Unity Starter Assets humanoid rig (or a CC0 fallback) on a NavMeshAgent and CharacterController, with owned forearm and hand capsules; it stands in for a humanoid robot and supports no humanoid-dynamics claim.
- **KIRA6, KL001, ripasudil, cf-PICI**: results named in the Nature papers: Co-Scientist's leukaemia repurposing candidate KIRA6 and its phage-tail mechanism case on cf-PICIs (capsid-forming phage-inducible chromosomal islands; to verify); Robin's ripasudil proposal and its new hit KL001.
- **L-gate**: binary prompt-leakage gate that scans every role prompt, few-shot block, motif default, exemplar and tool description for per-family defect constants.
- **L-spec, L-geom, L-phys, L-sim**: the frozen lint suite: rules over spec structure, kinematic geometry and static physics bounds, plus L-sim, a Python kinematic forward simulator; written by E2 in 2 person-days and used only in offline study O7, never in a cell.
- **Library snapshot**: warm, shader-complete Unity `Library` folder copied into each disposable workspace, hashed per template and asset bundle.
- **LINT-geom, LINT-spec**: lintability classes: caught by a geometric or kinematic forward lint; caught by a spec-structure lint.
- **LLM**: large language model.
- **LPI (light-pose invariance)**: hard gate: every light the GoalSpec fixes in the world moves < 0.01 m and rotates < 0.5° during the episode; a transform check, never called a shadow metric (v1 name "LPD").
- **LTS**: long-term support; SceneLab pins the Unity 6.3 LTS patch release 6000.3.25f1.
- **MA**: the multi-agent cell: Stage 2 configuration D with motion-time evidence, events, three planner strategies, functional and vision critics, evolution and a BTL ranker in separate contexts.
- **MA family**: MA, MA-static and MA-verdict, which share roles, caps and stop rule and differ only in the evidence they see.
- **MA-1shot**: derived replay-only arm: MA's best round-0 root replayed without refinement; no extra model calls.
- **MA-1strat**: extension EXT-7 arm: MA with three roots from one planner strategy.
- **MA-static**: MA seeing only t = 0 evidence ("prior-practice verification": static checks plus a settle pre-roll).
- **MA-verdict**: MA seeing static values plus the names and pass/fail of dynamic gates and dynamic obligations.
- **MA−vision**: extension EXT-8 arm: MA without the vision critic, on Track R.
- **Manipulation check**: burn-in test that the hazard prompts create a static–dynamic gap to close: g ≥ 0.20; it governs the reading of a null on H-E.
- **Masking (overflow-only)**: deterministic removal of old context in S\* and S\*-struct only when the next request would exceed 200k tokens or 40 MiB; never LLM summarisation; every masking event is logged.
- **MAST**: Multi-Agent System failure Taxonomy (Cemri et al. 2025); codes such as FM-2.4 and FM-2.5 are MAST's, not this plan's FM codes.
- **Max Distance, Last Border**: URP shadow settings: no realtime shadows are rendered beyond Max Distance from the camera; Last Border is the fade band before it.
- **MB, MiB, GB, TB**: storage units (megabyte, mebibyte, gigabyte, terabyte).
- **MECH-1..MECH-4**: failure mechanisms: MECH-1 verification gap; MECH-2 compounding error and forgetting; MECH-3 under-exploration; MECH-4 facts that exist only after execution.
- **MotifCall**: typed call to an owned layout motif (Row, AgainstWall, TileGrid; TableSet and ShelfAisle cut by BC3), expanded deterministically by the builder.
- **MPR (minimum publishable result)**: fixed before outcomes and checked Fri 22 Jan: a validated family, at least 24 complete Study 1 blocks, matched-cap ledgers, Study 2 with SC, Hi and Hy at N ∈ {5, 30} on at least 2 prompts, and one worked-example bundle that verifies offline.
- **MutationProposal v2**: the evolution role's output: kind, operator, hypothesis, patches, declared events, predicted metric, target value, evidence ids.
- **NavMesh**: Unity's navigation mesh, baked at build phase P4.
- **Newcombe interval**: confidence interval for a paired difference in proportions (method 10), used for every paired DVC difference.
- **Night soak**: the 8 h unattended test of the worker and daemon in W2 (gate G1b): no sleeps, no orphan processes, at most 5% thermal throttling, p90 job-time drift at most 10%.
- **NOT**: mechanism fate: deliberately not copied.
- **O1–O8**: offline studies: O1 detection ladder; O2 counterfactual selection; O3 judge swap; O4 vision recall; O5 failure-mode and MAST annotation; O6 ledger analyses (anytime curves, SR-2, SR-3); O7 lint and kinematic-simulation competitor; O8 ensemble size.
- **OB-MOVE, OB-PROX, OB-LIGHT, OB-SHADOW, OB-ROBOT**: scenario obligations, hard gates inside DVC: requested movers keep moving and cross the robot corridor; requested route–object proximity holds; prompt-placed lights stay at their poses; requested shadows are visible (hard only if DM1a is promoted); robot type, start and goal regions unchanged ([05 §10.3](05_environments_assets_and_benchmarks.md#103-scenario-obligations) proposes protected shell features and payload presence; design judgment, frozen in Prereg-1).
- **OBB**: oriented bounding box.
- **OC1–OC5**: Study 2 metrics: OC1 cross-group conflicts, static vs dynamic; OC2 invalidation misses; OC3 cost per DVC-valid scene and successes per 1k tokens; OC4 MAST codes; OC5 slopes with N.
- **OD-1..OD-20**: dated operator decisions ([07 §7](07_work_plan_timeline_and_risks.md#7-operator-decisions-and-deadlines)); for example OD-1 adopt KD1–KD4 and KD13; OD-2 caps; OD-3 confirm the DEC-9 removal and approve the clean pipe re-run; OD-5 Unity licence plan; OD-9 off-machine store; OD-10 licence policy; OD-11 humanoid source and robot roster; OD-13 shadow branch; OD-14 design size and C1 status; OD-15 sign the preregistrations; OD-16 venue go/no-go; OD-17 a 256k-token input cap for S\* and S\*-struct; OD-18 an optional written query to Unity about Starter Assets; OD-19 the staffing route; OD-20 the Stage 2 carry-over calendar.
- **OFF**: mechanism fate "tested offline only"; also the evidence code for offline analysis.
- **OP**: the operator and principal investigator.
- **OSF**: Open Science Framework, the preregistration host.
- **P0–P9**: deterministic build phases: P0–P2 template, shell, static objects, motifs and materials; P3 transform sync and pre-check cross-check; P4 NavMesh bake; P5 dynamic props, movers and robots; P6 lights and runtime URP shadow settings; P7–P8 measurement cameras, save, EditMode tests; P9 PlayMode pre-roll and 30 s episode.
- **p01**: share of blocks where MA fails and the comparator passes; drives power.
- **PC-R**: positive control: MA > MA-static on Track R's LINT and EMERGENT tasks, and no difference on the VIS-0 controls.
- **pd, PD**: pd is a person-day; PD is proportional-derivative control (the Unitree G1's "PD hold").
- **PhysX**: the physics engine built into Unity, which simulates rigid bodies, colliders and ArticulationBody joints.
- **PI**: principal investigator (the operator, OP).
- **`pipe_v1`, `apartment_v1`, `street_yard_v1`**: scene families: Stage 2's 20 m pipe (used only for the DEC-9 re-run); the new indoor apartment; the new outdoor street yard.
- **Planner**: LLM role that writes a SceneSpec v2 root from the prompt, GoalSpec, catalogue and motif schemas, under one of three strategies (motif-grounded, constraint-decomposition, coverage-expansion).
- **PM report**: the Stage 2 project-manager status deck of 9 Oct 2026 that defines Stages 1 and 2 and exit gates X1–X6.
- **Poly Haven, Kenney, OpenUPM, GitHub**: asset and package sources the Asset Scout may query (CC0 models and textures; package and code search); Sketchfab and Quaternius are excluded.
- **pp**: percentage points.
- **PR**: pull request.
- **Pre-check (shared)**: minimal deterministic t = 0 check on every candidate in every cell: OBB overlap > 0.01 m, out-of-bounds, support, straight route-corridor clearance; passing it defines "pre-check-invisible" for the lintability labels.
- **Prereg-1, Prereg-2**: preregistrations (OSF, anonymised deposit, signed git tag): Prereg-1 Fri 11 Dec 2026 for Study 1; Prereg-2 Fri 8 Jan 2027 for Studies 2 and 3.
- **Prevalence arm**: 16 robot-scene prompts written by RB without the hazard template; one MA-static root, one execution, three replays; estimates the static–dynamic gap outside the template.
- **Probe streams A and B**: extra captures: stream A from the chase camera every 0.5 s (61 samples); stream B from the fixed shadow-reference camera every 1.0 s at 1280 × 720 (31 samples).
- **ProcTHOR-10K, AI2-THOR iTHOR, AWS RoboMaker Small House**: open house and room datasets (Apache-2.0, Apache-2.0, MIT-0) used as template and exemplar sources through owned extractors; their meshes are not imported.
- **`protected_ids`**: GoalSpec list of objects that cannot be removed; for protected movers, motion kind and physics role are locked and the navigation role may not be set to "ignored" ([05 §10.3](05_environments_assets_and_benchmarks.md#103-scenario-obligations) proposes protected shell features and payload presence; design judgment, frozen in Prereg-1).
- **Q1–Q6**: the user's six questions as grouped in this file: Q1 inspirations; Q2 multi-agent organisation and roles; Q3 Asset Store and templates; Q4 why multi-agent; Q5 environments and robots; Q6 the Stage 3 plan and report.
- **Q2-H1..Q2-H5, Q3-H1, Q3-H2**: Study 2 and Study 3 hypotheses ([Hypotheses](#study-2-and-study-3-hypotheses-descriptive-or-secondary)).
- **Q2-α..Q2-ζ**: Study 2 result patterns: α organise along ownership; β no differences; γ a single context is at least as good everywhere; δ by-object cheapest but most conflicts; ε hybrid most expensive with no gain; ζ notifications add nothing.
- **Q_det**: deterministic candidate score: lexicographic (visible hard gates and obligations passed; mean normalised soft-metric margin).
- **QC-F1..QC-F11, R2-1..R2-20**: findings of the question-coverage and "Reviewer 2" reviews of spine v1 (design history).
- **R01–R16, RR1–RR7**: Track R task slots (16 slots, 8 per family; overall 6 EMERGENT, 8 LINT and 2 VIS-0; held-out defect classes in R03, R06, R14) and reserve slots ([05 §9.4](05_environments_assets_and_benchmarks.md#94-track-r-composition)).
- **r_h**: the humanoid's NavMesh radius: measured forearm and hand envelope + 0.05 m (about 0.35–0.45 m, estimate).
- **RA, RB, RC**: raters: RA also writes the Track G prompts; RB is defect-blind, reviews Track R GoalSpecs and writes the prevalence prompts; RC is the backup and second failure-mode coder.
- **RA-L**: IEEE Robotics and Automation Letters, the fallback venue.
- **Ranker**: LLM role that compares gate-eligible candidates pairwise in both orders and ranks them by BTL; it never sees lineage, cell or strategy.
- **RAS**: IEEE Robotics and Automation Society.
- **RK1–RK21**: risks in the register, each with probability, impact, trigger, mitigation and owner ([07 §8](07_work_plan_timeline_and_risks.md#8-risk-register)).
- **ROB-1..ROB-8**: the eight mechanisms taken from Robin (Ghareeb et al. 2026) ([02 §4.4](02_inspirations_nature_papers.md#44-mechanism-transfer-table)).
- **ROI**: region of interest, an image area used for exposure medians.
- **RoleWriteMap**: per-organisation map from spec pointer prefixes to the single role allowed to write them.
- **ROS**: Robot Operating System (out of scope).
- **RP**: the independent replayer who replays bundles from a clean clone.
- **RQ1–RQ6**: the research questions ([Research questions](#research-questions)).
- **runtime.lock, models.lock**: locked runtime configuration (Unity version, template, snapshot and catalogue hashes, licence plan, caps) and model configuration (aliases, effort, output caps, prices).
- **S\***: Study 1 cell: one free tool-using context with 9 tools, free lineage and pulled evidence.
- **S\*-static**: S\* with t = 0 evidence only (extension EXT-3).
- **S\*-struct**: one context forced through MA's rounds, strategy prompts, pushed critic evidence and stop rule, with S\*'s tools and caps; the C2 comparator.
- **s, g, r**: burn-in estimates of MA-static's first-pass static-valid rate, the dynamic-invalid share among statically valid candidates, and MA's repair rate of dynamic failures; their product is the projected C1 effect Δ1.
- **S-plus, S-full, S-mid, S-lean, S-min, S-min/FB5**: design sizes: S-plus has 40 Track G blocks with four cells; S-full 32; S-mid is S-full with smaller Study 2 and 3b; S-lean is S-mid without S\* on Track G; S-min has 24 Track G blocks with three cells; S-min/FB5 is S-min with 6 + 3 executions per cell.
- **S-PROBE, S-URP, S-STEP**: W1 spikes: the ShadowProbe route and stream-B footprint check; a hash-stable runtime URP shadow override; `captureDeltaTime` stepping.
- **S0–S11**: sections of the design spine ([research/design_history/spine_v2.md](research/design_history/spine_v2.md)); not cells, and not Amazon S3 object storage (OD-9).
- **S3-B01..S3-B46**: backlog items, each with owner, acceptance test and gate ([07 §3](07_work_plan_timeline_and_risks.md#3-task-backlog-with-acceptance-tests)); S3-B41–S3-B46 are the Stage 2 carry-over items ([07 §3.7](07_work_plan_timeline_and_risks.md#37-stage-2-carry-over-items-s3-b41s3-b46)).
- **SC**: Study 2 single construction context.
- **SceneSpec v2, ScenePatch v2**: the typed, family-tagged scene specification with ID-keyed objects, robots, lights, zones and motifs; and the typed patch over it (`replace`, `add`, `remove`, `add_object`, `remove_object`, `move_object`, `apply_motif`).
- **SDF**: Simulation Description Format (Gazebo world files), a source of room graphs.
- **SEC**: mechanism fate: secondary estimate.
- **SESOI**: smallest effect size of interest: ±15 pp for C2's equivalence reading.
- **SHA-256**: the cryptographic hash used for bundle files, asset archives and licence-text hashes.
- **ShadowProbe**: owned shader pass that writes realtime shadow attenuation (R), raw distance fade (G) and cascade index (B) per pixel; DM1 is computed from it.
- **Sign test (exact), McNemar**: the confirmatory test: an exact two-sided sign test on paired block differences, equivalent to an exact McNemar test on discordant blocks.
- **Smoke job**: Stage 2's warm/cold timing reference job (named "S0" in Stage 2): 70.2 s warm, 150.0 s cold.
- **SPDX**: Software Package Data Exchange; its standard short licence identifiers (for example Apache-2.0) are what licence claims are checked against.
- **SR-2, SR-3**: offline self-ranking analyses in O6, tested as H-SR2 and H-SR3.
- **SSD**: solid-state drive (the 2 TB off-machine evidence store, OD-9).
- **St1–St4**: evidence stages: structural, static, dynamic, replay; `St3_INVALIDATES_St2` flags a candidate that passed static gates and failed dynamic ones.
- **Stage 2**: SceneLab's previous stage, closed on 15 Oct 2026; "implemented" means its exit gates X1–X6 are closed (all met, X1 and X5 on AI-agent evidence), audited at G0 against [00](00_stage2_reconciliation.md).
- **Static–dynamic gap**: share of selected candidates that pass every static gate but fail at least one dynamic gate or obligation on replay.
- **Stop rule**: in-loop search stops at the first of 8 executions, any cap, or a round that adds no higher `Q_det` once a visible-valid candidate exists (S\*: an accepted final submission or the turn cap).
- **Story-1..Story-8**: preregistered result stories ([08 §7](08_paper_plan.md#7-result-patterns-and-pre-written-framings)): Story-1 C1 and C2 positive, same sign in both tracks; Story-2 C1 positive, C2 inside ±15 pp or inconclusive; Story-3 C1 positive, S\*-struct > MA (coordination tax); Story-4 C1 null with the manipulation check passed and PC-R positive; Story-5 C1 null with the check failed, or C1 demoted and C2 null; Story-6 MA ≈ MA-verdict on LINT classes, MA > MA-verdict on EMERGENT; Story-7 Study 2 pattern Q2-α; Story-8 Study 2 patterns Q2-β..Q2-ζ.
- **Study 1, 2, 3a, 3b**: why multi-agent (confirmatory); construction organisation (descriptive); asset grounding; template exemplars.
- **T00–T20**: the Stage 1/2 backlog items (Stage 2 plan); not robot smoke tests T1–T14.
- **T1–T14**: robot smoke tests ([research note](research/notes/gap_robot_drivers.md) §6): T1–T3 Jackal URDF import and bake; T4–T7 drive, terrain, WheelCollider variant and NavMesh; T8 Starter Assets import and licence hash; T9 humanoid walk and envelope; T10 ragdoll; T11–T12 ML-Agents Walker; T13 Unitree G1 PD hold; T14 warm-job budget (≤ 120 s, revised by the spine from the note's ≤ 90 s; VRAM ≤ 2 GB).
- **`t_first`**: the first time in the episode at which a dynamic gate is violated.
- **`test_profile`**: gate registry keyed by family × robot.
- **Th-E, Th-O, Th-C**: thesis parts: evidence, organisation, construction ([Thesis](#thesis)).
- **Tier 1, Tier 2, Tier 3**: licence tiers: Tier 1 permissive (CC0, MIT-0, Apache-2.0, BSD-3); Tier 2 Unity Companion License, shipped only inside the Unity bundle; Tier 3 excluded (Asset Store EULA including free Unity packs, Quaternius, Mixamo, Synty, CC BY-NC).
- **ToS**: terms of service.
- **TP1–TP3**: timing probes: TP1 job-phase timestamps; TP2 warm snapshot as default (copy ≤ 10 s); TP3 pre-baked family templates.
- **Track G, Track R**: Study 1's non-seeded generation track and seeded repair track.
- **Track R repair**: DVC, plus the defect's detecting metric back in its control band on all replays, plus `protected_ids` intact; reported separately for held-out (D11, D12) and development-seen defect classes.
- **UCL**: Unity Companion License (Tier 2).
- **UniGen**: a sequential four-role Unity generation pipeline (UniGen 2025); cell A reproduces its information flow under SceneLab's executor, never its numbers.
- **URDF, URDF Importer**: Unified Robot Description Format; Unity's URDF Importer package imports such robot descriptions (used for the Jackal).
- **URL**: web address.
- **URP**: Universal Render Pipeline.
- **EXU**: the Example University (ethics office for the rater sessions).
- **V**: Stage 2's final visual assessor, frozen on 14 Oct 2026 against two AI agent raters (agent-calibrated; DEC-17, DEC-25); descriptive only in Stage 3, never part of DVC.
- **V-RAS**: a date verified only on the IEEE RAS calendar, not yet on the conference site.
- **verify-bundle, analyze_stage3()**: the offline bundle verifier (zero model calls) and the analysis function that recomputes every table and figure byte-equal from raw ledgers.
- **VIS-0**: lintability class (v1 name "T0"): the defect is visible in MA-static's own t = 0 evidence or the shared pre-check; a negative control.
- **Visible-valid**: passes every gate the cell can see: static, dynamic and obligations (MA, S\*, S\*-struct, B×3); static plus dynamic names and pass/fail (MA-verdict); static gates and the t = 0 part of obligations (MA-static); compile errors and failed-gate names (A). Scoring always uses the full gate set.
- **Vision critic**: LLM role that scores canonical frames and violation-time probe frames on an ordinal rubric with cited frames; one trajectory in MA.
- **VLM**: vision-language model.
- **VRAM**: GPU video memory.
- **W0–W17**: plan weeks: W0 = Mon 26 Oct 2026, W1 = Mon 2 Nov, … W17 = Mon 22 Feb 2027; W8–W9 (21 Dec–1 Jan) are holiday weeks with the campaign unattended.
- **Wald interval**: normal-approximation confidence interval; not used for paired DVC differences, which use Newcombe intervals.
- **Walker, Unitree G1/H1**: ML-Agents' physics humanoid and Unitree's humanoid robots; exploratory only (EXT-4), because Walker breaks the 0.02 s / 1 g physics contract and the Unitree mesh licences are unclear.
- **Wilson interval**: confidence interval for a single proportion, used for burn-in estimates and gap prevalence.
- **Worker**: the single RTX 3060 laptop that runs every Unity job, one at a time; Windows 11 in Stage 1, Ubuntu 26.04.1 with Unity on Vulkan in an X11 session since 14 Oct 2026 (DEC-14).
- **WS-A..WS-H**: Stage 3 workstreams: A environments and robots; B motion-time evidence; C contracts and verification; D agents and cells; E operations; F procurement; G evaluation; H paper and video. WS-CO: the Stage 2 carry-over ([00 §5](00_stage2_reconciliation.md#5-the-repositorys-stage-3-workstreams-ws7ws14-in-this-plan)).
- **WS1–WS6**: Stage 2 workstreams (PM report); for example WS4 evaluation, which held the 17 remaining D/F slots on 9 Oct 2026. Not Stage 3's WS-A..WS-H.
- **WS7–WS14**: the repository's names for the Stage 2 items still open at the close (human calibration of V, held-out pilot, containment, two-worker isolation, retrieval relevance, soft-quality rating, callback acknowledgement, portability), carried in WS-CO.
- **WSL**: Windows Subsystem for Linux, which ran Stage 1's Docker services on the Windows worker; retired with it (DEC-14). The Linux worker runs PostgreSQL natively and Redis in Docker.
- **X1–X6**: Stage 2 exit gates: X1 V frozen after rater calibration; X2 one accepted real repair bundle; X3 cited retrieval in a real E/F run; X4 run lease live-verified; X5 clean-clone replay by a second person; X6 reviewed PR, passing CI, protected main. All six were met by 15 Oct 2026; X1's raters and X5's replayer were AI agents (DEC-17, DEC-23).
- **XZ**: the horizontal ground plane in Unity's Y-up coordinates.
- **YYMM**: the year-month prefix of an arXiv identifier, used to date references.
- **Z1–Z3**: Study 2 zone groups (v1 name "G1–G3").
- **α**: Krippendorff's α for inter-rater reliability of ordinal ratings (≥ 0.80 reliable); also the familywise error level (0.05).
- **Δ, Δ1, Δ2**: paired risk difference in DVC; Δ1 for C1 (projected as s·g·r), Δ2 for C2.
- **κ**: Cohen's κ, agreement between two coders or between a metric and raters.
- **μ_eff**: effective wheel–ground friction under the template's Minimum friction-combine mode (D10b).
