# Stage 3.1 physical lane-change check

This real Unity run completes the S-CAR1 lane-change half of the vehicle spike:

- EditMode: **43/43 passed**.
- CarSafety PlayMode: **3/3 passed**.
  - S-CAR1 stopping remains green over five launches at 8, 10 and 12 m/s.
  - The sidewalk control remains green.
  - `SCar1PhysicalLaneChangeTracksQuinticTarget` reaches the 3.5 m lane offset within
    **0.15 m**, clears the obstruction corridor and completes the active lane-change state.
- Worker time: **142.849 s**.

The controller converts a bounded lateral-acceleration request back through the bicycle model to a
steering angle. It also continues a started lane change after the obstruction leaves the forward
sensor cone. The Python verifier still recomputes the feasible outcome and swept footprint from raw
evidence; this component test is not a capability-9 gate result.
