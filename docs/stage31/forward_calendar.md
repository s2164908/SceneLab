# Stage 3.1 forward calendar (DEC-100)

**Status: decided by the manager (an AI agent) on Fri 30 Oct 2026 under the operator's goal of 30 Oct ("do not stop or wait until ddl come, always keep progress ahead as much as possible"). The plan's dates (README §8) remain the latest dates; the operator's touchpoints (plan §12) are unchanged except that they may come earlier.**

**Rule:** each step starts as soon as its inputs exist, not on its plan day. The plan's dates (README §8) become the latest
dates. Where a step depends on the operator (the RC1 freeze hashes), the manager asks as soon as the inputs are ready.

## Code freeze (RC0) inputs: everything that changes the Unity build or the counted path

| Input | Owner | State 30 Oct 06:45 | Target |
|---|---|---|---|
| K2 watchdogs | C | **on int (132)** | done |
| DEC-98 parser heal, validate-only | A | int 133 (in the gate) | today |
| Loophole fixes LR-1..11, 15, 16 | S1, E | ints 131, 134, 135 | today |
| LR-12 car policy (the car no longer reads the scene's policy) | C | branch; caps 8/9 numbers-unchanged check | Sat 31 |
| LR-13 gait-override guard | B | branch c6113cc9; tests queued | Sat 31 |
| Stabiliser bound (runtime clamp) | B | sweep running | Sat 31 |
| Calibration projectiles (class D) | D | int 136 (queued) | today |
| Jackal discrete stop command (calibration-only) | S2 | started | Sun 1 |
| Compile vote: canonicalise before the vote, if adopted | A (S1 on standby) | analysis | Sun 1 (decision Sat 31) |
| Output caps (DEC-99, provisional) in the model lock | A | int 137 | today |
| LR-9 `_water_evidence` line | S1 | after int 135 | today |
| Gate-week units | C | branch 19e055d9, rebase on int 133 | Sat 31 |

**RC0 target: Mon 2 Nov 18:00** (plan: Fri 6), with no further slip than Tue 3. RC0 = the code tag, the frozen re-count of
all capabilities on 3 seeds (about 1 worker-hour), and the demo (`stage31 demo`). Nothing that changes the build lands
after it except a typed deviation.

## After RC0 (data only)

| Step | Plan date | Target |
|---|---|---|
| Opus references, τ launches, Haiku calibration (one detached unit, about 4–6 h) | Fri 6 night | the night after RC0 |
| τ, bound and threshold scripts; output caps; envelopes incl. the Jackal; class-D thresholds; memory freeze; leakage audit; RV's blind sealed check | Sat 7 | the day after |
| **RC1** (data PR; the operator signs the freeze hashes; every strictness switch strict) | Sat 7 18:00 | about Wed 4 |
| Rehearsal (81, about 9–12 h) | Sat 7 night | the night of RC1 |
| Readout; one dated amendment (RC2) if needed | Sun 8 | the next day |
| Official run (81) | Sun 8 night | the night after |
| MEV comparison (18 tasks, both arms, 4.5–6 h) | Mon 9 | the next day |
| `verify-stage31 --require-complete` from a clean clone; gate artifact; operator signature or blocking-failures report; release PR | Tue 10 | as soon as the above is done |

The days gained are buffer for an amendment, an infrastructure retry, or a second rehearsal. They are not used to
relax any rule.

## Per lane, in priority order (30 Oct)

- **A:** output caps into the model lock (int 137); live C on int 136; the compile-vote analysis (decision Sat 31); the demo dry run and
  the Opus cap-1 reference dry run (unblocked by int 132); tonight the pre-RC0 reference dry run (C x3 + D x3, all capabilities), which
  doubles as the rehearsal of the RC0 re-count.
- **B:** the stabiliser bound proposal; LR-13 gait-override guard tests, then push; reach-drive (calibration only), then push. All by Sat 31.
- **C:** gate-week units rebased on int 133, then push; LR-12 plus the caps 8/9 numbers-unchanged check; the cap 4 D variants.
- **D:** calibration r3; the class-D generator and runs after int 136.
- **E:** the live D unit on int 136; the MEV-dev trial on the frozen copy; the RC0/RC1 switch-flip list re-dated to this calendar.
- **S1:** LR-9; then on standby for the compile-vote fix if A's analysis calls for code.
- **S2:** the Jackal stopping envelope: pre-registration, the stop command (code in by Sat 31 so it is in RC0), the runs, the lock pin.
- **RV:** the blind sealed check and FP.json for the leakage audit move to the day after RC0 (about Tue 3–Wed 4).
