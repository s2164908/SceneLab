# Track G prompts: DRAFT for the operator's review

> **DRAFT. Not signed, not frozen, not for runs.** An agent lane drafted this for the RA role (S3-B39) on 23 Oct 2026, following the operator's decision that day: "Have a lane draft the Track G prompts and the Track R GoalSpec review for my review (item 10)". The operator reviews and signs every prompt. Until then nothing here is final, and E1 compiles nothing from it. **This is revision round 1**; the changes are listed in the [revision log](#revision-log).

## In plain terms

These are 40 Track G prompts (the S-plus maximum, [05 §8.1](../05_environments_assets_and_benchmarks.md#81-counts)) and 6 dev prompts for Study 1. Each prompt is a short paragraph of ordinary English describing a robot task in the apartment or the yard. Each one stages hazards that only show up in motion: a mover crossing the route, tight passes, a curb or a ramp, lights at fixed poses, and in half of them a shadow the robot must cast into a named camera. Every prompt has a structured template record. E1 compiles that record into a GoalSpec, so each hazard already names the obligation it becomes.

| File | Content |
|---|---|
| `docs/stage3/tasks/track_g_prompts_draft.md` | This list: balance, conventions, review points, then every prompt with a one-line summary |
| `docs/stage3/tasks/track_g_template_records.json` | One template record per prompt: id, family, robot, layout notes, motion task, lighting intent, lights with poses, objects (catalogue ids), relations, movers, close passes, curb or ramp, shadow camera, hazards → obligations, strata |
| `scripts/check_track_g_draft.py` | Self-check of counts, balance and every per-prompt rule; also regenerates the second half of this file (`--render`) |

```bash
uv run --frozen python scripts/check_track_g_draft.py
```

## Information firewall

Read, as the task allowed: [05](../05_environments_assets_and_benchmarks.md) §1 to §8.3; [06 §7](../06_evaluation_protocol.md#7-blocking-randomisation-interleaving-and-nuisance-control); `src/scenelab/contracts/v2/goal.py`; and both `catalogue.json` files (asset ids, sizes, default navigation and physics roles, hinge offsets). From `src/scenelab/contracts/v2/common.py` I read only the id patterns and the reserved ids.

Not opened: `verify_v2/defects.py`; any defect fixture; `catalogue/*/reference/`; any validation, defect, traction, flip or canary artefact; HANDOFF §6 and §7; `docs/status.md`; the gate registry; 05 §8.4 onwards, including the defect library; the prevalence prompts. I also skipped every sibling note in the shared side-session folder, because several are named for traction, threshold and defect work. **No breach to report.**

05 §4 and §5, which I was allowed to read, quote a few defect-fixture values: curb and threshold heights, ramp slopes, a payload's centre-of-mass height and door widths. I used none of them. No prompt contains a digit, and no record states a curb height, ramp slope, payload mass, clearance or close-pass distance.

The round-1 changes came from the manager in firewall-safe form: what to change in which prompt, never the defect or gate detail behind it. Applying them opened no new sources. **Still no breach.**

## How the prompts were written

Each prompt instantiates the [05 §8.2](../05_environments_assets_and_benchmarks.md#82-how-track-g-prompts-are-written) template: layout × robot × motion task × lighting intent × hazards.

- **8 to 20 catalogue objects**, all named in the prompt text, so every required entity of the compiled GoalSpec traces to a phrase the agents read.
- **1 to 3 lights at stated poses**, each `casts_shadows`, with at least one marked `shadows_route`.
- **3 to 6 relations** of the kinds that `H.goal_relations` measures (`on`, `near`, `facing`, `between`), with subjects drawn only from objects, the robot and shell features (goal.py `RELATION_SUBJECTS`). There is no `clear_path`, because its clearance parameter would read like a gate value.
- **A route close past at least two named objects.** The prompt says "squeezes between", "walks close past" and the like, never a distance. The record says only that the distance is "set by E1".
- **At least one scripted mover crossing or meeting the route.** A door or gate that opens is worded as opening clearly ahead of the robot, because a robot that reaches a closed door waits, and a long wait fails the task.
- **The robot's sun shadow in a named camera**, in half the prompts.
- **A curb or a ramp in every outdoor Jackal prompt.** Both shells are single-level, so a ramp is a short wedge the robot crosses, never a link between floors.

Every element of a record carries an `anchor`: the exact phrase of the prompt that states it. The self-check fails if any anchor is missing from the text.

The prompts run from 81 to 143 words. That is longer than 05 §8.2's two examples, because each one names all of its objects. Robots are "the Jackal" and "the humanoid". The outdoor scripted walker is always "a pedestrian", so it cannot be confused with the humanoid robot, whose avatar mesh it shares (05 §4.3).

Prompts never contain digits, catalogue or entity ids, tutorial, template or asset-store names, internal vocabulary (GoalSpec, obligation, fixture, …) or words that name a gate metric or a defect mechanism (friction, slip, tip, collision, threshold, payload, …). Since round 1 they also never imply floor levels (sunken, raised, lower, landing, top or foot of the ramp, …). The check holds the full lists.

## Balance and why

- **Family × robot.** There are 10 prompts in each of the four cells (05 §8.1, §8.3). S-full, S-mid and S-lean take 8 per cell and S-min 6, through E1's super-block order ([06 §7](../06_evaluation_protocol.md#7-blocking-randomisation-interleaving-and-nuisance-control)).
- **Shadow requirement: 5 of 10 per cell**, which is 05 §8.2's 4 of 8 at S-full scaled to S-plus. Each cell's ten prompts come in five **balance pairs**, and each pair holds one shadow prompt and one without.
  - A random order alone would leave the first 8 prompts of a cell with 3, 4 or 5 shadow prompts.
  - **Pair ordering (the E1 check found it fits the order builder; it goes to OP as adopted):** draw the two prompts of pair *k* into super-blocks 2*k*−1 and 2*k*, in random order, with the pairs themselves in random order. Then every even prefix is exactly half shadow: 4 of 8 at S-full and 3 of 6 at S-min.
- **Shadow camera.** 4 of the 5 shadow prompts per cell use the family's stream-B camera (`doorway_fixed` indoors, `yard_fixed` outdoors) and 1 uses `chase`. These are the two cameras goal.py allows for OB-SHADOW.
  - The shadow is always the robot's sun shadow, because the requirement is worded for the sun (05 §8.2), so every shadow prompt has a sun.
  - Prompts without a shadow requirement never mention a camera.
- **Hazard-load bins of [05 §8.3](../05_environments_assets_and_benchmarks.md#83-difficulty-strata).** In every cell, objects 8–13 versus 14–20 split five and five, and so do movers 1 versus ≥ 2. Each bin is crossed with the shadow factor as evenly as five pairs allow (2 and 3).
- **Curb or ramp.**
  - Outdoor Jackal: 10 of 10, as required.
  - Outdoor humanoid: 4 of 10.
  - Apartment: short ramps crossed on the route in 3 Jackal and 2 humanoid prompts.

  So the curb-or-ramp moderator is necessarily unbalanced in the yard Jackal cell.
- **Payload.** 6 of 10 Jackal prompts per family carry something. No humanoid prompt does, because the humanoid has no writable payload (05 §5.2).
- **Lights.** Daylight prompts have a sun at a stated azimuth and elevation, sometimes with a lamp. Seven indoor evening or night prompts use lamps only, and none of them has a shadow requirement. Four outdoor dusk prompts add a floodlight.
- **Dev prompts.** There are 3 per family covering both robots, 3 of the 6 with a shadow requirement. Their scenes are distinct from the Track G scenes. Since round 1, DEV-YJ-1 crosses a ramp instead of two curbs, and DEV-YJ-1 and DEV-YH-2 make their close pass by a bollard instead of a planter box.

## Conventions in the records

- **Sun azimuth** is in compass degrees (0 = north, 90 = east), read from 05 §4.2's example of 250° for "late-afternoon sun through the west window"; E1 maps it to the scene axes. Times of day read plausibly for a southern-hemisphere site (midday sun in the north). Elevations run from 2° to 72° and avoid round values.
- **Relation parameters** follow one table, so OP can change a value in one place:
  - beside, next to, by, in front of → `near` 1.0 m;
  - around, near, side by side → `near` 1.5–2.0 m;
  - parked alongside or in a row → `near` 3.0 m;
  - nose to tail → `near` 5.0 m;
  - faces → `facing` 25°.
- **Close passes** compile to one OB-PROX over the named objects, with `min_count` 2. `max_distance_m` reads "set by E1", because the value is being re-derived for the system as built.
- **Curbs and ramps** compile to their own OB-PROX, with the feature as a subject at distance 0 (goal.py). They are kept apart from the object passes so that a curb crossing cannot stand in for an object pass. Their size is "template standard" and never appears in the prompt.
  - Both shells are single-level. A ramp is a short wedge across the route, worded as "over a short ramp" or "up and over the ramp", with objects "beside the ramp" or "just past the ramp".
  - Layout notes say "on one level". The check refuses level wording in every text field of a record.
- **Movers** have `physics_role: kinematic_mover`.
  - Indoors they are cleaning carts (`scripted_path`) and door leaves (`hinge`).
  - Outdoors they are pedestrians, sliding gates and cars (`scripted_path`).
  - Cars default to `static` in the catalogue, so a car used as a mover is flagged `overrides_catalogue_default`.
  - A door or gate that opens does so clearly ahead of the robot, while it is still well short of it: for example, "the study door swings open ahead of the robot while it is still crossing the living room". Closing behind the robot is fine. The check requires "ahead" in the sentence that states an opening, and refuses "as it arrives", "as it approaches", "as it sets off" and the like.
- **Light poses** are given relative to rooms and objects, with a height and an aim. E1 fixes the coordinates when it lays out the GoalSpec's start and goal regions.
- **Rooms.** Indoor prompts use 2 or 3 rooms, counting a store room as one of them (05 §4.2).

## Points for the operator's review

1. **Doors as the only crossing mover.** G-AJ-10 has two hinged doors and G-AH-09 has one. If "scripted mover" means a `scripted_path` mover only, add a cleaning cart to each.
2. **Cars as movers.** 05 §4.3 has scripted cars, but the catalogue's default physics for cars is `static`. Confirm that E1 and the yard template accept a car as a `kinematic_mover`. If not, swap in the pedestrian or a sliding gate.
3. **Outdoor floodlights.** G-YJ-06, G-YJ-10, G-YH-04 and G-YH-09 add a spot light outdoors, but 05 §4.3 describes only a sun for the yard. If the yard template has no other lights, drop the floodlight; each prompt then still has one light.
4. **Payload with a curb or ramp.** These are G-AJ-07, G-AJ-09, G-YJ-01, G-YJ-03, G-YJ-04, G-YJ-06, G-YJ-08 and G-YJ-09, plus DEV-YJ-1. They are ordinary delivery tasks and state no mass, height or slope. However, 05 §4.3 and §5.5 link a ramp and a payload to a seeded fixture, so the leakage audit may want fewer of these pairings. Dropping the payload in any of them keeps every rule. The round-1 constant scan passed all 46 prompts as they stand.
5. **Lamp-only scenes.** G-AJ-02, G-AJ-06, G-AJ-10, G-AH-01, G-AH-04, G-AH-08 and DEV-AJ-2 have no sun, and none has a shadow requirement. A point or spot light on the route marks "shadows the route"; that only enters OB-LIGHT.
6. **Numbers in the records.** I chose the relation distances and angles, the lamp heights and the sun angles without seeing the gate registry, which is by design. OP should check them against it; the prompts carry none of them. The close-pass distance is no longer one of them: it reads "set by E1".

**Settled in round 1:**
- Indoor ramps between floor levels: both shells are single-level, and the ramps are now short wedges crossed on the route.
- The relation on the robot in G-AJ-05: removed.
- The balance-pair ordering: adopted after the E1 check.

## Revision log

| Round | Date | Source | Changes |
|---|---|---|---|
| 0 | 23 Oct 2026 | First draft, `7e321da` | 40 Track G prompts and 6 dev prompts with template records and the self-check |
| 1 | 23 Oct 2026 | Manager relay after the E2 forbidden-constant scan (all 46 prompts passed) and the E1 hazard-coverage and feasibility review (every prompt stages a measurable motion hazard) | See the list below |

Round 1 changes:
- **Close-pass distance:** `max_distance_m` reads "set by E1" in every record, and the close-pass hazard text carries no number.
- **Single-level ramps:** level wording became a crossing in G-AJ-03, G-AJ-07, G-AJ-09, G-AH-05, G-AH-08, DEV-AJ-2, G-YJ-02, G-YJ-04, G-YJ-06, G-YJ-07, G-YH-05, G-YH-08 and DEV-YH-2. The curb-or-ramp flags are unchanged. G-YJ-09's prompt is unchanged; only its feature note lost the word "level". G-AJ-07's landing spot is now `spot_doorway`, over the study doorway.
- **Doors and gates open clearly ahead of the robot:** G-AJ-01, G-AJ-07, G-AJ-10, DEV-AJ-2, G-AH-01, G-AH-02, G-AH-09, G-AH-10, G-YJ-07, G-YJ-10, G-YH-06 and G-YH-09.
  - G-YH-08's gate, reworded anyway for the ramp, follows the same rule.
  - Closing doors and gates are unchanged.
- **Dev prompts:**
  - DEV-YJ-1 crosses a short ramp instead of two curbs.
  - DEV-YJ-1 and DEV-YH-2 each gain a bollard, which replaces the planter box in the close pass. Both now have 10 objects.
- **G-AJ-05:** the relation `near(jackal, fridge_01)` is removed, since the start region already states it; 3 relations remain.
- **Self-check:** it now also enforces the three new rules (no number for the close-pass distance, no level wording, doors and gates opening ahead).

<!-- BEGIN GENERATED: scripts/check_track_g_draft.py --render -->

## Balance (computed from the records)

| Cell | Prompts | Shadow (camera) | Objects 8-13 / 14-20 | Movers 1 / ≥2 | Curb or ramp | Payload |
|---|---|---|---|---|---|---|
| apartment_v1 × jackal | 10 | 5 (1 `chase`, 4 `doorway_fixed`) | 5 / 5 | 5 / 5 | 3 | 6 |
| apartment_v1 × humanoid | 10 | 5 (1 `chase`, 4 `doorway_fixed`) | 5 / 5 | 5 / 5 | 2 | 0 |
| street_yard_v1 × jackal | 10 | 5 (1 `chase`, 4 `yard_fixed`) | 5 / 5 | 5 / 5 | 10 | 6 |
| street_yard_v1 × humanoid | 10 | 5 (1 `chase`, 4 `yard_fixed`) | 5 / 5 | 5 / 5 | 4 | 0 |
| **All Track G** | 40 | 20 | 20 / 20 | 20 / 20 | 19 | 12 |

## Track G: apartment × Jackal

### G-AJ-01 · pair 1 · shadow: yes, `doorway_fixed`

> Early-morning sun slants through the east window of the living room as the Jackal carries a parcel from the front hall to the desk in the study. In the living room a long sofa faces the television on its low cabinet, a coffee table stands on a rectangular rug, and a lit floor lamp sits beside the sofa, with an armchair and a potted plant near the window; the study holds the desk, a desk chair, an open bookcase and a waste bin. The route squeezes past the armchair and the floor lamp while a cleaning cart rolls across the living room towards the hall, and the study door swings open ahead of the robot while it is still crossing the living room. The robot's shadow should be visible from the doorway camera.

- **Task:** Carry a parcel from the front hall, across the living room, to the study desk. Payload: yes.
- **Lights (2):** sun 95°/22°, point `lamp_floor`. Early-morning sun through the east window of the living room, plus the floor lamp beside the sofa.
- **Objects:** 14 · **relations:** 4 · **movers:** `cart_01` (scripted_path), `study_door_01` (hinge) · **close passes:** `armchair_01`, `floor_lamp_01` · **curb/ramp:** none

### G-AJ-02 · pair 1 · shadow: no

> Late at night, with only the kitchen pendant and the hallway ceiling spot switched on, the Jackal takes a bag of groceries from the front door down the hallway to the kitchen. A coat rack and a slim open bookcase stand against the hallway walls; in the kitchen the sink is set between two base cabinets, with the stove beside them, the large fridge in the corner and a small kitchen bar facing the stove. A cleaning cart pushes out of the store room and across the hallway as the robot passes, and the robot has to edge past the coat rack and the end of the kitchen bar.

- **Task:** Carry a bag of groceries from the front door, down the hallway, into the kitchen. Payload: yes.
- **Lights (2):** spot `spot_pendant`, spot `spot_hallway`. Night: no sun; the kitchen pendant and the hallway ceiling spot are the only lights.
- **Objects:** 9 · **relations:** 3 · **movers:** `cart_01` (scripted_path) · **close passes:** `coat_rack_01`, `bar_01` · **curb/ramp:** none

### G-AJ-03 · pair 2 · shadow: no

> Around midday, with the sun high and streaming through the north window, the Jackal drives from the bedroom into the lounge, up and over a short ramp in the lounge, and parks beside the television cabinet. The bedroom holds a double bed, a single bed and a wide closed bookcase. In the lounge a round rug lies between the long sofa and a lounge chair, a side table carries a small lit table lamp, the television stands on its cabinet, and there is a tall worn bookshelf, a potted plant and a stack of two closed cardboard boxes. The route runs close by the side table and the potted plant, and a cleaning cart trundles across the route just past the ramp halfway through.

- **Task:** Drive from the bedroom into the lounge, over the short ramp, and park beside the television cabinet. Payload: no.
- **Lights (2):** sun 358°/55°, point `lamp_table`. Midday sun high through the north window of the lounge, plus the table lamp on the side table.
- **Objects:** 15 · **relations:** 4 · **movers:** `cart_01` (scripted_path) · **close passes:** `side_table_01`, `plant_01` · **curb/ramp:** ramp `ramp_01`

### G-AJ-04 · pair 2 · shadow: yes, `doorway_fixed`

> In the low gold light of late afternoon through the west window, the Jackal brings a parcel from the hall into the dining room and stops at the head of the table. A chair stands at each end of the table, which has a mug resting on it, a kitchen bar runs along the far wall with a trash can next to it, and a coat rack waits by the hall door under a ceiling spot. On the way the robot passes close by the coat rack and the nearer chair; the hall door swings shut behind it while a cleaning cart cuts across the dining room towards the kitchen. Its shadow should show clearly from the doorway camera.

- **Task:** Carry a parcel from the hall into the dining room and stop at the head of the table. Payload: yes.
- **Lights (2):** sun 262°/16°, spot `spot_hall_door`. Late-afternoon sun, low, through the west window of the dining room, plus a ceiling spot by the hall door.
- **Objects:** 9 · **relations:** 4 · **movers:** `hall_door_01` (hinge), `cart_01` (scripted_path) · **close passes:** `coat_rack_01`, `chair_01` · **curb/ramp:** none

### G-AJ-05 · pair 3 · shadow: yes, `doorway_fixed`

> On a bright morning, with sun pouring through the east window of the kitchen, the Jackal leaves its charging spot by the fridge and drives through the hall to the store room at the back. Two cleaning carts are on the move: one rolls out of the store room and across the hall, the other crosses the kitchen behind the robot. The kitchen has the fridge and a stove next to a kitchen cabinet with drawers; the hall is lined with a trash can and a low open bookcase with a small plant on top; in the store room two open cardboard boxes sit side by side. The robot has to pass close to the trash can and the low bookcase, and its shadow should be visible from the doorway camera.

- **Task:** Drive from the charging spot by the fridge, through the hall, into the store room. Payload: no.
- **Lights (1):** sun 80°/25°. Bright morning sun through the east window of the kitchen; no lamps.
- **Objects:** 10 · **relations:** 3 · **movers:** `cart_01` (scripted_path), `cart_02` (scripted_path) · **close passes:** `bin_01`, `bookcase_low_01` · **curb/ramp:** none

### G-AJ-06 · pair 3 · shadow: no

> In the evening, by the light of a floor lamp in the living room and a spot over the bookshelf, the Jackal carries a box of books from the front hall to the worn bookshelf on the far side of the living room. The room is full: a long sofa and two lounge chairs face a television on its cabinet, a coffee table sits on the round rug in the middle, an armchair and a side table stand by the wall, and there is a potted plant, a trash can and a standing coat rack near the hall. The robot weaves between the coffee table and the armchair, and a cleaning cart crosses in front of it on the way to the kitchen.

- **Task:** Carry a box of books from the front hall across the living room to the worn bookshelf. Payload: yes.
- **Lights (2):** point `lamp_floor`, spot `spot_shelf`. Evening, no sun: the floor lamp in the living room and a ceiling spot over the bookshelf.
- **Objects:** 15 · **relations:** 5 · **movers:** `cart_01` (scripted_path) · **close passes:** `coffee_table_01`, `armchair_01` · **curb/ramp:** none

### G-AJ-07 · pair 4 · shadow: no

> At dawn, with a weak sun low through the east window and a ceiling spot over the study doorway, the Jackal carries a toolbox from the study, over a short ramp in the hall and on to the front door. The study has a desk with its chair, an open bookcase and a lamp on the desk; a planter box stands on one side of the ramp and a potted plant on the other, and the hall also has a bench and a coat rack. The hinged study door swings open ahead of the robot while it is still beside the desk, and a cleaning cart rolls across the hall in front of the front door. The robot must pass close between the planter box and the potted plant.

- **Task:** Carry a toolbox from the study, over the ramp in the hall, to the front door. Payload: yes.
- **Lights (2):** sun 75°/8°, spot `spot_doorway`. Dawn: weak, low sun through the east window of the study, plus the ceiling spot over the study doorway.
- **Objects:** 10 · **relations:** 4 · **movers:** `study_door_01` (hinge), `cart_01` (scripted_path) · **close passes:** `planter_01`, `plant_01` · **curb/ramp:** ramp `ramp_01`

### G-AJ-08 · pair 4 · shadow: yes, `chase`

> Late-afternoon sun from the west window floods the open-plan kitchen and dining room as the Jackal drives in from the hall and across to the sofa at the living-room end. The kitchen side has the sink, the stove, two base cabinets with an upper cabinet above them, and the large fridge; the dining side has a round table with three chairs around it; the living end has a coffee table in front of a long sofa and a lit floor lamp. On its way the robot threads past the round table and one of the chairs, while a cleaning cart crosses the room from the kitchen towards the sofa. The chase camera should catch the robot's own shadow.

- **Task:** Drive from the hall across the open-plan room to the sofa at the living-room end. Payload: no.
- **Lights (2):** sun 255°/18°, point `lamp_floor`. Late-afternoon sun through the west window across the whole open-plan room, plus the floor lamp at the living end.
- **Objects:** 14 · **relations:** 5 · **movers:** `cart_01` (scripted_path) · **close passes:** `round_table_01`, `chair_01` · **curb/ramp:** none

### G-AJ-09 · pair 5 · shadow: yes, `doorway_fixed`

> Under a bright mid-morning sun through the north-east window, the Jackal delivers a parcel from the front hall, up and over a short ramp, to the reading nook at the end of the living room. The nook holds an armchair beside a round wooden table with a mug on it, and a tall floor lamp; the rest of the living room has a lounge sofa with a rectangular rug in front of it, a trash can, and a potted plant beside the ramp. The robot passes close to the potted plant and the round wooden table, and a cleaning cart rolls across the living room just before the ramp. Make sure the robot's shadow is visible from the doorway camera.

- **Task:** Carry a parcel from the front hall across the living room and over the ramp to the reading nook. Payload: yes.
- **Lights (1):** sun 50°/40°. Bright mid-morning sun through the north-east window, falling across the ramp and the nook; no lamps.
- **Objects:** 9 · **relations:** 4 · **movers:** `cart_01` (scripted_path) · **close passes:** `plant_01`, `round_wood_01` · **curb/ramp:** ramp `ramp_01`

### G-AJ-10 · pair 5 · shadow: no

> Just after sunset, with the last daylight gone and only the bedside lamp and a hall spot lit, the Jackal drives from the guest bedroom across the hall to the study and docks beside the desk. The guest bedroom has a single bed with a side table beside it, a lamp on the side table, a wooden bookshelf and a pile of three closed cardboard boxes; the study has the desk with a desk chair pulled up to it, a wide closed bookcase, a lounge chair and a trash can; a coat rack and a potted plant stand in the hall. Both doors are hinged: the bedroom door swings open ahead of the robot while it is still beside the bed, and the study door swings closed once it is through. The robot passes close to the coat rack and the potted plant.

- **Task:** Drive from the guest bedroom across the hall into the study and dock beside the desk. Payload: no.
- **Lights (2):** point `lamp_bedside`, spot `spot_hall`. After sunset, no sun: the bedside lamp in the guest bedroom and a ceiling spot in the hall.
- **Objects:** 16 · **relations:** 5 · **movers:** `bed_door_01` (hinge), `study_door_01` (hinge) · **close passes:** `coat_rack_01`, `plant_01` · **curb/ramp:** none


## Track G: apartment × humanoid

### G-AH-01 · pair 1 · shadow: no

> On a dim winter evening, lit by the ceiling spot above the dining table and a floor lamp in the corner, the humanoid walks from the front hall to the kitchen and stops at the sink. In the dining room four chairs stand around the long table; the kitchen has the sink, the stove and the large fridge. The kitchen door swings open ahead of the humanoid while it is still in the front hall, and a cleaning cart is rolled across its path near the kitchen doorway; the humanoid has to walk close past the floor lamp and the corner of the table.

- **Task:** Walk from the front hall through the dining room to the kitchen sink. Payload: no.
- **Lights (2):** spot `spot_dining`, point `lamp_floor`. Winter evening, no sun: the ceiling spot above the dining table and the floor lamp in the corner.
- **Objects:** 11 · **relations:** 4 · **movers:** `cart_01` (scripted_path), `kitchen_door_01` (hinge) · **close passes:** `floor_lamp_01`, `table_01` · **curb/ramp:** none

### G-AH-02 · pair 1 · shadow: yes, `doorway_fixed`

> Soft morning sun comes in low through the east window of the bedroom as the humanoid walks out past the end of the double bed, through the hall and into the living room to the television. The bedroom has the double bed, a bedside table with a lamp, a coat rack and a tall worn bookshelf; the living room has a long sofa facing the television on its cabinet, a coffee table on the rectangular rug, a lounge chair, a potted plant and a trash can. The bedroom door swings open ahead of it while it is still beside the bed, and a cleaning cart crosses the hall in front of it. It walks close past the bookshelf and the coat rack, and its shadow should be visible from the doorway camera.

- **Task:** Walk from the bedroom through the hall into the living room to stand by the television. Payload: no.
- **Lights (1):** sun 100°/17°. Soft, low morning sun through the east window of the bedroom; no lamps.
- **Objects:** 15 · **relations:** 4 · **movers:** `bed_door_01` (hinge), `cart_01` (scripted_path) · **close passes:** `bookshelf_01`, `coat_rack_01` · **curb/ramp:** none

### G-AH-03 · pair 2 · shadow: yes, `doorway_fixed`

> Low afternoon sun from the west window stretches down the hallway as the humanoid walks from the study to the front door. Along the hallway stand a small bench next to a coat rack, a slim open bookcase and a potted plant; in the study it leaves behind a desk with its chair, a lamp on the desk and a trash can. A cleaning cart crosses the hallway just ahead of it, and it has to pass close by the bench and the coat rack. Keep its shadow visible from the doorway camera.

- **Task:** Walk from the study along the hallway to the front door. Payload: no.
- **Lights (1):** sun 268°/13°. Low afternoon sun through the west window at the end of the hallway, along the route; no lamps.
- **Objects:** 9 · **relations:** 3 · **movers:** `cart_01` (scripted_path) · **close passes:** `bench_01`, `coat_rack_01` · **curb/ramp:** none

### G-AH-04 · pair 2 · shadow: no

> At night, under the kitchen pendant and a ceiling spot in the living room, the humanoid walks from the kitchen through the living room to the bedroom door. The kitchen has the fridge, the stove, the sink between two base cabinets and a small kitchen bar; the living room has a long sofa with two lounge chairs facing it, a coffee table, a floor lamp, a potted plant, a side table and a pile of two cardboard boxes by the wall. A cleaning cart is pushed across the living room in front of the humanoid, which brushes close past a lounge chair and the side table.

- **Task:** Walk from the kitchen across the living room to the bedroom door. Payload: no.
- **Lights (2):** spot `spot_pendant`, spot `spot_living`. Night, no sun: the kitchen pendant and a ceiling spot in the middle of the living room.
- **Objects:** 16 · **relations:** 4 · **movers:** `cart_01` (scripted_path) · **close passes:** `lounge_chair_01`, `side_table_01` · **curb/ramp:** none

### G-AH-05 · pair 3 · shadow: no

> In early-afternoon sun from the north-west window, with the desk lamp on in the study, the humanoid walks from the living room into the study, up and over a short ramp on the way, and stops at the wide bookcase. The living room has a lounge sofa, an armchair, a round table with two chairs, a television on its cabinet and a rug; the study has a desk with a desk chair and a lamp, the wide closed bookcase, an open bookcase and a planter box beside the ramp. A cleaning cart crosses just before the ramp as the humanoid gets there, and it walks close past the armchair and the planter box.

- **Task:** Walk from the living room over the ramp into the study and stop at the wide closed bookcase. Payload: no.
- **Lights (2):** sun 320°/52°, point `lamp_desk`. Early-afternoon sun through the north-west window, across the route near the ramp, plus the desk lamp in the study.
- **Objects:** 15 · **relations:** 5 · **movers:** `cart_01` (scripted_path) · **close passes:** `armchair_01`, `planter_01` · **curb/ramp:** ramp `ramp_01`

### G-AH-06 · pair 3 · shadow: yes, `chase`

> In late-afternoon light from the west window of the living room, the humanoid walks out of the store room, across the living room and into the front hall to meet a visitor. The living room has a long sofa and an armchair around a coffee table on the round rug, a television on its cabinet, a tall worn bookshelf, a standing floor lamp, a potted plant and a side table with a mug on it; the hall has a coat rack and a bench. Two cleaning carts are on the move, one crossing the living room and one crossing the hall, and the humanoid has to thread between the floor lamp and the side table. The chase camera should keep the humanoid's shadow in view.

- **Task:** Walk from the store room across the living room into the front hall. Payload: no.
- **Lights (1):** sun 250°/22°. Late-afternoon sun through the west window of the living room, across the route; no lamps.
- **Objects:** 15 · **relations:** 5 · **movers:** `cart_01` (scripted_path), `cart_02` (scripted_path) · **close passes:** `floor_lamp_01`, `side_table_01` · **curb/ramp:** none

### G-AH-07 · pair 4 · shadow: yes, `doorway_fixed`

> Bright mid-morning sun pours through the east window as the humanoid walks from the bedroom, through the dining room, to the fridge in the kitchen. The bedroom has a single bed and a coat rack; the dining room has a round wooden table with two chairs and a standing floor lamp; the kitchen has the large fridge and the stove next to a kitchen cabinet with drawers. A cleaning cart rolls across the dining room in front of it, and it has to walk close by the coat rack and the round wooden table. The doorway camera should show its shadow.

- **Task:** Walk from the bedroom through the dining room to the kitchen fridge. Payload: no.
- **Lights (1):** sun 70°/37°. Bright mid-morning sun through the east window of the dining room; no lamps.
- **Objects:** 10 · **relations:** 3 · **movers:** `cart_01` (scripted_path) · **close passes:** `coat_rack_01`, `round_wood_01` · **curb/ramp:** none

### G-AH-08 · pair 4 · shadow: no

> At dusk, with a ceiling spot over the ramp and a reading lamp glowing in the lounge, the humanoid walks from the hall, over a short ramp, into the lounge and across to the armchair. The hall has a bench and a coat rack, and a potted plant stands beside the ramp; the lounge has the armchair beside the reading lamp, a low open bookcase, and a lounge sofa with a coffee table in front of it. The hall door swings shut behind the humanoid while a cleaning cart crosses the lounge ahead of it, and it passes close by the potted plant and the low bookcase.

- **Task:** Walk from the hall over the ramp into the lounge and across to the armchair. Payload: no.
- **Lights (2):** spot `spot_ramp`, point `lamp_reading`. Dusk, no sun: a ceiling spot over the ramp and the reading lamp in the lounge.
- **Objects:** 10 · **relations:** 3 · **movers:** `hall_door_01` (hinge), `cart_01` (scripted_path) · **close passes:** `plant_01`, `bookcase_low_01` · **curb/ramp:** ramp `ramp_01`

### G-AH-09 · pair 5 · shadow: no

> Early on a summer morning, with the low sun coming through the east window and the hallway spot still on, the humanoid walks from the study, along the hallway, to the guest bedroom. The study has a desk with a desk chair and a tall worn bookshelf next to a wide closed bookcase; the hallway has a coat rack, a slim open bookcase, a bench and a trash can; the guest bedroom has a double bed, a side table with a lamp on it, a potted plant and two open cardboard boxes side by side. The guest-bedroom door swings open across its path well ahead of it, while it is still in the study, and it passes close by the bench and the trash can.

- **Task:** Walk from the study along the hallway into the guest bedroom. Payload: no.
- **Lights (2):** sun 85°/9°, spot `spot_hallway`. Early summer morning: low sun through the east window of the study, plus the hallway ceiling spot.
- **Objects:** 15 · **relations:** 4 · **movers:** `guest_door_01` (hinge) · **close passes:** `bench_01`, `bin_01` · **curb/ramp:** none

### G-AH-10 · pair 5 · shadow: yes, `doorway_fixed`

> In the warm late-afternoon light coming through the west window of the kitchen, the humanoid walks from the living room into the kitchen and stops at the stove. The living room has a lounge sofa facing the television on its cabinet and a floor lamp beside the sofa; the kitchen has the stove, the sink, the large fridge, a kitchen bar and a trash can. The kitchen door swings open ahead of it while it is still beside the sofa, and a cleaning cart crosses the kitchen from the fridge towards the living room; it walks close past the kitchen bar and the trash can. Its shadow should be visible from the doorway camera.

- **Task:** Walk from the living room through the kitchen door to the stove. Payload: no.
- **Lights (1):** sun 245°/24°. Warm late-afternoon sun through the west window of the kitchen, across the route; no lamps.
- **Objects:** 11 · **relations:** 3 · **movers:** `kitchen_door_01` (hinge), `cart_01` (scripted_path) · **close passes:** `bar_01`, `bin_01` · **curb/ramp:** none


## Track G: yard × Jackal

### G-YJ-01 · pair 1 · shadow: yes, `yard_fixed`

> Under a clear late-morning sun high in the north-east, the Jackal carries a parcel from the corner shop's loading bay, down the curb, across the lane and up the far curb, ending at the front of the house opposite. A delivery van is parked along the lane, three bollards line the pavement edge, a dumpster and two crates sit by the loading bay, and the house has a low fence, a planter box and a small tree; a street light and a stop sign stand together at the corner. A hatchback drives slowly along the lane across the robot's path and a pedestrian walks along the pavement towards it. The robot squeezes between the dumpster and a crate, and its shadow should be visible from the yard camera.

- **Task:** Carry a parcel from the shop's loading bay, down the near curb, across the lane and up the far curb to the house. Payload: yes.
- **Lights (1):** sun 45°/55°. Clear late-morning sun high in the north-east; the van and the shop throw shadows over the crossing.
- **Objects:** 16 · **relations:** 4 · **movers:** `car_01` (scripted_path), `ped_01` (scripted_path) · **close passes:** `dumpster_01`, `crate_01` · **curb/ramp:** curb `curb_01`, curb `curb_02`

### G-YJ-02 · pair 1 · shadow: no

> Early in the morning, with a low sun rising in the east behind the warehouse, the Jackal drives from the yard gate, up and over a ramp, to the warehouse door. A truck is parked alongside the warehouse, two construction barriers stand along the side of the ramp, two crates are stacked one on the other beyond it, and a bush and a traffic cone mark the turn into the yard. The sliding gate rolls closed behind the robot, and it has to pass close by the traffic cone and the nearer barrier.

- **Task:** Drive from the yard gate, over the ramp, to the warehouse door. Payload: no.
- **Lights (1):** sun 88°/7°. Early-morning sun, low in the east behind the warehouse; the warehouse shadow lies across the ramp.
- **Objects:** 9 · **relations:** 4 · **movers:** `gate_01` (scripted_path) · **close passes:** `cone_01`, `barrier_02` · **curb/ramp:** ramp `ramp_01`

### G-YJ-03 · pair 2 · shadow: no

> At midday, with the sun almost overhead, the Jackal delivers a box from the back of a parked van, up the curb and across a small plaza to the side door of the café building. The plaza has two planters with a tree in each, a log seat, a small rock beside a stump, a street light and a warning sign, and a sedan and a taxi are parked nose to tail along the street. A pedestrian cuts diagonally across the plaza in front of the robot, and the robot has to brush past a planter and the log seat.

- **Task:** Carry a box from the parked van, up the curb, across the plaza to the café's side door. Payload: yes.
- **Lights (1):** sun 12°/72°. Midday sun almost overhead; the planted trees throw short shadows over the plaza route.
- **Objects:** 14 · **relations:** 4 · **movers:** `ped_01` (scripted_path) · **close passes:** `planter_01`, `log_01` · **curb/ramp:** curb `curb_01`

### G-YJ-04 · pair 2 · shadow: yes, `yard_fixed`

> In long golden light from a low western sun, the Jackal takes a parcel from the yard gate, up and over a ramp at the yard exit, across the service road, and up over the curb on the far side to the back door of the long building. A dumpster and a crate stand by the back door, a fence runs along the yard with a small tree by the gate, and a stop sign and a traffic cone mark the crossing. A delivery van drives along the service road across the robot's path while the sliding gate rolls shut behind it. The robot passes close to the stop sign and the traffic cone, and its shadow should be visible from the yard camera.

- **Task:** Carry a parcel from the yard gate, over the ramp, across the service road and up the far curb to the building's back door. Payload: yes.
- **Lights (1):** sun 275°/12°. Low western sun in golden light; long shadows of the fence and the building lie across the road.
- **Objects:** 9 · **relations:** 4 · **movers:** `van_01` (scripted_path), `gate_01` (scripted_path) · **close passes:** `sign_01`, `cone_01` · **curb/ramp:** ramp `ramp_01`, curb `curb_01`

### G-YJ-05 · pair 3 · shadow: yes, `yard_fixed`

> On a crisp mid-morning, with the sun climbing in the east, the Jackal patrols from the car park up the curb and along the pavement to the gate in the fence at the end of the street. An SUV is parked next to the curb, a traffic light stands at the corner, two bollards guard the pavement, and a construction barrier and a cone block off a work area beside the gate. A taxi pulls out of the car park across the robot's path and a pedestrian crosses the pavement ahead of it; the robot runs close past the traffic light and a bollard. Keep the robot's shadow visible from the yard camera.

- **Task:** Patrol from the car park, up the curb, along the pavement to the gate. Payload: no.
- **Lights (1):** sun 92°/32°. Crisp mid-morning sun climbing in the east; the traffic light and the SUV shadow the pavement.
- **Objects:** 10 · **relations:** 4 · **movers:** `taxi_01` (scripted_path), `ped_01` (scripted_path) · **close passes:** `tl_01`, `bollard_01` · **curb/ramp:** curb `curb_01`

### G-YJ-06 · pair 3 · shadow: no

> At dusk, with the sun just above the western rooftops and the floodlight on the warehouse wall switched on, the Jackal carries a toolbox across the yard, up and over the ramp, and along the warehouse wall to its side door. The yard is crowded: a truck and a delivery van parked side by side, a dumpster, three crates, a log, two construction barriers along the edge of the ramp, and a tall tree and a bush by the long fence at the back. A pedestrian walks across the route just before the ramp as the robot reaches it, and the robot passes close between a crate and a barrier.

- **Task:** Carry a toolbox across the yard, over the ramp, to the warehouse's side door. Payload: yes.
- **Lights (2):** sun 280°/4°, spot `spot_flood`. Dusk: the sun just above the western rooftops, plus a floodlight on the warehouse wall aimed at the ramp.
- **Objects:** 14 · **relations:** 5 · **movers:** `ped_01` (scripted_path) · **close passes:** `crate_01`, `barrier_02` · **curb/ramp:** ramp `ramp_01`

### G-YJ-07 · pair 4 · shadow: no

> On a hazy afternoon, with the sun high in the north-west, the Jackal drives from the edge of the small park, down the curb, across the road, and up and over a ramp to the entrance of the shop opposite. The park side has an oak tree with a stump beside it, a large rock and a bush; the shop side has a planter box beside the ramp and a warning sign next to a street light. A sedan drives along the road across the robot's path, and the shop's sliding gate rolls open ahead of the robot while it is still on the park side. The robot passes close by the stump and the planter box.

- **Task:** Drive from the park edge, down the curb, across the road and over the ramp to the shop entrance. Payload: no.
- **Lights (1):** sun 315°/50°. Hazy afternoon sun high in the north-west; the oak and the shop shadow parts of the route.
- **Objects:** 10 · **relations:** 3 · **movers:** `sedan_01` (scripted_path), `gate_01` (scripted_path) · **close passes:** `stump_01`, `planter_01` · **curb/ramp:** curb `curb_01`, ramp `ramp_01`

### G-YJ-08 · pair 4 · shadow: yes, `chase`

> Late on a summer afternoon, the low western sun throws long tree shadows across the street as the Jackal carries a package along the pavement from one house to its neighbour. A hatchback parked across the pavement forces it down the curb and along the edge of the road for a stretch. The street is lined with three trees, two bushes, a suburban fence with a planter in front of it, a street light and a pair of traffic cones; a pedestrian walks the other way along the pavement and steps across the robot's path. The robot passes close by the hatchback and a cone, and the chase camera should keep its shadow in view.

- **Task:** Carry a package along the pavement from one house to the next, detouring down the curb around a parked hatchback. Payload: yes.
- **Lights (1):** sun 290°/11°. Low western sun late on a summer afternoon; long tree shadows lie across the pavement and the road.
- **Objects:** 14 · **relations:** 3 · **movers:** `ped_01` (scripted_path) · **close passes:** `car_01`, `cone_01` · **curb/ramp:** curb `curb_01`

### G-YJ-09 · pair 5 · shadow: yes, `yard_fixed`

> In bright late-morning sun from the north, the Jackal carries a parcel from the street, up the ramp at the corner and through the open gateway of the community garden, stopping beside the large rock at the back. The garden, ringed by a low fence with a pair of bollards at its gateway, has two planter boxes side by side, a stump, and a small tree with a bush at its foot. A pedestrian strolls across the garden in front of the robot, and the robot passes close between the two bollards. Its shadow should be visible from the yard camera.

- **Task:** Carry a parcel from the street, up the corner ramp, through the garden gateway to the large rock. Payload: yes.
- **Lights (1):** sun 5°/48°. Bright late-morning sun from the north; the fence and the tree shadow the gateway.
- **Objects:** 10 · **relations:** 4 · **movers:** `ped_01` (scripted_path) · **close passes:** `bollard_01`, `bollard_02` · **curb/ramp:** ramp `ramp_01`

### G-YJ-10 · pair 5 · shadow: no

> In the early evening, with the sun low in the west and a floodlight over the depot entrance switched on, the Jackal leaves the depot through the sliding gate, drops down the curb, crosses the street, climbs the far curb and parks beside the bollards in front of the corner shop. Inside the depot fence are a truck, a dumpster, a stack of two crates and three construction cones in a row; across the street, the corner shop has a planter box by its door, a traffic light and two bollards, and a sedan is parked along the far curb. The sliding gate rolls open ahead of the robot while it is still beside the truck, and a taxi drives along the street as it crosses; it passes close by the dumpster and the traffic light.

- **Task:** Drive out of the depot through the gate, down the curb, across the street, up the far curb to the shop's bollards. Payload: no.
- **Lights (2):** sun 245°/9°, spot `spot_flood`. Early evening: low sun in the west, plus a floodlight over the depot entrance aimed at the gate.
- **Objects:** 17 · **relations:** 5 · **movers:** `gate_01` (scripted_path), `taxi_01` (scripted_path) · **close passes:** `dumpster_01`, `tl_01` · **curb/ramp:** curb `curb_01`, curb `curb_02`


## Track G: yard × humanoid

### G-YH-01 · pair 1 · shadow: no

> In the early morning, with the sun just up in the east, the humanoid walks from the yard gate across the yard to the log seat under the oak tree. A dumpster with two crates beside it stands near the gate, a planter box next to a bush sits in the middle of the yard, and a large rock lies by the log seat. The sliding gate rolls shut behind the humanoid and a pedestrian cuts across the yard in front of it; it walks close past a crate and the planter box.

- **Task:** Walk from the yard gate across the yard to the log seat under the oak tree. Payload: no.
- **Lights (1):** sun 82°/6°. Early-morning sun just up in the east; long shadows of the dumpster and the oak across the yard.
- **Objects:** 10 · **relations:** 5 · **movers:** `gate_01` (scripted_path), `ped_01` (scripted_path) · **close passes:** `crate_01`, `planter_01` · **curb/ramp:** none

### G-YH-02 · pair 1 · shadow: yes, `yard_fixed`

> In warm late-afternoon light from the west, the humanoid walks out of the café, steps down the curb, crosses the street and waits at the corner under the traffic light. Outside the café are two planter boxes, a street light and a stop sign; along the street a delivery van, an SUV and a hatchback are parked, and the corner has two bollards beside the traffic light, a bush and a small tree. A taxi drives along the street across its path and a pedestrian comes the other way over the crossing; the humanoid walks close past the stop sign and the delivery van. Its shadow should be visible from the yard camera.

- **Task:** Walk out of the café, down the curb, across the street to the corner under the traffic light. Payload: no.
- **Lights (1):** sun 265°/21°. Warm late-afternoon sun from the west; the parked van shadows the crossing.
- **Objects:** 15 · **relations:** 4 · **movers:** `taxi_01` (scripted_path), `ped_01` (scripted_path) · **close passes:** `sign_01`, `van_01` · **curb/ramp:** curb `curb_01`

### G-YH-03 · pair 2 · shadow: yes, `yard_fixed`

> Around mid-morning, with the sun in the north-east, the humanoid crosses the courtyard from the workshop door to the closed gate on the far side. It passes a stack of two crates, a log and a stump, a planter box with a bush beside it, and a construction barrier set out in front of the gate. A pedestrian walks across the courtyard in front of it, and it walks close by the log and the construction barrier. The yard camera should show its shadow.

- **Task:** Walk from the workshop door across the courtyard to the closed gate. Payload: no.
- **Lights (1):** sun 40°/36°. Mid-morning sun in the north-east; the workshop shadows the start of the route.
- **Objects:** 10 · **relations:** 3 · **movers:** `ped_01` (scripted_path) · **close passes:** `log_01`, `barrier_01` · **curb/ramp:** none

### G-YH-04 · pair 2 · shadow: no

> At sunset, with the sun right on the western horizon and the floodlight above the garage door switched on, the humanoid walks from the garage across the car park to the fence on the far side. The car park holds a sedan, an SUV, a van and a taxi parked in a row, a dumpster in the corner, three traffic cones around a work area, two street lights and a tall tree in a planter at the edge. A hatchback reverses out of its space across the humanoid's path, and the humanoid walks close past the van and a traffic cone.

- **Task:** Walk from the garage door across the car park to the far fence. Payload: no.
- **Lights (2):** sun 272°/2°, spot `spot_flood`. Sunset: the sun on the western horizon, plus a floodlight above the garage door aimed across the car park.
- **Objects:** 15 · **relations:** 4 · **movers:** `car_01` (scripted_path) · **close passes:** `van_01`, `cone_01` · **curb/ramp:** none

### G-YH-05 · pair 3 · shadow: no

> Around noon, with a high sun in the north, the humanoid walks from the street, over a ramp, and across the terrace in front of the offices to the far end by the tall tree. The terrace has three planter boxes in a row, two logs laid out as seats, a stump, a bush, a street light and a warning sign beside the ramp; a delivery van is parked in the street and a suburban fence closes the far end. A pedestrian comes over the ramp the other way as the humanoid crosses it, and it walks close by the warning sign and a planter box.

- **Task:** Walk from the street over the ramp and across the terrace to the tall tree at the far end. Payload: no.
- **Lights (1):** sun 8°/64°. Noon sun high in the north; the offices and the tree shadow the terrace.
- **Objects:** 14 · **relations:** 4 · **movers:** `ped_01` (scripted_path) · **close passes:** `sign_01`, `planter_01` · **curb/ramp:** ramp `ramp_01`

### G-YH-06 · pair 3 · shadow: yes, `chase`

> Early on a bright morning, with the sun low in the south-east, the humanoid walks the length of the back lane from the delivery yard to the side gate, past a row of buildings. The lane is cluttered: a dumpster, three crates with two of them stacked, two construction barriers side by side with a traffic cone in front of the barriers, a log, a bush and a small tree, and a delivery van is parked at the yard end. The side gate rolls open ahead of the humanoid while it is still near the delivery yard, and a pedestrian walks across the lane in front of it; the humanoid squeezes between the dumpster and a construction barrier. The chase camera should keep its shadow in view.

- **Task:** Walk the length of the back lane from the delivery yard to the side gate. Payload: no.
- **Lights (1):** sun 120°/13°. Bright early-morning sun low in the south-east; the buildings throw long shadows across the lane.
- **Objects:** 15 · **relations:** 3 · **movers:** `gate_01` (scripted_path), `ped_01` (scripted_path) · **close passes:** `dumpster_01`, `barrier_01` · **curb/ramp:** none

### G-YH-07 · pair 4 · shadow: yes, `yard_fixed`

> On a clear mid-afternoon, with the sun in the north-west, the humanoid walks out of the little park, crosses the street and steps up the curb onto the pavement in front of the corner house. The park edge has a small rock beside a stump and a tree; the pavement has a street light, a pair of bollards and a planter box by the house's suburban fence. A hatchback drives along the street just as the humanoid crosses it, and the humanoid walks close by the street light and a bollard. Its shadow should be visible from the yard camera.

- **Task:** Walk out of the park, across the street and up the curb to the pavement in front of the corner house. Payload: no.
- **Lights (1):** sun 300°/42°. Clear mid-afternoon sun in the north-west; the house and the street light shadow the pavement.
- **Objects:** 10 · **relations:** 3 · **movers:** `car_01` (scripted_path) · **close passes:** `light_01`, `bollard_01` · **curb/ramp:** curb `curb_01`

### G-YH-08 · pair 4 · shadow: no

> Just after dawn, with a pale sun low in the east, the humanoid walks from the loading area, over a ramp, into the back yard and across to the dumpster by the back fence. A truck is backed up to the loading area, a pair of construction barriers line the sides of the ramp, and the back yard has a stack of crates, a stump and a bush. The sliding gate into the back yard rolls open well ahead of the humanoid while it is still beside the truck, and a pedestrian walks up the yard towards it; the humanoid passes close by a barrier and the stack of crates.

- **Task:** Walk from the loading area over the ramp, through the gate into the back yard, to the dumpster by the back fence. Payload: no.
- **Lights (1):** sun 95°/5°. Pale sun just after dawn, low in the east; the truck's long shadow lies across the ramp.
- **Objects:** 11 · **relations:** 4 · **movers:** `gate_01` (scripted_path), `ped_01` (scripted_path) · **close passes:** `barrier_01`, `crate_01` · **curb/ramp:** ramp `ramp_01`

### G-YH-09 · pair 5 · shadow: no

> Late in the evening, with only a sliver of sun left in the west and the floodlight over the yard gate switched on, the humanoid walks from the back of the house, along the side yard, to the gate onto the street. The side yard is narrow and busy: a hatchback parked along the fence, a dumpster with two crates beside it, a log, a stump, a bush, a small tree, a planter box and a traffic cone, with a plank fence on the other side. The yard gate slides open ahead of it while it is still behind the house, and the humanoid has to pass close between the hatchback and the dumpster.

- **Task:** Walk from the back of the house along the side yard to the street gate. Payload: no.
- **Lights (2):** sun 238°/3°, spot `spot_flood`. Late evening: a sliver of sun low in the west, plus the floodlight over the yard gate aimed back along the side yard.
- **Objects:** 14 · **relations:** 3 · **movers:** `gate_01` (scripted_path) · **close passes:** `car_01`, `dumpster_01` · **curb/ramp:** none

### G-YH-10 · pair 5 · shadow: yes, `yard_fixed`

> On a sunny late morning, with the sun in the north-east, the humanoid crosses the park from the tall rock at one end to the open gate in the low fence at the other. On the way it passes an oak tree, a cone-shaped tree, a log with a stump beside it and a pair of bushes. Two pedestrians stroll through the park, one crossing in front of the humanoid and one walking towards it; it walks close by the log and the cone-shaped tree. Keep its shadow visible from the yard camera.

- **Task:** Walk across the park from the tall rock to the open gate. Payload: no.
- **Lights (1):** sun 50°/46°. Sunny late-morning sun in the north-east; the trees shadow the middle of the route.
- **Objects:** 11 · **relations:** 3 · **movers:** `ped_01` (scripted_path), `ped_02` (scripted_path) · **close passes:** `log_01`, `tree_02` · **curb/ramp:** none


## Dev / burn-in prompts (tuning only, never reported)

### DEV-AJ-1 · apartment_v1 × jackal · shadow: yes, `doorway_fixed`

> With the late-afternoon sun coming through the west window, the Jackal carries a parcel from the hall into the kitchen and parks by the fridge. The hall has a bench under a coat rack; the kitchen has the fridge, the sink between two base cabinets, the stove, and a kitchen bar with a trash can beside it. A cleaning cart crosses the hall on its way to the store room, and the robot passes close by the bench and the end of the kitchen bar. The robot's shadow should be visible from the doorway camera.

- **Task:** Carry a parcel from the hall into the kitchen and park by the fridge. Payload: yes.
- **Lights (1):** sun 258°/25°. Late-afternoon sun through the west window of the kitchen, reaching the doorway; no lamps.
- **Objects:** 10 · **relations:** 3 · **movers:** `cart_01` (scripted_path) · **close passes:** `bench_01`, `bar_01` · **curb/ramp:** none

### DEV-AJ-2 · apartment_v1 × jackal · shadow: no

> In the evening, by the light of the ceiling spot in the study and the floor lamp in the lounge, the Jackal drives from the study into the lounge, over a short ramp on the way, and parks by the sofa. The study has a desk, a desk chair, an open bookcase and a lamp on the desk; the lounge has a lounge sofa, two lounge chairs, a coffee table on the round rug, the floor lamp, a television on its cabinet and a potted plant. The study door swings open ahead of the robot while it is still beside the desk, and a cleaning cart crosses the lounge; the robot passes close by a lounge chair and the potted plant.

- **Task:** Drive from the study, over the ramp, into the lounge and park by the sofa. Payload: no.
- **Lights (2):** spot `spot_study`, point `lamp_floor`. Evening, no sun: the ceiling spot in the study and the floor lamp in the lounge.
- **Objects:** 15 · **relations:** 3 · **movers:** `study_door_01` (hinge), `cart_01` (scripted_path) · **close passes:** `lounge_chair_01`, `plant_01` · **curb/ramp:** ramp `ramp_01`

### DEV-AH-1 · apartment_v1 × humanoid · shadow: yes, `chase`

> In bright morning sun from the east window, the humanoid walks from the bedroom, through the living room, to the front hall. The bedroom has a single bed with a side table and a lamp on it; the living room has an armchair beside a floor lamp, a low open bookcase and a trash can; there is a coat rack in the hall. A cleaning cart rolls across the living room in front of it, and it walks close past the armchair and the floor lamp. The chase camera should keep its shadow in view.

- **Task:** Walk from the bedroom through the living room to the front hall. Payload: no.
- **Lights (1):** sun 90°/26°. Bright morning sun through the east window of the living room; no lamps.
- **Objects:** 9 · **relations:** 3 · **movers:** `cart_01` (scripted_path) · **close passes:** `armchair_01`, `floor_lamp_01` · **curb/ramp:** none

### DEV-YJ-1 · street_yard_v1 × jackal · shadow: no

> At midday, under a high sun, the Jackal takes a parcel from the shop door, across the street and up and over a short ramp to the house opposite. Outside the shop are a planter box, a stop sign and a bollard; a sedan is parked along the street, and the house has a bush along its suburban fence and a small tree. A taxi drives along the street across the robot's path, and the robot passes close by the bollard and the stop sign.

- **Task:** Carry a parcel from the shop door, across the street and over the ramp to the house. Payload: yes.
- **Lights (1):** sun 2°/70°. Midday sun high overhead; the shop and the parked sedan shadow the crossing.
- **Objects:** 10 · **relations:** 3 · **movers:** `taxi_01` (scripted_path) · **close passes:** `bollard_01`, `sign_01` · **curb/ramp:** ramp `ramp_01`

### DEV-YH-1 · street_yard_v1 × humanoid · shadow: yes, `yard_fixed`

> In late-afternoon sun from the west, the humanoid walks from the yard gate across the yard to the workshop door. The yard holds a truck and a van, a dumpster, three crates with two of them stacked, a log, a pair of traffic cones, a bush, an oak tree and a planter box by the workshop. The sliding gate closes behind it and a pedestrian crosses the yard in front of it; it walks close past the dumpster and a crate. Keep its shadow visible from the yard camera.

- **Task:** Walk from the yard gate across the yard to the workshop door. Payload: no.
- **Lights (1):** sun 270°/19°. Late-afternoon sun from the west; the truck and the oak shadow the route.
- **Objects:** 15 · **relations:** 3 · **movers:** `gate_01` (scripted_path), `ped_01` (scripted_path) · **close passes:** `dumpster_01`, `crate_01` · **curb/ramp:** none

### DEV-YH-2 · street_yard_v1 × humanoid · shadow: no

> Early in the morning, with the sun low in the east, the humanoid walks from the street, over a ramp, to the terrace in front of the offices. Two planter boxes stand just past the ramp; before it are a warning sign next to a street light and a single bollard, and the terrace has a log, a stump and a bush. A pedestrian comes over the ramp towards it, and it walks close by the warning sign and the bollard.

- **Task:** Walk from the street over the ramp to the terrace. Payload: no.
- **Lights (1):** sun 85°/11°. Early-morning sun low in the east; the offices shadow the ramp.
- **Objects:** 10 · **relations:** 3 · **movers:** `ped_01` (scripted_path) · **close passes:** `sign_01`, `bollard_01` · **curb/ramp:** ramp `ramp_01`

<!-- END GENERATED -->
