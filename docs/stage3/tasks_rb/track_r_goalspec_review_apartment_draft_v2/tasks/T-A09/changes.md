# T-A09: changes since the last review

**Prompt**

- before: The Jackal brings a parcel from the hall into the store room. The store-room door swings shut early in the trip, and a cleaning cart is on the move in the hall. The store room also opens onto the kitchen, and the late-afternoon sun comes in through the west window.
- now: The Jackal brings a parcel from the hall into the store room. The store-room door swings shut early in the trip. The store room also opens onto the kitchen, and the late-afternoon sun comes in through the west window.

**GoalSpec** (now against before)

- `hard_constraints`: `{"only_compiled": ["openings:door_store", "openings:door_store_kitchen", "openings:west_window", "rooms:kitchen"], "only_hand_written": ["objects:cart_01"]}`
- `protected_ids`: `{"only_compiled": [], "only_hand_written": ["cart_01"]}`
- `required_views`: `{"only_compiled": [], "only_hand_written": ["doorway_fixed"]}`
- `obligations`: `{"OB-MOVE:cart_01,door_store_leaf": {"compiled": null, "hand_written": {"robot_id": "jackal_0"}}, "OB-MOVE:door_store_leaf": {"compiled": {"robot_id": "jackal_0"}, "hand_written": null}}`
