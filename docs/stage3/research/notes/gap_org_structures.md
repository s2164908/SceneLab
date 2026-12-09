# Gap note: organising SceneLab's agents by object, by function, or by Unity's ownership boundaries (Q2)

**Purpose.** This note fills the Q2 gap. It reads Kim et al. from the primary source, collects evidence from other organisation studies, specifies budget-matched Fn, Hi and Hy conditions plus a single-agent control, defines metrics that separate them, and proposes the smallest cell set that fits one worker. Written 2026-10-15.

**Tags.** `[verified: Kn]` means fetched today; the URL is under Kn in §8. `[secondary: …]` means taken from an existing note or a page I did not re-read. `[inference]` means my own judgment or design. **SC** is the single *construction* agent, the construction-side form of S\*/M; it is called SC so it is not confused with the S\* control or with source keys (`single_agent_failure_theory.md` §1.7, `evaluation_methodology.md` §2.2).

---

## 1. Verified summary of Kim et al., "Towards a Science of Scaling Agent Systems"

**Version drift: the notes need correcting.** The notes cite the Google blog of 28 Jan 2026, which reports 180 configurations, 4 benchmarks, +80.9% and R² 0.513 [verified: K2]. arXiv **v3 (8 Apr 2026)** reports **260 configurations** over **six benchmarks** and R² 0.373 [verified: K1, K3]. The 180 figure in v3 refers only to the cost-tracked subset in Fig. 3. Cite v3.

| Item | v3 content [verified: K3] |
|---|---|
| **Architectures** | **SAS**: "a solitary reasoning locus".<br>**Independent**: n agents with no communication; the aggregator's "synthesis_only policy concatenates sub-agent outputs without cross-validation or majority voting".<br>**Centralised**: an orchestrator talks to workers over r rounds with no peer edges, and "creates a bottleneck at the orchestrator".<br>**Decentralised**: all-to-all communication over d debate rounds.<br>**Hybrid**: "orchestrated hierarchy with limited peer communication"; the peer policy is not specified further.<br>Calls scale as O(k), O(nk), O(dnk), O(rnk) and O(rnk)+O(p) respectively. n = 1–4; r, d and p are not reported. |
| **Tasks and models** | BrowseComp-Plus, Finance-Agent, PlanCraft and WorkBench (45 configurations each); SWE-bench Verified and Terminal-Bench (40 each). Nine models from the GPT-5, Gemini 2.x and Claude Sonnet families. |
| **Budgets** | "matched for total reasoning-token budget (mean 4,800 tokens per trial)". Total iterations are matched: each MAS agent gets fewer iterations, and the SAS gets "proportionally more reasoning rounds". Tool APIs are identical; tool calls are not matched separately. |
| **Headline numbers** | **Finance-Agent**: centralised **+80.8%** (0.631 vs SAS 0.349), decentralised +74.5%, hybrid +73.1%.<br>**PlanCraft** (SAS 0.568): independent **−70.0%**, centralised −50.3%, decentralised −41.5%, hybrid −39.1%, "due to strict sequential dependencies".<br>**SWE-bench**: every MAS variant is negative (−2.1% to −14.9%). |
| **Aggregate** (SAS / Ind / Dec / Cen / Hyb) | Success: 0.466 / 0.370 / 0.477 / 0.463 / 0.452.<br>Overhead: 0 / 58 / 263 / 285 / **515%**.<br>Trace-level error amplification A_e: 1.0 / **17.2** / 7.8 / **4.4** / 5.1.<br>Successes per 1k tokens: SAS 67.7, Cen 21.5, Dec 23.9, Hyb **13.6**.<br>Hybrid has the highest coordination-failure rate (12.4%) and differs from centralised by only 1.1% (p = 0.542). |
| **What A_e means** | It "measures how much extra computational work arises from inter-agent coordination failures", from trace token analysis, with no labelling criteria; its regression effect is n.s. (p = 0.658). Separately, factual error falls 22.7% under centralised, hybrid and decentralised systems, but rises 4.6% under independent ones. |
| **Predictive model** | A linear regression on capability, tool and agent counts, the SAS baseline, coordination metrics and their interactions. Cross-validated R² is 0.373 (0.413 with a capability index). It picks the best architecture in **87%** of held-out configurations, against 20% at random.<br>**Ceiling**: when the SAS baseline exceeds ~45%, adding agents has negative returns (β = −0.236, p = 0.004). |
| **Limitations** | No "long-horizon temporal dependencies or real-world feedback loops"; not tested in embodied or multimodal settings; only six clusters; moderate R². |

