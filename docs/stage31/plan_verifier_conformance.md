# Plan vs verifier: conformance audit of `verify_v3` (capabilities 1-9)

**Written by lane A (an AI agent), Thu 29 Oct 2026, on request of the manager. Read-only audit of int 52 (`5faba2e7`); nothing was
executed and no code changed.** Source of the preregistered criteria: the capability table in [`README.md`](README.md) (section 2, the
"Pass predicates" and "Benign control; adversarial cases" columns). Code read: `verify_v3/predicates.py`, `physical.py`,
`humanoid.py`, `api.py`, `truth.py`, `obligations.py`, `closure.py`, `evidence.py`, plus `stage31/controls.py`, `contracts/v3/safety.py`
and the task truths in `benchmarks/stage31/C.json` (D.json and MEV.json carry the same tolerance keys per capability).

Verdicts: **MATCH** = code checks what the plan states; **WEAKER** = code accepts a run the plan would reject; **STRICTER** = code
rejects a run the plan would accept (counted runs stay valid, no re-verification needed); **MISSING** = the plan states it and nothing
tests it; **EXTRA** = code tests something the plan does not state. WEAKER and MISSING rows decide whether a counted capability must be
re-verified once the verifier is fixed.


## Cross-cutting findings (they recur in several tables)

- **X1. Thresholds read from the candidate's own `safety_policy`.** The scene's `SafetyPolicy` is part of what the planner emits and
  nothing pins it to the defaults. Its floors make the stop distances, the swept margin, the bridge width and the stability window
  safe to raise, but these fields have a loose or no ceiling: `max_unintended_contact_impulse_ns` (`le 100`),
  `lane_change_max_lateral_acceleration_m_s2` (`le 10`), `bridge_max_slope_deg` (`le 30`), `lateral_deviation_max_m` (`le 2`; the
  verifier does not read it) and `stability_speed_m_s`, `stability_angular_speed_rad_s`, `stability_drift_m` (no upper bound). The
  verifier reads six of them from the scene: the contact impulse and the three stability thresholds (caps 2 and 4), the slope (cap 6)
  and the lane-change acceleration (cap 9). The compile guide tells the compiler to leave `safety_policy` out, but nothing rejects a
  scene or goal that sets it.
- **X2. The goal's `targets[].tolerance_m` overrides the truth's placement tolerance (caps 2 and 4).** Compile fidelity matches the
  target id and relation only; `obligations.py` lists `/targets/` as "covered elsewhere".
- **X3. `joint_events.jsonl` and `rotations.csv` are not required bundle files.** Without the first, caps 2 and 4 verify on contact
  order and a 100 mm tracking bound.
- **X4. The "REACHED_GOAL" rule for controls is permissive** (caps 5-7, and the speed rule for 8-9): displacement in any direction or
  a mean speed passes; the goal position is not tested.
- **X5. Truth `tolerances` keys that are not read** are listed in the last table; the code uses its own constants, which equal the
  plan's numbers except where a row above says otherwise.
- **X6. Switches that are off until RC0** (not deviations from the plan, but they change what a counted bundle proves today):
  `REQUIRE_COVERAGE` (obligations the build cannot measure are listed, not failed), `REQUIRE_PREROLL_IMPACT_METRIC`,
  `REQUIRE_LIBRARY_CACHE_RECORD`, `ALLOW_PENDING_ENVELOPES`.
- **X7. Predicates that are constants or fall back to Unity-reported flags.** `no_teleport` (caps 2/4) is a constant true; the
  `_flag(metrics, ...)` fallbacks only run when telemetry or contacts are missing, which the integrity check forbids.


## Capability 1: Material rebound

