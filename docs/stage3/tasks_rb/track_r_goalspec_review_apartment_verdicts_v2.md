# Track R GoalSpec review, apartment tasks, version 2: RB verdicts

> **DRAFT for the operator's review. Not signed.** Drafted on 23 Oct 2026 by the RB drafting agent (an AI lane) under the operator's decision of 23 Oct 2026: "Have a lane draft the Track G prompts and the Track R GoalSpec review for my review (item 10)". This re-review covers package version 2, which was revised after the [first review](track_r_goalspec_review_apartment_verdicts.md). The operator reviews these verdicts and signs them.

| Operator sign-off | |
|---|---|
| Reviewed and signed by | *(blank)* |
| Date | *(blank)* |
| Changes made at review | *(blank)* |

## Scope and firewall

- **Material.** The package `rb-package-apartment-v2-67fbd4c`, which the manager sent on 23 Oct 2026. It holds a README, `CHANGES.md` and eleven tasks, T-A01 to T-A11, each with a clean prompt, its GoalSpec and a `changes.md`. All eleven changed, so all eleven were reviewed again, in the same way as before.
- **Read for this review:** that package; the version 1 package (`rb-package-apartment-4c47ad0`, already given), for an independent diff; `src/scenelab/contracts/v2/goal.py`; `catalogue/apartment_v1/catalogue.json`. Nothing else, and no other branch, was opened. No reference scene was seen, so checks on regions and entity ids remain plausibility checks.
- **Mechanical checks, all passed.**
  - All eleven GoalSpecs validate against `GoalSpec` v2.
  - Each `prompt_sha256` matches its prompt.
  - No prompt contains a digit.
  - Every pinned asset id is in the catalogue.
  - **The `changes.md` files are complete.** An independent diff of each version 1 GoalSpec against its version 2 GoalSpec, over hard constraints, protected ids, obligations, dynamic requirements, relations, feature ranges and views, finds exactly the changes each `changes.md` lists, and no others.
  - **Bound fields are unchanged** in every task: the start and goal regions and the sun.

## Verdicts

| Task | Robot and trip, as the prompt says | Verdict | Note |
|---|---|---|---|
| T-A01 | Jackal, hall → living room, parcel | **Accept** | |
| T-A02 | Jackal, hall → kitchen, parcel, over the kitchen threshold | **Accept** | "2 kg" is gone, so the payload requirement now matches the prompt |
| T-A03 | The humanoid, hall → living room, through the living-room doorway | **Accept** | |
| T-A04 | The humanoid, hall → living room, past the sofa, armchair and coffee table | **Accept, pending item 19** | OB-PROX's distance is the system placeholder; armchair synonyms are noted |
| T-A05 | The humanoid, hall → living room, long shadows | **Accept** | The shadow is the walker's alone |
| T-A06 | Jackal, hall → kitchen, parcel | **Accept** | |
| T-A07 | Jackal, hall → living room, parcel, over the living-room threshold | **Accept** | |
| T-A08 | Jackal, hall → living room, parcel, turning through the doorway | **Accept** | Armchair synonyms are noted |
| T-A09 | Jackal, hall → store room, parcel; the store-room door swings shut; the store room also opens onto the kitchen | **Accept** | The kitchen and the store–kitchen opening are now required; the request to confirm the boxes stays open |
| T-A10 | Jackal, hall → kitchen, parcel | **Accept** | |
| T-A11 | Jackal, hall → living room, parcel; cart pushed and left mid-room | **Accept** | The cart's timing and end position still cannot be bound |

Each GoalSpec now requires everything its prompt names and nothing its prompt does not. No task needs a change to its GoalSpec.

## Per-task notes

