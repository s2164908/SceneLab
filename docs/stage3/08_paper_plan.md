# 08 Paper plan: venue, claims, figures and pre-written framings

## In plain terms

Stage 3 ends in one short paper: an eight-page letter for the IROS 2027 robotics conference (deadline 1 March 2027), written so that it can move to the journal RA-L without being restructured. The paper asks why a team of language-model agents should build better robot scenes in Unity than a single agent, and separates two possible answers: the scene has to be watched while things move, or splitting the work across separate agent memories helps even when the tools and evidence are the same. Before any data exist, this file fixes the venue and fallbacks, candidate titles, an abstract with blanks for the numbers, the claims in priority order with the experiment behind each, every figure and table, the section lengths, and the story the paper tells under each possible result. It also drafts the reproducibility, licence and ethics statements and the checklist the team runs before submitting. Nothing here changes an experiment; it decides only how the results will be reported.

## In this file

- [Terms used in this file](#terms-used-in-this-file)
- [1. Venue, fallbacks and dates](#1-venue-fallbacks-and-dates)
- [2. Title options](#2-title-options)
- [3. Draft abstract and novelty sentence](#3-draft-abstract-and-novelty-sentence)
- [4. Core claims in priority order](#4-core-claims-in-priority-order)
  - [Inherited, new and tested in the paper](#inherited-new-and-tested-in-the-paper)
  - [Where the paper answers each research question](#where-the-paper-answers-each-research-question)
- [5. Figures, tables, video and supplement](#5-figures-tables-video-and-supplement)
- [6. Section outline and page budget](#6-section-outline-and-page-budget)
- [7. Result patterns and pre-written framings](#7-result-patterns-and-pre-written-framings)
- [8. Reproducibility and artefact statement](#8-reproducibility-and-artefact-statement)
- [9. Ethics, licence and AI-use statement](#9-ethics-licence-and-ai-use-statement)
- [10. Related-work positioning (paragraph sketch)](#10-related-work-positioning-paragraph-sketch)
- [11. Writing schedule and ownership](#11-writing-schedule-and-ownership)
- [12. Internal review checklist](#12-internal-review-checklist)
- [13. Decisions and open items](#13-decisions-and-open-items)

The paper is the report-level answer to brief request B13 (the user's fourteen requests B1–B14 are numbered in the [README](README.md) coverage matrix; B13 falls in question group Q6 in [01](01_research_framing.md#research-questions)): "make a Stage 3 plan that answers these research questions and reaches a conference-letter level report" ([brief](research/BRIEF.md)). It reports the experiments specified in [01](01_research_framing.md), [04](04_single_agent_failure_modes_and_ablations.md), [05](05_environments_assets_and_benchmarks.md) and [06](06_evaluation_protocol.md), on the dates in [07](07_work_plan_timeline_and_risks.md). The authoritative design is the spine ([spine_v2](research/design_history/spine_v2.md) S8).

## Terms used in this file

Full definitions are in the plan-wide [glossary](01_research_framing.md#glossary); this table gives the short meaning of each term used here, one term or tight family per row.

| Term | Meaning | Defined in |
|---|---|---|
| **B1–B14; Q1–Q6; RQ1–RQ6** | The brief's fourteen requests; the plan's six question groups over them; the six research questions built from them | [README](README.md), [01](01_research_framing.md#research-questions) |
| **Study 1 / Study 2 / Study 3a, 3b** | Why multi-agent (confirmatory); construction organisation (descriptive); asset grounding and exemplar retrieval (supplement only) | [01](01_research_framing.md) |
| **S-plus, S-full, S-mid, S-lean, S-min** | Outcome-blind design sizes. S-full is the reference size; the actual size is chosen at gate G3 from timing and capacity only | [06 §2.3](06_evaluation_protocol.md#23-design-sizes-runs-demand-and-test-sizes) |
| **Track G** | Non-seeded, hazard-dense generation prompts: 32 at S-full, 40 at S-plus, 24 at S-min | [05](05_environments_assets_and_benchmarks.md), [06](06_evaluation_protocol.md) |
| **Track R** | 16 seeded dynamic-defect repair tasks (R01–R16), one defect each | [05](05_environments_assets_and_benchmarks.md) |
| **Prevalence arm** | 16 prompts written without the hazard template | [05](05_environments_assets_and_benchmarks.md) |
| **Block** | One task run under every cell of its track | [06](06_evaluation_protocol.md) |
| **MA** | The multi-agent system: three planners, a functional and a vision critic, evolution and a pairwise ranker, each in its own context, with motion-time evidence | [03](03_agent_architecture.md) |
| **MA-static / MA-verdict / MA-1shot** | MA with t = 0 evidence only / with only the names and pass/fail of motion-time checks / MA's best first-round candidate replayed without refinement | [04](04_single_agent_failure_modes_and_ablations.md) |
| **S\* / S\*-struct** | One free tool-using agent with the same nine tools / one context forced through MA's rounds, strategies, pushed critic evidence and stop rule | [04](04_single_agent_failure_modes_and_ablations.md) |
| **B×3, B(k = 1), A** | Three independent retry chains, and chain 1 alone; A is a UniGen-like sequential chain that sees only compile errors and failed-check names. All three run on Track R only | [04](04_single_agent_failure_modes_and_ablations.md) |
| **SC, Fn, Hi, Hi-obj, Hy, Hy−inv** | Study 2 organisations: single context; by function; by object group (three zone owners); one owner per object (5 objects only); hybrid along Unity's state ownership; Hy without change notifications | [03 §4.4](03_agent_architecture.md#44-organisation-variants-that-become-experimental-conditions) |
| **DVC** | Dynamic-valid completion: the selected scene passes every static and motion-time hard check and every scenario obligation (OB-SHADOW counts only if DM1a is promoted) on three jittered replays, recomputed from engine output by non-model code | [06 §4.1](06_evaluation_protocol.md#41-primary-outcome-dvc) |
| **DVC-heldout / DVC-all** | The same on three held-out replays with wider jitter, one swapping the robot controller / DVC including checks demoted by the per-gate acceptance rule | [06 §4.2](06_evaluation_protocol.md#42-preregistered-dvc-variants) |
| **Scenario obligations** (OB-MOVE, OB-PROX, OB-LIGHT, OB-SHADOW, OB-ROBOT) | Requested movers, route proximities, light poses, shadows and robot regions, which a repair may not delete | [03 §7.2](03_agent_architecture.md#72-scenario-obligations) |
| **C1 = H-E** | Confirmatory test 1 (evidence): MA vs MA-static on Track G | [06 §5](06_evaluation_protocol.md#5-confirmatory-contrasts-and-multiplicity) |
| **C2 = H-O** | Confirmatory test 2 (organisation): MA vs S\*-struct on all blocks | [06 §5](06_evaluation_protocol.md#5-confirmatory-contrasts-and-multiplicity) |
| **Th-E, Th-O** | The evidence and organisation parts of the thesis | [01](01_research_framing.md#thesis) |
| **Family 2: H-T, H-SA** | Second test family: H-T (MA vs MA-verdict on Track R), H-SA (MA vs S\*). Tested only if every confirmatory test rejects: both C1 and C2, or C2 alone after a C1 demotion if the first preregistration so states (recommended) | [06 §5.4](06_evaluation_protocol.md#54-second-family-serial-gatekeeping) |
| **PC-R** | Positive control on Track R: MA must repair seeded motion defects | [06 §5.5](06_evaluation_protocol.md#55-everything-else) |
| **Manipulation check** | Passes if burn-in shows at least 20% of statically valid first candidates failing dynamically (g ≥ 0.20) | [06 §5.2](06_evaluation_protocol.md#52-c1s-status-is-decided-before-the-data) |
| **H-I, H-L, H-S, H-G, H-W** | Secondary estimates: refinement (MA vs MA-1shot); lint competitor (a frozen lint suite and kinematic simulator catch < 80% of dynamic failures); structure over retries (MA vs B×3); values over failure names (B(k = 1) vs A); workflow in one context (S\*-struct vs S\*) | [06 §5.5](06_evaluation_protocol.md#55-everything-else) |
| **H-R, H-N, H-C, H-K** | Secondary estimates: single-context regressions per step; neglect (ending with a visible failure no patch targeted); coordination cost; Kim's 45% ceiling as moderator | [06 §5.5](06_evaluation_protocol.md#55-everything-else) |
| **Q2-H1; Q3-H1, Q3-H2** | Study 2's primary estimate (Hi vs Hy on dynamic conflicts at 30 objects); Study 3's two hypotheses | [01](01_research_framing.md) |
| **SESOI** | Smallest effect size of interest: ±15 percentage points (pp) for C2 | [06 §5.3](06_evaluation_protocol.md#53-holm-procedure-and-readings) |
| **DM1a, DM1c** | Rendered shadow presence (a hard gate only if promoted at G2b); shadow bearing (soft) | [05 §11](05_environments_assets_and_benchmarks.md#11-motion-time-metric-algorithms) |
| **DM2a, DM2b, DM3** | Robot–obstacle collisions; limb- or hand–prop collisions; navigation blocked or stuck | [05](05_environments_assets_and_benchmarks.md) |
| **LPI; `t_first`** | Light-pose invariance, a transform check and never a shadow metric; time of first violation | [05](05_environments_assets_and_benchmarks.md) |
| **Probe streams A, B** | Chase camera every 0.5 s; the fixed shadow-reference camera every 1 s at 1280 × 720 | [05](05_environments_assets_and_benchmarks.md) |
| **Jackal** | Clearpath Jackal, the wheeled reference robot | [05 §5.1](05_environments_assets_and_benchmarks.md#51-clearpath-jackal-the-reference-wheeled-robot) |
| **VIS-0, LINT-spec, LINT-geom, EMERGENT** | Lintability classes: visible at t = 0 (negative control); caught by a spec or geometric lint; a physics or animation outcome | [05 §9.1](05_environments_assets_and_benchmarks.md#91-lintability-classes-and-expected-repairers) |
| **D3 (R09), D7 (R01), D2 (R07), D16 (R08)** | Seeded defects and their Track R slots: sun parented to the walking avatar; hand sweep in a forced hairpin turn; shadow distance too short; moving cart with shadows off | [05 §9.2](05_environments_assets_and_benchmarks.md#92-library), [04 §9](04_single_agent_failure_modes_and_ablations.md#9-worked-example-shadows-and-collisions-under-motion) |
| **OC1–OC3, AC, CM1–CM2** | Study 2 conflicts, invalidation misses and cost; attribution correctness; coupling metrics logged in every Study 1 run | [03](03_agent_architecture.md), [04](04_single_agent_failure_modes_and_ablations.md) |
| **FM1–FM12; MAST** | Single-agent failure modes (FM8 = neglect); Multi-Agent System failure Taxonomy (Cemri et al. 2025) | [04 §4](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy) |
| **O1–O8; O6; O7; L-sim** | Offline studies on stored evidence; O6 anytime and cost curves; O7 the frozen lint suite plus L-sim, a Python kinematic simulator | [06 §10](06_evaluation_protocol.md#10-offline-studies-scaling-curves-and-pareto-reporting) |
| **BTL; Holm; Newcombe CI; Wilson interval** | Bradley–Terry–Luce ranking; step-down multiplicity correction; paired-difference confidence interval; binomial score interval (Wilson 1927) | [06 §6](06_evaluation_protocol.md#6-statistics-for-small-n) |
| **`analyze_stage3()`; recompute-equality; `verify-bundle`** | The script that regenerates every number from raw ledgers; regenerating gives byte-identical output; the offline bundle verifier (zero model calls) | [06 §14](06_evaluation_protocol.md#14-reproducibility-bundle-and-release) |
| **LLM / VLM** | Large language model / vision-language model | |
| **Prereg-1, Prereg-2** | Preregistrations (Fri 11 Dec 2026; Fri 8 Jan 2027) | [06 §8](06_evaluation_protocol.md#8-preregistration) |
| **W0–W17** | Plan weeks from Mon 26 Oct 2026 | [07](07_work_plan_timeline_and_risks.md) |
| **Gates** | G1a Fri 6 Nov 2026; G2b Wed 2 Dec (yard-family validation and the shadow decision); G3 Fri 11 Dec (Prereg-1, design size); G3b and G4 Fri 8 Jan 2027 (Prereg-2; half of Study 1 done); G6 Fri 22 Jan (minimum publishable result); G7 Mon 8 Feb (results frozen); G8 Fri 26 Feb (submitted) | [07 §5.2](07_work_plan_timeline_and_risks.md#52-gates) |
| **MPR; KC3, KC5** | Minimum publishable result (among its parts, ≥ 24 complete Study 1 blocks with ≥ 12 on Track G); kill criteria: KC3 is "MPR not met at G6", KC5 truncates to a balanced prefix if < 60% of Study 1 blocks are done by Fri 15 Jan | [07 §10](07_work_plan_timeline_and_risks.md#10-minimum-publishable-result), [06 §2.4](06_evaluation_protocol.md#24-capacity-and-the-outcome-blind-size-rule) |
| **KD12, KD13** | Key decisions on venue and model scope | [README](README.md); [01](01_research_framing.md#key-decisions-this-file-rests-on) |
| **OD-1..OD-20; FB1–FB12; RK1–RK21** | Operator decisions; fallbacks; risks | [07](07_work_plan_timeline_and_risks.md) |
| **EXT-0..EXT-8** | Capacity-triggered extensions; EXT-0 is the replication with Claude Haiku 5.5 as generator, EXT-4 the Unitree G1 and ML-Agents Walker demos | [07](07_work_plan_timeline_and_risks.md) |
| **WS-H; S3-B38** | The paper-and-video workstream (lead E1); the W1 related-work backlog item | [07 §2.3](07_work_plan_timeline_and_risks.md#23-workstreams) |
| **Story-1..8; Q2-α..ζ** | Preregistered result readings | [§7](#7-result-patterns-and-pre-written-framings) |
| **OP, E1, E2, RP** | Operator and principal investigator; backend and agents engineer; Unity and evidence engineer; independent replayer | [07 §2.1](07_work_plan_timeline_and_risks.md#21-people) |
| **Tier 1, Tier 2 (UCL), Tier 3 (EULA)** | Licence tiers: CC0, MIT-0, Apache-2.0, BSD-3; Unity Companion License; excluded, including Unity Asset Store end-user licence (EULA) assets | [05 §6.1](05_environments_assets_and_benchmarks.md#61-licence-tiers-key-decision-kd9) |
| **Croissant; RAI fields** | Machine-readable dataset metadata format and responsible-AI fields that NeurIPS Evaluations & Datasets requires | [research note](research/notes/gap_venues_2027_deadlines.md) §1.2 |
| **Venue status labels** | Verified: on the venue's own page, 15 Oct 2026. V-RAS: verified only on the IEEE Robotics and Automation Society (RAS) calendar. Estimated: carried over from the previous cycle. Recalled: from memory, unverified. Everything not verified is to verify | [research note](research/notes/gap_venues_2027_deadlines.md) |

## 1. Venue, fallbacks and dates

**Decision KD12.** IROS 2027 is the primary target: the only fixed, reachable date with a robotics audience. The manuscript is an 8-page letter whose 6-page core ports to RA-L. Status labels are those in the terms table ([research note](research/notes/gap_venues_2027_deadlines.md) §1–§3).

| Option | Deadline and status | Format and review | Fit (design judgment) | Role |
|---|---|---|---|---|
| **IROS 2027** (IEEE/RSJ International Conference on Intelligent Robots and Systems), Florence, 27 Sep–1 Oct 2027 (RAS calendar: 26 Sep) | **Mon 1 Mar 2027, 23:59 America/New_York**, V-RAS (the IROS site shows only conference dates). Notification ≈ mid-June (estimated; 2026: 16 Jun) | 8 pages including references and appendices, no paid pages; double-anonymous; one video of about 1 minute, up to 10 MB, with its own deadline a few days after the paper (2026 rules, call re-checked 2026-10-15; estimated for 2027) | Robotics audience; values robots in indoor and outdoor simulated scenes with dynamic-consistency checks | **Primary** |
| **IEEE RA-L** (Robotics and Automation Letters) | Rolling (verified). Target **Fri 30 Apr 2027** if IROS is missed at G6 (KC3; schedule in [§11](#11-writing-schedule-and-ownership)), or ≈ 4 weeks after an IROS rejection | 6 pages + up to 2 at US$175 each, hard cap 8, covering figures, tables and appendices; video ≤ 50 MB zip; double-anonymous; first decision ≤ 3 months, revision within 30 days, final ≤ 5 months per the information-for-authors page (the RA-L landing page says "within 6 months"; verified) | Same audience; journal letter; ICRA 2028 presentation if its transfer window mirrors 2027's (estimated) | **Fallback 1** |
| **IEEE CoG 2027** (Conference on Games) | ≈ mid-Mar 2027 (estimated; no 2027 call as of 15 Oct 2026; 2026 deadline 17 Mar, verified) | 8 pages including references and appendices (2026 rule, from an earlier note; to verify); review not verified | Game-engine content framing if the robot metrics do not hold up; venue for the pipe-only fallback FB10 | **Fallback 2** (re-check by Fri 15 Jan 2027) |
| **NeurIPS 2027 Evaluations & Datasets** | ≈ early–mid May 2027 (estimated; 2026: 6 May) | ≈ 9 content pages (recalled); hosted data, Croissant metadata and RAI fields required (2026 rules, verified) | Benchmark-led story only (Story-4 or Story-5), with a one-command verifier and the hosted subset of [§8](#8-reproducibility-and-artefact-statement) ready | **Fallback 3** |

**What cannot be planned.** ICRA 2027, AAMAS 2027 and AAAI-27 have closed; CVPR 2027 (16 Nov 2026, verified) falls in W3; IJCAI 2027 (11 Jan 2027, verified) and RSS 2027 (≈ late Jan, estimated) come before the campaign ends. RA-L → IROS 2027 cannot be planned: the IROS 2027 transfer window closes 30 Apr 2027, which under the 5-month final-decision bound needs submission by ≈ 30 Nov 2026; only an outright accept at the 3-month first decision, from a submission by ≈ 31 Jan 2027, would make the window. IROS 2026 dropped its RA-L+IROS option (assumed to carry over; estimated). RA-L refuses papers under conference review, so the routes are sequential.

**Optional early exposure (not a fallback).** AAMAS 2027 workshops (24 Jan 2027 recommended deadline, verified; archival status not stated), ICLR 2027 workshops (1 Feb 2027 suggested deadline, verified; mostly non-archival, estimated) and, after submission, CVPR 2027 non-archival abstracts (Apr–May, estimated). Both workshop deadlines fall before G7. **Any submission before G7 may contain only results-free material** (benchmark, defect library, metric validation, harness and system): C1 and C2 are computed once, after the W13 ledger freeze ([§11](#11-writing-schedule-and-ownership)), and no per-cell outcome may appear in any submission or posting before G7; anything else is a deviation under Prereg-1. The venue note suggested these workshops for interim single- vs multi-agent ablations; this plan rules that out to keep the design outcome-blind (design judgment). **Under OD-16 (the venue go/no-go decision at G6), nothing is posted or submitted before the IROS 2027 anonymity and preprint rules have been read.**

**Why "6 + 2".** The 8 IROS pages contain a self-contained 6-page core ([§6](#6-section-outline-and-page-budget)). On RA-L the manuscript uses the 2 paid pages (US$350, a fallback item in the OD-4 budget) or drops to the core; if the 2027 call changes the page rule (RK14), the structure fits either form.

**Re-verification (owner OP).** The IROS 2027 call when posted (≈ Nov–Dec 2026): pages, anonymity, preprints, supplementary files, the video limit and date (the IROS 2026 call, re-checked 2026-10-15, allowed one 1-minute video of up to 10 MB, due a few days after the paper), the abstract word limit, and whether an ethics or AI-use statement is required and counts toward the 8 pages. RA-L: whether a supplementary PDF is accepted or the supplement must be an anonymised hosted appendix linked from the paper, and whether references count in the 6 pages (the venue note confirms only that figures, tables and appendices count). NeurIPS dates by Mar 2027; ICRA 2028 and the RA-L transfer window by Jun 2027. The other checks are dated in [§13](#13-decisions-and-open-items).

## 2. Title options

**Rules** (checked in [§12](#12-internal-review-checklist)): no shadows in a title unless DM1a is promoted to a hard gate; no ownership architecture (Study 2 is descriptive); never "humanoid robot", "compute-matched" or "first".

| Option | Title | Use when |
|---|---|---|
| 1 (default) | *Is It the Agents or the Evidence? Motion-Time Verification and Context Separation for LLM-Built Robot Scenes in Unity* | Story-1 to Story-3; defensible because C2 isolates context separation, not a bundle |
| 2 | *Plan-Time Valid Is Not Run-Time Valid: Verifying LLM-Generated Robot Scenes in Motion* | Only if C1 stayed confirmatory and rejects (Story-1 to Story-3); the text scopes it to hazard-dense prompts |
| 3 | *Why Multi-Agent? A Cap-Matched Study of Single- and Multi-Context Robot Scene Construction* | C2 is the headline, or C1 was demoted before the data |
| 4 (design judgment) | *Tools and Evidence, Not Separate Contexts? A Preregistered Test of Multi-Agent Robot-Scene Construction in Unity* | Story-2 only, and only if the C2 90% CI lies inside ±15 pp |
| 5 (design judgment) | *Motion-Time Validity for LLM-Built Robot Scenes: A Benchmark of Seeded Dynamic Defects with Verifiable Run Bundles* | Benchmark-led Story-4 or Story-5 |

## 3. Draft abstract and novelty sentence

Bracketed values come from `analyze_stage3()` after G7; bracketed clauses are conditional. Two forms are kept: a long form (≈ 250 words) and a short form (≤ 200 words), since the IROS 2027 abstract limit is to verify and IEEE submission systems often cap abstracts near 200 words. Both use the Study 2 wording "by object group", which corrects the spine's draft ("by object"; [spine_v2](research/design_history/spine_v2.md) S8.3): Q2-H1 compares Hi, organised by object group, with Hy; per-object ownership (Hi-obj) runs only at 5 objects.

**Long form.**

> Language-model agents can assemble game-engine scenes, but robot simulation needs more than a plausible first frame: nothing may collide once robots and objects move, and lights must stay where the prompt put them[, and shadows must remain consistent]. In a preregistered study in Unity 6.3, with every agent using DeepSeek-V4.1-Flash and every condition matched on executions, worker-seconds and wall clock, we separate two explanations for multi-agent gains. Does verifying a generated scene over a 30-second episode, rather than at plan time, change whether it is valid? And with identical tools, evidence and workflow, does splitting planning, critique, evolution and ranking into separate contexts beat one context that follows the same steps? On [N_G] hazard-dense generation prompts and [N_R] seeded-defect repair tasks in an indoor apartment and an outdoor street yard, each with a wheeled robot and a kinematic humanoid avatar, non-model code recomputes validity, including the motion the prompt requested, on three perturbed replays. On the generation prompts, motion-time evidence changed dynamic-valid completion from [a/N_G] to [b/N_G] (Δ [d], 95% CI [l, u]); separate contexts [C2 verb] a single structured context by [Δ2] at [r]× its tokens. In an exploratory estimate, our frozen [K]-rule lint suite and kinematic simulator (two person-days) would have caught [z]% of the dynamic failures. Organising construction agents by object group [direction] dynamic cross-object conflicts relative to an organisation aligned with Unity's state ownership ([n] paired instances, descriptive). We release tasks, seeded dynamic defects with lintability labels, a licence-clean asset kit and verifiable run bundles.

**Short form (≤ 200 words).**

> Language-model agents can assemble game-engine scenes, but robot simulation needs scenes that stay valid once things move: nothing may collide, and lights must stay where the prompt put them[, with consistent shadows]. In a preregistered Unity 6.3 study (all agents DeepSeek-V4.1-Flash; conditions matched on executions, worker-seconds and wall clock), we separate two explanations for multi-agent gains: verifying scenes over a 30-second episode rather than at plan time, and splitting planning, critique, evolution and ranking into separate contexts rather than one context following the same steps with identical tools and evidence. On [N_G] hazard-dense generation prompts and [N_R] seeded-defect repairs in an indoor apartment and an outdoor street yard, with a wheeled robot and a kinematic humanoid avatar, non-model code recomputes validity on three perturbed replays. Motion-time evidence changed dynamic-valid completion from [a/N_G] to [b/N_G] (Δ [d], 95% CI [l, u]); separate contexts [C2 verb] a single structured context by [Δ2] at [r]× its tokens. A frozen lint suite and kinematic simulator would have caught [z]% of dynamic failures (exploratory estimate). Organising agents by object group [direction] dynamic cross-object conflicts relative to an ownership-aligned organisation ([n] instances, descriptive). We release tasks, seeded defects, a licence-clean asset kit and verifiable run bundles.

| Slot | Source and rule |
|---|---|
| [N_G] | Complete Track G blocks: 32 at S-full, 40 at S-plus, 24 at S-min; fewer only under FB3 (single family) or KC5 truncation, never below the MPR floor (≥ 24 complete Study 1 blocks, ≥ 12 of them Track G) ([06 §2.3](06_evaluation_protocol.md#23-design-sizes-runs-demand-and-test-sizes), [07 §10](07_work_plan_timeline_and_risks.md#10-minimum-publishable-result)) |
| [N_R] | Complete Track R blocks: 16 at every design size (8 under FB3). C2's Δ uses N_G + N_R blocks (48 at S-full, 56 at S-plus, 40 at S-min) |
| [a/N_G] → [b/N_G], [d], CI | C1 on Track G: a and b are MA-static's and MA's DVC counts; Newcombe paired 95% CI; "(estimate)" and no test language if C1 was demoted before the data |
| [C2 verb], [Δ2] | "exceeded" only if C2 rejects under Holm **and** both tracks agree in sign; "differed by less than 15 points from" only if the 90% CI lies inside ±15 pp; "trailed" only if the two-sided exact test rejects in S\*-struct's favour; "was not distinguishable from (95% CI [l, u])" otherwise (default, also when C2 rejects but the tracks disagree) |
| [r] | MA's total tokens (incl. reasoning) over S\*-struct's; reported, never matched; may be below 1, since S\*-struct is expected to read 6–10× MA's input tokens (estimated for S\* against Stage 2's multi-agent cell in the [research note](research/notes/gap_single_agent_control.md) §5; an inference, to verify in burn-in) |
| [K], [z] | O7 recall on Track G dynamic failures with its CI: a measurement, not a test, always labelled "exploratory estimate" ([§13](#13-decisions-and-open-items)) |
| [direction], [n] | Q2-H1 (OC1-dynamic, Hi vs Hy at 30 objects): "produced more" or "produced fewer" only if every instance agrees in sign, else "showed no consistent difference in". [n] = 9 paired runs at S-full and S-plus (3 prompts × 3 seeds), 3 at S-mid and S-lean (no extra seeds), 2 at S-min (two prompts) ([06 §2.3](06_evaluation_protocol.md#23-design-sizes-runs-demand-and-test-sizes)) |
| Shadow clause | Present only if DM1a is promoted |

**Novelty sentence, pre-written for both shadow outcomes.** If DM1a is promoted (N-A): "For language-model agents that build robot scenes in a game engine, we measure how much plan-time, verdict-level and time-resolved motion evidence each add to validity, including collisions, navigation, light poses and rendered shadows while a wheeled robot and a humanoid avatar move, and we test whether separate agent contexts add validity over one context with identical tools, evidence and workflow, at matched executions, worker-seconds and wall clock." If not (N-B): "For language-model agents that build robot scenes in a game engine, we measure how much plan-time, verdict-level and time-resolved motion evidence each add to validity, including collisions, navigation and light-pose invariance while a wheeled robot and a humanoid avatar move (rendered shadows are reported descriptively), and we test whether separate agent contexts add validity over one context with identical tools, evidence and workflow, at matched executions, worker-seconds and wall clock." Narrower fallbacks, for use if the operator prefers a smaller claim or a later check finds a system that ablates motion-time evidence: N-A′ "For robot scenes built by language-model agents in Unity, we report how often scenes that pass static and settle checks fail once a wheeled robot and a humanoid avatar move, including through collisions, light poses and rendered shadows, and compare separate agent contexts with one context given identical tools, evidence and workflow at matched executions." N-B′ "For robot scenes built by language-model agents in Unity, we report how often scenes that pass static and settle checks fail once a wheeled robot and a humanoid avatar move, through collisions, navigation and light poses, and compare separate agent contexts with one context given identical tools, evidence and workflow at matched executions." Neither claims to be first to verify over time or to put a simulator in the loop: Cutscene Agent (2026) scrubs a timeline for collisions in an engine loop, SAGE, PhyScensis and SceneSmith (2026) check settling with a simulator in the loop, SceneWeaver (2025) resolves collisions and boundary violations by physics-based optimisation inside a reflective loop, ChatScene (2024) selects driving scenarios by simulated collisions, and LLMR (2023) applies compile and runtime checks in Unity; all are cited.

## 4. Core claims in priority order

A claim enters the paper only under its row's condition, which repeats the [claim-to-evidence map in 01](01_research_framing.md#claim-to-evidence-map). Test language is reserved for C1, C2 and a reached family 2; strata of ≤ 4 blocks are descriptive; exploratory estimates enter the abstract only labelled as such (a rule conflict is recorded in [§13](#13-decisions-and-open-items)). Rows 1a and 1b keep the brief's own example ("whether the shadows still make sense or whether there are collisions") in the priority order.

| # | Claim | Evidence | Made only if | Otherwise |
|---|---|---|---|---|
| 0 (enabling) | The dynamic checks measure what they claim; every number reproduces | Seeded recall, false positives on clean controls × 3 seeds; per-gate acceptance (rater recall ≥ 0.8, metric–rater Cohen's κ ≥ 0.6); `verify-bundle`, recompute-equality, RP clean-clone replay | Validation before Prereg-1; replay before submission | Failing gate demoted before Prereg-1, DVC-all reported |
| 1 | For hazard-dense robot prompts, plan-time validity does not imply run-time validity | Static–dynamic gap among MA-static winners on Track G (Wilson 95% interval); prevalence-arm rate beside it | Manipulation check passed; gap's 95% lower bound ≥ 0.10 | "Static evidence suffices for these prompts" (Story-4, Story-5) |
| 1a | Collisions under motion (robot–obstacle, limb or hand–prop) are caught and repaired | DM2a and DM2b hard gates inside DVC; Track R repair (R01); Fig. 2 | Gate validated (100% recall, 0 false positives on fixtures × 3 seeds) and accepted by raters | Gate demoted before Prereg-1: reported as a soft metric, DVC-all beside DVC |
| 1b | Rendered shadows stay valid under motion | DM1a and OB-SHADOW inside DVC; Fig. 2 outdoor panel (R07, R08) | DM1a promoted at G2b (OD-13, Wed 2 Dec 2026): 100% recall on D1 (robot shadow off), D2 and D16, 0 false positives on clean controls × 3 seeds × both families | Shadow validity declared outside the primary outcome; the sun-parenting case reported as LPI only, never as a shadow metric |
| 2 | Motion-time evidence is needed (C1) | MA vs MA-static on Track G, DVC and DVC-heldout; execution-matched sensitivity | C1 rejects under Holm, if still confirmatory | Demoted: an estimate. Null with the check passed: Story-4 |
| 3 | With the same tools, evidence and workflow, separate contexts add Δ (C2) | MA vs S\*-struct, all blocks; signs by track; cost table; reasoning-token-matched sensitivity | C2 rejects and both tracks agree in sign | "No organisational effect of 15 pp or more" (90% CI inside ±15 pp); "coordination tax" (two-sided rejection for S\*-struct); else "inconclusive / no large effect", never "not agents" |
| 4 | Emergent defects need time-resolved evidence, not just verdicts (H-T); a frozen lint suite and simulator would not have sufficed (H-L) | Track R repair by lintability class; O7 recall with CIs and its 2 person-day effort (Fig. 4) | H-T: family 2 reached and rejects. H-L: recall < 80% with CI | H-T an exploratory estimate; H-L narrows C1 to what lints miss |
| 5 | MA beats a free single agent with the same tools (H-SA) | MA vs S\* wherever S\* ran | Family 2 reached and rejects | Exploratory estimate |
| 6 | Refinement (H-I), structure over retries (H-S), values over failure names (H-G), workflow in one context (H-W), single-context failure signatures (H-R, H-N), cost (H-C, H-K) | MA-1shot replays; B×3 and A on Track R; anytime curves; regressions-per-step and neglect proxies in Supp. 7 (deterministic proxies, conditional on context masking) | Exploratory estimates only | n/a |
| 7 | Construction by object group produces more dynamic cross-object conflicts than an ownership-aligned hybrid (Q2-H1) | Study 2, Hi vs Hy at 30 objects, every instance shown | All instances agree in sign; always "descriptive" | "No consistent difference" |
| 8 | An open, licence-clean benchmark kit | Tasks, defect library with lintability labels, lint suite and L-sim, Tier-1/UCL catalogue with provenance, bundles | No Tier-3 bytes in the licence audit; anonymised package staged | Release what passes the audit |
| 9 | Grounded scouts make fewer wrong licence claims (Q3-H1); retrieved exemplars raise first-pass validity (Q3-H2) | Study 3a (three arms, 40 asset needs); Study 3b (no, random, retrieved exemplars) | Exploratory; supplement only | n/a |

Claims 1–3 carry the paper; claim 0 is what reviewers attack first, so its numbers stay in the main text (design judgment). The four introduction contributions follow [01](01_research_framing.md) and may not be broadened.

### Inherited, new and tested in the paper

The paper must not present Stage 2 engineering as a Stage 3 result. The split follows [01](01_research_framing.md#assumed-built-and-claimed).

| Category | Content | Where in the paper |
|---|---|---|
| **Assumed from Stage 2** (inherited, not claimed) | Typed spec → owned deterministic C# builder; fenced batch jobs in disposable workspaces; byte-recomputed hard gates (14 for the `pipe_v1` family); critic, evolution and tournament roles; immutable candidates with lineage; 3-seed replay; offline-verifiable bundles; the benchmark harness | §3 System, ≤ 0.25 page, described as the base system (design judgment) |
| **Built in Stage 3** (presented as contributions 1 and 4) | SceneSpec v2 (typed scene specification) and GoalSpec v2 (frozen, human-reviewed task specification) with scenario obligations; RoleWriteMap (per-role write map); build phases P0–P9; DiffEngine invalidation events; assumption ledger and blame map; two families; Jackal and humanoid drivers; motion-time gates DM1–DM6 (shadows, collisions, navigation and further motion checks) and LPI; probe streams; the seeded-defect library; cells MA-static, MA-verdict, S\*, S\*-struct, B×3, MA-1shot; the lint suite and L-sim; `analyze_stage3()` | §3, §4 and Fig. 1 |
| **Research claims tested** | C1, C2, family 2 (H-T, H-SA), PC-R; the secondary estimates; Study 2 (descriptive); Study 3 (supplement) | §5, §6, Table 1, Figs 2–4, Table 2 |
| **Stage 2 context** (reported, not a confirmatory result) | The Stage 2 engineering A/B (hard-failure repairs 0/6 without execution feedback vs 6/6 with it) and the 12-run re-run of the 6 hard-failing pipe blocks on the Stage 2 build tag, free of the leak recorded as Stage 2 decision DEC-9 (seeded-defect target constants in the evolution prompt) | One sentence in §5 beside H-G; details in Supp. 12 |

### Where the paper answers each research question

Strength codes as in [01](01_research_framing.md#research-questions-rq1rq6): C confirmatory, G gated (family 2), S secondary estimate, D descriptive, DES design deliverable.

| Question group, with the user's words (verbatim excerpt; grouping from [01](01_research_framing.md#research-questions)) | RQ | Paper location | Main text or supplement | Strength |
|---|---|---|---|---|
| Q1: "Learn some inspirations from these papers" | RQ1 | Introduction ¶2 (what none of the Nature papers tested); §2 Related work; the transferred mechanisms tested by C1, C2 and H-I in §5 | Main text; the 29-mechanism ledger of [02](02_inspirations_nature_papers.md) stays in the plan | DES + C |
| Q2: "organize agents hierarchically to control different objects ... assign agents by function" | RQ2 | §6 Study 2 and Table 2; the abstract's Study 2 sentence; role design in §3 and Fig. 1 | Main text (supplement in the 6-page core) | D |
| Q3: "search for suitable models in the Unity Asset Store and learn from templates or existing open-source projects" | RQ3 | Supp. 11 (Study 3a and 3b); one sentence in §3 System; the licence statement ([§9](#9-ethics-licence-and-ai-use-statement)) | **Supplement only** (the PI should expect no main-text result) | S + policy |
| Q4: "why using a single agent is insufficient ... identify the failure modes of a single agent"; "whether the shadows still make sense or whether there are collisions" | RQ4 | §5 Study 1: Table 1 (C1, C2, family 2, static–dynamic gap), the single-agent failure-mode paragraph (H-R and H-N proxies), Figs 2–4; claims 1a and 1b; §4 metric validity | Main text; H-R and H-N tables, FM and MAST counts in Supp. 7 | C + G + S |
| Q5: "humanoid or wheeled robots ... indoor rooms or outdoor environments" | RQ5 | §4 Benchmark (families, robots); one §5 sentence on family × robot strata; Fig. 2; video; Supp. 2 block × cell grid with strata | Main text (descriptive) and supplement | D (strata of ≤ 4 blocks) |
| Q6: "reaches a conference-letter level report" | RQ6 | The paper itself; the reproducibility statement ([§8](#8-reproducibility-and-artefact-statement)); the release | n/a | n/a |

## 5. Figures, tables, video and supplement

Every data-bearing item (Table 1, Table 2, Figs 2–4) is generated by `analyze_stage3()` from frozen ledgers and passes recompute-equality; Fig. 1 and the video are drawn or edited by hand from frozen bundles. Plot scripts are laid out on burn-in data, which is never reported, so no layout depends on outcomes. Rates carry k/n; palettes are colour-blind safe and legible in greyscale; sizes assume the IEEE two-column template (design judgments).

| Item | Purpose | Data and cells | Layout | Conditional variants |
|---|---|---|---|---|
| **Fig. 1** System and cells | Show how SceneLab maps onto Unity and what separates MA from S\*-struct, before any result | No outcome data: build phases P0–P9, RoleWriteMap (per-role write map), information policy, cell configurations ([03](03_agent_architecture.md)) | Double-column, ≈ 0.3 page. Left: the loop from prompt and GoalSpec (frozen, human-reviewed task spec) through planners, builder, 30 s PlayMode episode, verifier, critics, evolution and ranker to replays. Right: MA's scoped contexts vs S\*-struct's one context; an evidence strip (A, MA-static, MA-verdict, MA: values, `t_first`, frames) | None |
| **Fig. 2** Worked example: shadows and collisions under motion | Make the brief's example concrete: a scene passing every t = 0 check fails once the avatar walks | Two separate Track R tasks shown side by side, R09 (D3) and R01 (D7), MA-static vs MA winners; the caption says each task carries one defect (the two-defect composite in [04 §9](04_single_agent_failure_modes_and_ablations.md#9-worked-example-shadows-and-collisions-under-motion) is an illustration only). Light poses and limb penetration from telemetry; chase-camera frames at ≈ 9.5 s and ≈ 13.8 s | Single column: per task, a frame strip (t = 0, ≈ 9.5 s, ≈ 13.8 s; defective vs repaired); sun rotation vs time with the LPI threshold (0.5°) and DM1c bearing, marking **both** LPI `t_first` values (the displacement term trips in the first steps, before the visible rotation at the turn); DM2b penetration vs time with the 0.01 m threshold. Expected values are estimates: the ≈ 90° drift follows from the avatar's 90° turn at t ≈ 9 s; the ≈ 0.05 m sweep is measured at the humanoid envelope smoke test (T9, [05 §5.5](05_environments_assets_and_benchmarks.md#55-robot-smoke-tests)) and confirmed in burn-in | **DM1a promoted:** double-column, adding D2 (R07: the Jackal's shadow fades as it drives 5 → ≈ 18 m from the elevated camera with an 8 m shadow distance) and D16 (R08: a shadowless cart crosses the sunlit route at ≈ 8–12 s) at probe stream B's 1 s resolution. **Not promoted:** LPI and DM2b only; the caption puts shadow validity outside the primary outcome |
| **Table 1** Main results | C1, C2, family 2, robustness and cost in one place | Frozen Study 1 ledgers. Rows: MA, MA-static, MA-verdict, S\*-struct, S\* (absent from Track G at S-lean and S-min), B×3, A; derived MA-1shot and B(k = 1). MA-verdict, B×3, A and B(k = 1) have Track R entries only | Double-column, ≈ 0.3 page; one row per cell, column groups per family and track ([spine_v2](research/design_history/spine_v2.md) S8.4), robots pooled within each family. Columns, identical to the template in [06 §13](06_evaluation_protocol.md#13-reporting-templates): DVC k/n · paired Δ vs MA [Newcombe 95% CI] · Holm-adjusted p (C1, C2; family 2 if reached) · DVC-heldout k/n · first-pass k/n · static–dynamic gap among MA-static winners [Wilson 95% interval] with the prevalence-arm rate · worker-minutes median / p90 · tokens in / out / reasoning · US$ · cap-bound rate. Beneath it: C2 by track and the binding cap per cell | No C1 p-value if demoted; H-T, H-SA without p if family 2 is not reached. Supplement Table S1 (Supp. 2) carries per-robot and family × robot splits, wall- and turn-bound rates and the full gap analysis; the single-context failure signatures (H-R, H-N) are in Supp. 7 |
| **Fig. 3** Cost and anytime curves | Does the effect survive cost accounting and cheap breadth? | O6 ledgers; B×k sub-sampled from B×3 (Track R only) | Single column: (a) **Track R only**: DVC vs median worker-minutes for MA, MA-static, S\*-struct, S\*, A and the B×k curve (k = 1..3) with the Pareto front; Track G cost–DVC points in Supp. 6; (b) best-so-far visible-valid share vs cumulative reasoning tokens, MA vs S\*-struct | To the supplement in the 6-page core |
| **Fig. 4** Evidence ladder and lint competitor | Which evidence repairs which defect class; would a cheap lint have sufficed? | (a) Track R repairs for A, MA-static, MA-verdict, MA, S\*-struct by lintability class, held-out classes marked; (b) O7 recall per rule group, L-sim and union on Track G MA-static failures | Single column: (a) dot plot of repair k/n per class × cell (2–6 tasks per class); (b) recall with Wilson 95% intervals | Reserve tasks labelled if the humanoid emergent defect fails validation (fallback FB11) |
| **Table 2** Study 2 | Organisation, descriptively | SC, Fn, Hi, Hi-obj, Hy, Hy−inv at 5 and 30 objects; CM1–CM2 from Study 1 | Single column: OC1 static and dynamic with every instance listed; OC2; OC3 (tokens per DVC-valid scene); AC; DVC; no p-values | To the supplement in the 6-page core |
| **Video** | Show motion | Fig. 2 bundles plus one Track G block per family × robot, on replay seeds | IROS cut ≈ 1 min and ≤ 10 MB (IROS 2026 rule, re-checked 2026-10-15; to verify for 2027); a longer ≈ 2–3 min cut, ≤ 50 MB zip, only for RA-L; gate traces overlaid, anonymised | Shadow segment only if DM1a is promoted; extension robot demos (EXT-4: Unitree G1 push and ML-Agents Walker) only if run, labelled exploratory |

**Supplement.** Ordered as the reporting list in [06 §13](06_evaluation_protocol.md#13-reporting-templates). The plan assumes one anonymised PDF plus one video; RA-L's rule for a supplementary PDF is to verify ([§1](#1-venue-fallbacks-and-dates)), and if RA-L accepts none, the supplement becomes an anonymised hosted appendix linked from the paper. Page targets and owners are design judgment.

| Part | Content | ≈ Pages | Owner |
|---|---|---|---|
| Supp. 1 | Preregistrations, triggered fallbacks, design size with its capacity evidence, deviation log | 2 | OP |
| Supp. 2 | Block × cell grid; family × robot and other descriptive strata; Table S1 | 2 | E1 |
| Supp. 3 | Defect × cell repair heatmap | 1 | E2 |
| Supp. 4 | Metric validity, per-gate acceptance, threshold sensitivity (±50%) | 2 | E2 |
| Supp. 5 | All preregistered sensitivities (execution-matched, reasoning-token-matched, cap-bound exclusion) | 2 | E1 |
| Supp. 6 | Full cost table, Track G cost–DVC points, context-masking events | 1 | E1 |
| Supp. 7 | Single-context failure signatures (H-R regressions per step, H-N neglect rate, FM8): deterministic proxies read conditional on context masking (masking events in Supp. 6); FM and MAST counts with coder κ | 1.5 | E1 |
| Supp. 8 | Judge agreement, VLM calibration and human BTL | 1.5 | E2 |
| Supp. 9 | Offline studies O1–O8, including the selection analysis (H-Sel: LLM-only selection without the gate filter) | 3 | E1 |
| Supp. 10 | Full Study 2 tables (every instance; OC1–OC3, AC, CM1–CM2) | 2 | E1 |
| Supp. 11 | Study 3a and 3b, with template-source provenance (AI2-THOR iTHOR asset provenance unverified) | 2 | E1 |
| Supp. 12 | Stage 2 context: engineering A/B and the 12-run re-run free of the DEC-9 leak, reported with H-G | 0.5 | OP |
| Supp. 13 | Full reproducibility, licence, ethics and AI-use statements ([§8](#8-reproducibility-and-artefact-statement), [§9](#9-ethics-licence-and-ai-use-statement)); bundle index and verification instructions | 1 | E2, RP |
| **Total** | | **≈ 21.5** | |

## 6. Section outline and page budget

Page shares follow the design spine ([spine_v2](research/design_history/spine_v2.md) S8.5: 8 pages including references), except that 0.2 page is moved from §3 and §5 to a statements row (design judgment). Word targets assume ≈ 850–950 words of text per two-column page after figures (design judgment). Owners draft; OP signs off every section.

| Section | Pages | ≈ Words | Content (source) | Owner | 6-page core |
|---|---|---|---|---|---|
| 1 Introduction | 0.75 | 650 | Plan-time vs run-time validity, with the brief's shadows-and-collisions example; the two explanations (Th-E, Th-O); what none of the Nature papers tested; four contributions; scope ([01](01_research_framing.md)) | OP | 0.75 |
| 2 Related work | 0.5 | 450 | The two [§10](#10-related-work-positioning-paragraph-sketch) paragraphs ([02](02_inspirations_nature_papers.md)) | E1, OP check | 0.35 |
| 3 System | 1.2 | 800 + Fig. 1 | Inherited base in ≤ 0.25 page ([§4](#inherited-new-and-tested-in-the-paper)); SceneSpec v2 (typed scene specification) and RoleWriteMap; phases P0–P9; events, assumption ledger, blame map; cells and the treatment; DM2, DM3, LPI and the shadow-measurement route ([03](03_agent_architecture.md), [05](05_environments_assets_and_benchmarks.md)) | E1, E2 | 0.95 |
| 4 Benchmark and metric validity | 0.75 | 600 | Families, robots, Track G and R, prevalence arm, defect library, obligations; recall, false positives, per-gate acceptance ([05](05_environments_assets_and_benchmarks.md)) | E2 | 0.6 |
| 5 Study 1 | 2.1 | 1,000 + Table 1, Figs 2–4 | Caps and equal-budget units, with the exact budget sentence; preregistration; statistics; C1, C2, family 2, PC-R, H-I, H-L, H-S; robustness (DVC-heldout, execution- and token-matched, prevalence arm); single-agent failure modes (≈ 80 words: H-R and H-N proxies and FM counts from Supp. 7, conditional on context masking); one sentence on family × robot strata (descriptive) and one on the Stage 2 context ([04](04_single_agent_failure_modes_and_ablations.md), [06](06_evaluation_protocol.md)) | E1; Figs 2 and 4 and the video E2 | 1.9 |
| 6 Study 2 | 0.5 | 270 + Table 2 | Organisations, equalised information, the primary estimate; descriptive | E1 | One sentence in §5 |
| 7 Limitations | 0.5 | 450 | Each threat in [06 §15](06_evaluation_protocol.md#15-threats-to-validity-and-mitigations): one generator family; one machine; author-designed hazard-dense tasks; DVC as choreography validity under a fixed reference controller; kinematic avatar; shadow construct; small n; S\* charity and masking; token asymmetry; conservative EULA reading | E1, OP sign-off | 0.35 |
| 8 Conclusion | 0.25 | 200 | The selected story ([§7](#7-result-patterns-and-pre-written-framings)); release | OP | 0.25 |
| Statements: reproducibility, licence, ethics, AI use | 0.2 | 150 | Compressed from [§8](#8-reproducibility-and-artefact-statement)–[§9](#9-ethics-licence-and-ai-use-statement): bundles, verifier and one-script regeneration; Tier-1/UCL assets only, no Store automation, conservative EULA reading; DeepSeek-V4.1-Flash for agents, Claude Haiku 5.5 for judging; rater ethics status. Full texts in Supp. 13 and the release README | OP, E1 | 0.15 |
| References | ≈ 1.25 | n/a | ≈ 35–45 entries from [09](09_references.md) | E1 | ≈ 0.7 (≈ 20–25 entries) |
| **Total** | **8.0** | | | | **6.0** |

Study 3 and O1–O8 go to the supplement; the freed space carries the robustness analyses. The 6-page core is a contingency for RA-L without paid pages (design judgment). In the core, contribution 3 is restated as "a descriptive organisation study (supplement)", the abstract's Study 2 sentence is dropped, and references are cut to ≈ 20–25 entries in this priority: the three Nature papers, UniGen, the temporal-verification precedents (Cutscene Agent, SceneWeaver, LLMR), Kim et al., Tran and Kiela, MAST. Whether RA-L counts references in its 6 pages, and the IROS 2027 rules for supplementary files, are to verify ([§1](#1-venue-fallbacks-and-dates)).

## 7. Result patterns and pre-written framings

The story is read mechanically from the `analyze_stage3()` output at G7 and signed by OP; a story outside this section is logged as a deviation (design judgment). Readings follow [01](01_research_framing.md) and [06 §5.3](06_evaluation_protocol.md#53-holm-procedure-and-readings). **Exactly one of Story-1..5 is selected** from the grid below; Story-6..8 are added as paragraphs wherever their pattern holds.

**Default draft.** A priori the most likely story is Story-2: under the literature prior "inconclusive" is C2's most likely outcome, and equivalence is attainable with probability ≈ 0.57 at 48 blocks ([04 §10](04_single_agent_failure_modes_and_ablations.md#10-preregistered-negative-predictions)); C1's status is set by OD-14. The W12–W15 draft is therefore written to Story-2, and the other stories are prepared as replacement paragraphs for the abstract, the introduction's contributions, the §5 headline and the conclusion (design judgment).

**Venue column.** The IROS go/no-go at G6 (OD-16) uses only the MPR, never outcomes. The column says where each story fits best if OP redirects after G7; such a redirect is recorded with the story sign-off (design judgment).

| Story | Result pattern | Story told | Title | Venue |
|---|---|---|---|---|
| Story-1 | C1 and C2 positive, C2 same sign in both tracks | "Evidence is necessary and context separation adds Δ (with DeepSeek-V4.1-Flash)"; mechanisms from H-N and H-R | 1, 2 or 3 | IROS |
| Story-2 | C1 positive; C2 inside ±15 pp or inconclusive | "Tools and evidence, not separate contexts"; if H-W shows S\*-struct > S\*, "the workflow, not the contexts, is what helps"; MA's extra cost as a coordination tax | 1, 2 or 4 (4 only if the 90% CI lies inside ±15 pp) | IROS |
| Story-3 | C1 positive; S\*-struct > MA (two-sided rejection) | Coordination tax, as Kim et al. (2025) predict; recommend one structured context with motion-time tools | 1, 2 or 3 | IROS |
| Story-4 | C1 null with the manipulation check passed; PC-R positive | "Static evidence suffices for natural hazards here; seeded motion defects still need it": benchmark plus negative result | 5 | IROS, CoG or NeurIPS Evaluations & Datasets |
| Story-5 | C1 null with the check failed, or C1 demoted and C2 null | Inconclusive on H-E; benchmark and methodology | 5 or 3 | CoG, RA-L, or NeurIPS Evaluations & Datasets if the release is ready |

**Selection grid (C1 outcome × C2 outcome).** "Wording variant" means the story's text with the stated change; no new story is created (design judgment).

| C1 ↓ / C2 → | C2 rejects, same sign in both tracks | C2 rejects, tracks disagree | 90% CI inside ±15 pp | Inconclusive | S\*-struct > MA (two-sided) |
|---|---|---|---|---|---|
| **C1 rejects** (check passed) | Story-1 | Story-2, worded "no C2 claim; both track estimates reported" | Story-2 (Title 4 available) | Story-2 | Story-3 |
| **C1 null, check passed** | Story-4 plus a C2 paragraph ("with the same evidence, separate contexts add Δ"); Title 3 or 5; IROS | Story-4; both track estimates reported | Story-4 with "no organisational effect of 15 pp or more" | Story-4 | Story-4 plus a coordination-tax paragraph; Title 3 or 5 |
| **C1 null, check failed** | Story-5 with C2 as the headline; Title 3; IROS | Story-5 | Story-5 with the equivalence sentence | Story-5 | Story-5 plus a coordination-tax paragraph; Title 3 |
| **C1 demoted** (estimate) | Story-1 wording variant: "context separation adds Δ; motion-time evidence is an estimate"; Title 1 or 3; IROS | Story-5; both track estimates reported | Story-5 with the equivalence sentence | Story-5 | Story-3 wording variant with C1 as an estimate; Title 3 |

**Positive control fails.** If PC-R fails (MA does not repair the seeded motion defects), the failure is investigated and disclosed as a harness or agent defect ([06 §5.5](06_evaluation_protocol.md#55-everything-else)); Story-4 is unavailable. If the cause is a harness defect, the C1 reading, H-T and Fig. 4(a) carry the disclosure and the paper takes Story-5 framing; the disclosure is listed in the deviation log (design judgment).

**Family 2 status.** H-T and H-SA are tested only where every confirmatory test rejected: C1 and C2 together, or C2 alone after a C1 demotion if Prereg-1 opens the gate on C2 alone, as [06 §5.4](06_evaluation_protocol.md#54-second-family-serial-gatekeeping) recommends. Whether a C2 rejection with disagreeing tracks opens the gate is fixed in Prereg-1 ([§13](#13-decisions-and-open-items)). Elsewhere H-T and H-SA are estimates.

**Secondary stories (added as paragraphs).**

| Story | Result pattern | Story told | Title | Venue |
|---|---|---|---|---|
| Story-6 | MA ≈ MA-verdict on LINT classes, MA > MA-verdict on EMERGENT | "Verdicts suffice for lintable defects; time-resolved evidence for emergent ones" (narrows H-E) | Combines with any | Any |
| Story-7 | Study 2 pattern Q2-α | Descriptive: "organise along Unity's ownership boundaries" | Never in the title | Any |
| Story-8 | Study 2 patterns Q2-β..Q2-ζ | One sentence each (below) | Never in the title | Any |

**Study 2 sentences** ([04 §7](04_single_agent_failure_modes_and_ablations.md#7-hierarchical-vs-functional-vs-hybrid-construction-study-2)). **Q2-α**: by object group has far more dynamic conflicts but similar static ones, and the hybrid misses fewest invalidations and is best at 30 objects. **Q2-β**: no differences; the typed spec and gates contain error amplification, so organisation is a cost choice. **Q2-γ**: one context is best at every size; the multi-agent case rests on critics and selection. **Q2-δ**: by object group is cheapest at 30 objects but has the most conflicts; report the Pareto front and keep services only for lighting and navigation. **Q2-ε**: the hybrid costs most for no gain, replicating Kim et al.'s hybrid inefficiency; recommend Fn. **Q2-ζ**: Hy−inv ≈ Hy; drop notifications.

**Modifiers for any story.**
- **Shadow branch** (OD-13, Wed 2 Dec 2026): if DM1a is promoted, the shadow clause, shadow novelty sentence, claim 1b and outdoor Fig. 2 panel; otherwise light-pose and collision wording only.
- **C1 demoted** (OD-14, Thu 10 Dec 2026): C2 tested alone at α = 0.05; C1 an estimate; Title 2 unavailable; family 2 is tested if C2 rejects only if Prereg-1 so states.
- **MPR not met at G6** (KC3): no IROS; RA-L by Fri 30 Apr 2027 or CoG 2027, following the KC3 branch in [§11](#11-writing-schedule-and-ownership).
- **No family validated** (FB10): a `pipe_v2-dyn` paper (pipe family with a closing gate and headlight-shadow defects, same cells) for CoG or RA-L; robots and environments become a stated limitation.
- **Smallest design size:** each null is printed beside its projected power from Prereg-1.
- **EXT-0 ran:** one sentence reports MA vs S\*-struct with Claude Haiku 5.5 as generator on 16 Track G blocks, as an estimate on the model-scope caveat (KD13).

## 8. Reproducibility and artefact statement

**Draft text for the paper** (full form for Supp. 13; the main text carries the compressed statement of [§6](#6-section-outline-and-page-budget)).

> All confirmatory runs executed from a signed, preregistered build tag on one RTX 3060 laptop (Unity 6000.3.25f1, Universal Render Pipeline 17.3); Studies 2–3 used a second tag, and a continuous-integration check proves the shared validator, verifier, invalidation-event (DiffEngine) and gate modules byte-identical across both. Every run is a bundle with per-file and root hashes: lock files (model, template, asset catalogue, Library snapshot, capture profile); every model call with the served model string, request id and token usage including reasoning tokens; all specs, patches, lineage and invalidation events; frames, probe streams, telemetry and gate and obligation recomputations. A verifier checks any bundle offline with zero model calls, and one script regenerates every number, table and figure byte-equal from the raw ledgers. The model API exposes no sampling seed, so agent behaviour is reproduced from recorded responses. An independent team member replayed at least one bundle per cell from a clean clone. We claim no cross-machine determinism: physics divergence was measured on the study machine and tolerances set above it. Preregistrations, deviation log, tasks, defect library, lint suite, simulator, asset catalogue with provenance and per-run manifests are at [anonymised link].

**Release plan** ([05](05_environments_assets_and_benchmarks.md), [06 §14](06_evaluation_protocol.md#14-reproducibility-bundle-and-release)). At submission, anonymised: preregistrations, `analyze_stage3()`, tasks, GoalSpecs, defect library, lint suite, L-sim, catalogue with licence texts and attribution, and the worked-example bundles. After acceptance, public: manifests, ledgers, specs, telemetry, gate recomputations and canonical PNG frames for every run (≈ 10–20 MB per run) with the signed tags. Full raw evidence (float EXR and probe streams, ≈ 0.3–0.7 TB, estimated) stays on institutional storage on request, since Zenodo-type hosts cap records at ≈ 50 GB. Tier-1 bytes ship with their licences; Tier-2 bytes only inside the Unity bundle with the licence text. For the NeurIPS Evaluations & Datasets route (Fallback 3), the public subset above is hosted at submission with a Croissant file and RAI fields, and raw EXR and probe streams stay on request (design judgment). The worker and scripts stay alive through rebuttal and any RA-L revision.

## 9. Ethics, licence and AI-use statement

**Draft text for the paper** (bracketed variants are fixed by the named decisions; the review version is anonymised).

> *Assets and licences.* Scenes use only permissively licensed assets (CC0, MIT-0, Apache-2.0, BSD-3), such as the Kenney kits, Poly Haven assets ("Powered by Poly Haven") and the Clearpath Jackal description (BSD-3, without sensor meshes), plus [Unity Starter Assets under the Unity Companion License | a CC0 humanoid rig] [OD-11, at G1a]. Template exemplars for the exemplar-retrieval study were extracted as data from Apache-2.0 and MIT-0 sources (ProcTHOR-10K and AWS RoboMaker Small House[, and AI2-THOR iTHOR if its scenes open in Unity 6000.3]); no third-party code or meshes were imported. No agent accesses the Unity Asset Store, whose terms forbid access "through any automated means" (§3.3), gathering assets for datasets or AI inputs (§3.8(v)), and use "as inputs for artificial intelligence or machine learning model programs" (§2.2.1.1(g)). We therefore exclude Store-EULA assets from scenes, bundles and renders shown to vision models; this is a conservative reading, not settled law. Scout agents query open APIs only and write Store search strings for a human to run. Starter Assets come through the Store under a provider licence and the terms have no explicit carve-out for them, so their status is stated as ambiguous [plus Unity's reply to the optional query OD-18]. Every Unity installation ran under [Unity Student | institution-provided Pro or education] licences [OD-5, decided Fri 30 Oct 2026], since Unity Personal is "for gaming and entertainment applications only" and excludes industry customers.
>
> *Language-model use.* All agent roles (goal compiler, planners, critics, evolution, ranker, asset and template scouts) used DeepSeek-V4.1-Flash; Claude Haiku 5.5 was used only for offline judging and failure-mode annotation [and the generator replication]. No model contributes to the primary outcome, which non-model code computes from engine output. Goal specifications were human-reviewed before freezing; no run contains a manual edit. [AI assistance in writing, disclosed as the IEEE and IROS 2027 policies require: to verify.]
>
> *Human raters.* [n] raters judged blinded clips and image pairs, double-coded failure-mode timelines and checked asset proposals [data handling as approved under OD-6]. [The authors' institutional ethics office advised the sessions were exempt | approved them as low risk under protocol [id, withheld for review]] [OD-6, answer due 20 Nov 2026]. No physical robot was operated.

**Name the institution, the Unity licence holder and the protocol id only in the camera-ready version.** The data-handling clause is a placeholder until OD-6 is answered (design judgment). Licence tiers and admission are in [03](03_agent_architecture.md) and [05](05_environments_assets_and_benchmarks.md); the EULA sections follow the [research note](research/notes/assets_robots_environments.md) §2 and [research note](research/notes/unity_mechanics.md) §7; template-source licences follow the [research note](research/notes/gap_template_learning.md) §2 (iTHOR's asset provenance is unverified and is disclosed in Supp. 11). Unity Personal's eligibility follows Unity's plans page (fetched 15 Oct 2026; listed in [09](09_references.md)) and operator decision OD-5 in [07](07_work_plan_timeline_and_risks.md). A delayed ethics answer shrinks only the human studies (FB7), since DVC is rater-independent.

## 10. Related-work positioning (paragraph sketch)

Drafted for §2 of the paper and finalised after the related-work check that closes in W1 (backlog item S3-B38, owner OP). Cited works are in [09](09_references.md); facts follow [02](02_inspirations_nature_papers.md) and the [research note](research/notes/prior_work_scene_generation.md) §1–§4 (comparison table in §3).

> Language-model scene generators mostly verify a static layout: Holodeck, I-Design, LayoutVLM and Scenethesis enforce collision or bound constraints at plan time, LayoutGPT reports out-of-bounds rates, and PhyScene adds reachability guidance. A newer group runs a physics simulator inside the generation loop to check that a static scene settles: SAGE re-simulates each edit in Isaac Sim, PhyScensis realises physical predicates with a physics engine, and SceneSmith's designer, critic and orchestrator agents call physics tools before a Drake settle; SceneWeaver resolves collisions and boundary violations by physics-based optimisation inside a reflective loop and measures stability with an Isaac Sim settle test. Our plan-time comparator includes such a settle. Checks over time also exist: Cutscene Agent's validation subagent scrubs a cutscene's timeline for collisions in Unreal and dispatches fixes, LLMR's Inspector applies compile and runtime checks in Unity, and driving-scenario generators such as ChatScene keep scenarios whose simulated rollouts end in collisions. RoboGen and Eureka feed simulation results back to the generator; SceneCraft refines with a vision critic; UniGen chains four stateless Unity roles with the compiler as its only automatic critic. None of these measures what time-resolved evidence adds, and none of their ablations is matched on executions or worker time; SceneGenAgent's full / without-agent / without-verification ladder and SceneSmith's critic-free arm, which was not significantly worse at about 30% of the cost, come closest. The AI Scientist (Lu et al. 2026), Co-Scientist (Gottweis et al. 2026) and Robin (Ghareeb et al. 2026) show that generate–critique–rank–evolve loops work, but none compares them with a single agent given the same tools, evidence and budget. Organisation studies are sceptical: Kim et al. (2025) find negative returns from adding agents once a single agent succeeds about 45% of the time, Tran and Kiela (2026) find single agents competitive at equal thinking budgets, and MAST (Cemri et al. 2025) catalogues multi-agent failures; neither scaling study tested embodied, multimodal or engine-feedback settings. We contribute a measured evidence ladder and a context-separation control for robot scenes.

**Second paragraph (outline, ≈ 200 words; drafted in W10–W11).**
- *Procedural and robot-simulation scene sources:* ProcTHOR (procedural, no language model, 10,000 interactive houses), Infinigen Indoors (a constraint language with a solver) and Holodeck as an embodied-AI scene source; all judge a scene by its layout, none by what happens once robots and objects move.
- *Language-model agents for Unity:* LLMR, UniGen and the 2026 census of single-pass Unity code generation, which finds engine knowledge to be the main bottleneck; none checks physics, motion or lighting over an episode.
- *Matched-budget and preregistered comparison:* Kapoor et al. (2024) show that simple retry baselines can match complex agents once cost is controlled, which motivates B×3, the Pareto plots and the matched caps; together with Tran and Kiela this justifies preregistering both tests and reporting tokens and dollars beside the matched units.

**Rules.** Never claim to be first to verify over time, nor VLM-in-the-loop refinement, static collision gates, functional Unity agents, motifs, subtree merges or simulation feedback in general. Agentic Designer and HDSL are cited as Study 2 precedents. Driving-scenario generation is cited through ChatScene (and LCTGen if space allows); since ChatScene measures scenario criticality over time, the novelty sentence keeps only the ladder and the control (RK15, [related_work_check](related_work_check.md)). Also never claim to be first to put a simulator in the generation loop (SAGE, PhyScensis, SceneSmith) or to evaluate a multi-agent scene builder with robots (SceneSmith). SceneWeaver's in-loop component is physics-based collision and boundary resolution in Infinigen and Blender, and its Isaac Sim settle test is an evaluation metric; the W1 check found the wording aligned in [01](01_research_framing.md), [02](02_inspirations_nature_papers.md) §8.2 and this file; 02 §8.1's readings are corrected. If UniGen is the authors' own work, cite it in the third person (design judgment; anonymity rules to verify).

## 11. Writing schedule and ownership

Workstream WS-H (paper and video), led by E1, has 22 person-days for writing and 8 for analysis, figures, video and bundles, all after W6 ([07](07_work_plan_timeline_and_risks.md)). C1 and C2 are computed once, after the W13 ledger freeze; until then writers see only pooled integrity reports and the harness-only interim check (design judgment, consistent with the outcome-blind design).

**IROS route** (row contents are design judgment, within WS-H's 22 writing person-days).

| Week | Paper work | Owner | Gate |
|---|---|---|---|
| W1 (2–6 Nov 2026) | Related-work check (S3-B38); both novelty sentences; SceneWeaver wording aligned | OP | G1a Fri 6 Nov |
| W6 (7–11 Dec) | Prereg-1 text becomes the design and statistics skeleton | E1, OP | G3 Fri 11 Dec |
| W7 (14–18 Dec) | Draft System and Benchmark sections from frozen pre-campaign validation tables | E1, E2 | n/a |
| W10–W11 (4–15 Jan 2027) | Related work (both paragraphs); figure scripts on burn-in data; supplement skeleton; video storyboard | E1; E2 for Figs 2 and 4 and the video | G3b, G4 Fri 8 Jan |
| W12 (18–22 Jan) | Venue go/no-go (OD-16); introduction written to Story-2, with replacement paragraphs for the other stories ([§7](#7-result-patterns-and-pre-written-framings)) | OP | **G6 Fri 22 Jan** |
| W13 (25–29 Jan) | Limitations; RP clean-clone replay; ledgers frozen | E1, RP | Human data complete |
| W14 (1–5 Feb) | Analysis, recompute-equality, figures, video; story selected from the §7 grid | E1, E2, OP | **G7 Mon 8 Feb** |
| W15 (8–12 Feb) | Results and both abstract forms | All | n/a |
| W16 (15–19 Feb) | Full draft due Mon 15 Feb (start of W16); internal review (≈ 4 h, a reader outside the build team) against [§12](#12-internal-review-checklist); fixes by Mon 22 Feb | Reviewer, E1 | n/a |
| W17 (22–26 Feb) | Anonymisation, format checks, video, upload | E1, OP | **G8 Fri 26 Feb** (deadline Mon 1 Mar, 23:59 New York) |

**KC3 branch (MPR not met at G6, decided Fri 22 Jan 2027).** Route choice: CoG 2027 only if the MPR failed on its family-validation part (no new family validated, so the FB10 pipe paper with a game-engine framing) **and** the CoG 2027 call is posted by Fri 15 Jan 2027 with a deadline at least three weeks after the results freeze; otherwise RA-L. Owners are those of the IROS route. All dates are design judgment.

| Step | RA-L route | CoG route | Owner |
|---|---|---|---|
| Campaign | Completes at the preregistered size, or analyses the balanced prefix under KC5, by Fri 19 Mar 2027 | The `pipe_v2-dyn` campaign (FB10) completes ≈ 4 weeks before the CoG deadline | E1, E2 |
| Results frozen; story selected ([§7](#7-result-patterns-and-pre-written-framings)) | Fri 2 Apr 2027 | ≈ 3 weeks before the CoG deadline (≈ late Feb 2027 if the deadline is mid-March; estimated) | E1, OP |
| Full draft | Fri 16 Apr: 6-page core + 2 paid pages (OD-4) | ≈ 10 days before the deadline, in the CoG format (8 pages including references and appendices, 2026 rule; to verify) | E1, E2 |
| Internal review ([§12](#12-internal-review-checklist)) | Fri 23 Apr | ≈ 5 days before the deadline | Reviewer, OP |
| Submit | Fri 30 Apr 2027 | CoG 2027 deadline (≈ mid-Mar; estimated) | E1, OP |

## 12. Internal review checklist

Run by the W16 reviewer, signed by OP before upload, checked against the frozen `analyze_stage3()` output.

**Claims and statistics**
- [ ] Every number regenerated by `analyze_stage3()`; recompute-equality passes.
- [ ] Story = the [§7](#7-result-patterns-and-pre-written-framings) grid cell for the frozen output, signed by OP; any other story logged as a deviation.
- [ ] Prereg-1 and Prereg-2 public timestamps precede the first confirmatory Study 1 run and the first Study 2 run.
- [ ] Every abstract sentence maps to a [§4](#4-core-claims-in-priority-order) row whose condition is met; C1's preregistered status is stated; exploratory estimates in the abstract are labelled "exploratory estimate".
- [ ] Test language only for C1, C2 and a reached family 2, Holm-adjusted; C2 by track with the same-sign rule; strata of ≤ 4 blocks descriptive.
- [ ] All-run denominators; cap-, wall- and turn-bound rates and every preregistered sensitivity reported; prevalence-arm rate beside the static–dynamic gap.
- [ ] Deviation log, triggered fallbacks and design size with its capacity evidence in the supplement.
- [ ] Limitations covers each threat in [06 §15](06_evaluation_protocol.md#15-threats-to-validity-and-mitigations).

**Wording**
- [ ] Banned: "compute-matched"; "humanoid robot" (write "kinematic humanoid avatar standing in for a humanoid robot"); "shadows" as a validated outcome unless DM1a is promoted; "first to verify over time"; "not agents" for a C2 null; "autonomous" (GoalSpecs are human-reviewed; design judgment).
- [ ] Budget sentence exactly "matched on executions, worker-seconds and wall clock; tokens and dollars reported", with the served model version, in the §5 Study 1 setup; the abstract may shorten it to "matched on executions, worker-seconds and wall clock" because it reports [r]× tokens.
- [ ] Every claim scoped "with DeepSeek-V4.1-Flash" (the lock's "V4 Flash" label corrected); S\* is "a single agent under deterministic context management"; DVC is "choreography validity under a fixed reference controller".
- [ ] Study 2 called descriptive and worded "by object group", never "by object"; Robin's 44.5% hallucination figure only as an analogy.

**Anonymity and format**
- [ ] Anonymised repository, bundle and preregistration links; no Example University identifiers, names, account names or paths in PDF, supplement, video or file metadata.
- [ ] Ethics, licence and acknowledgement statements anonymised (institution, Unity licence holder and protocol id restored only at camera-ready).
- [ ] 8 pages including references in the IROS template (or the verified 2027 rule); greyscale-legible figures; video ≈ 1 min and ≤ 10 MB (IROS 2026 rule; ≤ 50 MB zip for RA-L) or the IROS 2027 limit once verified; the call re-read in W17.
- [ ] Abstract within the verified limit (long or ≤ 200-word form); keywords and topic areas chosen.
- [ ] 6-page core PDF builds (RA-L readiness).

**Artefacts, licences, ethics**
- [ ] `verify-bundle` clean on every selected candidate and its replays; RP replayed ≥ 1 bundle per cell; anonymised release package staged.
- [ ] No Tier-3 bytes in the licence audit; [§9](#9-ethics-licence-and-ai-use-statement) variants filled.
- [ ] W1 related-work outcome reflected; ChatScene and LCTGen verified or removed; every cited work in [09](09_references.md).

## 13. Decisions and open items

**Decisions taken in this file.**
1. IROS 2027 is primary, RA-L, CoG 2027 and NeurIPS Evaluations & Datasets are fallbacks 1–3 (KD12); pre-G7 workshop submissions carry no outcomes.
2. The abstract's Study 2 sentence says "by object group" (Hi), correcting the spine's draft ([spine_v2](research/design_history/spine_v2.md) S8.3), whose "by object" predates the glossary's definition of Hi.
3. Story-5's venues include NeurIPS Evaluations & Datasets (if the release is ready), resolving a mismatch between spine S8.1 (benchmark-led Story-4 or Story-5) and S8.6 (Story-5 to CoG or RA-L).
4. 0.2 page moves from §3 and §5 to a compressed statements row; full statements go to Supp. 13 (design judgment).
5. Exactly one of Story-1..5 is selected from the C1 × C2 grid; the W12–W15 draft is written to Story-2 (design judgment).
6. Claims 1a (collisions) and 1b (shadows) appear explicitly, following the claim-to-evidence map in [01](01_research_framing.md#claim-to-evidence-map).
7. Table 1 keeps the spine's column set (S8.4), the same as the template in [06 §13](06_evaluation_protocol.md#13-reporting-templates): DVC per family and track, first-pass validity, the static–dynamic gap with the prevalence-arm rate, worker-minutes median and p90, and the cap-bound rate. The single-context failure signatures (H-R, H-N) move to Supp. 7; the brief's failure-mode question keeps its main-text home in the ≈ 80-word §5 paragraph that reports them.

**Rule conflict for OP.** The claim-to-evidence map in [01](01_research_framing.md#claim-to-evidence-map) (and spine S1) says exploratory estimates never enter the abstract, while [06 §5.5](06_evaluation_protocol.md#55-everything-else) allows them "only as 'exploratory estimate'", and the spine's own draft abstract includes the lint-suite recall (H-L). **Default here:** keep the sentence, labelled "exploratory estimate", because it reports a measured recall with its interval, not a test. OP reconciles the two wordings before Prereg-1 (Fri 11 Dec 2026); if the strict rule wins, the sentence moves to the introduction's contribution list. Flagged for the consistency pass.

| Item | Decision and owner | By |
|---|---|---|
| Venue go/no-go at the MPR check; no preprint or workshop before the IROS anonymity rules are read | OD-16, OP | Fri 22 Jan 2027 (G6) |
| IROS 2027 call: pages, anonymity, preprints, supplement, video, abstract limit, AI-use policy, whether an ethics or AI-use statement is required and counts toward 8 pages | OP (RK14) | When posted (≈ Nov–Dec 2026, estimated) |
| RA-L: supplementary PDF accepted or hosted appendix; whether references count in 6 pages | OP | Before any RA-L submission; by Fri 22 Jan 2027 at the latest |
| Shadow branch: abstract clause, novelty sentence, claim 1b, Fig. 2 panel | OD-13 | Wed 2 Dec 2026 (G2b) |
| C1 status and Title 2 availability | OD-14 | Thu 10 Dec 2026 |
| Family 2 after a C1 demotion, and whether a C2 rejection with disagreeing tracks opens it | OP, in Prereg-1 | Fri 11 Dec 2026 (G3) |
| Exploratory estimates in the abstract (rule conflict above) | OP | Fri 11 Dec 2026 (Prereg-1) |
| Related-work check, final novelty sentence and SceneWeaver wording across 01, 02 and 08 | OP, S3-B38 (RK15) | Fri 6 Nov 2026 (G1a) |
| Licence-statement variants: humanoid source, Unity licence plan, query to Unity | OD-11, OD-5, OD-18 | 6 Nov / 30 Oct / 6 Nov 2026 |
| Ethics-statement variant and data-handling clause | OD-6 | Answer by 20 Nov 2026 |
| RA-L paid pages vs the 6-page core | OD-4 contingency | RA-L route only |
| CoG 2027 call (Fallback 2) and the KC3 route choice | OP | Fri 15 Jan 2027; route at G6 |