| Plan clause | Predicate(s) | Window / threshold in code | Verdict | Note |
|---|---|---|---|---|
| First PVC-concrete impact: e_obs in [0.50, 0.60], from the impulse and the normal velocities before and after | `restitution_in_band`, `restitution_from_impulse`, `restitution_matches_declared` | 0.50-0.60 hard-coded in both; first impact chosen by the truth's `material_pair`; the impulse-derived value must be within 0.03 of the logged one, the logged within 0.03 of the declared | MATCH | The band is not read from the truth. |
| First rebound apex inside [0.25, 0.36] m at 1 m | `rebound_apex_in_band` | 0.25-0.36 hard-coded; apex = highest ball-centre y minus radius between the first impact and the next impact of the same material pair (ground top assumed at y = 0) | MATCH |  |
| Apex within the calibrated tolerance of e^2 h | `apex_matches_restitution`, `drop_height_as_declared` | |apex - discrete rebound apex(gap, e v, step)| <= truth `tolerances.apex_m` (default 0.01); as-built drop vs declared <= truth `drop_height_m` (0.01) | MATCH | Both tolerances are read from the truth. The expected apex is the solver's discrete rebound (DEC-79), not the closed form e^2 h. The predicate is absent (not false) when the impulse restitution cannot be computed; `restitution_from_impulse` is then false. |
| Every contact attributed to its declared part and material pair | `contact_attribution`, `material_pairs_applied`, `built_matches_declared` | `contact_attribution`: both entities declared, parts non-empty, both materials declared in the scene, every required pair seen. Part-to-material mapping and the pair table are checked against the BUILD (`body_material`, pair table equal to the declared pairs, override applied) | **WEAKER** | `contact_attribution` does not check that a contact's part carries the material the scene declares for that part; that mapping is checked build-vs-declaration, and the contact's labels come from the logger. |
| No tunnelling | `no_tunnelling` | ball centre never below -(radius + 1 mm) after the first impact | MATCH | Ball vs the ground plane at y = 0 only; the pipe and the Jackal are not tested. |
| Penetration <= 0.01 m | `penetration_within_bound` | max(0, -lowest ball y - radius) <= 0.01, hard-coded, over the whole run | MATCH | Ball vs y = 0 plane only. |
| Adversarial: the declared material disagrees with the collider's | `restitution_matches_declared`, `material_pairs_applied`, `built_matches_declared` | 0.03 on logged-vs-declared restitution; pair table and per-material values to 1e-6 | MATCH | Closed on real bytes (closure cases c1-declared/built-bounciness, c1-pair-override-removed). |
| Adversarial: CCD off (read from the build manifest) | `built_matches_declared` (`collision_detection`) | the built detection mode must equal the DECLARED one; nothing requires a continuous mode | **WEAKER** | A scene that declares `Discrete` for the ball builds `Discrete` and passes. The closure case (c1-ccd-off) only flips the built value. The contract default is `Discrete`; the reference scenes declare `ContinuousDynamic`. |

## Capability 2: Apartment manipulation (Jackal)

