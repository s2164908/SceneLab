# Capability 5 control-scene execution

Date: 28 Oct 2026 (AEDT)

This real Unity run proves the control scene is built and executed in the same PlayMode launch as
the hazard scene. It is intentionally retained as a **failing** checkpoint:

- EditMode: **42 passed, 0 failed**.
- Focused PlayMode: **3 passed, 1 skipped**; both hazard and control episodes completed.
- Hazard raw evidence: stop gap **14.851 m**, lateral deviation **0.014 m**, upright for 3 s.
- Control raw evidence: the humanoid moved only **0.034 m**, so the required `REACHED_GOAL` control
  did not pass.

The physical humanoid gait is the blocking defect, not the control-evidence boundary.
