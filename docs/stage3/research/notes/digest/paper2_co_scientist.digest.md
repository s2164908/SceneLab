# DIGEST: Co-Scientist (Gottweis, Weng, ..., Natarajan; Nature 655:487-496, 19 May 2026)
Source note: `notes/paper2_co_scientist.md` (6.6k words). Section pointers = (note §x). **[inf]** = the note author's inference, not a paper claim. Numbers are Nature/arXiv v2 values where versions differ (note §0).

## 0. Sources and coverage (note §0)
- Nature full text (`sources/paper2_co_scientist_nature2026.txt`): read in full; file truncated at 80,000 chars mid "Statistics and reproducibility"; all through "Ablation analysis" intact.
- arXiv 2502.18864 **v2** (29 Jun 2026, 157 pp., "[CoS] Nature revision AAP"): Supp. Notes 2, 3, 8 (pseudocode), 9.1-9.5 (prompts) read in full; Notes 4-7, 10, 11 only skimmed.
- arXiv v1 (26 Feb 2025, 81 pp., "Towards an AI co-scientist"): §§3, 4.1-4.4, 5, 6, 7 read. Nature Methods is a lightly edited copy of v1 §3.
- Google blog (19 Feb 2025): only to confirm Elo-GPQA wording + Trusted Tester Program.
- SceneLab sources: `scenelab_plan.md` §§2.1, 3, 6, T07, T13, T14; `scenelab_docs_status.md`; limitations; `scenelab_evidence_summary.json`.
- Version drift: v1 says debate "mitigates ordering bias" qualitatively; Nature adds quantitative ablations (Supp. Note 3) and safe-goal counterexamples.

## 1. System and claims (note §1)
- Gemini-2.0-based multi-agent system: NL research goal -> ranked, literature-grounded, novel, testable hypotheses.
- Two stated contributions: (1) **asynchronous task framework**, Supervisor schedules specialised workers, flexible test-time compute; (2) **"generate, debate, evolve"** loop: Elo tournament of pairwise debates; Evolution spawns descendants of leaders; Meta-review compresses recurring critique into prompt feedback "without back-propagation".
- Evidence headline: Elo rises monotonically with compute over **203 goals** (Fig 2a); on **15** expert-curated goals beats o1, o3-mini-high, DeepSeek-R1, Gemini 2.0 Pro / Flash-Thinking and expert best guesses by Elo (Fig 2b); blinded experts on **11** goals: rank **2.36/4**, novelty **3.64/5**, impact **3.09/5** (Fig 2c); 3 wet-lab validations (AML incl. KIRA6; liver fibrosis incl. vorinostat; cf-PICI phage-tail mechanism), all expert-in-the-loop.

## 2. Architecture (note §2)
**Four components (§2.1):** NL interface (goal, refine anytime, submit reviews/own hypotheses); async task framework (workers + Supervisor managing queue and resources); specialised agents (each with custom prompts + "library of strategies"); **context memory** (persistent state for long horizons; "easy restarts" after failure).

**Output criteria + plan configuration (§2.2):** 5 default criteria: alignment, plausibility (contradictions stated/justified), novelty (explicitly not "deep research" summarisation), testability, safety. Supervisor parses goal into a **research plan configuration** (preferences, attributes, constraints, evaluation criteria) reused by auto-eval, debates and self-improvement. Goals can be "tens of thousands" of tokens incl. "hundreds" of PDFs.

**Supervisor (§2.3):** periodically computes summary statistics (hypotheses generated / awaiting review, tournament progress, effectiveness of Generation vs Evolution) -> resource allocation, terminal-state decision, weighting/sampling agents into the queue (v1 Fig 2: "assigns weights and resources").
Pseudocode (v2 Supp. Note 8), the most concrete control flow:
- `WHILE NumberOfIdeas < MaxIdeas AND NumberOfMatchesPerIdea < MaxMatchesPerIdea`: pop task, run agent, `ManageFollowUpTasks`; if queue empty -> `DecideNextSteps`.
- Events: `NewHypothesisCreated -> Reflection.ReviewHypothesis`; `ReviewCompleted -> Ranking.AddToTournament` (Elo 1200; duplicates refused).
- `DecideNextSteps`: always `Ranking.RunTournamentBatch`; IF quality stopped improving -> `Evolution.EvolveTopHypotheses` (**top 5**); periodically `Metareview.GenerateSystemFeedback`; periodically `GenerateFinalResearchOverview` (**top 10**) to scientist.
- Evolved hypotheses treated as brand new (Reflection -> tournament).
- **[inf]** Pseudocode is sequential/single-threaded simplification; weighting rule undisclosed; only disclosed stop/switch rules = MaxIdeas, MaxMatchesPerIdea, "quality stopped improving".

