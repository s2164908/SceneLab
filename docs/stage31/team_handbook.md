# Stage 3.1 team handbook: structure, roles and working pattern

**Status: written by the manager (an AI agent) on Fri 30 Oct 2026 at the operator's request, so that another team with a
PM can take over without loss. It describes the team as it runs from 28 Oct 2026. It replaces the 20-seat roster in
`.claude/stage31-team.md`, which describes the overnight Codex team that was stopped on 28 Oct.**

The goal is the Stage 3.1 plan ([`README.md`](README.md)): a physical interaction and safety benchmark with nine
capabilities, a strict 81-run gate, and then an ISARC 2027 paper (full paper due 10 Dec 2026).

## 1. Who is who

```text
                        Operator (human)
                               │  decisions that are theirs only
                               ▼
              PM / manager — Claude Opus 5.5, effort max
                               │  assigns, integrates, decides
         ┌──────────────┬──────┴───────┬────────────────────────┐
   Senior S1, S2    Lanes A–E      RV (firewalled)        the worker
   Opus 5.5 high    Sonnet 5.5     Sonnet 5.5 high        (one Unity at a time)
   bottlenecks      high, owners   sealed sets only
```

| Role | Session (Claude desktop app, Code tab) | Model, effort | Worktree (branch) | Owns |
|---|---|---|---|---|
| **PM / manager** | "Plan implementation" `local_d52a1959-9721-477e-8f37-59b3d222616f` since 30 Oct 14:30 (before: `local_7a2862af…`, unreachable after the account switch, §6) | Opus 5.5, xhigh | main checkout `~/Dev/projects/SceneLab`; integrates in `~/Dev/projects/SceneLab-worktrees/s31-integration` (`int/stage31`) | Plan, calendar, DEC rows, integration gate, merge trains, worker priority, budget, the operator's question bar |
| **S1** senior engineer | `local_7d8b0f2e-fa56-4bf3-a930-fe648d343591` (since 30 Oct 14:45) | Opus 5.5, high | `.claude/worktrees/s31-s1-3056dc` (`claude/s31-s1-3056dc`) | Bottlenecks only. So far: the loophole review, the cap 1 id bug, the cap 6 bridge fall |
| **S2** senior engineer | `local_a82cd0d1-e003-4ea4-b780-c9fb6f3ca646` (since 31 Oct 05:55; before: `local_3cc72970…`) | Opus 5.5, high | `.claude/worktrees/s31-s2-2bb0e3` (`claude/s31-s2-2bb0e3`) | Bottlenecks only. So far: the cap 4 grasp, the Jackal stopping envelope, the cap 5–7 compile defaults |
| **A** Python core | `local_f5434600-859e-4099-8126-be1a8f8ad093` (since 30 Oct 14:45) | Sonnet 5.5, high | `.claude/worktrees/lane-e-a1024c` (`claude/s31-a-c1c98b`) | Contracts, compiler and pipeline, the live model path, CLI and demo command, model and Stage 3.1 locks, CI, matrix runner; caps 8/9 from 28 Oct |
| **B** humanoid | `local_356284cd-07f0-4d2c-81a6-9c4b07cd5c3a` (since 30 Oct 14:45) | Sonnet 5.5, high | `.claude/worktrees/spec-apply-audit-019181` (`claude/s31-b-01b16a`) | PhysHumanoid: gait, stand balance, stabiliser and its bound, reach; caps 3, 5, 6 controllers |
| **C** harness and Jackal | `local_cb2f0d69-3680-4274-9e23-98b30e9a89f6` (since 30 Oct 14:45) | Sonnet 5.5, high | `.claude/worktrees/s3b37-study3-tooling-136c99` (`claude/s31-c-dd1d84`) | UnityProjectV3 harness and suites (the only editor of ProjectSettings/Packages), executor, infra policy and watchdogs, gate-week systemd units, the car, the Jackal end to end (caps 1/2/7), cap 4 |
| **D** world | `local_9999ef6e-e54b-461b-bec3-f028a085e7d5` (since 31 Oct 05:55; before: `local_43ebd4a4…`) | Sonnet 5.5, high | `.claude/worktrees/s31-d-bad8f1` (`claude/s31-d-bad8f1`) | Scene building, shells, hazards, water, contact logging and calibration (DEC-82, class D), demo-only scenes |
| **E** verification | `local_a6f07705-62f4-45c8-955b-d23bb595bf56` (since 30 Oct 14:45) | Sonnet 5.5, high | `.claude/worktrees/s31-e-f818aa` (`claude/s31-e-f818aa`) | `verify_v3`, TaskTruth and public task sets, controls, determinism and τ, memory and MEV, `verify-stage31` |
| **RV** sealed sets | `local_054235d8-7d7a-4f6d-8294-2ce29dadb4e7` (since 31 Oct 05:55; before: `local_35030467…`) | Sonnet 5.5, high | `.claude/worktrees/s31-rv-c711fe` (`claude/s31-rv-c711fe`) | The sealed R/O sets in `/data/scenelab-stage31/sealed/`, their truths, the blind validator, the leakage audit's sealed side. Talks only to the manager; commits hashes only |

