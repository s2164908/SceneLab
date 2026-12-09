# DIGEST: gap_org_structures.md (Q2: organise by object vs function vs Unity ownership)

Source: `notes/gap_org_structures.md` (written 2026-10-15, ~3.7k words). Tags kept: `[verified: Kn]` = fetched 2026-10-15 (URLs §8); `[secondary]` = from other notes/unre-read pages; `[inference]` = author's judgment/design. **SC** = single *construction* agent (construction-side S\*/M; Stage 2 config D is already SC); not the S\* control.

## 1. Kim et al., "Towards a Science of Scaling Agent Systems" (note §1)

**Version-drift correction (must fix in plan):** Google blog 28 Jan 2026 says 180 configs, 4 benchmarks, +80.9%, R² 0.513 [verified: K2]. **arXiv v3 (8 Apr 2026): 260 configs, 6 benchmarks, R² 0.373** [verified: K1, K3]; "180" in v3 = only the cost-tracked subset (Fig. 3). **Cite v3.**

| Item | v3 facts [verified: K3] |
|---|---|
| Architectures | SAS (single reasoning locus) O(k); Independent (n agents, no comms; aggregator concatenates, no cross-validation/voting) O(nk); Centralised (orchestrator–workers, r rounds, no peer edges; orchestrator bottleneck) O(rnk); Decentralised (all-to-all, d debate rounds) O(dnk); Hybrid (orchestrated hierarchy + limited peer comms; peer policy unspecified) O(rnk)+O(p). n = 1–4; r, d, p not reported |
| Tasks/models | BrowseComp-Plus, Finance-Agent, PlanCraft, WorkBench (45 configs each); SWE-bench Verified, Terminal-Bench (40 each). 9 models: GPT-5, Gemini 2.x, Claude Sonnet families |
| Budget | Matched total reasoning tokens (mean **4,800 tokens/trial**); total iterations matched (SAS gets proportionally more rounds); same tool APIs; tool calls not separately matched |
| Headlines | Finance-Agent: Cen **+80.8%** (0.631 vs SAS 0.349), Dec +74.5%, Hyb +73.1%. PlanCraft (SAS 0.568): Ind **−70.0%**, Cen −50.3%, Dec −41.5%, Hyb −39.1% ("strict sequential dependencies"). SWE-bench: all MAS negative (−2.1% to −14.9%) |
| Aggregate SAS/Ind/Dec/Cen/Hyb | Success 0.466/0.370/0.477/0.463/0.452. Overhead 0/58/263/285/**515%**. Error amplification A_e 1.0/**17.2**/7.8/**4.4**/5.1. Successes per 1k tokens: SAS 67.7, Cen 21.5, Dec 23.9, Hyb **13.6**. Hybrid: highest coordination-failure rate (12.4%); vs Cen only 1.1% diff (p = 0.542) |
| A_e meaning | Extra compute from coordination failures via trace token analysis, no labelling criteria; regression effect n.s. (p = 0.658). Separately: factual error **−22.7%** under Cen/Hyb/Dec, **+4.6%** under Ind |
| Predictive model | Linear regression (capability, tool & agent counts, SAS baseline, coordination metrics, interactions). CV R² 0.373 (0.413 with capability index). Picks best architecture in **87%** of held-out configs vs 20% random. **Ceiling: SAS baseline > ~45% → adding agents has negative returns (β = −0.236, p = 0.004)** |
| Limitations | No long-horizon temporal dependencies or real-world feedback loops; not embodied/multimodal; only 6 clusters; moderate R² |

**SceneLab implications [inference]:** (1) reword H12 as "17.2× trace-level amplification"; cite factual-error figures as evidence for central validation. (2) SceneLab (embodied, tool-heavy, real feedback) is the untested regime → treat Kim as a prior. (3) Preregister the 45% ceiling as a moderator. (4) Scene construction is partly sequential (PlanCraft-like) → sequential functional chain at risk. (5) Kim's hybrid least token-efficient → Hy needs a Unity-specific reason to win. (6) SceneLab's validator + byte gates make every condition at least "centralised".

## 2. Other organisation studies (note §2) — all [verified: K4–K17] unless marked

