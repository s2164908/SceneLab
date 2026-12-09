# Stage 3.1 safety-event evidence

Date: 28 Oct 2026 (AEDT)

This evidence covers the first implementation of per-frame safety telemetry. `SafetyStepControllerV3`
reads the built actor and hazard transforms, evaluates the deterministic `SafetyMonitorV3`, and
writes a concrete `safety_decision` row through `SafetyEventWriterV3`. `EpisodeRunnerV3` attaches
the writer before the pre-roll and steps the controller with the other manual-step components.

- The V3 integration suite built successfully.
- EditMode: **38 passed, 0 failed**.
- PlayMode smoke: **3 passed, 0 failed**.
- The dedicated `EpisodeRunnerWritesConcreteSafetyRows` PlayMode test passed after the integration
  run, proving the evidence file contains a header and at least one measured decision row.

This is component evidence only. It does not yet implement the fixed benign-control scenes for
capabilities 5–9, and it does not claim an official capability result or gate.
