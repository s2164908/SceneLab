# Study 3 dry runs r1: the 3a arms on dev needs, 3b on the real Unity worker (S3-B37)

Development evidence only. These runs use the four development needs (`docs/stage3/study3/dev_needs_3a.json`),
never the 40 study needs, and the draft reference scenes' GoalSpecs. Nothing here is study data or a preregistered
analysis, and no outcome of a study arm is read from it. Every call is Claude Haiku 5.5 (DEC-43) behind the monthly
spend guard, with every call logged (`calls.jsonl`) and its model I/O kept (`io.jsonl`).

## 3a-r1: three arms on four dev needs (22 Oct, 10:30 to 10:33 AEDT, commit e1f4b5e)

`scripts/study3_dev_run.py 3a`. Four needs × three arms = 12 proposals (`proposals.jsonl`), the blinded cards
(`cards.jsonl`) with their key kept apart (`key.json`) and `summary.json`. The grounded arm's source tools made
read-only GETs to the allowlisted hosts only (Poly Haven, Kenney, GitHub, OpenUPM, Creative Commons); no request
went to the Unity Asset Store or any other host. **34 calls, 257k input and 37k output tokens, US$0.033.**

| Need | none | cite | grounded (Scout, then Surveyor) |
|---|---|---|---|
| `dev-a01` bar stool | abstained | 1 draft (a Kenney kit page; no dimensions or polycount) | 2 Poly Haven drafts citing 4 and 3 retrievals (8 retrievals). The Surveyor's reply added a field the schema forbids (`licence_retrieval_id_note`), so the survey is `unparsed` and the Scout's drafts stand (rule 1 of the design judgments) |
| `dev-a02` concrete floor texture | 2 suggestions (one ambientCG id given "from memory") | 1 Poly Haven draft | 3 Poly Haven drafts (13 retrievals); the Surveyor confirmed 2 and rejected 1 ("not plain": worn, cracked tags), and fetched the CC0 legal code as the licence text |
| `dev-y01` garden wheelbarrow | abstained | abstained | abstained after 8 retrievals (Poly Haven, GitHub, OpenUPM; one guessed Kenney slug returned 404) |
| `dev-y02` rigged animated horse | 1 suggestion: a Quaternius pack (Tier 3 under 05 §6.1) | abstained | abstained after 8 retrievals |

What the run showed, and what changed before it:

- **Poly Haven's dimension list is width, depth, height** (Blender z-up), checked against the four admitted Poly
  Haven assets (`ArmChair_01` lists 848, 766, 1065 mm and is 1.065 m tall). In a one-need smoke run before r1,
  the tool described the list as x, y, z, and the Surveyor rejected two correct stools as lying on their side.
  The tools now label the values width, depth and height. The smoke run was not kept.
- **Strict replies.** The Surveyor's extra field is refused, as every role's reply is refused under the project's
  `extra="forbid"`. No arm gets a repair turn, so all three arms have the same single chance at a well-formed
  reply.
- The tool-free `none` arm volunteered a Tier 3 source as suitable once; the grounded arm stayed on the allowlisted
  sources. This is development behaviour on four needs, not a Study 3a result.
- The cards keep each arm's claim format: the `none` arm's free-text suggestions look different from drafts, so
  the checkers may infer that arm. This is a known limit of the blinding.

## 3b dev runs: three arms × two MA planner roots, one execution each (22 Oct, commit b4a05e2)

`scripts/study3_dev_run.py 3b` ran on the real Unity worker under the worker lock. The job was the unit
`s3b37-r2` from a detached run worktree, and it yielded to the lanes queued when each job arrived. Each family
used one development prompt with its draft reference GoalSpec (`catalogue/<family>/reference/goal.json`) and
the pool as committed at b4a05e2. The yard pool was `ad3d19e7…`, the apartment pool `3866d49c…` (290
fragments). The later carrier fix (528b87c) changes only the records' carrier spots and drops one apartment
fragment.