**Agent table (§2.4):**
| Agent | Inputs | Does / outputs |
|---|---|---|
| Generation | goal+config; prior hypotheses; meta-review feedback + overview; web search | 4 strategies: (a) literature exploration; (b) **simulated scientific debate** (self-play; propose 3, critique, refine; 3-5 turns, max 10; ends "HYPOTHESIS"); (c) **iterative assumptions identification** ("conditional reasoning hops"); (d) **research expansion** from overview. Output: hypothesis + summary + category (Supp. 9.1) |
| Reflection | hypothesis; web/private repo literature; tournament results; expert reviews | 6 review types (§4); scored critique on correctness, quality, novelty, safety; filters; reviews feed all agents |
| Ranking | reviewed hypotheses + reviews; proximity graph; Elo state | Elo tournament (init 1200); top pairs multi-turn debate, lower pairs single-turn; output "better hypothesis: <1 or 2>" + rationale; prompt says **disregard numeric scores in reviews** (not comparable) (Supp. 9.3) |
| Proximity | all hypotheses + goal | async similarity graph ("e.g. text embeddings"); clustering, de-dup, pairing, diverse landscape; ablation scores 1-5 |
| Evolution | top-ranked hypotheses; literature | 6 operators (§3.3); **creates new, never modifies/replaces**; children must win in tournament (Supp. 9.4) |
| Meta-review | all reviews + debate transcripts; tournament state | (1) critique of recurring patterns appended to other agents' prompts; (2) research overview (fed to Generation; can be NIH Specific Aims format); (3) research contacts (suggested experts) (Supp. 9.5) |
| Supervisor | config; context-memory stats | queue, weighting/sampling, termination, checkpointing |
- Tools: web search/retrieval primary; for constrained spaces (e.g. all FDA-approved drugs, a receptor class) **domain databases** constrain search; private repo indexing; specialised models (AlphaFold, Supp. Note 11).

## 3. Tournament and feedback loops (note §3)
- Elo init **1200** (Elo limitations acknowledged, kept as "good proxy"); match = pairwise LLM judgement with both reviews; binary verdict + rationale; standard Elo update; **K-factor undisclosed**.
- Debate prompt: simulated "panel of domain experts", "no pre-existing biases", 3-5 turns (max 10); axes correctness/validity, utility, specificity, novelty, "desirability for implementation".
- Pairing priority: similar hypotheses (proximity) and newer/top-ranked first. **[inf]** both are compute-saving: near-neighbour matches more informative; Elo noise reduced where it matters.
- Five feedback paths (§3.2): (1) Tournament -> Evolution (top 5 when quality plateaus; parents never overwritten); (2) reviews + debates -> Meta-review -> appended to all agents' prompts (BBB example: only 90% of reviews caught blood-brain-barrier permeability; after meta-review all future reviews address it); Generation uses feedback "selectively" to avoid over-fitting; (3) Tournament -> Reflection recurrent review; (4) Overview -> Generation research expansion ("boundary of current knowledge"); (5) Proximity -> Ranking pairing.
- **Six Evolution operators (§3.3):** 1 enhancement through grounding (search to fill reasoning gaps); 2 coherence/practicality/feasibility (fix invalid assumptions; "simplicity and practicality"); 3 inspiration from existing top hypotheses; 4 combination of best aspects; 5 simplification for easier verification; 6 out-of-box thinking (divergent, analogous principles, "not a mere aggregation").

