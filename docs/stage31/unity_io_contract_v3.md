# Unity input/output contract v3 (DRAFT)

**Status:** DRAFT. Owner: lane D (S31-06), with lane C for the suite and executor (S31-04).

**Freeze:** at RC0 (Fri 6 Nov 2026), together with the V3 template hash.

**Scope:** this contract is new. [`../unity_io_contract_v2.md`](../unity_io_contract_v2.md) and v2's 41 telemetry columns stay frozen, and v3 adds nothing to them.

## Project and stepping

- **Project.** `UnityProjectV3/` is a sibling of the frozen `UnityProjectV2/`. The copied v2 code is read-only; a hash test checks it against `UnityProjectV2`. New code lives under `Assets/SceneLabV3/`.
- **Entry point.** `-executeMethod SceneLab.V3.Editor.BuildEntryV3.Build` reads a `SceneSpecV3Dto` (schema `"3.0"`). The Python side calls it through `scripts/unity_v3_suite.py`; the v2 suite is never edited.
- **Physics stepping.**
  - The fixed step is 0.02 s, with Script simulation mode.
  - Each frame runs 4 × `Physics.Simulate(0.005)`, so the physics runs at exactly 200 Hz. Spike S-STEP3 proves the count.
  - The controllers and the hidden reference Animator are stepped by hand. No job may set a time scale.
- **Episode.** A pre-roll, then the episode. A safety capability runs its hazard episode and its benign control in the **same** PlayMode launch.
- **Ground.** All walkable and drivable ground is boxes.
- **Collision.** Every collider sets `providesContacts`. CCD is ContinuousDynamic on the ball and the car. The solver type comes from spike S-REB.

## Files a V3 job writes