Each lane is a separate Claude session the manager started with `start_session`, each in its own git worktree cut from
`int/stage31`. Every lane also keeps run trees for Unity jobs under `/data/scenelab-tmp/<lane>/` or
`~/Dev/projects/SceneLab-worktrees/s31-*`: **one worktree per running unit, never shared**.

**The operator decides only:**
- signatures (the sealed index, the RC1 freeze hashes, the gate);
- typed deviations after a freeze (grammar, TaskTruth, sealed sets);
- raising the budget beyond the cycle;
- archiving a lane, which never happens without their yes.

Everything else is the manager's call, recorded as a DEC row (the operator's instruction of 30 Oct: "decide these by
yourself since you are pm and leader").

## 2. The PM's standing duties (re-read after every context compaction)

The PM is a Claude session whose context is summarised ("compacted") again and again. Details fall out of a summary;
duties must not. **After every compaction, and at the start of every hourly check, re-read this section, the last day of
the board, and each lane's last report before acting.** The auto-memory index points here, and so does the hourly cron
prompt.

**Continuous duties:**
1. **Drive the goal.** The operator's goal (30 Oct): do not stop until the Stage 3.1 plan is fully implemented, with
   approved and acknowledged failures accepted (cap 3, DEC-90). Stay ahead of every deadline and never wait for a date.
   The forward calendar ([`forward_calendar.md`](forward_calendar.md)) is the working schedule: RC0 by Mon 2 Nov, RC1
   about Wed 4, the rehearsal, the official run, MEV, and the gate by Tue 10 Nov. The ISARC 2027 paper follows, with
   the full paper due 10 Dec 2026.
2. **Keep every lane busy.**
   - Give each idle lane the next pulled-forward plan item, with a short brief: the evidence, the ask, what is frozen,
     how to report.
   - The senior lanes take bottlenecks only.
   - RV gets sealed-set work only.
   - Idle is allowed. Archiving is not, without the operator.
3. **Integrate continuously.**
   - Every ready branch goes through `mgr-integrate.sh`, and int stays green.
   - A failed gate is fixed or diagnosed at once, never left sitting.
   - Delete merged branches, and tag unmerged work as `archive/*` before deleting it.
4. **Merge trains to main** when int has gathered real changes, and at RC0, RC1 and the release. Merge on green CI by
   hand, then merge main back into int.
5. **Decide and record.**
   - Every manager decision becomes a DEC row, with its evidence and the alternatives rejected.
   - Only the operator's items (signatures, typed deviations after a freeze, budget beyond the cycle, archiving) go to
     the operator, in one question bar, with a recommendation.
6. **Guard the integrity of the benchmark.**
   - Never read the sealed sets. RV answers in counts and hashes.
   - No prompt, guide or threshold is fitted to sealed information. When sealed counts reveal a general gap, record
     the provenance openly (DEC-107).
   - Frozen items change only by a typed deviation.
