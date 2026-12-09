# T-A10: changes since the last review

**Prompt**

- before: The Jackal takes a parcel from the hall into the kitchen while a cleaning cart is wheeled across the hallway to the store room. The store-room door swings open as the trip begins, and the sun is low in the west window.
- now: The Jackal takes a parcel from the hall into the kitchen while a cleaning cart is wheeled across the hallway to the store room. The sun is low in the west window.

**GoalSpec** (now against before)

- `hard_constraints`: `{"only_compiled": ["openings:west_window"], "only_hand_written": ["objects:door_01", "openings:door_store"]}`
- `protected_ids`: `{"only_compiled": [], "only_hand_written": ["door_01"]}`
- `obligations`: `{"OB-MOVE:cart_01": {"compiled": {"robot_id": "jackal_0"}, "hand_written": null}, "OB-MOVE:cart_01,door_01": {"compiled": null, "hand_written": {"robot_id": "jackal_0"}}}`
