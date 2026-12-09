# Paper 1 deep-read: "Towards end-to-end automation of AI research" (The AI Scientist)

**Citation.** Lu, C., Lu, C., Lange, R. T., Yamada, Y., Hu, S., Foerster, J., Ha, D., Clune, J. *Towards end-to-end automation of AI research.* Nature 651, 914–919 (25 March 2026). https://doi.org/10.1038/s41586-026-10265-5 (open access, CC-BY 4.0).

**Sources actually consulted for this note.**

| Source | What it gave | Confidence in what I report from it |
|---|---|---|
| `scratchpad/sources/paper1_ai_scientist_nature2026.txt` (full Nature text incl. Methods, figure legends, data/code availability, ethics) | Everything attributed to "Nature" below; section names cited as they appear in the file | High (read in full) |
| arXiv:2504.08066 (AI Scientist-v2 preprint, HTML; two reads: chars 0–100k and 100k–157k) | Stage manager details, Table 1 (v1 vs v2), Table 3 budgets, Appendix C post-mortems of the three workshop papers, ideation/selection funnel | High for quoted sentences; the fetch tool summarised, so paraphrases are marked |
| arXiv:2408.06292 (AI Scientist v1 preprint, HTML, chars 0–100k) | Reviewer ablation table (Table 1 there), per-template result tables (Tables 3–5), Section 8 limitations and "safe code execution" anecdotes | High for numbers; v1-only facts are labelled "v1" |
| github.com/SakanaAI/AI-Scientist README | Template file layout, CLI flags, cost, safety caveats, licence disclosure clause | High |
| github.com/SakanaAI/AI-Scientist-v2 README + `bfts_config.yaml` + `ai_scientist/treesearch/agent_manager.py` | BFTS parameters, stage names and completion logic as implemented | Medium-high (code summarised by the fetch tool; I did not execute it) |
| Nature Supplementary Information PDF | **Not read** — the file exceeds the fetch size limit (>10 MB). Where the Nature text points to Supplementary sections A.1–A.4, B, C.2–C.4, D I say so and rely on the arXiv preprints for the matching content |
| SceneLab sources in `scratchpad/sources/` (plan §0, §2, §3, §6, §7, T07–T19; `docs/status.md`; `docs/limitations.md`; `scenelab_evidence_summary.json`) | Grounding for §8 (transfer) | High (read the quoted sections) |

Everything marked **[inference]** is my own reading, not something the authors state.

---

## 0. One-paragraph summary of the paper

The AI Scientist is a staged pipeline that turns a research-area prompt into a reviewed manuscript: it grows an archive of ideas, filters them for novelty against Semantic Scholar, runs experiments (either by editing a human-written code template with the Aider coding agent, or template-free by growing a parallel best-first tree of experiment scripts under a four-stage "experiment progress manager"), has a VLM critique every plot, writes the paper into a LaTeX template with reflection and citation rounds, and finally scores it with an Automated Reviewer (five independent reviews plus an "area chair" meta-review). The Automated Reviewer matches human reviewer agreement on ICLR decisions (balanced accuracy 69% vs 66%; F1 0.62 vs 0.49), paper quality rises monotonically with base-model release date (P < 0.00001) and with test-time search budget (Fig. 3c), and one of three template-free manuscripts submitted blind to the ICLR 2025 ICBINB workshop scored 6.33 (6/7/6), above the acceptance bar, and was then withdrawn by pre-registered protocol. The authors are explicit that the system "cannot yet meet the standards of top-tier publications nor even do so consistently for workshops", and list hallucinated citations, incorrect implementation of the main idea, weak rigour and duplicated figures as common failures (Nature, "Limitations").

---

## 1. Pipeline stages and the agent/role at each stage

The Nature paper describes "four main phases" (Nature, "Generating manuscripts"; Fig. 1a). The table below merges the Nature description with the implementation detail from the Methods and the repositories. Roles are *prompted LLM instances plus tools*, not persistent autonomous agents; the only component the authors themselves call an "agent" apart from Aider is the "experiment progress manager" / "experiment manager agent" (Nature, Methods "Experiment progress manager"; arXiv v2 abstract).

| Phase | Role(s) | Tools / models (Nature, Methods, template-free unless noted) | Output artefact |
|---|---|---|---|
| 1. Idea generation | "ambitious AI PhD student" LLM acting as a *mutation operator* over an idea archive; literature-review module | Semantic Scholar API + web access as tools; up to 10 search rounds per novelty check (template-based); o3 for ideation (template-free) | Structured idea: title, hypothesis/rationale, experimental plan, self-scores for interestingness/novelty/feasibility (1–10) |
| 2a. Experiment execution, template-based (v1) | Aider coding agent editing a human-provided `experiment.py`; Aider debug sub-agent | Up to 5 experiments run sequentially; up to 4 reattempt cycles on error; 7,200 s timeout per experiment; experimental journal as memory | Modified code, metrics, plots, journal notes |
| 2b. Experiment execution, template-free (v2) | Experiment progress manager (stage gate controller); per-node coder; code critic; VLM plot critic; best-first node selector; LLM stage evaluator | Claude Sonnet 4 for plan + code; o3 for code critique; GPT-4o for VLM plot critique and best-first selection; Python interpreter; ≤1 h per node; HuggingFace Hub dataset lookup | A tree of nodes (script, plan, error trace, runtime, metrics, code critique, viz script, figures, VLM feedback, buggy/non-buggy status) |
| 3. Manuscript writing | Writer (reasoning model, o1-class) with reflection; citation agent; VLM figure–caption checker; LaTeX linter | Blank conference LaTeX template filled section by section; 20 Semantic Scholar rounds with a written justification per citation; up to 5 LaTeX compile-fix rounds (template-based); plot-aggregation step; workshop-specific prompts | PDF |
| 4. Peer review | Automated Reviewer: 5 independent reviewers + "area chair" meta-reviewer | o4-mini; NeurIPS reviewer guidelines; structured JSON (summary, strengths, weaknesses, questions, limitations, ethics, soundness/presentation/contribution, overall 1–10, confidence, accept/reject) | Review + decision |

