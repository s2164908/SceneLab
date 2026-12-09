# S3-B38 Related-work check: memo, verdicts and novelty sentences

## In plain terms

Before the Stage 3 build commits, the plan asks one question of the literature: has anyone already shown what our paper sets out to show? The paper claims two things are new: measuring how much a scene's validity depends on watching it while robots and objects move (motion-time evidence), and testing several agents against one agent that gets the same tools, evidence, workflow and budget. This memo checks the works the plan names (Cutscene Agent, SceneWeaver, Scenethesis, and the driving-scenario generators ChatScene and LCTGen) and the work published since the plan's sources, on primary sources. The answer is that nobody has tested either claim as the plan defines it, but several systems now check scenes over time or run a physics simulator inside the generation loop, so the paper must keep its claim narrow: a measured evidence ladder and a context-separation control, never "first to verify over time". The memo also resolves every citation the plan could not source, proposes the two novelty sentences the paper needs (one per outcome of the shadow decision), and lists the exact edits the plan files would need. Nothing in files 01 to 09 has been changed.

## In this file

- [Status, method and markers](#status-method-and-markers)
- [1. Verdict at a glance](#1-verdict-at-a-glance)
- [2. The works the plan names](#2-the-works-the-plan-names)
- [3. Work since the plan's sources](#3-work-since-the-plans-sources)
- [4. Resolution of 09 section 10](#4-resolution-of-09-section-10)
- [5. Novelty sentences for both shadow outcomes](#5-novelty-sentences-for-both-shadow-outcomes)
- [6. Proposed edits to the plan files](#6-proposed-edits-to-the-plan-files)
- [7. Decisions and open items](#7-decisions-and-open-items)

## Status, method and markers

**Backlog item S3-B38** ([07 §3.3](07_work_plan_timeline_and_risks.md)), gate G1a, Fri 6 Nov 2026. Drafted on 15 Oct 2026 by the Stage 3 paper lane (WS-H), an AI agent (Claude), under DEC-31; this is agent work in the sense of FB12, and **the operator (OP) approves or narrows it at G1a**. The plan's acceptance test is "memo closes the check; novelty sentences approved".

**Method.** Web search, then primary sources: arXiv abstract pages and HTML full texts, two PDFs converted to text (LCTGen, CraftUtopia), proceedings and publisher pages, the arXiv API (metadata for 73 identifiers), Crossref (DOIs of the statistics references and the Nature papers), GitHub (repositories and the Unity Graphics repository) and HTTP checks of asset and tool URLs. HTML full texts were read through a fetch tool that answers questions about a page, so section and table numbers are as that reading reported them; the three readings that decide a verdict are listed for an operator spot-check in [§7](#7-decisions-and-open-items). DBLP was tried for venues and refused the queries (rate limit), so venues come from arXiv comments, proceedings pages or Crossref. Every claim carries one marker; nothing is cited that was not found.

| Marker | Meaning |
|---|---|
| **[P]** | Primary source read: the paper (HTML, PDF or abstract page), the proceedings or publisher page, or the official repository; the part read is named |
| **[M]** | Metadata only: title, authors, dates, comments, journal reference or DOI from the arXiv API, Crossref or the listing page; the content beyond the abstract was not read |
| **[S]** | Secondary: a search-engine summary or a third-party page |
| **[U]** | Not verified |

**The two hypotheses checked** ([01](01_research_framing.md#hypotheses-nulls-and-preregistered-readings)). **(a) H-E, motion-time evidence:** for hazard-dense robot prompts, validity checked on a 30 s PlayMode episode (MA) differs from validity checked on plan-time evidence (MA-static: static checks plus a 2 s settle pre-roll, [04](04_single_agent_failure_modes_and_ablations.md), terms table). **(b) H-O, context separation:** separate agent contexts (MA) against one context forced through the same workflow with identical tools, evidence and caps (S\*-struct), matched on executions, worker-seconds and wall clock.

## 1. Verdict at a glance

**Bottom line.**

1. **No work found tests H-E.** No system compares plan-time (or settled) evidence with time-resolved motion evidence for the validity of a generated scene, and none uses a moving robot or avatar as the in-loop validity probe. Time-resolved checking itself is not new: Cutscene Agent scrubs a cutscene's timeline for collisions and repairs them, ChatScene keeps driving scenarios whose simulated rollouts end in collisions, and GenSim executes an oracle demonstration to accept a generated task. None of them measures what that evidence adds.
2. **No work found tests H-O for scene or engine construction.** Every single-agent arm in this literature is a weaker arm (no critic, one shot, fewer tools or a different system), and none is matched on budget. The budget-matched comparisons remain outside scene construction (Tran & Kiela 2026 on multi-hop reasoning; Kim et al. 2025 on agentic benchmarks without engine feedback).
3. **A new group of systems runs a physics simulator inside the generation loop** to check that a static scene settles (SAGE, PhyScensis, SceneSmith; all 2026). The plan's MA-static already includes a 2 s settle pre-roll, so it stands for this practice and C1 measures the step from a settled scene to a moving one. The paper must cite these three and must not claim simulation-in-the-loop generation.
4. **The RK15 trigger fires in its literal form.** ChatScene measures scenario criticality over time in simulation and feeds it back into its parameter sampling. The consequence the plan pre-wrote applies: the novelty sentence keeps only the evidence ladder and the context-separation control. That is already the plan's narrowed form, so the change is to wording, not to the claims.

| Work | What it does (short) | Tests H-E? | Tests H-O? | How the paper positions against it |
|---|---|---|---|---|
| **Cutscene Agent** (2026) | Unreal director agent with specialist subagents; a validation subagent scrubs the timeline for collisions and dispatches fixes | No: time-resolved check, never ablated | No: no single-agent arm, no ablations | Strongest "verify over time" precedent; we measure what such evidence adds |
| **SceneWeaver** (2025) | One reflective planner calling scene tools; physics-based optimisation resolves collisions and bounds; Isaac Sim settle test for evaluation | No: settle is an evaluation metric only | No: component ablations, no budget match | Cited as in-loop physical resolution plus settle-based evaluation |
| **Scenethesis** (2025; ICLR 2026) | LLM layout, image guidance, SDF optimisation, GPT-4o judge triggers re-planning | No: static SDF constraints; post-simulation instability for evaluation only | No: ablates physics terms only | Static (plan-time) verification with a VLM judge |
| **ChatScene** (2024) | One LLM writes Scenic code for CARLA; simulated collisions narrow the parameter sampling | No: criticality for an ego policy, not scene validity; no evidence ablation | No: one agent | Driving-scenario precedent for simulation feedback over time (RK15) |
| **LCTGen** (2023) | LLM interpreter plus learned traffic generator; collision rate as an evaluation metric | No | No | Cited only if space allows; not a verifier |
| **SAGE** (2026) | One agent with MCP tools; physics critic re-simulates each edit in Isaac Sim | Partly: critic ablation shows a settle critic helps static stability; not motion | No | Simulation-in-the-loop for a settled scene: the MA-static rung |
| **SceneSmith** (2026; ICML 2026) | Designer, critic and orchestrator VLM agents per stage; physics tools; Drake settle | No: settle and robot policy evaluation after generation | No: "NoCritic" arm not matched (about 70% cheaper) and not significantly worse | Closest multi-agent scene builder; its ablation is not a budget-matched control |
| **PhyScensis** (2026; ICLR 2026) | LLM agent proposes predicates; a physics-engine solver realises them and feeds back | No: static stability | No | Simulation-in-the-loop for static physical relations |
| **GenSim** (2023; ICLR 2024) | LLM-generated robot tasks accepted after an oracle demonstration succeeds in simulation | No: task feasibility, not scene validity; not ablated against static checks | No | Execution-based acceptance of generated tasks |
| **AutoUE** (2026; ACL 2026 Findings) | Multi-agent Unreal game generation with runtime playtest commands | No: playtests feed evaluation only | No: component ablations, no single-agent arm | Engine-native multi-agent precedent |
| Dual-agent Unity PCG (2025) | Actor and critic agents set procedural-tool parameters in Unity | No: static critic | Partly: single-agent arms, tokens reported but not matched | Unity actor–critic precedent |
| Agentic Designer (2026; TPAMI) | Generator, evaluator, refiner agents per object | No | Partly: "Generator Only" arm, not matched | Study 2 precedent (unchanged) |
| HDSL (2026) | Hierarchical scene DSL, one call per node, subtree rewrite | No | Partly: full-rewrite arm, tokens reported not matched | Study 2 precedent (unchanged) |

## 2. The works the plan names

### 2.1 Cutscene Agent (2026)

**Citation [M].** Lanshan He, Haozhou Pang, Qi Gan, et al. (15 authors). "Cutscene Agent: An LLM Agent Framework for Automated 3D Cutscene Generation". arXiv 2604.25318, v1 28 Apr 2026; no venue stated (comments: 27 pages excluding appendix). https://arxiv.org/abs/2604.25318

**What it does [P: HTML v1, §3.2–§3.3, §4.4].** A director agent coordinates animation, cinematography and sound subagents in Unreal Engine through an embedded Model Context Protocol (MCP) server, with a screenshot-based visual feedback loop. Two validation steps matter here:

- **Collisions (§3.3.2):** a validation subagent steps through the whole performance timeline, runs engine collision tests at sampled keyframes (character capsules, skeletal-mesh bounds, static geometry) and dispatches repositioning or animation fixes. This is a **time-resolved check with in-loop repair**. Whether the check re-runs after a fix, and how many repair rounds are allowed, is not stated.
- **Timing synchronisation (§3.3.3):** a scan of the finished sequence record (audio–lip alignment, missing facial segments, animation gaps). This is a check of the final state, not a check during motion.

Evaluation (§4.4) compares eight models (Claude Opus 4.6 and Sonnet 4.6, GPT-5.4, Qwen 3.5 Plus, Kimi K2.5, GLM-5, MiniMax M2.5, Qwen 2.5-72B) on CutsceneBench with Gemini 3.1 Pro as the judge. **There are no ablations**: no single agent against the director and subagents, no run without validation or without visual feedback, no budget matching, and no reported effect of the validation steps.

**Verdict.** Does not test H-E (the time-resolved check is never compared with anything) or H-O. It is the strongest precedent for checking collisions over time inside an engine loop, so "first to verify over time" stays banned.

**Positioning.** "Cutscene Agent's validation subagent scrubs a cutscene's timeline for collisions in Unreal and dispatches fixes, but its effect is not measured." The plan's wording ("collision and timing-sync validation subagents") is accurate but undersells the collision check, which is time-resolved; the edits in [§6](#6-proposed-edits-to-the-plan-files) say so.

### 2.2 SceneWeaver (2025)

**Citation [M].** Yandan Yang, Baoxiong Jia, Shujie Zhang, Siyuan Huang. "SceneWeaver: All-in-One 3D Scene Synthesis with an Extensible and Self-Reflective Agent". NeurIPS 2025 (arXiv comments). arXiv 2509.20414, v2 26 Oct 2025. https://arxiv.org/abs/2509.20414

**What it does [P: HTML v2, §3.2, §4, Tables 4–5, App. B.3, B.6, Table A5].** One planner (reason–act–reflect, memory length 1) picks a tool per step from scene initialisers, implementers and refiners. The executor, on Infinigen and Blender, runs a fixed number of physics-based optimisation steps to resolve collisions and boundary violations (§3.2); whether these steps simulate dynamics or only optimise geometry is not stated. Stability is an **evaluation metric**: scenes exported to Isaac Sim, objects counted as unstable if they move more than 0.1 m (or 0.01 m) in 3 s (App. B.6, Table A5: 1.0% and 10.37%). A Unitree G1 teleoperation demonstration is qualitative only (Fig. A2). Ablations: without reflection, without physical optimisation, single-shot multi-step planning, and tool subsets. No single- vs multi-agent comparison; no budget matching (the 10-iteration cap is a maximum, not a matched budget).

**Verdict.** Does not test H-E (the settle test is evaluation, and nothing moves) or H-O. The plan's wording (in-loop physics-based collision and boundary resolution; Isaac Sim settle test as an evaluation metric) is **correct and already aligned** across [01](01_research_framing.md), [02 §8.2](02_inspirations_nature_papers.md#82-cited-not-claimed), [08 §10](08_paper_plan.md#10-related-work-positioning-paragraph-sketch) and [09 §3.1](09_references.md#31-layout-and-scene-generators). One sentence in [02 §8.1](02_inspirations_nature_papers.md#81-comparison-table) ("check scene validity over time") overstates it, because the settle shift is measured after generation; [§6](#6-proposed-edits-to-the-plan-files) proposes the fix.

### 2.3 Scenethesis (2025)

**Citation [M, P: ICLR virtual site].** Lu Ling, Chen-Hsuan Lin, Tsung-Yi Lin, Yifan Ding, Yu Zeng, Yichen Sheng, Yunhao Ge, Ming-Yu Liu, Aniket Bera, Zhaoshuo Li. "Scenethesis: A Language and Vision Agentic Framework for 3D Scene Generation". arXiv 2505.02836, v1 5 May 2025; **ICLR 2026 poster** (https://iclr.cc/virtual/2026/poster/10009362, which lists the last author as Max Li). https://arxiv.org/abs/2505.02836

**What it does [P: HTML v1, §3.3–§3.4, Algorithm 1, §4.1, §4.4 Table 3].** An LLM drafts a coarse layout, a vision module generates a guidance image and extracts relations, an optimiser enforces pose alignment and physical plausibility with signed-distance-field losses for collision and stability (static constraints, not a time-stepped simulation), and a GPT-4o judge scores category accuracy, orientation and spatial coherence against the guidance image and sends the scene back to planning below a threshold (threshold and outer-loop limit not given). Instability is evaluated after a physics simulation (Warp, following Atlas3D), an evaluation metric only. The only ablation adds the physics terms cumulatively (collision 22.7% to 0.8%, instability 87.3% to 3.2%); the judge and the vision refinement are not ablated. No robots, motion or single- vs multi-agent comparison.

**Verdict.** Does not test H-E or H-O. The plan's classification (static, plan-time verification with a VLM judge) is correct. Two corrections: the venue is ICLR 2026 (09 gives none), and its evaluation instability is measured after simulation, which deserves the same "P" in the [02 §8.1](02_inspirations_nature_papers.md#81-comparison-table) "Over time" column that SceneWeaver's settle test gets.

### 2.4 Temporal driving-scenario generation: ChatScene and LCTGen

**ChatScene [M, P: HTML v1, §3.2–§3.3, §4.2–§4.3].** Jiawei Zhang, Chejian Xu, Bo Li. "ChatScene: Knowledge-Enabled Safety-Critical Scenario Generation for Autonomous Vehicles". CVPR 2024, pp. 15459–15469. arXiv 2405.14062. https://arxiv.org/abs/2405.14062 ; https://openaccess.thecvf.com/content/CVPR2024/html/Zhang_ChatScene_Knowledge-Enabled_Safety-Critical_Scenario_Generation_for_Autonomous_Vehicles_CVPR_2024_paper.html (page numbers from the search summary of the CVF page [S]). One LLM writes a safety-critical scenario description, splits it into behaviour, geometry and spawn sub-descriptions, retrieves matching Scenic snippets and assembles a Scenic program that runs in CARLA. Simulation outcomes are fed back, but only to **parameter sampling**: ranges are narrowed around parameters that produced collisions (§3.3, step v), and a surrogate ego policy selects the most adversarial scenes (§4.2). Nothing is fed back to the LLM, no automated check confirms that the requested behaviours happened (snippets are reviewed by hand for compatibility, §3.2), and there is one agent.

**LCTGen [M, P: PDF v1 via text extraction, §4, experiments; PMLR page].** Shuhan Tan, Boris Ivanovic, Xinshuo Weng, Marco Pavone, Philipp Krähenbühl. "Language Conditioned Traffic Generation". CoRL 2023, PMLR 229:2714–2752. arXiv 2307.07947. https://arxiv.org/abs/2307.07947 ; https://proceedings.mlr.press/v229/tan23a.html . GPT-4 turns a description into a structured representation; a map is retrieved from the Waymo Open Dataset; a transformer generator outputs every agent's initial state and motion over 50 steps. Realism is measured by MMD over positions, headings, speeds and sizes, mADE and mFDE, and the scenario collision rate (SCR) as **evaluation metrics**; text fidelity by a human study. There is no simulator loop and no feedback.

**Verdict.** Neither tests H-E or H-O. ChatScene does measure scenario criticality over time in a simulator and uses it, which fires RK15 literally; its target, though, is a scenario that makes a driving policy fail, not a scene that satisfies its own prompt and stays valid. A wider driving literature on closed-loop adversarial scenario generation with LLMs exists (for example LLM-attacker, arXiv 2501.15850, and the LLM4ADSTest survey list); only search summaries were read **[S]**, so the paper should not characterise it beyond one clause.

**Positioning.** "Driving-scenario generators run generated scenarios in simulation and keep those that end in collisions (ChatScene) or score generated trajectories by collision rate (LCTGen); their goal is a hard test for a driving policy, not a scene that stays valid while it runs." Cite ChatScene; cite LCTGen only if space allows.

## 3. Work since the plan's sources

Searches covered LLM scene generation with physics or simulation in the loop, robot and navigation scene generation, dynamic and 4D scene generation, engine-native agents in Unity and Unreal, budget-matched single- vs multi-agent studies, and closed-loop driving-scenario generation (queries in the lane's progress notes). Works found relevant were read as below; works that turned out unrelated are listed at the end of the section.

### 3.1 Motion-time or simulation evidence for scene validity (hypothesis a)

- **SAGE [M, P: HTML v2, §3.1, §3.1.2, §4.1.1, Tables 2–3].** Hongchi Xia, Xuan Li, Zhaoshuo Li, Qianli Ma, Jiashu Xu, Ming-Yu Liu, Yin Cui, Tsung-Yi Lin, Wei-Chiu Ma, Shenlong Wang, Shuran Song, Fangyin Wei. "SAGE: Scalable Agentic 3D Scene Generation for Embodied AI". arXiv 2602.10116, v2 20 Feb 2026; no venue stated. https://arxiv.org/abs/2602.10116 . **One agent** (gpt-oss-120b) calls generators and critics through MCP servers. Its physics critic loads the scene into Isaac Sim after every addition, move or removal and rejects placements that become unstable (more than 0.2 m or 8° after 120 steps) or collide. Robots appear only downstream (cuRobo, M2T2 and RRT demonstrations; Isaac Lab rollouts). Its critic ablation (Table 3) is the nearest thing to an evidence ablation in this literature: collisions 7.8% with no critic, 3.7% with the visual critic, 1.9% with the physics critic, 0.8% with both; stability 80.3%, 84.1%, 99.6% and 100%. It is an ablation of evidence for a **settled static scene**, not of motion-time evidence, and is not budget-matched. **Verdict:** does not test H-E or H-O; it is the clearest example of the settle rung that MA-static represents.
- **PhyScensis [M, P: abstract page].** Yian Wang, Han Yang, Minghao Guo, Xiaowen Qiu, Tsun-Hsuan Wang, Wojciech Matusik, Joshua B. Tenenbaum, Chuang Gan. "PhyScensis: Physics-Augmented LLM Agents for Complex Physical Scene Arrangement". ICLR 2026 (arXiv comments). arXiv 2602.14968, v1 16 Feb 2026. https://arxiv.org/abs/2602.14968 . An LLM agent proposes assets with spatial and physical predicates; a solver with a physics engine realises them and its feedback refines the configuration; target relations are contact, support, balance and containment. Whether anything moves over time beyond settling was not visible in the abstract **[U]**. **Verdict:** simulation in the loop for static physical relations; does not test H-E or H-O.
- **SceneSmith [M, P: HTML v2, §3.2, §3.4–§3.5, §4.1–§4.3, Tables 1–2, App. A.2].** Nicholas Pfaff, Thomas Cohn, Sergey Zakharov, Rick Cory, Russ Tedrake. "SceneSmith: Agentic Generation of Simulation-Ready Indoor Scenes". ICML 2026 Spotlight (arXiv comments). arXiv 2602.09153, v2 30 May 2026. https://arxiv.org/abs/2602.09153 . Each stage (layout, furniture, small objects) runs designer, critic and orchestrator VLM agents (all GPT-5.2) with agent-specific session memory; agents call collision, reachability and physics-check tools; penetrations are projected out and Drake simulates gravity settling afterwards; stability, collision and navigability are evaluation metrics; a robot policy is evaluated on 100 generated scenes after generation (four pick-and-place tasks). **Verdict:** does not test H-E (no motion-time validity; robots evaluated after generation). On H-O see §3.2.
- **GenSim [M, P: HTML v2, §2.2, §3.1, App. D.5–D.6].** Lirui Wang, Yiyang Ling, Zhecheng Yuan, Mohit Shridhar, Chen Bao, Yuzhe Qin, Bailin Wang, Huazhe Xu, Xiaolong Wang. "GenSim: Generating Robotic Simulation Tasks via Large Language Models". ICLR 2024 (arXiv journal reference). arXiv 2310.01361. https://arxiv.org/abs/2310.01361 . Generated tasks pass syntax and runtime checks, then a scripted oracle demonstration must complete every subgoal in simulation, an LLM critic votes, and a person glances at the video. **Verdict:** execution over time validates task feasibility, not scene validity, and is not compared with static evidence. GenSim2 (Hua et al., CoRL 2024, arXiv 2410.03645 [M]) uses planning and RL solvers to generate demonstrations; its verification pipeline was not read **[U]**.
- **AutoUE [M, P: HTML v2, §3.7, §4.1.2, §4.4–§4.5, Tables 2–4].** Lei Yin, Wentao Cheng, Zhida Qin, Tianyu Huang, Yidong Li, Gangyi Ding. "AutoUE: Automated Generation of 3D Games in Unreal Engine via Multi-Agent Systems". ACL 2026 Findings (arXiv comments). arXiv 2603.07106, v2 8 Apr 2026. https://arxiv.org/abs/2603.07106 . Multi-agent Unreal pipeline (asset retrieval, PCG scene generation, gameplay code, playtesting) on Qwen-Plus. The playtest agent issues move-to-object and interaction commands at runtime and records screenshots and logs **for evaluation**; failures are not fed back. Ablations remove patterns, parameters, dependencies, templates or constraints; there is no single-agent arm and no cost report. **Verdict:** does not test H-E or H-O.
- **Unity and Unreal evaluation harnesses [M, P: abstract pages].** Mage (Hugh Xuechen Liu, Kıvanç Tatar, arXiv 2605.07342, May 2026) scores LLM-generated Unity scenes on compile, runtime, structure and mechanism axes; CraftBench-UE (Shutong Wu, Kevin Calderone, Andy Tsen, arXiv 2609.23142, Sep 2026) rebuilds coding agents' Unreal submissions and runs deterministic build, asset and runtime tests. Both evaluate single models after generation; neither compares agent organisations. Mage shares authors with the plan's Unity compiler census.

**Conclusion for (a).** Motion-time evidence for the validity of a generated scene, compared against plan-time or settled evidence, was not found. The literature has moved towards **settle-in-the-loop** checking (SAGE, PhyScensis, SceneSmith), which is exactly what MA-static already does with its 2 s pre-roll. This supports framing MA-static as prior-practice verification and makes the citation of these three works necessary.

### 3.2 Budget-matched single-agent baseline against a multi-agent scene builder (hypothesis b)

| Work | Single-agent arm | Matched on budget? | Result |
|---|---|---|---|
| SceneSmith [P: §4.1–§4.2, Table 1] | "NoCritic": designer's initial design only, no critic iteration | No: about 70% cheaper and about 24% fewer objects | Win rates of 51.8% (realism) and 47.5% (faithfulness) against full SceneSmith, not significant |
| Agentic Designer [P: §V-D1 Table V, §V-F Table X] | "Generator Only" (one pass); a one-shot generator for latency | No: tokens said to be comparable, not reported | Violation rate 20.00% vs 16.85% (living room), 21.14% vs 7.14% (bedroom); latency 2.2–2.4× |
| Dual-agent Unity PCG [P: HTML v2, §3.1, §4.1, Tables 2–3] | Actor with documentation and examples; actor without documentation | No: tokens reported, not controlled | 80% vs 60% success over 10 trials (Experiment I); fewer tokens for the actor–critic pair in Experiment II |
| HDSL [P: Tables 2–3] | Full-scene rewrite (editing); flat generation | No | 4.1k vs 21.4k tokens, valid output 100% vs 50% over 8 edits |
| SAGE [P: Table 3] | One agent throughout; critics ablated | n/a | Not a single- vs multi-agent comparison |
| CraftUtopia [P: PDF, Results] | None with the same tools; compared with MINDcraft, and with 1, 3 and 6 workers | No | 100% success over 3 builds × 5 trials |
| `wemyssstephen/multi-agent-unity` (GitHub, MSc project) [P: README] | Single agent with the same model, prompt and tools in a live Unity Editor; hidden PlayMode tests | Not stated | No results published; not peer-reviewed |

The dual-agent Unity entry is Lim Chien Her, Ming Yan, Yunshu Bai, Ruihao Li, Hao Zhang, "Zero-shot 3D Map Generation with LLM Agents: A Dual-Agent Architecture for Procedural Content Generation", arXiv 2512.10501, v2 12 Dec 2025, no venue [M]; it runs Claude 4.5 Sonnet through a Unity Editor assistant on the TileWorldCreator plugin, and its critic is a static verifier. Its reported 12.7% average token reduction could not be reproduced from its own Table 3 (summing the four tasks gives about 15.8%).

Outside scene construction, one new budget-matched study was found: arXiv 2609.04217, "At Equal Inference Cost, Multi-Agent Structure Does Not Beat a Single Frozen Agent" (David Dylan et al., cs.MA) [M], which fixes the number of LLM calls on ALFWorld and WebShop and finds a planner–executor–critic team no better than one agent (0.769 vs 0.754 on ALFWorld, p = 0.80, from the abstract). **Its metadata is inconsistent**: the arXiv API and listing give a submission date of 25 Jun 2026 for an identifier numbered for September 2026. It is therefore **not relied on** and should not be cited unless that is explained. Choi et al. (2025) is confirmed in [§4](#4-resolution-of-09-section-10).

**Conclusion for (b).** No multi-agent scene or engine builder has been compared with a single agent given the same tools, evidence and workflow at a matched budget. The plan's sentence "No surveyed scene-generation ablation is matched this way" stands, now with SceneSmith, Agentic Designer, the dual-agent Unity system and HDSL checked. SceneSmith's non-significant "NoCritic" result is worth one clause in the paper: it is the strongest published hint that a scene builder's extra agents may not pay off, and it is not budget-matched.

### 3.3 Checked and set aside

- **WEDGE** (Yue Zhang, Han Lin, Zun Wang, Yidong Huang, Zaid Khan, Mohit Bansal; arXiv 2610.19420, 14 Oct 2026) [M, P: abstract]: navigation rollouts diagnose a policy's weaknesses to steer environment generation; scene validity is not checked.
- **SceneConductor** (Jeonghwan Kim et al.; arXiv 2606.08402, v3 Jun 2026) [M, P: HTML v3]: multi-agent single-image scene generation; no single-agent arm, no cost report, static support checks only.
- **InterPose** (Yangsong Zhang et al.; 3DV 2026; arXiv 2509.00767) [M, P: HTML v2, §4.4]: a search summary described an LLM planner with a collision-check feedback loop; the paper attributes collision-freeness to the planner itself and describes no checker or re-planning, so it is not a precedent.
- **Closing the Loop** (Anh H. Vo et al.; arXiv 2605.05711) [M, P: abstract]: RL layout optimisation with feedback from VR users, not from simulation.
- **Comp4D** (Dejia Xu et al.; arXiv 2403.16993) [M]: a search summary says it truncates 4D trajectories at the first collision; not read **[U]**; not needed.

## 4. Resolution of 09 section 10

Every row of [09 §10](09_references.md#10-citations-that-could-not-be-fully-sourced), with what was found and the proposed action. Rows outside the paper lane's scope (asset licences, the Unity licence) are answered as far as a source check can go and handed to their owners.

| # | Citation (09 §10) | Finding | Proposed action |
|---|---|---|---|
| 1 | ChatScene, LCTGen | Both found and read; full citations in [§2.4](#24-temporal-driving-scenario-generation-chatscene-and-lctgen) [M, P] | Replace 09 §3.4 with full entries; cite ChatScene in the paper's §2, LCTGen optional |
| 2 | UniGen authorship | Already resolved; the arXiv API agrees: Runxin Yang, Yuxuan Wan, Shuqing Li, Michael R. Lyu [M] | None |
| 3 | Choi et al. 2025 ("Debate or Vote") | Hyeong Kyu Choi, Xiaojin Zhu, Sharon Li. "Debate or Vote: Which Yields Better Decisions in Multi-Agent Large Language Models?". NeurIPS 2025 Spotlight (arXiv comments). arXiv 2508.17536 [M]. The abstract [P] states that majority voting alone accounts for most of the gains attributed to debate, over seven NLP benchmarks, which is the plan's use | Drop "[secondary; to verify]"; full text not read, so cite the abstract-level claim only |
| 4 | HDSL, Agentic Designer, CraftUtopia: titles and single-agent baselines | **HDSL**: Letian Li, Chao Shen, Shuzhao Xie, Chenghao Gu, et al. (9 authors), "HDSL: A Hierarchical Domain-Specific Language for Structured 3D Indoor Scene Generation and Localized Editing with LLM Agents", arXiv 2606.09738, Jun 2026, no venue [M]; baselines: full rewrite and flat generation, not budget-matched [P]. **Agentic Designer**: Zhijing Yang, Haocheng Lin, Zhihua Xu, Haojie Li, et al. (7 authors), "Agentic Designer: Progressive Multi-Agent Collaboration for Structure-Aware Interior Layout Generation", IEEE TPAMI 48:14266–14280 (Nov 2026), DOI 10.1109/TPAMI.2026.3711762 [M]; "Generator Only" single-pass arm, not budget-matched [P]. **CraftUtopia**: Wanli Fu, Hao Li, Siyue Ren, Chenxi Xing, Yang Chen, Chen Chu, Zhen Wang, Shuyue Hu, "CraftUtopia: A LLM-based Multi-Agent System for Collaborative Construction in Minecraft", AAMAS 2026 Demonstration Track, 3 pp., DOI 10.65109/PUIJ7087 [P: PDF, M: Crossref]; no single-agent arm with the same tools | Record titles in 09; HDSL and Agentic Designer stay Study 2 precedents, now with their baselines stated as not budget-matched |
| 5 | Titles and venues marked † (§2–§5) | Checked against arXiv metadata, proceedings pages and Crossref; table below. Two title corrections, five venues to add, two venue details still open | Remove † where confirmed; apply corrections |
| 6 | Classic statistics | Crossref [M]: Wilson 1927, JASA 22(158):209–212, DOI 10.1080/01621459.1927.10502953; McNemar 1947, Psychometrika 12(2):153–157, DOI 10.1007/BF02295996; Cohen 1960, Educ. Psychol. Meas. 20(1):37–46, DOI 10.1177/001316446002000104; Bradley & Terry 1952, Biometrika 39(3/4):324–345, DOI 10.2307/2334029; Newcombe 1998, Stat. Med. 17(22):2635–2650 (title confirmed). Holm 1979, Scand. J. Stat. 6(2):65–70, JSTOR https://www.jstor.org/stable/4615733 (page reachable; volume and pages from citation records [S]; the DOI 10.2307/4615733 that some records give does **not** resolve). Krippendorff: *Content Analysis: An Introduction to Its Methodology*, Sage, 2019, DOI 10.4135/9781071878781 [M] (Crossref does not state the edition; believed to be the 4th **[U]**); the 0.80 and 0.667 thresholds were not checked in the book **[U]** | Record in 09 §5.3; cite Holm by JSTOR URL without a DOI; OP confirms the Krippendorff thresholds against the 4th edition before Prereg-1 |
| 7 | URP `Shadows.hlsl` | Unity-Technologies/Graphics, `Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl`; on branch `6000.3/staging` its last change is commit f3d659a (2 Apr 2025); `GetMainLightShadowFade` (line 434) computes the camera-distance fade from `_MainLightShadowParams` [P: GitHub API]. Whether that branch equals the URP 17.3 package is not established | Record path and commit in 09 §6.1; spike S-URP (E2) records the hash of the copy in the project's `Library/PackageCache`, which is authoritative |
| 8 | Kenney Suburban, Nature, Car kits; rigged character | Pages exist and state CC0: https://kenney.nl/assets/city-kit-suburban , https://kenney.nl/assets/nature-kit , https://kenney.nl/assets/car-kit ; character packs at https://kenney.nl/assets/animated-characters-protagonists (also `-retro`, `-survivors`), plus `mini-characters` and `blocky-characters` [P: HTTP 200 and licence text]. Whether any rig imports as a Unity Humanoid was not checked **[U]** | Record page URLs; the procurement lane qualifies the character at admission (OD-11) and hashes the licence text then |
| 9 | Mixamo FAQ | An official Adobe page exists: https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html [P: reachable; content not read] | Replace the community copy with this URL if the exclusion is kept; not cited in the paper |
| 10 | Starter Assets licence (UCL) | No new source found; this is not a literature question | Stays with smoke test T8 and OD-18 (procurement lane, DEC-35) |
| 11 | URP 3D Sample licence; AI2-THOR asset provenance | URP 3D Sample page reachable (https://unity.com/demos/urp-3d-sample); licence not found **[U]**; AI2-THOR provenance not checked **[U]** | Keep "disclose in the supplement or drop"; recommend not naming either in the paper unless the Template Scout admits it |
| 12 | glTFast manual; OSF; AMASS; Synty | Reachable: https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.0/manual/index.html , https://osf.io/ , https://amass.is.tue.mpg.de/ , https://syntystore.com/ [P: HTTP 200 only] | Add to 09 only if the paper cites them (OSF will be cited with Prereg-1) |
| 13 | GMD normalisation (HumanML3D 20 fps) | Confirmed: the HumanML3D repository README states motions are downsampled to 20 fps (https://github.com/EricGuo5513/HumanML3D) [P]. Dataset paper: Guo et al., "Generating Diverse and Natural 3D Human Motions From Text", CVPR 2022 [S] | Remove "[to verify]"; cite the README or the CVPR paper beside GMD |
| 14 | Unity Student plans | Superseded: DEC-33 records that only the free Personal licence is available (RK16 open) | Mark the Student-plan references in 01 and 07 as superseded by DEC-33; not a citation |
| 15 | IROS 2027 rules, CoG 2027, NeurIPS 2027 E&D, ICRA 2028 window | https://2027.ieee-iros.org/ is reachable; no 2027 call for papers was found on 15 Oct 2026; trackers repeat 1 Mar 2027 [S] | No change; keep the E labels and the re-verification dates in [08 §1](08_paper_plan.md#1-venue-fallbacks-and-dates) |
| 16 | Nature DOIs for Co-Scientist and Robin | Crossref [M]: Co-Scientist 10.1038/s41586-026-10644-y, *Nature* 655:487–496; Robin 10.1038/s41586-026-10652-y, *Nature* 655:497–505, both 19 May 2026; also Lu et al. 10.1038/s41586-026-10265-5, *Nature* 651:914–919 | Remove "derived from the article URL" |

**Row 5 detail: the † entries.** "Confirmed" means the title (and venue, where 09 gives one) matches the arXiv metadata [M] or the named page.

| Entry (09 label) | Result |
|---|---|
| SWE-agent 2024; Lindenbauer et al. 2025 | Titles confirmed. Lindenbauer et al. add: DL4C workshop at NeurIPS 2025 (arXiv comments) |
| Holodeck; LayoutGPT; LayoutVLM; PhyScene; SceneWeaver; SceneMotifCoder; Infinigen Indoors; RoboGen; Eureka; SceneGenAgent; LLMR | Titles and venues confirmed (CVPR 2024; NeurIPS 2023; CVPR 2025; CVPR 2024 Highlight; NeurIPS 2025; 3DV 2025 oral; CVPR 2024; ICML 2024; ICLR 2024; ACL 2025; CHI 2024). LLMR's honourable mention not checked **[U]** |
| I-Design | Confirmed; full reference: ECCV 2024 Workshops, LNCS 15624, pp. 217–234, Springer 2025, DOI 10.1007/978-3-031-92387-6_17 |
| SceneCraft | ICML 2024 confirmed: PMLR 235:19252–19282; **the proceedings title reads "3D Scenes"** where arXiv reads "3D Scene" [S: search summary of the PMLR page; the page itself could not be fetched]; oral per the ICML virtual site [S] |
| ProcTHOR | NeurIPS 2022 Outstanding Paper confirmed on the NeurIPS awards post (https://blog.neurips.cc/2022/11/21/announcing-the-neurips-2022-awards/) [P] |
| Scenethesis; HSM | Add venues: ICLR 2026; 3DV 2026 (arXiv comments). HSM authors: Hou In Derek Pun, Hou In Ivan Tam, Austin T. Wang, et al. |
| Voyager; MineCollab; S-Agents; TalkHier; Magentic-One | Titles confirmed. Add: MineCollab, Isadora White et al.; S-Agents, ICLR 2024 Workshop on LLM Agents; TalkHier full title "Talk Structurally, Act Hierarchically: A Collaborative Framework for LLM Multi-Agent Systems" |
| Gou et al. (CRITIC); Liang et al.; SpatialEval; BLINK | Confirmed (ICLR 2024; EMNLP 2024; NeurIPS 2024; ECCV 2024) |
| Brown et al.; Snell et al.; Chen et al. | Brown's full title confirmed; Snell's title confirmed; Chen et al. full title "Are More LLM Calls All You Need? Towards Scaling Laws of Compound Inference Systems" |
| PaperQA2; BixBench | Titles confirmed (Skarlinski et al.; Mitchener et al.) |
| Anthropic 2025 | Title not checked **[U]**; keep † |
| Newcombe 1998; Holm; Wilson; Bradley & Terry; McNemar; Cohen; Krippendorff | See row 6 |
| Unity compiler census 2026 (not †, but incomplete) | **Full title**: "Knowledge-Conditioned, Single-Pass LLM Synthesis of Executable Unity Game Scenes: A Compiler Error Census across 26 Goal Playable Concepts"; arXiv comments say it reframes and extends arXiv 2603.07101 |
| Kapoor et al. 2024 (TMLR 2025); Cemri et al. 2025 (NeurIPS 2025 D&B) | Kapoor: accepted by TMLR per its OpenReview forum (https://openreview.net/forum?id=Zy4uFzMviZ) [S]. Cemri: arXiv comments say only "ArXiv v3"; the NeurIPS Datasets & Benchmarks venue is **[U]**; confirm when the bibliography is built |
| GMD 2023 (venue missing) | Add: ICCV 2023 (arXiv comments) |

## 5. Novelty sentences for both shadow outcomes

The paper needs one novelty sentence, chosen at OD-13 (G2b, Wed 2 Dec 2026), when the rendered-shadow gate DM1a is either promoted to a hard gate or not. Both forms below follow the rules in [08 §2](08_paper_plan.md#2-title-options) and [08 §10](08_paper_plan.md#10-related-work-positioning-paragraph-sketch): no "first", no "compute-matched", no "humanoid robot". Both make the same two claims the plan already narrowed to: the measured evidence ladder and the context-separation control. What changes from the current [08 §3](08_paper_plan.md#3-draft-abstract-and-novelty-sentence) wording is that each sentence now states the matched budget (the part of claim (b) the check found nobody else has) and names the moving robot and avatar (the part of claim (a) that separates it from settle-in-the-loop systems).

### 5.1 N-A: if DM1a is promoted (shadow gate is a hard gate)

> For language-model agents that build robot scenes in a game engine, we measure how much plan-time, verdict-level and time-resolved motion evidence each add to validity, including collisions, navigation, light poses and rendered shadows while a wheeled robot and a humanoid avatar move, and we test whether separate agent contexts add validity over one context with identical tools, evidence and workflow, at matched executions, worker-seconds and wall clock.

**Evidence that supports it.**

- *Evidence ladder.* No work found compares plan-time, verdict-level and time-resolved evidence for scene validity ([§1](#1-verdict-at-a-glance), [§3.1](#31-motion-time-or-simulation-evidence-for-scene-validity-hypothesis-a)). Time-resolved checks exist but are never ablated (Cutscene Agent §3.3.2, no ablations in §4.4); simulation in the loop exists but checks a settled static scene (SAGE Table 3; PhyScensis; SceneSmith), which is the plan-time rung here, since MA-static includes a 2 s settle; ChatScene and GenSim use simulation outcomes to select driving scenarios or accept tasks, not to judge scene validity, and neither compares that evidence with static checks.
- *Moving robot and avatar.* Robots appear in SceneWeaver (qualitative teleoperation), SAGE and SceneSmith (policy rollouts after generation), and GenSim (oracle demonstrations of the task); none uses a moving robot or avatar to decide whether the generated scene is valid.
- *Shadows.* No work found checks rendered shadows of a generated scene while things move; the plan's survey found no standard shadow metric for rendered scenes ([research note](research/notes/prior_work_scene_generation.md) §2.6, medium confidence) and this check found none either. This is an absence of evidence, not a proof; the sentence therefore says "we measure", not "unlike prior work".
- *Context-separation control.* No scene or engine builder has a single-agent arm with the same tools, evidence and workflow at a matched budget ([§3.2](#32-budget-matched-single-agent-baseline-against-a-multi-agent-scene-builder-hypothesis-b)); the budget-matched studies (Tran & Kiela 2026; Kim et al. 2025) exclude tools with engine feedback and embodiment.

**Narrower fallback (N-A′),** for use if the operator prefers a smaller claim or a later check finds a system that ablates motion-time evidence:

> For robot scenes built by language-model agents in Unity, we report how often scenes that pass static and settle checks fail once a wheeled robot and a humanoid avatar move, including through collisions, light poses and rendered shadows, and compare separate agent contexts with one context given identical tools, evidence and workflow at matched executions.

N-A′ drops the three-rung ladder (it keeps only the static–dynamic gap, claim 1 of [08 §4](08_paper_plan.md#4-core-claims-in-priority-order)) and the worker-second and wall-clock matching, and scopes the claim to Unity.

### 5.2 N-B: if DM1a is not promoted (shadows reported descriptively)

> For language-model agents that build robot scenes in a game engine, we measure how much plan-time, verdict-level and time-resolved motion evidence each add to validity, including collisions, navigation and light-pose invariance while a wheeled robot and a humanoid avatar move (rendered shadows are reported descriptively), and we test whether separate agent contexts add validity over one context with identical tools, evidence and workflow, at matched executions, worker-seconds and wall clock.

**Evidence that supports it.** As for N-A, without the shadow point. Light-pose invariance (LPI) is a transform check, never a shadow metric ([08](08_paper_plan.md), terms table); no work found checks light poses of a generated scene during motion.

**Narrower fallback (N-B′):**

> For robot scenes built by language-model agents in Unity, we report how often scenes that pass static and settle checks fail once a wheeled robot and a humanoid avatar move, through collisions, navigation and light poses, and compare separate agent contexts with one context given identical tools, evidence and workflow at matched executions.

### 5.3 If a later check finds overlap on the control as well

If before submission a paper appears that runs a budget-matched single- vs multi-agent comparison for scene construction with engine feedback, both fallbacks lose their last clause, and the control is framed as a replication: "...and replicate, in an engine-feedback setting with moving robots, the budget-matched comparison of single and multiple agent contexts that Tran and Kiela (2026) ran on multi-hop reasoning." The re-check before submission is in [§7](#7-decisions-and-open-items).

### 5.4 What the paper must not claim (additions to the banned list)

- "first to verify over time" (already banned; Cutscene Agent, ChatScene);
- "first to put a physics simulator in the generation loop" or "first simulation-in-the-loop scene generator" (new; SAGE, PhyScensis, SceneSmith, SceneWeaver);
- "first multi-agent scene builder evaluated with robots" (new; SceneSmith evaluates a robot policy on its scenes);
- any wording implying that SceneSmith's or SAGE's ablations were budget-matched single-agent controls (they were not).

## 6. Proposed edits to the plan files

Proposals only; no plan file has been edited. Old text is quoted as it stands on `main` at 909c28f (unchanged since the plan merge, 6411475); `→` gives the replacement. The operator applies, amends or rejects each at G1a; the manager merges.

### 6.1 [01 Research framing](01_research_framing.md)

**E1 (Contributions, "Novelty, narrowed" paragraph).** Replace the sentence beginning "Temporal verification in engine loops already exists:" through "has a Unity Inspector with compile and runtime checks." with:

> Temporal verification in engine loops already exists: Cutscene Agent (Cutscene Agent 2026) scrubs a cutscene's timeline for collisions in Unreal and dispatches fixes; SceneWeaver (SceneWeaver 2025) resolves collisions and boundary violations by physics-based optimisation inside a reflective loop and evaluates stability with an Isaac Sim settle test; SAGE, PhyScensis and SceneSmith (2026) run a physics simulator inside the generation loop to check that a static scene settles, which is the practice MA-static's settle pre-roll represents; ChatScene (2024) keeps driving scenarios whose simulated rollouts end in collisions; LLMR (LLMR 2023) has a Unity Inspector with compile and runtime checks.

and replace "The related-work check, including driving-scenario generators that verify criticality over time (to verify), closes in week W1, before the first preregistration; novelty sentences" with "The related-work check ([related_work_check](related_work_check.md)) found no work that ablates motion-time evidence for scene validity or compares a budget-matched single-context control with a multi-agent scene builder; novelty sentences".

**E2 (Open items, row 3).** Effect column: "Can narrow the novelty sentence to the evidence ladder and the context-separation control, both already pre-written" → "Checked 15 Oct 2026 ([related_work_check](related_work_check.md)): novelty stays the evidence ladder and the context-separation control; OP approves the sentences at G1a". Item column: "(ChatScene, LCTGen; to verify)" → "(ChatScene, LCTGen)".

**E3 (Unity Student plans).** Wherever 01 cites Unity Student plans as an OD-5 option, add "(superseded by DEC-33: only the Personal licence is available)".

### 6.2 [02 Inspirations](02_inspirations_nature_papers.md)

**E4 (§8.1 table).** Change three rows and add three:

- Scenethesis: "Over time" `N` → `P (post-simulation instability, evaluation only)`; first cell `Scenethesis (2025)` → `Scenethesis (2025; ICLR 2026)`.
- Cutscene Agent: "Over time" `**Y (collisions, timing sync)**` → `**Y (collision scrub along the timeline; timing-sync scan of the final sequence)**`.
- "HDSL; Agentic Designer (2026)": last three cells `? (abstracts only; to verify) | ? (to verify) | ? (to verify)` → `Y | P (Agentic Designer "Generator Only"; HDSL full rewrite) | N`.
- New rows (columns as in the table):
  - `| SAGE (2026) | Isaac Sim | N (one agent + tools) | Y | Y (visual critic) | N | ? | Y (in-loop settle critic) | P (settle, 120 steps) | Y (critics) | N | N |`
  - `| SceneSmith (2026) | Drake | Y (designer, critic, orchestrator) | Y | Y | N | Y | Y (tools; settle) | P (settle; robot policy after generation) | Y (NoCritic) | P (NoCritic; not matched) | N |`
  - `| ChatScene (2024) | CARLA (Scenic) | N | Y (to parameter sampling) | N | Y (adversarial selection) | Y (Scenic snippets) | n/a | Y (ego collisions; criticality, not scene validity) | ? | n/a | n/a |`

**E5 (§8.1 "Readings").** Replace "Among prior scene-construction systems, only Cutscene Agent (collision and timing-sync subagents) and SceneWeaver (physics-settle shift) check scene validity over time." with "Among prior scene-construction systems, Cutscene Agent scrubs the timeline for collisions inside its loop; SceneWeaver and Scenethesis measure settling after a physics simulation as an evaluation metric; and SAGE, PhyScensis and SceneSmith run a settle check inside the generation loop, which MA-static's settle pre-roll matches. None of them judges a scene by what happens once robots or objects move." Replace "The strongest ablation precedents (LLMR, SceneWeaver, LayoutVLM, SceneGenAgent; Voyager 2023 for feedback types) are not budget-matched" with "The strongest ablation precedents (LLMR, SceneWeaver, LayoutVLM, SceneGenAgent, SAGE's critic ablation, SceneSmith's NoCritic arm; Voyager 2023 for feedback types) are not budget-matched".

**E6 (§8.2 table).** Row "Static layout verification": prior-work cell append "; settle-in-the-loop checks: SAGE, PhyScensis, SceneSmith (2026)". Row "Temporal and physical verification in engine loops": `Cutscene Agent (collision and timing subagents; no ablations)` → `Cutscene Agent (collision scrub along the timeline with repair, timing-sync scan; no ablations)`. Row "Temporal driving-scenario generation (e.g. ChatScene, LCTGen)": prior-work cell `**Not in the notes; to verify** in the W1 related-work check` → `ChatScene (CVPR 2024: simulated collisions narrow scenario parameters; one agent); LCTGen (CoRL 2023: collision rate as an evaluation metric)`; last cell → `Cited; criticality for a driving policy is not scene validity. The novelty sentence keeps only the evidence ladder and the control (RK15 fired literally; [related_work_check](related_work_check.md))`.

**E7 (§9 open items 1 and 5).** Item 1: append "Done 15 Oct 2026 by the paper lane, pending OP approval at G1a ([related_work_check](related_work_check.md))". Item 5: "rests partly on a secondary summary (Choi et al. 2025); confirm before the paper cites it" → "Choi et al. 2025 confirmed at abstract level (NeurIPS 2025 Spotlight)".

### 6.3 [07 Work plan](07_work_plan_timeline_and_risks.md)

**E8 (RK15 row).** "Positioning attack from temporal-verification work (Cutscene Agent 2026; SceneWeaver 2025)" → "Positioning attack from temporal-verification and simulation-in-the-loop work (Cutscene Agent 2026; SceneWeaver 2025; SAGE, PhyScensis, SceneSmith 2026; ChatScene 2024)"; mitigation unchanged; add "Checked 15 Oct 2026; re-check before submission (W16)".

**E9 (Unity Student plans).** As E3.

### 6.4 [08 Paper plan](08_paper_plan.md)

**E10 (§3, "Novelty sentence, pre-written for both shadow outcomes").** Replace the two sentences with N-A and N-B ([§5](#5-novelty-sentences-for-both-shadow-outcomes)); keep the fallbacks N-A′ and N-B′ beside them. Replace the closing sentence ("Neither claims to be first to verify over time: ...; all are cited.") with "Neither claims to be first to verify over time or to put a simulator in the loop: Cutscene Agent (2026) scrubs a timeline for collisions in an engine loop, SAGE, PhyScensis and SceneSmith (2026) check settling with a simulator in the loop, SceneWeaver (2025) resolves collisions and boundary violations by physics-based optimisation inside a reflective loop, ChatScene (2024) selects driving scenarios by simulated collisions, and LLMR (2023) applies compile and runtime checks in Unity; all are cited."

**E11 (§10 paragraph sketch).** Replace the second and third sentences ("Three systems verify inside an engine loop: ... RoboGen and Eureka feed simulation results back to the generator; ...") with:

> A newer group runs a physics simulator inside the generation loop to check that a static scene settles: SAGE re-simulates each edit in Isaac Sim, PhyScensis realises physical predicates with a physics engine, and SceneSmith's designer, critic and orchestrator agents call physics tools before a Drake settle; SceneWeaver resolves collisions and boundary violations by physics-based optimisation inside a reflective loop and measures stability with an Isaac Sim settle test. Our plan-time comparator includes such a settle. Checks over time also exist: Cutscene Agent's validation subagent scrubs a cutscene's timeline for collisions in Unreal and dispatches fixes, LLMR's Inspector applies compile and runtime checks in Unity, and driving-scenario generators such as ChatScene keep scenarios whose simulated rollouts end in collisions. RoboGen and Eureka feed simulation results back to the generator; SceneCraft refines with a vision critic; UniGen chains four stateless Unity roles with the compiler as its only automatic critic. None of these measures what time-resolved evidence adds, and none of their ablations is matched on executions or worker time; SceneGenAgent's full / without-agent / without-verification ladder and SceneSmith's critic-free arm, which was not significantly worse at about 30% of the cost, come closest.

The rest of the paragraph is unchanged. This adds about 70 words; if §2 is over budget, drop the RoboGen–UniGen sentence to the second paragraph.

**E12 (§10 "Rules").** Replace "Driving-scenario temporal generation (ChatScene, LCTGen) is **to verify, not in the notes**; if the W1 check finds work verifying scenario criticality over time, the novelty sentence keeps only the ladder and the control (RK15)." with "Driving-scenario generation is cited through ChatScene (and LCTGen if space allows); since ChatScene measures scenario criticality over time, the novelty sentence keeps only the ladder and the control (RK15, [related_work_check](related_work_check.md)). Also never claim to be first to put a simulator in the generation loop (SAGE, PhyScensis, SceneSmith) or to evaluate a multi-agent scene builder with robots (SceneSmith)." Replace "the W1 check (S3-B38) aligns this wording across 01, 02 and this file" with "the W1 check found the wording aligned in 01, 02 §8.2 and this file; 02 §8.1's readings are corrected (E5)".

**E13 (§12 checklist).** "- [ ] W1 related-work outcome reflected; ChatScene and LCTGen verified or removed; every cited work in 09." → tick the first two clauses once E1–E12 are applied; keep "every cited work in 09" open until the bibliography is frozen.

**E14 (§13 table, row "Related-work check, final novelty sentence and SceneWeaver wording across 01, 02 and 08").** Decision column: append "drafted 15 Oct 2026 ([related_work_check](related_work_check.md)); OP approves N-A and N-B or their fallbacks".

### 6.5 [09 References](09_references.md)

**E15 (§3.1).**
- Scenethesis: "NVIDIA. † "Scenethesis: ..." arXiv 2505.02836" → "Ling, L., Lin, C.-H., Lin, T.-Y., et al. (NVIDIA). "Scenethesis: A Language and Vision Agentic Framework for 3D Scene Generation". ICLR 2026. arXiv 2505.02836"; "Why" add "evaluation instability is measured after a physics simulation (Warp)".
- SceneCraft: add "PMLR 235:19252–19282 (proceedings title: "...Synthesizing 3D Scenes as Blender Code")"; remove †.
- HSM: "† "HSM: ..." arXiv 2503.16848" → "Pun, Tam, Wang, et al. "HSM: Hierarchical Scene Motifs for Multi-Scale Indoor Scene Generation". 3DV 2026. arXiv 2503.16848".
- HDSL: "Full title **[to verify]** (a hierarchical, XML/CSS-style scene description language)" → "Li, L., Shen, C., Xie, S., Gu, C., et al. "HDSL: A Hierarchical Domain-Specific Language for Structured 3D Indoor Scene Generation and Localized Editing with LLM Agents""; "Why" add "baselines (full rewrite, flat generation) are not budget-matched".
- Agentic Designer: "Full title **[to verify]**. TPAMI 2026." → "Yang, Z., Lin, H., Xu, Z., Li, H., et al. "Agentic Designer: Progressive Multi-Agent Collaboration for Structure-Aware Interior Layout Generation". IEEE TPAMI 48:14266–14280, 2026. DOI 10.1109/TPAMI.2026.3711762"; "Why": "the per-object precedent" stays; add "its single-pass "Generator Only" arm is not budget-matched".
- Remove † from Holodeck, LayoutGPT, I-Design (add LNCS 15624:217–234, DOI 10.1007/978-3-031-92387-6_17), LayoutVLM, PhyScene, SceneWeaver, SceneMotifCoder.
- New entries: **SAGE 2026**, **SceneSmith 2026**, **PhyScensis 2026** with the citations of [§3.1](#31-motion-time-or-simulation-evidence-for-scene-validity-hypothesis-a); "Why": settle-in-the-loop precedents for the MA-static rung; SceneSmith also the closest multi-agent scene builder with a critic-free arm. Cited in 01, 02, 07, 08.

**E16 (§3.2).** Cutscene Agent "Why": "validation subagents check collisions (§3.3.2) and timing synchronisation (§3.3.3) after generation" → "a validation subagent scrubs the timeline for collisions at sampled keyframes and dispatches fixes (§3.3.2); timing synchronisation is checked on the final sequence record (§3.3.3)". Remove † from LLMR and SceneGenAgent.

**E17 (§3.3).** Remove † from ProcTHOR, Infinigen Indoors, RoboGen, Eureka, Voyager. Optionally add **GenSim 2023** (citation in [§3.1](#31-motion-time-or-simulation-evidence-for-scene-validity-hypothesis-a)) as the execution-based task-acceptance precedent.

**E18 (§3.4 "Named but not sourced").** Retitle "Driving-scenario generation" and replace the entry with the full ChatScene and LCTGen citations of [§2.4](#24-temporal-driving-scenario-generation-chatscene-and-lctgen). Cited in 01, 02, 08.

**E19 (§2).** Unity compiler census: title → the full title in [§4](#4-resolution-of-09-section-10) row 5, and add "reframes and extends arXiv 2603.07101". Lindenbauer et al.: add "DL4C workshop, NeurIPS 2025"; remove † from both SWE-agent and Lindenbauer.

**E20 (§4).** CraftUtopia: "Full title **[to verify]**. AAMAS 2026 demonstration paper. https://...PUIJ7087.pdf (no arXiv identifier in the notes)" → "Fu, W., Li, H., Ren, S., Xing, C., Chen, Y., Chu, C., Wang, Z., Hu, S. "CraftUtopia: A LLM-based Multi-Agent System for Collaborative Construction in Minecraft". AAMAS 2026, Demonstration Track, 3 pp. DOI 10.65109/PUIJ7087"; "Why" add "compared with MINDcraft and across 1, 3 and 6 workers; no single-agent arm with the same tools". Choi et al.: "**[secondary; to verify]**: known only from a search summary of the abstract" → "full title "Debate or Vote: Which Yields Better Decisions in Multi-Agent Large Language Models?", NeurIPS 2025 Spotlight; claim confirmed in the abstract, body not read". Remove † from MineCollab (add White et al.), S-Agents (add "ICLR 2024 Workshop on LLM Agents"), TalkHier (full title), Magentic-One, CRITIC, Brown et al., Snell et al., Liang et al., SpatialEval, BLINK, PaperQA2, BixBench. Chen et al.: add full title.

**E21 (§5).** Kapoor et al.: add OpenReview forum https://openreview.net/forum?id=Zy4uFzMviZ. GMD: add "ICCV 2023"; frame rate "recalled **[to verify]**" → "confirmed in the HumanML3D README (https://github.com/EricGuo5513/HumanML3D)". §5.3 table: replace each † with the Crossref details of [§4](#4-resolution-of-09-section-10) row 6; Holm by JSTOR URL without DOI; Krippendorff "edition to verify" → "Sage, 2019, DOI 10.4135/9781071878781 (edition and thresholds [to verify])".

**E22 (§1).** Co-Scientist and Robin: "(DOI ..., which follows from the article URL; the note records the URL only)" → "(DOI ..., confirmed in Crossref)".

**E23 (§6.1).** URP `Shadows.hlsl`: "**URL not recorded [to verify]**" → "https://github.com/Unity-Technologies/Graphics/blob/6000.3/staging/Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl (last change f3d659a, 2 Apr 2025; `GetMainLightShadowFade`); S-URP records the PackageCache hash".

**E24 (§7.1, §7.2).** Mixamo FAQ URL → the helpx URL in row 9. Kenney: "individual pages not recorded [to verify]" → the URLs in row 8; character "recalled [to verify]" → "packs found (CC0); Unity Humanoid import to qualify at admission".

**E25 (§10 and §11).** Mark rows 1, 3, 4, 13 and 16 resolved and rows 5–9, 12 partly resolved, citing this memo; keep rows 10, 11, 14 and 15 with their owners. §11 first open item: "Resolve every row of §10 ..." → "Done 15 Oct 2026 ([related_work_check](related_work_check.md)) except the rows owned by T8/OD-18, OD-11 and the venue re-checks".

### 6.6 [README](README.md) (outside 01–09; proposal only)

**E26.** In "File index and reading order", after the 09 entry: "- [Related-work check](related_work_check.md): S3-B38 memo, verdicts on prior work, resolution of 09 §10, and the two novelty sentences for G1a." In "Decisions and open items" item 4, append "(drafted 15 Oct 2026; operator approval at G1a)".

## 7. Decisions and open items

**For the operator at G1a (Fri 6 Nov 2026).**

| # | Decision | Recommendation |
|---|---|---|
| 1 | Approve N-A and N-B as the pre-written novelty sentences, or choose the narrower N-A′ and N-B′ | Approve N-A and N-B: the check found no overlap with either claim, and both already avoid every banned wording |
| 2 | Accept the RK15 reading: ChatScene fires the trigger literally, and the consequence (ladder and control only) is already the plan's form | Accept; no claim changes |
| 3 | Apply edits E1–E26 (or a subset) through the manager | Apply E1, E2, E4–E6, E10–E12, E15, E16, E18 and E20 before Prereg-1; the rest when the bibliography is built |
| 4 | Whether SceneSmith's critic-free result goes into the paper's §2 | Yes, one clause: it is the published result closest to C2 and cuts both ways |
| 5 | Whether to cite arXiv 2609.04217 | No, unless its date anomaly is explained |

**Spot-checks the operator (or a human reader) should make before approving**, because the verdicts rest on them and the HTML was read through a summarising fetch:

1. Cutscene Agent HTML v1 §3.3.2 and §4.4: the timeline collision scrub, and the absence of ablations.
2. SceneSmith HTML v2 §4.1–§4.2 and Table 1: the "NoCritic" arm, its win rates and its cost.
3. SAGE HTML v2 §3.1.2 and Table 3: the in-loop Isaac Sim critic and the critic ablation.

**Open items carried forward.**

| Item | Owner | By |
|---|---|---|
| Re-run this check (same queries, plus citing papers of SceneSmith, SAGE and Tran & Kiela) before submission | WS-H lane, OP approves | W16 (≈ 15–19 Feb 2027) |
| Cemri et al. venue (NeurIPS 2025 D&B); LLMR honourable mention; Anthropic 2025 title; Krippendorff thresholds | WS-H lane when the bibliography is built | Before Prereg-1 for Krippendorff (Fri 11 Dec 2026); bibliography freeze for the rest |
| PhyScensis and GenSim2 full texts (only abstracts read) | WS-H lane | Before the related-work section is drafted (W10–W11) |
| URP `Shadows.hlsl` PackageCache hash | E2 (spike S-URP) | Spike date in 07 |
| Kenney character rig; Starter Assets licence text | Procurement lane (OD-11, T8, OD-18) | G1a / T8 |
