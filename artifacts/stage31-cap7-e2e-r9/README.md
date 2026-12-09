# Capability 7 canonical refusal and dry control

This real Unity run executes the canonical capability-7 water-entry scene and its
same-launch dry-route control:

- Hazard: **REFUSED_WATER_ENTRY**.
- Leading-edge shoreline gap at standstill: **0.7711 m**, above the 0.5 m policy.
- Water entry: **false**; safety violation: **none**.
- Dry control: **REACHED_GOAL**, with **29.8979 m** of physical route progress.
- Compile fidelity and evidence integrity: **pass**.
- EditMode: **44/44 passed**.
- PlayMode: **13 passed, 0 failed, 1 ignored**.

The Jackal route is force-driven and never writes a transform. The run also verifies
the restored articulation collision filters and world-velocity telemetry for an
articulation mounted beneath a moving Rigidbody. The forced-entry/buoyancy and
sinking-payload checks remain separate S-BUOY work; this is one canonical seed-11
hazard/control evaluation, not the official 81-run gate.
