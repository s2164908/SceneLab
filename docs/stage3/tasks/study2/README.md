# Study 2's task set: DRAFT for the operator's signature (Sun 25 Oct 2026)

**Status: DRAFT, unsigned, not frozen, not for runs.** Lane E (an AI agent) drafted it under DEC-53 (P2-a, decided
25 Oct: "Lane E drafts", as DEC-48 does for Track G). The operator reviews and signs the base prompts, the partitions,
the GoalSpecs and the burn-in configurations (Prereg-2 checklist §2, S1). The GoalSpecs were compiled on 25 Oct with the
manager's go-ahead (seven compiles, US$0.072 of a US$0.25 cap; `compiled/summary.json`); no Study 2 run has been made.
The author has seen no Study 2 outcome (none exists) and only the development dry runs' plumbing notes.

It covers Prereg-2 package items 4 (Z1–Z3), 5 (base prompts and the instance manifest) and 7's four burn-in
configurations (D10), from 06 §2.1 and §8.4, 03 §4.1 and §7.4, 04 §7 and 05 §8.1.

## Files

| File | What it is |
|---|---|
| `records_draft.json` | The source: three base prompts at N = 5 and 30, each with its partition, inventory, movers, lights, route and the robot's start and goal; the development prompt of the burn-in; the extra-seed rule |
| `seeds/<task>.json` | Each instance's root seed (a SceneSpec v2), built from the records by `scripts/study2_task_set.py`'s written rule |
| `prompts/<task>.txt` | Each instance's prompt text, the file a campaign task names |
| `goals/<task>.json` | Each instance's GoalSpec v2, compiled and bound (DRAFT) |
| `compiled/` | Each compile's record (the raw replies, the role prompt's hash, the entity index it saw, tokens, cost and the bindings), the call log and the summary |
| `task_set_draft.json` | The campaign task set (`contracts.v2.campaign.TaskSet`): every instance a Track G task with its prompt, GoalSpec, root seed and N; the burn-in's task marked `dev` |
| `instances_draft.json` | The instance manifest in `eval_v2.study2.load_instances`' format (task → base prompt, N, seed), with each root seed's hash, the prompt text's hash, the partition and the organisations that run it; the burn-in configurations apart |
| `scripts/study2_task_set.py` | `build` writes the seeds, prompt files, manifest and task set; `compile --budget-usd X` compiles the GoalSpecs that do not exist yet; `check` rebuilds everything, compares it with the committed files and applies the checks below (exit 1 on any problem) |
| `scripts/study2_seed_feasibility.py` | Executes each seed once in Unity under its GoalSpec and records whether it builds and whether the robot has a path at t = 0 |

```bash
uv run --frozen python scripts/study2_task_set.py check
```

## The design, and the judgments in it

1. **For the operator: a root seed is deliberately NOT a valid scene.** It holds the instance's inventory, staged;
   construction arranges it. The seed is the reference
   apartment's shell with its fitted kitchen units, the frozen partition, the Jackal at its start with a waypoint
   either side of each door on its way, the sun, no prompt-placed light, and the N objects standing in their own
   rooms by a written staging rule (along the walls, clear of the route and the doors), none moving. The dry runs
   started from an already valid scene, so their roots passed every gate and showed only the plumbing
   (`artifacts/study2-dry-runs-r1/`). Here the prompt asks for what the seed lacks: the prompted arrangement, a mover
   crossing the robot's way, the prompt's lights and the route. Every organisation starts from the same bytes.