**What this means for SceneLab [inference].**
1. Rephrase H12 as "17.2× trace-level amplification", and cite the factual-error figures as the evidence for central validation.
2. SceneLab (embodied, tool-heavy, real feedback) is exactly the regime Kim did not test, so treat the paper as a prior.
3. Preregister the 45% ceiling as a moderator.
4. Scene construction is partly sequential like PlanCraft, which puts a sequential functional chain at risk.
5. Kim's hybrid was the least token-efficient, so Hy needs a Unity-specific reason to win.
6. SceneLab's validator and byte gates already make every condition at least "centralised".

## 2. Evidence table: other comparisons

| Study | Compared | Budget control | What won, where, why |
|---|---|---|---|
| **Tran & Kiela** 2604.02460 [verified: K4] | Five MAS topologies vs SAS on multi-hop QA | **Yes**: one thinking budget split across agents (upper cap only) | SAS ≥ MAS from 500 to 10k tokens (at 1k: 0.418 vs Debate 0.388). MAS wins only at 100 tokens or with heavily corrupted context. Tools and vision are out of scope. |
| **MultiAgentBench/MARBLE** 2503.01935 [verified: K5] | Star, chain, tree, graph (research scenario only); 1–7 agents | No | Graph was best and tree worst (it also used the most tokens). Adding agents lowered the KPI. |
| **MacNet** 2406.07155 [verified: K6] | Chain, star, tree, mesh, layered, random DAGs | No | Random DAGs are best on average (0.652 vs chain 0.608), but the winner varies by task. Passing only artefacts keeps context linear. |
| **AgentVerse** 2308.10848 [verified: K7] | Solo vs group | No | Groups help GPT-4 on HumanEval (87.2 → 89.0) and hurt GPT-3.5 on MGSM (82.4 → 80.8). Peers' wrong feedback caused ~10% of MGSM errors. |
| **G-Designer / AgentPrune** 2410.11782, 2410.02506 [verified: K8, K9] | Learned or pruned vs fixed topologies | Tokens reported, not matched | Complete graph is the best fixed topology (86.55 vs chain 82.92). AgentPrune gets comparable results for US$5.6 vs US$43.7. |
| **TalkHier / Magentic-One** 2502.11098, 2411.04468 [verified: K10, K11] | Supervisor plus evaluators; ledger-based orchestrator | No | TalkHier: 87.21 with its evaluation team, 76.15 without. Magentic-One: a plain GroupChat orchestrator scores **−31%** on GAIA. |
| **Minecraft teams**: S-Agents 2402.04578, MineCollab 2504.17950, CraftUtopia (AAMAS 2026) [verified: K12–K14] | Chain/graph/tree; 2–5 agents; manager → foreman → worker over **spatially disjoint regions** | None | **S-Agents**: tree 7.5 min, graph 9.3 (command cycles), chain 29.0.<br>**MineCollab**: from 2 to 5 agents, success falls from up to 90% to below 30%. Communicating plans costs ≥ 15%, and agents undo each other's builds.<br>**CraftUtopia**: 100% success over 3 builds × 5 trials. |
| **HDSL** 2606.09738 [verified: K15] | One LLM call per scene-tree node | No | "All siblings come from a single call so their positions are coordinated". Bounded verification. A subtree rewrite plus three-way merge, compared with a full rewrite, used 4.1k vs 21.4k tokens, gave valid output 100% vs 50% of the time, and moved non-target objects 4.3% vs 23.8% of the time. |
| **Agentic Designer** 2607.20866 [verified: K16] | Generator, Evaluator and Refiner, with each object checked before it is committed | Tokens "comparable" but unreported | Violation rate 16.85% vs 20.00% for the generator alone; 10.04% at N_max = 2; latency 2.2–2.4× higher. |
| **MAST** 2503.13657 [verified: K17] | Failure taxonomy | — | Inter-agent codes: FM-2.1 reset (2.2%), 2.2 no clarification (6.8%), 2.3 derailment (7.4%), 2.4 withholding (0.85%), 2.5 ignored input (1.9%), 2.6 reasoning–action mismatch (13.2%). An LLM annotator agrees with humans at κ = 0.77. |