- **T-A01.** The prompt no longer mentions the store-room door, and the GoalSpec drops its leaf and the leaf's OB-MOVE. The kitchen (from "the kitchen" lamp), the store room (the cart's destination) and the west window are now required. Every entity the prompt names is required; nothing else is.
- **T-A02.** "2 kg" and the store-room door are gone from the prompt, and the door leaf is gone from the GoalSpec. `payload_required` now says exactly what the prompt says: the Jackal carries a parcel. The west window is now required. The threshold is still required, protected and crossed (OB-PROX with distance 0), with no height range, which is faithful to the prompt (see open point 6).
- **T-A03.** "The humanoid" names the robot, and `hum_0` / `room/humanoid` matches. The west window is now required. The doorway crossing is still implied by the trip rather than bound, because OB-PROX takes shell features, not openings. That is acceptable.
- **T-A04.** The robot is now named, and the GoalSpec is otherwise unchanged. "Past the sofa, the armchair and the coffee table" asks for a close pass by all three, so OB-PROX over the three with `min_count: 3` is grounded in the prompt. Its distance is the system's placeholder convention and is **pending operator item 19**, not judged here. **Armchair synonyms:** "the armchair" is pinned to `armchair_01`, although `lounge_chair` would also fit. The catalogue has no category to write a synonym rule from, so this is left as it is and does not hold the task. The same applies to T-A08.
- **T-A05.** The robot is now named. The shadow requirement (`shadow_visible` and OB-SHADOW, in `doorway_fixed`) now covers `hum_0` alone, which is the minimal faithful reading of "casts long shadows across the floor", since the prompt names no subject.
- **T-A06.** The store-room door is gone from the prompt, and its leaf and doorway are gone from the GoalSpec. What remains matches the prompt.
- **T-A07.** The store-room door is gone from the prompt, and its leaf and doorway are gone from the GoalSpec. The living-room doorway, its threshold (protected, crossed, no range) and the three lamps remain, as the prompt asks. Only the required views changed otherwise.
- **T-A08.** The prompt is unchanged, and only the required views changed. Everything the prompt names is required. Because the prompt only places the furniture in the room, there is rightly no OB-PROX.
- **T-A09.** The cart is gone from the prompt and from the GoalSpec. The kitchen, the store-room doorway (`door_store`), the store–kitchen opening (`door_store_kitchen`) and the west window are now required, which settles the first review's change. The store-room door leaf remains the one protected mover. **Still open from the first review:** this task's start and goal boxes differ from the other tasks' and were not changed. RB still cannot check that they lie in the hall and the store room without the reference layout. This is a plausibility question for E2, not a fault in the GoalSpec's reading of the prompt.
- **T-A10.** The store-room door is gone from the prompt, and its leaf and doorway are gone from the GoalSpec. The west window is now required. "The sun is low" still fits the bound elevation of 30°.
- **T-A11.** The prompt is unchanged. The kitchen and west window are now required. "Just as it sets off" and "left standing in the middle of the room" still have no field in the contract (see open point 4).

## What the first review raised, and where it stands

| First-review point | Now |
|---|---|
| West window not required in six tasks | Resolved: required in all eleven |
| Rooms and openings named but not required (T-A01, T-A09, T-A11; the store-room doorway in several tasks) | Resolved: the compiler requires every place a prompt names |
| "A person" in T-A03 to T-A05 | Resolved: "The humanoid" |
| "2 kg" in T-A02 | Resolved: dropped from the prompt |
| T-A04's OB-PROX distance | Reclassified: system placeholder, pending operator item 19 |
| T-A05's shadow subjects | Resolved: the walker alone |
| The store-room door leaf had two ids | Resolved: the leaf now appears only in T-A09, as `door_store_leaf` |
| OB-MOVE requires each mover to come near the route, but some movers might not meet it | Addressed in the prompts: per the package README, they now describe only movers that meet the robot's route. RB cannot check routes without the reference scenes |
| Armchair pinned to one asset | Left as it is: the catalogue has no category; noted, not held |

## Open points for the operator (none holds a task)

1. **Item 19:** OB-PROX's distance convention per robot (T-A04).
2. **Goal boxes, unchanged.** The living-room goal box (seven tasks) and the kitchen goal box (three tasks) still touch at x = 6.25, and T-A09's boxes still differ from the rest. As in the first review, E2 should confirm on each task's reference layout that the goal box lies inside the room the prompt names, with room for the robot.
3. **Arrival within 30 s, unchanged.** This adds no deadline the prompts do not state, provided the v2 episode is 30 s long. RB has not read the episode constant.
4. **Timing and end positions cannot be bound.** These phrases remain: "early in the trip" (T-A09), and "just as it sets off" and "left standing in the middle of the room" (T-A11). The contract has no field for either. A candidate may retime the door or cart, or end the cart elsewhere, and still meet the GoalSpec. Keep them as description, or reword the prompts.
5. **Lamps, unchanged.** These are required as three lights named after the rooms. The contract cannot tie a light to a room or bind it as "on". This remains the closest encoding.
6. **Protected thresholds without a range (T-A02, T-A07), unchanged.** This is faithful to prompts that give no height. Whether an absent range fixes the height or leaves it free is a reading of the contract for the operator to settle.