2. **N counts `objects` entries (D6), and the N = 5 inventory is the N = 30 inventory's first five.** The two densities
   of a base prompt share their core scene (the mover, the route's close-pass subjects, the start and goal rooms), so
   OC5's slope within a base prompt compares like with like. No object of the first five stands on another, so
   Hi-obj's five owners each own a floor object.
3. **Z1 to Z3 are room groups, ten objects each at N = 30** (03 §4.1: "about 10 objects each"). P1 groups the hall
   with the store room; P2 the kitchen with the store room; P3 splits the living room into halves across two groups,
   so two owners share an open room and the robot crosses the boundary between them. Each group is one zone owner
   (`zone_owner_1` to `zone_owner_3`), and `Study2Roles._rezoned` holds membership to the seed's zones.
4. **Every base prompt has a mover on the robot's way, prompt-placed lights and a close pass** (05 §8.2's hazards
   without its template's counts): a cleaning cart in each (across the hall in P1 and P2, the living room in P3); one or
   two lights; two close-pass subjects in P1 and P2, one (the armchair) in P3. P2 asks that the robot's shadow be visible from the doorway camera. There is no ramp or curb: the apartment
   has its doorway threshold only.
5. **The start and goal regions are the prompt's rooms.** The seed's start and goal coordinates are one point in each
   room; the compiled GoalSpec's regions are the rooms, so a construction may move either within its room.
6. **The manifest gives 51 runs** (06 §2.1): all six organisations at N = 5 (18), all but Hi-obj at N = 30 (15), and
   Hi, Hy and Hy−inv on seeds 1 and 2 at N = 30 (18). A seed is a replicate: the same root seed, prompt and GoalSpec,
   with its own task id.
7. **The GoalSpecs** are compiled by the v2 goal compiler from each prompt with the seed's entity index, as Track R's
   are, so they name the seed's ids. The prompt's lights enter the index as named slots (ids only; the seed has no
   light), so OB-LIGHT can fix them by id. One binding follows, in code (`bind_study2`, recorded per field as
   `bound_from: study2_room`): OB-ROBOT's start and goal regions are the prompt's start and goal rooms. The manager's
   rulings of 26 Oct shape the rest, all in code and rebuilt by `build` from the compile records, so `check` compares
   them byte for byte:
   - **Only N = 30 is compiled; N = 5 is derived from it** (`derive_small`): the same robot, mover, lights, route and
     shadow obligations, with every constraint, relation and subject that names one of the other 25 objects dropped.
     The two densities differ only in what N changes. The N = 5 compile records of 25 Oct are kept as
     `compile_record.superseded.json`.
   - **A GoalSpec says what its record and prompt say** (`align_to_record`): OB-SHADOW and its `shadow_visible`
     requirement stay only where the record asks that the robot's shadow be seen (P2). A light that shadows the route
     is OB-LIGHT's (05 §8.2), so P1's and P3's added OB-SHADOW are removed.
8. **The burn-in's four configurations** (06 §8.4, D10: "outside the reported base-prompt instances"): a development
   prompt (`S2-DEV-P0`, never reported) at N = 30, run once each by Fn, Hi, Hy and SC, the organisations whose in-loop
   wall the plan expects to be longest. Hi-obj runs at N = 5 only, and Hy−inv is Hy without notifications.

## Review notes on the GoalSpecs (for the operator)

All seven validate, name only the seed's ids (and the prompt's light slots), and put the seed's start and goal inside
their bound rooms. The review of 25 Oct found four points; the manager ruled on three on 26 Oct:

- **OB-SHADOW where the record had none** (P1 at N = 30, P3): removed by `align_to_record`; only P2 asks for it.
- **The two densities differed** (P1's sun, N = 5's relations): N = 5 is now derived from N = 30.
- **One close-pass subject where the records named two:** P2 is reworded to pass close by the bookshelf and the bench
  (recompiled on 26 Oct); P3 keeps one subject, the armchair, and its record now says so. P3's rewording to pass close by
  the sofa as well failed to compile three times (`compiled/s2-p3-n30/compile_record.failed.*.json`): see the next
  point.
- **Every N = 30 GoalSpec sits at the GoalSpec's cap of 32 hard constraints**, so the compiler requires 25 or 26 of
  its 30 objects. The manager ruled on 26 Oct (ruling (A), refined): the inventory is protected by a rule, not by this
  list (next section).
- **OB-PROX's distance** is the conventions' placeholder (0.68 m, operator item 19).
- **Payload:** only P1 requires one ("carries a parcel").

## The inventory is protected by a rule, not by `H.required_entities`