**Lessons [inference].**
1. Only Kim and Tran & Kiela match budgets. Both find SAS ≥ MAS except on decomposable tasks or with degraded context. Anthropic reports that token usage alone explains 80% of BrowseComp variance [secondary: K18]. Every hierarchical building or scene result above is uncontrolled.
2. Hierarchies win when work units are **disjoint**, as with CraftUtopia's regions, HDSL's subtrees and Finance-Agent. They lose when units share state, as in MineCollab and PlanCraft.
3. In-loop verification is the largest component effect (TalkHier, Magentic-One, Agentic Designer, Kim).
4. Failure modes:
   - **Communication bottleneck**: MineCollab; Kim's 263–515% overhead.
   - **Conflicting implicit decisions**: MineCollab; Cognition [secondary: K19].
   - **Error amplification**: Kim; AgentVerse.
   - **Command cycles**: S-Agents.

**Nature-paper precedents [secondary].**
- Co-Scientist's Supervisor chains tasks by events (`paper2_co_scientist.md` §2.3); this is the model for Hy's event table.
- Robin's orchestrator ran tools in a near-fixed order, which argues for deterministic control code (`paper3_robin.md` §1.1).
- The AI Scientist splits roles by verifier, never by object (`paper1_ai_scientist.md` §8.1).

**Unity implication [inference].** Envelopes can make static placement disjoint across owners. The robot's swept volume and the lights' shadows still cross every envelope. So by-object organisation should fail on the brief's own example, motion and shadows, rather than on static penetration.

## 3. Specifications of the conditions

**Held constant in every condition [inference; inherits `scenelab_stage2_map.md` §10.1].**
- The goal compiler.
- One SceneSpec v2 and the allowlisted JSON-pointer patcher, with per-role prefixes enforced.
- A shared non-model **pre-execution check**: AABB overlap, envelope bounds and route-corridor clearance.
- One Unity job per candidate, with hard gates computed from bytes.
- An identical critic layer (functional critic, one vision trajectory, §4 metrics), ranker and three-seed replay.
- Measurement cameras that no agent can write (`unity_mechanics.md` §10.5).
- Search turned off.
- One model, one effort setting and one output cap for every construction call.

**Only the construction organisation varies.** The prefixes below extend `scenelab_stage2_map.md` §10.2. `/physics_settings` exists only if the builder can apply it without changing the ProjectSettings hash (unverified).

### 3.1 Write map

SC writes every prefix. Prefixes are disjoint, so two agents can never write the same field.

| Prefix | Fn (by role) | Hi (by object) | Hy (Unity ownership) |
|---|---|---|---|
| `/layout`, add/remove objects, `/groups/*/envelope` | Layout | Supervisor | Composition service |
| `/presentation_camera` | Camera | Supervisor | Composition service |
| `/objects/*/transform, static` | Placement | owner G1–G3 | owner P1–P3 |
| `/objects/*/asset, material` | Layout | group owner | group owner |
| `/objects/*/collider, physics` | Physics | group owner | group owner |
| `/objects/*/shadow` | Lighting | group owner | **Lighting service** |
| `/robots/0/pose` | Placement | Robot owner | Robot owner |
| `/robots/0/route, speed, controller` | Motion | Robot owner | Robot owner |
| `/robots/0/physics` | Physics | Robot owner | Robot owner |
| `/lights` | Lighting | Lights owner | Lighting service |
| `/render` | Lighting | Supervisor | Lighting service |
| `/navigation` | Motion | Supervisor | Composition service |
| `/physics_settings` | Physics | Supervisor | Composition service |

Fn, Hi and Hy each have 6 agents, because agent count is one of Kim's predictors. G1–G3 and P1–P3 are the same zones, taken from the prompt metadata.

### 3.2 Information policy, protocol and conflict resolution

**SC.** Reads the whole spec and all evidence. It drafts, runs the pre-check, and self-revises up to the call cap. This is Kim's compensation: more rounds, same budget.