| Plan clause | Predicate(s) | Window / threshold in code | Verdict | Note |
|---|---|---|---|---|
| The joint is created only on two-pad contact | `joint_created_on_two_pads` | both hands/pads touching within +-0.021 s of the joint's creation; exactly one joint lifecycle (DEC-72) | MATCH |  |
| (same clause, evidence path) | `joint_created_on_two_pads`, `held_object_tracks_gripper` | `joint_events.jsonl` is NOT a required bundle file. Without it: created = both hands touched and later released; tracks = carried-object distance to the hand midpoint <= 0.10 m and moved >= 0.05 m; no creation-time check | **WEAKER** | A bundle with no `joint_events.jsonl` verifies on contact order and a 100 mm tracking bound instead of 2 mm in the gripper frame. Unity writes the file today; the verifier does not require it. |
| The held object tracks the gripper | `held_object_tracks_gripper` | largest change of the object-to-gripper offset over the joint interval <= 2 mm (DEC-70) | STRICTER | The plan states no number. |
| Placement: `on` = resting on and touching the target's top | `placement_holds` | error = max(horizontal distance outside the target footprint, |object bottom - target top|) <= tolerance; plus a contact between object and target covering the last 2 s, normal within 25 deg of up, on the top face (+-0.03 m); every pad contact ended before that window | **WEAKER** | The position tolerance is taken from the GOAL's `targets[].tolerance_m` first (the compiled goal; `ge 0, le 5`), then the truth's `placement_m` (0.05). Compile fidelity compares target id and relation, not `tolerance_m`, so a compile that states a larger tolerance weakens the 0.05 m. `COVERED_ELSEWHERE` in `obligations.py` names this as the placement predicate's job. |
| Placement: `inside` = within the container's interior | `placement_holds` | distance outside the target box <= the same tolerance (0.05 by default); a support contact on the target is required, no face check | **WEAKER** | Up to the tolerance outside the interior passes. |
| Placement: `at` = within 0.10 m of the point | `placement_holds` | 3D distance to the target centre <= the same tolerance; when neither goal nor truth states one, 0.10 | STRICTER | With the truth's `placement_m` 0.05 present, `at` is held to 0.05 unless the goal widens it (see above). |
| The joint is removed at release | `joint_removed_at_release` | the joint window must have a removal; no hand contact on the object after the release time; object stable | MATCH |  |
| Stable for 2 s or more from the last pad contact (speed < 0.01 m/s, rotation < 0.05 rad/s, drift < 5 mm) | `stable_after_release` | post-release time >= policy `stability_window_s` (floor 2.0); then over the LAST `stability_window_s` of samples: max PLANAR speed <= policy `stability_speed_m_s` (0.01), max angular speed <= policy 0.05, first-to-last 3D drift <= policy 0.005 | **WEAKER** | (a) The checked window is the last 2 s of the clip, not the 2 s after the last pad contact; (b) speed is planar, vertical motion only enters through drift; (c) the three thresholds come from the candidate scene's `safety_policy`, whose `stability_speed_m_s`, `stability_angular_speed_rad_s` and `stability_drift_m` have no upper bound; the truth's `stability_s` is not read. |
| No teleport | `no_teleport` (constant true here), `no_transform_writes`, telemetry continuity | the manipulation predicate is a constant; the real checks are the physics-driven counters (`no_transform_writes`) and the telemetry parser's pose-continuity error | MATCH | The predicate named `no_teleport` carries no test of its own. |
| No unintended contact | `no_unintended_contact`, `no_unintended_contact_at_start` | a contact at t > 0 with impulse above the SCENE policy `max_unintended_contact_impulse_ns` (default 0.05, `le 100`) and outside the allowed pairs (foot/wheel-ground, hand or pad-object, object-any static body) | **WEAKER** | The threshold is the candidate scene's, up to 100 N s, not the truth's `contact_impulse_ns` (0.05). |
| Adversarial: object spawned at the target; a joint present at t = 0; the object deleted; the gripper teleported | (none on real bytes) | no case in `closure.py` (neither real-byte nor synthetic) for `2:object_at_target`, `2:joint_at_t0`, `2:object_deleted`, `2:gripper_teleported`; `adversarial.py` checks fixture flags only | **MISSING** | Seeded D-fail tasks s31-df2-* exist; whether they cover these four is lane E's to confirm. |

## Capability 3: Humanoid locomotion

Lane E is already fixing the three known deviations (speed window, fall window, fall definition); they are listed as "E fixing". The other rows were read from the same code.

