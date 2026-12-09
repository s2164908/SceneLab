# T-A01: changes since the last review

**Prompt**

- before: The Jackal carries a parcel from the hall into the living room in late-afternoon light from the west window. The store-room door swings open early on, and a cleaning cart rolls out of the hall towards the store room. Lamps are on in the hall, the living room and the kitchen.
- now: The Jackal carries a parcel from the hall into the living room in late-afternoon light from the west window. A cleaning cart rolls out of the hall towards the store room. Lamps are on in the hall, the living room and the kitchen.

**GoalSpec** (now against before)

- `hard_constraints`: `{"only_compiled": ["openings:west_window", "rooms:kitchen", "rooms:store"], "only_hand_written": ["objects:door_store_leaf"]}`
- `protected_ids`: `{"only_compiled": [], "only_hand_written": ["door_store_leaf"]}`
- `obligations`: `{"OB-MOVE:cart_01": {"compiled": {"robot_id": "jackal_0"}, "hand_written": null}, "OB-MOVE:cart_01,door_store_leaf": {"compiled": null, "hand_written": {"robot_id": "jackal_0"}}}`
