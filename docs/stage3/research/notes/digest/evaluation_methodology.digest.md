# DIGEST — evaluation_methodology.md (Stage 3 evaluation design on one RTX 3060 laptop)

Source: `notes/evaluation_methodology.md` (~9.2k words, 12 sections). Tags: **[inf]** = note author's inference/design choice; **[web]** = web-verified in that session; **[recalled]** = not verified. Section pointers like (§3.2) refer to the full note.

**Bottom line [inf]:** Stage 3 is **throughput-bound** (one editor, 17–60+ min/run) and **validity-bound** (uncalibrated V, DEC-9 leakage, single judge family), **not money-bound**. Recommend: 2 new families × 8 prompts × 2 seeds × {A,B,D,F} = 128 confirmatory runs + 48 single-family control runs (M, B×k, leave-one-outs, D−V); primary outcome = H-valid on all 3 replays; ≈150 worker-h; target RA-L.

---

## 1. Binding facts (§1)
| Fact | Source | Consequence |
|---|---|---|
| Editor job (build+EditMode+PlayMode+9-frame capture) **149.98 s cold / 70.22 s warm**; `job_timeout_s=165`, 15 s grace; 3 replays reserved @180 s | plan §0.1/§3 DEC-2; stage2 map §6 | Wall time binds; warm workspaces ~halve run time |
| Per-run caps: 12 candidates, ≤2 debug descendants/root, 3 exploration rounds, 60 min wall, US$10, 45 Unity worker-min incl. replay, 2 concurrent model calls | plan *Global constraints* | D/E/F cap-bound; "equal cap" ≠ "equal spend" |
| Real runs (jobs/calls/US$/min): `run-r1-D` 10/34/0.188/**51.0**; `r5-F-lighting` 5/17/0.127/20.8; `r6-F-motion` 6/19/0.122/28.2; `r3-geometry` 5/7/0.057/17.4 | `scenelab_evidence_summary.json` | Model latency ≈40–70 s/call at `effort=max` (derived); spend = cents/run |
| DeepSeek V4 Flash US$0.30/M in, US$1.20/M out; US$10 cap ≈ ~100 worst-case calls | plan §3 | 2nd (vision) judge family affordable; ledger it |
| Engineering A/B: 12 runs/condition, 12 matched blocks; first-pass H 6/12 vs 6/12; hard-failing runs fixed **0/6 (A) vs 6/6 (B)**; cost US$0.170 vs US$0.397; formal "repaired" 0/0 (V uncalibrated) | PM slide 7 | Template for reporting: paired blocks, k/n, cost alongside |
| V uncalibrated: no human rated the 12 blinded bundles; interim rule makes every critic caveat a blocking disagreement; luminance ratios exposure-invariant (±3.5 EV scenes pass) | PM slides 8, 13 (X1); ledger T11; limitations.md | V-based primary must wait for X1 or be redefined (§2.5) |
| **DEC-9**: evolution prompt contains seeded-defect target constants | PM slides 8, 12, 15 | Leakage audit mandatory in prereg |
| One DeepSeek family for all roles; no significance / cross-task generalisation claims; 3 replay seeds ≠ reliability estimate | PM slide 3 | Self-preference bias live; keep statistical stance |
| Plan stance: paired prompt/replicate diffs, descriptive, block-resampled exploratory CIs, no significance, report B−A…F−E with cost; successive ablations ≠ isolated causal effect; preregistered 5-prompt fallback; "never drop only an expensive or unsuccessful condition" | plan §6 | Stage 3 adds controls, confirmatory/exploratory split, judge validation |
| Hard gates are "the family's, not the prompt's" (`evaluate_hard_gates` ignores compiled goal); 9 frames, 3 cameras, mask ids, telemetry columns fixed in contracts | limitations.md; stage2 map §4, §10.2 | New metrics need `test_profile` registry + per-family capture profiles (engineering precondition) |

## 2. Design: ladder vs cells (§2)
**Ladder** (plan §6): A compile-only repair no exec feedback; B +rich exec feedback; C +1 vision trajectory; D +branching/tournament; E +targeted search; F +3 vision trajectories + meta-review. Answers marginal B−A…F−E only. **Cannot answer (§2.1):**
1. Why multi-agent: A vs F conflates *feedback* with *role decomposition*; missing fair single-agent control (one agent, one context, all evidence).
2. Structure vs more sampling: Kapoor et al. "AI Agents That Matter" (TMLR 2025, arXiv:2407.01502) — simple retry/warming/escalation matched or beat complex agents on HumanEval at lower cost; "all agent evaluation must control for cost"; Pareto frontiers. Reviewers will ask for Retry baseline (A/B restarted k times, best-of-k by H).
3. Interactions: branching without critic = random search; vision critic's value depends on branching.

**Components** (independent booleans in `ConditionConfig`; feasibility [inf], stage2 map §5): X exec feedback, V vision critic, T branching/tournament, S search, E ensemble/meta-review, **R role decomposition (new)**. Full 2^6 = 64 cells infeasible.

**Cell tiers (§2.2)**
| Tier | Cells | Question | Cost |
|---|---|---|---|
| 1 Confirmatory (both families) | **A, B, D, F** | B−A feedback; D−B exploration+critic; F−D independent critics+meta-review, at equal caps | dropping C, E saves 2/6 ladder budget |
| 2 Single-agent controls (1 family, 1 seed) | **M** monolithic (one agent/context, all evidence, same caps, iterate to same candidate cap); **A×k / B×k** retry, k s.t. worker-min ≈ D median | F vs M = decomposition at equal evidence; D vs B×k = structure vs sampling | M ≈ D wall; B×k ≈ k×B |
| 2 Leave-one-out from F | F−S, F−E (one critic, no meta-review), F−V (functional critic only) | marginal value in presence of others | ≈ F each |
| 2 2×2 vision×branching | B(0,0), C(1,0), D−V(0,1), D(1,1) | expected large interaction; only D−V new | +1 cell |
| 3 Exploratory | E, 2nd-family judge swap, F with mixed-family ensemble | robustness to judge/model family | optional |

**Cut order [inf]:** tier 3 → 2×2 → leave-one-out; **never cut M or retry baseline.**

**Equal-budget units (§2.3)**
| Unit | Binds? | Use |
|---|---|---|
| Wall time (incl. queue, latency, jobs) | yes, 60 min | primary cap; report cap-bound rate |
| Unity worker-min (`unity_worker_s`) | yes for D–F, 45 min | primary compute-matched Pareto axis; hardware-portable |
| Candidate executions (excl. replay) | policy cap 12 | retry matched here (k·(1+debug) ≈ D executions); Co-Scientist analogue "generation time buckets" |
| Tokens | no | cross-provider comparability |
| Dollars | no | report (Kapoor); unstable across time/providers |
| Model calls per role | policy | interaction diagnostics |
Primary phrasing [inf]: "at equal caps (60 min wall, 45 worker-min, 12 candidates, US$10)"; secondary "at matched worker-minutes (D vs B×k)"; always show capped and uncapped usage.

**Blocking (§2.4):** inherit randomised condition order within prompt×seed block, eval seed `20261004`, identical prompts/initial-scene/gen seeds, caches cleared/warmed identically, same final assessor + 3 replays. Add: interleave families/conditions in time; complete blocks before next; analyse complete blocks only (plan S7 O7.4); warm/cold is a nuisance variable (same warmed snapshot, or record per job); record provider model version strings/headers per call (silent change = deviation).

**Primary outcome while V uncalibrated (§2.5) — decide before outcomes:**
- (a) close X1 for pipe; primary there = accepted (H ∧ frozen V on 3 replays); new families = H-valid on all 3 replays + blinded human rating subset; VLM secondary.
- (b) primary = H-valid-on-replay for all families; V+humans secondary.
- **Recommend (b)** for main table (byte-computed, verifiable), (a) in appendix. Each family needs its own V calibration set (stage2 map §10.3).

## 3. Small-n statistics (§3)
- **Unit = prompt block** (cluster). Miller "Adding Error Bars to Evals" (arXiv:2411.00640): clustered SEs (example adjustment ~3×); paired differences; overlapping error bars is wrong test. 10 prompts → 10 clusters; fallback → 5.
- **Report per family per contrast (B−A, D−B, F−D, F−A, F−M, D−B×k) (§3.2):**
  1. Paired per-prompt diff of proportions + cluster bootstrap percentile interval (under-covers at ≤10 clusters → label exploratory; confirmatory: wild cluster bootstrap [Cameron, Gelbach & Miller 2008, recalled high] or t-interval on 10 paired block means, df=9).
  2. Beta-Binomial posteriors (flat priors), 95% CrI, P(Δ>0). Examples: 9/30 vs 18/30 → Δ 0.28, CrI [0.04, 0.50], P=0.99 (if independent); 3/10 vs 6/10 (prompt unit) → Δ 0.26, CrI [−0.14, 0.60], P=0.90. Report cluster-level. Hierarchical (prompt random intercept) poorly identified at 10 prompts.
  3. Effect sizes: risk difference (Wilson/Newcombe), risk ratio, Cohen's h, Cliff's δ (ordinal VLM/human), median per-prompt delta (near/mid ratio, penetration depth, arrival time).
  4. Secondary: exact sign / Wilcoxon on per-prompt diffs. Min two-sided p = 2/2^n: **n=5 → 0.0625 (never <0.05); n=6 → 0.031; n=8 → 0.0078; n=10 → 0.0020**. 10/10 → p 0.002; 9/10 → 0.021; 8/10 → 0.11. Ties drop out.
- **Power (§3.3; α 0.05 two-sided, power 0.80, computed):** 30% vs 60%: ≈42/arm pooled formula (≈21 by arcsine, h=0.61; quote conservative); 30/arm independent → power ≈0.65; with ICC m=3: ρ0.3 → n_eff≈19, power 0.45; ρ0.5 → 15, 0.37; ρ0.8 → 11.5, 0.30. McNemar p10=0, p01=0.30 → ≈24 pairs (the 0/6 vs 6/6 case); p10=0.10, p01=0.40 → ≈41 pairs.
- **Rule:** 30-pt difference needs ~20–40 paired blocks to be confirmatory; 8–10 blocks give ±0.3 CrI, confirmatory only if near-deterministic. **Spend runs on prompts (and a 2nd family), not a 3rd seed.**
- **Multiplicity (§3.4):** one primary contrast + one primary metric — recommend **F vs M, H-valid-on-replay, pooled across 2 families (16–20 blocks)**. Rest = estimation, no asterisks. Secondary for ordinal tournament outcomes: Robin-style permutation test (10,000 perms, one-tailed).
- **Sequential (§3.5):** tier 1 fixed n, one interim at 50% blocks, O'Brien–Fleming (α₁≈0.005, final ≈0.048; recalled med-high); futility if P(Δ>0.1)<0.10; interim realistically for harness bugs. Exploratory tiers: Bayesian monitoring after each block; drop cell if P(|Δ|<0.05)>0.9 after ≥4 blocks (racing; forbidden for tier 1). **Two-stage admission:** 4 prompts × 1 seed × tier-1 cells (16 runs/family, ~10 h) only to fix harness defects (ledger: 13 defects only real runs found), estimate wall time (S7 O7.1 p90 + 20%), check non-degeneracy (adjust difficulty *before* prereg, disclose). No later tuning. Anytime curves free from ledger.

## 4. Preregistration (§4)
**Freeze list (§4.1):** prompts per family (8–10; `config/pilot_v*.json`; `heldout_v1.jsonl` only draft, needs rubric hash + admission estimate, ledger T19); initial-scene policy + seeds `[11,22,33]`, eval seed `20261004` (exists); `ConditionConfig` hashes (A–F exist; M/A×k/LOO need code); `config/models.lock.json` (DEC-3, exists); `config/policy.yaml` caps (exists); role prompt/template + judge rubric hashes + leakage audit; V rubric/thresholds/ROIs/exposure criterion, amendments 1–2 (pending X1/DEC-7/8); per-family `test_profile` registry (pipe only); capture profile per family (fixed 9-frame today); `template_sha256`, `runtime.lock.json` (exists); asset catalogue + licences (none admitted); `analyze_pilot()` hash (`report.py` planned, S8 O8.2); human-rating protocol (U6 template exists).

**Prereg must state (§4.2):**
- Hypotheses w/ min effect: **H1** B > A on H-valid-on-replay by ≥0.2; **H2** D > B×k at matched worker-min; **H3** F > M at equal evidence/caps; **H4** F−V < F on lighting/shadow prompts (ledger: lighting repair "needs vision feedback"); **H5** cap-bound rate rises A→F and quality-per-worker-min non-monotone. One confirmatory, rest exploratory.
- Outcomes as computed by `analyze_pilot()`; denominator = all started runs.
- Run handling: infra failures (`UNITY_LICENSE_ERROR`, `WORKER_LOST`, `ARTIFACT_STORE_UNAVAILABLE`) re-run once, both logged; agent failures (`UNITY_COMPILE_ERROR`, `UNITY_TEST_FAILURE`, `BUDGET_EXHAUSTED`, `REPLAY_FAILURE`) are outcomes; operator interventions = human effort, disqualify "autonomous".
- Fallbacks: first 5–6 prompt IDs per family for all cells (never drop a condition); builder not ready by week 3 → single-family design; X1 not closed → option (b).
- Deviation → new study version, reported separately (S8 O8.3).
- Judge policy: family, same-family-as-generator?, swap-order rule, human-calibration threshold.
**Register (§4.3):** OSF prereg or Zenodo deposit, or at minimum signed git tag pushed before first outcome; hash printed in paper. **Burn-in declared (§4.4)**; none enters tables. **Capacity fallbacks (§4.5)**: core → reduced (fewer prompts, same cells) → tier-2 abandonment order.
**Leakage audit (§4.6, DEC-9):** test fails if any role prompt/few-shot/template contains fixture/defect/gate constants (20.0 m, 20.5 m, 4.0, 1.5, 800, z18, z21 …) except via typed `GoalSpec` compiled from user prompt; publish output with prereg (PM slide 12).

## 5. Judge validity (§5)
**From Nature papers (§5.1):**
- **AI Scientist:** automated reviewer (o4-mini), NeurIPS guidelines, 5-review ensemble + area-chair meta-review; vs ICLR OpenReview humans balanced accuracy 69% vs 66%; F1 0.62 vs inter-human 0.49 (NeurIPS 2021 consistency expt); 3 manuscripts to ICLR 2025 workshop (IRB + organiser consent), one scored 6.33 (6,7,6); workshop vs main acceptance ~70% vs 32%. Lesson: validate vs human-labelled external data, then real human exposure.
- **Co-Scientist:** primary = tournament Elo; 11-goal expert study: avg preference rank 2.36, novelty 3.64, impact 3.09 (/5), "subjective … not objective ground truth", concordant with Elo; 4 cross-provider LLM judges (o3-mini, o1-preview, Gemini 2.0 Pro, Gemini Flash Thinking) all preferred it; GPQA anchor: Evolution precision 70.9→75.4%; meta-review AUC 0.521→0.597 (constructed), 0.629→0.634 (GPQA diamond); negative control novelty 6.14→2.38/10 with search; no sample-size predetermination; "small scale". Lesson: Elo is a process metric; anchor with ground truth, humans, other judges, negative controls.
- **Robin:** judge Claude 3.7 Sonnet ≠ generator o4-mini; pairwise round robin ≤25 items, 300 random pairs above; **BTL** fit to counter position bias; judge prompt derived from expert pairwise preferences; 7.25/10 top-10 overlap with experts (>2× random); intra-rater 88% judge vs 61% experts; ablation 50 vs 50 proposals, 10,000-perm test; blinded scientist checked hallucinated refs on 10/arm; Finch vs base in triplicate, mean ± s.e.m.
**Biases [web] (§5.2):** position (Wang et al. ACL 2024 — Balanced Position Calibration, Multiple Evidence Calibration; SceneLab defect 8: reversed repeat didn't actually swap sides → *test the swap*); self-preference (Panickssery et al. NeurIPS 2024; Wataoka et al. arXiv:2410.21819, perplexity/familiarity) — same DeepSeek family today → second-family judge for confirmatory or tier-3 swap; verbosity (Zheng MT-Bench) → image analogue "more frames cited"; fix frame set per profile.
**Protocol (§5.3):**
1. Calibration set per family **≥36 bundles** (12 acceptable, 12 photometric incl. ±3.5 EV, 12 geometric/placement/motion), real Unity, blinded, randomised; pipe has 12. 2–3 raters × ~3 min ≈ 2 h/rater/family.
2. Krippendorff's α (ordinal) per axis + binary accept; Cohen's κ pairs. α ≥0.80 reliable, 0.667–0.80 tentative, below → revise as new calibration version (recalled high). VLM "calibrated" when VLM–human within human–human band.
3. Ground-truth anchoring: VLM sensitivity/specificity on byte-computable defect classes (short pipe, dark entry, collision, floating prop, missing shadow).
4. Negative controls both directions (exposure-shifted/flat-lit fool numeric gate; pretty-but-H-failing fool VLM).
5. Repeatability: re-judge 20%; flip rate + ordinal drift (ledger saw one flip, ≤1-pt drift).
6. Pairwise both orders; order-dependence fraction; BTL/Elo not win tallies; exclude/down-weight inconsistent pairs.
7. Cross-family: 48-bundle subset with 2nd family; κ; do tier-1 conclusions change?
8. Layered authority: H decides validity; V decides visual acceptance; VLM never accepts alone or overrides H.
**Human preference (§5.4):** blinded pairwise on final replay 9-frame contact sheet (+10 s clip if motion), both orders, ≥2 raters; e.g. 6 prompts × 2 families × tier-1 pairs ≈ **72 pairs ≈ 1 h/rater**; BTL per family; α; correlate with Q and H-valid rate.

## 6. Byte-computable metrics (§6; metric design all [inf], confidence refers to API)
| Metric | Definition | Hook | Conf. |
|---|---|---|---|
| Collision/penetration | non-support contact pairs per 0.02 s step; max + time-integrated penetration; % steps penetrating | `Collision.contacts[i].separation` (<0 = penetration) or `Physics.ComputePenetration`; excludes `GroundSupport`/wheels | High (recalled). Existing gate `wall_contact_count==0`, max pen ≤0.01 m |
| Clearance | min signed distance robot envelope↔obstacles | `Collider.ClosestPoint`, `Physics.OverlapSphere`, capsule sampling | High; gate ≥0.05 m |
| Out-of-bounds | `Collider/Renderer.bounds` outside family AABB; robot leaves navigable region | hierarchy + per-step bounds | High |
| Object-on-support | after T_s≈2 s: downward ray from bounds-min hits `Support` with gap ≤1 cm; sleeping or ‖v‖<0.01 m/s; drift <1 mm over 1 s. Classes resting/floating/sunk/fell (Δy<−h)/tipped (>θ) | `Physics.Raycast`, `Rigidbody.IsSleeping()`, `Rigidbody.linearVelocity` (Unity 6 rename **[web]**) | High API; thresholds preregistered |
| Spatial-relation satisfaction | per `GoalSpec` constraint: left/right-of, near (<d scaled), on, facing (<θ), inside, between, aligned; satisfied/total | hierarchy AABB/OBB + forward; camera matrices `frames.json` | High; **precondition: `GoalSpec.Constraint` must accept per-object relations** (today global only) |
| Visibility per camera | mask pixels ≥ p, not border-clipped; optional frustum check | masks (occlusion-aware, builder v2); `GeometryUtility.CalculateFrustumPlanes`/`TestPlanesAABB` | High |
| **Shadow consistency** | (a) caster/receiver presence: `shadowCastingMode≠Off`, `Light.shadows≠None`, URP shadow distance ≥ object distance; (b) differential mask: capture shadows on/off, EXR_on/EXR_off < 1−τ (exposure-invariant); (c) project collider AABB along light dir (directional −`transform.forward`; point/spot per-object vector), IoU(pred, mask) ≥ τ₂; (d) base→shadow centroid aligns with horizontal light dir (<θ), same across casters; (e) temporal IoU at t∈{0,10,20}, shadow displacement ≈ object displacement, lit object w/o shadow flagged; (f) shadow/adjacent luminance ratio | `Light.shadows`, `Renderer.shadowCastingMode`, URP settings, EXR+masks+matrices | API high. Cost ≈+9 renders/job, warm capture ≈30 s → +10–20 s. Soft metric first; validate on calibration set |
| Navigation | waypoint: z ≥ target within T; NavMesh: `pathStatus==PathComplete`, `remainingDistance ≤ stoppingDistance`, arrival time, path-length ratio, replans, stuck time | `NavMeshAgent`; runtime `NavMeshSurface.BuildNavMesh()` (AI Navigation) in batch mode | Names high; batch bake med-high (recalled, not run); measure path determinism |
| Humanoid foot-slide / fall | foot-skating ratio (GMD, arXiv:2305.12577 **[web]**): frames where foot moves >2.5 cm horizontally while height <5 cm; fall: pelvis <0.5× standing or torso >60° for >0.5 s; foot y<−ε | `Animator.GetBoneTransform(HumanBodyBones.*)` | High |
| Physics stability | % sleeping; max prop ‖v‖; jitter std last 1 s; explosion (‖v‖>20 m/s or NaN); replay determinism = telemetry hash equality | telemetry; "Enable Enhanced Determinism" (Unity 6.3 manual **[web]**: consistent regardless of actors if inserted in deterministic order) | High; setting ≠ run-to-run identity → **measure** (never measured) |
| Frame time | mean/p95 `Time.unscaledDeltaTime`; frames >33 ms | PlayMode telemetry | API high; construct medium (editor batch ≠ player) |
| Soft VLM | ordinal 1–5 with cited frames | VLM port | only after §5.3 |
| Soft human | BTL strength | raters | — |
Aggregation: candidate → replay seed → run (all 3 seeds pass = valid) → prompt block mean → condition; always state denominator.

## 7. Cost reporting (§7)
1. H-valid rate per worker-h and per US$; mean selected Q per worker-min; capped + uncapped. 2. Pareto (x worker-min primary / US$ secondary; y H-valid or Q), block-bootstrap bars, B×k as curve over k. 3. Test-time scaling curves (Co-Scientist Fig. 2a style): best-so-far Q and P(any H-pass) vs executions k, round r, cumulative worker-min; Q is self-ranker → anchor with H + humans. 4. Cap-bound rate + which cap (`BUDGET_EXHAUSTED`). 5. Interaction counts (candidates, debug depth, rounds, searches, comparisons, critic disagreements, meta-review actions; lineage-paired parent→child deltas) → failure taxonomy. 6. Human effort min/run/family (Co-Scientist: <1 h goal, ~3 h review).

## 8. Reproducibility (§8)
- Bundle: extend `export-bundle`/`verify-bundle` (offline, zero model calls): all §4.1 hashes, ledgers, per-call I/O + provider version strings (credentials redacted; verifier checks), SceneSpec snapshots/patches + lineage, raw frames (PNG + linear EXR + masks) for all candidates/replays or at minimum selected + replays + content-addressed index, telemetry CSV, hierarchy, gate recomputation, V reports, anonymised rating sheets + agreement, `analyze_pilot()` output with recompute-equality test (S8 O8.2).
- **Storage:** raw retention 14 days local, no off-machine copy (stage2 map §6); 200 runs × ~10 jobs × 9 1280×720 PNG+EXR+mask ≈ hundreds of GB → **DEC-13** off-machine store before campaign.
- **Assets [web]:** Asset Store EULA restricts redistribution outside embedded game/interactive product (wording varies by version) → ship IDs, versions, hashes + fetch-and-verify script. [inf] Released families use owned primitives or CC0; Asset Store only in non-released "realism" variant.
- **Venue expectations [web]:** NeurIPS 2025 checklist; D&B single-blind, code+data mandatory, persistent hosting, Croissant metadata; RA-L video/data/code links don't count toward pages; AAMAS reviews reproducibility.

## 9. Threats to validity (§9)
1 single model family gen+judge → 2nd-family judge, tier-3 swap, κ; 2 single hardware/OS/seat, two-worker isolation untested → worker-min axis, publish runtime lock; 3 leakage: DEC-9, held-out prompts are "variations of that one task", planner memorised pipe → audit, 2 new families, freeze, pipe = "development family"; 4 judge bias/uncalibrated V → keep H primary; 5 narrow families → claim "within these families"; 6 successive-ablation confounding → LOO + 2×2 cover two largest interactions only; 7 model drift/nondeterminism → version strings, interleaving; 8 construct validity of thresholds → appendix sensitivity (clearance, penetration, luminance); 9 operator in loop → disclose, no manual edits count as autonomous; 10 small n → one preregistered contrast; 11 cap truncation asymmetry → cap-bound rate, raise cap equally; 12 survivorship in anytime curves → report k-coverage.

## 10. Recommendation (§10)
**Matrix (§10.1):** F1 indoor room + wheeled robot (NavMesh, props, specified light positions); F2 outdoor yard + humanoid (or wheeled) under sun (shadows, uneven support, OOB); F0 pipe = 4-prompt regression only.
- Tier 1: 2 × 8 prompts × 2 seeds × {A,B,D,F} = **128 runs**; stretch 10×3 (240) only if burn-in mean ≤30 min/run.
- Tier 2 (one family chosen by preregistered rule, e.g. larger tier-1 effect, e.g. F2): 8 × 1 × {M, B×k, F−S, F−E, F−V, D−V} = **48 runs**; C/E only where they coincide, else tier 3.
- Judge validation: 36 bundles/family (~3 h worker total), 2–3 raters, 72 preference pairs, 2nd-family judge on 48.
- Burn-in ~30 runs + pipe regression (not reported).
- **Worker demand:** 77 h + 30 h + 15 h + 3 h + 20% → **≈150 worker-h**; at 20 attended h/wk → **7.5 weeks**; unattended overnight scheduler (intended future command) 40–50 h/wk → **3–4 weeks**. Full A–F × 10 × 3 × 2 = 360 runs ≈220 h: **do not attempt**.

**Timing model (§10.2):** wall ≈ Σjobs×(job_s+15 s) + calls×~50 s (observed 41–71 s/call; fits r1-D).
| Cond | Jobs | Calls | Warm | Cold | Timeout |
|---|---|---|---|---|---|
| A/B (1+≤2 debug+3 replays) | 6 | 10–14 | ≈18 | ≈26 | ≈28 min |
| C | 6 | ~16 | ≈22 | ≈30 | ≈31 |
| D/E (12 cand + 3 replays) | 15 | ~40 | ≈55 | ≈75 | ≈78 |
| F | 15 | ~70 | ≈80 | ≈100 | ≈103 |
| B×4 retry | 15 | ~30 | ≈46 | ≈66 | ≈70 |
| M | ≤15 | ~30–40 | ≈40–55 | — | — |
[inf] Under 60-min cap D/E hit cap cold, **F hits it even warm** → cap-truncated F vs complete A/B. Option: raise wall cap to **90–100 min for all cells** (+~25% campaign hours) or lower candidate cap to **8–9 for all**; preregister. Warm workspaces worth ~30% of campaign time. Planning mean ≈35–40 min/run.
**Cost:** observed US$0.06–0.19/run; assume US$0.40 heavy F/M + ≈US$0.30/run 2nd-family vision judge → **≈US$120–180 for ~200 runs** vs US$2,000 cap envelope. Human: 2–3 h/rater calibration + ≈1 h pairs, per family.

**Calendar (§10.3; 10 weeks, compress to 6 by dropping stretch + tier 3)**
| Wk | Work | Gate |
|---|---|---|
| 1–2 | Close X1 for pipe, ratify amendments, leakage audit, `test_profile`/capture registries, F1/F2 builders+gates, shadow differential capture, 2nd-family judge adapter | F1/F2 reference scenes pass H on real Unity |
| 3 | Burn-in, timing, cap decision, calibration captures, rating sessions, α | **Preregistration signed** |
| 4–7 | Tier-1 interleaved; 50% interim (harness sanity); streaming analysis | tier-1 complete/explicitly not-run |
| 7–8 | Tier-2 w/ Bayesian futility; preference pairs; judge swap | tier-2 ledger frozen |
| 9 | recompute-equality test, bundles, off-machine archive, clean-clone replay (X5) | tables = raw rows |
| 10 | letter + appendix; release manifest | submission |

**Reporting template (§10.4):** Fig 1 system + cell map (A/B/D/F + M + B×k, what each agent sees). **Table 1** rows = condition, column groups F1/F2: H-valid-on-replay k/n, first-pass H k/n, repair efficacy (+metric deltas), worker-min median/p90, US$, cap-bound rate; paired Δ vs A and vs M with block-bootstrap **90%** interval + P(Δ>0); confirmatory contrast marked. Fig 2 Pareto with B×k curve + anytime curves. Fig 3 failure taxonomy (no exec feedback → can't repair; no vision → photometric defects missed; no branching → stuck lineage; monolithic → constraint forgetting/lost goal (ledger defect 12); no meta-review → acts on unreliable critic) with counts + one real example each. Fig 4 before/after F1 & F2 (shadow-mask IoU, penetration traces t=0/10/20 s). Half column: judge validity (α human–human, VLM–human, swap consistency, judge-swap κ) + threats. Appendix: prereg + triggered fallbacks, prompts, cells, per-prompt×seed×condition grid, tier-2, 2×2, confusion/agreement tables, threshold sensitivity, cost tables, bundle index, deviations log.

**Venues (§10.5)**
| Venue | Limit (status) | Fit [inf] |
|---|---|---|
| **IEEE RA-L** | 6 pp incl. refs, +2 at US$175/p, hard cap 8; year-round; first decision ≤3 months; video/code links [web] | **Primary** (+ICRA/IROS presentation option) |
| ICRA 2026 | 8 pp total incl. refs (2025 was 6+n) [web]; IROS similar (not verified) | Good; fixed Sept/March cycles |
| AAMAS 2026 | 8 pp + unlimited refs; ext. abstract 2 pp + refs; reproducibility criterion [web] | **Alternative** if "why multi-agent" dominates |
| AAAI | AAAI-25: 7 pp + refs, +2 at US$300/p [web]; AAAI-26 not verified | Possible, competitive |
| NeurIPS main/D&B | 9 content pp; D&B single-blind, code+data, Croissant [web] | Only if benchmark+harness+calibration set released |
| IEEE CoG 2026 | 8 pp incl. refs+appendices [web] | Good for Unity/PCG; small audience |
| CVPR/ECCV workshops | workshop-specific; example CVPR 2026 workshop 8 pp + refs [web]; some 4-pp | scene-correctness angle |
| ICLR workshops | commonly 4–9 pp (not verified); ICLR main 9 pp [web] | **Early low-risk outlet** (AI Scientist's venue) |
| TOG/I3D, SIGGRAPH Asia TC, EG short | TC/EG ~4 pp (recalled) | weak unless shadow metric is graphics contribution |
| AIIDE/FDG | ~8 pp (recalled) | alt to CoG |

## 11. Open questions (§11)
1. X1 closed before week 3? If not, option (b) default. 2. Raise wall cap to 90–100 min vs lower candidate cap (~25% hours)? 3. Which vision-capable 2nd judge family, cost, also judge pipe set? 4. Unattended overnight scheduler on laptop (thermal/power/sleep DEC-6; Defender exclusions) — halves calendar. 5. Off-machine storage DEC-13; what retained in full. 6. `GoalSpec.Constraint` per-object relations + per-family gate profiles before prereg? 7. Shadow on/off differential capture within 165 s timeout with new assets? 8. Enhanced Determinism on? measure replay determinism before relying on 3-seed replay. 9. Clean-clone replayer (X5) available week 9?

## 12. Sources (§12)
Miller arXiv:2411.00640; Kapoor arXiv:2407.01502 / agents.cs.princeton.edu; Wang ACL 2024.acl-long.511; Panickssery NeurIPS 2024; Wataoka arXiv:2410.21819; GMD arXiv:2305.12577, OmniControl arXiv:2310.08580; Unity 6.3 Physics manager manual; Unity 6 `linearVelocity` migration guide (uhiyama-lab); Unity support/forum on Asset Store EULA; RA-L info + checklist; ICRA 2026/2025 instructions; AAMAS 2026; AAAI-25/26; NeurIPS 2025 CFP/D&B/blog; CoG 2026 CFP; CVPR 2026 workshop example; ICLR 2026 author guide (full URLs in note §12). §3 numbers computed via standalone Python (normal approx., Connor's McNemar, Beta-Binomial MC); §10.2 timing derived from 149.98/70.22 s and the four real runs.