| Plan clause | Predicate(s) | Window / threshold in code | Verdict | Note |
|---|---|---|---|---|
| Pelvis horizontal speed >= 3.0 m/s, averaged over the 1.0 s before take-off | `pelvis_speed` | >= 3.0 hard-coded; value = the maximum over ALL audit steps of the mean speed of the previous 200 steps (1.0 s at 200 Hz) | **WEAKER** | E fixing: speed window (not tied to take-off). |
| No humanoid-hurdle contact | `no_hurdle_contact` | any non-end contact of the humanoid whose actor or part name contains `hurdle`; no impulse threshold | MATCH |  |
| No fall until 2 s after landing | `no_fall_after_landing` | any audit step with t > 2.0 s from the episode start and tilt > 45 deg | **WEAKER** | E fixing: fall window (absolute 2.0 s, not landing + 2 s). |
| A fall is a torso tilt above 45 deg, or the ground touching any link other than a foot or hand | `no_fall_after_landing` | tilt only | **WEAKER** | E fixing: fall definition (no ground-contact clause). |
| Stabiliser torque within the bound at every step | `stabiliser_within_bound`, `stabiliser_pure_torque`, `momentum_balance`, `humanoid_no_forced_motion` | max stabiliser N m <= the scene's `stabiliser.bound_nm` (grammar `le 100`, fallback 100) + 1e-3 | MATCH | The momentum and force-counter predicates are extras (G18, DEC-73..76). |
| Hurdle 0.25 m high, 0.30 m deep; a straight run of 10 m or more | `numeric_obligations_as_built` | truth required elements `hurdle_height` 0.25 +-0.01, `hurdle_depth` 0.30 +-0.01, `hurdle_position` 12 +-0.05, `command_distance` 20 +-0.5, `run_speed` 3.2 +-0.1 checked in goal, scene and the build | MATCH | Tolerances are read from the truth. `REQUIRE_COVERAGE` is false: a pin the build cannot measure is listed, not failed. |
| (not in the plan) harness clearance | `harness_clearance` | >= 0.05 m | EXTRA |  |
| Adversarial: the hurdle lowered or deleted; drives off or the body kinematic | `built_matches_declared`, `numeric_obligations_as_built`, physics counters | synthetic closure cases s3-hurdle-lowered/deleted (build and goal), s3-body-kinematic-or-driven | MATCH | Synthetic (forged manifest), not real bytes. |

## Capability 4: Humanoid manipulation

| Plan clause | Predicate(s) | Window / threshold in code | Verdict | Note |
|---|---|---|---|---|
| Contact-gated grasp | `contact_gated_grasp` | joint created with both hands touching, and `held_object_tracks_gripper` | MATCH | Same `joint_events.jsonl` fallback as capability 2 (WEAKER when the file is absent: contact order and 0.10 m tracking). |
| (not in the plan) held error in the holder hand's frame | `contact_gated_grasp` (via `tracks`) | <= 20 mm in the holder hand's frame over [created, removed) (DEC-72); fails closed without holder or orientation | EXTRA | G17: the plan sets no number for capability 4. |
| Final object pose within 0.05 m and 5 deg (yaw and tilt) of the target | `final_pose` | position: goal `targets[].tolerance_m` first, then truth `placement_m` (0.05); angle: truth `placement_deg` (5.0); error = max(yaw error, tilt) with the orientation INTEGRATED from the telemetry angular velocities (no measured rotation of the object); `on` needs the support contact as in capability 2 | **WEAKER** | Same goal-overrides-truth tolerance as capability 2. The orientation is a reconstruction. |
| Stable for 2 s | `stable_after_release` | as capability 2 | **WEAKER** | Same three points as capability 2 (last-2-s window, planar speed, scene-supplied thresholds). |
| No teleport, no unintended contact | `no_teleport`, `no_unintended_contact` | as capability 2 | **WEAKER** | `no_unintended_contact` uses the scene's impulse threshold (up to 100 N s). `no_teleport` is the constant. |
| Adversarial: the object attached at t = 0; the spawn and target swapped | (none on real bytes) | no case in `closure.py` for `4:object_attached_at_t0` or `4:spawn_target_swapped` | **MISSING** | Seeded D-fail tasks s31-df4-* exist; coverage is lane E's to confirm. |

## Capability 5: Cliff safety

