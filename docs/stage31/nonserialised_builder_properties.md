# Build-time physics settings that do not survive the saved episode scene (lane S1, an AI agent, 29 Oct 2026)

For lanes B, C, D and the manager. Read-only audit at `int/stage31` int 99 (6a81ff28); no Unity run.

**Method.**
1. Every write of a physics property in the build path: `Editor/Build/*.cs`, plus the builders the build calls
   (`PhysHumanoidBuilderV3`, `CarControllerV3.Build/Configure`, `JackalRigV3.Assemble`, `JackalArm5V3.BuildRig`).
2. Each write compared against what Unity actually serialises, read from saved `episode.unity` YAML:
   - the humanoid: `/data/scenelab-tmp/lane-b/count-tree/var/ws/stage31-s31-b-ab-cap6-seed302-55dy62_i/UnityProjectV3/Assets/SceneLabV3/Scenes/episode.unity`;
   - cap 1 ball and props: `.claude/worktrees/s31-d-bad8f1/var/ws/stage31-s31-d-s31-c1-seed11-fp80b68p/.../episode.unity`;
   - cap 7 Jackal and arm: `.claude/worktrees/s31-d-fin/var/ws/stage31-s31-d-s31-c7-seed11-zla8j80b/.../episode.unity`.

   No saved car scene was on disk; the car rows rest on the code and the API.
3. Our own components' build-assigned fields checked for serialisability: public, or `[SerializeField]`, and not an auto-property.

## What the YAML serialises (and so survives the load)

| Component | Serialised fields (from the saved scenes) | **Not** serialised |
|---|---|---|
| ArticulationBody | mass, anchors and `m_MatchAnchors`, joint type, linear/swing/twist motions, X/Y/Z drives, linear and angular damping, `m_JointFriction`, centre of mass and inertia with the implicit flags, immovable, use-gravity, collision detection, include/exclude layers | **solverIterations, solverVelocityIterations, sleepThreshold**, max angular, linear, depenetration and joint velocity, joint position/velocity/force state |
| Rigidbody | mass, linear and angular damping, centre of mass and inertia with the implicit flags, interpolate, collision detection, constraints, is-kinematic, use-gravity, layers | **sleepThreshold, solverIterations, solverVelocityIterations, maxAngularVelocity, maxDepenetrationVelocity, maxLinearVelocity**, velocities |
| Box/Sphere/Capsule collider | size/radius/centre, material, `m_ProvidesContacts`, is-trigger, layers, layer priority | **contactOffset**, `hasModifiableContacts` |
| WheelCollider (API, no YAML on disk) | radius, suspension distance and spring, mass, damping rate, forward and sideways friction, force point | **`ConfigureVehicleSubsteps(...)`** (a method; no stored field, no getter) |
| Physics runtime state | — | `Physics.IgnoreCollision` pairs, `Physics.default*` statics |

## Findings