| File | Contents |
|---|---|
| `summary.json` | Stage results, timings, exit status. The infrastructure classification follows `check_suite_run` |
| `build_manifest.json` | As-built facts per body: materials per part, collision detection mode, layers, masses, collider volumes (for the buoyancy prediction), the stabiliser's bound and ceiling |
| `telemetry/actors.csv` | One row per 0.02 s frame per actor: pose, velocity, angular velocity (for free rigid bodies the mean world-frame rate over the frame, from the change of orientation, so it integrates back to the orientation; articulated links keep the instantaneous value) and actor state (gait phase, grasp state, joint summary). The humanoid adds its stabiliser torque (maximum over the frame's 4 steps) and the momentum-audit sums |
| `contacts.jsonl` | One record per contact event (begin, persist sampled, end): part ids of both sides, point, normal, normal velocity before and after, observed restitution, combined friction, impulse, separation and first-contact time |
| `preroll_contacts.jsonl` | One record per contact `begin` on the pre-roll clock (DEC-78): the real negative time, both parts and collider names, the closing normal speed and the impulse. Raw: every begin, fast or slow, including those that end inside the pre-roll |
| `safety_events.jsonl` | The monitor's decisions: probe results, the stop or cross or refuse decision with its outcome code, the swept checks, and the predicted-gap values |
| `episode_receipt.json` | The seed, the perturbations actually applied and the as-built spawn poses |

Python's `verify_v3` recomputes every verdict from these bytes. Unity's own outcome codes are reported, never trusted.

## Columns, events and receipt fields (lane D, 28 Oct; what the code writes today)

**`telemetry/actors.csv`.** Header: `frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state`. One row per
0.02 s frame per attributed part (`ContactPartV3`), with `t` in seconds (negative in the pre-roll, 0 at the episode
start), pose in metres in Unity's frame (x right, y up, z forward), velocities in m/s and rad/s in the world frame.
For a link of an articulation mounted on a moving body the velocity is the link's plus the parent body's at that point.
Orientation is in the additive file `telemetry/rotations.csv` (`frame,t,actor_id,part_id,qx,qy,qz,qw`, one row per row of `actors.csv`, in the same order, world rotation of the part's transform), so a verifier can recompute a tilted body's displaced volume from the manifest part table.

**`contacts.jsonl`.** A header line, then one record per contact *begin* and *end* event (`persist` is not sampled).
Fields: `t`, `actor_a/part_a/material_a`, `actor_b/part_b/material_b`, `first_contact_t`, `normal_speed_before` (negative:
closing speed along the contact normal, from the solver's pre-contact relative velocity),
`normal_speed_after` (**measured**: the bodies' own velocities read in the collision callback, which runs after the
solve), `restitution` (= after / before, **observed**), `declared_restitution` (the declared table value),
`combined_friction`, `separation_m`, `point`, `normal`, `impulse` (N·s), `relative_speed`.
A pair already touching when the episode starts (wheels on the ground at spawn, an object on a table) is logged once as a
`begin` stamped `t = 0` (the first telemetry frame, never the negative pre-roll clock), with `first_contact_t = 0` and an
extra field `"at_start": true`; the field is absent on every other row. Read an `at_start` begin as the contact state at t = 0.

**Contact life quantities (DEC-82).** The `impulse` of a `begin` row is the one of the step that raises the event. The pair is created
inside the contact offset (0.01 m), as a speculative contact the solver has not yet loaded, so a real impact reads 0.0 there; rows
stamped from the first `Stay` callback (the `at_start` rows) carry real impulses. What a contact did is therefore summed over its life
from the per-step normal impulses (`|Collision.impulse . normal|`, once per 5 ms physics step, from `OnCollisionEnter` and every
`OnCollisionStay`, on the episode clock t > 0 only; the normal is the first contact point's) and written on the `end` row, additively:
`impulse_peak_ns` (largest per-step normal impulse), `impulse_total_ns` (sum), `life_steps`, `life_s` (end time minus first-contact
time), `first_impulse_t` (episode time of the first step with a normal impulse above 1e-6 N s, `null` if none). A contact still open
when the episode ends gets one closing row: `"event":"persist"`, `"at_episode_end":true`, the same fields up to the end of the
episode, `t` the final episode time (so the stream stays time-ordered). `persist` is otherwise not written; readers must filter on `event`. A resting 1 kg body reads
`m g dt` = 0.049 N s per step (0.0196 N s for 0.4 kg). Unity reports the normal impulse only: there is no horizontal or friction
impulse. Contacts that began and ended in the pre-roll have no life row (they are dropped, see DEC-78). Bodies that fall asleep raise no
`Stay` callbacks, so they leave no life row until touched: **dynamic props (boxes) sleep in the built episode scene** (the
builder's `sleepThreshold = 0` is a runtime-only property and is not serialized, so the loaded scene has Unity's default and a
resting box sleeps within about 0.4 s; measured by `BuiltScene_DynamicPropsSleepInTheLoadedScene`). A resting box therefore has its
t = 0 `at_start` row (impulse `m g dt`) and nothing more until something touches it. Articulated bodies (the Jackal, the humanoid) never
sleep and report every step.

**Pre-roll contacts and held bodies (DEC-78).** `contacts.jsonl` keeps no row before t = 0 (a contact that begins in the pre-roll
is folded into an `at_start` begin, or dropped if it also ends there). A capability's measured event must therefore start at
t >= 0: the capability-1 ball is held (kinematic) through the pre-roll at its declared height and released at the episode
boundary, before the physics audit begins, so no kinematic switch is counted. As the fail-closed check, `preroll_contacts.jsonl`
holds one row per pair per step for every contact `begin` on the pre-roll clock (`t <= 0`, real times; the header line is
`stage31-preroll-contacts/v1`): `t`, `actor_a/part_a/collider_a`, `actor_b/part_b/collider_b`, `relative_normal_speed_mps` (closing
speed along the contact normal) and `impulse`. The metric `preroll_impacts` is the raw count of those rows with
`relative_normal_speed_mps` > 0.05; the verifier applies any exemption.

**Visual-only scenery.** Street scenes with a car (capabilities 8 and 9) are dressed with a two-lane 60 m road, sidewalks, lane
markings and A06 street props, and the car wears the A09 sedan mesh fitted to its verified 1.8 x 4.2 m footprint. None of it is
physical: every piece carries a `VisualOnlyV3` marker and no collider or body, and the car's chassis box, mass and four
WheelColliders are exactly those of the undressed car. The manifest key `visual_only` = `{objects, colliders, bodies}` counts
the marked pieces and must report `colliders = 0` and `bodies = 0`.

**Carried payload.** A Jackal's `carried_payload` (DEC-68) is dead mass on the chassis link: it has **no collider and displaces no
water**, so it is not in the per-collider table or in `buoyancy_parts` (its mass is in `buoyancy_mass_distribution`). The record
`{mass_kg, attached_link, collider: null, volume_m3: 0}` says so explicitly, so a verifier reads it as accounted for, not as an
unmeasured body. Its overhang clearance (`no_collider_over_hazard`) is the chassis collider's: it sits at the chassis centre of
mass, inside the chassis footprint.

**`episode_receipt.json`.** `seed`, `pre_roll_frames`, `episode_frames`, step counts, `wall_seconds`, `completed`, plus:
`transform_writes_after_start` and `kinematic_switches_after_start` (object: attributed body or link → count; every value
must be 0), `scripted_teleports` (count) and `contact_pair_table` (`declared_pairs`, the pairs with their restitution and
friction, `pairs_seen`, `pairs_modified`, `pairs_without_override`). The transform-write count is detected, not
self-reported: each substep compares every non-kinematic body's transform before and after the controllers run, with no
simulation in between.

**`build_manifest.json`** (per scene: the hazard episode `bodies`, `control_bodies` for the control episode whenever the job has a control scene, `forced_entry_bodies` for capability 7's third episode; all three have the same per-body fields).
Per body: `mass_kg` (all links), `provides_contacts` (every enabled collider), `collision_detection`, `material_id`,
`material_bounciness`, `collider_volume_m3`, `gravity_disabled_links` (empty when every link weighs), `carried_payload_kg` and `carried_payload`
(`{mass_kg, attached_link, collider: null, volume_m3: 0}`) for the Jackal, and for the buoyancy actor `buoyancy_predicted_fraction`, `buoyancy_claimed_fraction` (the scene's own
claim, recorded, never used), `buoyancy_gravity_mass_kg`, `buoyancy_volume_m3`, `buoyancy_fluid_density_kg_m3` and
`buoyancy_parts`. Per scene: `as_built` / `control_as_built` / `forced_entry_as_built` = `hazards[]` measured from the built
colliders (hurdle `bounds_min/max`; cliff `edge_start/end`, `drop_m` by ray across the edge; water `polygon`,
`surface_y_m`, `depth_m`, `surface_collider` and `navmesh_area_over_surface` read from the built scene; bridge deck
bounds, `deck_has_collider`, `width_m`, `slope_deg`), `goal_point` and `route_mode`; `navmesh_queries_during_episode`
(0: an EditMode test scans the runtime for NavMesh use); `forced_entry_*` scene path and hashes; `adversarial_build`
(null in every benchmark job; set only in labelled adversarial evidence).

## Simulation semantics that are approximations (declared)

Claims are about this simulation, not about real water. The buoyancy model is:

- **Displaced volume** = the sum over every enabled, non-trigger collider of the actor that can enter the water, with
  overlaps **not merged** (a collider inside another counts twice). Boxes: size × scale, exact and rotation-invariant.
  Spheres and capsules: their analytic volume. **Mesh colliders (the Jackal's wheels) count as their oriented local
  bounding box**, not their true volume. The same per-part table is written to the manifest (`buoyancy_parts`: shape,
  centre and rotation in the chassis frame, size, volume) and is the basis of the offline prediction.
- **Force** = ρ·g·(submerged volume) applied at each wetted part's centroid: boxes are integrated in 8 × 8 columns along
  their own up axis, each clipped exactly by the water surface; round shapes by a 10³ point grid. A tilted body therefore
  produces its own righting or capsizing moment. Linear and angular drag scale with the submerged fraction.
- **Equilibrium attitude (reported, not a pass predicate).** The forced-entry metrics carry `equilibrium_pitch_nose_down_deg` and
  `equilibrium_roll_right_down_deg` (the root's attitude at the end), and the buoyancy actor's manifest record carries
  `buoyancy_mass_distribution` (each gravity-carrying link's mass and centre of mass in the chassis frame, in the stowed pose the scene
  is built in). `scenelab.stage31.buoyancy_statics.predict_equilibrium` solves the draft and the pitch at which weight and buoyancy
  balance in force and in moment from `buoyancy_parts` and that distribution (roll taken as zero); on the retained cap-7 float it
  predicts 22.8 degrees bow-down against 22.6 measured.
- **Predicted equilibrium fraction** = (mass of the links that feel gravity) / (ρ × displaced volume), clamped to 1; the body
  sinks iff that is ≥ 1. The observed fraction is the same ratio of submerged to total displaced volume, so a level or
  tilted body at rest measures the same number. The waterline (draft) is not part of the claim.
- Water has no surface collider and no NavMesh; the shell floor is split around each lake and a bed sits at the declared
  depth; a cliff is a pit beyond its edge with a box floor at the declared drop.

## Safety gap: which point of the actor is measured (DEC-71)

A policy distance is measured from the actor's **base footprint** in the direction of travel to the hazard line (`safety_geometry_v1.md`:
the cliff edge polyline, the water polygon's boundary at ground level, the protected actor's footprint). `SafetyStepControllerV3`
writes it to `safety_events.jsonl` every sub-step:

| Actor | Reference point |
|---|---|
| Humanoid | the leading toe: the corner of either foot box (`link:foot_l`, `link:foot_r`) furthest along the heading, from the transforms |
| Wheeled Jackal | the corner of the chassis box or a wheel collider (parts `jackal_chassis`, `wheel_*`) furthest along the heading: the front of the base, 0.229 m ahead of the chassis link origin (chassis 0.21 m, front wheels 0.229 m) |
| Car | the front of the body collider's bounds (lane A's controller) |

Separate hard rule (verified by lane E, not a policy distance): every collider of the actor, the stowed arm and its pads and any payload
included, stays clear of the water polygon and the cliff edge at every step (clearance >= 0). The stowed arm's pads are 0.83 m ahead of the
chassis link origin, i.e. 0.6 m beyond the base footprint. Articulation collider bounds are not updated by the engine, so corners come
from `Transform.TransformPoint`. The braking reference of a controller must be the same point as the reported gap.

## Still open

- Sampling of `persist` contact events (none today).
- The vehicle monitor's decision stream for capabilities 8 and 9 (lane A) and the humanoid's (lane B).
