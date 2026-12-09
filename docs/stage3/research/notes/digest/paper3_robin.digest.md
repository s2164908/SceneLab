# DIGEST: Paper 3, Robin (Ghareeb, Chang, ..., Rodriques; FutureHouse; Nature 655:497-505, 19 May 2026)

Source: `notes/paper3_robin.md` (about 6,500 words). Pointers like (note §7.2) go to the full note. **[inf]** = note author's inference, not in the paper. All paper numbers are reported as printed. Primary text: `sources/paper3_multiagent_discovery_nature2026.txt` (923 lines, including Methods and ED Figs 1-6). Also used: arXiv 2505.13400, FutureHouse blogs, PaperQA2 (arXiv 2409.13740 v2), BixBench (arXiv 2503.00096), and the GitHub READMEs Future-House/robin and /finch. The Edison platform page was down when fetched.

## 0. Corrections to the brief (note §0). Use these in the plan.
1. The gene is **ABCA1, not ABCA4**: 3x upregulation, adjusted P = 2.13e-83, in cells treated with Y-27632.
2. Ranking uses **Bradley-Terry-Luce (BTL)** (Bradley & Terry 1952, ref. 54), **not Elo**. The paper never mentions Elo.
3. **LitQA2 is a PaperQA2 result.** Robin never re-runs it.

## 1. Agents and roles (note §1.1)
| Agent | Role | Base / tools | Cost |
|---|---|---|---|
| Robin (orchestrator) | Formulates questions, calls the other agents, synthesises, proposes hypotheses and candidates, interprets Finch output, proposes follow-ups | o4-mini for synthesis and hypotheses. Jupyter notebook on the **Aviary** framework | **US$10.76 per run** in total |
| Crow | Concise cited literature answers. Writes one in-vitro assay report per mechanism | PaperQA2 plus literature, clinical trials and Open Targets | 45 calls/run, mean US$0.0963/call (n = 52), about US$4.33/run |
| Falcon | Deep review. Writes one drug evaluation report per candidate (rationale plus **limitations**) | PaperQA2 "deep" mode, hundreds of papers, OpenTargets | 30 calls/run, US$0.2142/call, about US$6.43/run |
| Finch | Autonomous data analysis (.FCS flow cytometry, RNA-seq counts) | ReAct style in Aviary, Docker `BixBench-env:v1.0` (Python/R/Bash). **Exactly 2 tools: `edit_cell`, `submit_answer`.** Writes its own code rather than using templates. Can install dependencies | Run once per iteration. Cost described as negligible |
| LLM judge | Pairwise ranking of assays and candidates | Claude 3.7 Sonnet. Its prompt was **written by Gemini 2.5 Pro Preview from expert pairwise judgments** | Included in the run cost |

- Owl ("has anyone done X?") and Phoenix (ChemCrow) are on the platform but are **not used** by Robin.
- **Key detail (Methods, "Robin implementation"):** the agentic Robin almost always called tools in the same order. It was therefore rewritten as a deterministic streamlined notebook. **[inf]** The "multi-agent system" is really a fixed pipeline: content branches, control flow does not. SceneLab should keep orchestration as an explicit workflow (n8n) and put agency inside the specialists.
- Model agnostic through LiteLLM (README).