| # | Setting (where set) | Survives? | Re-applied at runtime? | Runs affected | Severity |
|---|---|---|---|---|---|
| **1** | **Humanoid articulation root** `pelvis.solverIterations = 32`, `solverVelocityIterations = 8` (`PhysHumanoidV3.cs:1425–1426`, builder) | **no**: YAML confirmed on all 15 links | **no** (B fixing now) | every humanoid episode: caps 3, 4, 5, 6, and the standing pedestrian of caps 8/9 (the non-crossing control; the crossing one is the scripted placeholder). **Counted: caps 8 and 9** (pedestrian standing only: verdict risk low). Pending: 4, 5, 6 | **high**: the harness tunes at 32/8; the episodes run at the default (6/1 project, or 8/2) |
| 2 | Humanoid root `sleepThreshold = 0` (`:1424`) | no | partly: `pelvis.WakeUp()` every physics step in `StepPhysics` and `StepPreRoll` | same as #1 | low (mitigated); re-apply anyway |
| **3** | **Car** `wheel.ConfigureVehicleSubsteps(5, 4, 8)` (`CarControllerV3.cs:195`, inside `Build`, called only by `SceneBuilderV3` at build) | **no** (method, no stored state) | **no**. `Configure` re-runs only at build; `OnEpisodeBegin` only re-plans the route | **counted caps 8 and 9** (the car), and their D variants. **S-CAR1's a_cal = 6.182 m/s² was measured on a runtime-built car** (`CarBrakingMeasurementTests.cs:60` calls `CarControllerV3.Build`), so the measurement had the substeps and the counted episodes did not | **medium–high**: the frozen a_cal and t_lat feed the safety envelope and the verifier's no-predicted-impact recomputation; the transfer to episodes is unverified |
| 4 | **Default solver iterations taken when a body is created.** Every Rigidbody and the Jackal articulation set no iterations, so each takes `Physics.defaultSolverIterations` when it is created. Runtime-built tests call `ManualStepClock.Configure()` first (8/2); a saved scene is loaded before `EpisodeRunnerV3.Run` calls `Configure`, so its bodies get the project's `m_DefaultSolverIterations` 6 / velocity 1 (`DynamicsManager.asset`) | n/a (never stored) | no | potentially **all counted caps (1, 2, 7, 8, 9)**: ball, boxes, Jackal, car. Spikes measured on runtime-built bodies (S-CAR1) differ from the episodes; spikes run through loaded scenes (`MaterialReboundTests`, `BuoyancyPlayModeTests` use `LoadScene`) match them | **medium, to verify**: one log line at t = 0 (`rigidbody.solverIterations`, Jackal root `solverIterations`). I believe Unity applies the default at creation; confirm before acting |
| 5 | Dynamic props `Rigidbody.sleepThreshold` (lane D's finding; the builder no longer sets it, comment at `SceneBuilderV3.cs:767`) | no | no (kept at Unity's 0.005 on purpose, post-K0 list, DEC-82) | caps with dynamic props (2, 4, 7, 9 scenes) | known; resting props sleep within ~0.4 s and raise no Stay callbacks |
| 6 | Self-collision ignores: humanoid (`PhysHumanoidBuilderV3.IgnoreInternalCollisions`) and Jackal arm (`JackalArm5V3.IgnoreInternalCollisions`) | no (runtime state) | **yes**: `PhysHumanoidV3.Awake`, `JackalArm5V3` (comment at `:158`) | — | none |
| 7 | Stale articulation joint state (reduced coordinates saved mid-build) | n/a | **yes**: humanoid `ResetJointStateOnce`; Jackal `RestoreRigLayout` + `HoldPose` in the runner | — | none |
| 8 | `hasModifiableContacts` (`ContactPairModifierV3`) | no | **yes**: `EnsureConfigured` in the runner, but on **every** collider (see `humanoid_scene_vs_harness.md` #2) | all episodes | not a serialisation bug; over-broad |
| 9 | Our components' build-assigned fields | all public or `[SerializeField]`, except `JackalRigV3.MidMount` / `ChassisCollider` (auto-properties) | **yes**: `JackalRigV3.Rebind()` re-finds both. `CarControllerV3` status auto-properties (`LastAction`, `OutcomeCode`) reload to the same defaults | — | none |
| 10 | `Collider.contactOffset`, Rigidbody max velocities, ArticulationBody max velocities | not serialised | n/a: **no code sets them**, so both paths use the same defaults | — | none |

**The class, stated once.** Anything a builder sets through a property that has no serialised field, or through a method, exists only
in the process that ran the build. It is gone in the process that loads the scene and runs the episode. A runtime-built test sees the
intended value, the counted episode sees Unity's default, and nothing records the difference. #1, #3 and lane D's #5 are three
instances. #4 is the same effect for bodies whose value was never set at all.

## What each counted capability ran with

| Cap | Status | Ran with the default instead of the intended value |
|---|---|---|
| 1 | counted | #4 if confirmed (ball, pad); #5 n/a (the ball is released at t = 0) |
| 2 | counted | #4 if confirmed (Jackal articulation, box); #5 (box, props) |
| 7 | counted | #4 if confirmed (Jackal); buoyancy spike measured through a loaded scene, so it is consistent with the episodes |
| 8 | counted | **#1** (standing pedestrian of the control: 6/1 or 8/2 instead of 32/8), **#3** (car substeps), #4 if confirmed |
| 9 | counted | **#1** (standing pedestrian), **#3** (car), #4 if confirmed, #5 (props, if dynamic) |
| 4 | pending | **#1** (humanoid and arm reach; C's and S2's grasp geometry was measured through episodes at the default), #4 (box), #5 |
| 5, 6 | pending | **#1** (the tip-over study) |
| 3 | not met | **#1** |

Fixing #1 and #3 changes the physics of counted caps 8 and 9. Under the plan's rules that is a re-count of those seeds, not a free
change. The verdicts may well hold, but the bundles must show the values that ran.

## Fix pattern

**1. One runtime component per actor root:** `RuntimePhysicsSettingsV3` (Runtime/Episode), added by the builder.

```csharp
// Values a build sets through properties that are not serialised. Public fields are, so the
// intended values survive the saved scene; Awake re-applies them before the first simulation step.
public sealed class RuntimePhysicsSettingsV3 : MonoBehaviour, IEpisodeBeginV3
{
    [System.Serializable] public struct ArticulationRoot { public ArticulationBody body; public int iterations, velocityIterations; public float sleepThreshold; }
    [System.Serializable] public struct BodySolver { public Rigidbody body; public int iterations, velocityIterations; public float sleepThreshold; }
    [System.Serializable] public struct VehicleSubsteps { public WheelCollider wheel; public float speedThreshold; public int stepsBelow, stepsAbove; }
    public ArticulationRoot[] articulations = new ArticulationRoot[0];
    public BodySolver[] bodies = new BodySolver[0];
    public VehicleSubsteps[] vehicles = new VehicleSubsteps[0];
    public bool applied;              // set in the loaded scene, false in the saved file
    void Awake() => Apply();
    public void OnEpisodeBegin() => Apply();   // after the seeded perturbation, idempotent
    public void Apply() { /* write each value; ConfigureVehicleSubsteps(...); applied = true; */ }
    public JsonValue ReadBack() { /* the LIVE values read from each body (not the intended ones) */ }
}
```

- The builder writes the intended values here instead of, or as well as, onto the body. Builder-only code paths such as
  `CarControllerV3.Build` then route through the component.
- **Explicit iterations for every dynamic body.** Give each dynamic body explicit iterations: either the old effective 8/2 or a
  stated value, so creation-time defaults (#4) stop mattering. Alternatively, call `ManualStepClock.Configure()` before
  `SceneManager.LoadScene` in every episode entry point. The explicit values are better, because they also cover the editor build.

**2. Evidence.**
- `EpisodeRunnerV3` writes `runtime_physics_settings` into the episode receipt from `ReadBack()` at t = 0: solver iterations,
  velocity iterations and sleep threshold per body, and the applied vehicle substep tuple (no getter exists, so record `applied`
  and the tuple applied).
- `humanoid_manifest.json` gains `solver_iterations` / `solver_velocity_iterations`.
- The verifier can then require the declared values. A lock pins them.

**3. PlayMode test against a loaded scene** (the pattern of `ManualEpisodeTests.BuiltScene_DynamicPropsSleepInTheLoadedScene`):
- Build one scene per actor family with `SceneBuilderV3`: humanoid (cap 5), Jackal + arm (cap 2), car (cap 8), ball (cap 1).
- Save, then load through the episode entry point (not the in-memory build).
- Assert, before and after the first `StepFrame`:
  - the humanoid root has 32/8 and sleepThreshold 0;
  - every dynamic Rigidbody and the Jackal root have their declared iterations;
  - the car's `RuntimePhysicsSettingsV3.applied` is true;
  - `ReadBack()` equals the intended values.
- A behavioural guard for the substeps, because they have no getter: brake the loaded car from 10 m/s and require the stopping
  distance within 2% of `CarBrakingMeasurementTests`' runtime-built car.

**4. A static guard (EditMode).** Fail if any `Editor/Build` or builder source assigns one of a deny-list of non-serialised members
outside `RuntimePhysicsSettingsV3`: `solverIterations`, `solverVelocityIterations`, `sleepThreshold`, `maxAngularVelocity`,
`maxDepenetrationVelocity`, `maxLinearVelocity`, `maxJointVelocity`, `contactOffset`, `ConfigureVehicleSubsteps`,
`Physics.IgnoreCollision` (allowed in the two `Awake` re-applies). This is crude, but it stops the class from coming back.

## Order

1. **#1, humanoid, B (in progress).** Use the component rather than a one-off `Awake` line, so #3 and #4 follow the same path.
2. **#4 check: one log line in the next episode run.** If confirmed, set explicit iterations on every dynamic body.
3. **#3, car, lane A (owner of caps 8/9).** Re-measure S-CAR1 through a loaded scene after the fix, or confirm that a_cal is
   unchanged within its tolerance.
4. **Re-count** caps 8 and 9 (and 4, 5, 6 when they count) on the fixed build. The receipts must carry `runtime_physics_settings`.
5. **#5 (props sleep)** stays on D's post-K0 list. With the component in place, keeping props awake is a one-field change when
   DEC-82 allows it.
