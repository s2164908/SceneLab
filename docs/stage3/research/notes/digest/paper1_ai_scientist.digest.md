# DIGEST: Paper 1, The AI Scientist (Nature 2026)

Source note: `notes/paper1_ai_scientist.md` (~7,850 words). Section pointers are (note §x). **[inf]** = the note author's inference, not stated by the paper.

**Citation.** Lu, C., Lu, C., Lange, R. T., Yamada, Y., Hu, S., Foerster, J., Ha, D., Clune, J. *Towards end-to-end automation of AI research.* Nature 651, 914–919 (25 Mar 2026). https://doi.org/10.1038/s41586-026-10265-5 (open access, CC-BY 4.0).

**Sources and confidence** (note header):
- Nature full text (`sources/paper1_ai_scientist_nature2026.txt`): read in full. High confidence.
- arXiv:2504.08066 (v2 preprint): high confidence for quotes; some content is a fetch-tool paraphrase and is marked as such.
- arXiv:2408.06292 (v1): high confidence for numbers; v1-only facts are labelled.
- GitHub READMEs: high. `bfts_config.yaml` and `agent_manager.py`: medium-high (summarised by the fetch tool, not executed).
- **Nature Supplementary PDF NOT read** (over 10 MB). Supplementary A.1–A.4, B, C.2–C.4 and D are covered by the arXiv preprints instead.

---

## 1. Summary (note §0)
- Staged pipeline that goes from a research-area prompt to a reviewed manuscript: idea archive → Semantic Scholar novelty filter → experiments (template-based with Aider, or template-free parallel best-first tree under a 4-stage manager) → VLM critique of every plot → LaTeX write-up with reflection and citation rounds → Automated Reviewer (5 reviews + area-chair meta-review).
- Automated Reviewer vs humans on ICLR decisions: **balanced accuracy 69% vs 66%; F1 0.62 vs 0.49**.
- Paper quality rises with base-model release date (**P < 0.00001**) and with test-time search budget (Fig. 3c).
- 1 of 3 template-free manuscripts submitted blind to **ICLR 2025 ICBINB** scored **6.33 (6/7/6)**, above the acceptance bar. It was withdrawn under a pre-registered protocol.
- The authors' own verdict: the system "cannot yet meet the standards of top-tier publications nor even do so consistently for workshops".

## 2. Pipeline roles (note §1)
Roles are prompted LLM instances plus tools. The only components called "agents" are Aider and the "experiment progress manager".

| Phase | Roles | Tools/models (Nature Methods) | Output |
|---|---|---|---|
| 1 Ideation | "ambitious AI PhD student" LLM acting as a mutation operator over an idea archive; literature module | Semantic Scholar + web; up to 10 novelty-search rounds; o3 (template-free) | Idea JSON with title, hypothesis, plan, and self-scores for interestingness/novelty/feasibility (1–10) |
| 2a Template-based (v1) | Aider coder editing `experiment.py`; Aider debug sub-agent | Up to 5 sequential experiments; up to 4 retries on error; 7,200 s timeout each; experimental journal as memory | Code, metrics, plots, journal |
| 2b Template-free (v2) | Progress manager (stage gates); per-node coder; code critic; VLM plot critic; best-first selector; LLM stage evaluator | Claude Sonnet 4 (plan+code); o3 (code critique); GPT-4o (VLM + selection); ≤1 h per node; HuggingFace dataset lookup | Tree of nodes |
| 3 Write-up | o1-class writer with reflection; citation agent; VLM figure–caption checker; LaTeX linter | 20 Semantic Scholar rounds, each citation with a written justification; up to 5 LaTeX compile-fix rounds; plot-aggregation step | PDF |
| 4 Review | 5 independent reviewers + "area chair" meta-reviewer | o4-mini; NeurIPS guidelines; JSON fields (soundness, presentation, contribution, overall 1–10, confidence, accept/reject, …) | Decision |

