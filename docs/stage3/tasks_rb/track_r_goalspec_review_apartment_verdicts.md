# Track R GoalSpec review, apartment tasks: RB verdicts

> **DRAFT for the operator's review. Not signed.** Drafted on 23 Oct 2026 by the RB drafting agent (an AI lane) under the operator's decision of 23 Oct 2026: "Have a lane draft the Track G prompts and the Track R GoalSpec review for my review (item 10)". RB is the defect-blind reviewer ([05 §1](../05_environments_assets_and_benchmarks.md#1-terms-used-in-this-file)); the operator reviews these verdicts and signs them.

| Operator sign-off | |
|---|---|
| Reviewed and signed by | *(blank)* |
| Date | *(blank)* |
| Changes made at review | *(blank)* |

## Scope and firewall

- **Material.** The package `rb-package-apartment-4c47ad0`, which the manager sent on 23 Oct 2026. It holds a README and eleven tasks, T-A01 to T-A11, each a clean prompt (`prompt.md`) and the GoalSpec v2 compiled from it (`goalspec.json`). The yard tasks come later.
- **Read for this review:** that package only, plus `src/scenelab/contracts/v2/goal.py`, `catalogue/apartment_v1/catalogue.json` and what was already allowed for the prevalence prompts (05 §1 to §7, §8.1 and §8.3; 06 §2.1 and §4.3). E2's branch was not fetched or checked out. No reference scene was seen, so the checks on regions and entity ids below are for plausibility only.
- **Mechanical checks, all passed.** All eleven GoalSpecs validate against `GoalSpec` v2. Each `prompt_sha256` equals the SHA-256 of its `prompt.md` with the trailing newline removed. Every asset id pinned in `hard_constraints` is in the apartment catalogue.
- **Method.** Each GoalSpec was checked against its own prompt only, following the package README: does it require what the prompt asks for, does it require anything the prompt does not, and are the bound fields (start and goal regions, sun) plausibly where the prompt puts them?

## Verdicts at a glance

| Verdict | Meaning |
|---|---|
| **Accept** | The GoalSpec encodes the prompt faithfully |
| **Accept + additions** | Faithful, but the prompt names a room, opening or window that the GoalSpec does not require. Adding it changes nothing in meaning; it makes the task match its prompt and the other tasks |
| **Change** | The GoalSpec misses a requirement the prompt states, or the prompt itself needs rewording |
| **Flag** | The GoalSpec, or the prompt, holds an oddly specific value with no basis in the other. The operator decides; RB does not guess why it is there |

| Task | Robot and trip, as the prompt says | Verdict | Main point |
|---|---|---|---|
| T-A01 | Jackal, hall → living room, parcel | Accept + additions | Add the store room, kitchen, store-room doorway and west window, which the prompt names |
| T-A02 | Jackal, hall → kitchen, parcel, over the kitchen threshold | **Flag** + additions | The prompt gives the parcel a mass of 2 kg; the GoalSpec can only require a payload above 0 kg |
| T-A03 | "A person", hall → living room | **Change** (prompt) + addition | The prompt names no robot; the GoalSpec's humanoid is the only reading, so name it in the prompt |
| T-A04 | "A person", hall → living room, past the sofa, armchair and coffee table | **Change** (prompt) + **Flag** | Name the robot; OB-PROX's 0.65 m distance has no basis in the prompt |
| T-A05 | "A person", hall → living room, long shadows | **Change** (prompt) | Name the robot; confirm whose shadows must be seen |
| T-A06 | Jackal, hall → kitchen, parcel | Accept | |
| T-A07 | Jackal, hall → living room, parcel, over the living-room threshold | Accept | |
| T-A08 | Jackal, hall → living room, parcel, turning through the doorway | Accept | (Optional: widen the armchair's asset list) |
| T-A09 | Jackal, hall → store room, parcel; store-room door swings shut | **Change** + additions | The prompt says the store room also opens onto the kitchen; the GoalSpec requires neither the kitchen nor that opening |
| T-A10 | Jackal, hall → kitchen, parcel | Accept + addition | Add the west window |
| T-A11 | Jackal, hall → living room, parcel; cart pushed and left mid-room | Accept + additions | Add the kitchen and west window; the cart's end position cannot be bound |

## Per-task verdicts

### T-A01: Accept + additions

> The Jackal carries a parcel from the hall into the living room in late-afternoon light from the west window. The store-room door swings open early on, and a cleaning cart rolls out of the hall towards the store room. Lamps are on in the hall, the living room and the kitchen.

- **Encoded faithfully:** the Jackal (`jackal_0`, `room/jackal`); the payload (`payload_required: true`); the hall and living room; the cart and the store-room door leaf as movers (OB-MOVE, both protected); the sun fixed (OB-LIGHT and `light_fixed`); the three lamps as required lights.
- **Missing (named by the prompt):** the rooms `store` and `kitchen` (the kitchen is implied by its lamp, the store room by its door and the cart's destination), the store-room doorway (`door_store`, as in T-A06, T-A07 and T-A10) and the opening `west_window`.
- **Extra:** none.
- **Bound fields:** the start box is in the hall's usual place and the goal box is the living-room box shared with six other tasks. The sun (azimuth 250°, elevation 30°) fits "late-afternoon light from the west window".

### T-A02: Flag + additions

> The Jackal carries a 2 kg parcel from the hall to the kitchen, rolling over the kitchen threshold, while a cleaning cart crosses the hallway to the store room. The store-room door swings open early on and the afternoon sun comes through the west window.

- **Encoded faithfully:** the Jackal and payload; the hall, kitchen and store room; the cart and the door leaf `door_01` as movers; the kitchen threshold as a required, protected feature that the path must cross (OB-PROX with distance 0); the sun.
- **Flag: the parcel's mass.** This is the only prompt in the package that states a number. The GoalSpec cannot hold it: `ObRobotParams.payload_required` only says that a payload stays above 0 kg, so any candidate with a positive payload satisfies it. The operator should decide whether the prompt keeps "2 kg" (and the mass is knowingly left unbound) or drops it, which changes the prompt hash and needs a recompile.
- **Missing (named by the prompt):** `west_window`, and the store-room doorway `door_store` for consistency with T-A06, T-A07 and T-A10.
- **Threshold range:** the prompt gives no height, so the empty `protected_feature_ranges` is right from the prompt's side. See cross-cutting point 8.
- **Bound fields:** the goal box is the kitchen box shared with T-A06 and T-A10 (see cross-cutting point 3). The sun fits "afternoon sun through the west window".

### T-A03: Change (prompt) + addition

> A person walks from the hall into the living room, crossing the living-room doorway, while a cleaning cart is pushed from the hall towards the store room. Late-afternoon light comes through the west window.

- **Robot.** The prompt names no robot, only "a person". The GoalSpec uses the kinematic humanoid avatar (`hum_0`, `room/humanoid`), which is the only walking figure the apartment family has, so the GoalSpec is the right reading. The prompt should still say what the task is: "A humanoid robot walks from the hall…". Constructing agents read the prompt too. Rewording changes the prompt hash, so the GoalSpec needs a recompile, which should give the same GoalSpec.
- **Encoded faithfully:** the hall, living room and store room; the living-room doorway as a required opening; the cart as a mover; the sun.
- **Missing (named by the prompt):** `west_window`.
- **Doorway crossing:** no obligation forces the path through `door_living`, but a trip from the hall into the living room has to cross a doorway, and this is presumably the only one. Accept as implied.

### T-A04: Change (prompt) + Flag

> A person walks from the hall into the living room, past the sofa, the armchair and the coffee table, in late-afternoon light from the west window. A cleaning cart is pushed from the hall towards the store room on the way.

- **Robot:** as in T-A03, name the humanoid robot in the prompt.
- **Encoded faithfully:** the rooms, the west window, the cart as a mover, the sun, and the sofa, armchair and coffee table as required objects. "Past the sofa, the armchair and the coffee table" is encoded as OB-PROX over all three (`min_count: 3`), which matches the prompt.
- **Flag: `max_distance_m: 0.65`.** "Past" sets no distance. The contract needs one for OB-PROX, but 0.65 m comes from nowhere in the prompt. If the compiler applies one written rule to every "past X" phrase, record the rule and accept. If not, the operator should set the distance, or drop OB-PROX and keep only the three required objects.
- **Optional:** the armchair is pinned to `armchair_01`; the catalogue's `lounge_chair` is also a reasonable armchair. Widening the list to both matches the prompt more closely. The same applies to T-A08.

### T-A05: Change (prompt)

> A person walks from the hall into the living room while the late-afternoon sun shines in through the west window and casts long shadows across the floor. A cleaning cart is pushed from the hall towards the store room, and the lamps in the hall, living room and kitchen are on.

- **Robot:** as in T-A03, name the humanoid robot in the prompt.
- **Encoded faithfully:** all four rooms, the west window, the three lamps, the cart as a mover, the sun. Elevation 30° gives shadows about 1.7 times an object's height, which fits "long shadows".
- **Shadows: a question, not a change.** The prompt wants sun shadows seen on the floor but names no subject. The GoalSpec requires the shadows of both the walker (`hum_0`) and the cart (`cart_01`) in `doorway_fixed`, the family's shadow-reference camera, through both `shadow_visible` and OB-SHADOW. The walker is the natural subject. Adding the cart is a reasonable but stronger reading. The minimal faithful reading is `hum_0` alone; the operator should confirm which.

### T-A06: Accept

> The Jackal carries a parcel from the hall to the kitchen in late-afternoon light through the west window; a cleaning cart crosses the hallway on its way to the store room, and the store-room door swings open early on.

Everything the prompt names is required: the robot and payload, the hall, kitchen and store room, the store-room doorway and its leaf (mover), the cart (mover), the west window and the sun. Nothing is extra.

### T-A07: Accept

> The Jackal carries a parcel from the hall into the living room, rolling over the threshold of the living-room doorway, in late-afternoon light from the west window. The store-room door swings open early on and a cleaning cart heads from the hall to the store room; the lamps in the hall, living room and kitchen are lit.

Everything the prompt names is required: the robot and payload; all four rooms; the living-room and store-room doorways; the living-room threshold as a protected feature that the path must cross (OB-PROX with distance 0); the store-room door leaf and the cart as movers; the three lamps; the west window; the sun. Nothing is extra. The prompt gives no threshold height, and the GoalSpec gives no range (see cross-cutting point 8).

### T-A08: Accept

> The Jackal carries a parcel from the hall into the living room, turning through the doorway, while a cleaning cart crosses the hall towards the store room. The living room has a sofa, an armchair, a coffee table and a potted plant, and late-afternoon light comes through the west window.

Everything the prompt names is required: the robot and payload, the rooms, the living-room doorway, the west window, the cart (mover), the sun, and the four living-room objects. The prompt only places the furniture in the room and does not say the robot passes it, so the GoalSpec rightly adds no OB-PROX (compare T-A04). Optional: widen the armchair's asset list, as in T-A04.

### T-A09: Change + additions

> The Jackal brings a parcel from the hall into the store room. The store-room door swings shut early in the trip, and a cleaning cart is on the move in the hall. The store room also opens onto the kitchen, and the late-afternoon sun comes in through the west window.

- **Encoded faithfully:** the robot and payload; the hall and store room; the store-room door leaf and the cart as movers; the sun.
- **Change: missing requirements the prompt states.** "The store room also opens onto the kitchen" is a direct statement about the scene, but the GoalSpec requires neither the room `kitchen` nor the opening between the store room and the kitchen. Add both, using the reference scene's id for that opening. Without them, a candidate that drops the kitchen or that opening still meets every listed requirement.
- **Also missing (named by the prompt):** the store-room doorway from the hall (`door_store`, for consistency with T-A06, T-A07 and T-A10) and `west_window`.
- **Bound fields: please confirm.** This task alone uses different boxes: the start box (x 0.8 to 1.8, z 0.1 to 1.1) differs from the hall box the other ten tasks share, and the goal box is at z 4.4 to 4.9. Both may be right for this task's reference layout, but RB cannot check that without it. E2 should confirm that the start box lies in the hall and the goal box in the store room.
- **OB-MOVE and the door:** the prompt has the store-room door swing shut early in the trip. OB-MOVE also requires the door's swept box to come near the robot's executed path at some time (cross-cutting point 6). Whether that is consistent with this trip depends on the route the reference takes; E2 should confirm it on the reference.

### T-A10: Accept + addition

> The Jackal takes a parcel from the hall into the kitchen while a cleaning cart is wheeled across the hallway to the store room. The store-room door swings open as the trip begins, and the sun is low in the west window.

- **Encoded faithfully:** the robot and payload, the hall, kitchen and store room, the store-room doorway and its leaf (mover), the cart (mover), and the sun. Elevation 30° fits "low".
- **Missing (named by the prompt):** `west_window`.

### T-A11: Accept + additions

> The Jackal carries a parcel from the hall into the living room in late-afternoon light from the west window. Just as it sets off, a cleaning cart in the living room is pushed a short way and left standing in the middle of the room. The lamps in the hall, living room and kitchen are on.

- **Encoded faithfully:** the robot and payload, the hall and living room, the cart as a protected mover, the three lamps, the sun.
- **Missing (named by the prompt):** the room `kitchen` (implied by its lamp, as T-A05 and T-A07 require it) and `west_window`.
- **Not bindable:** "left standing in the middle of the room" describes where the cart ends up, and "just as it sets off" describes when it moves. The contract cannot bind either: relations are measured at t = 0, and OB-MOVE has no timing. A candidate may end the cart's path elsewhere or move it at another time and still meet the GoalSpec. The operator should decide whether the prompt keeps these words (cross-cutting point 5).

## Points that apply to several tasks

1. **West window.** Every prompt names the west window. T-A04 to T-A08 require the opening `west_window`; T-A01, T-A02, T-A03, T-A09, T-A10 and T-A11 do not. Add it to those six. The sun's pose is bound either way; this only makes the GoalSpec name what the prompt names.
2. **The store-room door has two ids.** Its leaf is `door_store_leaf` in T-A01, T-A07 and T-A09 but `door_01` in T-A02, T-A06 and T-A10. Its doorway `door_store` is required in T-A06, T-A07 and T-A10 only. Entity ids are binding names (`goal.py`), so E2 should confirm that each task's ids match its own reference scene. One name throughout would be safer.
3. **The goal boxes, please confirm.** The living-room goal box (x 6.25 to 6.75, z 1.25 to 1.75; seven tasks) and the kitchen goal box (x 5.75 to 6.25, same z; three tasks) touch at x = 6.25. If all these tasks share one apartment layout, two boxes in different rooms can only touch like that if the rooms meet without a wall between them at that point. A wall there would put both boxes within the Jackal's navigation radius of it. If the tasks use different layouts, this does not arise. RB cannot tell without the layouts, so E2 should confirm, for each task, that the goal box lies inside the room the prompt names, with room for the robot. The start boxes are plausibly in the hall (see T-A09 for the exception).
4. **Arrival within 30 s.** No prompt sets a time. `within_s: 30.0` reads as "arrives before the episode ends", which every trip prompt implies, if the v2 episode is 30 s long. 05 §2.1 gives Stage 2's episode as 1,501 rows at 0.02 s, which is 30 s. If the v2 episode is longer, 30 s is a deadline the prompts do not state. RB did not read the episode constant, which is outside the allowed files.
5. **Timing words are not bound.** "Early on", "as the trip begins", "early in the trip" and "just as it sets off" have no field in the contract, since OB-MOVE carries no time. A candidate may retime a mover and still meet its GoalSpec. This is a limit of the contract, not a fault of the compiler. The operator may want the prompts to keep only what the GoalSpec can hold, or to accept that the timing is descriptive.
6. **OB-MOVE says more than "it moves".** By `goal.py`, OB-MOVE requires each mover to keep moving and its swept box to come within the robot corridor at some time. The prompts only say that the cart rolls or the door swings. For the cart crossing the hall where the robot starts, and the cart in T-A11's destination room, that is plausible. For the store-room door on trips to the living room or kitchen (T-A01, T-A02, T-A06, T-A07, T-A10), and on T-A09's trip, it holds only if the door is beside the route. E2 should confirm on the references.
7. **Lamps.** "The lamps in the hall, living room and kitchen are on" is encoded as three required lights named after the rooms. The contract cannot tie a light to a room, because relations refuse lights and rooms, and nothing beyond its presence binds a lamp as "on". This is acceptable as the closest encoding.
8. **Protected thresholds without a range (T-A02, T-A07).** The prompts give no height, so leaving `protected_feature_ranges` empty is faithful. `goal.py` does not say whether a protected feature without a range keeps its height fixed or leaves it free. That is a reading of the contract for the operator to settle, not a question of prompt fidelity.
9. **Sun.** All eleven tasks bind azimuth 250° and elevation 30°. That is 05 §4.2's own example for "late-afternoon sun through the west window", and it fits every prompt's wording: "late-afternoon", "afternoon", "low in the west window" and "long shadows".
10. **Required views.** These vary by task, and no prompt asks for a camera. They constrain capture, not the scene. Accept.

## Proposed additions for E2

These entries go in each task's `hard_constraints`. Ids in angle brackets are the reference scene's own ids, which RB has not seen.

| Task | Add |
|---|---|
| T-A01 | rooms `store`, `kitchen`; openings `door_store`, `west_window` |
| T-A02 | openings `door_store`, `west_window` |
| T-A03 | opening `west_window` (and reword the prompt to name the humanoid robot) |
| T-A04 | none (reword the prompt; settle OB-PROX's distance; optionally add `lounge_chair` to the armchair's `asset_ids`) |
| T-A05 | none (reword the prompt; confirm the OB-SHADOW subjects) |
| T-A09 | room `kitchen`; openings `<store–kitchen opening>`, `door_store`, `west_window` |
| T-A10 | opening `west_window` |
| T-A11 | room `kitchen`; opening `west_window` |

Each addition takes the form `{"kind": "required_entity", "collection": "<rooms|openings>", "id": "<id>", "asset_ids": []}`. A changed prompt (T-A02 if "2 kg" goes; T-A03 to T-A05) needs a recompile, because `prompt_sha256` changes.
