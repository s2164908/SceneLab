# Stage 3.1 measured physical lane-change check

This repeat of the S-CAR1 lane-change component records the measured endpoint, rather than only
the pass threshold, on Unity 6000.3.25f1:

- EditMode: **43/43 passed**.
- CarSafety PlayMode: **3/3 passed**.
- Physical lateral move: **0.000 m to 3.511 m**, an error of **0.011 m** against the 3.5 m
  quintic target and inside the 0.15 m S-CAR1 bound.
- The lane-change state completed and the chassis cleared the obstruction corridor.
- Stopping at 8, 10 and 12 m/s remained green over the test's five repeats per speed, and the
  sidewalk control remained green.
- Worker time: **175.031 s**.

The run uses `fixtures/stage31/minimal_v3_job.json`, disables unrelated scene colliders for the
focused lane test, and reads the endpoint from the physical chassis. It is component evidence for
S-CAR1, not an official capability-8 or capability-9 evaluation. The safety verifier still
recomputes sweeps and outcomes from raw evidence.
