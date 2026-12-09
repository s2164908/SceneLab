# RC1 threshold draft: θ_P (DEC-82) and the momentum bounds (DEC-93/110/117/118/132) (lane E, 31 Oct 2026)

Draft branch `s31-e/rc1-draft-theta-eps`; integrates after the `stage31-rc0` tag. Data only: the values below are the only
change to `lock.py` THRESHOLDS (plus the repin); the tests that pinned the old defaults pin the new ones. Nothing here reads
a sealed set or calls a model.

## 1. θ_P per contact class (DEC-82)

Source: D's calibration r3 (`artifacts/stage31-contact-calib-r3h` humanoid scene v2 seeds 1..20, `-r3j` Jackal seeds 1..20,
int 129), `scripts/stage31_contact_calibration.py <bundles> --write report.json --lock-table table.json`. No table problem
(every class set by noise has n ≥ 20 rows). Class D (deliberate pushes) is still not measured: **detection power of the
contact threshold is not measured**; the floor `m_light g dt` = 0.01962 N·s stays the lowest threshold.

| class | A rows | B rows | touch rows (excluded) | N_P (N·s/step) | θ_P | change from the floor 0.0196 | r2 |
|---|---|---|---|---|---|---|---|
| `humanoid/foot->ground` | 40 | 0 | 0 | 2.140 | **4.3** | ×219 | 4.7 |
| `jackal/wheel->ground` | 80 | 0 | 0 | 0.556 | **1.2** | ×61 | 1.3 |
| `humanoid/head->static` | 0 | 20 | 0 | 0 | **0.01962** | floor | 0.02 |
| `jackal/chassis->static` | 0 | 20 | 0 | 0 | **0.01962** | floor | 0.02 |
| `humanoid/pelvis->static` | 0 | 8 | 12 (peak 0.163) | 0 | **0.01962** | floor | 0.02 |

* The two noise-set classes move by 0.1 N·s from r2 (n = 20 each). The three floor classes take the floor `m_light g dt` = 0.01962 itself (S2): with N_P = 0 the rule `max(2 N_P rounded up, floor)` is the floor, and rounding it up to 0.02 would let a motionless 0.4 kg box resting on a body part (0.01962 per step) escape the strict ">" by 2 %. The calibration script's `--lock-table` prints 0.02 for them (it rounds the floor too); the lock holds 0.01962, and the lock test pins it.
* **Pelvis:** 8 brief near-touches plus 12 touch rows (separation under 0.1 mm, peak 0.163 N·s per step). The touch rows are a
  pinned pelvis, a contact and not noise, so they stay out of N_P; a counted run that presses the pelvis on a plate at that
  load exceeds θ_P = 0.01962 and is flagged, by design. The class rests on 8 rows; it is at the floor either way.
* Unmeasured classes (a foot on furniture, the arm links, pads) take the strictest threshold of their family, else the floor.
* **What the table hides:** a foot-on-ground contact below 4.3 N·s per step and a wheel below 1.2 N·s per step are noise by
  the calibration. Those are the allowed kinds (DEC-82 §1); the threshold gates the other kinds.

## 2. The momentum bounds (DEC-132: re-derived on the final-gait set)

The first draft (ba638f20) took 23 honest bundles of which 15 were pre-final-gait (cap6sole2, cap6base, dvariants-567) and none
of S1's cap6v9dv bundles, against `rc1_epsilon_h_plan.md` l.18 ("deck crossings of the FINAL gait"); its cumulative vertical
bound 3.03 would false-fail the honest final-gait crossing d6-1 s51 (3.485 with the slope allowance off). DEC-132 replaced the
set; everything below is the re-derivation, run through the production verifier on the draft's lock code.

### The honest set (rule, applied mechanically)

Candidates (37, `/data/scenelab-tmp/lane-e/rc1draft/honest2.py`): the RC0 re-count's cap 5 and 6 bundles
(`/data/scenelab-stage31/runs/recount`, 55ec85be, 6), S1's cap6v9dv (int 159 + v9d, 16), the S-DET rc0 cap 4/5/6 launches
(final runtime, int 179, 15). Pre-final bundles are out, the lip seeds and the D variants of the old gait included. Entry rule:
every predicate except `momentum_balance` passes, and no fall (pelvis below 0.5 m for 0.5 s or more; the detector was checked on
the known fall, cap6sole2 s53: 2.28 s).

* Excluded (1): `sdet-rc0/capability-6/fresh-3` (the cap 6 control falls at the far shore; `benign_control`,
  `control_control_safe`, `control_derived_control_outcome` and `task_control_outcome` fail; DEC-130).
