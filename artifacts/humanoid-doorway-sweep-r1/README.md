# S3-B26 doorway sweep (r1): why the humanoid found no way through a 1.0 m door

Run on the Linux worker on 2026-10-16 (00:43 to 00:45 local time, under the worker lock) by the E2 lane, an AI
agent session, from commit `0a542c8` on `ws-a/humanoid`, with `scripts/unity_v2_playmode.py --assembly
SceneLab.V2.DiagnosticTests` (Unity 6000.3.25f1, Vulkan, RTX 3060). One PlayMode test,
`DoorwaySweepTests.Doorway_Sweep_LogsPathStatusPerDoorAndVoxel`, built the doorway test's two-room scene 120
times (29 s) and logged for each variant the NavMesh itself (the walkable strip across the planes x = 3.9,
4.0 and 4.1 of the door at x = 4, from `NavMesh.CalculateTriangulation`), the path status from start to goal
and through the door, and a real walk of the humanoid driver with its limb clearance. It follows the run
`../humanoid-placeholder-r3/`, whose doorway test failed with `PathPartial` at the door plane.

**Result: the cause is the bake, not the door rule or the scene.** Every row reports an *effective* agent
radius of 0.5 m, height 2.0 m and climb 0.4 m (`effective_build_settings`), whatever radius the variant
asked for (0.30, 0.35, 0.40, 0.43 and 0.45 m all gave the identical NavMesh). The test had made its settings
with `NavMesh.CreateSettings()`, which returns a *copy* of the defaults: assigning `agentRadius` on the copy
changes nothing a `NavMeshSurface` bakes with, because the surface reads the registry
(`ProjectSettings/NavMeshAreas.asset`). So the NavMesh was baked for a 0.5 m agent, which leaves a corridor
of 1.0 - 2 x 0.5 = 0 m in a 1.0 m door. Nothing else mattered:

| Variant (door 1.0 m and 1.1 m) | Effect |
|---|---|
| lintel removed or raised to 2.40 m; agent height 1.0 m | none (the lintel's clear height of 2.10 m is above the figure) |
| jamb thickness 0.02, 0.10 or 0.20 m | none for connection (a thicker jamb only trims the strip's width a little) |
| `NavMeshModifier` area override off; minimum region area 0; tile size 1024; physics sync before the bake | none |
| voxel 0.0125 m | none at 1.0 m (corridor 0); the 1.1 m door passes |

The grid (door width against voxel size, effective radius 0.5 m, so corridor = door - 1.0 m; identical with
and without the lintel) shows how narrow a corridor stays open:

| Corridor (door - 1.0 m) | 0.0125 m | 0.02 m | 0.025 m | 0.0375 m | 0.05 m voxel |
|---|---|---|---|---|---|
| 0 or less (door 1.00 m and narrower) | closed | closed | closed | closed | closed |
| 0.05 m (door 1.05 m) | open (0.037 m) | open (0.040 m) | open (0.025 m) | closed | closed |
| 0.10 m (door 1.10 m) | open | open | open (0.075 m) | open (0.037 m) | open (0.050 m) |
| 0.20 m and wider | open | open | open | open | open |

Every walk that had a complete path arrived in 238 or 239 steps, with no limb penetration and a smallest limb
margin of 0.127 m (67 of 120 variants arrived; the rest had no path). **The plan's rule stands:** a door of
`max(1.0, 2 r_h + 0.10)` m leaves a 0.10 m corridor for a NavMesh baked at r_h, which stays open from a
0.025 m voxel (three to four cells) and even at 0.05 m. No change to the plan is needed. The 0.025 m template voxel
is kept for margin (the default voxel, a third of the radius, is coarser than the corridor).

Files: `doorway_sweep.json` (all 120 rows), `navmesh_d100_base.json` and `navmesh_d100_voxel_0.0125.json`
(the triangles near the door of the rule's door, to look at the neck: the walkable strip is empty at the
door plane), `playmode.xml` and `summary.json`. The fix is the humanoid agent type `humanoid_kin_v1` in
`NavMeshAreas.asset` and `NavBake.AgentTypeId`; the doorway test now reads the surface's build settings
back and asserts radius, height and climb, and the sweep bakes that type (`../humanoid-placeholder-r4/`).