**Fn.** Every role reads everything.
- *Initial authoring:* a sequential blackboard in fixed order (Layout → Placement → Motion → Physics → Lighting → Camera). The pre-check runs after Placement and after Motion; a failure goes back to the owning role (at most 2 extra calls).
- *Repair:* a deterministic router maps each finding's pointers to the owning roles, which then run in the same order.
- *Conflicts:* a role cannot write an earlier role's prefix. It files a typed request through the router (one hop).

**Hi.** The Supervisor reads everything. Each owner reads its own subtree, its envelope, and the Supervisor's summary (other groups' bounding boxes and the robot's start and goal, but *not* its route).
- *Initial authoring:* the Supervisor plans the inventory, envelopes and globals. Owners work **in parallel** from one snapshot, their patches are union-merged, and the Supervisor reviews the merge with at most one revision request. This is Kim-centralised with r = 2.
- *Repair:* the Supervisor routes findings to owners. There are no peer messages.
- *Conflicts:* the Supervisor arbitrates by changing envelopes, and the validator rejects any out-of-envelope placement.

**Hy.** Each owner reads its own subtree plus a read-only neighbourhood: objects within 1.5 m of the corridor or of its envelope, and all light poses. Services read everything.
- *Initial authoring:* Composition plans, owners work in parallel, and their patches are merged. Then **event-driven invalidation** runs: non-model code diffs the spec and emits events (table below). Each notified service replies `ack` or sends a patch, and may send one typed request to an owner (at most 2 event calls).
- *Repair:* the router sends each finding to the owning owner or service, and the same event cascade follows.
- *Conflicts:* services publish constraints (corridor, light requirements) that owners must satisfy. Composition breaks ties.

**Event table.** Hy acts on these events; every condition logs them for M2.

| Diff | Event | Notified in Hy | Forced checks (all conditions) |
|---|---|---|---|
| Object AABB change | PLACEMENT_CHANGED | Composition, Lighting, Robot owner (if in corridor) | Pre-check, then route, swept volume and shadow-on-route at all capture times; the parent's critique is not reused |
| Static flag or layer | STATIC_CHANGED | Composition, Lighting | NavMesh path status; shadow metrics |
| Robot route, speed or pose | MOTION_CHANGED | Lighting; owners of objects in the new corridor | Swept-volume pre-check; contact and shadow metrics |
| Collider or physics role | PHYSICS_CHANGED | Robot owner if the object is in the corridor | Contact gates |
| Light or render | LIGHT_CHANGED | none (lighting is a sink) | Luminance and shadow metrics |

The builder rebuilds the whole scene every time, so what goes stale is each agent's *assumptions* and any reused critique [inference].

### 3.3 Calls and budget matching

| | Call cap (root / child) | Expected calls (root / child) | Calls per run (construction + shared) | Wall time, warm [inference] |
|---|---|---|---|---|
| SC | 8 / 4 | 2–3 / 1–2 | ~12 + 12 | ≈ 32 min |
| Fn | 8 / 4 | 6–7 / 2–3 | ~27 + 12 | ≈ 39 min |
| Hi | 8 / 4 | 7 (1 + 5 + 1) / 3 | ~32 + 12 | ≈ 37 min |
| Hy | 8 / 4 | 6–8 / 3 | ~32 + 12 | ≈ 39 min |

**Primary rule: equal caps in every cell.**
- 8 candidate executions (2 roots plus ≤ 6 children) and 3 replays.
- 60 min of wall time, 45 worker-minutes, US$10.
- The call caps in the table above.
- ≤ **500k input / 80k output construction tokens** per run, reset after burn-in.

**Also report** observed usage, Pareto plots, Kim's overhead (O%) and successes per 1k tokens. On the construction side, Stage 2's D configuration is already SC.

**Wall-time model** (`evaluation_methodology.md` §10.2): 11 jobs × 85 s, plus about 12 shared calls × 50 s, plus each construction call × **30 s**. The 30 s figure is assumed and must be measured.

## 4. Metrics

Every prompt instance ships a **reference partition** that assigns each object to G1–G3, the robot or the lights. All four conditions are scored on the same object pairs.

