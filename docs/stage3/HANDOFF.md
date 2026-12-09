# Stage 3 handoff (written Thu 15 Oct 2026; updated Fri 16, Sun 18, Wed 21, Fri 23 and Tue 27 Oct, AEDT; the full handoff of Fri 23 Oct evening is §0, and the retirement of Tue 27 Oct heads it)

This page lets a colleague take stage 3 over from the GitHub repository alone. Stage 3 started on
2026-10-15. Six AI agent lanes did the work (DEC-30), coordinated by a manager session. Their working notes
were local; everything a successor needs is here or linked from here. The ledger,
[`../status.md`](../status.md) ("Stage 3 task ledger"), wins on any disagreement. The plan is in this folder
([`README.md`](README.md), [`07_work_plan_timeline_and_risks.md`](07_work_plan_timeline_and_risks.md)), and
the decisions are DEC-24 to DEC-44 in the ledger's decisions table.

Read in this order: this page; [`../stage3_roadmap.md`](../stage3_roadmap.md); the stage 3 ledger; the
decisions DEC-28 to DEC-44; [`../../CONTRIBUTING.md`](../../CONTRIBUTING.md); 07 sections 3 to 5.

## 0. State at the handoff (Fri 23 Oct 2026, evening)

**Update, Tue 27 Oct 2026: Studies 1–3 are retired (DEC-60) and Stage 3.1 is the deliverable.** The operator
changed stage 3's scope. Studies 1–3, Prereg-1 and Prereg-2 are retired, and stage 3's one deliverable is the
Stage 3.1 benchmark of physical interaction, safety behaviour and cross-run experience retrieval: a
feature-complete demo on Fri 6 Nov 2026 and a signed strict all-pass gate (81 of 81) by Tue 10 Nov 2026. Read
[`../stage31/README.md`](../stage31/README.md) first, then the Stage 3.1 task ledger in [`../status.md`](../status.md).
- **Decisions DEC-60 to DEC-64** (`status.md`): the retirement; the humanoid's declared, bounded upright
  stabiliser (DEC-61); the experience ledger's sources (DEC-62); one dated amendment after the rehearsal (DEC-63);
  the plan itself and its design choices (DEC-64).
- **Everything below this update is the record of the retired studies.** No gate, freeze or operator item in it is
  still due:
  - the old gates G1a to G8, the 4 Nov X4 rehearsal, and the 9 Nov G1b soak with its 18:30 reboot are cancelled;
  - `scenelab-campaign` stays disabled;
  - the open items of [`operator_decisions_2026-10-23.md`](operator_decisions_2026-10-23.md) lapse with the
    studies.
- **Every v1 and v2 input stays frozen, `UnityProjectV2/` included.** Stage 3.1 works in new files:
  `contracts/v3`, `UnityProjectV3/`, `stage31/`, `verify_v3/` and `memory/`.
- **The worker's unattended settings (OD-8) are in effect.** The sleep targets are masked, and logind reports lid
  and idle as `ignore` (checked 27 Oct; in effect since the reboots of 17 and 18 Oct). No reboot or package update
  from Fri 6 to Tue 10 Nov.
- **The lanes** are A to E plus a new lane F and a firewalled session RV (plan §6). The manager still merges their
  branches in trains.

The operator asked on 23 Oct for all progress to be recorded and merged so a colleague can take over. Everything below is
in `main` after the handoff merge train (`mgr/stage3-2026-10-23e`, the PR after #121). Where this section and older
sections disagree, this one is current; the ledger ([`../status.md`](../status.md)) still wins on task states.

**Update, Sun 25 Oct 2026 (merge train `mgr/stage3-2026-10-25a`).** A new manager session runs five lane sessions,
lanes A to E (A: E1 analysis; B: Unity validation, paper, Prereg-1 text; C: harness and ops; D: E2 fixtures, goal
compiler, capture; E: Prereg-2, Studies 2 and 3). They push branches, never PRs, and are never archived without the
operator's yes. What changed:
- **Worker display.** At 13:19 the operator's disk clean-up purged TigerVNC (its unbounded session log was on the
  root disk), removed the `scenelab-x11` unit, disabled the campaign daemon and the integrity timer, and moved
  `~/Unity` and `~/Backups` to `/data/home/user` (symlinks left). The operator held Unity work, then reinstalled
  TigerVNC 1.15.0; lane C restored `:2` with no log file (output to the user journal), no TCP listener and no new
  credential (`deploy/systemd/scenelab-x11.service`, `artifacts/x11-restore-r1/`, the recipe in
  [`g1b_soak_runbook.md`](g1b_soak_runbook.md) §2). The integrity timer is back; `scenelab-campaign` stays disabled
  and must be enabled (`systemctl --user enable --now scenelab-campaign`) before the Wed 4 Nov rehearsal.
- **Train (b), Mon 26 Oct (`mgr/stage3-2026-10-26a`):** DEC-54 implemented and green on real Unity (`artifacts/dec54-confirm-r1/`: standing suite EditMode 60/60, PlayMode 23/23; six engaged rows keep their verdicts); Study 2's fixed inventory (every organisation refuses removing, replacing or adding an `objects` entry; prereg2_checklist §3.2 item 8, pending the operator) and seeded Study 2 order (item 7); dead attempts' workspaces reclaimed; the 26 Oct entry-audit refresh (new open G1b exit item G1b-M1, the 25 Oct maintenance); the Study 2 GoalSpecs (US$0.136 of a US$0.25 cap; every N = 30 GoalSpec at the 32-hard-constraint cap, so the inventory rule, not `H.required_entities`, protects the objects), the campaign task set and the seeds' feasibility on real Unity; Study 3b's prompt rule and active canary probe with DEC-55's FloorPlan1 reference. When `config/study2.lock.json` is signed, note that it covers the inventory rule.
- **Decisions:** DEC-53 (P2-a: lane E drafts Study 2's task set for the operator's signature) and DEC-54 (DEC-50's
  step rule as a swept-circle clearance; lane B implements and re-runs it, branch `ws-b/steprule-fix`, not in this train).
- **Landed:** the X4 probe on v2 (P1 and P2 pass in direct form; P3 at the 4 Nov rehearsal); OC4, DM1b's occluder
  recovery, one Study 2 wall, recompute-equality on the smokes and the derived arms' self-check; Track G GoalSpec
  drafts 46 of 46; the capture profile review; E2's review of the 17 Study 2 role prompts (11 fixes); the capture
  rows (CAL4 in both families, yard D1 and D17; recorded "not evaluated" while DM1 is soft and the exposure window
  uncalibrated; apartment D1, D16, D17 wait for item 4); the Prereg-2 readiness refresh, the Study 3a run tool, the
  Study 2 task-set draft and the Prereg-2 text draft 1; the paper and Prereg-1 draft 5 synced.
- **Design judgments settled by the manager, pending the operator's approval with the Prereg-2 set:** OC4's four
  (prereg2_checklist §3.3), the read-only corridor and the Hi Supervisor's arbitration (03 §4.4 and Hi row notes),
  DM1b's majority rule, Study 3a's run order, Study 3b's Track G prompt subset.

**Read first:**
- [`operator_decisions_2026-10-23.md`](operator_decisions_2026-10-23.md): every decision that is the operator's before
  the Prereg-1 freeze (items 1–21) and Prereg-2 (P2-a to P2-e), each with options, the manager's recommendation and
  evidence. Decided so far: item 1 (DEC-49, 1.2 m Jackal doorways), item 2 (DEC-50, the step rule), item 3 (DEC-52,
  no licence email), item 8 (DEC-51, D7 dropped, FB11: R01 → RR5, R02 → RR6), item 10 (DEC-48, agents draft the task
  sets for the operator's signature). **Open, due by gate:** G1c (Fri 20 Nov): 4, 5, 6, 19; G2b (Wed 2 Dec): 7, 9;
  G3 (Fri 11 Dec, Prereg-1): 11–18, 20, 21; Prereg-2 (Fri 8 Jan): P2-a to P2-e.
- [`prereg1_checklist.md`](prereg1_checklist.md) (§4–§7 the design judgments the operator approves as a set, item 16;
  §8 triggered fallbacks) and [`prereg1/prereg1_text.md`](prereg1/prereg1_text.md) (draft 3, editable).
- [`prereg2_checklist.md`](prereg2_checklist.md) and [`prereg2_readiness_2026-10-23.md`](prereg2_readiness_2026-10-23.md).
- [`../../paper/README.md`](../../paper/README.md): the paper, an EDITABLE DRAFT until the operator's final confirmation
  (IEEEtran, 10 + 8 pages, every unfinished part a boxed placeholder); build with Tectonic
  (`~/.local/bin/tectonic -X compile main.tex` in a scratch copy) or `python3 scripts/check_paper_tex.py`.

**What is built and in `main` (23 Oct):**
- **Analysis (Study 1):** every Prereg-1 analysis the plan names is coded, with defaults unchanged wherever an operator
  decision is pending (item 13's interval seam `confirmatory.paired_interval`; item 20's family-2 flags have no
  default); study versions and deviations (gap 8); an end-to-end dry run on the real smoke ledgers
  (`artifacts/analysis-dryrun-r1/`, `scripts/analysis_dryrun.py`).
- **Analysis (Studies 2 and 3):** `eval_v2/study2.py`, `oc1.py` (OC1 to the manager's D4 rule), `study3.py`.
- **Campaign harness (`scenelab campaign-v2`):** Study 1, 2 and 3b runners; editor-hang rule with load watchdogs
  (EditMode 215 s, PlayMode 90 s, build 123 s; `infra_policy_sha256` 277cf334…); pid-tokened worker-queue lines;
  balance pairs; typed deviations with `study_version`; the burn-in order (`campaign-v2 order --burn-in`); the
  Prereg-2 package (`scripts/prereg2_package.py`, 4 of 21 items ready) and `config/study2.lock.json` (DRAFT).
- **Tasks (all DRAFT, unsigned, DEC-48):** RA's 40 + 6 Track G prompts (`tasks/track_g_prompts_draft.md`, checked by
  `scripts/check_track_g_constants.py`); RB's 16 prevalence prompts (`tasks_rb/`); the v2 goal compiler
  (`runs_v2/goal_compiler.py`) with the deterministic Track R binding, the relation convention table (PROPOSED,
  item 19) and the Track G and apartment Track R GoalSpec drafts; RB's apartment Track R verdicts v2 (all 11
  accepted, T-A04 pending item 19). The yard Track R package waits for the yard fixtures (item 7).