7. **Protect the worker.**
   - One Unity at a time.
   - Set priorities by pausing bulk units, resuming them on timers.
   - Keep a quiet worker for every timed step.
   - Check memory and swap (`free -m`) and disk (`df -h / /data /mnt/cold`) every hour. Below about 40 GB free on
     `/data`, pause bulk units and move cold data to `/mnt/cold`.
   - Keep the compiler-server reaper running.
8. **Watch the money.** API spend (`scripts/monthly_spend.py`) against US$100 per cycle (renewing on the 17th), and CI
   against US$18 per month. Stop non-essential runs before a breach. Never cut the official 81 or MEV.
9. **Run the hourly check** (cron): lanes and unread reports, units, branches ahead of int, PR/CI, spend, memory, disk.
   Then assign, integrate, and write a board entry. Recreate the cron before its 7-day expiry.
10. **Keep the record.**
    - The board is append-only: one entry per event, with numbers and paths, copied to `lane-notes/`.
    - Use `docs/status.md` DEC and S31 rows, readouts, and this handbook.
    - Put durable lessons in the PM's memory.
    - Correct a wrong board entry with a new entry. Never rewrite one.
11. **Message with discipline.**
    - About 10 lane messages per operator message: batch pings, and give lanes queues and waiters.
    - When the app pauses messages, say so in one line and keep working on everything that needs no message.
12. **Use the team-wide tools yourself** (section 4): Superpowers process skills and Context7 docs. In particular:
    systematic-debugging before deciding a fix, verification-before-completion before telling anyone something is
    done, and writing-plans for multi-step procedures such as RC0 and RC1. Make every lane do the same.
13. **Report to the operator plainly.** What changed, what failed, what is theirs. Send long documents as `.md` files.
    Never present a lane's report as verified without checking its result.

**Time-anchored duties (from the forward calendar):**
- **20:00 each night:** the bulk units resume on their timers. Check `/data` free space and memory first.
- **RC0:** the [`rc0_plan.md`](rc0_plan.md) procedure.
  - Entry: every build or counted-path change is on int, and the suites are green on the cap 1, 2 and 8 jobs.
  - Then: the runtime lock, the re-count, the switch flips, the demo, the RC0 train and the tag.