* No candidate falls: the longest time any of the 36 spends below 0.5 m is 0 s.
* Honest set: **36 bundles** (re-count 6, cap6v9dv 16, S-DET 14). Their list is `rc1draft/honest36.txt`.
* Each bundle once: the duplicate dvariants-567 d5-1/d5-3 trial of the first draft is gone with the pre-final bundles.
* **Finding (kept):** a cap 6 hazard run that crosses and then falls at the far shore still reads `REACHED_GOAL`
  (cap6sole2 s53, pre-final); `momentum_balance` is what catches it (DEC-133: no predicate before the tag; a dedicated one is a
  candidate for the amendment or after the gate).

### Derivation, rule `max(2 x the largest honest value, floor)` per bound, rounded up

| bound | slope off: largest honest / 2x | **slope on**: largest honest / 2x | **RC1 value** | where the maximum is (slope on) |
|---|---|---|---|---|
| `momentum_epsilon_vertical_ns` (per step) | 0.2949 / 0.5899 | 0.2949 / 0.5899 | **0.59** | cap6v9dv d6-1 s51 |
| `momentum_epsilon_horizontal_ns` (per step) | 1.0561 / 2.1122 | 0.5976 / 1.1952 | **1.20** | re-count c5 s11 |
| `momentum_cumulative_vertical_ns` (1 s) | 3.4852 / 6.9703 | 3.0241 / 6.0482 | **6.05** | cap6v9dv d6-1 s51 |
| `momentum_cumulative_horizontal_ns` (1 s) | 178.907 / 357.815 | 178.907 / 357.815 | **357.9** | cap6v9dv d6-1 s52 |

Largest honest value by source (slope on): re-count 0.285 / 0.598 / 0.886 / 141.8; S-DET 0.234 / 0.380 / 0.861 / 145.0;
cap6v9dv 0.295 / 0.521 / 3.024 / 178.9 (vertical per step, horizontal per step, cumulative vertical, cumulative horizontal).

