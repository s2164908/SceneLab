# Work plan, timeline and risks

> **Retired on 2026-10-27 (DEC-60).** The operator retired Studies 1–3, Prereg-1 and Prereg-2. This page is kept
> as the record of the retired plan; nothing in it is still due. Stage 3's one deliverable is now the Stage 3.1
> physical interaction and safety benchmark: [`../stage31/README.md`](../stage31/README.md).

## In plain terms

Stage 3 runs for eighteen weeks, from Monday 26 October 2026 to a conference submission on Friday 26 February 2027, with two full-time engineers, a principal investigator who also operates the system, and three part-time raters. The first seven weeks build the new indoor and outdoor scenes, the two robots, the checks that watch a scene while it moves, and the agent conditions to be compared. The next seven weeks run the experiments on one laptop, attended in the first week and unattended after that, including over the summer holidays; the last four weeks analyse the results and write the paper. The build window is almost fully booked, so every cut, fallback and stopping rule is written down now, before any result exists: a slip then shrinks the study in a planned and balanced way instead of biasing it. The size of the experiment is chosen by a published rule from measured job times and measured unattended capacity, and a minimum publishable result checked in late January decides whether the paper goes to the main robotics conference or to a fallback venue.

## In this file

- [§0 Identifiers used in this file](#0-identifiers-used-in-this-file)
- [§1 Starting point and the week-0 entry checklist](#1-starting-point-and-the-week-0-entry-checklist)
- [§2 People, capacity and workstreams](#2-people-capacity-and-workstreams)
- [§3 Task backlog with acceptance tests](#3-task-backlog-with-acceptance-tests)
- [§4 Person-day budget, build cut ladder and slip rules](#4-person-day-budget-and-build-cut-ladder)
- [§5 Week-by-week timeline, gates and Gantt chart](#5-week-by-week-timeline-gates-and-gantt-chart)
- [§6 Compute, worker-hour, dollar and human-time budgets](#6-compute-worker-hour-dollar-and-human-time-budgets)
- [§7 Operator decisions and deadlines](#7-operator-decisions-and-deadlines)
- [§8 Risk register](#8-risk-register)
- [§9 Fallbacks, confirmatory status, cut ladders, kill criteria and extensions](#9-fallbacks-cut-ladders-kill-criteria-and-extensions)
- [§10 Minimum publishable result](#10-minimum-publishable-result)
- [§11 Definition of done](#11-definition-of-done)
- [§12 Decisions and open items](#12-decisions-and-open-items)

### What this file answers from the brief

| Request in the brief (verbatim; [research/BRIEF.md](research/BRIEF.md)) | Where this file answers it |
|---|---|
| "assume Stage 2 of SceneLab is implemented" | §1: what is assumed, audited item by item in week 0 and signed at the first gate |
| "make a Stage 3 plan that answers these research questions and reaches a conference-letter level report" | §5 timeline to submission; §10 minimum publishable result; §11 definition of done; venue choice in [08 §1](08_paper_plan.md#1-venue-fallbacks-and-dates) |
| "We can use the SceneLab to test a couple of environments. One may have humanoid or wheeled robots, and we can place them in indoor rooms or outdoor environments." | Environment and robot workstream (§2.3), its backlog (§3.2), the family gates (§5.2) and the robot and family fallbacks (§9.1) |
| "There are many assets available online and we can search and get some inspirations." | Procurement workstream (§2.3), Study 3 tooling (§3.3), asset admission and catalogue freeze (§3.5), licence decisions (§7) |

This file is the operational companion to [06](06_evaluation_protocol.md) (what is measured and analysed) and [08](08_paper_plan.md) (what is written and where). The arithmetic scripts behind every hour and dollar figure are reproduced in section S10.4 (the arithmetic appendix) of the design spine ([spine v2](research/design_history/spine_v2.md)).

---

## 0. Identifiers used in this file

Every identifier below is defined once here and again in the project [glossary](01_research_framing.md#glossary). Later sections use the short form.

| Identifier | Meaning |
|---|---|
| **E1, E2** | Engineers: E1 backend, orchestration and agents; E2 Unity, evidence and evaluation (Stage 2 staffing decision DEC-5; Stage 2 itself was built by AI agent lanes under DEC-11, so the route is confirmed at OD-19, [00 §6.1](00_stage2_reconciliation.md#61-operator-decisions)) |
| **OP** | Operator and principal investigator |
| **RA, RB, RC; RP** | Raters (RA writes generation prompts and runs no agents; RB is blind to seeded defects; RC is backup rater and second coder); independent replayer outside the build team |
| **pd; FTE; pp; MiB** | Person-day; full-time equivalent; percentage points; mebibytes (2^20 bytes) |
| **W0–W17** | Plan weeks: W0 = Mon 26 Oct 2026 … W17 = Mon 22 Feb 2027 |
| **G0–G8** | Dated gates: G0, G1a–G1c, G2a (apartment), G2b (yard), G3 (first preregistration), G3b (second), G4–G8 (campaign progress, results freeze, submission) |
| **WS-A..WS-H, WS-CO; S3-B01..S3-B46** | Workstreams (§2.3; WS-CO is the Stage 2 carry-over, [00 §5](00_stage2_reconciliation.md#5-the-repositorys-stage-3-workstreams-ws7ws14-in-this-plan)); backlog items (§3; S3-B41–S3-B46 are the carry-over items of §3.7). Stage 1/2's backlog items T00–T20 are a different series from the robot smoke tests T1–T14, and the repository's workstreams WS7–WS14 are a different series from WS-A..WS-H |
| **Velocity** | Per engineer at G1b: the share of that engineer's planned W0–W2 person-days whose work is complete (definition in §4.3; design judgment) |
| **X1–X6** | Stage 2 exit gates: V frozen; accepted repair bundle; cited retrieval inside a real Stage 2 condition-E or condition-F run; run-ownership lease live-verified; clean-clone replay; reviewed PR (pull request), CI (continuous integration) and protected main. All six were met by 15 Oct 2026, X1 and X5 on AI-agent evidence ([00 §1](00_stage2_reconciliation.md#1-what-the-plan-assumed-and-what-stage-2-delivered)) |
| **DEC-n** | Stage 1/2 decisions: DEC-2 timing caps, DEC-4 no model-written C#, DEC-5 staffing (reopened by DEC-11: AI agent lanes), DEC-9 seeded-defect target constants leaked into the evolution prompt (removed 13 Oct 2026), DEC-10 budget and GPU booking for the remaining Stage 2 D/F campaign slots (superseded by DEC-15 and DEC-16), DEC-13 accepted demonstration bundles published as GitHub release assets, DEC-14 the Linux worker, DEC-17 AI agent raters for V, DEC-23 an agent's replay accepted as X5, DEC-24 the held-out A–F pilot opted in, DEC-25 the agent-calibrated V kept, DEC-26 containment elevation granted and no second worker, DEC-27 the callback acknowledgement design ([00 §1](00_stage2_reconciliation.md#1-what-the-plan-assumed-and-what-stage-2-delivered)) |
| **A–F; V; smoke job** | Stage 2's condition ladder (F = Stage 2 condition D plus three vision trajectories and meta-review, a stretch cell here); its visual assessor (agent-calibrated, DEC-17 and DEC-25), descriptive only; its timing reference job (70.2 s warm, 150.0 s cold on the retired Windows worker; 111.4 s cold on the Linux worker) |
| **Study 1, 2, 3a, 3b** | Why multi-agent (confirmatory); construction organisation (descriptive); asset grounding; template exemplars |
| **Track G, Track R; prevalence arm** | Non-seeded hazard-prompt track; seeded dynamic-defect repair track (a *block* is one task under every cell of its track); 16 prompts written without the hazard template |
| **MA; MA-static; MA-verdict; MA-1shot** | Multi-agent cell with motion-time evidence (planners, two critics, evolution, ranker in separate contexts); MA with t = 0 evidence only; MA with dynamic gate names and pass/fail only; MA's best first-round candidate replayed without refinement |
| **S\*; S\*-struct; S\*-static** | One free tool-using context with the same tools and evidence; one context forced through MA's rounds, strategies, pushed critic evidence and stop rule; S\* with t = 0 evidence only (extension EXT-3) |
| **A; B×3; B(k = 1)** | Sequential role chain reproducing UniGen's information flow (UniGen 2025), seeing only error and failed-gate names; three execution-feedback chains, best selected; first chain alone |
| **SC, Fn, Hi, Hi-obj, Hy, Hy−inv; N** | Study 2 organisations: single context; by function; by object group; one owner per object; hybrid along Unity's state ownership; hybrid without notifications. N is the number of objects in a Study 2 scene (N ∈ {5, 30}) |
| **C1 = H-E; C2 = H-O; H-T, H-SA; PC-R** | Confirmatory tests (C1: MA vs MA-static on Track G; C2: MA vs S\*-struct on all blocks). Gated family-2 tests (H-T: MA vs MA-verdict; H-SA: MA vs S\*): their cells always run; they are tested by Holm's step-down procedure at α = 0.05 only if every confirmatory hypothesis is rejected (after a C1 demotion, Prereg-1 states whether the gate opens on C2 alone; recommended), otherwise reported as estimates (serial gatekeeping, key decision KD1). PC-R: Track R positive control |
| **DVC; DVC-heldout; DVC-all** | Dynamic-valid completion, the primary outcome: every static and motion-time hard gate and scenario obligation passes on three jittered replays, recomputed by non-model code; the same on held-out seeds 44, 55 and 66 with wider jitter, seed 66 also swapping the reference controller; DVC including demoted gates |
| **DM1–DM6; LPI; OB-\*; CM1–CM2; IDR** | Motion-time metrics: DM1 shadows (DM1a presence, DM1b ghost, DM1c bearing and temporal ratio, DM1d renderer–geometry agreement), DM2 collisions (DM2a robot–obstacle, DM2b limb–prop), DM3 navigation, DM4 feet (DM4a skating, DM4b foot–floor penetration), DM5 Jackal tip-over, DM6 wheel slip; light-pose invariance; scenario obligations (OB-MOVE, OB-PROX, OB-LIGHT, OB-SHADOW, OB-ROBOT); coupling metrics; intent-drift rate |
| **D1–D17 (D13 retired), R01–R16, RR1–RR7, CAL1–CAL4** | Seeded defects, Track R slots, reserve defects, calibration fixtures ([05 §9](05_environments_assets_and_benchmarks.md#9-seeded-defect-library)) |
| **VIS-0, LINT-spec, LINT-geom, EMERGENT** | Lintability classes: visible in t = 0 evidence (a negative control); catchable by a spec-structure lint; catchable by a geometric or kinematic forward lint; depends on physics or animation outcomes not stated in the spec |
| **P0–P9; SceneSpec v2, GoalSpec v2, RoleWriteMap, DiffEngine** | Deterministic build phases; typed scene spec; frozen task spec with obligations; per-role write map; code computing a patch's invalidation events ([03 §7](03_agent_architecture.md#7-scenespec-v2-goalspec-v2-and-the-typed-patch-protocol)) |
| **ShadowProbe; streams A, B; exposure gate** | Owned per-pixel shadow shader pass; 0.5 s chase-camera and 1.0 s fixed-camera probe streams; `H.exposure_window`, a check on linear-EXR region-of-interest medians, hard only if calibrated on CAL4 ([05 §11.3](05_environments_assets_and_benchmarks.md#113-exposure)) |
| **L-gate; differential canary; L-sim** | Prompt-leakage constant scan; a test that the study prompt does not raise defect-naming accuracy over a neutral prompt (S3-B17); frozen kinematic simulator (offline competitor only) |
| **O1–O8; FM, MAST** | Offline studies; failure-mode codes and the Multi-Agent System failure Taxonomy (Cemri et al. 2025) ([04 §4](04_single_agent_failure_modes_and_ablations.md#4-failure-mode-taxonomy)) |
| **Asset Scout, Asset Surveyor; `TemplateExtractor`** | Grounded asset-search agents; owned template-to-fragment extractor ([03 §11](03_agent_architecture.md#11-asset-template-and-open-source-scouts-asset-admission)) |
| **Prereg-1, Prereg-2; OSF** | Preregistrations on Fri 11 Dec 2026 and Fri 8 Jan 2027; Open Science Framework |
| **`analyze_stage3()`; `verify-bundle`; `runtime.lock`** | Analysis entry point that recomputes every table; offline bundle verifier (zero model calls); locked runtime manifest (Unity version, packages, GPU driver, OS build, template and snapshot hashes) |
| **TP1–TP3; DP1–DP6; S-PROBE, S-URP, S-STEP; T1–T14** | Timing probes; DeepSeek API probes; week-1 spikes (shadow-probe route, hash-stable runtime URP override, `captureDeltaTime` stepping); robot smoke tests |
| **KD1–KD13; S-plus … S-min/FB5** | Key design decisions (KD7 = per-run caps); outcome-blind design sizes ([06 §2.3](06_evaluation_protocol.md#23-design-sizes-runs-demand-and-test-sizes)) |
| **C, H, u** | Capacity: projected campaign worker-hours over W7–W13; scheduled campaign hours per week; duty factor measured in a saturated window (§6.3) |
| **BC1–BC7; CL1–CL4; FB1–FB12; KC1–KC5** | Build cut ladder (§4.3); campaign cut ladder, fallbacks, kill criteria (§9) |
| **OD-1..OD-20; RK1–RK21; EXT-0..EXT-8; MPR** | Operator decisions (§7); risks (§8); extensions, EXT-6 retired (§9.5); minimum publishable result (§10) |
| **s, g, r, p01, Δ1; p50/p90/p99** | Burn-in estimates (static-valid rate; dynamic-invalid share; repair rate; share of blocks where only the comparator passes); projected C1 effect s·g·r; burn-in percentiles |
| **Tier 1, UCL, Tier 3** | Permissive licences (CC0, MIT-0, Apache-2.0, BSD-3); Unity Companion License (Tier 2); excluded licences |
| **Robots and toolkits** | Clearpath Jackal (wheeled reference robot); Starter Assets (Unity's humanoid character package, the kinematic avatar's source); Unitree G1 (a humanoid robot model, extension only); ML-Agents (Unity's Machine Learning Agents toolkit) and its Walker example agent (extension only) |
| **Other acronyms** | URP Universal Render Pipeline; OS operating system; API application programming interface; GPU and VRAM graphics processor and its memory; WSL Windows Subsystem for Linux (retired with the Windows worker, DEC-14); X11 the Linux window system in which the worker's Unity renders; systemd the Linux service manager; EXR OpenEXR float image; IROS, RA-L, CoG, RAS (IEEE robotics conference, letters journal, Conference on Games, Robotics and Automation Society); EXU Example University; DTO data transfer object; LTS long-term support; NavMesh Unity's navigation mesh; EditMode and PlayMode Unity's two test contexts; SSD solid-state drive; S3-compatible store an object store that speaks the Amazon S3 API; κ and α Cohen's kappa and Krippendorff's alpha (agreement statistics) |

---

## 1. Starting point and the week-0 entry checklist

### 1.1 Stage 3 start assumption

Stage 3 assumes Stage 2 is implemented, defined as **exit gates X1–X6 closed** ([research note](research/notes/scenelab_stage2_pm_report_2026-10-09.md)). The assumed system ([research note](research/notes/scenelab_stage2_map.md) §1, §6, §8, §10): Unity 6.3 LTS (`6000.3.25f1`, URP 17.3) on one Lenovo Legion 5 laptop (RTX 3060 Laptop 6 GB, 16 GB RAM; Windows 11 Home when the plan was drafted, Ubuntu 26.04.1 with Unity on Vulkan since 14 Oct 2026, DEC-14) running one Unity job at a time as three fenced batch launches; a typed `SceneSpec` for the `pipe_v1` family, an owned C# builder, 14 hard gates recomputed from bytes, critics, evolution, a pairwise tournament, three-seed replay and offline-verifiable bundles; `scenelab benchmark` with a resumable fsynced ledger, matched randomised blocks and evaluation seed 20261004, but **no scheduler daemon**. Measured timing: smoke job 70.2 s warm, 150.0 s cold; 17–51 min and US$0.06–0.19 per logged real run (four runs; [research note](research/notes/scenelab_stage2_map.md) §6); ≈ 149 s per job fitted to those runs ([research note](research/notes/gap_unity_throughput.md), Bottom line item 2 and §4). The 24-run A/B campaign gave identical first-pass success (6/12 vs 6/12) but hard-failure repairs of 0/6 without execution feedback vs 6/6 with it.

**As Stage 2 actually closed (15 Oct 2026).** X1–X6 are all met, X1 and X5 on AI-agent evidence (DEC-17, DEC-23); DEC-9's constants were removed on 13 Oct; X4 was verified live; the D/F comparison ran in full (D 11/12, F 10/12 accepted; no claim); real Linux jobs average ≈ 116 worker-seconds; and the operator opted in to a 180-run held-out pipe pilot (DEC-24). [00](00_stage2_reconciliation.md) lists every difference from the assumption above and the work that closes it; where they disagree, 00 wins.

Stage 3 starts on **Mon 26 Oct 2026 (W0)**, an audit week that confirms this assumption item by item.

### 1.2 What is assumed, what is built, what is tested

| Layer | Assumed from Stage 2 | Built in Stage 3 | Research claim to be tested |
|---|---|---|---|
| Engine and worker | Unity 6000.3.25f1, URP 17.3, fenced batch jobs, template hashing, one worker (Ubuntu, Vulkan; DEC-14) | Daemon as systemd services in a persistent X11 session, X4 re-check under the daemon, night soak, warm snapshots per family, off-machine store (OD-9) | None (infrastructure) |
| Contracts | `SceneSpec` v1 and the Stage 2 role contracts | SceneSpec v2, GoalSpec v2 with obligations, RoleWriteMap, events, blame map ([03 §7](03_agent_architecture.md#7-scenespec-v2-goalspec-v2-and-the-typed-patch-protocol)) | Unity-aligned ownership and dynamic conflicts (Study 2, descriptive) |
| Scenes and robots | `pipe_v1`, kinematic waypoint robot | `apartment_v1`, `street_yard_v1`, Clearpath Jackal and a kinematic humanoid avatar in both ([05 §4](05_environments_assets_and_benchmarks.md#4-the-scene-families)) | Family × robot strata (descriptive) |
| Evidence | 14 pipe gates | DM1–DM5, LPI, obligations, probe streams, seeded defects with lintability labels | Whether rendered-shadow presence (DM1a) validates |
| Agents and cells | Conditions A–F | MA family, S\*, S\*-struct, B×3, A, replay-only arms, Study 2 orchestrators ([04 §5](04_single_agent_failure_modes_and_ablations.md#5-the-why-multi-agent-argument-as-a-chain-of-tests)) | C1, C2, H-T, H-SA, secondary estimates |
| Evaluation | All-run denominators, replay rule, bundles | Two preregistrations, `analyze_stage3()`, rater sessions, lint suite and L-sim ([06 §8](06_evaluation_protocol.md#8-preregistration)) | Metric validity (per-gate acceptance); offline reproduction |
| Assets | Owned material allowlist | Tier 1/UCL catalogue with provenance; Asset Scout and Asset Surveyor; template extractors | Grounded scouts make fewer wrong licence claims (Study 3a) |

### 1.3 W0 entry checklist (S3-B01, signed at G0)

| # | Item | Blocking by | Owner | If still open |
|---|---|---|---|---|
| 1 | **DEC-9** target constants in the evolution prompt (removed 13 Oct 2026 by A3-003) | **Before any run** | E1 | Removal confirmed by prompt hash and L-gate v1 in CI (S3-B02). A 12-run clean re-run of the 6 hard-failing pipe A/B blocks (S3-B41) runs on the **Stage 2 tag `v0.1.0-research-prototype` and the Linux runtime lock** under the Stage 2 configuration as run (its B allowed at most 2 debug descendants per root, not 6, and each B run used 1: the S3-B41 memo, `artifacts/engineering-v1-ab-dec9-r1/memo.md`), in the carry-over window before W0 if OD-3 approves it then, otherwise in W5; the paper cites 0/6 vs 6/6 only with the re-run reported (§3.5) |
| 2 | Scheduler/worker daemon (none exists at the close) | G1b | E1 | Built on `scenelab benchmark` as systemd services in a persistent X11 session (3.75 pd, S3-B06); else FB6 (attended operation) |
| 3 | **X4** lease live-verified (met 14 Oct 2026 on the real editor) | G1b (re-check) | E1 | Re-checked under the new daemon inside the W2 night soak, reusing Stage 2's recorded live checks (S3-B07); if the re-check fails, G1b is not signed and the daemon is fixed before the soak is repeated |
| 4 | **TP1** timing probe on the Linux worker (10 warm pipe jobs with `-timestamps`; snapshot copy time; bytes per job; reference ≈ 116 worker-seconds per real Linux job) | G0 | E1 + E2 | G0 records TP1 as an open exit item with the unexplained share logged; TP1 repeats in W1 and must close by G1a. Until it explains ≥ 90% of job wall, pre-campaign hours and storage are planned at the 200 s scenario (design judgment). The size rule is unaffected: it uses the burn-in p50 at G3 (§6.3) |
| 5 | **Unity licence plan for every machine that runs Unity** (worker, E1 and E2 development machines, RP) | **G0 (OD-5)** | OP | G0 is not signed and Unity work from Mon 2 Nov is blocked (OD-5). Unity's plans page restricts Unity Personal to gaming and entertainment uses and excludes industry customers (fetched 2026-10-15; [spine v2](research/design_history/spine_v2.md) S1.7, feasibility review F7; no delivered research note carries this fact). Preferred: Student plans for enrolled members or a university licence (publication terms to verify). W0 Unity work runs under the existing Stage 2 licence; if OD-5 changes the licence, each machine is re-activated and the smoke job and `runtime.lock` check are re-run before G1a (RK16). If neither route is confirmed, paid seats are the contingency (§6.6). Recorded in `runtime.lock`. The Linux worker runs an active Personal licence at the close; a re-activation re-runs `scenelab runtime-lock --graphics-api Vulkan` and the S0 smoke |
| 6 | **Off-machine evidence store** (OD-9; DEC-13 publishes only accepted demonstration bundles as release assets, and DEC-14's reinstall lost the raw evidence kept on the worker) | G2a | E1 | G2a not signed (OD-9); further consequence decided by OP at G0 (open item, §12). Closure route: an S3-compatible object store, or a nightly-mirrored 2 TB SSD |
| 7 | **X6** PR, CI, protected main (met since 13 Oct 2026, DEC-12) | W0 (confirm) | E1 | The audit confirms branch protection and the required check; if either has lapsed, signed tag and archived local CI log, as a deviation |
| 8–10 | X1 V frozen (met with two AI agent raters, DEC-17, DEC-25); X2 accepted repair (met); X3 cited retrieval (met; relevance poor) | Not blocking | OP | V stays descriptive in any case; optional human closure of the calibration marker (S3-B44); search stays off in Study 1 |
| 11 | X5 clean-clone replay (met 15 Oct by an AI agent's replay, DEC-23) | Before submission | OP | Stage 3's own replay: RP replays ≥ 1 bundle per cell in W13, and the Stage 2 reference if S3-B44 runs; FB12 if no person is available |
| 12 | Stage 2 D/F comparison (DEC-16 re-ran all 24 slots on Linux: D 11/12, F 10/12 accepted) | Not blocking | OP | Done; not cited as evidence (four fixtures, no claim) |
| 13 | **Linux worker operations** (DEC-14): updates held, sleep masked, persistent X11 session, services ([00 §3.3](00_stage2_reconciliation.md#33-linux-worker-operations)) | G1b (OD-8) | E1 + OP | Night soak not valid; FB6 if it cannot be made to pass (RK20) |
| 14 | **Staffing route** for E1, E2 and the human roles (DEC-11, DEC-17, DEC-23) | **G0 (OD-19)** | OP | Bookings under OD-7 proceed for people; a role without a person follows FB12 and its results are labelled agent-rated |
| 15 | **Stage 2 carry-over** (DEC-9 re-run; the held-out pilot of DEC-24) | Not blocking (OD-20) | OP | Runs only in the carry-over window, on W0–W4 nights and after G7 (§3.7; [00 §4](00_stage2_reconciliation.md#4-the-stage-2-carry-over-calendar)); never delays a Stage 3 gate |

This checklist carries the same items as the Stage 2 entry table in [01](01_research_framing.md#stage-2-entry-preconditions); where an item's gate passes with it still open, the consequence is stated first and the closure route follows. Also started in W0: DP1–DP6, T8 (Starter Assets import and licence hash), S-PROBE, OD-1..OD-7, OD-17 and OD-19, rater booking, the ethics query. **G0 (Fri 30 Oct):** entry table signed; DEC-9 removal confirmed; TP1 explains ≥ 90% of Linux job wall; licence plan and staffing route decided.

---

## 2. People, capacity and workstreams

### 2.1 People

| Person | Allocation | Role in Stage 3 | Independence constraint |
|---|---|---|---|
| E1 | Full time (on call W8–W9) | Python contracts and verifier, operations, agent cells, preregistration packages, analysis; paper lead | Sees only pooled integrity reports and the harness-only interim until the W13 ledger freeze (Fri 29 Jan; [08 §11](08_paper_plan.md#11-writing-schedule-and-ownership)) |
| E2 | Full time (on call W8–W9) | Unity builder, families, robot drivers, telemetry and probes, fixtures, snapshots, lint suite | As E1; writes the lint suite and L-sim from class descriptions, not fixtures |
| OP | ≈ 0.3–0.4 FTE (itemised in §6.7) | Decisions, asset admission, Track G GoalSpec sign-off, related-work check, preregistrations, deviations, venue | As E1 |
| RA | ≈ 16 h (+ 3–4 h if the conditional W6 hardening pass runs, §5.3) | Track G prompts, rater sessions, Study 3a checking | Does not run agents; did not build the system |
| RB | ≈ 18 h | Defect-blind Track R GoalSpec review, prevalence prompts, rater sessions, Study 3a checking, FM/MAST coding | Never sees the defect list or fixtures before the GoalSpec diff; blind to cell when rating or coding |
| RC | ≈ 4–8 h | Backup rater, second FM/MAST coder | Blind to cell, as RB |
| RP | ≈ 0.5 day (W13) | Clean-clone replay | Not E1 or E2; replays from a clean clone |
| Internal reviewer | ≈ 4 h (W16) | Full-draft review against [08 §12](08_paper_plan.md#12-internal-review-checklist) | Outside the build team |

The rater constraints follow [06 §9.1](06_evaluation_protocol.md#91-authority-raters-and-ethics). Stage 2 had none of the human roles above in this form (DEC-11, DEC-17, DEC-23); OD-19 confirms the route at G0, and FB12 (§9.1) says how a role without a person is done and labelled.

### 2.2 Engineering capacity

Capacity follows DEC-5: **10 person-days per week for both engineers together** (8 planned + 2 reserve per one-week sprint), i.e. 5 days per engineer per week including reserve ([research note](research/notes/scenelab_stage2_map.md) §9; [design history](research/design_history/judging_and_progress.md)):

> 18 weeks × 10 pd = 180 pd − 20 pd (W8–W9 holidays, on call only) − 2 pd (Australia Day, Tue 26 Jan 2027, both engineers) = **158 pd**

The build window W0–W6 holds 70 pd against a committed load of 68.5 pd (§4.1): E1 is at 35.0 of 35 pd with no reserve and E2 at 33.5 of 35. After W6 the load is ≈ 59 of 88 pd. The plan's reserve therefore protects the campaign and the writing, not the build, which is why the build cuts and the E1 deferral list are pre-written (§4.3).

### 2.3 Workstreams

| ID | Workstream | Scope | Owner | Backlog | Exit evidence (gate) |
|---|---|---|---|---|---|
| WS-A | Environments and robots | C# DTO, P0–P9, shells, catalogue bake, Jackal drive and follower, humanoid and limb/hand capsules, movers, robot params and materials, T1–T14, controller swap | E2 | S3-B23, S3-B25, S3-B26, S3-B28, S3-B29, S3-B34, S3-B35 | References pass all gates and obligations on 3 replays; turn margins ≥ 0.05 m (G1c, G2a, G2b) |
| WS-B | Motion-time evidence | Telemetry v2, probe streams, ShadowProbe or on/off pair, named Unity tests, profile registries, Unity-side fixtures, determinism, snapshots, timing | E2 | S3-B03, S3-B24, S3-B27, S3-B30, S3-B31, S3-B32, S3-B33 | Validation table per family (G2a, G2b) |
| WS-C | Contracts and verification | Schema, validator, pre-check, patches, DiffEngine, ledger, blame map, obligations, DM and LPI verifier, injector logic, determinism hashes, IDR | E1 | S3-B08, S3-B09, S3-B10, S3-B12, S3-B13, S3-B19 | Fixture recall 100%, 0 false positives; obligation tests (G1c, G2a) |
| WS-D | Agents and cells | DeepSeek probes, MA, S\* and S\*-struct harness, B×3, information filters, replay arms, Study 2 orchestrators | E1 (Study 2 prompts E2) | S3-B04, S3-B14, S3-B15, S3-B16, S3-B18, S3-B22 | Burn-in complete in every cell; Study 2 burn-in (G3, G3b) |
| WS-E | Operations | Entry audit, daemon, X4 re-check, night soak, off-machine store (OD-9), Linux worker operations (DEC-14), OS maintenance, licences, campaign monitoring | E1 + OP | S3-B01, S3-B06, S3-B07, S3-B11; §3.5 | Soak; daily integrity reports (G0, G1b, intermediate exits) |
| WS-F | Procurement | Asset Scout and Asset Surveyor runs, admissions, `TemplateExtractor`, Study 3 pools | OP + E1 (E2 import) | S3-B37; §3.5 | Catalogue frozen W4; pools hashed (G3b) |
| WS-G | Evaluation | L-gate, differential canary, rubric audit, DEC-9 re-run, lint suite and L-sim, preregistrations, build tags, `analyze_stage3()`, raters, FM/MAST, offline studies | E1 + E2 + OP + raters | S3-B02, S3-B05, S3-B17, S3-B20, S3-B21, S3-B36, S3-B39, S3-B40; §3.5 | Prereg-1, Prereg-2; agreement tables (G3, G3b) |
| WS-H | Paper and video | Related-work check, figures, video, text, anonymised release | All; lead E1 | S3-B38; §3.5 | Related-work memo (G1a); submission (G8) |
| WS-CO | Stage 2 carry-over | DEC-9 clean re-run; held-out A–F pilot and its analysis; optional human closure of Stage 2's markers; deferred containment probes, callback acknowledgement, retrieval relevance and soft-quality rating; macOS check (the repository's WS7–WS14, [00 §5](00_stage2_reconciliation.md#5-the-repositorys-stage-3-workstreams-ws7ws14-in-this-plan)) | OP (E2 for the pilot analysis) | S3-B41–S3-B46 (§3.7) | Never a Stage 3 gate; yields to every Stage 3 item |

---

## 3. Task backlog with acceptance tests

**Conventions.** As in the Stage 1/2 backlog (items T00–T20, not the robot smoke tests T1–T14), each item has an owner, effort, weeks, dependencies, a named acceptance test, an artifact and a gate. Test and artifact names follow Stage 2's patterns (e.g. its `SceneSpecDto_RoundTrips_CanonicalFixture` EditMode test) and are proposals (design judgment); the criterion, not the name, binds. "B09" in a dependency column means S3-B09. Rater and operator items are in hours, outside the 158 pd.

### 3.1 E1 lane: backend, orchestration, agents

| ID | Item | pd | Weeks | Depends on | Acceptance test | Artifact | Gate |
|---|---|---|---|---|---|---|---|
| S3-B01 | Entry audit: X1–X6, DEC-9, daemon, licences, against the Stage 2 reconciliation in [00](00_stage2_reconciliation.md) (shared with E2) | 1.0 | W0 | none | Entry table signed; every blocking row closed or carrying a dated fallback | `docs/stage3/entry_audit.md` | G0 |
| S3-B02 | DEC-9 removal check + L-gate v1 (the removal itself was done on 13 Oct by A3-003) | 0.5 | W0 | none | Every role prompt hash equals the post-A3-003 hash in the `engineering-v1-df-r2` ledger header; `test_lgate_constant_scan` green in CI on every role prompt, few-shot block, motif default and tool description | `reports/lgate_v1.json` | G0 |
| S3-B03 | TP1 timing probe: 10 warm pipe jobs with `-timestamps`, bytes per job (shared with E2; E2's half includes the W0 snapshot check) | 1.0 | W0 | none | Phase timestamps explain ≥ 90% of Linux job wall, against the ≈ 116 worker-seconds per real Linux job of Stage 2's D/F re-run (the ≈ 149 s fit was Windows; [00 §1](00_stage2_reconciliation.md#1-what-the-plan-assumed-and-what-stage-2-delivered)) | `timing.json` per job; TP1 memo | G0 |
| S3-B04 | DeepSeek probes DP1–DP6 | 0.5 | W0 | none | Probe report answers all six (image tokens, images in `tool_result`, reasoning billing, body size, caching, concurrency) | `reports/deepseek_probes.md` | G1a |
| S3-B05 | DEC-9 re-run on the Stage 2 tag `v0.1.0-research-prototype`: setup if S3-B41 has not run before W0; otherwise a review of its memo and ledger, and of its job timings as a first Linux sample for TP1 | 0.5 | W0 | B02 | Dry run of one pipe block on the Stage 2 tag and the Linux lock, or S3-B41's memo accepted | Run config or review note | W5 (G0 if S3-B41 ran before W0) |
| S3-B06 | Daemon on `scenelab benchmark` as systemd services in a persistent X11 session, recover at boot, the Ubuntu unattended settings of OD-8, daily integrity report ([00 §3.3](00_stage2_reconciliation.md#33-linux-worker-operations)) | 3.75 | W0–W1 | none | 8 h night soak passes the G1b criteria, including an X11 session that survives the night and a matching runtime lock in the morning | `integrity_report_<date>.json`; morning summary; unit files | G1b |
| S3-B07 | X4 regression under the daemon (X4 was met live on 14 Oct; Stage 2's recorded checks in `artifacts/ws2-real-checks/` are re-run through the daemon) | 0.25 | W1 | B06 | `probe_x4_kill_restart`: only the lease owner writes the active run after kill and restart | Probe log | G1b |
| S3-B08 | Python SceneSpec v2 / GoalSpec v2 schema, validator, shared pre-check, patch protocol (robot params, materials, obligation fields) | 3.5 | W0–W1 | none | `test_scenespec_v2_roundtrip`, `test_patch_acl_rolewritemap`, `test_precheck_minimal` and property tests pass | `schemas/v2/` | G1c |
| S3-B09 | DiffEngine, events, assumption ledger, blame map, CM1–CM2 logging | 2.0 | W2 | B08 | `test_diffengine_event_table`: one case per event row; stale-marking test | Event and blame tables | G1c |
| S3-B10 | Goal and obligation gates (OB-\*) | 2.5 | W2 | B08, B27 (OB-MOVE reads telemetry) | `test_obligation_hazard_deletion`: hazard-deletion fixtures fail OB-MOVE/OB-PROX; clean references pass | Obligation fixtures | G2a |
| S3-B11 | Off-machine evidence store (OD-9) live + nightly mirror | 0.5 | W2 | none | Restore test: one bundle restored from the mirror verifies with `verify-bundle` | Mirror log | G2a |
| S3-B12 | DM verifier (DM1a/b/c, DM2–DM5, LPI), gate registry, promotion test | 3.5 | W3 | B08 | 100% recall and 0 false positives on apartment fixtures × 3 seeds | `validation_apartment.json` | G2a |
| S3-B13 | Defect-injector logic + determinism hash comparison | 1.5 | W3 | B08 | `test_fixture_regeneration`: fixtures regenerate byte-identically | Fixture hashes | G2a |
| S3-B14 | MA scheduler, critics v2, violation-time frames | 2.0 | W4 | B09, B10, B12, B27, B28, B31 | One dev Track G run completes end to end with a verified bundle | Dev bundle | W5 |
| S3-B15 | S\* / S\*-struct harness: pushed critic bundle, overflow-only masking, 256k input cap | 2.5 | W4 | B14 | Dev runs complete in both cells; every masking event logged | `masking_events.jsonl` | W5 |
| S3-B16 | B×3, MA-static and MA-verdict information filters, stop and selection on any cap | 1.0 | W5 | B14 | `test_a_sees_nothing_extra` and per-cell visibility tests | Filter tests | W5 |
| S3-B17 | L-gate v2, differential canary, rubric-to-defect-class audit | 1.0 | W5 | B02 | Canary: study prompt does not raise naming accuracy by ≥ 10 pp over a neutral prompt (≥ 20 spec pairs per role) | Canary report; audit table | G3 |
| S3-B18 | Replay plumbing: DVC-heldout, MA-1shot, execution-matched sensitivity | 0.5 | W5 | B14 | Dry run on burn-in ledgers | Replay configs | G3 |
| S3-B19 | IDR metric + Claude Haiku 5.5 adapter | 0.5 | W5 | none | Unit tests; one locked-price test call | Adapter and price table | G3 |
| S3-B20 | `analyze_stage3()` + Prereg-1 package with projected power | 2.0 | W6 | B12–B19, B34; burn-in complete | Recompute-equality on burn-in data | Prereg-1 package | G3 |
| S3-B21 | Study 1 build tag + CI byte-identity check of shared modules | 0.5 | W6 | none | CI byte-identity check in place and green on the Study 1 tag (validator, verifier, DiffEngine and gates) at G3; re-verified against the Study 2 tag at G3b | Signed tag | G3 (re-check G3b) |
| S3-B22 | Study 2 orchestrators (Fn, Hi, Hi-obj, Hy, Hy−inv); role prompts by E2 | 7.0 (E1 4.5 + E2 2.5) | W6–W7, W10 | B09 | **By G3b:** orchestrators tagged in Prereg-2; CI byte-identity with the Study 1 modules green; one dev-mode dry run per organisation outside the campaign runner. **After G3b (Mon 11–Tue 12 Jan):** 4 Study 2 burn-in runs complete | Orchestrator configs | G3b (burn-in acceptance Tue 12 Jan) |

### 3.2 E2 lane: Unity, evidence, evaluation

| ID | Item | pd | Weeks | Depends on | Acceptance test | Artifact | Gate |
|---|---|---|---|---|---|---|---|
| S3-B23 | C# SceneSpec v2 DTO, phases P0–P9, `obj:<id>` naming and logs | 3.5 | W0–W1 | none | `SceneSpecV2Dto_RoundTrips_CanonicalFixture` passes | `build_phases.json`, `hierarchy.json` | G1c |
| S3-B24 | Spikes S-URP and S-STEP | 1.5 | W1 | none | S-URP: `run_smoke` hashes unchanged over 10 jobs with the applied shadow distance logged; S-STEP: stepping route chosen | Spike memos | G1a |
| S3-B25 | Jackal import (T1–T3), skid-steer, stop-and-rotate follower (T4–T7), wheel free-spin test, NavMesh radius | 3.5 | W1–W2 | B23 | T1–T7 pass; chassis collision footprint read at T2; radius fixed by G1b ([05 §5.1](05_environments_assets_and_benchmarks.md#51-clearpath-jackal-the-reference-wheeled-robot); design judgment); clean references keep DM2a margin ≥ 0.05 m on every turn | Baked Jackal prefab; gains frozen | G1c |
| S3-B26 | Humanoid T8–T9, swing envelope, limb and hand capsules, CC0 fallback qualification | 2.75 | W0–W3 | B23 | T8–T9 pass; r_h (humanoid NavMesh radius) fixed; DM2b margin ≥ 0.05 m | Avatar prefab; envelope report | G1c |
| S3-B27 | Telemetry v2 + 2 s pre-roll | 1.0 | W2 | B23 | 1,501 rows × ≈ 60 columns per episode | Telemetry schema | G1c |
| S3-B28 | Apartment shell, catalogue bake, motifs (Row, AgainstWall, TileGrid) | 2.5 | W3 | B23 | Apartment reference builds and passes static gates | Family template + catalogue hashes | G1c |
| S3-B29 | Movers and carving; robot params, physics materials, material variants | 1.75 | W3 | B23 | Named EditMode/PlayMode tests pass on the reference | Updated template | G1c |
| S3-B30 | S-PROBE + ShadowProbe (or on/off pair) + streams A/B + LPI logging | 3.0 | W0, W3–W4 | B23 | Recall on D1, D2, D16 measured, or the shadow branch decided | Probe streams; footprint check | G2b |
| S3-B31 | Named Unity tests (C#) + profile registries; Python half of the registry by E1 (0.5 pd, W4) | 1.0 | W4 | B23 | Registry tests; tests are spec-parameterised and assert no fixture constants | `test_profile` registry | G2a |
| S3-B32 | Warm snapshots, TP2/TP3, T14 | 0.5 (W4)† | W0, W4 | B28 | Warm job ≤ 120 s; VRAM ≤ 2 GB; snapshot copy ≤ 10 s | Snapshot hashes in `runtime.lock` | G2a |
| S3-B33 | Apartment defect fixtures, clean controls, CAL1–CAL4, determinism replays | 1.5 | W4 | B12, B13 | Validation table complete; first divergent step reported | `validation_apartment.json` | G2a |
| S3-B34 | Yard shell, tiles, curb and ramp prefabs, yard fixtures, reserves RR1–RR7 | 3.25 | W5 | B23 | Yard reference passes; yard validation table | `validation_yard.json` | G2b |
| S3-B35 | Controller-swap variant + held-out camera | 1.0 | W5–W6 | B25, B26 | Dry run of seed 66 on one reference per robot | Held-out replay config | G3 |
| S3-B36 | Frozen lint suite + L-sim (2 pd cap, written from class descriptions, not fixtures) | 2.0 | W6 | B12 | Suite hashed into Prereg-1; effort logged | Lint suite + hash | G3 |

† The spine lists S3-B32 at 1.0 pd over W0 and W4. Its W0 half, the snapshot check, is the same 0.5 pd as E2's half of S3-B03, so it is counted once (under S3-B03); the E2 lane then sums to 33.5 pd, as in §4.1.

### 3.3 Shared, operator and rater items

| ID | Item | Owner | Effort | Weeks | Depends on | Acceptance test | Artifact | Gate |
|---|---|---|---|---|---|---|---|---|
| S3-B37 | Study 3 tooling: Asset Scout and Asset Surveyor runs, `TemplateExtractor`, exemplar pools | E1 + E2 | 4.0 pd | W7, W10–W11 | B08 | **By G3b:** extractor code, exemplar pools and the 40 asset needs hashed into Prereg-2. **W11:** Study 3a scout runs complete with all 120 proposals logged (run support, §3.5) | Pool manifests | G3b (pools) |
| S3-B38 | Related-work check (temporal scenario generation; Cutscene Agent 2026; SceneWeaver 2025 and Scenethesis 2025 loops) + novelty sentences for both shadow outcomes | OP | ≈ 1 day (design judgment) | W1 | none | Memo closes the check; novelty sentences approved | Related-work memo | G1a |
| S3-B39 | Track G prompts (RA); defect-blind Track R GoalSpec review and prevalence prompts (RB) | RA, RB | RA 6 h; RB 4 h | W3–W5 | B10; B33, B34 (Track R fixtures) | Hashes frozen after E1's hazard-coverage review and E2's check for forbidden constants (defect and gate values) and tutorial names ([05 §8.4](05_environments_assets_and_benchmarks.md#84-freezing-and-held-out-discipline)); apartment Track R GoalSpecs reviewed in W4; yard Track R GoalSpecs reviewed in W5 after the yard fixtures (Mon–Wed), by Fri 4 Dec (design judgment), so the E2 diff of GoalSpecs against the defect list and the lintability relabelling finish before Prereg-1 | Task-set hashes | G3 |
| S3-B40 | Rater sessions 1–2; FM/MAST double-coding | RA, RB, RC | ≈ 4 h + 2.5 h each; coding 4–8 h | W6, W12–W13 | B33 and burn-in (session 1); Study 1 complete (session 2) | Metric–rater κ and recall per gate; Krippendorff's α; coding κ | Agreement tables | G3, W13 |

### 3.4 Load-table work without a backlog ID

These items appear in the per-week loads (§4.1) but are operational rather than deliverables: E1 burn-in operation and fixes (2.0 pd W5, 0.5 pd W6), design-size computation (0.5 pd W6), Python named-test registry (0.5 pd W4, counted under S3-B31); E2 burn-in support (1.25 pd W5), caps, timeout and wall analysis (1.0 pd W6), rater session 1 support (0.5 pd W6), burn-in fixes (1.0 pd W6). Two small W3–W4 reviews are not itemised in §4.1: E1's hazard-coverage review and E2's forbidden-constant check of the Track G prompts (≈ 2 h each, design judgment); they add to the build-overrun risk RK1.

### 3.5 Deliverables after W6 and operator deliverables

The spine gives these no S3-B identifier; they carry the same fields so that every person-day in §4.2 and every operator deliverable has an acceptance test and a gate (design judgment; no new ID series is introduced).

| Deliverable | Owner | Effort | Weeks | Depends on | Acceptance test | Artifact | Gate |
|---|---|---|---|---|---|---|---|
| Asset admissions and catalogue freeze | OP (E2 import) | OP ≈ 12 h (§6.7) | W1–W4 | OD-10; T8 | Catalogue manifest with provenance and licence-text hashes; licence audit shows no Tier-3 bytes | Catalogue manifest | W4 (before G2a) |
| Track G GoalSpec sign-off | OP | ≈ 8 h (46 GoalSpecs: 40 + 6 dev) | W4 | S3-B39 | Every GoalSpec signed; hashes frozen | Signed GoalSpec hashes | W4 (before G3) |
| DEC-9 pipe re-run, executed and reported (S3-B41, §3.7) | OP before W0; otherwise E1 inside W5 burn-in operation | ≈ 3–6 worker-hours before W0, or 4.8 worker-hours in W5 | Carry-over window, else W5 | S3-B02, S3-B05 | 12 runs complete on the Stage 2 tag and the Linux runtime lock; memo records which B configuration ran and the repair counts | DEC-9 re-run memo and ledger | G0 if run before W0, else G3 (required before the paper cites 0/6 vs 6/6) |
| Prereg-2 package | E1 (OP signs) | 1.0 pd | W10 | S3-B22, S3-B37 | Runner refuses Study 2/3 configs before the Prereg-2 hash is public (e.g. `test_runner_refuses_unregistered_study`) | Prereg-2 package; OSF timestamp | G3b |
| Campaign monitoring | E1 + E2 (rota in §5.1) | ≈ 6 pd | W7–W13 | G3 | Integrity report every day; intermediate exits met (§5.2) | `integrity_report_<date>.json` | W7 and W8–W9 exits |
| Study 3a run | E1 (in S3-B37); RA, RB check | RA, RB 3–4 h each; OP ≈ 10 h for licence texts | W11 | S3-B37; G3b | 120 proposals logged, blinded and checked against licence texts that OP has retrieved and hashed | Study 3a ledger | W13 (human data complete) |
| Study 3b builds | Worker; E1 | Inside campaign monitoring | W12–W13 | Study 1 complete; S3-B37 | Preregistered build count run (144, or 72 at S-mid and below) | Study 3b ledger | W13 |
| Offline studies O1–O8 and FM/MAST coding support | E1 + E2 | 7 pd | W11–W13 | Completed blocks; S3-B40 | One table each, regenerated by `analyze_stage3()` | O1–O8 tables | G7 |
| Analysis, figures, video, bundles, recompute-equality | E1 + E2 | 8 pd | W13–W14 | Ledgers frozen (W13) | Recompute-equality report byte-equal; every selected candidate `verify-bundle`-clean | Results package | G7 |
| RP clean-clone replay | RP | ≈ 4 h (+ ≈ 1 h for the Stage 2 reference if S3-B44 runs) | W13 | Bundles exported | ≥ 1 bundle per cell replays from a clean clone | RP report | W13 (Stage 3's own replay; Stage 2's X5 was met by an agent, DEC-23) |
| Paper, supplement and video | All; lead E1 | 22 pd (§4.2) | W7, W10–W17 | G7 for results | Full draft Mon 15 Feb; internal review checklist in [08 §12](08_paper_plan.md#12-internal-review-checklist) signed | Manuscript, supplement, video | G8 |
| Anonymised release package | E1 | Inside the analysis and paper pd | W15–W17 | G7 | `verify-bundle` clean on the release; anonymisation check passed | Release package | G8 |
| Maintenance windows | E1 (OP) | Inside "maintenance and rater support" (§4.2) | Mon 30 Nov, Mon 4 Jan, Mon 8 Feb | none | Smoke job and `scenelab runtime-lock --graphics-api Vulkan` re-run match; at G7, disk image hashed (§5.1) | Lock-check logs; image hash | W5, W10, G7 |

### 3.6 Critical path

Two chains meet at burn-in (W5) and the first preregistration (G3):

- **Unity chain (E2):** S3-B23 DTO and phases → S3-B25/B26 robots → S3-B28/B29 apartment → S3-B30/B31/B33 probes, tests, fixtures → **G2a** → S3-B34 yard → **G2b** → burn-in → S3-B36 lint suite → **G3**.
- **Python chain (E1):** S3-B08 schema → S3-B09/B10/B12/B13 events, obligations, verifier, injector → S3-B14 MA → S3-B15/B16 controls (the S3-B16 filters gate the MA-static, MA-verdict, B×3 and A burn-in) → burn-in → S3-B20/B21 → **G3**.

Both chains bind. E2 carries 23.5 of 25 available pd before G2a and has the longer chain; E1 carries 35.0 of 35 pd in W0–W6 with no reserve, and G2a needs E1's S3-B12 verifier and S3-B13 injector as well as E2's fixtures. The operations chain (S3-B06/B07/B11) must finish by G1b and G2a but is short. The W6 day-by-day chain to Prereg-1 is in §5.3.

### 3.7 Stage 2 carry-over items (S3-B41–S3-B46)

These close the gaps between the Stage 2 this plan assumed and the Stage 2 that closed on 15 Oct 2026 ([00](00_stage2_reconciliation.md)). None is a Stage 3 study, none is hashed into a Stage 3 build tag, and none may delay a Stage 3 gate. Their engineering is outside the 158 pd, except S3-B43 and S3-B45, which draw on the post-W6 slack (§4.2) (design judgment).

| ID | Item | Owner | Effort | Weeks | Depends on | Acceptance test | Artifact | Gate |
|---|---|---|---|---|---|---|---|---|
| S3-B41 | DEC-9 clean re-run: `scenelab benchmark --executor unity --live --conditions A,B --cases eng-geometry-short-pipe,eng-motion-short-route --replicates 3 --budget-usd 1.0` from a checkout of `v0.1.0-research-prototype` on the Linux runtime lock | OP (carry-over owner) | ≈ 3–6 worker-hours; at most US$12 in caps | Carry-over window (Fri 16–Sun 25 Oct); else W5 (§3.5) | OD-3 | 12 runs in a fresh ledger with verified evidence; `verify_report` recomputes the summary; the memo states B's debug-children cap, the runtime lock and the frozen V, and counts hard-failure repairs as Stage 2 did | `artifacts/engineering-v1-ab-dec9-r1/`; memo | G0 (else G3) |
| S3-B42 | Held-out A–F pilot (the repository's WS8, DEC-24): (a) a pull request that lets the run path accept `benchmarks/heldout_v1.jsonl` only with the DEC-24 opt-in recorded and `scripts/freeze_heldout.py --check` passing; (b) a pilot tag cut before any Stage 3 change to a pinned input; (c) admission with `estimate_pilot_capacity` against the booked hours; (d) the admitted schedule (180 runs, or the frozen 90-run fallback) under the frozen agent-calibrated V | OP; code before W0 by the OD-19 route | Code ≈ 1 pd before W0 (outside the 158 pd); ≈ 55 worker-hours and ≈ 62–86 h of wall for 180 runs (computed, [00 §4](00_stage2_reconciliation.md#4-the-stage-2-carry-over-calendar)) | Carry-over window; W0–W4 nights; after G7 | OD-20; standing checks green | The Stage 2 plan's S7–S8 criteria: complete balanced blocks or an exact resumable backlog; all-run denominators; failures kept; no post-outcome tuning; `freeze_heldout.py --check` green at start and end; one accepted bundle per condition (where any) published as a release asset | `artifacts/pilot-v1/` | None (it yields; [00 §4](00_stage2_reconciliation.md#4-the-stage-2-carry-over-calendar)) |
| S3-B43 | Pilot analysis and report: `analyze_pilot` and the report export (the Stage 2 plan's O8.2 and O8.4), nulls included, labelled agent-calibrated (DEC-25) | E2 (post-W6 slack) or the OD-19 route | ≤ 3 pd | W14–W15, or after G8 | S3-B42 complete, or truncated by the admission rule | Raw-ledger recomputation equals every table value (`tests/eval/test_pilot_report.py`) | `artifacts/pilot-v1/report/`; `docs/pilot_results.md` | None |
| S3-B44 | Optional human closure of Stage 2's standing markers (OD-19): (a) RP also replays the Stage 2 reference from a clean clone of `main` (`docs/operator_guide.md` section 3); (b) RA and RB rate the 12 Linux pipe calibration scenes under the U6 protocol in a 1 h session | OP; RP; RA, RB | RP +1 h; RA and RB +1 h each; ≈ 0.5 worker-hours | (b) W3–W4; (a) W13 | OD-7, OD-19 | (a) Reference ACCEPTED and verified, and the `colleague_replay` marker removed by an operator decision; (b) a `calibrate-vision` report with the human ratings that confirms the frozen V or freezes a new rule version with its own calibration (the repository's WS7); neither changes a Stage 3 gate | Replay record; human ratings beside `artifacts/vision-calibration-linux/` | None |
| S3-B45 | Deferred carry-overs: the T10 containment probes with the granted elevation (WS9; run only after the G7 image; generated C# stays off in every Stage 3 cell); the callback acknowledgement (WS13, DEC-27); retrieval relevance (WS11); the soft-quality rating (WS12); WS10 stays parked | The OD-19 route | ≤ 2 pd from post-W6 slack if done before G8 | After G7, or after submission | G7 | The repository's "done when" for each workstream ([00 §5](00_stage2_reconciliation.md#5-the-repositorys-stage-3-workstreams-ws7ws14-in-this-plan)) | Per workstream | None |
| S3-B46 | macOS portability (WS14): the standing checks of `CONTRIBUTING.md` on a fresh macOS clone of `main` | OP or E1 | ≈ 1 h | Carry-over window, else inside S3-B01 | none | Every check passes, and every skip states its reason | Ledger note | G0 (informational) |

---

## 4. Person-day budget and build cut ladder

### 4.1 Per-engineer, per-week load in the build window (W0–W6)

Each engineer has 5 pd per week including reserve, so 35 pd each over W0–W6.

| Week | E1 work (pd) | E1 | E2 work (pd) | E2 |
|---|---|---|---|---|
| W0 | Entry audit 0.5; DEC-9 removal check + L-gate v1 0.5; DP1–DP6 0.5; DEC-9 re-run setup or review 0.5; TP1 scripts (Linux) 0.5; daemon (systemd, X11 session) 1.5; schema 1.0 | 5.0 | Entry audit 0.5; TP1 log reading + snapshot check 0.5; S-PROBE 1.0; C# DTO 1.5; T8 Starter Assets import + licence hash 0.5 | 4.0 (+1.0 reserve) |
| W1 | Schema, validator, pre-check, patch protocol 2.5; daemon, recover at boot, Ubuntu unattended settings, integrity report 2.25; X4 regression 0.25 | 5.0 | DTO + P0–P9 2.0; S-URP 1.0; T1–T3 1.0; CC0 humanoid qualification 0.5; S-STEP 0.5 | 5.0 |
| W2 | DiffEngine, events, ledger, blame map, CM logging 2.0; GoalSpec v2 + goal and obligation gates 2.5; night soak + off-machine store (OD-9) live 0.5 | 5.0 | Jackal skid-steer, follower, T4–T7, free-spin, radius 2.5; telemetry v2 + pre-roll 1.0; humanoid T9 envelope + capsules 1.5 | 5.0 |
| W3 | DM verifier, gate registry, promotion test 3.5; injector logic + determinism hashes 1.5 | 5.0 | Apartment shell, catalogue bake, motifs 2.5; movers + carving 1.0; params, physics materials, material variants 0.75; humanoid driver finish 0.25; stream A 0.5 | 5.0 |
| W4 | MA scheduler, critics v2, violation-time frames 2.0; S\*/S\*-struct harness 2.5; Python named-test registry 0.5 | 5.0 | Stream B + LPI logging (+ on/off pair if S-PROBE failed) 1.5; named tests (C#) + registries 1.0; apartment fixtures, controls, CAL, determinism 1.5; warm snapshot, TP2/TP3, T14 0.5 | 4.5 (+0.5 reserve) |
| W5 | B×3 and MA-static/MA-verdict filters, stop/selection on cap 1.0; L-gate v2, canary, rubric audit 1.0; burn-in operation and fixes 2.0; DVC-heldout + MA-1shot plumbing 0.5; IDR + Haiku adapter 0.5 | 5.0 | Yard shell, tiles, curb/ramp prefabs 2.5 (Mon–Wed); yard fixtures + reserves 0.75; controller-swap variant 0.5; burn-in support 1.25 | 5.0 |
| W6 | `analyze_stage3()` + Prereg-1 package 2.0; design-size computation 0.5; build tag + CI byte-identity 0.5; Study 2 orchestrators 1.5; burn-in fixes 0.5 | 5.0 | Lint suite + L-sim 2.0; caps, timeout, wall analysis 1.0; rater session 1 support 0.5; burn-in fixes 1.0; held-out replay config + camera 0.5 | 5.0 |
| **Total** | | **35.0 of 35** | | **33.5 of 35** |

E2 is at 23.5 of 25 pd by G2a, E1 at 35.0 of 35 with no reserve, and the team at **68.5 of 70 pd** in W0–W6. This is carried as risk RK1 (§8). The Stage 2 reconciliation re-planned E1's W0–W1 items without changing their sum ([00 §3.1](00_stage2_reconciliation.md#31-changed-backlog-items)), so the velocity denominators in §4.3 are unchanged.

### 4.2 After the build window (W7–W17)

Available: W7, W10, W11, W12, W14, W15, W16, W17 at 10 pd each, W13 at 8 pd (Australia Day), W8–W9 at 0 = **88 pd**.

| Work | pd | Weeks |
|---|---|---|
| Study 2 orchestrators, remainder of S3-B22 (E1 3.0 + E2 2.5 role prompts and partitions) | 5.5 | W7, W10 |
| Study 3 tooling (S3-B37) | 4.0 | W7, W10–W11 |
| Prereg-2 package | 1.0 | W10 |
| Campaign monitoring (daily integrity report, morning checks, re-runs) | ≈ 6 | W7–W13 |
| Offline studies O1–O8 and FM/MAST coding support | 7 | W11–W13 |
| Analysis, figures, video, bundles, recompute-equality | 8 | W13–W14 |
| Paper and supplement (lead E1; schedule in [08 §11](08_paper_plan.md#11-writing-schedule-and-ownership)) | 22 (W7 2, W10–W11 3, W12–W17 17; design judgment) | W7, W10–W17 |
| Maintenance windows and rater support | ≈ 4 | W10–W15 |
| EXT-0 adapter (Claude Haiku 5.5 as generator) | 0.5 | W10 |
| Stage 2 carry-over, only if done before G8: pilot analysis S3-B43 (≤ 3) and deferred items S3-B45 (≤ 2) (§3.7) | ≤ 5, from slack | W14–W17 |
| **Total** | **≈ 59 of 88** (itemised 58.0; ≈ 33% slack); ≤ 64 with the carry-over row | |

The two tightest weeks are W7 (≈ 3 pd orchestrators, ≈ 1.5 pd Study 3 tooling, ≈ 1.5 pd attended monitoring, 2 pd paper: ≈ 8 of 10 pd) and W10 (≈ 2.5 pd orchestrators, ≈ 1.5 pd tooling, Prereg-2 1, monitoring 1, maintenance 1, EXT-0 adapter 0.5, paper 1.5: ≈ 9 of 10 pd), before any E1 deferral (§4.3a) lands in W7 (design judgment).

**Plan total: 68.5 + ≈ 59 = ≈ 127.5 of 158 pd.** Almost all reserve sits after W6, where it protects the campaign and writing but cannot rescue a slipped build; that is why the build cuts below are pre-decided.

### 4.3 Build cut ladder (BC1–BC7)

| ID | Cut | Saves | Trigger | Consequence |
|---|---|---|---|---|
| BC1 | Defer DM6 (wheel slip) and DM1d (renderer–geometry agreement) until after Prereg-1, then soft; keep DM1c (D3's validation uses it) | 1.0 pd | **Committed at W0** | No slip or DM1d claim |
| BC2 | WheelCollider variant only if T4 fails | 0.5 pd | **Committed at W0** | WheelCollider-specific defect injections if built (FB2) |
| BC3 | Motifs reduced to Row, AgainstWall, TileGrid | 0.5 pd | **Committed at W0** | Fewer template motifs |
| BC4 | No ragdoll rule: humanoid falls out of scope; DM5 Jackal-only | 1.0 pd | **Committed at W0** | No humanoid-fall claims |
| BC5 | Skip S-URP: `/lighting/urp/*` frozen at template values; R07 (D2) → RR1 | 1.0 pd (E2) | S-URP fails at G1a, **or** either engineer's velocity < 70% at G1b | Camera-distance shadow defect leaves Track R |
| BC6 | Shadows via the on/off pair only, no ShadowProbe renderer | 1.0 pd (E2) | S-PROBE fails at G1a (the pair becomes the route), **or** E2's velocity < 70% at G1b and E2's re-planned W3–W4 load still exceeds E2's available days after BC5 | Shadow promotion depends on the pair (+2.5–5.5 s per job) |
| BC7 | Single family (FB3) | 3.25 pd (E2) | Never on velocity alone: only if, after BC5 and BC6, E2's re-planned load still projects G2b later than Wed 9 Dec (the G2-slip threshold), or through the G2-slip rule (§4.4) or FB3 | Single-family design; C1 and C2 become estimation-only under the shortfall rule (§9.2) |

**Velocity (definition; design judgment).** Per engineer at G1b: the planned pd of that engineer's W0–W2 line items in §4.1 that are complete by Fri 13 Nov, divided by the planned pd for W0–W2 (E1 15.0, E2 14.0). A line item is complete when its backlog acceptance test passes or, where that test falls due after G1b, when its W0–W2 slice is demonstrated to OP (for example the schema round-trip test on v2 fixtures, or T1–T7 for the Jackal). Items in progress count zero. BC5 and BC6 relieve E2 only; an E1 shortfall is handled by §4.3a.

Also committed at W0: injector logic, determinism hash comparison, timing scripts and the Python named-test registry move from E2 to E1 (≈ 2.5 pd); the `pipe_v1` regression under the v2 builder is dropped (only the 12-run DEC-9 re-run remains); G2 is split into G2a (Fri 27 Nov) and G2b (Wed 2 Dec), giving E2 three more days for the yard. Unity Terrain heightmaps are never built in core.

### 4.3a E1 deferral list (pre-decided; design judgment)

E1 has no reserve in W0–W6, and every build cut above relieves E2. These deferrals move only E1 work that is not hashed into the Study 1 build tag at G3, into the post-W6 slack (≈ 29 pd).

| Deferral | Saves (E1, W0–W6) | Moves to | Why it is safe |
|---|---|---|---|
| W6 share of S3-B22 (Study 2 orchestrators) | 1.5 pd | W7 | Not in the Study 1 tag; Prereg-2 stays Fri 8 Jan; W7 then carries ≈ 9.5 of 10 pd |
| Claude Haiku 5.5 adapter half of S3-B19 | ≈ 0.25 pd | W10 (with the EXT-0 adapter) | Haiku serves only offline judging (O3), FM annotation and EXT-0, none of which runs before W10 ([06 §9.3](06_evaluation_protocol.md#93-bias-checks-and-the-second-family)) |
| Design-size computation reduced to running the existing `ladder_v2.py` at the measured inputs (§6.3) | ≈ 0.25 pd | n/a | The rule is mechanical |

**Trigger:** E1's velocity < 70% at G1b, or S3-B12 not passing on apartment fixtures by Wed 25 Nov. If E1 still slips after the deferrals, the G2-slip and G3-slip rules (§4.4) apply.

### 4.4 Slip rules (pre-decided)

| Condition | Action |
|---|---|
| **G2-slip:** G2a later than Fri 4 Dec, or G2b later than Wed 9 Dec | Prereg-1 moves to Fri 18 Dec; the campaign starts Mon 21 Dec with E1 attending Mon 21 and Tue 22 Dec (the W7 exit then covers those two days, §5.2); W7's 45–60 worker-hours are lost, so C = 240–330 h; the size rule is re-applied (table below); Prereg-2 stays Fri 8 Jan |
| Either later than Fri 11 Dec | The slipped family is dropped (FB3) |
| **G3-slip:** any W6 chain input (§5.3) missing on Thu 10 Dec | Prereg-1 moves to Fri 18 Dec; the campaign starts Mon 21 Dec as under the G2-slip rule, with the same capacity re-computation |
| Still missing on Thu 17 Dec | The campaign starts Mon 4 Jan with C over W10–W13 = 180–240 h (0.8 × C = 144–192 h); the size rule is re-applied (table below); OD-16 (venue) is decided at the size decision instead of at G6; G4 is skipped and G5 becomes a projected-completion check (Study 1 complete by Fri 29 Jan, else the next step-down row in §9.3) (design judgment) |
| **No rung fits** ≤ 0.8 × C (reachable under the slip rules, and always under FB6) | Run S-min/FB5 in the preregistered stratified order to the end of W13 and let KC5's balanced-prefix rule truncate it; confirmatory status follows the shortfall rule (§9.2); if the projected prefix is below the MPR's 24 Study 1 blocks, OD-16 and KC3 are decided at the size decision instead of at G6 (design judgment) |

**Size rule under slips** (demand in worker-hours from `ladder_v2.py`; S-min/FB5 at 100 s and 149 s computed with the spine's FB5 formula). C = 240 h and 330 h are the floor and ceiling after a G2 or first G3 slip (W8–W13); C = 180 h and 240 h after a second G3 slip (W10–W13):

| Burn-in p50 | C = 180 h (0.8 × C = 144) | C = 240 h (192) | C = 330 h (264) |
|---|---|---|---|
| 100 s | No rung fits (S-min/FB5 needs 149) | S-min (177) | S-mid (251) |
| 149 s | No rung fits (180) | S-min/FB5 (180) | S-lean (256) |
| 170 s | No rung fits (193) | No rung fits (193) | S-min (229) |
| 200 s | No rung fits (212) | No rung fits (212) | S-min (251) |

---

## 5. Week-by-week timeline, gates and Gantt chart

### 5.1 Calendar anchors

- **W0 = Mon 26 Oct 2026**; W1 = Mon 2 Nov; W17 = Mon 22 Feb 2027. Submission target **Fri 26 Feb 2027**; IROS 2027 deadline **Mon 1 Mar 2027, 23:59 America/New_York** (verified only on the IEEE RAS calendar; the conference's own call is not yet posted; [research note](research/notes/gap_venues_2027_deadlines.md) §1.2). Venue logic is in [08 §1](08_paper_plan.md#1-venue-fallbacks-and-dates).
- **Holidays:** W8–W9 (21 Dec–1 Jan), engineers on call only (rota below); Australia Day Tue 26 Jan.
- **Stage 2 carry-over window:** Fri 16–Sun 25 Oct 2026, before W0 (S3-B41, S3-B42, S3-B46; [00 §4](00_stage2_reconciliation.md#4-the-stage-2-carry-over-calendar)); pilot spillover only on W0–W4 nights and after G7.
- **OS maintenance windows** (Ubuntu since DEC-14; [00 §3.3](00_stage2_reconciliation.md#33-linux-worker-operations)): Mon 30 Nov (held packages updated, S0 smoke job and `scenelab runtime-lock --graphics-api Vulkan` re-run, holds re-applied until Mon 4 Jan); Mon 4 Jan (maintenance, determinism replay, holds until Mon 8 Feb); **Mon 8 Feb (G7)**: a full disk image of the worker is taken and its hash recorded in `runtime.lock`, then updates are allowed; any later replay (rebuttal, RA-L revision) runs from the restored image or is logged as a deviation (design judgment). The dates were set by the Windows rule that a pause lasts at most 35 days ([research note](research/notes/gap_unity_throughput.md) §3; 30 Nov + 35 days = 4 Jan and 4 Jan + 35 days = 8 Feb); Ubuntu has no such limit, but the dates are kept so that the cadence and the G7 image are unchanged (design judgment).
- **Campaign scheduling:** Study 1 alone W7–W10; from Mon 11 Jan Study 2 (after Prereg-2) interleaved 1:1 by worker-hours with the Study 1 remainder; Study 3a (model calls only) in W11; Study 3b in W12–W13 after Study 1; extensions only by the capacity test at the checks on Mon 4 Jan and Fri 15 Jan (§9.5).

**On-call rota for W8–W9** (design judgment; confirmed with OD-8):

| Dates | Primary | Backup | Notes |
|---|---|---|---|
| Mon 21–Tue 22 Dec | E1 (on site under the G2-slip rule; remote otherwise) | E2 | |
| Wed 23–Sun 27 Dec | E2 | E1 | Public holidays 25 and 26 Dec |
| Mon 28 Dec–Sun 3 Jan | E1 | E2 | Public holiday 1 Jan |

The primary reads the morning summary by 10:00 Sydney time every day, including weekends and public holidays, and responds within 12 h of a missed check or an alert. Escalation: one missed night → the primary runs `recover-run` remotely and logs it; two consecutive missed nights → the backup or OP attends the worker in person; infrastructure failure ≥ 15% (§5.2) → FB6 from Mon 4 Jan and the size rule re-applied. OP is the escalation contact throughout.

### 5.2 Gates

| Gate | Date | Exit evidence | If not met |
|---|---|---|---|
| **G0** | Fri 30 Oct | Entry table signed; DEC-9 removal confirmed (S3-B02); TP1 explains ≥ 90% of Linux job wall; licence plan decided (OD-5); staffing route decided (OD-19) | §1.3 fallbacks |
| **G1a** | Fri 6 Nov | Spike routes, Jackal driver route and humanoid source chosen; related-work check closed | BC5 if S-URP fails, BC6 if S-PROBE fails (§4.3); narrowed novelty sentence (design judgment) |
| **G1b** | Fri 13 Nov | 8 h night soak: no OS sleep or restart events, no orphaned Unity processes, ≤ 5% throttled thermal samples, p90 job-time drift ≤ 10%, all evidence verifies ([research note](research/notes/gap_unity_throughput.md) §3); the X11 session survives the night and the runtime lock matches in the morning; X4 re-checked under the daemon; first duty-factor reading u recorded (§6.3); each engineer's velocity ≥ 70% (§4.3) | BC5, BC6, BC7 by their triggers (§4.3); E1 deferral list (§4.3a); FB6 if the soak cannot be made to pass |
| **G1c** | Fri 20 Nov | Apartment reference passes all hard gates and obligations on 3 replays; clean Jackal and humanoid references keep ≥ 0.05 m DM2a/DM2b margin on every turn | Radius re-derivation, follower tuning, FB2, FB11 |
| **G2a** | Fri 27 Nov | Apartment references pass; hard DMs 100% recall, 0 false positives × 3 seeds on apartment fixtures; exposure gate decided; L-gate passes | G2-slip rule (§4.4) |
| **G2b** | Wed 2 Dec | Yard references pass; DMs validated; shadow branch (OD-13) and humanoid EMERGENT validity (FB11) decided for both families | G2-slip rule; KC1 |
| **G3** | Fri 11 Dec | Prereg-1 public; Study 1 build tagged and frozen; W6 critical chain complete (§5.3) | G3-slip rule (§4.4); no confirmatory run before Prereg-1 is public |
| **G3b** | Fri 8 Jan | Prereg-2 public (fixed date); runner refuses Study 2/3 configs until then | Prereg-2 registers only the organisations ready by Fri 8 Jan, at minimum SC, Hi and Hy (MPR (d)); Fn, Hi-obj and Hy−inv are dropped if not ready (RK18). If SC, Hi or Hy is not ready, Prereg-2 is still posted on Fri 8 Jan with the ready organisations, the missing core organisation is added by a dated amendment before its first run, and MPR (d) is at risk (KC3) (design judgment) |
| **G4** | Fri 8 Jan | ≥ 50% of Study 1 blocks; harness-only interim | 40–50%: re-apply the size rule with C re-projected from the duty factor measured over W7–W10 and the remaining demand at the campaign p50; apply step-down rows (§9.3) until projected Study 1 completion is ≤ Fri 22 Jan (design judgment). < 40%: KC2 |
| **G5** | Fri 15 Jan | ≥ 70% of Study 1 blocks; Study 2 under way | 60–70%: apply the next step-down row and switch the interleave to 2:1 in favour of Study 1 until Study 1 completes (design judgment). < 60%: KC5 |
| **G6** | Fri 22 Jan | MPR checked; venue go/no-go (OD-16) | KC3 |
| **G7** | Mon 8 Feb | Results frozen; recompute-equality passes; worker disk image hashed into `runtime.lock` | Write on the frozen subset (design judgment) |
| **G8** | Fri 26 Feb | Paper and video submitted | Buffer to Mon 1 Mar (design judgment) |

**Intermediate exits** (design judgment):

| Exit | Week | Definition | If not met |
|---|---|---|---|
| Integrity clean | W7 | For 5 consecutive days: 100% of scheduled jobs accounted for in the ledger; infrastructure crash rate < 5% of started jobs; 0 lease violations; 0 bundles failing `verify-bundle`. The remote check and `recover-run` are exercised once from off site before Fri 18 Dec. Under the G2-slip rule the criterion covers Mon 21–Tue 22 Dec only | Fault fixed and logged before Fri 18 Dec; the holiday run proceeds only if the last 48 h are clean, otherwise FB6 from Mon 4 Jan and the size rule is re-applied |
| Infrastructure failure | W8–W9 | Infrastructure-failed jobs ÷ started jobs, pooled across cells (no outcomes), < 15% | ≥ 15%: FB6 from Mon 4 Jan and the size rule re-applied |
| Human data complete | W13 | Rater session 2, FM/MAST coding and RP replay done; ledgers frozen | Missing human items are reported as missing (FB7); ledgers freeze on Fri 29 Jan regardless |

### 5.3 W6 critical chain to Prereg-1

G3 is the most consequential gate: every input below feeds Prereg-1, so the week runs to a day-level schedule (design judgment). Any step that misses its day triggers the G3-slip rule (§4.4), with one exception: a template-hardening pass that is not re-signed by Wed 9 Dec demotes C1 to estimation instead, the conservative outcome ([06 §5.2](06_evaluation_protocol.md#52-c1s-status-is-decided-before-the-data)).

| Day | Step | Owner | Needs |
|---|---|---|---|
| Fri 4 Dec | Provisional s, g, r from the apartment burn-in; projected Δ1 decides whether the hardening pass runs | E1 | Apartment burn-in from Mon 30 Nov |
| Fri 4 Dec 18:00 → Mon 7 Dec 08:00 | Saturated capacity window: the queue never empties (burn-in, then validation captures, then filler determinism replays); duty factor u measured (§6.3) | E1 | Burn-in started Mon 30 Nov |
| Mon 7 Dec | Apartment burn-in complete in every cell; caps, timeout and wall analysis starts | E1 (operation), E2 (analysis) | S3-B16 filters passed in W5 |
| Mon 7–Wed 9 Dec (only if projected Δ1 < 0.20) | Hardening pass (more hazards per prompt): RA applies the hardened template to the dev and confirmatory Track G prompts (layouts unchanged); E1 and E2 re-review; OP re-signs the GoalSpecs; planner-only builds on the regenerated dev prompts re-estimate s and g on the worker, queued after the burn-in (a small number of jobs inside the pre-campaign margin, §6.4; design judgment) | RA, E1, E2, OP | Provisional s, g, r |
| Tue 8 Dec | Yard burn-in complete; the 60 session-1 clips frozen (≈ 25 seeded-defect clips, 20 clean controls, 15 burn-in winners; design judgment refining the spine's 20/20/20, [06 §9.2](06_evaluation_protocol.md#92-session-1-w6--4-h-per-rater-metric-validity-and-vlm-calibration)) | E2 | Yard burn-in from Thu 3 Dec |
| Wed 9 Dec | Rater session 1 (≈ 4 h per rater) | RA, RB (RC on standby) | Clips; ethics answer (OD-6) |
| Thu 10 Dec | κ, recall and per-gate acceptance; s, g, r, p01 and C1 status on both families' burn-in (post-hardening if the pass ran; the pre-hardening g is reported); capacity C and design size (OD-14); lint suite hashed; final caps (OD-2) | E1 (computation), E2 (lint suite), OP (signs OD-14) | All above |
| Fri 11 Dec | `analyze_stage3()` hashed into Prereg-1; Study 1 build tagged; Prereg-1 public (**G3**) | E1, OP | Thu outputs |

### 5.4 Week by week

Engineer detail for W0–W6 is in §4.1; this table shows what each week must deliver.

| Week | Dates | Engineering focus | OP and raters | Worker (Unity laptop) | Gate |
|---|---|---|---|---|---|
| Carry-over | 16–25 Oct | None (Stage 3 not started); S3-B42's opt-in change by the OD-19 route | OD-3 (early), OD-20; S3-B46 | Stage 2 carry-over: DEC-9 re-run (S3-B41), held-out pilot (S3-B42) | — |
| W0 | 26–30 Oct | Audit (X6 confirmed), DEC-9 hash check, probes; daemon (systemd, X11), schema, DTO, S-PROBE, T8 | OD-1..OD-7, OD-17, OD-19; licence route; ethics query | TP1 (10 warm pipe jobs, Linux); pilot nights only if unfinished | **G0** |
| W1 | 2–6 Nov | Schema, daemon, X4 re-check; spikes, T1–T3, P0–P9 | Related-work check; admissions; OD-8, OD-11, OD-18 | Spike and import jobs; pilot nights only if unfinished | **G1a** |
| W2 | 9–13 Nov | Events, obligations, store; Jackal T4–T7, telemetry, humanoid envelope | OD-9, OD-10, robot roster | **8 h night soak** (first u reading); T4–T9; pilot on other nights only if unfinished | **G1b** |
| W3 | 16–20 Nov | DM verifier; apartment shell, movers, stream A | RA: Track G prompts; OD-12; ethics answer; RA, RB: optional pipe calibration session (S3-B44, W3–W4) | Apartment reference builds; pilot nights only if unfinished | **G1c** |
| W4 | 23–27 Nov | MA and single-agent harness; stream B, tests, fixtures | OP: Track G GoalSpecs signed, catalogue frozen; RB: apartment Track R GoalSpecs (defect-blind), prevalence prompts | Apartment validation × 3 seeds; pilot nights only if unfinished, the last on Thu 26 Nov | **G2a** |
| W5 | 30 Nov–4 Dec | Cell filters, canary; yard (Mon–Wed), controller swap | Mon maintenance + pause #1; OD-13; RB: yard Track R GoalSpecs (defect-blind), by Fri | Burn-in: MA, S\*-struct and S\* from Mon (apartment), yard from Thu; MA-static, MA-verdict, B×3 and A once S3-B16's filters pass; DEC-9 pipe re-run (only if S3-B41 did not run before W0); validation; saturated capacity window from Fri 18:00 | **G2b** (Wed) |
| W6 | 7–11 Dec | Prereg-1 package, build tag; lint suite, caps analysis (§5.3) | Conditional hardening pass (Mon–Wed: RA rewrites, OP re-signs); rater session 1 (Wed) + per-gate acceptance; OD-14 (Thu); OD-15 | Burn-in completes (Tue); calibration captures | **G3** |
| W7 | 14–18 Dec | Monitoring; Study 2 orchestrators and prompts; Study 3 tooling; System and Benchmark sections ([08 §11](08_paper_plan.md#11-writing-schedule-and-ownership)) | Off-site remote-check drill | **Study 1 campaign starts** (attended) | Integrity clean (§5.2) |
| W8–W9 | 21 Dec–1 Jan | On call (rota §5.1); 15-min morning check | OP escalation contact | Study 1 unattended | Infrastructure failure < 15% |
| W10 | 4–8 Jan | Orchestrators finished; Prereg-2 package; harness interim; related work, figure scripts, storyboard | Mon maintenance + pause #2; capacity check; OD-15 (Prereg-2) | Study 1 | **G3b, G4** |
| W11 | 11–15 Jan | Study 2 burn-in (Mon–Tue); O2–O6; supplement skeleton | RA, RB: Study 3a checking; OP: licence texts; capacity check (Fri) | Study 2 interleaved 1:1 with Study 1 | **G5** |
| W12 | 18–22 Jan | Paper drafting; triggered extensions; Study 3b | Rater session 2; OD-16 | Study 1 completes; Study 3b | **G6** |
| W13 | 25–29 Jan (Tue holiday) | O1, O7, O8; overflow; ledgers frozen | RP replay (+ the Stage 2 reference if S3-B44 runs); RB, RC FM/MAST coding | Study 2 completes | Human data complete |
| W14 | 1–5 Feb | Analysis, recompute-equality, figures, video; pilot analysis (S3-B43) from slack | Story selection | Replays only if needed | **G7** (Mon 8 Feb; maintenance window #3) |
| W15–W17 | 8–26 Feb | Full draft Mon 15 Feb; anonymisation; release package | Internal review by Mon 22 Feb | Restored image kept for rebuttal; after G7, carry-over: pilot remainder, T10 probes (S3-B42, S3-B45) | **G8** (Fri 26 Feb) |

### 5.5 Gantt chart

```mermaid
gantt
    title SceneLab Stage 3 from W0 (26 Oct 2026) to submission (26 Feb 2027)
    dateFormat YYYY-MM-DD
    axisFormat %d %b
    section Gates
    G0 entry audit signed             :milestone, g0, 2026-10-30, 0d
    G1a spikes and sources chosen     :milestone, g1a, 2026-11-06, 0d
    G1b night soak and velocity       :milestone, g1b, 2026-11-13, 0d
    G1c apartment reference           :milestone, g1c, 2026-11-20, 0d
    G2a apartment validated           :milestone, g2a, 2026-11-27, 0d
    G2b yard validated                :milestone, g2b, 2026-12-02, 0d
    G3 Prereg-1 public                :milestone, g3, 2026-12-11, 0d
    G3b Prereg-2 and G4 half of Study 1 :milestone, g3b, 2027-01-08, 0d
    G5 70 percent of Study 1          :milestone, g5, 2027-01-15, 0d
    G6 MPR and venue decision         :milestone, g6, 2027-01-22, 0d
    G7 results frozen                 :milestone, g7, 2027-02-08, 0d
    G8 submitted                      :milestone, g8, 2027-02-26, 0d
    section E1 backend and agents
    Audit DEC-9 probes daemon schema  :e1a, 2026-10-26, 2026-11-07
    Events obligations verifier       :e1b, 2026-11-09, 2026-11-21
    MA and single-agent harnesses     :e1c, 2026-11-23, 2026-12-05
    Prereg-1 package and build tag    :e1d, 2026-12-07, 2026-12-12
    Study 2 orchestrators             :e1e, 2026-12-07, 2027-01-09
    Monitoring and offline studies    :e1f, 2026-12-14, 2027-01-30
    section E2 Unity and evidence
    DTO phases spikes robots          :e2a, 2026-10-26, 2026-11-14
    Apartment shell movers stream A   :e2b, 2026-11-16, 2026-11-21
    Stream B tests apartment fixtures :e2c, 2026-11-23, 2026-11-28
    Yard shell fixtures reserves      :e2d, 2026-11-30, 2026-12-03
    Lint suite and held-out config    :e2e, 2026-12-07, 2026-12-12
    Study 2 prompts and Study 3 tools :e2f, 2026-12-14, 2027-01-16
    section Operator and raters
    Related-work check and admissions :op1, 2026-11-02, 2026-11-28
    Task prompts and GoalSpecs        :op2, 2026-11-16, 2026-12-05
    Rater session 1                   :op3, 2026-12-07, 2026-12-11
    Study 3a checking                 :op4, 2027-01-11, 2027-01-16
    Rater session 2 and FM coding     :op5, 2027-01-18, 2027-01-30
    section Worker
    Stage 2 carry-over runs           :w0, 2026-10-16, 2026-10-26
    Development jobs and night soak   :w1, 2026-10-26, 2026-11-28
    Maintenance window 1              :milestone, m1, 2026-11-30, 0d
    Burn-in and validation            :w2, 2026-11-30, 2026-12-12
    Study 1 campaign                  :crit, w3, 2026-12-14, 2027-01-23
    Holidays unattended               :w4, 2026-12-21, 2027-01-02
    Maintenance window 2              :milestone, m2, 2027-01-04, 0d
    Study 2 interleaved               :w5, 2027-01-11, 2027-01-30
    Study 3b                          :w6, 2027-01-18, 2027-01-30
    Maintenance window 3 disk image   :milestone, m3, 2027-02-08, 0d
    Carry-over after G7               :w7, 2027-02-09, 2027-02-27
    section Analysis and paper
    Early paper sections              :p0, 2026-12-14, 2026-12-19
    Related work figure scripts       :p0b, 2027-01-04, 2027-01-16
    Paper drafting                    :p0c, 2027-01-18, 2027-02-15
    Analysis figures video            :p1, 2027-02-01, 2027-02-08
    Draft review anonymise upload     :p2, 2027-02-15, 2027-02-27
```

---

## 6. Compute, worker-hour, dollar and human-time budgets

All figures come from the scripts in the design history ([spine v2](research/design_history/spine_v2.md) S10.4: `matrix_v2.py`, `ladder_v2.py`, `budget_dates_v2.py`). The per-cell run minutes, design sizes and statistical consequences are specified in [06 §2](06_evaluation_protocol.md#2-experimental-matrix-run-counts-and-worker-hours); this section keeps only the budget view.

### 6.1 Timing model

Run minutes = jobs × (job seconds + 15) + serial call slots × 50 s (55 s per S\* or S\*-struct turn) ([research note](research/notes/evaluation_methodology.md) §10.2). Scenarios: **100 s** per job (warm new family; 85–120 s expected) and **200 s** (pessimistic: the ≈ 149 s fit plus motion-time capture, stream B, pre-roll and snapshot copy). Track R runs at 0.75× (shared seeded root, earlier stops). The per-cell table (jobs, slots and minutes per run for every cell and Study 2 organisation) is in [06 §2.2](06_evaluation_protocol.md#22-timing-model).

Worked example, MA at 100 s: 11 × (100 + 15) + 30 × 50 = 1,265 + 1,500 = 2,765 s = 46.1 min. A Track G block with four cells (MA, MA-static, S\*-struct, S\*) takes 46.1 + 44.4 + 62.3 + 65.1 = 217.9 min at 100 s (291 min at 200 s); a Track R block with seven cells takes 0.75 × 312.4 = 234.3 min (324 min at 200 s).

Per-run caps follow key decision KD7 (8 in-loop executions plus 3 replays, worker-seconds scaling with the timeout, turn and call caps, US$10); the full definitions are in [06 §3](06_evaluation_protocol.md#3-equal-budget-definitions).

### 6.2 Worker-hour demand by design size

Study 1 and Study 2 demand include +10% infrastructure re-runs; Study 3b and the replay-only extras (MA-1shot, DVC-heldout, B(k = 1), the execution-matched C1 sensitivity, the prevalence arm) are added without it.

| Size | Study 1 runs | @ 100 s | @ 149 s | @ 170 s | @ 200 s |
|---|---|---|---|---|---|
| S-plus (40 Track G blocks) | 272 | 310 h | 371 h | 397 h | 434 h |
| S-full (32 Track G blocks) | 240 | 274 h | 328 h | 351 h | 383 h |
| S-mid (Study 2 core only, Study 3b 72 builds) | 240 | 251 h | 299 h | 320 h | 350 h |
| S-lean (S-mid without S\* on Track G) | 208 | 213 h | 256 h | 275 h | 301 h |
| S-min (24 Track G blocks × 3 cells, Study 2 on 2 prompts) | 184 | 177 h | 213 h | 229 h | 251 h |
| S-min/FB5 (6 + 3 executions per cell) | 184 | 149 h† | 180 h† | 193 h | 212 h |

† Computed for this file with the spine's FB5 formula in `ladder_v2.py`; the spine tabulates S-min/FB5 only at 170 s and 200 s. The rung is reachable at 100–149 s through the slip and no-fit rules (§4.4).

**Working at S-full and 100 s** (per-run minutes from [06 §2.2](06_evaluation_protocol.md#22-timing-model)):

- **Study 1 (197 h):** Track G 32 × 217.9 min = 116.2 h; Track R 16 × 234.3 min = 62.5 h; (116.2 + 62.5) × 1.10 = 196.6 h.
- **Study 2 (49 h):** core 5 organisations × 3 prompts × 2 object counts = (39.4 + 52.8 + 48.6 + 51.1 + 49.4) × 6 = 1,447.8 min; Hi-obj 48.6 × 3 = 145.8 min; burn-in 4 × 52.8 = 211.2 min; extra seeds (48.6 + 51.1 + 49.4) × 6 = 894.6 min; total 2,699.4 min = 45.0 h × 1.10 = 49.5 h.
- **Study 3b (7 h):** 144 builds × (100 + 15 + 50) s = 23,760 s = 6.6 h.
- **Replay extras (21 h):** (96 MA-1shot + 384 DVC-heldout + 48 B(k = 1) + 48 execution-matched) = 576 jobs × 115 s = 18.4 h; prevalence arm 16 × (4 × 115 + 3 × 50) s = 2.7 h; total 21.1 h.
- **Total:** 196.6 + 49.5 + 6.6 + 21.1 ≈ 274 h. At 200 s the same lines give 266, 68, 11 and 39 h (383 h).

### 6.3 Capacity and the size rule

Capacity C is the projected campaign worker-hours over W7–W13. [06 §2.4](06_evaluation_protocol.md#24-capacity-and-the-outcome-blind-size-rule) defines it as sustained unattended hours × 0.9, clamped to a floor and a ceiling; the operational rule below makes that definition measurable and is frozen in Prereg-1 (design judgment):

1. **Scheduled campaign hours H.** From W7 the worker runs only campaign jobs; development Unity work moves to the development machines licensed under OD-5. H is every hour of the week except a weekday 08:00–10:00 service window for the morning check, fixes and maintenance, i.e. H = 168 − 10 = **158 h per week** (less any dated maintenance window).
2. **Duty factor u.** Measured in a saturated window, **Fri 4 Dec 18:00 → Mon 7 Dec 08:00** (62 h; §5.3), with the queue never empty: u = hours with a run in progress (daemon log) ÷ window hours, excluding any time the queue was empty through the operators' fault. The W2 night soak gives a first reading, recorded at G1b only.
3. **Projection.** Normal weeks (W7, W10–W13): C_w = 0.9 × u × H, clamped to [45, 60] h. Holiday weeks (W8–W9): C_w = 0.75 × 0.9 × u × H, clamped to [30, 45] h, because outages are not repaired the same day (0.75 is the ratio of the holiday to the normal ceiling). C = the sum over the campaign weeks.
4. **Job time.** The pooled p50 of all in-loop burn-in jobs, both families, all cells. Demand is recomputed with `ladder_v2.py` at that exact value; the 100/149/170/200 s columns in §6.2 are illustrations, not lookup values.

| Week | W7 | W8 | W9 | W10 | W11 | W12 | W13 | Total |
|---|---|---|---|---|---|---|---|---|
| Floor (h) | 45 | 30 | 30 | 45 | 45 | 45 | 45 | **285** |
| Ceiling (h) | 60 | 45 | 45 | 60 | 60 | 60 | 60 | **390** |

With H = 158 h, the ceiling binds in normal weeks once u ≥ 0.42 and the floor once u ≤ 0.32. The measurement therefore acts mainly as a reliability check, and the floor and ceiling (the spine's planning band, taken from the throughput note's planning figure of 45 unattended hours per week ([research note](research/notes/gap_unity_throughput.md) §4) and a 60 h upper bet) limit how far a 62 h window is extrapolated over seven weeks (design judgment).

**Rule (key decision KD10; outcome-blind; applied at G3; recorded in Prereg-1):** choose the largest design whose demand at the burn-in p50 job time, including the +10% re-run allowance, is ≤ 0.8 × C (≤ 312 h at C = 390; ≤ 228 h at C = 285). If none fits, the no-fit rule in §4.4 applies.

| Burn-in p50 | C = 390 h | C = 285 h |
|---|---|---|
| 100 s | S-plus (310 ≤ 312) | S-lean (213 ≤ 228) |
| 149 s | S-mid (299) | S-min (213) |
| 170 s | S-lean (275) | S-min/FB5 (193; S-min needs 229 > 228) |
| 200 s | S-lean (301) | S-min/FB5 (212) |

This table repeats [06 §2.4](06_evaluation_protocol.md#24-capacity-and-the-outcome-blind-size-rule); the slip cases (C = 180, 240 and 330 h) are in §4.4.

### 6.4 Worker-hour budget summary

| Phase | Weeks | Hours | Available |
|---|---|---|---|
| Development jobs and spikes | W0–W4 | ≈ 15 h | Attended |
| G1b night soak | W2 | 8 h | One night |
| Pre-campaign: burn-in, metric validation, determinism, calibration, DEC-9 re-run (only if S3-B41 did not run before W0; otherwise 4.8 h less), timing allowance | W5–W6 | ≈ 46 h @ 100 s; ≈ 57 h @ 170 s; ≈ 62 h @ 200 s | 90 h (2 × 45) |
| Campaign at the chosen size | W7–W13 | ≤ 0.8 × C by the size rule: 193–310 h across the worked cases in §6.3 (177–256 h under the G2-slip and G3-slip rules, §4.4); full demand table 177–434 h in §6.2 | C = 285–390 h (measured) |
| Extensions (if triggered) | W11–W13 | §9.5 | Capacity left at the 4 Jan and 15 Jan checks |
| Stage 2 carry-over (S3-B41, S3-B42; not Stage 3 capacity) | Before W0; W0–W4 nights; after G7 | ≈ 3–6 h + ≈ 55 worker-hours (≈ 62–86 h of wall) | The carry-over window and idle nights ([00 §4](00_stage2_reconciliation.md#4-the-stage-2-carry-over-calendar)) |
| **Total** | W0–W13 | ≈ 15 + 8 + 46–62 + campaign | 90 h pre-campaign + 285–390 h campaign |

Pre-campaign check at 100 s: burn-in, 6 dev Track G blocks × 4 cells plus 2 dev Track R tasks × {A, B×3, MA-verdict} = (6 × 217.9 + 2 × 0.75 × 94.5)/60 = 24.2 h; validation (17 validation defects + 7 reserves, defect and control × 3 seeds), 45 jobs for the 15 new obligation and gate fixtures of [05 §9.7](05_environments_assets_and_benchmarks.md#97-validation-matrix) (15 × 3 seeds; design judgment), 20 determinism jobs and 72 calibration captures = (144 + 45 + 20 + 72) × 115 s = 9.0 h; DEC-9 re-run 6 × (6 × 85 + 12 × 50) + 6 × (9 × 85 + 20 × 50) s = 17,250 s = 4.8 h (pipe jobs at 70 s + 15 s, so independent of the new-family job time); timing allowance 8 h; total ≈ 46 h. The spine's pre-campaign figures (44 h at 100 s, 55 h at 170 s, 60 h at 200 s) exclude the 45 fixture jobs, which add ≈ 1.4 h at 100 s, ≈ 2.3 h at 170 s and ≈ 2.7 h at 200 s. The 8 h line is not a second G1b soak: it covers TP2/TP3 repeats and a night-soak re-check after the Mon 30 Nov update (design judgment); the G1b soak itself runs in W2 and is counted on its own row.

### 6.5 Storage

Each job keeps Stage 2's nine 1280 × 720 triplets with a float EXR (OpenEXR; ≈ 11–15 MB uncompressed each; written ZIP-compressed), so a job is plausibly 60–150 MB before compression (estimate; measured at TP1 and T14). At S-full the campaign is ≈ 3,700 jobs (Track G 32 × 4 × 11 = 1,408; Track R ≈ 16 × 72 × 0.75 = 864; Study 2 ≈ 55 × 11 = 605; Study 3b 144; replay extras ≈ 640) and ≈ 4,000 with re-runs. 3,500–4,000 jobs × 60–150 MB ≈ 0.2–0.6 TB, plus pre-campaign jobs and ≤ 50 GB of snapshots ≈ **0.3–0.7 TB** (an upper bound, since compression reduces it); a 2 TB off-machine SSD is provisioned (OD-9; DEC-13 covers only published demonstration bundles, [00 §1](00_stage2_reconciliation.md#1-what-the-plan-assumed-and-what-stage-2-delivered)), and nightly mirror time is checked against the night window. Public release: manifests, ledgers, specs, telemetry, gate recomputations and canonical PNG frames (≈ 10–20 MB per run); full raw evidence on institutional storage on request.

### 6.6 Dollar budget

**DEC-43 (2026-10-21) amends this section.** Every model call now runs on Claude Haiku 5.5 instead of DeepSeek, and all
API spend together is capped at **US$100 per calendar month**, enforced before each call by the monthly spend guard;
DEC-33's US$600 total stays on record but cannot bind over the months left. Haiku 5.5 charges US$0.10 / 0.50 per million
input / output tokens for a prompt up to 100,000 tokens and US$0.50 / 2.50 for every token of a longer one (re-read
2026-10-21). On the per-run estimates below, the MA and pipeline calls (prompts well under 100k) cost about a third to a
half of the DeepSeek figures, and S\* and S\*-struct cost up to about twice them when their context passes 100k
(prompt caching cuts their re-read input to US$0.01 / 0.05 per million); so the low end of the API total stays near
US$140 and the high end could reach about US$500, which the cap spreads over the campaign months (re-estimate from the
burn-in's measured per-run costs). The table below is the plan's DeepSeek estimate, kept as written.

DeepSeek costs use the plan's per-run ranges at the locked peak rates (US$0.30 per million input tokens, US$1.20 per million output; [research note](research/notes/scenelab_stage2_map.md) §6), derived from the per-run estimates in the single-agent control [research note](research/notes/gap_single_agent_control.md) §5: A 0.02–0.05, B×3 0.10–0.15, MA 0.30–0.45, MA-static and MA-verdict 0.28–0.42, S\* and S\*-struct 0.60–2.50 (they re-read their own context; the single-agent control note estimates 6–10× the input tokens of Stage 2's condition F, an inference, [research note](research/notes/gap_single_agent_control.md) §5).

| Line | Arithmetic | US$ low | US$ high |
|---|---|---|---|
| Study 1 at S-full | 1.1 × [32 × (Track G cells) + 16 × 0.75 × (Track R cells)] = 1.1 × (32 × 1.78 + 12 × 2.18) low; 1.1 × (32 × 5.87 + 12 × 6.49) high | 91 | 292 |
| Burn-in | 6 × (MA + MA-static + S\*-struct + S\*) + 2 × (A + B×3 + MA-verdict) | 11 | 36 |
| Study 2 | 55 runs (51 + 4 burn-in) × 0.30–0.60 | 16 | 33 |
| Study 3 and offline (DeepSeek) | Estimate | 10 | 25 |
| Claude Haiku 5.5 (offline judging, FM annotation) | Estimate, < 30 | ≈ 10 | 30 |
| **API total** | | **≈ 140** | **≈ 420** |
| Extensions if triggered (EXT-0 alone US$40–70; all, §9.5) | Estimates | +70 | +146 |
| **Cap (OD-4)** | | | **600** |

Other designs, Study 1 only: S-plus US$107–344, S-lean 70–204, S-min 60–175.

**Stage 2 carry-over runs** (S3-B41, S3-B42) spend from DEC-24's envelope (the policy cap of US$10 per run), not from the US$600 cap: ≈ US$25–50 expected (estimate from the Linux D/F re-run's US$3.07 over 24 runs; [00 §4](00_stage2_reconciliation.md#4-the-stage-2-carry-over-calendar)).

**Other cash.** 2 TB external SSD ≈ US$150–200 (estimate; cap US$250). Unity licences: no cost expected under a Student or university route (estimate; OD-5). **Contingency, not budgeted:** if no Student or university licence is confirmed at OD-5, paid Unity seats for up to 4 machines (worker, two development machines, RP's machine) × the annual seat price (to verify on Unity's plans page at OD-5; funding source confirmed under OD-4). RA-L overflow pages 2 × US$175 = US$350, fallback only. **Maximum budgeted cash exposure: 600 + 250 + 350 = US$1,200, plus any paid Unity seats decided at OD-5 (RK16).**

### 6.7 Human time

| Person | Tasks (hours) | Total |
|---|---|---|
| OP | Itemised below | ≈ 120 h itemised (≈ 15 days; + ≈ 8 h if the hardening pass runs) within 0.3–0.4 FTE × 18 weeks × 5 days ≈ 27–36 days |
| RA | Track G prompts 6; session 1 4; session 2 2.5; Study 3a 3–4; conditional: hardening pass 3–4 (W6, only if projected Δ1 < 0.20; design judgment) | 15.5–16.5 ≈ 16 h (18.5–20.5 h with the hardening pass) |
| RB | Track R GoalSpec review 2; prevalence prompts 2; session 1 4; session 2 2.5; Study 3a 3–4; FM coding 4 | 17.5–18.5 ≈ 18 h |
| RC | FM coding; backup rater | 4–8 h |
| RP | Clean-clone replay (W13); the Stage 2 reference if S3-B44 runs | ≈ 4 h (≈ 5 h with S3-B44) |
| Internal reviewer | Full draft (W16) | ≈ 4 h |

If S3-B44 runs, RA and RB each add ≈ 1 h in W3–W4 for the pipe calibration session (§3.7).

**OP, itemised** (hours are design judgment):

| OP task | Weeks | Hours |
|---|---|---|
| OD-1..OD-7, OD-17 and OD-19; licence route (OD-5); ethics query (OD-6) | W0 | ≈ 14 |
| Stage 2 carry-over, not in the ≈ 120 h: OD-20, starting S3-B41 and S3-B42, spillover checks | Before W0; W0–W4 | ≈ 8 before W0; ≈ 2 in W0–W4 |
| Related-work check and novelty sentences (S3-B38) | W1 | ≈ 8 |
| OD-8 to OD-11, OD-18; robot roster | W1–W2 | ≈ 6 |
| Asset admissions and catalogue freeze | W1–W4 | ≈ 12 |
| Track G GoalSpec sign-off (46 GoalSpecs at ≈ 10 min) | W4 | ≈ 8 |
| OD-12, OD-13; maintenance oversight | W3–W5 | ≈ 4 |
| OD-14; Prereg-1 review and signature (OD-15) | W6 | ≈ 10 |
| Conditional, not in the ≈ 120 h: re-signing the 46 Track G GoalSpecs after a hardening pass (only if projected Δ1 < 0.20) | W6 (Mon 7–Wed 9 Dec) | ≈ 8 |
| Risk-register review and deviation log (≈ 1 h every Friday) | W0–W13 | ≈ 14 |
| Prereg-2 signature; capacity checks | W10–W11 | ≈ 4 |
| Study 3a licence-text retrieval and hashing (120 proposals, many sharing a source) | W10–W11 | ≈ 10 |
| OD-16 venue go/no-go; introduction framing | W12 | ≈ 6 |
| Story selection, results review, upload (with E1) | W14–W17 | ≈ 24 |

The remaining 12–21 days of the allocation cover supervision, review of the daily integrity reports and paper co-writing. Peak weeks against ≈ 1.5–2 days (12–16 h) per week: W0 ≈ 15 h and W1 ≈ 15 h sit at the top of the band; W4 ≈ 13 h; W6 ≈ 11 h, or ≈ 19 h if the hardening pass runs, above the band; W10–W11 ≈ 8 h per week. The hardening pass also adds E1's and E2's re-reviews (≈ 2 h each, as in W3–W4; design judgment) to a week in which neither engineer has reserve, so it adds to RK1. If W0, W1 or W4 overruns, catalogue preparation moves to E2 (import) with OP signing only, and the hazard-coverage share of the GoalSpec review stays with E1 (design judgment).

The robot smoke tests T1–T14 (≈ 620 hands-on minutes; [research note](research/notes/gap_robot_drivers.md) §6) are inside E2's person-days, except T11–T13, which only extension EXT-4 needs (§9.5). Human minutes inside runs are logged; any manual edit disqualifies a run.

---

## 7. Operator decisions and deadlines

Each decision carries the plan's recommendation. A decision not taken by its deadline blocks the item in the last column.

| # | Decision (recommendation) | Deadline | Blocks if late |
|---|---|---|---|
| OD-1 | Adopt KD1–KD4 and KD13 (confirmatory design and C1 status rule; DVC with obligations; treatment and S\*-struct; evidence ladder; scope DeepSeek-V4.1-Flash) | Fri 30 Oct | Cell filters, Prereg-1 |
| OD-2 | Caps per KD7; final timeout, wall and worker-seconds from burn-in | 30 Oct (final Thu 10 Dec) | Daemon reservations; G3 |
| OD-3 | Confirm the DEC-9 removal (done on 13 Oct by A3-003; S3-B02 checks the hashes); approve the 12-run clean pipe re-run S3-B41 on the Stage 2 tag and the Linux runtime lock, preferably in the carry-over window | Before W0 (recommended); 30 Oct at the latest | Any run (G0) |
| OD-4 | Budget: US$600 API cap, 2 TB SSD, RA-L contingency; OP confirms the funding source for a paid Unity seat contingency (§6.6) | 30 Oct | Off-machine store (G2a) |
| OD-5 | Unity licence plan for every machine that runs Unity; Student or university licence preferred; recorded in `runtime.lock` | Fri 30 Oct (G0) | Unity work from Mon 2 Nov. W0 work runs under the existing Stage 2 licence; if OD-5 changes the licence, each machine is re-activated and the smoke job and `runtime.lock` check are re-run before G1a |
| OD-6 | Ask the EXU ethics office whether rater sessions need low-risk approval | 30 Oct (answer by 20 Nov) | Rater session 1 (W6); else FB7 |
| OD-7 | Book RA, RB, RC (W3–W6, W10–W13) and RP (W13); RB's booking covers the W5 yard GoalSpec review, and RA's covers Mon 7–Wed 9 Dec for the conditional hardening pass (§5.3) | Fri 6 Nov | Track G prompts (W3); RK11 |
| OD-8 | Unattended operation on the Ubuntu worker ([00 §3.3](00_stage2_reconciliation.md#33-linux-worker-operations)): unattended upgrades off and the driver, kernel and editor held; sleep, suspend and the lid switch off; a persistent X11 session and the daemon as systemd services; thermal logging; holds re-applied at Mon 30 Nov and Mon 4 Jan; the W8–W9 on-call rota (§5.1) | 6 Nov | Valid night soak (G1b) |
| OD-9 | Off-machine evidence store (an S3-compatible object store or a mirrored 2 TB SSD), live by W2; a Stage 3 decision of its own, because DEC-13 publishes only accepted demonstration bundles | Fri 13 Nov | G2a |
| OD-10 | Licence policy Tier 1 + UCL; Starter Assets confirmed at T8; mesh-licence emails to Clearpath and Unitree | 13 Nov | Catalogue freeze (W4) |
| OD-11 | Humanoid source (Starter Assets or the CC0 fallback) at G1a; robot roster from T1–T10 at G1b | 6 Nov / 13 Nov | Envelope r_h (W2); G1c |
| OD-12 | Claude Haiku 5.5 as second model family (offline judging, FM annotation, EXT-0 generator); locked prices | Fri 20 Nov | Adapter (S3-B19) |
| OD-13 | Shadow branch; S-URP route; search off in Study 1 (X3 was met on 14 Oct, so the "F (no search)" clause does not trigger) | Wed 2 Dec (G2b) | Prereg-1 gate list |
| OD-14 | Design size by rule (§6.3); C1 status: C1 stays confirmatory only if burn-in projects Δ1 = s·g·r ≥ 0.20 ([06 §5.2](06_evaluation_protocol.md#52-c1s-status-is-decided-before-the-data)); S\* variant and masking policy; final caps; the value of H | Thu 10 Dec | G3 |
| OD-15 | Sign Prereg-1 and Prereg-2 | Fri 11 Dec; Fri 8 Jan | First confirmatory run; first Study 2/3 run |
| OD-16 | Venue go/no-go at the MPR check; no preprints or workshop versions until the IROS 2027 anonymity rules are checked | Fri 22 Jan (earlier under the no-fit or second G3-slip rule, §4.4) | Writing plan (KC3) |
| OD-17 | Raise the S\*/S\*-struct input cap to 256k tokens (a lock change from Stage 2's 160k vision-input policy: a new `single_agent` lock entry at 256k); adopt the worker-seconds scaling rule | Fri 30 Oct | S\* harness (S3-B15) |
| OD-18 | Optional written query to Unity on whether UCL Starter Assets may appear in renders shown to a vision-language model | 6 Nov | None (ambiguity stays stated) |
| OD-19 | Staffing route ([00 §6.1](00_stage2_reconciliation.md#61-operator-decisions)): E1 and E2 as people (as planned) or as AI agent lanes under OP (as in DEC-11) with the same independence rules; RA, RB, RC, RP and the internal reviewer as people, with FB12 as the fallback; whether S3-B44 runs | Fri 30 Oct (G0) | OD-7; the wording of every rater-dependent result |
| OD-20 | Stage 2 carry-over calendar ([00 §4](00_stage2_reconciliation.md#4-the-stage-2-carry-over-calendar)): S3-B41 and S3-B42 in the carry-over window, the spillover rule, S3-B43's owner | Before W0 (recommended); G0 at the latest | Nothing in Stage 3 |

---

## 8. Risk register

Likelihood and impact are H (high), M (medium) or L (low). OP reviews the register every Friday from W0 to W13, including the gate-free weeks W7–W9, and again at G7 and G8 (design judgment).

| # | Risk | Likelihood | Impact | Trigger | Mitigation | Owner |
|---|---|---|---|---|---|---|
| RK1 | Build overrun (team at 68.5 of 70 pd in W0–W6; E1 with no reserve), including a slipped Prereg-1 | H | H | Velocity < 70% at G1b; G2a or G2b slip; unplanned absence of either engineer ≥ 2 days in W0–W6; any W6 chain input missing on Thu 10 Dec | Committed BC1–BC4; BC5–BC7 by trigger; E1 deferral list (§4.3a), applied at once on an absence; G2-slip and G3-slip rules (§4.4) | OP (E1, E2) |
| RK2 | Jackal unstable at 0.02 s | M | H | T4 fails | Solver iterations → WheelCollider (with its own injections) → kinematic; on the kinematic rung, physics tasks → reserves (FB2) | E2 |
| RK3 | ShadowProbe fails to render casters | M | M | S-PROBE | On/off pair; DM1 soft; shadow branch (FB8) | E2 |
| RK4 | Runtime URP override changes template hashes | M | M | S-URP | Pipeline-asset clone vs set-and-restore; BC5 | E2 |
| RK5 | Jobs slower than planned (149–200 s) | H | H | TP1; burn-in p99 | Warm snapshot; capture drop order (FB4); ladder to S-min/FB5; worker-seconds scaling; no-fit rule (§4.4) | E2 (E1) |
| RK6 | In-loop wall binds | L | M | Burn-in p99 run > 100 min | Wall set from burn-in; turn caps bind first | E1 |
| RK7 | S\* request failures (48 MiB request-body limit, reasoning tokens accumulating in context, images inside tool results) | M | M | > 10% client errors in burn-in | Overflow masking at 200k tokens / 40 MiB; `file_id` (an uploaded-file reference in place of inline image bytes); the JSON-action variant (actions emitted as JSON without native tools, so reasoning is not re-sent) (DP1–DP6) | E1 |
| RK8 | No dynamic gap, or C1 effect too small to test | M | H | g < 0.20 or projected Δ1 = s·g·r < 0.20 at OD-14 | One template-hardening pass; C1 demoted to estimation; prevalence arm | OP |
| RK9 | Unattended or holiday outages; summer heat | M | M | Missed nights; > 5% throttled samples | On-call rota and escalation (§5.1); remote check; `recover-run`; stratified order; thermal log | E1 |
| RK10 | Model alias or price change; API overspend | L–M | M | Served model string changes; cumulative API spend at G4 projects > US$500 | Deviation protocol; interleaving; re-run as a new study version (FB9). On overspend, no further extension starts; if the projection still exceeds US$600, OP chooses under OD-4 between raising the cap and the next step-down row (§9.3); cell definitions and the masking policy never change mid-campaign (design judgment) | E1 |
| RK11 | Raters unavailable (Stage 2 found none, DEC-17) | H | M | Not booked by 6 Nov | RC backup; FB7; FB12; DVC is rater-free | OP |
| RK12 | Leakage found late | L | H | L-gate or canary fails after the freeze | Stop, fix, new study version (KC4) | E1 |
| RK13 | Laptop failure or reinstall (DEC-14's reinstall destroyed Stage 1's raw evidence) | L | H | Hardware fault; OS reinstall | Nightly off-machine sync (OD-9); carry-over runs publish to release assets; declared re-baseline; RA-L if > 1 week lost | OP |
| RK14 | IROS 2027 call changes rules | M | L | Call posted (≈ Nov–Dec, estimate) | Self-contained 6-page core plus 2 pages, portable to RA-L ([08 §1](08_paper_plan.md#1-venue-fallbacks-and-dates)); re-check | OP |
| RK15 | Positioning attack from temporal-verification work (Cutscene Agent 2026; SceneWeaver 2025) | M | M | W1 related-work check | Narrowed novelty: evidence ladder plus context-separation control | OP |
| RK16 | Unity Personal ineligible for this use | M | H | OD-5 | Student or university licence; worker re-activation; smoke job and lock re-run; paid seats as the contingency (§6.6) | OP |
| RK17 | Clean references fail their own dynamic gates (radius, envelope, follower) | M | H | G1c turn-margin acceptance | Radius re-derivation; follower tuning; FB11; reserves | E2 |
| RK18 | Study 2 slips past the MPR | M | M | Orchestrators not ready by Fri 8 Jan | MPR (d) restricted to SC, Hi, Hy; G3b action (§5.2); interleaving from 11 Jan | E1 |
| RK19 | Obligations or new gates create a DVC floor | M | H | Burn-in DVC < 10% in every cell, or references fail obligations | Obligation tolerances and per-gate acceptance fixed before Prereg-1 | E1 |
| RK20 | The Linux unattended stack fails: the X11 session is lost, a driver or kernel update breaks Vulkan, or a container does not restart | M | H | The soak or an integrity report shows a lost session or a runtime-lock mismatch | Holds and systemd services ([00 §3.3](00_stage2_reconciliation.md#33-linux-worker-operations)); updates only in maintenance windows, each followed by a lock re-run; FB6 | E1 |
| RK21 | Stage 2 carry-over runs crowd or perturb the worker | L | M | The pilot is not complete by Sun 25 Oct; a lock mismatch after a spillover night | Yield rules ([00 §4](00_stage2_reconciliation.md#4-the-stage-2-carry-over-calendar)); a separate checkout of the pilot tag; a lock check after each night; the pilot stops first | OP |

**Monitoring during the campaign.** A daily integrity report pooled across cells (completeness, crash rate, cap-bound rate; no outcomes), a 15-minute morning check under the W8–W9 rota (§5.1), and the intermediate exits in §5.2. No efficacy or futility look: the only interim (G4) checks the harness.

---

## 9. Fallbacks, cut ladders, kill criteria and extensions

All of the following are fixed before outcomes and recorded in Prereg-1; extensions run only on spare capacity. Every trigger is an engineering or capacity trigger, never an outcome trigger ([06 §8.2](06_evaluation_protocol.md#82-fallbacks-chosen-before-outcomes)).

### 9.1 Fallbacks

| ID | Trigger | Action | Effect on claims |
|---|---|---|---|
| FB1 | X1 still open (not triggered: X1 was met on 14 Oct with AI agent raters, DEC-17) | V stays descriptive, as it does anyway | None (V is never in DVC) |
| FB2 | Jackal driver fails | Solver iterations → WheelCollider (WheelCollider-specific injections) → kinematic NavMeshAgent. Only on the kinematic rung: R03–R06 become not applicable and are replaced by the next unused reserves in the order RR5, RR2, RR4, RR1, after any FB8, FB11 or BC5 substitutions ([05 §9.6](05_environments_assets_and_benchmarks.md#96-substitution-rules-decided-at-g2b-recorded-in-prereg-1)) | On the kinematic rung: DM5/DM6 not applicable and fewer EMERGENT tasks (reported) |
| FB3 | One family fails G2a/G2b | Single family: at most 20 Track G (16 at S-full) + 8 Track R blocks, plus reserves | C1 and C2 estimation-only under the shortfall rule (§9.2), reported as estimates with intervals |
| FB4 | Job time over budget | Drop order: stream A to 1 s → stream B to canonical frames → full-resolution probes → prop–prop checks every 10th step; never drop DM2, DM4b, DM5, LPI, obligations | Coarser shadow onset |
| FB5 | Over cap, or timeout > 300 s | 6 + 3 executions in every cell (S-min/FB5) | Smaller search per run |
| FB6 | Unattended operation fails | Attended (≈ 20 h/week, so at most ≈ 140 h over W7–W13); no rung fits, so the no-fit rule (§4.4) applies | Confirmatory status by the shortfall rule (§9.2) |
| FB7 | Raters short | 12 calibration bundles per family; no session 2; gates kept, missing acceptance check stated | Weaker metric-validity evidence |
| FB8 | DM1a not promoted | Shadow branch: R07 → RR1, R08 → RR3; DM1 soft with rater κ | Shadow validity declared outside the primary outcome |
| FB9 | Model drift | Deviation protocol; new study version | Scoped to the served version |
| FB10 | No family passes G2 | "pipe_v2-dyn": pipe with a gate closing at t = 8 s and headlight-shadow defects; same cells; 8 fixtures | Indoor/outdoor and robot questions become limitations; CoG or RA-L |
| FB11 | Humanoid EMERGENT injection fails validation | R01 → RR5, R02 → RR6 | Larger EMERGENT × robot confound (reported) |
| FB12 | OD-19 finds no person for a human role, or the OD-7 bookings fail | The role is done as Stage 2 did it ([00 §6.3](00_stage2_reconciliation.md#63-fallback-fb12-new-human-roles-done-by-agents)): two blinded agent raters from a family that no Stage 3 run role uses (never Claude Haiku 5.5); prompts written by a session that has seen no system code, fixtures or defects; an agent clean-clone replay; per-gate thresholds unchanged | Metric-validity and agreement results labelled "agent-rated"; no confirmatory test changes (DVC is rater-free) |

### 9.2 Confirmatory status under a shortfall

One rule, fixed in Prereg-1 and applied to every fallback (FB3, FB6, the no-fit rule) and to the KC5 prefix. It keeps the spine's thresholds: under FB3, C1 is an estimate if fewer than 24 Track G blocks exist; under FB6, C1 and C2 are estimates if fewer than 40 Study 1 blocks exist; under KC5, the preregistered balanced prefix is analysed.

| Test | Confirmatory at the freeze only if | Otherwise |
|---|---|---|
| C1 | Its status rule passed at OD-14 ([06 §5.2](06_evaluation_protocol.md#52-c1s-status-is-decided-before-the-data)) **and** ≥ 24 complete Track G blocks exist (S-min's C1 n), **and**, under FB6 or the no-fit rule, ≥ 40 complete Study 1 blocks exist (spine FB6) | Reported as an estimate with its 95% interval; C2 is tested alone at α = 0.05 |
| C2 | ≥ 40 complete Study 1 blocks exist (S-min's C2 n) | Reported as an estimate with its 95% interval; a confirmatory C1 is then tested alone at α = 0.05 |

Applying the 40-block C2 threshold to FB3, the no-fit rule and the KC5 prefix extends the spine's FB6 rule (design judgment). A test that stays confirmatory on the KC5 prefix runs on the preregistered balanced prefix at the preregistered α. The family-2 gate follows [06 §5.4](06_evaluation_protocol.md#54-second-family-serial-gatekeeping). Under FB3 both tests are estimation-only (at most 28 blocks): C1 by the spine's FB3 rule, C2 by the extension above. The MPR (§10) can still be met with estimates only. If the PI wants C1 to survive FB3, RA would have to write 8 reserve Track G prompts per family in W3 (open item, §12).

### 9.3 Campaign cut ladder and step-down table

Rungs, applied in order: **CL1** Study 3b to 72 builds; **CL2** drop the Study 2 extra seeds; **CL3** drop S\* from Track G (= S-lean); **CL4** Track G to 24 blocks and Study 2 to 2 prompts (= S-min). **Never cut:** MA, MA-static and S\*-struct on retained Track G blocks; all 7 cells on Track R; Study 2 SC, Hi and Hy at N ∈ {5, 30} on ≥ 2 prompts.

The rungs do not map one-to-one to design sizes, so "one size down" (KC2, G4, G5) means the next row of this table (design judgment):

| From → to | Apply | Note |
|---|---|---|
| S-plus → S-full | Truncate Track G to the first 32 blocks of the stratified order | No CL rung covers this step |
| S-full → S-mid | CL1 + CL2 | |
| S-mid → S-lean | CL3 | |
| S-lean → S-min | CL4 | |
| S-min → S-min/FB5 | FB5 | |
| Below S-min/FB5 | No-fit rule (§4.4) | Balanced prefix; status by §9.2 |

### 9.4 Kill criteria

| ID | Check | Condition | Action |
|---|---|---|---|
| KC1 | G2b (Wed 2 Dec) | No validated family | FB10 |
| KC2 | G4 (Fri 8 Jan) | < 40% of Study 1 blocks complete | Apply the next row of the step-down table (§9.3) |
| KC3 | G6 (Fri 22 Jan) | MPR not met | No IROS submission; RA-L by Fri 30 Apr 2027 or CoG 2027 (≈ mid-March, estimate) |
| KC4 | Any time | Leakage or harness defect affecting > 25% of completed blocks | New study version |
| KC5 | Fri 15 Jan | < 60% of Study 1 blocks complete | Analyse the preregistered balanced prefix; confirmatory status by §9.2 |

Blocks run in a preregistered random order (seed 20261004) stratified so that any prefix is balanced over family × track × robot; a shortfall therefore truncates to a balanced design rather than an outcome-dependent one.

### 9.5 Extensions (capacity-triggered; checked Mon 4 Jan and Fri 15 Jan)

Listed in the proposed order, which Prereg-1 fixes. Hours at 100–200 s/job. All are estimates, never confirmatory.

**Trigger (design judgment).** At each check, the next extension in order starts only if (projected C to the end of W13 − worker-hours already used − remaining preregistered demand at the campaign p90 job time) ≥ 1.1 × the extension's hours at 200 s, **and** the cumulative API projection including it stays ≤ US$600. Extensions are taken strictly in order; the first that fails the test stops the list.

| ID | Content | Worker-hours | pd (design judgment) | API US$ (estimate) |
|---|---|---|---|---|
| EXT-0 | Claude Haiku 5.5 as generator, MA vs S\*-struct on 16 Track G blocks (+32 runs) | ≈ 29–39 h (16 × (46.1 + 62.3) min = 28.9 h at 100 s) | 0.5 (adapter, §4.2) | 40–70 |
| EXT-8 | MA without the vision critic on Track R (+16) | ≈ 9–13 h | 0.25 | ≈ 5–7 (16 × MA's 0.30–0.45) |
| EXT-7 | MA with one planner strategy (MA-1strat) on Track G (+32) | ≈ 25–34 h | 0.25 | ≈ 10–14 |
| EXT-5 | Insights vs scores-only vs none, builds only | ≈ 3 h | 0.25 | < 2 |
| EXT-1 | Study 2 outdoors with the humanoid, Hi vs Hy at N = 30 (3 prompts + 2 burn-in) | ≈ 7–9 h | 0.5 | ≈ 2–5 |
| EXT-2 | Stretch cell F on Track R (+16) | ≈ 15–19 h | 0.25 | ≈ 3–8 |
| EXT-3 | S\*-static on Track R (+16) | ≈ 14–17 h | 0.25 | ≈ 10–40 (16 × 0.60–2.50) |
| EXT-4 | Unitree G1 push demos and video (needs T13); ML-Agents Walker demo (needs T11/T12) | ≈ 8 h | ≈ 1.5 (T11–T13 ≈ 210 hands-on minutes, [research note](research/notes/gap_robot_drivers.md) §6, plus demo capture) | 0 |
| **All** | | ≈ 110–142 h | ≈ 3.75 (0.5 of it already in §4.2), from post-W6 slack | ≈ 70–146 |

With the API total of US$140–420, running every extension would reach ≈ US$210–566: inside the US$600 cap, with little margin at the high estimate. The API condition in the trigger enforces the cap if per-run costs exceed these estimates. EXT-6 (24-candidate scaling) is retired.

---

## 10. Minimum publishable result

Fixed before outcomes; checked **Fri 22 Jan (G6)**, or earlier under the no-fit and second G3-slip rules (§4.4).

| Part | Requirement | Evidence |
|---|---|---|
| (a) | ≥ 1 new family's references pass every hard gate and obligation on the locked worker, with DM2, DM3 and LPI (and DM5 if the Jackal is physical) validated: 100% recall, 0 false positives × 3 seeds | Validation tables (G2a/G2b) |
| (b) | ≥ 24 complete Study 1 blocks under Prereg-1: ≥ 12 Track G blocks with MA, MA-static and S\*-struct, and Track R blocks with all 7 cells | Campaign ledger |
| (c) | Matched-cap ledgers | Per-run cap and binding-cap records |
| (d) | Study 2 with ≥ 2 base prompts × N ∈ {5, 30} for SC, Hi and Hy | Study 2 ledger |
| (e) | One worked-example bundle verifying offline | `verify-bundle` output |

If the MPR is met, the IROS 2027 submission proceeds (OD-16). If not, KC3 applies; the venue plan is in [08 §1](08_paper_plan.md#1-venue-fallbacks-and-dates) and the pre-written framing for each result pattern in [08 §7](08_paper_plan.md#7-result-patterns-and-pre-written-framings).

---

## 11. Definition of done

| # | Stage 3 is done when | Evidence |
|---|---|---|
| 1 | Prereg-1 was public before the first confirmatory run and Prereg-2 before the first Study 2/3 run; the deviation log is complete | OSF timestamps; signed tags; runner logs |
| 2 | Study 1 is complete at the preregistered size (≥ 40 blocks, i.e. at least S-min), or at the preregistered fallback design (FB3, FB6, the KC5 prefix) with its deviations logged; Study 2 core (33 runs; 22 at S-min); Study 3a; Study 3b at the preregistered build count; O1–O8; the DEC-9 re-run reported | Ledgers; deviation log; DEC-9 memo |
| 3 | Results frozen at G7; `analyze_stage3()` regenerates every number and figure from raw ledgers | Recompute-equality report |
| 4 | Every selected candidate and its replays are exported and `verify-bundle`-clean offline; ≥ 1 bundle per cell replayed from a clean clone by RP | Bundle index; RP report |
| 5 | Metric-validity κ and per-gate acceptance, judge α, judge-swap κ, the lintability table and L-sim recall are reported; the licence audit shows no Tier-3 bytes | Supplement tables; licence audit |
| 6 | The 8-page paper (6 + 2, portable to RA-L; IROS page rule taken from the 2026 call, to verify when the 2027 call appears, RK14) and video are uploaded by Fri 26 Feb, or under KC3 the RA-L (Fri 30 Apr 2027) or CoG 2027 submission is made; the anonymised release package is staged | Submission receipt |
| 7 | Worker and scripts stay alive through rebuttal and, on fallback, the RA-L 30-day revision window | Disk image hashed at G7 (§5.1); later replays from the restored image, or deviations logged |

---

## 12. Decisions and open items

**Decisions recorded here.** Team capacity is 10 pd per week (158 pd in total) and the W0–W6 build is booked at 68.5 of 70 pd, with BC1–BC4 committed, BC5–BC7 on measurable triggers (velocity defined in §4.3) and an E1 deferral list. Gates G0–G8 have fixed dates and exit evidence, with G2 split, a G2-slip rule, a G3-slip rule, a day-level W6 chain and measurable intermediate exits. The design size is chosen at G3 by the capacity rule (scheduled hours, measured duty factor, floor and ceiling), never from outcomes, and a no-fit rule covers capacity below every rung. One shortfall rule decides confirmatory status under every fallback; it keeps the spine's FB3 and FB6 thresholds and extends the 40-block C2 threshold to FB3, the no-fit rule and the KC5 prefix (design judgment). The API cap is US$600 against an expected US$140–420; paid Unity seats are an unbudgeted contingency. Fallbacks, cut ladders, kill criteria, the extension order and trigger, and the MPR are fixed before outcomes. The workstream-to-backlog mapping, the test and artifact names, the on-call rota, the OP hour estimates, the conditional hardening-pass schedule (§5.3) and the 25/20/15 session-1 clip split are design judgment.

**Open items**

| Item | Resolved at |
|---|---|
| Real per-job time on the Linux worker (≈ 116 s per real Linux job, against the ≈ 149 s Windows fit and the 85–120 s expected) and snapshot copy time | G0 (TP1, repeat by G1a), burn-in |
| Duty factor u and the value of H, hence capacity C (285–390 h) | G1b (first reading), saturated window Fri 4 Dec, OD-14 |
| ShadowProbe route, stream-B footprint, hash-stable URP override | G1a, G2b |
| Jackal chassis footprint and NavMesh radius; Jackal stability at 0.02 s; humanoid envelope r_h and D7 validity | Chassis footprint read at T2–T3 (W1) and NavMesh radius fixed at G1b; T4 stability (W2); burn-in re-check ([05 §5.1](05_environments_assets_and_benchmarks.md#51-clearpath-jackal-the-reference-wheeled-robot); design judgment departing from the design spine's section S5.2, which measures the chassis in burn-in); r_h and D7 at G1c, G2b |
| Burn-in s, g, r, p01, hence C1 status and projected power | Fri 4 Dec (provisional; hardening pass if projected Δ1 < 0.20), OD-14 (Thu 10 Dec) |
| Whether the family-2 gate opens on C2 alone after a C1 demotion (recommended; design judgment) | Prereg-1 (Fri 11 Dec) |
| Consequences of entry items still open at their gates where the spine sets none (the off-machine store, §1.3; X4 and X5 were met at the Stage 2 close) | G0 (OP) |
| Unity licences, and the seat price if the paid contingency is needed; Starter Assets licence text and Store-terms ambiguity; EXU ethics | G0 (OD-4, OD-5), G1a, 20 Nov |
| Whether RA writes 8 reserve Track G prompts per family so that C1 can survive FB3 (≈ 3 h more for RA; OP decision) | Before RA writes prompts in W3 |
| IROS 2027 call rules (pages, anonymity, preprints, video) | When the call appears (≈ Nov–Dec, estimate) |
| Staffing route, and the agent route for human roles (FB12) | G0 (OD-19) |
| Start of the Stage 2 carry-over runs and the pilot's spillover | Before W0 (OD-20) |