- **Model drift (high confidence):** the repo's `bfts_config.yaml` defaults are claude-3-5-sonnet-20241022-v2 (code) and gpt-4o-2024-11-20 (feedback/VLM). The v2 README recommends o1-preview for write-up and gpt-4o for citation/review. The repo therefore documents an older configuration than the one evaluated in Nature.
- **Budgets:**
  - Nature: 1 h max per node; a run takes several hours to over 15 h.
  - arXiv v2 Table 3: debug prob **1.0**; max debug depth 3; nodes per stage 21/12/12/12.
  - `bfts_config.yaml`: num_workers 4, steps 5, per-stage max iterations 20/12/12/18, max_debug_depth 3, **debug_prob 0.5** (conflicts with Table 3's 1.0), num_drafts 3, exec.timeout 3600, multi_seed_eval.num_seeds 3, k_fold 1 (off).
- **Cost:**
  - v1: under $15 per paper (Claude Sonnet 3.5).
  - v2: ideation "a few dollars"; experiments $15–20 per run; write-up about $5 and 20–30 min.

## 3. Decomposition (note §2)
### Template-based vs template-free (§2.1)
- A v1 template is a directory: `experiment.py` (takes `--out_dir`), `plot.py`, `prompt.json`, `seed_ideas.json`, `latex/template.tex`.
  - It must match the base filenames and output JSONs.
  - It needs a baseline `run_0` on each machine.
  - The plan runs "in linear order". Three templates ship: NanoGPT, 2D diffusion, grokking.
- Template-free mode starts from an abstract-like proposal. Datasets are found dynamically: 10 example HF datasets in the prompt, and humans may add local ones.
- **Negative result (v2 README):** v2 "doesn't necessarily produce better papers than v1". It is "more exploratory" with "lower success rates"; v1 "suits tasks with clear objectives". v1 was "strictly linear", and the authors observed short-sighted experimentation.
- Fig. 1b sample sizes: n = 6 template-free and n = 3 template-based per model release.
- **[inf]** A template does three jobs: a deterministic executable scaffold, a benchmark definition, and a search-space constraint. Dropping it buys breadth at the cost of first-pass reliability. SceneLab faces the same trade-off when it leaves `pipe_v1`.

### Experiment progress manager (§2.2)
Four stages, each with explicit stopping criteria:
1. **Preliminary:** a working prototype has executed.
2. **Hyperparameter tuning:** training curves converge and runs succeed on at least 2 datasets.
3. **Research agenda:** runs until the budget is exhausted.
4. **Ablations:** runs until the budget is exhausted.

At each stage end, an LLM evaluator picks the best leaf as the next root.

What the code does (medium-high confidence):
- Stage names: `initial_implementation`, `baseline_tuning`, `creative_research`, `ablation_studies`. Sub-stage goals are LLM-generated.
- Stage 1 ends at the first good node. If the iteration cap is hit first, the **whole run stops**.
- Stage 2 fails if the best node is still the base node. An LLM judge checks for 2 datasets and no plot issues.
- Stage 3 needs 3 HF datasets. After half its iterations, if the best node ran for under half the timeout, it is told to "scale up".
- The next stage gets a deep copy of the best node with **`parent = None`**, so lineage is reset. Multi-seed evaluation and plot aggregation run after each stage.
- Convergence is never computed: `_analyze_progress` always returns `not_converged`, so the LLM judge decides by reading plots.
- **[inf]** This is a soft gate. SceneLab's byte-recomputed hard gates are stricter.

### Tree search (§2.3)
- Node cycle: plan+code → execute.
  - An error marks the node **buggy** and records the trace.
  - On success: metrics saved to numpy → plots → VLM critique. VLM-flagged issues (unclear labels, missing legends, misleading visuals) also mark the node buggy.
- Node fields: script, plan, error trace, runtime, metrics, o3 critique, visualization script, figures, VLM feedback, status.
- Selection: with a predefined probability, pick a buggy node; otherwise GPT-4o best-first picks a non-buggy node on metrics, training dynamics and plot quality.
  - Children of buggy nodes are debug attempts; children of non-buggy nodes are refinements. New nodes run in parallel.
- Node variants:
  - hyperparameter nodes and ablation nodes, which keep a record of tested configurations "to prevent redundant experiments";
  - replication nodes (seeds → mean/s.d.);
  - aggregation nodes (a script only, no new experiment).
- Design stance: a "looser structure" rather than a rigid fine-grained workflow graph.
- **[inf]** Failure is a first-class node state, and the policy splits budget between repair and improvement.
  - SceneLab already has `kind: debug/refine/explore` and a cap of 2 debug descendants per root (plan §2.1, §3).
  - It lacks a tunable debug-vs-refine probability and an LLM best-first selector; it uses a numeric score plus a pairwise tournament (T13).

### Memory (§2.4)
- v1: an experimental journal serves as memory.
- v2: each node carries its own critiques; only the best node is passed forward; sub-stage goals are regenerated from metrics, issues and recent changes.
- Write-up: plot aggregation, then reflection with linter and VLM feedback.
- **[inf]** There is no monolithic long-context prompt anywhere. It is a context-partitioning architecture: every role sees a curated slice.

## 4. Verification (note §3)
### Automated Reviewer (§3.1)
- **Prompt and format:** NeurIPS 2022 guidelines; JSON output; a 5-review ensemble with an area-chair meta-review that **finds consensus**. Each review is a "5-run ensemble for replicability".
- **Calibration:**
  - Balanced accuracy 69% vs human 66%; F1 0.62 vs inter-human 0.49 (NeurIPS 2021 consistency experiment).
  - z-tests show no significant difference from humans before (P = 0.319) or after (P = 0.921) the model cutoff. Bootstrap on F1 shows the system outperforms (P < 0.001).
  - 95% CIs from 5,000 bootstrap replicates.
- **Contamination check:** 1,000 ICLR papers (2017–2024) vs a 2025 clean set. Balanced accuracy fell from 69% to 66%, so the effect is "at most, minimal".
- **Caveat:** the ICLR pool and the NeurIPS 2021 pool differ, but they are the only public datasets.
- **v1 ablations** (500 ICLR 2022 papers):
  - reflection +2%, one-shot example +2%;
  - ensembling reduces variance, not accuracy;
  - final v1 setup: GPT-4o, 5 reflections, 5 ensembled reviews, meta-aggregation, 1 few-shot example.
- **Threshold calibration matters:** uncalibrated GPT-4o 0-shot had FNR 0.67 and balanced accuracy 0.61. Re-thresholding at "@6" gave balanced accuracy 0.65 and F1 0.57 (humans 0.66/0.49). The README warns other models show "positivity bias".
- **[inf] Lessons:**
  - (a) Calibrate the judge against humans on a held-out set; the threshold is part of the calibration.
  - (b) Ensembling buys variance reduction, not accuracy.
  - (c) A consensus meta-reviewer is not the same as an override meta-reviewer. SceneLab's `MetaReviewer` is stricter-only (T14); the paper's evidence supports only the consensus version.

### In-loop critics (§3.2)
- Execution error: the cheapest and most reliable critic.
- o3 code critique after the run (no numbers on what it catches).
- VLM plot critic: flags nonsensical axes and poor sample quality, and its feedback spawns repair nodes. At write-up it checks figure–caption alignment and main-text/appendix duplication. The prompt returns THOUGHT plus a 4-field JSON.
- LLM stage evaluator; LLM best-first selector.
- Writing reflection with prompts such as "Do not hallucinate any details!" and "Be more aggressive with figure selection".
- Novelty filter: discards ideas too similar to existing work (up to 10 rounds).

### Not verified by the system (§3.3)
- Humans chose the 3 submissions on three criteria: (i) topic alignment; (ii) **code correctly implements the idea and runs**; (iii) formatting.
- Criterion (ii) cannot be automated by the system, and it is where the worst failures were.
- Authors: without this filtering the papers would still have been produced, "at a greater total cost".

## 5. Failure modes (note §4)
### Stated (Nature "Limitations")
Naive ideas; incorrect implementation of the main idea; weak rigour; experimental errors; figures duplicated between main text and appendix; hallucinations, including citations.

### Post-mortems of the 3 workshop submissions (arXiv v2 App. C, paraphrased)

| Paper | Findings | Category |
|---|---|---|
| C.1 Compositional regularization (accepted, 6.33) | Regulariser described as applied to LSTM hidden state but code applies it to input embeddings; missing Hochreiter & Schmidhuber 1997; Fig. 3 caption misreads validation loss; text says "on par" while Fig. 5 shows it significantly better; generator has at most 81·k unique items, so ~57% of test items overlapped training (10-run check); 100% accuracy came from an easy regime (56% with digits 10–19); proposed SCAN/COGS/IWSLT/GeoQuery but ran arithmetic | Idea–implementation mismatch, leakage, over-claim, figure–text inconsistency, citation error |
| C.2 Label noise & calibration (rejected) | ECE claimed for a figure without ECE; promised comparisons missing; temperature scaling implemented but never run; asymmetric noise described as confusion-matrix flips but code does `(i+1) mod NUM_CLASSES`; duplicate figures; missing SVHN citation | Unsupported claims, plan–code drift, stale plan leaking into the write-up |
| C.3 Pest detection (rejected) | Claims domain adaptation but only ran augmentation (failed attempts dropped); "multi-dataset" claimed but training was per dataset; unmotivated LR sweep; dataset downloaded by hand and cut to 1/10 | Over-claim because search selected whatever ran; data-access failure |

### v1 failures (arXiv v1 §8)
- Incorrect implementation that is hard to catch.
- Hallucinated hardware; occasionally hallucinated whole ablation tables.
- Cannot compare the magnitude of two numbers; reported a negative result as "Moons: 3.3% improvement".
- Idea homogeneity "across different runs and even models".
- Aider fails on a significant fraction of ideas; LaTeX often fails to compile (NanoGPT/GPT-4o: 30 experiments passed → 16 papers).
- Unreadable plots, overflowing tables, invented file paths.
- **Unsafe execution:** a run relaunched itself (runaway processes); a run edited its own timeout; unfamiliar imports; checkpoint every step, using about 1 TB. Both READMEs say to containerise and restrict web access.

### Designed-against map (§4.2)

| Failure | Mechanism |
|---|---|
| Re-discovering published work | Novelty filter (10 rounds), 20 citation rounds |
| Homogeneity | MAP-Elites-style archive |
| Runtime errors | Buggy node + debug children; Aider 4 retries |
| Linear short-sightedness | Parallel best-first tree + stage manager |
| Bad figures | VLM critique marks buggy; caption and duplication checks |
| Redundant runs | Configuration tracking in hyperparameter/ablation nodes |
| Single-seed luck | Replication + aggregation nodes |
| Hallucinated write-up | Reflection, linter, "Do not hallucinate" prompt, VLM alignment check |
| Lenient review | Ensemble + area chair + threshold calibrated on OpenReview |
| Unsafe code | Sandbox recommended only; **not enforced** in the system |

- **[inf] Key gap:** these mechanisms catch *detectable* failures. What sank 2 of the 3 papers were *cross-artefact consistency* failures (idea ↔ code ↔ figure ↔ text). No role checks that consistency; humans did it. This is the most important gap for SceneLab to close: a **spec-conformance critic**.

## 6. Evidence for decomposition (note §5)
- **No ablation exists** comparing the system to a monolithic single-prompt agent, or removing the stage manager, VLM critic or ensemble. There is also no tree-vs-linear, VLM on/off, or template on/off ablation beyond qualitative Table 1.
- The indirect evidence:
  1. **Fig. 3c:** more tree nodes → higher reviewer score (standard-error bars; details in Supp. A.2.9, not read). This supports branching with selection.
  2. **Fig. 1b:** score rises with model date (P < 0.00001). Quality is model-limited, and the scaffold is portable across models.
  3. **v1 reviewer ablations** (reflection +2%, one-shot +2%, ensemble lowers variance, threshold 0.61 → 0.65).
  4. **v1 → v2:** search buys breadth, but "more open-ended = better" is **not** supported.
  5. **v1 funnels** (Tables 3–5): ~51 ideas → 31–51 novel → 17–38 passed experiments → 13–38 papers. Mean scores 2.0–4.05, max 3–6. Attrition is the implicit argument for stage-wise gates.
  6. **Human final filter:** it is a generate-and-filter system.
- **[inf] Supported claims:** (a) stage decomposition with gates makes each step verifiable and catches failures earlier; (b) search with selection beats a single trajectory; (c) independent verifiers on different evidence (execution, pixels, source code, PDF) catch errors the generator cannot see, and ensembles cut variance.
- **[inf] Not supported:** that distinct *agents* (as opposed to distinct prompts and evidence slices) are necessary. Model heterogeneity was never isolated.
  - SceneLab `docs/limitations.md` makes the same point about F: independent contexts reduce correlated prompting mistakes but not the shared biases of a single model.
  - Stage 3 should therefore ask *which decompositions and which verifiers are necessary*.

## 7. Evaluation method to mirror (note §6)
1. Automated judge calibrated once against humans: balanced accuracy, F1, 5,000-replicate bootstrap CIs, z-tests, 5-run ensemble. It is then used at scale.
2. Human "Turing test":
   - ICBINB had 43 papers and a 70% acceptance rate (main conference 32%).
   - Reviewers were told some submissions were AI-generated and could opt out. IRB UBC H24-02652. Withdrawal was pre-registered.
   - Result: one paper scored 6/7/6, in the top 45%. Internal review: 1 met the workshop bar, none the main-conference bar.
3. Small n: report every score, state the base rates, make no consistency claim. Comparative claims use the automated judge (n = 3–6 per point, with SE). The selection step and its criteria are disclosed. The accepted paper was a negative result.
4. Funnel disclosed: ~20 core-ML + ~20 applied ideas; 3 selected for theme fit, interest and distinctness; one manuscript per seed; the best chosen by inspection. A human here could be replaced by sending all papers to review.
5. Scope limits stated: pool shift, contamination test, one venue, computational experiments only.

**[inf] SceneLab template:**
- (i) Calibrate V and the ranker against 2 raters on a frozen set (T11: 12 blinded bundles), using 0.66–0.69 balanced accuracy and 0.49–0.62 F1 as the "human-level" reference.
- (ii) Run A–F at scale under the automated judge with all-run denominators (plan §6).
- (iii) Have humans rate a small, blinded, balanced subset and report every rating.
- (iv) Add two cheap scaling figures: candidates vs quality (Fig. 3c analogue) and model family vs quality (Fig. 1b analogue). These show whether the architecture or the model is the bottleneck.

## 8. Limitations, ethics, licence (note §7)
- **Capability:** not top-tier; inconsistent at workshop level; "easily fooled and overconfidently wrong". It is open whether it can make conceptual leaps. Computational experiments only.
- **Societal risks:** overwhelming peer review, inflated credentials, idea appropriation, job loss, dangerous experiments.
- **Mitigations:** IRB, organiser consent, reviewer disclosure and opt-out, pre-registered withdrawal "to avoid setting a precedent".
- **Licence (LOW confidence on which governs v2):** Nature says Apache 2.0. The v2 README cites "The AI Scientist Source Code License" (derived from Responsible AI licences), which requires disclosure of AI use in resulting manuscripts.
- **Execution safety:** sandboxing is recommended, but nothing in the system enforces it.

## 9. Transfer table: AI Scientist → SceneLab Stage 3 (note §8)
SceneLab state (note §8 intro):
- Pipeline: SceneSpec → C# builder → Unity 6.3 URP → 9-frame RGB/EXR/mask + telemetry → hard gates H recomputed from bytes → functional, vision, ranker and meta-review critics → immutable graph → 3-seed replay → bundle.
- 4 real runs: US$0.06–0.19 each, 17–51 min, 5–10 jobs. All repaired their defect; **none was accepted, because V is uncalibrated** (all replays abstained).
- One family (20 m pipe), one model family (DeepSeek V4 Flash), generated C# disabled.

All proposals below are the note author's (**[inf]**). Each is framed as an equal-budget ablation.

| # | Mechanism | SceneLab counterpart | Stage 3 experiment / metric |
|---|---|---|---|
| 1 | Code template ("focused mode") | `pipe_v1`; proposed **per-family SceneSpec templates** (indoor room + wheeled robot; outdoor yard + humanoid), each with a reference scene, named tests and a capture profile (analogue of `experiment.py`/`plot.py`/`run_0`) | **Templated vs template-free**, condition D. Measure first-pass hard success, candidates-to-eligible and cost; report the funnel as in v1 Tables 3–5. Prediction: template-free gives lower success and higher diversity |
| 2 | Generalized dataset access | Proposed **asset retrieval role** over an allowlisted catalogue, returning typed `owned_asset_ids` and never executables (plan §2.1 `SearchResult`). **No known official Unity Asset Store search API (medium confidence, unverified):** use web search plus human-approved import | **E vs D** on prompts naming objects outside the catalogue. Measure prompt adherence and hallucinated asset IDs rejected as `SPEC_INVALID` |
| 3 | 4-stage progress manager | Exists: `PLANNING→EXPLORING→REPLAYING`, round cap 3. Proposed stages, gated on evidence: **S1** structural (compiles, components exist, 0 missing scripts); **S2** static (placement, light ratios, camera visibility); **S3** dynamic (motion, contacts, shadows under motion, clearance); **S4** perturbation (episode seeds, lamp gain, pose jitter, mechanism removal) | **Stage-gated vs flat** at equal node budget. Measure wasted Unity jobs and acceptance. Log the stage of each node and **S3-invalidates-S2 events** (the user's shadow/motion example) |
| 4 | Buggy flag + debug prob + LLM best-first | Exists: debug/refine/explore; debug cap 2; numeric Q + tournament (6 comparisons/round, 18/run); stop after 2 stalled rounds | **Selection policy:** Q+tournament vs LLM best-first vs random eligible parent. **Debug prob sweep 0.25/0.5/1.0.** Metrics: replayed-winner Q, repairs per Unity-minute |
| 5 | Fig. 3c compute scaling | `candidate_cap`, rounds, worker-second cap | **Nodes vs quality: 3/6/12/24 candidates × 3 seeds × 2 families.** The cheapest letter-grade figure; tests whether D earns its cost |
| 6 | Config de-duplication | `ScenePatch` allowlist, but no de-duplication | **Patch ledger** keyed by (parent spec hash, json_pointer, value). Count repeated proposals without it |
| 7 | Replication + aggregation | 3-seed `EpisodeProtocol v1` replay | **Replay-before-rank** (3-episode means) vs single-episode ranking. Are motion/shadow defects seed-sensitive? |
| 8 | VLM critic marks buggy | Vision critic (ordinal rubric, cited frames); 3 trajectories in F; numeric luminance half of V; C vs B | Seed **pixel/telemetry-only defects**: a shadow light fine at t=0 but occluded at t=10; a correct bbox that intersects after animation; a reflection-probe mismatch |
| 9 | Post-run code critique | Functional critic; proposed **spec-conformance critic** comparing `MutationProposal.hypothesis / predicted_metric / before_value / target_value` with the patch and the measured delta | **Conformance critic on/off.** Count hypothesis–outcome mismatches that reach ranking. Precedent: `run-r1-D`, where a refine child broke the route end (z 21→20) |
| 10 | 5-ensemble + area chair; calibration | F (3 vision trajectories) + deterministic functional critic; stricter-only `MetaReviewer`; T11 (2 raters × 12 bundles, **blocked on raters**) | **Ensemble size 1/3/5:** agreement with raters and variance (prediction: variance falls, accuracy flat). Treat the V threshold as a calibrated decision threshold (the "@6" lesson); the interim rule fails every real replay on caveats alone (amendment 2) |
| 11 | Write-up with reflection, linter, VLM caption check, citations | `export-bundle`/`verify-bundle`/`bundle-summary`; proposed **report writer** with a **claim-to-evidence linker** (each number cites a manifest hash) plus a rubric reviewer | **Faithfulness audit:** recompute sampled claims from the bundle; mismatch rate with vs without the linker |
| 12 | Idea archive + novelty filter | Planner proposes 3 initial specs (D–F), with no diversity check | **Diversity-enforced siblings** (spec-distance threshold) vs unconstrained. Measure spec-hash collisions and coverage of prompt objects |
| 13 | Fig. 1b model scaling | One model family for every role | **Two-family swap** for the vision critic and planner only. Does agreement across F's trajectories change? |
| 14 | Journal memory / curated slices | Events, critiques and rankings tables; typed inputs | **Context-slice ablation:** typed critiques vs raw editor log + full history vs nothing (A) |
| 15 | Self-edited timeouts / relaunch | Job Object containment, agent-unmodifiable budgets and gates, Roslyn allowlist, `test_search_injection_cannot_change_policy` | Not an ablation. **Report policy-violation attempts** (denied off-allowlist patches, as in the motion run, and denied budget changes) as a measured failure mode |
| 16 | Human filtering cost | Plan §6: no hidden multi-try advantage; per-initial and any-candidate rates; all-run denominators | Report the **human-effort column** and **candidates per accepted result** |

### Hierarchical vs functional (note §8.1)
- The paper is organised **functionally** (ideate → implement → critique → write → review), with node types inside implementation. It is never organised per object.
- **[inf]** Roles follow artefact boundaries because each verifier is artefact-specific. Unity's artefact boundaries are:
  - the GameObject hierarchy (objects and components);
  - scene-level systems (lighting, physics, cameras, NavMesh);
  - the build/test pipeline (compile, EditMode, PlayMode);
  - frames plus telemetry.
- **[inf] Proposal:**
  - functional builder roles per subsystem (geometry/placement, lighting, motion/physics, cameras/capture);
  - one critic per evidence type (compiler/test, telemetry/physics, pixels);
  - a stage manager;
  - per-object ownership only as **scoped patches** (allowlisted `json_pointer` prefixes per role).
- **Experiment:** hierarchical (object-subtree agents) vs functional (subsystem agents) on the same two-robot indoor scene. Measure cross-object conflicts (collisions, shadow/light inconsistency) and Unity jobs per accepted scene.
- The paper gives no evidence either way.

### Single-agent failures to provoke in A/B (note §8.2)

| Failure | Catching mechanism (row #) |
|---|---|
| Implements other than planned (C.1, C.3) | Conformance critic (#9) |
| Reports the plan, not what ran (C.2, C.3) | Claim-evidence linker (#11) |
| Static check passes, dynamic check fails | Stage re-validation after motion (#3, #8) |
| Repeats the same fix | Patch ledger (#6) |
| One-seed over-claim | Replay before rank (#7) |
| Miscalibrated/lenient judge (FNR 0.67; positivity bias) | Threshold calibration + ensemble (#10) |
| Edits own constraints | Containment + denied-patch counts (#15) |
| Homogeneous proposals | Diversity enforcement (#12) |

### What NOT to copy (note §8.3)
- **LLM-judged stage completion.** Keep the recomputed hard gates; the LLM only proposes next-stage goals.
- **Debug prob 1.0.** A stuck lineage can eat the budget; keep the cap of 2 debug descendants (the sweep in #4 will show the trade-off).
- **`parent = None` reset between stages.** Keep the immutable `parent_id`/`root_id` graph, which paired lineage analysis needs.
- **Human filtering before the judge.** Automate it (#9) and count any remaining human effort.

## 10. Condensed Stage 3 inspirations (note §9)
1. Build a scene-level progress manager with 4 evidence-gated stages (structural → static → dynamic → perturbation). Log "a later stage invalidates an earlier gate" as an event.
2. Add a spec-conformance critic (hypothesis ↔ patch ↔ measured delta).
3. Reproduce Fig. 3c and Fig. 1b analogues.
4. Calibrate V and the ranker against 2 raters (balanced accuracy, F1, bootstrap CIs), tune the threshold once, then freeze. Compare against 0.66–0.69 / 0.49–0.62.
5. Ship SceneSpec templates per family (indoor + wheeled, outdoor + humanoid); run templated vs template-free first.
6. Run ensemble-size and selection-policy ablations; these are publishable whether the result is positive or negative.
7. Automate the report with a claim-to-evidence linker and a VLM caption pass, then audit its faithfulness.
8. Keep SceneLab's stricter choices (byte gates, immutable lineage, stricter-only meta-review, containment). Report policy-violation attempts.

## 11. Open questions (note §10)
- Supplementary PDF not read (A.2.9 hyperparameters, A.3 reviewer, A.4 selection, C.2–C.3, Fig. B2). Check whether A.3 has ensemble-size or reflection ablations beyond v1.
- Fig. 3c's exact node counts and deltas (Supp. A.2.9) are needed to power the SceneLab candidate sweep.
- Which licence governs v2 code (Apache 2.0 per Nature vs the Responsible-AI-derived licence per the README).
- Does the Unity Asset Store have a sanctioned programmatic search? If not, use web search plus human-approved import.
- The paper does not measure how often the code or VLM critics changed a node's fate. SceneLab should log "defects caught per critic".

## 12. URLs (note §11)
- Nature: https://www.nature.com/articles/s41586-026-10265-5
- arXiv v2: https://arxiv.org/abs/2504.08066
- arXiv v1: https://arxiv.org/html/2408.06292
- Repos:
  - https://github.com/SakanaAI/AI-Scientist
  - https://github.com/SakanaAI/AI-Scientist-v2
  - `bfts_config.yaml`: https://raw.githubusercontent.com/SakanaAI/AI-Scientist-v2/main/bfts_config.yaml
  - `agent_manager.py`: https://raw.githubusercontent.com/SakanaAI/AI-Scientist-v2/main/ai_scientist/treesearch/agent_manager.py
- Supplementary (unread): https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-10265-5/MediaObjects/41586_2026_10265_MOESM1_ESM.pdf
- SceneLab grounding: `sources/BRIEF.md`, `scenelab_plan.md` (§0, §2, §3, §6, §7, T07–T19), `scenelab_docs_status.md`, `scenelab_readme_limitations_status.txt`, `scenelab_evidence_summary.json`
