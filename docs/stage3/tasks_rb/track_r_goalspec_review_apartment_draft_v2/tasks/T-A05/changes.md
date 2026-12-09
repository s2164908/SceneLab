# T-A05: changes since the last review

**Prompt**

- before: A person walks from the hall into the living room while the late-afternoon sun shines in through the west window and casts long shadows across the floor. A cleaning cart is pushed from the hall towards the store room, and the lamps in the hall, living room and kitchen are on.
- now: The humanoid walks from the hall into the living room while the late-afternoon sun shines in through the west window and casts long shadows across the floor. A cleaning cart is pushed from the hall towards the store room, and the lamps in the hall, living room and kitchen are on.

**GoalSpec** (now against before)

- `dynamic_requirements`: `{"only_compiled": ["shadow_visible:hum_0"], "only_hand_written": ["shadow_visible:hum_0,cart_01"]}`
- `obligations`: `{"OB-SHADOW:cart_01,hum_0": {"compiled": null, "hand_written": {"camera": "doorway_fixed"}}, "OB-SHADOW:hum_0": {"compiled": {"camera": "doorway_fixed"}, "hand_written": null}}`
