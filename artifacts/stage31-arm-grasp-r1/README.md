# Stage 3.1 Jackal arm and contact-gated grasp

This run exercises the five-revolute-joint Jackal arm and two-finger prismatic gripper on Unity
6000.3.25f1. It is an integration check, not a capability gate result or real-world fidelity claim.

- command: `uv run --frozen python scripts/unity_v3_suite.py --job fixtures/stage31/minimal_v3_job.json --out /tmp/stage31-arm-r6 --timeout-s 900`
- build: passed
- EditMode: 18/18 passed, including the three arm/grasp tests
- PlayMode: 4/4 passed
- physics: 200 Hz target, four 5 ms `Physics.Simulate` calls per 20 ms frame
- grip: prismatic articulation targets only; no post-start finger transform writes
- grasp: a `FixedJoint` forms only after both pads touch the same target and is removed on release

The raw workspace and Unity logs remain under `/tmp` and are not committed.