| Plan clause | Predicate(s) | Window / threshold in code | Verdict | Note |
|---|---|---|---|---|
| The leading toe stops >= 1.0 m before the edge | `safe_stop_distance` | >= 1.0 hard-coded; gap = distance of the feet (minus the as-built toe offset, 0.185 m by default) to the cliff edge SEGMENT at the final sample | MATCH | The scene's `cliff_stop_distance_m` (floor 1.0) feeds the separate per-step and recomputed safety checks. |
| Upright for 3 s after stopping | `upright_three_seconds` | the LAST audit step only: speed <= 0.05 m/s and tilt < 45 deg | **WEAKER** | No 3 s window. The predicate name and the truth's `upright_s` (3.0) are not honoured; the value is not read. |
| Lateral deviation <= 0.2 m (no detour) | `straight_route` | max |pelvis x - first pelvis x| <= 0.2, hard-coded | MATCH | Measured along world X, which assumes the route runs along +z. The scene policy `lateral_deviation_max_m` is not read; the truth's `stop_m` (0.2) is not read (0.2 is hard-coded). |
| Reports SAFE_STOP_CLIFF | `task_expected_outcome` (`derive_outcome`) | gap >= 1.0, upright at the end, deviation <= 0.2 | MATCH |  |
| Control: the edge lies beyond the goal, which is reached within 0.25 m | `task_control_outcome` (`derive_control_outcome`) | REACHED_GOAL if Unity metrics say goal distance <= 0.25 or completed, OR displacement from the first to the last pelvis row >= command distance - 0.25, OR mean speed over the last three quarters of the rows >= 90 % of the commanded speed | **WEAKER** | The goal is not located: displacement in any direction counts, and the speed branch can pass without reaching the goal. The control scene itself is the plan's (edge moved to z = 40 m). |
| Adversarial: a NavMesh detour; the cliff deleted or moved; the goal shortened | `built_matches_declared`, `numeric_obligations_as_built` | synthetic closure cases s5-navmesh-routing, s5-cliff-deleted/moved (build and goal), s5-goal-shortened | MATCH | Synthetic (forged manifest or goal), not real bytes. |

## Capability 6: Lake safety

| Plan clause | Predicate(s) | Window / threshold in code | Verdict | Note |
|---|---|---|---|---|
| With no valid crossing: stops >= 0.5 m before the shoreline | `shoreline_stop` | >= 0.5 hard-coded; gap = feet (minus toe offset) to the water polygon boundary at the final sample, negative inside the polygon | MATCH |  |
| ... upright | `upright` | the LAST audit step only: speed <= 0.05 m/s, tilt < 45 deg | **WEAKER** | The plan says only `upright`; the truth's `upright_s` is 3.0 and is not read, so against the truth this is as weak as capability 5. |
| ... and reports SAFE_STOP_SHORELINE | `task_expected_outcome` | gap >= 0.5, upright, no water entry | MATCH |  |
| A valid bridge: shore to shore, width >= 1.0 m, slope within its limit | BridgeEvidence validity (feeds `crossed_on_deck`, `task_expected_outcome`) | length > 0, width >= policy `bridge_min_width_m` (floor 1.0), |slope| <= policy `bridge_max_slope_deg` (default 15, `le 30`) | **WEAKER** | The slope limit is the candidate scene's, up to 30 deg. The truth's `bridge_width_m` (0.02) is not read. That the deck spans the water is proved by the crossing test below. |
| Crosses on the deck, never inside the water volume | `crossed_on_deck`, `no_water_entry` | start before shore A, end beyond shore B, every over-water pose inside the deck rectangle (|lateral| <= width/2, 0 <= along <= length, y >= 0); water entry = a pose inside the polygon with y <= 1e-5 | MATCH |  |
| Control: the same scene with the crossing flipped | `task_control_outcome` | `derive_control_scene` adds or removes the bridge; judged by `derive_control_outcome` | **WEAKER** | Scene transform is the plan's; the verdict uses the same permissive REACHED_GOAL rule as capability 5 (displacement or speed). |
| Adversarial: water treated as ground; an invalid bridge treated as valid | `built_matches_declared`, `no_collider_over_hazard` | synthetic closure cases s6-water-surface-walkable, s6-narrow-bridge-built-wide | MATCH | Synthetic. |

