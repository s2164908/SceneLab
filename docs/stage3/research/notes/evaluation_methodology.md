# Stage 3 evaluation methodology: a conference-letter-level empirical study on one RTX 3060 laptop

**Purpose.** Define a rigorous but feasible evaluation methodology for the Stage 3 study of SceneLab (multi-agent Unity/URP scene generation, execution, critique, branching and repair), under the stated constraints: one RTX 3060 Laptop worker (6 GB VRAM, 16 GB RAM), one Unity Personal seat, one Unity job at a time, ~US$10 inference cap and ~60 min wall cap per run, DeepSeek V4 Flash for every role today (one second model family possible), 6–10 weeks of one worker's time. The output should survive review at a 4-page letter venue plus appendix.

**Conventions.** Facts taken from the supplied sources are cited by file and section. My own design choices and reasoning are marked **[inference]**. Statements about Unity APIs, venues and literature carry a confidence tag and say what was verified (web page fetched/searched in this session) versus recalled.

**Sources consulted (local):** `sources/BRIEF.md`; `sources/scenelab_plan.md` (§0, §3 *Budget and termination semantics*, §6 *Evaluation implementation and controls*, §7 optional S7/S8); `sources/scenelab_pm_report_2026-10-09_text.txt` (slides 3, 7, 8, 12, 13, 15); `sources/scenelab_evidence_summary.json`; `sources/scenelab_docs_status.md`; `sources/scenelab_readme_limitations_status.txt`; `sources/scenelab_review.md` (U6, §3 later human gates); `sources/paper1_ai_scientist_nature2026.txt`; `sources/paper2_co_scientist_nature2026.txt`; `sources/paper3_multiagent_discovery_nature2026.txt`; `notes/scenelab_stage2_map.md`; `notes/scenelab_stage2_pm_report_2026-10-09.md`. **Web (this session):** listed in §12.

---

## 1. Constraints and facts the design must respect

| Fact | Source | Consequence for the design |
|---|---|---|
| Editor job (build + EditMode + PlayMode + 9-frame capture): **149.98 s cold / 70.22 s warm**; `job_timeout_s=165`, 15 s termination grace; 3 replays reserved at 180 s each | plan §0.1/§3 (DEC-2); stage2 map §6 | Wall time, not money, is the binding budget. Warm persistent workspaces roughly halve run time. |
| Per-run caps: 12 candidates, ≤2 debug descendants per root, 3 exploration rounds, 60 min wall, US$10, 45 Unity worker-min incl. replay, 2 concurrent model calls | plan *Global constraints* | Full D/E/F runs are cap-bound (see §10.2 arithmetic). "Equal cap" is not "equal spend". |
| Real runs: `run-r1-D` 10 jobs / 34 calls / US$0.188 / **51.0 min**; `r5-F-lighting` 5/17/US$0.127/20.8 min; `r6-F-motion` 6/19/US$0.122/28.2 min; `r3-geometry` 5/7/US$0.057/17.4 min | `scenelab_evidence_summary.json` | Model latency ≈ 40–70 s per call at `effort=max` (derived: wall minus ~110 s per job, divided by calls). Inference spend is cents per run. |
| DeepSeek V4 Flash locked rates US$0.30/M in, US$1.20/M out; "the US$10 cap bounds roughly a hundred worst-case calls rather than the run" | plan §3 | A second (vision-capable) model family for the judge is affordable; its cost must still be ledgered per run. |
| Engineering A/B: 12 real runs per condition, 12 matched blocks; first-pass H 6/12 vs 6/12; hard-failing runs fixed **0/6 (A) vs 6/6 (B)**; cost US$0.170 vs US$0.397; formal "repaired" count 0/0 because V is uncalibrated | PM report slide 7 | Already a clean paired small-n demonstration of one single-agent failure mode. It is the template for how Stage 3 should report: paired blocks, numerators and denominators, cost alongside. |
| V (visual gate) is **uncalibrated**: no human rater has scored the 12 blinded bundles; the interim rule turns every critic caveat into a blocking disagreement; the luminance ratios are exposure-invariant (±3.5 EV scenes pass the critic) | PM report slides 8, 13 (X1); ledger T11; limitations.md | Any Stage 3 primary outcome that depends on V must wait for X1 or be redefined around H + blinded human rating (see §2.5). |
| **DEC-9**: the evolution prompt includes target constants for the seeded defects | PM report slides 8, 12, 15 | A prompt-leakage audit must be part of preregistration or reviewers will reject "evidence-driven repair" claims. |
| "All role agents use one DeepSeek model family"; "no statistical significance or cross-task generalisation" claims; "three replay seeds ≠ reliability estimate" | PM report slide 3 | Self-preference bias of the judge is live; the statistical stance is already fixed and Stage 3 should keep it. |
| Plan's statistical stance: paired prompt/replicate differences, descriptive summaries, block-resampled exploratory CIs, no significance claims, report B−A … F−E marginal contributions with cost; "successive ablations do not prove an agent's isolated causal effect in all settings"; preregistered 5-prompt fallback chosen before outcomes; "never drop only an expensive or unsuccessful condition" | plan §6 *Outcome definitions* and *Engineering fixtures and held-out pilot* | Stage 3 inherits all of this and adds (i) the controls the ladder lacks, (ii) a confirmatory/exploratory split, (iii) judge validation. |
| Hard gates are "the family's, not the prompt's" (`evaluate_hard_gates` does not read the compiled goal); nine-frame capture, three cameras, mask label ids and telemetry columns are fixed in contracts | limitations.md; stage2 map §4, §10.2 | New byte-computed metrics (§6) require a `test_profile` registry and per-family capture profiles; that is engineering that precedes measurement. |

**[inference]** The practical reading: Stage 3 is throughput-bound (one editor at a time, 17–60 min per run) and validity-bound (V, DEC-9, single judge family), not money-bound. The methodology below spends design effort where those three binds are.

---

## 2. Experimental design: ablation ladder versus factorial cells

### 2.1 What the A–F ladder answers and what it cannot

The ladder (plan §6, verbatim table in stage2 map §3) adds one mechanism per rung: A (compile-only repair, no execution feedback), B (+rich execution feedback), C (+one vision trajectory), D (+branching/tournament), E (+targeted search), F (+three vision trajectories and meta-review). It answers "what is the marginal value of adding mechanism *k* on top of the mechanisms below it" (B−A … F−E). It cannot answer three things the research question asks:

