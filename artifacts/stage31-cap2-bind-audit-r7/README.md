# Stage 3.1 scene-binding audit

This diagnostic clean-clone Unity run verifies the runtime-script import repair:

- EditMode: **44/44 passed**.
- The capability-2 manual episode completed.
- Post-load assertions found no missing MonoBehaviours.
- ContactLogger, ContactPairModifier, ContactPart, ContactForwarder and JackalArm
  were all bound on the generated scene.
- `metrics.json` is non-empty and reports the arm state.

The episode itself is intentionally retained as failing: the Jackal chassis later
records a non-continuous pose at `t=15.6`, which the verifier correctly rejects.
This artifact proves the scene serialization boundary only; it is not a capability-2
or gate result.
