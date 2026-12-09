# 00 Stage 2 as it closed: reconciliation with the Stage 3 plan

## In plain terms

Files 01 to 09 were written on 15 October 2026 on the assumption that Stage 2 would end with its six exit gates X1–X6 closed, on the Windows laptop described in the 9 October project-manager deck. Stage 2 did close that day, but not quite as assumed. The laptop now runs Ubuntu. Two AI agents, not people, calibrated the visual gate, and an AI agent did the "second person" replay. The prompt leak (DEC-9) had already been removed, the run lease had already been tested live, and the D/F comparison had run. The operator had also opted Stage 3 into a 180-run pipe pilot that the plan did not schedule. This file lists every difference. For each gap it names the Stage 3 work that closes it, who does that work and when. It changes no research question, study, hypothesis, cell, scene family, robot, gate, budget cap, venue or date in files 01–09. It only adds and re-words work around them.

## In this file

- [How to read this file](#how-to-read-this-file)
- [1. What the plan assumed and what Stage 2 delivered](#1-what-the-plan-assumed-and-what-stage-2-delivered)
- [2. What does not change](#2-what-does-not-change)
- [3. Gap-closing work added to the plan](#3-gap-closing-work-added-to-the-plan)
- [4. The Stage 2 carry-over calendar](#4-the-stage-2-carry-over-calendar)
- [5. The repository's Stage 3 workstreams WS7–WS14 in this plan](#5-the-repositorys-stage-3-workstreams-ws7ws14-in-this-plan)
- [6. Decisions, risks and fallbacks added or changed](#6-decisions-risks-and-fallbacks-added-or-changed)
- [7. Effect on budgets](#7-effect-on-budgets)
- [8. Edits made to files 01–09](#8-edits-made-to-files-0109)
- [9. Decisions and open items](#9-decisions-and-open-items)

## How to read this file

**Sources.** The SceneLab repository at commit `d1a8cfd` (Thu 15 Oct 2026, `main` after pull request #17), in particular:

- the ledger [`docs/status.md`](../status.md), including its stage 2 close-out and decisions DEC-1 to DEC-27;
- the closed Stage 2 plan [`docs/roadmap.md`](../roadmap.md) and the harness guide [`docs/benchmark.md`](../benchmark.md);
- the repository's own Stage 3 roadmap as it stood before this merge (`docs/stage3_roadmap.md` at `d1a8cfd`; [§5](#5-the-repositorys-stage-3-workstreams-ws7ws14-in-this-plan) maps it);
- the evidence directories under [`artifacts/`](../../artifacts/README.md).

Two figures were computed for this file from committed ledgers: per-job worker time from `artifacts/engineering-v1-df-r2/runs.csv` and `artifacts/engineering-v1/runs.csv`, and the pilot's worker-hours by the repository's admission rule. Both are marked (computed).

**Precedence.** Where files 01–09 and this file disagree about Stage 2's state, this file wins. Where this file and `docs/status.md` disagree about what exists, the ledger wins, as the repository's contribution rules require. Every edit this reconciliation made to files 01–09 is listed in [§8](#8-edits-made-to-files-0109).

**New identifiers** continue the plan's series: backlog items S3-B41–S3-B46, operator decisions OD-19 and OD-20, risks RK20 and RK21, fallback FB12, and the carry-over workstream WS-CO. The repository's workstream ids WS7–WS14 are kept as the repository wrote them. The labels "(design judgment)", "(estimate)" and "(to verify)" mean what they mean in [01](01_research_framing.md#how-to-read-this-plan).

## 1. What the plan assumed and what Stage 2 delivered

| # | Item | The plan assumed | At the Stage 2 close (evidence) | Gap | Stage 3 action |
|---|---|---|---|---|---|
| 1 | **X1** visual gate V frozen | Frozen after calibration by two blinded raters; otherwise FB1 ([01](01_research_framing.md#stage-2-entry-preconditions)) | Met 14 Oct with **two AI agent raters** (separate Claude sessions, not the critic's DeepSeek), re-ratified by the operator (DEC-17, DEC-19); `config/visual_gate_v1.json`, `artifacts/vision-calibration-linux/`. DEC-25 keeps this agent-calibrated V for Stage 3; the release keeps a `human_calibration` marker | No person has calibrated V | None for Stage 3's claims: V is descriptive and never part of DVC (KD2), so FB1's effect holds anyway. Optional human closure of the marker: S3-B44(b), decided at OD-19 |
| 2 | **X2** accepted repair bundle | One accepted real repair | Met 14 Oct: geometry and motion repairs under condition F passed H and V on all three replays; one bundle is the release asset `demonstrations-v1`, which CI fetches and re-verifies (DEC-13) | None | Wording only: "accepted under the agent-calibrated V" |
| 3 | **X3** cited retrieval | Cited retrieval in a real E or F run; otherwise search off | Met 14 Oct (`artifacts/run-r4-E-search/`), but the cited pages barely answered the question (repository WS11) | Retrieval relevance is unmeasured | None for Study 1, whose confirmatory cells never search ([03](03_agent_architecture.md)). OD-13's "F (no search)" clause no longer triggers. WS11 is deferred (S3-B45) |
| 4 | **X4** run lease live | Closed only offline on 9 Oct; live kill/restart probes in the W2 soak, blocking G1b | Met: on the real editor on 14 Oct, an API cancel stopped the editor within 5 s; a killed driver left no editor and recovered; a driver lost between upload and commit committed exactly once; a run survived a Redis flush and restart (`artifacts/ws2-real-checks/`; rows T04–T06, T17) | The Stage 3 daemon is new code wrapping the lease | S3-B07 becomes a regression re-check under the daemon, reusing Stage 2's recorded procedure (0.5 → 0.25 pd). G1b still requires it |
| 5 | **X5** clean-clone replay | By a second person | Met 15 Oct by **an AI agent's** clean-clone replay, accepted by the operator (DEC-23); the release keeps a `colleague_replay` marker | No person has replayed the reference | RP's W13 replay ([06](06_evaluation_protocol.md)) also replays the Stage 2 reference (≈ +1 h; S3-B44(a)); FB12 if no person is available |
| 6 | **X6** pull requests and CI | Enabled by W1 | Met since 13 Oct (DEC-12): `main` merges only pull requests whose "Standing checks (Linux)" pass, with merge commits only | None | The W0 audit confirms it. Stage 3 code follows [`CONTRIBUTING.md`](../../CONTRIBUTING.md); the full checks take ≈ 17 min |
| 7 | **DEC-9** leak | Open; E1 removes the constants in W0 (OD-3); a 12-run clean re-run in W5 | Resolved 13 Oct: the target values were removed from `prompts/evolution.md` by A3-003 before the X2 repairs; the D/F re-run used the clean prompt (DEC-16) | Removal is done. The engineering A/B (0/6 vs 6/6) still ran with the leak, on the retired Windows worker, and its raw evidence is lost (row 12) | S3-B02 shrinks to L-gate v1 plus a prompt-hash check (1.0 → 0.5 pd). The 12-run clean re-run stays, now S3-B41, on the tag `v0.1.0-research-prototype` and the Linux runtime lock, preferably before W0. OD-3 is re-worded ([§6](#6-decisions-risks-and-fallbacks-added-or-changed)) |
| 8 | **Worker operating system** | Windows 11 Home: Job Object, Windows Update pauses, Defender exclusions, WSL, recover at logon ([01](01_research_framing.md), [03](03_agent_architecture.md), [07](07_work_plan_timeline_and_risks.md), [09](09_references.md)) | The same laptop was reinstalled with Ubuntu 26.04.1 on 12 Oct and admitted on 14 Oct (DEC-14). It runs Unity 6000.3.25f1 on Vulkan in an X11 session (Stage 2 launched runs from a TigerVNC display) with NVIDIA driver 595.99.02, native PostgreSQL 16, and Redis, SearXNG and n8n in Docker. `config/runtime.lock.json` pins it; the Windows lock is kept as `config/runtime.windows-stage1.lock.json` | Every Windows-specific operation in the plan | [§3.3](#33-linux-worker-operations): S3-B06 moves to systemd services and a persistent X11 session (+0.75 pd, funded inside E1's W0–W1 load); OD-8 is restated for Ubuntu; the maintenance windows keep their dates; the POSIX process-tree supervisor (A2-006) replaces the Job Object |
| 9 | **Job timing** | ≈ 149 s per job, fitted to Windows runs; smoke job 70.2 s warm, 150.0 s cold | Linux S0 smoke cold 111.4 s (`artifacts/s0-smoke-linux/timing.json`; warm not measured). Real Linux D/F jobs average ≈ 116 worker-seconds (154 jobs); the Windows A/B averaged ≈ 184 s (84 jobs) (computed) | The planning anchor is stale, though in the favourable direction | TP1 (S3-B03) is re-based on Linux and must explain ≥ 90% of Linux job wall, with ≈ 116 s as the real-run reference. The 100 s and 200 s planning scenarios and the outcome-blind size rule are unchanged, because the rule uses the burn-in p50 |
| 10 | **Unattended daemon** | None; built in Stage 3 | Still none. `scenelab benchmark` has a resumable ledger; Stage 2's long runs were attended from the X11 desktop | As assumed | S3-B06 keeps its purpose; Linux port as in row 8 |
| 11 | **DEC-13** off-machine store | An open Stage 2 decision, closed by an S3-compatible store or a mirrored 2 TB SSD at OD-9 | Resolved 13 Oct differently: each accepted demonstration bundle is a GitHub release asset with a pinned sha256; raw evidence stays on the worker's disk (DEC-1) | Campaign raw evidence (≈ 0.3–0.7 TB, [07 §6.5](07_work_plan_timeline_and_risks.md#65-storage)) has no off-machine home | OD-9 becomes a Stage 3 decision of its own, no longer "DEC-13". S3-B11 is unchanged (0.5 pd, W2). Release assets, as in DEC-13, are reused for the published bundles |
| 12 | **Stage 1–2 raw evidence** | Kept on the worker | DEC-14's reinstall destroyed Stage 1's raw evidence, stores, bundles and Windows calibration captures; the sanitised summaries in `artifacts/` remain | The raw evidence behind the A/B result is gone, and a disk has, in effect, already been lost once | Strengthens OD-9 and RK13. Carry-over runs commit sanitised summaries and publish one accepted bundle per condition as a release asset. The paper cites 0/6 vs 6/6 only with S3-B41, as planned |
| 13 | **Remaining D/F slots** | 17 slots unrun; "no D, E or F comparison was ever run" ([01](01_research_framing.md#background-what-stage-2-established-and-what-it-could-not-answer)) | DEC-16 re-ran the comparison from scratch on Linux (`artifacts/engineering-v1-df-r2/`, 24 slots, frozen V): D accepted 11/12 runs, F 10/12; over 12 matched blocks F cost US$0.72 more; four fixtures support no claim | The background text was wrong | [01](01_research_framing.md) and [02 §6](02_inspirations_nature_papers.md#6-fate-of-each-stage-2-component) are re-worded. The comparison is still not cited as evidence |
| 14 | **Held-out A–F pilot** | Not in the plan (Stage 2's optional S7–S8) | The held-out set was frozen on 14 Oct (`benchmarks/heldout_v1.lock.json`: the 180-run schedule and the 90-run fallback). DEC-24 opted in to the full schedule "in stage 3" (US$10 per run cap; ≈ 63 worker-hours by the Windows admission estimate). The run path still refuses the held-out suite ([`docs/benchmark.md`](../benchmark.md)), and `analyze_pilot` is not built | A decided Stage 2 milestone with no slot on the one worker | S3-B42 and S3-B43: run before W0 and in worker time Stage 3 does not use, never from W5 to G7; analysed in post-W6 slack ([§4](#4-the-stage-2-carry-over-calendar)). It is not a Stage 3 study ([§2](#2-what-does-not-change)) |
| 15 | **Containment probes (T10)** | Extensions off (DEC-4); probes "never run on the Windows 11 Home worker" | Still not run; elevation is granted for Stage 3 (DEC-26; repository WS9) | Probes outstanding | Run after G7 (S3-B45). Generated C# stays off in every Stage 3 cell whatever the probes show (a non-goal in [01](01_research_framing.md#out-of-scope-non-goals)) |
| 16 | **Second worker (T17)** | One worker | None available (DEC-26); WS10 parked | None | Stays parked; cross-machine determinism is already a non-goal |
| 17 | **Callback acknowledgement (E-15)** | n8n is not mentioned in the plan | Design chosen (DEC-27); not built (WS13) | Not on Stage 3's evidence path | Deferred (S3-B45). The campaign daemon drives runs directly; n8n stays the operator's interface for single runs |
| 18 | **Soft-quality rating (WS12)** | Not mentioned | Not done; optional since DEC-25 | None for Stage 3 | Deferred (S3-B45) |
| 19 | **Portability (WS14)** | Development machines run Unity and the checks | The offline suite has never run on macOS | A development machine may be a Mac | S3-B46, before W0 |
| 20 | **Staffing and human roles** | Two engineers E1 and E2 (DEC-5), the operator, three human raters, a human replayer RP and an internal reviewer | DEC-11 reopened DEC-5: four AI agent lanes and an AI manager agent built Stage 2, with the operator deciding. No human raters were available (DEC-17), and no second person replayed (DEC-23) | The plan's capacity (10 pd per week) and every human-only role rest on people Stage 2 did not have | OD-19 at G0 confirms the staffing route; FB12 defines the agent route for the rater, replayer and reviewer roles; RK11 moves to high likelihood |
| 21 | **Unity licence** | Personal on the worker, eligibility doubtful (OD-5, RK16) | The Linux worker runs an active Personal licence (handover of 14 Oct) | Unchanged | OD-5 unchanged; a re-activation re-runs `scenelab runtime-lock --graphics-api Vulkan` and the S0 smoke on the worker |
| 22 | **Spend and model** | US$0.06–0.19 per real run; `deepseek-flash` serves DeepSeek-V4.1-Flash | Stage 2 spent US$4.05 over 518 calls; the D/F runs cost US$0.11–0.19 per accepted run; `config/models.lock.json` records the alias as DeepSeek-V4.1-Flash | None | Budgets unchanged; carry-over spend sits outside the US$600 Stage 3 cap ([§7](#7-effect-on-budgets)) |
| 23 | **Test baseline** | 705 offline tests (Stage 1) | 1,268 passed and 37 skipped at the close, each skip with its reason; the same checks run in CI | None | Stage 3 code keeps the standing checks green |

## 2. What does not change

- **Scope.** The research questions RQ1–RQ6, the thesis, C1 and C2, the family-2 tests, PC-R, the secondary, offline, Study 2 and Study 3 hypotheses, every cell, both new families, both robots, Track G and Track R, DVC and its gates, the obligations, the design-size rule, both preregistrations and their dates, gates G0–G8, the minimum publishable result, the venue and its fallbacks, and every non-goal in [01](01_research_framing.md#out-of-scope-non-goals).
- **Budgets.** The Stage 3 API cap (US$600, OD-4), E1's and E2's build-window load (68.5 of 70 pd; [§3.1](#31-changed-backlog-items)) and the velocity denominators at G1b.
- **The pipe family stays outside Stage 3's studies.** The carry-over runs are Stage 2 work under Stage 2's protocol, judged by Stage 2's frozen V, recorded in the repository ledger and cited in the paper only as Stage 2 context: the DEC-9 re-run in [08](08_paper_plan.md) Supp. 12, as already planned, and the pilot not at all (design judgment).
- **Precedence of Stage 3 work.** No carry-over item may delay a Stage 3 gate, enter Stage 3's capacity C or duty factor u, or change the Stage 3 runtime; each yields ([§4](#4-the-stage-2-carry-over-calendar); design judgment).

## 3. Gap-closing work added to the plan

### 3.1 Changed backlog items

| ID | Was | Now | E1 pd |
|---|---|---|---|
| S3-B02 | DEC-9 removal plus L-gate v1 (1.0 pd, W0) | L-gate v1, plus a check that every role prompt hash equals the post-A3-003 hash in the `engineering-v1-df-r2` ledger header | 1.0 → 0.5 |
| S3-B03 | TP1 explains the ≈ 149 s Windows fit | TP1 explains Linux job wall, with ≈ 116 worker-seconds per real Linux job as the reference | unchanged |
| S3-B05 | Stage 2 tag and DEC-9 re-run setup (W0) | Setup only if S3-B41 has not run before W0; otherwise a review of S3-B41's memo and ledger, plus its job timings as a first Linux sample for TP1 | unchanged (0.5) |
| S3-B06 | Daemon, recover-at-logon, integrity report (3.0 pd) | Daemon as systemd services in a persistent X11 session, recover at boot, the Ubuntu unattended settings of OD-8 ([§3.3](#33-linux-worker-operations)), integrity report | 3.0 → 3.75 |
| S3-B07 | X4 live probes | X4 regression under the daemon, reusing Stage 2's recorded live checks | 0.5 → 0.25 |
| S3-B11 | DEC-13 store live plus nightly mirror | Off-machine evidence store (OD-9) live plus nightly mirror | unchanged (0.5) |

Net change for E1 in W0–W6: −0.5 + 0.75 − 0.25 = **0**, so E1 stays at 35.0 of 35 pd and the team at 68.5 of 70 ([07 §4.1](07_work_plan_timeline_and_risks.md#41-per-engineer-per-week-load-in-the-build-window-w0w6) shows the re-planned W0 and W1 rows). E2's lane is unchanged.

### 3.2 New backlog items S3-B41–S3-B46

The full rows, with acceptance tests, artifacts and gates, are in [07 §3.7](07_work_plan_timeline_and_risks.md#37-stage-2-carry-over-items-s3-b41s3-b46). In short:

| ID | Item | Owner | When |
|---|---|---|---|
| S3-B41 | DEC-9 clean re-run: 12 runs of A and B on the two hard-failing engineering cases × seeds 11, 22, 33, on `v0.1.0-research-prototype` and the Linux runtime lock | Carry-over owner (OP) | Carry-over window before W0; otherwise W5 as originally planned |
| S3-B42 | Held-out A–F pilot (repository WS8, DEC-24): the opt-in change, a pilot tag, admission, and the admitted schedule (180 runs, or the frozen 90-run fallback) | Carry-over owner (OP; code before W0) | Carry-over window, then W0–W4 nights, then after G7 |
| S3-B43 | Pilot analysis and report (`analyze_pilot`, Stage 2 plan items O8.2 and O8.4) | E2 from post-W6 slack, or the carry-over owner | W14–W15, or after submission |
| S3-B44 | Optional human closure of Stage 2's standing markers: (a) RP also replays the Stage 2 reference; (b) RA and RB rate the 12 Linux pipe calibration scenes | OP, RP, RA, RB | (b) W3–W4; (a) W13 |
| S3-B45 | Deferred carry-overs: T10 containment probes (WS9), the callback acknowledgement (WS13), retrieval relevance (WS11), the soft-quality rating (WS12); WS10 parked | Carry-over owner | After G7 or after submission |
| S3-B46 | macOS portability check (WS14): the standing checks on a fresh macOS clone | OP or E1 | Before W0 |

The **carry-over owner** is the operator. Code for S3-B42 is written before W0 by whoever builds for the operator under OD-19, whether a person or an agent lane as in DEC-11, and is never drawn from the 158 pd of [07 §2.2](07_work_plan_timeline_and_risks.md#22-engineering-capacity) (design judgment).

### 3.3 Linux worker operations

These replace the Windows settings of OD-8 and the maintenance-window content of [07 §5.1](07_work_plan_timeline_and_risks.md#51-calendar-anchors). Each item is checked against the repository's [`docs/linux_setup.md`](../linux_setup.md) and [`docs/operator_guide.md`](../operator_guide.md) when OD-8 is decided (to verify per item).

- **Updates.** Unattended upgrades off. The NVIDIA driver (595.99.02), the kernel and the Unity editor are held, because `config/runtime.lock.json` pins them. Updates are applied only in the three maintenance windows (Mon 30 Nov, Mon 4 Jan, Mon 8 Feb), each followed by the S0 smoke job and `scenelab runtime-lock --graphics-api Vulkan`. The 35-day Windows Update pause limit no longer applies, but the dates stay, so the cadence and the G7 disk image are unchanged (design judgment).
- **Power.** Sleep, suspend and hibernate are masked, the lid switch is ignored, the performance power profile is set, and `nvidia-smi` logs temperatures, clocks and power through every night.
- **Display.** Unity captures need a GPU-backed X11 session. A persistent session (Stage 2 used a TigerVNC display) is started at boot by systemd. The daemon runs as a user service with lingering enabled and calls `recover-run` at boot instead of at logon.
- **Services.** PostgreSQL 16 runs as a system service; Redis (and SearXNG and n8n when used) run as Docker containers with restart policies. There is no WSL.
- **Soak criteria.** G1b's "no OS sleep or restart events" stands, and the soak also requires that the X11 session survives the night and that the runtime lock still matches in the morning.

## 4. The Stage 2 carry-over calendar

**The carry-over window, Fri 16 Oct to Sun 25 Oct 2026**, falls between the Stage 2 close and Stage 3's W0, when the worker is otherwise idle. The recommended order (OD-20; design judgment):

1. S3-B46 on a development machine (no worker time).
2. S3-B41, the DEC-9 re-run: ≈ 3–6 worker-hours (estimate from the Windows A/B's 12.7 min median and the Linux D/F's 20.4 min median run wall), at most US$1 per run (`--budget-usd 1.0`).
3. S3-B42: the opt-in change through a pull request with green checks, a pilot tag, admission, then runs. At ≈ 55 worker-hours (computed: the admission rule's p90 worker time over the Linux D/F runs, 925 s per run, × 1.2 × 180) and ≈ 62–86 h of wall time (computed: the mean and p90 wall of the Linux D/F runs × 180), the full schedule fits in the window only if runs start by about Tue 20 Oct and the worker runs through the nights under the resumable ledger (estimate). D and F are the heaviest conditions, so these are upper estimates for an A–F mix. Stage 2 ran its 24-slot D/F comparison as one 8-hour stretch.

**Spillover, if the pilot is not complete by Sun 25 Oct** (design judgment):

- It runs only on W0–W4 nights (19:00–07:00), from a separate checkout of the pilot tag. It never runs on the G1b soak night or on a night E2 has booked for captures.
- It never runs from Mon 30 Nov (W5 burn-in) to Mon 8 Feb (G7).
- After each spillover night the runtime lock is checked before any Stage 3 job starts. A mismatch stops the pilot (RK21).
- At G2a (Fri 27 Nov), if the 180-run schedule is incomplete, the repository's admission rule decides whether the frozen 90-run fallback is reported. Any remaining runs wait until after G7 (W14–W17), when the worker otherwise serves only replays.
- Pilot runs never enter Stage 3's capacity C, duty factor u or burn-in timing, because they use the Stage 2 runtime and the pipe family. Their infrastructure failures are reported separately and inform RK9 and RK20.

**Money.** Carry-over runs spend from DEC-24's envelope (the policy cap of US$10 per run), not from the US$600 Stage 3 cap. Expected spend is ≈ US$25–50 for the pilot and ≈ US$0.5 for the DEC-9 re-run (estimate from the D/F re-run's US$3.07 over 24 runs; conditions A–C cost less).

## 5. The repository's Stage 3 workstreams WS7–WS14 in this plan

Until this merge, the repository's `docs/stage3_roadmap.md` planned "stage 3" as the Stage 2 items still open at the close. They are carried here as the workstream **WS-CO (Stage 2 carry-over)**; none changes Stage 3's scope.

| Repo WS | Workstream | Repository's "done when" | In this plan | When | Effect on Stage 3 |
|---|---|---|---|---|---|
| WS7 | Human calibration of V (optional, DEC-25) | Human ratings confirm the frozen V, or a new rule version is frozen with its own calibration | S3-B44(b) | W3–W4, if OD-19 books human raters | None (V is never in DVC) |
| WS8 | Held-out A–F pilot (DEC-24) | The preregistered schedule (or its fallback) has run under the frozen V and the analysis is written, nulls included | S3-B42, S3-B43 | Before W0, W0–W4 nights, after G7; analysis W14–W15 | None; it yields to every Stage 3 gate |
| WS9 | Extension containment (DEC-26) | `scenelab containment-check` exists, its probes pass on the worker, and generated C# can be enabled | S3-B45 | After G7 | None; generated C# stays off in every Stage 3 cell |
| WS10 | Two-worker isolation | The isolation experiment passes | Parked | — | None |
| WS11 | Retrieval relevance | Cited sources answer their question on a fixed question set | S3-B45 | After G7 or after submission | None; search is off in Study 1 |
| WS12 | Soft-quality rating (optional, DEC-25) | A balanced subset rated and reported | S3-B45 | After submission | None |
| WS13 | Callback acknowledgement (DEC-27) | Receiver acknowledgement, automatic retry and delivery across an n8n restart, verified live | S3-B45 | After G7 or after submission | None; n8n is not on the evidence path |
| WS14 | Portability | The offline suite passes on a fresh macOS clone | S3-B46 | Before W0 | None |

**Branch names** ([`CONTRIBUTING.md`](../../CONTRIBUTING.md)): the plan's workstreams use `ws-a/<topic>` to `ws-h/<topic>`, and carry-over items keep `ws7/<topic>` to `ws14/<topic>`.

## 6. Decisions, risks and fallbacks added or changed

### 6.1 Operator decisions

| # | Decision (recommendation) | Deadline | Blocks if late |
|---|---|---|---|
| OD-3 (re-worded) | Confirm DEC-9's removal (done on 13 Oct by A3-003; S3-B02 checks the hashes) and approve the 12-run clean re-run S3-B41 on the Stage 2 tag and the Linux runtime lock, preferably in the carry-over window | Before W0 (recommended); Fri 30 Oct at the latest | G0 |
| OD-8 (re-worded) | The Ubuntu unattended settings of [§3.3](#33-linux-worker-operations); the W8–W9 on-call rota | Fri 6 Nov | A valid night soak (G1b) |
| OD-9 (re-worded) | Stage 3's off-machine evidence store (an S3-compatible object store or a nightly-mirrored 2 TB SSD), now a decision of its own because DEC-13 covers only published bundles | Fri 13 Nov | G2a |
| OD-19 (new) | Staffing route. (a) E1 and E2: people, as planned, or AI agent lanes under the operator, as in DEC-11, with the same independence rules. (b) RA, RB, RC, RP and the internal reviewer: people, as planned, with FB12 as the fallback. (c) Whether S3-B44 runs | Fri 30 Oct (G0); rater bookings still by OD-7 (Fri 6 Nov) | OD-7; the wording of every rater-dependent result |
| OD-20 (new) | The carry-over calendar of [§4](#4-the-stage-2-carry-over-calendar): start S3-B41 and S3-B42 in the carry-over window, adopt the spillover rule, and name S3-B43's owner | Before W0 (recommended); G0 at the latest | Nothing in Stage 3 |

### 6.2 Risks

| # | Change | Likelihood / impact | Trigger | Mitigation | Owner |
|---|---|---|---|---|---|
| RK11 | Raters unavailable: likelihood raised, because Stage 2 found none (DEC-17) | H / M | Not booked by Fri 6 Nov | RC backup; FB7; **FB12**; DVC is rater-free | OP |
| RK13 | Laptop failure: the trigger now includes an OS reinstall, since DEC-14's reinstall destroyed Stage 1's raw evidence | L / H | Hardware fault or reinstall | Nightly off-machine sync (OD-9); carry-over runs publish to release assets; declared re-baseline; RA-L if > 1 week lost | OP |
| RK20 (new) | The Linux unattended stack fails: the X11 session is lost, a driver or kernel update breaks Vulkan, or a container does not restart | M / H | The soak or a daily integrity report shows a lost session or a runtime-lock mismatch | [§3.3](#33-linux-worker-operations) holds and services; updates only in maintenance windows; lock re-run after each; FB6 | E1 |
| RK21 (new) | Carry-over runs crowd or perturb the worker | L / M | The pilot is not complete by Sun 25 Oct, or the lock mismatches after a spillover night | [§4](#4-the-stage-2-carry-over-calendar) yield rules; a separate checkout; a lock check after each night; the pilot stops first | OP |

### 6.3 Fallback FB12 (new): human roles done by agents

- **Trigger.** OD-19 finds no person for a human role, or the OD-7 bookings fail.
- **Raters (RA, RB, RC in rating and coding).** The role is done as Stage 2 did it (DEC-17): two independent, blinded AI agent sessions, each seeing only the rating package and the instructions. They come from a model family that no Stage 3 run role uses, so not DeepSeek. They are never Claude Haiku 5.5, which judges offline. If both are Claude models, every agreement statistic that also involves the Haiku judge is marked same-family.
- **Prompt writing (RA).** A session that has seen no system code, fixtures or defect list writes the prompts; OP's sign-off is unchanged.
- **Replay and review.** RP's replay is an agent's clean-clone replay, as in DEC-23. The internal review is an agent review plus OP.
- **What stays fixed.** The per-gate acceptance thresholds (rater recall ≥ 0.8, metric–rater κ ≥ 0.6) do not change.
- **Effect on claims.** Metric-validity and agreement results are labelled "agent-rated" everywhere, as DEC-25 labels V, and the paper's limitations say so. No confirmatory test changes, because DVC is rater-free.
- **How it is done.** Since the operator chose agents first for every human role (DEC-31), [`agent_raters.md`](agent_raters.md) gives the protocol: models, fresh blinded sessions, packages, frame strips for clips, transcript audits, labels, and the step left for people.

## 7. Effect on budgets

| Budget | Effect |
|---|---|
| Engineer person-days | W0–W6 unchanged (68.5 of 70; [§3.1](#31-changed-backlog-items)). After W6: up to 3 pd for S3-B43 and up to 2 pd for S3-B45 if either is done before G8, both from the ≈ 29 pd slack ([07 §4.2](07_work_plan_timeline_and_risks.md#42-after-the-build-window-w7w17)), never displacing analysis, writing or maintenance |
| Worker hours | The W5 pre-campaign need falls by the DEC-9 re-run's 4.8 h if S3-B41 runs before W0. Carry-over runs use only the carry-over window, W0–W4 nights and time after G7 |
| Dollars | The Stage 3 API cap is unchanged (US$600). Carry-over runs cost ≈ US$25–50 under DEC-24's envelope (estimate) |
| Operator time | ≈ 8 h before W0 (OD-19, OD-20, starting S3-B41 and S3-B42; outside the eighteen plan weeks), ≈ 2 h of spillover checks over W0–W4 and ≈ 1 h in W13 |
| Raters and replayer | Only if S3-B44 runs: RA and RB +1 h each (W3–W4); RP +1 h (W13) |

## 8. Edits made to files 01–09

Each edit corrects a statement about Stage 2's state or adds the gap-closing work above; none changes the research design. Earlier versions of every file are in the repository's git history and, for the drafts, in [research/design_history/file_snapshots/](research/design_history/file_snapshots/).

| File | What changed |
|---|---|
| [README](README.md) | Status (reconciled, merged into the repository, the ledger wins); this file in the index and reading order; the "assumed, built and tested" bullets; B14; the first operator decisions (OD-3, OD-19, OD-20, OD-8) |
| [01](01_research_framing.md) | The "assumed from Stage 2" label; the background on what Stage 2 established; the in-scope line; the Stage 2 entry table (every row updated to the close, three rows added); the open items; glossary entries for DEC-n, FB, OD, RK, the SSD, the worker, WSL, X1–X6 and the new identifiers |
| [02](02_inspirations_nature_papers.md) | §6 fates of condition D, condition F, V, `pipe_v1` and the A/B result; the "uncalibrated V" and "never run on a real bundle" statements; the Stage 2 row of the comparison table |
| [03](03_agent_architecture.md) | The fenced-job row and the execution guarantee (Linux supervisor instead of the Job Object); the daemon's recovery at boot; the containment wording; the OD range |
| [05](05_environments_assets_and_benchmarks.md), [08](08_paper_plan.md) | The identifier ranges only (FB1–FB12, OD-1..OD-20, RK1–RK21) |
| [06](06_evaluation_protocol.md) | Why V is not the verdict (agent-calibrated, not uncalibrated); FB1's status; FB12 added; RP's replay of the Stage 2 reference; the FB and OD ranges |
| [07](07_work_plan_timeline_and_risks.md) | §0 identifiers; §1.1–§1.3 (assumed system, entry checklist); §2.1 staffing note; §2.3 WS-CO; §3.1 S3-B02, S3-B03, S3-B05, S3-B06, S3-B07 and S3-B11; §3.5; new §3.7; §4.1 W0–W1 E1 rows; §5.1 maintenance windows; §5.2 G0 and G1b; §5.4 carry-over week and worker column; §5.5 Gantt chart; §6.4–§6.7; §7 OD-3, OD-4, OD-8, OD-9, OD-19 and OD-20; §8 RK11, RK13, RK20 and RK21; §9.1 FB1 and FB12; §12 open items |
| [09](09_references.md) | The plan-file key (00); §6.7 worker operations (Windows rows superseded, Linux sources added); a new §9.3 citing the repository sources of this file |

The research notes and the design history are left unchanged. They record what was known when they were written, notably [scenelab_stage2_map](research/notes/scenelab_stage2_map.md) (6 Oct) and the [9 Oct deck digest](research/notes/scenelab_stage2_pm_report_2026-10-09.md); this file supersedes them where they disagree with the close.

## 9. Decisions and open items

1. **OD-19, the staffing route**, is the largest open item. Stage 2 had no human raters, replayer or engineers in the plan's sense, and the plan's metric-validity evidence and capacity rest on people.
2. **OD-20, the pilot's start.** Each day the pilot starts after Tue 20 Oct moves runs into the W0–W4 nights, and from G2a past G7.
3. **The pilot in the paper.** Recommended: no claim and no table. At most one sentence of Stage 2 context in Supp. 12, after S3-B43 exists (design judgment).
4. **Containment probes before G7.** Recommended: no, even if the worker idles, because elevated firewall and process changes must not touch the campaign runtime between Prereg-1 and the G7 image (design judgment).
5. **Whether the human closure S3-B44 runs.** It costs ≈ 3 rater and replayer hours and removes two of the release's four standing markers. It changes no Stage 3 result.
