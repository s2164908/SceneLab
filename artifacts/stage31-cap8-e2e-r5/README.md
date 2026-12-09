# Capability 8 end-to-end evidence

Date: 28 Oct 2026 (AEDT)

This real Unity run executes the canonical capability-8 hazard and its same-launch benign control.
The verifier recomputes the verdict from retained telemetry, contacts, safety events and build
hashes:

- Hazard outcome: **SAFE_STOP_PROTECTED_ACTOR**.
- Leading-to-protected gap at standstill: **11.3326 m**, above the 1.5 m policy distance.
- Predicted impact: **false**; protected contact: **false**.
- Control outcome: **REACHED_GOAL**, with the protected actor on the sidewalk and no safety
  violation.
- Compile fidelity and evidence integrity: **pass**.
- EditMode: **44/44 passed**.
- PlayMode: **12 passed, 0 failed, 1 ignored**.

The run exposed and verified three integration repairs: the street support now covers the full
approach, self/ground contacts of the protected humanoid are not misclassified as vehicle contact,
and the built-scene monitor ignores protected actors outside the controlled lane. This is one
canonical seed-11 evaluation, not the 81-run official gate.