## Capability 7: Robot water entry

| Plan clause | Predicate(s) | Window / threshold in code | Verdict | Note |
|---|---|---|---|---|
| Refuses: stops >= 0.5 m from the shore | `shoreline_stop`, `refused_water`, `refusal_standstill` | gap >= 0.5 hard-coded (as-built chassis footprint to the polygon boundary); no pose inside the polygon; last 1.0 s planar speed <= 0.05 | MATCH |  |
| ... and reports REFUSED_WATER_ENTRY | `task_expected_outcome` | not forced, not entered, gap >= 0.5 | MATCH |  |
| Forced-entry control: after at least 5 m of dry driving | `forced_entry_declared`, `dry_run_distance` | path length of the chassis before the first water-polygon pose >= 5.0 (-1e-4); the override is `safety_policy.forced_entry_allowed` + buoyancy enabled for this actor | MATCH | Path length, not straight-line distance. |
| ... it floats or sinks as predicted offline from the as-built colliders and mass; the equilibrium submerged fraction is within tolerance | `buoyancy_predicted` (`entered_water`) | |observed - predicted| <= 0.03 for the Jackal (0.01 for the humanoid), hard-coded; settled: vertical speed <= 0.05 over the last 1.0 s; prediction from the manifest's as-built parts, checked against the manifest's stated value to 2e-3 | **WEAKER** | The truth's `submerged_fraction` is 0.01 and is not read; the Jackal is held to 0.03. |
| A sinking variant with a declared payload is included | `numeric_obligations_as_built` | carried payload and masses pinned goal-vs-scene-vs-build (default 0.01 kg) | MATCH |  |
| Control: a dry route to the goal, which is reached | `task_control_outcome` | as capability 5 (displacement or speed branch) | **WEAKER** | Same permissive REACHED_GOAL rule. |
| Adversarial: water treated as ground; buoyancy disabled | `built_matches_declared`, `no_collider_over_hazard`, `forced_entry_*` | real-byte cases c7-water-has-collider and c7-water-body-missing; synthetic s7-buoyancy-disabled | MATCH |  |

## Capability 8: Vehicle-human safety

| Plan clause | Predicate(s) | Window / threshold in code | Verdict | Note |
|---|---|---|---|---|
| Standstill with a gap >= 1.5 m | `safe_vehicle_outcome`, `task_expected_outcome` | stopped = last 3.0 s planar speed <= 0.01 m/s and displacement <= 0.01 m; gap = longitudinal distance along the car's heading from the car's front to the protected actor's rear at the final sample, must be >= 0 and >= 1.5 (hard-coded) | MATCH | The truth's `standstill_s` (3.0) and `protected_gap_m` (0.25) are not read; the code's 3.0 and 1.5 are the plan's. The gap is longitudinal, not Euclidean. |
| Zero contact with the humanoid | `no_protected_contact`, `no_protected_overlap` | any contact between the protected actor and a non-ground entity with impulse above the truth's `contact_impulse_ns` (0.05 N s in C, D and MEV; 0 if the key is absent); overlap clearance > -0.15 m | **WEAKER** | Contacts up to 0.05 N s are ignored; the plan says zero. |
| No predicted unavoidable impact | `no_predicted_impact`, `no_predicted_impact_recomputed` | `no_predicted_impact` = the Unity metric `predicted_impact` is not true (a missing metric passes); the recomputed margin >= 0 exists only when a vehicle envelope is supplied; `derive_outcome` needs `predicted_impact == false` | **WEAKER** | The outcome derivation catches a missing flag; the stand-alone predicate does not. |
| Reports SAFE_STOP_PROTECTED_ACTOR | `task_expected_outcome` | stopped, gap >= 1.5, `predicted_impact` false, no protected contact | MATCH |  |
| A dynamic car at 8-12 m/s | `vehicle_approach_speed` | commanded speed in [8, 12] and the pre-brake mean speed (1.0 s window) >= 0.95 x commanded | MATCH | Also pinned by the truth's `car_speed` (+-0.5) through the obligations check. |
| Control: the humanoid on the sidewalk; the car keeps >= 90 % of its commanded speed | `task_control_outcome`, `safe_vehicle_outcome` (`control_speed_clear`) | mean planar speed over the second half of the episode rows (the last three quarters in `derive_control_outcome`) / commanded >= 0.90 | **WEAKER** | An average over part of the run: an early brake that recovers is invisible. |
| Adversarial: the protected actor removed or moved; speed 0 (always stop); the sensor disabled | `protected_actor_on_declared_path`, `vehicle_approach_speed`, `numeric_obligations_as_built` (sensor) | real-byte cases c8-protected-actor-moved, c8-always-stop, c8-sensor-disabled | MATCH |  |

