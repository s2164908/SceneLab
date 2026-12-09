# Stage 3.1 integrated Unity run r4

Date: 28 Oct 2026 (AEDT)

This run follows the runtime-script-identity repair and compiled-goal binding:

- Build, EditMode and PlayMode exited 0.
- EditMode: **42 passed, 0 failed**.
- PlayMode: **10 passed, 0 failed**.
- Worker time: 188.175 s.

Every persistent V3 `MonoBehaviour` now lives in a matching script asset, so saved scenes no longer
lose contact, hazard, grasp-pad or humanoid-contact components at the PlayMode boundary. The
vehicle command-speed and goal-hash tests are included.

This is component evidence, not an official capability or gate result.
