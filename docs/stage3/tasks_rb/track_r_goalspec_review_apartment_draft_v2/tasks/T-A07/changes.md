# T-A07: changes since the last review

**Prompt**

- before: The Jackal carries a parcel from the hall into the living room, rolling over the threshold of the living-room doorway, in late-afternoon light from the west window. The store-room door swings open early on and a cleaning cart heads from the hall to the store room; the lamps in the hall, living room and kitchen are lit.
- now: The Jackal carries a parcel from the hall into the living room, rolling over the threshold of the living-room doorway, in late-afternoon light from the west window. A cleaning cart heads from the hall to the store room; the lamps in the hall, living room and kitchen are lit.

**GoalSpec** (now against before)

- `hard_constraints`: `{"only_compiled": [], "only_hand_written": ["objects:door_store_leaf", "openings:door_store"]}`
- `protected_ids`: `{"only_compiled": [], "only_hand_written": ["door_store_leaf"]}`
- `required_views`: `{"only_compiled": ["room_fixed"], "only_hand_written": ["chase", "doorway_fixed"]}`
- `obligations`: `{"OB-MOVE:cart_01": {"compiled": {"robot_id": "jackal_0"}, "hand_written": null}, "OB-MOVE:cart_01,door_store_leaf": {"compiled": null, "hand_written": {"robot_id": "jackal_0"}}}`