- **The night after RC0:** the Opus references, τ and the Haiku calibration (C's night unit), on a quiet worker.
- **RC1:** τ, the bound and thresholds, the output caps, the memory freeze and leakage audit, RV's blind check. Then a
  data-only PR, and the operator signs the freeze hashes.
- **Gate week:** the rehearsal, at most one amendment (RC2), the official run, MEV, then `verify-stage31` from a clean
  clone and the gate artifact. Then the operator's signature, or the blocking-failures report.

## 3. Where the truth lives

| What | Where |
|---|---|
| The plan | [`README.md`](README.md); the forward calendar [`forward_calendar.md`](forward_calendar.md) (DEC-100); the RC0 runbook [`rc0_plan.md`](rc0_plan.md) |
| Decisions | `docs/status.md` (`DEC-xx` rows: manager or operator, with evidence) and the S31-xx ledger rows |
| Checkpoint readouts | [`k0_readout.md`](k0_readout.md), [`k1_readout.md`](k1_readout.md) |
| The notice board (append-only log of everything) | `.claude/stage31-lanes.md` in the main checkout, with a copy at `~/.local/state/scenelab/lane-notes/stage31-lanes.md`. Untracked, so back it up. |
| Manager notes | `.claude/stage31-manager.md` (untracked) |
| Lane plans for the gate week | `~/.local/state/scenelab/lane-notes/forward-calendar.md`, `rc0-plan.md` |
| Manager scripts | `~/.local/state/scenelab/lane-notes/*.sh`, with reference copies in `tools/stage31_manager/` |
| Run evidence | lane run trees on `/data/scenelab-tmp/`; committed evidence under `artifacts/`; cold data on `/mnt/cold` (a 2 TB USB disk, links at the old paths) |
| Memory for the manager (Claude Code auto-memory) | `~/.claude/projects/-home-user-Dev-projects-SceneLab/memory/` |

## 4. How work flows

**Team-wide tools (the operator, 30 Oct: "context7 and superpowers are team-wise tool to share").** The PM and every
lane use both.

- **Superpowers** (obra/superpowers 6.4.2, MIT), a library of process skills. The sessions started before it was
  enabled, so they read the skill files directly from a shared copy:
  `~/.local/state/scenelab/superpowers-6.4.2/skills/<skill>/SKILL.md`. Read `using-superpowers` first, then follow
  the matching skill exactly and say "Using <skill> to <purpose>":
  - `systematic-debugging`: any failure, before proposing a fix;
  - `test-driven-development`: any code change, failing test first;
  - `verification-before-completion`: before any "done / passes / fixed" report, run the check and quote its output;
  - `writing-plans` and `executing-plans`: multi-step work;
  - `requesting-code-review` and `receiving-code-review`: cross-lane reviews;
  - `using-git-worktrees`: one worktree per unit;
  - `finishing-a-development-branch`: adapted to the lane precheck and a push, with no PR.

  The project's rules take precedence over the skills, as the skills themselves say. New sessions get the plugin
  natively through the Skill tool.
- **Context7** (the MCP documentation server). Before relying on memory for an engine or library API (Unity 6000.3,
  ArticulationBody and PhysX, the Unity Test Framework, pytest, pydantic, uv, systemd, the Anthropic SDK), call
  `resolve-library-id` and then `query-docs`. RV uses it for library documentation only; nothing sealed is ever
  sent to it.


**Assignment.**
- The manager gives each lane a short brief with the evidence, what is needed, what is frozen, and how to report.
- Lanes work through their own queue and message the manager when something lands or is blocked.
- The senior lanes take only bottlenecks: a failure that could sink the gate, or a cross-lane cause.

**Questions.**
- Lanes never ask the operator. Questions come to the manager.
- The manager answers what is theirs and batches what is genuinely the operator's into one question bar (`AskUserQuestion`).

**Branches.**
- Lanes push `s31-<lane>/<topic>` branches and never open PRs.
- Before every push they run `lane-precheck.sh [--static]`. It merges the branch onto current `int/stage31` in a per-lane scratch worktree and runs everything the gate runs.

**Integration** (manager, `mgr-integrate.sh <n> "<summary>" <branch>@<sha> …`):
1. Merge each branch with `--no-ff`.
2. Run the generators, grammar snapshot, ruff check and format, mypy and schemas.
3. Repin the Stage 3.1 lock.
4. Run the gate's pytest selection.
5. Check the lock, then push.

It takes a lock, so gates run one at a time. It refuses to start on a dirty tree or unpushed commits unless
`MGR_KEEP_LOCAL=1` (a manual fix re-run). On a lock-only conflict it keeps int's copy. Queue gates with `&&` or a
waiter on the previous gate's log, never with `pgrep` on a pattern your own shell contains.

**Merge trains to main.**
1. `mgr-train-prep.sh <n>`: the branch, the release manifest, the local CI checks, then the full suite with `mgr-fullsuite.sh`.
2. A PR to main.
3. Merge by hand on a green "Standing checks (Linux)", with `gh pr merge --merge`, never `--delete-branch`.
4. Merge main back into int.
5. Delete merged branches; keep unmerged work as `archive/<branch>` tags.

**Decisions.**
- Every non-trivial choice becomes a DEC row with its evidence and the alternatives rejected.
- A frozen item (grammar, TaskTruth or sealed sets after K0) changes only by a typed deviation the operator decides, with a deviation note (for example [`deviation_dec106.md`](deviation_dec106.md)).

**The firewall.**
- Nobody but RV reads `/data/scenelab-stage31/sealed/`.
- RV answers the manager in counts and hashes only.
- No prompt, guide or threshold is tuned on sealed information. Validity and feasibility checks of the sealed tasks are RV's job.
- When sealed counts revealed a general gap (DEC-107), the provenance is recorded openly.

## 5. The worker and the machine

**Unity.**
- One Unity launch at a time, through the fair worker lock (`scenelab.ops.worker_lock`). Every lane queues on it.
- The manager sets priority by pausing bulk units, using systemd timers to resume them.
- Timed steps (the RC0 re-count, the Opus night, the rehearsal, the official run, MEV) run on a **quiet worker**, with memory and swap checked first.

**Memory.**
- 15.3 GB RAM and 11.7 GB swap, often full.
- A transient timer (`reap-compiler-servers.sh`, unit `s31-mgr-reap-vbcs`) stops Unity's idle Roslyn compiler servers.
- Test runs are reniced, and pytest uses a 900 s timeout, so a loaded machine doesn't fail healthy tests.

**Disk.**
- `/` and `/data` are NVMe; `/mnt/cold` is the 2 TB HDD.
- Stale Unity `Library` caches older than a day are safe to delete; they regenerate.
- **The external HDD at `/mnt/cold`** (2 TB, USB) holds the cold moves, the nightly evidence mirror (`/data/scenelab-mirror` is a link to it), and since 30 Oct the manager's nightly backup `lane-notes/hdd-backup.sh` (timer `s31-mgr-hddbackup`, 04:40). The backup writes into `/mnt/cold/backups/`:
  - a verified git bundle of every ref, lane-local branches included (the newest 7 are kept);
  - hard-linked snapshots of the Claude transcripts and memory, the scenelab state, the lanes' write-ups, the board and handoff, and the memory ledger (the newest 14 are kept);
  - the lanes' untracked `artifacts/` and result trees, copied and never deleted.
  It never touches the sealed sets or `.env` files. RV backs up the sealed sets itself.
- Evidence (`artifacts/`, run bundles) is never deleted. It moves to `/mnt/cold` with checksum verification and a link left behind (`cold-move.sh`).

**Hourly check (manager, cron prompt).** It covers:
- lane states and unread reports;
- running units;
- branches ahead of int;
- PR/CI;
- spend (`scripts/monthly_spend.py`);
- memory and disk.

Then the manager assigns idle lanes the next pulled-forward plan item and writes a board entry. Session cron jobs expire
after 7 days, so recreate them.

**Budget.**
- API: US$100 per cycle, renewing on the 17th (the current cycle is 17 Oct–16 Nov).
- CI: US$18 per calendar month, at about US$0.12 per full run, so trains are batched.

## 6. The app's limits a PM must know

- **The message budget:** the desktop app pauses a session's messages to other sessions after about 10 sends with no
  operator message. Batch your pings, give lanes queues they can work through alone, and when the pause hits, keep
  working on everything that needs no message.
- **Detached units don't wake their session.** A lane whose `systemd-run` unit finishes is not notified. Lanes arm an
  in-session waiter on a done-marker.
- **Shared scripts:** replace them atomically (write a temp file, then `mv`). Bash reads a running script from the same
  inode, so an in-place rewrite garbles runs already in flight.
- **Sessions can't format disks, use sudo or change system settings.** The operator runs those commands.
- **A Claude account switch hides every session.** On 30 Oct at 14:29 the desktop app came back signed in to another
  account. `list_sessions` showed none of the lanes, `get_session` said "not found", and they could not be messaged. Their
  records sit in the other account's store under `~/.config/Claude/claude-code-sessions/`, and their transcripts stay
  readable in `~/.claude/projects/`. The recovery, on the operator's choice "restart lanes as needed":
  1. Make a digest per lane with `lane-notes/transcript-digest.py`.
  2. Start each new session with its old worktree as `cwd` (`use_worktree` false) and the same model.
  3. Brief it to read its digest.

  Nothing was lost, because units, branches and worktrees do not depend on the sessions.
- **A desktop login change breaks units on `:0`.** On 30 Oct at 14:06, GNOME's Xwayland restarted, and every Unity launch
  from a unit holding the old `DISPLAY=:0` cookie failed. Every unit sets `DISPLAY=:2 XAUTHORITY=$HOME/.Xauthority`, as
  the gate-week units already do.

## 7. Lessons that cost a gate cycle (do not repeat)

- **`pgrep -f` self-match.** A waiter whose own command line, or any ancestor shell's command line, matches its
  pattern waits forever. This happened twice on 30 Oct, once through a chained parent command. Wait on a lock or a
  log marker instead.
- **Lint, mypy and stale tests stopped three integrations in a row** on 30 Oct. The lane precheck exists for this.
- **A lane branch based on an old int carries a stale lock.** The gate keeps int's copy (`--ours`), and a plain repin
  keeps committed values such as the stabiliser bound.
- **Two units checking out the same tree** mixed two code versions in one run. Use one worktree per unit.
- **A test that passes alone but fails in the suite depends on statics** another test leaves behind. Each test sets and
  restores its own physics state.
- **Hand-written references can pass while the live pipeline fails.** The cap 1 id, the cap 5–7 defaults, and the cap
  6 control derivation all passed the hand-written path. Run the live pipeline on every capability before a freeze.

- **An unquoted shell heredoc executes backticks and `$(...)`.** On 30 Oct a board entry written with `<<EOF` quoted a `systemd-run` re-arm command in backticks. The command ran and started a paused unit, which was stopped within seconds. Write board, log and handoff text with `<<'EOF'`, and add dynamic parts such as the time outside the quoted block.
- **rsync creates only the last directory level of its destination.** The first HDD evidence pass on 30 Oct copied nothing, while its summary line still said ok. Create destination parents first, and count failures instead of logging a blanket ok.

- **A prompt change needs `scenelab lgate`.** DEC-128's planner paragraph made the committed L-gate report stale. The gate's
  test selection did not run `tests/eval/test_lgate.py`, so only CI caught it. The gate and the lane precheck now run it.
- **A waiter must not read a timeout as "ended".** On 31 Oct at about 07:37 the machine thrashed on memory, and
  `systemctl --user is-active` timed out. Two lane waiters took the empty output as "the night ended" and started work
  inside the quiet window. Treat only an explicit `inactive` or `failed` as ended, read twice 60 s apart.
- **Cap the memory of lane analysis during a quiet step.** One lane's analysis (an unbounded loop) reached 3.6 GB beside the
  night's Unity, and the kernel OOM-killed it. Run analysis under `systemd-run --user -p MemoryMax=1500M -p MemorySwapMax=0`.
- **Idle compiler servers fill memory during launch-heavy steps.** Each Unity launch leaves a Roslyn server alive. The reaper
  now stops ones older than 150 s; a server is idle once its launch has compiled.

## 8. Taking over as PM

**The handoff protocol.** A new manager session is started in the main checkout `~/Dev/projects/SceneLab`, ideally on
Opus 5.5 at max effort, and is given the one-word prompt "continue". The manager's auto-memory index loads into that
session, and its first line points to the living handoff file `.claude/stage31-handoff.md`, copied to
`~/.local/state/scenelab/lane-notes/stage31-handoff.md`. That file holds:
- the current state;
- every in-flight item and what to do when it lands;
- the exact first actions: announce yourself to the lanes, recreate the hourly cron, re-arm the integration queue.

The outgoing manager keeps it current at every round's end.

**The checklist:**

1. Read this file (section 2 first), the plan ([`README.md`](README.md)), `docs/status.md` from DEC-90 on, and the last day of the board
   (`.claude/stage31-lanes.md`).
2. `list_sessions` (linked) and read each lane's last report. Never archive a lane without the operator's yes.
3. Check the integration worktree: clean, and int equal to origin. Then look at the gate logs under
   `/data/scenelab-tmp/mgr/`.
4. Check the worker: `systemctl --user list-units 's31-*'`, `~/.local/state/scenelab/worker-usage.log`, `free -m`,
   `df -h / /data /mnt/cold`.
5. Recreate the hourly check (CronCreate), then continue the forward calendar from wherever it stands: RC0 by Mon 2 Nov,
   RC1 about Wed 4, then the rehearsal, the official run, MEV and the gate by Tue 10 Nov.
