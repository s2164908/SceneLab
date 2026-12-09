# S3-B26 doorway sweep (r2): the door rule against voxel size, on the registered humanoid agent type

Run on the Linux worker on 2026-10-16 (01:29 to 01:31 local time, under the worker lock) by the E2 lane, an AI
agent session, from commit `8428c51` on `ws-a/humanoid`, with `scripts/unity_v2_playmode.py --assembly
SceneLab.V2.DiagnosticTests`. The same sweep as `../humanoid-doorway-sweep-r1/`, but every variant now bakes the
humanoid agent type `humanoid_kin_v1` of `ProjectSettings/NavMeshAreas.asset`: the effective build settings of
every row read radius 0.45 m, height 1.8 m and climb 0.3 m (in r1 they read 0.5, 2.0 and 0.4). 112 variants,
20 s; the variants that changed the bake radius or the agent height are gone.

**Result.** The rule door (1.0 m, a 0.10 m corridor after erosion) is open in every variant, and the humanoid
walks through it with no limb penetration and a smallest limb margin of 0.145 m (0.094 m with a 0.20 m jamb),
with or without the lintel, thick or thin jambs, the area modifier, a larger tile or minimum region area. The grid
(effective radius 0.45 m, so corridor = door - 0.90 m):

| Door (corridor) | 0.0125 m voxel | 0.02 m | 0.025 m | 0.0375 m | 0.05 m |
|---|---|---|---|---|---|
| 0.90 m (0.00 m) | closed | closed | closed | closed | closed |
| 0.95 m (0.05 m) | open (0.025 m) | closed | open (0.025 m) | closed | closed |
| 1.00 m (0.10 m, the rule) | open (0.087 m) | open (0.060 m) | open (0.075 m) | open (0.037 m) | open (0.050 m) |
| 1.05 m and wider | open | open | open | open | open |

(The number in brackets is the width of the walkable strip across the door plane.) A corridor of 0.05 m is at
the edge of what a voxel grid keeps open (it depends on how the grid falls on the jambs), and 0.10 m is open
from 0.0125 m to 0.05 m: the rule's margin is what makes the doorway robust, and the 0.025 m template voxel
leaves it three to four cells wide. If r_h moves at G1b or T9 (the CC0 fallback measured 0.567 m), the door
follows the rule, and the corridor stays at 0.10 m.

Files: `doorway_sweep.json` (all 112 rows), `navmesh_d100_base.json` (the triangles near the rule's door),
`playmode.xml`, `summary.json`.
