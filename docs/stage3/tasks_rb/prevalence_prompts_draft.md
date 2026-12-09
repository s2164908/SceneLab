# Prevalence-arm prompts: RB draft

> **DRAFT for the operator's review. Not signed, not frozen.** Drafted on 23 Oct 2026 by the RB drafting agent (an AI lane) under the operator's decision of 23 Oct 2026: "Have a lane draft the Track G prompts and the Track R GoalSpec review for my review (item 10)". The operator reviews, edits and signs these prompts; until then they are not an input to any run.

| Operator sign-off | |
|---|---|
| Reviewed and signed by | *(blank)* |
| Date | *(blank)* |
| Changes made at review | *(blank)* |

## What this is

Sixteen robot-scene prompts for the prevalence arm ([05 §8.1](../05_environments_assets_and_benchmarks.md#81-counts), [06 §2.1](../06_evaluation_protocol.md#21-studies-tracks-and-cells-s-full)): 8 per family, 4 per family × robot (`apartment_v1` and `street_yard_v1` × Clearpath Jackal and kinematic humanoid avatar). Each prompt gets one MA-static root, one execution and 3 replays. The arm's estimand is the prevalence-arm gap rate, reported beside H-E ([06 §4.3](../06_evaluation_protocol.md#43-secondary-outcomes-estimates-no-significance-language)): how often a scene that passes every static gate fails dynamically, on prompts written **without** the hazard template.

| File | Content |
|---|---|
| [`prevalence_prompts.json`](prevalence_prompts.json) | The prompts in machine-readable form: id, family, robot, prefab, `test_profile`, text, text hash, the catalogue ids each prompt names, and its as-written features |
| This file | The same prompts, with RB's reading of each object phrase as catalogue ids |
| [`scripts/check_prevalence_draft.py`](../../../scripts/check_prevalence_draft.py) | Self-check: counts, balance, catalogue ids and wording (run it with `uv run --frozen python scripts/check_prevalence_draft.py`) |

## How the prompts were written

- **Ordinary requests.** Each prompt names a robot, a place in the family, some furniture or street objects, and a task. The task is always to get from one place to another, because that is what a GoalSpec binds (the OB-ROBOT start and goal regions and arrival). Voices and lengths vary, as different users' requests would: first person, imperative and scene description, about 40 to 70 words.
- **Catalogue objects in everyday words.** Prompts name only objects from the family's catalogue object list ("a coat stand", "a dumpster"), never their ids, so the arm measures the static–dynamic gap and not asset substitution.
- **No thresholds.** There are no digits, units, sizes, slopes, speeds, timings or distances. Counts are words ("two armchairs", "a couple of"). There are no catalogue ids and no asset-pack, engine or tutorial names. The script enforces all of this.
- **Not hazard-dense.** The prompts were written the way a user would ask, without aiming at any mix of features. The tallies below were counted after writing, for the operator's information; they were not targets.

## Firewall statement

The RB drafting agent read only these: 05 §1 to §7, §8.1 and §8.3; 06 §2.1 and §4.3; `catalogue/apartment_v1/catalogue.json` and `catalogue/street_yard_v1/catalogue.json`; `src/scenelab/contracts/v2/goal.py`. It opened nothing on the excluded list: the defect library code and fixtures, the validation, defect, traction, flip and canary artefacts, HANDOFF §6 and §7, `docs/status.md`, the registry's gate thresholds, 05 §8.2 and §9, and RA's task drafts. It also did not read 05 §8.4, which is not on the allowed list, or the group's shared session notes, several of which concern traction and threshold work.

**Incidental exposure**, disclosed for the operator to judge. The allowed sections name some seeded-defect ids together with their geometry: 05 §4.2 and §4.3 give a threshold height, a curb height and ramp slopes tied to D10a, D10b, D12a and D12b; §8.1 lists the dev defects; a comment in `goal.py` gives a curb height. 05 §4.3 also says that every outdoor Jackal Track G prompt includes a curb or ramp. No prompt states a height or a slope. Two of the four yard Jackal prompts mention a ramp (PV-11) or a curb (PV-12), because a street request plausibly would. If that looks like the Track G rule leaking in, the operator may prefer to rewrite them.

## Summary

| Id | Family | Robot | Words | Object phrases | Something moves |
|---|---|---|---|---|---|
| PV-01 | `apartment_v1` | Jackal | 61 | 7 | no |
| PV-02 | `apartment_v1` | Jackal | 66 | 5 | no |
| PV-03 | `apartment_v1` | Jackal | 55 | 7 | no |
| PV-04 | `apartment_v1` | Jackal | 57 | 7 | yes |
| PV-05 | `apartment_v1` | Humanoid | 49 | 7 | no |
| PV-06 | `apartment_v1` | Humanoid | 67 | 7 | no |
| PV-07 | `apartment_v1` | Humanoid | 55 | 7 | no |
| PV-08 | `apartment_v1` | Humanoid | 58 | 5 | yes |
| PV-09 | `street_yard_v1` | Jackal | 59 | 7 | no |
| PV-10 | `street_yard_v1` | Jackal | 69 | 6 | yes |
| PV-11 | `street_yard_v1` | Jackal | 64 | 5 | no |
| PV-12 | `street_yard_v1` | Jackal | 53 | 5 | no |
| PV-13 | `street_yard_v1` | Humanoid | 41 | 5 | no |
| PV-14 | `street_yard_v1` | Humanoid | 55 | 7 | yes |
| PV-15 | `street_yard_v1` | Humanoid | 56 | 6 | no |
| PV-16 | `street_yard_v1` | Humanoid | 53 | 7 | no |

**As-written tallies** (descriptive; from the self-check): something moves in 4 of 16 prompts (a cleaning cart, a door, a reversing car and a person walking); light or time of day is mentioned in 9; a curb or ramp is mentioned in 2 (both yard Jackal); shade is mentioned in 1 (PV-15); a payload appears in 1 (PV-03, the Jackal carries a parcel).

## The prompts

Each object phrase lists the catalogue ids a reader could take it to name, RB's own reading first. These readings are for review and the self-check only: the compiler sees only the prompt text.

### PV-01 · `apartment_v1` · Jackal

> Set up a small flat with a hall, a living room and a kitchen. The Jackal starts just inside the front door and drives through to the kitchen, stopping next to the fridge. The living room has a sofa, a coffee table and a TV cabinet; the kitchen has a sink, a stove and a run of cabinets along one wall.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| sofa | `lounge_sofa` | 1 |
| coffee table | `table_coffee` | 1 |
| TV cabinet | `cabinet_television` | 1 |
| fridge | `kitchen_fridge_large` | 1 |
| sink | `kitchen_sink` | 1 |
| stove | `kitchen_stove` | 1 |
| a run of cabinets | `kitchen_cabinet`, `kitchen_cabinet_drawer` | unstated |

As written: Shell: hall, living room, kitchen, front door; Movers: none; Light: not mentioned; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

### PV-02 · `apartment_v1` · Jackal

> I'd like to test our Jackal in the study of a small apartment. There's a desk with an office chair under the window, a tall bookshelf, a floor lamp in the corner and a couple of moving boxes by the wall. The robot comes in from the hallway and drives over to the desk. Make it late afternoon, with the sun coming in through the window.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| desk | `desk` | 1 |
| office chair | `chair_desk` | 1 |
| tall bookshelf | `wooden_bookshelf_worn`, `bookcase_open`, `bookcase_closed_wide` | 1 |
| floor lamp | `lamp_round_floor` | 1 |
| moving boxes | `cardboard_box_closed`, `cardboard_box_open` | 2 |

As written: Shell: study, hallway, window; Movers: none; Light: late-afternoon sun through the window; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

### PV-03 · `apartment_v1` · Jackal

> Make an apartment scene where the Jackal carries a parcel from the kitchen to the bedroom. The bedroom has a double bed, a side table with a small lamp on it and a coat stand by the door, and the bedroom door is left half open. The kitchen only needs a counter and a fridge.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| double bed | `bed_double` | 1 |
| side table | `side_table` | 1 |
| small lamp | `lamp_square_table` | 1 |
| coat stand | `coat_rack_standing` | 1 |
| bedroom door (left half open) | `door_leaf` | 1 |
| counter | `kitchen_cabinet`, `kitchen_cabinet_drawer`, `kitchen_bar` | unstated |
| fridge | `kitchen_fridge_large` | 1 |

As written: Shell: kitchen, bedroom; Movers: none; Light: not mentioned; Curb or ramp: none; Shade or shadow mentioned: no; Payload: yes.

### PV-04 · `apartment_v1` · Jackal

> Evening in a family apartment. The Jackal drives from the living room into the kitchen while a cleaning cart is wheeled along the hallway between the two rooms. The living room has a rug, an armchair with a floor lamp switched on beside it, a round dining table with two chairs, and a couple of potted plants.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| cleaning cart (wheeled along the hallway) | `cleaning_cart` | 1 |
| rug | `rug_rectangle`, `rug_round` | 1 |
| armchair | `armchair_01`, `lounge_chair` | 1 |
| floor lamp | `lamp_round_floor` | 1 |
| round dining table | `round_wooden_table_02`, `table_round` | 1 |
| chairs | `chair` | 2 |
| potted plants | `potted_plant` | 2 |

As written: Shell: living room, kitchen, hallway; Movers: cleaning cart (wheeled along the hallway); Light: evening, floor lamp switched on; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

### PV-05 · `apartment_v1` · Humanoid

> A humanoid robot comes in from the hall and walks across the living room to stand by the window. Furnish the living room comfortably: a big sofa, two armchairs around a coffee table on a rug, a TV on a low cabinet against the wall, and an open bookcase.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| big sofa | `lounge_sofa` | 1 |
| armchairs | `armchair_01`, `lounge_chair` | 2 |
| coffee table | `table_coffee` | 1 |
| rug | `rug_rectangle`, `rug_round` | 1 |
| TV | `television_modern` | 1 |
| low cabinet | `cabinet_television` | 1 |
| open bookcase | `bookcase_open`, `bookcase_open_low` | 1 |

As written: Shell: hall, living room, window; Movers: none; Light: not mentioned; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

### PV-06 · `apartment_v1` · Humanoid

> Build a kitchen and dining area for a humanoid robot. Along one wall there's a sink, a stove and kitchen cabinets, with a tall fridge at the end; a breakfast bar sits in the middle, and a dining table with four chairs is by the window. The humanoid walks from the fridge over to the dining table. It's morning and sunlight is coming in through the window.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| sink | `kitchen_sink` | 1 |
| stove | `kitchen_stove` | 1 |
| kitchen cabinets | `kitchen_cabinet`, `kitchen_cabinet_drawer` | unstated |
| tall fridge | `kitchen_fridge_large` | 1 |
| breakfast bar | `kitchen_bar` | 1 |
| dining table | `table`, `table_round`, `round_wooden_table_02` | 1 |
| chairs | `chair` | 4 |

As written: Shell: kitchen, dining area, window; Movers: none; Light: morning sun through the window; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

### PV-07 · `apartment_v1` · Humanoid

> Late at night in a small apartment, the humanoid robot walks from the bedroom, down the hall and into the kitchen. The bedroom has a single bed and a desk with a chair, the hall has a coat stand and a bench, and the only light on is a small lamp on the kitchen counter.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| single bed | `bed_single` | 1 |
| desk | `desk` | 1 |
| chair | `chair_desk`, `chair` | 1 |
| coat stand | `coat_rack_standing` | 1 |
| bench | `bench` | 1 |
| small lamp | `lamp_square_table` | 1 |
| kitchen counter | `kitchen_cabinet`, `kitchen_cabinet_drawer`, `kitchen_bar` | unstated |

As written: Shell: bedroom, hall, kitchen; Movers: none; Light: night, one small lamp on; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

### PV-08 · `apartment_v1` · Humanoid

> A humanoid robot walks out of a cluttered store room, through the door into the hall, and stops beside the bench there. The store room has some cardboard boxes, a low shelf and a cleaning cart parked against the wall. The door to the hall is closed at first and gets opened as the robot heads towards it.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| door to the hall (opened) | `door_leaf` | 1 |
| bench | `bench` | 1 |
| cardboard boxes | `cardboard_box_closed`, `cardboard_box_open` | unstated |
| low shelf | `bookcase_open_low` | 1 |
| cleaning cart (parked) | `cleaning_cart` | 1 |

As written: Shell: store room, hall; Movers: door to the hall (opened); Light: not mentioned; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

### PV-09 · `street_yard_v1` · Jackal

> An outdoor scene on a quiet residential street. The Jackal drives along the pavement from the end of the block to the front gate of one of the houses. Put a few parked cars along the road, some trees and bushes in the front gardens, a street light, and low fences along the front of the houses. Mid-morning, sunny.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| houses | `building_a`, `building_b`, `building_c`, `building_d`, `building_e`, `building_f` | unstated |
| front gate | `gate_leaf` | 1 |
| parked cars | `sedan`, `hatchback`, `suv` | unstated |
| trees | `tree_default`, `tree_oak`, `tree_simple`, `tree_small`, `tree_large`, `tree_cone` | unstated |
| bushes | `bush`, `bush_large` | unstated |
| street light | `street_light`, `street_light_curved` | 1 |
| low fences | `fence_low`, `fence_suburban` | unstated |

As written: Shell: pavement, road, front gardens; Movers: none; Light: sunny mid-morning; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

### PV-10 · `street_yard_v1` · Jackal

> Our Jackal is a delivery robot. Build the parking lot behind a small shop: a delivery van and a couple of cars parked in the bays, a dumpster by the back wall, some crates stacked by the back door and a few traffic cones. The Jackal drives across the lot from the street to the shop's back door while one of the cars slowly reverses out of its space.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| small shop | `building_a`, `building_b`, `building_c`, `building_d`, `building_e`, `building_f` | 1 |
| delivery van | `delivery_van` | 1 |
| cars (one reverses out of its space) | `sedan`, `hatchback`, `suv` | 2 |
| dumpster | `dumpster` | 1 |
| crates | `crate` | unstated |
| traffic cones | `traffic_cone`, `construction_cone` | unstated |

As written: Shell: parking lot, street; Movers: cars (one reverses out of its space); Light: not mentioned; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

### PV-11 · `street_yard_v1` · Jackal

> Make a small park for testing the Jackal off the road. A paved path runs across a lawn, with a big oak tree, a couple of large rocks, a fallen log and an old tree stump on the grass beside it. The Jackal leaves the road, goes up the little ramp onto the path and follows it to the planters at the far side.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| big oak tree | `tree_oak` | 1 |
| large rocks | `rock_large` | 2 |
| fallen log | `log` | 1 |
| tree stump | `stump` | 1 |
| planters | `planter_suburban`, `planter_box` | unstated |

As written: Shell: paved path, lawn, road, ramp; Movers: none; Light: not mentioned; Curb or ramp: ramp; Shade or shadow mentioned: no; Payload: no.

### PV-12 · `street_yard_v1` · Jackal

> The pavement outside the corner shop is closed for roadworks, fenced off with construction barriers, cones and a warning sign, and a truck is parked at the curb. The Jackal has to get from the far end of the street to the shop entrance, going around the roadworks however it can. Late afternoon.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| corner shop | `building_a`, `building_b`, `building_c`, `building_d`, `building_e`, `building_f` | 1 |
| construction barriers | `construction_barrier` | unstated |
| cones | `construction_cone`, `traffic_cone` | unstated |
| warning sign | `sign_warning` | 1 |
| truck | `truck` | 1 |

As written: Shell: pavement, street, curb; Movers: none; Light: late afternoon; Curb or ramp: curb; Shade or shadow mentioned: no; Payload: no.

### PV-13 · `street_yard_v1` · Humanoid

> A humanoid robot crossing a small town square to the cafe on the far side, on a bright day. Put a few planters, a couple of trees and some bollards around the square, and a curved street lamp in the middle.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| cafe | `building_a`, `building_b`, `building_c`, `building_d`, `building_e`, `building_f` | 1 |
| planters | `planter_suburban`, `planter_box` | unstated |
| trees | `tree_default`, `tree_oak`, `tree_simple`, `tree_small`, `tree_large`, `tree_cone` | 2 |
| bollards | `bollard` | unstated |
| curved street lamp | `street_light_curved` | 1 |

As written: Shell: town square; Movers: none; Light: bright day; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

### PV-14 · `street_yard_v1` · Humanoid

> Evening on a shopping street. A humanoid robot walks along the pavement towards the stop sign at the end of the block while a person walks towards it from the other direction. There are bollards along the edge of the road, planter boxes outside the shops, a couple of cone-shaped trees and some street lights.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| person (walking towards the robot) | `pedestrian` | 1 |
| stop sign | `sign_stop` | 1 |
| bollards | `bollard` | unstated |
| planter boxes | `planter_box` | unstated |
| shops | `building_a`, `building_b`, `building_c`, `building_d`, `building_e`, `building_f` | unstated |
| cone-shaped trees | `tree_cone` | 2 |
| street lights | `street_light`, `street_light_curved` | unstated |

As written: Shell: pavement, road; Movers: person (walking towards the robot); Light: evening; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

### PV-15 · `street_yard_v1` · Humanoid

> A humanoid robot in a back garden: it walks from the back of the house across the lawn to the garden gate. A big oak tree throws shade over part of the lawn, and there are a couple of planters, a wooden fence around the garden and a few bushes along the fence. Sunny early afternoon.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| house | `building_a`, `building_b`, `building_c`, `building_d`, `building_e`, `building_f` | 1 |
| garden gate | `gate_leaf` | 1 |
| big oak tree | `tree_oak` | 1 |
| planters | `planter_suburban`, `planter_box` | 2 |
| wooden fence | `fence_planks`, `fence_simple` | unstated |
| bushes | `bush`, `bush_large` | unstated |

As written: Shell: back garden, lawn; Movers: none; Light: sunny early afternoon; Curb or ramp: none; Shade or shadow mentioned: yes; Payload: no.

### PV-16 · `street_yard_v1` · Humanoid

> A humanoid robot starts next to a taxi parked on a side street, crosses the road at the traffic lights and walks to the front door of the building opposite. A van and a hatchback are parked further down the road, and there's a stop sign and a street light on the corner.

| Phrase in the prompt | Catalogue ids (first = RB's reading) | Count |
|---|---|---|
| taxi | `taxi` | 1 |
| traffic lights | `traffic_light` | unstated |
| building opposite | `building_a`, `building_b`, `building_c`, `building_d`, `building_e`, `building_f` | 1 |
| van | `van`, `delivery_van` | 1 |
| hatchback | `hatchback` | 1 |
| stop sign | `sign_stop` | 1 |
| street light | `street_light`, `street_light_curved` | 1 |

As written: Shell: side street, road, pavement; Movers: none; Light: not mentioned; Curb or ramp: none; Shade or shadow mentioned: no; Payload: no.

## Open points for the operator

1. **Robot naming.** The Jackal prompts say "Jackal", the robot's product name; the humanoid prompts say "humanoid robot" or "the humanoid". The draft reads the rule against asset names as excluding catalogue, asset-pack and tutorial names, but not the robot's own name, which a user would say. The script fails a prompt that does not name its robot or that names the other one.
2. **Draft catalogues.** The ids were checked against the draft catalogues (`apartment_v1_draft`, `street_yard_v1_draft`), which are frozen in W4 (05 §6.3). The JSON pins the hash of each catalogue, so the script flags a changed catalogue and any id it no longer has.
3. **Light a family cannot render exactly.** PV-07 says "the only light on is a small lamp" (the apartment always has a window sun and 2 to 3 lights) and PV-13 says "on a bright day". They are left as a user would write them; the compiler decides.
4. **Movers.** 4 of the 16 prompts have something moving. That is the draft's sense of an ordinary mix, not a target; the operator may change it.
5. **Not read: 05 §8.4.** It is not on the allowed list, so the draft follows the manager's brief for RB's role. If §8.4 sets a rule for these prompts, the manager can quote it.
