# What protects against a horizontal propulsion cheat (lane D review, 29 Oct 2026)

Review of lane B's `HumanoidForceGateV3` (its counters and its source scan) against every Unity API path that could
move a humanoid link. Three layers exist: **S** the source scan (EditMode test), **C** the gate counters
(`humanoid_audit_summary.json`), **R** the runtime audit (`PhysicsAuditV3` transform and kinematic-switch detection,
the logged `momentum_ns` / `stabiliser_force_n` columns). Evidence: `HumanoidGateCoverageV3Tests` (EditMode 125/125,
`artifacts/stage31-gate-coverage-r1`) and `docs/stage31/force_spike_result.md`.

## The stabiliser confound (manager's question 1)

Yes. A root torque makes `GetJointExternalForces` non-zero on every step (spike round 4, a free root plus a child
joint): torque about z of 20 / 40 / 80 N·m reads -6.53 / -13.06 / -26.12, a clean 0.327 N·m per N·m, while a 40 N root
force alone reads +0.735 and torque 40 plus force 40 reads -12.32, exactly the sum. So on the stabilised humanoid a
"reading is zero" tripwire fires from the declared torque alone, and the cheat (0.7 N·m) is 3 to 11 % of it. The
two are separable only by subtracting a model of the declared torque, which depends on the pose. The tripwire works only
on articulations **with no declared force or torque**: the Jackal rig and arm (the only forces on them are the declared
water forces and the declared demo impulse). The car is a Rigidbody; the call does not apply to it. For the humanoid the
by-construction layers below are the protection.

## Coverage by API

"Covered" = the cheat cannot be written without failing a layer. "Partly" says what is left.

| API path | S (scan) | C (counters) | R (runtime) | Status |
|---|---|---|---|---|
| `AddForce` (any mode) | yes | `addForceCalls` | momentum column | Covered. Mode is not inspected; any call counts. |
| `AddRelativeForce` | yes | `addForceCalls` (gate wrapper) | momentum | Covered. |
| `AddForceAtPosition` | yes | `addForceAtPositionCalls` | momentum | Covered. |
| `AddTorque` | yes | `addTorqueCalls` | `stabiliser_nm` bound, `stabiliser_force_n` = 0 | Covered for the declared stabiliser; the **torque value** is bounded by the audit, not by the gate. |
| `AddRelativeTorque` | yes | no wrapper, so any use fails the scan | momentum | Covered by S only. |
| `ForceMode.Impulse` / `VelocityChange` | not inspected | counted as an `AddForce`/`AddTorque` call | momentum | Covered via the counters (the mode does not matter). |
| `linearVelocity` / `angularVelocity` / `velocity` writes | yes, **now also** `+=`, `-=`, `*=` and no-space forms (the old scan missed them) | `velocityWrites` through the gate | momentum | Covered. |
| `jointVelocity` / `jointPosition` / `jointAcceleration` writes | **new**: only an all-zero `ArticulationReducedSpace` is allowed (the reset in `ResetJointStateOnce`) | none | momentum (velocity), transform writes (position) | Covered by S (was a gap). A non-zero write is flagged. |
| `jointForce` writes | not flagged: it is the actuation (joint torque) | none | joint limits in the manifest, `forceLimit` | **Partly**: bounded by declared limits, not counted. Lane B declines a counter for now; a per-step max joint torque in the audit would close it. |
| `SetJointPositions` / `SetJointVelocities` / `SetJointForces` / `SetJointAccelerations` | **new** | none | momentum / transforms | Covered by S (was a gap). Not used anywhere today. |
| `TeleportRoot` | **new** (whole runtime; allowed only in `EpisodePerturbationV3`, the declared start perturbation) | none | transform-write detection, `start_poses_after_perturbation` | Covered. |
| `transform.position` / `rotation` / `SetPositionAndRotation` / `MovePosition` / `MoveRotation` | **new** for the humanoid sources (three build-time placements allowed by exact line) | none | transform-write detection each substep | Covered. |
| `useGravity = false`, `Physics.gravity = …` | **new** (whole runtime) | none | momentum | Covered by S. |
| `immovable = true` on a humanoid link | **new** (humanoid sources) | none | transform / momentum | Covered by S. |
| Contact-modify callbacks (`SetTargetVelocity`, `SetMaxImpulse`, `SetNormal`, `SetPoint`, `SetSeparation`) | **new** (whole runtime; none used; `ContactPairModifierV3` only sets friction and bounciness) | none | momentum | Covered by S (was a gap). |
| Forces applied by code **outside** the humanoid folder | **new**: the whole runtime is scanned against a per-file allowlist (`DemoOperationV3` AddForce, `EpisodePerturbationV3` teleport and velocity, `BuoyancyV3` AddForceAtPosition / AddTorque, `WaterEntryControllerV3` AddForce / AddTorque, `ScriptedCrossingV3` velocity); a stale entry fails a test | none | momentum | Covered (was a gap: the old scan read only `Runtime/Humanoid`). |
| Joint-drive limits (`forceLimit`, `stiffness`, `targetVelocity`) | no | no | manifest limits (hip 260 / knee 240 / ankle 160 N·m) checked by lane E | **Not by the scan or counters**; protected by the declared and logged limits. |
| Native or reflection access to PhysX, other assemblies | no (scans `Runtime/` only) | no | momentum | Out of scope; nothing in the project does it. |

## Weaknesses found in the old scan (now closed)

1. It read only `Runtime/Humanoid`; forces applied from `Episode`, `Water`, `Vehicle` or `Editor` code were invisible.
2. A line containing `forceGate.` was exempt from **every** pattern, so `forceGate.AddTorque(...); other.linearVelocity = v;` passed.
3. `+=`, `-=`, `*=` and `linearVelocity=` without a space escaped.
4. `jointVelocity`, `jointPosition`, `jointAcceleration`, `SetJoint*`, `TeleportRoot`, `AddRelativeTorque` writes were
   not in the pattern list; the humanoid's own reset writes joint state directly (zeros, now allowed explicitly).
5. Gravity changes, freezing a link (`immovable = true`) and contact-modify setters were not covered.

## Remaining gaps (not closable by a source scan)

* **`DemoOperationV3` is a job-level backdoor.** A job that declares a `demo_operation` makes the runner push any
  entity (a humanoid articulation included) with an impulse. The effect is recorded in the receipt, but nothing in
  `verify_v3` rejects a `demo_operation` in a counted job (no hits for it in `src/scenelab/verify_v3`). The verifier should treat a
  demo operation in a benchmark job as a failure; this is lane E's call.
* **Joint torque magnitude** is bounded only by declared limits (above).
* **Momentum audit floor** (about 1,140 N): friction reaction is invisible to Unity (spike), so a sub-floor horizontal
  force cannot be measured; it is blocked by construction (the layers above), not detected.