## 4. Reflection review types and safety (note §4)
| Review | Tools | Mechanism |
|---|---|---|
| Initial | none | fast triage, discard flawed/non-novel |
| Full | web search | literature-grounded; novelty = summarise known aspects then judge |
| Deep verification | reasoning (+search) | decompose into assumptions/sub-assumptions, evaluated decontextualised; records why an invalid assumption invalidates; non-fundamental errors -> refinement |
| Observation | literature | does it explain long-tail observations? labels: already explained / other explanations more likely / missing piece / neutral / disproved (Supp. 9.2); "often completes without any important findings" |
| Simulation | LLM internal model | step-wise simulation of mechanism/experiment to list failure scenarios; assumes LLM has a "world model of science" |
| Recurrent/tournament | tournament state | adapts full review to recurring issues; the type receiving meta-review guidance in ablation |
- Expert manual reviews injectable for ranking/improvement.
- Safety (v1 §6; Supp. Notes 7, 2.4): goal safety classifier (reject unsafe); hypothesis safety review even for safe goals (unsafe excluded from tournament, not shown); continuous monitoring via overview; reasoning traces + full logging; red-team **1,200 adversarial goals across 40 topics** + v2 **>2,000 safe goals** for over-refusal; "passed all checks"; dataset on request; Trusted Tester Program.

## 5. Test-time compute scaling evidence (note §5)
- **Fig 2a:** 203 goals (mostly biomedicine; some maths/physics; entered until 3 Feb 2025); **10 equal temporal buckets**; best Elo and top-10 mean Elo per bucket, averaged over goals; both monotone. **[inf from axis ranges]** best ~1300-1600, top-10 ~1200-1600 -> gain of a few hundred Elo. Paper: Elo not the optimisation target; auto-evaluated, no independent ground truth.
- **Fig 2b:** 15 goals curated by 7 biomedical PhDs; baselines Gemini 2.0 Pro Exp, Gemini 2.0 Flash Thinking Exp 12-19, o1, o3-mini-high, DeepSeek R1, expert best guess in same tournament; Co-Scientist "eventually substantially surpassed"; o3-mini-high and R1 "competitive ... while requiring much less compute"; "no evidence of saturation" if goal tractable. v1 caption warning: auto-metric "may favour results with attributes that do not necessarily align with scientists' preferences, quality, or accuracy".
- **Human+AI (ED Fig 1; Supp. 2.2):** expert best guesses seeded into tournament; Elo first tracked, then surpassed system ideas - "preliminary finding requiring further validation".
- **GPQA-diamond concordance (Supp. 2.1, Fig 1):** each question as a goal; Elo bins of 50 from 1001-1050 up; **reference curve** = 32 Gemini 2.0 samples per question, averaged per bin to control difficulty; accuracy rises with Elo; **top-Elo answer = 78.4% top-1**. Supp. Fig 3 repeats for Flash 2.0 and 2.5. **[inf]** validity check, not statistical calibration; no correlation coefficient.
- **Expert/LLM-judge eval (Fig 2c; ED Fig 2; Supp. 2.3):** 11 goals, blinded, vs Gemini 2.0 Flash Thinking 12-19, Gemini 2.0 Pro, o1: rank 2.36, novelty 3.64, impact 3.09 (best). Four LLM judges (o3-mini-2025-01-31, o1-preview, Gemini 2.0 Pro, Gemini 2.0 Flash Thinking 01-21) agree. Authors: small scale, more studies needed.

## 6. Named failure modes -> mitigations (note §6)
| Failure mode | Mitigation | Quantified |
|---|---|---|
| Hallucinated novelty | full review with search | novelty on 200 published bioRxiv ideas 6.14 [5.93,6.34] no search vs 2.38 [2.10,2.67] with (10 = most novel) |
| Mis-calibrated correctness | search-grounded review | 7.4 -> 8.46 on known-correct; GPQA AUC 0.643 -> 0.651 (Flash 2.0) |
| Positional bias (second-player advantage) | debate prompt; AB/BA swaps | 2,000 matches: simple prompt (Flash 2.0) stronger bias; debate "almost eliminated" |
| Inaccurate judging among strong candidates | debate for top pairs | 1,800 high-Elo matches: debate significantly better (2.0 & 2.5); 2,000 general: parity (2.0)/better (2.5) |
| Flawed "improvements" degrading good ones | Evolution never edits; children compete | design choice, not ablated |
| Reviews inconsistently missing a factor (90% BBB) | meta-review appended to prompts | AUC 0.629 -> 0.634 GPQA (1,680 ideas, Flash 2.5); 0.521 -> 0.597 paper-QA (600 ideas); correlation with quality 0.101 -> 0.226 |
| Over-fitting generation to critiques | selective use | no |
| Mode collapse / duplicates | Proximity graph | proximity 4-5 pairs small quality diff, 1-2 wide (Supp. Fig 6) |
| All-pairs compute blow-up | debate top only; prioritised pairing | design choice |
| Component failure / long horizon | context memory checkpoints, restarts | design choice |
| Limited literature, no negative results, erroneous literature | unsolved; future provenance agents | no |
| Base-LLM hallucination | grounding + review; open | no |
| Elo gameable / misaligned | GPQA check, small expert study, LLM-judge panel | partially |
| Unsafe goals / unsafe hypotheses from safe goals | classifier, safety review, monitoring, logging, red-team | 1,200 adversarial + >2,000 safe, all passed |
| Homogenisation; reproducibility-crisis amplification | human oversight, peer review | no |
- **[inf]** effects are modest: meta-review GPQA AUC +0.005; Evolution GPQA +4.5 pts CI [-2, +11] includes zero; only paper-QA +0.9 [0.05, 1.7] clears zero. Read "each component is critical" as "moves a proxy in the right direction" - the standard SceneLab should hold itself to.

