# SceneLab Stage 3 Plan

> **Retired on 2026-10-27 (DEC-60).** The operator retired Studies 1–3, Prereg-1 and Prereg-2. This page is kept
> as the record of the retired plan; nothing in it is still due. Stage 3's one deliverable is now the Stage 3.1
> physical interaction and safety benchmark: [`../stage31/README.md`](../stage31/README.md).

## In plain terms

SceneLab uses language-model agents to build Unity scenes from a text prompt, runs them in the real engine, checks them with ordinary code and repairs them. Stage 3 asks why several cooperating agents should beat one capable agent, separating two explanations: a scene that is right when planned can fail once things move, so the system may need to watch it run; or agents with separate memories may help even with equal tools and budget. Both are tested on new indoor and outdoor scenes with a wheeled robot and a walking human figure; validity is always computed by code, never by a model. The plan runs from 26 October 2026 to a conference submission on 26 February 2027, and every likely result, including "one agent is enough", has a reading written in advance.

## In this file

- [Status](#status)
- [Executive summary](#executive-summary)
- [Key decisions](#key-decisions)
- [Where each research question is answered](#where-each-research-question-is-answered)
- [File index and reading order](#file-index-and-reading-order)
- [Glossary](#glossary)
- [Top risks](#top-risks)
- [Decisions the operator must take first](#decisions-the-operator-must-take-first)
- [Decisions and open items](#decisions-and-open-items)

## Status

**15 October 2026. A plan, not results.** It **assumes Stage 2 is implemented**: its exit gates X1–X6 are closed (visual assessor frozen, accepted repair bundle, cited retrieval, live run lease, clean-clone replay, protected main branch), audited in plan week W0 (from 26 Oct 2026) ([01](01_research_framing.md#stage-2-entry-preconditions)). The [spine](research/design_history/spine_v2.md) is the authoritative design. IDs are expanded at first use and defined in the [glossary](01_research_framing.md#glossary); "(design judgment)" marks a choice, not a sourced fact. As the brief required, the plan was written as markdown files only, and no repository (SceneLab or UniGen) was modified in producing it. On 15 Oct 2026 it was merged into the SceneLab repository under `docs/stage3/` and reconciled with the real Stage 2 close. [00](00_stage2_reconciliation.md) lists every difference from what this plan assumed (a Linux worker, V and X5 on AI-agent evidence, DEC-9 already removed, X4 and X6 already met, a held-out pilot opted in) and the Stage 3 work that closes each gap, without changing the scope. Where this plan and the repository ledger [`docs/status.md`](../status.md) disagree about what exists, the ledger wins.

## Executive summary

### What Stage 3 will answer

The brief ([research/BRIEF.md](research/BRIEF.md)) becomes three studies. **Study 1** (confirmatory): is motion-time evidence needed for valid robot scenes, and, with identical tools, evidence, workflow and budget, do separate agent contexts beat one context following the same steps? **Study 2** (descriptive): should construction agents be organised by object group, by function, one per object, or along Unity's state ownership? **Study 3** (supplement): do grounded asset scouts make fewer wrong licence claims (3a), and do retrieved templates help (3b)? None of the three Nature papers (Lu et al. 2026; Gottweis et al. 2026; Ghareeb et al. 2026) tested an equally equipped single agent ([02 §1.4](02_inspirations_nature_papers.md#14-the-finding-that-frames-this-file)); Study 1 does.

### Central thesis

For hazard-dense robot scenes, validity requires motion-time evidence; whether separate contexts add validity beyond that evidence is measured, not assumed (design judgment; [01](01_research_framing.md#thesis)). Budget-matched studies favour single agents (Kim et al. 2025; Tran & Kiela 2026), so "inconclusive" is the likeliest organisation result; the paper says so in advance.

### Architecture

Agents never edit Unity files: they write typed patches to one scene description, SceneSpec v2, which a deterministic C# builder runs through ten phases (P0–P9), ending in a 30 s PlayMode episode; Python then recomputes every gate. Roles follow how Unity stores state: each field has one writer, scene-wide settings belong to a service or the template, and typed invalidation events mark checks that a change has made stale. Verification is split by evidence type (a functional and a vision critic); every role uses DeepSeek-V4.1-Flash. Scouts only propose assets from open sources, the operator admits each one, and no agent touches the Unity Asset Store, whose terms ban automated access ([research note](research/notes/assets_robots_environments.md) §2; [03 §3](03_agent_architecture.md#3-how-unity-works-and-what-it-forces-on-role-design)).

### The experiment

Two new families (an indoor apartment, an outdoor street yard) each use a Clearpath Jackal wheeled robot and a kinematic humanoid avatar standing in for a humanoid robot. **Track G** holds 32 hazard-dense generation prompts at full size; **Track R** holds 16 repair tasks, each with one hidden motion defect. The primary outcome, **DVC (dynamic-valid completion)**, requires every static and motion-time gate and every scenario obligation (so a requested hazard cannot be deleted) to pass on three jittered replays. Cells: **MA**, the multi-agent system; **MA-static**, MA with plan-time (t = 0) evidence only; **S\*-struct**, one context forced through MA's workflow; **S\***, one free context; plus Track R baselines. Under Holm's correction, **C1** tests hypothesis **H-E** (evidence: MA vs MA-static, Track G) and **C2** tests **H-O** (organisation: MA vs S\*-struct on all 48 blocks, a block being one task under every cell). Cells are matched on executions, worker-seconds and wall clock; tokens are reported. An outcome-blind rule sizes the design from measured capacity ([06 §2](06_evaluation_protocol.md#2-experimental-matrix-run-counts-and-worker-hours)). Study 1 is preregistered on Fri 11 Dec 2026 (Prereg-1), Studies 2 and 3 on Fri 8 Jan 2027 (Prereg-2).

### Timeline, team and venue

Plan weeks W0–W17 end with submission on Fri 26 Feb 2027: build in W0–W6, campaign on one RTX 3060 laptop in W7–W13, analysis and writing in W14–W17 ([07 §5](07_work_plan_timeline_and_risks.md#5-week-by-week-timeline-gates-and-gantt-chart)). The team is two engineers, a part-time operator and principal investigator, and three raters; language-model spend is ≈ US$140–420 (cap US$600). The target is IROS 2027 (IEEE/RSJ International Conference on Intelligent Robots and Systems), deadline Mon 1 Mar 2027, verified only on the IEEE Robotics and Automation Society calendar ([research note](research/notes/gap_venues_2027_deadlines.md) §1): an 8-page letter whose 6-page core ports to IEEE Robotics and Automation Letters (RA-L) ([08 §1](08_paper_plan.md#1-venue-fallbacks-and-dates)).

### Minimum publishable result

Checked on Fri 22 Jan 2027 ([07 §10](07_work_plan_timeline_and_risks.md#10-minimum-publishable-result)): one new family validated (collision, navigation and light-pose gates at 100% recall, no false positives); at least 24 complete Study 1 blocks under Prereg-1, 12 on Track G; matched-cap ledgers; Study 2 on 2 prompts at 5 and 30 objects for three organisations; one worked example verifying offline. Otherwise: RA-L by Fri 30 Apr 2027, or the IEEE Conference on Games 2027.

### Assumed, built and tested

- **Assumed from Stage 2:** typed spec, owned C# builder (Unity 6000.3.25f1), byte-recomputed gates, critics, evolution, tournament, replays, verifiable bundles ([research note](research/notes/scenelab_stage2_map.md) §1), reconciled with the real close in [00](00_stage2_reconciliation.md).
- **Built in Stage 3:** spec v2 with obligations and events; two families; robot drivers; motion-time gates; seeded defects; single-agent controls; campaign daemon ([07 §3](07_work_plan_timeline_and_risks.md#3-task-backlog-with-acceptance-tests)).
- **Carried over from Stage 2 (not Stage 3 scope):** the DEC-9 clean re-run, the held-out A–F pilot (DEC-24), an optional human closure of Stage 2's markers and the deferred repository workstreams WS9–WS14 ([00 §3](00_stage2_reconciliation.md#3-gap-closing-work-added-to-the-plan)); each yields to every Stage 3 gate.
- **Tested:** C1, C2 and secondary estimates; Studies 2 and 3 ([01](01_research_framing.md#hypotheses-nulls-and-preregistered-readings)).

## Key decisions

Key decisions KD1–KD13 are adopted by dated operator decisions or frozen in Prereg-1 ([01](01_research_framing.md#key-decisions-this-file-rests-on)).

| KD | Choice | Rationale (rejected alternative) |
|---|---|---|
| KD1 Confirmatory claims | Holm (α = 0.05) over C1 and C2; C1 becomes an estimate, before the data, if burn-in projects its effect below 0.20; gated tests H-T (MA vs MA-verdict, which sees motion-time gates only as pass/fail) and H-SA (MA vs S\*) only if every confirmatory test rejects ([06 §5](06_evaluation_protocol.md#5-confirmatory-contrasts-and-multiplicity)) | C2 tests the treatment itself (not MA vs S\*, a bundle) |
| KD2 Primary outcome | DVC with obligations, over all started runs | Byte-recomputed (not vision-model scores) |
| KD3 "Multi-agent" | Separate contexts with scoped information; tools and workflow shared with S\*-struct | Rules out "it is the tools" (not new tools only in MA) |
| KD4 Evidence ladder | MA-static → MA-verdict → MA; defects labelled by lintability; a frozen lint suite as competitor | Separates "execution needed" from "time-resolved evidence needed" |
| KD5 Factorised studies | Study 1 varies verification and context separation; Study 2 varies construction | A null on one axis cannot sink the other |
| KD6 Unity contract | SceneSpec v2, write maps, P0–P9, events, assumption ledger, blame map | Mirrors Unity's state (not direct scene-file edits or model-written C#) |
| KD7 Caps | 8 in-loop executions plus 3 replays; worker-seconds and wall from burn-in; US$10 | Executions bind, not wall clock |
| KD8 Robots | Both robots in both families; dynamics claims Jackal-only | No robot × family confound |
| KD9 Assets | Permissive (Tier 1) and Unity Companion License (Tier 2) only | Store terms (not a Store-search agent) |
| KD10 Sizing | Six outcome-blind sizes, chosen at gate G3 (Fri 11 Dec 2026) | Blocks before secondary cells (not a fixed matrix) |
| KD11 Preregistration | Prereg-1 and Prereg-2 on separate build tags | Study 2 finishes over the holidays |
| KD12 Venue | IROS 2027; 6 + 2 core portable to RA-L | Only reachable fixed date (ICRA, AAMAS closed) |
| KD13 Model scope | Claims scoped to DeepSeek-V4.1-Flash; extension EXT-0 repeats C2 with a second model family (withdrawn by DEC-38: no Anthropic model in stage 3, see the ledger) | Multi-agent value is model-dependent (Kim et al. 2025) |

## Where each research question is answered

The brief's fourteen requests B1–B14, quoted verbatim; [01](01_research_framing.md#research-questions) groups them into research questions. Strength codes: **C** confirmatory; **G** gated test; **S** secondary estimate; **D** descriptive; **DES** design argument; **POL** policy; **OFF** offline.

| B | Brief (verbatim) | Where | Answer (design judgment) and strength |
|---|---|---|---|
| B1 | "Learn some inspirations from these papers" | [02 §2](02_inspirations_nature_papers.md#2-the-ai-scientist), [§3](02_inspirations_nature_papers.md#3-co-scientist), [§4](02_inspirations_nature_papers.md#4-robin) (one summary per paper), [02 §5](02_inspirations_nature_papers.md#5-cross-paper-synthesis-shared-patterns-and-why-multi-agent) | 29 mechanisms, one fate each; C2 supplies the matched single-agent baseline none ran (DES + C) |
| B2 | "think how we use multiple agents to add scenes, objects, and their properties" | [03 §5](03_agent_architecture.md#5-how-agents-add-scenes-objects-and-properties) | Typed, ownership-scoped patches to one deterministic builder; agents add scene instances, engineers add scene families offline ([03 §5.1](03_agent_architecture.md#51-who-writes-what-at-which-level)) (DES) |
| B3 | "organize agents hierarchically to control different objects ... assign agents by function" | [03 §4](03_agent_architecture.md#4-by-object-or-by-function-the-answer), [04 §7](04_single_agent_failure_modes_and_ablations.md#7-hierarchical-vs-functional-vs-hybrid-construction-study-2) | Neither pure form: construction follows Unity's state ownership; the brief's four functions become the Layout, Placement, Motion and Physics roles of the by-function organisation ([03 §4.2](03_agent_architecture.md#42-organising-by-function)); Study 2 compares by function, by object group, per object and the hybrid (DES + D) |
| B4 | "search for suitable models in the Unity Asset Store" | [03 §11](03_agent_architecture.md#11-asset-template-and-open-source-scouts-asset-admission) | Agents may not query the Store; scouts write Store search strings for a human (POL + S) |
| B5 | "learn from templates or existing open-source projects" | [03 §12](03_agent_architecture.md#12-learning-from-templates-and-open-source-projects) | Templates become typed fragments via owned extractors; Study 3b tests them (DES + S) |
| B6 | "design the agent roles based on how Unity actually works" | [03 §3](03_agent_architecture.md#3-how-unity-works-and-what-it-forces-on-role-design) | Roles follow per-object vs global state and silent invalidation (DES) |
| B7 | "why using a single agent is insufficient ... identify the failure modes of a single agent" | [04 §4](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy), [§5](04_single_agent_failure_modes_and_ablations.md#5-the-why-multi-agent-argument-as-a-chain-of-tests) | Twelve failure modes coded per run; C2 and H-SA test sufficiency (C + G) |
| B8 | "similar to conducting ablation tests for our multi-agent components" | [04 §5.2](04_single_agent_failure_modes_and_ablations.md#52-component-ablation-ledger) | Ablation ledger naming what each contrast identifies and what none does (C + S + OFF) |
| B9 | "build the cases for why you need to add those elements ... why we need interactive refinement" | [04 §6](04_single_agent_failure_modes_and_ablations.md#6-the-case-for-each-nature-paper-element), [02 §5.3](02_inspirations_nature_papers.md#53-the-briefs-example-why-interactive-refinement) | One case per element; refinement tested against MA's best first-round draft, unrefined (C + S) |
| B10 | "specify the lighting location and the spatial relationships ... whether the shadows still make sense or whether there are collisions in more complex setups" | [04 §9](04_single_agent_failure_modes_and_ablations.md#9-worked-example-shadows-and-collisions-under-motion), [05 §9](05_environments_assets_and_benchmarks.md#9-seeded-defect-library), [05 §8.3](05_environments_assets_and_benchmarks.md#83-difficulty-strata) | Collisions and light poses under motion are hard gates (C); rendered shadows only if validated on Wed 2 Dec 2026; specified relations are a static gate and protected in motion by the prop-displacement gate; "more complex setups" are hazard-dense prompts, hazard-load strata and Study 2's 5-to-30-object scaling (D) |
| B11 | "One may have humanoid or wheeled robots, and we can place them in indoor rooms or outdoor environments" | [05 §4](05_environments_assets_and_benchmarks.md#4-the-scene-families) | Both robots in both families; physical humanoid robots exploratory only (DES + D) |
| B12 | "There are many assets available online and we can search and get some inspirations" | [05 §7](05_environments_assets_and_benchmarks.md#7-online-sources-for-inspiration-and-how-the-scouts-use-them) | Licence-clean bundles with provenance; Store packs inspire humans only (POL) |
| B13 | "reaches a conference-letter level report" | [07 §5](07_work_plan_timeline_and_risks.md#5-week-by-week-timeline-gates-and-gantt-chart), [08 §7](08_paper_plan.md#7-result-patterns-and-pre-written-framings) | Preregistered IROS 2027 letter, fallbacks, minimum result (deliverable) |
| B14 | "assume Stage 2 of SceneLab is implemented"; "the UniGen repo" | [01](01_research_framing.md#stage-2-entry-preconditions), [02 §7](02_inspirations_nature_papers.md#7-unigen-as-the-sequential-baseline) | X1–X6 met at the Stage 2 close (X1 and X5 on AI-agent evidence), audited in W0, every gap closed in [00](00_stage2_reconciliation.md); a Track R baseline reproduces UniGen's information flow, never its numbers (UniGen 2025; POL) |

## File index and reading order

### Plan files

- [00 Stage 2 as it closed](00_stage2_reconciliation.md): what Stage 2 actually delivered, the gaps against this plan's assumptions, and the Stage 3 work that closes them.
- [01 Research framing](01_research_framing.md): questions, thesis, hypotheses and null readings, entry checks, glossary.
- [02 Nature-paper inspirations](02_inspirations_nature_papers.md): paper summaries, 29 mechanism fates, synthesis, UniGen and prior work.
- [03 Agent architecture](03_agent_architecture.md): Unity-grounded roles, organisation, spec and patches, invalidation, scouts, refinement loop.
- [04 Failure modes and ablations](04_single_agent_failure_modes_and_ablations.md): failure taxonomy, chain of tests, ablation ledger, Study 2, worked example.
- [05 Environments and benchmarks](05_environments_assets_and_benchmarks.md): families, robots, licences, tasks, defect library, gates, metrics.
- [06 Evaluation protocol](06_evaluation_protocol.md): matrix, budgets, statistics, preregistration, raters, offline studies, threats.
- [07 Work plan](07_work_plan_timeline_and_risks.md): backlog, person-days, weekly plan, gates, budgets, risks, fallbacks.
- [08 Paper plan](08_paper_plan.md): venue, abstract, claims, figures, pre-written stories, checklist.
- [09 References](09_references.md): every cited source, why and where; items to verify.

### Implementation artifacts

- [assets/](assets/README.md): the asset admission packages and the catalogue manifest draft (WS-F, DEC-35), prepared by the procurement lane for the operator to admit or reject; with the T8 licence record, the OD-10 mesh-licence emails and the OD-18 draft.

### The research folder

- [research/BRIEF.md](research/BRIEF.md): the user's questions, verbatim.
- [research/notes/](research/notes/): 18 research notes with sources and confidence tags ([09 §9.1](09_references.md#91-research-notes)); [research/notes/digest/](research/notes/digest/) holds one digest per note.
- [research/design_history/](research/design_history/): the four drafts, `spine_v1.md`, `spine_v2.md` (authoritative; sections S10 decision log, S11 review resolution) and [judging_and_progress.md](research/design_history/judging_and_progress.md), plus the three spine reviews (`review_*.md`), the sixteen per-file reviews ([file_reviews/](research/design_history/file_reviews/)) and earlier versions of the plan files ([file_snapshots/](research/design_history/file_snapshots/)).
- [research/process/](research/process/): the workflow scripts that produced the plan and a historical recovery guide.

### How the plan was produced

1. Research notes: 18 deep reads of sources and gaps, then digests.
2. Four independent drafts: science-first, Unity-systems-first, feasibility-first, mechanism-first.
3. Three judges (programme committee, principal investigator, engineering) scored them.
4. Synthesis: the science-first draft, with grafts, became spine v1.
5. Adversarial review: three lenses (question coverage, "Reviewer 2", feasibility and facts) raised 3 critical, 28 major and 13 minor findings, all resolved in spine v2.
6. Per-file writing, accuracy and quality reviews, revision, consistency pass; references and README last.
7. Merge into the repository and reconciliation with the real Stage 2 close (15 Oct 2026): [00](00_stage2_reconciliation.md).

### Recommended reading order

[00](00_stage2_reconciliation.md) (Stage 2 as it closed), [01](01_research_framing.md), [04](04_single_agent_failure_modes_and_ablations.md), [02](02_inspirations_nature_papers.md), [03](03_agent_architecture.md), [05](05_environments_assets_and_benchmarks.md), [06](06_evaluation_protocol.md), [07](07_work_plan_timeline_and_risks.md), [08](08_paper_plan.md); [09](09_references.md) as needed.

## Glossary

Every ID and acronym is defined in the [glossary in 01](01_research_framing.md#glossary) and expanded at first use in each file.

## Top risks

The top five of risks RK1–RK21 ([07 §8](07_work_plan_timeline_and_risks.md#8-risk-register)); likelihood/impact in brackets (H high, M medium).

| Risk | Mitigation |
|---|---|
| RK1 build overrun: 68.5 of 70 person-days booked in W0–W6 (H/H) | Build cuts committed; slip rules pre-written |
| RK5 jobs slower than planned, 149–200 s vs 85–120 s (H/H) | Warm snapshot; capture drop order; smaller design |
| RK8 no dynamic gap, or C1 too small to test (M/H) | One template-hardening pass; C1 demoted before the data |
| RK16 Unity Personal licence ineligible (M/H) | Student or university licence; paid seats as fallback |
| RK19 obligations make DVC nearly unattainable (M/H) | Tolerances fixed before Prereg-1 |

## Decisions the operator must take first

Operator decisions OD-1 to OD-20 are dated in [07 §7](07_work_plan_timeline_and_risks.md#7-operator-decisions-and-deadlines).

| By | Decision |
|---|---|
| Before W0 (recommended) | OD-20 the Stage 2 carry-over calendar: the DEC-9 clean re-run and the held-out pilot in the window Fri 16–Sun 25 Oct ([00 §4](00_stage2_reconciliation.md#4-the-stage-2-carry-over-calendar)); OD-3 early if possible |
| Fri 30 Oct 2026 (entry gate G0) | OD-1 adopt KD1–KD4 and KD13; OD-2 caps; OD-3 confirm the removal of the Stage 2 DEC-9 leak (defect constants in the evolution prompt; done on 13 Oct) and approve a clean re-run; OD-4 budget; OD-5 a Unity licence for every machine; OD-6 ethics query; OD-17 a 256k-token single-agent input cap; OD-19 the staffing route (people, or AI agents as in Stage 2); consequences of entry items still open |
| Fri 6 Nov 2026 | OD-7 book raters and replayer; OD-8 unattended-operation settings (Ubuntu, DEC-14); OD-11 humanoid source; OD-18 optional query to Unity |

## Decisions and open items

Flagged for the operator before Prereg-1:

1. Whether exploratory estimates may enter the abstract ([08 §13](08_paper_plan.md#13-decisions-and-open-items)).
2. Whether gated tests open on C2 alone after a C1 demotion ([06 §5.4](06_evaluation_protocol.md#54-second-family-serial-gatekeeping)); whether a zero Track R estimate agrees in sign ([04 §11](04_single_agent_failure_modes_and_ablations.md#11-decisions-and-open-items)).
3. Whether reserve Track G prompts are written so C1 survives a single-family fallback ([07 §12](07_work_plan_timeline_and_risks.md#12-decisions-and-open-items)).
4. The week-W1 related-work check (2–6 Nov 2026): novelty sentence and unsourced citations ([09 §10](09_references.md#10-citations-that-could-not-be-fully-sourced)).
5. OD-19, the staffing route: Stage 2 had no human raters, replayer or engineers in this plan's sense ([00 §9](00_stage2_reconciliation.md#9-decisions-and-open-items)).
