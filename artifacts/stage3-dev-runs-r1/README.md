# Stage 3 dev runs r1: every stage 3 cell on the real Unity worker (S3-B14 to S3-B16)

The first runs of the stage 3 cells end to end: `scripts/stage3_dev_run.py` wires MA's roles
(`runs_v2.ma_roles`), the single-context cells (`runs_v2.single_agent` for S\*, `runs_v2.struct_roles` for
S\*-struct under MA's scheduler), the deterministic scheduler, the Unity executor and evidence of
`runs_v2.unity_exec` (the v2 suite under the worker lock, then E1's `verify_episode`) and the locked model
(Claude Haiku 5.5, DEC-43, behind the monthly spend guard). Development evidence only: development fixtures
(`fixtures/v2/defects/dev-d15-apartment`, the canonical apartment), no campaign data, no preregistered
analysis. The v2 episode captures no frames yet (S3-B30), so every run had `vision=False`.

Each run keeps `summary.json`, the stage 3 run record (`run_record.json`; S\* runs before run 10 have none),
every model call (`calls.jsonl`; S\* runs also `masking_events.jsonl`) and, per candidate, its spec and gate
report. Runs were made at the commit their row names; each fix below was made between runs.

| Run | Cell, track (21 Oct, AEDT) | What happened | Calls | US$ |
|---|---|---|---|---|
| `ma-d15-r1` | MA, R, 16:50 to 18:04 (queued behind the pilot) | Track R, seeded root D15 (the kitchen door narrowed to 0.40 m): the verifier caught it (blocked at t = 0, stuck, no arrival, the named EditMode test). The critic blamed the cart; all three evolution patches failed the shared pre-check, so nothing was left to execute. The gate report carried **no pointer hints**: a narrowed door is shell geometry, not an object | 4 | 0.0179 |
| `ma-d15-r2` | MA, R, 18:10 to 18:16 | After DM3 blocked(0) gained measured pointer hints (`/shell/openings/door_kitchen/width_m`, 0.40 m against 0.72 m), a debug child widened the door to 1.0 m and **passed every hard gate**; selected. Three other proposals still failed the pre-check | 7 | 0.0224 |
| `ma-static-d15-r3` | MA-static, R, 18:23 | All three evolution patches were refused `SPEC_INVALID`: hinge keyframes given a position (the rule is in SceneSpec v2's schema, which evolution was not shown) | 4 | 0.0081 |
| `ma-g-apartment-r4` | MA, G, 18:27 | Track G on the canonical apartment: all three planners failed (a reply that did not parse, a scene the schema refused, invalid JSON). Planners were shown only `scene: object` | 3 | 0.0150 |
| `sstar-d15-r5` | S\*, R, 18:27 | The S\* prompt built from MA's frozen role prompts (03 §6.2): **repaired D15 in one execution** (accepted `submit_final`, 23 turns), after 24 refused patches (no schema in its pinned facts yet) | 23 | 0.0192 |
| `s-structstar-d15-r6` | S\*-struct (S\*'s free loop with pushed bundles), R, 18:33 | One execution passed every gate, then the provider refused every request: the pushed critic bundle had landed between `submit_job`'s tool call and its result. Fixed: a push waits for the turn's tool results | 16 | 0.0094 |
| `ma-g-apartment-r7` | MA, G, 18:38 | Planners and evolution now see SceneSpec v2's schema; all three planners stopped on `max_tokens` (16,384) while thinking. Fixed: planners and S\* turns get 32,768 (DEC-43 amendment) | 3 | 0.0291 |
| `s-structstar-d15-r6b` | S\*-struct (free loop), R, 18:42 | With the push fix and the schema in its pinned facts: **repaired D15 in one execution**, 10 turns, 4 refused patches | 10 | 0.0141 |
| `ma-g-apartment-r7b` | MA, G, 18:48 to 19:03 | All three planners finished; one root ran, two were refused `ID_COLLISION` (typed rejections now, not role failures). Every executed candidate failed only **OB-MOVE** (the planner's cart path misses the robot's corridor); two debug children could not fix it, as the gate result carried no value and no hint. Fixed: obligation results carry their measurement and pointer hints | 8 | 0.0502 |
| `s-structstar-d15-r8` | S\*-struct under MA's scheduler, R, 19:04 to 19:18 | MA's workflow imposed on one context (`runs_v2/struct_roles.py`): the seeded root critiqued, a round-1 debug child repaired D15, rounds 2 and 3 refined it, MA's stop rule ended the run and S\*-struct's own ranking selected; 18 turns, 4 refused proposals (three repeats, one pre-check) | 18 | 0.0271 |
| `s-structstar-g-r9` | S\*-struct under MA's scheduler, G, 19:18 to 19:33 | The three strategy roots asked in one context: two ran, one was refused `ID_COLLISION`. As in run 7b every candidate failed only **OB-MOVE** (the planned carts never meet the robot's corridor: one shuttles at z 3.2 m while the robot drives near z 1 m, the other stays behind the robot's spawn); three debug children, still without obligation hints at this commit, could not fix it | 14 | 0.0388 |
| `sstar-g-r10` | S\*, G, 19:33 to 19:44 | S\* proposes its own root through `validate_patch`'s root form (8 attempts refused `SPEC_INVALID`, fields missing or mistyped); the root failed only OB-MOVE, and the second debug child, after S\* read the gate report and telemetry, **passed every hard gate** and was accepted by `submit_final` (25 turns). The free single context found the mover repair that MA's and S\*-struct's debug children missed in runs 7b and 9 | 25 | 0.0476 |
| `ma-g-apartment-r11` | MA, G, 19:44 to 19:49 (with obligation hints) | All three planner roots were refused before any execution: two `ID_COLLISION` (a zone named `hall` like its room) and one pre-check failure (a motif's shelves 1.3 m off the floor), so the hints were never exercised | 3 | 0.0368 |
| `ma-g-apartment-r12` | MA, G, 19:49 to 19:54 (hints and the obligation sentences) | Again no executable root: one reply that did not parse, one `ID_COLLISION`, one pre-check failure. Five of nine Track G planner roots in runs 7b to 12 named a zone after its room. Fixed after this run: the shared preamble states that every id shares one namespace | 3 | 0.0405 |
| `s-structstar-g-r13` | S\*-struct under MA's scheduler, G, 19:54 to 20:09 (hints and the obligation sentences) | **Both strategy roots passed every hard gate at round 0, OB-MOVE included**: told what the mover obligation requires, the context planned the cart across the robot's corridor. Rounds 1 and 2 refined (two repeats and one pre-check refusal), MA's stop rule ended the run and S\*-struct's own ranking selected; the record recomputes | 16 | 0.0403 |
| `ma-g-apartment-r14` | MA, G, 20:09 to 20:44 (hints, the obligation sentences and the namespace rule) | **All three planner roots valid** (no rejection) and two of them **passed every hard gate at round 0**; the third tipped over and stuck. Two rounds of refinement until the eight-execution cap; the ranker's winner was selected and the record recomputes. The first MA Track G run that executes end to end. This run keeps its model I/O (`io.jsonl`) | 24 | 0.0711 |
| `s-structstar-g-r15` | S\*-struct under MA's scheduler, G, 20:44 to 21:10 (all three fixes) | **All three strategy roots passed every hard gate at round 0**, with no refused proposal; one round of refinement, then MA's stop rule; S\*-struct's own ranking selected and the record recomputes. Model I/O kept | 9 | 0.0455 |

What the runs show for burn-in: every cell runs on the worker, and every stored run record recomputes under
today's checks (S\* runs 5 to 10 predate S\*'s record). Evidence that names what was measured steers the
repair (runs 1 and 2); roles need the schema of what they write (runs 3, 4, 5); a single-context harness must
keep each tool call and its result adjacent (run 6); Claude Haiku 5.5 thinks long before writing a whole scene
(run 7). On Track G the planned movers missed the GoalSpec's mover obligation in every cell (runs 7b, 9, 10):
MA's and S\*-struct's debug children could not repair it while the gate named nothing, and S\*, pulling the
evidence through its tools, did (run 10). Told what each obligation requires, S\*-struct planned roots that
pass every hard gate at round 0 (run 13), and so did MA and S\*-struct once also told that ids share one
namespace (runs 14 and 15), where runs 11 and 12 had no executable root at all. Model spend for runs 1 to 15:
US$0.53.
