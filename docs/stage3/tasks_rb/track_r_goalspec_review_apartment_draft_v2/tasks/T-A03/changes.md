# T-A03: changes since the last review

**Prompt**

- before: A person walks from the hall into the living room, crossing the living-room doorway, while a cleaning cart is pushed from the hall towards the store room. Late-afternoon light comes through the west window.
- now: The humanoid walks from the hall into the living room, crossing the living-room doorway, while a cleaning cart is pushed from the hall towards the store room. Late-afternoon light comes through the west window.

**GoalSpec** (now against before)

- `hard_constraints`: `{"only_compiled": ["openings:west_window"], "only_hand_written": []}`
- `required_views`: `{"only_compiled": [], "only_hand_written": ["doorway_fixed"]}`