| ID | Metric | Definition (non-model code, from bytes) |
|---|---|---|
| **M1** | **Cross-group conflict rate** (primary) | Fraction of candidates with ≥ 1 cross-group conflict, plus counts, split into **static** and **dynamic**. A conflict is any of:<br>(a) penetration > 0.01 m at t = 0 (`Physics.ComputePenetration`);<br>(b) robot–prop contact along the trajectory;<br>(c) a blocked route: path incomplete, or longer than 1.25× the empty-room path;<br>(d) a shadow-consistency failure (`evaluation_methodology.md` §6) whose `Physics.Linecast` occluder belongs to another group.<br>APIs: [secondary: `unity_mechanics.md` §3, §5, §8]. Attribution is [inference] and needs an inspector extension. |
| **M2** | **Invalidation-miss rate** | Among children whose patch touched an event-bearing prefix, the fraction that fail a gate the parent passed in a *different* reference domain (geometry, route, contact, lighting, framing). For Hy, split by whether the agent was notified or not. |
| **M3** | **Cost per H-valid scene** | Tokens, wall time and worker-minutes per distinct H-valid candidate; tokens and jobs to the first H-valid candidate; O% relative to SC; successes per 1k tokens. |
| **M4** | **MAST codes** | FM-2.1 to 2.6, plus FM-1.2, 1.3, 1.5, 3.2 and 3.3. Automatic proxies: out-of-prefix patch → FM-1.2; repeated patch → FM-1.3; hypothesis/pointer mismatch → FM-2.6; ignored event followed by a regression → FM-2.5. Also use an LLM annotator, with 20% human double-coding and κ reported. |
| **M5** | **Scaling** | Slopes of M1–M3 and of the H-valid rate across N ∈ {5, 15, 30} within each base prompt; the organisation × N interaction; per-call input tokens as N grows. |
| — | Primary outcome (inherited) | H-valid run rate: at least one candidate passes H on all three replay seeds. |

## 5. Proposed cells, hypotheses, runs and hours

**Prompts.** Use F1 (an indoor room with a wheeled robot): **3 base prompts × N ∈ {5, 15, 30}**, giving 9 instances paired by density, with 1 seed each, frozen before outcomes.

| Cells | Runs | Worker-hours (≈ 37.5 min per run) |
|---|---|---|
| Burn-in (declared, not reported): Fn, Hi and Hy at N = 15 and 30, plus a 30-object timing probe | 6 | ≈ 4 |
| **Core: Q2-SC, Q2-Fn, Q2-Hi, Q2-Hy × 9 instances** | **36** | **≈ 22.5** |
| 20% contingency | — | ≈ 5.5 |
| **Total** | **42** | **≈ 32 h** (about 1.6 attended weeks, or under one week with an overnight scheduler) |
| Stretch: Q2-Hy−inv (Hy with events off) | +9 | +5.6 |
| Fallback: 2 base prompts | 24 | ≈ 21 incl. burn-in |

API spend stays under US$20. The orchestrator is driven by an ownership map (ownership YAML, router, event table) and needs about **6–8 engineer-days** [inference], done before the preregistration freeze. Cut the stretch cell first, then the third base prompt; never cut SC or N = 30.

**Hypotheses** (descriptive: 9 paired blocks, sign counts, block-bootstrap intervals). These replace H12, which cannot be tested as worded because every condition already shares a validated spec.

| ID | Prediction | Null |
|---|---|---|
| **Q2-H1** (primary) | *Dynamic* M1: Hi > Fn and Hi > Hy at N = 15 and 30. *Static* M1: Hi ≈ Hy ≤ Fn, because envelopes block static overlap. | No difference in M1 at any N; the organisation × N interaction is zero. |
| Q2-H2 | M2: Hy < Fn and Hy < Hi; Hy−inv ≈ Hi. | M2 is equal across conditions. |
| Q2-H3 | Tokens per H-valid scene rise fastest with N under Fn and SC, and slowest under Hi. | The slopes are equal. |
| Q2-H4 (negative, from Kim) | At N = 5, SC is at least as good as every decomposition on H-valid rate and on H-valid per 1k tokens. No decomposition beats SC in any stratum where SC exceeds 45%. | Some decomposition beats SC at N = 5. |
| Q2-H5 (exploratory) | Hy has the highest H-valid rate at N = 30. | Hy ≤ max(Fn, Hi). |

