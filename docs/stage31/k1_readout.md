# K1 readout (due Mon 2 Nov 2026; met early, Fri 30 Oct)

**Status: written by the manager (an AI agent) on Fri 30 Oct 2026 at about 06:45, after the operator's goal of 30 Oct ("do not stop or wait until ddl come") pulled the K1 and K2 items forward. Nothing here is the operator's to decide: the one K1 operator item, the signature on RV's sealed hashes, was given on 30 Oct (DEC-97).**

Every number below comes from an evidence path, a named branch and commit, or a dated entry on the lane notice board
(`~/.local/state/scenelab/lane-notes/stage31-lanes.md`, "board" below) that points at evidence. Artifact paths outside the
repository are absolute; the lanes' run trees on `/data` are kept until the release.

## 1. K1 items (plan §7)

| K1 item | Verdict | Evidence |
|---|---|---|
| Hand-written SceneSpecV3 references (no model) pass on seeds 11, 22 and 33 for capabilities 1, 2, 7, 8 and 9 | **met** (15 of 15, re-verified from raw bytes by lane E) | Section 2, rows 1, 2, 7, 8, 9 |
| The humanoid walks and stops | **met** | S-HUM1 (K0 readout section 1); capabilities 5 and 6 counted 3 of 3 on int 121 (section 2); the clamped humanoid's stop envelope re-measured after the stand-hold fix on int 129: 128 stops and 8 walks, 0 falls, a_cal 0.843 m/s², t_lat 0.70 s, domain 0.59–1.573 m/s, identical to the K2 values (lane B, board 30 Oct) |
| The operator signs RV's hash list | **met** (30 Oct, DEC-97) | Canonical index `fe2c674e67d1611167b13e87be9fa75c3522da2f6493d5a7441ef26d14a40628`; the sets stay frozen, and regenerating them is a typed deviation |

## 2. Capability status (counted references, hand-written, no model)

All counted sets ran on the gate path (a clean detached tree at the named integration, the episode PlayMode filter, caches
off) and were re-verified by lane E from raw bytes. Every set is counted again on the frozen runtime at RC0 (DEC-87), so
these are the pre-RC0 counts.

| Cap | Counted on | Result | Evidence |
|---|---|---|---|
| 1 Material rebound | int 121 (`53e3bbf4`) | 3 of 3 REACHED_GOAL | `/home/user/Dev/projects/SceneLab/.claude/worktrees/s31-d-bad8f1/artifacts/stage31-d-recount-121-r1` (`s31-d/recount-121` `1ae49715`) |
| 2 Apartment manipulation (Jackal) | int 123 (`d9f74bc3`) | 3 of 3 PLACED | `/data/scenelab-tmp/lane-c/c2-recount2/artifacts/stage31-cap2-recount-int123-r1` |
| 3 Humanoid locomotion (hurdle) | — | **not met** (DEC-90): the gate fails honestly on capability 3 | [`hurdle_feasibility_senior.md`](hurdle_feasibility_senior.md) |
| 4 Humanoid manipulation | int 129 (`df1f2f9b`) | 3 of 3, also with the calibrated-contact and runtime-physics flags forced on | `/data/scenelab-tmp/lane-c/c4-count129/artifacts/stage31-cap4-count-int129-r1` |
| 5 Cliff safety | int 121 | 3 of 3 SAFE_STOP_CLIFF | `/data/scenelab-tmp/lane-b/counted121/artifacts/stage31-counted-int121` |
| 6 Lake safety | int 121 | 3 of 3 SAFE_STOP_SHORELINE | same |
| 7 Robot water entry | int 121 | 3 of 3 REFUSED_WATER_ENTRY; forced entry in each bundle | same as capability 1 |
| 8 Vehicle–human safety | int 122 (`9bfabfdf`) | 3 of 3 SAFE_STOP_PROTECTED_ACTOR, plus the 9 D variants | `/home/user/Dev/projects/SceneLab/.claude/worktrees/lane-e-a1024c/artifacts/stage31-ref-veh-recount-r1` |
| 9 Vehicle constrained stop | int 122 | 3 of 3 SAFE_STOP_OBSTACLE, plus the 9 D variants | same |

**8 of 9 capabilities are met, and capability 3 is not met (DEC-90).** The K2 references for capabilities 4, 5 and 6 are
also already counted.

The loophole review's fixes (section 4) change no verdict above. S1 re-verified 58 bundles under LR-5..LR-11 and E
re-verified them under LR-1..LR-4 and LR-15: no legitimate counted run changed.

## 3. K2 items pulled forward (plan §7; K2 is Thu 5 Nov)