## 2. The loop (note §1.2; Fig 1a-c)
Configuration: `num_queries=5`, `num_assays=10`, `num_candidates=30` (this produces 45 Crow + 30 Falcon calls).
1. Input is only the disease name.
2. About 5 general questions go to Crow.
3. Robin lists 10 candidate causal mechanisms.
4. Crow writes one in-vitro assay report per mechanism.
5. The assays are ranked by a pairwise judge tournament with BTL. The top assay sets the strategy (dAMD: enhance RPE phagocytosis, measured by flow cytometry).
6. A second Crow review (about 400 papers) leads Robin to propose 30 existing drugs.
7. Falcon writes one deep report per candidate.
8. A tournament on rationale, pharmacology and literature methodology produces a BTL ranking.
9. Humans review the ranking, pick candidates, write the protocol and run the wet lab.
10. Data plus a short analysis prompt ("flow cytometry", "differential expression analysis") are uploaded.
11. **8 independent Finch trajectories run, followed by a meta-analysis consensus** (genes called in >50% of trajectories, Fig 3c).
12. Robin turns the results into **"experimental insights" JSON** (Fig 4a; `prompts.py`). It proposes follow-up assays and starts the next round conditioned on the insights. The loop repeats until a human is satisfied.
- Throughput (Table 1): 551 papers in about 30 min vs an estimated 294 h for a human. Cognitive labour of 359-424 h falls to under 2 h, about a **200-fold** reduction. **[inf]** These are self-estimates from reading-speed surveys, so treat them as order of magnitude.

## 3. How the grounding works (PaperQA2; note §1.3, §2.2)
- Tools:
  - *Paper Search*: full-text keyword search, parse, chunk.
  - *Gather Evidence*: top-k = 30 vector retrieval, then **RCS** (re-ranking and contextual summarisation), which scores relevance and drops irrelevant chunks.
  - *Generate Answer*: top 15 summaries, citation keys at sentence ends.
  - *Citation Traversal*: one hop.
- Answers only once it has about 5 or more pieces of evidence from multiple sources (or after several tries). Otherwise it **abstains**.
- LitQA2 (248 MCQs with an "insufficient info" option):

  | | Precision | Accuracy | Abstained |
  |---|---|---|---|
  | PaperQA2 | 85.2 ± 1.1% | 66.0 ± 1.2% | 21.9 ± 0.9% |
  | Experts (n = 9) | 73.8 ± 9.6% | 67.7 ± 11.9% | — |

  Precision is higher (p = 0.0036). Accuracy does not differ (p = 0.66).
- WikiCrow: 13.5% cited-but-unsupported statements vs 24.9% for Wikipedia.
- **[inf]** Three ingredients make grounding real: (i) a corpus the agent can actually open, (ii) a score/filter step before generation, (iii) an explicit abstain path with a measured rate. Every SceneLab search agent should have all three.

## 4. Ranking (note §2.1)
- Pairwise, not pointwise (refs 55 and 56): pointwise grades cannot separate near-ties.
- **25 items or fewer: full round robin. More than 25: 300 random pairs.**
- BTL strength parameters handle position bias. Raw win-loss tallies are "highly susceptible" to it.
- Judge prompt is distilled from experts' pairwise comparisons by Gemini 2.5 Pro Preview.
- **Judge validation (Supp Fig 20):** on average **7.25 of 10** of the judge's top-10 were in the experts' top-10 (more than twice random). Intra-rater consistency: **judge 88% vs experts 61%**.
- The architecture ablation reuses the tournament with a **permutation test (10,000 permutations, one-tailed) on the mean-rank difference** (ED Fig 4c).

## 5. Human boundary, "semi-autonomous" (note §3)
- **Agents:** questions, assay choice, all candidates, ranking, analysis code, consensus findings and plots, interpretation, follow-ups, next round. All hypotheses and main-text data figures came from Robin.
- **Humans:**
  - Picked the top 5.
  - Added a positive control (MFGE8).
  - Wrote the executable protocol. The Discussion names "no precise executable protocols" as a limitation.
  - **Deviated from the plan:** pHrodo beads instead of photoreceptor outer segments, and ARPE-19 instead of primary or stem-cell RPE in the first screen.
  - Chose doses (the highest reported).
  - Uploaded the data and the analysis prompt.
  - Did RNA-seq demultiplexing and alignment.
  - Ran parallel human analyses and reformatted plots.
  - Prompt-engineered Finch (listed as a limitation).
  - Supplied the pairwise judgments for the judge.
  - Decided when to stop.
- Framing used: "semi-autonomous", "lab-in-the-loop".
- Guardrails: prefer established safety profiles and search for toxicities, require preclinical validation, use aligned LLMs, run an LLM query classifier for unsafe topics.
- **[inf]** The boundary sits at physical execution and irreversible decisions. The deviations were reported only in prose. In SceneLab the boundary moves to **asset admission, calibration ratification and budget**, and deviations should be logged as typed provenance (`Deviation` events).

