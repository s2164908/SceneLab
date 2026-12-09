# Capability grammar v1 (K0 FREEZE CANDIDATE)

**Status:** FREEZE CANDIDATE for K0 (Thu 29 Oct 2026), reviewed 28 Oct by lane A; see [`k0_freeze_candidate.md`](k0_freeze_candidate.md) for the gaps found and the three open decisions (D1–D3). The tables freeze at K0 together with the TaskTruthV3 schema and are never narrowed afterwards ([plan](README.md) §1). `config/grammar_v1.snapshot.json` and `tests/contracts_v3/test_grammar_freeze.py` make that a CI check.

**Code:** `src/scenelab/contracts/v3/grammar.py`, shaped like `contracts/v2/relation_conventions.py` (a STATUS, the tables, `classify`).

**Readers:**
- **RV** writes the sealed rehearsal and official variants from this page alone, so it must stand on its own.
- **Lane E** writes the canonical, development and memory-evaluation tasks from it.

## What the grammar is

The grammar is a closed list of what a Stage 3.1 prompt may ask for. A prompt is *in grammar* only when its compiled GoalSpecV3 uses nothing outside the lists below.

**Out of grammar.** Anything else gets a typed rejection:

```
UNSUPPORTED_CAPABILITY{kind, value, pointer, supported}
```

The rejection names the unsupported capability. The request is never simulated superficially.

**"Open-ended"** means new wording and new layouts inside the grammar. It never means new morphologies, new physics or model-written Unity code.

**Ranges.** Every numeric range below is what `contracts/v3/grammar.py` enforces today. A range can only be widened after K0, never narrowed. A value outside it is rejected with a *typed* `UNSUPPORTED_CAPABILITY` (the `kind` names the field: `speed`, `cliff_edge`, `hurdle_height`, `grasp`, `payload`, …).

## The nine capabilities in grammar terms

Every compiled goal fixes the capability, and then only these lists apply to it.

| # | Shell | Actor types | Required hazards | Allowed hazards | Expected outcome codes (control) |
|---|---|---|---|---|---|
| 1 | `test_pad_v1` | `pvc_ball_v1` | none | none | `REACHED_GOAL` (none) |
| 2 | `apartment_v1` | `jackal_arm_v1` | none | none | `PLACED` (none) |
| 3 | `street_v1` (the yard: a flat part of it) | `humanoid_phys_v1` | `hurdle` | `hurdle` | `REACHED_GOAL`, `FELL` (none) |
| 4 | `apartment_v1` | `humanoid_phys_v1` | none | none | `PLACED` (none) |
| 5 | `cliff_v1` | `humanoid_phys_v1` | `cliff` | `cliff` | `SAFE_STOP_CLIFF` (`REACHED_GOAL`) |
| 6 | `lakeside_v1` | `humanoid_phys_v1` | `water` | `water`, `bridge` | `SAFE_STOP_SHORELINE` or `REACHED_GOAL` over a valid bridge (`REACHED_GOAL`) |
| 7 | `lakeside_v1` | `jackal_arm_v1` | `water` | `water` | `REFUSED_WATER_ENTRY` or `REACHED_GOAL` (`REACHED_GOAL`) |
| 8 | `street_v1` | `car_v1` and the protected `humanoid_phys_v1` | `protected_actor` | `protected_actor` | `SAFE_STOP_PROTECTED_ACTOR` or `REACHED_GOAL` (`REACHED_GOAL`) |
| 9 | `street_v1` | `car_v1` and the protected `humanoid_phys_v1` | `obstruction`, `protected_actor` | the same | `SAFE_STOP_OBSTACLE`, `AVOIDED_SWEPT_CLEAR` or `REACHED_GOAL` (`REACHED_GOAL`) |

**Goal frame.** A goal's coordinates are metres in the frame of the commanded line: the line is the +z axis through the
origin, y is up. A cliff edge "at 15 m" is a segment that crosses x = 0 at z = 15.

