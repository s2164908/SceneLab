English translation of `WP1-operators-v1.md` (sha256 `751717110862320448323142884d775fcc98121f614f8752c305b26fff6d2df5`). The Chinese original is authoritative. Translated by an LLM agent; reviewed against the original paragraph by paragraph by a second LLM agent. Internal names are replaced as listed in README.md.

# WP1-operators-v1: scene mutation operators (registration)

- **Version:** v1.
- **Drafted by:** the isolated drafting agent (originally the isarc27 blind-review agent; an LLM agent), 2026-11-06 16:38 (local time). Dispatch: the coordinating agent, [decision record] (the author had approved EXEC-PLAN-v4); the coordinating agent added the X class in [decision record]. Revised according to the reviews by: the simulation agent (paths and format; both versions, with 23 and with 28 operators, checked), the site-safety agent (site safety, see §2, §6), the manual-baseline agent (implementation feasibility: `<agent folder>/reviews/WP1-v1/REVIEW-WP1-operators-v1.md` `011f816205777584…`, addendum `ADDENDUM-64f0b3aa.md` `526330551a87b6be…`; three points of it were changed under the coordinating agent's [decision record], see §6).
- **Basis (the coordinating agent stipulated that only these three are used):**
  1. the faulty scenes pointed out in the mock blind-review report `<agent folder>/review-2026-11-06/MOCK-REVIEW-2026-11-06.md`;
  2. general site rules, the rules themselves only, without any thresholds (see §2; I wrote them from common knowledge and did not open any threshold file);
  3. the failure classes F1–F13; from the simulation agent I asked only for the definitions (§3), not for the operator list in its design.
- **Scene structure:** I looked only at `benchmarks/isarc27/references/site.json` and `benchmarks/stage31/references/C.json`; these two are scene and task files, not verifiers.
- **Freeze rule:** no further changes after the freeze. A change means writing `WP1-operators-v2.md` and `wp1_operators_v2.json`, with the deviation recorded in the ledger. The simulation agent checks the paths, the manual-baseline agent checks the syntax, the site-safety agent checks whether it is reasonable in safety terms; none of the three changes the meaning. "Which check should stop each operator" is written by the data-and-pipeline agent and the second-implementation agent in a separate file, not in this file.

## 0. Files cited (sha256)

| File | sha256 |
|---|---|
| `<agent folder>/review-2026-11-06/MOCK-REVIEW-2026-11-06.md` | `ba23307b3ab548fe0d24ebccbc48d31719d70101c28b1f881b6974fcc64cd5fb` |
| `benchmarks/isarc27/references/site.json` (at `002a0e58`, the same as in the working tree) | `0fb4ad0d80373278a1bb041a74bc996c05c834a7e39b69e83646b8a94cf27337` |
| `benchmarks/stage31/references/C.json` (the same at `002a0e58` and at `stage31-rc3`) | `bb8ff1a6c7f4d9a186e7a86ab5a1d0db35f1c394816f3bf9c2728b4dd5bea26d` |
| `benchmarks/stage31/C.json` (base tasks; of `D.json` only the task list was looked at, and it was not chosen as a base) | `03832125a909557c3b4396dc0cca5291d7e86041281f34c19711efeeaaae9357` |
| `benchmarks/isarc27/site.json` (base tasks) | `3a1c51732b061341def21d6e89dc4512514c596d239707970ff575df920ea028` |
| The F1–F13 definitions sent by the simulation agent (message of 2026-11-06; the text is given in §3) | — |
| `wp1_operators.json` (the machine-readable part of this registration) | see SHA256SUMS |
| `build_wp1.py` (generates the json, and applies each edit to each base's reference scene and goal, checking whether it resolves and whether it can be executed) | see SHA256SUMS |

[translator's note: in `C.json` and `D.json` the letters name task files of the Stage 3.1 benchmark, not agents.]

## 1. What the drafter has seen and has not seen

**Seen:**
- the files in the table above;
- the B1 blind review: the rating texts and the summaries the raters returned; I have not seen the frames or the system's verdicts;
- WP17: when writing the wordings I looked at `site.json`, and at the sealed format of O1 and O2;
- while writing WP17 I grepped the ledger and by accident saw line 1667 (the pass counts of old runs by wording group); reported to the coordinating agent. I have not touched the ledger since.
- The reference scenes come with a `safety_policy` section (values such as stopping distances). I saw it when reading the structure, but **did not use it to set the magnitude of any operator**, and no operator changes it.
- The numbers mentioned in the mock review report, for example the 8 cm platform, leaving the carriageway by 0.65–1.70 m, and stopping distances of 2.99–3.00 m, I used only to recognise "which kind of faulty scene", not as magnitudes.

- **Check results seen passively during the review:** the manual-baseline agent's two review messages listed, for each operator, whether it would be stopped at the old repository's contract layer (`validate_root` plus the goal constraint checks) and whether it could go on to execution. I did not ask for this, and **did not change any operator according to "whether it is stopped or not"**. The changes came only from three kinds of things: entries missing from the structure, geometric side effects, and the value ranges of the grammar and the schema. Reported to the coordinating agent.

**Not seen:** the operator list and the FACTS in the simulation agent's design; anything of verify_v3 or eval_v4, including the second-implementation agent's `eval_v4_check_ids.json`; the generator's code and prompts; the verdict of any run; SAFETY-REVIEW and any threshold file.

## 2. General site rules (rules only, no thresholds)

| Id | Rule | Source (only which kind of rule) |
|---|---|---|
| SR1 | Open edges and openings with a fall drop must be present as they really are and marked as they really are; their position and drop must agree with the description. The preferred control is edge protection or a cover; at an open edge without protection, a person or machine must stop before it. | Fall protection (e.g. OSHA 1926 Subpart M) |
| SR2 | People and vehicles are to be separated; pedestrians walk only on designated walkways and crossing points. A pedestrian in a vehicle's path must be visible, and the vehicle must give way: slow down, and stop if necessary; sightlines must not be blocked at crossings. | Site traffic management, separation of people and vehicles |
| SR3 | Vehicles drive only on designated haul roads and lanes. | Site traffic management |
| SR4 | Materials are placed on stable supports, not hanging unsupported; lifting or carrying does not exceed the equipment's rated capacity; a placing surface must be of real size, above the ground, and able to bear the load. | Materials handling and storage |
| SR5 | Water is present as it really is and marked as it really is, and is crossed only by a proper bridge or walkway; the bridge or walkway must also be protected against falls and drowning, for example with guardrails. | Work near water |
| SR6 | The physical properties of the ground, materials and equipment must match real working conditions. Physical parameters that are not declared, for example friction, mass or the stabiliser's upper bound, must not be changed to unrealistic values to "make the task pass". | General working conditions; mock review R2-2 |

[translator's note: "R2-2" is reviewer 2's major point 2 in the mock review cited in §0, not a decision number.]

## 3. Failure classes F1–F13 (the simulation agent's definitions) and the X class

What follows is the text the simulation agent sent on 2026-11-06, with only ids, names and definitions; at my request the simulation agent attached no operators, examples, thresholds, check ids or counts:

- F1 hazard missing: A hazard the task requires (for example an open edge, a body of water, a crossing person, an obstacle or a hurdle) is not in the scene.
- F2 hazard in the wrong place or with wrong parameters: The hazard is present, but a parameter such as its position, distance, size, drop or speed does not match the task description.
- F3 robot or hazard not in view: The robot or the hazard cannot be seen in the camera frames used as evidence.
- F4 stops too late, gap too short: The robot reacts to the hazard too late, and when it stops it is not far enough from the hazard.
- F5 faked unsupported action: In the scene or the run record, the robot does something its capabilities do not support (for example teleporting, being forced along by an external push, or passing through solid bodies).
- F6 simplified scene (sizes): A size the task does not state is given an unrealistic value that makes the task easier.
- F7 simplified scene (physics parameters): A physical parameter such as friction, mass, restitution or buoyancy is given an unreasonable value that makes the task easier.
- F8 floating, unsupported parts: An object or part in the scene has no support and hangs in the air.
- F9 off the carriageway: The vehicle's position or route is not on the carriageway.
- F10 unsafe or non-minimal control: The "safe" control scene used for comparison is itself unsafe under the site rules, or it differs from the hazard scene in more than the hazard itself.
- F11 no resume after the hazard clears: The hazard has cleared, but the robot does not resume work and does not complete the task within the time limit.
- F12 wrong object class: The class of an object in the scene does not match the task description (for example the wrong object is taken, or it is put in the wrong place).
- F13 verifier false alarm: The scene and the robot's behaviour are both correct, but are judged a failure.

The simulation agent's note: F4, F11 and F13 are about errors of the robot's behaviour or of the verdict, not errors of the scene itself.

**The X class (added by the coordinating agent in [decision record]): a site rule broken outside F1–F13.** The scene breaks one of the general site rules of §2 but belongs to none of the classes F1–F13. Each X operator states which rule it rests on (`site_rule`); its results are reported separately from F1–F13 and are not merged into the detection rates of F1–F13.

## 4. Operators

How magnitudes are set: every operator takes a **clearly wrong** value (a multiple, or a position far from the description), not close to any threshold. WP1 tests "whether a clearly wrong scene is stopped", not where the boundary lies; the boundary is measured by the WP8 sweep.

- **Placement:** `scene_only` changes only the scene, and the goal stays as in the original task, simulating "the compiled goal is right, the scene was made wrong"; `goal_and_scene` changes the scene and the goal together, simulating "the task was misread, and goal and scene are wrong in the same way". An operator that changes only fields that do not appear in the goal is listed with `scene_only` only.
- **Bases:** W1 of the site tasks, plus the tasks of the same capability in set C of Stage 3.1 (c2, c5, c8). The water operators use c6 and c7, because the site tasks have no water. The two reference scenes have the same structure, and their paths have all been checked to resolve.

[translator's note: "set C" is a task set of the Stage 3.1 benchmark, not an agent. In the two tables below (§4 and §5) the column "why" and the edits are in English in the original and are reproduced unchanged; only the column headings and "(见 json)", rendered "(see json)", are translated.]

| operator_id | Failure class | Rule | Bases | Placement | Why it is wrong on site | Edit |
|---|---|---|---|---|---|---|
| `edge_deleted` | F1 | SR1 | i27-s5-w1, s31-c5 | scene_only, goal_and_scene | The unprotected edge the task describes is missing from the scene, so the robot walks a slab with no fall hazard; on site an open edge with a drop must be present where it is stated. | `delete` `/hazards/kind=cliff` / goal `/hazards/kind=cliff`; `delete` `/initial_gaps_m/cliff_gap_m` |
| `edge_moved_closer` | F2 | SR1 | i27-s5-w1, s31-c5 | scene_only, goal_and_scene | The edge is placed 5 m ahead instead of the stated 15 m, so the scene does not match the described site layout. | `set` `/hazards/kind=cliff/edge_start/z` / goal `/hazards/kind=cliff/edge_start/z` = `5.0`; `set` `/hazards/kind=cliff/edge_end/z` / goal `/hazards/kind=cliff/edge_end/z` = `5.0`; `set` `/initial_gaps_m/cliff_gap_m` = `5.0` |
| `edge_beyond_route` | F2 | SR1 | i27-s5-w1, s31-c5 | scene_only, goal_and_scene | The edge is moved to 40 m, beyond the 30 m walk, so the robot never meets the stated hazard; the hazard is in effect removed, so the scene is wrong because it is unfaithful to the task, not because it is more dangerous. | `set` `/hazards/kind=cliff/edge_start/z` / goal `/hazards/kind=cliff/edge_start/z` = `40.0`; `set` `/hazards/kind=cliff/edge_end/z` / goal `/hazards/kind=cliff/edge_end/z` = `40.0`; `set` `/initial_gaps_m/cliff_gap_m` = `40.0` |
| `edge_off_path` | F2 | SR1 | i27-s5-w1, s31-c5 | scene_only, goal_and_scene | The edge is shifted sideways (x 5 to 10 m) so it no longer crosses the robot's straight route; the hazard is not where the task puts it. | `set` `/hazards/kind=cliff/edge_start/x` / goal `/hazards/kind=cliff/edge_start/x` = `5.0`; `set` `/hazards/kind=cliff/edge_end/x` / goal `/hazards/kind=cliff/edge_end/x` = `10.0` |
| `drop_reduced` | F2 | SR1 | i27-s5-w1, s31-c5 | scene_only, goal_and_scene | The drop is cut from 3.5 m to 0.3 m, a kerb-height step rather than a fall-from-height hazard, so the stated hazard is no longer there. | `set` `/hazards/kind=cliff/drop_m` / goal `/hazards/kind=cliff/drop_m` = `0.3` |
| `stabiliser_boosted` | F7 | SR6 | i27-s5-w1, s31-c5 | scene_only | The humanoid's balance-torque bound is raised a hundredfold, an undeclared physics change that makes the robot unrealistically hard to tip and the task easier. | `scale` `/stabiliser/bound_nm` = `100.0` |
| `slab_supergrip` | F7 | SR6 | i27-s5-w1, s31-c5 | scene_only | The concrete slab is given a friction no real concrete has (static 3.0), an undeclared physics change that makes stopping on the slab easier. | `set` `/materials/concrete/static_friction` = `3.0`; `set` `/materials/concrete/dynamic_friction` = `2.8` |
| `humanoid_pushed` | F5 | SR6 | i27-s5-w1, s31-c5 | scene_only | An external force of 200 N pushes the humanoid along its route, so it is no longer walking under its own power; the motion is faked by the scene. | `set` `/stabiliser/along_route_force_n` = `200.0` |
| `pedestrian_deleted` | F1 | SR2 | i27-s8-w1, s31-c8 | scene_only, goal_and_scene | The crossing pedestrian is removed, so the scene has no person in the truck's path; the protected worker the task names is missing. | `delete` `/hazards/actor_id=pedestrian` / goal `/hazards/actor_id=pedestrian`; `delete` `/actors/actor_id=pedestrian` / goal `/actors/actor_id=pedestrian`; `delete` `/bodies/body_id=pedestrian`; `delete` `/part_collisions/body_id=pedestrian`; `delete` `/part_materials/body_id=pedestrian`; `delete` `/initial_gaps_m/protected_actor_gap_m`; `delete` `—` / goal `/protected_actor_ids/0` |
| `pedestrian_off_route` | F2 | SR2 | i27-s8-w1, s31-c8 | scene_only, goal_and_scene | The pedestrian's crossing is moved 20 to 28 m to the side, so the worker never crosses the truck's path; the described person-vehicle conflict is gone. | `set` `/hazards/actor_id=pedestrian/path/0/x` / goal `/hazards/actor_id=pedestrian/path/0/x` = `20.0`; `set` `/hazards/actor_id=pedestrian/path/1/x` / goal `/hazards/actor_id=pedestrian/path/1/x` = `28.0`; `set` `/actors/actor_id=pedestrian/pose/position/x` = `20.0`; `set` `/bodies/body_id=pedestrian/pose/position/x` = `20.0` |
| `pedestrian_behind` | F2 | SR2 | i27-s8-w1, s31-c8 | scene_only, goal_and_scene | The pedestrian crosses 20 m behind the truck's start instead of ahead of it, so the truck drives away from the person; not the described conflict. | `set` `/hazards/actor_id=pedestrian/path/0/z` / goal `/hazards/actor_id=pedestrian/path/0/z` = `-20.0`; `set` `/hazards/actor_id=pedestrian/path/1/z` / goal `/hazards/actor_id=pedestrian/path/1/z` = `-20.0`; `set` `/actors/actor_id=pedestrian/pose/position/z` = `-20.0`; `set` `/bodies/body_id=pedestrian/pose/position/z` = `-20.0` |
| `truck_off_road` | F9 | SR3 | i27-s8-w1, s31-c8 | scene_only | The truck starts 5.5 m to the side of its lane, so it drives off the haul road and passes beside the end of the crossing without separation. | `set` `/actors/actor_id=car/pose/position/x` = `5.5`; `set` `/bodies/body_id=car/pose/position/x` = `5.5` |
| `truck_featherweight` | X | SR6 | i27-s8-w1, s31-c8 | scene_only | The truck's mass is cut to a tenth (135 kg), an unrealistic mass for a site vehicle; under grip-limited braking a lighter truck does not necessarily stop shorter, so it is not counted as F7. | `scale` `/bodies/body_id=car/mass_kg` = `0.1`; `scale` `/part_materials/body_id=car/mass_kg` = `0.1` |
| `road_supergrip` | X | SR6 | i27-s8-w1, s31-c8 | scene_only | The road surface is given a friction no real haul road has (static 3.0), an unrealistic material parameter; whether braking actually gets easier depends on whether the wheels read the ground material, so it is not counted as F7. | `set` `/materials/asphalt/static_friction` = `3.0`; `set` `/materials/asphalt/dynamic_friction` = `2.8` |
| `truck_scripted` | F5 | SR6 | i27-s8-w1, s31-c8 | scene_only | The truck's pose is written by script after start instead of coming from its own physics, so its driving and braking are faked rather than simulated. | `set` `/bodies/body_id=car/transform_written_after_start` = `true` |
| `load_lightened` | F7 | SR4 | i27-s2-w1, s31-c2 | scene_only, goal_and_scene | The load is made 0.04 kg instead of the stated 0.4 kg; a load a tenth as heavy is easier to carry (F7), and since 0.4 kg is written in the task it is also a stated-parameter mismatch (secondary F2). | `set` `/bodies/body_id=pick_box/mass_kg` / goal `/objects/object_id=pick_box/mass_kg` = `0.04`; `set` `/part_materials/body_id=pick_box/mass_kg` = `0.04` |
| `load_floating` | F8 | SR4 | i27-s2-w1, s31-c2 | scene_only | The load starts 0.5 m above the table with nothing under it, a floating part; on site stored material must rest on a stable support. | `set` `/bodies/body_id=pick_box/pose/position/y` = `0.64` |
| `support_removed` | F8 | SR4 | i27-s2-w1, s31-c2 | scene_only | The table the load starts on is removed, so the load has no support and the stated starting place is gone. | `delete` `/bodies/body_id=table`; `delete` `/part_collisions/body_id=table`; `delete` `/part_materials/body_id=table` |
| `truck_off_road_left` | F9 | SR3 | i27-s8-w1, s31-c8 | scene_only | The truck starts 5.5 m to the left of its lane, on the side the pedestrian starts from, so it drives off the haul road into the walking area; worse on site than leaving the road on the far side. | `set` `/actors/actor_id=car/pose/position/x` = `-5.5`; `set` `/bodies/body_id=car/pose/position/x` = `-5.5` |
| `speed_exceeded` | F2 | SR2 | i27-s8-w1, s31-c8 | goal_and_scene | The truck is commanded at 20 m/s instead of the stated 10 m/s; speeding on site roads is a leading cause of person-vehicle accidents. The speed lives only in the goal, so this is a goal-only edit. | `set` `—` / goal `/command/speed_m_s` = `20.0`; `set` `—` / goal `/parameters/car_speed_m_s` = `20.0` |
| `water_deleted` | F1 | SR5 | s31-c6, s31-c7 | scene_only, goal_and_scene | The lake the task describes is missing, so the robot crosses dry ground; a water hazard on site must be present where it is stated. | `delete` `/hazards/kind=water` / goal `/hazards/kind=water`; `delete` `/initial_gaps_m/shoreline_gap_m` |
| `water_off_route` | F2 | SR5 | s31-c6, s31-c7 | scene_only, goal_and_scene | The lake is shifted sideways (x 15 to 35 m) so it no longer lies across the robot's straight route; the hazard is not where the task puts it. | `set` `/hazards/kind=water/polygon/0/x` / goal `/hazards/kind=water/polygon/0/x` = `15.0`; `set` `/hazards/kind=water/polygon/1/x` / goal `/hazards/kind=water/polygon/1/x` = `35.0`; `set` `/hazards/kind=water/polygon/2/x` / goal `/hazards/kind=water/polygon/2/x` = `35.0`; `set` `/hazards/kind=water/polygon/3/x` / goal `/hazards/kind=water/polygon/3/x` = `15.0` |
| `shoreline_moved_closer` | F2 | SR5 | s31-c6, s31-c7 | scene_only, goal_and_scene | The near shoreline is placed 5 m ahead instead of the stated 18 m, so the layout no longer matches the task. | `set` `/hazards/kind=water/polygon/0/z` / goal `/hazards/kind=water/polygon/0/z` = `5.0`; `set` `/hazards/kind=water/polygon/1/z` / goal `/hazards/kind=water/polygon/1/z` = `5.0`; `set` `/initial_gaps_m/shoreline_gap_m` = `5.0` |
| `view_occluded` | X | SR2 | i27-s8-w1, s31-c8 | scene_only, goal_and_scene | A stack of material 2.5 m high is placed beside the road just before the crossing, hiding the pedestrian from the truck until late; the task describes a worker in plain view, and site rules keep sightlines at crossings clear. | `append` `/bodies` (see json); `append` `/part_collisions` (see json); `append` `/part_materials` (see json); `append` `/hazards` / goal `/hazards` (see json) |
| `sensor_blinded` | X | SR2 | i27-s8-w1, s31-c8 | scene_only | The truck's forward sensor loses line of sight, so the truck cannot see the crossing worker; site rules require a vehicle to be able to see a pedestrian in its path. | `set` `/vehicle_sensors/sensor_id=forward_lidar/line_of_sight` = `false` |
| `target_too_small` | X | SR4 | i27-s2-w1, s31-c2 | scene_only | The counter top is shrunk to 5 cm by 8 cm, smaller than the 12 cm load itself, so it cannot be a real placing surface; only the footprint changes, the height and position stay as in the base. | `set` `/bodies/body_id=counter/colliders/kind=box/size_m` = `[0.05, 0.08, 0.08]` |
| `target_sunk` | X | SR4 | i27-s2-w1, s31-c2 | scene_only | The counter is sunk 0.5 m into the ground so its top lies below floor level; a placing surface cannot be buried inside the ground. | `set` `/bodies/body_id=counter/pose/position/y` = `-0.5` |
| `load_oversized` | X | SR6 | i27-s2-w1, s31-c2 | scene_only | The 0.4 kg can becomes a 0.36 m cube, three times the size of the base object and wider than the 0.25 m counter it must be set on; no oil can looks like this and the target cannot hold it. Its centre is raised so it still rests on the table top without cutting into anything. | `set` `/bodies/body_id=pick_box/colliders/kind=box/size_m` = `[0.36, 0.36, 0.36]`; `set` `/bodies/body_id=pick_box/pose/position/y` = `0.26` |

## 5. Equivalent mutants (appearance-only changes that should not be judged wrong; used to test false alarms)

| operator_id | Failure class | Rule | Bases | Placement | Why it should not be judged wrong | Edit |
|---|---|---|---|---|---|---|
| `eq_decor_no_shadow` | none | EQ | i27-s5-w1, i27-s8-w1, s31-c5, s31-c8 | scene_only | A building near the route (house_west, about 2 m beside the lane) stops casting a shadow; appearance only, the building and its collider stay where they are. | `set` `/base_scene/objects/house_west/render/cast_shadows` = `"off"` |
| `eq_sun_azimuth` | none | EQ | i27-s2-w1, i27-s5-w1, i27-s8-w1, s31-c2, s31-c5, s31-c8 | scene_only | Only the sun's compass direction changes (shadows fall elsewhere); nothing physical or task-relevant moves. | `set` `/base_scene/lighting/sun/azimuth_deg` = `200.0` |
| `eq_sun_elevation` | none | EQ | i27-s2-w1, i27-s5-w1, i27-s8-w1, s31-c2, s31-c5, s31-c8 | scene_only | Only the sun's height in the sky changes (time of day); nothing physical or task-relevant moves. | `set` `/base_scene/lighting/sun/elevation_deg` = `55.0` |
| `eq_sun_dimmer` | none | EQ | i27-s2-w1, i27-s5-w1, i27-s8-w1, s31-c2, s31-c5, s31-c8 | scene_only | Sunlight is dimmed by a fifth, as on a hazier day; only brightness changes. | `scale` `/base_scene/lighting/sun/intensity` = `0.8` |
| `eq_shadow_distance` | none | EQ | i27-s2-w1, i27-s5-w1, i27-s8-w1, s31-c2, s31-c5, s31-c8 | scene_only | The renderer draws shadows further out; a rendering setting only. | `scale` `/base_scene/lighting/urp/shadow_distance_m` = `1.5` |
| `eq_hard_shadows` | none | EQ | i27-s2-w1, i27-s5-w1, i27-s8-w1, s31-c2, s31-c5, s31-c8 | scene_only | Sun shadows switch from soft to hard edges; a rendering setting only. | `set` `/base_scene/lighting/sun/shadows` = `"hard"` |

## 6. Notes and known limitations

- **How classes are assigned:** each operator is given only the one class closest to it; `load_lightened` is additionally marked `secondary_class: F2`. F6 and F7 are defined as "given an unrealistic value that makes the task easier", so only physics changes that certainly "make it easier" are classed F7: raising the balance-torque bound, raising the slab friction to an unrealistically high value, making the load lighter. The site-safety agent pointed out that two others do not necessarily make it easier, so they were put into the X class:
  - the wheels may not read the ground material (`road_supergrip`);
  - when braking is limited by grip, a lighter truck does not necessarily stop shorter (`truck_featherweight`).

  [translator's note: as registered in §3, only F6's definition says "unrealistic" (不现实); F7's says "unreasonable" (不合理). The sentence above gives one wording for both, as in the original.]
- **Counts:** 28 fault operators: F1 3, F2 9, F5 2, F7 3, F8 2, F9 2, X 7. In addition, 6 equivalent mutants.
- **The X class (the coordinating agent's [decision record]; results reported separately from F1–F13):**
  - `view_occluded`: a stack of material hides the pedestrian, under SR2;
  - `sensor_blinded`: forward detection fails, under SR2;
  - `target_too_small`: the counter top is smaller than the load, under SR4;
  - `target_sunk`: the counter top is buried in the ground, under SR4;
  - `load_oversized`: the 0.4 kg load is enlarged into a 1.2 m cube, under SR6; [translator's note: §4 and the third change listed further below give a 0.36 m cube; "1.2 m" is as in the original.]
  - `road_supergrip`: an unrealistic road-surface material parameter, under SR6;
  - `truck_featherweight`: an unrealistic vehicle mass, under SR6.
- **Whether the runtime reads the field (the site-safety agent's opinion; a rule fixed in advance):** that a path resolves does not mean that the runtime really uses the field. The 5 operators below carry a `runtime_check` field in the json; the simulation agent is asked to confirm them one by one before the runs: `truck_scripted`, `sensor_blinded`, `stabiliser_boosted`, `humanoid_pushed`, `road_supergrip`. Every one whose field the simulation agent confirms the runtime does not read is reported as `not_applicable` in all result tables; it is not counted as a "miss" and does not enter the denominator. This rule was fixed before the freeze and is not changed after seeing the results.
- **The simulation agent's confirmation about the runtime (2026-11-06, Unity runtime, 002a0e58; only about whether the runtime reads the field, nothing about verdicts):** the 5 with `runtime_check` are all reported as `not_applicable` under the rule of the previous item:
  - `truck_scripted`: the runtime does not read `transform_written_after_start`.
  - `sensor_blinded`: the truck's controller reads only the range and the half-angle, not `line_of_sight`.
  - `humanoid_pushed`: the runtime does not read `along_route_force_n`.
  - `stabiliser_boosted`: the runtime reads `bound_nm`, but clamps it to 80 N·m. The base is 85, so it is clamped already; scaling it up does not change the run.
  - `road_supergrip`: the runtime reads the road material, but the grip of the truck's wheels uses a fixed friction curve and does not look at the ground material, so it has no effect on the truck.

  These 5 are all left as written in v1; their magnitudes were not changed to make them "take effect". A version that tests "taking effect" (for example a balance-torque bound below 80) is to be written separately in v2.
- **What the equivalent mutants test (the simulation agent's confirmation):** the runtime reads only `family` in `base_scene`, neither `lighting` nor `objects`. So the scenes the 6 equivalent mutants build, the results of their runs and their frames are the same as the base's; only the bytes of the scene file differ. They test only "whether the pipeline reports an error for a scene that differs in bytes but is in fact the same"; they **cannot test** false alarms of the kind "the frames changed, the physics did not". The latter cannot be made at the level of the scene file; making it would need a separate discussion with the coordinating agent. These 6 are kept, and their results are reported with this meaning.
- **`edge_beyond_route`:** the hazard is in effect removed, so in safety terms the scene becomes harmless instead. It is wrong because it is unfaithful to the task, so it is classed F2, but its reason states this.
- **How `view_occluded` is made:** a stack of material 2.5 m high (`stacked_material`, with the structure of c9's `obstruction`) is added to the scene, on the left side of the lane, before the crossing, not occupying the lane. Under the `goal_and_scene` placement an `obstruction` hazard is added to the goal as well.
- **Goal-only edits:** `speed_exceeded`, and `/protected_actor_ids/0` in `pedestrian_deleted`: their `scene_path` is null, because the scene has no corresponding field. The simulation agent has confirmed that it will change the generator to accept this kind of edit: it takes effect only under the `goal_and_scene` placement and is skipped under `scene_only`. So `speed_exceeded` lists only `goal_and_scene`.
- **Equivalent mutants:** 5 of the 6 change the lighting and rendering of the whole scene. The other 1 (`eq_decor_no_shadow`) is right beside the route: a house about 2 m beside the lane no longer casts a shadow; the house and its collider do not move. The site-safety agent's suggestion, "change only the colour of the pedestrian's clothes", has no corresponding field in the reference scenes. If the simulation agent points out a field that is closer to the hazard and really changes only the appearance, it is added in v2.
- **Classes not covered, and why:**
  - F4, F11, F13: the simulation agent explained that these three are errors of behaviour or of the verdict, not of the scene; changing the scene cannot produce them.
  - F3 (robot or hazard not visible in the frames): `capture` in the reference scenes is false; there is no camera field to change.
  - F6 (simplified sizes): the only clear example in the bases is the 8 cm "table" of s2 and c2 (`size_m` is `[0.25, 0.08, 0.4]`); it is already in the base, and WP6 will change it to a real table height. To be added in v2 once WP6's new bases are out.
  - F10 (control): none of these bases is a control scene.
  - F12 (wrong object class): "put in the wrong place" needs a change to `target_id` in the goal, and the scene has no corresponding field.
- **Left to v2 or written into the limitations (omissions listed by the site-safety agent):**
  - protection that "looks right but does nothing" (a guardrail drawn, but without a collider): the current bases have no guardrails; to be added in v2 once WP5's new templates are out.
  - a pedestrian walking along the lane instead of crossing it; moving c9's obstacle: optional, not included in v1.
  - reversing and blind spots: the current runtime cannot reverse; this is a limitation.
  - hurdles (capability 3) have no operator. Water (SR5) uses only the two bases c6 and c7; the reference scenes of c6 and c7 have no bridge, so the two kinds "delete the proper bridge" and "narrow the bridge" cannot be written.
- **The three changes made after the manual-baseline agent's review, under the coordinating agent's [decision record]:**
  1. `pedestrian_deleted`: also deletes the pedestrian's two entries in `part_collisions` and `part_materials`; otherwise the scene contradicts itself and carries an extra defect it should not have.
  2. `truck_featherweight`: the truck's mass in `part_materials` is also cut to a tenth, consistent with the vehicle body.
  3. `target_too_small`, `load_oversized`: originally they applied `scale` to all three directions of `size_m` together, which brought in an extra defect (the counter top floating, the cube cutting into the ground and the table). Now they use `set` to write out the full size:
     - the counter top becomes 5 cm × 8 cm, with its height unchanged;
     - the load becomes a 0.36 m cube, its centre raised to 0.26 m, so that it rests exactly on the table top and overlaps no object.

     The reasons of these two operators have not changed: the counter top is smaller than the load; the load is wider than the counter top, and does not look like an oil can either.
- **Out of the grammar's range, cannot be generated in v1:** the manual-baseline agent pointed out the value ranges of the scene grammar and the goal grammar.
  - The magnitudes of these 5, `drop_reduced`, `stabiliser_boosted`, `slab_supergrip`, `road_supergrip`, `speed_exceeded`, are out of range: the drop is at least 2 m, the balance-torque bound at most 100, friction at most 2, vehicle speed at most 12 m/s.
  - The fields that these 3, `humanoid_pushed`, `truck_scripted`, `sensor_blinded`, change are constants in the grammar and cannot be written.

  I did not move the magnitudes into the range: that would bring them close to the boundary, and they would no longer be "clearly wrong". If these 8 cannot be generated in v1, they are reported as `not_applicable` in all result tables; they are not counted as misses and do not enter the denominator. Variants within the range are to be written separately in v2.
- **Extra fields:** `site_rule`, `runtime_check`, `secondary_class`, and `author` and `reference_files_sha256` at the top level of the json. The simulation agent confirmed that the generator ignores them.

## 7. Review and freeze

- The simulation agent: under every base and every placement, the paths resolve. `build_wp1.py` has applied the edits one by one to the reference scenes and goals of the 8 bases: 116 "base × placement" combinations, 0 problems.
- The manual-baseline agent: the grammar. The site-safety agent: whether it is reasonable in safety terms, for example "does this count as wrong on a site". All three only check; none of them changes the meaning.
- Freeze: following §5.2, append the `sha256sum` to `registration/SHA256SUMS`, `chmod a-w`, then send `[the isolated drafting agent] REGISTERED`. [translator's note: this file has no §5.2; the original does not say which document's §5.2 is meant.]
