# T-A06: changes since the last review

**Prompt**

- before: The Jackal carries a parcel from the hall to the kitchen in late-afternoon light through the west window; a cleaning cart crosses the hallway on its way to the store room, and the store-room door swings open early on.
- now: The Jackal carries a parcel from the hall to the kitchen in late-afternoon light through the west window; a cleaning cart crosses the hallway on its way to the store room.

**GoalSpec** (now against before)

- `hard_constraints`: `{"only_compiled": [], "only_hand_written": ["objects:door_01", "openings:door_store"]}`
- `protected_ids`: `{"only_compiled": [], "only_hand_written": ["door_01"]}`
- `obligations`: `{"OB-MOVE:cart_01": {"compiled": {"robot_id": "jackal_0"}, "hand_written": null}, "OB-MOVE:cart_01,door_01": {"compiled": null, "hand_written": {"robot_id": "jackal_0"}}}`
