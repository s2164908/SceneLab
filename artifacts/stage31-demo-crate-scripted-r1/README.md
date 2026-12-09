# Demo-only item: a crate launched into the parked car (SCRIPTED job, not a benchmark task)

Lane D, 28 Oct 2026. `job.input.json` is lane A's `vehicle-collision-response` scene (`stage31/demo.py`) with the car's
commanded speed set to 0 (parked) and the 12 kg wooden crate moved to 6 m ahead of it. The job's `operation`
`{"kind": "launch", "body_id": "demo_crate", "speed_m_s": 9, "direction": [0, 0, -1], "at_s": 0.2}` is applied by
`DemoOperationV3` as one velocity-change impulse on the crate's physics at t = 0.2 s (a declared external event: no transform
is written, and the audit counters stay at zero).

Result (retained bytes): the crate is launched at t = 0.205 s, slides, and strikes the car at t = 0.70 s with a relative
speed of 6.06 m/s and a contact impulse of 74.1 N·s (the demo expects at least 0.05 N·s for the car/demo_crate pair).
The parked 1,350 kg car reacts by a few millimetres per second (brakes on); the crate rebounds. EditMode and the
episode pass on the worker; nothing here is a capability verdict and it is never part of the 81.
