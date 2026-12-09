# Humanoid tip-over at rest: harness against episode scenes, ranked (lane S1, an AI agent, 29 Oct 2026)

For lane B and the manager. Read-only; no Unity run.

**Code compared** (`int/stage31` int 98, 78207253):
- the sweep harness `HumanoidSpikeTests.Shum1_Sweep` (late40: `lane-notes/s31-lane-b-jobs/sweeps/late40.json`);
- the episode path `SceneBuilderV3` → saved `episode.unity` → `EpisodeRunnerV3.Run`.

**Evidence:**
- `cap5-counted-r2/s33` (build manifest, receipt, contacts);
- a saved humanoid episode scene, `/data/scenelab-tmp/lane-b/count-tree/var/ws/stage31-s31-b-ab-cap6-seed302-55dy62_i/UnityProjectV3/Assets/SceneLabV3/Scenes/episode.unity`.

late40 is 64 cases: capability 5, 1.2 / 1.4 m/s, route 100 m, `stopAt` 14 / 16 m (`emergencyStop`), `brakeRampMps2` 1.5, bound 80,
jitter 3, 44 s. Because `dist` never exceeds half the 100 m route, the case runs the full 44 s, so each case stands for about
25 s after its stop.

## Ranking

| # | Difference | Harness (late40) | Episode | Evidence | Likelihood it explains the tip | Test |
|---|---|---|---|---|---|---|
| **1** | **Articulation solver iterations** | builder sets `pelvis.solverIterations = 32`, `solverVelocityIterations = 8` at runtime | **not serialized**: the saved `episode.unity` ArticulationBody blocks carry no solver-iteration or sleep fields (checked on all 15 links, root included), so the loaded humanoid gets the default, `m_DefaultSolverIterations` 6 / velocity 1 (`ProjectSettings/DynamicsManager.asset`), or 8/2 if `ManualStepClock.Configure` ran before the load | **confirmed** from the scene YAML | **High.** Every gait, stop and stand tuning (S-HUM1, the stop study, a_cal, late40) was done at 32/8; episodes run a 4–5× softer solve of a 15-link chain with stiff drives and foot contacts. This changes the stop and the stand-entry state, and the stand itself | re-apply in `PhysHumanoidV3.Awake()` (beside `IgnoreInternalCollisions`): `pelvis.solverIterations = 32; pelvis.solverVelocityIterations = 8; pelvis.sleepThreshold = 0`; record them in `humanoid_manifest.json`; rerun cap 5 s33 / s11b, cap 6 s301 / s308. Also log `pelvis.solverIterations` at t = 0 of the current build to confirm 6 or 8 |
| **2** | **Modifiable contacts on every collider** | none: no `ContactPairModifierV3`, no `ContactModifyEvent` | `ContactPairModifierV3.Configure` sets `collider.hasModifiableContacts = true` on **every** collider under the root, humanoid links included, and a `ContactModifyEvent` callback runs. s33 receipt: `pairs_seen` 20,289, `pairs_modified` 0 (the only declared pair is pvc–concrete, cap 1) | confirmed (code + receipt) | **Medium.** It modifies nothing for caps 5 and 6, but it routes every foot–ground pair through PhysX's modifiable-contact path, untested for the humanoid. The friction values themselves are identical (below) | flag only colliders whose material appears in a declared pair (cap 1: pvc, concrete); equivalently, skip `PhysHumanoidV3.colliders`. A/B on s33 |
| 3 | Stop path and stand-entry state | `emergencyStop = true` at a fixed distance | cap 5: the cliff latch (`LatchedStopSpeed`); cap 6: the shoreline latch. Both command 0 after a latch, with the same gait brake | code | Medium, through #1: the same command, but the body state at stand entry differs (s33: shins 18–19°, capture point ≈ 0.18 m). late40's max tilt of 13.5° shows the harness also has near misses | compare the stand-entry state (shank angles, COM, capture point) of the late40 cases with the episode cases after #1 |
| 4 | Per-step audit read-back | humanoid audit not opened in the sweep; `PhysicsAuditV3.Active` null | `OpenAudit` → each step `WriteAudit`: `GetJointForces`, `GetDriveForces`, `GetDofStartIndices` on the root, plus momentum and COM sums; `PhysicsAuditV3` Before/AfterControllers read transforms | code | Low–medium: all are reads of the solver cache and nothing writes back. B's A/B is the right test | B's A/B (running) |
| 5 | Player-loop cadence | `yield return null` every 8 frames | every 2 frames | code | Low: no Runtime `FixedUpdate`; the only `Update` is `ContactGatedGraspV3` (cap 4) | none needed unless 1–4 are clean |
| 6 | Spawn and pre-roll | runtime build; 0–25 pre-roll frames with no controller (jitter 3) | saved scene; `ResetJointStateOnce` zeros the stale reduced-coordinate state; 100 + perturbation frames of `StepPreRoll` (stand + stabiliser) | code | Low: the tips happen after 10+ s of walking, not at the start | none |
| 7 | Materials and friction | primitive ground (default material 0.6/0.6, average) × builder rubber (0.9/1.0, **maximum**) → 0.9 dynamic / 1.0 static | concrete (0.7/0.8, average) × rubber (maximum) → the same 0.9 / 1.0 | contacts.jsonl: foot–ground `combined_friction` 0.9 in all 154 rows; bounciness 0 both | **Ruled out** as a friction difference | — |
| 8 | Gait and stabiliser parameters | capability 5, bound 80, brake ramp 1.5 (overlay = default), default swing-hip limit | capability 5, bound 85 → clamped to 80, same defaults; no `gaitOverrideJson`; commanded speed from the goal (≤ 1.4 clamp) | code, manifest | **Ruled out** apart from the commanded speed band | — |

