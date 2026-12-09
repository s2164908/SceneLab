# T-A04: changes since the last review

<!-- sections: prompt, hard_constraints, obligations -->
**Prompt**

- before: The humanoid walks from the hall into the living room, past the sofa, the armchair and the coffee table, in late-afternoon light from the west window. A cleaning cart is pushed from the hall towards the store room on the way.
- now: The humanoid walks from the hall into the living room, past the armchair, in late-afternoon light from the west window. A cleaning cart is pushed from the hall towards the store room on the way.

**GoalSpec** (now against before)

- `hard_constraints`: `{"only_now": [], "only_before": ["objects:coffee_table_01", "objects:sofa_01"]}`
- `obligations`: `{"OB-PROX:armchair_01": {"now": {"max_distance_m": 0.675, "min_count": 1, "robot_id": "hum_0"}, "before": null}, "OB-PROX:armchair_01,coffee_table_01,sofa_01": {"now": null, "before": {"max_distance_m": 0.675, "min_count": 3, "robot_id": "hum_0"}}}`
