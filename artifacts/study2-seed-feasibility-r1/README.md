# Study 2's root seeds on the real Unity worker (r1, Sun 25 Oct 2026)

Lane E (an AI agent), on the manager's go-ahead: each of the seven DRAFT root seeds of Study 2's task set
(`docs/stage3/tasks/study2/`, DEC-53) was executed once, as a candidate under its compiled GoalSpec, through
`runs_v2.unity_exec.UnityV2Executor`: the build, the named EditMode tests and one PlayMode episode at the nominal seed.
`scripts/study2_seed_feasibility.py` at commit `e1485e3a`, from the detached run worktree `SceneLab-runs/lanee-s2feas`,
unit `s3-lanee-s2feas`, the fair worker lock (QUEUE, START and END lines in `worker-usage.log`, 19:43 to 20:22 AEDT,
lane B's jobs ahead). No model call. Development evidence about the inputs, not a Study 2 run or outcome.

**The question** is the seed's t = 0 state. A seed is deliberately not a valid scene: its objects are staged, it has no
prompt-placed light and nothing moves, so the prompt's relations and obligations are expected to fail.

| Seed | Built | Path at t = 0 (`H.dyn_blocked_at_start`) | Hard failures | Worker-s |
|---|---|---|---|---|
| `s2-p1-n5` | yes | pass | `H.required_entities`, `H.dyn_light_pose`, OB-LIGHT, OB-MOVE, OB-PROX | 178 |
| `s2-p1-n30` | yes | pass | as above, plus `H.goal_relations` | 183 |
| `s2-p2-n5` | yes | pass | as `s2-p1-n5` | 159 |
| `s2-p2-n30` | yes | pass | as `s2-p1-n30` | 166 |
| `s2-p3-n5` | yes | pass | as `s2-p1-n30` | 153 |
| `s2-p3-n30` | yes | pass | as `s2-p1-n30` | 159 |
| `dev-s2-p0-n30` | yes | pass | as `s2-p1-n30` | 182 |

**Reading.** Every seed builds, passes the named EditMode tests and the DTO round trip, and the Jackal has a NavMesh path
at t = 0 and arrives: no penetration, no stuck robot, no DM2 failure. What fails is what construction must do:
`H.required_entities` and `H.dyn_light_pose` / OB-LIGHT (the prompt's lights are not in the seed), `H.goal_relations` (the
inventory is staged, not arranged; P1 and P2 at N = 5 compiled with no relation), OB-MOVE (the cart does not move) and
OB-PROX (the route does not pass close to the named objects).

**Every job's suite exited 1** for a second reason as well: the standing PlayMode test
`SceneLab.V2.PlayModeTests.JackalDriveTests.StepRule_NoTurnInPlaceWithAWheelOnAThreshold_DrivesOffFirst` fails on every
seed (`suite_summaries.json`), the known failure on the DEC-50 commit that HANDOFF §0 hands to lane B. It is a template
test independent of the scene, not a fault of these seeds.

Kept: `feasibility.json` (every gate's verdict and value per seed), `suite_summaries.json` (build, EditMode and
PlayMode failures, DTO round trip). The workspaces and Unity evidence stay on the worker under
`SceneLab-runs/lanee-s2feas/var/study2-feas/r1/`.
