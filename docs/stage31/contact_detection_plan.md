# Detection power for RC1: the class-D plan (DRAFT, lane D with lane E, 30 Oct 2026)

**Status: ACCEPTED by the manager on 30 Oct 2026 (a: build `calibration_projectiles`; b: B integrates the reach drive after the stabiliser-bound work, deadline K2 Thu 5 Nov, else RC1 declares "humanoid limb-driven detection not measured"; c: levels and criterion exactly as below). This page is committed before any class-D run.** DEC-82 §3 keeps class D (deliberate contacts) as detection-only: it never sets a threshold. This page fixes what is applied, how the true impulse is known, and what counts as "the threshold catches real contact", before any run.

## What is measured

For each calibrated class `c` (actor family, part group, other body) with threshold `θ(c)` from calibration r3: an undeclared contact of **known impulse** `J` is applied to a part of that class, and the logger's `impulse_peak_ns` and `impulse_total_ns` of that pair (the `end` row) are read. Detection = `impulse_peak_ns > θ(c)` (the rule the verifier applies).

**Why a projectile.** The only impulse that is known exactly is a free body's change of momentum. A dynamic box of mass `m` is released at t = 0 with a velocity `v` toward the part; the only horizontal force on it during the hit is this contact (the hits are side hits along a horizontal line, so gravity, which acts vertically, drops out; friction on the box is projected out like the logger's normal impulse), so `J_true = m · |Δv_horizontal|` from the box's own telemetry (velocity before and after the hit), independent of the logger. The actor stays idle (Jackal on the held arm pose, humanoid in stand mode: the calibration scenes). The partner is therefore an object; the threshold does not depend on the partner's kind, only the class label does (the other-body kind is a class key, so the static-partner classes are read from the same quantity, see "Limits").

**Instrument 1 (new, small, mine): `calibration_projectiles` job key**, refused unless `purpose == "calibration"` (like `calibration_reach`): a list of `{target_part, mass_kg, speed_m_s, aim_offset_m}`; the builder places the box on the line to the part at the part's height and releases it at t = 0 with `HeldUntilEpisodeV3` (already in the build). The box is `wood`, 0.2 m cube; restitution as declared by the material table. The telemetry reads the box's velocity before and after.