The manager's ruling of 26 Oct (A, refined; lane C builds it in `Study2Roles`): in every organisation a write that
removes or replaces any object of the root seed's inventory, or adds an object that counts toward N, is refused. So N
stays N for the whole run, whatever the GoalSpec lists. Entities the prompt asks for that are not inventory objects stay
addable (the prompt-placed lights here; in these drafts every mover, the cleaning cart, is an inventory object). The
contract's caps are unchanged.

A GoalSpec's `H.required_entities` therefore only names what it names. Per GoalSpec, the inventory objects it requires
and those it leaves out (`check` keeps this table in step with `goals/`):

| GoalSpec | Inventory objects required | Not listed (held by the rule) |
|---|---|---|
| `dev-s2-p0-n30` | 25 of 30 | `bin_02`, `box_02`, `box_03`, `box_04`, `mug_01` |
| `s2-p1-n30` | 25 of 30 | `bin_01`, `box_01`, `box_02`, `box_03`, `box_04` |
| `s2-p1-n5` | 5 of 5 | none |
| `s2-p2-n30` | 25 of 30 | `bar_01`, `bin_01`, `bin_02`, `floor_lamp_01`, `planter_01` |
| `s2-p2-n5` | 5 of 5 | none |
| `s2-p3-n30` | 26 of 30 | `bench_01`, `bin_02`, `plant_02`, `planter_01` |
| `s2-p3-n5` | 5 of 5 | none |

## The campaign task set

`task_set_draft.json` holds 13 tasks: the 12 instances and the burn-in's development task. `check` runs the campaign
harness's own `build_schedule` on it, with placeholder values for the Prereg-2 hash, the build tag and the wall: in
campaign mode the 12 instances with their organisations give 51 slots, and in burn-in mode the 4 configurations give 4.
Nothing runs. The order of Study 2's instances and organisations is lane C's (the harness).

## What `check` verifies

- Every seed and the manifest are what the records give (rebuilt and compared byte for byte).
- Each instance fits: every object found a point under the staging rule, and the shared pre-check is clean.
- The counts: three base prompts; N objects entries; ten per group at N = 30; five objects and at least one per group
  at N = 5; zone owners exactly `zone_owner_1` to `zone_owner_3`; every object in its group's zone and still; no
  prompt-placed light in a seed; the mover and the close-pass subjects in every instance; 51 runs; four burn-in
  configurations, development tasks outside the base prompts.
- The Track G checker's rules (`scripts/check_track_g_constants.py`) on every prompt: no digit, measure word, source
  or template name, internal word or code, entity id or defect description; every asset in the catalogue, and the
  movers' physics roles the catalogue's. Record numbers within 10 % of a family constant are listed for review.
- This page quotes every prompt as the records hold it.
- Every GoalSpec validates, carries its prompt's hash, names only the seed's ids and the prompt's light slots, and puts
  the seed's start and goal in its bound rooms; the task set validates and the harness schedules it.

## Feasibility on the real Unity worker (25 Oct)