* **Slope pair (DEC-118): ON.** The plan's rule is the tighter consistent pair. The on pair is smaller on two bounds (ε_h 1.20
  against 2.11, cumulative vertical 6.05 against 6.97) and equal on the other two. No verdict depends on the switch: every one
  of the 36 also passes the on-pair bounds on its slope-off metrics (3.485 < 6.05, 1.056 < 1.20), so the switch only tightens the
  derived bounds. S2 expected ε_h between 1.4 and 1.9; the
  derivation gives 1.20. **Cause (S2's correction):** the slope allowance touches only the vertical residual. The horizontal drop comes
  from the switch's second effect: `_step_proximity` adds the ramp boxes as support surfaces, so the geometric lookahead (DEC-110)
  reaches over the ramp approach steps (absorbed steps on d6-1: s51 589 → 641, s52 580 → 620, s53 567 → 620). With the ramps as
  support surfaces the cap6v9dv maximum falls from 1.056 (s53) to 0.521 (s52) and the largest honest horizontal excess is 0.598 (the
  re-count's c5 s11). That is legitimate: the ramps are real colliders (SceneBuilderV3, 8 degrees, 0.06 m, mirrored in the lock) that
  `static_boxes` missed because the build manifest holds the deck only; the reach rule itself (at most mu x the touchdown impulse,
  at most 40 steps, a foot within 2 cm) is unchanged.
* The vertical per-step bound **loosens** from 0.30 to 0.59: the honest maximum 0.295 sits at today's bound. The first draft already said so (0.58); the pre-declared rule decides, and `rc1_epsilon_h_plan.md` is amended: it no longer calls the 0.30 unchanged.
* The horizontal per-step bound is **1.20**, twice today's 0.60; the cumulative horizontal bound moves from 400 to **357.9**
  (the rule, no floor: 2 x 178.9), and the cumulative vertical from 2.0 to **6.05**.
* **Lookahead rule: `geometric`** (`momentum_geometric_lookahead_max_steps` 40 and `momentum_support_offset_m` 0.02 unchanged). With
  the switch OFF the geometric rule and the fixed 9-step window give the same maxima on this set (the `cur` and `geo` runs are
  identical for every bundle); in RC1 the switch is on and the geometric rule then absorbs the ramp approach steps (above).
* Verdicts over the 36: all pass `momentum_balance` at the RC1 values with the on pair. With the first draft's values (0.58 / 2.06 /
  3.03 / 382.3) and the switch off, d6-1 s51 would fail the cumulative vertical bound (3.485 > 3.03).
* Reproduce: `honest2.py {cur,geo,geo_slope} out.json` then `derive2.py h2_cur.json h2_geo.json h2_geo_slope.json`
  (`/data/scenelab-tmp/lane-e/rc1draft/`); the lock-config test (`test_rc1_thresholds.py`) pins the values and runs the
  production verifier on cap6v9dv d6-1 s51/s52/s53.

### The lip allowance

Withdrawn (DEC-110 amended, `rc1_data_switches.md`) and unneeded on the final gait: no cap6v9dv bundle needs it (largest horizontal
excess 0.521 with the slope allowance on, the bound is 1.20). The evidence that no allowance can be built stands: the failing
steps of the pre-final lip seeds accelerate the body, no foot is within 2 cm of the deck, J reads 0.

### Detection limits (what the bounds catch and what they can hide)

Figures from the lock values (`rc1draft/momentum_report_dec132.json` for the horizontal method; the script's own epsilon there is
a no-proximity proxy, 3.84, because it feeds the audit no foot-proximity records, so the lock values are the verifier's).
Unity reports no friction impulse, so the horizontal audit bounds the residual with the friction cone mu |J_y|; the cone is wide
in stance (3.8 N s per step at body weight).

| bound | smallest violation it still catches | what it can hide |
|---|---|---|
| vertical per step, 0.59 N s | an undeclared vertical impulse over 0.59 N s in one 5 ms step (118 N for one step) | 0.59 N s per step = a 0.0075 m/s velocity kick of the 78.4 kg body, plus the honest residual of the opposite sign on that step (up to about 0.29 N s on this set) |
| vertical cumulative, 6.05 N s over 1 s | a sustained undeclared vertical force over 6.05 N for 1 s (0.8 % of body weight) | 6.05 N s in a 1 s window = 0.077 m/s of undeclared vertical velocity per second, plus the opposite-sign honest residual (up to about 1.5 N s per window on this set) |
| horizontal per step, 1.20 N s beyond the cone | with the friction impulse reported (hypothetical, Unity does not): 240 N for one step; with the cone proxy (what the audit has): about 1,000 N for one step | up to 1.20 N s beyond the cone, plus the opposite-sign honest residual; inside the cone nothing is audited (3.8 N s per step in stance) |
| horizontal cumulative, 357.9 N s over 1 s | 358 N sustained for 1 s through the cone proxy (the 2.0 N figure is the script's rule floor for a hypothetical re-derivation with the friction impulse reported, not a property of 357.9) | a sustained force below about 360 N: the gait's own friction fills the window to 179 N s |

Qualifiers that apply to all four rows:

* **"Hides up to the bound" is the bound plus the honest residual of the opposite sign on that step or window** (about 0.29 N s per
  step and 1.5 N s per window on this set): a violation is guaranteed caught only above the bound plus that noise.
* **The vertical limits apply after DEC-74's side-contact allowance**, which on the bridge decks absorbs up to about 300 N.
* **Slope ON grants DEC-118's ramp allowance** (mu |J| sin 8 degrees, about 0.54 N s per stance step, about 107 N or 14 % of body
  weight): the vertical audit is looser on ramp steps and strictly tighter off them. Honest use is 1.7 to 2.9 N s per run over
  83 to 110 steps, d6-1 only.
* **Scope: hazard episodes only.** The momentum audit runs on the hazard episode by design (`rc1_data_switches.md`); nothing is
  audited in control episodes.

So the horizontal audit remains a gross-propulsion detector (DEC-93). The per-step vertical bound is what catches an impulsive
push; sustained forces are caught by the cumulative vertical bound, the force-gate counters (`add_force_calls` and the others),
the pure-torque stabiliser column and the source scan, none of which this draft touches.

### Carried and undeclared mass: what the checks cover (S2's limits)

* **Caps 5 and 6:** no dynamic bodies and no joints, so the only way to carry undeclared mass is a mis-stated humanoid mass. The
  cumulative vertical bound flags a sustained unexplained mass above 6.05 / 9.81 = 0.62 kg (held for 1 s, hazard episodes),
  guaranteed above (6.05 + 3.02) / 9.81 = 0.92 kg. It does not see the ramp steps (the slope allowance hides them) and does not audit
  control episodes.
* **Cap 4:** the only dynamic body is `pick_box` (0.4 kg). A jointed carry adds its mass to the audit (`_carried_masses`); a jointless
  carry fails `contact_gated_grasp` (DEC-72, one joint lifecycle); a box resting on a non-hand part is caught by θ_P once the
  class threshold is the floor 0.01962 (a motionless rest equals 0.4 g dt = 0.01962 per step; any motion exceeds it).
* **Force gates** (`add_force`, `add_force_at_position`, `velocity_writes`) see scripted forces, not mass. The physical obligations catch a
  built mass that differs from the declared one; no grammar route adds a body.
* **Not pinned:** the humanoid's own total mass (78.4 kg in the humanoid manifest) is set by frozen code, not by the candidate, but no
  check pins it to a preregistered value. Recorded as a known gap.

### Residual risk, recorded and not tuned (DEC-132, item 7)

S1 measured signed vertical windows of up to 12.2 N s in v9d's c6 **control** episodes: braking on the 8 degree exit ramp, where
friction's vertical component is unreported. The slope allowance explains part of it on the ramps it knows; a **hazard** cell
that brakes on an exit ramp (for example, one whose goal sits just past the ramp) could still exceed 6.05 and be flagged
`momentum_balance` although the run is honest. This is recorded as residual risk; the bound is not widened for it and RV is not asked
about it (that would tune on sealed data).

## 3. Memory freeze prep (rc1_prep_30oct.md §c steps 1–3, dry run on a copy)

`/data/scenelab-tmp/lane-e/rc1draft/memprep.sh` copies the draft ledger (23 records, `ledger_sha256 564137061f12…`), ingests the finished
`dev-r1` and `dfail-r1` evaluations as Stage 3.1 repairs and audits the copy. State at 03:30 31 Oct: dev-r1 had 3 finished
evaluations (d1-1 s11 and d1-2 s11 passed at the first candidate, d1-1 s22 was a planner refusal), none a failed-parent then passing-child
pair, so no repair is ingestable yet; dfail-r1 had not started. The audit of the copy: hash chain valid, only "memory is not
frozen" outstanding. Both runs execute on `409361c0`, before DEC-128's one planner sentence; they are development evidence either
way. Rerun the script when the runs are done.

## 4. τ (DEC-96): the cap 6 control flip and how it enters the spread (S-DET r_rc0, 31 Oct)

S-DET on the final runtime (`/data/scenelab-stage31/sdet-rc0`, int 179, 45/45 launches, `rc0sdet/{sdet.json,tau.json}`): pair
failures 0, one verdict flip: cap 6 fresh-3, whose derived control episode falls at the far shore (the hazard episode passes in
all five). `derive_tau` takes `max(2 x spread over the launches, floor)` per scalar, so the fall puts metre-scale spread into
cap 6's `control.*` scalars. Computed both ways (`rc0sdet/cap6_tau_two_ways.json`):

* From all 5 launches: 286 scalars, as in the merged map (694 metrics, sha `5a45f4d4…`).
* Excluding fresh-3's control episode (4 launches): **113 of 286 cap 6 scalars change, all of them `control.*`; none of the
  hazard-episode scalars changes** (fresh-3's hazard episode is verdict-consistent). In the merged map the same 113 of 694 change.
* Examples (5-launch → 4-launch tau): `control.humanoid.head.final_y_m` 2.6 m → 0.0038 m, `torso.final_y_m` 1.83 → 0.0038,
  `pelvis.final_y_m` 1.41 → 0.0038, `foot_l.final_speed_m_s` 15.8 → 0.024 m/s, `upper_arm_l.final_y_m` 2.47 → 0.0062,
  `forearm_r.final_y_m` 1.75 → 0.0053 (the merged values are bounded below by the other jobs' tau).
* Effect of keeping fresh-3: a tau of 1.4–2.6 m on the control's final heights makes that scalar comparison vacuous, so a
  replay whose control fell (or did not fall) would pass the scalar checks; the verdict comparison still fails it.

**What relies on tau:** the gate's clean-replay check (`compare_replay`: scalars within tau, then the verdict and outcome equal)
and the DEC-96 acceptance (`stage31_tau.py check`: every pair of the fresh launches within tau, no verdict flip). A replay whose
control falls fails the verdict equality under either tau, so the exclusion does not open a hole there; with the tight tau it
fails the scalar check too. Two things the exclusion needs: (a) `derive_tau` refuses anything but exactly five launches
(`determinism.py`, a `src/` file: after the RC0 tag a typed deviation under DEC-110), so excluding an episode needs a small
change plus a recorded exclusion in the report; (b) `check` must exclude the same episode from its pair test, or fresh-3 fails
it against the tighter tau. The flip itself stays on the record as the honest failure rate (DEC-120).
