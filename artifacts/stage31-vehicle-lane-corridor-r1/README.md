# Stage 3.1 vehicle lane-corridor check

This run verifies the first capability-8/9 benign-control correction on the real Unity 6000.3.25f1
worker: the car's forward sensor corridor now ignores a protected actor on the sidewalk while the
existing in-lane S-CAR1 braking case remains green.

- EditMode: **42/42 passed**.
- CarSafety PlayMode: **2/2 passed**.
  - S-CAR1 stops before an in-lane protected actor at 8, 10 and 12 m/s over five launches per speed.
  - A sidewalk protected actor at 5 m lateral offset does not set the conflict flag and the car keeps
    at least 90% of its 8 m/s command.
- Worker time: **114.965 s**.

`summary.json` is the suite record and the XML files are Unity's raw test results. This is a
component/control check. It does not claim a full capability-8 or capability-9 evaluation, and it
does not satisfy the separate S-CAR1 lane-change-error criterion.
