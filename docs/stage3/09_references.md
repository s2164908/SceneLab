# 09 References

## In plain terms

This file lists every outside source the Stage 3 plan relies on, so that a reader can check any claim made in files 01 to 08. It starts with the three Nature papers that inspired the plan, then the closest prior Unity system (UniGen), other work on generating scenes with language models, the literature on when several agents beat one, evaluation and statistics, Unity documentation, assets and robot models with their licences, and the conferences we may submit to. Each entry says what the source is, where to find it, and why the plan cites it. The last part lists the research notes written for this plan and the few sources we could not fully verify. Anything still unchecked is marked "to verify" and is scheduled for the related-work check in the plan's first week.

## In this file

- [How to read this list](#how-to-read-this-list): conventions, markers, abbreviations and the key to plan files
- [1. The three Nature papers](#1-the-three-nature-papers)
- [2. UniGen and direct baselines](#2-unigen-and-direct-baselines)
- [3. Scene generation with language models, and engine agents](#3-scene-generation-with-language-models-and-engine-agents)
- [4. Multi-agent systems and single-agent failure](#4-multi-agent-systems-and-single-agent-failure)
- [5. Evaluation methodology, language-model judges and statistics](#5-evaluation-methodology-language-model-judges-and-statistics)
- [6. Unity documentation, packages and tools](#6-unity-documentation-packages-and-tools)
- [7. Assets, robots and licences](#7-assets-robots-and-licences)
- [8. Venues](#8-venues)
- [9. Research notes, brief and design history](#9-research-notes-brief-and-design-history)
- [10. Citations that could not be fully sourced](#10-citations-that-could-not-be-fully-sourced)
- [11. Decisions and open items](#11-decisions-and-open-items)

---

## How to read this list

### Conventions and markers

Sources were gathered from the authoritative design spine ([spine v2](research/design_history/spine_v2.md) §S9), from every citation in plan files 01 to 08, and from the source lists of the research notes in [research/notes/](research/notes/) wherever the plan relies on them. Internal identifiers used below are defined in the [glossary](01_research_framing.md#glossary).

| Convention | Meaning |
|---|---|
| **Label** in bold | The in-text form the plan files use, for example **Kim et al. 2025**. Plan files cite by this label; no separate numbering scheme is introduced |
| Year | Taken from the arXiv identifier (its first four digits are year and month, YYMM) where one exists, otherwise from the venue or page date. This is why, for example, Holodeck is "2023" although it appeared at CVPR 2024 (design judgment, following the spine's reference rule) |
| Authors | Given only where a research note or the cited page gives them; otherwise the system name, title and arXiv identifier are given without invented authors |
| URLs | Only URLs recorded in the research notes, the spine or the spine's review files. The one exception is Unity documentation pages that a note records by path only: their full URL is formed from the 6000.3 documentation base that the motion-metrics note defines (https://docs.unity3d.com/6000.3/Documentation), and this is stated where it happens |
| **[to verify]** | The note or spine marks the fact or source as unverified, estimated or recalled |
| **[secondary]** | The note read a search summary, forum post or third-party page, not the primary source |
| † | A bibliographic detail (usually the full title, sometimes the venue or page numbers) that the research notes do not record. It is supplied from the public record and must be confirmed against the source in the related-work check in plan week W1 (Mon 2 Nov 2026; backlog item S3-B38, owner OP, the operator and principal investigator) before the paper's bibliography is frozen |
| **Cited in** | The plan files that cite or rely on the source, by number (key below) |

### Key to the plan files

| No. | File |
|---|---|
| 00 | [Stage 2 as it closed: reconciliation](00_stage2_reconciliation.md) |
| 01 | [Research framing](01_research_framing.md) |
| 02 | [Inspirations from the Nature papers](02_inspirations_nature_papers.md) |
| 03 | [Agent architecture](03_agent_architecture.md) |
| 04 | [Single-agent failure modes and ablations](04_single_agent_failure_modes_and_ablations.md) |
| 05 | [Environments, assets and benchmarks](05_environments_assets_and_benchmarks.md) |
| 06 | [Evaluation protocol](06_evaluation_protocol.md) |
| 07 | [Work plan, timeline and risks](07_work_plan_timeline_and_risks.md) |
| 08 | [Paper plan](08_paper_plan.md) |

### Abbreviations used in entries

| Abbreviation | Expansion |
|---|---|
| 3DV | International Conference on 3D Vision |
| AAAI | AAAI Conference on Artificial Intelligence |
| AAMAS | International Conference on Autonomous Agents and Multiagent Systems |
| ACL | Annual Meeting of the Association for Computational Linguistics |
| API | application programming interface |
| BTL | Bradley–Terry–Luce pairwise-comparison ranking model |
| CC0, CC-BY, CC BY-NC | Creative Commons public-domain dedication; attribution licence; non-commercial licence |
| CFP | call for papers |
| CHI | ACM Conference on Human Factors in Computing Systems |
| CLI | command-line interface |
| CoG | IEEE Conference on Games |
| CVPR | IEEE/CVF Conference on Computer Vision and Pattern Recognition |
| DOI | digital object identifier |
| E&D | the NeurIPS Evaluations & Datasets track (formerly Datasets & Benchmarks) |
| ECCV | European Conference on Computer Vision |
| EMNLP | Conference on Empirical Methods in Natural Language Processing |
| EULA | end-user licence agreement (here, the Unity Asset Store terms) |
| ICLR | International Conference on Learning Representations |
| ICML | International Conference on Machine Learning |
| ICRA | IEEE International Conference on Robotics and Automation |
| IJCAI | International Joint Conference on Artificial Intelligence |
| IROS | IEEE/RSJ International Conference on Intelligent Robots and Systems |
| LLM, VLM | large language model; vision-language model |
| MCP | Model Context Protocol, an interface through which a model calls external tools |
| NeurIPS | Conference on Neural Information Processing Systems |
| OSF | Open Science Framework, the preregistration host |
| RA-L | IEEE Robotics and Automation Letters |
| RAS | IEEE Robotics and Automation Society |
| RSS | Robotics: Science and Systems |
| SPDX | Software Package Data Exchange licence identifiers |
| TACL | Transactions of the Association for Computational Linguistics |
| TMLR | Transactions on Machine Learning Research |
| TPAMI | IEEE Transactions on Pattern Analysis and Machine Intelligence |
| UCL | Unity Companion License |
| URDF | Unified Robot Description Format |
| URP | Universal Render Pipeline (Unity's default scriptable render pipeline) |
| V, V-RAS, E, PASSED | Venue status labels from the venue note: verified on the venue's own page; verified on the IEEE RAS calendar only; estimated; deadline before the plan starts |

Plan identifiers that appear below: **MA** (the multi-agent cell), **MA-static** (MA seeing only t = 0 evidence), **S\*** (the strong single-agent control: one free tool-using context) and **S\*-struct** (one context forced through MA's workflow), **cell A** (the UniGen-like sequential chain), **B×3** (three independent retry chains), **BTL ranker**, **Study 3a** (licence-claim accuracy of the asset scouts), **EXT-4** (exploratory robot demos), **KD9** and **KD12** (key decisions on assets and venue), **OD-5** and **OD-18** (operator decisions on the Unity licence plan and a written query to Unity about Starter Assets), **Prereg-1** (the Study 1 preregistration, Fri 11 Dec 2026) and **G0** (the entry-audit gate, Fri 30 Oct 2026). All are defined in the [glossary](01_research_framing.md#glossary).

---

## 1. The three Nature papers

The plan's inspirations. Each paper has a deep-read research note; the mechanism-by-mechanism transfer is in [02](02_inspirations_nature_papers.md).

- **Lu et al. 2026** (The AI Scientist). Lu, C., Lu, C., Lange, R. T., Yamada, Y., Hu, S., Foerster, J., Ha, D., Clune, J. "Towards end-to-end automation of AI research". *Nature* 651:914–919, 25 March 2026, open access (CC-BY 4.0). DOI [10.1038/s41586-026-10265-5](https://doi.org/10.1038/s41586-026-10265-5); article https://www.nature.com/articles/s41586-026-10265-5.
  - **Why cited:** an end-to-end pipeline (idea archive with a Semantic Scholar novelty filter, agentic tree search over experiments, a vision critic of figures, an ensemble Automated Reviewer calibrated against human decisions, a blind ICLR 2025 workshop submission). The plan borrows reviewer calibration, verifier-specific role splits and anytime quality curves, and rejects self-ranking as a primary outcome.
  - **Companion sources:** The AI Scientist-v2 preprint, arXiv 2504.08066 (https://arxiv.org/abs/2504.08066); the v1 preprint, arXiv 2408.06292 (https://arxiv.org/html/2408.06292); template-based code and Automated Reviewer, https://github.com/SakanaAI/AI-Scientist; template-free code, https://github.com/SakanaAI/AI-Scientist-v2. The Nature Supplementary Information PDF was **not read** (fetch size limit), so node counts it holds are **[to verify]**.
  - **Cited in:** 01, 02, 03, 04, 06, 08. Note: [paper1_ai_scientist](research/notes/paper1_ai_scientist.md).

- **Gottweis et al. 2026** (Co-Scientist). Gottweis, Weng, …, Natarajan. "Accelerating scientific discovery with Co-Scientist". *Nature* 655:487–496, 19 May 2026. Article https://www.nature.com/articles/s41586-026-10644-y (DOI 10.1038/s41586-026-10644-y, which follows from the article URL; the note records the URL only).
  - **Why cited:** an asynchronous Gemini 2.0 multi-agent system (Supervisor, Generation, Reflection, Ranking, Evolution, Proximity and Meta-review agents) with an Elo tournament of pairwise debates. Its ablations (grounded review cut hallucinated novelty from 6.14 to 2.38; a debate prompt nearly removed positional bias; evolution raised GPQA precision from 70.9% to 75.4%) are the precedents for SceneLab's grounded critics, both-order ranking, evolution and event-driven scheduling.
  - **Companion sources:** arXiv 2502.18864 (https://arxiv.org/abs/2502.18864); v1 of 26 Feb 2025 was titled "Towards an AI co-scientist"; v2 of 29 Jun 2026 is the Nature revision with Supplementary Notes 1–11 (ablations, pseudocode, prompts). Google Research blog, 19 Feb 2025: https://research.google/blog/accelerating-scientific-breakthroughs-with-an-ai-co-scientist/. The GPQA interval's confidence level is **[to verify]** against Supplementary Note 3.
  - **Cited in:** 01, 02, 03, 04, 06, 08. Note: [paper2_co_scientist](research/notes/paper2_co_scientist.md).

- **Ghareeb et al. 2026** (Robin). Ghareeb, Chang, …, Rodriques (FutureHouse). "A multi-agent system for automating scientific discovery". *Nature* 655:497–505, 19 May 2026. Article https://www.nature.com/articles/s41586-026-10652-y (DOI 10.1038/s41586-026-10652-y, which follows from the article URL).
  - **Why cited:** literature agents (Crow, Falcon) and a data-analysis agent (Finch) under a near-fixed orchestrator; proposals ranked by an LLM judge through a **Bradley–Terry–Luce model, not Elo**; ablating the grounding agent raised hallucinated references. These are the precedents for deterministic scheduling code, the BTL ranker, a cross-family judge, and Study 3a's grounding ablation for asset licence claims. The discovery it reports is the ROCK inhibitor Y-27632 raising **ABCA1** (not ABCA4).
  - **Companion sources:** arXiv 2505.13400 (https://arxiv.org/abs/2505.13400, v1 19 May 2025); FutureHouse announcements https://www.futurehouse.org/research-announcements/demonstrating-end-to-end-scientific-discovery-with-robin-a-multi-agent-system and https://www.futurehouse.org/research-announcements/launching-futurehouse-platform-ai-agents; code https://github.com/Future-House/robin and https://github.com/Future-House/finch. Robin's supporting benchmarks, PaperQA2 and BixBench, are in [§4.6](#46-practitioner-reports-and-supporting-agent-work).
  - **Cited in:** 01, 02, 03, 04, 06, 08. Note: [paper3_robin](research/notes/paper3_robin.md).

---

## 2. UniGen and direct baselines

Sources that define the comparison arms. Cell A reproduces UniGen's information flow, never its numbers; S\* and S\*-struct are the single-agent controls; B×3 is the retry control motivated by Kapoor et al. 2024 ([§5.1](#51-evaluation-practice-and-judge-bias)).

- **UniGen 2025.** "90% Faster, 100% Code-Free: MLLM-Driven Zero-Code 3D Game Development". arXiv 2509.26161 v1, 30 Sep 2025 (cs.AI, cs.SE; no stated venue). https://arxiv.org/abs/2509.26161 ; full text https://arxiv.org/html/2509.26161v1 ; code https://github.com/yxwan123/UniGen (no licence file at fetch time). **Authors** (arXiv listing, checked 2026-10-15): Runxin Yang, Yuxuan Wan, Shuqing Li, Michael R. Lyu, as in the baseline note; the survey note's "Wan et al." is superseded; plan files keep the label UniGen 2025, and the paper's bibliography lists Yang et al.
  - **Why cited:** the closest prior sequential multi-role Unity pipeline (Planning, Generation, Automation, Debugging), each role a stateless GPT-4.1 call at temperature 0 with no tools or images, a human pasting compiler errors to the Debugging role, and evaluation on three Unity tutorial games against a manual baseline. It is the inspiration for Stage 2's condition A and Stage 3's cell A, and the source of the "sequential, no execution feedback" contrast.
  - **Cited in:** 01, 02, 03, 04, 05, 06, 07, 08. Note: [unigen_baseline](research/notes/unigen_baseline.md).

- **Unity compiler census 2026.** Liu and Tatar. "Knowledge-Conditioned, Single-Pass LLM Synthesis of Executable Unity Game Scenes". arXiv 2607.10187, July 2026 (preprint, not peer-reviewed). https://arxiv.org/abs/2607.10187 ; https://arxiv.org/html/2607.10187v1 .
  - **Why cited:** the strongest quantitative evidence that a single pass fails on Unity C#: none of 10,400 single-pass generations from four open-weight models compiled into a runnable scene, and the authors name missing engine knowledge as the bottleneck. It motivates the typed scene specification plus deterministic builder and the single-agent failure mode on engine facts.
  - **Cited in:** 02, 04, 08.

- **SWE-agent 2024.** † "SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering". arXiv 2405.15793. https://arxiv.org/abs/2405.15793 .
  - **Why cited:** the agent–computer interface changes agent performance (12.5% pass@1 on SWE-bench, 87.7% on HumanEvalFix, as recorded in the note), which is why S\* gets few typed tools with compact outputs.
  - **Cited in:** 01 (glossary); spine §S9. Note: [gap_single_agent_control](research/notes/gap_single_agent_control.md) §2.1.

- **Lindenbauer et al. 2025.** † "The Complexity Trap: Simple Observation Masking Is as Efficient as LLM Summarization for Agent Context Management". arXiv 2508.21433. https://arxiv.org/abs/2508.21433 .
  - **Why cited:** dropping old observations halved cost and matched LLM summarisation for SWE-agent on SWE-bench Verified; the basis for S\*'s deterministic, overflow-only observation masking.
  - **Cited in:** spine §S9; underlies the S\* masking rule in 03, 04 and 06. Note: [gap_single_agent_control](research/notes/gap_single_agent_control.md) §2.

- **Anthropic context-engineering and long-running-harness guides.** Anthropic. "Effective context engineering for AI agents", https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents ; "Effective harnesses for long-running agents", https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents (titles as given by the URLs).
  - **Why cited:** practitioner guidance consulted when designing S\* as a strong, fair single context.
  - **Cited in:** relied on through [gap_single_agent_control](research/notes/gap_single_agent_control.md) §2 (sources S14, S15); not cited by name in 01 to 08.

Stage 2 itself (the A to F condition ladder, the 24-run engineering A/B campaign, the pipe benchmark) is documented only internally; see the Stage 2 notes in [§9](#9-research-notes-brief-and-design-history).

---

## 3. Scene generation with language models, and engine agents

Positioning sources. The comparison table and the "cited, not claimed" list are in [02 §8](02_inspirations_nature_papers.md#8-prior-scene-generation-work-comparison-and-new-vs-cited); the paper's related-work wording is in [08 §10](08_paper_plan.md#10-related-work-positioning-paragraph-sketch). Unless noted, facts come from [prior_work_scene_generation](research/notes/prior_work_scene_generation.md) §2–§4.

### 3.1 Layout and scene generators

- **Holodeck 2023.** Yang et al. "Holodeck: Language Guided Generation of 3D Embodied AI Environments". CVPR 2024. arXiv 2312.09067, https://arxiv.org/abs/2312.09067 . **Why:** LLM-driven AI2-THOR scenes with a constraint solver; static layout verification only. **Cited in:** 01, 02, 04, 08.
- **LayoutGPT 2023.** Feng et al. "LayoutGPT: Compositional Visual Planning and Generation with Large Language Models". NeurIPS 2023. arXiv 2305.15393, https://arxiv.org/abs/2305.15393 . **Why:** in-context exemplar layouts with out-of-bounds rates measured (not enforced); its random-exemplar placebo is the model for Study 3b's EX-rand arm. **Cited in:** 01, 02, 03, 06, 08.
- **I-Design 2024.** Çelen et al. "I-Design: Personalized LLM Interior Designer". ECCV Workshops 2024, LNCS 15624:217–234, DOI 10.1007/978-3-031-92387-6_17. arXiv 2404.02838, https://arxiv.org/abs/2404.02838 . **Why:** five-agent interior design with a schema loop and a layout corrector; a static-verification precedent. **Cited in:** 01, 02, 08.
- **LayoutVLM 2024.** Sun et al. "LayoutVLM: Differentiable Optimization of 3D Layout via Vision-Language Models". CVPR 2025. arXiv 2412.02193, https://arxiv.org/abs/2412.02193 . **Why:** VLM plus optimiser with ablations including an LLM-without-image baseline; static constraints. **Cited in:** 01, 02, 08.
- **PhyScene 2024.** Yang et al. "PhyScene: Physically Interactable 3D Scene Synthesis for Embodied AI". CVPR 2024. arXiv 2404.09465, https://arxiv.org/abs/2404.09465 . **Why:** physics and reachability guidance in diffusion-based scene synthesis. **Cited in:** 01, 02, 08.
- **Scenethesis 2025.** Ling, L., Lin, C.-H., Lin, T.-Y., et al. (NVIDIA). "Scenethesis: A Language and Vision Agentic Framework for 3D Scene Generation". ICLR 2026. arXiv 2505.02836, https://arxiv.org/abs/2505.02836 . **Why:** a VLM judge triggers re-planning; signed-distance physics constraints; static checks; evaluation instability is measured after a physics simulation (Warp). **Cited in:** 01, 02, 07, 08.
- **SceneWeaver 2025.** Yang et al. "SceneWeaver: All-in-One 3D Scene Synthesis with an Extensible and Self-Reflective Agent". NeurIPS 2025. arXiv 2509.20414, https://arxiv.org/abs/2509.20414 . **Why:** a reflective planner with tools that resolves collisions and boundary violations by physics-based optimisation in Infinigen and Blender, and evaluates stability with an Isaac Sim settle test (an evaluation metric, not an in-loop check); one of the few systems that look at validity after simulation. **Cited in:** 01, 02, 03, 07, 08.
- **SceneCraft 2024.** Hu et al. "SceneCraft: An LLM Agent for Synthesizing 3D Scene as Blender Code". ICML 2024 (oral), PMLR 235:19252–19282 (proceedings title: "...Synthesizing 3D Scenes as Blender Code"). arXiv 2403.01248, https://arxiv.org/abs/2403.01248 . **Why:** VLM inner-loop refinement and a skill library; precedent for vision-in-the-loop refinement, which the plan does not claim as new. **Cited in:** 01, 02, 08.
- **SceneMotifCoder 2024.** Tam et al. "SceneMotifCoder: Example-driven Visual Program Learning for Generating 3D Object Arrangements". 3DV 2025 (oral). arXiv 2408.02211, https://arxiv.org/abs/2408.02211 . **Why:** learns reusable motif programs from one to three examples; precedent for owned motif expansions. **Cited in:** 01, 02, 03.
- **HSM 2025.** Pun, Tam, Wang, et al. "HSM: Hierarchical Scene Motifs for Multi-Scale Indoor Scene Generation". 3DV 2026. arXiv 2503.16848, https://arxiv.org/abs/2503.16848 . **Why:** hierarchical motif learning; cited with SceneMotifCoder. **Cited in:** 01, 02, 03.
- **HDSL 2026.** Li, L., Shen, C., Xie, S., Gu, C., et al. "HDSL: A Hierarchical Domain-Specific Language for Structured 3D Indoor Scene Generation and Localized Editing with LLM Agents". arXiv 2606.09738, https://arxiv.org/abs/2606.09738 (abstract and HTML read). **Why:** one LLM call per scene-tree node under bounded verification; a subtree rewrite with three-way merge used 4.1k vs 21.4k tokens and produced valid output 100% vs 50% of the time. Closest prior to typed per-role spec patches, and a Study 2 precedent for disjoint work units; baselines (full rewrite, flat generation) are not budget-matched. **Cited in:** 01, 02, 04, 08.
- **Agentic Designer 2026.** Yang, Z., Lin, H., Xu, Z., Li, H., et al. "Agentic Designer: Progressive Multi-Agent Collaboration for Structure-Aware Interior Layout Generation". IEEE TPAMI 48:14266–14280, 2026. DOI 10.1109/TPAMI.2026.3711762. arXiv 2607.20866, https://arxiv.org/abs/2607.20866 . **Why:** generator, evaluator and refiner agents that validate each object before it is committed (violation rate 16.85% vs 20.00% for the generator alone, at 2.2–2.4× latency; tokens "comparable" but unreported); the per-object precedent for Study 2's by-object conditions; its single-pass "Generator Only" arm is not budget-matched. **Cited in:** 02, 03, 08.
- **SAGE 2026.** Hongchi Xia, Xuan Li, Zhaoshuo Li, Qianli Ma, Jiashu Xu, Ming-Yu Liu, Yin Cui, Tsung-Yi Lin, Wei-Chiu Ma, Shenlong Wang, Shuran Song, Fangyin Wei. "SAGE: Scalable Agentic 3D Scene Generation for Embodied AI". arXiv 2602.10116, v2 20 Feb 2026; no venue stated. https://arxiv.org/abs/2602.10116 . **Why:** settle-in-the-loop precedent for the MA-static rung. **Cited in:** 01, 02, 07, 08.
- **SceneSmith 2026.** Nicholas Pfaff, Thomas Cohn, Sergey Zakharov, Rick Cory, Russ Tedrake. "SceneSmith: Agentic Generation of Simulation-Ready Indoor Scenes". ICML 2026 Spotlight (arXiv comments). arXiv 2602.09153, v2 30 May 2026. https://arxiv.org/abs/2602.09153 . **Why:** settle-in-the-loop precedent for the MA-static rung; also the closest multi-agent scene builder with a critic-free arm. **Cited in:** 01, 02, 07, 08.
- **PhyScensis 2026.** Yian Wang, Han Yang, Minghao Guo, Xiaowen Qiu, Tsun-Hsuan Wang, Wojciech Matusik, Joshua B. Tenenbaum, Chuang Gan. "PhyScensis: Physics-Augmented LLM Agents for Complex Physical Scene Arrangement". ICLR 2026 (arXiv comments). arXiv 2602.14968, v1 16 Feb 2026. https://arxiv.org/abs/2602.14968 . **Why:** settle-in-the-loop precedent for the MA-static rung. **Cited in:** 01, 02, 07, 08.

### 3.2 Engine-native and Unity agents

- **LLMR 2023.** De La Torre et al. "LLMR: Real-time Prompting of Interactive Worlds using Large Language Models". CHI 2024 (honourable mention). arXiv 2309.12276, https://arxiv.org/abs/2309.12276 . **Why:** the closest functional Unity agent: five modules writing runtime C#, an Inspector that applies compile and runtime rule checks, ablations against GPT-4 zero- and few-shot; no physics or motion checks. **Cited in:** 01, 02, 03, 04, 08.
- **SceneGenAgent 2024.** Xia et al. "SceneGenAgent: Precise Industrial Scene Generation with Coding Agent". ACL 2025. arXiv 2410.21909, https://arxiv.org/abs/2410.21909 . **Why:** the cleanest prior ladder of full agent vs "without agent" vs "without verification" (first-attempt success 81.0 / 73.5 / 77.0 with GPT-4o in Siemens Tecnomatix), not budget-matched. **Cited in:** 01, 02, 08.
- **Cutscene Agent 2026.** He et al. "Cutscene Agent: An LLM Agent Framework for Automated 3D Cutscene Generation". arXiv 2604.25318, submitted 28 April 2026 (preprint), https://arxiv.org/abs/2604.25318 (title, first author and date checked on the arXiv listing 2026-10-15). **Why:** an Unreal Engine director agent with specialist subagents through an embedded MCP server; a validation subagent scrubs the timeline for collisions at sampled keyframes and dispatches fixes (§3.3.2); timing synchronisation is checked on the final sequence record (§3.3.3) (re-checked in the HTML v1 on 2026-10-15), so the plan does **not** claim to be first to verify over time. No ablations, and no reported effect of the validation steps. **Cited in:** 01, 02, 03, 07, 08.
- **Unity AI MCP and Unity CLI pages** are listed with Unity tooling in [§6.5](#65-packages-importers-and-agent-tooling).

### 3.3 Simulation feedback and procedural sources

- **ProcTHOR 2022.** Deitke et al. † "ProcTHOR: Large-Scale Embodied AI Using Procedural Generation". NeurIPS 2022 (Outstanding Paper). arXiv 2206.06994, https://arxiv.org/abs/2206.06994 ; code https://github.com/allenai/procthor . **Why:** procedural AI2-THOR houses with rule checks; also the origin of the ProcTHOR-10K template pool ([§7.4](#74-templates-and-open-source-projects)). **Cited in:** 01, 02, 03, 05, 06, 08.
- **Infinigen Indoors 2024.** Raistrick et al. † "Infinigen Indoors: Photorealistic Indoor Scenes using Procedural Generation". CVPR 2024. arXiv 2406.11824, https://arxiv.org/abs/2406.11824 ; code https://github.com/princeton-vl/infinigen . **Why:** a procedural generator with a constraint language and solver, no LLM; the deterministic-layer precedent. **Cited in:** 02, 08.
- **RoboGen 2023.** Wang et al. † "RoboGen: Towards Unleashing Infinite Data for Automated Robot Learning via Generative Simulation". ICML 2024. arXiv 2311.01455, https://arxiv.org/abs/2311.01455 . **Why:** generative simulation with push-apart collision resolution and skill-success feedback; measures policy success over time, not scene validity. **Cited in:** 01, 02, 08.
- **Eureka 2023.** Ma et al. † "Eureka: Human-Level Reward Design via Coding Large Language Models". ICLR 2024. arXiv 2310.12931, https://arxiv.org/abs/2310.12931 . **Why:** best-of-16 evolutionary code search with textual reflection; precedent for evolution with execution feedback. Iterations per run were ambiguous in the HTML read **[to verify]**. **Cited in:** 01, 02, 08.
- **Voyager 2023.** Wang et al. † "Voyager: An Open-Ended Embodied Agent with Large Language Models". arXiv 2305.16291, https://arxiv.org/abs/2305.16291 ; project page https://voyager.minedojo.org/ . **Why:** ablations of feedback types (removing self-verification cut discovered items by 73%); cited as an ablation precedent. **Cited in:** 02.

### 3.4 Driving-scenario generation

- **ChatScene 2024.** Jiawei Zhang, Chejian Xu, Bo Li. "ChatScene: Knowledge-Enabled Safety-Critical Scenario Generation for Autonomous Vehicles". CVPR 2024, pp. 15459–15469 (page numbers from the search summary of the CVF page, **[secondary]**). arXiv 2405.14062, https://arxiv.org/abs/2405.14062 ; https://openaccess.thecvf.com/content/CVPR2024/html/Zhang_ChatScene_Knowledge-Enabled_Safety-Critical_Scenario_Generation_for_Autonomous_Vehicles_CVPR_2024_paper.html . **Why:** driving-scenario precedent for simulation feedback over time (RK15). **Cited in:** 01, 02, 08.
- **LCTGen 2023.** Shuhan Tan, Boris Ivanovic, Xinshuo Weng, Marco Pavone, Philipp Krähenbühl. "Language Conditioned Traffic Generation". CoRL 2023, PMLR 229:2714–2752. arXiv 2307.07947, https://arxiv.org/abs/2307.07947 ; https://proceedings.mlr.press/v229/tan23a.html . **Why:** cited only if space allows; not a verifier. **Cited in:** 01, 02, 08.

---

## 4. Multi-agent systems and single-agent failure

Sources for the "why multi-agent" argument and its counter-evidence. The mechanism-by-mechanism synthesis is in [04](04_single_agent_failure_modes_and_ablations.md); facts come from [single_agent_failure_theory](research/notes/single_agent_failure_theory.md) §1 and [gap_org_structures](research/notes/gap_org_structures.md) §1–§2 unless noted.

### 4.1 Organisation and scaling studies

- **Kim et al. 2025.** Kim et al. (Google Research, Google DeepMind and MIT). "Towards a Science of Scaling Agent Systems". arXiv 2512.08296; v1 9 Dec 2025, **v3 8 Apr 2026 is the version cited** (https://arxiv.org/abs/2512.08296 ; https://arxiv.org/html/2512.08296v3). Google Research blog (reports an earlier 180-configuration version): https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/ . In-text form: "Kim et al. 2025 (arXiv v3, April 2026)".
  - **Why cited:** 260 configurations over six benchmarks at matched reasoning-token budgets; multi-agent gains on decomposable tasks (Finance-Agent +80.8% centralised) but −39% to −70% on the sequential PlanCraft, negative returns once a single agent exceeds about 45% success, and trace-level error amplification of 17.2× for independent agents. It is a prior and a moderator, not a direct test, because it did not test embodied, multimodal or real-feedback settings.
  - **Cited in:** 01, 02, 03, 04, 06, 08.
- **Tran & Kiela 2026.** Tran and Kiela. "Single-Agent LLMs Outperform Multi-Agent Systems on Multi-Hop Reasoning Under Equal Thinking Token Budgets". arXiv 2604.02460, April 2026 (preprint). https://arxiv.org/abs/2604.02460 ; https://arxiv.org/html/2604.02460v2 . **Why:** one of only two budget-matched comparisons; single agents match or beat five multi-agent topologies from 500 to 10k thinking tokens; tools and vision out of scope. **Cited in:** 01, 02, 03, 04, 06, 08.
- **Cemri et al. 2025** (MAST, Multi-Agent System failure Taxonomy). Cemri et al. "Why Do Multi-Agent LLM Systems Fail?". NeurIPS 2025 (Datasets & Benchmarks; the venue is not confirmed by the arXiv record, an open item of the S3-B38 memo). arXiv 2503.13657v3 (26 Oct 2025), https://arxiv.org/abs/2503.13657 ; https://arxiv.org/html/2503.13657v3 . **Why:** 14 failure modes in 3 categories from more than 1,600 traces of seven open-source systems (failure rates 41% to 86.7%); the plan codes every run's failures with MAST in offline study O5 and monitors inter-agent failure codes. **Cited in:** 01, 02, 04, 06, 07, 08.
- **MineCollab 2025.** White et al. "Collaborating Action by Action: A Multi-agent LLM Framework for Embodied Reasoning" (MINDcraft/MineCollab). arXiv 2504.17950, https://arxiv.org/abs/2504.17950 . **Why:** going from 2 to 5 Minecraft agents cut success from up to 90% to below 30%, with agents undoing each other's builds; hierarchies lose on shared state. **Cited in:** 02, 04.
- **S-Agents 2024.** "S-Agents: Self-organizing Agents in Open-ended Environments". ICLR 2024 Workshop on LLM Agents. arXiv 2402.04578, https://arxiv.org/abs/2402.04578 . **Why:** tree vs graph vs chain organisation (7.5 vs 9.3 vs 29.0 minutes; graphs produced command cycles); not budget-controlled. **Cited in:** 02.
- **CraftUtopia 2026.** Fu, W., Li, H., Ren, S., Xing, C., Chen, Y., Chu, C., Wang, Z., Hu, S. "CraftUtopia: A LLM-based Multi-Agent System for Collaborative Construction in Minecraft". AAMAS 2026, Demonstration Track, 3 pp. DOI 10.65109/PUIJ7087. **Why:** a manager–foreman–worker hierarchy over spatially disjoint regions with 100% success over 3 builds × 5 trials (tiny sample); hierarchies win on disjoint work units; compared with MINDcraft and across 1, 3 and 6 workers; no single-agent arm with the same tools. **Cited in:** 02, 04.
- **TalkHier 2025.** "Talk Structurally, Act Hierarchically: A Collaborative Framework for LLM Multi-Agent Systems". arXiv 2502.11098, https://arxiv.org/abs/2502.11098 . **Why:** supervisor plus evaluation team (87.21 with evaluators, 76.15 without); in-loop verification is the largest component effect. **Cited in:** spine §S9 and [gap_org_structures](research/notes/gap_org_structures.md) §2; not cited by name in 01 to 08.
- **Magentic-One 2024.** "Magentic-One: A Generalist Multi-Agent System for Solving Complex Tasks". arXiv 2411.04468, https://arxiv.org/abs/2411.04468 . **Why:** a ledger-based orchestrator; replacing it with a plain group chat cost 31% on GAIA. **Cited in:** spine §S9 and [gap_org_structures](research/notes/gap_org_structures.md) §2; not cited by name in 01 to 08.
- HDSL and Agentic Designer, also used as organisation evidence, are in [§3.1](#31-layout-and-scene-generators).

### 4.2 Verification and self-correction

- **Huang et al. 2023.** Huang et al. "Large Language Models Cannot Self-Correct Reasoning Yet". ICLR 2024. arXiv 2310.01798, https://arxiv.org/abs/2310.01798 . **Why:** intrinsic self-correction without external feedback does not reliably help and can degrade reasoning; the verification-gap mechanism. **Cited in:** 01, 02, 04.
- **Stechly et al. 2024.** Stechly, Valmeekam and Kambhampati. "On the Self-Verification Limitations of LLMs on Reasoning and Planning Tasks". arXiv 2402.08115, https://arxiv.org/abs/2402.08115 . **Why:** self-critique collapses where a sound external verifier helps; supports byte-recomputed gates over self-assessment. **Cited in:** 01, 02, 04.
- **Gou et al. 2023** (CRITIC). Gou et al. "CRITIC: Large Language Models Can Self-Correct with Tool-Interactive Critiquing". ICLR 2024. arXiv 2305.11738, https://arxiv.org/abs/2305.11738 . **Why:** tool-grounded critique works; the reason grounding is treated as a tool property that S\* also receives. **Cited in:** 01, 02, 04.
- **Panickssery et al. 2024** (self-preference) is listed with judge biases in [§5.1](#51-evaluation-practice-and-judge-bias). **Cited in:** 04, 06.

### 4.3 Compounding errors and long contexts

- **Sinha et al. 2025.** Sinha et al. "The Illusion of Diminishing Returns". ICLR 2026. arXiv 2509.09677, https://arxiv.org/abs/2509.09677 . **Why:** long-task failures are execution failures with a self-conditioning effect (models err more when their context holds their own earlier errors) that scaling does not remove; supports immutable candidates and short role contexts. **Cited in:** 04.
- **Liu et al. 2023.** Liu et al. "Lost in the Middle". TACL. arXiv 2307.03172, https://arxiv.org/abs/2307.03172 . **Why:** information in the middle of long inputs is used poorly; one reason a single long context may forget constraints. **Cited in:** 04.
- **Chroma 2025.** Chroma. "Context Rot". Technical report, July 2025. https://www.trychroma.com/research/context-rot . **Why:** across 18 models, reliability falls as input length grows even on simple tasks, and one topically related distractor lowers accuracy. **Cited in:** 04.

### 4.4 Sampling, selection and debate

- **Brown et al. 2024** (Large Language Monkeys). Brown et al. "Large Language Monkeys" (full title "Large Language Monkeys: Scaling Inference Compute with Repeated Sampling"). arXiv 2407.21787, https://arxiv.org/abs/2407.21787 . **Why:** coverage grows log-linearly with samples, but without an automatic verifier voting plateaus; supports branching with verified selection. **Cited in:** 02, 04.
- **Snell et al. 2024.** Snell et al. "Scaling LLM Test-Time Compute Optimally can be More Effective than Scaling Model Parameters". arXiv 2408.03314, https://arxiv.org/abs/2408.03314 . **Why:** compute-optimal allocation beats best-of-N by more than 4×; the best use of test-time compute depends on difficulty. **Cited in:** 04.
- **Chen et al. 2024.** Chen et al. "Are More LLM Calls All You Need? Towards Scaling Laws of Compound Inference Systems". arXiv 2403.02419, https://arxiv.org/abs/2403.02419 . **Why:** unverified voting is non-monotone in the number of calls; counter-evidence to "more agents is better". **Cited in:** 04.
- **Liang et al. 2023.** Liang et al. "Encouraging Divergent Thinking in Large Language Models through Multi-Agent Debate". EMNLP 2024. arXiv 2305.19118, https://arxiv.org/abs/2305.19118 . **Why:** "degeneration of thought": a confident single context re-emits the same idea under reflection; debate counters it but needs a fair judge. **Cited in:** 04.
- **Smit et al. 2023.** Smit et al. "Should we be going MAD?". arXiv 2311.17371, https://arxiv.org/abs/2311.17371 . **Why:** multi-agent debate does not reliably beat simpler prompting such as self-consistency. **Cited in:** 02.
- **Choi et al. 2025.** Choi, Zhu and Li. "Debate or Vote". NeurIPS 2025. arXiv 2508.17536, https://arxiv.org/abs/2508.17536 . full title "Debate or Vote: Which Yields Better Decisions in Multi-Agent Large Language Models?", NeurIPS 2025 Spotlight; claim confirmed in the abstract, body not read. **Why:** majority voting accounts for most gains attributed to multi-agent debate; the plan's ranker compares measured evidence instead of debating. Confirm before the paper cites it (owner OP, before the related-work section is drafted). **Cited in:** 02, 04.

### 4.5 Spatial and visual perception

- **SpatialEval 2024.** Wang et al. "Is A Picture Worth A Thousand Words? Delving Into Spatial Reasoning for Vision Language Models". NeurIPS 2024. arXiv 2406.14852, https://arxiv.org/abs/2406.14852 . **Why:** competitive models can fall below random on spatial reasoning, and VLMs rely less on images when text clues are present; the reason the vision critic stays frame-first. **Cited in:** 01, 04.
- **BLINK 2024.** Fu et al. "BLINK: Multimodal Large Language Models Can See but Not Perceive". ECCV 2024. arXiv 2404.12390, https://arxiv.org/abs/2404.12390 . **Why:** GPT-4V scored 51.26% against 95.70% for humans on classic perception tasks; vision alone is a weak verifier. **Cited in:** 01, 04.
- **Shadows Don't Lie 2023.** Sarkar et al. "Shadows Don't Lie and Lines Can't Bend!". arXiv 2311.17138, https://arxiv.org/abs/2311.17138 . **Why:** generated images violate shadow and projective geometry that geometric checks detect; supports computed shadow metrics over visual judgement. **Cited in:** 04.

### 4.6 Practitioner reports and supporting agent work

- **Anthropic 2025.** Anthropic. "How we built our multi-agent research system" (†title; URL slug "built-multi-agent-research-system"). https://www.anthropic.com/engineering/built-multi-agent-research-system . **[secondary]** in the organisation note. **Why:** a multi-agent research system beat a single agent by 90.2% on an internal evaluation at about 15× the tokens of chat; token usage explained about 80% of BrowseComp variance; shared-context tasks were judged unsuitable. **Cited in:** 04.
- **Anthropic 2024.** Anthropic. "Building effective agents". https://www.anthropic.com/research/building-effective-agents . **Why:** advice to use the simplest workable design. **Cited in:** 04.
- **Cognition 2025.** Cognition. "Don't Build Multi-Agents". https://cognition.com/blog/dont-build-multi-agents . **Why:** parallel agents make conflicting implicit decisions; argues for single-threaded agents. **Cited in:** 04.
- **PaperQA2 2024.** "Language agents achieve superhuman synthesis of scientific knowledge". arXiv 2409.13740, https://arxiv.org/abs/2409.13740 ; https://arxiv.org/html/2409.13740v2 . **Why:** the citation-grounded literature agent underlying Robin's Crow; analogy for the cited asset and template scouts. **Cited in:** 02.
- **BixBench 2025.** "BixBench: a Comprehensive Benchmark for LLM-based Agents in Computational Biology". arXiv 2503.00096, https://arxiv.org/abs/2503.00096 . **Why:** Robin's Finch scored 22.8 ± 1.7% against 1.6 ± 1.2% for the bare model; evidence that tool-equipped harnesses, not more agents, carry the gain. **Cited in:** 02, 04.

---

## 5. Evaluation methodology, language-model judges and statistics

Facts come from [evaluation_methodology](research/notes/evaluation_methodology.md) §3–§5 unless noted. The protocol itself is in [06](06_evaluation_protocol.md).

### 5.1 Evaluation practice and judge bias

- **Kapoor et al. 2024.** Kapoor et al. "AI Agents That Matter". TMLR 2025. arXiv 2407.01502, https://arxiv.org/abs/2407.01502 ; https://arxiv.org/html/2407.01502v1 ; project page https://agents.cs.princeton.edu/ . The HumanEval retry detail is **[secondary]** (project page and a Princeton summary). **Why:** simple retry and escalation baselines matched complex agents at a fraction of the cost; jointly report cost and accuracy and keep holdout sets. Motivates B×3, the Pareto plots, matched caps and dollar reporting. **Cited in:** 01, 02, 04, 06, 08.
- **Miller 2024.** Miller. "Adding Error Bars to Evals". arXiv 2411.00640, https://arxiv.org/abs/2411.00640 . **Why:** when evaluation items are not independent, use clustered errors at the cluster level; the reason the unit of analysis is the task block, not the run. **Cited in:** 06.
- **Wang et al. 2024** (position bias). Wang et al. "Large Language Models are not Fair Evaluators". ACL 2024 (long papers). https://aclanthology.org/2024.acl-long.511 . **Why:** LLM judge rankings can be changed by reordering candidates; the plan always judges both orders, reports order consistency and tests that the reversed order really swaps sides. Not to be confused with SpatialEval (also Wang et al. 2024). **Cited in:** 06.
- **Panickssery et al. 2024** (self-preference). Panickssery, Bowman and Feng. "LLM Evaluators Recognize and Favor Their Own Generations". NeurIPS 2024. https://papers.nips.cc/paper_files/paper/2024/hash/7f1f0218e45f5414c79c0679633e47bc-Abstract-Conference.html ; arXiv 2404.13076, https://arxiv.org/abs/2404.13076 . **Why:** self-recognition raises self-preference; generator, critics and ranker share one model family, so offline study O3 re-judges with a second family (Claude Haiku 5.5). **Cited in:** 04, 06.
- **Robin's BTL judging procedure** and **Co-Scientist's Elo auto-evaluation** are described in their Nature entries ([§1](#1-the-three-nature-papers)); the plan adopts BTL with a 10,000-permutation test for human pairwise preferences (Robin's method) and uses Elo only as Co-Scientist's terminology.

### 5.2 Motion metric sources

- **GMD 2023** (Guided Motion Diffusion). Karunratanakul et al. "Guided Motion Diffusion for Controllable Human Motion Synthesis". arXiv 2305.12577, https://arxiv.org/abs/2305.12577 ; HTML https://arxiv.org/html/2305.12577 §6.1. **Why:** source of the foot-skating definition (2.5 cm per frame), normalised in the plan to 0.5 m/s by assuming the 20 fps of the HumanML3D text-to-motion dataset; that frame rate is recalled **[to verify]**. **Cited in:** 01, 05. Note: [gap_motion_metrics](research/notes/gap_motion_metrics.md) §2.4.

### 5.3 Statistical methods

The research notes name these methods but, except where stated, do not record their original publications. Bibliographic details marked † are supplied from the public record and carry no URL; confirm them before the paper is submitted.

| Label | Reference | Use in the plan | Cited in |
|---|---|---|---|
| **Holm** | † Holm, S. (1979). "A simple sequentially rejective multiple test procedure". *Scandinavian Journal of Statistics* 6:65–70 | Step-down familywise control over the two confirmatory tests C1 and C2 at α = 0.05 (key decision KD1) | 01, 02, 04, 06, 07, 08 |
| **Newcombe 1998** | Newcombe, R. G. (1998). "Improved confidence intervals for the difference between binomial proportions based on paired data". *Statistics in Medicine* 17:2635–2650 (journal and pages as given in the review of 06; † title) | Paired risk-difference interval, method 10, for C1 and C2 and secondary paired contrasts | 01, 06, 08 |
| **Wilson 1927** | † Wilson, E. B. (1927). "Probable inference, the law of succession, and statistical inference". *Journal of the American Statistical Association* 22:209–212 | Score interval for single proportions (burn-in rates, gap prevalence, a cell's DVC) | 01, 05, 06, 08 |
| **Bradley & Terry 1952** | Bradley, R. A. and Terry, M. E. (1952), cited as reference 54 in Robin; † "Rank analysis of incomplete block designs: I. The method of paired comparisons", *Biometrika* 39:324–345. Luce's extension is not separately sourced in the notes | BTL ranking of candidates and of human pairwise preferences | 01, 02, 03, 04, 06, 08 |
| **McNemar** | † McNemar, Q. (1947). "Note on the sampling error of the difference between correlated proportions or percentages". *Psychometrika* 12:153–157 | The exact sign test on discordant blocks equals the exact McNemar test | 01, 06 |
| **Cohen's κ** | † Cohen, J. (1960). "A coefficient of agreement for nominal scales". *Educational and Psychological Measurement* 20:37–46 | Pairwise rater agreement; the per-gate acceptance rule requires κ ≥ 0.6 | 01, 04, 05, 06, 07, 08 |
| **Krippendorff's α** | † Krippendorff, K. *Content Analysis: An Introduction to Its Methodology* (Sage; edition to verify). The thresholds used (α ≥ 0.80 reliable, 0.667 to 0.80 tentative) are recalled in the note **[to verify]** | Ordinal inter-rater reliability for the human rating sessions | 01, 06, 07 |

Methods named in [06](06_evaluation_protocol.md) without a separate citation (standard textbook methods; add citations only if the venue expects them): exact sign test, Cliff's δ, Wilcoxon signed-rank test, cluster bootstrap with percentile intervals, and a Dirichlet(1, 1, 1, 1) posterior over paired outcomes.

### 5.4 Preregistration and release formats

| Item | Source | Use | Cited in |
|---|---|---|---|
| **OSF** preregistration | Named in the evaluation note §4.3 (OSF registration, Zenodo deposit or signed git tag); no URL recorded | Host for Prereg-1 and Prereg-2 together with an anonymised deposit and a signed tag | 01, 06, 07 |
| **Croissant** metadata and RAI (responsible-AI) fields | Required by the NeurIPS 2026 Evaluations & Datasets call, https://neurips.cc/Conferences/2026/CallForEvaluationsDatasets (V) | Needed only for the NeurIPS fallback route | 08 |

---

## 6. Unity documentation, packages and tools

All pages are for Unity 6.3 LTS (6000.3) and URP 17.3 unless stated; most were fetched on 2026-10-15. For pages the motion-metrics note lists in short form, the note defines the prefix as https://docs.unity3d.com/6000.3/Documentation, and the full URL is written out here. Unity facts in the plan should be checked against [unity_mechanics](research/notes/unity_mechanics.md), [gap_motion_metrics](research/notes/gap_motion_metrics.md), [gap_robot_drivers](research/notes/gap_robot_drivers.md) and [gap_unity_throughput](research/notes/gap_unity_throughput.md).

### 6.1 Rendering and shadows

| Page | URL | What the plan uses it for | Cited in |
|---|---|---|---|
| URP Asset (Max Distance, cascades, Last Border) | https://docs.unity3d.com/6000.3/Documentation/Manual/urp/universalrp-asset.html | Max Distance is "the maximum distance from the Camera at which Unity renders the shadows": shadow loss is camera-relative, so a robot can lose its shadow mid-episode | 01, 03, 04, 05, 07, 08 |
| `UniversalRenderPipelineAsset` API (URP 17.3) | https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@17.3/api/UnityEngine.Rendering.Universal.UniversalRenderPipelineAsset.html | Runtime shadow-distance override without persisting (spike S-URP) | 03 |
| URP `Shadows.hlsl` (Unity-Technologies/Graphics repository) | **URL not recorded [to verify]**; fetched 2026-10-15 by the feasibility review of spine v1 | Shadow fade is 0 near the camera and 1 at or beyond Max Distance; the DM1 shadow metric applies the fade | 03, 05 |
| Render Objects renderer feature | https://docs.unity3d.com/6000.3/Documentation/Manual/urp/renderer-features/renderer-feature-render-objects.html | The ShadowProbe route (spike S-PROBE) under URP | 05 |
| `Camera.SetReplacementShader` | https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Camera.SetReplacementShader.html | Replacement shaders do not work under URP (forum and issue-tracker evidence **[secondary]**), hence the Render Objects route | via 05 |
| `Light.shadows`; `Rendering.ShadowCastingMode` | https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Light-shadows.html ; https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Rendering.ShadowCastingMode.html | Per-light and per-renderer shadow flags owned by the lighting service | via 03, 05 |

### 6.2 Physics and robots

| Page | URL | What the plan uses it for | Cited in |
|---|---|---|---|
| Physics settings reference (Enhanced Determinism wording) | https://docs.unity.com/en-us/engine/6000.3/manual/unity-editor/editor-settings-reference/comp-manager-group/class-physics-manager | Frozen global physics settings and determinism for replays | 03, 05, 06 |
| `Physics.ComputePenetration` | https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Physics.ComputePenetration.html | Owned per-step penetration queries with explicit poses (kinematic pairs raise no callbacks) | 03, 05 |
| `Physics.SyncTransforms` | https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Physics.SyncTransforms.html | Pose synchronisation before queries | 03, 05 |
| `Physics.ContactEvent` | https://docs.unity.com/en-us/engine/6000.3/script-reference/unityengine/physics/contactevent | Contact pairs per step; wheel grounding for the ArticulationBody drive | 05 |
| `PhysicsMaterial` (friction, `frictionCombine`) | https://docs.unity3d.com/6000.3/Documentation/ScriptReference/PhysicsMaterial.html (path recorded in the Unity mechanics note; full URL formed from the 6000.3 base) | PhysX combines friction by `Average` by default; the template fixes `Minimum` on wheel and ground materials | 03, 05 |
| ArticulationBody (Manual; Scripting API; `ArticulationDrive`) | https://docs.unity3d.com/6000.3/Documentation/Manual/class-ArticulationBody.html ; https://docs.unity3d.com/6000.3/Documentation/ScriptReference/ArticulationBody.html ; https://docs.unity3d.com/6000.3/Documentation/ScriptReference/ArticulationDrive.html | The Jackal's skid-steer drive and the Unitree PD hold | 01, 03, 05 |
| WheelCollider (Manual; tutorial; `GetGroundHit`; `ConfigureVehicleSubsteps`) | https://docs.unity3d.com/6000.3/Documentation/Manual/class-WheelCollider.html ; https://docs.unity3d.com/6000.3/Documentation/Manual/WheelColliderTutorial.html ; https://docs.unity3d.com/6000.3/Documentation/ScriptReference/WheelCollider.GetGroundHit.html ; https://docs.unity3d.com/6000.3/Documentation/ScriptReference/WheelCollider.ConfigureVehicleSubsteps.html | The WheelCollider fallback drive (smoke test T6, only if T4 fails) and per-wheel grounding | 01, 03, 05, 07 |
| Wheel colliders sleeping by default (Unity Discussions) | https://discussions.unity.com/t/wheel-colliders-are-sleeping-by-default-until-disable-enable/1658119 | The "toggle `enabled` after build" workaround in T6 | 05 |
| Ragdoll Wizard | https://docs.unity3d.com/6000.3/Documentation/Manual/wizard-RagdollWizard.html | Still documented for 6000.3; whether its arm slots end at the elbow is open **[to verify]**; ragdoll falls are cut in core (build cut BC4) | 05 |
| `Rigidbody.linearVelocity` rename in Unity 6 | https://uhiyama-lab.com/en/notes/unity/unity6-api-migration-guide/ **[secondary; third-party page]** | API names for telemetry | 05 |

### 6.3 Navigation, animation and time

| Page | URL | What the plan uses it for | Cited in |
|---|---|---|---|
| NavMeshSurface (AI Navigation 2.0) | https://docs.unity3d.com/Packages/com.unity.ai.navigation@2.0/manual/NavMeshSurface.html | Scene-level bake as a deterministic build phase; AI Navigation 2.0.16 pinned | 03, 05 |
| `NavMeshAgent.isPathStale` | https://docs.unity3d.com/6000.3/Documentation/ScriptReference/AI.NavMeshAgent-isPathStale.html | `isPathStale` ignores collider changes, so an owned blocked(t) test is needed | 03, 05 |
| `NavMeshObstacle.carving` | https://docs.unity3d.com/6000.3/Documentation/ScriptReference/AI.NavMeshObstacle-carving.html | A mover without carving leaves a "free" corridor; seeded defects use this | 03, 04, 05, 07 |
| `NavMesh.CalculatePath` | https://docs.unity3d.com/6000.3/Documentation/ScriptReference/AI.NavMesh.CalculatePath.html | Path corners at t = 0 | 05 |
| `Animator.GetBoneTransform` | https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Animator.GetBoneTransform.html | Foot and hand tracks for foot skating and limb penetration | 05 |
| `Time.captureDeltaTime` | https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Time-captureDeltaTime.html | Fixed capture stepping (spike S-STEP) | 01, 03, 05, 07 |

### 6.4 Editor, batch jobs and tests

| Page | URL | What the plan uses it for | Cited in |
|---|---|---|---|
| Editor command-line arguments | https://docs.unity3d.com/6000.3/Documentation/Manual/EditorCommandLineArguments.html | Fenced batch launches | via 03 |
| Configurable Enter Play Mode; domain reloading | https://docs.unity3d.com/6000.3/Documentation/Manual/configurable-enter-play-mode.html ; https://docs.unity3d.com/6000.3/Documentation/Manual/domain-reloading.html | Job timing model | via 03, 06 |
| Test Framework command line | https://docs.unity.com/en-us/engine/6000.3/manual/programming-environment/test-framework-introduction/reference-command-line | EditMode and PlayMode test launches, NUnit XML results | 03 |
| Shader compilation; `ShaderVariantCollection.WarmUp` | https://docs.unity3d.com/6000.3/Documentation/Manual/shader-compilation.html ; https://docs.unity3d.com/6000.3/Documentation/ScriptReference/ShaderVariantCollection.WarmUp.html | The mandatory warm, shader-complete Library snapshot | 03 |
| UnityYAML (scene file format) | https://docs.unity3d.com/Manual/UnityYAML.html | A scene is one YAML document; direct YAML writes are forbidden; iTHOR rooms are read, never written | 03, 05 |

### 6.5 Packages, importers and agent tooling

| Item | URL | What the plan uses it for | Cited in |
|---|---|---|---|
| Unity CLI and Pipeline package (replaces the MCP server) | https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli ; release notes https://docs.unity.com/en-us/unity-cli/release-notes ; technical walkthrough (13 Aug 2026) https://unity.com/resources/unity-pipeline-cli-technical-walkthrough ; beginner's guide (17 Sep 2026, **[secondary]**) https://unity.com/resources/a-beginners-guide-to-unity-cli-and-the-pipeline-package | Beta 1.0.0-beta.13 (7 Oct 2026); `unity eval` to be treated "like remote code execution"; **not adopted** | 03 |
| Unity AI MCP blog (11 May 2026) | https://unity.com/blog/unity-ai-mcp-how-to-get-started | The older AI Assistant MCP server, now deprecated | 03 |
| Quick Search Asset Store provider | https://docs.unity3d.com/Packages/com.unity.quicksearch@3.0/manual/search-asset-store.html | The `store:` search tokens the Asset Scout writes for a human to run | 03, 05 |
| URDF-Importer | https://github.com/Unity-Technologies/URDF-Importer ; OpenUPM https://package.openupm.com/com.unity.robotics.urdf-importer ; v0.5.2 tarball https://codeload.github.com/Unity-Technologies/URDF-Importer/tar.gz/refs/tags/v0.5.2 ; fork https://github.com/hijimasa/URDF-Importer/commits/dev-hijimasa | Offline Jackal import (smoke tests T1–T3), v0.5.2 pinned; the fork is the fallback | 01, 03, 05 |
| Unity Robotics Hub; Nav2-SLAM example | https://github.com/Unity-Technologies/Unity-Robotics-Hub ; https://github.com/Unity-Technologies/Robotics-Nav2-SLAM-Example ; `AGVController.cs` https://raw.githubusercontent.com/Unity-Technologies/Robotics-Nav2-SLAM-Example/main/Nav2SLAMExampleProject/Assets/Scripts/AGVController.cs | Reference drive parameters, re-implemented not imported | 05 |
| ML-Agents | https://github.com/Unity-Technologies/ml-agents ; releases https://github.com/Unity-Technologies/ml-agents/releases ; examples https://docs.unity3d.com/Packages/com.unity.ml-agents@4.0/manual/Learning-Environment-Examples.html ; 6000.3 package page https://docs.unity3d.com/6000.3/Documentation/Manual/com.unity.ml-agents.html | Walker ragdoll and policy (exploratory only, EXT-4); 4.1.0 released for 6000.3 | 01, 05, 07, 08 |
| glTFast 6.0.1 | Manual read (index, installation) per the Unity mechanics note; **URL not recorded** | Only if glTF import is preferred | 05 |
| `unityparser` (Unity YAML parser) | https://github.com/socialpoint-labs/unity-yaml-parser ; PyPI https://pypi.org/pypi/unityparser/json | Cross-check for the owned template extractor; its YAML writer is banned | 03 |

### 6.6 Language-model services

| Page | URL | What the plan uses it for | Cited in |
|---|---|---|---|
| DeepSeek pricing | https://api-docs.deepseek.com/quick_start/pricing | Locked peak rates for the API budget; context and output limits | 03, 06, 07 |
| DeepSeek thinking mode | https://api-docs.deepseek.com/guides/thinking_mode | Reasoning must be passed back; forced tool choice is rejected, so tool choice is `auto` | 03 |
| DeepSeek updates; Anthropic-format API; vision; token usage; rate limits; KV cache; chat completion | https://api-docs.deepseek.com/updates ; https://api-docs.deepseek.com/guides/anthropic_api ; https://api-docs.deepseek.com/guides/vision ; https://api-docs.deepseek.com/quick_start/token_usage ; https://api-docs.deepseek.com/quick_start/rate_limit ; https://api-docs.deepseek.com/guides/kv_cache ; https://api-docs.deepseek.com/api/create-chat-completion | `deepseek-flash` served as DeepSeek-V4.1-Flash since 2026-09-10; image limits; no seed parameter, so model outputs are not replayable | 01, 02, 03, 04, 06, 07, 08 |
| Claude pricing; models overview; vision | https://platform.claude.com/docs/en/about-claude/pricing ; https://platform.claude.com/docs/en/about-claude/models/overview ; https://platform.claude.com/docs/en/build-with-claude/vision | Cost of the second-family judge and of extension EXT-0 (Claude Haiku 5.5) | 01, 03, 06, 07, 08 |

Third-party reports of DeepSeek image-token billing (https://runtimewire.com/article/deepseek-v4-flash-vision-api-image-billing ; https://ecorpit.com/deepseek-v4-flash-vision-exp-image-token-billing-peak-window-2026/) are **[secondary]** and not relied on.

### 6.7 Worker operations

| Page | URL | Use | Cited in |
|---|---|---|---|
| Windows Update restart behaviour; managing updates | https://learn.microsoft.com/en-us/windows/deployment/update/waas-restart ; https://support.microsoft.com/en-us/windows/manage-updates-in-windows-643e9ea7-3cf6-7da6-a25c-95d4f7f099fe | Update pauses from Mon 30 Nov and Mon 4 Jan (operator decision OD-8); superseded when DEC-14 retired the Windows worker, and kept as the origin of the maintenance-window dates | 06, 07 |
| `powercfg`; Windows Security exclusions; WSL configuration | https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/powercfg-command-line-options ; https://support.microsoft.com/en-us/windows/add-an-exclusion-to-windows-security-811816c0-4dfd-af4a-47e4-c301afe13b26 ; https://learn.microsoft.com/en-us/windows/wsl/wsl-config | Power and sleep off, Defender folder exclusions, WSL memory cap of 4 GB (OD-8 as first drafted); superseded by the Ubuntu settings of OD-8 (DEC-14) | 07 |
| `nvidia-smi` | https://docs.nvidia.com/deploy/nvidia-smi/index.html | Thermal and power logging during unattended runs | via 07 |
| SceneLab Linux worker setup and operator guide | Repository files `docs/linux_setup.md` and `docs/operator_guide.md` (not URLs; read at the commit in §9.3) | The Ubuntu unattended settings of OD-8, the runtime-lock re-run and the X11 session ([00 §3.3](00_stage2_reconciliation.md#33-linux-worker-operations)) | 00, 07 |
| Lenovo Legion operation modes | https://download.lenovo.com/pccbbs/pubs/legion5_15/html_en/EN/intro_operation_mode_legion.html | The worker laptop's performance mode | 07 |

---

## 7. Assets, robots and licences

Licence policy is key decision KD9 (Tier 1 permissive, Tier 2 UCL inside the Unity bundle only, Tier 3 excluded); see [05 §6](05_environments_assets_and_benchmarks.md#6-assets-licences-and-exclusions) and [03 §11](03_agent_architecture.md#11-asset-template-and-open-source-scouts-asset-admission). Facts come from [assets_robots_environments](research/notes/assets_robots_environments.md), [gap_robot_drivers](research/notes/gap_robot_drivers.md) and [gap_template_learning](research/notes/gap_template_learning.md) unless noted.

### 7.1 Licences and terms

| Item | URL | What the plan relies on | Cited in |
|---|---|---|---|
| Unity Asset Store Terms of Service and EULA (updated 4 Dec 2024) | https://unity.com/legal/as-terms | Distribution only "as incorporated and embedded" (§2.2.1(b)); no automated access (§3.3); no gathering for datasets or AI inputs (§3.8(v)); no use "as inputs for artificial intelligence or machine learning model programs" (§2.2.1.1(g)). Agents never query the Store. Treating a vision critic viewing renders as covered is the conservative reading, not settled law | 01, 02, 03, 05, 06, 08 |
| Unity support article on Asset Store assets with other engines; Unity forum thread on EULA sharing | https://support.unity.com/hc/en-us/articles/34387186019988-Can-I-use-assets-from-the-Asset-Store-with-other-engines ; https://forum.unity.com/threads/where-does-asset-store-eula-specifically-allow-sharing-with-others-who-have-licenses.582505/ | Supporting reading of the EULA restrictions | via 05 |
| Unity Companion License | https://unity.com/legal/licenses/unity-companion-license | Tier 2 (v1.4, no AI-input clause) | 01, 03, 05, 06, 07, 08 |
| Unity plans (Personal eligibility) | https://unity.com/products | "For gaming and entertainment applications only"; "Industry customers may not use Unity Personal" (fetched 2026-10-15; no delivered research note records this, the source is [spine v2](research/design_history/spine_v2.md) §S1.7 and §S9). Basis of OD-5, a licence plan for every machine by gate G0 | 01, 07, 08 |
| Quaternius licence | https://quaternius.com/license.html | Forbids standalone redistribution, so excluded (the Unity mechanics note's "CC0" claim is superseded) | 01, 03, 05 |
| Mixamo FAQ (Adobe Community copy) | **URL not fully recorded** (community.adobe.com, post m-p/13234775) **[moderate confidence]** | Raw character and animation files cannot be redistributed; ML-training exclusion; excluded | 01, 03, 05 |
| Starter Assets licence | See the listing in [§7.3](#73-robots-and-characters) | Treated as UCL from **[secondary]** snippets; the listing shows only "Non standard EULA"; OP hashes the licence text at smoke test T8 and may ask Unity in writing (OD-18) | 01, 03, 05, 06, 07, 08 |
| Synty packs; CC BY-NC sources | No URL recorded | Excluded as paid Asset Store EULA content or non-commercial | 01, 03, 05 |

### 7.2 Asset sources

| Source | URL | Licence and use | Cited in |
|---|---|---|---|
| Poly Haven API | https://api.polyhaven.com ; repository and README https://github.com/Poly-Haven/Public-API ; example calls https://api.polyhaven.com/assets?type=models&category=furniture , https://api.polyhaven.com/info/ArmChair_01 | CC0 ("Powered by Poly Haven" shown by API users); the Asset Scout's primary indoor-prop source; dimensions in mm, polycount per asset | 01, 03, 05, 08 |
| Kenney Furniture Kit | https://kenney.nl/assets/furniture-kit (mirror https://opengameart.org/content/furniture-kit) | CC0; about 20 indoor props; stylised, so import scale is set by a 0.45 m chair seat | 01, 03, 05, 06, 08 |
| Kenney City Kit Roads | https://kenney.nl/assets/city-kit-roads | CC0; outdoor tile vocabulary | 03, 05 |
| Kenney City Kit Suburban, Nature Kit, Car Kit; Kenney rigged character | Asset index https://kenney.nl/assets ; **individual pages not recorded [to verify]**; the rigged character's existence and humanoid rig are recalled **[to verify]** | CC0; outdoor props, cars as scripted movers; the humanoid fallback is qualified in W1 | 03, 05 |
| OpenUPM | https://openupm.com/docs/ ; search endpoint https://package.openupm.com/-/v1/search?text=urdf&size=5 | Package install coordinates for the Asset Scout | 01, 03, 05 |
| GitHub REST search API | https://docs.github.com/en/rest/search/search | Repository and URDF search (rate limits, 1,000-result cap) | 01, 03, 05 |
| Sketchfab data and download APIs (excluded) | https://sketchfab.com/developers/data-api/v3 ; https://sketchfab.com/developers/download-api | Excluded: Epic is winding Sketchfab down, CC0 models cannot migrate to Fab, downloads need OAuth, CC0 models can exceed 100k faces | 01, 03, 05 |

### 7.3 Robots and characters

| Robot or character | Source URL | Licence as recorded | Decision in the plan | Cited in |
|---|---|---|---|---|
| Clearpath Jackal | https://github.com/jackal/jackal | BSD-3 (repository level; no mesh-specific notice; Clearpath asked to confirm) | Reference wheeled robot in both families | 01, 03, 04, 05, 06, 07, 08 |
| Starter Assets Third Person 2.0.1 (listing 196526) | https://assetstore.unity.com/packages/essentials/starter-assets-thirdperson-updates-in-new-charactercontroller-pa-196526 ; blog https://unity.com/blog/games/say-hello-to-the-new-starter-asset-packages | "Non standard EULA" on the listing; treated as UCL **[secondary; to verify]** | Kinematic humanoid avatar (armature, Avatar, clips) | 01, 03, 05, 06, 07, 08 |
| Starter Assets First Person (196525); listing 267961 | https://assetstore.unity.com/packages/essentials/starter-assets-firstperson-updates-in-new-charactercontroller-pa-196525 ; https://assetstore.unity.com/packages/slug/267961 | Deprecated | Not used | via 05 |
| Clearpath Husky | https://github.com/husky/husky | BSD-3 | Higher-curb fallback only | 05 |
| TurtleBot3 waffle (ROBOTIS) | https://github.com/ROBOTIS-GIT/turtlebot3 | Apache-2.0 | Rejected: wheels and mass too small for outdoor curbs | 05 |
| Unitree G1 and H1; Go2 | https://github.com/unitreerobotics/unitree_ros ; https://github.com/unitreerobotics/unitree_rl_gym | BSD-3 repository; H1 `package.xml` licence reads `TODO`; mesh licence unclear | Exploratory only (EXT-4), PD hold, not locomotion | 01, 05, 07, 08 |
| ML-Agents Walker | https://github.com/Unity-Technologies/ml-agents/tree/release_23_tag/Project/Assets/ML-Agents/Examples/Walker | Apache-2.0 | Exploratory only (EXT-4): its scene uses 1.5 g and 0.01333 s, breaking the 0.02 s and 1 g contract | 01, 05, 07, 08 |
| Boston Dynamics Spot | https://github.com/bdaiinstitute/spot_ros2 ; licence https://raw.githubusercontent.com/rai-opensource/spot_description/main/LICENSE | Wrapper repositories MIT or BSD-3; mesh rights unclear | Rejected | 05 |
| ROBOTIS OP3 | https://github.com/ROBOTIS-GIT/ROBOTIS-OP3 | Apache-2.0 | Not used: table-top scale, no gait controller | 05 |
| Robot Kyle (URP), listing 4696 | https://assetstore.unity.com/packages/3d/characters/robots/robot-kyle-urp-4696 | Asset Store; deprecated, existing owners only | Rejected | 05 |
| Unity Simulation Pro (AMR prefabs) | https://unity.com/blog/unity-simulation-pro-early-access | Requires a Unity Industry licence | Rejected | 01, 05 |

### 7.4 Templates and open-source projects

Templates enter only as typed data through owned extractors ([03 §12](03_agent_architecture.md#12-learning-from-templates-and-open-source-projects)); no third-party code or meshes are imported.

| Source | URL | Licence as recorded | Use | Cited in |
|---|---|---|---|---|
| ProcTHOR-10K | https://github.com/allenai/procthor-10k | Apache-2.0 | Room graphs, placements, light rigs; Study 3b indoor exemplar pool | 01, 03, 05, 06, 08 |
| AI2-THOR (iTHOR scenes) | https://github.com/allenai/ai2thor ; scenes documentation https://ai2thor.allenai.org/ithor/documentation/scenes | Apache-2.0; third-party asset provenance unverified **[to verify]** | Unity YAML rooms read by the owned extractor; meshes never imported | 01, 02, 03, 05, 08 |
| AWS RoboMaker Small House World | https://github.com/aws-robotics/aws-robomaker-small-house-world ; licence https://raw.githubusercontent.com/aws-robotics/aws-robomaker-small-house-world/ros1/LICENSE | MIT-0 (archived) | SDF world parsed into room graphs; contamination canary "small_house" | 01, 03, 05, 06, 08 |
| AWS RoboMaker Small Warehouse World | https://github.com/aws-robotics/aws-robomaker-small-warehouse-world | MIT-0 (archived) | Reference layouts | 03, 05 |
| Unity Robotics-Warehouse | https://github.com/Unity-Technologies/Robotics-Warehouse ; usage https://github.com/Unity-Technologies/Robotics-Warehouse/blob/main/Documentation/Usage.md | Apache-2.0 | Parametric warehouse generator; reference only (shelf-aisle motif cut, BC3) | 03, 05 |
| lge-ros2/cloisim | https://github.com/lge-ros2/cloisim | MIT (sample resources "Other") | Wiring reference: builds Unity scenes from SDF at runtime | 01, 05 |
| Gopher-In-Unity-Simulation | https://github.com/hiro-wpi/Gopher-In-Unity-Simulation | MIT | Wiring reference | 01, 05 |
| Unity-RL-Playground | https://github.com/loongOpen/Unity-RL-Playground | Apache-2.0 (motion data derived from AMASS excluded) | Wiring reference | 01, 05 |
| Unity open-project-1 | https://github.com/UnityTechnologies/open-project-1 | Apache-2.0 | Wiring reference | 01, 05 |
| AWSIM | https://github.com/autowarefoundation/AWSIM | Code Apache-2.0; assets CC BY-NC (excluded) | Wiring reference | 01, 05 |
| BoatAttack | https://raw.githubusercontent.com/Unity-Technologies/BoatAttack/master/LICENSE.md | UCL | Reference only | 05 |
| URP 3D Sample | https://unity.com/demos/urp-3d-sample | Licence not found online **[to verify]** | Lighting and volume presets (Template Scout) | 05 |
| Unity mixed-reality template | https://docs.unity3d.com/Packages/com.unity.template.mixed-reality@1.0/license/LICENSE.html | Template's own licence | Camera and controller wiring presets | 05 |

### 7.5 Excluded datasets

| Dataset | URL | Reason for exclusion | Cited in |
|---|---|---|---|
| HM3D (Habitat-Matterport 3D) | https://aihabitat.org/datasets/hm3d/ | Academic, non-commercial research licence; not in Unity formats. Authors **[to verify]** if cited in the paper | 05 |
| AMASS (human motion capture) | **No URL recorded** | Research-only licence; excluded even as a parameter source | 01, 05 |

---

## 8. Venues

From [gap_venues_2027_deadlines](research/notes/gap_venues_2027_deadlines.md) §1–§3 (checked 2026-10-15). The venue decision (key decision KD12) and dates are in [08 §1](08_paper_plan.md#1-venue-fallbacks-and-dates). Status labels: V, V-RAS, E and PASSED as defined in the abbreviations table.

| Venue | Status | Official pages | Role in the plan | Cited in |
|---|---|---|---|---|
| **IROS 2027**, Florence, 27 Sep–1 Oct 2027 | Deadline Mon 1 Mar 2027, 23:59 America/New_York: **V-RAS**. Page rule (8 including references, no paid pages), anonymity and notification: **E** from the 2026 call | RAS calendar entry https://www.ieee-ras.org/event/call-for-papers-paper-submission-deadline-iros-2027-ieee-rsj-international-conference-on-intelligent-robots-and-systems-iros-27403-0/ ; conference site https://2027.ieee-iros.org/ | Primary target | 01, 07, 08 |
| IROS 2026 call for papers | V (2026 rules) | https://2026.ieee-iros.org/contribute/call-for-papers/ | Source of the 2027 estimates; "IROS no longer offers an RA-L+IROS submission option"; 8 pages including references, no paid pages, double-anonymous, one 1-minute video of up to 10 MB due a few days after the paper (re-checked 2026-10-15) | 08 |
| **IEEE RA-L** | Rolling submission: V | https://www.ieee-ras.org/publications/ra-l/ra-l-information-for-authors/ ; https://www.ieee-ras.org/publications/ra-l ; https://www.ieee-ras.org/publications/ra-l/final-submission-checklist/ | Fallback 1: 6 pages plus up to 2 at US$175 each; transfer windows to conferences | 01, 07, 08 |
| **IEEE CoG 2027** | No 2027 call as of 15 Oct 2026: **E** (≈ mid-Mar 2027). 2026 deadline 17 Mar 2026: V | https://cog2026.org/ ; 2026 call https://cog2026.fdi.ucm.es/cfp.html | Fallback 2 (re-check by Fri 15 Jan 2027) | 01, 07, 08 |
| **NeurIPS 2027 Evaluations & Datasets** | 2026 rules V; 2027 dates **E** | https://neurips.cc/Conferences/2026/CallForEvaluationsDatasets | Fallback 3, benchmark-led story only | 01, 08 |
| ICRA 2027, Seoul | Deadline 16 Sep 2026: **PASSED** (V) | https://2027.ieee-icra.org/announcements/call-for-technical-papers/ ; https://2027.ieee-icra.org/?p=1964 ; workshops https://2027.ieee-icra.org/contribute/ | Not reachable; ICRA 2028 (≈ mid-Sep 2027, **E**, https://www.ieee-ras.org/events/tag/call-for-papers/) is the RA-L presentation route | 01, 08 |
| AAMAS 2027, Hanoi | Main track 8 Oct 2026: **PASSED** (V); workshops 24 Jan 2027: V | https://warwick.ac.uk/fac/sci/dcs/aamas2027/calls/call-for-main-track/ ; https://warwick.ac.uk/fac/sci/dcs/aamas2027/calls/instructions/ ; https://warwick.ac.uk/fac/sci/dcs/aamas2027/calls/call-for-workshops/ | Optional results-free early exposure only | 01, 08 |
| ICLR 2027 workshops | Suggested paper deadline 1 Feb 2027: V; archival status **E** | https://iclr.cc/Conferences/2027/CallForWorkshops ; https://iclr.cc/Conferences/2027/Dates | Optional results-free early exposure only | 08 |
| CVPR 2027, Seattle | Main deadline 16 Nov 2026: V (falls in W3); workshop dates V, paper deadlines **E** | https://cvpr.thecvf.com/Conferences/2027/CallForPapers ; https://cvpr.thecvf.com/Conferences/2027/CallForWorkshops | Not reachable; non-archival abstracts after submission | 08 |
| AAAI-27 | Main track 28 Jul 2026: **PASSED** (V) | https://aaai.org/conference/aaai/aaai-27/main-technical-track-call/ ; workshops https://aaai.org/conference/aaai/aaai-27/workshops-call/ | Not reachable | 08 |
| IJCAI 2027, Kyoto | Paper deadline 11 Jan 2027: V; pages and review **E** | https://2027.ijcai.org/ | Before the campaign ends; not planned | 08 |
| RSS 2027 | ≈ late Jan 2027: **E** | https://roboticsconference.org/ | Not planned | 08 |

The ICLR 2025 "I Can't Believe It's Not Better" (ICBINB) workshop appears in 01 and 02 only as part of The AI Scientist's evaluation; it is sourced through Lu et al. 2026 and has no separate entry.

---

## 9. Research notes, brief and design history

### 9.1 Research notes

The eighteen notes were written on 2026-10-15 for this plan. Each carries its own source list and confidence tags (verified, secondary, recalled, inference); the plan cites them by section. Several notes refer to local source copies (`sources/...`, such as the Nature full texts and the Stage 2 specification) that are not part of the delivered folder.

| Note | What it contains |
|---|---|
| [assets_robots_environments](research/notes/assets_robots_environments.md) | Candidate assets, robots and environments for the indoor and outdoor families under the Stage 2 worker constraints: licence survey (Asset Store EULA clauses, UCL, CC0 sources), programmatic asset APIs, Unity robotics repositories and proposed bundles. Its robot sections (§5, §7.4) are superseded by the robot-drivers note |
| [evaluation_methodology](research/notes/evaluation_methodology.md) | Evaluation design for a letter-scale study on one RTX 3060 worker: unit of analysis, small-sample statistics and power, preregistration, how the Nature papers validated their judges, judge-bias controls, human rating, budget accounting and a run-timing model. Its venue section (§10.5) is updated by the venues note |
| [gap_motion_metrics](research/notes/gap_motion_metrics.md) | Algorithms, Unity APIs, thresholds and per-job costs for motion-time metrics: shadows under URP, penetration, navigation staleness, foot skating, falls and wheel slip, plus determinism settings |
| [gap_org_structures](research/notes/gap_org_structures.md) | A verified reading of Kim et al. v3, an evidence table of other organisation studies, and the by-function, by-object and ownership-hybrid conditions with a single-construction-agent control (Study 2) |
| [gap_robot_drivers](research/notes/gap_robot_drivers.md) | Robot drivers on Unity 6.3: URDF-Importer v0.5.2 compatibility, Jackal and Husky physics, the Starter Assets humanoid, ML-Agents Walker, Unitree, and smoke tests T1–T14. Supersedes conflicting lines in the assets and Unity-mechanics notes |
| [gap_single_agent_control](research/notes/gap_single_agent_control.md) | Verified DeepSeek-V4.1-Flash facts (context, prices, image input, tools, thinking mode), the design of the strong single-agent control and the cost of a second-family judge |
| [gap_template_learning](research/notes/gap_template_learning.md) | How templates and open-source projects enter as typed data: five structure types, sources by licence, the TemplateRecord contracts, leakage controls and the Template Scout ablation (Study 3b) |
| [gap_unity_throughput](research/notes/gap_unity_throughput.md) | Unity job timing, persistent-Editor options (Unity CLI, an owned command server), unattended overnight operation on Windows and the worker-hour arithmetic |
| [gap_venues_2027_deadlines](research/notes/gap_venues_2027_deadlines.md) | 2027-cycle venues with verified, RAS-verified and estimated deadlines and page rules, and the IROS-first recommendation with fallbacks |
| [paper1_ai_scientist](research/notes/paper1_ai_scientist.md) | Deep read of The AI Scientist: pipeline, Automated Reviewer validation, failure modes and transferable mechanisms |
| [paper2_co_scientist](research/notes/paper2_co_scientist.md) | Deep read of Co-Scientist including the revised preprint's supplementary ablations, pseudocode and prompts: Supervisor, tournament, evolution and meta-review |
| [paper3_robin](research/notes/paper3_robin.md) | Deep read of Robin: Crow, Falcon and Finch, BTL ranking (not Elo), ablations, and analogies to asset and template search |
| [prior_work_scene_generation](research/notes/prior_work_scene_generation.md) | Survey of language-model scene generation, engine-native code agents, Unity agent tooling (MCP, Asset Store access, Objaverse licensing), evaluation metrics and benchmarks |
| [scenelab_stage2_map](research/notes/scenelab_stage2_map.md) | Map of SceneLab at the end of Stage 2: contracts, the A–F conditions, timing, what is verified or blocked, and what Stage 3 inherits |
| [scenelab_stage2_pm_report_2026-10-09](research/notes/scenelab_stage2_pm_report_2026-10-09.md) | Digest of the 9 Oct 2026 project-manager deck: Stage 1 and Stage 2 definitions, workstreams WS1–WS6, exit gates X1–X6 and the 24-run A/B campaign. Its headings are unnumbered, so cite it by heading |
| [single_agent_failure_theory](research/notes/single_agent_failure_theory.md) | The literature case for and against a single agent: four mechanisms (verification gap, compounding error, under-exploration, facts that exist only after execution), counter-evidence, a failure taxonomy and falsifiable hypotheses |
| [unigen_baseline](research/notes/unigen_baseline.md) | Close reading of the UniGen paper and code: four sequential roles, information flow, evaluation and limitations, and how cell A reproduces it |
| [unity_mechanics](research/notes/unity_mechanics.md) | How Unity 6.3 works for programmatic scene construction: prefabs, physics, navigation, animation, URP lighting, capture, import and Asset Store limits, and the consequences for role design. Its Quaternius "CC0" line (§7) is superseded by the assets note |

### 9.2 Digests, brief and design history

| Item | What it is |
|---|---|
| `research/notes/digest/<name>.digest.md` | One condensed digest per note (18 in total), written for the plan's drafting agents; the full notes are authoritative where they differ |
| [research/BRIEF.md](research/BRIEF.md) | The user's research questions, verbatim, with the list of local source files |
| [research/design_history/spine_v2.md](research/design_history/spine_v2.md) | The authoritative design spine; its §S9 is the seed of this bibliography, §S10 the decision log and arithmetic, §S11 the review resolution |
| [research/design_history/spine_v1.md](research/design_history/spine_v1.md) | The first synthesised spine, before the three adversarial reviews |
| [research/design_history/judging_and_progress.md](research/design_history/judging_and_progress.md) | Scores and verdicts of three judges on the four drafts |
| research/design_history/ four drafts | [draft_science_first](research/design_history/draft_science_first.md) (the base), [draft_unity_systems_first](research/design_history/draft_unity_systems_first.md), [draft_feasibility_first](research/design_history/draft_feasibility_first.md), [draft_mechanism_first](research/design_history/draft_mechanism_first.md) |

### 9.3 The SceneLab repository at the Stage 2 close

Read at commit `d1a8cfd` (`main`, 15 Oct 2026) for [00](00_stage2_reconciliation.md). Paths are relative to the repository root. The ledger `docs/status.md` wins over every other source on what exists.

| Source | Use | Cited in |
|---|---|---|
| `docs/status.md`: the stage 2 close-out, the task ledger, decisions DEC-1 to DEC-27 and the Linux handover of 14 Oct | X1–X6 at the close; DEC-9, DEC-13, DEC-14, DEC-17, DEC-23 to DEC-27; spend and test baseline | 00, 01, 07 |
| `docs/stage3_roadmap.md` as of `d1a8cfd` (rewritten by this merge) | The repository's stage 3 workstreams WS7–WS14, mapped to WS-CO | 00 |
| `docs/roadmap.md`; `plan.md` (optional S7–S8) | The closed Stage 2 plan; the pilot's acceptance criteria and `analyze_pilot` | 00, 07 |
| `docs/benchmark.md`; `benchmarks/heldout_v1.lock.json` | The frozen held-out set and 90-run fallback, the admission rule, the run path's refusal of the held-out suite, the D/F comparison | 00, 07 |
| `artifacts/engineering-v1-df-r2/` (`runs.csv`, `summary.json`) | D 11/12 and F 10/12 accepted; ≈ 116 worker-seconds per Linux job; the pilot's worker-hour and wall estimates (computed) | 00, 01, 02, 07 |
| `artifacts/engineering-v1/runs.csv` | The Windows A/B's ≈ 184 worker-seconds per job; the two hard-failing case ids of S3-B41 | 00, 07 |
| `artifacts/s0-smoke-linux/timing.json`; `artifacts/handoffs/H1a-s0-smoke-r6.json` | The Linux S0 smoke (111.4 s cold); the Linux worker's driver and editor | 00, 01, 07 |
| `config/runtime.lock.json`; `config/models.lock.json` | The Linux runtime lock (the Windows lock kept as `config/runtime.windows-stage1.lock.json`); the `deepseek-flash` alias as DeepSeek-V4.1-Flash | 00 |
| `CONTRIBUTING.md`; `.github/workflows/ci.yml` | Pull requests, the standing checks, branch names | 00, 07 |

---

## 10. Citations that could not be fully sourced

| Citation | Where cited | Gap | Action |
|---|---|---|---|
| ChatScene, LCTGen | 01, 02, 08 | Not in any research note; no URL or details | W1 related-work check (S3-B38); cite or remove before the paper |
| UniGen authorship | 01–08 | Resolved 2026-10-15 from the arXiv listing: Yang, Wan, Li, Lyu (the survey note's "Wan et al." is superseded) | None; plan files keep the label UniGen 2025, and the paper's bibliography lists Yang et al. |
| Choi et al. 2025 ("Debate or Vote") | 02, 04 | Known only from a search summary | Read the paper before citing |
| HDSL, Agentic Designer, CraftUtopia | 01–04, 07, 08 | Full titles not recorded (Cutscene Agent's title was checked on 2026-10-15, §3.2); HDSL and Agentic Designer read at abstract level only | Record titles in W1; confirm whether Agentic Designer and HDSL report single-agent baselines |
| Titles and venues marked † | §2–§5 | Supplied from the public record, not from the notes | Confirm in W1 |
| Classic statistics (Holm, Wilson, Bradley & Terry, McNemar, Cohen, Krippendorff) | 01, 02, 04–08 | Original publications not recorded in the notes; no URLs | Confirm details when the paper's bibliography is built |
| URP `Shadows.hlsl` | 03, 05 | Fetched by the feasibility review; URL and commit not recorded | Record repository path and commit in spike S-URP or S-PROBE |
| Kenney Suburban, Nature and Car kit pages; Kenney rigged character | 03, 05 | Only the asset index URL is recorded; the character is recalled | Record pages and licence texts at admission; qualify the character in W1 |
| Mixamo FAQ | 01, 03, 05 | Adobe Community copy, partial URL, moderate confidence | Not needed unless the paper discusses Mixamo |
| Starter Assets licence (UCL) | 01, 03, 05–08 | Listing shows only "Non standard EULA"; UCL from secondary snippets | Hash the licence text at T8; OD-18 |
| URP 3D Sample licence; AI2-THOR asset provenance | 05, 08 | Not found online; unverified | Disclose in the supplement or drop |
| glTFast manual; OSF; AMASS; Synty | 01, 05, 06, 07 | Named without a recorded URL | Add URLs only if the paper cites them |
| GMD normalisation (HumanML3D 20 fps) | 05 | Frame rate recalled | Verify before the metric is preregistered |
| Unity Student plans | 01, 07 | No source recorded | OP confirms terms under OD-5 |
| IROS 2027 rules, CoG 2027, NeurIPS 2027 E&D dates, ICRA 2028 window | 01, 07, 08 | Estimated (E) | Re-verify on the dates in [08 §1](08_paper_plan.md#1-venue-fallbacks-and-dates) |
| Nature DOIs for Co-Scientist and Robin | 02 | Derived from the article URLs, not recorded in the notes | Confirm on the article pages |

---

## 11. Decisions and open items

**Decisions**

- One bibliography for the whole plan, keyed by the in-text labels the plan files already use; no new numbering scheme (design judgment).
- Years follow the arXiv identifier, as the spine's reference rule requires; the venue is given alongside where the notes record it.
- Unverified material stays in the list with its marker rather than being dropped, so the W1 related-work check has one place to work from (design judgment).
- The paper's own bibliography is a subset of about 35–45 entries chosen from §1–§5 and §8 when the related-work section is drafted ([08 §6](08_paper_plan.md#6-section-outline-and-page-budget)).

**Open items**

| Item | Owner | By |
|---|---|---|
| Resolve every row of [§10](#10-citations-that-could-not-be-fully-sourced) that affects the paper (ChatScene, LCTGen, Choi et al., missing titles, † details; UniGen authorship was resolved on 2026-10-15) | OP | W1 related-work check (S3-B38), closing at G1a, Fri 6 Nov 2026 |
| Re-check that every work cited in 01 to 08 after later edits still appears here | OP | Before Prereg-1 (Fri 11 Dec 2026) and again before submission |
| Record URLs and licence hashes for assets admitted later (Kenney kits, Poly Haven items) in each bundle's `catalogue.json`, not here | E2 | Catalogue freeze, W4 |
| Re-verify venue rules when the IROS 2027 call appears | OP | ≈ Nov–Dec 2026; go/no-go at OD-16 |
