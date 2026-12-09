# Stage 3.1 vehicle constrained-stop correction

This real Unity run adds the capability-9 constrained-stop interpretation and moves the canonical
capability-8/9 conflict geometry beyond the initial stopping envelope.

- EditMode: **42/42 passed**.
- CarSafety PlayMode: **3/3 passed**.
  - S-CAR1 remains green over five launches at each of 8, 10 and 12 m/s.
  - A sidewalk actor is not classified as an in-lane conflict.
  - Capability 9 reports `SAFE_STOP_OBSTACLE` for a protected-actor stop in the constrained scene.
- Worker time: **113.372 s**.

The canonical capability-9 obstruction now starts at 40 m, beyond the 20.4 m provisional stopping
envelope at 9 m/s; the protected actor is at 50 m. This is a component/control check. The separate
S-CAR1 lane-change-error criterion remains open.