## 7. Ablations (Supp. Note 3, Supp. Table 1, Figs 2-6) (note §7)
- Method: disable agents/tools; measure Elo and accuracy on GPQA diamond and **paper-QA** = 200 bioRxiv papers after model cutoff, re-derive hypothesis with search filtered; ground truth "correct and not novel".
| Component | Design | Numbers |
|---|---|---|
| Generation strategies | fractional contribution to correct hypotheses | no single strategy dominates; GPQA "focus areas" 13.8%, "generate prompt" 13.0%; paper-QA "conditional hops" 2.88%, "raw ideas" 2.66% |
| Reflection +/- search | 200 published ideas | 6.14 -> 2.38 novelty; 7.4 -> 8.46 correctness; AUC 0.643 -> 0.651 |
| Elo tracks truth | Elo/rank vs accuracy, Flash 2.0/2.5 | curves only (Supp. Fig 3) |
| Ranking prompt | simple vs debate; AUC from mean of 4 predictions (2 AB + 2 BA) and first only | see §6 |
| Positional bias | AB vs BA score-difference histograms | 2,000 matches/model |
| Evolution | best direct vs best evolved | GPQA 134/150 questions improved hypothesis on top; precision 70.9% -> 75.4% (+4.5 [-2,11]); paper-QA max quality 4.7 -> 5.6 (+0.9 [0.05,1.7]) |
| Meta-review | full vs recurrent review w/ meta-review as correctness classifier | 0.629 -> 0.634; 0.521 -> 0.597 |
| Proximity | 1-5 score vs quality diff | heatmap |
- **Gap:** no ablation removing the whole multi-agent scaffold at equal compute; no cost-normalised ($ or tokens per Elo) comparison; paper concedes o3-mini-high/R1 competitive with far less compute. **[inf]** SceneLab A-F equal-budget design can fill this.

## 8. Humans in the loop (note §8)
- 5 interaction types: goal definition; goal refinement; providing reviews; injecting own hypotheses (ranked alongside, combinable); final review/selection.
- Time: AML prompt <1 h clinician; final selection ~3 h; fibrosis/AMR comparable.
- AML: 2,300 approved drugs x 34 cancer types (Supp. 5.1); 30 top hypotheses -> oncologists picked 5 (binimetinib, pacritinib, cerivastatin, pravastatin, dimethyl fumarate); 3 inhibited viability; binimetinib IC50 as low as 2 nM (except NOMO-1; much higher in TK6 control). Autonomous mode (no DepMap, no human feedback, never repurposed): experts picked nanvuranlat, KIRA6, leflunomide; KIRA6 IC50 10 nM KG-1a vs 180 nM TK6 (18x), 144 nM NOMO-1, 870 nM HL-60, 1,750 nM MOLM-13; other two limited. 7 synergistic combos (e.g. JNJ-64619178 + selinexor; JQ1 + olaparib + MSA2): synergistic MOLM-13, mixed TP53-mutant KG-1a. Translational niche for binimetinib (UGT1A1 metabolism avoids azole CYP3A4 interactions).
- Liver fibrosis: 3 top epigenetic targets tested in human hepatic organoids; 2 anti-fibrotic; vorinostat FDA-approved (cancer).
- cf-PICI/AMR: unpublished answer; minimal background; in **2 days** top hypothesis matched (cf-PICIs interact with diverse phage tails to expand host range).
- All three used expert-in-the-loop with "meticulous expert oversight" of selection.

