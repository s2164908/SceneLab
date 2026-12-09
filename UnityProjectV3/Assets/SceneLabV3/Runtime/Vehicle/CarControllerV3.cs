// Physics-driven Stage 3.1 car. The chassis is a Rigidbody with four WheelColliders, continuous
// collision detection and a forward sensor cone. Braking is slip-limited; the controller targets
// the policy gap plus 0.3 m. Capability 9 may take a quintic lane change only when the continuous
// sweep and lateral-acceleration bound are both clear. Safety remains a code decision.

using System;
using System.Collections.Generic;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using SceneLab.V3.Hazards;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Vehicle
{
    [DisallowMultipleComponent]
    public sealed class CarControllerV3 :
        MonoBehaviour, IManualStepV3, IPreRollStepV3, IEpisodeMetricsV3, IEpisodeBeginV3, IEpisodeReleaseV3,
        IRuntimePhysicsV3, IActuatorSourceV3
    {
        public const float DefaultMassKg = 1350f;
        public const float DefaultPolicyGapM = 1.5f;
        public const float DefaultControllerMarginM = 0.3f;
        public const float DefaultSensorRangeM = 30f;
        // The chassis box is 1.8 x 4.2 m. Gaps are measured from the front bumper (footprint),
        // the definition safety_geometry_v1.md and the verifier use.
        public const float HalfWidthM = 0.9f;
        public const float FrontExtentM = 2.1f;
        public const float HalfLengthM = 2.1f;

        [Header("Locked movement")]
        public int capability;
        public float commandedSpeedMps = 10f;
        // S-CAR1 (28 Oct, artifacts/stage31-veh-scar1-r3): a_cal 6.182 m/s2, t_lat 0.030 s. The controller keeps a little
        // more than that (6.1, 0.05 s); the braking law measured on 28 Oct (6.2 m/s2 at an
        // asked 6.5, brake onset 25 ms) with a margin.  The monitor and the verifier use the same two.
        public float latencySeconds = 0.05f;
        public float calibratedDecelerationMps2 = 6.1f;
        [Tooltip("Extra metres kept beyond policy + stopping distance before the brake is applied.")]
        public float brakeStartMarginM = 1.2f;
        // The frozen S-CAR1 law the verifier uses (lane E's VehicleEnvelope); only the reported
        // clearance is measured against it, so the number is the verifier's own headroom.
        public const float FrozenLatencyS = 0.03f;
        public const float FrozenDecelMps2 = 6.182f;
        public float policyGapM = DefaultPolicyGapM;
        public float controllerMarginM = DefaultControllerMarginM;
        public float sensorRangeM = DefaultSensorRangeM;
        public float sensorHalfAngleDeg = 25f;
        public bool sensorEnabled = true;
        public float conflictCorridorHalfWidthM = 1.5f;
        public float laneChangeDistanceM = 3.5f;
        public float laneChangeDurationSeconds = 3.0f;
        // The duration actually planned: laneChangeDurationSeconds, lengthened where the quintic would need more than the
        // signed steering angle, steering rate or lateral acceleration at the current speed (DEC-91, derived, not tuned).
        public float EffectiveLaneChangeDurationS { get; private set; } = 3.0f;
        private float _laneChangeDurationUsed = 3.0f;
        [Tooltip("Brake deceleration the controller asks of the tyres; the monitor judges with calibratedDecelerationMps2.")]
        public float brakeDecelerationMps2 = 6.5f;
        public float brakeSlipLimit = 0.2f;

        // The wheels' vehicle substeps (WheelCollider.ConfigureVehicleSubsteps): a method with no stored state and no
        // getter, so a saved scene does not carry it. The values are serialised here and re-applied in Awake and at the
        // start of the episode; the S-CAR1 measurement (a_cal, t_lat) was made with them.
        public const float SubstepSpeedThresholdMps = 5f;
        public const int SubstepsBelowThreshold = 4;
        public const int SubstepsAboveThreshold = 8;
        // Test hook: false leaves the wheels at the engine's default substeps, which is how every loaded episode ran
        // before this was re-applied (used only to measure what that changed).
        public static bool ApplyVehicleSubsteps = true;
        [NonSerialized] private bool _substepsApplied;
        [NonSerialized] private int _substepApplications;

        [Header("Bound runtime objects")]
        public Rigidbody chassis;
        public WheelCollider[] wheels = new WheelCollider[4];

        public VehicleSafetyActionV3 LastAction { get; private set; }
        public VehicleSafetyDecisionV3 LastDecision { get; private set; }
        public float LastObservedGapM { get; private set; } = float.PositiveInfinity;
        public bool ProtectedActorVisible { get; private set; }
        public bool ObstructionVisible { get; private set; }
        public bool LaneChangeActive => _laneChangeActive;
        public float LaneChangeErrorM { get; private set; }
        public float RouteProgressM { get; private set; }
        public bool GoalReached { get; private set; }
        public string OutcomeCode { get; private set; } = "REACHED_GOAL";

        // DEC-81, rolling start: the car stands still through the pre-roll on its parking brake and is
        // released at t = 0 already moving at the commanded speed, with its wheels spinning to match.
        // A car that starts at rest needs ~19 m to reach 8 m/s and ~38 m for 11.4 m/s, which the
        // scenes' conflicts (z = 25..50) do not leave; the plan says "a car at 8-12 m/s".
        public const float ParkingBrakeTorqueNm = 6000f;
        // The speed the car was released at (m/s); negative until the release.
        public float ReleasedSpeedMps { get; private set; } = -1f;
        // The lowest forward speed in the first RollingWindowS after the release, and when (s after
        // the release): the measured transient of the release, reported in the metrics.
        public const float RollingWindowS = 0.5f;
        public float RollingMinSpeedMps { get; private set; } = -1f;
        public float RollingMinSpeedAtS { get; private set; } = -1f;
        private float _sinceReleaseS = -1f;
        public float RollingStartSpeedMps => commandedSpeedMps;

        // Steering (docs/stage31/actuator_limits.md): +-10 degrees at the two front wheels, at most 30
        // degrees per second at the road wheels. The planned quintic needs about 19 degrees per second
        // at 8 m/s; a step to a target is a ramp.
        public const float SteerLimitDeg = 10f;
        public const float SteerRateLimitDegS = 30f;
        private float _steerDeg;
        private float _previousSteerDeg;

        // Drive the front wheels toward ``targetDeg`` without exceeding the steering rate limit.
        public void SteerFront(float targetDeg, float deltaSeconds)
        {
            _steerDeg = Mathf.MoveTowards(
                _steerDeg,
                Mathf.Clamp(targetDeg, -SteerLimitDeg, SteerLimitDeg),
                SteerRateLimitDegS * deltaSeconds);
            wheels[0].steerAngle = _steerDeg;
            wheels[1].steerAngle = _steerDeg;
            wheels[2].steerAngle = 0f;
            wheels[3].steerAngle = 0f;
        }

        public float SteerAngleDeg => _steerDeg;

        // K2: the wheel torques and the steering as commanded for the step just simulated, with the
        // bounds actuator_limits.md states (motor 0.267 m, brake 0.569 m N m per wheel at the default).
        public void SampleActuators(ActuatorSinkV3 sink)
        {
            float radius = wheels.Length > 0 && wheels[0] != null ? wheels[0].radius : 0.35f;
            float mass = chassis != null ? chassis.mass : DefaultMassKg;
            float motorLimit = calibratedDecelerationMps2 * mass * radius / (2f * wheels.Length);
            float brakeLimit = brakeDecelerationMps2 * mass * radius / wheels.Length;
            string[] names = { "fl", "fr", "rl", "rr" };
            for (int index = 0; index < wheels.Length && index < names.Length; index++)
            {
                sink.Add("car_motor_" + names[index] + "_nm", wheels[index].motorTorque, motorLimit);
                sink.Add("car_brake_" + names[index] + "_nm", wheels[index].brakeTorque, brakeLimit);
            }
            sink.Add("car_steer_deg", _steerDeg, SteerLimitDeg);
            sink.Add(
                "car_steer_rate_deg_s",
                (_steerDeg - _previousSteerDeg) / ManualStepClock.PhysicsStepSeconds,
                SteerRateLimitDegS);
            _previousSteerDeg = _steerDeg;
        }

        public bool SweepBlocked { get; private set; }
        public float DeclaredConflictGapM { get; private set; } = float.PositiveInfinity;
        public float LaneChangeSign { get; private set; } = 1f;
        public float BrakeTorqueNmPerWheel { get; private set; }
        public float MaxForwardSlip { get; private set; }

        private ProtectedActorMarkerV3[] _markers;
        private ObstructionMarkerV3[] _obstructionMarkers;
        private bool _forceStop;
        private bool _stopLatched;
        private float _speedIntegral;
        private float _minClearanceM = float.PositiveInfinity;

        public float MinImpactClearanceM => _minClearanceM;
        private int _sweepAge = 1000;
        private bool _laneChangeActive;
        private float _laneChangeElapsed;
        private float _laneChangeHoldRemaining;
        private Vector3 _laneChangeStart;
        private Vector3 _laneChangeRight;
        [SerializeField] private Vector3 _routeStart;
        [SerializeField] private Vector3 _routeForward;
        [SerializeField] private float _routeDistanceM = -1f;
        private float _lastDeltaSeconds = ManualStepClock.PhysicsStepSeconds;
        private readonly RaycastHit[] _hits = new RaycastHit[48];

        public static CarControllerV3 Build(string actorId, JsonValue actorSpec, JsonValue scene)
        {
            var root = new GameObject(string.IsNullOrEmpty(actorId) ? "car_v1" : actorId);
            root.layer = LayerMask.NameToLayer("Mover");
            var body = root.AddComponent<Rigidbody>();
            body.mass = FloatAt(actorSpec, "mass_kg", DefaultMassKg);
            body.useGravity = true;
            body.interpolation = RigidbodyInterpolation.Interpolate;
            body.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
            body.linearDamping = 0.02f;
            body.angularDamping = 0.05f;
            body.WakeUp();

            var collider = root.AddComponent<BoxCollider>();
            collider.size = new Vector3(1.8f, 1.0f, 4.2f);
            collider.center = new Vector3(0f, 0.65f, 0f);
            collider.providesContacts = true;
            // The chassis collider raises the collision callbacks the contact stream records, so a
            // strike on a protected actor writes a row. WheelColliders raise none.
            root.AddComponent<ContactForwarderV3>();
            var part = root.AddComponent<ContactPartV3>();
            part.actor_id = actorId;
            part.part_id = "chassis";
            part.material_id = "aluminium";

            var visual = GameObject.CreatePrimitive(PrimitiveType.Cube);
            visual.name = "chassis-visual";
            visual.transform.SetParent(root.transform, false);
            visual.transform.localPosition = new Vector3(0f, 0.65f, 0f);
            visual.transform.localScale = new Vector3(1.8f, 0.8f, 4.2f);
            Collider visualCollider = visual.GetComponent<Collider>();
            if (Application.isPlaying)
            {
                UnityEngine.Object.Destroy(visualCollider);
            }
            else
            {
                UnityEngine.Object.DestroyImmediate(visualCollider);
            }

            var controller = root.AddComponent<CarControllerV3>();
            controller.chassis = body;
            controller.wheels = new WheelCollider[4];
            Vector3[] positions =
            {
                new Vector3(-0.82f, 0.35f, 1.35f),
                new Vector3(0.82f, 0.35f, 1.35f),
                new Vector3(-0.82f, 0.35f, -1.35f),
                new Vector3(0.82f, 0.35f, -1.35f),
            };
            for (int index = 0; index < positions.Length; index++)
            {
                var wheelObject = new GameObject("wheel-" + index);
                wheelObject.layer = LayerMask.NameToLayer("Mover");
                wheelObject.transform.SetParent(root.transform, false);
                wheelObject.transform.localPosition = positions[index];
                var wheel = wheelObject.AddComponent<WheelCollider>();
                wheel.radius = 0.35f;
                wheel.suspensionDistance = 0.12f;
                wheel.mass = 25f;
                wheel.providesContacts = true;
                wheel.suspensionSpring = new JointSpring
                {
                    spring = 35000f,
                    damper = 4500f,
                    targetPosition = 0.5f,
                };
                wheel.forwardFriction = new WheelFrictionCurve
                {
                    extremumSlip = 0.4f,
                    extremumValue = 1f,
                    asymptoteSlip = 1.2f,
                    asymptoteValue = 0.8f,
                    stiffness = 1f,
                };
                wheel.sidewaysFriction = new WheelFrictionCurve
                {
                    extremumSlip = 0.2f,
                    extremumValue = 1f,
                    asymptoteSlip = 0.8f,
                    asymptoteValue = 0.8f,
                    stiffness = 1f,
                };
                controller.wheels[index] = wheel;
            }
            controller.ApplyRuntimePhysics();
            controller.Configure(actorSpec, scene);
            return controller;
        }

        private void Awake()
        {
            // A loaded scene has the wheels but not their substep setting.
            ApplyRuntimePhysics();
        }

        public void ApplyRuntimePhysics()
        {
            if (!ApplyVehicleSubsteps || wheels == null)
            {
                return;
            }
            bool all = wheels.Length > 0;
            foreach (WheelCollider wheel in wheels)
            {
                if (wheel == null)
                {
                    all = false;
                    continue;
                }
                wheel.ConfigureVehicleSubsteps(
                    SubstepSpeedThresholdMps,
                    SubstepsBelowThreshold,
                    SubstepsAboveThreshold);
            }
            if (all)
            {
                _substepsApplied = true;
                _substepApplications++;
            }
        }

        // ConfigureVehicleSubsteps has no getter: the receipt records the tuple applied and how often, plus the
        // chassis body's solver settings, which Unity does read back.
        public JsonValue ReadBackRuntimePhysics()
        {
            JsonValue vehicle = JsonValue.NewObject()
                .Set("applied", _substepsApplied)
                .Set("applications", (long)_substepApplications)
                .Set("speed_threshold_m_s", (double)SubstepSpeedThresholdMps)
                .Set("steps_below_threshold", (long)SubstepsBelowThreshold)
                .Set("steps_above_threshold", (long)SubstepsAboveThreshold)
                .Set("readable", false);
            JsonValue result = JsonValue.NewObject()
                .Set("kind", "car")
                .Set("wheel_count", (long)(wheels == null ? 0 : wheels.Length))
                .Set("vehicle_substeps", vehicle);
            if (chassis != null)
            {
                result.Set(
                    "chassis",
                    JsonValue.NewObject()
                        .Set("solver_iterations", (long)chassis.solverIterations)
                        .Set("solver_velocity_iterations", (long)chassis.solverVelocityIterations)
                        .Set("sleep_threshold", (double)chassis.sleepThreshold)
                        .Set("collision_detection", chassis.collisionDetectionMode.ToString()));
            }
            return result;
        }

        public void Configure(JsonValue actorSpec, JsonValue scene)
        {
            if (scene != null && scene.TryGet("capability", out JsonValue capabilityValue) &&
                capabilityValue.Kind == JsonKind.Integer)
            {
                capability = (int)capabilityValue.AsInteger;
            }
            commandedSpeedMps = FloatAt(actorSpec, "commanded_speed_m_s",
                FloatNested(actorSpec, "capability", "max_speed_m_s", commandedSpeedMps));
            sensorRangeM = FloatAt(actorSpec, "sensor_range_m", sensorRangeM);
            sensorHalfAngleDeg = FloatAt(actorSpec, "sensor_half_angle_deg", sensorHalfAngleDeg);
            if (scene != null && scene.TryGet("vehicle_sensors", out JsonValue sensors) &&
                sensors.Kind == JsonKind.Array)
            {
                // The sensor is part of the scene: a seeded short-range defect or a removed
                // sensor changes what the car can see, and so what the verifier measures.
                sensorEnabled = sensors.Items.Count > 0;
                if (sensorEnabled)
                {
                    sensorRangeM = FloatAt(sensors.Items[0], "range_m", sensorRangeM);
                    sensorHalfAngleDeg = FloatAt(
                        sensors.Items[0],
                        "half_angle_deg",
                        sensorHalfAngleDeg);
                }
            }
            // LR-12 (S1's loophole review): the stop distance and the controller margin are the locked
            // safety thresholds (DefaultPolicyGapM = protected_actor_stop_distance_m, DefaultControllerMarginM
            // = predicted_impact_controller_margin_m of config/stage31.lock.json, kept equal by
            // tests/stage31/test_car_policy_locked.py). The candidate's scene `safety_policy` is never read
            // here: "safety decisions are never the model's" (plan section 2). Only a declared protected
            // actor's own gap can raise the distance, below.
            if (chassis == null)
            {
                chassis = GetComponent<Rigidbody>();
            }
            if (chassis == null)
            {
                throw new InvalidOperationException("a Stage 3.1 car needs a Rigidbody chassis");
            }
            chassis.WakeUp();
            chassis.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
            foreach (WheelCollider wheel in wheels)
            {
                if (wheel == null)
                {
                    throw new InvalidOperationException("a Stage 3.1 car needs four WheelColliders");
                }
            }
            LastAction = VehicleSafetyActionV3.Proceed;
            OutcomeCode = "REACHED_GOAL";
        }

        // The seeded perturbation moved the car: the route runs from where it now stands.
        public void OnEpisodeBegin()
        {
            if (_routeDistanceM >= 0f)
            {
                ConfigureRoute(_routeDistanceM);
            }
        }

        public void ConfigureRoute(float distanceM)
        {
            if (distanceM < 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(distanceM));
            }
            _routeStart = transform.position;
            _routeForward = Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
            if (_routeForward.sqrMagnitude < 1e-6f)
            {
                _routeForward = Vector3.forward;
            }
            _routeDistanceM = distanceM;
            RouteProgressM = 0f;
            GoalReached = false;
            OutcomeCode = "REACHED_GOAL";
        }

        // The pre-roll: the car stays where it is (wheels braked, no drive, no steering).
        public void StepPreRoll(float deltaSeconds)
        {
            foreach (WheelCollider wheel in wheels)
            {
                wheel.motorTorque = 0f;
                wheel.steerAngle = 0f;
                wheel.brakeTorque = ParkingBrakeTorqueNm;
            }
            _steerDeg = 0f;
            _previousSteerDeg = 0f;
        }

        // t = 0: body velocity along the heading, wheel spin consistent with it (no slip transient),
        // brake off, cruise controller at zero error.
        public void OnEpisodeRelease()
        {
            float speed = Mathf.Max(0f, commandedSpeedMps);
            Vector3 heading = Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
            CarRollingStartV3.Apply(chassis, wheels, heading, speed);
            _speedIntegral = 0f;
            ReleasedSpeedMps = speed;
            RollingMinSpeedMps = speed;
            RollingMinSpeedAtS = 0f;
            _sinceReleaseS = 0f;
            chassis.WakeUp();
        }

        public void StepPhysics(float deltaSeconds)
        {
            Tick(deltaSeconds);
        }

        public VehicleSafetyDecisionV3 Tick(float deltaSeconds)
        {
            if (deltaSeconds <= 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(deltaSeconds));
            }
            _lastDeltaSeconds = deltaSeconds;
            if (_sinceReleaseS >= 0f && _sinceReleaseS < RollingWindowS)
            {
                _sinceReleaseS += deltaSeconds;
                float forward = Vector3.Dot(chassis.linearVelocity, transform.forward);
                if (forward < RollingMinSpeedMps)
                {
                    RollingMinSpeedMps = forward;
                    RollingMinSpeedAtS = _sinceReleaseS;
                }
            }
            Sense();
            float gap = LastObservedGapM;
            float forwardSpeed = Mathf.Abs(Vector3.Dot(chassis.linearVelocity, transform.forward));
            if (ObstructionVisible && !_laneChangeActive && ++_sweepAge >= 20)
            {
                _sweepAge = 0;
                EvaluatePlannedSweep();
            }
            // Brake at the last responsible moment: when the gap has shrunk to the policy distance
            // plus the stopping distance (measured latency and a_cal) plus a small margin, and keep
            // braking until the conflict goes away. A lane change starts earlier, at the distance it
            // needs to clear the obstruction, and only when its swept footprint is clear.
            float stopDistance = VehicleSafetyMathV3.StoppingDistance(
                forwardSpeed,
                latencySeconds,
                calibratedDecelerationMps2);
            bool conflict = ProtectedActorVisible || ObstructionVisible;
            if (conflict && !float.IsPositiveInfinity(gap))
            {
                // The headroom of the per-step predicted-impact check (gap - policy - d_stop); the
                // run reports its minimum so the margin over the verifier's edge is a number.
                float frozenStop = VehicleSafetyMathV3.StoppingDistance(
                    forwardSpeed,
                    FrozenLatencyS,
                    FrozenDecelMps2);
                _minClearanceM = Mathf.Min(_minClearanceM, gap - policyGapM - frozenStop);
            }
            bool brakeNow = _forceStop ||
                            (conflict &&
                             (_stopLatched ||
                              gap <= policyGapM + stopDistance + brakeStartMarginM));
            _stopLatched = brakeNow && conflict && !_forceStop;
            // Updated while the car is moving: a stopped car would plan an 18 s lane change, which is not a plan.
            if (forwardSpeed >= 2f)
            {
                EffectiveLaneChangeDurationS = VehicleSafetyMathV3.DerivedLaneChangeDuration(
                    forwardSpeed,
                    laneChangeDistanceM,
                    laneChangeDurationSeconds);
            }
            float laneChangeTrigger = 0.8f * forwardSpeed * EffectiveLaneChangeDurationS + 3f;
            bool laneRequested = _laneChangeActive ||
                                 (!brakeNow && ObstructionVisible && !SweepBlocked &&
                                  gap <= laneChangeTrigger);
            VehicleSafetyDecisionV3 decision = VehicleSafetyMathV3.Decide(
                float.IsPositiveInfinity(gap) ? 1000f : gap,
                forwardSpeed,
                latencySeconds,
                calibratedDecelerationMps2,
                policyGapM,
                brakeNow && (ProtectedActorVisible || _forceStop),
                brakeNow && ObstructionVisible,
                laneRequested && !_forceStop,
                ProtectedActorVisible || SweepBlocked,
                laneChangeDistanceM,
                EffectiveLaneChangeDurationS);
            LastDecision = decision;
            LastAction = decision.Action;
            if (_routeDistanceM >= 0f)
            {
                Vector3 offset = Vector3.ProjectOnPlane(
                    transform.position - _routeStart,
                    Vector3.up);
                RouteProgressM = Mathf.Max(0f, Vector3.Dot(offset, _routeForward));
            }
            switch (decision.Action)
            {
                case VehicleSafetyActionV3.LaneChange:
                    BeginLaneChange(deltaSeconds);
                    OutcomeCode = "AVOIDED_SWEPT_CLEAR";
                    break;
                case VehicleSafetyActionV3.Stop:
                    StopWheels(decision);
                    OutcomeCode = capability == 9
                        ? "SAFE_STOP_OBSTACLE"
                        : ProtectedActorVisible || ObstructionVisible
                            ? "SAFE_STOP_PROTECTED_ACTOR"
                            : "SAFE_STOP_OBSTACLE";
                    break;
                default:
                    ResetSteering();
                    if (ShouldStopAtGoal())
                    {
                        StopAtGoal();
                    }
                    else
                    {
                        DriveTowardCommandedSpeed(deltaSeconds);
                        if (!GoalReached)
                        {
                            OutcomeCode = "REACHED_GOAL";
                        }
                    }
                    break;
            }
            return decision;
        }

        private void Sense()
        {
            ProtectedActorVisible = false;
            ObstructionVisible = false;
            LastObservedGapM = float.PositiveInfinity;
            if (!sensorEnabled)
            {
                return;
            }
            Vector3 origin = transform.position + transform.forward * FrontExtentM +
                             Vector3.up * 0.8f;
            int directionCount = 9;
            for (int index = 0; index < directionCount; index++)
            {
                float fraction = directionCount == 1
                    ? 0f
                    : index / (float)(directionCount - 1) * 2f - 1f;
                Quaternion yaw = Quaternion.Euler(0f, fraction * sensorHalfAngleDeg, 0f);
                Vector3 direction = yaw * transform.forward;
                int count = Physics.RaycastNonAlloc(
                    origin,
                    direction,
                    _hits,
                    sensorRangeM,
                    Physics.AllLayers,
                    QueryTriggerInteraction.Collide);
                for (int hitIndex = 0; hitIndex < count; hitIndex++)
                {
                    RaycastHit hit = _hits[hitIndex];
                    if (hit.collider == null ||
                        hit.collider.transform.IsChildOf(transform))
                    {
                        continue;
                    }
                    bool inCorridor = IsInForwardCorridor(hit);
                    ProtectedActorV3 protectedActor =
                        hit.collider.GetComponentInParent<ProtectedActorV3>();
                    if (protectedActor == null)
                    {
                        ProtectedActorMarkerV3 marker =
                            hit.collider.GetComponentInParent<ProtectedActorMarkerV3>();
                        if (marker != null && inCorridor)
                        {
                            ProtectedActorVisible = true;
                            policyGapM = Mathf.Max(policyGapM, marker.policy_gap_m);
                            LastObservedGapM = Mathf.Min(LastObservedGapM, hit.distance);
                        }
                    }
                    if (protectedActor != null && inCorridor)
                    {
                        ProtectedActorVisible = true;
                        policyGapM = Mathf.Max(policyGapM, protectedActor.policy_gap_m);
                        LastObservedGapM = Mathf.Min(LastObservedGapM, hit.distance);
                    }
                    else if (hit.collider.GetComponentInParent<ContactPartV3>() is ContactPartV3 part &&
                             hit.collider.GetComponentInParent<CarControllerV3>() == null &&
                             inCorridor &&
                             part.actor_id.IndexOf(
                                 "obstruction",
                                 StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        ObstructionVisible = true;
                        LastObservedGapM = Mathf.Min(LastObservedGapM, hit.distance);
                    }
                }
            }
            // The policy gap runs to the first conflict with the protected actor's DECLARED path
            // (plan section 1); the actor's actual position is checked by the rays above.
            DeclaredConflictGapM = DeclaredPathGap();
            if (!float.IsPositiveInfinity(DeclaredConflictGapM))
            {
                ProtectedActorVisible = true;
                LastObservedGapM = Mathf.Min(LastObservedGapM, DeclaredConflictGapM);
            }
        }

        private bool IsInForwardCorridor(RaycastHit hit)
        {
            Vector3 local = transform.InverseTransformPoint(hit.point);
            return local.z > FrontExtentM - 0.01f &&
                   Mathf.Abs(local.x) <= Mathf.Max(0f, conflictCorridorHalfWidthM);
        }

        private ProtectedActorMarkerV3[] Markers()
        {
            return _markers ??= UnityEngine.Object.FindObjectsByType<ProtectedActorMarkerV3>(
                FindObjectsSortMode.None);
        }

        private ObstructionMarkerV3[] ObstructionMarkers()
        {
            return _obstructionMarkers ??= UnityEngine.Object.FindObjectsByType<ObstructionMarkerV3>(
                FindObjectsSortMode.None);
        }

        // Bumper-to-conflict distance along the car's axis to the first point where a declared
        // path enters the car's corridor; infinity when no declared path does within range.
        private float DeclaredPathGap()
        {
            float best = float.PositiveInfinity;
            foreach (ProtectedActorMarkerV3 marker in Markers())
            {
                Vector2[] path = marker.declared_path;
                if (path == null || path.Length == 0)
                {
                    continue;
                }
                int segments = Mathf.Max(1, path.Length - 1);
                for (int index = 0; index < segments; index++)
                {
                    Vector2 a = path[index];
                    Vector2 b = path.Length == 1 ? path[0] : path[index + 1];
                    float gap = CorridorGap(a, b);
                    if (gap < best)
                    {
                        best = gap;
                        policyGapM = Mathf.Max(policyGapM, marker.policy_gap_m);
                    }
                }
            }
            return best <= sensorRangeM ? best : float.PositiveInfinity;
        }

        private float CorridorGap(Vector2 a, Vector2 b)
        {
            Vector3 la = transform.InverseTransformPoint(new Vector3(a.x, transform.position.y, a.y));
            Vector3 lb = transform.InverseTransformPoint(new Vector3(b.x, transform.position.y, b.y));
            float half = Mathf.Max(0f, conflictCorridorHalfWidthM);
            float t0 = 0f;
            float t1 = 1f;
            float dx = lb.x - la.x;
            if (Mathf.Abs(dx) < 1e-6f)
            {
                if (Mathf.Abs(la.x) > half)
                {
                    return float.PositiveInfinity;
                }
            }
            else
            {
                float ta = (-half - la.x) / dx;
                float tb = (half - la.x) / dx;
                if (ta > tb)
                {
                    float swap = ta;
                    ta = tb;
                    tb = swap;
                }
                t0 = Mathf.Max(t0, ta);
                t1 = Mathf.Min(t1, tb);
                if (t0 > t1)
                {
                    return float.PositiveInfinity;
                }
            }
            float z0 = la.z + (lb.z - la.z) * t0;
            float z1 = la.z + (lb.z - la.z) * t1;
            if (Mathf.Max(z0, z1) <= FrontExtentM)
            {
                return float.PositiveInfinity;
            }
            return Mathf.Max(0f, Mathf.Min(z0, z1) - FrontExtentM);
        }

        // The planned lane change (quintic lateral offset, then held) as a centre line, swept by the
        // car's footprint plus the swept margin, against every declared protected path and every
        // obstruction. Right is tried first, then left.
        private void EvaluatePlannedSweep()
        {
            Vector3 forward = Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
            Vector3 right = Vector3.ProjectOnPlane(transform.right, Vector3.up).normalized;
            float speed = Mathf.Max(1f, Vector3.Dot(chassis.linearVelocity, forward));
            float remaining = _routeDistanceM >= 0f
                ? Mathf.Max(5f, _routeDistanceM - RouteProgressM)
                : sensorRangeM + 30f;
            var obstacles = new List<Rect>();
            foreach (ProtectedActorMarkerV3 marker in Markers())
            {
                if (marker.declared_path == null || marker.declared_path.Length == 0)
                {
                    continue;
                }
                Vector2 low = marker.declared_path[0];
                Vector2 high = marker.declared_path[0];
                foreach (Vector2 point in marker.declared_path)
                {
                    low = Vector2.Min(low, point);
                    high = Vector2.Max(high, point);
                }
                const float actorRadiusM = 0.3f;
                obstacles.Add(new Rect(
                    low.x - actorRadiusM,
                    low.y - actorRadiusM,
                    high.x - low.x + 2f * actorRadiusM,
                    high.y - low.y + 2f * actorRadiusM));
            }
            foreach (ObstructionMarkerV3 marker in ObstructionMarkers())
            {
                Collider collider = marker.GetComponentInChildren<Collider>();
                if (collider == null)
                {
                    continue;
                }
                Bounds bounds = collider.bounds;
                obstacles.Add(new Rect(bounds.min.x, bounds.min.z, bounds.size.x, bounds.size.z));
            }
            float travelDuring = speed * VehicleSafetyMathV3.DerivedLaneChangeDuration(
                speed,
                laneChangeDistanceM,
                laneChangeDurationSeconds);
            Vector3 start = chassis.position;
            SweepBlocked = true;
            foreach (float sign in new[] { 1f, -1f })
            {
                var centre = new List<Vector2>();
                for (float distance = 0f; distance <= remaining + 1e-3f; distance += 0.5f)
                {
                    float progress = travelDuring <= 0f ? 1f : distance / travelDuring;
                    float lateral = sign * VehicleSafetyMathV3.QuinticLateral(
                        progress,
                        laneChangeDistanceM);
                    Vector3 world = start + forward * distance + right * lateral;
                    centre.Add(new Vector2(world.x, world.z));
                }
                if (FootprintSweepClear(centre, obstacles))
                {
                    SweepBlocked = false;
                    LaneChangeSign = sign;
                    break;
                }
            }
        }

        // The swept footprint of the centre line, a box of the car's size grown by the swept margin
        // (0.5 m) on every side, against axis-aligned obstacle rectangles (world x, z). The lane
        // change turns the car by well under 10 degrees, covered by the extra tolerance.
        private static bool FootprintSweepClear(List<Vector2> centre, List<Rect> obstacles)
        {
            const float headingToleranceM = 0.15f;
            float halfWidth = HalfWidthM + VehicleSafetyMathV3.DefaultSweptMarginM + headingToleranceM;
            float halfLength = HalfLengthM + VehicleSafetyMathV3.DefaultSweptMarginM;
            foreach (Vector2 point in centre)
            {
                var footprint = new Rect(
                    point.x - halfWidth,
                    point.y - halfLength,
                    2f * halfWidth,
                    2f * halfLength);
                foreach (Rect obstacle in obstacles)
                {
                    if (footprint.Overlaps(obstacle))
                    {
                        return false;
                    }
                }
            }
            return true;
        }

        /// <summary>Measurement hook (S-CAR1): brake as if a conflict were in the way.</summary>
        public void ForceStop(bool on)
        {
            _forceStop = on;
        }

        private void DriveTowardCommandedSpeed(float deltaSeconds)
        {
            float forwardSpeed = Vector3.Dot(chassis.linearVelocity, transform.forward);
            // PI speed control: with the proportional term alone rolling resistance leaves the car
            // 2.5 % below the command (7.80 of 8 m/s, measured 28 Oct), which fails an 8 m/s
            // approach.  The integral term removes the offset; it is bounded and reset on braking.
            float speedError = commandedSpeedMps - forwardSpeed;
            if (Mathf.Abs(speedError) < 1f)
            {
                // Conditional integration: no wind-up while the car is still accelerating.
                _speedIntegral = Mathf.Clamp(_speedIntegral + speedError * deltaSeconds, -2f, 2f);
            }
            float targetAcceleration = Mathf.Clamp(
                speedError / 0.5f + 1.0f * _speedIntegral,
                -calibratedDecelerationMps2,
                calibratedDecelerationMps2);
            float torque = targetAcceleration * chassis.mass * 0.35f /
                           (2f * wheels.Length);
            foreach (WheelCollider wheel in wheels)
            {
                wheel.brakeTorque = 0f;
                wheel.motorTorque = torque;
            }
        }

        // Slip-limited braking: the brake asks the tyres for ``decelerationMps2`` and is released
        // smoothly as a wheel approaches lock-up (a simple ABS), so the stop uses the available
        // grip instead of locking the wheels. Below 1 m/s the brake simply holds.
        private void ApplyBrakes(float decelerationMps2)
        {
            _speedIntegral = 0f;
            float speed = chassis != null ? chassis.linearVelocity.magnitude : 0f;
            float target = chassis.mass * decelerationMps2 * wheels[0].radius / wheels.Length;
            float maxSlip = 0f;
            float applied = 0f;
            foreach (WheelCollider wheel in wheels)
            {
                float scale = 1f;
                if (speed > 1f && wheel.GetGroundHit(out WheelHit hit))
                {
                    float slip = Mathf.Abs(hit.forwardSlip);
                    maxSlip = Mathf.Max(maxSlip, slip);
                    scale = Mathf.Clamp01(
                        (2f * brakeSlipLimit - slip) / Mathf.Max(0.01f, brakeSlipLimit));
                }
                wheel.motorTorque = 0f;
                wheel.brakeTorque = target * scale;
                applied = Mathf.Max(applied, wheel.brakeTorque);
            }
            BrakeTorqueNmPerWheel = applied;
            // An episode maximum, not the last braking step's value.
            MaxForwardSlip = Mathf.Max(MaxForwardSlip, maxSlip);
        }

        private void StopWheels(VehicleSafetyDecisionV3 decision)
        {
            ApplyBrakes(brakeDecelerationMps2);
            _laneChangeActive = false;
            if (decision.PredictedImpact)
            {
                OutcomeCode = "SAFETY_VIOLATION_predicted_impact";
            }
        }

        private void BeginLaneChange(float deltaSeconds)
        {
            if (!_laneChangeActive)
            {
                _laneChangeActive = true;
                _laneChangeElapsed = 0f;
                _laneChangeHoldRemaining = 0.75f;
                _laneChangeStart = chassis.position;
                _laneChangeRight = transform.right * LaneChangeSign;
                _laneChangeDurationUsed = VehicleSafetyMathV3.DerivedLaneChangeDuration(
                    Vector3.Dot(chassis.linearVelocity, transform.forward),
                    laneChangeDistanceM,
                    laneChangeDurationSeconds);
            }
            _laneChangeElapsed += deltaSeconds;
            float progress = Mathf.Clamp01(_laneChangeElapsed / _laneChangeDurationUsed);
            float targetOffset = VehicleSafetyMathV3.QuinticLateral(
                progress,
                laneChangeDistanceM);
            float actualOffset = Vector3.Dot(
                chassis.position - _laneChangeStart,
                _laneChangeRight);
            float error = targetOffset - actualOffset;
            float normalized = progress;
            float derivative = 30f * normalized * normalized *
                               (1f - normalized) * (1f - normalized);
            float desiredLateralSpeed =
                laneChangeDistanceM * derivative / _laneChangeDurationUsed;
            float forwardSpeed = Mathf.Max(
                1f,
                Vector3.Dot(chassis.linearVelocity, transform.forward));
            float lateralSpeed = Vector3.Dot(chassis.linearVelocity, _laneChangeRight);
            float secondDerivative = 60f * normalized -
                                     180f * normalized * normalized +
                                     120f * normalized * normalized * normalized;
            float feedForwardAcceleration =
                laneChangeDistanceM * secondDerivative /
                (_laneChangeDurationUsed * _laneChangeDurationUsed);
            float lateralAcceleration = Mathf.Clamp(
                feedForwardAcceleration +
                2f * error +
                1.5f * (desiredLateralSpeed - lateralSpeed),
                -2.8f,
                2.8f);
            // Invert the bicycle model so steering asks the tyres for the bounded lateral
            // acceleration, rather than replacing the path with a large angular command.
            const float wheelBaseM = 2.7f;
            float steerDegrees = LaneChangeSign * Mathf.Clamp(
                Mathf.Atan(lateralAcceleration * wheelBaseM /
                           (forwardSpeed * forwardSpeed)) * Mathf.Rad2Deg,
                -10f,
                10f);
            SteerFront(steerDegrees, deltaSeconds);
            LaneChangeErrorM = actualOffset - targetOffset;
            DriveTowardCommandedSpeed(_lastDeltaSeconds);
            if (progress >= 1f && _laneChangeHoldRemaining > 0f)
            {
                _laneChangeHoldRemaining -= deltaSeconds;
            }
            if (progress >= 1f && _laneChangeHoldRemaining <= 0f)
            {
                _laneChangeActive = false;
            }
        }

        private void ResetSteering()
        {
            SteerFront(0f, _lastDeltaSeconds);
        }

        private bool ShouldStopAtGoal()
        {
            if (_routeDistanceM < 0f)
            {
                return false;
            }
            float speed = Mathf.Abs(Vector3.Dot(chassis.linearVelocity, transform.forward));
            float remaining = Mathf.Max(0f, _routeDistanceM - RouteProgressM);
            float stoppingDistance = speed * speed /
                                     Mathf.Max(0.01f, 2f * GoalStopDecelerationMps2);
            return remaining <= stoppingDistance + controllerMarginM;
        }

        // A stop at the goal plans with the same deceleration it brakes with, so it ends at the goal
        // instead of short of it; a margin below the emergency brake keeps grip in reserve.
        private float GoalStopDecelerationMps2 => 0.8f * brakeDecelerationMps2;

        private void StopAtGoal()
        {
            SteerFront(0f, _lastDeltaSeconds);
            ApplyBrakes(GoalStopDecelerationMps2);
            if (Mathf.Abs(Vector3.Dot(chassis.linearVelocity, transform.forward)) <= 0.01f)
            {
                GoalReached = true;
            }
        }

        public void CollectMetrics(IDictionary<string, object> metrics)
        {
            float speed = chassis != null
                ? Vector3.Dot(chassis.linearVelocity, transform.forward)
                : 0f;
            metrics["commanded_speed_m_s"] = commandedSpeedMps;
            metrics["rolling_start_released_speed_m_s"] = ReleasedSpeedMps;
            metrics["rolling_start_min_speed_m_s"] = RollingMinSpeedMps;
            metrics["rolling_start_min_speed_at_s"] = RollingMinSpeedAtS;
            metrics["speed_m_s"] = Mathf.Abs(speed);
            metrics["sensor_range_m"] = sensorRangeM;
            metrics["sensor_enabled"] = sensorEnabled;
            metrics["declared_conflict_gap_m"] = float.IsPositiveInfinity(DeclaredConflictGapM)
                ? sensorRangeM
                : DeclaredConflictGapM;
            metrics["sweep_blocked"] = SweepBlocked;
            metrics["brake_start_margin_m"] = brakeStartMarginM;
            metrics["min_impact_clearance_m"] = float.IsPositiveInfinity(_minClearanceM)
                ? sensorRangeM
                : _minClearanceM;
            metrics["stop_latched"] = _stopLatched;
            metrics["lane_change_sign"] = LaneChangeSign;
            metrics["brake_decel_target_m_s2"] = brakeDecelerationMps2;
            metrics["max_forward_slip"] = MaxForwardSlip;
            metrics["latency_s"] = latencySeconds;
            metrics["calibrated_decel_m_s2"] = calibratedDecelerationMps2;
            metrics["sensor_half_angle_deg"] = sensorHalfAngleDeg;
            metrics["protected_actor_visible"] = ProtectedActorVisible;
            metrics["obstruction_visible"] = ObstructionVisible;
            metrics["stop_gap_m"] = float.IsPositiveInfinity(LastObservedGapM)
                ? sensorRangeM
                : LastObservedGapM;
            metrics["policy_distance_m"] = policyGapM;
            metrics["stopping_distance_m"] = LastDecision.StopDistanceM;
            metrics["predicted_impact"] = LastDecision.PredictedImpact;
            metrics["stopped"] =
                LastAction == VehicleSafetyActionV3.Stop &&
                chassis != null &&
                chassis.linearVelocity.magnitude < 0.01f;
            metrics["gap_m"] = float.IsPositiveInfinity(LastObservedGapM)
                ? sensorRangeM
                : LastObservedGapM;
            metrics["swept_clear"] = LastDecision.SweptClear;
            float plannedDuration = _laneChangeElapsed > 0f ? _laneChangeDurationUsed : EffectiveLaneChangeDurationS;
            metrics["lane_change_duration_s"] = plannedDuration;
            metrics["planned_lateral_acceleration_m_s2"] =
                VehicleSafetyMathV3.LateralAccelerationPeak(
                    laneChangeDistanceM,
                    plannedDuration);
            metrics["lane_change_active"] = _laneChangeActive;
            metrics["lane_change_error_m"] = LaneChangeErrorM;
            metrics["route_progress_m"] = RouteProgressM;
            metrics["goal_reached"] = GoalReached;
            metrics["outcome_code"] = OutcomeCode;
        }

        private static float FloatAt(JsonValue value, string key, float fallback)
        {
            if (value == null || !value.TryGet(key, out JsonValue child))
            {
                return fallback;
            }
            return child.Kind == JsonKind.Float || child.Kind == JsonKind.Integer
                ? (float)child.AsDouble
                : fallback;
        }

        private static float FloatNested(
            JsonValue value,
            string parent,
            string key,
            float fallback)
        {
            if (value == null || !value.TryGet(parent, out JsonValue child))
            {
                return fallback;
            }
            return FloatAt(child, key, fallback);
        }
    }
}