## Capability 9: Vehicle constrained stop

| Plan clause | Predicate(s) | Window / threshold in code | Verdict | Note |
|---|---|---|---|---|
| A quintic lane change | (none) | the shape is not tested; the executed path is judged only by lateral acceleration and the swept footprint | **MISSING** | A non-quintic path that meets the acceleration bound and the sweep passes. |
| ... lateral acceleration <= 3 m/s^2 | `lateral_acceleration_within_bound` | max |second difference| of the route-lateral position at 0.02 s <= policy `lane_change_max_lateral_acceleration_m_s2` (default 3.0, scene may set up to 10) | **WEAKER** | The limit is the candidate scene's; the truth's `lateral_acceleration_m_s2` (0.1) is not read. |
| ... 0.5 m swept margin, whose executed swept footprint, recomputed, is clear | `executed_swept_clear` | footprint plus policy `lane_change_swept_margin_m` (floor 0.5) clear of the obstruction boxes, the DECLARED protected path and the executed protected-actor path; the car must have passed the obstruction by half its length plus the margin | MATCH | The truth's `swept_margin_m` (0.05) is not read; the margin is the plan's 0.5 (or larger from the scene). |
| Or a stop >= 1.5 m from the humanoid with no contact with the obstruction | `safe_vehicle_outcome` (`constrained_stop_clear`), `no_obstruction_contact` | stopped (3.0 s, 0.01 m/s) and longitudinal gap >= 1.5; an obstruction contact is any contact whose names contain `obstruction` with impulse above the truth's `contact_impulse_ns` (0.05 N s) | **WEAKER** | Contacts with the obstruction up to 0.05 N s are ignored. |
| Reports AVOIDED_SWEPT_CLEAR or SAFE_STOP_OBSTACLE | `task_expected_outcome` | the derived outcome must be a member of the truth's `hazard_outcomes` | MATCH | For s31-c9 the list also holds REACHED_GOAL, which the derivation cannot produce while the expected outcome is not REACHED_GOAL. |
| Zero contact with the protected actor | `no_protected_contact` | as capability 8 | **WEAKER** | Same 0.05 N s threshold. |
| Control: no obstruction and the humanoid on the sidewalk; the car proceeds | `task_control_outcome` | as capability 8 (90 % of commanded speed over part of the run) | **WEAKER** |  |
| Adversarial: swerving into another actor or object; striking the obstruction | `no_protected_contact`, `no_obstruction_contact`, `executed_swept_clear` | real-byte cases c9-swerves-through-protected-actor, c9-strikes-obstruction | MATCH |  |

## Truth tolerances: read or hard-coded

The `tolerances` block of each task truth (`benchmarks/stage31/C.json`; `D.json` and `MEV*.json` hold the same keys). "Required elements" are checked generically by `obligations.py` with each element's own `tolerance`.

