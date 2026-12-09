## What this is

S3-B29, first part (E2 lane, an AI agent): mover playback and carving obstacles in `UnityProjectV2/` (`docs/unity_io_contract_v2.md` §10). A spec object with `motion.kind` `scripted_path` or `hinge` gets a `MoverPlayback` at P5: a kinematic `Rigidbody` moved with `MovePosition` and `MoveRotation` (cart, car, pedestrian) with a `NavMeshObstacle` that follows it (carving per `nav.role`), or the `hinge` child of a hinged asset turned about its local y (door, gate leaf). Movers are frozen at their built pose through the pre-roll; the episode starts them with the robots. `KeyframeMath` (no UnityEngine) is E1's `trace_support._object_pose`, and `tests/unity_v2/test_telemetry_v2.py` compares the two on both fixtures. The S3-B29 ledger row is IN PROGRESS (this is its first part: robot params beyond the Jackal's wheel friction, physics materials, material variants and `mover_time_offsets_s` are not done). Stacked on S3-B25 (#68, merged).

## Evidence (real Unity 6000.3.25f1, Vulkan, RTX 3060, under the worker lock)

`artifacts/movers-r4/` (commit `049303c`, the Jackal head plus mover playback; this head adds only the merges of main): EditMode 31 of 31 and PlayMode 12 of 12 on both canonical fixtures, `ProjectSettings` unchanged. `Episode_MoversFollowTheirKeyframes` compares each mover's displacement in `objects.jsonl` with its keyframes: the worst error is 3e-6 m (apartment: the cart and the door; yard: the pedestrian and the gate). **E1's `verify_episode` reads both episodes with no hard failure**: the apartment's Jackal arrives at 6.60 s and the yard's humanoid at 10.0 s, with `OB-MOVE`, `OB-PROX` and `OB-ROBOT` passing (before the movers `OB-MOVE` failed on both fixtures, `artifacts/telemetry-v2-r4/`).

## Reproducibility (read this with #68)

The movers, the humanoid, the props and the lights reproduce across fresh launches of identical bytes (`artifacts/telemetry-v2-r4/`); the articulation Jackal in the apartment does not (`artifacts/jackal-reproducibility-r1/`: its first physics step is random among a finite set of states, up to 6.7 cm and 5.7 degrees apart over an episode, no gate outcome flips). `replays.json` here: the objects, the navtrace and the lights are byte-identical across the three in-session runs in both fixtures; the top-level `telemetry_identical` of a run is false whenever a physics-driven robot is present because the test does not assert bit-identity for it (read the per-robot flag in `physics_driven_robots`: the Jackal's three runs in this launch happen to be identical).

## Checks

`CONTRIBUTING.md`'s list on head `2dee4cf` (after the merge of main with #68 and #69 and the rebuilt manifest), as the detached unit `s3-e2-checks-movers`, run alone: ruff check, ruff format --check, mypy on win32, linux and darwin, export-schemas --check and verify-release --fetch-assets pass, and pytest gives 2083 passed, 37 skipped (Windows-only). No model spend.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