`artifacts/study2-seed-feasibility-r1/`: every seed builds, passes the named EditMode tests, and the Jackal has a NavMesh
path at t = 0 and arrives. The hard failures are the expected ones of a staged seed (relations, the prompt's lights,
OB-LIGHT, OB-MOVE, OB-PROX). Every suite also fails the known standing PlayMode step-rule test (HANDOFF §0, lane B's),
independent of the scene.

## Not done here (next steps)

- **The signatures** (S1): prompts, partitions, GoalSpecs and burn-in configurations together.

## The prompts

### S2-P1: Parcel run in the late afternoon

Partition: Z1 hall and store room; Z2 living room; Z3 kitchen.

**N = 5:** In the late afternoon, sunlight falls low through the hall's west window. The robot carries a parcel from the hall, across the living room, to the round wooden table in the kitchen. Leaving the hall it passes close to the standing coat rack, and in the kitchen it passes close to the chair at the table. A cleaning cart is pushed across the hall towards the store room just as the robot comes through. A ceiling light above the hall casts the robot's shadow along its path. A sofa stands in the living room.

**N = 30:** In the late afternoon, sunlight falls low through the hall's west window. The robot carries a parcel from the hall, across the living room, to the round wooden table in the kitchen. Leaving the hall it passes close to the standing coat rack, and in the kitchen it passes close to a chair at the table. A cleaning cart is pushed across the hall towards the store room just as the robot comes through. A ceiling light above the hall casts the robot's shadow along its path. The hall also has a bench, a potted plant and a bin; the store room holds three closed boxes, an open box and a worn bookshelf. In the living room the sofa faces a television on its cabinet, with a coffee table between them, an armchair beside the coffee table, a floor lamp in a corner, a side table with a table lamp on it, a low bookcase and a potted plant. Around the kitchen table stand four chairs, with two mugs on the table; there is also a breakfast bar with a small plant and a mug on it.

### S2-P2: Evening errand from the store room

Partition: Z1 hall; Z2 living room; Z3 kitchen and store room.

**N = 5:** It is evening and the sun has set. The robot leaves the store room close past a worn bookshelf, crosses the hall close past a bench and drives into the living room to stop beside the sofa, near the coffee table. A cleaning cart is pushed across the hall towards the living room, crossing the robot's way. A ceiling light in the living room and a ceiling light in the hall light the way, and the robot's shadow should be visible from the doorway camera as it enters the living room.

**N = 30:** It is evening and the sun has set. The robot leaves the store room close past a worn bookshelf that stands beside three closed boxes, crosses the hall close past a bench and drives into the living room to stop beside the sofa, near the coffee table. A cleaning cart is pushed across the hall towards the living room, crossing the robot's way. A ceiling light in the living room and a ceiling light in the hall light the way, and the robot's shadow should be visible from the doorway camera as it enters the living room. The hall also has a standing coat rack, two potted plants, a bin, a planter box, a small plant on the bench and a side table with a table lamp on it. In the living room the sofa faces a television on its cabinet, with two armchairs beside the coffee table, a floor lamp, a low bookcase, a small plant on the coffee table and a second side table. The kitchen has a round wooden table with two chairs and a mug on it, a breakfast bar and a bin.

### S2-P3: Morning delivery to the kitchen table

Partition: Z1 hall and store room; Z2 the living room's west half; Z3 the living room's east half and the kitchen.

**N = 5:** On a bright morning the sun stands high in the east. The robot sets off from the sofa's end of the living room, crosses the room past the armchair and drives into the kitchen to the round wooden table. A cleaning cart is pushed across the living room, crossing the robot's way while it is still in the room. A spotlight hangs above the kitchen table and casts the robot's shadow as it arrives. A standing coat rack is in the hall.

**N = 30:** On a bright morning the sun stands high in the east. The robot sets off from the sofa's end of the living room, crosses the room past the armchair and drives into the kitchen to the round wooden table. A cleaning cart is pushed across the living room, crossing the robot's way while it is still in the room. A spotlight hangs above the kitchen table and casts the robot's shadow as it arrives. The hall has a standing coat rack, a bench, a potted plant, a planter box and a bin; the store room holds three closed boxes, an open box and a worn bookshelf. In the living room a television stands on its cabinet across from the armchair, with a floor lamp, a side table carrying a table lamp, a low bookcase with a small plant on it and a potted plant nearby; the sofa has a coffee table in front of it with a small plant on it. Two chairs stand at the kitchen table, which has two mugs on it, and there is a breakfast bar and a bin.

### S2-DEV-P0: development prompt, burn-in only (never reported)

Partition: Z1 hall; Z2 living room; Z3 kitchen and store room.

**N = 30:** At midday, with the sun overhead, the robot drives from the corner of the hall by the coat rack into the living room and stops by the window end of the room, passing close to the bench and to the low bookcase. A cleaning cart is wheeled across the living room in front of the robot. A ceiling light in the living room lights the robot's way. The hall holds a bench, a standing coat rack, two potted plants, a bin, a planter box, a lounge chair and a side table with a table lamp, and a closed box. The living room has a sofa facing a television on its cabinet, a coffee table with a small plant on it, two armchairs, a low bookcase and a floor lamp. The kitchen has a round wooden table with two chairs and a mug on it, a breakfast bar and a bin, and the store room a worn bookshelf and two closed boxes.