- **Validation:** apartment r4 and yard r4 on DEC-47's template (no regression; RR6 detected 3 of 3); the threshold-
  flip experiment (`artifacts/threshold-flip-r1/`); DEC-49 and DEC-50 implemented, with a 29-row confirmation batch
  (`s3-dec49`, 18:18–20:34 on 23 Oct, `artifacts/dec49-confirm-r1/`): every seeded row detected and every clean control
  clean on 3 of 3 in both families, the same verdicts as r4; no clean row tips; `doorway_fixed`'s RV-1 share 0.937.
  **Open, first for lane B:** the Unity standing suite on the DEC-50 commit fails one new test,
  `StepRule_NoTurnInPlaceWithAWheelOnAThreshold_DrivesOffFirst` (PlayMode 22 of 23; 29 turn steps with a wheel inside
  the rule's step band; the robot did not tip and arrived). Not diagnosed and not changed; two candidate causes are in
  the artifact's README (the test's corner geometry, or the rule's 0.6 m creep budget). The Python checks do not run
  Unity, so CI is green regardless. RR5 built and validated (no hard gate catches it: item 21);
  the editor-hang record (`artifacts/editor-hangs-r1/`: 6 in 7,337 launches since 16 Oct, about 0.3 % since 22 Oct noon).
- **G1b soak (Mon 9 Nov):** [`g1b_soak_runbook.md`](g1b_soak_runbook.md), `deploy/soak/g1b-2026-11-09/` (campaign
  disabled), `scripts/g1b_soak.py preflight --enable` after the operator's reboot at about 18:30.
- **Burn-in (W5):** [`burnin_plan_draft.md`](burnin_plan_draft.md): 46 slots, about 10 worker-hours and US$3.3
  typical; its blockers are listed there (signed dev GoalSpecs, operator items).

**Nothing runs on the worker at the handoff.** The daemon's campaigns are disabled; every lane job unit has ended.

**The agent lanes (sessions in the Claude desktop app, started by the manager session):** each pushes branches,
never PRs; the manager merges them in trains. Their working notes are outside the repository
(`~/.local/state/scenelab/lane-notes/`, and the shared side-session notes folder); what a successor needs is here.

| Lane | Role | Next step at the handoff |
|---|---|---|
| lane A | E1 analysis (eval_v2, Prereg-1/2 code and checklists) | switch `eval_v2.study2`'s wall to `runs_v2.campaign.study2_wall`; N = 30 fits (`artifacts/study2-n30-dev-r1/`: Hi 240k, Hy 170k of 640k construction output, no cap bound); DM1b's occluder recovery and OC4 are not built |
| lane B | paper and Prereg-1 text; Unity validation runs | finish `artifacts/dec49-confirm-r1/` if not merged; keep the paper and Prereg-1 text in step with decisions |
| lane C | harness, ops, Study 2/3b runners | finish the X4 probe port (WIP merged from `lane-c/x4-v2`; what is left is in `x4_probe_wip.md`; it already fixed a real X4 hole: `campaign_owner`, a lock that refuses a second `campaign-v2 run` on a live campaign); run the probe at the Wed 4 Nov rehearsal; then the G1b soak on Mon 9 Nov; delete the stale `ws-e/x4-under-daemon` |
| audit lane | E2: fixtures, validations, the goal compiler, Track R packages | the yard Track R package after item 7; recompile R01 if item 21 changes it; Track G GoalSpecs as drafts for the operator (G-AJ-02 failed to compile) |
| RA | firewalled: Track G prompts | stands by for the operator's review comments |
| RB | firewalled: prevalence prompts, defect-blind Track R review | stands by for the yard package; packages reach it extracted alone (never the E2 branch) |

**Budgets:** model calls are Claude Haiku 5.5 only (DEC-43), guarded at US$100 a month in code; the manager may raise
run caps within it (DEC-45). GitHub Actions is paid (about US$0.12 a full CI run), so work lands in merge trains.

**Rules that must not be broken:** never change pilot-pinned inputs (`config/models.lock.json`,
`benchmarks/heldout_v1.lock.json`, `prompts/*.md` v1, `config/runtime.lock.json`); never `sudo`; never change
repository settings or branch protection; never enable auto-merge; archive untracked run data before deleting a
worktree (`gh pr merge --delete-branch` deletes it); never archive a lane session without the operator's yes; keep
the firewalled sessions (RA, RB) away from defect, fixture and validation material.

## 1. Where it stands

`main` holds the plan (PR #18), the decisions, seven merge trains (PRs #32, #35, #39, #41, #43, #47 and #48) and the
single PRs merged since (#49 to #85: reviews, spikes, the humanoid, telemetry v2, TP1, the Jackal, the movers, the
mirror, the test-cluster reaper, the X11 cookie fixes, A02 and the T8 record, the humanoid build and step offset, the
DM4a gate and toe columns, the blocked(0) clearance). Done or verified on `main`:

| Item | State |
|---|---|
| S3-B02 L-gate v1 + DEC-9 prompt-hash check | VERIFIED offline; pipe-only exemption of `prompts/scene_planner.md` approved by the operator |
| S3-B04 DeepSeek probes DP1–DP6 | VERIFIED live (US$0.04) |
| S3-B06 worker daemon, integrity report, units, OD-8 command list | OD-8 applied and verified 16 Oct; the user units are INSTALLED (x11, campaign, integrity.timer, thermal and mirror.timer enabled for boot; thermal and the mirror timer started; the daemon is NOT started: it waits for the pilot's DONE file); acceptance is the 8 h soak, booked Mon 9 Nov |
| S3-B08 SceneSpec v2 / GoalSpec v2 contracts | VERIFIED offline (175 tests); C# parity holds (S3-B23) |
| S3-B09 DiffEngine, events, assumption ledger, blame map | VERIFIED offline |
| S3-B10 obligation gates | VERIFIED offline on simulated traces; real traces need S3-B27 |
| S3-B11 evidence mirror to `/data` | VERIFIED (restore test passed). Since 16 Oct the nightly run (03:30, user timer; first scheduled run Sat 17 Oct) also copies the SMALL SET of the pilot's and the DEC-9 re-run's evidence (ledger, run records, summaries, a hash list of every workspace file) to the mirror and to the system disk (a second device); the raw run workspaces stay one copy under RK13 (the operator's choice, 16 Oct). The copy is blind: bytes and hashes only |
| S3-B12 DM verifier, `test_profile` registry, telemetry v2 reader (offline part) | VERIFIED offline on simulated traces; acceptance on E2's fixtures waits for S3-B33; DM3 blocked(0) clearance (PR #85) and the soft DM4a gate with nine toe columns (PR #84, 41 columns) are merged; E2's Unity writer for the toe columns is merged (PR #87, merge train 21 Oct a): a humanoid with toe bones now fills them |
| S3-B13 seeded-defect injector, determinism hashes, control bands | VERIFIED offline (development fixtures); D11 and D12 held out as `validation-` fixtures only |
| S3-B18 EpisodeProtocol v2 and replay plumbing | VERIFIED offline; the dry run on burn-in ledgers waits for burn-in |
| S3-B17 L-gate v2, differential canary, rubric audit | VERIFIED on the draft prompts (21 Oct): L-gate v2 passes (`scenelab lgate --v2`); the dev canary passes (every lift at or below 0 points, `artifacts/canary-v2-dev1/`); the audit table is drafted for the operator (`rubric_defect_audit.md`); L4 is `lgate_v2.held_out_check`. Re-run both at every prompt-hash change; the frozen runs go into Prereg-1 |
| S3-B14 (MA roles, scheduler, provider wiring), S3-B15 turns and S3-B16 (KD7 caps, cell visibility filters) | VERIFIED offline; the first MA dev runs ran on real Unity on 21 Oct (`artifacts/stage3-dev-runs-r1/`, `scripts/stage3_dev_run.py`, `runs_v2/unity_exec.py`): run 2 repaired development defect D15; runs 3 to 9 exercised MA-static, MA Track G, S\* and S\*-struct and fixed what they found (planners and evolution see SceneSpec v2's schema, 32,768 output tokens for planners and S\* turns, typed root rejections, obligation measurements and hints) |
| S3-B15 core (S\* / S\*-struct harness, overflow-only masking, 256k cap) | VERIFIED offline and by dev runs on real Unity (21 Oct): the S\* prompt built from MA's frozen prompts; S\*-struct runs under MA's scheduler (`runs_v2/struct_roles.py`); S\* Track G roots through `validate_patch`'s root form; S\* and S\*-struct each repaired D15 in one execution |
| S3-B20 statistics core, run record and run metrics, `analyze_stage3()` | VERIFIED offline; `eval_v2/analyze.py` reads final run records (refused unless every one recomputes) and emits C1, C2, family 2 and Table 1's record-determined columns; `scripts/analyze_stage3.py` stays blind until the W13 freeze; `scripts/prereg1_package.py` lists what Prereg-1 freezes and what is pending. Recompute-equality on burn-in runs and the derived cells' columns pending |
| S3-B22 Study 2 orchestrators | VERIFIED offline and by one dry run per organisation (21 Oct, `artifacts/study2-dry-runs-r1/`); the 17 role prompts drafted (`prompts/v2/study2/`, the manager on E2's behalf, for E2's review and the leakage audit); the 80k construction-output cap binds under Claude Haiku 5.5 (§7) |
| S3-B37 Study 3 tooling | IN PROGRESS (22 Oct, the S3-B37 lane): the Study 3a arms with the Asset Scout and Surveyor on allowlisted read-only sources (never the Asset Store), the `TemplateExtractor`, the fragment leakage audit, the pools and EX-none / EX-rand / EX-ret retrieval, the 3b first-pass build loop, the draft 40 needs and `config/study3.lock.json` (`stage3/study3/README.md`); both pools are built (289 ProcTHOR-10K layouts and the Small House light rig after the operator approved the downloads on 22 Oct; 60 owned yard layouts); the 3a dev run (US$0.033) and the 3b dev runs on real Unity (both families, US$0.164) ran, and 7 of 7 smoke builds of the committed pools passed (`artifacts/study3-dry-runs-r1/`); the design judgments wait for Prereg-2 (§6 item 14) |
| S3-B19 IDR + stage 3 models lock | VERIFIED offline and by the locked-price call; since DEC-43 (21 Oct) every stage 3 role runs on Claude Haiku 5.5 (DEC-38's DeepSeek roles are retired; the locked-price call passed again on Haiku) |
| S3-B47 DEC-43: Claude Haiku 5.5 for every model call, the monthly spend guard | VERIFIED offline and by live calls on 21 Oct (price check, text and vision canary, a live plan with no fallback; `artifacts/stage3-claude-switch-r1/`): live pipeline lock `config/models.v2.lock.json`, stage 3 roles on Haiku, output caps 16384, the US$100-a-month guard on every live call. `config/models.lock.json` stays pinned for the pilot |
| S3-B48 Re-calibrate V on the Haiku vision critic | VERIFIED: frozen as `visual-gate-v2` (DEC-44, 21 Oct): the same rule on the Haiku critic; same decision as the DeepSeek critic on 12 of 12 calibration scenes; stage 3 real runs are V2-calibrated (agent-calibrated, same-family); stage 2 and the pilot keep V1 |
| S3-B23 C# SceneSpec v2 builder (`UnityProjectV2/`) | VERIFIED on real Unity (byte-identical round trip, EditMode 24/24) |
| S3-B26 humanoid placeholder, envelope and A03 qualification (`UnityProjectV2/.../Humanoid/`) | VERIFIED on real Unity for the placeholder rig: EditMode 27 of 27 on both fixtures, PlayMode 4 of 4, the 1.0 m door walked, replays identical, placeholder r_h 0.407 m. A03 (KayKit Rogue, CC0) is imported and qualified, and its radius with turns is measured: r_h 0.566 to 0.594 m (§6, item 4). A02 (Starter Assets) is imported (T8 passed 19 Oct), admitted by the operator and chosen as the template humanoid, r_h 0.4004 m (DEC-40, §6 item 4); T9 and the A02 numbers merged in PR #83 (T9 skating 14.13 percent on the steady-steps reading, DEC-42; step offset 0.20 m; the D7 premise is not met on A02, §7) |
| S3-B30 W0 half, spike S-PROBE | ANSWERED on real Unity: casters render under an empty filter (BC6 not triggered); a Jackal-sized shadow is measurable to 3.5 m (chase camera), 5 m (doorway camera), 12 m (yard camera); no shadow past the 50 m shadow distance |
| S3-B30 the capture and DM1 | BUILT and run on real Unity (21 Oct, `ws-b/probe-streams`, contract §15): the capture profile from the frozen GoalSpec, the measurement cameras, the nine canonical frames and probe streams A and B on exact steps of the first episode (110 samples in 8 s), DM1a and DM1b in the verifier (soft), the dev executor serves the frames to the roles (the vision critic was blind before). Open: the canonical EXR and label mask, D1/D2/D16 recall, the profile's review before G1c (the doorway camera half-blocked by a jamb, the chase rig outside the wall at the spawn, the Jackal's yellow quads) |
| S3-B03 E2 half, warm-Library snapshot check | MEASURED: 1.75 GB in 28,394 files. From the page cache the copy takes 4.5 to 6.2 s; with the source's pages dropped it takes 9.4 to 12.4 s over five copies, so the slowest is over the 10 s target (measured while the pilot loaded the same disk; repeat on the quiet soak night Mon 9 Nov and after the catalogue freeze). What to do if it stays over is S3-B32's call. TP1's ten warm pipe jobs with `-timestamps` are W0 |
| S3-B24 spikes S-URP and S-STEP | VERIFIED on real Unity: the URP shadow distance and cascade count apply at runtime without persisting (22 launches, template hash unchanged after each); the route is the in-memory clone, so BC5 is not triggered; `Time.captureDeltaTime = fixedDeltaTime` gives one physics step per frame (1600 of 1600) and no `Physics.Simulate` fallback is needed, but no job may set a time scale |
| S3-B01 entry audit (`entry_audit.md`) | SIGNED 21 Oct by the manager in the operator's name (DEC-45), with open exit items for G1b and G2a; the ops lane still refreshes it Mon 26 and Thu 29 Oct |
| S3-B03 TP1 timing probe (both halves) | VERIFIED 16 Oct: ten warm pipe jobs average 117.7 s of worker wall (plan reference about 116 s); phases explain at least 94.5% of every job's wall on the fine reading (the coarse 100% is by construction); the three launches are 98.6% of the wall, asset import 34%, domain reloads 23.5%, the tests 10.8%; TP2 and TP3 stay in S3-B32 |
| S3-B27 telemetry v2 and the 2 s pre-roll | VERIFIED on real Unity on both canonical fixtures (1,601 rows per robot, E1's 32 columns, E1's verifier reads both episodes with no problems); see §7 for the determinism notes |
| S3-B25 Jackal import and follower (T1 to T7) | IN PROGRESS (PR #68 merged 18 Oct): T1 to T3 passed (collision footprint 0.4156 x 0.4569 m, agent type `jackal_ab_v1`; NavMesh radius 0.455 m since DEC-46, 21 Oct), T4 passes with the new rotation law, the doorway follower arrives. Not VERIFIED: the articulation Jackal's telemetry differs between fresh launches of identical bytes (§7); the plan's first fallback, solver iterations 150 (PR #71), shrinks the spread but does not remove it. The operator amended T4's wording on 18 Oct (DEC-39, §6 item 6). Open: a replan that turns the Jackal in place on the 3 cm threshold flips it (3 of 3 seeds, §7) |
| S3-B29 movers, carving, robot parameters, physics materials, material variants | VERIFIED on real Unity (PRs #70, #71, #77): movers within 3e-6 m of their keyframes on both fixtures, E1's verifier reports no hard failures; the hinge-carving and Jackal-light review findings are fixed with tests |
| S3-B31 named Unity tests and profile registries | VERIFIED on real Unity (PR #80): seven named EditMode tests; `TestProfiles.cs` is generated from the Python registry and a dotnet test requires equality |
| S3-B33 apartment validation (the defect library on the apartment) | IN PROGRESS: at the 0.455 m radius (DEC-46) every registry-gate row is validated, each seeded root detected on 3 of 3 seeds with a clean control clean on 3 of 3, D4 included (`artifacts/apartment-validation-r2/`, 22 Oct; D4's control at fixture revision 9, D6's at revision 3). D7's premise is not met on A02 (§6 item 10). D3 and D14 are validated by LPI (`H.dyn_light_pose`). Next: the capture-based rows (D16, which needs a GoalSpec naming the cart in OB-SHADOW; CAL4, which needs the canonical EXR and masks; D1, D17) with S3-B30's capture, and the held-out classes at the end |
| S3-B34 yard | IN PROGRESS (22 Oct, branch `ws-a/yard`): the yard catalogue baked (48 assets, 4 m textured ground tiles) and a draft reference yard DVC-valid on 3 of 3 seeds (`artifacts/yard-reference-r1/`); next the yard's variants, seeded fixtures and validation table. The Jackal flips backward on a 5 cm curb at 1.0 m/s with its centre of mass 0.3 m high (S3-B25, T5's record) |
| S3-B28 apartment shell, catalogue bake, motifs | IN PROGRESS only because the door width and the layout are not frozen before G1a (6 Nov) and the catalogue and layout hashes freeze at G1c: the bake of 38 admitted models (within 2% of target), the builder, the motifs, the static gates and a draft reference apartment that passes E1's verifier at door 1.0 and 1.3 m are merged (PRs #74, #76); the door width is ONE parameter |
| S3-B05 review of the DEC-9 re-run | VERIFIED (agent review of the committed evidence, `dec9_rerun_review.md`): the memo is accepted; 117.0 worker-seconds per job as a first Linux sample |
| S3-B38 related-work check | DONE; the operator approved novelty sentences N-A and N-B |
| S3-B41 DEC-9 clean re-run | VERIFIED: B 6/6, A 0/6, US$0.21 |
| S3-B42 held-out pilot | DONE 21 Oct 17:53 (180 of 180 runs, US$39.33, 3 ERROR rows; report in S3-B43, `artifacts/pilot-v1/report/`). History: opt-in, `pilot-v1` tag and admission (180 runs) done; it exited on the handover's STOP file at 174 of 180 runs (29 of 30 blocks) at 03:25 on Wed 21 Oct, US$37.85, and was relaunched at 14:30 for its last block on DeepSeek (DEC-43, §3); before that, 171 of 180 runs at 01:18, US$36.79 spent, 3 ERROR rows (all `BUDGET_EXHAUSTED: Exploration round cap exhausted`, a recorded run outcome, not an infrastructure fault: rows 62, 118 and 159). It was stopped from Sat 17 Oct 06:46 to Sun 18 Oct 14:49 (the operator's STOP file and system update, with reboots on 17 Oct 13:07 and 18 Oct 14:41). Pace about 1.8 rows an hour when it has the worker (chunks of 3 runs take 35 to 145 minutes); the handover on 21 Oct asked for a graceful STOP (§3), so the last recorded count is the state to resume from. Model epochs (DEC-41, declared before any outcome was read): runs 1 to 66 probably ran on DeepSeek-V4.1-Flash and runs 67 on on V4.1-Flash-1017, which DeepSeek announced on 17 Oct for the alias `deepseek-flash` |
| S3-B43 pilot analysis | REPORTED 21 Oct (`artifacts/pilot-v1/report/`, reproducible with `--check`): accepted A 6, B 5, C 14, D 23, E 23, F 16 of 30 each; A and B accepted nothing in the second model epoch (0 of 19 each); descriptive, agent-calibrated, one task family |
| Agent-rater protocol and tooling (DEC-31) | DONE: `agent_raters.md`, `scripts/rater_package.py`, `eval/rater_stats.py`, `rater_instructions/`, `fm_mast_codebook.md`, `prereg1_checklist.md` |
| Asset admissions (DEC-35, DEC-37, DEC-40) | 18 assets admitted: A02 (Unity Starter Assets, Tier 2, bytes outside git) was imported by the operator on 19 Oct (T8 record filled in), admitted with a waiver of the 20,000-triangle cap (its armature has 47,884) and is the template humanoid |

## 2. Open pull requests and branches

Merges go through **merge trains**: a branch `merge-train/<date><letter>` from `main` that merges several
approved PRs (with merge commits), resolves the `docs/status.md` rows and the release manifest
(`git checkout --theirs artifacts/release-v1.json`, then `uv run --frozen python scripts/make_release_manifest.py`),
runs the checks, and lands as one PR. GitHub marks the included PRs merged. This replaced one-by-one merging
because `main` requires an up-to-date branch with green CI (DEC-12) and CI takes about 21 minutes. A lane's PR
whose content already landed through a train, with only later "merge main"/manifest commits, is closed with a
note.

| PR / branch | What | Next action |
|---|---|---|
| `ws-e/x4-under-daemon` | S3-B07 X4 kill-restart probe, on an 8-day-old base (pre campaign-v2) | lane C ports it onto the v2 daemon, then the branch is deleted (§0) |
| lane branches after the handoff train | lane A, B, C and the audit lane keep pushing to their branches | merge in the next train |
| tags `archive/ws-b/*` | the never-merged trial branches that evidence cites (Enhanced Determinism, the frozen-chassis release, the solver flag) | keep; never a PR |

Every other branch was merged and deleted on 21 Oct (§7, "Repository branches"). E2's notes and
job scripts are copied to `~/.local/state/scenelab/lane-notes/` (see §7, last bullets) and, for the S3-B33 line, to
`docs/stage3/lanes/e2-unity-w0/` in `main`. The manager's own notes are git-ignored (`.claude/manager-progress.md` in the main checkout); what a
successor needs from them is in this page.

## 3. What runs on the worker

The worker is the Linux laptop (RTX 3060, Unity 6000.3.25f1 on Vulkan, X11 display `:2`). One GPU, so every Unity
or GPU job runs under the **worker lock**: `flock ~/.local/state/scenelab/worker.lock <cmd>`, with
`START`/`END` (and `QUEUE` while waiting) lines in `~/.local/state/scenelab/worker-usage.log`
(`scenelab.ops.worker_lock` does this).

**The held-out pilot (S3-B42), finished 21 Oct; kept for history.** The detached checkout it ran from was removed
on 21 Oct (its run data is in `~/Dev/projects/SceneLab-runs/archive/2026-10-21/pilot-v1/`; recreate the checkout from the
tag `pilot-v1` if a re-run is ever needed). It ran as a systemd user unit `s3-co-pilot` running
`deploy/carryover/pilot-campaign.py` (the copy in this repository; the live copy is `~/Dev/projects/SceneLab-runs/bin/`)
from that checkout:

- chunks of 3 runs (`scenelab benchmark ... --max-runs 3`) under the lock, after yielding to any queued lane (a QUEUE
  line older than 6 hours without a START counts as abandoned: three stale lines of 15 Oct held the pilot idle for 35
  minutes on 18 Oct because another lane's back-to-back jobs left the lock free for under the 120 s stall limit);
- raw evidence and the ledger in `/data/scenelab-evidence/pilot-v1/raw/` (171 of 180 runs recorded at 01:18 on 21 Oct);
- control directory `~/Dev/projects/SceneLab-runs/pilot-control/`: `campaign.log`, `blocked-nights.txt`
  (Mon 9 Nov is blocked for the soak, and Wed 11 Nov as its fallback), and the files `STOP` (finish the running chunk and exit), `ATTENTION`
  (written by the script on a stop condition: US$60 spend, repeated infrastructure failures, a runtime-lock
  mismatch, a refused run, or `/data` below 50 GB) and `DONE`;
- until Sun 25 Oct it runs day and night; from Mon 26 Oct only on nights 19:00–07:00 (00 §4);
- `freeze_heldout.py --check` passes at every chunk; resume is automatic (the ledger resumes);
- the unit is transient: after a reboot (the operator's 9 Nov soak reboot) restart it with
  `deploy/carryover/pilot-relaunch.sh`'s `systemd-run` line once `scripts/verify_runtime.py` passes; the line sets
  `DISPLAY=:2` and `XAUTHORITY=$HOME/.Xauthority`, and the script sets the cookie itself too (§7, X11 cookie);
- **blindness:** until the schedule (or its fallback) completes, read only operational data (row count, spend,
  error rows), never outcomes. The analysis code (S3-B43) is already written.

**DEC-43 (Wed 21 Oct, 14:30): the pilot runs its last block on DeepSeek from a pilot-only key file.** The repository's
`.env` now holds only the Anthropic key, so the live driver (`~/Dev/projects/SceneLab-runs/bin/pilot-campaign.py`, copy in
`deploy/carryover/`) reads `ENV_FILE = ~/Dev/projects/SceneLab-runs/pilot-control/pilot.env` (mode 600, a copy of the old
`.env` with the DeepSeek key) instead. It was relaunched with the recipe below at 14:30 (174 rows, `freeze_heldout --check`
passed). The transient unit `s3-pilot-key-retire` waits for `DONE` and for `s3-co-pilot` to exit, then shreds `pilot.env`
and logs it in `pilot-control/key-retire.log`; after that the pilot cannot run again (it has no runs left). If the pilot
stops on `ATTENTION` instead, `pilot.env` stays until the operator decides. Its DeepSeek spend is outside the monthly
guard (pinned code); record it with `scripts/monthly_spend.py --external <usd> --note ...` after `DONE`.

**The pilot was stopped for the handover (Wed 21 Oct, 01:30 AEDT).** The operator handed the project over and asked for every
job to stop, so a `STOP` file was written in the control directory: the chunk running then (3 runs, started from row 171)
finishes, nothing starts after it, and the unit `s3-co-pilot` exits. Read the final count in `campaign.log` (expect 174 rows,
about US$37.5, 3 ERROR rows; the three ERROR rows so far are all `BUDGET_EXHAUSTED: Exploration round cap exhausted`, a
recorded run outcome). To resume (the ledger resumes by itself; it is about 6 runs, 3 to 4 worker-hours):

```bash
cd ~/Dev/projects/SceneLab-runs/pilot-control && rm STOP
cd ~/Dev/projects/SceneLab-runs/pilot-v1 && L=~/Dev/projects/SceneLab-runs/logs && B=~/Dev/projects/SceneLab-runs/bin && \
systemd-run --user --unit=s3-co-pilot --collect --same-dir --setenv=DISPLAY=:2 --setenv=XAUTHORITY=$HOME/.Xauthority \
  -p StandardOutput=append:$L/pilot-campaign.unit.log -p StandardError=append:$L/pilot-campaign.unit.log \
  /usr/bin/python3 $B/pilot-campaign.py
```

Do that only when `systemctl --user is-active s3-co-pilot` says `inactive` (no helper is waiting to restart it; the one-shot
`deploy/carryover/pilot-relaunch.sh` is not running) and, after a reboot, once `scripts/verify_runtime.py` passes. Until Sun 25 Oct the
campaign runs day and night, from Mon 26 Oct only on nights 19:00 to 07:00, and Mon 9 Nov is blocked. After `DONE`: restart the
idle daemon (§7), then run `scripts/pilot_report.py` (the first read of any outcome; the report splits the pilot by model epoch).
A QUEUE line left by a stopped lane job never holds the pilot for more than 120 seconds.

**Other state on the worker.** `scenelab-api` user service (restart after `main` moves), n8n, Redis and
SearXNG containers, PostgreSQL 16. The monthly spend guard's ledger is `~/.local/state/scenelab/api-spend.jsonl`
(DEC-43: every live model call reserves its worst case there first; `scripts/monthly_spend.py` prints the month). Raw evidence and admitted assets live on the second disk `/data`
(`scenelab-evidence/`, `scenelab-assets/admitted/`, `scenelab-mirror/`); the nightly mirror timer has been live
since 16 Oct 12:34 (units in `deploy/systemd/`, installed by `scripts/install_worker_units.py`). None of `/data` is
on GitHub (RK13 is partly open).

## 4. Working rules

- Branches `ws-a/` to `ws-h/<topic>`, carried items `ws7/` to `ws14/`; PRs to `main` with green CI, merge commits only.
- Never change a pinned input of the held-out pilot (`benchmarks/heldout_v1.lock.json` freezes the models lock,
  runtime lock, `policy_v1`, the hashed `prompts/*.md` and V). Stage 3 work uses new files: `schemas/v2/`,
  `contracts/v2/`, `config/models.stage3.lock.json`, `prompts/v2/`, `UnityProjectV2/`.
- Record each item in the stage 3 ledger; rebuild the release manifest after editing `docs/status.md`.
- Every result that depends on raters is labelled agent-rated (DEC-31); every V-based result agent-calibrated (DEC-25),
  and since DEC-44 a real run on the Haiku critic is judged by `visual-gate-v2` (agent-calibrated, same-family).
- All API spend together stays within US$100 per calendar month (DEC-43): every live call passes the monthly spend
  guard; the model credential is `ANTHROPIC_API_KEY` in `.env` (no DeepSeek key in the repository's `.env`).
- Agent raters work only from blinded packages built by `scripts/rater_package.py` (`agent_raters.md`).
- Questions for the operator are batched (the operator asked for one compound decision bar).
- Never kill processes by a broad pattern; run long jobs as named units; never type a password.
- A job that takes the worker lock run after run yields first to the lanes already queued, then queues itself:
  `uv run --frozen python scripts/worker_yield.py --lane <lane> --only-earlier` before each `flock`
  (`ops.worker_lock.yield_to_queued(only_earlier=True)`): it waits until every `QUEUE` line already in the log has its
  `START` (or is stale), then returns, and the job writes its own `QUEUE` line before blocking on `flock`, so lanes
  that come later yield to it. This is the default job pattern, and the campaign daemon takes its turn the same way
  before every chunk (S3-B06, PR #118). The plain mode (no `--only-earlier`, the pilot driver's
  `yield_to_queued_lanes` rule) waits until no other lane is queued at all; when two lanes alternate on the lock (each
  queueing while the other runs) it never returns, because a yielding job writes no `QUEUE` line of its own (22 Oct:
  the soak daemon and the yard lane held lane C's capture job for 8 minutes until it was stopped). A waiter that gives
  up writes `<time> CANCEL <lane> <purpose>`, which closes its `QUEUE` line (otherwise the line counts as stale only
  after the lock has sat free for two minutes). `flock` does not serve waiters in order, and `ops/worker_lock.py` polls
  every 5 s while a shell `flock` blocks, so a loop of blocking `flock` calls starves a polling lane: on 21 Oct the
  manager's validation loops kept a Study 2 dry run's candidate waiting from 23:17 for over an hour. Since 23 Oct a
  `QUEUE` line ends with its waiter's `pid=<pid>:<start time>` (`ops.worker_lock`; a job script writes its own with
  `python -m scenelab.ops.queue_token $$`), and a line whose process is gone is stale at once, so a job killed outright
  (SIGKILL, the OOM killer, a unit stopped hard) holds no other lane's yield; new job scripts use the pattern below,
  running ones keep theirs. A lane's job script (`~/.local/state/scenelab/lane-notes/e2-jobs/`, run as a named
  `systemd-run --user` unit):

  ```bash
  L=$HOME/.local/state/scenelab
  uv run --frozen python scripts/worker_yield.py --lane <lane> --only-earlier || true
  echo "$(date -Is) QUEUE <lane> <purpose> (waiting for the worker lock) $(uv run --frozen python -m scenelab.ops.queue_token $$)" >> "$L/worker-usage.log"
  flock "$L/worker.lock" bash -c '
    L=$HOME/.local/state/scenelab; rc=0
    echo "$(date -Is) START <lane> <purpose>" >> "$L/worker-usage.log"
    DISPLAY=:2 XAUTHORITY=$HOME/.Xauthority <command> || rc=1
    echo "$(date -Is) END <lane> <purpose> rc=$rc" >> "$L/worker-usage.log"
    exit $rc'
  ```

## 5. Next steps by gate

| When | Items |
|---|---|
| Now (handoff, Fri 23 Oct) | See §0: the operator's open decisions (the 23 Oct bundle), the task-set sign-offs (RA, RB), the lanes' next steps, the G1b soak on Mon 9 Nov, the G1c freeze on Fri 20 Nov (the runtime v2 lock is written then). The Wed 21 Oct handover row is history: the pilot finished and its report is S3-B43 |
| W0, Mon 26 – Fri 30 Oct (G0) | S3-B01 entry audit (`entry_audit.md`; row 1 cites the L-gate exemption, row 5 the Personal licence/RK16, row 14 DEC-30/31); S3-B03 TP1 timing probe (ops + E2); S3-B05 review of the DEC-9 memo |
| W1–W2 (G1a 6 Nov, G1b 13 Nov) | S3-B07 at the Wed 4 Nov rehearsal; S3-B25 Jackal (footprint from URDF 0.457 × 0.416 m, nav radius 0.455 m since DEC-46); S3-B27 telemetry v2 (E1's column names agreed); soak night Mon 9 Nov |
| W3–W6 (G1c to G3, 11 Dec) | S3-B12 to S3-B18 completed; S3-B28 to S3-B36 apartment and yard; S3-B39 Track G prompts and Track R review by agent RA/RB; S3-B40 rater session 1 by agent raters; burn-in; S3-B20 and Prereg-1 (`prereg1_checklist.md`) |
| Later | Campaign W7–W13, Prereg-2 (8 Jan), analysis W14–W15, paper and submission (26 Feb 2027); S3-B45 after G7 |
| Human-only | S3-B44 (human closure of stage 2's markers) and repeating the agent-rated sessions with people (DEC-31) |
| Blocked | S3-B46 macOS check (no Mac) |

## 6. Open operator actions (as of Wed 21 Oct; items 1 to 5 as of Fri 16 Oct)

1. Done 2026-10-16: OD-8 section 2 (sudo) was applied by the operator and verified read-only (checks 3.1 to 3.8 of
   [`od8_unattended_settings.md`](od8_unattended_settings.md); the held set equals the 25 intended packages). The
   logind drop-in has been in effect since the reboots of 17 and 18 Oct (entry audit row 13; checked again on 27 Oct);
   the 9 Nov soak and its reboot are cancelled (DEC-60).
2. **Closed 2026-10-23 (DEC-52): no email; the operator: "No need for email confirmation anymore as this project is not for revenue or profit purposes".** Deferred by the operator on 2026-10-16: the Clearpath mesh-licence email (`assets/emails/`). It is a confirmation,
   not a gate: A01 stays admitted on its BSD-3-Clause repository licence. Ask again at G1a (Fri 6 Nov); OD-10 is due
   Fri 13 Nov. Import Unity Starter Assets for T8 (DEC-37): done 19 Oct (item 7).
3. Done (merge train f): the stage 3 lock's `offline_judge` and `fm_annotator` roles use DeepSeek (DEC-38), the
   Haiku entry is unapproved, and the locked-price call on the DeepSeek key passed (US$0.000028).
4. Decided 2026-10-16: the humanoid's navigation radius is settled by measuring first. **Measured** (E2, template height 1.8 m):
   A03 (KayKit Rogue, CC0) r_h = 0.594, 0.566 and 0.579 m for `Walking_A`, `Walking_B` and `Walking_C` (doors of 1.29, 1.23
   and 1.26 m by the plan's rule `max(1.0, 2 r_h + 0.10)`, all above the 0.50 m trigger in 05 §4.2); turns add nothing.
   **Decided 2026-10-19 (DEC-40):** after the operator's own T8 import, E2 measured A02 on real Unity: straight, 45 and 90
   degree routes all give an envelope of 0.3504 m, r_h = **0.4004 m**, under the trigger, so the rule gives the 1.0 m
   floor and no layout or door rule changes (the draft reference apartment's door is already 1.0 m). A02 is the template
   humanoid; A03 stays the qualified CC0 fallback. The door width stays one parameter and the layout and catalogue
   hashes freeze on the plan's schedule (W4, G1c).
5. **Done 21 Oct (DEC-45):** the operator delegated the G0 audit and decision to the manager, which re-ran the checks
   and signed G0 with open exit items in the operator's name, accepting OD-5 (the Personal licence, RK16 open) and
   OD-19 (the agent-first staffing route) (`docs/stage3/entry_audit.md`). The Mon 26 and Thu 29 Oct refreshes still
   run; a failed condition reopens G0.
6. Decided 2026-10-18 (DEC-39): T4's acceptance wording (05, T4: "identical telemetry over 3 replays") is amended to identical
   within a launch for a kinematic robot and within a tolerance tau across fresh launches for the articulation
   Jackal, with tau measured at the template solver value (150, PR #71; five fresh launches, ten pairs: planar at most
   43 mm, yaw 3.4 degrees, pre-roll 0.04 mm, no gate outcome flip). The fallback chain if tau proves too wide at
   burn-in: solver 400 (three launches: 7.6 mm, 1.1 degrees), then the WheelCollider variant (T6), then the
   kinematic NavMeshAgent (FB2).
7. Done 2026-10-19 (DEC-40): you imported Unity Starter Assets (A02) in a scratch project outside the repository; the T8
   record ([`assets/t8_starter_assets_licence_record.md`](assets/t8_starter_assets_licence_record.md)) is filled in:
   licence Unity Companion License v1.4 (the listing names it, the package ships no licence file, the public text is
   identical to our reference copy), Humanoid Avatar, compiles once the package scripts are removed, 20 extracted files
   verified by hash (`assets/a02_extracted_hashes.json`). You admitted A02 and waived the triangle cap for its armature
   (47,884 against 20,000). Open point, unchanged: the Store terms' provider-licence uncertainty (05 §6.4(a), the optional
   OD-18 query). Agents never open the Asset Store; the manager session read the one listing page, read-only, at your request.

8. Decided 2026-10-19 and 20 (DEC-41, DEC-42): the pilot's model epochs are recorded and the daily digest checks DeepSeek's
   pages (a further change of the served model is a stop-and-decide event); DM4a uses the steady-steps reading (T9's literal
   10 percent is recorded as NOT met on A02: 14.13 percent); the humanoid step offset is 0.20 m.
9. **Decided 2026-10-21 (DEC-46): the Jackal's NavMesh radius is 0.455 m, and D4's clean control routes through the
   closing door's swing.** The radius is in `JackalBody.NavigationRadiusM`, the `jackal_ab_v1` agent type and the
   registry's `radius_jackal_m` (DM3 blocked(0)'s clearance 0.43 m); it keeps 0.10 m beyond the footprint's half-diagonal
   (0.309 m) at the 99th percentile of the measured tracking error. What Unity showed at 0.455 m (21 to 22 Oct): the
   reference apartment is DVC-valid on 3 of 3 seeds through its 1.0 m hall-living door, **but a 1.0 m doorway is not a
   reliable passage**: the bake leaves about two 0.025 m voxels of corridor, and in the same flat the 1.0 m
   living-kitchen doorway was cut while the hall-living one stayed open (where the jambs fall on the voxel grid decides);
   a doorway with a hinged leaf closes outright (the leaf carves about 0.07 m of the 0.09 m corridor, open or closed).
   D4's control needed revisions 7 to 9 for this: the store door, the store-kitchen and living-kitchen doorways 1.2 m
   wide, the hinge at the widened jamb, the goal inside the swing; revision 9 is clean on 3 of 3 seeds (arrival 18.8 s
   through the kitchen, OB-MOVE holds). **Your decision at G1a (Fri 6 Nov), with the door width (S3-B28): the reference
   apartment's doors are 1.0 m; for the Jackal at 0.455 m the manager recommends 1.2 m on every doorway a Jackal route
   uses** (1.1 m at the least; a humanoid route keeps the 1.0 m floor of r_h). Until then only the store-route fixture's
   doors are wider.
10. **Decided 2026-10-23 (DEC-51): D7 dropped, FB11 applies (R01 → RR5, R02 → RR6); RR6 detected 3 of 3 in r4.** Was: to confirm at G2b, drop defect D7 (FB11). On A02 the 180 degree hairpin gives the same lateral hand
    envelope as the straight walk (0.3504 m), so the premise "a turn sweeps 0.05 to 0.10 m beyond r_h" is not met; the plan's
    reserve rule (05 §9.6, FB11) moves R01 to RR5 and R02 to RR6. E2 recorded it in the S3-B33 table; nothing changes before G2b.
11. Stage 3 dates that need you: G0 signed 21 Oct under DEC-45 (item 5); Clearpath email ask again at G1a (item 2); the 8 h soak
    and your reboot Mon 9 Nov about 18:30 (the pilot is blocked that night); the optional OD-18 Unity-terms query (item 7);
    after the pilot's DONE: restart the idle daemon `scenelab-campaign` (§7) and run the pilot report
    (`scripts/pilot_report.py`, first read of any outcome).

12. **Decided 2026-10-21 (DEC-43):** your Anthropic key replaced the DeepSeek key, all API spend is capped at US$100 per
    calendar month, and you left models and efforts to the manager, which chose Claude Haiku 5.5 at effort high for every
    role. You chose to finish the pilot's last block on DeepSeek first. What it changes for you: V must be calibrated again
    on the new critic (S3-B48, a new freeze you approve, before burn-in); Prereg-1 must name the model change against
    stage 2 and the pilot; the daily digest now watches Anthropic's pricing and models pages, and a change to
    `claude-haiku-5-5` during the campaign is yours to decide.
13. **To decide at G1a (Fri 6 Nov) and G1c (Fri 20 Nov), found on Unity 21 to 22 Oct (the manager):**
    (a) **Door width (G1a, S3-B28). Decided 2026-10-23 (DEC-49): 1.2 m on every doorway a Jackal route uses.** `catalogue/apartment_v1/defs.json`'s rule, max(1.0 m, 2 r_h + 0.10 m), counts the
    humanoid only; for the Jackal at 0.455 m the same rule gives 1.01 m, and the voxel rounding makes a 1.0 m doorway
    unreliable (one of the apartment's two plain 1.0 m doorways was cut) and a doorway with a hinged leaf close. The
    manager recommends 1.2 m on every doorway a Jackal route uses (item 9). (b) **Decided 2026-10-23 (DEC-50): the step rule, the follower drives off a step before an in-place turn (`artifacts/threshold-flip-r1/`).** **The Jackal on the 3 cm threshold
    (S3-B25):** a replan that turns it in place on the threshold flips it (3 of 3 seeds, D6). Options: a follower rule (no
    turn in place while a wheel is on a step: a reference-controller change after T4, yours to approve), a lower threshold
    in the template, or a documented limitation. (c) **Rendered shadows indoors (G1c, the layout freeze).** With the sun
    at 30 degrees and 2.6 m walls, wall shadows about 4.5 m long cover almost the whole floor: DM1a measures nothing in the
    reference apartment, nor the cart with OB-SHADOW naming it (`artifacts/apartment-validation-r2/`, the D6 capture), as
    05 §11.1 expects outside a window's sun patch. D1 and D16 need a route through a sun patch in view of a capture camera
    (a layout choice at G1c) or move to the yard (as D2 is), where DM1a measures the humanoid on 92 of 101 samples.
    In the yard (`artifacts/yard-validation-r1/`, 22 Oct) every clean run reads 0.45 to 0.50 against the plan's 0.6 (the
    box proxy's over-coverage, fixed by the S3-B30 lane's per-part proxy in PR #109: the clean Jackal 0.536 at the lowest,
    A02 0.718). D2's runs did not apply D2 (the template ignored `/lighting/urp`, §7); PR #109 re-runs them.
    (d) **The required-view mask gate and the label set (G1c, the capture profile).** 05 names a required-view mask gate
    and label masks of at most 12 labels but no rule; the obvious one ("the robot is visible in each required view at
    t = 0") fails at once, because `doorway_fixed` stands at the start region's edge facing the goal, with the robot
    behind it. The manager proposes to define it with the capture profile's review (also: `doorway_fixed` is half-blocked
    by a jamb in the reference, the chase rig stands outside the hall wall at the spawn). Until then `H.required_views` is
    not measured and `H.exposure_window` (CAL4) cannot be. **Proposed 23 Oct (lane B, operator bundle item 5):** RV-1 and
    RV-2, calibrated offline; no template fix (every bound apartment Track R task reads 0.512 on `doorway_fixed` against
    RV-1's 0.25); CAL5 and a yard CAL4 run to add. The Jackal's slanted fenders are the real Clearpath fender geometry,
    not a defect (the visual fix was 0d29c713, in #113).
    **Decided 22 Oct (operator): the chase rig is option (a)**: placed from the GoalSpec only, high and steep enough to
    see over the shell walls (about 75 degrees of pitch), so 05 §12.1 ("camera poses never come from a candidate") holds.
    A wall-aware pull-in and a rigid rig with chase's t = 0 frame exempt were the alternatives. `room_fixed`'s rule bug
    (it looked straight down) and the Jackal's visual origins are fixed in PR #109 without a decision.

14. **To confirm before Prereg-2 (S3-B37, the S3-B37 lane, 22 Oct):** (a) **Done 22 Oct: you approved the downloads for the indoor exemplar pool** ("Approve (a) and (b) (Recommended)"; the test and train splits were not approved): ProcTHOR-10K's `val.jsonl.gz` (5,094,681 bytes, Apache-2.0, `allenai/procthor-10k` at commit 4391935) and the AWS RoboMaker Small House `worlds/small_house.world` with its `LICENSE` (29,365 and 931 bytes, MIT-0, at commit dd44be6). They are stored read-only under `/data/scenelab-assets/templates/`, with their record in `exemplars/study3b/apartment_v1.provenance.json`; only the extracted typed fragments are committed. (b) **The 40 Study 3a needs** (`stage3/study3/needs_3a.json`, DRAFT): your logged search of the Tier 1 sources certifies which are unsatisfiable (10 are marked as candidates). (c) **The design judgments** listed in `stage3/study3/README.md`, above all the fragment audit's rule. L-gate v2's literal scan would refuse almost every layout (a wall at 4.0 m equals a family constant), so geometry and catalogue defaults are listed and only opening widths and the light rig are scanned. Also `exemplar_pools` in `config/lgate_v2.json`, false until the freeze.

15. **To decide at G2b (Wed 2 Dec), found on Unity 22 Oct by the yard-completion lane (perturbed seeds):**
    (a) **The humanoid cannot cross the yard's 5 cm curbs cleanly.** A02 has no foot IK, so on the clean humanoid yard
    variant (1.2 m/s, the reference route, which OB-PROX makes cross both curbs) the animated foot passes through the curb
    top: DM4b foot penetration 0.065 m at curb_east and 0.024 m at curb_west against the 0.02 m limit, on 3 of 3 seeds.
    A02's idle right foot also stands 2.14 cm above the yard ground in the pre-roll (`H.foot_floor_contact`, limit 2 cm;
    the apartment's 1.95 cm passes by half a millimetre), and DM4a (soft) reads about 0.56 at 1.2 m/s against 0.19 to
    0.23 at the walk clip's 2.0 m/s. So the humanoid yard rows (the clean variant, D6/R13, RR3; RR7's control) are blocked:
    D6/R13 and RR3 are not built, and RR7's seeded root reads DM1a 0.0 against a control that is unclean only on the feet
    gates. Options: foot IK or a grounded-foot solver for A02 (S3-B26, a template change); a DM4b rule for step-up
    transitions (a plan change); the 2 cm static limit revisited at burn-in, or A02's idle foot offset corrected in the
    template; and DM4a's dependence on walking speed stated for the humanoid tasks. The yard lane's refinements: at
    curb_east the foot also sits 1.5 cm below the ground itself while the controller steps down, so IK must hold against
    both the curb top and the ground; a DM4b step rule must cover stepping down as well as up, and a curb-height tolerance
    would clear curb_west (0.024 m) but not curb_east (0.065 m); the 2.14 cm static reading is the same on every seed
    (the perturbation does not move it), so the 1.8 mm against the apartment looks like the ground surface, not the pose
    (lowering the yard fixture's base_offset would be tuning, not done). The manager recommends foot IK if it fits W4 to
    W5, otherwise the DM4b step rule. Evidence: `artifacts/yard-validation-r3/`.
    (b) **Reserve RR6 (wheel friction 0.1 on a 10 degree ramp) is not detected on the Jackal** (0 of 3; the control is
    clean): the Jackal climbs and holds on the slope although min(0.1, ground) = 0.1 < tan 10 degrees. Yard D10b (15
    degrees) is caught, by arrival. The traction finding is in S3-B25. RR6 is FB11's planned replacement for R02 if D7 is
    dropped (item 10), so the reserve chain needs your decision with item 10: another reserve, or D10b's 15 degree
    mechanism in RR6's place. RR6 was not tuned to fire. **Cause found 23 Oct (lane B, `artifacts/jackal-traction-r1/`):**
    PhysX reads 0.100 static and dynamic friction at every wheel contact (the combine is right), but the project's patch
    friction gives a wheel's four-point contact (a 30-sided cylinder on a facet) about 2.1 to 2.9 times μ: held wheels
    hold to 12 degrees and slide at 14; driving, the Jackal climbs at full speed to 12 degrees and slides back at 16. With
    Unity's improved patch friction on, held wheels slide at 0.10 to 0.11, RR6 stalls and slides back as planned, and the
    μ 1.0 controls are unchanged. Options: turn improved patch friction on before the G1c template freeze (every Jackal
    result is then re-run: T4, T5, the friction and follower tests, the rotation law, DEC-39's τ, every Jackal validation
    row and the dynamic props), or keep it off and write the measured 2.1 to 2.9 times law into contract §9 and 05 §9 (D10b's
    margin is then thin; RR6 at 0.05 on 10 degrees would be a value chosen after a result, your call). The manager
    recommends improved patch friction: the plan's friction defects assume μ is μ. **Decided 23 Oct (DEC-47): option 1, improved patch
    friction on.** Done 23 Oct (lane B, `artifacts/jackal-traction-r2/`): the setting is on and guarded by an EditMode test
    and a CI check; the whole standing suite passes (EditMode 60/60, PlayMode 22/22; one friction test's slide-back
    assertion was amended to its purpose, recorded in contract §9); on 13 early-read rows RR6 is now detected on 3 of 3
    seeds and no clean control changed or tipped; low-rate in-place turns that stuck under patch friction now turn; the
    D6 revision-2 threshold flip persists under both settings (S3-B25 stays open). The full re-validation on the new
    template (apartment r4, yard r4) follows the merge. Also found: no gate sees wheel slip (DM6
    is deferred; a spinning, stalled Jackal jitters above `H.dyn_stuck`'s 0.05 m/s, so only arrival catches it). (c) For the record, the rest of the yard is in
    `artifacts/yard-validation-r3/`: D16 built (DM1a 0.0 seeded against 0.905 to 0.957, not evaluated until promotion),
    RR1 validated at its revision 2 (a sliding gate; the control clean on 3 of 3, the seeded root caught on 3 of 3), RR2
    generated and held out (D11's class).

16. **To decide at G1c (Fri 20 Nov, the telemetry freeze): un-defer DM6 (wheel slip)?** A Jackal spinning its wheels on a
    slope while going nowhere jitters above DM3 stuck's 0.05 m/s (05 §11 defines stuck by instantaneous speed), so such
    failures are detected by arrival, not stuck; a progress-based stuck rule at the plan's own bound would fail 6 clean
    controls on ordinary corner turns (`artifacts/dm3-stuck-offline-r1/`; the manager kept DM3 as written). The plan's own
    mechanism is DM6, deferred (BC1), whose row says "spinning counts toward stuck"; it needs per-wheel ω (or rim speed) in
    telemetry v2 before the G1c freeze and a κ rule. Validity is unchanged either way for runs that never arrive (arrival
    is hard); DM6 would name the failure and serve D10b's and RR6's "DM3 stuck (DM6 soft)" rows as the plan wrote them.

## 7. Known issues

- **Repository branches (cleaned 21 Oct).** GitHub keeps `main`, the branches of open pull requests and
  `ws-e/x4-under-daemon` (S3-B07's unmerged probe for the 4 Nov rehearsal). Every merged branch was deleted (its commits
  are in `main`); the never-merged trial branches that evidence cites are tags: `archive/ws-b/determinism-trial`,
  `archive/ws-b/determinism-trial-jm`, `archive/ws-b/determinism-trial-jm5`, `archive/ws-b/jackal-freeze` and
  `archive/ws-b/jackal-solver`. Branch names in the lane notes (`docs/stage3/lanes/`) are history. Delete a branch when
  its pull request merges, and keep run worktrees outside the repository (`~/Dev/projects/SceneLab-runs/`) only while a
  job or unmerged evidence needs them.

- **Claude Haiku 5.5 for every model call since DEC-43 (21 Oct).** The live pipeline lock is `config/models.v2.lock.json`
  (`load_models_lock()` reads it); `config/models.lock.json` stays byte for byte for the pilot (tests pin it, and the
  held-out lock names it explicitly). Thinking counts toward each role's output cap: the live plan used up to 7,455 of
  8,192 tokens, so every cap is now 16384, except planners and S\*/S\*-struct turns at 32,768 (dev run r7's planners
  were cut off at 16384; amendment to DEC-43); watch `stop_reason: max_tokens` and schema repairs at burn-in. A prompt over
  100,000 tokens pays Haiku's long-context rates for every token (only S\* and S\*-struct reach it, with their 256k cap).
  The S\* turns use automatic prompt caching. V is `visual-gate-v2` for this critic (DEC-44: the same rule, calibrated on
  the Haiku critic; same-family agreement with the Claude agent raters). The monthly spend guard refuses a call that could take the month over US$100; a
  refusal stops a stage 3 run (`ProviderAborted`) and fails a pipeline call with `BUDGET_EXHAUSTED` (`monthly_usd`).

- `tests/orchestration/test_run_ownership.py::test_the_run_lease_is_renewed_while_a_job_outlasts_it` failed once
  in CI under load, one run in 40. Cause found and fixed in train g: `check()` also renews the lease, so the
  periodic renewal could land only 0.1 s past the `taken` the test read, and recovery at `taken + 500 ms` then found
  the lease lapsed. The test now waits for an expiry a full second past `taken`. Watch it for a few CI runs; S3-B07
  still owns the X4 lease regression.
- **Determinism (S3-B27).** Robot telemetry, navtrace and lights are identical in every run of a kinematic robot, and
  identical project bytes reproduce byte for byte across fresh launches. The first object sample (t = -2.0, in the
  pre-roll) of a settling dynamic prop takes one of two last-digit states (the chair 1.4e-6 m and 4.6e-5 degrees, the
  yard's crates 1e-6 degrees); the Enhanced Determinism setting is not the lever; no gate reads that sample. E1's
  `compare_replays` hashes robot telemetry rows only, so it is unaffected; if S3-B33 also hashes `objects.jsonl`, it
  must exclude t < 0 or use the bound E2's replay test uses (1e-4 m, 0.01 degrees). The articulation Jackal differs
  (`artifacts/jackal-reproducibility-r1/`, 19 launches): the pose after the engine's first physics step takes one of a
  finite set of values (11 distinct values of robot x over 19 launches), launches in the same state are identical in
  all 1,601 rows and 32 columns, and everything after that step is deterministic, so the cause is the random first
  step after the articulation is created or released. Enhanced Determinism, `-job-worker-count 1`, address-space
  randomization off, a frozen chassis through the pre-roll and a teleport release at the spawn pose do not fix it.
  More solver iterations narrow it (`artifacts/jackal-solver-r1/`, `-r2/`: 20 iterations up to 67 mm and 5.7 degrees,
  150 up to 43 mm and 3.4 degrees at the final head with a pre-roll of 0.04 mm instead of 21 mm, 60 breaks T4, 4
  wrecks the episode) at 0.2 s of wall per episode; the follower amplifies the remaining start difference. In E1's
  verifier all 22 gates keep their outcome in every launch. Campaign determinism for the Jackal rests on fresh
  launches with a tolerance above the observed deviation (05, template-owned determinism); the replay assertion is
  bit-identical for kinematic robots and outcome-only for physics-driven ones, and S3-B25 stays IN PROGRESS until
  the operator amends T4 (§6, item 6). If burn-in measures a tau too wide for the control band, the next levers are
  solver 400, T6 and FB2; that would otherwise block G1b.
- **Replay perturbations: applied since PR #108, and every registry-gate row re-validated with them (22 Oct).** Until
  22 Oct Unity ignored `EpisodeInputsV2`, so the apartment r1/r2 and yard r1 "3 of 3 seeds" were nominal launches.
  `artifacts/apartment-validation-r3/` and `artifacts/yard-validation-r2/` re-ran all 33 rows with 05 §13's DVC
  perturbations (`run --episode-inputs v2`; every receipt records the applied inputs): every row keeps its verdict, no
  clean run's hard failures changed, and yard D2 is now separated by DM1a (seeded 0.0, control 0.90). The validation
  script's default is still nominal; making v2 the default for replay seeds is the manager's switch at G1c. Margins that
  thinned under perturbation (verdicts unchanged): apartment D10b (stuck on two seeds, arrival on the third) and CAL3
  (next item).
- **Two gate values fixed on 22 Oct (lane A; contract §13; `artifacts/gate-value-recheck-r1/`).** (1)
  `H.static_penetration` read the pre-roll's deepest value after physics had started ejecting a seeded overlap (CAL3 read
  17.6 / 132 / 81 mm on the perturbed seeds); its value is now max(the built scene's box overlap at the effective spawn,
  the pre-roll's measured maximum), verdict ≤ 0.01 m unchanged. (2) LPI's value was translation only (0 for the sun, so
  D3/D14 bands were [0, 0] and an unrepaired root sat inside them); it is now the worst normalised excess
  max(moved/0.01 m, turned/0.5°), threshold 1.0, verdict rule unchanged. An offline re-check of 287 recorded episodes
  found no verdict flip and no clean run's value change (the deepest built overlap on any clean run is 0.0 m). The
  committed validation tables keep LPI in metres (judged by the earlier verifier). G1c freeze list: a Unity-side
  ContactProbe read before the first physics step, with the episode inputs applied, to replace the box approximation.
  Contract §8 still says robots are frozen in the pre-roll, but CAL3's Jackal is ejected before row −100 (wording for
  E2).
- **Replays are built and perturbed (23 Oct, lane A; `artifacts/stage3-replays-r1/`).** Until 22 Oct nothing in stage 3
  executed a replay (only the offline computation existed). `UnityV2Executor.replay` now runs one build and a fresh PlayMode
  launch per replay seed with `--episode-inputs v2` (the in-loop seed 0 stays nominal); the run record keeps the requested
  inputs, Unity's applied receipts and the template hash the replays were built with, and `recompute` checks them exactly;
  `--replays` / `--replay-seeds` on the stage 3 and Study 2 dev runners. The first real run: six replays (11, 22, 33, 44,
  55, 66 with seed 66 swapped) all applied their perturbations (spawn error 0.0) and passed every hard gate; 7 min 39 s of
  worker time for the six. Open: `analyze_stage3` needs the design size's list of Track G cells that carry DVC-heldout;
  `UnityV2Executor` takes the worker lock per execution without yielding between executions (the dev runs' wall cap counts
  lock waits).
- **The yard catalogue's bake drops hinge offsets (found 22 Oct by the yard-completion lane).**
  `scripts/stage3_catalogue_bake.py`'s `model_asset` writes `hinge_offset_x_m: null` for every model, so the baked
  `gate_leaf` (defs.json: -1.5 m) cannot be a hinge mover (SceneBuilderV2 refuses it). No yard spec so far used a hinge;
  RR1 uses a sliding gate instead (same mechanism: a gate closing on the route at t = 10 s without carving). Fix the
  script and re-bake together at the catalogue's next rebake before the G2b freeze (every yard spec embeds the
  catalogue hash, so the yard rows are then re-run).
- **The template never applied the spec's `/lighting/urp` (found 22 Oct by the S3-B30 lane).** No runtime code set the
  pipeline's shadow distance or cascade count, so every run so far rendered shadows at `PC_RPAsset`'s 50 m whatever the
  spec said (the references set 25 m, the yard 40 m). The yard's D2 (8 m) therefore rendered the same scene as its
  control: the 0.433 against 0.453 in `artifacts/yard-validation-r1/` is the Jackal's launch-to-launch spread, not a D2
  effect. Telemetry and every gate other than DM1 are unaffected; every DM1a and DM1b value before the fix was measured
  at 50 m. The S3-B30 lane applies the block per run (PR #109) and re-runs D2 and its control. With the perturbation gap
  above, this is the second spec input Unity ignored; a field-by-field check that Unity applies every SceneSpec, GoalSpec
  and EpisodeInputsV2 field is proposed.
- **Ranker inputs fixed (PR #110, 22 Oct); two consequences.** (1) `prompts/v2/ranker.md` and `single_agent.md` changed
  hash; the canary was re-run on them (`artifacts/canary-v2-dev3/`, pass, largest lift +1.9 points). Between dev runs 2
  and 3 unchanged prompts moved by up to 9 points: a lift's standard error is about 9.5 points against L2's 10-point
  threshold, so before Prereg-1 freezes L2 the operator may want more pairs, repeated runs or a spread-based threshold.
  Dev run 4 (23 Oct, `artifacts/canary-v2-dev4/`, after the resolved-findings wording) passes with every lift at or below
  0, but an unchanged prompt (planner_coverage) moved by +11.1 points between runs 3 and 4: run-to-run noise alone now
  exceeds L2's 10-point threshold, which strengthens the case for repeated runs or a spread-based threshold. (2) Violation-time frames (fixed 22 Oct, lane C, `artifacts/violation-frames-r1/`): the dense
  streams were shadow-probe passes only, so no viewable frame existed between the canonical times; stream A now also
  renders a beauty frame per sample (`beauty_a`, 640 x 360, the canonical fixed EV), `RunEvidence.frames` brackets a
  violation time with the beauty samples before and after it (within 0.5 s), the cell filters fail closed, and MA's
  vision critic gets at most 4 violation-time frames beside its 9 canonical ones. Capture rule_sha256 d8de49ab... ->
  377d8262... (lint_suite_v1's drift check warns, expected). Cost: about +4 s of capture wall per launch (3.4 to 4.7 s;
  first reported as 6 to 7 s, which compared a job's first launch with later ones, corrected 23 Oct in
  `artifacts/capture-cost-r1/`), +12 to 26 MB per job. Skipping the linear-texture upload for beauty-only shots saves
  about 0.3 s per job with byte-identical PNGs (lane C, 23 Oct). FB4's first step halves the cost if T14 binds. A job's
  first PlayMode launch captures about 3 s slower than its later launches, with or without the beauty stream, and a
  campaign job is a single launch: a lever for the warm snapshot (S3-B32), not measured further.
- **23 Oct afternoon: r4 done, smoke 3 done, the goal compiler, editor hangs.**
  - **r4** (audit lane, `claude/revalidation-r4`; `artifacts/apartment-validation-r4/`, `artifacts/yard-validation-r4/`, on
    DEC-47's template): no regression. Every apartment row keeps its r3 verdict (D10b's margin wider: the friction-0.1
    Jackal never arrives), every yard row too except **RR6, now detected 3 of 3** (`H.dyn_arrival`; control at 23.1 s).
    0 clean runs changed their hard failures; Unity applied the given inputs on all 126 episodes. The batch's `rc=1` was
    the four rows that fail a t = 0 EditMode gate by design (CAL1–3, D15) plus two editor hangs, repeated and passed.
    The humanoid curb rows are unchanged (bundle item 7).
  - **Editor hangs:** five in stage 3 (0 in stage 2's 3,220 launches), all since 22 Oct noon, now one in a build launch.
    No causal change found in `UnityProjectV2`. Since train (d) a hang before the project-load marker is infrastructure
    and re-run, with a load watchdog (EditMode 215 s, PlayMode 90 s); the integrity report counts hangs per attempt.
  - **Smoke 3** (lane C, main 7eefb32): S\*, S\*-struct and the prevalence arm completed, US$0.134, recompute clean, 0
    hangs. S\* did not stamp `calls_before` (fixed on `lane-c/campaign-v2`); the prevalence arm's single root failed the
    pre-check, so the arm now re-proposes up to twice on plan-time rejections (checklist §4).
  - **The v2 goal compiler** (03 §6.1, audit lane) now exists, with a Track R entity-index allow-list and a deterministic
    Track R binding of light poses and start and goal regions (checklist §4). RB's defect-blind review of the apartment
    Track R GoalSpecs (v2) accepts all 11, T-A04 pending item 19. Compiling Track G lost 83% of relations (the contract
    needs a bound the prompts never state); lane A's relation convention table (`ws-g/relation-conventions`) recovers
    88% and goes to the operator with the close-pass distance as item 19.
  - **Operator decisions in the question bar (23 Oct):** DEC-49 (1.2 m Jackal doorways) and DEC-50 (the step rule), being
    implemented by lane B with a confirmation run; DEC-51 (D7 dropped, FB11: R01 → RR5, R02 → RR6); DEC-52 (no licence
    email). RR5 needed the schema's blanket 2.0 m/s speed cap replaced by per-prefab caps (the humanoid's becomes A02's
    controller maximum), which widens the humanoid's action space in every cell (item 16).
- **The Jackal's payload centre of mass was applied to the chassis, not the loaded robot (found 22 Oct by the
  spec-apply audit).** `JackalDrive.ApplyPayload` put the chassis's centre of mass at `com_height_m`; the four wheels are
  separate bodies, so the loaded robot's sat lower: 0.281 m for 0.30, 0.145 m for 0.15, 0.553 m for 0.60 (D10a; static tip
  angle 13.3 instead of 12.3 degrees). Contract §9 and 05 §9.2 define it as the loaded robot's. Manager decision: fix the
  template (the audit's Unity PR), so every Jackal run before the fix (T4, T5, the apartment r1 and r2, the yard r1) is
  older-template evidence; D10a, its controls, the yard reference and the apartment's `var-ramp20` are re-run after it.
- **`lint_suite_v1` (S3-B36, frozen 22 Oct) reads more than its two hashed files.** The lock pins `eval_v2/lint.py` and
  `eval_v2/lsim.py`; L-sim also reads the capture rule (`contracts/v2/capture.py`: the shadow-reference camera for
  `LG.shadow_beyond_distance`), the pre-check and the registry's tolerances. The capture rule is being corrected (S3-B30:
  the empty `room_fixed` and `chase` views at t = 0), so the suite's verdicts on the same scene can change without its
  hash changing. Not tuning (no rule changes), but O7's report must name the capture `rule_sha256` it ran against; the
  S3-B36 lane adds a dependency record to the lock and a drift check to `scripts/o7_lint.py hash`.
- **The apartment humanoid's replay failure is a hashing artefact, not humanoid nondeterminism (22 Oct, spec-apply audit).**
  PlayMode `Episode_ReplaysAreIdentical` failed on the apartment's humanoid variant (seed 33, 4 of 4, on main too), but
  every hum_0 column, navtrace and lights are bit-identical across replays: only `prop_max_pen_m`, the scene-wide deepest
  prop penetration written into every robot's telemetry, differs (7 pre-roll rows, at most 2e-6 m), from a dynamic prop's
  known two-state settling (coat_rack_01, 5 µm). The yard has no dynamic props, so its A02 passes; the same column explains
  `artifacts/apartment-validation-r2/determinism.md`'s "var-humanoid / apt-d9-seeded: NO". Manager decision (option a): the
  robot determinism hash leaves that column out and the replay comparisons check it separately within the prop-settling
  bound (1e-4 m); no template behaviour changes. Latent risk for the G1c freeze: no script execution order is pinned
  between HumanoidDriver, MoverPlayback and the step counter.
- **(History since DEC-43; it still applies to the pilot's records.) The provider moved `deepseek-flash` to DeepSeek-V4.1-Flash-1017 (announced 17 Oct; DEC-41).** DeepSeek's page
  api-docs.deepseek.com/news/news1017 says the name `deepseek-flash` is now served by it, calling method unchanged, no
  id for the previous version; the pricing page is unchanged against our lock (peak US$0.30 / 1.20 / 0.006 per M tokens,
  1M context, 384K output; re-read 19 Oct). The API echoes the alias (`served_model` was `deepseek-flash` on 15 Oct) and
  `GET /models` still shows the display name "DeepSeek-V4.1-Flash", so our records cannot prove which version answered a
  call: the version is known by date only. The pilot's 31-hour pause (17 Oct 06:46 to 18 Oct 14:49 AEDT) falls between
  run 66 (eleven whole blocks) and run 67, and the release most likely landed inside it, so the pilot probably splits
  cleanly: blocks 0 to 10 on V4.1-Flash, blocks 11 on on V4.1-Flash-1017 (probable, not provable). That split was declared
  before any outcome was read and is built into `eval/pilot_report.py` (tables overall and by epoch, report schema 1.1;
  a paired difference lives inside one block, so it lies inside one epoch). The DEC-9 re-run (15 Oct) was entirely the old
  version. For stage 3: the lock carries the version note; Prereg-1 must name the provider-side change and the alias
  policy as a limitation; any further change of the served model during the campaign is a stop-and-decide event for the
  operator; the daily digest checks DeepSeek's pricing and news pages (read-only) for a new model version.
- **DM3 blocked(0) now measures the NavMesh clearance (20 Oct).** `H.dyn_blocked_at_start` had no clearance (D5, a chair
  missing from the NavMesh bake, went undetected); it now takes the distance from the t = 0 path to each object's footprint
  (rounded corners) against agent radius less the 0.025 m voxel (Jackal 0.335 m; humanoid 0.425 m with the placeholder
  radius until G1b), skipping objects the agent passes under or over. On E2's recorded validation traces D5 is blocked on
  3 of 3 seeds (0.292 m) and every control is clear (smallest 0.373 m).
- **DM4a, the telemetry's toe columns and the T9 result (20 Oct; DEC-42).** Telemetry v2 gained nine columns before its G1c
  freeze (`toe_l_x/y/z`, `toe_r_x/y/z`, `toe_floor_l_y`, `toe_floor_r_y`, `anim_speed`; 41 in all, empty until E2's Unity
  writer; the C# column list mirrors them) and the registry gained the soft humanoid gate `H.dyn_foot_skating` (DM4a; toe bone,
  rest = the foot's lowest height above the floor under the toe over the steady steps, 0.05 m, 0.5 m/s, steady = 90 percent of
  the drive speed; threshold 0.10, tolerance above the clean controls set at burn-in). On A02's straight walk that definition
  gives 14.13 percent (the whole-walk minimum gives 8.48 percent): T9's literal 10 percent is not met, recorded, no fallback now.
  The humanoid step offset is 0.20 m since a 0.30 m step-up probe touched the 2.10 m lintels (probe top 2.04 m on the floor,
  2.07 m on the 3 cm threshold).
- **The Jackal at the apartment's doorways, and defects D4 and D6 (E2 20 to 21 Oct, the manager 21 to 22 Oct;
  `artifacts/apartment-validation-r1/` at 0.36 m, `artifacts/apartment-validation-r2/` at 0.455 m).** D4 and D6 are
  validated at the 0.455 m radius (DEC-46). Three Jackal facts shaped their fixtures and stay open for the operator:
  (1) the planner does not see dynamic props: a dynamic prop with the nav role `obstacle_static` gets a non-carving
  NavMeshObstacle and is not baked (the store boxes, `chair_01`), so such a prop on a route needs the carving role or a
  static body; (2) a 1.0 m doorway keeps about two 0.025 m voxels of corridor at 0.455 m and may be cut, one with a
  hinged leaf closes (the door width is the G1a decision, §6 item 9); (3) **the 3 cm living-room threshold**: it lifts
  the rear wheels (5 of 5 revision-5 controls at 0.36 m, one tip-over in five), and a replan that turns the Jackal in
  place on it flips it (3 of 3 seeds in D6's revisions 1 and 2 at 0.455 m). The fixtures avoid the coincidence (D6
  revision 3 parks the cart earlier, so the replan happens in the hall); the threshold and the Jackal are unchanged
  (the manager's rule: do not hide a Jackal weakness by changing the fixture). Options for the operator: a follower rule
  (no turn in place while a wheel is on a step), a lower threshold in the template, or leave it as a documented
  limitation of the reference controller.
- **Defect D7 premise (FB11) on A02 (20 Oct).** E2's hairpin diagnostic (out 6 m, 180 degree turn, back 6 m, 76 turning
  samples) gives a lateral hand and forearm envelope of 0.3504 m, the same as the straight walk: a table placed at r_h + 0.05 m
  stays 0.10 m outside the hand's reach and the NavMesh erodes any baked table by r_h. D7 is recorded "premise not met" in
  E2's table; §6 item 10.
- **Dangling queue line and stopped units (21 Oct, handover).** The worker log ends with `QUEUE s3-e2zO` (E2's revision-6
  job, stopped by exact name while it waited, before any START); it is stale by design (the pilot ignores an unstarted QUEUE
  after 120 s with the lock free). Never edit the log by hand.
- **X11 cookie of display `:2` (18 Oct).** After a reboot the user manager's environment can carry the GNOME
  session's Xwayland cookie (`XAUTHORITY=/run/user/1000/.mutter-Xwaylandauth.*`), which `:2` refuses, so a Unity
  launch from a unit that sets only `DISPLAY=:2` fails at once ("Invalid MIT-MAGIC-COOKIE-1 key"), one run after
  another. Every unit or command that can start Unity must set `XAUTHORITY=$HOME/.Xauthority` (the `:2` server writes
  its cookie there): the repository's units, the daemon (for `:2` whatever it inherited), the relaunch script, the
  pilot script and the runbook command lines do; a unit test fails for any unit that sets `DISPLAY` without it. The
  daemon also opens the display (`xdpyinfo`, with the chunk's own environment) before every chunk and starts nothing
  while it will not open (`display_unavailable` and `display_available` in its journal). The integrity report prints
  the kernel, the GPU driver and the cookie comparison; its X11 criterion fails for a server that restarted inside the
  report window (the :2 server restarted 18 Oct 14:41, so the 19 Oct 07:30 report fails on that, not on the cookie).
- **A new daemon version or unit file takes effect only after `uv run --frozen python scripts/install_worker_units.py
  --force`, `systemctl --user daemon-reload` and `systemctl --user restart scenelab-campaign`** while no chunk runs.
  The idle daemon (MainPID started at the 18 Oct 14:41 boot) still runs the code and environment it started with;
  restart it after the pilot's `DONE` file or before the first campaign is registered.
- **`/tmp` is a 7.5 GB tmpfs with a per-user quota shared by every session on the machine.** `tests/fixtures_infra.py`
  creates temporary Postgres clusters there and leaks them when a run is killed or a session stops at its usage limit;
  two concurrent full suites hit "Disk quota exceeded" and gave 31 failures and 70 errors that were not code failures.
  Run one full suite at a time; the ops lane has the task of stopping orphan clusters and hardening the fixture.
- The FM/MAST codebook was corrected against MAST v3 (train e); its MAST definitions are no longer drafts, but the
  codebook is frozen only in Prereg-1.
- `chatgpt-codex-connector` posts "usage limit" comments on every PR; they carry no findings.
- **Study 2's construction caps against Claude Haiku 5.5's thinking (21 Oct).** Construction roles now keep the
  planner's settings (effort high, 32,768 output tokens per call; the SC dry run's root drafts at 16,384 stopped on
  `max_tokens` with no text). The plan's per-run construction cap of 80k output tokens (03 §4.5, fixed in Prereg-2)
  was set for DeepSeek; the dry runs (`artifacts/study2-dry-runs-r1/`) showed it binding after the two roots in every
  organisation. **Raised 21 Oct under DEC-45** to 2M input and 320k output tokens per run (four times both, the same
  in every organisation); the dry runs r3 check that repair rounds now run. Fixed with the rest in Prereg-2.
- **Planner-designed apartment scenes fail OB-MOVE** (dev runs 7b and 9, 21 Oct, MA and S\*-struct): the planners put
  the cart on a path that never meets the robot's corridor, so the GoalSpec's mover obligation fails while every other
  gate passes, and debug children could not repair it. Two fixes followed: gate results carry OB-MOVE's distance, its
  limit and a hint to the mover's motion, and the shared preamble says what each obligation requires (no constants)
  and that ids share one namespace. With them, S\*-struct's and MA's roots passed every hard gate at round 0 (runs 13 to 15). Read this with S3-B33's open OB-MOVE question (D4's control) before G1a/G1b.
- **Open findings of the pre-merge review of E1's chain** (everything else the review found is fixed in train g and
  pinned by tests). Provider, record and caps: the dollar cap compares spend so far, not the next call's worst case
  (`caps.py`), so one call can overshoot (stage 2 reserved before sending); the MA call path prices cache reads at the
  miss rate (the adapter folds them into `input_tokens`: conservative, up to 50 times on cached tokens) while the S\*
  path prices them at the cache rate; (closed 21 Oct: every call record carries `request_sha256`, the canonical
  request's hash, beside the prompt hash, and dev runs keep each reply with its request in `io.jsonl`, 06 §14's per-call I/O; a call-log failure keeps the call's cost and is listed in the run's summary; `recompute` checks `first_rank`, the stop reason and the binding count cap against the budget). (Closed 21 Oct: the record stores an
  accepted `submit_final` and S\*'s declared best, so S\* and S\*-struct selections recompute; a final that
  is not visible-valid is caught.) Statistics and metrics: Newcombe's method 10 collapses to zero width
  under near-perfect concordance, so the null reading "no organisational effect of 15 pp or more" can fire on almost
  all-concordant data (the reviewer's enumeration: about 13% at a true 15 pp difference with no discordance the other
  way, n = 48; the plan's own method): Prereg-1 should choose the interval the equivalence reading uses, and should
  also state that family 2 opens only on a confirmed C1 (MA ahead, check passed), which the code now does; neglect's
  "last round" is the last candidate's round, not `record.rounds`, and any later patch discharges a finding; the Hy
  notified split classifies by spec hash, which two units producing one spec make ambiguous. MA and Study 2: Study 2's
  refine child receives only advisory findings (probably intended; confirm), the organisations are not told whether a
  child is a refine, `_can_call` tests `< cap` loosely (the test asserts 600k input tokens against a 500k cap),
  `RunScheduler.roots` defaults to 3 and nothing checks that `budget.caps.cell` is the organisation's cell; Hy and
  Hy-inv spend the same two-call event budget on draft-stage requests, notifications go in role order and never
  exclude the sender, and the snapshot is taken after the top-level plan (so Composition's own repairs notify nobody),
  which confounds Hy against Hy-inv; no SceneSpec or ScenePatch schema is sent to the planners, evolution or the Study 2
  roles, the Study 2 catalogue block omits `physics_materials` and `tiles`, and the evolution prompt promises a
  pointer allowlist `child()` never sends; `prompts/v2/study2/` holds only its README (E2 writes the 17 prompts), and
  Hi-obj's default is one owner per seed object (6 for the apartment) where 03 says N = 5.
- The six lane sessions and the manager session that started stage 3 no longer exist; one successor session
  carries the Python side and merges every PR. Since 16 Oct two lane sessions run again on the operator's approval
  (an E2 Unity lane and an ops lane); they report to the manager session and never merge their own PRs.
  Detached units that were running then (`s3-co-pilot`, `s3-e1-checks-b20`, `s3-e2-r3`) are left to finish; their
  logs sit in the lane worktrees under `.claude/worktrees/`. A reboot (17 and 18 Oct) kills every transient unit; a
  git-ignored file inside a worktree is lost when the app recreates the worktree (an archive and restore), so each
  lane keeps a copy of its notes and job scripts in `~/.local/state/scenelab/lane-notes/` (`e2-unity-w0.md`,
  `ops-w0.md`, `e2-jobs/`, `e2-tools/`).
- Both Codex review findings on PR #70 and #68 (hinge carving obstacle on the root; a Jackal-attached light on the
  static holder) were valid and are fixed in PR #71 with a PlayMode and an EditMode test each. A sun attached to a
  Jackal shares the fixed attach path but has no test of its own. The comment above the solver constants in
  `JackalBody.cs` quotes the trial numbers (about threefold, 24.3 mm) where the final head measured 43 mm (1.5x in
  planar spread, 500x in the pre-roll): E2 corrects it in its next Unity PR.
- Claude Code specifics for an agent successor: the desktop app auto-archives a session when its bound PR merges
  (a message to an archived session fails: restore it first with `unarchive_session`; turn off
  `auto_archive_on_close` for a session you still need), pauses cross-session messages after about ten sends without
  a typed user message (this did not bite in practice), and ends a session's turn at the account's usage limit
  (on 16 Oct at 17:00 and 22:00 Sydney time): resume a stopped lane by sending it a message, and let it read its
  progress file.