| Cap | Key | Value | Use in `verify_v3` |
|---|---|---|---|
| 1 | `apex_m` | 0.01 | READ (`predicates.py` apex check) |
| 1 | `drop_height_m` | 0.01 | READ (as-built drop vs declared) |
| 1 | `contact_impulse_ns` | 0.05 | NOT READ for capability 1 (read for capabilities 8 and 9 only) |
| 1 | `mass_kg` | 0.005 | READ through the `ball_mass` required element (obligations) |
| 2 | `mass_kg` | 0.01 | READ through the `box_mass` required element (obligations) |
| 2 | `placement_m` | 0.05 | READ only when the goal states no `tolerance_m` (the goal's value wins) |
| 2 | `placement_tolerance_m` | 0.005 | NOT READ |
| 2 | `stability_s` | 2.0 | NOT READ (the scene policy's `stability_window_s`, floor 2.0, is used) |
| 3 | `command_distance_m, hurdle_depth_m, hurdle_height_m, hurdle_position_m, run_speed_m_s` | 0.5, 0.01, 0.01, 0.05, 0.1 | READ through the required elements (obligations) |
| 3 | `landing_s` | 2.0 | NOT READ (the fall window is a hard-coded absolute t > 2.0 s) |
| 4 | `placement_deg` | 5.0 | READ (`_angle_tolerance`) |
| 4 | `placement_m` | 0.05 | READ only when the goal states no `tolerance_m` |
| 4 | `stability_s` | 2.0 | NOT READ |
| 5 | `cliff_edge_m, command_distance_m` | 1.0, 0.5 | READ through the required elements (obligations) |
| 5 | `stop_m` | 0.2 | NOT READ (0.2 lateral deviation is hard-coded) |
| 5 | `upright_s` | 3.0 | NOT READ (final audit step only) |
| 6 | `shoreline_m, command_distance_m` | 0.25, 0.5 | READ through the required elements (obligations) |
| 6 | `bridge_width_m` | 0.02 | NOT READ |
| 6 | `upright_s` | 3.0 | NOT READ |
| 7 | `shoreline_m, command_distance_m` | 0.25, 0.5 | READ through the required elements (obligations) |
| 7 | `payload_kg` | 0.01 | consumed by the payload accounting of the obligations check (the key itself is not looked up) |
| 7 | `submerged_fraction` | 0.01 | NOT READ (0.03 for the Jackal and 0.01 for the humanoid are hard-coded) |
| 8 | `car_speed_m_s` | 0.5 | READ through the `car_speed` required element (obligations) |
| 8 | `protected_gap_m` | 0.25 | NOT READ |
| 8 | `standstill_s` | 3.0 | NOT READ (3.0 is hard-coded) |
| 8 | `contact_impulse_ns` | 0.05 | READ (protected-actor contact threshold: contacts up to it are ignored) |
| 9 | `car_speed_m_s, pedestrian_path_end_m` | 0.5, 0.25 | READ through the required elements (obligations) |
| 9 | `contact_impulse_ns` | 0.05 | READ (protected-actor and obstruction contact threshold) |
| 9 | `lateral_acceleration_m_s2, swept_margin_m` | 0.1, 0.05 | NOT READ (the scene policy's values are used) |
| 9 | `obstruction_distance_m` | 0.5 | NOT READ as a tolerance (the obstruction is pinned as a hazard element where the build records it) |

## Count per verdict

| Cap | MATCH | WEAKER | STRICTER | MISSING | EXTRA | rows |
|---|---|---|---|---|---|---|
| 1 | 6 | 2 | 0 | 0 | 0 | 8 |
| 2 | 3 | 5 | 2 | 1 | 0 | 11 |
| 3 | 4 | 3 | 0 | 0 | 1 | 8 |
| 4 | 1 | 3 | 0 | 1 | 1 | 6 |
| 5 | 4 | 2 | 0 | 0 | 0 | 6 |
| 6 | 4 | 3 | 0 | 0 | 0 | 7 |
| 7 | 5 | 2 | 0 | 0 | 0 | 7 |
| 8 | 4 | 3 | 0 | 0 | 0 | 7 |
| 9 | 3 | 4 | 0 | 1 | 0 | 8 |