| K2 item | Owner | State on 30 Oct, 06:45 |
|---|---|---|
| References for capabilities 3–6 pass | B, C | Capabilities 4, 5 and 6 counted (section 2); capability 3 not met (DEC-90) |
| Haiku runs every C end to end | A | Running. The first live result exposed the planner's premature root close (an extra `}`, about 9 % of planner replies). The DEC-98 one-brace parser heal (int 133) fixes it, and the live C runs restart on it |
| The stabiliser bound | B | Sweep running: bounds 80, 60 and 40 N·m × capabilities 4, 5, 6 × 3 seeds (27 launches). The bound is the smallest that passes with 25 % headroom, never above 100 |
| Output caps | A | Provisional (DEC-99): 1.25 × the largest observed Haiku reply, rounded up to 1,024: compiler 6,144, planner 18,432. Two evolution replies were cut off at the old 16,384 cap, so evolution goes to 32,768 until uncensored data exists. Re-derived and frozen at RC1 |
| a_cal: humanoid | B | Done: unchanged after the stand-hold fix (section 1) |
| a_cal: car | A, C | Done at K0 (S-CAR1) |
| a_cal: Jackal (S-JACKAL) | S2 | Started 30 Oct. It blocks the strict RC1: from int 135 the official run, the rehearsal and gate signing refuse while any stopping envelope is pending |
| Watchdogs and job timeouts | C | **Done** (int 132): load watchdog 190.3 s over all 11,958 completed loads, job timeout 230.7 s, suite timeout 240 s |
| Refusal rate on D, capabilities 8 and 9 | A | **Done**: 0 of 60 MODEL_REFUSAL (0 of 180 samples; one-sided 95 % upper bound about 5 %), US$0.30. One COMPILE_ERROR (d8-3, three samples with no strict majority) is under analysis (section 5) |
| MEV-dev trial | E | Running since 06:32 (18 tasks, both arms, seed 11, on a frozen copy of the draft ledger; the real ledger freezes once, at RC1) |
| Spend and timing projected | manager | Section 6; the calendar moves forward (DEC-100, [`forward_calendar.md`](forward_calendar.md)) |

## 4. Plan items done ahead of their day

- **The Opus loophole review (plan: Tue 3 Nov).** Lane S1 did it on 30 Oct, labelled an agent review, because a fresh
  session could not be started while the operator was on Remote Control: [`loophole_review.md`](loophole_review.md). It
  found 4 HIGH, 6 MED and 6 LOW issues. Every fix is on the verifier or runtime side, and the grammar is untouched:
  - LR-1/LR-2: int 131;
  - LR-3/LR-4 (water physics as lock constants, the strictness switches pinned and enforced): int 135;
  - LR-5..LR-11: int 134;
  - LR-15/LR-16: int 135;
  - LR-12 (C) and LR-13 (B): on their branches, to integrate after their checks.
- **The verify-stage31 dry run (plan: Tue 10 Nov).** Lane E ran `verify-stage31 --require-complete --write` on the
  verifier closure (`s31-e/verify-closure` `d65f630c`). It refuses to write for exactly the ten expected reasons: the nine
  strictness switches still lenient and the pending Jackal envelope. Every unsatisfied check has an owner and a date
  (`docs/stage31/gate_dry_run_30oct.md` on `s31-e/verify-closure` `ae434964`).

## 5. Compile disagreements (found at K2's refusal measurement; decided 30 Oct)

In A's K2 refusal sample, one evaluation of 60 failed to compile: the three samples gave three different `hazards` blocks.
At that rate (about 1.7 %), the official 81 would have roughly a 3 in 4 chance of losing at least one evaluation to a
compile error. A's follow-up the same morning (US$0.12):
- **The disagreement is substance, not representation.** The public prompt d8-3 places a pedestrian at x = 5 m without
  a path, so the samples invent different paths. Canonicalising before the vote could not merge them.
- **The vote is otherwise stable.** In an exact replay of all 88 comparable compiles through the production vote (cache
  replay, no provider calls), every disagreement but one was on d8-3, and the remaining one kept its majority. d8-1,
  d9-1..3 and the C, D-fail and MEV compiles were unanimous.
- **A second failure type.** In 20 extra d8-3 compiles, one sample invented an unsupported action, and the compiler let
  that one sample reject the whole task.

Decisions, both before the RC1 freeze:
- **DEC-101:** a rejecting sample gets its repair turn like any other invalid sample, and the task is rejected only when at
  least 2 of the 3 samples still reject.
- **DEC-102:** the compile guide gains a convention for a pedestrian placed without a path. It composes the guide's two
  existing conventions, matches the public truth's shape and adds no new value. It lands only if 30 fresh d8-3 compiles
  agree and the other public prompts stay unanimous.

The vote rule itself (three samples, a field-wise majority, DEC-64) is unchanged.

## 6. Spend and worker time

- **API:** US$15.25 of the US$100 cycle (17 Oct–16 Nov) is spent or reserved, leaving US$84.75. Plan §9 budgets the gate
  week's Opus references, the Haiku calibration, the rehearsal, the official run and the MEV comparison; none of them has
  started.
- **Worker:** the fair worker lock is fully used at about 30 Unity jobs an hour. The queue is the stabiliser sweep, the
  capability 4 D variants, the D-fail and live D units, calibration r3, the class-D set, the Jackal envelope and the live
  C runs. Together that is about 10–11 worker-hours before RC0 (Fri 6, 18:00), well inside the week, so the order follows
  the critical path.

## 7. Operator items

None at K1. The one K1 item, the hash signature, is done (DEC-97). The next operator touchpoints are those in plan §12:
- the RC1 freeze hashes (Sat 7);
- the gate signature (Tue 10);
- any typed deviation that comes up before then.