| Study | Compared | Budget matched? | Result |
|---|---|---|---|
| Tran & Kiela 2604.02460 | 5 MAS topologies vs SAS, multi-hop QA | **Yes** (one thinking budget split; upper cap only) | SAS ≥ MAS from 500–10k tokens (1k: 0.418 vs Debate 0.388). MAS wins only at 100 tokens or heavily corrupted context. No tools/vision |
| MultiAgentBench/MARBLE 2503.01935 | star/chain/tree/graph (research scenario); 1–7 agents | No | Graph best, tree worst (most tokens); more agents lowered KPI |
| MacNet 2406.07155 | chain/star/tree/mesh/layered/random DAG | No | Random DAG best avg (0.652 vs chain 0.608); winner task-dependent; artefact-only passing keeps context linear |
| AgentVerse 2308.10848 | solo vs group | No | GPT-4 HumanEval 87.2→89.0; GPT-3.5 MGSM 82.4→80.8; peers' wrong feedback ~10% of MGSM errors |
| G-Designer / AgentPrune 2410.11782, 2410.02506 (K9 abstract only) | learned/pruned vs fixed | Tokens reported, not matched | Complete graph best fixed (86.55 vs chain 82.92); AgentPrune comparable at US$5.6 vs US$43.7 |
| TalkHier 2502.11098 / Magentic-One 2411.04468 | supervisor+evaluators; ledger orchestrator | No | TalkHier 87.21 with evaluation team vs 76.15 without; plain GroupChat orchestrator **−31%** on GAIA |
| S-Agents 2402.04578; MineCollab 2504.17950; CraftUtopia (AAMAS 2026) | Minecraft; chain/graph/tree; 2–5 agents; manager→foreman→worker over **spatially disjoint regions** | None | S-Agents: tree 7.5 min, graph 9.3 (command cycles), chain 29.0. MineCollab: 2→5 agents success up to 90% → <30%; plan communication costs ≥15%; agents undo each other's builds. CraftUtopia: 100% success (3 builds × 5 trials) |
| HDSL 2606.09738 | one LLM call per scene-tree node | No | Siblings from a single call → coordinated positions; bounded verification. Subtree rewrite + 3-way merge vs full rewrite: **4.1k vs 21.4k tokens; valid 100% vs 50%; non-target objects moved 4.3% vs 23.8%** |
| Agentic Designer 2607.20866 | Generator/Evaluator/Refiner, per-object check before commit | "Comparable", unreported | Violation 16.85% vs 20.00% generator-only; 10.04% at N_max = 2; latency 2.2–2.4× |
| MAST 2503.13657 | failure taxonomy | — | FM-2.1 reset 2.2%; 2.2 no clarification 6.8%; 2.3 derailment 7.4%; 2.4 withholding 0.85%; 2.5 ignored input 1.9%; 2.6 reasoning–action mismatch 13.2%. LLM annotator vs human κ = 0.77 |

**Lessons [inference]:**
1. Only Kim and Tran & Kiela match budgets; both find SAS ≥ MAS except decomposable tasks / degraded context. Anthropic: token usage alone explains 80% of BrowseComp variance [secondary: K18]. All hierarchical building/scene results are uncontrolled.
2. Hierarchies win when work units are **disjoint** (CraftUtopia regions, HDSL subtrees, Finance-Agent); lose with **shared state** (MineCollab, PlanCraft).
3. In-loop verification is the largest component effect (TalkHier, Magentic-One, Agentic Designer, Kim).
4. Failure modes: communication bottleneck (MineCollab; Kim 263–515% overhead); conflicting implicit decisions (MineCollab; Cognition [secondary: K19]); error amplification (Kim; AgentVerse); command cycles (S-Agents).

**Nature-paper precedents [secondary]:** Co-Scientist Supervisor chains tasks by events (`paper2_co_scientist.md` §2.3) → model for Hy event table; Robin orchestrator ran tools in near-fixed order → deterministic control code (`paper3_robin.md` §1.1); AI Scientist splits roles by verifier, never by object (`paper1_ai_scientist.md` §8.1).

**Unity implication [inference]:** envelopes can make static placement disjoint, but robot swept volume and light shadows cross every envelope → by-object org should fail on the brief's own example (motion + shadows), not static penetration.

## 3. Condition specs (note §3) [inference; inherits `scenelab_stage2_map.md` §10.1–10.2]

