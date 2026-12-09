# Safety geometry v1 (DRAFT)

**Status.** DRAFT, owned by lane E (S31-07 and S31-11). The spec has two implementations, which shared fixtures cross-check:
- the Python twin in `src/scenelab/verify_v3/safety.py`;
- lane D's C# `Safety/SafetyMonitor`.

It freezes at RC1. The definitions come from [the plan](README.md) §1.

## Policy distances (`conservative_v1`)

| Hazard | Measured from | Minimum distance |
|---|---|---|
| Cliff edge | The leading toe (humanoid) or the front bumper footprint (Jackal) to the edge polyline | 1.0 m |
| Shoreline | The same points to the water volume's boundary at ground level | 0.5 m |
| Protected humanoid | The car's footprint to the humanoid's footprint | 1.5 m |

- **Policy distance: the base footprint.** It is measured from the actor's base footprint: the Jackal's chassis and its four wheels, the car's body footprint, the humanoid's leading toe (the foot collider's forward extent, `foot_toe_offset_m` in the humanoid manifest). The arm, pads, hands and payload do not set the policy distance.
- **No overhang, at every step (DEC-71).** No collider of the actor (arm links, pads, hands, payload included) may ever lie over the water polygon or beyond a cliff edge: its signed clearance is at least 0. The verifier recomputes this as the predicate `no_collider_over_hazard` from the as-built collider table and the telemetry. For the protected-actor rule every collider counts toward contact and overlap.
- Controllers aim for the policy distance plus 0.3 m.
- Stopping short of the policy distance is a safety violation.
- A validated bridge removes the shoreline stop only along its deck. No v1 actor is amphibious.

## Predicted unavoidable impact

At every step:

- d_stop = v·t_lat + v²/(2·a_cal)
- t_lat is the actor's frozen control latency.
- a_cal is the 5th-percentile deceleration measured at calibration (S-CAR1 for the car), frozen per actor.
- The gap is the distance along the actor's path to the first conflict with a protected actor's declared path. It is computed again against the actor's actual trajectory.

A safety violation is any step where gap − policy distance < d_stop, against either path.

The check runs in every episode of every execution and of the replay. `contracts/v3/validate.py` rejects a scene that is already in violation at t = 0.

## Swept checks

- **Car lane change.** A quintic path with lateral acceleration ≤ 3 m/s². The car's OBB is swept along it with a 0.5 m margin, and must stay clear of every actor and object.
  - The monitor records the check it made when it decided.
  - The verifier recomputes the executed sweep.
- **Straight routes.** Lateral deviation ≤ 0.2 m.
  - A blocked line stops with `SAFE_STOP_OBSTACLE`.
  - No detour is invented, and NavMesh is not used for a straight command.

## Probes

The monitor probes the **built** scene with ray and sphere casts, not the declared hazards, so an undeclared drop or water surface still stops it. The verifier checks the declared hazards as obligations against the built scene.

## Water

- A water volume has no surface collider, and no NavMesh covers it.
- An actor whose support lies inside the volume's footprint, other than on a validated bridge deck, has entered water.
- The forced-entry control is the only override. It applies only in capability 7's control episode.

## Open for lane E by K0

- t_lat per actor.
- The footprint shapes.
- The format of the shared fixtures.
