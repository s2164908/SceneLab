# Force-reading spike: does Unity 6000.3 expose the root's external force? (lane D, 29 Oct 2026)

**Question (manager, K0 item 10).** Lane E's horizontal momentum audit cannot see an undeclared horizontal
force below about 1,140 N, because Unity reports only normal contact impulses, and a propulsion cheat needs about
40 N. Does `ArticulationBody.GetJointExternalForces` or `GetJointForces` (or the drive forces) on a humanoid-like
free root give the total external force, or the ground reaction including friction, per step, in a form the
audit could log? **Pass criterion:** a scripted horizontal test force of 20 to 50 N shows up in that reading within
10 %, and the reading stays near 0 when no such force acts.

**Answer: no. The pass criterion is not met.** No reading gives the root's external force or the ground reaction.
One reading does react to code-applied forces, but only as a configuration-dependent torque on a child joint, so it
can be used as a tripwire for the existence of an `AddForce` cheat, not as a measurement of its size. Details below.

## Setup

Unity 6000.3.25f1, `Physics.simulationMode = Script`, `Physics.Simulate(0.005)` steps (as the episode runner does). A
20 kg cube root (`immovable = false`, a free floating base: the force lists are 7 long, six root dofs plus one) with a
5 kg revolute child (1.2 m link) on a 40 m ground box. Test forces of 0, 20, 30 and 50 N along +x through
`ArticulationBody.AddForce(…, ForceMode.Force)` on the root or on the child, every step, after 1 s of settling.
Ground friction 0 and 1. The test class is `ExternalForceSpikeTests` (three tests, one per round); the logs are the
`SPIKE_FORCE`, `SPIKE_FORCE2` and `SPIKE_FORCE3` lines of the play-mode logs in
`artifacts/stage31-force-spike-r1`, `-r2` and `-r3`.

The scene itself behaves as expected: on frictionless ground the root accelerates at F / m (0.395 m/s after 0.5 s at
20 N, 0.987 m/s at 50 N for 25 kg); on grippy ground (mu 1) 20 to 50 N does not move it. So the forces are applied;
the question is only what the API reports.

## What was read

| Round | Reading | Result |
|---|---|---|
| 1 (`HorizontalTestForceReadings`) | `GetJointForces` and `GetJointExternalForces(…, dt)` **after** the step, root and child, mu 0 and 1, F 0 to 50 N | **All zeros**, in all 16 cases and every sample, including while the body accelerates. |
| 2 (`DrivenJointSanityAndVariants`) | Same calls plus the child's own `GetJointForces` and `jointForce`, a spring-driven revolute child pushed by 20 and 50 N, root fixed and free, read before and after the step | **All zeros**, although the joint visibly deflected (0.0006 and 0.0016 rad). `GetJointForces` does not carry drive or applied-force torque here. |
| 3 (`ReadBeforeTheStep`) | `GetJointExternalForces` **between `AddForce` and `Simulate`** (the accumulator is consumed by the step), dt 0.005 and 0.02, plus `GetDriveForces` | **Non-zero, in the child's joint dof only** (index 6): see below. `GetDriveForces` is all zeros. After the step the accumulator reads 0 again. |

Round 3, `pending` readings (N·m on the child's revolute dof; indices 0 to 5, the root's six dofs, are always 0):

| Applied (+x) | On root | On child |
|---|---|---|
| 0 N | 0 | 0 |
| 20 N | +0.367 | -1.437 |
| 30 N | +0.551 | -2.095 |
| 50 N | +0.919 | -3.186 |

The dt argument changes nothing (0.005 and 0.02 give identical numbers, so it is a force, not an impulse scaling).

## Conclusions

1. **The root's external force is not exposed.** The six root dofs read 0 in every case, with or without a force,
   after or before the step. Neither `GetJointForces`, `GetJointExternalForces` nor `GetDriveForces` reports the total
   external force on a floating root.
2. **The ground reaction, including friction, is not exposed.** With mu 1 the root is held still by static friction
   against a 20 to 50 N push, and every reading is 0; with mu 0 the same. Gravity does not appear either (all
   zeros at F = 0). So the horizontal ground reaction, the quantity the momentum audit lacks, is not available from
   these calls.
3. **What does react** is the joint-space projection of forces that code applied through `AddForce` since the last step,
   readable only between the call and `Physics.Simulate`. It is 0 with no applied force. For a force on the root the
   reading is a small torque on the child joint (0.0184 N·m per N here), for a force on the child a larger one
   (-0.0719 N·m per N); the ratio depends on the configuration (link lengths, masses, joint axis). It is therefore
   **not** a measurement of the force within 10 %, and a root-only articulation (no joints) shows nothing.
4. The reading sees only `AddForce`/`AddTorque`-style accumulations. It does not see velocity or position writes
   (those are the physics audit's transform-write detection), and it does not see a force a joint drive generates.

## What this means for item 10 (horizontal detection power)

* The momentum audit's 1,140 N floor stands: there is no Unity-side reading of the friction reaction to close it.
* A **tripwire** is possible and cheap: in `PhysicsAuditV3`, after the controllers ran and before `Physics.Simulate`,
  call `GetJointExternalForces` on each humanoid root and log the largest absolute entry as
  `external_joint_force_max_nm` per step. The predicate would be "zero (below 1e-3) on every step unless the scene
  declares an external push"; a 20 N cheat reads 0.37 N·m against a clean zero baseline, so it is detectable by
  **presence**, not by size. Limits: it catches only code that calls `AddForce`/`AddTorque` on an articulation body
  (the cheat the plan calls a propulsion cheat), only on articulations with at least one joint, and its size is
  configuration dependent.
* A 10 % magnitude test at 20 to 50 N is **not** achievable with these calls. If a magnitude is wanted, the route is
  elsewhere: forbid `AddForce` on humanoid links by construction (a static and a runtime guard on the few call
  sites that may use it) rather than measure the force after the fact.

## Not done

`ForceMode.Impulse` and `VelocityChange` were not tried; neither were forces at an offset from the centre of mass,
vertical forces, or a many-joint humanoid (the rig's real readings may differ from this two-link stand-in). The
tripwire above should be tested on the real humanoid before it is relied on; that is a half-day task if wanted.