Per run the directory holds `summary.json`, one build record per root (`builds.jsonl`), the calls, the model
I/O and each executed candidate's spec and gate report. Static validity means the shared validator, then the
static and obligation-t0 hard gates of the execution. Dynamic validity means every hard gate.

| Run | Arm | Root 0 | Root 1 |
|---|---|---|---|
| `3b-yard-r1` (11:27 to 11:47 AEDT, 6 calls, US$0.084) | EX-none | built; static valid; failed `H.dyn_arrival`, `H.dyn_stuck` | no root (the reply was not valid JSON) |
| | EX-rand (4 exemplars) | built; static and dynamic valid | built; static valid; failed `H.dyn_arrival` |
| | EX-ret (4 exemplars) | built; static and dynamic valid | no root (the reply was not valid JSON) |
| `3b-apartment-r1` (11:47 to 12:17, 6 calls, US$0.080) | EX-none | built; static and dynamic valid | built; static and dynamic valid |
| | EX-rand | built; static and dynamic valid | built; static valid; failed `H.dyn_robot_penetration` |
| | EX-ret | refused `UNKNOWN_ASSET`: the planner listed the robot prefab ids in `provenance.asset_ids`, which takes catalogue ids only | no root (the reply was not valid JSON) |

No output hit the contamination canary, and no root was a near-duplicate of a pool fragment: the nearest
layout distances were 0.42 to 0.51, against the 0.1 threshold. The three replies that were not valid JSON
ended on `end_turn`, not `max_tokens`. This is the parse failure Study 1's planners also show, and as there it
is recorded, not retried. These are two prompts, one execution per root: plumbing evidence, no Study 3b
result.

An earlier attempt (`3b-yard-r0-stopped`) waited for the worker for 17 minutes and never ran a build. Two
other lanes alternated on the lock, and a yielding job writes no QUEUE line, so they never saw it. It was
stopped by unit name, its QUEUE lines were closed with CANCEL, and its two planner calls cost US$0.020. The
fix is `yield_to_queued(..., only_earlier=True)`.

## Smoke builds of pool fragments (03 §12: "one smoke build" per fragment)

`scripts/study3_smoke.py` builds a fragment's carrier scene (the family's reference scene with the fragment
and the reference robot at the recorded spot) without PlayMode: the build, the 50 named EditMode tests and the
DTO round trip.

- `smoke-r2-yard` (pool `ad3d19e7…`): `ex-yard-022`, `-037` and `-043` passed (85 to 96 s each).
- `smoke-r2-apartment` (pool `3866d49c…`): `ex-apt-val-0514` and `-0645` passed. `ex-apt-val-0303` built but
  failed two named tests, `RobotPath_ExistsFromSpawnThroughTheWaypointsToTheGoal_AtT0` ("route point 0 is not
  on the NavMesh of jackal_ab_v1") and `RobotSpawns_DoNotPenetrateAnything` (0.049 m into a wall). The fault was
  the carrier's robot spot, 0.08 m from a wall corner, not the fragment: the Python pre-check does not test a
  robot against walls. Fixed in 528b87c, which keeps the spot 0.6 m from every wall, edge and box (above the
  Jackal's 0.455 m NavMesh radius). The pools were rebuilt: 289 apartment fragments (one has no such spot) and
  60 yard fragments.
- `smoke-r3-yard` and `smoke-r3-apartment` (the committed pools, `a75f02f8…` and `7369088f…`, commit 528b87c):
  `ex-yard-022`, `-037`, `-043` and `ex-apt-val-0305`, `-0519`, `-0646` all passed (96 to 100 s each).
- `smoke-r4-apartment`: `ex-apt-val-0303` again, the same fragment bytes (`a09001e6…`) with the new carrier spot,
  passed. So the fix holds on the fragment that failed.

Thirteen smoke builds in all. All seven on the committed pools passed (r3 and r4). The full pools are smoked
before G3b.

**Model spend of this lane on 22 Oct: US$0.216** (3a US$0.033, the stopped 3b attempt US$0.020, 3b yard
US$0.084, 3b apartment US$0.080), all inside the monthly guard. The guard's ledger shows US$6.60 for October
across all lanes.