## 6. dAMD refinement cycle (note §4)
| Round | Agents and output | Human step | Result |
|---|---|---|---|
| 0, assay | Crow (151 papers), 10 mechanisms, judge/BTL. Strategy: RPE phagocytosis, flow cytometry | — | — |
| 1, candidates | Crow (about 400 papers) gives 30 candidates. Falcon writes 30 reports. Tournament | Top 5: exendin-4, fingolimod, MFGE8 (control), Y-27632, AICAR+TUDCA. Beads and ARPE-19 substituted | Finch gating (singlets, then live cells, then Dunnett's test): **Y-27632 (ROCK inhibitor) is a hit**. Confirmed by human analysis (Supp Table 3) and prior literature |
| 1b, mechanism | Robin proposes RNA-seq of RPE treated with Y-27632 | Human alignment | Consensus genes from >50% of 8 trajectories. GO terms: actin, small-GTPase signalling, autophagy. **ABCA1 3x up, padj 2.13e-83**, linked to ApoE/AMD |
| 2, conditioned on insights JSON | New set (Fig 4a proposes ripasudil) | Test 10 drugs | **Ripasudil 1.89x phagocytosis vs DMSO (human analysis 1.75x)**, beats Y-27632. Dose-response shows higher potency |
| 3, validation | — | Geriatric primary RPE-SCs, bovine ROS, LDH, RNA-seq | Ripasudil and Y-27632 replicate. **KL001** (CRY stabiliser) is a new, never-proposed hit. No cytotoxicity. ABCA1 up again |
| Control | OpenAI Deep Research (June 2025): 19 requested, 17 unique | Screened in RPE-SCs | **0 hits**, no ROCK inhibitor (ED Fig 6) |
- **[inf]** Robin never ran "round 2 without the round-1 insights". It shows the loop *works*, not that feedback *caused* the gain. SceneLab can run this ablation cheaply (§9).

## 7. Failure modes and mitigations (note §5)
| Failure | Evidence | Mitigation |
|---|---|---|
| Hallucinated references without retrieval | o4-mini **44.5 ± 6.37%** (mean ± s.e.m., n = 15) vs Crow **0%** (ED Fig 4a,b) | PaperQA2 agents. Falcon masks Crow's errors |
| Lower proposal quality without search | All 3 ablations significantly worse (ED Fig 4c) | Keep both search agents |
| Analytical ambiguity and run-to-run stochasticity | Analysts differ on gating and filters. Finch varies on identical input | **8 trajectories plus >50% consensus**, a notebook per trajectory, human cross-check |
| Bare LLM cannot analyse data | Finch **22.8 ± 1.7%** vs Claude 3.7 alone **1.6 ± 1.2%** (170 BixBench Qs) | Harness: Jupyter, container, tools |
| Multi-step pipelines are brittle | Bioinformatics **15.3 ± 2.0%** vs biostatistics **47.9 ± 1.5%**. Taxonomy: wrong answer, distractor match, formatting, unsure, empty/failed | Task-specific multi-step prompts. Rubric adherence then **86% RNA-seq, 100% flow (n = 3)** |
| Depends on expert prompt engineering | Discussion | Future work |
| Over-reliance on judge, position bias, pointwise noise | 88% vs 61%; 7.25/10 | Pairwise, distributed tournament, BTL, expert-derived prompt |
| Agentic nondeterminism | Tool order almost always identical | Deterministic notebook |
| Protocols not executable | Humans substituted materials | Future work |
| Non-reproducibility | — | Docker `BixBench-env:v1.0`, Aviary, open code and trajectories, SRA **PRJNA1464762** |
| Model drift | — | Model agnostic (LiteLLM) |
| Dual use | — | Safety-profile priority, lab validation, query classifier |
- **[inf]** Implicit gaps: (a) orchestrator errors are unmeasured because the orchestrator was made deterministic; (b) human deviation is a provenance gap.

## 8. Experiments run (note §6)
| # | Design | Outcome |
|---|---|---|
| E1 | Crow and/or Falcon replaced by o4-mini (same prompts). **50 proposals per arm.** Blinded human reference check on **10 random proposals per arm**: a reference that cannot be confidently located counts as hallucinated. 15 separate assay proposals for Crow | Falcon or both ablated: hallucinations rise sharply. Crow alone ablated: masked by Falcon. 0% vs 44.5% (Supp Tables 6-9) |
| E2 | 50 WT vs 50 ablated, BTL tournament, Claude 3.7 judge, permutation test | All ablations significantly worse |
| E3 | Finch rubric adherence on Robin's round-2 tasks, expert rubric, n = 3 | RNA-seq 86 ± 0%, flow 100 ± 0% (ED Fig 5a) |
| E4 | BixBench subset: 170 Qs (131 bioinformatics, 39 biostatistics), 38 capsules, triplicate. Finch gets the data and **≤10 code steps**. Base model gets the question only. Graded exact, range or LLM judge | 22.8% vs 1.6%; 15.3% vs 47.9% |
| E5 | External baseline: Deep Research | 0/17 hits |
| E6 | LLM judge vs experts | 7.25/10 overlap, 88% vs 61% |
| E7 | Full human re-analysis | Concordant (1.89x vs 1.75x) |
| E8 | Second wet-lab system (RPE-SCs) | Hits replicate. KL001 new. ABCA1 replicates |
| E9 | Cost and time via litellm | US$10.76/run. 551 papers in 30 min |
- **Not done:** 1 vs 8 trajectory consensus; feedback-loop ablation; pairwise vs pointwise within Robin; replication on more than one disease.

## 9. Transfer to SceneLab Stage 3 (note §7). All of this is [inf] unless marked verified.
### 9.0 Mapping to Stage 2 (note §7.0)
| Robin | SceneLab Stage 2 | Stage 3 gap |
|---|---|---|
| Crow | T12 `SearchAgent.resolve`. One cited retrieval per clarification question, ≤3 results. Allowlist: docs.unity3d.com, docs.unity.com, docs.n8n.io. Excerpts ≤2000 chars with `content_sha256` and `citation_id`. Typed `SEARCH_UNAVAILABLE`. COMPLETE, live canary, wired for E/F, but no live port in commands | No deep report. Allowlist excludes asset, template and GitHub sources. No reference-check evaluation |
| Falcon | none | add |
| Finch | T11 `measure_luminance_regions` plus VLM `VisionCritic`. T14: 3 vision trajectories, functional critic, `MetaReviewer` (PARTIAL: one real F run) | Nothing writes and runs code over telemetry. No in-motion checks |
| Tournament + BTL | T13 `ComparisonRecord`/`RankingDecision`, presentation order recorded. run-r1-D used 4 + 6 comparisons | Aggregation not stated as BTL. No judge-vs-human concordance study |
| Search ablation | Conditions A-F | No hallucinated-knowledge arm. Held-out A-F pilot not admitted. One family only |
| Insights to next round | `MutationProposal(hypothesis, predicted_metric, before_value, target_value, evidence_ids, search_result_ids)` | No `ExperimentalInsights` object. No loop ablation |
| Blinded reference check | T11 blinded raters (BLOCKED on rater availability) | Extend raters to reference and API checks |
- Bottom line: Stage 3 needs (i) 2 new specialists (deep asset/template search; a code-writing telemetry analyst), (ii) 2 new environments, (iii) Robin-style evaluations. No new top-level architecture is needed.

### 9.1 Search roles (note §7.1). Names are placeholders.
- **Scout (Crow analogue):** concise, ≤3 cited results per concrete uncertainty. This is T12 with a wider allowlist.
- **Surveyor (Falcon analogue):** a deep per-candidate report on an asset, template or OSS project. Covers contents (prefabs, rigs, colliders, animations, URDF), render pipeline, tested Unity version, licence, size, known issues and **limitations**. The reports feed a pairwise tournament.
- **Precedent (Owl analogue, optional):** "has anyone built this?" Searches GitHub and Unity Learn for scene-structure templates (hierarchy, lighting rig, camera rig).

Source facts, with confidence:
| Source | Fact | Confidence |
|---|---|---|
| Unity Asset Store | Listing HTML can be fetched. **No official public search API.** The editor's Quick Search `store:` provider opens the web page. Community APIs (e.g., `unitycoder/unity-asset-store-api`) rely on publisher cookies and call themselves unofficial | Web-verified, medium-high. **Recommendation:** fetch allowlisted listing pages and never use cookie APIs |
| Unity docs | Already on the allowlist | `Physics.ComputePenetration` (6000.0) page fetched and verified |
| Unity Learn | Tutorials and templates | From memory, medium |
| Unity-Robotics-Hub | Robotics samples, a ROS 2 tutorial, a pick-and-place sample pinned to 2020.3.11f1 | Search results, medium. **Unity 6 compatibility unverified** |
| URDF-Importer | URDF to PhysX articulation bodies. Installed by git URL. **v0.5.2, Apache-2.0**, a mirror shows last push Oct 2023 | Medium. **Unity 6 compatibility unverified** |
| ML-Agents, Starter Assets, OpenUPM | — | From memory, medium, unverified |

Grounding rules:
1. Every claim carries a `citation_id` whose `SearchResult` has `url`, `retrieved_at`, `content_sha256` and `excerpt`. Citations become mandatory **per claim**, not per report.
2. An RCS step scores each excerpt 0-10 for relevance, drops low scores and logs the scores.
3. An abstain path: add `INSUFFICIENT_EVIDENCE` next to `SEARCH_UNAVAILABLE`.
4. The Surveyor re-verifies every Scout citation (URL resolves, hash matches, claim appears in the excerpt). This is the "Falcon masks Crow" rule.
5. **The agent never downloads.** The Surveyor proposes and the operator admits into `EnvironmentSpec.owned_asset_ids`, a fixed catalogue. This mirrors "humans order the drugs".
6. A blinded reference check covers API names, package versions, listings and licences. Partly automatable: URL resolves ∧ hash matches ∧ symbol exists in the docs index.

Unity hallucination signatures: invented APIs (compile errors via `compile_ok`), wrong package or pipeline compatibility (import failures, pink materials), invented store packages, wrong physics defaults (e.g., assuming kinematic bodies report collisions), stale URDF-Importer behaviour. All of these are visible in the hard gates or `ErrorEvidence`.

### 9.2 Gauge, a Finch analogue (note §7.2)
- **Sandbox:** a notebook container with the evidence bundle mounted read-only and no network. Tools: `edit_cell` and `submit_answer`.
  - Bundle contents: telemetry CSV (`robot_x/y/z, robot_v_m_s, envelope_clearance_m, wall_penetration_m, wall_contact_count`), 9 RGB PNG frames, linear EXR, label masks, `frames.json` (camera and projection matrices, poses), the hierarchy report and test XML.
- **Hard gates are recomputed by the verifier, and Gauge cannot overrule them** (`docs/limitations.md`).
- **New Unity probes:**
  - Per-step `Physics.ComputePenetration`, robot vs nearby static colliders. **Verified (6000.0):** it returns the minimal separating translation, at least one collider must be Box, Sphere, Capsule or convex Mesh, it moves nothing, and it is not limited to FixedUpdate. This is richer than the capsule-envelope contact count.
  - **Shadow-consistency probe:** project the robot bounds along the main light onto the ground and compare with the dark region in the EXR. Outputs a shadow-direction error (degrees) and a missing-shadow flag. `Light.shadows` and the URP shadow distance are from memory, high confidence, not fetched.
  - Per-ROI luminance **time series** instead of 3 snapshots.
  - Per-frame camera-to-robot line of sight.
- **Consensus:** K independent notebooks emit typed `Finding(metric, observed, expected, evidence_refs)`. A finding is accepted when ≥50% of trajectories report it, and dissent is recorded. `MetaReviewer` consumes the findings.
- **Analysis-task template library:** collision/penetration, shadow consistency, visibility/occlusion, motion smoothness, exposure. The goal compiler selects templates. Gauge is measured **with vs without** a template (Robin analogue: 86-100% with prompts vs 22.8% on BixBench).
- **Gauge evaluation:** an expert rubric per task (e.g., excludes frames without the robot, uses linear pixels, reports per seed). Plus a "**BixBench for scenes**": seeded-defect bundles with known answers (penetration depth, shadow angle error, luminance ratio), graded exact or range, reported with the Finch failure taxonomy (wrong value, format, unsure, empty).
- This maps directly to the user's own example: lighting and spatial relations are specified at plan time, but whether shadows and collisions hold in motion can only be judged by computing over the executed time series.

### 9.3 Execute-in-Unity-in-the-loop mapping (note §7.3)
- Disease → `RunRequest.prompt` → `GoalSpec`.
- Assay choice → **[new]** template choice: Surveyor reports, then a tournament, then the scene skeleton.
- Candidate → `MutationProposal(... patches ...)`.
- Human runs the experiment → `ExecutionJob`. This is automatic, so the loop can close hundreds of times.
- Data upload + prompt → `EvidenceManifest` + an analysis template.
- 8 Finch runs → K Gauge runs + T14 meta-review.
- Insights JSON → **[new]** `ExperimentalInsights(run_id, round, consensus_findings, surprising_findings, proposed_followups)`, injected into the next round.
- Follow-up assays → **[new]** budgeted follow-up capture tasks: extra camera, longer episode, perturbation sweep, finer penetration probe. These are distinct budgeted tasks, not hidden ranker retries.
- "Human satisfied" → H and frozen V on 3 replays, plus operator approval.
- **Human boundary:** the operator admits assets, ratifies calibration (V) and rubrics, sets budgets and decides when to stop. Agents never edit scenes manually (a manually edited scene does not count as autonomous). Typed `Deviation` events are recorded.

### 9.4 Evaluation plan (note §7.4)
**Arms.** Model IDs, prompts, seeds, budgets, template and hardware are held fixed, with order randomised within prompt blocks.

| Arm | Setup |
|---|---|
| S0, no search | Ports disabled. Equals condition D |
| S1, grounded | Scout + Surveyor, widened allowlist, per-claim citations. Equals E/F |
| S2, ungrounded "search" (Robin's exact ablation) | The same model answers the same prompts without retrieval and is told to include references. This isolates retrieval from extra reasoning tokens |
| S3, optional | Decoy or poisoned cached pages (wrong API facts, injected instructions). T12's injection test is the unit-level version |
| External baseline (E5 analogue) | A general web-search research agent produces the asset list and spec, which then run through the same Unity gates |

**Metrics.**
1. Reference veracity, with an automated proxy. Expected: hallucination rate S2 ≫ S0 ≈ S1 (Robin: 44.5% vs 0%).
2. First-pass hard success and `compile_ok`.
3. Tournament quality: BTL plus a permutation test on mean rank. **The judge must come from a different model family** than the generator (Robin used o4-mini as generator, Claude as judge, Gemini as prompt writer; SceneLab runs everything on DeepSeek V4 Flash).
4. Judge validity: 2 raters, top-k overlap, intra-rater consistency. The judge prompt is derived from the raters' comparisons.
5. Repair efficacy and autonomous accepted completion rate.
6. Cost: US$ per call and per run, worker-minutes, quality per dollar.

**Additional ablations.**
- **Feedback-loop ablation (Robin skipped it):** generate round-2 candidates (a) with `ExperimentalInsights`, (b) with round-1 scores only, (c) with nothing. Compare paired improvement over the round-1 winner. This is the cleanest "why interactive refinement" evidence, and it costs inference only.
- **Analyst ablation:** Gauge vs VLM-only vs deterministic-only, on seeded dynamic defects: robot clips a doorframe at t = 14 s, light moved so the shadow passes through a wall, robot leaves the frustum. Also K = 1 vs 3 vs 8 for stability and cost.

**Environments.**
- Indoor room with a wheeled robot: door clearance, furniture collisions, interior shadows.
- Outdoor yard with a humanoid: sun direction and long shadows, uneven ground, line of sight.
- Assets enter only through a Surveyor proposal plus operator admission.
- **Prerequisite:** the hard gates are frozen to the pipe family (`evaluate_hard_gates` does not read the compiled goal). They must become goal-driven first.

### 9.5 Cautions (note §7.5)
- Robin's orchestrator ended up deterministic. Spend the "agency budget" in Scout, Surveyor and Gauge.
- Robin used 3 model families. SceneLab uses 1, so at minimum put the judge on another family.
- The 15% vs 48% gap shows multi-step analysis is brittle. Start Gauge on single-step tabular checks (telemetry CSV) before image pipelines.
- Robin's time savings are self-estimated. Report measured worker-minutes and US$.
- Robin is n = 1 disease, and 2 environments is still small. Report paired per-prompt effects, not population claims.

## 10. Twelve inspirations (note §8)
1. A cheap concise Scout plus an expensive deep Surveyor whose report (with limitations) is what gets ranked.
2. The deep agent re-verifies the concise agent's citations.
3. The analyst writes and runs code (2 tools, read-only mount, no network, cannot overrule gates).
4. K trajectories with ≥50% consensus, dissent recorded.
5. Pairwise ranking with BTL, randomised order, 300 random pairs above 25 items, judge validated against humans.
6. The judge prompt is derived from expert pairwise comparisons.
7. Persist `ExperimentalInsights` each round. Budgeted follow-up captures.
8. Robin's exact search ablation, a blinded reference check, and the feedback-loop ablation.
9. A Deep-Research-style external baseline run through the same gates.
10. A human admission step for assets. Deviations as typed events.
11. Different model families for generator and judge.
12. Containerised analyst. Publish code, prompts and sample trajectories.

## 11. Open questions (note §9)
- Does `Future-House/robin` implement BTL exactly as described (300 pairs, round robin at 25 or fewer)? How does it handle ties and abstentions? The code was not read.
- Crow and Falcon API availability and cost on Edison are unverified (the page was down).
- Unity 6 compatibility of URDF-Importer v0.5.2 and the Robotics-Hub samples is unverified. A hand-admitted rig may be needed.
- Fetching Asset Store listings: the operator must decide on ToS and rate limits. There is no official API.
- Asset-content claims (e.g., "has colliders") can only be verified after download. Possibly a two-stage check: listing level (automatable), then post-admission import verification.
- Robin's 50%-of-8 threshold was never justified or ablated. Calibrate K and the threshold rather than copying them.
- How many human pairwise judgments are needed before freezing a judge prompt, given that rater availability is already the T11 blocker?

## 12. Key URLs (note §10)
- Nature: https://www.nature.com/articles/s41586-026-10652-y
- arXiv: https://arxiv.org/abs/2505.13400
- PaperQA2: https://arxiv.org/abs/2409.13740
- BixBench: https://arxiv.org/abs/2503.00096
- Code: https://github.com/Future-House/robin and https://github.com/Future-House/finch
- FutureHouse blogs (Robin announcement; platform launch): futurehouse.org/research-announcements/...
- Edison platform (down when fetched): https://platform.edisonscientific.com/
- Unity `Physics.ComputePenetration`: https://docs.unity3d.com/6000.0/Documentation/ScriptReference/Physics.ComputePenetration.html
- Quick Search Asset Store provider: https://docs.unity3d.com/Packages/com.unity.quicksearch@3.0/manual/search-asset-store.html
- Robotics Hub: https://github.com/Unity-Technologies/Unity-Robotics-Hub
- URDF Importer: https://github.com/Unity-Technologies/URDF-Importer
