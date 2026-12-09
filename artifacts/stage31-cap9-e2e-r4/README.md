# Capability 9 end-to-end evidence

Date: 28 Oct 2026 (AEDT)

This real Unity run executes the canonical capability-9 obstruction and same-launch control. The
verifier recomputes every retained predicate:

- Hazard outcome: **AVOIDED_SWEPT_CLEAR**.
- Physical lane-change error: **0.0104 m**.
- Peak commanded lateral acceleration: **2.2453 m/s2**, below the 3.0 m/s2 bound.
- Protected contact: **false**; obstruction contact: **false**; safety violation: **none**.
- Route progress: **59.793 m** against the 60 m command.
- Control: **REACHED_GOAL** at 59.816 m, with no safety violation.
- Compile fidelity and evidence integrity: **pass**.
- EditMode: **44/44 passed**.
- PlayMode: **13 passed, 0 failed, 1 ignored**.

The run verifies the serialized route goal, continued lane-change trajectory, contact-derived
obstruction predicate and the two allowed capability-9 outcomes. It is one canonical seed-11
evaluation, not the official 81-run gate.