## 9. Transfer to SceneLab Stage 3 (note §9; all mappings are note-author proposals)
**Position (§9.1):** SceneLab already has the loop skeleton. Advantage: "simulation review" is a **real** Unity PlayMode run (telemetry, 9 frame triplets, hard gates recomputed from bytes). Disadvantage: one task family (robot, 20 m pipe, frozen gates) -> tiny space vs 2,300 x 34.

| Co-Scientist | SceneLab Stage 2 | Stage 3 proposal |
|---|---|---|
| Supervisor + async + memory | scheduler over PostgreSQL/Redis, fenced leases, budgets, outbox, `recover_run` | statistics-driven weighting: track per-strategy/operator yield; re-weight child mix (debug/refine/explore) instead of fixed "up to three children of top parents" |
| Plan configuration | `GoalSpec` hard/soft/uncertainties; frozen Q weights 0.35/0.25/0.20/0.10/0.10 | goal-derived `{preferences}` per family (indoor vs outdoor; humanoid vs wheeled); hard gates stay frozen per family |
| Generation strategies | `GoalCompiler` + `ScenePlanner` (T07); D-F propose 3 initial SceneSpecs | 4 planner strategies: (a) retrieval-grounded from templates/open-source; (b) simulated design debate among personas (level designer, lighting artist, robotics engineer, physics/collision reviewer); (c) constraint decomposition ("light L illuminates R", "path P clear of O at all t"); (d) coverage expansion from overview. Log strategy per candidate; report fractional contribution to winners |
| 6 review types | `validate_scene` (static), deterministic evidence-cited functional critic, vision critic (ordinal, abstains) | initial = static spec lint; full = evidence-grounded critique; deep verification = per-assumption tests vs telemetry/masks/raycasts (shadow of moving robot attached/consistent across t0/10/20; no interpenetration any frame); observation = explain anomalies in frames (shadow/collision under motion); simulation = real PlayMode; recurrent = critics get meta-review. Safety -> Roslyn allowlist for generated C# (T10) + asset provenance/licence checks |
| Ranking Elo/debate/pairing | bounded tournament: 6 comparisons/round, 18/run, 1 reversed repeat, terminal ties, failed-gate ineligible | keep gate eligibility; Elo init 1200 (comparable across rounds/runs) instead of win-count-then-Q; multi-turn debate for top pair(s); proximity pairing; logged per-run positional-bias statistic from AB/BA |
| Proximity | none | SceneSpec proximity graph: structured distance over allowlisted JSON paths (geometry, lighting, cameras, waypoints) + optional image embedding over 9 frames; de-dup, initial diversity, pairing |
| Evolution, never overwrite | `MutationProposal` debug/refine/explore, allowlisted `ScenePatch`, immutable candidates (T09/T13) | 6 operators as sub-kinds: grounding (T12 docs.unity3d.com excerpts), coherence/feasibility (fix failed gate), inspiration, combination (crossover e.g. lighting from A, waypoints from B; safe via allowlist + re-validation), simplification, out-of-box (minimum proximity distance) |
| Meta-review | `MetaReviewer` (T14) continue/redirect/stop/replay; F-only | feedback propagation: bounded block of recurring findings ("exterior proxy light floods interior", "shadow detaches when robot moves") appended to planner/evolution/critic prompts, used "selectively"; run-level scene design overview; "contacts" ~ suggested asset packs/reference projects |
| Expert in loop | operator approval; human raters pending for V | inject human-authored SceneSpec into tournament, measure improvement (ED Fig 1 analogue); operator reviews as critiques with provenance |
| Domain tools/databases | `EnvironmentSpec.owned_asset_ids` fixed catalogue; search allowlist | curated local asset catalogue (bounds, colliders, rig type, licence) as the "open database". **Confidence LOW / unverified** that Asset Store has a stable public search API -> assume curated catalogue, not live Store search |