**Evidence oddity to check (not a cause).** The s33 build manifest and telemetry put `ground` at x = −25 with a 30 × 80 m box, which
spans x −40 to −10. The humanoid stands at x ≈ 0 and its feet contact `ground.pad` at y = 0 with normal (0, −1, 0). Either the
manifest records the ground's pose or size wrongly, or the walking surface is not the box the manifest describes. A verifier that
reads support geometry from the manifest would be wrong for these scenes.

## Recommended order

1. **#1 first.** It is a confirmed, systematic difference: the harness and the episodes simulate a differently-solved body. Until it
   is fixed, late40, the stop study and every other harness result do not transfer to the counted episodes.
   - The change is a few lines and follows the existing re-apply pattern in `Awake()`.
   - Record `solver_iterations` / `solver_velocity_iterations` in `humanoid_manifest.json` so the bundle proves what ran.
   - **Note for the counted set:** every humanoid episode so far ran at the default iterations: caps 4, 5 and 6, and the pedestrian
     of caps 8 and 9 (counted 8 and 9 included). Re-running them after the fix is a re-count, not a free change. Cap 4's grasp work
     (lane C, S2) is affected too.
2. **#2 next**, as a separate A/B. Make the modifier register only colliders of a declared pair. That keeps cap 1's PVC override and
   removes the pipeline change for everything else.
3. **B's read-back A/B (#4)** is already running. A positive result there would be surprising, and worth reporting on its own.
4. **Then rerun the five cases.** If they still tip, the stand-entry and stand-law analysis below applies.

## Stand balance (short; implement only if the cases still tip after 1–3)

From `docs/stage31/humanoid_stand_balance.md` (612b1dbd):
- **The tip is the trunk folding at the hips, not the whole body on vertical legs.**
  - `Step()` enters `Stand()` on a thigh-only test while the shins lean 18–19° and the body still moves (capture point ≈ 0.18 m,
    at the toe edge).
  - The joint-space ankle PD then saturates the sole (Σ ankles ≈ 142 N m).
  - The hip target `−pitch` holds the thighs, not the trunk, and pushes the trunk forward with 20–90 N m against the 80 N m
    stabiliser.
- **The design:** a capture-point entry gate with a catch step, ankle centre-of-pressure placement, the hips holding the trunk by
  joint torque, and a hip strategy. Ranges in that doc.
- **This rigid-body mechanism does not depend on the solver count.** If #1 removes the tip, it will be by changing how often the
  stop ends in a bad entry state. The thigh-only entry test and the trunk-blind hip law remain weaknesses either way.
- Recommendation: after #1–#3, check the stand-entry states of the reruns (shank angle, capture point). Implement the gate and the
  trunk hold only if some entry still has a capture point beyond about 0.10 m.
