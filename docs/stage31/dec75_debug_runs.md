# DEC-75 touchdown onset: the two debug runs (lane D, 29 Oct 2026)

**Question.** Lane E's DEC-75 finds that just before a foot's first reported contact impulse the humanoid's horizontal
momentum changes by up to 0.93 N s per 5 ms step, while the vertical channel is an exact free fall. Is the cause the
logger's momentum definition (sum of mass x linearVelocity per link) or Unity's contact offset (speculative contact)?

**Runs** (one cap 5 job, seed 22, lane B's counted job `stage31-hum-cap5-q22/job.json`, int/stage31 8ff053ce, scratch
branch `scratch/d-dec75`, debug only, nothing integrated). Both runs have `PhysHumanoidV3.auditDebug` on, which writes
the origin-corrected momentum and the mass-weighted COM sum next to the normal column.
(a) default contact offsets (0.01); (b) the same with `contactOffset` = 0.001 on every collider and
`m_DefaultContactOffset` = 0.001 in the project settings. Evidence: `artifacts/stage31-dec75-a-r1` and `-b-r1`
(`humanoid_steps.jsonl` of the hazard episode and of `control/`). Per-step table of every touchdown (6 steps before, the
onset step, 2 after; hazard and control, both runs; 936 rows): `docs/stage31/dec75_touchdown_dp.csv`.

A "touchdown onset" is a step with a reported contact impulse preceded by at least two impulse-free steps (17 and 38
onsets in run (a), 15 and 34 in run (b)). "Flight" steps are impulse-free steps.

## Result

| Quantity: horizontal \|dp\| per 5 ms step (N s) | (a) offset 0.01 hazard / control | (b) offset 0.001 hazard / control |
|---|---|---|
| Impulse-free steps before an onset (k = -6 to -1): median | 0.056 / 0.058 | 0.023 / 0.023 |
| the same: maximum | 0.56 / 0.98 | 0.42 / 0.18 |
| The step just before the first impulse (k = -1): median | 0.106 / 0.096 | 0.025 / 0.028 |
| the same: maximum | 0.56 / 0.69 | 0.34 / 0.18 |

1. **It is not the momentum definition.** The mass-weighted COM sum differentiated twice (positions only, no velocity
   reading) shows the same non-conservation in flight as the sum of m x linearVelocity: in run (a) p99 0.56 and 0.87 N s
   (COM) against 0.56 and 0.69 (velocities). The origin-corrected column (linearVelocity plus omega x offset) is **worse**
   (median 0.12 to 0.18, maximum 1.14 to 1.21 N s): an ArticulationBody link's `linearVelocity` is already the velocity of its centre of
   mass, so that "correction" double counts and should not be used.
2. **The contact offset is the main cause.** With 0.001 the step-before-impulse median falls by about 75 % (0.10 to
   0.025) and the maximum by 40 to 75 %. The mechanism fits speculative contact: inside the contact offset the solver
   already applies a contact (including friction) impulse that the contact-event stream does not report until touch.
3. **Not all of it.** About 0.02 N s per step (median) and tails to 0.2 to 0.4 N s remain with 0.001, and that residue
   is the same size with and without the offset (median 0.023). Something else, about 4 N of horizontal force on average and up to
   about 80 N in a step, acts in flight at the
   resolution of these runs; I did not isolate it (candidates: a speculative contact inside 1 mm, the grasp-free pairs
   between humanoid links that are ignored for contact but still within the offset, the stabiliser's reaction through the
   joint drives). The two runs also do not share a trajectory (the walk is chaotic), so the per-onset numbers are
   distributions, not paired measurements.

## What this means for DEC-75

* The ghost is physical in the sense that the solver does apply a horizontal impulse before the logger reports one; it is
  not a logging error, and re-defining the momentum sum does not remove it.
* Reducing the contact offset to 1 mm cuts it by roughly three quarters at the median but would change every
  articulation result in the project (contact generation, grasp, stability), so it is not a free fix; it is a measurement
  of the cause. Keeping DEC-75's touchdown-onset allowance (the friction cone of the larger of the step's own and the
  next step's impulse) is consistent with these numbers: the largest step in run (a) is 0.98 N s against the 1.1 N s
  seen in lane E's seed 33.