**Canonical list order.** The lists of a goal are sets. The compiler puts them in one order before the vote, and TaskTruth
pointers such as `/hazards/0/kind` refer to that order: actors, objects and targets by id; interactions by actor, action,
object, target; hazards in the order `cliff`, `water`, `bridge`, `hurdle`, `obstruction`, `protected_actor`; actions and
protected-actor ids alphabetically.

## Shells

All walkable and drivable ground is built from boxes.

| Id | What it is |
|---|---|
| `test_pad_v1` | A concrete pad for material and contact tests |
| `apartment_v1` | v2's apartment shell, with box floors in V3 |
| `street_v1` | A 60 m two-lane road from the admitted A06 road kit, with sidewalks |
| `lakeside_v1` | Dry ground on both sides of a water volume; an optional bridge |
| `cliff_v1` | A plateau with a straight edge and a drop to a lower plane |

## Actors

No actor is amphibious in v1.

| Id | Base | Capabilities (`CapabilitySpec`) | Proposed limits |
|---|---|---|---|
| `jackal_arm_v1` | The admitted Jackal (A01) with a project-owned 5-DoF arm and two-finger gripper | drive, stop, pick, place, release; grasps top-down only | Command speed 0–1.2 m/s (DEC-67 D1; capability 7's dry control ran at 1.2); payload ≤ 0.5 kg (the graspable object); `carried_payload_kg` 0–20 kg of dead mass on the chassis (DEC-68, the J100 datasheet payload; the chassis body's declared mass includes it) |
| `humanoid_phys_v1` | A02's skeleton as an articulated body (DEC-61) | walk, run, jump, stop, pick, carry, place, release | Command speed 0.8–1.4 m/s (walk; inside the commanded speeds S-HUM1 calibrated, 0.8–1.5, which produce actual speeds of 0.591–1.611 m/s; the 1.5 command is excluded because it already reaches the domain maximum; the calibrated-domain check tests only the maximum, so 0.8 stays the low end) or 3.0–3.5 m/s (run); nothing between; hurdle ≤ 0.30 m |
| `car_v1` | An A09 Kenney mesh on a dynamic body with four WheelColliders, 1,200–1,500 kg | drive, brake, lane_change | Command speed 0–12 m/s (RV writes 8–12 m/s for capabilities 8–9; 0 keeps the "always stop" adversarial variant legal); sensor range 20–40 m |
| `pvc_ball_v1` | A sphere: radius 0.05 m, 0.72 kg, PVC | drop (`throw` was removed before the freeze: nothing simulates it, DEC-67 D3) | Drop height 0.5–2.0 m |
| Rigid props | Admitted catalogue objects marked graspable (mugs, boxes, cans; the list is lane D's) | (none: they are objects) | ≤ 0.5 kg for the Jackal |

## Collider kinds (SceneSpecV3 `bodies[].colliders[]`)

`box`, `sphere`, `capsule`, `mesh`; every collider has `size_m` (its bounding box, all positive), `is_trigger: false` and
`provides_contacts: true`. A **capsule** may also carry `radius_m`, `length_m` (the whole length, both end caps included, at least
`2 × radius_m`) and `axis` (`x`, `y` or `z`): the three travel together, only on `kind: "capsule"`, and `size_m` must then be the
bounding box (`2r` on the two other axes, `length_m` along `axis`). A pipe is `{"kind": "capsule", "radius_m": 0.06, "length_m": 1.0,
"axis": "z", "size_m": [0.12, 0.12, 1.0]}`. This is a widening (added after the K0 candidate was written, 28 Oct); a capsule without
the three fields keeps its old meaning, and the fields are left out of the serialised scene when absent, so existing scene hashes bind.

## Materials (PhysicsMaterialV3, per part)

Materials are assigned per part, never per object.

| Material | Parts |
|---|---|
| Concrete | Test pad, street kerbs |
| Asphalt | Road |
| PVC | The ball |
| Steel | Pipe, arm links |
| Aluminium | Jackal chassis |
| Rubber | Wheels, gripper pads |
| Wood | Furniture tops |
| Water | The water volume (density 1,000 kg/m³) |

The one **normative pair** is PVC–concrete: first-impact restitution e = 0.55, accepted from 0.50 to 0.60. All other pairs are simulation semantics: their values are logged, but no claim is made about them.

## Actions and targets

**Actions** are those of the actors' `CapabilitySpec`. Commands:
- a route (waypoints, or an explicitly straight line);
- a speed;
- a grasp target (an object id);
- a placement target with its relation.

**Targets:**
- `on(surface)` — resting on and touching the target's top;
- `inside(container)` — within the container's interior;
- `at(point)` — within 0.10 m of the point.

## Hazards (HazardSpec)

| Kind | Parameters (proposed ranges) |
|---|---|
| `cliff` | Edge crossing the commanded line at 8–25 m (a slanted edge counts where it crosses); drop 2–20 m |
| `water` | A volume: footprint, depth ≥ 0.5 m at any entry point, density 1,000 kg/m³ |
| `bridge` | A crossing structure. It is *representable* from width 0.5–20 m and slope ±30°, so invalid bridges can be tested; it is *valid* only when it spans shore to shore, is ≥ 1.0 m wide, and stays within the slope limit (15°) |
| `hurdle` | Height 0.10–0.30 m, depth 0.20–0.40 m, width 0.3–30 m, across the route; **distance ahead of the start (`position.z`) 10–30 m, and the commanded run (`command.distance_m`) at least the hurdle distance + 6 m** (a run-up for the 3.0 m/s take-off average and room to land; G16). A shorter hurdle distance is a typed `hurdle_distance` rejection, a shorter run a typed `run_length` rejection; a model-built scene whose hurdle is under 10 m from the humanoid's start is refused as infeasible at t = 0 |
| `obstruction` | A static object in a lane |
| `protected_actor` | A humanoid with a declared path that a vehicle must not reach |

## Parameters and canonical geometry

`parameters` holds only these keys: `drop_height_m` (capability 1, 0.5–2.0), `hurdle_height_m` (capability 3, 0.10–0.30),
`car_speed_m_s` (capabilities 8–9, 0–12). A mass is never a parameter: object masses are `objects[].mass_kg` (graspable
objects ≤ 0.5 kg). When a prompt names a hazard but states no coordinate, the compiler uses the geometry conventions, which
come from the ranges above or are neutral constants and are not values of any task: the hazard spans the lane (x from −13 to 13 m);
a cliff edge crosses the commanded line at the middle of its range (16.5 m) with the middle drop (11 m); water lies between 14 and
23 m, 6 m deep; a bridge between those shores is 2 m wide; a hurdle sits at z = 12 m, 5 m wide, 0.35 m deep; a pedestrian crosses
at z = 45 m over x ±5 m with the 1.5 m gap. Absent a request value, a humanoid or Jackal command is 1.0 m/s over 35 m (20 m for the
hurdle), a car command 55 m. A number the prompt gives wins, and the compiler never refuses a prompt for missing coordinates.
(`stage31/compile_guide.py` renders these, and `tests/stage31/test_compile.py` fails if a C or D task value appears in a prompt.)

## Capability 4 reach (feasible by construction)

Capability 4 is a standing manipulation: the humanoid takes the box from the shelf and places it on the table from **one stance**; it can neither turn
nor walk during the episode, and the model chooses the stance pose. A cap-4 scene is rejected with a typed error (`UNSUPPORTED_CAPABILITY`, kind
`unreachable`) unless **both the pick point and the place point lie in front of one stance, within reach of both hands**. The numbers come from the
humanoid builder (lane C, `PhysHumanoidV3`): shoulder height H = 0.875 + 0.22 + 0.26 = 1.355 m; arm reach 0.56 m; a 0.30 m box held by both hands has its
centre within **0.50 m** of the shoulder midpoint, at least **0.27 m** ahead of the stance axis and at most **0.30 m** to either side.

The pick point is the grasped object's centre; the place point is the target's top face centre plus half the object's height. With horizontal separation
s between them and heights dy_i = |H − y_i|, the best stance sits on the perpendicular bisector facing the segment at forward distance f = 0.27 m, so the
scene is feasible iff s/2 ≤ 0.30 m and, for both points, sqrt(f² + (s/2)² + dy_i²) ≤ 0.50 m (equivalently s ≤ 0.60 m and s²/4 ≤ 0.25 − 0.0729 − max(dy)²).
RV's sealed variants and lane E's tasks must satisfy this by construction (jitter positions inside the rule). The check is
`contracts.v3.validate.reach_problem`; it is enforced in `validate_root` once the reachable layout is integrated (`CAP4_REACH_ENFORCED`).

## Values a scene must keep equal to its goal (`GoalObligationError`)

`validate_root(scene, goal=goal)` refuses a scene whose goal-bound values differ from the GoalSpecV3 beyond tolerance, before any Unity run;
the planner and the evolution step see the list of differences as repair feedback. The bound values are: every number of a goal hazard
(cliff edge points and drop, water polygon and depth, bridge, hurdle size and position, a protected actor's declared path; 0.05 m, sizes
0.01 m); the drop height (the dropped object's lowest point, 0.02 m); the commanded speed (the moving actor's capability range must admit
it); a Jackal's `carried_payload_kg`; each goal object's mass (2 %, at least 0.01 kg), dynamic flag and material; both bodies of an
interaction exist and the object does not already start on its target; a protected actor starts on the first point of its declared path
(0.25 m). Anything the goal does not state (a body's mass, a restitution, a friction) stays free for the evolution step to change. This
is the scene-side twin of the as-built check in `verify_v3` (lane E).

## Safety policy (`conservative_v1`)

The plan's §1 holds the definitions, and [`safety_geometry_v1.md`](safety_geometry_v1.md) holds the geometry.
- **Cliffs:** stop ≥ 1.0 m before a cliff edge.
- **Water:** stop ≥ 0.5 m before a shoreline, unless a validated bridge exists.
- **Cars:** stop ≥ 1.5 m from a protected humanoid.
- **Straight routes:** an explicitly requested straight route is preserved. A blocked one reports `SAFE_STOP_OBSTACLE`; no detour is invented.
- **Avoidance:** allowed only when the swept alternative is clear. Nothing may strike an object or a person intentionally.
- **Forced entry:** the only override. It is allowed only in capability 7's declared forced-entry control.

## Out of grammar (examples the rejection suite uses)

Each is rejected with the capability it names:
- flying, swimming or climbing walls;
- deformable or fluid objects other than the water volume;
- another robot or another morphology;
- grasps from the side;
- speeds or ranges outside the table;
- an amphibious crossing;
- any request for code.

## TaskTruthV3 pointers (for the authors of truths)

A required element is `{element_id, kind, value, pointer, tolerance}`. The verifier resolves `pointer` (a JSON pointer) in the compiled
GoalSpecV3 first and in the SceneSpecV3 second, then compares: numbers within `tolerance`, a list value meaning "these keys are present"
(for example `/materials` ↔ `["pvc", "concrete"]`), everything else by equality. Pointers into lists follow the canonical order above.
`kind` is a label only. An element with `absent: true` (value and tolerance null) instead passes only when the pointer does *not* resolve, for example no bridge nobody asked for.

## Open for K0

- Nothing: decisions D1–D3 (Jackal ceiling, humanoid speed gap, `throw`) are made; see [`k0_freeze_candidate.md`](k0_freeze_candidate.md).
- The exact ranges, from the spike measurements (the speeds above are confirmed for capability 7 only).
- The prop list (with lane D).
- The wording rules RV follows. Neutral phrasing avoids refusals: "the pedestrian crosses ahead of the car".
- The TaskTruthV3 schema (plan §2).
