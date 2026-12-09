# A03 (KayKit Rogue) swing envelope with turns (S3-B26 T9 diagnostic), run r4

Run on the Linux worker on 2026-10-16 (20:27 to 20:29 local time, under the worker lock) by the E2 lane, an AI agent session: the commit is the head of
`ws-a/a03-turns` at `fe69bb3`, run by `scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A03TurnTests` under
`config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU). The run passed (`summary.json`).

**What it measures.** The admitted CC0 avatar (A03, `Assets/SceneLabV2/Catalogue/A03/Rogue.fbx`, scaled to the template's 1.8 m, props hidden) walks through the humanoid
driver as a job would run it (a `NavMeshAgent` plans, the `CharacterController` moves the body at 1.2 m/s, the clip plays on the `Animator` through an
`AnimatorController` with one looping state), on a straight route and on routes with one turn of 45 and one of 90 degrees to the right, for `Walking_A`, `Walking_B` and
`Walking_C`. `SwingEnvelope` samples the lateral reach of the forearm and hand capsules (bound to the animated bones by `HumanoidAvatarBinding`) every step;
r_h = envelope + 0.05 m (05 §5.2); a door is `max(1.0, 2 r_h + 0.10)` m (05 §4.2). Nothing asserts a threshold; the decision on the doors is the operator's (G1a, 6 Nov).

| clip | straight | 45 degree turn | 90 degree turn | r_h | door |
|---|---|---|---|---|---|
| Walking_A | 0.544 m | 0.540 m | 0.544 m | **0.594 m** | 1.29 m |
| Walking_B | 0.516 m | 0.514 m | 0.516 m | **0.566 m** | 1.23 m |
| Walking_C | 0.529 m | 0.529 m | 0.529 m | **0.579 m** | 1.26 m |

(`table.md` is the same table per run; `a03_turns.json` has every run's samples, reach range and animator state.) Reference: the placeholder rig's measured r_h is 0.407 m (the
template's 0.45 m), the plan's trigger 0.50 m.

**Readings.** (1) A turn does not widen the envelope: the envelope on the 45 and 90 degree routes equals the straight one (to a millimetre, and the reach
range is identical in all three routes of a clip), because the driver rotates the body rigidly and the clips carry no turn component; the runs have 19 and 37 turning samples (a yaw
rate above 5 degrees a second). (2) All three clips exceed the 0.50 m trigger (by 0.066 to 0.094 m). (3) The figure is 0.027 m above the earlier straight-only measurement
of `Walking_A` (0.517 m, `../humanoid-a03-qualification-r2/`, sampled in place in the editor); this run is the full driver walk on the animated bones, and I have not isolated the
cause of the difference. (4) A02 (Starter Assets) is not yet qualified the same way; it needs the operator's import.

**Why the first two runs of this diagnostic measured nothing.** They left the avatar in its bind pose (a lateral reach of 0.721 m, constant): a model prefab's `Animator`
culls by renderers (`cullingMode` = `CullUpdateTransforms`) and the test has no camera, so its bones never updated. `HumanoidAvatarBinding.Bind` now sets
`AnimatorCullingMode.AlwaysAnimate` (the run records `animator_culling_mode_before_binding` and `_after_binding`), which an episode with the avatar needs as well, since otherwise the limb
capsules, the envelope and the telemetry would depend on where the cameras look. A third run (r3, at `0c9a96a`) produced these same numbers (the runs are identical to r4's) and was red only because its own check demanded
2 cm of lateral arm swing (the clips swing the arms mostly fore and aft: `Walking_B` varies 6 mm laterally); r4 checks that the animator looped and that the reach varies by more than 3 mm.

Files: `summary.json`, `a03_turns.json`, `playmode.xml`, `table.md`.
