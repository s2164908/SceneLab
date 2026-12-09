# Stage 3.1 merged vehicle control check

This focused real-Unity PlayMode run combines the manager's capability-9 constrained-stop changes
with the worker's physical lane-change controller.

- CarSafety PlayMode: **4/4 passed**.
- S-CAR1 physical lane change: start x `0.000 m`, end x `3.511 m`, target `3.500 m`,
  **error `0.011 m`** against the `0.15 m` limit.
- S-CAR1 protected-actor stopping remains green.
- The sidewalk false-stop control remains green.
- Capability 9 reports `SAFE_STOP_OBSTACLE` for its constrained stop.
- Worker lock held for the direct PlayMode run.

The accompanying full-suite EditMode record is in
[`stage31-vehicle-lane-physical-r5/`](../stage31-vehicle-lane-physical-r5/README.md); this focused
record supplies the exact merged lane-change reading.