**Held constant:** goal compiler; one SceneSpec v2 + allowlisted JSON-pointer patcher with enforced per-role prefixes; shared non-model **pre-execution check** (AABB overlap, envelope bounds, route-corridor clearance); one Unity job per candidate, hard gates from bytes; identical critic layer (functional critic, 1 vision trajectory, §4 metrics), ranker, 3-seed replay; measurement cameras no agent can write (`unity_mechanics.md` §10.5); search off; one model / effort / output cap for all construction calls. **Only construction organisation varies.** `/physics_settings` only if builder can apply it without changing ProjectSettings hash (**unverified**).

### 3.1 Write map (prefixes disjoint; SC writes all)

| Prefix | Fn (by role) | Hi (by object) | Hy (Unity ownership) |
|---|---|---|---|
| `/layout`, add/remove objects, `/groups/*/envelope` | Layout | Supervisor | Composition svc |
| `/presentation_camera` | Camera | Supervisor | Composition svc |
| `/objects/*/transform, static` | Placement | owner G1–G3 | owner P1–P3 |
| `/objects/*/asset, material` | Layout | group owner | group owner |
| `/objects/*/collider, physics` | Physics | group owner | group owner |
| `/objects/*/shadow` | Lighting | group owner | **Lighting svc** |
| `/robots/0/pose` | Placement | Robot owner | Robot owner |
| `/robots/0/route, speed, controller` | Motion | Robot owner | Robot owner |
| `/robots/0/physics` | Physics | Robot owner | Robot owner |
| `/lights` | Lighting | Lights owner | Lighting svc |
| `/render` | Lighting | Supervisor | Lighting svc |
| `/navigation` | Motion | Supervisor | Composition svc |
| `/physics_settings` | Physics | Supervisor | Composition svc |

Fn, Hi, Hy each = **6 agents** (agent count is a Kim predictor). G1–G3 = P1–P3 = same zones from prompt metadata.

### 3.2 Information policy / protocol / conflicts

