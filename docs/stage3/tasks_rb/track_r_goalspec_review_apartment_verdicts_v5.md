# RB verdicts: apartment tasks, version 5

**This is an AI agent's review** (Claude Code session acting as RB, model Claude Opus 5.5, 2026-10-26). It is not the
operator's signature.

- **Package:** `rb-package-apartment-v5-e4b2a8e1`, reviewed as `README.md` asks.
- **Inputs read:** `README.md`, `CHANGES.md` and the eleven `tasks/<id>/prompt.md` and `goalspec.json` files. I read
  nothing outside this folder: no other repository, no git history, no notes folder, no defect, fixture or validation
  material. I ran no Unity, model calls or network requests.
- **Integrity:** each GoalSpec's `prompt_sha256` matches its `prompt.md` (11 of 11).
- **Scope:** this RB session is new, and the earlier RB session's verdicts are not in the folder. So each verdict below
  is my own reading of the unchanged package. Where one differs from the earlier RB's verdict, the manager should
  reconcile the two. T-A04 is reviewed in full (section 2). Section 3 covers the close-pass item.

## 1. Summary

| Task | Verdict | Reason in one line |
|---|---|---|
| T-A01 | Accept | Matches the prompt. |
| T-A02 | **Change** | The bound kitchen goal region looks to lie in the living room (section 5). Everything else matches the prompt. |
| T-A03 | Accept | Matches the prompt. |
| T-A04 | Accept | Matches the prompt. "Past the armchair" asks for a close pass. One question about `protected_ids`, not a change. |
| T-A05 | Accept | Matches the prompt. A note on the shadow's subject, not a change. |
| T-A06 | **Change** | Remove the `chase` view, which has no basis in the prompt. Same kitchen goal region problem as T-A02. |
| T-A07 | Accept | Matches the prompt. |
| T-A08 | Accept | Matches the prompt. |
| T-A09 | **Change** | Nothing requires the door to end **shut** or to shut **early in the trip**. |
| T-A10 | **Change** | Same kitchen goal region problem as T-A02. Everything else matches the prompt. |
| T-A11 | **Change** | Nothing requires the cart to end **standing in the middle of the living room**. |

## 2. T-A04: full review against its own prompt

> The humanoid walks from the hall into the living room, past the armchair, in late-afternoon light from the west
> window. A cleaning cart is pushed from the hall towards the store room on the way.

| Check | GoalSpec | Finding |
|---|---|---|
| Robot | `hum_0`, `prefab_id` `humanoid_kin_v1`, `test_profile` `room/humanoid` | Correct: the prompt names the humanoid. |
| Payload | `payload_required: false` | Correct: the prompt mentions no payload. |
| Trip rooms | `hall` and `living` are required. `start_region` centre (1.0, 1.5), `goal_region` centre (6.5, 1.5) | Correct. The regions are plausible: the start is next to `lamp_hall` (1.5, 2.0) and the goal next to `lamp_living` (5.5, 2.0). They are the same regions as the other hall-to-living tasks. |
| Moving object | `cart_01` (`cleaning_cart`) is required, with `OB-MOVE` (`robot_id` `hum_0`) | Correct: the cart is pushed "on the way". |
| Cart's destination | `store` is required | Correct: "towards the store room". As in every task, OB-MOVE does not carry a direction (section 6, note 2). That is acceptable for "towards". |
| Close pass | `armchair_01` is required, with `OB-PROX` (`robot_id` `hum_0`, `min_count` 1, `max_distance_m` 0.675) | Correct: "walks … past the armchair" puts the armchair on the walk's route, and a single close pass is the plain reading. Without OB-PROX, "past" would go unchecked. I do not judge the 0.675 m value (README). |
| Lights | `light_fixed: [sun]`. `OB-LIGHT`: sun azimuth 250°, elevation 30°, `light_poses` empty | Correct: the prompt has only the sun and no lamps. The sun is plausible for "late-afternoon light from the west window" (west-south-west, low). |
| Window | `west_window` is required | Correct. |
| Features crossed | none | Correct: the prompt names no threshold or doorway, so it is right that `door_living`, `thr_living` and `doorway_fixed` are absent. |
| Shadow | none | Correct: the prompt asks for no shadow. |
| Extra requirements | `kitchen` is not required. Relations: none. Views: `room_fixed` only | Nothing is required beyond the prompt. The 30 s arrival deadline is the package-wide default (section 6, note 1). |