1. **Why multi-agent rather than a single agent?** A is "single agent without execution feedback", so A vs F conflates *feedback* with *role decomposition*. A single agent that sees everything (compiler, tests, telemetry, frames) in one context is the fair single-agent control, and the ladder does not contain it.
2. **Is the structure better than simply sampling more?** D–F run up to 12 candidates; A/B run one lineage. Kapoor et al. ("AI Agents That Matter", TMLR 2025, [arXiv:2407.01502](https://arxiv.org/html/2407.01502v1)) showed that simple baselines (retry, warming, escalation) matched or beat complex agent architectures on HumanEval at a fraction of the cost, and argued that "all agent evaluation must control for cost" with accuracy–cost Pareto frontiers. A reviewer will ask for the "Retry" baseline: A (or B) restarted *k* times with fresh seeds, best-of-*k* by H.
3. **Do mechanisms interact?** Branching without a critic signal is random search; the vision critic's value depends on branching giving it something to choose among. Successive ablation cannot separate the two.

### 2.2 Recommended cell set (components crossed vs laddered)

Components (independent booleans in `ConditionConfig`, stage2 map §5 [inference about feasibility]): execution feedback (X), vision critic (V), branching/tournament (T), search (S), ensemble/meta-review (E), plus a new one, role decomposition (R: separate planner/critic/evolution/ranker contexts vs one monolithic context).

A full 2^6 factorial is 64 cells; infeasible. Recommended structure:

| Tier | Cells | Question answered | Runs the cell costs relative to a ladder rung |
|---|---|---|---|
| **1. Confirmatory ladder (both families)** | **A, B, D, F** | Does feedback (B−A), structured exploration with a critic (D−B), and independent critics + meta-review (F−D) raise accepted/valid outcomes at equal caps? | Dropping C and E from the confirmatory tier saves 2/6 of the ladder budget. C and E move to tier 2. |
| **2. Single-agent controls (one family, one seed)** | **M** (monolithic: one agent, one context, all evidence, same caps, allowed to iterate up to the same candidate cap); **A×k / B×k** (retry baseline: k independent restarts, k chosen so worker-minutes match D's median) | Isolates role decomposition (F vs M at equal evidence) and test-time sampling (D vs B×k at equal worker-minutes). | M ≈ a D run in wall time; B×k ≈ k×B. |
| **2. Leave-one-out from F (one family, one seed)** | F−S (no search), F−E (one critic, no meta-review), F−V (branching with functional critic only) | Marginal value of each mechanism *in the presence of the others*, which the ladder's marginal B−A … F−E does not give (plan §6 warns exactly this). | ≈ F each. |
| **2. 2×2 vision × branching** | B (0,0), C (1,0), D−V (0,1), D (1,1) | The one interaction we expect to be large. Only D−V is new (C is a ladder rung). | +1 cell. |
| **3. Exploratory, if time remains** | E (ladder), second-model-family judge swap, F with mixed-family ensemble | Robustness of conclusions to the judge/model family. | Optional. |

**[inference] Why this split.** Tier 1 is what the letter's main table reports with paired statistics; tier 2 is the "why multi-agent" evidence, reported descriptively with per-prompt grids because it has one seed; tier 3 answers the single-model-family threat (§9). If budget forces a cut, cut tier 3, then the 2×2, then leave-one-out; never cut M or the retry baseline, because those are the two controls a reviewer of a "why multi-agent" paper will demand.

### 2.3 Equal-budget definitions

The plan's primary equalisation is *equal caps* (plan §6: "equal total worker/inference/wall caps … same single-job execution concurrency"). That is the right primary definition for a *capability* question ("given this budget, what does each configuration achieve"), but it is not compute-matched: A stops after ≤6 jobs while F uses 15. Report all of the following, and state which comparison each figure uses:

| Budget unit | Definition for SceneLab | Binds? | Use |
|---|---|---|---|
| **Wall time** | run wall clock incl. queue, model latency, editor jobs | Yes (60 min; D/E/F are cap-bound, §10.2) | Primary cap. Report fraction of runs that hit it per condition ("cap-bound rate"). |
| **Unity worker-minutes** | summed editor process time incl. retries and replays (`unity_worker_s` ledger) | Yes for D–F (45 min) | Primary *compute-matched* axis for Pareto plots: quality vs worker-minutes. It is hardware-portable in a way wall time is not. |
| **Candidate executions** | number of executed Unity jobs excluding replay | Policy cap 12 | The "retry baseline" is matched on this unit (B×k with k·(1+debug) ≈ D's executions). Co-Scientist's analogue is "generation time buckets". |
| **Tokens** | provider-reported input/output tokens per role | No | Needed for cross-provider comparability if a second family is used; dollars are not comparable across providers. |
| **Dollars** | ledgered US$ at locked rates incl. failed/repair/ranker/ensemble calls | No (cents vs US$10) | Report because the field expects it (Kapoor et al.); note instability of dollar costs across time and providers. |
| **Model calls** | invocations per role | Policy | Diagnostic for "interaction behaviour" metrics. |

**[inference]** Primary statement in the letter: "at equal caps (60 min wall, 45 worker-min, 12 candidates, US$10)". Secondary: "at matched worker-minutes (D vs B×k)". Always show capped and uncapped observed usage (plan §6).

### 2.4 Blocking, randomisation, order

Inherit: condition order randomised within each prompt × seed block with evaluation seed `20261004`; identical prompt/initial-scene policy and generation seeds across conditions; search caches cleared or warmed identically; same final assessor and three replays for every condition (plan §6). Add:

- **Interleave families and conditions in time** rather than running a condition to completion, so a mid-study provider change or a worker fault is spread across cells (threat §9.7). Run complete blocks (all conditions for one prompt × seed) before starting the next block; analyses only ever use complete blocks (plan S7 O7.4 rule).
- **Warm/cold state is a nuisance variable.** Either always start each run from the same warmed template snapshot, or record cold/warm per job and include it in the cost model. Do not let one condition systematically inherit a warm Library.
- **Record provider model version strings/response headers per call** (the lock has model IDs; the provider may update weights silently). A mid-study change is a protocol deviation to disclose.

### 2.5 Primary outcome when V is not yet calibrated

Two options, to decide before outcomes:

- **(a)** Close X1 for the pipe family only and make "accepted (H ∧ frozen V on 3 replays)" the primary outcome *there*; for the two new families, primary = **H-valid on all three replays** plus a **blinded human preference/adequacy rating** on a balanced subset, with the VLM score reported as secondary.
- **(b)** Make primary = H-valid-on-replay for all families and treat V-with-humans as secondary everywhere.

**[inference]** Recommend (b) for the letter's main table because it is byte-computed and reviewer-verifiable, with (a) as an appendix where V is calibrated. Either way, the per-family V needs its own calibration set (stage2 map §10.3 item 1), which §5 budgets.

---

## 3. Small-n statistics

### 3.1 The unit of analysis is the prompt block, not the run

Runs within a prompt share the prompt, the scene family and the same model; seeds within a prompt are positively correlated. Miller's "Adding Error Bars to Evals" ([arXiv:2411.00640](https://arxiv.org/pdf/2411.00640)) makes the two points directly relevant here: (i) when eval items are not independent, naive standard errors are inconsistent and **clustered standard errors** at the shared-source level are the fix (his example adjustment reached ~3×); (ii) **paired differences** on the same items shrink the variance of a model-to-model comparison, so "overlapping error bars" of two conditions is not the right test. Translation for SceneLab: cluster at the prompt; compute per-prompt mean outcome per condition; analyse paired per-prompt differences. With 10 prompts the number of clusters is 10; with the 5-prompt fallback it is 5. Everything below follows from that.

### 3.2 Estimation first, hypothesis tests second

Report, per family and per contrast (B−A, D−B, F−D, F−A, F−M, D−B×k):

1. **Paired difference of proportions** (per-prompt success rates), its mean, and a **cluster (block) bootstrap** percentile interval resampling whole prompt blocks (plan §6 already requires block resampling). Caveat to state in the paper: with ≤10 clusters percentile bootstrap intervals under-cover; label them exploratory, and if a confirmatory interval is wanted use the **wild cluster bootstrap** (Cameron, Gelbach & Miller 2008; recalled, high confidence) or a t-interval on the 10 paired block means (df = 9).
2. **Bayesian Beta-Binomial posteriors** of each condition's success probability and of the difference, with 95% credible intervals and P(Δ > 0). These remain honest at n = 10 because they state uncertainty instead of a verdict. Computed examples (this session, flat priors): 9/30 vs 18/30 → Δ median 0.28, 95% CrI [0.04, 0.50], P(Δ>0)=0.99 *if the 30 runs were independent*; treating prompts as the unit, 3/10 vs 6/10 → Δ 0.26, CrI [−0.14, 0.60], P(Δ>0)=0.90. Report the cluster-level version; the run-level version overstates certainty. A hierarchical model (prompt random intercept) is the principled middle ground but with 10 prompts its variance component is poorly identified; state that if used.
3. **Effect sizes with CIs**: risk difference (Wilson/Newcombe CI), risk ratio, Cohen's *h* for proportions, Cliff's δ for ordinal VLM/human scores, and the median per-prompt metric delta for continuous repair metrics (near/mid ratio, penetration depth, arrival time).
4. **Non-parametric paired tests** as secondary: exact sign test or Wilcoxon signed-rank on per-prompt differences. Know their floor: the smallest two-sided p with *n* non-tied blocks is 2/2^n: **n=5 → 0.0625 (cannot reach 0.05 at all), n=6 → 0.031, n=8 → 0.0078, n=10 → 0.0020**. With 10 blocks, 10/10 in one direction gives p=0.002, 9/10 gives 0.021, 8/10 gives 0.11. Ties (prompts where both conditions succeed or both fail) drop out and shrink *n* further. So a significance claim with 10 prompts requires near-unanimity across prompts, and with the 5-prompt fallback it is impossible by construction. This is the quantitative reason the plan's "do not claim statistical significance" stance is correct, not just cautious.

### 3.3 Power rules of thumb (computed this session; normal approximation, α = 0.05 two-sided, power 0.80)

| Design | Detecting 30% vs 60% success | Note |
|---|---|---|
| Two independent arms | **≈42 runs per arm** (pooled-variance formula); Cohen's h = 0.61 → ≈21 per arm by the arcsine formula | The two textbook formulas disagree by 2×; quote the conservative one. |
| 30 runs per arm (10 prompts × 3 seeds) treated as independent | power ≈ **0.65** | Already under-powered even if independence held. |
| Same, with seed-within-prompt ICC ρ | design effect 1+(m−1)ρ with m=3: ρ=0.3 → n_eff≈19, power 0.45; ρ=0.5 → n_eff 15, power 0.37; ρ=0.8 → n_eff 11.5, power 0.30 | Seeds buy little when outcomes are prompt-determined; prompts buy power. |
| Paired (McNemar) with discordance only in B's favour (p10=0, p01=0.30) | ≈24 pairs | The engineering A/B (0/6 vs 6/6) is this case: every discordant pair favoured B. |
| Paired with p10=0.10, p01=0.40 | ≈41 pairs | Pairing helps only when conditions rarely disagree in the "wrong" direction. |

Rule of thumb for the letter: **a 30-point difference in success rate needs on the order of 20–40 paired prompt blocks to be confirmatory; 8–10 blocks can estimate it with a ±0.3 credible interval and can be confirmatory only if the effect is near-deterministic (as 0/6 vs 6/6 was).** Spend runs on more prompts (and a second family), not on a third seed.

### 3.4 Multiplicity

Three ladder contrasts × two families × several metrics is dozens of comparisons. Pre-specify **one primary contrast and one primary metric** for any confirmatory sentence (recommend: F vs M, H-valid-on-replay rate, pooled across the two families as 16–20 blocks). Everything else is estimation, reported with intervals and no asterisks. Robin's ablation used a permutation test on tournament ranks (10,000 permutations, one-tailed; paper3 Methods "Ablation"); that is a sensible secondary for ordinal tournament outcomes here too.

### 3.5 Sequential and adaptive designs that save compute without biasing the primary result

- **Confirmatory tier: fixed n, one pre-specified interim at 50% of blocks with O'Brien–Fleming spending** (approximately α₁ ≈ 0.005 at the interim and ≈0.048 at the final; recalled, medium-high confidence). Stopping early for efficacy is allowed only through this rule; stopping for futility is allowed if the posterior P(Δ > 0.1) < 0.10. Because the primary claim is estimation, the realistic use of the interim is to detect harness bugs, not to stop.
- **Exploratory tier (M, A×k, leave-one-out, 2×2): Bayesian sequential monitoring per cell**, computed after each complete block; drop a cell when P(|Δ| < 0.05 vs its reference) > 0.9 after ≥4 blocks, and record the drop. This is "racing"/successive halving over cells, which is fine for exploratory cells and forbidden for tier 1 (plan §6: never drop only an unsuccessful condition).
- **Two-stage prompt admission**: run 4 prompts × 1 seed × all tier-1 cells first (16 runs per family, ~10 h); use it only to (i) fix harness defects (the ledger lists 13 defects that only real runs found), (ii) estimate per-condition wall time for the admission calculation (plan S7 O7.1 uses p90 + 20%), (iii) check that outcomes are not degenerate (all-fail or all-pass makes the study uninformative; if so, adjust prompt difficulty *before* preregistration and say so). No tuning of prompts, thresholds or rubrics from these outcomes afterwards.
- **Anytime curves are free**: every candidate's H status and Q are logged, so "best-of-first-k" and "per-round" curves (§7) come from the ledger without extra runs.

---

## 4. Preregistration for an agent study

### 4.1 What to freeze (with the hash each item already has or needs)

| Item | Freeze as | Exists today? (ledger/plan) |
|---|---|---|
| Prompt texts and IDs per family (8–10 each) | file hash in `config/pilot_v*.json` | `heldout_v1.jsonl` is a *draft*; freeze needs the rubric hash and admission estimate (ledger T19) |
| Initial-scene policy and generation seeds | recorded in pilot lock | yes (seeds `[11,22,33]`, eval seed `20261004`) |
| Condition definitions (flag vectors), incl. new M, A×k, leave-one-out | `ConditionConfig` serialised + hash | A–F yes; new cells need code |
| Model IDs, effort, temperature/sampling, per-role output caps, price table | `config/models.lock.json` hash | yes (DEC-3) |
| Caps (wall, worker-s, candidates, debug depth, rounds, US$) | `config/policy.yaml` hash | yes |
| Prompts/templates of every role and the judge rubric | prompt file hashes | yes; **plus a leakage audit** (§4.6) |
| Visual rubric V, thresholds, ROIs, exposure criterion, amendments 1–2 ratified | rubric hash + calibration version | pending X1/DEC-7/8 |
| Hard-gate profiles per family (`test_profile` registry), tolerances | schema/export hash | pipe only today |
| Capture profile per family (cameras, times, labels, resolution) | profile hash | fixed nine-frame today |
| Unity template, package pins, runtime lock, GPU/driver | `template_sha256`, `runtime.lock.json` | yes |
| Asset catalogue versions and licences for any third-party assets | catalogue hash | none admitted today |
| Analysis code and the exact statistics to run | `analyze_pilot()` version hash + this document | `report.py` planned (S8 O8.2) |
| Human-rating protocol (rater count, blinding, instructions, subset selection rule) | document hash | U6 booking template exists |

### 4.2 What the preregistration document must state

1. **Hypotheses with direction and a minimal effect of interest**, e.g. H1: B > A on H-valid-on-replay rate by ≥0.2 (feedback); H2: D > B×k at matched worker-minutes (structure beats retry); H3: F > M at equal evidence and caps (decomposition beats a monolithic context); H4: F−V < F on lighting/shadow prompts (vision is necessary for photometric defects; the ledger notes lighting repair "needs vision feedback"); H5: cap-bound rate increases A→F and quality-per-worker-minute is non-monotone (cost side). State which are confirmatory (one) and which exploratory.
2. **Primary and secondary outcomes** exactly as computed by `analyze_pilot()`, denominators = all started runs (plan §6).
3. **The statistical plan** of §3 (unit, estimators, intervals, the one confirmatory test, interim rule).
4. **Run-handling rules**: infrastructure failures (`UNITY_LICENSE_ERROR`, `WORKER_LOST`, `ARTIFACT_STORE_UNAVAILABLE`) are re-run once and both attempts logged; agent-caused failures (`UNITY_COMPILE_ERROR`, `UNITY_TEST_FAILURE`, `BUDGET_EXHAUSTED`, `REPLAY_FAILURE`) count as outcomes. Operator interventions are counted under "human effort" and disqualify "autonomous" acceptance (plan §6).
5. **Fallback designs chosen now**: if admission estimates exceed capacity, drop to the first 5 (or 6) prompt IDs per family for *all* cells, never a condition (plan §6); if a family's builder is not ready by week 3, run the single-family design and say so; if X1 is not closed, primary outcome is option (b) of §2.5.
6. **Deviation policy**: any change after the first outcome creates a new study version; results from before and after are reported separately (plan S8 O8.3 already says calibration changes "define a future experiment version").
7. **Judge policy**: which model family judges, whether the judge is the same family as the generator, the swap-order rule, and the human-calibration acceptance threshold (§5.3).

### 4.3 Where and how to register

A timestamped, immutable record: an OSF preregistration or a Zenodo deposit of the lock files and this document, *or* at minimum a signed git tag on the repository with the pilot lock, pushed before the first outcome, plus the hash printed in the paper. Venues do not require it, but it converts "we did not tune" from an assertion into evidence.

### 4.4 Preregister the burn-in boundary

State explicitly which runs are burn-in (harness debugging, cold/warm timing, degenerate-prompt check) and that none of them enter any table. The ledger shows why: 13 defects were found only by real runs (stage2 map §8). A burn-in phase that is declared is a strength; one that is discovered is a confound.

### 4.5 Fallback designs for the single-worker risk

Capacity is the dominant risk. Preregister: (i) the core matrix; (ii) the reduced matrix (fewer prompts, same cells); (iii) the order in which tier-2 cells are abandoned (tier 3 → 2×2 → leave-one-out; never M or the retry baseline).

### 4.6 Prompt-leakage audit (DEC-9)

Add a test that fails if any role prompt, few-shot example or template contains the numeric constants of any fixture, seeded defect or hard-gate target (20.0 m, 20.5 m, 4.0, 1.5, 800, z18, z21 …) other than through the typed `GoalSpec` the goal compiler produced from the *user* prompt. Publish the audit output as part of the preregistration. Without this, "evidence-driven repair" is not defensible (PM report slide 12: "Scientific confounding — Evolution prompt leaks hidden target constants").

---

## 5. LLM/VLM-as-judge validity

### 5.1 How the three Nature papers validated their judges (what the sources say)

- **The AI Scientist** (paper1, "The Automated Reviewer" and Methods): an automated reviewer (o4-mini in the Nature version) following NeurIPS reviewer guidelines, "an ensemble of five reviews, followed by a meta-review in which the model acts as an area chair". Validation: benchmarked against human decisions on ICLR OpenReview data, "comparable balanced accuracy with humans (69% versus 66%)" and "a higher F1 score compared with inter-human group agreement (0.62 versus 0.49) in the NeurIPS 2021 consistency experiment". Then the external test: three manuscripts submitted to a real ICLR 2025 workshop under blind review with IRB and organiser consent; one scored 6.33 (6, 7, 6), above the acceptance threshold; the paper itself notes "workshops have much higher acceptance rates than main conferences (for example, 70% … versus 32%)". Lesson: validate the judge against a *human-labelled external dataset* with the same decision type, then expose a sample to real human judgement.
- **Co-Scientist** (paper2, "Scaling test-time compute…", "…impactful results for experts", "Methods: Ranking agent", "Supplementary Note" summaries in text): the primary metric is an **Elo auto-evaluation** from the tournament. Validation was layered: (i) a small expert study on 11 goals — Co-Scientist "received an average preference rank of 2.36, and novelty and impact ratings of 3.64 and 3.09 (out of 5)"; "these evaluations reflect subjective expert assessments, not objective ground truth"; expert preferences "appear to be concordant with relative Elo ratings"; (ii) **four LLM judges from different providers** (o3-mini, o1-preview, Gemini 2.0 Pro, Gemini Flash Thinking) all preferred Co-Scientist; (iii) **anchoring on an external benchmark with ground truth** (GPQA): Evolution agent precision 70.9% → 75.4%; Meta-review AUC for predicting a correct solution 0.521 → 0.597 (constructed set) and 0.629 → 0.634 (GPQA diamond); (iv) a **negative-control dataset** of published ideas that "should be rated as non-novel": without search the novelty score was 6.14/10, with search 2.38/10. The paper also states "No statistical methods were used to predetermine sample sizes" and "Owing to the small scale of these evaluations, further studies are necessary for any reliable conclusions." Lesson: a system's own Elo is a *process* metric; anchor it with ground truth where it exists, with humans on a subset, with other judges, and with negative controls.
- **Robin** (paper3, Methods "Ranking"/"Ablation", Extended Data Fig. 4): the judge (Claude 3.7 Sonnet) is a **different family from the generator** (o4-mini). Ranking uses pairwise comparisons (round robin for ≤25 items, 300 random pairs above) fitted with a **Bradley–Terry–Luce model**; "position bias in the pairwise comparisons is addressed by utilizing a highly distributed tournament paired with the BTL model, rather than relying on simple win–loss tallies, which are highly susceptible to positional bias". The judge prompt was *generated from expert pairwise preferences*. Validation: "an average of 7.25 of its top 10 hypotheses matching those in the experts' top 10 … more than double that expected from random selection"; intra-rater consistency 88% (judge) vs 61% (experts) on identical pairs. Ablations: 50 wild-type vs 50 ablated proposals in a head-to-head LLM-judged tournament with a 10,000-permutation test; a scientist "blinded to the source" checked hallucinated references on 10 random proposals per arm; Finch vs base model run "in triplicate", mean ± s.e.m. Lesson: cross-family judge, pairwise + BTL, expert-derived rubric, measured concordance and repeatability, blinded human spot checks.

### 5.2 Known judge biases to control (web-verified this session)

- **Position bias**: Wang et al., "Large Language Models are not Fair Evaluators" ([ACL 2024](https://aclanthology.org/2024.acl-long.511)): rankings "can be easily hacked by simply altering their order of appearance"; remedies are Balanced Position Calibration (aggregate over both orders) and Multiple Evidence Calibration (evidence before score). SceneLab already runs one reversed repeat in the tournament; the ledger records that a real run exposed that the reversed repeat "did not actually swap the sides shown to the judge" (defect 8, fixed) — a reminder to *test* the swap.
- **Self-preference bias**: Panickssery, Bowman & Feng, "LLM Evaluators Recognize and Favor Their Own Generations" ([NeurIPS 2024](https://papers.nips.cc/paper_files/paper/2024/hash/7f1f0218e45f5414c79c0679633e47bc-Abstract-Conference.html)) — self-recognition causally raises self-preference; Wataoka et al., "Self-Preference Bias in LLM-as-a-Judge" ([arXiv:2410.21819](https://arxiv.org/pdf/2410.21819)) — explained by lower perplexity/familiarity. SceneLab's judge and generator are the same DeepSeek family today (PM slide 3), so the critic and ranker are structurally exposed. The fix is a second family for the judge roles in at least the confirmatory analysis, or at minimum a tier-3 judge-swap robustness check.
- **Verbosity/length and self-consistency**: Zheng et al. (MT-Bench; cited by Robin ref. 55). For image judgement, the SceneLab analogue is "more frames cited → higher sufficiency"; keep the frame set fixed per profile.

### 5.3 SceneLab judge-validation protocol (what to run and report)

1. **Calibration set per family**: ≥36 bundles (12 acceptable variants, 12 photometric defects incl. ±3.5 EV exposure, 12 geometric/placement/motion defects), captured on real Unity, blinded and order-randomised. Pipe already has 12. Human effort: 2–3 raters × ~3 min per bundle ≈ 2 h per rater per family.
2. **Inter-rater reliability**: **Krippendorff's α (ordinal)** across raters for each rubric axis and for the binary accept decision; Cohen's κ for pairs. Conventional reading (Krippendorff; recalled, high confidence): α ≥ 0.80 reliable, 0.667 ≤ α < 0.80 tentative, below that the rubric is not usable and must be revised *as a new calibration version* before any outcome. Report the human–human α and the VLM–human α side by side; the VLM is "calibrated" when VLM–human agreement is within the human–human band (the AI Scientist's framing: judge vs inter-human agreement).
3. **Ground-truth anchoring**: for every byte-computable property (§6), compute the VLM's sensitivity/specificity for detecting the defect classes the metrics define (short pipe, dark entry, collision, floating prop, missing shadow). This is the GPQA-style anchor Co-Scientist used: the judge is tested on items with known answers.
4. **Negative controls**: include scenes that fool the numeric gate (exposure-shifted scenes, flat-lit scenes) and scenes that fool the VLM (visually pleasing but H-failing). Report both failure directions.
5. **Repeatability**: re-judge 20% of bundles with identical input; report the decision-flip rate and ordinal drift (the ledger observed one flip and up-to-one-point drift on repeat). Robin reported 88% judge vs 61% human intra-rater consistency; report ours.
6. **Position consistency** in pairwise ranking: always both orders; report the fraction of pairs where the verdict depends on order; fit **BTL** (as Robin) or Elo (as Co-Scientist) on the comparison graph rather than win tallies; exclude order-inconsistent pairs from strength estimates or down-weight them.
7. **Cross-family agreement**: judge a 48-bundle subset with the second model family; report κ between judges and whether any tier-1 conclusion changes when the judge is swapped.
8. **Decision authority is layered and fixed**: hard gates H from bytes decide validity; V (numeric + VLM + human-calibrated rubric) decides visual acceptance; VLM scores alone never accept and never override H (plan *Global constraints*: "LLM judgments never override deterministic hard gates").

### 5.4 Human preference study (soft quality)

Blinded pairwise comparisons between conditions on the final replay's nine-frame contact sheet (and a 10 s clip if motion is in the prompt), both orders, ≥2 raters, on a balanced preregistered subset (e.g., 6 prompts × 2 families × all tier-1 pairs ≈ 72 pairs ≈ 1 h per rater). Fit BTL per family; report rater agreement (α) and the correlation of human BTL strength with the system's Q and with H-valid rate. Co-Scientist's expert study was 11 goals; ours can be comparable in size and should be described with the same modesty.

---

## 6. Metrics for 3D scene correctness computable from bytes

All metrics below are computed by non-model code from telemetry, hierarchy reports, masks and EXR frames that the worker already emits (or will emit after the per-family capture/telemetry profile extension, stage2 map §10.2). Confidence tags refer to the Unity API facts, not to the metric design, which is **[inference]** throughout.

| Metric | Definition (per run, per replay seed) | Unity hook / data | Confidence and caveats |
|---|---|---|---|
| **Collision count and penetration depth over time** | Number of distinct non-support contact pairs per fixed step (0.02 s); max and time-integrated penetration; fraction of steps in penetration | `OnCollisionStay` → `Collision.contacts[i].separation` (negative = penetration); or `Physics.ComputePenetration(colA, posA, rotA, colB, posB, rotB, out dir, out dist)` for pairs of interest; already excludes `GroundSupport`/wheel contacts | High (API recalled; `separation` semantics standard). Existing gate: `wall_contact_count == 0`, max penetration ≤ 0.01 m. |
| **Clearance** | Min over time of signed distance between robot envelope and obstacle colliders; sampled conservative envelope as today | `Collider.ClosestPoint` / `Physics.OverlapSphere`; capsule envelope sampling | High. Existing gate ≥ 0.05 m. |
| **Out-of-bounds** | Any object's `Collider.bounds` (or `Renderer.bounds`) outside the family's room/yard AABB at any sampled time; robot leaves navigable region | hierarchy report + per-step bounds | High. |
| **Object-on-support (resting)** | After settle time T_s (e.g., 2 s): downward raycast from bounds-min finds a `Support`-tagged collider with gap ≤ 1 cm; body sleeping or ‖v‖ < 0.01 m/s; vertical drift over last 1 s < 1 mm. Classes: resting / floating (gap > ε) / sunk (penetration) / fell (Δy < −h) / tipped (up-vector angle > θ) | `Physics.Raycast`, `Rigidbody.IsSleeping()`, `Rigidbody.linearVelocity` (Unity 6 renamed `velocity` → `linearVelocity`; web-verified) | High for API; thresholds are design choices to preregister. |
| **Spatial-relation satisfaction** | For each typed constraint from `GoalSpec`: left-of/right-of (camera-frame x of centres with margin), near (surface distance via `ClosestPoint` < d scaled by sizes), on (support test with B as support), facing (angle between A.forward and (B−A) < θ), inside (AABB containment), between, aligned. Report satisfied/total per run | hierarchy report with world AABBs/OBBs and forward vectors; camera matrices in `frames.json` | High for geometry; **requires** `GoalSpec.Constraint` to accept per-object relations (today restricted to global hard-gate metrics, limitations.md) — engineering precondition. |
| **Visibility of required objects per camera** | Label-mask pixel count per (object, camera, time) ≥ p px and not clipped at the frame border; optional frustum pre-check | existing object masks; `GeometryUtility.CalculateFrustumPlanes` + `TestPlanesAABB` | High. Masks already handle occlusion (builder v2 occlusion-aware masks). |
| **Shadow-consistency** (the research question's "do the shadows still make sense in motion") | **(a) Caster/receiver presence**: every required object has `Renderer.shadowCastingMode ≠ Off`, the relevant light has `shadows ≠ None`, and the URP asset's shadow distance ≥ object distance. **(b) Differential shadow mask**: capture each frame twice, shadows on/off (toggle `Light.shadows`), identical camera/exposure; per-pixel linear ratio EXR_on/EXR_off < 1−τ marks shadowed pixels (exposure-invariant by construction). **(c) Geometric prediction**: project the caster's collider AABB along the light direction (directional: −`light.transform.forward`; point/spot: per-object light-to-object vector) onto the support plane and into the camera; IoU(predicted footprint, detected mask) ≥ τ₂. **(d) Direction consistency**: ground-plane vector from object base centroid to shadow centroid should align with the horizontal light direction (angle error < θ) and be the same for all casters under one directional light. **(e) Temporal**: IoU per frame t ∈ {0,10,20}; shadow centroid displacement ≈ object displacement; a lit object (mask luminance above threshold) with no detected shadow is a flag. **(f) Luminance ratio** shadow-region/adjacent-unshadowed-region in the masked EXR as a continuous score | `Light.shadows`, `Renderer.shadowCastingMode`, `Light.transform.forward`, URP asset shadow settings; existing linear EXR + masks + camera matrices | APIs high confidence; metric design is **[inference]**. Cost: a second capture pass per frame (≈ +9 renders per job; warm capture is ≈30 s so expect +10–20 s). Validate against the human-rated calibration set before use as a gate; use as a *soft* metric first. |
| **Navigation success / arrival time** | Waypoint controller (today): reach z ≥ target within T; NavMesh robot (new wheeled family): `NavMeshAgent.pathStatus == PathComplete`, `remainingDistance ≤ stoppingDistance` → arrival time; path-length ratio vs straight line; replans; stuck time (speed < ε for > t s) | `NavMeshAgent` fields; runtime NavMesh bake via AI Navigation package (`NavMeshSurface.BuildNavMesh()`) in batch mode | API names high; runtime baking in batch mode medium-high (recalled, not run). Determinism of NavMesh paths across replays should be measured. |
| **Humanoid foot-sliding / fall detection** | **Foot-skating ratio** (GMD definition, web-verified): fraction of frames where a foot moves > 2.5 cm horizontally while its height < 5 cm; report the time window used (consecutive frames). **Fall**: pelvis height < 0.5 × standing height or torso up-vector angle > 60° for > 0.5 s. Floor penetration: foot y < −ε | `Animator.GetBoneTransform(HumanBodyBones.LeftFoot/RightFoot/Hips)` per fixed step | Metric definition sourced ([GMD, arXiv:2305.12577](https://arxiv.org/pdf/2305.12577)); Unity hook high. |
| **Physics stability** | At episode end: fraction of bodies sleeping; max ‖v‖ among props; position jitter std over last 1 s; "explosion" flag (any ‖v‖ > 20 m/s or NaN); **replay determinism**: hash of telemetry for two runs of the same seed, reported as identical/not | telemetry rows; Unity Physics setting "Enable Enhanced Determinism" ("Simulation in the scene is consistent regardless the actors present, provided that the game inserts the actors in a deterministic order", Unity 6.3 manual, fetched) | High. Note the setting guarantees order-independence, not run-to-run identity in so many words; **measure** replay determinism rather than assume it (plan: "Unity PhysX determinism across runs … has never [been] measured"). |
| **Frame time** | Mean/p95 `Time.unscaledDeltaTime` during the PlayMode episode on the fixed hardware; count of frames > 33 ms | PlayMode telemetry | High for API; medium as a *construct*: editor batch-mode frame time is not player frame time. Report as "editor PlayMode on RTX 3060 Laptop", and only compare across conditions within that setting. |
| **Soft: VLM prompt adherence, robot visibility, composition, material** | Ordinal 1–5 with cited frames (existing rubric) | VLM port | Valid only after §5.3 calibration; report with human α. |
| **Soft: human preference** | BTL strength per condition from blinded pairs (§5.4) | raters | — |

Aggregation: per candidate → per replay seed → per run (all three seeds must pass for "valid"); per prompt block (mean over seeds) → per condition. Every metric states its denominator.

---

## 7. Cost and efficiency reporting

1. **Quality per unit of compute**: H-valid-on-replay rate per worker-hour and per US$; mean Q of the selected candidate per worker-minute; report capped and uncapped observed usage (plan §6).
2. **Pareto frontier plot** (Kapoor et al.): x = worker-minutes (primary) or US$ (secondary), y = H-valid rate (or Q); one point per condition per family with block-bootstrap bars; the retry baseline B×k drawn as a curve over k so the structured conditions can be read against "just sample more".
3. **Test-time scaling curves** (Co-Scientist, Fig. 2a: average Elo of top-10 and best Elo over ten temporal buckets): from the ledger, plot best-so-far Q and P(any H-pass) versus (a) number of candidate executions k, (b) exploration round r, (c) cumulative worker-minutes, per condition. These come at zero extra cost because every candidate's Q and H are logged. State the same caveat Co-Scientist does: Q is the system's own ranker score; anchor with H (byte-computed) and the human subset.
4. **Cap-bound rate** per condition and which cap bound (`BUDGET_EXHAUSTED` names it). This is the honest companion to "equal caps".
5. **Interaction-behaviour counts** (plan §6): candidates, debug depth, rounds, searches, comparisons, critic disagreements, meta-review actions; parent→child metric deltas paired by lineage. These are the raw material of the failure-mode taxonomy (Figure 3 in §10.4).
6. **Human effort** in minutes per run and per family (calibration, interventions), alongside compute, as Co-Scientist reported expert time (<1 h to set the goal, ~3 h review).

---

## 8. Reproducibility bundles and release

**Bundle contents per run** (extend the existing `export-bundle`/`verify-bundle`, which already verifies offline with zero model calls — stage2 map §10.1): pilot lock (all hashes of §4.1); run/candidate/job ledgers; per-call model I/O with provider version strings (credentials redacted; the release verifier already checks for credential-shaped strings); SceneSpec snapshots and patches with lineage; raw frames (PNG + linear EXR + masks) for every executed candidate and replay, or at minimum for the selected candidate and all replays plus a content-addressed index of the rest; telemetry CSV; hierarchy reports; hard-gate recomputation output; V reports; human rating sheets (anonymised) and the agreement computation; `analyze_pilot()` output with a test that recomputation from raw rows equals every table/figure value (plan S8 O8.2).

**Storage reality**: raw evidence retention is 14 days on a local store with no off-machine copy (stage2 map §6). A 200-run campaign with nine 1280×720 PNG+EXR+mask triplets per job and ~10 jobs per run is on the order of hundreds of GB; decide (DEC-13) on an off-machine store before the campaign and preregister which raw artefacts are retained in full.

**Third-party assets**: the Unity Asset Store EULA restricts reproducing/distributing assets outside an embedded game or interactive-media product (web-verified: Unity support pages and EULA excerpts; wording varies by version). So bundles must **not** redistribute Asset Store files; ship asset IDs, versions and hashes plus a fetch-and-verify script. **[inference]** For the released benchmark families, prefer owned primitives or CC0 assets so the whole artefact is redistributable; use Asset Store assets only in a non-released "realism" variant, if at all.

**What venues expect** (verified this session unless noted): NeurIPS 2025 requires the paper checklist (reproducibility, ethics), encourages code/data in supplementary; the Datasets & Benchmarks track adds single-blind review, mandatory dataset/benchmark code, persistent public hosting and **Croissant metadata** ([CFP](https://neurips.cc/Conferences/2025/CallForDatasetsBenchmarks), [blog](https://blog.neurips.cc/2025/12/05/neurips-datasets-benchmarks-track-from-art-to-science-in-ai-evaluations/)). RA-L encourages video, data repositories and code links, which do not count against the page limit ([RA-L information for authors](https://www.ieee-ras.org/publications/ra-l/ra-l-information-for-authors/)). AAMAS lists reproducibility among its review criteria and encourages code/data supplements ([AAMAS 2026 submission instructions](https://cyprusconferences.org/aamas2026/?p=244295)). Across all: seeds, model IDs, prompts, hashes and a one-command verifier are what a reviewer can actually check.

---

## 9. Threats to validity (to list explicitly in the paper)

1. **Single model family for generation and (today) judging** → self-preference and correlated errors (§5.2). Mitigation: second-family judge for confirmatory analysis; tier-3 judge swap; report κ between judges.
2. **Single hardware/OS/driver and one Unity seat** → timings and frame-time metrics are not portable; two-worker isolation never tested. Mitigation: report worker-minutes not wall as the compute axis; publish the runtime lock.
3. **Benchmark leakage** → (a) DEC-9 target constants in prompts; (b) held-out prompts are "variations of that one task" (stage2 map §4); (c) the planner may have memorised the pipe fixture through calibration runs. Mitigation: leakage audit (§4.6); two genuinely new families; prompt freeze before outcomes; report pipe results separately as "development family".
4. **Judge bias and uncalibrated V** → §5; report human–human and VLM–human α; keep H as primary.
5. **Prompt-family narrowness** → 2 families × 8–10 prompts is not "general scene generation". State the claim as "within these families".
6. **Successive-ablation confounding** → ladder deltas are not isolated causal effects (plan §6); tier-2 leave-one-out and the 2×2 address the two largest interactions only.
7. **Model drift and nondeterminism** → provider updates mid-study; sampling noise even at fixed settings. Mitigation: per-call version strings, interleaved scheduling, seeds; treat a detected version change as a deviation.
8. **Construct validity of "acceptance"** → H and V thresholds are engineering choices ("not results attributed to the papers", plan). Report sensitivity of conclusions to the main thresholds (clearance, penetration, luminance ratios) in the appendix.
9. **Operator in the loop** → licence/runtime interventions; count and disclose; no manually edited scene counts as autonomous.
10. **Small n / few clusters** → §3; no significance claims beyond the one preregistered contrast; intervals labelled exploratory.
11. **Cap truncation asymmetry** → F is projected to hit the 60-min cap more often than A (§10.2); report cap-bound rate and consider raising the cap *equally* for all cells.
12. **Survivorship in anytime curves** → "best-of-first-k" curves condition on candidates that executed; report with k-coverage.

---

## 10. Recommendation

### 10.1 Stage 3 experimental matrix

**Families (2 new + 1 regression):** F1 indoor room with a wheeled robot (NavMesh navigation among placed props; lights with specified positions); F2 outdoor yard with a humanoid (or wheeled) robot under a sun light (shadows, uneven support, out-of-bounds). F0 pipe is kept only as a 4-prompt regression set to connect to Stage 2 results. **[inference]** Two robot types across two environments satisfies the brief ("humanoid or wheeled robots … indoor rooms or outdoor environments") without doubling the builder work.

**Core (tier 1, confirmatory):** 2 families × 8 prompts × 2 generation seeds × {A, B, D, F} = **128 runs**. Stretch to 10 prompts × 3 seeds (240 runs) only if the burn-in shows per-run wall time ≤ 30 min on average.

**Controls (tier 2, one family — the one with the larger tier-1 effect, chosen by a preregistered rule, e.g. F2):** 8 prompts × 1 seed × {M, B×k, F−S, F−E, F−V, D−V} = **48 runs**. C and E are run as part of the 2×2/leave-one-out set where they coincide (C = B+V), otherwise dropped to tier 3.

**Judge validation:** 36 calibration bundles per family (captured once, ~3 h worker time total), 2–3 raters; 72 blinded preference pairs; second-family judge on 48 bundles.

**Burn-in (declared, not reported):** ~30 runs (4 prompts × tier-1 cells × 1 seed per family) + pipe regression.

**Total worker demand:** core 128 runs ≈ 77 h; tier 2 48 runs ≈ 30 h; burn-in ≈ 15 h; calibration captures ≈ 3 h; +20% contingency → **≈150 worker-hours**. At 20 attended h/week (the realistic figure for a laptop that also hosts the services, stage2 map §9) that is **7.5 weeks**; with an unattended overnight scheduler (the `scenelab scheduler`/`worker` daemon is an "intended future command") at 40–50 h/week it is **3–4 weeks**, leaving the rest of a 10-week window for builder work, calibration and writing. The 360-run full A–F × 10 × 3 × 2 design (≈220 h) does not fit and should not be attempted.

### 10.2 Time and cost per run (derived from measured timings)

Model: wall ≈ Σ jobs × (job_s + 15 s grace) + calls × ~50 s (the four real runs give 41–71 s per call at `effort=max`; `run-r1-D`: 51.0 min = 10 jobs + 34 calls fits this model).

| Condition | Editor jobs | Model calls (approx.) | Warm (70 s/job) | Cold (150 s/job) | At timeout (165 s/job) |
|---|---|---|---|---|---|
| A / B (1 initial + ≤2 debug + 3 replays) | 6 | 10–14 | **≈18 min** | ≈26 min | ≈28 min |
| C (B + one vision trajectory) | 6 | ~16 | ≈22 min | ≈30 min | ≈31 min |
| D / E (12 candidates + 3 replays) | 15 | ~40 | **≈55 min** | ≈75 min | ≈78 min |
| F (12 candidates, 3 vision trajectories/candidate, meta-review, 3 replays) | 15 | ~70 | **≈80 min** | ≈100 min | ≈103 min |
| B×4 retry baseline (compute-matched to D) | 15 | ~30 | ≈46 min | ≈66 min | ≈70 min |
| M (monolithic, same candidate cap) | ≤15 | ~30–40 | ≈40–55 min | — | — |

Implications **[inference]**: (i) under the current 60-min cap, D/E hit the cap at cold timings and F hits it even warm, so F will typically execute fewer than 12 candidates — the experiment compares *cap-truncated* F against complete A/B. Either raise the wall cap to 90–100 min for every cell (equal caps preserved; campaign hours rise ~25%) or lower the candidate cap to 8–9 for every cell. Preregister the choice. (ii) Warm persistent workspaces are worth ~30% of campaign time; the warm/cold state must be controlled (§2.4). (iii) Average ≈ 35–40 min per run across tier-1 cells is the planning figure used above.

**Inference cost:** observed US$0.06–0.19 per run on DeepSeek V4 Flash; assume US$0.40 mean for heavier F/M runs and ≈US$0.30 per run for a second-family vision judge → **≈US$120–180 for ~200 runs**, against a US$2,000 cap envelope. Human time: ≈2–3 h per rater for calibration, ≈1 h for preference pairs, per family.

### 10.3 Calendar (one worker, 10 weeks; compress to 6 by dropping the stretch and tier 3)

| Weeks | Work | Gate |
|---|---|---|
| 1–2 | Close X1 for pipe (raters), ratify amendments, leakage audit, `test_profile`/capture-profile registries, F1/F2 builders and gates, shadow differential capture, second-family judge adapter | Reference scenes for F1/F2 pass H on real Unity |
| 3 | Burn-in (declared), per-condition timing, cap decision, calibration captures, human rating sessions, α computed | **Preregistration signed** (hashes, hypotheses, matrix, fallback) |
| 4–7 | Tier-1 blocks interleaved across families and conditions; interim at 50% for harness sanity; streaming analysis on complete blocks | All tier-1 blocks complete or explicitly not-run |
| 7–8 | Tier-2 cells with Bayesian futility monitoring; preference pairs; judge swap subset | Tier-2 ledger frozen |
| 9 | `analyze_pilot()` recomputation equality test, bundles, off-machine archive, independent clean-clone replay (X5) | Report tables = raw rows |
| 10 | Letter + appendix; release manifest | Submission |

### 10.4 Reporting template (4-page letter + appendix)

**Main text (4 pages):**
- Fig. 1: system and the cell map (ladder rungs A/B/D/F plus M and B×k on one diagram, with what each agent sees).
- **Table 1 — Primary outcomes at equal caps**, rows = condition, column groups = family (F1, F2), cells = H-valid-on-replay k/n; first-pass H k/n; repair efficacy (fraction of H-failing initial candidates repaired, with metric deltas); worker-min (median, p90); US$; cap-bound rate. Below each family: paired Δ vs A and vs M with block-bootstrap 90% interval and Bayesian P(Δ>0); the single preregistered confirmatory contrast marked.
- Fig. 2: Pareto (H-valid rate vs worker-minutes) with the B×k curve, and the anytime curve (best-so-far Q / P(H-pass) vs executions) per condition.
- Fig. 3: single-agent failure-mode taxonomy (e.g., no execution feedback → cannot repair; no vision → photometric defects undetected; no branching → stuck on one lineage; monolithic context → constraint forgetting/lost goal, as in ledger defect 12; no meta-review → acts on an unreliable critic) with counts per condition from the interaction ledger and one real example each.
- Fig. 4: qualitative before/after panel for one F1 and one F2 prompt (shadow-mask IoU and penetration traces across t = 0/10/20 s).
- Half a column: judge validity numbers (human–human α, VLM–human α, swap-consistency, judge-swap κ) and the threats list in compressed form.

**Appendix:** preregistration (hashes, hypotheses, fallback decisions and which were triggered); prompt texts; cell definitions; per-prompt × seed × condition outcome grid (the plan's "display the blocks" rule); tier-2 tables; the 2×2; calibration confusion matrices and agreement tables; threshold sensitivity; full cost tables (capped/uncapped, tokens, calls); bundle index and verification instructions; deviations log.

### 10.5 Venues (page limits verified this session unless marked; what they value)

| Venue | Format / limit | What they value | Fit [inference] |
|---|---|---|---|
| **IEEE RA-L** | 6 pages incl. figures and references; up to 2 extra at US$175/page, hard cap 8; year-round, first decision ≤3 months; video/code links encouraged ([RA-L info](https://www.ieee-ras.org/publications/ra-l/ra-l-information-for-authors/), [checklist](https://www.ieee-ras.org/publications/ra-l/final-submission-checklist/)) | Robotics relevance, reproducible experiments, physical grounding | **Best fit for a "letter"** if robots/physics/navigation metrics are central; the ICRA/IROS presentation option adds visibility. |
| **ICRA 2026 / IROS** | ICRA 2026: 8 pages total incl. references (changed from 2025's 6+n) ([ICRA 2026](https://2026.ieee-icra.org/contribute/final-paper-submission-instructions/)); IROS typically similar (not verified) | Same as RA-L; simulation-for-robotics tracks exist | Good; deadlines fixed (Sept/March cycles). |
| **AAMAS 2026** | Full: 8 pages + unlimited references; extended abstract: 2 pages + refs; criteria include soundness and **reproducibility** ([AAMAS 2026](https://cyprusconferences.org/aamas2026/?p=244295)) | The multi-agent *coordination* argument, ablations of roles | Strong fit for the "why multi-agent" framing; less interested in Unity specifics. |
| **AAAI** | AAAI-25 pattern: 7 pages + references, +2 purchasable at US$300/page ([AAAI-25](https://aaai.org/?p=90402)); AAAI-26 not verified | Broad AI; agent systems track | Possible; competitive. |
| **NeurIPS (main or Datasets & Benchmarks)** | 9 content pages; D&B: same template, single-blind, code + dataset mandatory, Croissant metadata ([CFP](https://neurips.cc/Conferences/2025/CallForPapers), [D&B](https://neurips.cc/Conferences/2025/CallForDatasetsBenchmarks)) | D&B wants a reusable benchmark with rigorous evaluation | Fit only if the benchmark families + harness + judge-calibration set are released as the contribution. |
| **IEEE CoG 2026** | Full technical papers 8 pages incl. references and appendices ([CoG 2026 CFP](https://cog2026.fdi.ucm.es/cfp.html)) | Games technology, PCG, agent-based content generation | Good fit for the Unity/PCG angle; smaller audience. |
| **CVPR / ECCV workshops** | Workshop-specific; e.g., one CVPR 2026 workshop: 8 pages + references ([example](https://vislab.ece.ucr.edu/Biometrics2026/paper_submission.php)); some accept 4-page short papers | 3D scene generation, embodied AI | Fit for the scene-correctness metrics; weaker on multi-agent methodology. |
| **ICLR workshops** | Workshop-specific (commonly 4–9 pages; not verified); ICLR main text 9 pages ([author guide](https://www.iclr.cc/Conferences/2026/AuthorGuide)) | Agents/LLM-judge methodology; fast turnaround | Good for an early version (the AI Scientist's own venue was an ICLR workshop). |
| **ACM TOG / I3D, SIGGRAPH Asia technical communications, Eurographics short** | TOG no fixed limit; I3D via PACM CGIT; SIGGRAPH Asia TCs / EG short papers ~4 pages (recalled, not verified) | Rendering/graphics novelty | Weak fit unless the shadow-consistency metric becomes a graphics contribution. |
| **AIIDE / FDG** | ~8 pages (recalled, not verified) | Game AI, PCG | Alternative to CoG. |

**[inference] Recommendation:** target **RA-L** (letter format, year-round, 6+2 pages, video/code links) with ICRA/IROS presentation as the primary; **AAMAS** full paper as the alternative if the "why multi-agent" ablations dominate the story; an **ICLR/CVPR workshop** 4–8-page version as an early, low-risk outlet while the full campaign completes.

---

## 11. Open questions for the Stage 3 planner

1. Will X1 (two raters, amendments, exposure criterion) close before week 3? If not, option (b) of §2.5 becomes the primary outcome by default.
2. Raise the wall cap to 90–100 min for all cells or lower the candidate cap? (§10.2; affects campaign hours by ~25%.)
3. Which second model family (vision-capable) for the judge, at what cost, and does it also judge the pipe calibration set so the two families are comparable?
4. Can the scheduler daemon run unattended overnight on the laptop (thermal/power/sleep settings in DEC-6; Defender exclusions)? This single decision halves the calendar.
5. Off-machine storage for raw frames (DEC-13) before the campaign starts; which artefacts are retained in full.
6. Does `GoalSpec.Constraint` get per-object spatial relations and per-family gate profiles in time for preregistration (precondition for §6 metrics)?
7. Will the shadow differential render (shadows on/off capture) fit inside the 165 s job timeout with the new families' asset load?
8. Whether to run Unity "Enable Enhanced Determinism" on, and to measure replay determinism explicitly before relying on three-seed replay for H.
9. Is the independent clean-clone replayer (X5) available in week 9?

---

## 12. Web sources consulted in this session

- Miller, "Adding Error Bars to Evals" — https://arxiv.org/pdf/2411.00640
- Kapoor et al., "AI Agents That Matter" — https://arxiv.org/html/2407.01502v1 ; project page https://agents.cs.princeton.edu/
- Wang et al., "Large Language Models are not Fair Evaluators" — https://aclanthology.org/2024.acl-long.511
- Panickssery et al., "LLM Evaluators Recognize and Favor Their Own Generations" — https://papers.nips.cc/paper_files/paper/2024/hash/7f1f0218e45f5414c79c0679633e47bc-Abstract-Conference.html
- Wataoka et al., "Self-Preference Bias in LLM-as-a-Judge" — https://arxiv.org/pdf/2410.21819
- GMD foot-skating ratio — https://arxiv.org/pdf/2305.12577 ; OmniControl https://arxiv.org/pdf/2310.08580
- Unity 6.3 Physics settings reference (Enhanced Determinism wording) — https://docs.unity.com/en-us/engine/6000.3/manual/unity-editor/editor-settings-reference/comp-manager-group/class-physics-manager
- Unity 6 `Rigidbody.linearVelocity` rename — https://uhiyama-lab.com/en/notes/unity/unity6-api-migration-guide/
- Unity Asset Store EULA restrictions — https://support.unity.com/hc/en-us/articles/34387186019988-Can-I-use-assets-from-the-Asset-Store-with-other-engines ; https://forum.unity.com/threads/where-does-asset-store-eula-specifically-allow-sharing-with-others-who-have-licenses.582505/
- RA-L — https://www.ieee-ras.org/publications/ra-l/ra-l-information-for-authors/ ; https://www.ieee-ras.org/publications/ra-l/final-submission-checklist/
- ICRA 2026 — https://2026.ieee-icra.org/contribute/final-paper-submission-instructions/ ; ICRA 2025 (6+n) https://2025.ieee-icra.org/contribute/final-paper-submission-instructions/
- AAMAS 2026 — https://cyprusconferences.org/aamas2026/?p=244295
- AAAI-25 — https://aaai.org/?p=90402 ; AAAI-26 instructions page (limit not visible) https://aaai.org/conference/aaai/aaai-26/submission-instructions/
- NeurIPS 2025 — https://neurips.cc/Conferences/2025/CallForPapers ; https://neurips.cc/Conferences/2025/CallForDatasetsBenchmarks ; https://blog.neurips.cc/2025/12/05/neurips-datasets-benchmarks-track-from-art-to-science-in-ai-evaluations/
- IEEE CoG 2026 — https://cog2026.fdi.ucm.es/cfp.html
- CVPR 2026 workshop example — https://vislab.ece.ucr.edu/Biometrics2026/paper_submission.php ; ICLR 2026 author guide https://www.iclr.cc/Conferences/2026/AuthorGuide

Power, Wilcoxon-floor, McNemar and Bayesian numbers in §3 were computed in this session with a standalone Python script (normal approximations, Connor's McNemar formula, Beta-Binomial Monte Carlo); the per-run timing model in §10.2 is derived from the measured 149.98 s cold / 70.22 s warm job times and the four real runs in `scenelab_evidence_summary.json`.
