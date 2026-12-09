# 02. Inspirations from the three Nature papers, and where Stage 3 stands

## In plain terms

Three papers published in Nature in 2026 describe AI systems that do research: one writes and reviews machine-learning papers, one proposes and ranks biomedical hypotheses, and one runs a drug-discovery loop together with a wet lab. All three split the work among several language-model roles that propose ideas, criticise them, rank them and improve them, and all three report strong end results. None of them compared that team of roles against a single agent given the same tools, the same evidence and the same budget, so none shows that splitting the work is what made the difference. This file summarises each paper honestly, lists every mechanism we borrow or decline and the SceneLab experiment that tests it, draws out the design patterns the papers share and what each says about "why several agents", and decides what happens to each part of the existing SceneLab system. It ends by placing Stage 3 against UniGen, the closest earlier step-by-step Unity pipeline, and against earlier scene-generation systems, and it separates what we cite from what we claim as new.

## In this file

1. [How to read this file](#1-how-to-read-this-file): which parts of the brief this file answers, kinds of statement, mechanism fates, and a key to every identifier used here.
2. [The AI Scientist](#2-the-ai-scientist): summary, mechanism-transfer table, what not to copy.
3. [Co-Scientist](#3-co-scientist): summary, mechanism-transfer table, what not to copy.
4. [Robin](#4-robin): summary, mechanism-transfer table, what not to copy.
5. [Cross-paper synthesis](#5-cross-paper-synthesis-shared-patterns-and-why-multi-agent): shared patterns, how each bears on "why multi-agent", and the brief's interactive-refinement example.
6. [Fate of each Stage 2 component](#6-fate-of-each-stage-2-component).
7. [UniGen as the sequential baseline](#7-unigen-as-the-sequential-baseline).
8. [Prior scene-generation work](#8-prior-scene-generation-work-comparison-and-new-vs-cited): comparison table and an explicit "new vs cited" list.
9. [Decisions and open items](#9-decisions-and-open-items).

---

## 1. How to read this file

### 1.0 What the brief asks of this file

The user's brief ([research/BRIEF.md](research/BRIEF.md)) asks several things that this file answers in part. The table quotes each request verbatim and says where the answer is.

| Brief (verbatim) | One-line answer | Where |
|---|---|---|
| "Learn some inspirations from these papers" | 29 mechanisms extracted, each with one fate; eight shared design patterns; and the gap none of the three closes: no comparison with a single agent given the same tools, evidence and budget, which Stage 3's second confirmatory test (C2) addresses | §2–§5 |
| "build the cases for why you need to add those elements from the three Nature papers, for example, why we need interactive refinement" | Every borrowed mechanism has a Stage 3 test and metric in the transfer tables; the refinement example is worked through in §5.3; the full case per element is in [04](04_single_agent_failure_modes_and_ablations.md#6-the-case-for-each-nature-paper-element) | §2.4, §3.4, §4.4, §5.3 |
| "organize agents hierarchically to control different objects, while the other is to assign agents by function" | None of the three papers organises by object; all three split roles by function or by verifier. Stage 3's answer is in [03](03_agent_architecture.md#4-by-object-or-by-function-the-answer) and is measured in Study 2 (the construction-organisation study) | §2.4 note; §5.1 |
| "search for suitable models in the Unity Asset Store and learn from templates or existing open-source projects" | Robin's concise-scout and deep-surveyor split, applied to open asset sources; the Asset Store itself stays a human-only step | §4.4; AIS-1 (The AI Scientist's template mechanism, §2.4) |
| "why using a single agent is insufficient" | None of the three papers shows that it is; Stage 3 tests it against matched single-agent controls | §1.4; §5.2 |
| "the UniGen repo … with report at https://arxiv.org/abs/2509.26161" | UniGen is the sequential baseline whose information flow Stage 3's cell A (a UniGen-like sequential repair chain) reproduces | §7 |

### 1.1 Three kinds of statement

Every row in this file is one of three things, and the tables say which.

| Kind | Meaning | Where it is specified |
|---|---|---|
| **Assumed from Stage 2** | Exists once Stage 2's six exit gates X1–X6 are closed. Marked **Stage 2:** in the counterpart column | [01](01_research_framing.md#assumed-built-and-claimed) |
| **Built in Stage 3** | New engineering with an owner and an acceptance test. Marked **New:**, or **Stage 2, extended:** when an existing component changes | [03](03_agent_architecture.md), [07](07_work_plan_timeline_and_risks.md) |
| **Research claim** | A hypothesis with an unknown outcome, tested under preregistration with a written reading for every result | [04](04_single_agent_failure_modes_and_ablations.md), [06](06_evaluation_protocol.md) |

Choices that are judgments rather than sourced facts are marked "(design judgment)". Paper facts come from the research notes on [The AI Scientist](research/notes/paper1_ai_scientist.md), [Co-Scientist](research/notes/paper2_co_scientist.md) and [Robin](research/notes/paper3_robin.md), which read the full Nature texts and preprints. Every identifier is also in the [glossary](01_research_framing.md#glossary).

### 1.2 One fate per mechanism

We extracted 29 mechanisms from the three papers (12 from The AI Scientist, IDs AIS-1 to AIS-12; 9 from Co-Scientist, COS-1 to COS-9; 8 from Robin, ROB-1 to ROB-8). Each gets exactly one fate (design judgment), so no mechanism is both "tested" and "assumed". Some visible paper mechanisms were not extracted because Stage 3 has no counterpart to test (design judgment): The AI Scientist's manuscript writing and citation rounds, and its advice to sandbox generated code (Stage 2 already contains execution, and DEC-4, the Stage 1/2 decision forbidding model-written C#, applies); Co-Scientist's context memory and restarts (Stage 2's resumable run ledger provides this); and Robin's per-call cost tracking (Stage 3 logs tokens and US$ per call in every cell).

| Fate | Meaning | Claim allowed |
|---|---|---|
| **CONF-C1** | Isolated by the first confirmatory test, C1 (the evidence contrast) | Yes, if C1 is still confirmatory after the burn-in status rule (KD1: C1 is demoted to estimation before any confirmatory run if burn-in projects its effect below 0.20) and rejects |
| **CONF-C2** | Part of the context-separation treatment that the second confirmatory test, C2, tests as a whole (separate contexts for critique, evolution and ranking) | Only jointly; no single component is credited |
| **BUNDLE** | Present inside the multi-agent cell and usually inside its controls, never isolated | None |
| **SEC** | Tested as a secondary estimate in its own study | Estimate only, no significance language |
| **OFF** | Tested offline on stored evidence (no new Unity jobs) | Estimate only |
| **EXT** | Tested only in a capacity-triggered extension | Estimate only, if the extension runs |
| **INFRA** | Shared deterministic infrastructure present in every cell | None |
| **NOT** | Deliberately not copied | — |

### 1.3 Key to identifiers used in this file

Stage 3's main experiment is **Study 1** ("why multi-agent"). Its *cells* are conditions; a *block* is one task run under every cell of its track. **Track G** has 32 non-seeded, hazard-dense generation prompts at the default S-full design size (40 at the larger S-plus size, 24 at S-min; [06](06_evaluation_protocol.md#23-design-sizes-runs-demand-and-test-sizes)); **Track R** has 16 repairs of scenes with one hidden, seeded dynamic defect.

| ID | Meaning |
|---|---|
| **LLM, VLM** | Large language model; vision-language model |
| **SceneSpec, GoalSpec** | The typed scene specification that agents patch and a deterministic C# builder materialises in Unity; the compiled, human-reviewed task specification (constraints, relations, protected objects, obligations) |
| **DVC** | Dynamic-valid completion, the primary outcome: the selected scene passes every static and motion-time hard gate and every scenario obligation on three jittered replays (seeds 11, 22, 33), recomputed by non-model code from engine output. **DVC-heldout** repeats the test on held-out seeds with wider jitter and, on one seed, a swapped robot controller |
| **MA** | The multi-agent cell: Stage 2's condition D plus motion-time evidence, invalidation events and three planner strategies, with planners, a functional critic, a vision critic, an evolution role and a pairwise ranker in separate contexts |
| **MA-static** | MA seeing only plan-time (t = 0) evidence: static checks plus a short settle pre-roll ("prior-practice verification") |
| **MA-verdict** | MA seeing static values plus only the names and pass/fail of the motion-time gates. MA, MA-static and MA-verdict form the "MA family" |
| **MA-1shot** | A replay-only arm derived from MA's ledgers: MA's best round-0 scene replayed without any refinement |
| **S\*** | One free single-agent context with nine tools and the same evidence as MA, pulled on demand |
| **S\*-struct** | One context forced through MA's exact workflow (three strategy prompts, rounds, pushed critic evidence, stop rule); the comparator of C2 |
| **A** | Track R only: a UniGen-like sequential chain that sees compile errors and the *names* of failed gates, never values |
| **B×3**, **B(k = 1)** | Track R only: three independent chains with full execution feedback but no vision or tournament, best chain selected; B(k = 1) is chain 1 read alone |
| **F** | Stage 2's condition D plus three vision trajectories and meta-review; a stretch extension only |
| **C1 = H-E** | Confirmatory evidence hypothesis: MA beats MA-static on DVC (Track G) |
| **C2 = H-O** | Confirmatory organisation hypothesis: MA beats S\*-struct on DVC at equal caps (all blocks; same sign needed on both tracks) |
| **H-T, H-SA** | Gated family-2 tests (tested with Holm's step-down multiplicity correction only if every confirmatory hypothesis rejects; otherwise reported as estimates): MA vs MA-verdict (time-resolved evidence vs verdicts); MA vs S\* (practical single agent) |
| **H-I, H-W, H-S, H-G, H-R, H-L, H-C, H-K** | Secondary estimates: refinement (MA vs MA-1shot); forced workflow (S\*-struct vs S\*); structure vs retries (MA vs B×3); execution grounding (B(k = 1) vs A); regressions with depth; whether a frozen lint suite and kinematic simulator would suffice; coordination tax; Kim et al.'s 45% ceiling as moderator |
| **H-V, H-En, H-Sel, H-J, H-SR2, H-SR3** | Offline hypotheses: vision recall of dynamic violations; ensembles cut flips, not misses; gate-filtered BTL selection beats alternatives; a judge-family swap changes no conclusion; self-ranked scores outrun grounded quality; BTL leaders pass DVC above the one-shot reference |
| **Q3-H1, Q3-H2** | Study 3 hypotheses: grounded asset scouts make fewer wrong licence claims; retrieved exemplars raise first-pass validity |
| **FM1–FM12** | Single-agent failure modes ([04](04_single_agent_failure_modes_and_ablations.md)): FM1 unverified self-assessment; FM2 text-blind defects; FM3 static reasoning about dynamics; FM4 API, asset or licence hallucination; FM5 constraint forgetting and regression; FM6 mode collapse; FM7 selection failure and judge bias; FM8 premature termination and neglect; FM9 degeneration of thought (re-proposing the same patch); FM10 context overflow; FM11 reasoning–action mismatch; FM12 information isolation between agents |
| **O1–O8** | Offline studies: O1 detection ladder (rungs DL0–DL5 from compile errors to time-indexed findings; DL3 = one vision critic, DL4 = three plus meta-review); O2 counterfactual selection on frozen pools; O3 judge-family swap; O4 vision recall; O5 failure-mode annotation; O6 ledger analyses (anytime curves; self-ranking analyses SR-2, SR-3); O7 frozen lint suite plus kinematic simulator L-sim; O8 ensemble size |
| **EXT-0, EXT-2, EXT-5, EXT-7, EXT-8** | Capacity-triggered extensions: second generator family (Claude Haiku 5.5); F on Track R; insights conditioning; MA-1strat (three roots from one strategy); MA without the vision critic |
| **Study 2; Fn, Hi, Hi-obj, Hy** | Construction-organisation study (descriptive): construction agents organised by function; by object group; one owner per object; hybrid along Unity's state ownership |
| **Study 3a, 3b; EX-none, EX-rand, EX-ret** | Asset-grounding study; exemplar study with no exemplars, random exemplars, or retrieved nearest exemplars |
| **Scenario obligations; DM1–DM6** | Task requirements (requested movers, proximity, light poses, shadows, robot) that block "repair by deletion"; motion-time metrics (shadows, collisions, navigation, feet, falls, wheel slip) |
| **St1–St4; Q_det; BTL** | Evidence stages (structural, static, dynamic, replay); deterministic candidate score; Bradley–Terry–Luce pairwise ranking model |
| **KD1, KD3, KD13; DEC-4, DEC-9; X3** | Key decision 1 (Holm testing of C1 and C2 at familywise α = 0.05, C1's demotion rule, and serial gatekeeping of H-T and H-SA); key decision 3 (the meaning of "multi-agent"); key decision 13 (every claim scoped to DeepSeek-V4.1-Flash); Stage 1/2 decision 4 (no model-written C#) and decision 9 (seeded-defect target constants leaked into the evolution prompt); Stage 2 exit gate 3 (cited retrieval in a real run) |
| **OP; RA, RB, RC; W1, W5; G1a; Prereg-1** | Operator and principal investigator; raters RA and RB, with RC as backup and second failure-mode coder (named so to avoid confusion with cells A and B); plan weeks (W1 = 2–6 Nov 2026, W5 = 30 Nov–4 Dec 2026); the gate closing W1; the first preregistration (Fri 11 Dec 2026) |

Other identifiers that appear in sibling files are defined in the [glossary](01_research_framing.md#glossary).

### 1.4 The finding that frames this file

Each paper demonstrates that a loop of propose, criticise, rank and improve *works*. None demonstrates that distributing that loop across separate agents is *why* it works: none compares the system with one agent given the same tools, the same evidence and the same budget (design judgment, based on the three paper notes). Stage 3's C2 (MA vs S\*-struct) is that test for robot-scene construction in Unity, and H-SA (MA vs S\*) is its practical-single-agent companion. Everything below is organised around that gap.

---

## 2. The AI Scientist

Lu, Lu, Lange, Yamada, Hu, Foerster, Ha and Clune, "Towards end-to-end automation of AI research", Nature 651:914–919, 25 March 2026 (Lu et al. 2026). Source: [research note](research/notes/paper1_ai_scientist.md) §0–§9.

### 2.1 What it built

A staged pipeline that turns a research-area prompt into a reviewed manuscript ([research note](research/notes/paper1_ai_scientist.md) §1–§2):

- **Idea generation.** An LLM acts as a mutation operator over an archive of ideas, with a Semantic Scholar novelty filter (up to 10 search rounds) that discards ideas too close to published work.
- **Experiments, in two modes.** In *template-based* mode the Aider coding agent edits a human-written `experiment.py` that already reproduces a baseline run. In *template-free* mode a parallel best-first tree of experiment scripts grows under a four-stage "experiment progress manager" (preliminary investigation, hyperparameter tuning, research agenda, ablations). Nodes are marked buggy or non-buggy; buggy nodes get debug children and non-buggy nodes get refinement children. Specialised nodes de-duplicate tested configurations and replicate results across seeds. Different vendors' models fill different roles (e.g. Claude Sonnet 4 for code, o3 for code critique, GPT-4o for plot critique).
- **Plot critique.** A VLM critiques every figure; a flagged figure marks the node buggy and spawns a fix.
- **Write-up and review.** LaTeX writing with reflection and 20 citation rounds; then an Automated Reviewer of five independent reviews plus an "area chair" meta-review.

### 2.2 How it was validated

- **Reviewer calibration.** On ICLR decisions the Automated Reviewer reached 69% balanced accuracy against 66% for humans (F1 0.62 vs the inter-human 0.49 from NeurIPS 2021), and 66% on a 2025 set outside training data; the human and automated pools differ ([research note](research/notes/paper1_ai_scientist.md) §3.1, §6).
- **Scaling curves.** Paper score rises with base-model release date (P < 0.00001; Fig. 1b) and with the number of tree-search nodes (Fig. 3c). Fig. 1b is correlational. Fig. 3c varies the node budget, but quality is scored by the system's own Automated Reviewer and the node counts are in a supplement we have not read (to verify).
- **Blind workshop submission.** Of three template-free manuscripts submitted blind to the ICLR 2025 "I Can't Believe It's Not Better" (ICBINB) workshop (70% acceptance rate), one scored 6.33 (6/7/6), above the bar, and was withdrawn under a pre-registered protocol. Humans had chosen the three from the system's output on topic fit, implementation correctness and formatting.
- **Earlier reviewer ablations** (v1 preprint): reflection and a one-shot example each added about 2% (v1 Table 1); ensembling reduced variance but not error; recalibrating the threshold moved balanced accuracy from 0.61 to 0.65.

### 2.3 Its own failure modes and limitations

- By the authors' account the system does not yet reach top-tier standards, nor workshop standards consistently; failures include naive ideas, wrong implementation of the main idea, weak rigour, duplicated figures and hallucinated citations.
- **In the research note's reading (design judgment), the decisive failures were consistency failures across artefacts.** Post-mortems of the workshop papers found an idea proposed on SCAN-style benchmarks but run on arithmetic, about 57% test–train overlap in the accepted paper's data, a calibration method (temperature scaling) implemented but never run with the promised comparisons missing, and "domain adaptation" claimed where only augmentation ran ([research note](research/notes/paper1_ai_scientist.md) §4.1). Humans caught these. Our reading, not the authors' statement: no role checks idea ↔ code ↔ figure ↔ text ([research note](research/notes/paper1_ai_scientist.md) §4.2).
- Template-free mode is more exploratory but has lower success rates than template-based v1 (v2 README).
- Stage completion is judged by an LLM reading plots; the coded convergence check is never computed; a new stage resets the lineage (`parent = None`). In v1, generated code relaunched itself and edited its own time limits.
- **No ablation** compares the system with a monolithic single agent, or removes the progress manager, the VLM critic or the review ensemble ([research note](research/notes/paper1_ai_scientist.md) §5).

### 2.4 Mechanism-transfer table

| ID | Mechanism as named in the paper (paper's own validation) | Stage 3 counterpart or role | Failure mode answered | Test | Metric | Fate |
|---|---|---|---|---|---|---|
| AIS-1 | Template-based ("focused") vs template-free ("open-ended") modes; template-free less successful (README statement, no ablation) | **New:** Template Scout (an LLM role that proposes template and open-source fragments for owned extractors to convert; [03](03_agent_architecture.md#12-learning-from-templates-and-open-source-projects)) and owned extractor; owned layout motifs (builder-expanded patterns such as Row, AgainstWall, TileGrid); exemplar retrieval in Study 3b | FM4, FM6 | Study 3b: EX-ret vs EX-rand vs EX-none (Q3-H2) | First-pass static and dynamic validity per root build; near-duplicate rate; contamination canary (template-specific strings such as "FloorPlan1" or "small_house" appearing in outputs) | SEC |
| AIS-2 | Four-stage experiment progress manager with stage stopping criteria; completion judged by an LLM (design only) | **Stage 2, extended:** deterministic evidence stages St1 structural → St2 static → St3 dynamic → St4 replay, with the flag `St3_INVALIDATES_St2` when a static pass fails in motion | FM3, FM8 | C1 (MA vs MA-static); H-T (MA vs MA-verdict) | DVC; static–dynamic gap prevalence; time of first violation `t_first` | CONF-C1 |
| AIS-3 | Parallel best-first tree, debug and refine children; more nodes, higher score (Fig. 3c, correlational) | **Stage 2:** immutable candidate tree, at most 2 debug descendants per root; present in MA and S\*-struct alike | FM5, FM6 | H-S (MA vs B×3, Track R); O6 anytime curves | Regressions per step vs depth; DVC at matched executions | BUNDLE |
| AIS-4 | VLM plot critic that marks a node buggy and spawns a fix (qualitative only) | **Stage 2, extended:** vision critic in its own context, shown violation-time probe frames (frames rendered around the time of first violation, `t_first`) | FM2 | C2 (jointly); O4 (H-V); EXT-8 | DVC (C2); vision recall of dynamic violations | CONF-C2 |
| AIS-5 | Automated Reviewer: five independent reviews plus area-chair meta-review; ensembling cut variance, not error | **Stage 2:** condition F's three vision trajectories plus meta-reviewer | FM7 | H-En (O8, ensemble size 1/3/5); O1 rung DL4; EXT-2 | Decision flips; recall and precision per defect class | OFF |
| AIS-6 | Curated per-role slices with no monolithic prompt (the research note's description; the paper does not name it; never ablated) | **New:** per-role `InvocationContext` with information scopes and a prompt-leakage audit ([03](03_agent_architecture.md)) | FM10 | **C2 itself**: MA vs S\*-struct (this is the treatment defined by KD3) | DVC by track; masking events (logged truncations of S\*'s or S\*-struct's context when the next request would exceed 200k tokens or 40 MiB); context size at failure | CONF-C2 |
| AIS-7 | Replication nodes (seeds) and aggregation nodes (mean ± s.d.) | **Stage 2, extended:** three-seed jittered replay for DVC; held-out replays for DVC-heldout | — (single-seed luck; no FM code) | Policy in every cell | DVC; DVC-heldout | INFRA |
| AIS-8 | Records of tested configurations "to prevent redundant experiments" | **New:** shared patch ledger that denies exact repeats in every cell | FM9 | Counted in every cell | Denied-repeat attempts per run | INFRA |
| AIS-9 | Idea–code–figure mismatches caught only by humans | **New:** conformance check: predicted vs measured metric change; declared vs computed invalidation events | FM11 | Diagnostic in every cell | Mismatch share | INFRA |
| AIS-10 | Quality tracks base-model release date (Fig. 1b) | **New:** judge-family swap to Claude Haiku 5.5; generator replication | FM7 | H-J (O3); EXT-0 | Whether any conclusion changes; MA − S\*-struct with the second generator | OFF |
| AIS-11 | Search budget vs quality (Fig. 3c) | **New:** anytime curves read from run ledgers | FM6 | O6 | DVC vs executions, worker-minutes and tokens, including a reasoning-token-matched read | OFF |
| AIS-12 | Idea archive with a Semantic Scholar novelty filter | None: task sets are fixed and human-authored; nearest analogue is the spec-distance metric (COS-7) | FM6 | — | — | NOT |

**What this paper contributes to the brief's organisation question.** The AI Scientist splits roles by *verifier and artefact* (execution checks code, a VLM checks plots, a reviewer checks the PDF), never by subject matter ([research note](research/notes/paper1_ai_scientist.md) §8.1). Stage 3 adopts this for verification (one critic over deterministic evidence, one over pixels); construction organisation is answered in [03](03_agent_architecture.md#4-by-object-or-by-function-the-answer) and measured in Study 2.

### 2.5 What not to copy, and why

| Not copied | Why |
|---|---|
| LLM-judged stage completion | It is a soft gate; Stage 3's gates are recomputed from engine bytes by non-model code and decide every stage |
| Debug probability 1.0 (always debug first) | A stuck lineage can consume the budget; Stage 2's cap of two debug descendants per root is kept |
| `parent = None` lineage resets between stages | Lineage is needed for paired parent→child analysis; candidates keep immutable `parent_id` and `root_id` |
| Human pre-filtering before the judge | It hides the system's failure rate; Stage 3 reports all started runs and logs human minutes, and any manual edit disqualifies a run |
| The LLM reviewer as the outcome | DVC is computed by code; Stage 2's final visual assessor V, an acceptance gate there calibrated only against two AI agent raters (DEC-17), is descriptive only in Stage 3 |
| Free-form code generation | DEC-4 forbids model-written C#. In a 2026 preprint census of four open-weight models of 7B–30B parameters (Qwen2.5-7B, DeepSeek-16B, Codestral-22B, Qwen3-30B; no repair loop), 0 of 10,400 single-pass C# generations compiled into a runnable Unity scene, mostly for lack of engine knowledge (Unity compiler census 2026; medium confidence; [research note](research/notes/prior_work_scene_generation.md) §2.2). The census did not test frontier models, so it motivates DEC-4 rather than showing that DeepSeek-V4.1-Flash would fail (design judgment) |
| Open-ended idea generation (AIS-12) | Stage 3's prompts are frozen and hashed before the confirmatory runs; novelty search would change the task under test |

---

## 3. Co-Scientist

Gottweis, Weng, …, Natarajan, "Accelerating scientific discovery with Co-Scientist", Nature 655:487–496, 19 May 2026 (Gottweis et al. 2026). Source: [research note](research/notes/paper2_co_scientist.md) §1–§10, which also read the revised preprint's supplementary notes (ablations, pseudocode, prompts).

### 3.1 What it built

An asynchronous multi-agent system on Gemini 2.0 that turns a natural-language research goal into ranked, literature-grounded, testable hypotheses through a loop the authors call "generate, debate, evolve" ([research note](research/notes/paper2_co_scientist.md) §2–§4):

- **Supervisor.** Parses the goal into a research-plan configuration, keeps a task queue, and weights and samples the specialised agents from summary statistics (rule undisclosed). The published pseudocode chains tasks by events (a new hypothesis triggers review; a reviewed one enters the tournament) and runs evolution when quality stops improving.
- **Generation** with a library of strategies: literature exploration, simulated scientific debate, iterative identification of testable assumptions, and research expansion into unexplored regions.
- **Reflection** with six review types, including search-grounded full review, deep verification (test each assumption) and simulation review (the LLM imagines the experiment step by step).
- **Ranking** by an Elo tournament (Elo: a chess-style rating updated after each pairwise match; initial rating 1200): multi-turn debates for top pairs, single-turn comparisons for the rest, pairing by similarity and recency.
- **Proximity** (similarity graph); **Evolution** with six operators (e.g. grounding, combination, simplification) that create new hypotheses and never overwrite old ones; **Meta-review**, which appends recurring critique patterns to every agent's prompt.
- **Experts in the loop** set and refine the goal, add reviews and hypotheses, and select candidates for the lab.

### 3.2 How it was validated

- **Compute scaling.** Over 203 goals in ten temporal buckets, best and top-10 Elo rise monotonically with compute (Fig. 2a). On 15 expert-curated goals it eventually overtook o1, o3-mini-high, DeepSeek-R1, two Gemini 2.0 variants and the experts' best guesses by Elo; o3-mini-high and DeepSeek-R1 were competitive at much lower compute.
- **Elo validity check.** On GPQA diamond (graduate-level science questions), accuracy rises with Elo bin; the top-Elo answer was correct 78.4% of the time.
- **Blinded experts** on 11 goals ranked it best among four systems (mean preference rank 2.36, where 1 = best and 4 = worst; novelty 3.64/5; impact 3.09/5); the authors call the study small.
- **Component ablations** (supplementary note 3): search-grounded review cut the novelty score given to 200 already-published ideas from 6.14 to 2.38 (lower is correct); the debate ranking prompt nearly eliminated second-position bias over 2,000 matches; evolution raised GPQA precision from 70.9% to 75.4% (+4.5 points, confidence interval (CI) [−2, 11]; the research note reads it as a 95% interval, to verify against Supplementary Note 3) and the maximum quality on paper QA (a benchmark of 200 bioRxiv papers published after the model's knowledge cutoff, whose hypotheses the system must re-derive) from 4.7 to 5.6 (+0.9, CI [0.05, 1.7]); meta-review moved correctness AUC (area under the receiver-operating-characteristic curve) from 0.629 to 0.634 on GPQA and from 0.521 to 0.597 on paper QA; no single generation strategy dominated.
- **Three wet-lab validations, all with experts in the loop**: leukaemia drug repurposing (e.g. KIRA6, half-maximal inhibitory concentration 10 nM in KG-1a cells vs 180 nM in a control line), liver fibrosis (drugs against three proposed epigenetic targets tested in human hepatic organoids; two were anti-fibrotic, one of them the approved drug vorinostat), and an unpublished phage-tail mechanism recovered within two days. Safety red-teaming used 1,200 adversarial goals.

### 3.3 Its own failure modes and limitations

- Elo is an auto-evaluation, not ground truth; the authors warn it may favour attributes that do not match scientists' preferences ([research note](research/notes/paper2_co_scientist.md) §5.2).
- The Supervisor's weighting is undisclosed and never ablated; several component effects are small or uncertain (evolution's GPQA interval includes zero; meta-review adds 0.005 AUC on GPQA).
- **No ablation removes the multi-agent scaffold at equal compute**, and no comparison is cost-normalised; the single-shot baselines received far less compute ([research note](research/notes/paper2_co_scientist.md) §7).
- One model family fills every role, so agreement between its critics is weak evidence of independence (our reading, not the authors' statement). Experts selected every candidate that went to the lab; they spent under 1 h defining a goal and about 3 h on final review and selection ([research note](research/notes/paper2_co_scientist.md) §8).

### 3.4 Mechanism-transfer table

| ID | Mechanism as named in the paper (paper's own validation) | Stage 3 counterpart or role | Failure mode answered | Test | Metric | Fate |
|---|---|---|---|---|---|---|
| COS-1 | Supervisor: asynchronous task queue, statistics-driven weighting (never ablated; weighting undisclosed) | **Stage 2, extended:** deterministic run scheduler and campaign runner on Stage 2's `scenelab benchmark`, plus a deterministic event router; Co-Scientist-style weighting is logged only as a counterfactual | — | None | — | INFRA (LLM-driven scheduling itself: NOT) |
| COS-2 | Library of generation strategies; no single strategy dominant | **New:** three planner strategies (motif-grounded, constraint-decomposition, coverage-expansion) issued to MA's three planners and, as prompts, to S\*-struct alike | FM6 | Winner share (descriptive); EXT-7 (MA-1strat) | Winner share by strategy; spec diversity; DVC under EXT-7 | BUNDLE (EXT-7 isolates) |
| COS-3 | Reflection's review types, including deep verification and simulation review; grounded review cut hallucinated novelty 6.14 → 2.38 | **New:** per-relation and per-time deterministic checks; the PlayMode episode *is* the simulation review, run in the engine rather than imagined | FM1, FM3 | C1; H-T | DVC; static–dynamic gap | CONF-C1 |
| COS-4 | Elo tournament of pairwise debates in both orders; debate prompt nearly removed positional bias | **Stage 2, extended:** gate-filtered pairwise ranker in its own context, both orders, aggregated by BTL; no debate | FM7 | C2 (jointly); H-Sel (O2); H-SR3 (O6) | Order consistency; probability that the BTL leader passes DVC; DVC | CONF-C2 |
| COS-5 | Evolution never overwrites; children must win the tournament; GPQA +4.5, CI [−2, 11] | **Stage 2, extended:** immutable children with a stated operator and declared events, in every cell that evolves | FM5 | H-R (analysed conditional on context-masking events) | Regressions per step vs lineage depth | BUNDLE |
| COS-6 | Meta-review critique appended to all prompts; AUC 0.629 → 0.634 (GPQA), 0.521 → 0.597 (paper QA) | **Stage 2:** condition F's meta-reviewer | FM9 | O1 rung DL4; EXT-2 | Recall per defect class; recurrence of the same finding across rounds | OFF |
| COS-7 | Proximity agent (similarity graph; heat-map validation only) | **New:** deterministic spec distance over placement, light pose and route | FM6 | Metric only | Diversity; copy rate | INFRA |
| COS-8 | Elo rising over ten temporal buckets (203 goals); top-Elo GPQA accuracy 78.4% | **New:** SR-2 (self-ranked BTL vs grounded quality by creation-order bucket) and SR-3 (probability that the BTL leader passes DVC on replay, by BTL quintile, against the MA-1shot reference) | FM7 | O6 (H-SR2, H-SR3) | Grounded quality per bucket; DVC of BTL leaders | OFF |
| COS-9 | Expert in the loop; safety review | **New:** operator at asset admission and Track G GoalSpec sign-off; typed `Deviation` records (any change after preregistration, each creating a new study version); prompt-leakage audit | — | None | Human minutes logged per run | INFRA |

**What this paper contributes to the brief.** Co-Scientist's simulation review imagines an experiment because none can be run; SceneLab runs it in Unity, turning COS-3 into byte-recomputed evidence (hence C1, not C2). The event-chained Supervisor is the model for Stage 3's deterministic invalidation events, where a placement change voids a stale route critique ([03](03_agent_architecture.md#83-invalidation-events)).

### 3.5 What not to copy, and why

| Not copied | Why |
|---|---|
| Elo as the outcome | It is self-referential; DVC is computed by code from engine output, and self-ranking is studied only as a diagnostic (SR-2) |
| Multi-turn debate between agents | Majority voting accounts for most gains attributed to multi-agent debate (Choi et al. 2025, secondary), and debate does not reliably beat simpler prompting (Smit et al. 2023) ([research note](research/notes/single_agent_failure_theory.md) §1.5); the ranker instead compares measured evidence in both orders |
| Undisclosed adaptive weighting of agents | Unauditable, and it would confound the cell contrasts; the scheduler is deterministic and identical across matched cells |
| LLM simulation review where PlayMode exists | The engine provides the real episode; an imagined one adds cost and error |
| Comparisons that are not matched | Co-Scientist's baselines got less compute; Stage 3 matches executions, Unity worker-seconds and wall clock, and reports tokens and dollars |

---

## 4. Robin

Ghareeb, Chang, …, Rodriques, "A multi-agent system for automating scientific discovery", Nature 655:497–505, 19 May 2026 (Ghareeb et al. 2026). Source: [research note](research/notes/paper3_robin.md) §0–§9. Two facts are easy to get wrong and are used correctly throughout: Robin ranks with **Bradley–Terry–Luce (BTL), never Elo**, and the upregulated gene is **ABCA1**, not ABCA4.

### 4.1 What it built

A semi-autonomous "lab-in-the-loop" system for drug repurposing, demonstrated on dry age-related macular degeneration ([research note](research/notes/paper3_robin.md) §1, §4):

- **Orchestrator** (o4-mini) that formulates questions, proposes mechanisms, assays and candidates, interprets analyses and proposes follow-ups.
- **Crow**, a concise literature agent built on PaperQA2 (PaperQA2 2024) that answers with citations and can decline when evidence is thin; **Falcon**, a deep literature agent writing one report per candidate with rationale *and limitations*; **Finch**, a data-analysis agent that writes and runs notebook code over raw flow-cytometry or RNA-sequencing data, run as eight independent trajectories merged by consensus (findings in more than half).
- **Ranking** by a Claude 3.7 Sonnet pairwise judge whose prompt was distilled from expert pairwise judgments, aggregated by BTL (round robin up to 25 items, else 300 random pairs).
- **Feedback**: a structured "experimental insights" record from each round conditions the next round.
- **Deterministic orchestration**: the agentic orchestrator almost always called tools in the same order, so the authors rewrote it as a fixed notebook.

### 4.2 How it was validated

- **Discovery.** Of 30 round-1 candidates, scientists tested five and Finch identified the Rho-kinase (ROCK) inhibitor Y-27632; a follow-up RNA-sequencing experiment showed ABCA1 up threefold (adjusted P = 2.13 × 10⁻⁸³). Round 2, conditioned on round-1 insights, proposed ripasudil, which raised retinal-pigment-epithelium phagocytosis 1.89× over vehicle (human re-analysis 1.75×). Re-screening in stem-cell-derived cells replicated the hits and found a new one, KL001.
- **Grounding ablation.** Replacing the literature agents with plain o4-mini calls on the same prompts sharply increased hallucinated references: for assay proposals, Crow 0% vs o4-mini 44.5 ± 6.37% (n = 15). Ablating Crow alone was masked, because Falcon's final reports correct or omit Crow-stage errors. In a 50-vs-50 BTL tournament every ablation lowered proposal quality (permutation test).
- **Analysis harness.** Finch scored 22.8 ± 1.7% on 170 questions from BixBench (a bioinformatics data-analysis benchmark) against 1.6 ± 1.2% for the bare model (BixBench 2025).
- **Judge validity.** The judge's top 10 overlapped the experts' by 7.25 items on average; consistency on repeated pairs was 88% vs the experts' 61%.
- **External baseline and cost.** OpenAI Deep Research, given the same prompt, yielded 17 unique candidates and no hits. A run cost US$10.76.

### 4.3 Its own failure modes and limitations

- Humans chose which candidates to test, added a positive control, wrote the executable protocols, substituted the assay substrate and cell line for practical reasons (reported in prose, not as typed deviations; the research note's reading), ran the wet lab, typed the analysis prompts and decided when to stop ([research note](research/notes/paper3_robin.md) §3).
- **Not ablated**: the feedback loop itself (round 2 with vs without round-1 insights), the number of Finch trajectories (1 vs 8) and its 50% threshold, and pairwise vs pointwise judging.
- One disease; the claimed time savings (about 200-fold) are self-estimated. Multi-step analysis is brittle (Finch 15.3% on bioinformatics vs 47.9% on biostatistics questions) and relies on expert prompt engineering. Orchestrator errors are unmeasured because the orchestrator was made deterministic (the research note's reading, not the authors' statement; [research note](research/notes/paper3_robin.md) §5).

### 4.4 Mechanism-transfer table

| ID | Mechanism as named in the paper (paper's own validation) | Stage 3 counterpart or role | Failure mode answered | Test | Metric | Fate |
|---|---|---|---|---|---|---|
| ROB-1 | Crow: concise cited answers with an abstain path; 0% vs 44.5 ± 6.37% hallucinated references (n = 15) | **New:** Asset Scout, which returns at most three cited asset-record drafts per asset need from programmatic open sources, or `INSUFFICIENT_EVIDENCE` | FM4 | Study 3a: three arms (no tools; ungrounded but told to cite, Robin's exact ablation; grounded Scout plus Surveyor) (Q3-H1) | Licence-claim accuracy against hashed licence texts (primary); unverifiable-claim rate; abstention correctness on 10 unsatisfiable needs | SEC |
| ROB-2 | Falcon: deep per-candidate report with limitations; masks Crow's errors | **New:** Asset Surveyor: survey report (licence id and text hash, redistribution and AI-input clauses, dimensions, limitations) that re-verifies every Scout citation | FM4 | Study 3a claim audit by blinded raters RA and RB (all 120 proposals) | As ROB-1 | SEC |
| ROB-3 | Finch: code-writing analyst, eight trajectories, > 50% consensus (consensus not ablated) | **New:** owned deterministic DM1–DM6 metric library; no agent writes analysis code | FM2, FM3 | None for Finch itself; the multi-trajectory consensus idea is examined only through AIS-5's ensemble study (O8) | — | NOT (as an agent) |
| ROB-4 | Pairwise LLM judge plus BTL; judge prompt distilled from expert pairs; top-10 overlap 7.25/10; consistency 88% vs 61% | **Stage 2, extended:** BTL ranker; human BTL with a 10,000-permutation test in rater session 2; any LLM judge rubric distilled from 30 rater pairs per family and validated on 30 held-out pairs | FM7 | C2 (jointly); O2 (H-Sel); rater sessions ([06](06_evaluation_protocol.md)) | DVC; selection agreement; order consistency | CONF-C2 |
| ROB-5 | "Experimental insights" record (JSON) conditions the next round (never ablated) | **Stage 2, extended:** time-stamped findings passed to evolution; F's insights block | FM3, FM9 | EXT-5: insights vs scores-only vs none (builds only) | Paired improvement over the round-1 winner | EXT |
| ROB-6 | Orchestrator rewritten as a deterministic notebook | **Stage 2, extended:** the supervisor is code | — | None | — | INFRA |
| ROB-7 | Ablation by bare-model replacement with the same prompt | **New:** every ablation preserves prompts and caps; S\*-struct is the matched single-context control | — | Design rule | — | INFRA |
| ROB-8 | Humans at irreversible steps; deviations reported in prose | **New:** operator at asset admission; typed `Deviation` records; human minutes logged; any manual edit disqualifies a run | — | Policy | Human minutes per run | INFRA |

**What this paper contributes to the brief.** The brief asks whether agents could "search for suitable models in the Unity Asset Store and learn from templates or existing open-source projects". Robin supplies the role split (concise scout, deep surveyor that re-checks it) and the evaluation (same model and prompt, retrieval removed, references checked blind). Agents cannot lawfully query the Asset Store (there is no public search API, and the end-user licence agreement bans access "through any automated means" and use of assets as AI inputs; [research note](research/notes/unity_mechanics.md) §7; [research note](research/notes/assets_robots_environments.md) §2), so the Scout queries open sources and writes Store search strings for a human ([03](03_agent_architecture.md#111-the-asset-store-boundary), [05](05_environments_assets_and_benchmarks.md#7-online-sources-for-inspiration-and-how-the-scouts-use-them)).

### 4.5 What not to copy, and why

| Not copied | Why |
|---|---|
| Agent-written analysis code | DEC-4; motion-time metrics must be identical across cells and recomputable from bytes, so they are an owned library |
| The 50%-of-8 consensus threshold | Never calibrated or ablated in the paper; ensemble size is studied offline instead (O8) |
| Self-estimated time savings | Stage 3 reports measured worker-minutes, wall time, tokens and US$ |
| Prose-only deviations | Every human change is a typed `Deviation` that creates a new study version |
| Generalising from one case | Stage 3 claims are scoped to two scene families, hazard-dense prompts and one generator family (KD13) |
| Robin's 44.5% as an effect size | It is an **analogy** for Q3-H1 only; asset licence claims are a different task, so it is not used as a prior for power |

---

## 5. Cross-paper synthesis: shared patterns and "why multi-agent"

### 5.1 Patterns

| Pattern | Mechanisms | "Why multi-agent" argument it offers | Counter-evidence to weigh | Stage 3 test |
|---|---|---|---|---|
| **Execution or simulation evidence gates progress** (AI Scientist's buggy nodes and stage gates; Co-Scientist's simulation review; Robin's wet lab and Finch) | AIS-2, COS-3 | **None by itself.** It argues for *evidence*, which one agent can also use | In Stage 2's A/B campaign, execution feedback alone separated 0/6 from 6/6 hard-failure repairs (descriptive until the DEC-9-clean re-run) | C1, H-T, H-L, H-G |
| **Generate → critique → rank → evolve, in separate roles** | AIS-4, AIS-6, COS-2 to COS-5, ROB-4 | Critique and ranking that are independent of the generator avoid self-verification, neglect of visible failures and repeated patches | Intrinsic self-correction fails but *sound external verification* works even when re-prompting one model (Huang et al. 2023; Stechly et al. 2024; CRITIC 2023); budget-matched studies favour single agents outside decomposable tasks (Kim et al. 2025; Tran & Kiela 2026) | **C2** (context separation as a whole); H-I (refinement); O2 (selection rule); EXT-7 (strategies) |
| **Roles split by function or verifier, never by object** | AIS-4, AIS-6 (one verifier per artefact); COS-1 (event-chained specialists); ROB-1 to ROB-3 (specialists by task) | Specialists with different inputs catch different errors; none of the three tests object ownership | Hierarchies lose when units share state (Kim et al. 2025: PlanCraft −39% to −70%; in MineCollab 2025 agents undo each other's builds; [research note](research/notes/gap_org_structures.md) §2) | Study 2 (Hi, Hi-obj vs Fn, Hy; descriptive); CM1–CM2 (coupling metrics: share of accepted patches whose events land in domains no object owner would hold, such as lighting, render or navigation; share that flip a gate outside the patch's own domain) in every Study 1 run; see [04](04_single_agent_failure_modes_and_ablations.md#67-hierarchical-and-hybrid-organisation) |
| **Grounded retrieval with abstention** | ROB-1, ROB-2; Co-Scientist's search-grounded review; AIS-12's novelty filter | A specialist that can say "insufficient evidence" stops hallucinated sources, and a downstream deep agent can repair an upstream one | Grounding is a tool property: one agent with the same retrieval tools may recover it | Study 3a |
| **Independent trajectories plus consensus or meta-analysis** | AIS-5, COS-6, ROB-3 | Averaging independent judgments reduces variance | The AI Scientist's own ablation: variance falls, error does not; voting explains most debate gains | O1 (DL3 vs DL4), O8; EXT-2 |
| **Test-time compute scaling** | AIS-11, COS-8 | More candidates and more rounds buy quality | Co-Scientist's curve is correlational and self-scored (Elo); The AI Scientist's is a budget sweep scored by its own reviewer. Coverage grows with the number of samples, but without an automatic verifier, selection by voting or reward models plateaus (Large Language Monkeys 2024); cheap retries match complex agents (Kapoor et al. 2024) | O6 anytime curves; H-S (MA vs B×3) |
| **Humans at irreversible steps; orchestration partly moved into code** | COS-1, COS-9, ROB-6, ROB-8 (AIS-2 is the counter-example) | **None.** The move to fixed control flow is only partly shared: Robin rewrote its orchestrator as a fixed notebook; Co-Scientist's published pseudocode chains tasks by fixed events (weighting undisclosed); The AI Scientist keeps LLM-judged stage transitions and an LLM best-first selector. All three kept humans at selection and irreversible steps | The AI Scientist argues for a "looser structure" than a fixed workflow graph ([research note](research/notes/paper1_ai_scientist.md) §2.2–§2.3) | INFRA. Human boundary: OP signs off Track G GoalSpecs, admits assets and runs any Asset Store search by hand; defect-blind RB reviews Track R GoalSpecs; RA and RB rate in two sessions and audit Study 3a; no human edit inside a run (an edit disqualifies it); human minutes logged per run |
| **Model heterogeneity across roles** (AI Scientist uses several vendors; Robin three families; Co-Scientist one) | AIS-10 | Different models may make less correlated errors | Never isolated in any of the three papers | O3 (judge swap); EXT-0 (second generator) |
| **Not shown by any of the three** | — | A single agent with the same tools, evidence and budget | — | **C2 (MA vs S\*-struct); H-SA (MA vs S\*)** |

### 5.2 Reading the patterns

Read together, the three papers make a narrower case than their titles suggest (design judgment):

1. **The strongest evidence is for grounding, not multiplicity.** Robin's cleanest results are a grounding ablation (44.5% vs 0% hallucinated references) and a harness ablation (22.8% vs 1.6%); Co-Scientist's largest component effect is search-grounded review (6.14 → 2.38). These show that what a role can access (retrieved sources, an execution harness) matters more than how many roles there are. Stage 3 tests the retrieval version in Study 3a (Q3-H1: grounded Asset Scout and Surveyor vs an ungrounded model told to cite) and the evidence version, motion-time engine evidence, as thesis part Th-E (evidence; [01](01_research_framing.md#thesis)) through C1. The harness lesson is built in as the owned DM1–DM6 metric library (ROB-3).
2. **Only the generate–critique–rank–evolve loop could justify several agents**, through independence: a critic or ranker that did not write the candidate does not grade its own work. Stage 3 tests this as thesis part Th-O (organisation) through C2, where S\*-struct gets MA's strategies, rounds, pushed evidence, stop rule, tools and caps in one context. Under the literature prior, "inconclusive" is the most likely C2 outcome, and the paper plan says so ([08](08_paper_plan.md#7-result-patterns-and-pre-written-framings)).
3. **Ensembles and test-time scaling are variance and budget arguments**, readable from stored ledgers, so they are tested offline.
4. **Robin made orchestration deterministic and Co-Scientist's control flow is event-chained; all three kept humans at irreversible decisions.** The AI Scientist is the exception on orchestration, keeping LLM-judged stage transitions. Stage 3 adopts deterministic orchestration as infrastructure (design judgment) and claims nothing about it.
5. **Stage 3's multi-agent case can therefore rest only on what Unity provides** (design judgment): engine feedback, rendered frames, critics independent of the generator, parallel immutable candidates and disjoint ownership of scene state. The chain of tests is in [04](04_single_agent_failure_modes_and_ablations.md#5-the-why-multi-agent-argument-as-a-chain-of-tests).

### 5.3 The brief's example: why interactive refinement

The brief names interactive refinement as the element whose case must be built, and gives the example of checking "when they are in motion, whether the shadows still make sense or whether there are collisions". Each paper refines in a loop. The AI Scientist debugs buggy nodes and gates stages (AIS-2, AIS-3). Co-Scientist reviews by simulation and evolves without overwriting (COS-3, COS-5); its evolution gain is the only refinement effect any of the three measured (GPQA +4.5 points, CI [−2, 11], an interval that includes zero). Robin feeds round-1 insights into round 2 (ROB-5) and never ablates it. None of the three separates "the loop helps" from "seeing the right evidence helps" (design judgment).

Stage 3 splits the brief's question into three tests:

| Question | Contrast | Status |
|---|---|---|
| Is motion-time evidence needed? | C1: MA vs MA-static | Confirmatory (unless demoted by the KD1 burn-in rule) |
| Does refinement beyond choosing among three roots help? | H-I: MA vs MA-1shot | Secondary estimate |
| Do structured insights from earlier rounds help? | EXT-5: insights vs scores-only vs none | Extension only |

The brief's example is the reason for the first test. A planner can fix a light pose and spatial relations exactly and pass every t = 0 check, yet only an episode shows a sun parented to the walking avatar rotating every shadow after a turn, a cart parking on the route at t = 5 s, or a hand clipping a table at t ≈ 13.8 s. The loop that acts on that evidence is in [03](03_agent_architecture.md#13-the-interactive-refinement-loop-under-motion), the case for refinement in [04 §6.1](04_single_agent_failure_modes_and_ablations.md#61-interactive-refinement-and-execution-feedback), and the worked example in [04 §9](04_single_agent_failure_modes_and_ablations.md#9-worked-example-shadows-and-collisions-under-motion).

### 5.4 Fate summary of the 29 mechanisms

| Fate | Count | Mechanisms |
|---|---|---|
| CONF-C1 | 2 | AIS-2, COS-3 |
| CONF-C2 | 4 | AIS-4, AIS-6, COS-4, ROB-4 |
| BUNDLE | 3 | AIS-3, COS-2 (EXT-7 isolates it if run), COS-5 |
| SEC | 3 | AIS-1, ROB-1, ROB-2 |
| OFF | 5 | AIS-5, AIS-10, AIS-11, COS-6, COS-8 |
| EXT | 1 | ROB-5 |
| INFRA | 9 | AIS-7, AIS-8, AIS-9, COS-1, COS-7, COS-9, ROB-6, ROB-7, ROB-8 |
| NOT | 2 | AIS-12, ROB-3 (as an agent) |

What would confirm or refute the case for each borrowed element is tabulated in [04](04_single_agent_failure_modes_and_ablations.md#6-the-case-for-each-nature-paper-element).

---

## 6. Fate of each Stage 2 component

Stage 2 (closed on 15 Oct 2026; [00](00_stage2_reconciliation.md)) has a ladder of six successive conditions, A to F, each adding one mechanism, and a set of model roles all on the `deepseek-flash` alias (recorded as "V4 Flash" in Stage 2's model lock; serving DeepSeek-V4.1-Flash since 2026-09-10, the name the paper uses and the model every Stage 3 claim is scoped to, KD13) ([research note](research/notes/scenelab_stage2_map.md) §2–§3). Each component gets one Stage 3 fate.

| Stage 2 component | What it is in Stage 2 | Stage 3 fate | Where |
|---|---|---|---|
| Condition A | Sequential chain; compiler-error repair only | Cell **A** (compile errors plus names of failed gates); Track R only | H-G; §7 |
| Condition B | Adds measured execution feedback | Chain 1 of **B×3**, read as B(k = 1); Track R only | H-G, H-S |
| Condition C | Adds one vision trajectory, no branching | Not run; vision measured offline (O4, rung DL3) and in EXT-8 | [06](06_evaluation_protocol.md) |
| Condition D | Three planners, immutable tree, tournament, one vision trajectory; 11 of 12 runs accepted in Stage 2's D/F engineering check (four fixtures, no claim) | Becomes **MA**, with motion-time evidence, invalidation events and three planner strategies | Study 1 |
| Condition E | Adds targeted cited search | Not run in Study 1; search appears only in the stretch cell F | — |
| Condition F | Search, three vision trajectories, meta-review; 10 of 12 runs accepted in Stage 2's D/F engineering check (run without search; no claim) | Offline (O1 rung DL4, O8) and extension EXT-2; X3 was met on 14 Oct, so the "F (no search)" variant is not needed | [06](06_evaluation_protocol.md) |
| Goal compiler | Prompt → GoalSpec, per run | **Once per task**, reviewed (OP for Track G; defect-blind RB for Track R), frozen, shared by all cells | [03](03_agent_architecture.md) |
| Scene planner | One spec (A–C) or three (D–F) | Three strategy-specific planners in MA; one per chain in A and B×3; Track R starts from the seeded scene | [03](03_agent_architecture.md) |
| Implementation agent and C# extensions | Extension path exists but disabled | Deterministic builder only; extensions off (DEC-4) | — |
| Functional critic | Reads gate reports; cannot pass a failed gate | Own context in MA, evidence at each cell's level; its input bundle is pushed to S\*-struct | [03](03_agent_architecture.md) |
| Vision critic | One trajectory on nine frames | Own context in the MA family, plus violation-time probe frames | AIS-4 |
| Three vision trajectories and ensemble | Condition F only | Offline (O8, DL4) and EXT-2 | AIS-5 |
| Evolution role | Typed mutation proposals, allowlisted patches | Kept; adds an operator and declared events; obligations enforced at validation | [03](03_agent_architecture.md) |
| Debug-children policy | At most two debug descendants per root | Kept in every evolving cell (BUNDLE) | AIS-3 |
| Search agent | Cited documentation retrieval | Off in confirmatory cells; exemplar retrieval only in Study 3b; asset scouting only at operator time and in Study 3a | Study 3 |
| Pairwise ranker | Bounded tournament, reversed repeat | BTL ranker, gate-filtered, both orders, own context; MA family only | COS-4, ROB-4 |
| Meta-reviewer | Condition F only | Offline and EXT-2 | COS-6 |
| Final visual assessor V | Acceptance gate, frozen on 14 Oct 2026 against two AI agent raters (DEC-17, DEC-25) | Descriptive only, never part of DVC | — |
| Executor, verifier, scheduler, patcher, bundles (non-model) | Real Unity jobs; 14 hard gates recomputed from bytes; resumable benchmark ledger | Extended and shared by every cell: motion-time gates, obligations, campaign daemon, per-role write maps | [03](03_agent_architecture.md), [05](05_environments_assets_and_benchmarks.md) |
| `pipe_v1` family | Stage 2's only benchmark: a straight 20 m procedural pipe with a kinematic waypoint robot | Not a Study 1 family; used only for the 12-run DEC-9-clean re-run on the Stage 2 build tag (before W0, else W5) and, outside Stage 3's scope, Stage 2's held-out A–F pilot (DEC-24; [00 §4](00_stage2_reconciliation.md#4-the-stage-2-carry-over-calendar)); the planned regression under the v2 builder was dropped | [05](05_environments_assets_and_benchmarks.md#44-regression-family-pipe_v1) |
| Numeric Q and stop rule | Weighted vision-rubric and lighting score; stop at round cap 3, candidate cap 12, or two rounds improving by < 0.02 | Replaced by Q_det (lexicographic: visible hard gates and obligations passed, then mean normalised soft-metric margin) and the Stage 3 stop rule (8 in-loop executions, any cap, or a round with no Q_det gain once a visible-valid candidate exists) | [03](03_agent_architecture.md#92-stop-rule-and-visible-gates) |
| SceneSpec/GoalSpec v1, `ConditionConfig` | Typed contracts for the pipe family; independent boolean feature flags per condition | Extended to v2 (per-object relations, write maps, obligations, protected ids); `ConditionConfig` extended to the Stage 3 cells | [03](03_agent_architecture.md#15-what-changes-from-the-stage-2-contracts) |
| A/B campaign result (0/6 vs 6/6) | Run with DEC-9 target constants in the evolution prompt, on the retired Windows worker (its raw evidence was lost with DEC-14) | Cited only after a 12-run DEC-9-clean re-run on the Stage 2 build tag and the Linux runtime lock (S3-B41; before W0, else W5) | [01](01_research_framing.md) |

---

## 7. UniGen as the sequential baseline

UniGen ("90% Faster, 100% Code-Free: MLLM-Driven Zero-Code 3D Game Development", arXiv 2509.26161, 2025) is the closest prior *sequential* multi-role Unity pipeline and the inspiration for Stage 2's condition A. LLMR (§8) is the closest functional-by-role Unity team, but it compiles model-written C# at runtime, which DEC-4 excludes, and the brief names UniGen as the baseline. Source: [research note](research/notes/unigen_baseline.md) §1–§5.

### 7.1 What UniGen is and how it was evaluated

- **Four sequential, stateless roles**: Planning (a JSON blueprint of GameObjects), Generation (one C# script per call), Automation (editor scripts that instantiate objects and bind fields through a reflection helper that silently skips missing fields) and Debugging. Every call is a fresh single-message GPT-4.1 request at temperature 0, with no tools or images.
- **No programmatic Unity loop.** The code never launches Unity or reads its output. A human pastes compile errors into the Debugging role and describes runtime misbehaviour; the compiler is the only automatic critic, and its output reaches the model through that human.
- **Evaluation.** 47/50 scored interactions (the research note's sum of 15/15, 15/16 and 17/19; the paper reports "over 90%") on three games rebuilt from published tutorials (two from Unity, one third-party); about 140 minutes for one undergraduate against at most 12 with UniGen. No ablation, no single-agent baseline, one run per game, no cost accounting, no check of placement, physics, lighting or motion; game-specific rules sit inside the prompts.

### 7.2 What cell A reproduces, and how the single-agent controls differ

Cell A reproduces UniGen's **information flow** (a sequential chain whose only feedback is compile errors and the names of failures a human would report) under SceneLab's executor and gates. It never reproduces UniGen's numbers, model or output surface. Cell A is the "A1" variant of the UniGen note ([research note](research/notes/unigen_baseline.md) §5.2): compile and import errors plus failed gate names, no values. The stricter compiler-only "A0" is not run.

| Aspect | UniGen (published) | A | B×3 | S\* | S\*-struct | MA |
|---|---|---|---|---|---|---|
| Contexts | Four stateless roles in sequence | Sequential chain | Three independent chains | One free context | One context, MA's workflow imposed | Separate scoped contexts per role |
| Feedback seen | Compile errors and runtime descriptions relayed by a human | Compile and import errors; names of failed gates | Full gate values and telemetry; no vision | Full evidence, pulled through nine tools | Full evidence; critic bundle and probe frames pushed after each execution | Full evidence at each role's scope |
| Who observes failures | The human | Deterministic verifier | Deterministic verifier | Deterministic verifier | Deterministic verifier | Deterministic verifier |
| Branching and selection | None | None; last visible-valid candidate | Best of three chains | Free lineage; own final choice | Three roots, ≤ 3 children per round; own choice | Three roots, ≤ 3 children per round; BTL ranker |
| Output surface | C# scripts and editor scripts | Typed SceneSpec patches to an owned builder | Same | Same | Same | Same |
| Model | GPT-4.1 | DeepSeek-V4.1-Flash | Same | Same | Same | Same |
| Tracks | Three tutorial games | Track R only | Track R only | Track R; Track G at S-plus, S-full and S-mid | Track G and R | Track G and R |
| Contrast it enters | — | H-G (vs B(k = 1)) | H-S (vs MA); chain 1 read alone as B(k = 1) enters H-G | H-SA, H-W | **C2**; H-W | C1, C2, H-T, H-SA, H-I, H-S |

**Faithfulness caveats, stated in the paper.** A is UniGen-like in information flow, not a reproduction. Its debugging is automatic, which makes it a *stronger* baseline than UniGen as published (the fair direction). It emits typed spec patches rather than C# (DEC-4 applies to every cell). A "sees nothing extra" regression test guards it, because Stage 2 once ignored the feedback flag so that A behaved like B ([research note](research/notes/scenelab_stage2_map.md) §3).

**How S\* differs.** A asks whether a UniGen-like information flow can repair a dynamic defect (expected mostly not; H-G). S\* asks whether *one capable agent* with all of MA's tools and evidence suffices: the matched single-agent control that Tran & Kiela (2026) and Kim et al. (2025) imply every multi-agent claim needs. Stage 3 matches executions, Unity worker-seconds and wall clock, reports tokens, and reads a reasoning-token-matched sensitivity from the ledgers (O6). S\* differs from MA in both context separation and workflow, so the confirmatory comparator is S\*-struct, which differs only in context separation and information scoping (MA's critics also run two at a time, which affects wall clock only; KD3; roles in [03](03_agent_architecture.md#6-role-catalogue)).

---

## 8. Prior scene-generation work: comparison and new vs cited

Source: [research note](research/notes/prior_work_scene_generation.md) §2–§4 and [research note](research/notes/gap_org_structures.md) §1–§2. Years follow the arXiv identifier, as in [09](09_references.md). The paper's related-work wording is sketched in [08](08_paper_plan.md#10-related-work-positioning-paragraph-sketch).

### 8.1 Comparison table

Y = yes, P = partial, N = no or not reported, ? = unknown from the abstracts read (to verify), n/a = not applicable. "Static physics" = collision, out-of-bounds or stability checks. "Over time" = checks of behaviour during motion; for RoboGen and Eureka this is the success of a trained policy, not the validity of the scene. "Single-agent baseline" = an explicit single-call or single-agent comparison at any budget. "Budget-matched" = that comparison matched on spend (executions, worker time or wall time).

| System | Engine | Roles | Exec. feedback | Vision | Branch / select | Retrieval | Static physics | Over time | Ablation | Single-agent baseline | Budget-matched |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ProcTHOR (2022) | AI2-THOR (Unity) | N (procedural) | N | N | N | N | Y (rules) | N | N | n/a | n/a |
| LayoutGPT (2023) | Rendered layouts | N (one LLM) | N | N | N | P (exemplars) | P (measured) | N | Y | n/a (one LLM) | n/a |
| Holodeck (2023) | AI2-THOR (Unity) | N (LLM pipeline) | N | N | N | Y | Y (solver) | N | Y (layout solver) | N | N |
| I-Design (2024) | Blender | Y (five agents) | P (schema loop) | N | N | Y | Y (corrector) | N | N | N | N |
| PhyScene (2024) | Diffusion | N | N | N | N | N | Y (incl. reachability) | N | Y | n/a | n/a |
| LayoutVLM (2024) | Renders | N (VLM + optimiser) | N | Y | N | N | Y | N | Y | Y (LLM without image) | N |
| Scenethesis (2025; ICLR 2026) | Renders | P | N | Y (judge → re-plan) | N | Y | Y (signed-distance) | P (post-simulation instability, evaluation only) | P (physics only) | N | N |
| SceneWeaver (2025) | Blender; Isaac Sim settle | P (planner + tools) | Y | Y | N | Y | Y | P (settle shift) | Y | N | N |
| SceneCraft (2024) | Blender | P | Y | Y (inner loop) | N | Y + skill library | P (own scores) | N | Y | P (BlenderGPT, modified) | N |
| LLMR (2023) | **Unity** (runtime C#) | Y (five modules) | Y (Inspector) | N | N | Y | N | N | Y | Y (GPT-4 zero/few-shot) | N |
| SceneGenAgent (2024) | Tecnomatix (C#) | P | Y | N | N | Y (API docs) | Y | N | Y (w/o agent, w/o verification) | Y (without agent) | N |
| UniGen (2025) | **Unity** (editor scripts) | Y (four, sequential) | P (via a human) | N | N | N | N | N | N | N | N |
| Unity compiler census (2026) | **Unity** | N (single pass) | N | N | N | N | N | N | Y | It is the baseline | n/a |
| Cutscene Agent (2026) | Unreal (Model Context Protocol server) | Y (director + subagents) | Y | Y | N | N | P (validation subagent) | **Y (collision scrub along the timeline; timing-sync scan of the final sequence)** | N | N | N |
| RoboGen (2023) | PyBullet | N | Y (training) | P | N | Y | P (push-apart) | Y (skill success) | Y | N | N |
| Eureka (2023) | Isaac Gym | N | Y | N | Y (best of 16) | N | n/a | Y (task success) | Y | Y (single-shot) | N |
| HDSL; Agentic Designer (2026) | Blender-class | P–Y | P | P–Y | N | Y | Y (repair) | N | Y | P (Agentic Designer "Generator Only"; HDSL full rewrite) | N |
| SAGE (2026) | Isaac Sim | N (one agent + tools) | Y | Y (visual critic) | N | ? | Y (in-loop settle critic) | P (settle, 120 steps) | Y (critics) | N | N |
| SceneSmith (2026) | Drake | Y (designer, critic, orchestrator) | Y | Y | N | Y | Y (tools; settle) | P (settle; robot policy after generation) | Y (NoCritic) | P (NoCritic; not matched) | N |
| ChatScene (2024) | CARLA (Scenic) | N | Y (to parameter sampling) | N | Y (adversarial selection) | Y (Scenic snippets) | n/a | Y (ego collisions; criticality, not scene validity) | ? | n/a | n/a |
| SceneLab Stage 2 (as closed, 15 Oct 2026) | Unity 6 (Universal Render Pipeline, URP), real editor | Y | Y (compiler, named tests, telemetry) | Y (nine frames; V agent-calibrated) | Y (bounded tournament) | Y (cited documentation search; retrieved inside one real run, relevance poor) | Y (hard gates recomputed from bytes) | P (waypoint arrival, contact counts) | P (A/B and D/F engineering checks; held-out A–F pilot opted in, not run) | P (condition A chain) | Planned (equal caps) |
| **SceneLab Stage 3 (planned)** | **Unity 6.3** (URP), batch test runs | Y | Y (byte-recomputed gates) | Y | Y (tree + BTL) | Study 3 only | Y | **Y (30 s episode, obligations, three replays)** | Y (cells, offline, extensions) | **Y (S\*-struct, S\*)** | **Y (executions, worker-seconds, wall clock; tokens reported)** |

Readings: of the systems that generate Unity content or code directly (LLMR, UniGen, the compiler census), none checks physics or motion; the AI2-THOR-based layout generators (ProcTHOR, Holodeck) check static layout rules only. Among prior scene-construction systems, Cutscene Agent scrubs the timeline for collisions inside its loop; SceneWeaver and Scenethesis measure settling after a physics simulation as an evaluation metric; and SAGE, PhyScensis and SceneSmith run a settle check inside the generation loop, which MA-static's settle pre-roll matches. None of them judges a scene by what happens once robots or objects move. RoboGen and Eureka measure the skill or task success of a trained policy over time, not the validity of the scene itself, and no surveyed system checks motion and lighting together ([research note](research/notes/prior_work_scene_generation.md) §3). The strongest ablation precedents (LLMR, SceneWeaver, LayoutVLM, SceneGenAgent, SAGE's critic ablation, SceneSmith's NoCritic arm; Voyager 2023 for feedback types) are not budget-matched, and the budget-matched single- vs multi-agent studies (Kim et al. 2025; Tran & Kiela 2026) did not test embodied, multimodal or real-feedback settings.

### 8.2 Cited, not claimed

| Topic | Prior work to cite | What Stage 3 does with it |
|---|---|---|
| Sequential multi-role Unity pipeline | UniGen (2025) | Cell A reproduces its information flow (§7) |
| Static layout verification | Holodeck, LayoutGPT, I-Design, LayoutVLM, Scenethesis; PhyScene's reachability guidance; settle-in-the-loop checks: SAGE, PhyScensis, SceneSmith (2026) | MA-static is framed as **prior-practice verification**, so C1 tests the step beyond it |
| Temporal and physical verification in engine loops | Cutscene Agent (collision scrub along the timeline with repair, timing-sync scan; no ablations); SceneWeaver (in-loop physics-based collision and boundary resolution in Infinigen/Blender; Isaac Sim settle test as an evaluation metric); LLMR (Inspector module running compile and runtime rule checks in Unity; no physics or motion checks; ablated) | Stage 3 does **not** claim to be first to verify over time |
| Simulation-feedback loops | RoboGen (push-apart collisions); Eureka (best-of-16 evolution with reflection) | Typed, time-stamped validity report as feedback, matched against S\*-struct |
| VLM refinement, motifs, functional Unity agents | SceneCraft, SceneWeaver, Cutscene Agent; SceneMotifCoder (2024), HSM (2025); LLMR | Motifs are owned builder expansions judged on dynamic validity |
| Agent and verification ladders | SceneGenAgent (first-attempt success 81.0 full, 73.5 without agent, 77.0 without verification; not matched) | Equal caps; S\*-struct, S\*, B×3, MA-1shot |
| Per-object generate–evaluate–refine | Agentic Designer (violation rate 16.85% vs 20.00%, latency 2.2–2.4×) | Hi and Hi-obj vs Fn and Hy in Study 2 |
| Subtree rewrite and merge | HDSL (4.1k vs 21.4k tokens; valid output 100% vs 50%) | Typed per-role pointer prefixes over one spec |
| Organisation science | Kim et al. (260 configurations; −39% to −70% on the sequential PlanCraft; 45% single-agent ceiling); Tran & Kiela; MAST (Multi-Agent System failure Taxonomy; Cemri et al. 2025); MineCollab (2025), S-Agents (2024), CraftUtopia (2026) | Priors and moderators (H-K, H-C); Study 2 design ([04](04_single_agent_failure_modes_and_ablations.md#7-hierarchical-vs-functional-vs-hybrid-construction-study-2)) |
| Temporal driving-scenario generation (e.g. ChatScene, LCTGen) | ChatScene (CVPR 2024: simulated collisions narrow scenario parameters; one agent); LCTGen (CoRL 2023: collision rate as an evaluation metric) | Cited; criticality for a driving policy is not scene validity. The novelty sentence keeps only the evidence ladder and the control (RK15 fired literally; [related_work_check](related_work_check.md)) |

### 8.3 New in Stage 3 (each contingent on its result)

1. **The measured evidence ladder** for LLM-built robot scenes: plan-time (MA-static) vs verdict-level (MA-verdict) vs time-resolved (MA) evidence, each seeded defect labelled by whether a spec or kinematic lint could catch it, against a frozen lint suite and kinematic simulator (O7).
2. **The context-separation control**: a preregistered MA vs S\*-struct comparison matched on executions, Unity worker-seconds and wall clock (tokens reported, not matched), with a free single agent, retries, a one-shot arm, all-run denominators and held-out replays. No surveyed scene-generation ablation is matched this way.
3. **A construction-organisation study grounded in Unity's state ownership** (descriptive): by function, by object group, by object, and the ownership hybrid with and without notifications, at 5 and 30 objects.
4. **A licence-clean benchmark kit**: two families with both robots, seeded dynamic defects with clean controls and lintability labels, scenario obligations and per-role write maps, packaged in offline-verifiable bundles. The bundles, byte-recomputed gates and tournament are inherited from Stage 2; the families, robots, defects, obligations and write maps are new in Stage 3.
5. **Robin's grounding ablation transferred to asset licence claims** (Study 3a, supplement).

The novelty sentence is pre-written for both outcomes of the shadow-metric validation ([08](08_paper_plan.md#3-draft-abstract-and-novelty-sentence)). Banned wordings include "first to verify over time" and "compute-matched".

---

## 9. Decisions and open items

**Decisions recorded in this file**

| Decision | Choice | Basis |
|---|---|---|
| Mechanism fates | One fate per mechanism; 29 mechanisms as in §5.4 | Design judgment; [design history](research/design_history/spine_v2.md) |
| What "multi-agent" means in the confirmatory test | Separate scoped contexts; everything else shared with S\*-struct (KD3) | §1.4: the gap all three papers leave |
| Ranking | Gate-filtered pairwise comparison in both orders, BTL aggregation; no debate; Elo not used | COS-4, ROB-4; debate ≈ voting |
| Analysis and orchestration | Owned metric library; deterministic scheduler; operator at admission; typed deviations | ROB-3, COS-1, ROB-6, ROB-8; DEC-4 |
| Asset retrieval | Open sources only; Store search strings for humans; Study 3a measures grounding | ROB-1, ROB-2; Asset Store terms |
| UniGen | Cell A reproduces its information flow on Track R only; never its numbers | §7 |

**Open items**

1. **W1 related-work check** (owner OP; closes at gate G1a, Fri 6 Nov 2026, before Prereg-1): temporal driving-scenario generation (ChatScene, LCTGen; to verify), Cutscene Agent's validation details, SceneWeaver and Scenethesis loops. It decides which pre-written novelty sentence is used.
2. **UniGen authorship** (resolved 2026-10-15): the arXiv listing gives Runxin Yang, Yuxuan Wan, Shuqing Li and Michael R. Lyu, matching the baseline note; the survey note's "Wan et al." is superseded ([09](09_references.md#2-unigen-and-direct-baselines)).
3. **The AI Scientist's supplementary information** (Fig. 3c node counts) was not read (owner OP, before Prereg-1, Fri 11 Dec 2026); until then Fig. 3c is cited qualitatively only. The same check confirms the confidence level of Co-Scientist's evolution interval [−2, 11] in its Supplementary Note 3.
4. **Undisclosed details** (owner OP; Stage 3's own values frozen in Prereg-1): Co-Scientist's Supervisor weighting and Elo K-factor; Robin's handling of ties in BTL. Stage 3 specifies its own ([03](03_agent_architecture.md#9-run-scheduler-code-and-budget-accounting)).
5. **Debate-vs-voting evidence** rests partly on a secondary summary (Choi et al. 2025); confirm before the paper cites it (owner OP, before the related-work section is drafted; [08](08_paper_plan.md#11-writing-schedule-and-ownership)).
