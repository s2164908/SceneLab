# T-A02: changes since the last review

**Prompt**

- before: The Jackal carries a 2 kg parcel from the hall to the kitchen, rolling over the kitchen threshold, while a cleaning cart crosses the hallway to the store room. The store-room door swings open early on and the afternoon sun comes through the west window.
- now: The Jackal carries a parcel from the hall to the kitchen, rolling over the kitchen threshold, while a cleaning cart crosses the hallway to the store room. The afternoon sun comes through the west window.

**GoalSpec** (now against before)

- `hard_constraints`: `{"only_compiled": ["openings:west_window"], "only_hand_written": ["objects:door_01"]}`
- `protected_ids`: `{"only_compiled": [], "only_hand_written": ["door_01"]}`
- `obligations`: `{"OB-MOVE:cart_01": {"compiled": {"robot_id": "jackal_0"}, "hand_written": null}, "OB-MOVE:cart_01,door_01": {"compiled": null, "hand_written": {"robot_id": "jackal_0"}}}`