- **SC:** reads whole spec + all evidence; drafts, runs pre-check, self-revises up to call cap (Kim compensation: more rounds, same budget).
- **Fn:** all roles read everything. Initial = sequential blackboard Layout → Placement → Motion → Physics → Lighting → Camera; pre-check after Placement and after Motion, failure returns to owner (≤ 2 extra calls). Repair = deterministic router maps finding pointers to owning roles, run in same order. Conflict = cannot write earlier role's prefix; typed request via router (one hop).
- **Hi:** Supervisor reads all; owners read own subtree + envelope + Supervisor summary (other groups' bboxes, robot start/goal, *not* route). Initial = Supervisor plans inventory/envelopes/globals; owners **parallel** from one snapshot; union-merge; Supervisor reviews, ≤ 1 revision request (= Kim-centralised, r = 2). Repair = Supervisor routes to owners; no peer messages. Conflict = Supervisor changes envelopes; validator rejects out-of-envelope placement.
- **Hy:** owners read own subtree + read-only neighbourhood (objects within **1.5 m** of corridor or own envelope; all light poses); services read all. Initial = Composition plans, owners parallel, merge, then **event-driven invalidation**: non-model diff emits events; each notified service replies `ack` or patch, may send one typed request to an owner (≤ 2 event calls). Repair = router to owner/service + same cascade. Conflict = services publish constraints (corridor, light requirements) owners must satisfy; Composition breaks ties.

**Event table** (Hy acts; all conditions log for M2):

| Diff | Event | Notified (Hy) | Forced checks (all conditions) |
|---|---|---|---|
| Object AABB change | PLACEMENT_CHANGED | Composition, Lighting, Robot owner (if in corridor) | Pre-check; route, swept volume, shadow-on-route at all capture times; parent critique not reused |
| Static flag/layer | STATIC_CHANGED | Composition, Lighting | NavMesh path status; shadow metrics |
| Robot route/speed/pose | MOTION_CHANGED | Lighting; owners of objects in new corridor | Swept-volume pre-check; contact + shadow metrics |
| Collider/physics role | PHYSICS_CHANGED | Robot owner if object in corridor | Contact gates |
| Light/render | LIGHT_CHANGED | none (lighting is a sink) | Luminance + shadow metrics |

Builder rebuilds whole scene each time → what goes stale is agents' *assumptions* and reused critiques [inference].

### 3.3 Calls and budget matching

| | Call cap root/child | Expected calls root/child | Calls/run (construction + shared) | Warm wall time [inference] |
|---|---|---|---|---|
| SC | 8 / 4 | 2–3 / 1–2 | ~12 + 12 | ≈ 32 min |
| Fn | 8 / 4 | 6–7 / 2–3 | ~27 + 12 | ≈ 39 min |
| Hi | 8 / 4 | 7 (1+5+1) / 3 | ~32 + 12 | ≈ 37 min |
| Hy | 8 / 4 | 6–8 / 3 | ~32 + 12 | ≈ 39 min |

**Primary rule: equal caps per cell** — 8 candidate executions (2 roots + ≤ 6 children) + 3 replays; 60 min wall, 45 worker-min, US$10; call caps above; ≤ **500k input / 80k output construction tokens/run** (reset after burn-in). **Also report** observed usage, Pareto plots, Kim overhead O%, successes per 1k tokens. Wall-time model (`evaluation_methodology.md` §10.2): 11 jobs × 85 s + ~12 shared calls × 50 s + construction calls × **30 s (assumed; must measure)**.

## 4. Metrics (note §4)

Each prompt instance ships a **reference partition** (each object → G1–G3, robot, or lights); all four conditions scored on same object pairs.

- **M1 Cross-group conflict rate (primary):** fraction of candidates with ≥ 1 cross-group conflict + counts, split **static vs dynamic**. Conflict = (a) penetration > **0.01 m** at t = 0 (`Physics.ComputePenetration`); (b) robot–prop contact along trajectory; (c) blocked route: path incomplete or > **1.25×** empty-room path; (d) shadow-consistency failure (`evaluation_methodology.md` §6) whose `Physics.Linecast` occluder belongs to another group. APIs [secondary: `unity_mechanics.md` §3, §5, §8]; attribution [inference], needs inspector extension.
- **M2 Invalidation-miss rate:** among children whose patch touched an event-bearing prefix, fraction failing a gate the parent passed in a *different* reference domain (geometry, route, contact, lighting, framing). For Hy split notified vs not.
- **M3 Cost per H-valid scene:** tokens, wall time, worker-min per distinct H-valid candidate; tokens + jobs to first H-valid; O% vs SC; successes per 1k tokens.
- **M4 MAST codes:** FM-2.1–2.6 + FM-1.2, 1.3, 1.5, 3.2, 3.3. Auto proxies: out-of-prefix patch → FM-1.2; repeated patch → FM-1.3; hypothesis/pointer mismatch → FM-2.6; ignored event then regression → FM-2.5. Plus LLM annotator, **20% human double-coding**, report κ.
- **M5 Scaling:** slopes of M1–M3 and H-valid rate across N ∈ {5, 15, 30} within base prompt; organisation × N interaction; per-call input tokens vs N.
- **Primary outcome (inherited):** H-valid run rate = ≥ 1 candidate passes H on all 3 replay seeds.

## 5. Cells, hypotheses, runs, hours (note §5)

**Prompts:** family F1 (indoor room, wheeled robot): **3 base prompts × N ∈ {5, 15, 30} = 9 instances**, paired by density, 1 seed each, frozen before outcomes.

| Cells | Runs | Worker-hours (≈ 37.5 min/run) |
|---|---|---|
| Burn-in (declared, not reported): Fn, Hi, Hy at N = 15, 30 + 30-object timing probe | 6 | ≈ 4 |
| **Core: Q2-SC/Fn/Hi/Hy × 9** | **36** | **≈ 22.5** |
| 20% contingency | — | ≈ 5.5 |
| **Total** | **42** | **≈ 32 h** (~1.6 attended weeks, < 1 week with overnight scheduler) |
| Stretch: Q2-Hy−inv (events off) | +9 | +5.6 |
| Fallback: 2 base prompts | 24 | ≈ 21 incl. burn-in |

API spend < **US$20**. Ownership-map-driven orchestrator (ownership YAML, router, event table) ≈ **6–8 engineer-days** [inference], before preregistration freeze. **Cut order:** stretch cell first, then third base prompt; **never cut SC or N = 30.**

**Hypotheses** (descriptive: 9 paired blocks, sign counts, block-bootstrap CIs). **Replace H12** (untestable as worded since all conditions share a validated spec).

| ID | Prediction | Null |
|---|---|---|
| **Q2-H1 (primary)** | Dynamic M1: Hi > Fn and Hi > Hy at N = 15, 30. Static M1: Hi ≈ Hy ≤ Fn (envelopes block static overlap) | No M1 difference at any N; org × N interaction = 0 |
| Q2-H2 | M2: Hy < Fn, Hy < Hi; Hy−inv ≈ Hi | M2 equal across conditions |
| Q2-H3 | Tokens per H-valid rise fastest with N under Fn and SC, slowest under Hi | Equal slopes |
| Q2-H4 (negative, Kim) | At N = 5, SC ≥ every decomposition on H-valid rate and H-valid/1k tokens; no decomposition beats SC where SC > 45% | Some decomposition beats SC at N = 5 |
| Q2-H5 (exploratory) | Hy highest H-valid rate at N = 30 | Hy ≤ max(Fn, Hi) |

**Result pattern → paper reading:**
- **A** Hi far more dynamic conflicts, static similar, Hy lowest M2 + best at N = 30 → headline "**organise along Unity's ownership boundaries**"; by-object fails on cross-object effects (motion, light); doubles as Q4 worked example.
- **B** no differences → typed spec + gates contain amplification (Kim centralised); organisation is a cost choice.
- **C** SC ≥ all at every N → construction needs no MAS; MAS case rests on critics + selection (Tran & Kiela).
- **D** Hi cheapest at N = 30 but most conflicts → trade-off; report Pareto front; services only for lighting + navigation.
- **E** Hy most expensive, no gain → replicates Kim hybrid inefficiency; recommend Fn.
- **F** Hy−inv ≈ Hy → remove events from design.

## 6. Risks [inference] (note §6)

1. Designer bias toward Hy → equal burn-in budgets, second prompt reviewer, frozen hashes.
2. Job timeouts: 30-object jobs may exceed **165 s**; timing only measured on pipe → probe first.
3. Rare conflicts at N = 5 → cluttered corridors, lights over route.
4. Wall-cap asymmetry: Fn's sequential calls hurt more → report cap-bound rate.
5. Call latency: at observed **41–71 s/call**, Fn and Hy exceed 45 min → if so cut to **4 children in every cell**.
6. Information confound (Hi owners see less by design) → log per-role prompt tokens.
7. Transfer from Kim (different tasks/models) → treat as prior.
8. DEC-9 leakage → extend leakage audit to every new role.

## 7. Open questions (note §7)

1. Does SceneSpec v2 support typed add/remove-object ops?
2. Can scene-level physics settings be applied without changing template hash? If not, drop `/physics_settings`.
3. Should shared pre-check be part of the validator (helps SC too)? **Proposed: yes.**
4. Does occluder attribution fit job budget alongside shadow on/off capture?
5. Q2 block added to tier 2, or replaces D−V or F−V to stay within ~**150 worker-hours**?
6. Add pure-independent Hi (Kim's independent arm)? **Not proposed** — gates act after the fact.

## 8. Sources (note §8; fetched 2026-10-15 unless marked)

K1 arxiv.org/abs/2512.08296 (v1 9 Dec 2025; v3 8 Apr 2026); K2 research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/; K3 arxiv.org/html/2512.08296v3; K4 arxiv.org/html/2604.02460 (served v2); K5 /2503.01935; K6 /2406.07155; K7 /2308.10848; K8 /2410.11782; K9 arxiv.org/abs/2410.02506 (abstract only); K10 /2502.11098; K11 /2411.04468; K12 /2402.04578; K13 /2504.17950v1; K14 ifaamas.org/Proceedings/aamas2026/pdfs/PUIJ7087.pdf; K15 /2606.09738; K16 /2607.20866; K17 /2503.13657v3 (all "/" = arxiv.org/html/); K18 [secondary] anthropic.com/engineering/built-multi-agent-research-system; K19 [secondary] cognition.com/blog/dont-build-multi-agents. Cross-notes: `scenelab_stage2_map.md` §2, §10; `unity_mechanics.md` §2–3, §5, §10; `single_agent_failure_theory.md` §1.4, §1.7, §4, §6; `paper1_ai_scientist.md` §8.1; `paper2_co_scientist.md` §2, §9; `paper3_robin.md` §1.1; `prior_work_scene_generation.md` §2.1–2.3; `evaluation_methodology.md` §2.2–2.3, §6, §10.