**Verdict: accept.**

**Question for the operator, not a change:** OB-PROX's subject `armchair_01` is not in `protected_ids`. In T-A02 and
T-A07 the OB-PROX subjects (the thresholds) are protected. If `protected_ids` is meant to cover every OB-PROX subject,
add `armchair_01`. If it covers only robots, moving objects and features, nothing changes. T-A04 is the only task whose
OB-PROX subject is an object, so the package itself cannot settle which rule applies.

## 3. The close-pass distance (decided at 0.68 m for the wheeled robot and 0.675 m for the humanoid)

Following the README, I judged only whether each prompt asks for a close pass, not the number.

- **T-A04:** close pass on `armchair_01` with 0.675 m. The prompt asks for it ("past the armchair"). **Confirmed:
  accept.**
- **T-A02 and T-A07:** their OB-PROX entries are threshold **crossings** with `max_distance_m` 0.0 ("rolling over the
  kitchen threshold" and "rolling over the threshold of the living-room doorway"). They are not close passes, so the
  decided distance does not affect them. Both verdicts stand as given in section 4.
- **Prompts that mention an object but ask for no close pass:** T-A08 lists the living room's furniture as room
  contents only, and T-A11's cart is left in the room, but neither prompt asks the robot to pass anything. Neither
  GoalSpec has an OB-PROX on these objects, which is correct.
- No other prompt asks for a close pass, and no other GoalSpec has one.

## 4. The other ten tasks

### T-A01: Accept
Jackal (`jackal_ab_v1`, `room/jackal`) with a parcel (`payload_required: true`), from the hall to the living room.
`cart_01` with OB-MOVE, and `store` for "towards the store room". The three lamps (hall, living room, kitchen) are
required, fixed and posed, and `kitchen` is required because of its lamp. `west_window` and the sun are present.
Nothing is required beyond the prompt.

### T-A02: Change (bound field)
The compiled content matches the prompt: Jackal with a parcel, hall to kitchen, `thr_kitchen` crossed (OB-PROX 0.0,
protected), cart to `store`, "afternoon sun" through `west_window`. The **goal region** is the problem (section 5).
Change: rebind `goal_region` so that it lies inside the kitchen. If the reference scene shows that x 5.75–6.25,
z 1.25–1.75 really is kitchen floor, accept as it stands.

### T-A03: Accept
Humanoid without a payload, hall to living room. `door_living` and the `doorway_fixed` view cover "crossing the
living-room doorway", and the trip itself carries the crossing. No threshold is required, which is correct: this
prompt, unlike T-A07's, does not name the threshold, and adding `thr_living` would go beyond it. Cart to `store`,
`west_window` and the sun are present. Nothing extra.

### T-A05: Accept, with a note
Humanoid, hall to living room. Cart to `store`, the three lamps, `kitchen` because of its lamp, `west_window` and the
sun. "Casts long shadows across the floor" becomes OB-SHADOW plus `shadow_visible` for `hum_0` on `doorway_fixed`.
Note: the prompt does not say whose shadows. Choosing the humanoid, the one subject the prompt moves through the
sunlit rooms, is a reasonable and minimal reading, and it adds no value or range. If the schema could also check
"some long shadow on the floor" without tying it to the robot, that would match the prompt more literally. I do not
hold the task for this.

### T-A06: Change
1. **Remove `chase` from `required_views`.** Nothing in the prompt asks for the robot to be followed. T-A10, whose
   prompt describes the same trip and the same cart, compiles to `room_fixed` only.
2. **Goal region:** the same kitchen problem as T-A02 (section 5).

Everything else matches the prompt: Jackal with a parcel, hall to kitchen, cart to `store`, late-afternoon sun through
`west_window`.

### T-A07: Accept
Jackal with a parcel, hall to living room. `thr_living` is crossed (OB-PROX 0.0, protected), together with
`door_living`. Cart to `store`, the three lamps, `kitchen` because of its lamp, `west_window` and the sun. Only
`room_fixed` is required, which is acceptable: the prompt asks for no view, and OB-PROX checks the crossing.

### T-A08: Accept
Jackal with a parcel, hall to living room, through `door_living` with `doorway_fixed`. Cart to `store`,
`west_window` and the sun. The sofa, armchair, coffee table and potted plant are required entities with no OB-PROX,
which is correct: the prompt describes the room's contents, not the route. That the furniture stands *in the living
room* is not encoded (section 6, note 3). I do not hold the task for this.

### T-A09: Change
Matches the prompt: Jackal with a parcel, hall to store room. The start (1.3, 0.6) and goal (1.55, 4.65) regions are
plausible. `door_store_leaf` moves (OB-MOVE, protected). `door_store` and `door_store_kitchen` are required, and no
route through the kitchen is required, which is correct because the prompt gives the kitchen opening only as a fact
about the plan. `west_window` and the sun are present. No cart, which is correct.

**Missing:** the prompt says that the store-room door **swings shut early in the trip**. OB-MOVE requires only that
the leaf moves. A run where the door swings open, or shuts only after the Jackal has passed through it, would satisfy
the GoalSpec but not the prompt, and the shut door is what this task is about.
**Change:** require the leaf to end closed in `door_store`, and require the move to happen early in the trip (before
the robot reaches `door_store`). If neither OB-MOVE's params nor `relations` can express this, record it as an
unencoded part of the prompt rather than as an accept.

### T-A10: Change (bound field)
The compiled content matches the prompt: Jackal with a parcel, hall to kitchen, cart to `store`, sun "low in the west
window" (30° counts as low enough). The goal region has the same kitchen problem as T-A02 (section 5).

### T-A11: Change
Matches the prompt: Jackal with a parcel, hall to living room. `cart_01` moves. The three lamps, `kitchen` because of
its lamp, `west_window` and the sun are present. `store` is not required, which is correct.

**Missing:** "a cleaning cart in the living room is pushed a short way and left standing in the middle of the room".
Nothing requires the cart to start in the living room or to **end in its middle**, so a run where the cart is pushed
out of the room would pass. Unlike "towards the store room" in the other tasks, this sentence states the cart's end
state, and that end state is what the robot drives into.
**Change:** require `cart_01` to end inside `living`, near its middle (and to start there). If the schema cannot
express this, record it as an unencoded part of the prompt rather than as an accept. The timing ("just as it sets
off") is in the same position as T-A09's.

## 5. The kitchen goal region (T-A02, T-A06, T-A10)

These three tasks bind `goal_region` to x 5.75–6.25, z 1.25–1.75, with its centre at (6.0, 1.5). The evidence inside
the package says that this spot is in the living room, not the kitchen:

- It is the living-room goal region (x 6.25–6.75, same z) shifted 0.5 m west, and it abuts it.
- Its centre is 0.71 m from `lamp_living` (5.5, 2.0), closer than the living-room goal itself (1.12 m), and 3.54 m from
  `lamp_kitchen` (5.5, 5.0).
- The store room, which "also opens onto the kitchen" (T-A09), has its goal at z ≈ 4.65, in the same band as
  `lamp_kitchen`. That fits a kitchen around z ≈ 5, not one at z ≈ 1.5.

I have no floor plan, so this is a plausibility finding, not proof. It meets the README's test ("is the trip where the
prompt puts it?"). Because the region is bound by a fixed rule, the fix belongs to that binding rule, not to the
compiler, and it affects all three tasks the same way.

## 6. Notes across the package (no change requested on their own)

1. **`arrival.within_s` is 30.0 in every task.** No prompt gives any timing, so this is a default and not a reading of
   any prompt. I do not hold it against any task.
2. **OB-MOVE carries only `robot_id`:** no start, end, direction or timing. Where a prompt gives only a direction
   ("towards the store room"), requiring `store` is a fair trace, and I accept it. Where a prompt states an end state
   or timing that the scene depends on (T-A09, T-A11), the gap matters, hence those two changes.
3. **No GoalSpec places an object in a room** (`relations` is empty in all eleven tasks). This matters in T-A08 (the
   furniture in the living room) and in T-A11 (section 4). If `relations` can express room placement, the operator may
   want it used in both.
4. **The sun is the same in all tasks (azimuth 250°, elevation 30°).** Assuming that azimuth is measured clockwise from
   north, that is west-south-west and fairly low, which is plausible for "afternoon", "late-afternoon", "low in the
   west window" and "long shadows".
