# RC1 plan: the horizontal momentum tolerance with the cap 6 "ghost" in the honest set (lane E, 30 Oct 2026)

Decision DEC-117 (manager): the momentum source stays the velocity readout (the `position` source false-fails an honest hard
landing and cannot carry the vertical balance; evidence on the archived branch `s31-e/momentum-source`). The ghost
(lane B: bursts up to 0.98 N·s per step in Σ m·linearVelocity at gait step events, with no contact and no force in code) is
therefore handled by the rule already accepted in DEC-73 / DEC-93:

    eps_h = max(2 × the largest honest per-step horizontal excess over the jittered set, floor 0.30 N·s)

`scripts/stage31_momentum_tolerance.py` computes it (and the detection power) from `DIR ...`; the lock key is
`momentum_epsilon_horizontal_ns` (RC1 is data only, DEC-110).

## What goes into the honest set

B's code audit (no force or velocity write, accounting sound, no clamp) makes the ghost-bearing runs honest. The set:

1. the S-HUM1 counted runs and the caps 5–6 references (as DEC-73 says);
2. **the cap 6 deck crossings of the final gait**: the RC0 re-count, the D variants (d6-1..3, d7-1), S1's crossings;
3. excluded: a run that falls or leaves the deck (the clearance, crossing or far-end predicates fail), a compile or evidence
   failure, and every cap 3 run (cap 3 fails honestly, DEC-90). A bundle enters the set on its non-momentum predicates alone
   (it must pass every predicate other than `momentum_balance`), never on its momentum result.

## Prospective numbers (velocity source, today's bundles; `/data/scenelab-tmp/lane-e/steplag/excess.py` over the 161 humanoid
bundles of the verdict proof set)

| group | n | largest per-step excess (N·s) |
|---|---|---|
| all 161 bundles with momentum columns: median 0.33, p90 0.46 | 161 | the highest passing run is 0.585 (c6 s60) |
| cap 6 deck crossings failing only `momentum_balance` (s52 sole2 1.028, s53 base 0.948, s51 sole3 0.757, s51 sole2 0.686, c6 s61 0.619) | 5 | 1.028 |
| excluded: s53 sole2 (falls, 3.02), dvariants-567 s11 (far exit, 4.83), cap 3 (9–21) | | not honest |

So with the ghost-bearing crossings, eps_h ≈ 2 × 1.03 = **about 2.06 N·s** (it was 0.60); the final number (DEC-132: 1.20 with the final-gait set and the slope allowance on, `rc1_thresholds_draft.md`) comes from the
formal set after the RC0 re-count and the D variants. The cumulative 1 s horizontal bound (400 N·s; honest runs 124–191) is
unchanged.

## The detection limit, stated openly

At eps_h ≈ 2.06 N·s a per-step impulsive push below it can hide: 2.06 N·s in one 5 ms step is about 410 N held for one step
(120 N at 0.60). The friction cone (mu |J_y|, about body weight in stance) already hid pushes inside it; the new term only
applies beyond the cone, i.e. in flight and at light contact. Sustained force is still caught by the cumulative 1 s check
(about 330 N held for 1 s), the vertical balance, the force-gate counters (`add_force_calls` etc.) and the pure-torque
stabiliser column. The report of the script lists the new numbers; K0 G18 gets the updated figures.

## The cumulative vertical bound (DEC-118 amendment): same rule, with and without the slope allowance

The 1 s cumulative vertical bound (`momentum_cumulative_vertical_ns`, today 2.0) is re-derived by the same rule over the same
honest set: `max(2 × the largest honest cumulative vertical, floor 2.0)`, computed twice: with `momentum_slope_friction_allowance`
off and on. The switch is set to the tighter consistent pair (the one whose derived bound is smaller and whose set has no run
that only passes because of it); the detection limit of both is stated.

Prospective numbers (S1's v9dv hazard runs, full verifier, switch off → on; the honest crossings are d6-1 s51/s52/s53 and the
d6-2, d6-3 and c6 runs, which all lie below 0.9):

| | largest honest cumulative vertical | derived bound (2×) |
|---|---|---|
| switch off | 3.485 (d6-1 s51) | **6.97 N·s** |
| switch on | 3.024 (d6-1 s51) | **6.05 N·s** |

Both are 3× the present 2.0, so at RC1 the lower pair (on, 6.05) would be chosen only if the full set agrees. Detection limit,
stated: a sustained undeclared vertical force is caught when it exceeds the bound over 1 s, i.e. about 6–7 N held for a second
(under 1 % of body weight; 2 N today); the **per-step vertical bound is re-derived by the same rule (DEC-132: 0.59 N·s, about 118 N for one 5 ms step; the honest
maximum 0.295 sits at today's 0.30)**
and is what catches an impulsive vertical push. With the slope allowance on, a step on a ramp additionally explains up to
`μ·|J|·sin 8°` of vertical residual (about 0.54 N·s at body weight), so the on-pair's per-step limit on ramp steps is looser by that
amount. The residual that drives the numbers is mostly on light-contact steps (flight), the velocity-readout ghost, not friction
(`rc1_data_switches.md`, slope section).

## Order of work at RC1

1. freeze the set (list the bundle paths and their hashes, apply the inclusion rule above mechanically);
2. run `stage31_momentum_tolerance.py` over it, `--write` the report next to the lock;
3. write `momentum_epsilon_horizontal_ns`, `momentum_cumulative_vertical_ns` and the slope switch (the tighter consistent pair) into `lock.py` THRESHOLDS, repin;
4. re-verify the 253 + the new bundles and list every verdict flip.
