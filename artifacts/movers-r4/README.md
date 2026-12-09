# S3-B29 first part, mover playback: the acceptance run on the movers head (r4)

Run on the Linux worker on 2026-10-16 (22:46 to 22:52 local time, under the worker lock) by the E2 lane, an AI agent session. The code is commit `049303c` on `ws-b/movers`
(the Jackal head `24d5fa8` plus mover playback), run by `scripts/unity_v2_suite.py --playmode` under `config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop
GPU) on both canonical fixtures with their development catalogues.

**Result: passed, for both fixtures.** EditMode 31 of 31, PlayMode 12 of 12, `ProjectSettings` unchanged (the 12th PlayMode test is `Episode_MoversFollowTheirKeyframes`).

| Fixture | Movers | Max displacement error against the keyframes | E1's `verify_episode` (`episode_check.json`) |
|---|---|---|---|
| apartment | `cart_01` (scripted path, 3 keyframes), `door_01` (hinge, 2) | 3e-6 m | no problems, **no hard failure**: the Jackal arrives at 6.60 s; `OB-MOVE`, `OB-PROX`, `OB-ROBOT`, `OB-LIGHT` and `H.dyn_arrival` pass |
| street_yard | `pedestrian_01` (scripted path, 2), `gate_01` (hinge, 2) | 2e-6 m | no problems, **no hard failure**: the humanoid arrives at 10.0 s; `OB-MOVE`, `OB-PROX` and `OB-ROBOT` pass |

Both fixtures' `hard_failures` were `OB-MOVE` (yard) and a list led by the Jackal's DM3 gates and `OB-MOVE` (apartment) in `../telemetry-v2-r4/`, before the Jackal and the movers.

A mover is a kinematic `Rigidbody` moved with `MovePosition` and `MoveRotation` (a scripted path) or a `hinge` child turned about its local y (a door or gate leaf), frozen at its built pose through the
pre-roll; `KeyframeMath` implements E1's `trace_support._object_pose` and `tests/unity_v2/test_telemetry_v2.py` compares the two on both fixtures; the test compares each mover's displacement in
`objects.jsonl` with its keyframes (within 0.03 m and 1 degree), and the measured worst error is 3e-6 m. A `NavMeshObstacle` follows a scripted mover (carving per `nav.role`).

In-session replays (`replays.json`): the objects, the navtrace and the lights are byte-identical across the three runs in both fixtures and the yard's robot telemetry is identical;
the apartment's Jackal telemetry is identical across its three runs in this launch (`physics_driven_robots` per run; the top-level `telemetry_identical` of a run is false whenever a
physics-driven robot is present, because the test does not assert bit-identity for it: read the per-robot flag), while two fresh launches of these bytes differ by up to 2.0 cm and 2.6 degrees
(`../jackal-reproducibility-r1/`, the pair jm-r4 and jm-r4b).

Files: per fixture `summary.json`, `build_receipt.json`, `build_phases.json`, `dto_roundtrip_report.json`, `editmode.xml`, `playmode.xml`, `replays.json`, `movers.json`, `jackal_drive.json`,
`episode/` (`episode_receipt.json`, `telemetry/`, `trace/`), `episode_check.json`, `first_in_session/episode_receipt.json`.