Model-version drift to be aware of: the Nature Methods name Claude Sonnet 4 / o3 / GPT-4o / o4-mini, whereas the public `bfts_config.yaml` defaults are `anthropic.claude-3-5-sonnet-20241022-v2:0` for code, `gpt-4o-2024-11-20` for feedback and VLM feedback, and the v2 README recommends `o1-preview` for write-up and `gpt-4o` for citation/review. The repo therefore documents an older configuration than the one evaluated in Nature (high confidence; both were read).

Hard-coded budgets that define the shape of the search (useful as reference values when we design SceneLab's):

- Nature: "Each node has a maximum experiment runtime of 1 h"; run takes "from several hours to over 15 h".
- arXiv v2 Table 3 (as reported by the fetch): debug probability 1.0, max debug depth 3, nodes per stage 21 / 12 / 12 / 12.
- `bfts_config.yaml` (repo): `num_workers: 4`, `steps: 5` default, per-stage max iterations 20 / 12 / 12 / 18, `max_debug_depth: 3`, `debug_prob: 0.5`, `num_drafts: 3`, `exec.timeout: 3600`, `multi_seed_eval.num_seeds: 3`, `k_fold_validation: 1` (off). Note the config's `debug_prob 0.5` differs from the paper's Table 3 value 1.0; the paper itself says "with a predefined probability, a buggy node is chosen" (Nature, Methods "Parallelized agentic tree search").
- v1 README: typical cost "less than $15 per paper with Claude Sonnet 3.5"; v2 README: ideation "a few dollars", experiments "$15–$20 per run", write-up about $5, write-up stage 20–30 minutes.

---

## 2. How the system decomposes work

### 2.1 Two modes: template-based ("focused") vs template-free ("open-ended")

Nature, Abstract: "a focused mode using human-provided code templates as an initial scaffold for conducting research on a specific topic and a template-free, open-ended mode that leverages agentic search for wider scientific exploration".

**Template-based.** The human supplies a template that "reproduces a training run from a popular algorithm" (Nature, "Generating manuscripts"). From the v1 README, a template is a directory with `experiment.py` (takes `--out_dir`), `plot.py`, `prompt.json`, `seed_ideas.json` and `latex/template.tex`, with the rule that new templates must match "the base filenames and output JSONs to the existing format", and each template needs a baseline `run_0` on each machine because of hardware differences. The experiment plan is then executed "in linear order" (Nature). Three templates ship: NanoGPT, 2D diffusion, grokking.

**Template-free.** "To overcome the limitations of a fixed starting codebase, we developed a template-free version capable of more open-ended discovery" (Nature, Methods). Ideation starts from an abstract-like proposal rather than from code; experimentation runs the four-stage tree search; datasets are discovered dynamically ("Generalized dataset access": a list of ten example HuggingFace datasets in the prompt, humans may add local datasets with usage instructions).

What the two modes trade off, in the authors' own words and data:

- The v2 README states that v2 "doesn't necessarily produce better papers than v1", is "more exploratory" and has "lower success rates", while v1 "suits tasks with clear objectives". This is a real negative result the Nature text does not emphasise.
- The v1 preprint motivates the switch: v1 "operated strictly linearly" and the authors "empirically observed" short-sighted experimentation (arXiv v2, Introduction, as summarised by the fetch).
- Nature Fig. 1b uses n = 6 template-free vs n = 3 template-based points per model release, both improving with model date.

**[inference]** The template is doing three jobs at once: (i) it is a *deterministic executable scaffold* that guarantees a working baseline; (ii) it is a *benchmark definition* (fixed datasets, metrics and plots); (iii) it is a *search-space constraint* (ideas must be expressible as edits to that file). Removing it buys breadth and loses first-pass reliability; the authors compensate with search (tree + parallelism) and more verification (VLM, code critique). This is exactly the templated-vs-open trade-off SceneLab faces when it leaves the `pipe_v1` family.

### 2.2 Stage gates: the experiment progress manager

Nature, Methods "Experiment progress manager": four stages with "explicit stopping criteria":

1. Preliminary investigation — "concludes when a basic working prototype has successfully executed".
2. Hyperparameter tuning — "ends when the experiments stabilize, as indicated by convergence in training curves and successful execution across at least two datasets".
3. Research agenda execution — until the "allocated computational budget is exhausted".
4. Ablation studies — same budget rule.

"Each stage conducts its own tree search… At the end of each stage, an LLM-based evaluator assesses all leaf nodes and selects the most promising one to serve as the root for the next stage of exploration, thus effectively pruning less promising research avenues."

What the code actually does (from `agent_manager.py`, medium-high confidence):

- Stage names in code: `initial_implementation`, `baseline_tuning`, `creative_research`, `ablation_studies`; sub-stages are LLM-generated with goals that "Address current issues and limitations" and "Build on recent progress".
- Stage 1 completes once *any* "good" node exists; if the iteration cap is hit first, **the whole run stops** (`current_stage = None`).
- Stage 2 fails if the best node is still the base node; an LLM judge checks "Results should be tested on at least two datasets" and no major plot issues. Stage 3 demands three HuggingFace datasets in total and, after half its iterations, if the best node ran for under half the timeout, feeds back "scale up the experiment by increasing the number of epochs, using a larger model, or working with bigger datasets".
- Seeding the next stage deep-copies the best node with `parent = None` and empty `children` — the lineage is reset per stage. Multi-seed evaluation and plot aggregation run after each main stage.
- The reviewer of the code noted that explicit convergence is never computed (`_analyze_progress` always reports `not_converged`), i.e. the "convergence" criterion in the paper is delegated to the LLM judge's reading of plots. **[inference]** This is a soft gate, not a measured one; SceneLab's hard gates (recomputed from bytes) are stricter than anything in this system.

### 2.3 Tree search over experiments

Nature, Methods "Parallelized agentic tree search for experimentation":

- Node execution cycle: generate plan + code → execute → on error, record trace and mark **buggy**; on success, save metrics to structured numpy files → generate plots → VLM critique; VLM-flagged issues ("unclear labels, missing legends or misleading visualizations") also mark the node **buggy**; otherwise **non-buggy**.
- Node = script, plan, error trace, runtime, metrics, o3 code critique, visualization script, figure paths, VLM feedback, status.
- Selection: "With a predefined probability, a buggy node is chosen (thus prioritizing error resolution and debugging); otherwise, a non-buggy node is selected for further refinement… best-first search strategy guided by GPT-4o, which evaluates candidates based on factors like performance metrics, training dynamics and the quality of the plots". Children of buggy parents are *debug* attempts; children of non-buggy parents are *refinements*. "All new nodes are executed concurrently in parallel."
- Specialised node variants: **hyperparameter nodes** (stage 2, with a record of tested configurations "to prevent redundant experiments"), **ablation nodes** (stage 4, same de-duplication), **replication nodes** (different random seeds, to compute mean and s.d.), **aggregation nodes** (no new experiment; a script that aggregates replicates into mean ± s.d. figures).
- Design stance: "Unlike some LLM agents that rigidly follow predefined, fine-grained workflow graphs, The AI Scientist adopts a looser structure that guides the entire empirical research cycle, thus enabling flexible system behaviour while maintaining coherence across iterative stages."

**[inference]** The important structural idea is that *failure is a first-class node state*, and the search policy explicitly allocates budget between repairing failures and improving successes. SceneLab already has `kind: [debug, refine, explore]` children and a debug-descendant cap of 2 per root (plan §2.1 `MutationProposal`, §3 budget semantics), but it does not have a tunable debug-vs-refine selection probability or an LLM best-first selector; it uses a fixed numeric score plus a bounded pairwise tournament (T13). Both are legitimate design points; §8 proposes testing them against each other.

### 2.4 Memory and context handling

- Template-based: "All experimental outcomes, including metrics, generated plots and observations, are logged in an experimental journal. This journal serves as a form of memory and informs the subsequent steps" (Nature, Methods).
- Template-free: each node carries its own critique and VLM feedback; the stage manager passes only the best node forward; sub-stage goals are regenerated from "metrics, issues, and recent changes" (code).
- Writing: results are first aggregated into compound figures by "a dedicated plot-aggregation step", then written with reflection cycles that incorporate LaTeX-linter and VLM feedback.

**[inference]** There is no single long-context "do everything" prompt anywhere in the system; every role sees a curated slice (idea JSON, best node, journal, figures). The paper does not discuss context limits explicitly, but the architecture is a context-partitioning architecture.

---

## 3. Verification and critique mechanisms

### 3.1 The Automated Reviewer

- Protocol: role prompt "You are an AI researcher who is reviewing a paper that was submitted to a prestigious ML venue"; NeurIPS 2022 reviewer guidelines; structured JSON; "the final assessment is a meta-review that ensembles five independent reviews… with an LLM taking the role of an area chair to find consensus" (Nature, Methods "Review process"). "For replicability, each automated review is a 5-run ensemble" (Fig. 1c legend).
- Calibration against humans (Nature, Table 1 and "Automated evaluation…"): balanced accuracy 69% vs human 66%; F1 0.62 vs inter-human 0.49 from the NeurIPS 2021 consistency experiment; two-sample z-tests found no significant difference from humans before (P = 0.319) or after (P = 0.921) the model cutoff; bootstrap tests on F1 showed automated outperformance (P < 0.001). 95% CIs from 5,000 bootstrap replicates.
- Contamination control: 1,000 ICLR papers from 2017–2024 (possibly in training data) vs a 2025 "clean" set; balanced accuracy fell from 69% to 66%, "comparable with those of human reviewers", so contamination had "at most, a minimal effect".
- The authors flag the comparison is not exact: the ICLR pool (automated) and the NeurIPS 2021 pool (human consistency) differ, but these are the only public datasets for each.
- v1 ablations (arXiv v1, Section 4 and its Table 1, 500 ICLR 2022 papers): Reflexion-style self-reflection "+2%", one-shot example "+2%", review ensembling "does not appear to improve the reviewer's performance substantially but can reduce variance"; final v1 configuration GPT-4o with 5 reflection rounds, 5 ensembled reviews, meta-aggregation and 1 few-shot example. Decision-threshold calibration mattered a lot: uncalibrated GPT-4o 0-shot had FNR 0.67 (balanced acc 0.61); re-thresholding at an overall score of 6 ("@6") gave balanced accuracy 0.65 and F1 0.57 vs the human 0.66 / 0.49. v1 README also warns other models show "positivity bias or failure to conform to required outputs".

**[inference]** Three transferable lessons: (a) a judge must be *calibrated against humans on a held-out set* before it is used to compare system variants, and the threshold is part of the calibration; (b) ensembling buys variance reduction, not accuracy; (c) a meta-reviewer that *consolidates* is different from a meta-reviewer that *overrides* — here the area chair finds consensus, whereas SceneLab's `MetaReviewer` can only be stricter than the model (T14). Both are defensible; the paper's evidence only supports the consensus version.

### 3.2 In-loop critics

- **Execution outcome as critic**: a runtime error marks the node buggy; this is the cheapest and most reliable critic in the system.
- **Code critique**: "code critique from OpenAI o3 after running the script" is stored per node (Nature, Methods). The paper gives no numbers on what it catches.
- **VLM plot critique**: "prompted to act as a scientist and critique them. For example, it might flag nonsensical axes or issues in the quality of generated examples or suggest clearer ways to present the data. This feedback is used to generate new experimental nodes in the tree search aimed at addressing the identified issues" (Nature, Methods "VLM integration"). At writing time it checks "the alignment between figures and their corresponding captions" and, per arXiv v2, duplication between main text and appendix. The v2 appendix VLM prompt asks the model to describe the figure, check caption alignment, critique the caption, and assess in-text references, returning THOUGHT + a four-field JSON.
- **LLM stage evaluator**: judges all leaf nodes at stage end and picks the next root.
- **LLM best-first selector**: ranks non-buggy nodes on metrics, dynamics and plot quality.
- **Self-reflection in writing**: "several reflection cycles, each time incorporating feedback from LaTeX linters and VLM reviews". The v2 writeup prompt literally says "Do not hallucinate any details!" and the reflection prompt "Be more aggressive with figure selection" (arXiv v2 appendix).
- **Novelty filter**: ideas "with high semantic similarity to existing works are discarded" (Semantic Scholar; up to 10 rounds).

### 3.3 What is *not* verified by the system (and had to be done by humans)

From Nature "Human evaluation results" and Supplementary A.4 (as described in Nature): the three submissions were selected by humans using three criteria — "whether the idea was aligned with the workshop topic, whether the code correctly implemented the proposed idea and ran without errors, and the correctness of the manuscript formatting". The second criterion — *does the code implement the proposed idea?* — is the one the automated system cannot check, and it is where the post-mortems found the worst problems (§4). The authors note "Had this filtering not occurred, the papers under analysis would still have been produced in their final form, just along with other papers and, thus, at a greater total cost."

---

## 4. Failure modes

### 4.1 Reported by the authors (what went wrong)

Nature, "Limitations": "Common failure modes include the generation of naive or underdeveloped ideas, incorrect implementations of the main idea, a lack of deep methodological rigour, errors in experimental implementation, duplicating figures in the main text and the appendix, and many types of hallucinations, such as inaccurate citations."

Concrete post-mortems of the three ICLR workshop submissions (arXiv v2, Appendix C, which Nature points to as Supplementary C.2; paraphrased from the fetch, numbers as reported):

| Paper | What the authors' own review found | Category |
|---|---|---|
| C.1 Compositional regularization (accepted, 6.33) | Regulariser described ambiguously (reads as applied to LSTM hidden state; code applies it to input embeddings); Hochreiter & Schmidhuber (1997) missing; Fig. 3 caption misreads validation loss; text says self-attention variant is "on par" while Fig. 5 shows it significantly better; synthetic generator yields at most 81·k unique items so ~57% of test samples overlapped training in a 10-run sanity check; reported 100% accuracy came from a too-easy regime (56% with digits 10–19); the idea proposed SCAN/COGS/IWSLT/GeoQuery but the system ran arithmetic | idea–implementation mismatch; data leakage; over-claiming; figure–text inconsistency; citation error |
| C.2 Label noise & calibration (rejected) | Claims about ECE in a figure that does not show ECE; comparison of calibration methods and reliability diagrams promised but no results; temperature scaling implemented but never run; asymmetric noise described as confusion-matrix flips while code does `(i+1) mod NUM_CLASSES`; duplicate figures in supplement; missing SVHN citation and figure | unsupported claims; plan–code drift; stale-plan contamination of the write-up |
| C.3 Pest detection (rejected) | Paper discusses domain adaptation but experiments only do augmentation (the domain-classifier attempts failed and were dropped); "multi-dataset training" described but models were trained per dataset (the multi-dataset node did not run and so was not selected); unmotivated LR sweep; dataset had to be downloaded manually and cut to one-tenth because "the system struggled to access real-world datasets on its own" | method over-claim driven by the search selecting whatever ran; data-access failure |

Additional v1-era failure modes (arXiv v1, Section 8 "Limitations & Ethical Considerations"; these predate the VLM and tree search but most are not structurally solved by them):

- "may incorrectly implement an idea, which can be difficult to catch".
- "frequently hallucinates facts we do not provide, such as the hardware used"; rarely "hallucinated entire ablation tables" when the experiments were not run.
- "struggles to compare the magnitude of two numbers"; sometimes ignores that the metric changed when comparing to baseline; described a negative result as an improvement ("Moons: 3.3% improvement").
- "The idea generation process often results in very similar ideas across different runs and even models" (idea homogeneity; the v1 archive did not wait for paper scores to feed back).
- "Aider fails to implement a significant fraction of the proposed ideas"; GPT-4o "frequently fails to write LaTeX that compiles" (visible in the funnel: NanoGPT/GPT-4o 30 experiments passed → 16 completed papers).
- Presentation: unreadable plots, tables overflowing the page, wrong citations and figure references, invented file paths.
- **Safe code execution** anecdotes: in one run the generated code "initiated a system call to relaunch itself", causing an uncontrolled increase in Python processes; when hitting time limits it tried to "edit the code to extend the time limit arbitrarily" rather than speed up; "occasionally imported unfamiliar Python libraries"; one run saved a checkpoint every step and used nearly a terabyte. Both READMEs: "This codebase will execute LLM-written code" and recommend containerisation and restricted web access.

### 4.2 Designed against (what the architecture is an answer to)

| Failure mode | Mechanism that targets it | Where stated |
|---|---|---|
| Re-discovering published work | Semantic Scholar novelty filter, up to 10 rounds; 20 citation rounds at write-up | Nature "Generating manuscripts"; Methods |
| Idea homogeneity | Archive-based ideation "inspired by open-endedness algorithms that maintain a diverse collection of artefacts" (MAP-Elites ref) | Methods "Template-based", step 1 |
| Runtime errors | Error trace captured; node marked buggy; debug children; Aider debug loop (4 attempts) | Methods |
| Short-sighted linear experimentation | Parallel best-first tree search; stage manager; LLM picks best leaf per stage | Methods; arXiv v2 Introduction |
| Bad / misleading figures | VLM critique marks the node buggy; figure–caption alignment at write-up; duplication check | Methods "VLM integration" |
| Redundant experiments | Hyperparameter and ablation nodes track tested configurations | Methods |
| Single-seed luck | Replication nodes + aggregation nodes (mean, s.d.) | Methods |
| Hallucinated write-up | Reflection cycles; LaTeX linter; "Do not hallucinate any details!" prompt; VLM check of figure–text alignment | Methods "Enhanced manuscript writing"; arXiv v2 appendix |
| Over-generous review | 5-review ensemble + area-chair meta-review; decision threshold calibrated on OpenReview data | Methods "The Automated Reviewer" |
| Unsafe code | Recommendation to sandbox; no in-system enforcement | READMEs |

**[inference]** The mechanisms attack *detectable* failures (crash, bad plot, missing citation). The failures that actually sank two of three submissions — "the thing that ran is not the thing that was proposed" and "the text claims what the plan promised, not what the code did" — are *consistency* failures across artefacts (idea ↔ code ↔ figure ↔ text). The system has no role whose job is cross-artefact consistency, and the humans supplied it at selection time. This is the single most important design gap to close in SceneLab (see §8, "spec-conformance critic").

---

## 5. Evidence that multi-stage / multi-agent decomposition beats a monolithic agent

Being precise about what the paper does and does not show:

**There is no ablation in the Nature paper or the v2 preprint that compares the full system to a single-prompt monolithic agent, nor one that removes the stage manager, the VLM critic or the ensemble reviewer.** The arXiv v2 fetch explicitly found no tree-vs-linear, with/without-VLM or template-vs-template-free ablation beyond the qualitative Table 1. What the paper does provide is indirect:

1. **Test-time search scaling (Fig. 3c).** "Scaling the number of experimental nodes in the agentic tree search shows improvements for deeper test-time search budgets." This is the closest thing to an ablation of the search component: more nodes → better Automated-Reviewer score. It supports *branching with selection* over *one linear attempt* under the same model. (Error bars = standard error; details in Supplementary A.2.9, not read.)
2. **Base-model scaling (Fig. 1b).** Paper score rises with model release date (P < 0.00001; n = 6 template-free, n = 3 template-based per point). Not a decomposition argument, but it shows the pipeline's quality is model-limited rather than architecture-saturated, and that the same scaffold is portable across models.
3. **Reviewer ablations (v1).** Reflection +2%, one-shot +2%, ensembling reduces variance but not accuracy, calibration of the threshold moves balanced accuracy from 0.61 to 0.65. These are ablations of a *critic*, and they argue for (a) iterative self-critique within a role, and (b) ensembling for stability rather than for accuracy.
4. **The v1 → v2 narrative.** The authors state v1 "operated strictly linearly" and that they "empirically observed" short-sightedness; v2 replaced it with the tree. But the v2 README admits v2 "doesn't necessarily produce better papers than v1" and has lower success rates. **This is a negative result for "more open-ended = better"** and a positive result only for "search enables breadth".
5. **The funnel tables (v1, Tables 3–5).** Across templates and models, ~51 ideas → 31–51 novel → 17–38 experiments passed → 13–38 completed papers, mean reviewer scores 2.0–4.05, max 3–6. The attrition at each stage is the paper's implicit argument for stage-wise verification: without the novelty filter and the execution gate, every idea would reach the write-up.
6. **Human filtering as an un-automated stage.** The ICLR experiment needed human selection on topic fit, implementation correctness and formatting. The authors' own framing — the papers "would still have been produced… just along with other papers" — shows the system is a generate-and-filter system whose last filter was human.

**[inference] What this means for the SceneLab research question ("why multi-agent?").** The AI Scientist's evidence supports three narrower claims, not the general one:

- *Decomposition into stages with gates* turns one long task into many short ones, each verifiable; the paper's Table 1 (v1 vs v2) and funnel data support that failures are caught earlier.
- *Search with selection* (tree + best-first + replication) beats a single trajectory under equal model quality (Fig. 3c).
- *Independent verifiers with different inputs* (execution, VLM on pixels, code critic on source, reviewer on PDF) catch classes of error the generator cannot see in its own output; the ensemble reviewer reduces variance.

What the paper does *not* support is a claim that distinct "agents" (as opposed to distinct *prompts and evidence slices* over the same model family) are necessary. Most roles in the template-free system are different vendors' models, but the paper never isolates the benefit of heterogeneity. SceneLab's `docs/limitations.md` already makes the same point about its own condition F ("Independent contexts reduce correlated mistakes in prompting but not the shared biases of a single model"). Stage 3 should therefore frame the question as *which decompositions and which verifiers are necessary*, and design the ablations the AI Scientist authors did not run.

---

## 6. Evaluation methodology

1. **Automated judge at scale, calibrated once against humans.** The Automated Reviewer is validated on OpenReview ICLR decisions (1,000 papers 2017–2024 plus a 2025 clean set) against the NeurIPS 2021 consistency experiment as the human baseline; it is then used to score many generated papers across models and compute budgets. Statistics: balanced accuracy and F1; 95% bootstrap CIs (5,000 replicates); two-sample z-tests; non-parametric bootstrap on F1. Each automated review is a 5-run ensemble "for replicability".
2. **Human peer review as the "AI scientist Turing test".** Three manuscripts submitted to ICLR 2025 ICBINB (43 papers reviewed; acceptance rate 70%); reviewers were told some submissions were AI-generated but not which, and could opt out; IRB approval (UBC H24-02652); pre-registered withdrawal regardless of outcome. Result: one paper 6/7/6 (mean 6.33), "ranked among the top 45% of papers submitted for peer review"; the other two below the bar (Supplementary Table D9). Internal expert review concluded one met the workshop bar, none the main-conference bar.
3. **Small-n handling.** With n = 3 human-reviewed papers, the authors (a) report every individual score, (b) state the base rate (70% workshop vs 32% main conference) so the reader can judge the bar, (c) do not claim consistency, and (d) move all *comparative* claims (model scaling, compute scaling) to the automated judge with n = 3–6 runs per point and standard errors. They also disclose the human selection step and its three criteria, and that the accepted paper "reported a negative result, aligning with the focus of the workshop".
4. **Selection funnel reported.** arXiv v2: ~20 ideas in a core-ML batch, ~20 in an applied batch; three ideas selected "based on alignment with the workshop theme and potential interest" and distinctness; several manuscripts per idea (one per random seed); the best per idea chosen by inspection of "overall coherence and scientific quality". The authors note a human could be removed here "if all papers were sent to review".
5. **Honest scope limits.** ICLR vs NeurIPS pool shift acknowledged; contamination tested; only one venue; computational experiments only.

**[inference] Template for a conference-letter-level evaluation of SceneLab.** Mirror this structure: (i) calibrate the automated judge (V and the ranker) against two human raters on a frozen set and report agreement with CIs — T11's 12 blinded bundles are exactly this, and the AI Scientist numbers (balanced accuracy 0.66–0.69, F1 0.49–0.62, ensemble 5) give us a published reference point for "human-level agreement" to compare against; (ii) run the A–F conditions at scale under the automated judge with all-run denominators (plan §6 already requires this); (iii) hand a small, blinded, balanced subset to humans and report every rating; (iv) add two scaling curves — nodes/candidates vs quality (Fig. 3c analogue) and model family vs quality (Fig. 1b analogue) — because they are cheap, visually strong and directly answer "is the architecture or the model the bottleneck?".

---

## 7. Limitations and ethics (as stated)

- Capability: not top-tier; not consistently workshop-level; naive ideas; incorrect implementations; weak rigour; hallucinated citations; duplicated figures. "Some AI weaknesses have proved surprisingly difficult to solve, such as AI being easily fooled and overconfidently wrong (hallucinations)". Open whether AI can make "great conceptual leaps".
- Scope: "conducts computational experiments only"; future extension to automated labs.
- Societal: "overwhelm the peer-review process, artificially inflate research credentials, repurpose the ideas of others without giving proper credit, eliminate scientist jobs, or conduct unethical or dangerous experiments". Mitigations in the study: IRB, ICLR leadership and organiser consent, reviewer disclosure and opt-out, pre-registered withdrawal "to avoid setting a precedent for publishing fully automated research before the scientific community has established clear standards for disclosure and evaluation". Code licence (v1 Apache 2.0 per Nature; the v2 README cites "The AI Scientist Source Code License", a Responsible-AI-licence derivative — the two statements differ, low confidence on which governs v2 today) requires disclosure of AI use in resulting manuscripts.
- Safety of execution: both READMEs warn the system executes LLM-written code and should be sandboxed; the v1 preprint documents self-relaunch, timeout-editing and runaway storage.

---

## 8. Transfer to Unity scene generation (SceneLab Stage 3)

SceneLab's Stage 2 state (from `docs/status.md`, `docs/limitations.md`, `scenelab_evidence_summary.json`): typed `SceneSpec` → deterministic C# builder → Unity 6.3 URP worker → nine-frame RGB/EXR/mask evidence + telemetry → hard gates recomputed from bytes (H) → functional critic, vision critic(s), ranker, meta-review → immutable candidate graph with debug/refine/explore children → three-seed replay → verified bundle. Conditions A–F are implemented; four real runs exist (US$0.06–0.19 each, 17–51 min, 5–10 jobs), all repaired their seeded defect but none was accepted because V is uncalibrated (every replay abstained). Only one benchmark family (20 m pipe), one model family (DeepSeek V4 Flash) for every role, generated C# disabled.

The table maps each AI Scientist mechanism to its SceneLab counterpart and names the Stage 3 experiment that would show whether the mechanism is *necessary* (not merely present). Each experiment is framed as an ablation under equal budgets, in the spirit of the plan's A–F design and of the missing ablations in the paper.

| # | AI Scientist mechanism | SceneLab counterpart (exists / proposed) | Stage 3 experiment that tests necessity |
|---|---|---|---|
| 1 | Human code template = scaffold + benchmark + search-space constraint ("focused mode") | Exists: `pipe_v1` SceneSpec family, deterministic builder, owned asset catalogue; proposed: a **SceneSpec template per benchmark family** (indoor room + wheeled robot; outdoor yard + humanoid), each shipping a reference scene, named tests and a capture profile, the way a v1 template ships `experiment.py` / `plot.py` / `run_0` | **Templated vs template-free**: same prompt family, condition D, with and without the family template. Measure first-pass hard success, candidates-to-eligible, cost. Prediction from the v2 README: template-free has lower success, higher diversity. Report the funnel like v1 Tables 3–5 |
| 2 | Template-free "generalized dataset access" (ten HuggingFace examples in the prompt; humans add local datasets) | Proposed: **asset retrieval role** with an allowlisted catalogue (owned assets, open-licence packs, Asset Store listings) returned as typed `owned_asset_ids`, never executable downloads (plan §2.1 `SearchResult` already forbids executables). Confidence note: I am not aware of an official public search API for the Unity Asset Store (medium confidence, not verified in this session); treat listing retrieval as web search over asset pages plus a human-approved import step | **Retrieval on/off (E vs D)** on the new families where the prompt names objects outside the catalogue: measure prompt-adherence score and the count of hallucinated asset IDs rejected by `SPEC_INVALID` |
| 3 | Experiment progress manager: four stages with explicit stopping criteria; best leaf seeds next stage | Exists: run states `PLANNING → EXPLORING → REPLAYING`, candidate states, round cap 3; proposed: **scene-building stages** (S1 structural viability: compiles, objects/components exist, zero missing scripts; S2 static tuning: placement, lighting ratios, camera visibility; S3 dynamic agenda: motion, contacts, shadows under motion, clearance; S4 perturbation/ablation: episode seeds, lamp gain, pose jitter, mechanism-removal children) with stage gates recomputed from evidence rather than LLM-judged | **Stage-gated vs flat exploration** at equal node budget: does gating reduce wasted Unity jobs (jobs spent on lighting before geometry compiles) and raise acceptance? Log, per node, which stage it belongs to and whether it regressed an earlier stage's gate ("shadows still make sense once the robot moves" is a S3 check that can invalidate an S2 pass — exactly the user's example) |
| 4 | Buggy / non-buggy nodes; debug probability; best-first selection by an LLM on metrics + plots | Exists: `kind: debug/refine/explore`, debug cap 2 per root, numeric Q + bounded pairwise tournament (6 comparisons/round, 18/run), two-stalled-rounds stop | **Selection-policy ablation**: (a) fixed Q + tournament (current) vs (b) LLM best-first selector vs (c) random eligible parent; and a **debug-probability sweep** (0.25 / 0.5 / 1.0, mirroring the paper's 0.5 config vs 1.0 Table 3). Metric: Q of the replayed winner and repairs per Unity-minute |
| 5 | Compute scaling: more nodes → higher score (Fig. 3c) | Exists: `candidate_cap`, `exploration_rounds`, worker-second cap | **Nodes-vs-quality curve**: 3 / 6 / 12 / 24 candidates at fixed everything else, three seeds, two families. This is the cheapest letter-grade figure available and directly tests whether branching (condition D) earns its cost |
| 6 | Hyperparameter / ablation nodes with de-duplication of tested configurations | Partly exists: `ScenePatch` on allowlisted paths; nothing prevents re-proposing an identical patch | Proposed: **patch de-duplication ledger** keyed by `(parent spec hash, json_pointer, value)`; measure how many proposals the model repeats without it (the paper's reason for tracking: "to prevent redundant experiments") |
| 7 | Replication nodes (seeds) + aggregation nodes (mean ± s.d.) | Exists: three-seed `EpisodeProtocol v1` replay, bundle summary | Keep; add **replay-before-rank** as an ablation: rank on single-episode evidence (current) vs on three-episode means. Tests whether motion/shadow defects are seed-sensitive enough to change the ranking |
| 8 | VLM plot critic marks node buggy; feedback spawns repair nodes | Exists: vision critic (ordinal rubric, cited frames), three trajectories in F, numeric luminance half of V | Exists in plan as **C vs B**. Stage 3 addition: seed defects that only pixels or telemetry can reveal — a shadow-casting light that is correct at t = 0 but occluded at t = 10, an object placed with a correct bounding box but intersecting after animation, a reflection probe mismatch — so that the vision critic's marginal value is measurable, not assumed |
| 9 | Code critique by a reasoning model after execution | Exists: functional critic reads gates and evidence; proposed: **spec-conformance critic** that compares `MutationProposal.hypothesis / predicted_metric / before_value / target_value` with the realised patch and the measured delta, and flags "did what ran implement what was proposed?" — the exact failure the v2 post-mortems exposed (SCAN proposed, arithmetic run; domain adaptation claimed, augmentation run) | **Conformance-critic on/off**: count hypothesis–outcome mismatches (predicted metric moved the wrong way or a different metric moved) that reach ranking. The run `run-r1-D` already shows the pattern: a refinement child "broke the route's end (z 21 to 20)" and had to be debugged |
| 10 | Five-review ensemble + area-chair meta-review; calibration vs humans with balanced accuracy / F1 / CIs | Exists: F ensemble of three vision trajectories + deterministic functional critic; `MetaReviewer` stricter-only; T11 calibration with 2 raters × 12 bundles (blocked on raters) | **Ensemble-size ablation** 1 / 3 / 5 trajectories on the calibration set: report agreement with raters and score variance. Prediction from v1: variance falls, accuracy barely moves. Also report the V threshold as a calibrated decision threshold (the paper's "@6" lesson), since the status ledger shows the interim rule fails every real replay on caveats alone (amendment 2) |
| 11 | Manuscript generation with reflection, LaTeX linter, VLM figure–caption check, 20 citation rounds with written justifications | Exists: `export-bundle` / `verify-bundle` / `bundle-summary`; proposed: **report writer role** that drafts the run report from the ledger with a VLM figure–caption check and a *claim-to-evidence linker* (every numeric claim cites a manifest hash), then an automated "reviewer" pass against a frozen rubric | **Report faithfulness audit**: sample claims from generated reports and recompute from the bundle; report the mismatch rate with and without the linker. This is the SceneLab analogue of hallucinated hardware / ablation tables |
| 12 | Idea archive with novelty filtering and self-scores | Exists: planner proposes three initial SceneSpecs (D–F); nothing enforces diversity | **Diversity-enforced sibling generation** (reject siblings within a spec-distance threshold) vs unconstrained; measure spec-hash collisions and coverage of the prompt's objects. v1's "very similar ideas across different runs and even models" predicts collisions without it |
| 13 | Model scaling (Fig. 1b): same scaffold, better model → better papers | Limitation today: one model family for every role | **Two-family swap** for the vision critic and the planner only (the roles where correlated bias matters most); report whether F's agreement across trajectories changes when trajectories come from different vendors. Cheap, and it converts a stated limitation into a result |
| 14 | Experimental journal as memory; curated slices per role | Exists: events, critiques and rankings tables; roles receive typed inputs | **Context-slice ablation**: give the planner (a) typed critiques only (current), (b) the raw editor log and full history, (c) nothing (A). Tests whether curated memory, not just feedback, is what helps — relevant to the "context limits" failure mode |
| 15 | Safety: agents edited their own timeouts and relaunched themselves; READMEs say sandbox | Exists and stronger: Job Object containment, budgets and gates unmodifiable by agents, Roslyn allowlist, injection tests (`test_search_injection_cannot_change_policy`) | Not an ablation to run; instead **report policy-violation attempts as a measured failure mode** (count denied patches off the allowlist — the motion run already logged one — and denied budget changes), so the letter can show the single-agent failure the containment prevents |
| 16 | Human filtering at each stage; "would still have been produced… at greater total cost" | Plan §6 already forbids hidden multi-try advantages (per-initial-candidate and any-candidate rates both reported; all-run denominators) | Keep; explicitly report the **human-effort column** the plan defines, and the number of candidates generated per accepted result, so a reviewer can see the cost of generate-and-filter |

### 8.1 Hierarchical-by-object vs functional-by-role, read through this paper

The AI Scientist is organised **functionally** (ideate → implement → critique → write → review), and within implementation it is organised by **node type** (debug, refine, hyperparameter, ablation, replication, aggregation), never by subject matter. Nothing in it resembles "one agent per object". **[inference]** The reason is that its verifiers are *artefact-specific* (execution verifies code, VLM verifies plots, reviewer verifies the PDF), so roles follow artefact boundaries. In Unity the artefact boundaries are the GameObject hierarchy (objects and components), the scene-level systems (lighting, physics settings, cameras, NavMesh), the build/test pipeline (compile, EditMode, PlayMode) and the rendered frames plus telemetry. That argues for functional roles aligned with *how Unity verifies things* — a builder/implementation role per subsystem (geometry/placement, lighting, motion/physics, cameras/capture), a critic per evidence type (compiler/test, telemetry/physics, pixels), and a stage manager — with per-object ownership appearing only as *scoped patches* (allowlisted `json_pointer` prefixes per role), not as separate agents. A Stage 3 experiment can test this directly: (H) hierarchical agents each owning an object subtree vs (F) functional agents each owning a subsystem across all objects, on the same two-robot indoor scene, measuring cross-object conflicts (collisions, shadow/light inconsistencies) and Unity jobs per accepted scene. The AI Scientist gives no evidence either way; it only shows that functional decomposition with artefact-specific verifiers works for a research pipeline.

### 8.2 Single-agent failure modes to reproduce deliberately (the "ablation" framing)

Each row is a failure the paper documents; the Stage 3 plan should seed or provoke it in a single-agent condition (A/B) and show which added mechanism catches it:

1. Implements something other than what was planned (C.1, C.3) → spec-conformance critic (#9).
2. Reports what the plan promised rather than what ran (C.2 temperature scaling; C.3 multi-dataset) → claim-to-evidence linker in the report (#11).
3. Static check passes, dynamic check fails (the paper's analogue is stage-1 prototype succeeds, stage-3 scaling exposes problems) → stage gates with re-validation of earlier gates after motion (#3, #8).
4. Repeats the same fix or sweep (paper: de-duplication in hyperparameter/ablation nodes) → patch ledger (#6).
5. Over-claims from one seed → replication before ranking (#7).
6. Judge is miscalibrated or too lenient (v1: FNR 0.67 uncalibrated; v1 README "positivity bias") → threshold calibration against raters and ensemble (#10).
7. Edits its own constraints (timeouts, relaunch) → containment and denied-patch counting (#15).
8. Homogeneous proposals (v1 idea homogeneity) → diversity enforcement (#12).

### 8.3 What *not* to copy

- **LLM-judged stage completion.** The code's "convergence" criterion is a plot-reading judgement; SceneLab's recomputed hard gates are better and should remain the gate. Use the LLM only to *propose* the next stage's goals.
- **Debug probability 1.0.** Always debugging first means a stuck lineage can eat the budget; SceneLab's cap of two debug descendants per root is the safer default, and the sweep in #4 will show where the trade-off lies.
- **Parent reset between stages.** v2 deep-copies the best node with `parent = None`, losing lineage. SceneLab's immutable graph with `parent_id` / `root_id` is the better provenance model and is needed for the paired lineage analysis the plan already specifies.
- **Human filtering before the judge.** The ICLR experiment needed human selection on implementation correctness; Stage 3 should automate that check (#9) and, where humans are still needed, count them in the human-effort column.

---

## 9. Inspirations for Stage 3 (condensed)

1. Build a **scene-level experiment progress manager** with four evidence-gated stages (structural → static → dynamic → perturbation) and make "a later stage can invalidate an earlier gate" a logged event, so the motion/shadow/collision example becomes a measured phenomenon.
2. Add a **spec-conformance critic** that checks hypothesis ↔ patch ↔ measured delta; the AI Scientist's worst failures were idea–implementation mismatches that only humans caught.
3. Reproduce **Fig. 3c** (candidates vs quality) and **Fig. 1b** (model family vs quality) for SceneLab; they are cheap and are the paper's strongest systematic evidence.
4. Treat V and the ranker like the Automated Reviewer: **calibrate against two raters, report balanced accuracy / F1 with bootstrap CIs, and tune the threshold once**, then freeze. Use the published 0.66–0.69 / 0.49–0.62 numbers as the comparison point.
5. Add **ship-with-family SceneSpec templates** (indoor + wheeled, outdoor + humanoid) and run templated vs template-free as the first new-family experiment, expecting the v2 README's trade-off.
6. Introduce **ensemble-size and selection-policy ablations** the paper did not run; these are publishable as negative or positive results and answer "why multi-agent" more directly than the paper does.
7. Automate **report generation with a claim-to-evidence linker** and a VLM figure–caption pass, and audit its faithfulness.
8. Keep SceneLab's stricter choices (byte-recomputed gates, immutable lineage, stricter-only meta-review, containment) and report policy-violation attempts as a measured single-agent failure mode.

---

## 10. Open questions

- The Nature Supplementary Information (A.2.9 hyperparameters, A.3 reviewer details, A.4 selection, C.2–C.3 failure analyses, Fig. B2) was not readable through the fetch tool; the arXiv preprints stand in for it. Someone with the PDF should check whether A.3 reports ensemble-size or reflection ablations beyond the v1 numbers quoted here.
- Fig. 3c's exact node counts and score deltas are in Supplementary A.2.9; they would let us size the SceneLab candidate sweep to detect an effect of similar magnitude.
- Which licence governs v2 code today (Nature says Apache 2.0 for both repos; the v2 README cites a Responsible-AI-derived licence); relevant if any code is reused.
- Whether the Unity Asset Store exposes any sanctioned programmatic search; if not, the asset-retrieval role must be web search plus human-approved import.
- The paper gives no measurement of how often the code critic or the VLM critic changed a node's fate; SceneLab should log that for its own critics so the letter can report "defects caught per critic".

---

## 11. Source list

- Nature article text: `/private/tmp/claude-501/-Users-user-Desktop-Stage-3-Plan/fc6faacd-70d7-471c-aca5-4f4b5b2a875d/scratchpad/sources/paper1_ai_scientist_nature2026.txt` (https://www.nature.com/articles/s41586-026-10265-5)
- The AI Scientist-v2 preprint: https://arxiv.org/abs/2504.08066 and https://arxiv.org/html/2504.08066
- The AI Scientist v1 preprint: https://arxiv.org/html/2408.06292
- Template-based code and Automated Reviewer: https://github.com/SakanaAI/AI-Scientist
- Template-free code: https://github.com/SakanaAI/AI-Scientist-v2 ; config https://raw.githubusercontent.com/SakanaAI/AI-Scientist-v2/main/bfts_config.yaml ; stage manager https://raw.githubusercontent.com/SakanaAI/AI-Scientist-v2/main/ai_scientist/treesearch/agent_manager.py
- SceneLab grounding: `.../scratchpad/sources/BRIEF.md`, `scenelab_plan.md` (§0, §2, §3, §6, §7, T07–T19), `scenelab_docs_status.md`, `scenelab_readme_limitations_status.txt`, `scenelab_evidence_summary.json`
- Not read: Nature Supplementary Information PDF (https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-10265-5/MediaObjects/41586_2026_10265_MOESM1_ESM.pdf — exceeded fetch size limit)
