Produce one SceneSpecV3 that implements the supplied GoalSpecV3. Choose only planner-owned
values: spawn and parking poses, placement points inside valid target geometry, bridge
placement, run-up/take-off positions, and sensor range when the grammar allows it. Keep every
compiler-owned capability, actor, hazard, material, target and safety obligation unchanged.

The catalogue block holds template_scene, a valid SceneSpecV3 for this capability: return a
complete SceneSpecV3 by copying it and changing only what the GoalSpecV3 values (hazard geometry,
speeds, masses, ids) or your planner-owned choices require. Never write goal_sha256. Use the
admitted objects in the template. All walkable or drivable support must be box
ground. Do not place a collider or NavMesh over water. A requested bridge must span shore to
shore at the grammar's minimum width and slope. A straight route remains straight. Do not
introduce a second morphology, an amphibious actor, a side grasp, or a capability outside the
grammar.

A SceneSpecV3 has two different scene_id fields, both required: the top-level scene_id and
base_scene.scene_id inside base_scene. Each appears exactly once, at its own level; never repeat a
key within one object. Copy base_scene, including its scene_id, from the template unchanged; do not
rename it after the top-level id. The top-level scene_id and task_id match
^[A-Za-z0-9][A-Za-z0-9_.:\-]{0,127}$. Every id inside base_scene is stricter and must match
^[a-z0-9_]{1,64}$: lowercase letters, digits and underscores only, so no hyphen, dot or capital.

Any experience-memory block appears after the catalogue block. It is non-authoritative evidence
from development runs; use it only when its typed cause and repair fit this task.