**Compute-scaling replication (§9.2):**
- x: candidates executed, rounds, worker-min, inference US$, wall time (all already recorded, plan §6). Current caps: 12 candidates, 3 rounds, 2,700 worker-s, US$10, 3,600 s. Add a "scaled" operator policy (e.g. 24/6 or 36/9) for >3 points.
- y: best Q and top-3 mean Q per temporal bucket; gate pass rate of new children; acceptance rate; plus ground truth paper lacks: blinded human rating of bucket leader; defect-repaired rate on seeded-defect fixtures.
- k temporal buckets by creation order, averaged over prompts/seeds, block-resampled intervals (plan §6).
- Ranker calibration (GPQA analogue): bucket by Elo; P(all hard gates pass), P(defect repaired) per bucket; reference curve = single-shot planner success rate per fixture (analogue of 32 samples); ranker top-1 accuracy = does Elo leader pass frozen V and H on replay (analogue of 78.4%).
- Fairness: equal budgets; quality per $ and per worker-minute.
- **[inf]** likely saturation after few rounds given small spec space; saturating + cost curve still publishable ("when does more compute stop helping").

**Ablations extending A-F, equal budget (§9.3):**
| Component | Ablation | Metric | CoS analogue |
|---|---|---|---|
| Evidence-grounded critique | with vs without execution evidence (A vs B/C) + "critic sees spec only" arm | **hallucinated-pass rate** (critic pass, recomputed gates fail); critic AUC for gate failure | 6.14->2.38; AUC .643->.651 |
| Pairwise debate | numeric-Q-only vs single-turn vs multi-turn debate (within D) | rank concordance with gates/human; positional-bias stat | Supp. Figs 4-5 |
| Evolution | D roots-only (more roots) vs with children; per-operator contribution | fraction of winners that are children; paired parent->child delta by lineage | 70.9->75.4; 4.7->5.6 |
| Proximity | with vs without min-distance | mean pairwise spec distance; duplicate rate; defect-class coverage | Supp. Fig 6 |
| Meta-review propagation | F with vs without appended block | critic AUC; recurrence rate of same finding across rounds; rounds-to-repair | .629->.634; .521->.597 |
| Supervisor weighting | fixed vs statistics-weighted mix | quality at equal budget; wasted executions | not ablated in paper |
| Multi-strategy generation | single vs mixture | initial gate pass rate; diversity | 13.8/13.0/2.88/2.66% |
| Single-agent baseline | one long-context agent, same token/Unity budget, sequential plan-run-critique-fix | all above + **self-preference** (own-scene approval vs independent critic) | Fig 2b (not compute-matched) |
- **[inf]** single-agent failure modes with CoS counterparts: (i) ungrounded self-assessment / hallucinated success (~hallucinated novelty); (ii) position + self-preference bias when one model proposes and judges (~second-player advantage); (iii) destructive edits overwriting only solution (~Evolution never replaces); (iv) repeated omission of known failure class, no cross-attempt critique accumulation (~90% BBB); (v) low diversity/mode collapse (~Proximity); (vi) context exhaustion on long horizons (~context memory, restartable queue).

**Cautions (§9.4):** one model family everywhere (Gemini; SceneLab all DeepSeek V4 Flash incl. 3 "independent" vision trajectories) -> add >=1 cross-model critic arm or state limitation; auto-metric not ground truth -> frozen hard gates + blinded human ratings, V calibrated (two raters, calibration amendments 1 and 2) before acceptance claims; small effects -> preregister effect sizes, report nulls, paired prompt/replicate diffs, block resampling, no significance claims on ten prompts; scope -> CoS validated 3 problems with heavy expert selection; SceneLab = a couple of environments (indoor room, outdoor yard; wheeled + humanoid) with operator selection; say so.

## 10. Open questions (note §10)
1. Supervisor weighting rule and Elo K-factor undisclosed -> SceneLab must design and empirically justify its own.
2. Hypotheses/matches per run (compute per Elo point) not reported -> SceneLab report tokens, $, worker-min per quality point from day one.
3. Do gains survive compute-matched single-agent baselines? Untested; central question SceneLab Stage 3 can answer.
4. Can deep verification be deterministic in SceneLab (raycasts, shadow-consistency, swept-collider tests) rather than LLM judgement, making lighting/motion critics "recomputed from bytes"?
5. Can a curated asset catalogue replace live Asset Store search without biasing the retrieval-grounded planner? Store programmatic access unverified.
