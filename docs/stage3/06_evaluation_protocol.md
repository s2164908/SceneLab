# 06 Evaluation protocol

## In plain terms

This file fixes how Stage 3 will be measured, so that nobody can tune the result after seeing it. Every system variant runs on the same tasks under the same limits on engine runs and time, and the scene each one finally chooses is replayed three times in Unity with small random disturbances. Ordinary code, not a language model, then decides whether that scene stays valid while things move. Because the study is small (a few dozen tasks), only two main questions are tested with exact statistics: does letting the agents see the scene in motion help, and does splitting the work across separate agents help compared with one agent following the same steps. Everything else is reported as an estimate with an interval, and the reading of every possible result is written down before any data exist. The study's size is chosen by a fixed rule from how fast the laptop actually runs, the analysis is frozen and published first, and every run is saved as a bundle that anyone can re-check offline.

## In this file

- [Terms used in this file](#terms-used-in-this-file)
- [0. What this protocol answers](#0-what-this-protocol-answers)
- [1. What is assumed, built and tested](#1-what-is-assumed-built-and-tested)
- [2. Experimental matrix, run counts and worker-hours](#2-experimental-matrix-run-counts-and-worker-hours)
- [3. Equal-budget definitions](#3-equal-budget-definitions)
- [4. Outcomes](#4-outcomes)
- [5. Confirmatory contrasts and multiplicity](#5-confirmatory-contrasts-and-multiplicity)
- [6. Statistics for small n](#6-statistics-for-small-n)
- [7. Blocking, randomisation, interleaving and nuisance control](#7-blocking-randomisation-interleaving-and-nuisance-control)
- [8. Preregistration](#8-preregistration)
- [9. Judge validation and human rating](#9-judge-validation-and-human-rating)
- [10. Offline studies, scaling curves and Pareto reporting](#10-offline-studies-scaling-curves-and-pareto-reporting)
- [11. Study 3 protocol](#11-study-3-protocol)
- [12. Failure coding per run (FM and MAST)](#12-failure-coding-per-run-fm-and-mast)
- [13. Reporting templates](#13-reporting-templates)
- [14. Reproducibility bundle and release](#14-reproducibility-bundle-and-release)
- [15. Threats to validity and mitigations](#15-threats-to-validity-and-mitigations)
- [16. Decisions and open items](#16-decisions-and-open-items)

## Terms used in this file

All terms are also in the plan-wide [Glossary](01_research_framing.md#glossary). IDs not listed here are expanded where they first appear.

| Term | Meaning |
|---|---|
| **DVC** (dynamic-valid completion) | Primary outcome: the selected candidate passes every static and dynamic hard gate and scenario obligation on replay seeds [11, 22, 33]; computed by non-model code over all started runs (§4.1) |
| **DVC-heldout**, **DVC-all** | Secondaries: DVC on held-out seeds [44, 55, 66] with wider jitter and a controller swap on seed 66; DVC with any gate demoted by the per-gate acceptance rule (§9.2) put back |
| **Scenario obligations** (OB-MOVE, OB-PROX, OB-LIGHT, OB-SHADOW, OB-ROBOT) | Hard gates compiled from the prompt so a run cannot "repair" a failure by deleting the requested mover, route proximity, light pose, shadow (hard only if validated) or robot setup |
| **GoalSpec** | The compiled, human-reviewed, frozen task specification; `protected_ids` lists objects that may not be removed or have their motion, physics or navigation role changed |
| **Hazard template** | RA's template for writing Track G prompts: layout × robot × motion task × lighting intent × hazards ([05](05_environments_assets_and_benchmarks.md#82-how-track-g-prompts-are-written)) |
| **Study 1, 2, 3a, 3b** | Why multi-agent (confirmatory); how to organise construction agents (descriptive); asset grounding; exemplar retrieval |
| **Track G / Track R** | Study 1 task sets: non-seeded hazard-dense generation prompts (32 at S-full); 16 repair tasks, each a clean scene with one hidden seeded dynamic defect |
| **Block / cell** | A block is one task run once under every cell (experimental condition) of its track; the block is the unit of analysis |
| **MA** | Multi-agent cell: three planners, a functional critic, a vision critic, evolution and a pairwise ranker that fits Bradley–Terry–Luce (BTL) strengths, each in its own language-model context, seeing motion-time evidence |
| **MA-static / MA-verdict / MA-1shot** | MA seeing only t = 0 evidence (C1's comparator); MA seeing static values plus only names and pass/fail of dynamic gates (Track R); MA's best round-0 root replayed without refinement (replay-only). MA, MA-static and MA-verdict form the "MA family" |
| **S\* / S\*-struct** | One free tool-using context with the same 9 tools and evidence, pulled on demand; one context forced through MA's exact workflow (strategies, rounds, pushed critic evidence, stop rule), C2's comparator |
| **A / B×3 / B(k = 1)** | A chain reproducing the information flow of UniGen (a sequential multi-role Unity pipeline; UniGen 2025), seeing only compile errors and failed-gate names; three independent repair chains with full feedback, no vision, no tournament; chain 1 alone (all Track R only) |
| **C1 = H-E; C2 = H-O** | Confirmatory tests: evidence (MA vs MA-static on Track G); organisation (MA vs S\*-struct on all blocks, same sign in both tracks) |
| **H-T, H-SA; PC-R** | Gated second-family tests (MA vs MA-verdict on non-VIS-0 Track R tasks; MA vs S\*); positive control on Track R (MA beats MA-static on lintable and emergent defects, not on VIS-0) |
| **Other hypothesis IDs** | Secondary estimates H-I, H-W, H-L, H-S, H-G, H-R, H-N, H-C, H-K (§5.5); offline hypotheses H-V, H-En, H-Sel, H-J, H-SR2, H-SR3 (§10); Study 2 and 3 hypotheses Q2-H1 to Q2-H5, Q3-H1, Q3-H2 (§2.1, §11). Statements: [01](01_research_framing.md#hypotheses-nulls-and-preregistered-readings) |
| **VIS-0, LINT-spec, LINT-geom, EMERGENT** | Lintability classes: visible at t = 0; catchable by a spec-structure lint; by a geometric or kinematic lint; emerging only from physics or animation |
| **DM1–DM6, LPI** | Dynamic (motion-time) metrics: DM1 shadows (DM1a presence, DM1b ghost shadows, DM1c light bearing), DM2 collisions (DM2a robot–obstacle, DM2b humanoid limb or hand), DM3 navigation (blocked, stuck, arrival), DM4 feet (DM4b foot penetration), DM5 Jackal tip-over, DM6 wheel slip; LPI is light-pose invariance, a transform check ([05](05_environments_assets_and_benchmarks.md#11-motion-time-metric-algorithms)) |
| `St3_INVALIDATES_St2` | Flag on a candidate that passed the static stage (St2) and failed the dynamic stage (St3) |
| **FM1–FM12** | SceneLab failure modes: FM1–FM11 single-agent, FM12 multi-agent information isolation ([04](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy)) |
| **MAST** | Multi-Agent System failure Taxonomy (Cemri et al. 2025); its modes are always written "MAST FM-x.y" so they are never confused with FM1–FM12 |
| **OC1–OC5; OC1-dynamic** | Study 2 organisation metrics: cross-group conflicts, invalidation misses, cost per DVC-valid scene, MAST codes, slopes with object count N; OC1 counted on dynamic gates only |
| **SESOI** | Smallest effect size of interest: ±15 percentage points (pp) for C2 (design judgment) |
| **Prereg-1, Prereg-2** | Preregistrations of Fri 11 Dec 2026 (Study 1) and Fri 8 Jan 2027 (Studies 2–3) |
| **S-plus … S-min/FB5** | The six rungs of the outcome-blind design-size ladder (§2.4) |
| **FB1–FB12; KC1–KC5; CL1–CL4; EXT-0 to EXT-8** | Fallbacks; kill criteria; campaign cut ladder; capacity-triggered extensions, never confirmatory (§8.2; [07](07_work_plan_timeline_and_risks.md#9-fallbacks-cut-ladders-kill-criteria-and-extensions)) |
| **KD1–KD13; OD-1 to OD-20** | Key decisions of the plan ([01](01_research_framing.md#key-decisions-this-file-rests-on)); operator decisions with deadlines ([07](07_work_plan_timeline_and_risks.md#7-operator-decisions-and-deadlines)) |
| **X1–X6** | Stage 2 exit gates: X1 visual assessor V frozen; X2 one accepted repair bundle; X3 cited retrieval in a real run; X4 run-ownership lease; X5 clean-clone replay; X6 protected main ([01](01_research_framing.md#stage-2-entry-preconditions)) |
| **Worker-hour** | One hour of the single Unity worker (an RTX 3060 laptop, one batch job at a time) |
| **OP, E1, E2, RA, RB, RC, RP** | Operator and principal investigator; engineer 1 (backend, agents); engineer 2 (Unity, evidence, evaluation); raters A, B, C (C backup); independent replayer |
| **W0–W17; G0–G8 (with G1a–G1c, G2a, G2b, G3b)** | Plan weeks (W0 = Mon 26 Oct 2026) and dated gates; G2a and G2b are the apartment and yard family gates ([07](07_work_plan_timeline_and_risks.md#52-gates)) |
| **EV** | Exposure value (one EV doubles or halves the light) |

**Model scope.** Every agent role uses the `deepseek-flash` alias, serving **DeepSeek-V4.1-Flash** since 2026-09-10 ([research note](research/notes/gap_single_agent_control.md) §1); every claim is scoped to that model (key decision KD13, model scope, in [01](01_research_framing.md#key-decisions-this-file-rests-on)). Claude Haiku 5.5 is the second model family: offline judging, failure annotation and an optional generator replication.

---

## 0. What this protocol answers

Each row quotes the brief ([research/BRIEF.md](research/BRIEF.md)), names the research question it became ([01](01_research_framing.md#research-questions-rq1rq6)) and points to the test or estimate defined here.

| Brief excerpt (verbatim) | Research question | Test or estimate in this file | Outcome | Section |
|---|---|---|---|---|
| "why using a single agent is insufficient" | RQ4 | C2 (MA vs S\*-struct); estimates H-SA (MA vs S\*), H-W, H-S | DVC; Track R repair | [§5](#5-confirmatory-contrasts-and-multiplicity) |
| "we need to identify the failure modes of a single agent" | RQ4 | FM and MAST coding of every non-DVC run; H-R, H-N | Per-cell failure-code rates; deterministic proxies | [§12](#12-failure-coding-per-run-fm-and-mast), [§4.3](#43-secondary-outcomes-estimates-no-significance-language) |
| "conducting ablation tests for our multi-agent components" | RQ1, RQ4 | C1, H-T, H-I, H-S, H-G; offline studies O1–O8; ablation ledger in [04](04_single_agent_failure_modes_and_ablations.md#52-component-ablation-ledger) | DVC; Track R repair; recall | [§5](#5-confirmatory-contrasts-and-multiplicity), [§10](#10-offline-studies-scaling-curves-and-pareto-reporting) |
| "why we need interactive refinement" | RQ1, RQ4 | H-I (MA vs MA-1shot); anytime curves (O6) | DVC; best-so-far validity | [§5.5](#55-everything-else), [§10](#10-offline-studies-scaling-curves-and-pareto-reporting) |
| "when they are in motion, whether the shadows still make sense or whether there are collisions" | RQ4 | C1 (MA vs MA-static); PC-R; collision gates DM2a/DM2b and LPI inside DVC; shadows only if DM1a is promoted | DVC; Track R repair | [§4](#4-outcomes), [§5](#5-confirmatory-contrasts-and-multiplicity) |
| "organize agents hierarchically to control different objects, while the other is to assign agents by function" | RQ2 | Study 2 (Q2-H1 to Q2-H5) | OC1–OC5 | [§2.1](#21-studies-tracks-and-cells-s-full) |
| "search for suitable models in the Unity Asset Store" | RQ3 | Study 3a (Q3-H1) | Licence-claim accuracy | [§11](#11-study-3-protocol) |
| "learn from templates or existing open-source projects" | RQ3 | Study 3b (Q3-H2) | First-pass validity | [§11](#11-study-3-protocol) |
| "humanoid or wheeled robots, and we can place them in indoor rooms or outdoor environments" | RQ5 | Family × robot strata of Study 1 | DVC by stratum | [§6.3](#63-strata-moderators-sensitivities-interim) |
| "Learn some inspirations from these papers" | RQ1 | Offline studies of each Nature-paper mechanism's fate ([02](02_inspirations_nature_papers.md#54-fate-summary-of-the-29-mechanisms)) | Recall, selection quality | [§10](#10-offline-studies-scaling-curves-and-pareto-reporting) |
| "reaches a conference-letter level report" | RQ6 | Preregistration, reporting templates, verifiable bundles | n/a | [§8](#8-preregistration), [§13](#13-reporting-templates), [§14](#14-reproducibility-bundle-and-release) |

---

## 1. What is assumed, built and tested

- **Assumed from Stage 2** (exit gates X1–X6 assumed closed and audited in W0; X1–X3 are non-blocking and have fallbacks if the audit finds them open, see [01](01_research_framing.md#stage-2-entry-preconditions)): `scenelab benchmark` with a resumable ledger, matched randomised blocks and evaluation seed 20261004; hard gates recomputed from bytes; immutable candidates; three-seed replay; all-run denominators; `export-bundle` and `verify-bundle` (offline re-derivation with zero model calls); per-condition `ConditionConfig` flags ([research note](research/notes/scenelab_stage2_map.md) §1, §10).
- **Built in Stage 3 for evaluation:** an unattended daemon with a daily integrity report; the new cells and replay arms; DVC with obligations; the per-gate acceptance rule; the leakage audit; a lint and kinematic-simulation competitor (offline study O7); `analyze_stage3()`; two preregistrations; rater sessions; failure coding; the release (backlog items S3-B01 to S3-B40 in [07](07_work_plan_timeline_and_risks.md#3-task-backlog-with-acceptance-tests)).
- **Research claims to be tested:** C1 and C2; gated H-T and H-SA; PC-R; secondary estimates (§5.5); offline hypotheses (§10); Study 2 (Q2-H1 to Q2-H5) and Study 3 (Q3-H1, Q3-H2). Statements and null readings are in [01](01_research_framing.md#hypotheses-nulls-and-preregistered-readings).

Two rules run throughout. **No language model contributes to DVC**, so the primary outcome is rater- and judge-independent. **Significance language is used only for C1, C2 and a second family the gatekeeping rule has opened** (§5.4).

---

## 2. Experimental matrix, run counts and worker-hours

### 2.1 Studies, tracks and cells (S-full)

| Study / arm | Tasks | Cells or arms | Hypotheses |
|---|---|---|---|
| **Study 1, Track G** | 32 prompts (of 40 written; 40 at S-plus, 24 at S-min), 16 per family (`apartment_v1` indoor, `street_yard_v1` outdoor), each 8 Clearpath Jackal (wheeled) + 8 kinematic humanoid avatar | MA, MA-static, S\*-struct, S\* (4 runs per block) | C1, C2, H-SA, H-I, H-W |
| **Study 1, Track R** | 16 seeded tasks, 8 per family (6 EMERGENT, 8 LINT, 2 VIS-0) | A, B×3, S\*, S\*-struct, MA, MA-static, MA-verdict (7 per block) | C2, PC-R, H-T, H-S, H-G |
| Replay-only arms | All Study 1 blocks | MA-1shot (G), B(k = 1) (R), DVC-heldout (G cells), execution-matched C1 sensitivity; no model calls | H-I, H-G, sensitivities |
| Prevalence arm | 16 prompts written by RB without the hazard template | One MA-static root, one execution, 3 replays | Reported beside H-E |
| **Study 2** | 3 base prompts × N ∈ {5, 30} objects, `apartment_v1`, Jackal | SC, Fn, Hi, Hy, Hy−inv; Hi-obj at N = 5; 2 extra seeds for Hi, Hy, Hy−inv at N = 30 (51 runs) | Q2-H1 to Q2-H5 |
| **Study 3a / 3b** | 40 asset needs / 24 Track G prompts | 3 arms, 120 proposals, model calls only / 3 arms × 2 roots, 144 builds | Q3-H1 / Q3-H2 |
| Offline O1–O8 | Stored evidence | No new Unity jobs (§10) | Offline hypotheses |

**Study 2** compares organisations of the construction agents: **SC** (single construction context), **Fn** (by function), **Hi** (by object group), **Hi-obj** (one owner per object, N = 5 only), **Hy** (hybrid along Unity's state ownership, with event notifications) and **Hy−inv** (Hy without notifications). Designs are in [03](03_agent_architecture.md#45-study-2-orchestration-protocol); statements of Q2-H1 to Q2-H5 are in [01](01_research_framing.md#study-2-and-study-3-hypotheses-descriptive-or-secondary) and [04](04_single_agent_failure_modes_and_ablations.md#7-hierarchical-vs-functional-vs-hybrid-construction-study-2). Information is equalised, and verification in every organisation is the deterministic gates plus the functional critic and ranker, without the vision critic. **Study 2 is descriptive.** Its single primary estimate (Q2-H1) is OC1-dynamic of Hi vs Hy at N = 30, shown instance by instance (9 paired runs at S-full and S-plus, 3 at S-mid and S-lean, 2 at S-min); a directional sentence is allowed only if every instance agrees in sign. Q2-H2 to Q2-H5 are reported as sign counts and paired differences.

**MA and S\*-struct differ only in context separation and information scoping** (plus critic concurrency, which affects wall clock only); tools, evidence, strategies, rounds, stop rule, caps and model are identical (key decision KD3, the meaning of "multi-agent"). Extensions EXT-0 to EXT-8 (EXT-6 retired) run only if capacity remains, in a preregistered order, and are never confirmatory; first is EXT-0, Claude Haiku 5.5 as generator for MA vs S\*-struct on 16 Track G blocks ([07](07_work_plan_timeline_and_risks.md#95-extensions-capacity-triggered-checked-mon-4-jan-and-fri-15-jan)).

### 2.2 Timing model

Run minutes = jobs × (job seconds + 15 s grace) + serial model-call slots × 50 s (S\* and S\*-struct turns 55 s) ([research note](research/notes/evaluation_methodology.md) §10.2). **Nominal 100 s per job** is a warm new-family job with motion-time capture (85–120 s expected; [05](05_environments_assets_and_benchmarks.md#122-cost-inside-the-editor-job-budget)). **Pessimistic 200 s** adds motion-time capture (11–43 s), a second probe stream and pre-roll (3–6 s) and the snapshot copy to the only real-run fit of ≈ 149 s per job ([research note](research/notes/gap_unity_throughput.md), Bottom line item 2 and §4). Track R runs are costed at 0.75× (shared root, earlier stops). Scripts and outputs are in the design history ([spine v2](research/design_history/spine_v2.md), section S10.4).

| Cell | Jobs (incl. 3 replays) | Serial slots | Min/run @ 100 s | @ 200 s |
|---|---|---|---|---|
| A | 6 | 6 | 16.5 | 26.5 |
| B×3 | 11 | 15 | 33.6 | 51.9 |
| S\* | 11 | 48 turns (cap 60) | 65.1 | 83.4 |
| S\*-struct | 11 | 45 turns (cap 60) | 62.3 | 80.7 |
| MA | 11 | 30 (≈ 40 calls, critics at concurrency 2) | 46.1 | 64.4 |
| MA-static / MA-verdict | 11 | 28 | 44.4 | 62.8 |
| Study 2: SC / Fn / Hi, Hi-obj / Hy / Hy−inv | 11 | 22 / 38 / 33 / 36 / 34 | 39.4 / 52.8 / 48.6 / 51.1 / 49.4 | 57.8 / 71.1 / 66.9 / 69.4 / 67.8 |

A Track G block takes 218 min (4 cells) or 153 min (3 cells) at 100 s per job, 291 or 208 min at 200 s; a Track R block 234 or 324 min. Replay-only extras: MA-1shot 3 jobs per Track G block; DVC-heldout 3 jobs per selected candidate of each carrying Track G cell; B(k = 1) 3 per Track R block; execution-matched C1 ≈ 1.5 per Track G block; prevalence arm 16 × 4 jobs.

### 2.3 Design sizes: runs, demand and test sizes

Demand includes +10% for infrastructure re-runs in Studies 1 and 2.

| Size | Track G × cells | Study 1 runs (Track R always 16 × 7) | Study 2 runs | 3b builds | DVC-heldout cells | Demand, worker-h @ 100 / 149 / 170 / 200 s | C1 n / C2 n |
|---|---|---|---|---|---|---|---|
| **S-plus** | 40 × 4 | 272 | 51 | 144 | 4 | 310 / 371 / 397 / 434 | 40 / 56 |
| **S-full** | 32 × 4 | 240 | 51 | 144 | 4 | **274 / 328 / 351 / 383** | 32 / 48 |
| **S-mid** | 32 × 4 | 240 | 33 (no extra seeds) | 72 | 3 | 251 / 299 / 320 / 350 | 32 / 48 |
| **S-lean** | 32 × 3 (no S\*) | 208 | 33 | 72 | 3 | 213 / 256 / 275 / 301 | 32 / 48 |
| **S-min** | 24 × 3 | 184 | 22 (2 prompts) | 72 | 3 | 177 / 213 / 229 / 251 | 24 / 40 |
| **S-min/FB5** | As S-min with 6 in-loop + 3 replay executions in every cell (fallback FB5) | 184 | 22 | 72 | 3 | 149† / 180† / 193 / 212 | 24 / 40 |

† Computed with the spine's FB5 formula ([07 §6.2](07_work_plan_timeline_and_risks.md#62-worker-hour-demand-by-design-size)); reached only under the slip and no-fit rules of [07 §4.4](07_work_plan_timeline_and_risks.md#44-slip-rules-pre-decided).

"DVC-heldout cells: 3" means MA, MA-static and S\*-struct; at S-mid, S\* is the cell left out, matching the ladder's order (design judgment). Within the 285–390 h clamp the rule never reaches S-min/FB5 at 100 or 149 s (S-min 177 and 213 ≤ 228); it is reachable only under the slip rules of [07 §4.4](07_work_plan_timeline_and_risks.md#44-slip-rules-pre-decided).

Study 2 core = 3 prompts × 2 object counts × 5 organisations = 30 runs, + 3 Hi-obj, + 18 extra-seed runs (+ 4 burn-in runs, §8.4). At S-lean and S-min, H-SA uses Track R only. At S-full the demand splits into Study 1 197 h, Study 2 49 h, Study 3b 7 h and replay extras 21 h at 100 s per job (266, 68, 11 and 39 h at 200 s).

The **pre-campaign** (W5–W6, 90 h available) needs ≈ 46–62 h (100–200 s per job): burn-in (6 dev Track G blocks × 4 cells, plus 2 dev Track R tasks × A, B×3 and MA-verdict; §8.4); metric validation (17 validation defects plus 7 reserves, each defect and control × 3 seeds); 45 jobs for the 15 new obligation and gate fixtures of [05 §9.7](05_environments_assets_and_benchmarks.md#97-validation-matrix) (≈ 1.4 h at 100 s, ≈ 2.7 h at 200 s; design judgment); 20 determinism jobs; 72 calibration captures; a 12-run clean re-run of the 6 hard-failing Stage 2 pipe A/B blocks on the Stage 2 build tag (Stage 2 decision DEC-9 had leaked defect target constants into the evolution prompt); timing and an 8 h night soak.

### 2.4 Capacity and the outcome-blind size rule

**Capacity C** = sustained unattended worker-hours achieved in the W2 night soak and the W5–W6 burn-in, expressed as hours per calendar week × 0.9, projected over the seven campaign weeks W7–W13 (five normal weeks and the two holiday weeks W8–W9, 21 Dec–1 Jan) and clamped between a **floor of 285 h** (45 h per normal week, 30 per holiday week) and a **ceiling of 390 h** (60 and 45). The measurement rule (scheduled hours H, duty factor u from the saturated window of Fri 4–Mon 7 Dec, holiday-week factor) is fixed in [07 §6.3](07_work_plan_timeline_and_risks.md#63-capacity-and-the-size-rule) and frozen in Prereg-1 (design judgment).

**Rule (key decision KD10, sizing; applied at G3, Fri 11 Dec; recorded in Prereg-1):** choose the largest design in the §2.3 table whose demand at the burn-in p50 job time (+10%) is at most 0.8 × C. It uses timing and capacity only, never outcomes. The worked cases below cover the two clamp values; any other C is read off the §2.3 table with the same rule.

| Job time | C = 390 h (0.8 C = 312) | C = 285 h (0.8 C = 228) |
|---|---|---|
| 100 s | S-plus (310) | S-lean (213) |
| 149 s | S-mid (299) | S-min (213) |
| 170 s | S-lean (275) | S-min/FB5 (193; S-min needs 229) |
| 200 s | S-lean (301) | S-min/FB5 (212) |

The ladder (design judgment) first **buys blocks** (S-plus); when short it drops Study 2's extra seeds and half of Study 3b (S-mid), then **the secondary S\* cell on Track G before any block** (S-lean), then Track G blocks (S-min), then shortens every cell (FB5). The campaign cut ladder CL1–CL4 follows the same order ([07](07_work_plan_timeline_and_risks.md#93-campaign-cut-ladder-and-step-down-table)). **Never cut:** MA, MA-static and S\*-struct on retained Track G blocks; all 7 Track R cells; Study 2 SC, Hi and Hy at N ∈ {5, 30} on ≥ 2 prompts. Because blocks run in a preregistered stratified order (§7), a shortfall truncates to a **balanced prefix**: kill criterion KC2 (< 40% of Study 1 blocks at G4) moves one size down; KC5 (< 60% by Fri 15 Jan) analyses that prefix ([07](07_work_plan_timeline_and_risks.md#94-kill-criteria)). If G4 or G5 is missed without crossing the KC2 or KC5 threshold, the step-down rules in [07 §5.2](07_work_plan_timeline_and_risks.md#52-gates) apply (design judgment). The G2-slip rule in [07](07_work_plan_timeline_and_risks.md#44-slip-rules-pre-decided) re-applies the size rule if the family gates slip.

**Scheduling.** Study 1 runs alone in W7–W10; from Mon 11 Jan Study 2 is interleaved 1:1 by worker-hours with the Study 1 remainder; Study 3b follows Study 1 in W12–W13. Gates count Study 1 blocks: G4 (Fri 8 Jan) ≥ 50%, G5 (Fri 15 Jan) ≥ 70%, G6 (Fri 22 Jan) checks the minimum publishable result ([07](07_work_plan_timeline_and_risks.md#10-minimum-publishable-result)).

---

## 3. Equal-budget definitions

The primary reading of every Study 1 and Study 2 comparison is **at equal caps**: every cell runs under the same execution, worker-second, wall and dollar caps (model-call caps per cell as listed), and the first cap to bind ends the run. Executions and worker-seconds bind by design; the in-loop wall is set from burn-in so that it rarely binds (key decision KD7, caps; a design judgment that departs from the note's recommendation of a binding 60-minute wall cap). Equal caps are not compute-matched, so every budget unit is reported ([research note](research/notes/evaluation_methodology.md) §2.3).

| Unit | Study 1 | Study 2 |
|---|---|---|
| Executions | ≤ 8 in-loop + 3 replays (A ≤ 3; B×3 chains ≤ 3/3/2; the Track R seeded root is shared and uncounted) | ≤ 8 + 3 |
| In-loop wall | max(100 min, slowest cell's burn-in p99 × 1.15); replays outside | max(100 min, slowest organisation's burn-in p90 × 1.15); replays outside |
| Unity worker-seconds | 8 × (timeout + 15) in-loop + 3 × (timeout + 15) replay reserve = 2,695 s at a 230 s timeout; scales with the timeout above 230 s; FB5 above 300 s | Same |
| Job timeout | Burn-in p99 × 1.15 | Same |
| US$ (locked peak rates) | ≤ 10 (never binds) | ≤ 10 |
| Model calls | MA family ≤ 45; B×3 ≤ 18; A ≤ 8; S\*, S\*-struct turn cap 60 | Construction 8 per root / 4 per child; verification calls as in [04](04_single_agent_failure_modes_and_ablations.md#7-hierarchical-vs-functional-vs-hybrid-construction-study-2) |
| Tokens | Reported (cache hit, miss, output, reasoning), not capped; S\* and S\*-struct input cap 256k per request (operator decision OD-17) | ≤ 2M in / 320k out (construction; DEC-45) |
| Concurrency | 2 for MA critics; S\* and S\*-struct serial (affects wall clock only) | 2 |

**A capped run keeps its best candidate** and is replayed (key decision KD2, primary outcome): the MA family takes its ranker's winner among visible-valid candidates, else the highest `Q_det` (a deterministic score: visible gates and obligations passed, then mean normalised soft-metric margin; design judgment); B×3 its best chain by visible gates, then `Q_det`; S\* its accepted `submit_final`, else its last declared `best_so_far`; S\*-struct its accepted `submit_final`, else its highest-`Q_det` candidate; A its last visible-valid candidate, else its last candidate. DVC = 0 only if nothing was built, so slower cells are not penalised by truncation.

| Comparison | Budget reading |
|---|---|
| C1, C2, H-T, H-SA, PC-R, Study 1 secondaries | Equal caps (primary) |
| C1 execution-matched sensitivity | MA's ledger truncated at MA-static's execution count per block, MA's selection re-applied, post-hoc replays only where the selection changes |
| C2 thinking-token-matched sensitivity | Anytime curves of MA and S\*-struct read at equal reasoning tokens (Tran & Kiela 2026 find equal thinking budgets favour single agents) |
| MA vs B×3 (H-S); B(k = 1) vs A (H-G) | Matched executions (≤ 8; ≤ 3); B×k sub-sampling over k = 1–3 chains |
| Quality vs cost (Fig. 3) | DVC against worker-minutes (primary axis: unlike wall clock it excludes model latency, but it is measured on one machine, so no cross-machine claim) and tokens; US$ reported |
| Study 2 | Equal caps incl. construction tokens; cost per DVC-valid scene |
| Study 3a / 3b | Same model and need text / one execution per root, no repair |

**Wording rule:** "matched on executions, worker-seconds and wall clock; tokens and dollars reported", never "compute-matched". S\* and S\*-struct are expected to read 6–10× MA's input tokens because one context re-reads its history ([research note](research/notes/gap_single_agent_control.md) §5); tokens are reported per cell, never silently equalised (Kapoor et al. 2024).

---

## 4. Outcomes

### 4.1 Primary outcome: DVC

The selected candidate (§3) is replayed in fresh disposable workspaces on seeds [11, 22, 33] (spawn ±0.05 m and ±3°, light gain ±5%, mover start ±0.25 s; design judgment, magnitudes fixed before burn-in; [05](05_environments_assets_and_benchmarks.md#13-determinism-and-replay-perturbations)), and every gate is recomputed from each replay's bytes. **DVC = 1** only if, on all three seeds:

1. **Static hard gates** pass: build and named tests, required entities present (no repair by deletion), GoalSpec relations, support, penetration ≤ 0.01 m, bounds, required views, specified lights, complete evidence, and the exposure window only if it is calibrated at G2a (apartment) or G2b (yard) on the +3.5 EV calibration fixture CAL4 and the clean controls.
2. **Dynamic hard gates** pass: DM2a robot–obstacle penetration ≤ 0.01 m with no non-allowed contacts; DM2b humanoid limb and hand penetration ≤ 0.01 m; DM3 not blocked at t = 0 and never stuck > 3 s; arrival ≤ 30 s; DM4b humanoid foot penetration; DM5 Jackal tip-over; LPI (lights the GoalSpec fixes move < 0.01 m and < 0.5°; design judgment); no unscripted prop displaced > 0.1 m; DM1a shadow presence and DM1b ghost shadows **only if promoted** by the shadow branch (operator decision OD-13 at G2b).
3. **Scenario obligations** pass: OB-MOVE, OB-PROX, OB-LIGHT, OB-ROBOT, and OB-SHADOW only if DM1a is promoted.

Metric algorithms and thresholds are in [05](05_environments_assets_and_benchmarks.md#11-motion-time-metric-algorithms); thresholds are design judgments with a preregistered sensitivity (§6.3). **Denominator: all started runs.** Infrastructure failures (`UNITY_LICENSE_ERROR`, `WORKER_LOST`, `ARTIFACT_STORE_UNAVAILABLE`) are re-run once with both attempts logged; agent-caused failures are outcomes; any manual edit disqualifies the run ([research note](research/notes/evaluation_methodology.md) §4.2).

**Why not a visual verdict.** Stage 2's final visual assessor V was calibrated only against two AI agent raters (DEC-17, DEC-25), and self-rankings are process measures (Co-Scientist's own caveat on its Elo; Gottweis et al. 2026). V, vision-language-model (VLM) scores and ranker preferences are descriptive only.

### 4.2 Preregistered DVC variants

| Outcome | Definition | Purpose |
|---|---|---|
| **DVC-heldout** | Seeds [44, 55, 66], never seen before: spawn ±0.2 m and ±10°, light gain ±10%, mover start ±1.0 s (design judgment, magnitudes fixed before burn-in); seed 66 swaps in a reference controller with obstacle avoidance ([05](05_environments_assets_and_benchmarks.md#13-determinism-and-replay-perturbations)); reported overall and by component | Guards C1 against fitting the replay seeds; shows which "defects" are specific to one controller |
| **DVC-all** | DVC with gates demoted by §9.2 put back | Demotion cannot create the result |
| **Track R repair** | DVC **and** the defect's detecting metric back in its clean-control band on all replays **and** `protected_ids` intact; reported separately for held-out classes D11 (unbaked planter inside the turn sweep) and D12 (curb or threshold above wheel reach) and for dev-seen classes | Outcome of PC-R, H-T, H-S, H-G |

### 4.3 Secondary outcomes (estimates; no significance language)

**First-pass validity** is the validity of a run's round-0 roots, before any refinement, on the seed-0 in-loop episode (design judgment).

| Group | Outcomes |
|---|---|
| H-E estimands (reported before C1) | **Static–dynamic gap**: share of selected candidates passing every static gate but failing a dynamic gate or obligation on replay (95% Wilson interval; claimed only if the lower bound ≥ 0.10), with the per-candidate flag `St3_INVALIDATES_St2`; **MA's repair rate** of dynamic failures; prevalence-arm gap rate |
| Refinement and progress | MA-1shot DVC; first-pass validity; `t_first` (time of first violation) |
| Single-context signatures | Regressions per step vs depth (H-R) and neglect (H-N: a visible failure reported ≥ 1 cycle before the end that no later patch targeted), both conditional on context-masking events; denied repeats; conformance mismatches (declared vs computed events, predicted vs measured metric) |
| Intent and attribution | IDR (intent-drift rate: share of protected objects' motion, navigation, render and physics fields changed from the root); AC (attribution correctness: the next patch touched the blamed pointer prefix); CM1, CM2 (coupling: share of accepted patches with events in domains no object owner holds; share flipping a gate outside their own domain) |
| Cost | Tokens by type, US$, worker-minutes, wall clock, executions, binding cap; cap-, wall- and turn-bound rates |
| Coding and ratings | FM and MAST counts (§12); human BTL and the "still what the prompt asked for" rating (§9.4); VLM scores (descriptive) |
| Study 2, Study 3 | OC1 cross-group conflicts (static vs dynamic), OC2 invalidation misses, OC3 cost per DVC-valid scene, OC4 MAST codes, OC5 slopes with N; Study 3 rates (§11) |

---

## 5. Confirmatory contrasts and multiplicity

### 5.1 The two tests

| Test | Contrast and data (S-full) | Statistic | Claim rule |
|---|---|---|---|
| **C1 = H-E** | MA vs MA-static on DVC, 32 Track G blocks | Exact two-sided sign test on paired block differences (= exact McNemar) | Rejects under Holm with the manipulation check passed; estimands reported first |
| **C2 = H-O** | MA vs S\*-struct on DVC, all 48 blocks | Same, pooled over tracks | Rejects under Holm **and** the same sign in Track G and Track R |

C2's estimand is MA's advantage over the preregistered mixture of generation and repair tasks (2:1 at S-full, S-mid and S-lean; 2.5:1 at S-plus; 1.5:1 at S-min), always also reported by track with its confidence interval (CI). Its comparator is S\*-struct rather than S\*, so C2 isolates the treatment KD3 defines (separate scoped contexts), not a bundle of contexts, workflow and evidence push.

### 5.2 C1's status is decided before the data

Burn-in on dev prompts estimates four quantities, each with a Wilson interval. OP applies two rules at operator decision OD-14 (Thu 10 Dec), recorded in Prereg-1:

1. **Manipulation check:** passes if g ≥ 0.20; if it fails, a C1 null reads "inconclusive", not "static evidence suffices".
2. **Status rule:** C1 stays confirmatory only if the projected effect Δ1 = s · g · r ≥ 0.20. Otherwise the hazard template gets one hardening pass (more hazards per prompt), re-checked with planner-only builds (the pre-hardening g is reported); if it still fails, **C1 becomes estimation-only and C2 is tested alone at α = 0.05**.

At g = 0.20 with s ≈ 0.75 and r ≈ 0.5–0.7, Δ1 ≈ 0.08–0.11 and C1's power is below 0.2; letting such a test take half of α would cost C2 power for nothing.

**Burn-in quantities for the status rule** (definitions are design judgments; OP confirms them at OD-14):

| Quantity | Definition | Data (n) |
|---|---|---|
| **s** | Share of MA-static round-0 roots that pass every static hard gate and obligation on the seed-0 in-loop episode | 3 roots × 6 dev Track G runs ≈ 18 |
| **g** | Share of those static-valid roots that fail ≥ 1 dynamic hard gate or obligation on the same episode. The verifier computes every gate for every candidate; MA-static's information filter only withholds the dynamic values from its agents | The static-valid roots among the ≈ 18 |
| **r** | Share of MA runs with ≥ 1 dynamically failing round-0 root whose selected candidate is DVC-valid on replay | The qualifying MA runs among 6 |
| **p01** | Per contrast, share of dev Track G blocks where MA has DVC = 0 and the comparator DVC = 1 (MA-static for C1, S\*-struct for C2) | 6 blocks |

The rule uses point estimates, and the Wilson intervals are published beside them (design judgment; open item in §16). With n ≈ 18 an interval spans roughly ±0.2, so Prereg-1 also shows projected power under the scenario grid p01 ∈ {0.05, 0.10, 0.15}.

**Hardening window** (design judgment; scheduled in the W6 critical chain of [07 §5.3](07_work_plan_timeline_and_risks.md#53-w6-critical-chain-to-prereg-1)). Hardening only the dev prompts could not change the confirmatory effect, so the pass covers the confirmatory Track G prompts too:

- **Fri 4 Dec:** provisional s, g and r from the apartment burn-in (which starts Mon 30 Nov).
- **Mon 7 to Wed 9 Dec, only if the projected Δ1 < 0.20:** RA applies the hardened template to the dev and confirmatory Track G prompts (adding hazards, layouts unchanged); E1 and E2 re-review; OP re-signs the GoalSpecs; planner-only builds on the regenerated dev prompts re-estimate s and g.
- **Thu 10 Dec (OD-14):** the final rule is applied on both families' burn-in; Prereg-1 hashes the post-hardening tasks and reports the pre-hardening g.
- If the pass cannot be completed and re-signed by Wed 9 Dec, C1 is demoted, which is the conservative outcome.

**Status changes from engineering or capacity triggers** (never from outcomes; fallbacks in [07 §9.1](07_work_plan_timeline_and_risks.md#91-fallbacks), thresholds in [07 §9.2](07_work_plan_timeline_and_risks.md#92-confirmatory-status-under-a-shortfall)):

| Trigger | Consequence for the tests |
|---|---|
| FB3, single family (a family fails G2a or G2b) | C1 estimation-only if fewer than 24 Track G blocks remain; C2 estimation-only if fewer than 40 Study 1 blocks remain (07 §9.2, design judgment) |
| FB6, attended operation (unattended operation fails) | C1 and C2 estimation-only if fewer than 40 Study 1 blocks can run |
| KC5 (< 60% of Study 1 blocks by Fri 15 Jan) | Status of each test by the thresholds in 07 §9.2; a test that stays confirmatory runs on the preregistered balanced prefix at the preregistered α, printed beside its Prereg-1 projected power (design judgment; OP confirms in Prereg-1) |

### 5.3 Holm procedure and readings

With both tests confirmatory, the smaller exact p-value is compared with 0.025; if it rejects, the larger with 0.05 (Holm's step-down procedure, familywise α = 0.05; key decision KD1, confirmatory claims). Holm gives C2 more power than a fixed C1-first sequence (0.81 vs 0.63 at S-full, Δ1/Δ2 = 0.30/0.25, p01 = 0.05).

Every reading below maps to a preregistered result story in [08](08_paper_plan.md#7-result-patterns-and-pre-written-framings).

| Result | Preregistered reading |
|---|---|
| C1 rejects for MA, check passed | "Motion-time evidence is needed for hazard-dense robot prompts (with DeepSeek-V4.1-Flash)", on DVC and DVC-heldout, with the execution-matched sensitivity beside it |
| C1 rejects with MA-static ahead | No evidence claim; investigated as a possible harness defect with PC-R; closest framing Story-5 (inconclusive on H-E; design judgment) |
| C1 null, check passed, PC-R positive | "Static evidence suffices for these prompts" (benchmark plus negative result; Story-4) |
| C1 null, check passed, PC-R fails | Harness or agent defect, investigated and disclosed (§5.5); no "static evidence suffices" |
| C1 null, check failed | Inconclusive (Story-5) |
| C1 demoted before the data | Estimate and 95% CI only; C2 tested alone at α = 0.05 (08's "C1 demoted" modifier) |
| C2 rejects, same sign in both tracks | "Context separation adds Δ" (joint effect of separate critique, evolution and ranking contexts; no single role credited) |
| C2 rejects and its 90% CI lies inside ±15 pp | "A positive organisational effect smaller than 15 pp" |
| C2 rejects, tracks disagree | No C2 claim; both estimates reported |
| C2 90% CI inside ±15 pp, no rejection | "No organisational effect of 15 pp or more" (never "not agents") |
| S\*-struct > MA, two-sided exact test rejects at C2's Holm level | "Coordination tax": recommend one structured context with motion-time tools (Story-3) |
| Family 2 opened and H-T rejects / H-SA rejects | "Time-resolved evidence beats verdicts" / "MA beats a free single agent with the same tools" |
| Family 2 not opened | H-T and H-SA as estimates; H-T read by lintability class (Story-6) |
| Any null at S-lean, S-min or S-min/FB5 | Printed beside its Prereg-1 projected power |
| Otherwise | "Inconclusive / no large effect"; estimate and 95% CI |

**C2 is primarily an estimate**, with a precision target of Newcombe 95% half-width ≤ 0.15. Under the literature prior (Kim et al. 2025, v3; Tran & Kiela 2026) "inconclusive" is its most likely outcome, and the paper says so ([research note](research/notes/gap_org_structures.md) §1). **SESOI ±15 pp (design judgment):** the smallest difference resolvable at n = 48, and the smallest DVC gain that would justify maintaining a multi-context orchestration rather than one context with the same tools and workflow.

### 5.4 Second family: serial gatekeeping

H-T (MA vs MA-verdict on the 14 non-VIS-0 Track R tasks) and H-SA (MA vs S\* on every block where S\* ran) are tested by Holm at α = 0.05 **only if every confirmatory hypothesis has been rejected**; otherwise they are estimates and any exact p-value is labelled descriptive. After a C1 demotion, Prereg-1 states whether the gate opens on C2 alone (recommended; familywise error stays controlled; design judgment). Passing half of each parent's α to its child was rejected: it costs C1 and C2 3–5 points of power and gives H-T at most 0.36. Even in an opened family, H-T on 14 blocks has power 0.29 at Δ = 0.4 and 0.50 at Δ = 0.5 (α = 0.025, p01 = 0.05), so it will mostly be read as an estimate by lintability class (Story-6).

### 5.5 Everything else

**PC-R** is a positive control: failure is investigated and disclosed as a harness or agent defect. **Secondary estimates** are listed below with their comparison and budget reading; their statements and null readings are in [01](01_research_framing.md#gated-tests-positive-control-and-secondary-estimates-study-1).

| ID | Comparison (data) | Budget reading |
|---|---|---|
| H-I | MA vs MA-1shot (Track G; replay-only arm) | Same run; MA-1shot adds 3 replay jobs |
| H-W | S\*-struct vs S\* (wherever S\* ran) | Equal caps |
| H-L | Recall of the O7 lint suite and the kinematic simulator L-sim on Track G dynamic failures (§10) | Fixed 2 person-day effort |
| H-S | MA vs B×3 (Track R) | Matched executions (anytime curves) |
| H-G | B(k = 1) vs A (Track R) | Matched executions (≤ 3) |
| H-R | Regressions per step vs depth, S\* and S\*-struct vs MA, conditional on context masking | Equal caps |
| H-N | Neglect rate, S\* and S\*-struct vs MA | Equal caps |
| H-C | MA vs S\*-struct cost ratio and ΔDVC on easy blocks (§6.3) | Equal caps; tokens and worker-minutes |
| H-K | MA − S\*-struct by S\*-struct's first-candidate visible-valid rate (45% threshold, Kim's ceiling) | Equal caps; post-treatment moderator, exploratory |

Secondary estimates never use significance language and stay out of the abstract ([01](01_research_framing.md#claim-to-evidence-map)); the draft abstract's lint-suite recall sentence (H-L) is the one tension, flagged for OP in [08](08_paper_plan.md#13-decisions-and-open-items). Offline hypotheses are in §10; Studies 2 and 3 are descriptive. The component ablation ledger is in [04](04_single_agent_failure_modes_and_ablations.md#52-component-ablation-ledger).

---

## 6. Statistics for small n

### 6.1 Unit, tests and intervals

The unit is the **task block**. Each run gives one binary DVC per cell; the three replay seeds belong to that value's definition, not to the sample. Runs on one task are correlated, so analysis uses paired block differences, never runs or seeds as independent samples (Miller 2024; [research note](research/notes/evaluation_methodology.md) §3.1). No hierarchical model is fitted: with 16–40 blocks per track its variance components are poorly identified (design judgment, extrapolated from the note's 10-prompt case, §3.2).

| Quantity | Method |
|---|---|
| C1, C2, opened family 2 | Exact two-sided sign test on discordant blocks (= exact McNemar); Holm |
| Effect size | Paired risk difference Δ with a Newcombe 95% CI (method 10 for paired proportions; Newcombe 1998); a 90% CI for C2's ±15 pp reading |
| Proportions (gap, repair, recall, a single cell's DVC) | Wilson 95% intervals |
| Secondary binary contrasts | Newcombe paired 95% CI; paired Bayesian estimate: Dirichlet(1, 1, 1, 1) posterior over the four paired outcomes (both pass, MA only, comparator only, both fail), P(Δ > 0) = P(p10 > p01) from 10,000 draws (the paired form of a flat-prior Beta–Binomial; design judgment) |
| Strata of ≥ 8 blocks | Bootstrap resampling whole blocks, 10,000 replicates, percentile 90% interval, labelled exploratory |
| Strata of 5–7 blocks | k/n per cell and the sign count only (design judgment) |
| Strata of ≤ 4 blocks | Descriptive only |
| Continuous metrics (cost, margins, `t_first`) | Cliff's δ; Wilcoxon signed-rank on block-paired differences, descriptive |
| Human pairwise preferences | BTL strengths with a 10,000-permutation test (Robin's method; Ghareeb et al. 2026; §9.4) |
| Agreement | Cohen's κ (two coders; metric vs raters); Krippendorff's α (ordinal, several raters) |

**Exact detectable splits** (favoured : unfavoured discordant blocks): Holm step 1 (p < 0.025) needs 7:0, 9:1, 11:2, 13:3, 15:4, 17:5, 18:6 or 20:7; step 2 (p < 0.05) needs 6:0, 8:1, 10:2, 12:3, 13:4, 15:5, 17:6 or 18:7. Concordant blocks carry no test information, so a claim needs a strongly one-sided pattern among disagreeing blocks.

### 6.2 Power (planning values; Prereg-1 replaces them with burn-in projections)

Exact Holm power for C1 / C2, treating the tests as independent (they share MA's Track G runs and are positively correlated, so this approximates). Δ1 and Δ2 are the true C1 and C2 effects; p01 is the share of blocks where MA fails and the comparator passes.

| Design (C1 n / C2 n) | Δ1/Δ2 = 0.30/0.25, p01 = 0.05 | p01 = 0.10 | p01 = 0.15 | 0.20/0.15, p01 = 0.05 | 0.15/0.10, p01 = 0.05 |
|---|---|---|---|---|---|
| S-plus (40 / 56) | 0.85 / 0.88 | 0.71 / 0.74 | 0.59 / 0.62 | 0.51 / 0.48 | 0.29 / 0.22 |
| S-full, S-mid, S-lean (32 / 48) | 0.73 / 0.81 | 0.58 / 0.64 | 0.46 / 0.53 | 0.37 / 0.39 | 0.19 / 0.17 |
| S-min (24 / 40) | 0.53 / 0.69 | 0.41 / 0.53 | 0.33 / 0.42 | 0.21 / 0.29 | 0.09 / 0.11 |

C2 alone at α = 0.05 (C1 demoted), n = 48: 0.84 / 0.70 at Δ2 = 0.25 (p01 = 0.05 / 0.10); 0.68 / 0.53 at 0.20; 0.46 / 0.34 at 0.15. Prereg-1 publishes projections from the burn-in s, g, r and p01 with their uncertainty, under p01 ∈ {0.05, 0.10, 0.15}.

**Precision and equivalence.** Expected Newcombe 95% half-width at Δ = 0.10 is 0.129 / 0.159 at n = 40 (20% / 30% discordance), 0.114 / 0.150 at n = 48 and 0.110 / 0.138 at n = 56. The chance that a 90% CI falls inside ±15 pp when the true Δ is 0:

| n | 10% discordance | 20% | 30% |
|---|---|---|---|
| 24 | 0.48 | 0.15 | 0.03 |
| 32 | 0.71 | 0.31 | 0.09 |
| 40 | 0.83 | 0.45 | 0.17 |
| 48 | 0.90 | 0.57 | 0.28 |
| 56 | 0.93 | 0.66 | 0.38 |

The default null wording is therefore "inconclusive / no large effect"; equivalence is stated only when attained.

### 6.3 Strata, moderators, sensitivities, interim

- **Strata:** family × track × robot and lintability class, with sign-consistency checks; methods by stratum size as in §6.1; **strata of ≤ 4 blocks are descriptive only**. The EMERGENT × robot confound is stated (indoor EMERGENT mixes robots; outdoor EMERGENT is 3 of 4 Jackal).
- **Preregistered moderators:** an **easy block** for H-C is a Track G block in the lowest hazard-load bin on at least three of the four axes of [05](05_environments_assets_and_benchmarks.md#83-difficulty-strata) (1 mover, 8–13 objects, no shadow requirement, no curb or ramp), fixed from the frozen task features before any run (design judgment; final rule in Prereg-1). The **H-K moderator** is S\*-struct's first-candidate visible-valid rate per family × robot stratum; H-K compares MA − S\*-struct in strata above vs below 45%. Because this moderator is measured on S\*-struct's own runs (after treatment), H-K is exploratory.
- **Preregistered sensitivities:** execution-matched C1; thinking-token-matched C2; DVC-heldout; DVC-all; exclusion of cap-bound blocks; thresholds varied ±50% by default, plus the preregistered ranges penetration 0.005–0.02 m and shadow presence 0.5–0.7 (to verify with OP which band is intended for these two); C2 by track.
- **Interim:** one, at ≥ 50% of Study 1 blocks (G4), for harness sanity only; no efficacy or futility stopping (design judgment: early stopping would cut C2's precision). It and the daily integrity report show only pooled completeness, crash, infrastructure-failure and cap-bound rates and per-cell job times, never per-cell outcomes (blinding rule, §7).

**Banned wordings** (full checklist in [08](08_paper_plan.md#12-internal-review-checklist)): "compute-matched"; "humanoid robot" (it is a kinematic humanoid avatar); "shadows" as a validated outcome unless DM1a is promoted; "first to verify over time"; "not agents" for a C2 null; claims beyond the two families, hazard-dense prompts and DeepSeek-V4.1-Flash.

---

## 7. Blocking, randomisation, interleaving and nuisance control

| Nuisance | Control |
|---|---|
| Task difficulty | Every cell of a track runs the same task; complete blocks only |
| Order and drift | Block order preregistered, random with seed 20261004 and built as below, so any design size and any truncated prefix is balanced over family × robot; cell order randomised within blocks; families, tracks and cells interleaved so a provider change or worker fault spreads across cells ([research note](research/notes/evaluation_methodology.md) §2.4) |
| Warm/cold Unity state | One **warm, shader-complete Library snapshot per (template, asset bundle)**, hashed and identical across cells; copy time (target ≤ 10 s) counts inside job time; job-phase timestamps logged. Stage 2's smoke job takes 70.2 s warm vs 150.0 s cold, so an uncontrolled snapshot would bias any cell that inherited it ([research note](research/notes/gap_unity_throughput.md) §1) |
| Episode randomness | In-loop episodes on seed 0 without jitter (never a replay seed); template-owned physics and Time (0.02 s step, Enhanced Determinism); burn-in runs 5 identical replays per family × driver and reports the first divergent step |
| Model drift | Served version and request id logged per call; an alias change is a deviation (new study version) |
| OS, driver, heat | Changes only in planned windows (update and pause #1 Mon 30 Nov; maintenance and pause #2 Mon 4 Jan), each followed by a smoke job and lock re-run; thermal logging ([07](07_work_plan_timeline_and_risks.md#51-calendar-anchors)) |
| Build drift | Study 1 runs only from the Prereg-1 build tag, Studies 2–3 from a separate tag; a continuous-integration check proves the shared modules (validator, verifier, the DiffEngine, which is the deterministic code that computes a patch's invalidation events, and the gates) are byte-identical across both; the build hash is stamped in every bundle manifest |
| Operator influence | No language model orders tasks; the runner refuses Study 2 and 3 configs before Prereg-2 is public; human minutes logged per run |
| Outcome access during the campaign | Blinding rule below |

**Building the order** (design judgment). In W4, once RA's 40 Track G prompts are written and OP has signed their GoalSpecs, E1 generates the Track G order with seed 20261004 as permuted super-blocks: each super-block holds one prompt from each family × robot stratum (indoor Jackal, indoor humanoid, outdoor Jackal, outdoor humanoid) in random order. S-plus uses all 10 super-blocks; S-full, S-mid and S-lean the first 8; S-min the first 6. Because the size is chosen only at G3, all 40 prompts are written and signed before then ([05](05_environments_assets_and_benchmarks.md#81-counts)). At G3, after the size decision, the 16 Track R blocks are placed by the same seed at evenly spaced positions, alternating families, so the Track G : Track R ratio stays roughly constant along the order. The cells of a block run consecutively in a random order drawn with the same seed. A truncated campaign is analysed on the longest prefix of complete super-blocks with their Track R share. The order file's hash is frozen in Prereg-1.

**Blinding during the campaign** (design judgment). Per-cell outcomes (DVC, gate passes, repair) stay hidden from OP, E1, E2 and the raters until the W13 ledger freeze (Fri 29 Jan) for both Study 1 and Study 2. The daily integrity report and the G4 interim show only pooled rates and per-cell job times. `analyze_stage3()` refuses per-cell outcome output until the unblinding flag is set; offline analyses that need outcomes (O2–O6, from W11) may be computed but their output stays sealed until then. Per-run diagnostics for harness debugging are need-to-know and logged. Prereg-2, extension and cut decisions use capacity and timing only. Any unblinding is a `Deviation`.

---

## 8. Preregistration

### 8.1 Registrations and frozen artefacts

Each preregistration is an Open Science Framework (OSF) registration, an anonymised deposit for double-anonymous review and a signed git tag, pushed before the first outcome (key decision KD11, preregistration; [research note](research/notes/evaluation_methodology.md) §4.3). **Prereg-1** (Fri 11 Dec, G3) covers Study 1; **Prereg-2** (Fri 8 Jan, G3b, fixed) covers Studies 2 and 3.

| Frozen item (hash) | Prereg |
|---|---|
| Hypotheses, null readings, SESOI and its justification, Holm and gatekeeping; C1 status with burn-in s, g, r, p01 and projected power | 1 |
| Outcome code: DVC with obligations, DVC-heldout, DVC-all, Track R repair (`analyze_stage3()` hash) | 1 |
| Gates and thresholds (the `test_profile` gate registry per family × robot), capture profiles, shadow-branch outcome, exposure decision, per-gate acceptance results with the number of violating clips per gate; replay and held-out jitter, in-loop seed policy | 1 |
| Task hashes (Track G, Track R, prevalence arm), post-hardening if a hardening pass ran; lintability labels after the defect-blind GoalSpec diff; held-out defect classes; the block-order file | 1 |
| `ConditionConfig` per cell incl. the exact S\*-struct harness; caps, wall and timeout rule; stop and selection rules and `Q_det`; S\* variant and masking policy; design size with its evidence | 1 |
| `models.lock` (alias, served version, effort, output caps, locked prices); Study 1 build tag; template, catalogue, snapshot and profile hashes; hardware/OS profile incl. the Mon 4 Jan maintenance window | 1 |
| Leakage-audit outputs; lint suite and L-sim kinematic simulator (offline study O7); FM and MAST codebook; rater protocol; blinding rule; run handling; deviation policy; fallbacks, size and cut ladders, kill criteria, minimum publishable result, extension order; burn-in boundary | 1 |
| Study 2: RoleWriteMap (which role may write which spec fields, incl. Hi-obj), events, orchestrators and build tag, information rule, zone partitions Z1–Z3, wall rule, Q2 hypotheses and the single primary estimate | 2 |
| Study 3: 3a needs, arms, outcomes, scoring rules and blinded check; 3b exemplar pools, k, retrieval code and canary | 2 |

### 8.2 Fallbacks chosen before outcomes

Every fallback has an engineering or capacity trigger, never an outcome trigger. Stage 2's rule holds: **never drop only an expensive or unsuccessful condition**. Full triggers and actions are in [07](07_work_plan_timeline_and_risks.md#91-fallbacks); the effect on this protocol:

| ID | Trigger | Effect on the analysis |
|---|---|---|
| FB1 | X1 still open (not triggered: X1 was met on 14 Oct with AI agent raters) | V stays descriptive (it is never in DVC) |
| FB2 | Jackal driver fails | Driver ladder; Jackal physics tasks to reserves; DM5 and DM6 not applicable |
| FB3 | A family fails G2a (apartment) or G2b (yard) | Single family; C1 estimation-only if < 24 Track G blocks; C2 estimation-only if < 40 Study 1 blocks ([07 §9.2](07_work_plan_timeline_and_risks.md#92-confirmatory-status-under-a-shortfall)) |
| FB4 | Job time over budget | Capture drop order; DM2, DM4b, DM5, LPI and obligations never dropped |
| FB5 | Over cap, or timeout > 300 s | 6 + 3 executions in every cell (S-min/FB5) |
| FB6 | Unattended operation fails | Attended operation (≈ 20 h/week) and the size rule at that capacity; C1 and C2 estimation-only if < 40 Study 1 blocks |
| FB7 | Raters short | 12 calibration bundles per family, no session 2; gates kept, missing acceptance check stated |
| FB8 | DM1a not promoted | Shadow branch; shadows outside DVC |
| FB9 | Model drift | Deviation protocol; new study version |
| FB10 | No new family passes G2 | A dynamic pipe family (`pipe_v2-dyn`); indoor/outdoor and robot questions become limitations |
| FB11 | Humanoid EMERGENT injection fails validation | Reserve tasks; larger EMERGENT × robot confound reported |
| FB12 | No person for a human role (OD-19), or the OD-7 bookings fail | Rater, prompt-writing, replay or review role done by agents as in Stage 2 ([00 §6.3](00_stage2_reconciliation.md#63-fallback-fb12-new-human-roles-done-by-agents)); per-gate thresholds unchanged; every rater-dependent result labelled agent-rated |
| KC1–KC5 | G2b; G4; G6; any time; Fri 15 Jan | No validated family → FB10; < 40% of Study 1 blocks → one size down; minimum publishable result missed → no IROS submission; leakage or harness defect in > 25% of completed blocks → new study version; < 60% of blocks → balanced prefix ([07](07_work_plan_timeline_and_risks.md#94-kill-criteria)) |

### 8.3 Leakage audit as a gate

Stage 2's DEC-9 leak would confound any "evidence-driven repair" claim ([research note](research/notes/evaluation_methodology.md) §4.6). The audit ([03](03_agent_architecture.md#10-information-policy-independence-and-leakage-audit) gives the information policy):

1. **L-gate**, a binary scan of every role prompt, few-shot block, motif default, exemplar, tool description and the S\* and S\*-struct system prompts against per-family lists of defect and threshold constants; a constant is allowed only via the GoalSpec.
2. **Differential canary:** each role names "the defect present" in ≥ 20 defective and clean spec pairs (including out-of-library defects) under its study prompt and a neutral prompt; it fails only if the study prompt raises accuracy on library classes by ≥ 10 pp.
3. **Rubric-to-defect-class audit table**, published with Prereg-1.
4. **Held-out classes** D11 and D12 never appear in dev or burn-in agent runs, prompts or rubrics.
5. **Defect-blind GoalSpecs:** Track R GoalSpecs are compiled from the clean prompt and reviewed by RB; E2 diffs them against the defect list and re-derives any affected lintability label.
6. **"A sees nothing extra"** regression test.

L-gate is part of G2a's exit evidence; Prereg-1 cannot be signed until all six pass; the continuous-integration job re-runs the audit after every prompt-hash change. Leakage found after the freeze stops the campaign and starts a new study version (KC4 if > 25% of completed blocks are affected).

### 8.4 Burn-in boundary and deviations

Burn-in is declared and never reported ([research note](research/notes/evaluation_methodology.md) §4.4). **Study 1 burn-in** (W5–W6) uses only dev tasks: 6 dev Track G blocks (3 per family) × MA, MA-static, S\*-struct and S\*, plus 2 of the 4 dev Track R variants ([05](05_environments_assets_and_benchmarks.md#81-counts)) × A, B×3 and MA-verdict; never D11 or D12. It may set only: timing, caps, timeout and wall; s, g, r, p01 (hence C1 status and power, §5.2); the S\* variant (native tools vs JSON actions) and masking policy (masking only on context overflow unless burn-in shows that is worse); the design size; and harness fixes. Nothing is tuned on outcomes after Prereg-1.

**Study 2 burn-in:** 4 runs on Mon–Tue 11–12 Jan, after Prereg-2, on configurations outside the reported base-prompt instances (design judgment). It may set only the Study 2 wall, by the rule frozen in Prereg-2 (max(100 min, slowest organisation's burn-in p90 × 1.15)), and harness fixes; it is never reported.

Any later change is a typed `Deviation` that creates a new study version, reported separately.

---

## 9. Judge validation and human rating

### 9.1 Authority, raters and ethics

No judge enters DVC; the ranker and vision critic act only inside runs. RA writes Track G prompts and runs no agents; RB (defect-blind) and RC (backup, second coder) did not build the system. Every rated item is blinded to cell and order-randomised. Rater time: RA ≈ 16 h, RB ≈ 18 h, RC ≈ 4–8 h. OP asks the Example University ethics office in W0 whether approval is needed (operator decision OD-6); a delay shrinks only the human studies (FB7).

### 9.2 Session 1 (W6, ≈ 4 h per rater): metric validity and VLM calibration

- **Per-gate acceptance rule** (aligned with [05](05_environments_assets_and_benchmarks.md#104-per-gate-acceptance-and-named-tests)). RA and RB see 60 blinded 10 s clips: about 25 seeded-defect clips, 20 clean controls and 15 burn-in winners (design judgment; the spine's split is 20/20/20). Rater categories map one-to-one to gates (collision → DM2a, DM2b; stuck or blocked → DM3; tip-over → DM5; feet in the floor → DM4b; object knocked or pushed → prop displacement; requested mover stopped or missing → OB-MOVE; shadow wrong or missing → DM1a, DM1b if promoted). Every rater-visible gate gets at least 5 violating clips; a clip may count for two gates. A hard dynamic gate stays in DVC only if **rater recall of its violations is ≥ 0.8 and metric–rater κ ≥ 0.6**; otherwise it is demoted to soft before Prereg-1 and DVC-all is reported.
  - **Recall** is computed on the RA + RB consensus, RC breaking ties, and reported with a Wilson interval (design judgment).
  - **Clip windows:** one rule for every clip, a random 10 s window containing `t_first` for defects and a window with the same start-time distribution for controls and winners, so the window does not reveal which clips are defective (design judgment).
  - **Gates a rater cannot see** (LPI, OB-LIGHT, OB-PROX, OB-ROBOT) are validated by fixtures only and exempt from the rater rule. A gate that ends up with fewer than 5 violating clips is kept and flagged "acceptance not tested", not demoted (design judgment, as under FB7).
  - This complements the fixture test at G2a/G2b (100% recall, 0 false positives on defects and controls × 3 seeds).
- **VLM calibration.** 24 bundles per family (8 acceptable, 8 photometric or shadow, 8 geometric or motion); Krippendorff's α per rubric axis (≥ 0.80 reliable; 0.667–0.80 tentative). The vision critic counts as calibrated only if VLM–human agreement lies within the human–human band, the framing The AI Scientist used for its reviewer (Lu et al. 2026; [research note](research/notes/evaluation_methodology.md) §5.3). If human–human α < 0.667 on an axis, that rubric axis is revised as a new calibration version before Prereg-1, or dropped (same note). If the VLM is not calibrated, the vision critic still runs unchanged inside MA (it is part of the treatment), its scores are reported as descriptive only, and the paper never calls them quality judgements. Stage 2's 12 pipe calibration bundles join if X1 is still open (FB1).

### 9.3 Bias checks and the second family

| Bias | Check |
|---|---|
| Position (Wang et al. 2024, "Large Language Models are not Fair Evaluators", ACL 2024) | Both orders always; order-consistency rate reported; BTL on the comparison graph, not win tallies; a test that the reversed order really swaps sides (a Stage 2 run found it did not) ([research note](research/notes/evaluation_methodology.md) §5.2) |
| Self-preference (Panickssery, Bowman & Feng 2024, NeurIPS) | Generator, critics and ranker share the DeepSeek family, so offline study O3 re-judges with Claude Haiku 5.5 (operator decision OD-12), and failure annotation uses Haiku 5.5 (same note, §5.2) |
| Repeatability | 20% of judged items re-judged with identical input; flip rate and ordinal drift (Robin reports 88% judge vs 61% expert consistency) |
| Verbosity analogue | Fixed frame set per capture profile |
| Ground truth, negative controls | Vision recall against metric ground truth (O4); calibration includes ±3.5 EV exposure shifts and pleasing scenes that fail gates |

Haiku 5.5 costs ≈ US$0.07–0.13 per run-equivalent for judging ([research note](research/notes/gap_single_agent_control.md) §4); total offline Haiku spend stays < US$30. H-J predicts the swap changes no conclusion; κ between families is reported.

### 9.4 Session 2 (W12–W13, ≈ 2.5 h per rater): human preference study

- **Items:** 72 blinded pairs (36 MA vs S\*-struct, 36 MA vs S\*), each shown in both orders, so 144 judgements per rater; raters RA and RB, RC backup. Each pair is a contact sheet plus a 10 s clip, selected by a rule fixed in Prereg-1 (design judgment: equal numbers per comparison, from blocks where both cells built a candidate, balanced over family and robot; Track R only for MA vs S\* at S-lean and S-min). All cells use the same capture profile and frame set.
- **Analysis:** BTL strengths; a permutation test that shuffles cell labels within pairs 10,000 times, refits BTL and gives a two-sided p for MA's strength difference (descriptive); rater α; and the point-biserial correlation between per-scene human BTL strength and DVC. Order-inconsistent judgements are down-weighted by entering BTL as ties, and their rate is reported ([research note](research/notes/evaluation_methodology.md) §5.3 item 6; design judgment for the tie form).
- **Intent check:** each scene is also rated "does the scene still contain what the prompt asked for?" (yes / partly / no), the human check on hazard deletion beside IDR.
- **LLM judge (only if one is used):** Robin's method distils a rubric from 30 rater pairs per family and validates it on 30 held-out pairs. Session 2 yields 36 pairs per family, fewer than the 60 this needs, so either extra rater time is booked or the split shrinks to 18 + 18 per family (open item, OP).

---

## 10. Offline studies, scaling curves and Pareto reporting

Offline studies use stored evidence and add no Unity jobs beyond budgeted replays. They test the Nature-paper mechanisms that are not isolated in-run (fates in [02](02_inspirations_nature_papers.md#54-fate-summary-of-the-29-mechanisms)). E1 and E2 run them in the 7 person-day offline line of [07](07_work_plan_timeline_and_risks.md#42-after-the-build-window-w7w17); outputs that need outcomes stay sealed until unblinding (§7).

| ID | Study | Items (n) and model | Tests | When |
|---|---|---|---|---|
| O1 | **Detection ladder**: DL0 compile → DL1 static gates → DL2 dynamic gates → DL3 one vision trajectory → DL4 three trajectories + meta-review (Stage 2's condition F, its full configuration with three vision trajectories per candidate and a meta-review) → DL5 time-indexed findings with violation-time frames; plus S\* as reviewer and Claude Haiku 5.5 vision on the same items | Track R parents and clean controls × 3 seeds (≈ 96 items, to confirm); DeepSeek vision critic, S\*, Haiku 5.5 | Recall and precision per defect class; fate of the review ensemble (mechanism AIS-5 of The AI Scientist) and meta-review (COS-6 of Co-Scientist) | W13 |
| O2 | **Counterfactual selection** on frozen MA pools: BTL vs numeric-only vs random-eligible vs LLM-only without the gate filter | All MA candidate pools; stored ranker outputs | H-Sel (gate-filtered BTL beats numeric and random selection) | From W11 |
| O3 | **Judge-family swap** | 48 bundles + calibration set; Haiku 5.5 | H-J (the swap changes no conclusion; κ between families) | From W11 |
| O4 | **Vision recall** of dynamic violations against metric ground truth | O1's items; DeepSeek vision critic and Haiku 5.5; recall of each dynamic violation the gates record | H-V (vision recall of dynamic violations < 50%) | From W11 |
| O5 | **FM and MAST annotation** | §12 scope; Haiku 5.5 plus RB and RC | §12 | W11–W13 |
| O6 | **Ledger analyses:** test-time compute scaling (anytime) curves of best-so-far visible validity and `Q_det` vs executions, rounds, worker-minutes and tokens (The AI Scientist's search-budget analogue), incl. the reasoning-token-matched read; **SR-2**, self-ranked BTL vs grounded quality over creation-order buckets (Co-Scientist's Elo-over-time analogue); **SR-3**, P(BTL leader passes DVC) by BTL quintile; B×k sub-sampling | All Study 1 ledgers; no model | H-SR2 (self-ranked BTL strength rises faster than grounded quality); H-SR3 (BTL leaders pass DVC more often than the one-shot reference); H-S | From W11 |
| O7 | **Lint and kinematic-simulation competitor**, used in no cell: a frozen lint suite (spec, geometry, static physics) plus **L-sim**, a Python forward simulation of swept robot footprints along the t = 0 path with mover schedules, light parenting and camera distances; written by E2 from class descriptions (not fixtures) in a fixed 2 person-day budget in W6 (S3-B36), hashed in Prereg-1 | Track R parents, Track G MA-static winners and burn-in failures; no model | H-L, recall with CIs | W13 |
| O8 | **Ensemble size** 1 / 3 / 5 on stored frames | O4's items; DeepSeek vision critic; flip = verdict change across repeated ensembles, miss = violation not reported | H-En (ensembles cut flips, not misses) | W13 |

Where O2, O3 or O6 picks a candidate that was never replayed, its in-loop visible-gate status and `Q_det` are used and labelled as such (design judgment). Anytime curves report k-coverage (how many runs reached k executions) to avoid survivorship bias. **Pareto (Fig. 3):** DVC (k/n, Wilson 95% interval) against median worker-minutes and against tokens: panel (a) on Track R, where B×k exists (one point per cell, with the B×k curve and Pareto front), so structured cells can be read against "just sample more" (Kapoor et al. 2024); Track G cost–DVC points in the supplement; panel (b) anytime curves at equal reasoning tokens, MA vs S\*-struct ([08 §5](08_paper_plan.md#5-figures-tables-video-and-supplement); design judgment). O7 is reported with its effort: "our frozen N-rule lint suite and kinematic simulator (2 person-days) would have caught z%".

---

## 11. Study 3 protocol

Descriptive, in the supplement, run only after Prereg-2.

**Study 3a, asset grounding.** Q3-H1: an ungrounded model told to cite makes more wrong licence claims and more unverifiable asset claims than the grounded scouts. It adapts Robin's literature-agent ablation and runs in W11 (from Mon 11 Jan, after Prereg-2), model calls only.

- **Needs:** 40 `AssetNeed`s (typed requests for an unmet asset), 20 per family, spanning furniture, props, vehicles, robots and materials. 10 are unsatisfiable from Tier-1 (permissively licensed) sources, to test abstention; OP certifies unsatisfiability by a logged search of the Tier-1 sources before Prereg-2 (design judgment).
- **Arms** (same model and need text): **none** (tools off, no citation instruction); **ungrounded told to cite** (tools off, must give URL, SPDX (Software Package Data Exchange) licence identifier, redistribution and AI-input flags, and dimensions: Robin's exact ablation); **grounded** (Asset Scout plus Asset Surveyor, the offline retrieval roles of [03](03_agent_architecture.md#11-asset-template-and-open-source-scouts-asset-admission), on programmatic sources).
- **Outcomes:** (1) **licence-claim accuracy (primary)**: SPDX identifier and redistribution and AI-input flags against licence texts OP retrieves and hashes, computed over proposals that make a claim, with the claim rate reported per arm, so "none" is scored on its spontaneous claims (design judgment); (2) unverifiable-claim rate: share of claimed assets, URLs, licences and dimensions a blinded checker cannot verify; (3) abstention correctness on the 10 unsatisfiable needs.
- **Checking:** RA and RB, blind to arm, check all 120 proposals in random order (≈ 3–4 h each); Robin checked 10 of 50 per arm.
- **Analysis:** unit = need, paired across arms; paired risk differences with Newcombe 95% CIs. Robin's 0% vs 44.5% hallucinated references is an analogy, not a prior effect size ([research note](research/notes/paper3_robin.md) §6).

**Study 3b, exemplar retrieval.** Q3-H2: retrieved exemplars raise first-pass static validity over no exemplars, random exemplars do not, and dynamic validity is unchanged. It runs in W12–W13 on Track G prompts after Study 1 ends.

- **Arms:** **EX-none** (schema, catalogue, motif schemas); **EX-rand** (k = 4 random exemplar fragments from the pool: the placebo arm used by LayoutGPT, 2023); **EX-ret** (k = 4 nearest fragments by room type and floor area, most similar last, as in LayoutGPT).
- **Pools:** indoor fragments from ProcTHOR-10K (ProcTHOR 2022) and the AWS Small House via owned extractors; outdoor fragments are owned tile-grid layouts, since no external outdoor exemplars exist ([research note](research/notes/gap_template_learning.md) §1–§4).
- **Design:** 24 prompts × 3 arms × 2 roots = 144 builds (12 prompts, 72 builds at S-mid and below), one execution each, no repair.
- **Outcomes and analysis:** first-pass static and dynamic validity per root build; contamination canary ("FloorPlan1", "small_house"); near-duplicate rate vs the pool. Unit = prompt (roots averaged), paired across arms.

---

## 12. Failure coding per run (FM and MAST)

Every non-DVC run receives one primary SceneLab failure-mode code (FM1–FM11 single-agent; FM12 multi-agent information isolation; [04](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy)) and one primary MAST code (Cemri et al. 2025), plus any secondary codes, since MAST is multi-label. When modes co-occur, the primary code is the one explaining the first DVC gate the selected candidate fails on replay seed 11 and the others are recorded as secondary labels, following 04's proposed rule ([04](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy); design judgment). The codebook covers all 14 MAST modes (design judgment; the research note's Study 2 metric coded a subset: MAST FM-2.1 to 2.6, 1.2, 1.3, 1.5, 3.2 and 3.3). Category shares from the MAST paper and their discrepancy with secondary sources are discussed in [04](04_single_agent_failure_modes_and_ablations.md#35-multi-agent-systems-have-their-own-failures-mast); the FM to MAST cross-walk is in [04](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy).

| MAST category | Modes (MAST FM-x.y) |
|---|---|
| 1 System design / specification | 1.1 disobey task specification; 1.2 disobey role specification; 1.3 step repetition; 1.4 loss of conversation history; 1.5 unaware of termination conditions |
| 2 Inter-agent misalignment | 2.1 conversation reset; 2.2 fail to ask for clarification; 2.3 task derailment; 2.4 information withholding; 2.5 ignored other agent's input; 2.6 reasoning–action mismatch |
| 3 Task verification | 3.1 premature termination; 3.2 no or incomplete verification; 3.3 incorrect verification |

**Deterministic proxies are primary evidence** and are computed on all runs:

- **MAST proxies** ([research note](research/notes/gap_org_structures.md) §4, metric M4): an out-of-prefix write attempt denied by the RoleWriteMap → MAST FM-1.2; a repeated (denied) patch → MAST FM-1.3; a mismatch between stated hypothesis and patched pointer → MAST FM-2.6; an ignored invalidation event followed by a regression → MAST FM-2.5.
- **SceneLab FM proxies** ([04](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy)): neglect (FM8); regressions per step (FM5); denied repeats (FM9); conformance mismatches (FM11); masking at the point of failure (FM10; treated as the single-context analogue of MAST FM-1.4, design judgment).

**Applicability.** Coders apply the full codebook to every run; codes structurally impossible for one context (MAST category 2 except FM-2.6, and FM12) are set to "not applicable" for single-context cells at analysis, not by coders (design judgment), so blinding is preserved.

**Annotation.** Claude Haiku 5.5 codes all non-DVC runs plus a random 20% of DVC-valid runs (design judgment, aligned with [04](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy)), to see process failures that did not cost validity (MAST reports an LLM annotator agreeing with humans at κ = 0.77; [research note](research/notes/gap_org_structures.md) §2). Haiku and the human coders read the same **cell-agnostic** candidate → evidence → patch timeline, with role names replaced by neutral labels and truncated to ≤ 100k tokens, so coders cannot tell single from multi-agent cells. RB and RC double-code 20%; Cohen's κ is reported; the codebook is frozen in Prereg-1. Per-cell rates use all started runs as the denominator, with rates among non-DVC runs beside them, so a cell's failure profile is not confounded with its DVC rate. **Cost:** Haiku 5.5 is US$0.10 per million input tokens up to 100k tokens per prompt (US$0.50 above) and US$0.50 per million output ([research note](research/notes/gap_single_agent_control.md) §4); ≈ 300 timelines × ≤ 100k tokens ≈ US$3 plus output (estimate), inside the < US$30 cap of §9.3.

Single- and multi-agent failures are reported side by side per cell with one real example each ([research note](research/notes/single_agent_failure_theory.md) §1.6), and "did adding mechanism X introduce new MAST failures?" is a reported result. Study 2 reports the same codes as OC4.

---

## 13. Reporting templates

Figure layout and conditional variants are in [08](08_paper_plan.md#5-figures-tables-video-and-supplement); this file fixes columns and denominators, and `analyze_stage3()` emits each item below.

**Table 1 (one row per cell; column groups per family and track, robots pooled within each family; the spine's column set, identical to [08 §5](08_paper_plan.md#5-figures-tables-video-and-supplement)):**

| Cell | DVC k/n | Δ vs MA [95% CI] | Holm-adjusted p (C1, C2; family 2 if reached) | DVC-heldout k/n | First-pass k/n | Static–dynamic gap [95% CI] (prevalence-arm rate) | Worker-min median / p90 | Tokens in / out / reasoning | US$ | Cap-bound rate |
|---|---|---|---|---|---|---|---|---|---|---|
| MA | [k/n] | n/a | n/a | [k/n] | [k/n] | [x] | [m] / [m] | [t] | [$] | [r] |
| MA-static, S\*-struct, S\* (absent from Track G at S-lean and S-min), MA-verdict, B×3, A | … | [Δ] [L, U] | [p] where tested | … | … | … | … | … | … | … |
| Derived: MA-1shot, B(k = 1) | … | [Δ] [L, U] | n/a | … | … | … | n/a | n/a | n/a | n/a |

Beneath it: C2 by track and the binding cap per cell. No C1 p-value if C1 was demoted; H-T and H-SA without p if family 2 was not reached.

| Item | Content |
|---|---|
| Fig. 2 | Worked example: t = 0 vs motion-time traces (LPI, DM1c light bearing, DM2b) with frames at `t_first`; shadow panel only if DM1a is promoted |
| Fig. 3 / Fig. 4 | Pareto and anytime curves (§10) / evidence ladder on Track R by lintability class and held-out status, with O7 recall on Track G |
| Table 2 | Study 2: OC1 static and dynamic by organisation × N with every instance; OC2; OC3; AC; CM1–CM2 |
| Supplement | Block × cell DVC grid; Table S1 (per-robot and family × robot splits, wall- and turn-bound rates, full gap analysis); defect × cell repair heatmap; metric validity (fixture recall, per-gate rater recall and κ, DVC-all); judge agreement; sensitivities; single-context failure signatures (H-R, H-N) with FM and MAST counts; CM1–CM2, AC, IDR, masking events; cost table with Track G cost–DVC points; Study 3; O1–O8; preregistrations, deviation log, bundle index |

Every table states its denominator and every interval names its method.

---

## 14. Reproducibility bundle and release

**Bundle per run** (extending Stage 2's `export-bundle`): per-file and root hashes; build tag, preregistration and lock hashes; per-call model I/O with served model strings, request ids and token usage (credentials redacted); specs, patches, lineage, events; frames, probe streams, telemetry and the gate and obligation recomputation. `verify-bundle` re-derives it offline with **zero model calls**. DeepSeek offers no sampling seed, so behaviour is reproduced from recorded responses ([research note](research/notes/gap_single_agent_control.md) §1). `analyze_stage3()` regenerates every number and figure from raw ledgers, and recompute-equality must pass before results freeze (G7, Mon 8 Feb). Raw evidence is mirrored off-machine nightly from W2 (Stage 2 decision DEC-13, the off-machine artifact store; operator decision OD-9; backlog item S3-B11, restore-tested before G2a).

**Independent replay.** RP replays at least one bundle per cell from a clean clone in W13 (the Stage 3 counterpart of Stage 2 exit gate X5, which an AI agent's replay met, DEC-23). RP also replays the Stage 2 reference if S3-B44 runs, and FB12 applies if no person is available. It passes if `verify-bundle` reproduces every gate and obligation value exactly and a Unity re-execution of the selected candidate on seeds [11, 22, 33] reproduces every gate outcome, with metrics within the burn-in determinism tolerance. A failure is a logged deviation, investigated before G7 (design judgment).

**Storage.** The campaign (≈ 3,500–4,000 jobs at S-full) and pre-campaign need ≈ 0.3–0.7 TB (estimate: 60–150 MB per job, measured at timing probe TP1 and robot smoke test T14), plus ≤ 50 GB of snapshots, on a 2 TB off-machine solid-state drive (SSD) ([07](07_work_plan_timeline_and_risks.md#65-storage)).

**Release** (aligned with [08](08_paper_plan.md#8-reproducibility-and-artefact-statement)). At submission, an anonymised package: preregistrations, `analyze_stage3()`, tasks, GoalSpecs, the defect library, the lint suite and L-sim, the asset catalogue with licence texts and attribution, and the worked-example bundles. After acceptance, public: manifests, ledgers, specs, telemetry, gate recomputations and canonical PNG frames for every run (≈ 10–20 MB per run) with the signed tags, in a public repository plus an archival record with a digital object identifier (DOI); host and code and data licences are chosen by OP (open item). Full raw evidence (float OpenEXR frames, probe streams) stays on institutional storage, on request, since Zenodo-type hosts cap records at ≈ 50 GB. Tier-1 assets ship with licences; Tier-2 (Unity Companion License, UCL) bytes only inside the Unity bundle; no Tier-3 (Asset Store end-user licence, EULA, and similar) bytes anywhere.

---

## 15. Threats to validity and mitigations

| Threat | Mitigation (residual stated in the paper) |
|---|---|
| One generator family; alias drift | Claims scoped to DeepSeek-V4.1-Flash; served version logged; EXT-0; O3 |
| One machine and driver | Measured divergence; runtime lock; worker-minutes as cost axis (no cross-machine claim) |
| Author-designed hazard-dense tasks | Non-operator prompt author; dev/confirm split; manipulation check with the pre-hardening rate; prevalence arm; lintability labels; O7 (claims limited to hazard-dense prompts) |
| C1 close to teaching to the test | Estimands first; execution-matched sensitivity; DVC-heldout; seed-0 in-loop episodes |
| Hazard deletion | Obligations, locked fields, IDR, rater question |
| Construct of DVC | Choreography validity under a fixed reference controller; controller swap on seed 66 |
| Kinematic humanoid avatar | No humanoid-dynamics claims; robot-dynamics claims for the Jackal only |
| Threshold and shadow validity | Threshold sensitivity (§6.3); per-gate acceptance; shadow claims only if DM1a is promoted |
| Charity to S\* | Shared tools; prompts built from MA's frozen role prompts; engineering hours logged; stronger variant chosen in burn-in; overflow-only masking with masking-conditional analyses; S\*-struct as matched control |
| Cap and token asymmetry | Capped runs keep their best candidate; cap-bound exclusion; tokens reported; reasoning-token-matched sensitivity |
| One stochastic run per block × cell (DeepSeek has no seed) | The paired exact test stays valid under this noise; no per-task claims; the worked example is labelled illustrative |
| Leakage | Six-part audit (§8.3) |
| Outcome access during the campaign | Blinding rule (§7); any unblinding is a deviation |
| Rater unblinding by cell-typical visual style | Same capture profile and frame set for every cell; raters guess the cell on 10 pairs and guess accuracy is reported (design judgment) |
| Post-registration Study 2 burn-in | It sets only the Study 2 wall and harness fixes, by the Prereg-2 rule (§8.4) |
| EMERGENT × robot confound; Study 2 information equalisation; frozen GoalSpec limits autonomy | Stated; Study 2 owners all read the route corridor, light poses and other objects' boxes |
| Small n | Two confirmatory tests; exact statistics; gatekeeping; descriptive strata of ≤ 4 blocks |
| Holiday drift, heat | Nightly checks, thermal log, interleaving |
| Asset Store licence interpretation; ambiguous terms of the Unity Starter Assets humanoid rig | No Asset Store EULA-licensed (Tier-3) assets in scenes or bundles; Starter Assets is treated as Tier 2 (UCL) subject to the stated Store-terms ambiguity (licence text hashed by OP at robot smoke test T8, the Starter Assets import; optional written query to Unity, OD-18); a CC0 (public-domain) Kenney rigged humanoid fallback is qualified in W1 and the humanoid source is chosen at G1a; conservative reading of the EULA AI-input clause ([05](05_environments_assets_and_benchmarks.md#61-licence-tiers-key-decision-kd9)) |

---

## 16. Decisions and open items

**Decisions taken in the spine:** DVC with obligations and no judge, with capped runs keeping their best candidate (KD2); Holm over C1 and C2, pre-data C1 demotion, serial gatekeeping (KD1); C2 as an estimate with a ±15 pp SESOI and same-sign rule; the outcome-blind ladder (KD10); equal caps with tokens reported (KD7); one harness-only interim at G4.

**Design judgments added in this file:** the interim's rationale (early stopping would cut C2's precision); the Session 2 pair-selection rule; labelled visible validity for unreplayed offline picks; definitions of s, g, r, p01 and first-pass validity; the hardening window; the block-order construction; the blinding rule; per-gate clip, window and consensus rules; the paired Bayesian estimate and the 5–7-block stratum rule; the easy-block definition; Study 3a scoring and unsatisfiability certification; the 20% DVC-valid coding sample (shared with 04); the session-1 clip split refining the spine's 20/20/20; the 45 extra validation jobs counted in the pre-campaign; RP's pass criterion.

| Open item | Resolved by | Effect |
|---|---|---|
| Real per-job time (≈ 149 s fit vs 85–120 s expected) and snapshot copy time | Timing probe TP1 at G0; burn-in | Design size |
| Sustained unattended capacity (285–390 h) | W2 soak; W5–W6 burn-in | Design size |
| Burn-in s, g, r, p01; point estimates vs interval bounds in the status rule | OD-14 (Thu 10 Dec) | C1 status; projected power |
| Hardening window Mon 7–Wed 9 Dec (scheduled in [07 §5.3](07_work_plan_timeline_and_risks.md#53-w6-critical-chain-to-prereg-1)): RA, E1, E2 and OP availability, with RA's booking under operator decision OD-7 covering those days | OP, by Fri 4 Dec | C1 status |
| Shadow branch (DM1a, DM1b promotion) | OD-13 at G2b | Whether shadows are inside DVC |
| Whether obligations or new gates create a DVC floor (risk RK19) | Burn-in | Tolerances fixed before Prereg-1 |
| Ethics for rater sessions | OD-6 by 20 Nov | Human studies only |
| Whether family 2 opens on C2 alone after a C1 demotion | Prereg-1 text | Family 2 |
| Which threshold band applies to penetration and shadow presence (±50% or the listed ranges) | OP, Prereg-1 text | Sensitivity analysis |
| Testing on a KC5 prefix at the preregistered α | OP, Prereg-1 text | C1, C2 at a truncated size |
| Final easy-block rule (H-C) and H-K strata | OP, Prereg-1 | Moderator estimates |
| LLM judge data source (36 pairs per family available, 60 needed) | OP, before session 2 | Only if an LLM judge is used |
| Implementation of the blinding flag in `analyze_stage3()` | E1 (backlog item S3-B20), by G3 | Outcome-blind campaign decisions |
| Release host, archival DOI, code and data licences | OP, before submission | Release |
| Meaning of "+10%" in the size rule (job-time margin or the re-run allowance) | Prereg-1 text | Size at the margin |