**What each result pattern would mean for the paper.**

| Pattern | Reading |
|---|---|
| A: Hi has far more dynamic conflicts than the others, static conflicts are similar, and Hy has the lowest M2 and is best at N = 30 | Headline: **organise along Unity's ownership boundaries**. Organising by object fails on what crosses objects (motion, light). This is also the Q4 worked example. |
| B: no differences | The typed spec and the gates contain amplification (Kim's centralised case), so organisation is a cost choice. |
| C: SC is at least as good as the rest at every N | Construction does not need multiple agents, so the MAS case rests on critics and selection (Tran & Kiela). |
| D: Hi is cheapest at N = 30 but has the most conflicts | A trade-off: report the Pareto front, and use services only for lighting and navigation. |
| E: Hy is the most expensive with no gain | Replicates Kim's hybrid inefficiency; recommend Fn. |
| F: Hy−inv ≈ Hy | Remove the events from the design. |

## 6. Risks [inference]

1. **Designer bias toward Hy.** Mitigate with equal burn-in budgets, a second prompt reviewer and frozen hashes.
2. **Job timeouts.** 30-object jobs may exceed 165 s; timing has been measured only on the pipe, so probe first.
3. **Rare conflicts at N = 5.** Use cluttered corridors and lights over the route.
4. **Wall-cap asymmetry.** Fn's sequential calls hurt it more; report the cap-bound rate.
5. **Call latency.** At the observed 41–71 s per call, Fn and Hy exceed 45 min; if so, cut to 4 children in every cell.
6. **Information confound.** Hi owners see less by design; log per-role prompt tokens.
7. **Transfer from Kim.** Kim's tasks and models differ, so treat the results as a prior.
8. **DEC-9 leakage.** Extend the leakage audit to every new role.

## 7. Open questions

1. Does SceneSpec v2 support typed add/remove-object operations?
2. Can scene-level physics settings be applied without changing the template hash? If not, drop `/physics_settings`.
3. Should the shared pre-check be part of the validator? It helps SC too. Proposed: yes.
4. Does occluder attribution fit in the job budget alongside the shadow on/off capture?
5. Is the Q2 block added to tier 2, or does it replace D−V or F−V to stay within about 150 worker-hours?
6. Should a pure-independent Hi (Kim's independent arm) be added? It is not proposed, because the gates act after the fact.

## 8. Sources (fetched 2026-10-15 unless marked)

- K1 https://arxiv.org/abs/2512.08296 (v1 9 Dec 2025; v3 8 Apr 2026)
- K2 https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/
- K3 https://arxiv.org/html/2512.08296v3
- K4 https://arxiv.org/html/2604.02460 (served v2)
- K5 https://arxiv.org/html/2503.01935
- K6 https://arxiv.org/html/2406.07155
- K7 https://arxiv.org/html/2308.10848
- K8 https://arxiv.org/html/2410.11782
- K9 https://arxiv.org/abs/2410.02506 (abstract only)
- K10 https://arxiv.org/html/2502.11098
- K11 https://arxiv.org/html/2411.04468
- K12 https://arxiv.org/html/2402.04578
- K13 https://arxiv.org/html/2504.17950v1
- K14 https://ifaamas.org/Proceedings/aamas2026/pdfs/PUIJ7087.pdf
- K15 https://arxiv.org/html/2606.09738
- K16 https://arxiv.org/html/2607.20866
- K17 https://arxiv.org/html/2503.13657v3
- K18 [secondary] https://www.anthropic.com/engineering/built-multi-agent-research-system
- K19 [secondary] https://cognition.com/blog/dont-build-multi-agents
- Notes: `scenelab_stage2_map.md` §2, §10; `unity_mechanics.md` §2–3, §5, §10; `single_agent_failure_theory.md` §1.4, §1.7, §4, §6; `paper1_ai_scientist.md` §8.1; `paper2_co_scientist.md` §2, §9; `paper3_robin.md` §1.1; `prior_work_scene_generation.md` §2.1–2.3; `evaluation_methodology.md` §2.2–2.3, §6, §10.