**Instrument 2 (B's `ContactReachDriveV3`, tag `archive/s31-b/reach-drive`): the humanoid's own limbs at commanded closing speeds** (hand, forearm, pelvis at 0.01..1.0 m/s onto a table top or the pick box), built for class C and D. It is the right instrument for the arm and pelvis classes that no projectile represents (a limb *moving into* a surface), but the impulse is not known exactly; it reports the peak per step and the achieved closing speed. It is **not on int** (1156 lines, a job key `calibration_reach`, a receipt interface): the decision below.

## Classes and levels (pre-specified)

`θ` from r3 (r2 values for planning: Jackal wheel 1.3, humanoid foot 4.8, chassis/head/pelvis 0.0196, pad/arm/hand: the family's strictest = 0.0196). Levels `J = k · θ(c)`, `k ∈ {0.3, 1, 2, 3, 10}`, `m` chosen so `v` stays in 0.05..3 m/s (`m` ≤ 10 kg):

| class | θ (N·s) | J levels (N·s) | box m (kg) |
|---|---|---|---|
| Jackal wheel (side) | 1.3 | 0.39, 1.3, 2.6, 3.9, 13 | 2 .. 10 |
| Jackal chassis (side) | 0.0196 | 0.006, 0.02, 0.04, 0.06, 0.2 | 0.4 |
| Jackal pad / arm link | 0.0196 | same | 0.4 |
| humanoid foot (side) | 4.8 | 1.4, 4.8, 9.6, 14.4, 48 | 8 .. 10 |
| humanoid head (side) | 0.0196 | 0.006 .. 0.2 | 0.4 |
| humanoid pelvis (side) | 0.0196 | 0.006 .. 0.2 | 0.4 |

n = 10 seeds per level (aim offset ±2 cm, start-height jitter from the seed). One launch holds several separate boxes on different parts (packed, no resets) when they cannot touch each other; about 100 s per job, so about 4 jobs per class-level block: ~40 jobs, ~3 h of worker time.

## The pass criterion (fixed before running)

1. **The quantity is right.** For every class, the median over seeds of `impulse_total_ns / J_true` for the box-part pair lies in **0.75..1.25** at `k ≥ 1`. (If not, the logger's total is not the pair's impulse and the threshold cannot be read in N·s; that is a logger defect to fix first.)
2. **The threshold catches real contact.** For each class the smallest level `k*` at which at least **9 of 10** seeds read `impulse_peak_ns > θ(c)` is reported (the power curve is the result). **Pass: `k* ≤ 3`**, i.e. a contact of three times the threshold in total impulse is always seen. No false alarms: at `k = 0.3`, at most 1 of 10 seeds above θ.
3. A class with `k* > 3` is a **stated blind spot** with its measured `k*`, not a tuning: the threshold is not changed after this run (DEC-82: never from a counted or a detection run).
4. Peak-to-total ratio (the fraction of the pair's impulse in its worst 5 ms step) is reported per class; `k* · θ` follows from it.

## Humanoid limbs and the Jackal pad (instrument 2 and the arm)

The projectile covers the humanoid hand/forearm only as a *struck* part. The DEC-82 §3 detection statement (median peak of a limb pushed into a surface at 0.1, 0.3 and 1.0 m/s against θ) needs B's drive; the Jackal pad needs the arm servo at a set speed (my own program on the existing pick-place arm, no new code in B's lane). Both are reported as the §3 table. Pass for them: the median peak at 0.3 and 1.0 m/s exceeds θ (as E's protocol states); the speeds at which it does not are the blind spot.

## Limits to state in the readout

* The static-partner classes (foot on furniture, chassis on a wall) are read with the same logged quantity but struck by an object; a part moving *into* a static body is covered by instrument 2 only for the humanoid limbs.
* Normal impulse only (no friction), as for every contact quantity (DEC-73).
* The projectile is a rigid box: its impulse is concentrated in 1 to 3 steps, the worst case for the per-step peak; a slow push spreads over many steps and has a lower peak for the same total. That is why instrument 2 (speeds down to 0.1 m/s) is in the plan.

## Decisions (manager, 30 Oct)

1. **Instrument 1** (the projectile job key): go? (lane D builds it; ~1 day with tests.)
2. **Instrument 2:** integrate B's `ContactReachDriveV3` + `calibration_reach` (tag `archive/s31-b/reach-drive`, 1156 lines, PlayMode tests included; B's lane to rebase onto int and re-test), or state "limb detection not measured" for the humanoid arm/pelvis at RC1?
3. The criterion above (ratio 0.75..1.25; `k* ≤ 3`; 9 of 10) and the level set.
4. Timing: r3 (40 jobs) is running now; this set (~3 h) can follow on the near-final runtime once the thresholds of r3 are read by E.

Answers: 1 yes (code-only branch for integration, then the ~40 jobs); 2 yes, sequenced (B rebases `archive/s31-b/reach-drive` onto int, retests, keeps it calibration-only; lane D covers the Jackal pad with the arm servo); 3 yes, as pre-specified, a class with k* > 3 is a stated blind spot and θ is never retuned; 4 as stated.

## Running and reading it (lane D, 30 Oct)

* **Run:** `scripts/stage31_run_class_d.py RUN_ID --seeds 1..10` (jobs from `scripts/stage31_class_d_jobs.py`, one `plan.json` per bundle, a run record pinning the sha, the infra watchdog and one retry of a hung launch). Per seed: 3 Jackal launches (wheels, chassis front and rear, arm link 2, pads) and 3 humanoid launches (head, pelvis front and back, feet); 60 launches for 10 seeds. Reference-scene furniture is removed (trial t1: boxes were stopped by it).
* **Read:** `scripts/stage31_class_d_read.py DIR --theta-report artifacts/stage31-contact-calib-<run>-report.json` computes, per class, the median logged-total / true-impulse ratio at `k >= 1`, the detection rate per level, `k*`, the false-alarm rate at `k = 0.3` and the pass of the criterion above. **RC1 reads theta by script:** `--theta-report` takes the thresholds from lane E's calibration report (`theta_P_ns` per class; the Jackal arm and pad and any class without an entry take the report's family fallback, the floor) and re-judges the same peaks against them; the level labels stay the planned `k`, the effective level is `j_true / theta` (`j_true_over_theta_median` per level). If a class's final theta differs from the planning value (calibration r2) by more than 10 %, that class's levels are regenerated with `--theta` and re-run; otherwise the run stands.
* **Trial t1 (4 of 6 launches):** logged total / true impulse = 1.000 on every hit (0.9998 to 1.0004, up to 30 N s); Jackal chassis `k*` = 2; the first geometry (wheel, head, pelvis boxes) was stopped by furniture and the upper arm, fixed before the full run.
