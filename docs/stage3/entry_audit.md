# S3-B01: the stage 3 entry audit

## G0 sign-off (Fri 30 Oct 2026)

One page for the operator. The ops lane (an AI agent) prepared it on 16 Oct and refreshes it on Mon 26 Oct and Thu 29 Oct; the evidence for every line is in the table that follows ([sections 1 to 5](#1-the-entry-table)), and nothing here is new evidence.

### The five G0 conditions (07 §5.2)

| # | G0 condition | Status on 16 Oct | Evidence, or the dated fallback |
|---|---|---|---|
| 1 | Entry table signed | **Signed 21 Oct** with open exit items (decision below, DEC-45) | [Section 1](#1-the-entry-table): 15 rows. 9 closed, 2 closed with a risk open, 4 with an open part and a dated fallback; none of those four is a G0 condition |
| 2 | DEC-9 removal confirmed (S3-B02) | **CLOSED** | Row 1: the evolution prompt's hash equals the Stage 2 ledger header's; L-gate v1 passes on 32 surfaces; the clean re-run reached the target in B 6 of 6 and A 0 of 6 ([`dec9_rerun_review.md`](dec9_rerun_review.md)). The whole-surface exemption of `prompts/scene_planner.md` is for `pipe_v1` only and was approved by the operator on 15 Oct |
| 3 | TP1 explains at least 90% of Linux job wall | **CLOSED** (16 Oct) | Row 4: ten warm pipe jobs with `-timestamps` on the Linux worker: **94.5% at the lowest job on the fine reading** (mean 94.7%), the reading that tests the 90% target; the coarse reading's 100% holds by construction, at 117.7 s a job against the reference of about 116 s; memo and `timing.json` per job in `artifacts/tp1-pipe-jobs-r1/`. **Line (3) below is not needed** unless the Mon 26 Oct refresh finds otherwise |
| 4 | Licence plan decided (OD-5) | **Decided** (DEC-33); **accepted 21 Oct** under DEC-45, RK16 open | Row 5 |
| 5 | Staffing route decided (OD-19) | **Decided** (DEC-30, DEC-31); **accepted 21 Oct** under DEC-45 | Row 14 |

**Not G0 conditions** (they stay in the table with their gate): row 2 (the daemon), row 3 (the X4 re-check under it) and row 13 (OD-8, applied 16 Oct) belong to **G1b** (Fri 13 Nov); row 6 (the evidence store) to **G2a** (Fri 27 Nov); rows 7 to 12 and 15 do not block. The deferred Clearpath mesh-licence email (the asset stays admitted on BSD-3; asked again at G1a) and the humanoid's navigation radius (measure first, decide by G1a) are the operator's decisions of 16 Oct, relayed by the manager; neither is a G0 condition.

### Refresh of Wed 21 Oct and the decision (the manager, under DEC-45)

On 21 Oct the operator delegated this audit and its decision to the manager (an AI agent): "audit and decide by you
with my authorisations" (DEC-45). The manager re-ran [Appendix A](#appendix-a-the-checks-behind-the-table) on `main`
at `74a9729` between 22:05 and 22:15 AEDT, read-only:

| Check | 16 Oct | 21 Oct |
|---|---|---|
| L-gate v1 and the DEC-9 hashes (rows 1, condition 2) | pass | **pass**: `scenelab lgate --check` verdict pass, report current, DEC-9 removed, every role-prompt hash equal to the df-r2 header |
| Branch protection (row 7) | as described | **unchanged**: required check "Standing checks (Linux)", strict, admins enforced, no force pushes or deletions |
| Runtime lock (rows 5, 8, E1) | valid, 11 of 11 | **valid** (`scripts/verify_runtime.py`) |
| Stage 2 template hash (row E2) | `057f24d7…` | **`057f24d7…`**, as pinned; the v2 template is `33e2771a…` (moves; its lock is S3-B32, row E5) |
| OD-8 (row 13) | all pass at 12:32 | **all pass**: automatic updates disabled, sleep targets masked, linger on, 25 packages held, power profile `performance` |
| TP1 (condition 3) | closed | **closed**; nothing re-measured (no job changed the timing path) |
| Test baseline (00 §1 row 23) | 1,575 passed, 37 skipped | **2,221 passed, 32 skipped** (not slow) and **98 passed, 6 skipped** (slow) on merge train d, CI green on PR #100 |

What changed since 16 Oct, none of it a G0 condition: the held-out pilot finished (row 15: 180 of 180 runs, 21 Oct
17:53, reported in S3-B43); DEC-43 replaced DeepSeek with Claude Haiku 5.5 and capped API spend at US$100 a month
(00 §1 row 22); the daemon is installed and idle as on 16 Oct, its rehearsal (4 Nov) and soak (9 Nov) still ahead
(rows 2, 3).

**Decision: G0 signed with the open exit items listed** in [the signature](#4-signature). The five conditions hold:
the entry table is complete (9 rows closed, 2 closed with a risk open, 4 with an open part and a dated fallback, none of
them a G0 condition); DEC-9's removal is confirmed; TP1 is closed; OD-5 is accepted with RK16 open (the Unity Personal
licence stays the only one available; its eligibility for research use stays a stated limitation); OD-19 is accepted
(AI agents first in every human role, every rater-based result labelled). The refreshes of Mon 26 and Thu 29 Oct still
run; if one finds a condition no longer holds, G0 reopens and the operator is told.

### Refresh of Mon 26 Oct (lane C, an AI agent)

Lane C re-ran [Appendix A](#appendix-a-the-checks-behind-the-table) on `main` at `850e8633` (train (a), PR #123)
between 00:50 and 01:00 AEDT. The checks are read-only, except that `verify_runtime` launches the editor's version
check, so it ran under the worker lock (`START`/`END s3-lanec entry-audit-verify-runtime`).

| Check | 21 Oct | 26 Oct |
|---|---|---|
| L-gate v1 and the DEC-9 hashes (row 1, condition 2) | pass | **pass**: `lgate --check` verdict pass, 0 violations, report current, DEC-9 removed, every role-prompt hash equal to the df-r2 header |
| Branch protection (row 7) | unchanged | **unchanged**: required check "Standing checks (Linux)", strict, admins enforced, no force pushes or deletions, 0 required approvals |
| Runtime lock (rows 5, 8, E1) | valid | **valid**, 11 of 11 checks (lock `3d04077b…`). The editor now sits on `/data` behind the `~/Unity` symlink (below), and the pinned path still resolves |
| Stage 2 template hash (row E2) | `057f24d7…` | **`057f24d7…`**, as pinned; the v2 template is `387673dd…` (it moves; its lock is S3-B32, row E5) |
| OD-8 (row 13) | all pass | **all pass**: the three `APT::Periodic` values `"0"`; `unattended-upgrades` and both `apt-daily` timers disabled; 25 held packages (kernel `7.0.0-38`, driver `595.99.02`, `unityhub`); the five sleep targets masked; both logind drop-ins in place; battery idle action `'nothing'`; profile `performance`; linger on |
| TP1 (condition 3) | closed | **closed**; nothing re-measured |
| Test baseline (00 §1 row 23) | 2,221 + 98 (merge train d) | **3,098 passed, 37 skipped** (the full suite on `lane-c/stage3-c-train`, `main` 850e8633 plus lane C's next train); CI green on PR #123 |
| Pilot (row 15) | done | unchanged: its last line is the 21 Oct 17:53 `chunk end` (rc 0, US$39.3338 total, no ERROR rows) |

**The five G0 conditions still hold.** Nothing here reopens G0.

**Exit-item changes, all for G1b:**

- **New open item, G1b-M1: the worker maintenance of Sun 25 Oct (13:19, the operator's ssh session).** It:
  - stopped and disabled `scenelab-campaign` and `scenelab-integrity.timer`;
  - stopped `scenelab-x11` (`:2`) and `remote-desktop-vnc` (`:3`) and removed their units;
  - purged TigerVNC with `~/.config/tigervnc`;
  - moved `~/Unity` and `~/Backups` to `/data/home/user`, leaving symlinks.

  **The effect:** no Unity launch could run from 13:19 to about 14:10.

  **The restore, the same day** (the operator re-installed TigerVNC; lane C did the rest): a new `scenelab-x11` (on
  `main` since train (a)) runs `Xtigervnc :2` with no log file and no VNC port, and the integrity timer is enabled
  again (`artifacts/x11-restore-r1/`; `g1b_soak_runbook.md` §2 has the record and a restore recipe).

  **Left open:**
  - `scenelab-campaign` is still disabled. The manager enables it before the Wed 4 Nov rehearsal; the soak's
    pre-flight `units` check fails until then.
  - `:3` is the operator's.
  - An observation for RK13, not a decision: the Unity editor now shares the `/data` disk with the evidence mirror.

  **Closes when** the daemon runs again from `main` and the 4 Nov rehearsal passes.
- **Row 2 (the daemon): still OPEN.** It has been disabled since 25 Oct (G1b-M1); the rehearsal (4 Nov) and the soak
  (9 Nov) are unchanged.
- **Row 3 (X4 under the daemon): progress, still OPEN.**
  - The owner lock and the probe are tested offline.
  - A direct-form probe on the worker passed P1 and P2 on 25 Oct 18:32 to 18:39 (`artifacts/x4-probe-direct-r2/`).
  - P3, the daemon kill, waits for the 4 Nov rehearsal.
  - The first direct run, at 13:45 on 25 Oct, was an environment failure (`:2` gone), not a probe result.
- **Row 13 (worker operations): the OD-8 settings stay CLOSED.** Its persistent X11 session was removed and restored
  on 25 Oct (G1b-M1).

### (2) What only the operator can accept

**(2a) OD-5, the Unity licence.** The worker keeps its active free **Unity Personal** licence (DEC-33), the only licence available. Unity's plans page restricts Personal to gaming and entertainment uses, so whether it is eligible for this research study is **unresolved: risk RK16 is OPEN** and stays open; it is to be stated in the limitations and the paper. By signing you accept that stage 3's Unity work proceeds on this licence with RK16 open. No re-activation is planned. If a Student or university licence becomes available, the worker is re-activated and the S0 smoke and `scenelab runtime-lock --graphics-api Vulkan` are re-run before G1a; paid seats are the unbudgeted contingency (07 §6.6).

**(2b) OD-19, the staffing route.** E1 and E2 are AI agent lanes (DEC-30). **AI agents do every human role first**, under FB12 (DEC-31): the raters RA, RB and RC (independent, blinded agent sessions from a model family no stage 3 run role uses), the replayer RP (an agent's clean-clone replay, as in DEC-23) and the internal review (an agent plus you). Every result that rests on a rater is labelled **agent-rated**, and every V-based result **agent-calibrated** (DEC-25), until people repeat it; thresholds and confirmatory tests do not change, because DVC is rater-free. Human raters are the one step left (OD-7); RK11 (raters unavailable) is high likelihood. Under DEC-38 no second model family judges the runs, so judge agreement is reported as same-family. By signing you accept that the paper's metric-validity results are agent-rated.

**Decided by you on 16 Oct, for the record: F1, "copy the small set".** The held-out pilot's raw evidence (57 GB on 16 Oct, about 330 GB at 180 runs) and the DEC-9 re-run's (3.9 GB) sit under `/data/scenelab-evidence` and have **one copy**. Every night the ops lane now copies their **small set** (the ledger, the run records, the summaries, the per-job json, csv and xml files and a sha256 list of every raw workspace file) to **both** the mirror on `/data` and the system disk, by path and by hash, never reading them for meaning (the pilot is blind). **The raw run workspaces, about 2 GB a run, keep one copy, accepted under RK13** ([section 5](#5-findings-the-audit-adds), F1). OD-9 (due Fri 13 Nov) still decides whether anything goes off the machine: **(a)** an S3-compatible object store, **(b)** a nightly-mirrored 2 TB SSD (the two routes the plan names, 07 §1.3 row 6), or **(c)** accepting the risk as RK13 states it, which is where the raw workspaces stand. It is not a G0 condition.

### (3) If TP1 is not closed at signature: the open exit item

**Not needed on 16 Oct: TP1 closed** (condition 3). The row stays as a template for the case the Mon 26 Oct or Thu 29 Oct refresh finds a job below 90% of its wall explained (07 §1.3 row 4); delete it if TP1 is still closed at signature.

| Open exit item | Unexplained share logged | Repeat | Must close by | Meanwhile |
|---|---|---|---|---|
| TP1 (S3-B03): phases explain at least 90% of Linux job wall | ____ % of production wall (the lowest job, from `artifacts/tp1-pipe-jobs-r1/summary.json`; the trial job's was about 5%) | the TP1 batch again in W1 (Mon 2 to Fri 6 Nov) | **Fri 6 Nov (G1a)** | pre-campaign hours and storage are planned at the 200 s per job scenario; the size rule is unaffected, because it uses the burn-in p50 |

### (4) Signature

| Decision (tick one) | Open exit items accepted (list) | Name | Date |
|---|---|---|---|
| ☐ Signed &nbsp; ☑ **Signed with the open exit items listed** &nbsp; ☐ Not signed (reason: ______) | Row 2 (the daemon's rehearsal and soak) and row 3 (X4 under the daemon), both G1b; row 6 (off-machine store, OD-9) and rows E3 and E5 (cold Library copy, the v2 template's lock), G2a; risks RK13 and RK16 stay open | The manager (an AI agent, Claude Code), in the operator's name under DEC-45 | 2026-10-21 (G0's date is Fri 30 Oct; the 26 and 29 Oct refreshes still run) |

## In plain terms

This is the W0 entry table of the stage 3 plan, filled in from the repository and the worker as they stand on **Fri 16 Oct 2026**, ten days before W0. Each of its 15 rows says whether the item is closed, names the file, commit or artifact that shows it, and, where it is not closed, names the owner and the date by which the plan's own fallback applies. The operator signs the table at G0 (Fri 30 Oct), on the one-page sign-off above; this page only prepares it. An AI agent (the stage 3 ops lane, FB12) wrote it, so every result it cites that rests on a rater or on V is agent-calibrated (DEC-25, DEC-31).

**Evidence cut.** `main` at `9153238` (PR #56, merged 15 Oct 19:52 UTC); the worker on 16 Oct between 12:00 and 12:40 AEDT (read-only, except that the operator applied OD-8 section 2 between 12:17 and 12:32 and the ops lane then installed the user units, rows 2, 6 and 13). **Refresh on Mon 26 Oct** (W0, day 1) by re-running the commands in [Appendix A](#appendix-a-the-checks-behind-the-table) and updating the rows that moved; the signed copy is the one dated at G0.

**Where the checklist is.** The 15 rows are [07 §1.3](07_work_plan_timeline_and_risks.md#13-w0-entry-checklist-s3-b01-signed-at-g0), numbered as there. The 23 gaps between the stage 2 the plan assumed and the stage 2 that closed are [00 §1](00_stage2_reconciliation.md#1-what-the-plan-assumed-and-what-stage-2-delivered); [section 2](#2-the-23-rows-of-00-1-and-where-each-is-covered) maps each to a row here. E2's rows are in [section 3](#3-e2s-rows-the-unity-side).

**Status words.** **CLOSED**: the evidence is cited. **CLOSED, risk open**: the decision is made and recorded, and a named risk stays open. **OPEN**: not closed; the owner, the date and the plan's fallback are in the row. **WAITS**: only a person can do it (DEC-31).

## In this file

- [G0 sign-off](#g0-sign-off-fri-30-oct-2026)
- [1. The entry table](#1-the-entry-table)
- [2. The 23 rows of 00 §1 and where each is covered](#2-the-23-rows-of-00-1-and-where-each-is-covered)
- [3. E2's rows: the Unity side](#3-e2s-rows-the-unity-side)
- [4. Unresolved rows: owner and date](#4-unresolved-rows-owner-and-date)
- [5. Findings the audit adds](#5-findings-the-audit-adds)
- [Appendix A: the checks behind the table](#appendix-a-the-checks-behind-the-table)

## 1. The entry table

Status in one line: **9 closed** (rows 1, 4, 7, 8, 9, 10, 11, 12, 13), **2 closed with a risk open** (rows 5, 14), and **4 with an open part and a dated fallback** (row 2 the daemon, row 3 the re-check under it, row 6 the mirror's off-machine gap, row 15 the running pilot). None of the four is a G0 condition: rows 2 and 3 block G1b, row 6 blocks G2a, and row 15 blocks nothing.

| # | Item | Blocking by | Status | Evidence, or the dated fallback | Owner |
|---|---|---|---|---|---|
| 1 | **DEC-9** target constants in the evolution prompt | Before any run | **CLOSED** (one operator-approved exemption) | **Removal:** `prompts/evolution.md` hashes to `adb616d5…`, the value in the header of `artifacts/engineering-v1-df-r2/ledger.jsonl`; the pre-A3-003 prompt was `283d7168…` (commit `0f3441d`). All nine role-prompt hashes equal that header (`reports/lgate_v1.json`, `prompt_hashes.all_equal: true`). **L-gate v1:** `reports/lgate_v1.json` verdict `pass`, 32 surfaces (18 role prompts, 2 few-shot blocks, 2 motif defaults, 10 tool descriptions), 54 hits, none unexempted; `tests/eval/test_lgate.py::test_lgate_constant_scan` runs it in CI; ledger row S3-B02 **VERIFIED**. **The exemption:** the operator approved on 2026-10-15 the **whole-surface exemption of `prompts/scene_planner.md` for `pipe_v1` only** (`config/lgate_v1.json`, id `pipe-planner-design-values`; ledger row S3-B02). That prompt holds the canonical pipe20 design values and is pinned by `benchmarks/heldout_v1.lock.json`; the exemption is refused for every stage 3 family and every unpinned prompt. **Clean re-run (S3-B41):** `artifacts/engineering-v1-ab-dec9-r1/`: B reached the target in 6 of 6 hard-failing runs, A in 0 of 6, 12 of 12 runs, US$0.2131; accepted by [`dec9_rerun_review.md`](dec9_rerun_review.md) (S3-B05, **done**, 16 Oct). | E1 (ops lane did S3-B02); operator confirms at G0 (OD-3) |
| 2 | Scheduler/worker **daemon** | G1b (Fri 13 Nov) | **OPEN** (written, not run) | `scenelab daemon run` (`src/scenelab/ops/daemon.py`), `scenelab integrity-report` (`ops/integrity.py`), the worker lock (`ops/worker_lock.py`) and the units in `deploy/systemd/` are on `main` (PR #30, train c); `tests/ops/` pass in CI; ledger row S3-B06 **WRITTEN**. **Installed 16 Oct 12:33** from the operator's main checkout (`scripts/install_worker_units.py`); enabled for boot: `scenelab-x11`, `scenelab-campaign`, `scenelab-integrity.timer`, `scenelab-thermal`, `scenelab-mirror.timer`; started now: only the GPU thermal log and the mirror timer. The daemon is **not started** while the pilot runs (the manager's say); it is idle without a campaign file. Not done: any Unity job under the daemon, the rehearsal, the 8-hour soak. **Dated plan:** rehearsal Wed 4 Nov 10:00 to 12:00 (daytime, the pilot never runs then); soak Mon 9 Nov 19:00 to Tue 10 Nov 07:00, written into the pilot's `blocked-nights.txt`, the operator's reboot at 18:30; fallback soak Wed 11 Nov. **Fallback if the soak cannot be made to pass:** FB6, attended operation (07 §1.3 row 2, RK20). | ops lane (E1 role); operator for the reboot |
| 3 | **X4**, the run lease | G1b (re-check) | **CLOSED** for stage 2; the re-check under the daemon is **OPEN** | Met live on 14 Oct on the real editor: an API cancel stopped the editor within 5 s, a killed driver left no editor and recovered, a driver lost between upload and commit committed attempt 2 once, a run survived a Redis flush and restart (`artifacts/ws2-real-checks/{cancel,worker-loss,restart-before-commit,redis-restart}/`; ledger rows T04 to T06 and T17; the stage 2 close-out table, X4). S3-B07's probe, `scripts/probe_x4_kill_restart.py`, is tested offline on `origin/ws-e/x4-under-daemon` (not yet in a PR) and runs at the Wed 4 Nov rehearsal under the daemon (row 13 is applied; the daemon is started for the rehearsal with the manager's say). **If the re-check fails, G1b is not signed** and the daemon is fixed before the soak is repeated (07 §1.3 row 3). The lease race in `test_the_run_lease_is_renewed_while_a_job_outlasts_it` was fixed in train g (it failed once in 40 CI runs); the ops lane watches it. | ops lane |
| 4 | **TP1**, the timing probe on the Linux worker | **G0** | **CLOSED** (16 Oct) | **Ops half:** ten warm pipe jobs with `-timestamps` ran under one hold of the worker lock (unit `s3-ops-tp1-r1`, 14:16 to 14:38 on 16 Oct, commit `62d577e`) after one discarded warm-up job. They average **117.7 s** of worker wall (sd 1.5 s), against the plan's reference of about 116 s and the DEC-9 re-run's 117.0 s ([`dec9_rerun_review.md`](dec9_rerun_review.md)). **Named phases explain at least 90% of job wall in every job:** **94.5% at the lowest job (mean 94.7%)** on the fine reading (each editor launch split by its own timestamped log), the reading that tests the 90% target; the coarse reading (the wall inside a recorded phase) is 100% by construction. The three launches are 98.6% of the wall and everything outside the editor 1.4%. Bytes per job: 136.7 MB of evidence, 136.4 MB added to the store, a 1.88 GB workspace deleted at the end. Evidence, `timing.json` per job and the memo: `artifacts/tp1-pipe-jobs-r1/`. **E2's half:** the warm-Library snapshot check is done and merged (`artifacts/tp1-snapshot-check-r1/`, `-r2/`: the Library copies in 4.5 to 6.2 s from the page cache and 9.4 to 12.4 s cold, against the 10 s target); E2's reading of the TP1 logs is done (16 Oct, `artifacts/tp1-pipe-jobs-r1/e2-log-reading.md`: the 6.3 s the log does not place is about 20 small repeatable in-editor transitions, none outside the editor). **Limit:** the ten jobs are the pipe reference scene, so they cannot show the variance of agent-written scenes. | ops lane with E2 |
| 5 | **Unity licence** plan for every machine that runs Unity | **G0** (OD-5) | **CLOSED, risk open** | **Decision (DEC-33, 2026-10-15):** the worker keeps its active **Unity Personal** licence, the only licence available to the operator. Unity's plans page restricts Personal to gaming and entertainment uses, so the licence's eligibility for this study is **open risk RK16**, to be stated in the limitations and the paper. `config/runtime.lock.json` records `licence_mode: personal`; the Linux S0 smoke, the stage 3 spikes and the S3-B23 acceptance ran under it. **No re-activation.** Every Unity launch of every lane, E1 and E2 included, is on the one worker (DEC-30), so no other machine needs a plan; there is no replayer machine (DEC-31). **If a Student or university licence becomes available:** re-activate the worker, then re-run the S0 smoke and `scenelab runtime-lock --graphics-api Vulkan` and record new handoffs before G1a (07 §1.3 row 5, RK16); paid seats are the unbudgeted contingency (07 §6.6). | operator |
| 6 | **Off-machine evidence store** (OD-9) | G2a (Fri 27 Nov); OD-9 by Fri 13 Nov | **CLOSED, risk open** (RK13 partly open); the raw workspaces are accepted at one copy | **Decision (DEC-34):** a nightly mirror to the worker's second disk `/data` (a separate 1 TB NVMe), with a restore test. It survives an OS reinstall or the loss of the system disk, not the loss of the laptop, so **RK13 stays partly open**. **Built and verified (S3-B11):** `scenelab mirror run` (`src/scenelab/ops/mirror.py`); the first full mirror (44 GB, 57 s) and the restore test passed on 15 Oct: one accepted bundle restored byte-identically (157 files, 548,873,668 bytes) and `verify-bundle` was clean (`artifacts/mirror-restore-2026-10-15/`). **Running since 16 Oct 12:34:** the nightly timer (`scenelab-mirror.timer`, 03:30, next run 17 Oct) is installed, enabled and started; one manual run of its service returned `ok: true` for every source and wrote a `pg_dump`. **The small set (the operator's answer to F1, 16 Oct):** `src/scenelab/ops/smallset.py`, run by the same nightly unit (`scenelab mirror run --small-set NAME=PATH`), copies the pilot's and the DEC-9 re-run's ledger, summaries, per-job json, csv and xml records and a sha256 list of every raw workspace file to the mirror and to `~/.local/state/scenelab/small-sets/` on the system disk (a different device; the command refuses a system copy on the evidence's device), by path and by hash, never reading them for meaning; a restore test restores each copy and checks it by hash (`scenelab mirror small-set-restore-test`). **The raw run workspaces keep one copy, accepted under RK13.** **Findings:** see [section 5](#5-findings-the-audit-adds), F1 (resolved by that answer) and F2 (the mirror and the evidence share one disk). **Closure route:** OD-9, then an off-machine copy if the operator wants RK13 closed for the raw workspaces too. | ops lane; operator for OD-9 |
| 7 | **X6**: pull requests, CI, protected `main` | W0 (confirm) | **CLOSED** (confirmed 16 Oct) | `gh api repos/s2164908/SceneLab_Prototype/branches/main/protection`: required status check **Standing checks (Linux)**, `strict: true` (the branch must be up to date), `enforce_admins: true`, force pushes and deletions refused, a pull request required (0 approvals, as `CONTRIBUTING.md` explains). PR #56 merged 2026-10-15 19:52 UTC with that check `SUCCESS`; no pull request is open. | operator |
| 8 | **X1**, V frozen | Not blocking | **CLOSED** on agent evidence | Met 14 Oct with two AI agent raters (DEC-17), re-ratified by the operator (DEC-19): `config/visual_gate_v1.json`, `artifacts/vision-calibration-linux/report.json`. DEC-25 keeps this agent-calibrated V for stage 3; the release keeps a standing `human_calibration` marker. V stays descriptive and is never part of DVC. Human closure is S3-B44 (b), **WAITS** (DEC-31). | operator |
| 9 | **X2**, an accepted real repair | Not blocking | **CLOSED** | Met 14 Oct: geometry and motion repairs under condition F passed H and V on all three replays (`artifacts/x2-repairs-r1/`); one bundle is the release asset `demonstrations-v1`, which CI fetches and re-verifies (DEC-13). Worded "accepted under the agent-calibrated V". | operator |
| 10 | **X3**, cited retrieval | Not blocking | **CLOSED** (relevance poor) | `artifacts/run-r4-E-search/`; the cited pages barely answered the question (WS11, deferred to S3-B45). Search stays off in Study 1. | operator |
| 11 | **X5**, clean-clone replay | Before submission | **CLOSED** on an agent's replay | Met 15 Oct by an AI agent's clean-clone replay, accepted by the operator (DEC-23): `artifacts/x5-rehearsal-2026-10-14/`; the release keeps a `colleague_replay` marker. Stage 3's own replay (RP, W13) is an agent's replay under FB12; a person's replay is S3-B44 (a), **WAITS**. | operator |
| 12 | Stage 2 **D/F comparison** | Not blocking | **CLOSED** | `artifacts/engineering-v1-df-r2/`: D accepted 11 of 12 runs, F 10 of 12, over 12 matched blocks F cost US$0.72 more; four fixtures support no claim, so it is not cited as evidence. | operator |
| 13 | **Linux worker operations** (updates held, sleep masked, a persistent X11 session, services) | G1b (OD-8) | **CLOSED** (verified 16 Oct 12:32); the lid drop-in takes effect at the next boot | **Approved** (DEC-34); the operator ran [`od8_unattended_settings.md`](od8_unattended_settings.md) section 2 on 16 Oct between 12:17 and 12:32. The same read-only checks showed it **not applied** at 12:17 (updates on, no holds, the sleep targets `static`, lid `suspend` on battery, GNOME battery idle `'suspend'`). Section 3, run at 12:32, **all pass:** `APT::Periodic::Update-Package-Lists`, `Unattended-Upgrade` and `Download-Upgradeable-Packages` are `"0"`; `unattended-upgrades.service`, `apt-daily.timer` and `apt-daily-upgrade.timer` are `disabled` and `inactive`; `apt-mark showhold` is **exactly the 25 packages** of step 2.2 (kernel `7.0.0-38`, driver `595.99.02`, Unity Hub `3.22.3`, unchanged); the five sleep targets are `masked`; `/etc/systemd/logind.conf.d/90-scenelab-unattended.conf` holds the lid and idle settings; GNOME battery idle is `'nothing'`; power profile `performance`; `Linger=yes`. Unchanged and right: PostgreSQL and Docker enabled, the Redis, SearXNG and n8n containers on `unless-stopped`, the `:2` display answering, the pilot and `scenelab-api` active. **Both remaining things were settled by the reboots of 17 Oct 13:07 (the operator's, for a system update) and 18 Oct 14:41:** logind now reports the lid and idle actions as `ignore` (the drop-in is in effect), and the `:2` desktop is the `scenelab-x11` unit's (started at boot, 14:41:31 on 18 Oct), no longer the transient `vnc-xfce.service`. **One finding from the 18 Oct reboot:** a user unit started with only `DISPLAY=:2` inherits the GNOME session's `XAUTHORITY` from the user manager and `:2` refuses it (`Invalid MIT-MAGIC-COOKIE-1 key`); the repository's campaign and integrity units, `scenelab daemon` and the relaunch script now set `XAUTHORITY=$HOME/.Xauthority` themselves (`linux_setup.md` step 9). **Fallback:** the night soak is not valid without it; FB6 if it cannot be made to pass (07 §1.3 row 13, RK20). | operator did `sudo`; ops lane verified |
| 14 | **Staffing route** for E1, E2 and the human roles | **G0** (OD-19) | **CLOSED, risk open** | **DEC-30 (2026-10-15):** E1 and E2 are **AI agent lanes**, each in its own worktree, reaching `main` through reviewed pull requests, as stage 2's lanes did (DEC-11). **DEC-31 (2026-10-15):** **AI agents do every human role first**, under FB12: the raters RA, RB and RC are independent, blinded agent sessions from a model family no stage 3 run role uses (the protocol is [`agent_raters.md`](agent_raters.md), the tooling `scripts/rater_package.py` and `eval/rater_stats.py`); RP is an agent's clean-clone replay (DEC-23); the internal review is an agent plus the operator. Thresholds do not change, every metric-validity and agreement result is labelled **agent-rated**, and no confirmatory test changes because DVC is rater-free. Human raters are the one step left (OD-7); until booked, S3-B44 waits. DEC-38 (no Anthropic API model) leaves the agent raters unaffected. **Risk open:** RK11 (raters unavailable) is high likelihood; the operator signs OD-19 at G0. | operator |
| 15 | **Stage 2 carry-over** (the DEC-9 re-run; the held-out pilot of DEC-24) | Not blocking (OD-20) | S3-B41 **CLOSED**; S3-B42 **DONE** (180 of 180 runs, 21 Oct 17:53; reported in S3-B43) | **S3-B41:** row 1 above. **S3-B42:** the opt-in run path (PR #20, `909c28f`), the tag `pilot-v1`, the admission fixed before any held-out outcome (`artifacts/pilot-v1/admission.json`: 180 runs, 54.35 of 623.93 booked worker-hours), and the campaign unit `s3-co-pilot`, running unattended since the evening of 15 Oct. **Operational figures only** (the pilot is blind): 31 rows recorded and US$6.51 spent at 11:34 on 16 Oct, **0 ERROR rows**, `/data` 864 GB free, chunks of three runs under the worker lock. **Dated rules (00 §4):** from Mon 26 Oct it runs only on nights 19:00 to 07:00, never on the soak night, never from Mon 30 Nov to Mon 8 Feb; it yields between chunks to any lane with a `QUEUE` line. The fallback soak night is now blocked too (F3, [section 5](#5-findings-the-audit-adds), resolved). | operator (carry-over lane) |

## 2. The 23 rows of 00 §1 and where each is covered

| 00 §1 row | Item | Covered by |
|---|---|---|
| 1, 2, 3 | X1, X2, X3 | Table rows 8, 9, 10 |
| 4 | X4 | Row 3 |
| 5 | X5 | Row 11 |
| 6 | X6 | Row 7 |
| 7 | DEC-9 | Row 1 |
| 8 | Worker operating system | **CLOSED.** `config/runtime.lock.json` (Linux, Vulkan, editor `6000.3.25f1`, driver `595.99.02`, `licence_mode: personal`) verifies: `scripts/verify_runtime.py --lock config/runtime.lock.json` returned valid, 11 of 11 checks, on 16 Oct; `nvidia-smi` reports `595.99.02` and the kernel is `7.0.0-38`, as pinned; the S0 smoke is valid (18 checks, `artifacts/s0-smoke-linux/`). The unattended settings are row 13 |
| 9 | Job timing | Row 4 |
| 10 | Unattended daemon | Row 2 |
| 11 | DEC-13 off-machine store | Row 6 |
| 12 | Stage 1 to 2 raw evidence | Row 6 and RK13 |
| 13 | Remaining D/F slots | Row 12 |
| 14 | Held-out pilot | Row 15 |
| 15 | Containment probes (T10) | **Deferred** to S3-B45, after G7; elevation granted (DEC-26); generated C# stays off in every stage 3 cell |
| 16 | Second worker (T17) | **Parked** (DEC-26); cross-machine determinism is a non-goal |
| 17 | Callback acknowledgement | **Deferred** to S3-B45 (DEC-27); n8n is not on the evidence path |
| 18 | Soft-quality rating | **Deferred** to S3-B45; optional (DEC-25) |
| 19 | Portability (S3-B46) | **BLOCKED**: no macOS host is available (ledger row S3-B46). It was informational at G0; CI runs Linux only. The standing checks' skips each state their reason |
| 20 | Staffing and human roles | Row 14 |
| 21 | Unity licence | Row 5 |
| 22 | Spend and model | **CLOSED.** Stage 3's cap is US$600 (DEC-33); the held-out pilot keeps DEC-24's separate envelope; every stage 3 role runs on DeepSeek (DEC-38); the DeepSeek probes cost US$0.04 (S3-B04) and the locked-price call US$0.000028 (S3-B19) **Superseded 21 Oct by DEC-43:** every model call runs on Claude Haiku 5.5 and the project's API spend is capped at US$100 a calendar month by the monthly spend guard; DEC-45 approves budget raises within that cap |
| 23 | Test baseline | **CLOSED.** 1,575 passed and 37 skipped at `8722a0d` (ledger row S3-B19), each skip with its reason; the standing checks were green on PR #56. The ops lane re-ran the full list for the pull request that carries this page (the result is in that pull request) |

## 3. E2's rows: the Unity side

Read from `artifacts/` and the ledger on 16 Oct. The E2 lane confirms each row in W0; nothing here is a number the lane gave the ops lane directly.

| # | Item | Status | Evidence, or the dated fallback | Owner |
|---|---|---|---|---|
| E1 | **Pinned runtime** on the worker | **CLOSED** | The runtime lock verifies, 11 of 11 checks (row 8 above). The editor hash `c94be6c1…`, the driver and the kernel match their pins. | E2 |
| E2 | **Stage 2 template** `UnityProject/` is untouched | **CLOSED** | Its hash, computed on 16 Oct, is `057f24d7…`, the value pinned in the lock; `test_the_stage2_template_is_untouched` pins it in CI. The held-out pilot and the carry-over run on it. | E2 |
| E3 | **Smoke job** on Linux, and the warm-Library check | **CLOSED** for the smoke, **OPEN** for the cold copy | The S0 smoke on Linux is valid and ran cold in 111.4 s (`artifacts/s0-smoke-linux/timing.json`). E2's Library check is row 4 above: the cold copy is about 10 s and the slowest of five (12.4 s) misses the 10 s target of S3-B32. Repeat on the quiet soak night (Mon 9 Nov) and after the catalogue freeze (Fri 27 Nov); what to do if it stays over is S3-B32's call. | E2 |
| E4 | **The v2 template** `UnityProjectV2/` builds and passes on real Unity | **CLOSED** for what S3-B23, S3-B24 and the S-PROBE spike cover | S3-B23: `SceneSpecV2Dto_RoundTrips_CanonicalFixture` passed under real Unity (6000.3.25f1, Vulkan, RTX 3060) for both canonical fixtures, EditMode 24 of 24, the DTO byte-identical to each spec (`artifacts/scenespec-v2-dto-r2/`). S3-B24: both spikes answered on real Unity, the template hash unchanged after 22 launches (`artifacts/s-urp-r2/`, `artifacts/s-step-r3/`). S-PROBE answered (`artifacts/s-probe-w0-r3/`). The humanoid placeholder passes (`artifacts/humanoid-placeholder-r4/`). The Jackal, the apartment, the yard and the probes are later items (S3-B25 to S3-B36), not entry rows. | E2 |
| E5 | **The v2 template's lock** | **OPEN** | There is **no separate lock file for the v2 template yet.** Its hash moves with every E2 commit (`823e7069…` at `9153238`; `83001c80…` in the S3-B23 run `artifacts/scenespec-v2-dto-r2/`), and each run writes it into the spec's `template_ref.template_sha256`. The frozen lock, with the warm Library snapshot hash recorded in `runtime.lock`, is S3-B32. **Dated:** G2a, Fri 27 Nov. Until then no v2 evidence is a campaign input. | E2 |
| E6 | The Unity side of **X1 to X6** | **CLOSED** | Of the six, the two with a Unity part are X2 (the real repair ran on the real editor) and X4 (the cancel stopped the real editor within 5 s); rows 3 and 9. X1, X3, X5 and X6 have no Unity-only part. | E2 |

## 4. Unresolved rows: owner and date

| Row | What closes it | Owner | Date | If it slips |
|---|---|---|---|---|
| 2 | Daemon started (the manager's say), rehearsal, the 8 h soak, daily integrity report; the 18:30 reboot proves the lid drop-in, the `:2` unit and the boot start | ops lane; operator for the reboot | Rehearsal Wed 4 Nov 10:00 to 12:00; soak Mon 9 Nov (fallback Wed 11 Nov); G1b Fri 13 Nov | FB6 |
| 3 | S3-B07: `probe_x4_kill_restart` under the daemon | ops lane | Wed 4 Nov (rehearsal) or inside the soak | G1b is not signed; the daemon is fixed and the soak repeated |
| 6 | OD-9: whether anything goes off the machine (the raw workspaces' one copy is accepted under RK13) | operator | OD-9 by Fri 13 Nov; G2a Fri 27 Nov | G2a is not signed; consequence decided by the operator at G0 (07 §12) |
| 5 | RK16 stays open; the limitation and the paper state it | operator | Open until a Student or university licence exists; no date | None: DEC-33 is the decision |
| 14 | The operator signs OD-19 | operator | **Fri 30 Oct** (G0) | Bookings under OD-7 proceed for people; a role without a person follows FB12 |
| 15 | The pilot's schedule or its fallback completes; restart after the soak | carry-over lane | Night-only from Mon 26 Oct; admission check at G2a (Fri 27 Nov) | 00 §4: the 90-run fallback is decided by the admission rule; the rest after G7 |
| E3 | Cold Library copy repeated on a quiet worker | E2 | Mon 9 Nov and Fri 27 Nov | S3-B32 decides |
| E5 | The v2 template's lock and snapshot hash | E2 | Fri 27 Nov (G2a) | No v2 evidence enters the campaign |
| 00 §1 row 19 | S3-B46 macOS check | operator | None; no host | Informational only |

## 5. Findings the audit adds

These are not rows of the plan's checklist. Each is something the audit found while reading the evidence.

- **F1. Two sets of raw evidence have exactly one copy (answered 16 Oct: copy the small set).** The DEC-9 re-run (3.9 GB) and the held-out pilot (57 GB on 16 Oct at 31 recorded runs, about 2 GB a run, so roughly 330 GB at 180) live under `/data/scenelab-evidence/`. The mirror's sources did not include that directory, and its destination is the same disk; the system disk has 319 GB free, so it cannot hold a copy of the finished pilot. **The operator's answer:** copy the small set every night to both the mirror and the system disk, and accept one copy of the raw workspaces under RK13. **Done in** the S3-B11 small-set pull request: the ledger, summaries and per-job records (about 0.16 MB a job on the DEC-9 re-run's 36 jobs, so tens of MB a day by estimate) and a sha256 list of every workspace file are on two devices, so a lost or damaged raw file is known to have existed and what it held; the files themselves are not recoverable from the copies. The DEC-9 re-run's ledger, table and memo are also committed (`artifacts/engineering-v1-ab-dec9-r1/`); the pilot's ledger is not (`artifacts/pilot-v1/` holds the admission and the booking only) until S3-B43's report. The pilot stays blind: the copy and the restore test read files as bytes and compare hashes; no content is parsed, printed or logged.
- **F2. The mirror and the evidence share a disk.** DEC-34 already says so (RK13 partly open); it is repeated here because row 6 is easy to read as "off-machine". The small set's second copy on the system disk is a different device, not a different machine: it protects against losing `/data`, not the laptop.
- **F3. The fallback soak night is blocked (resolved 16 Oct).** The operator's 19:55 decision on 15 Oct was to block Mon 9 Nov **and Wed 11 Nov** in the pilot's `blocked-nights.txt`. The audit found only the 9 Nov line at 12:00; the manager session then added `2026-11-11` (its message to the ops lane, 16 Oct), and the file now holds both. The ops lane did not edit that file. Nothing is left to do except the carry-over lane's restart of `s3-co-pilot` after the soak.
- **F4. The L-gate exemption's reason text was stale.** `config/lgate_v1.json` still said "Awaiting the operator's ratification at G0" after the operator approved it on 15 Oct. The pull request that carries this page changes the reason to the approval and regenerates `reports/lgate_v1.json` (`scenelab lgate --check` passes); nothing else in the gate changed, and the pinned prompt and the lock are untouched.
- **F5. Worker jobs carried no phase timestamps.** Before the S3-B03 pull request, the executor passed no `-timestamps` to the editor and recorded no phase, so TP1 could not be answered from any existing log (`dec9_rerun_review.md` says the same of the S3-B41 re-run). The S3-B03 pull request adds an opt-in recorder and flag; production launches are unchanged unless they set them.
- **F6. The `:2` session log stopped growing.** `~/.config/tigervnc/<host>:2.log` is 3.37 GB and was last written on 15 Oct 23:07, after the `ptyxis` window on `:2` was closed. The integrity report records its size daily.

## Appendix A: the checks behind the table

All read-only; none needs `sudo`, Unity, a database or a model. Run from a checkout of `main`. The OD-8 lines also compare the hold list with step 2.2: `diff <(apt-mark showhold | sort) <(<the 25 names of step 2.2, one per line, sorted)`.

```bash
uv run --frozen scenelab lgate --check                                   # row 1: L-gate v1 and the hashes
gh api repos/s2164908/SceneLab_Prototype/branches/main/protection        # row 7: branch protection
uv run --frozen python scripts/verify_runtime.py --lock config/runtime.lock.json   # rows 5, 8, E1: valid
uv run --frozen python -c "from pathlib import Path; from scenelab.workers.runtime import template_sha256; print(template_sha256(Path('UnityProject')), template_sha256(Path('UnityProjectV2')))"   # rows E2, E5
```

```bash
# row 13: section 3 of od8_unattended_settings.md (on 16 Oct: 12:17 not applied, 12:32 all pass)
apt-config dump | grep -E 'APT::Periodic::(Update-Package-Lists|Unattended-Upgrade|Download-Upgradeable-Packages)'
systemctl is-enabled unattended-upgrades.service apt-daily.timer apt-daily-upgrade.timer
apt-mark showhold
systemctl is-enabled sleep.target suspend.target hibernate.target hybrid-sleep.target suspend-then-hibernate.target
ls /etc/systemd/logind.conf.d/ && cat /etc/systemd/logind.conf.d/10-ws-lid.conf
gsettings get org.gnome.settings-daemon.plugins.power sleep-inactive-battery-type
powerprofilesctl get
loginctl show-user "$USER" -p Linger
```

The pilot's operational line (rows, spend, ERROR rows, free space) is the last `chunk start` or `chunk end` line of `~/Dev/projects/SceneLab-runs/pilot-control/campaign.log`; read nothing else from the pilot.
