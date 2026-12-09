# The Jackal's solver iterations as a lever on its reproducibility (S3-B25; the plan's first fallback)

Measured on the Linux worker on 2026-10-18 (17:59 to 19:00 local time, under the worker lock) by the E2 lane, an AI agent session, on the apartment canonical fixture: fresh launches of branch
`ws-b/jackal-solver` (commit `c5a8ac6`: the merged Jackal head plus a trial option, `-sceneLabJackalSolver N`, passed by `scripts/unity_v2_suite.py --jackal-solver N`, which sets the Jackal articulation's
`solverIterations` and `solverVelocityIterations` both to N; the head uses 20; the branch is not merged). The first episode of each launch, compared as in `../jackal-reproducibility-r1/`.

| N (both counts) | Launches | PlayMode tests | Max planar difference of a pair | In the pre-roll | Max yaw difference | Arrival | Identical pairs |
|---|---|---|---|---|---|---|---|
| 20 (the head; `../jackal-reproducibility-r1/`, five launches, ten pairs) | 5 | 11 of 11 | up to 67 mm | up to 21 mm | up to 5.7 degrees | 6.74 to 6.84 s | none |
| 4 | 2 | **T4 and the follower fail** | 2,259 mm | 7.6 mm | 6.3 degrees | 7.6 s and never | none |
| 60 | 2 | **T4 fails** | 24.6 mm | 1.8 mm | 1.6 degrees | 6.62 and 6.64 s | none |
| **150** | 5 (ten pairs) | 11 of 11 | **24.3 mm** | **0.2 mm** | 3.6 degrees | **6.60 s in all five** | **one pair, bit-identical in all 1,601 rows** |
| **400** | 3 (three pairs) | 11 of 11 | **7.6 mm** | 0.2 mm | **1.1 degrees** | 6.60 to 6.62 s | none |

**Reading.** More solver iterations shrink the spread a lot without making it vanish. At 150 the pre-roll scatter falls from up to 21 mm to 0.2 mm, the planar spread of a pair from up to 67 mm to at most 24 mm, the arrival spread
from 0.10 s to none, and one pair of launches is identical to the last digit; at 400 the planar spread is at most 7.6 mm and the yaw 1.1 degrees (three launches only). Through E1's `verify_episode` (`gate_spread_solver150.json`,
`gate_spread_solver400.json`): no gate outcome flips; `H.dyn_arrival` spreads by 0.02 s at 150 (0.08 s at 20, `../jackal-reproducibility-r1/gate_spread_five_launches.json`), `H.dyn_tipover` spreads by 2.5 degrees at 150 and by 0.14 degrees at 400
(threshold 45). Below 60 the drive tests break (T4's turn, the follower), as expected of an under-converged friction solve. What remains is the engine's random first step, which the follower amplifies (a start difference of
0.2 mm in the pre-roll is 7 to 24 mm by t = 30). The cost is negligible: an episode takes 1.8 s of wall time at 20, 2.0 s at 150 and 2.2 s at 400.

**Decision for the manager and the operator.** Raising `JackalBody.SolverIterations` and `SolverVelocityIterations` from 20 to 150 (or 400) is a template constant, not a runtime-lock pin: it shrinks tau by about three times (nine times in the
pre-roll) and costs nothing measurable; it does not give bit-equality, so T4's amended wording (identical within a launch for a kinematic robot, within tau across fresh launches for the articulation Jackal) stands, with a smaller tau. The
change itself, the one-line template edit to 150, is made in the follow-up PR that carries this README, with its own five-launch evidence at the final head (`../jackal-solver-r2/`).

Files: `solver_trials.json` (per setting: the runs, every pair with the per-column maximum difference, the first divergent step and column, the rows equal; the maxima over the pairs), `gate_spread_solver*.json`, `runs/<run>/summary.json`.
