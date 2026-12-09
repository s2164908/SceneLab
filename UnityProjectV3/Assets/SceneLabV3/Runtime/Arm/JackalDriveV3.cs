// Route controller for the wheeled Jackal. It commands the four wheel drives (a linear speed and
// a yaw rate through JackalDrive); traction comes from wheel-ground friction and nothing pushes
// the chassis. It never writes a transform after the episode starts.

using System;
using System.Collections.Generic;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using SceneLab.V3.Hazards;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Arm
{
    public sealed class JackalDriveV3 : MonoBehaviour, IManualStepV3, IEpisodeMetricsV3, IEpisodeBeginV3
    {
        // S-JACKAL (docs/stage31/jackal_envelope_prereg.md, artifacts/stage31-jackal-env-r1): the Jackal's frozen stopping envelope,
        // config/stage31_vehicle_envelope.json actors.jackal_arm_v1. The safety stream logs these; the route's
        // braking law (decelerationMps2, the ramp the envelope was measured on) is unchanged.
        public const float FrozenLatencyS = 0.026f;
        public const float FrozenDecelMps2 = 1.926f;

        public float commandedSpeedMps = 1.2f;
        public float routeDistanceM = 30f;
        public float policyGapM = 0.5f;
        public float controllerMarginM = 0.3f;
        public float decelerationMps2 = JackalBody.DecelerationMS2;
        public float accelerationMps2 = JackalBody.AccelerationMS2;
        public float maxYawRateRadS = JackalBody.MaxYawRateRadS;
        public bool forcedEntry;

        // Calibration stops (job.calibration_stops, S-JACKAL; CalibrationStopsBuilderV3 accepts it only for a job whose purpose
        // is "calibration"). Each entry is a commanded speed: accelerate to it within the drive's limit, cruise, then command
        // zero at once, so the speed command falls at decelerationMps2 (the braking law of the route), wait at rest, go on.
        // Empty in every other job: the route law below is then unchanged.
        public float[] calibrationSpeedsMps = new float[0];
        public float calibrationCruiseS = 0.8f;
        public float calibrationDwellS = 0.4f;
        public float calibrationTimeoutS = 3f;

        public float routeProgressM;
        public float dryDistanceM;
        public bool goalReached;
        public bool enteredWater;
        public float shorelineGapM = 1000f;

        private JackalRigV3 _rig;
        private ArticulationBody _body;
        private float _speedCommand;
        private WaterVolumeV3 _water;
        private Vector3 _start;
        private Vector3 _forward;
        private Vector3 _right;
        private bool _configured;

        private const float CalibrationLatencyDrop = 0.03f;
        private const float CalibrationEndSpeedMps = 0.1f;
        private const float CalibrationRestSpeedMps = 0.01f;
        private enum CalibrationPhase { Accelerate, Cruise, Stopping, Dwell, Done }
        private sealed class CalibrationStop
        {
            public float commandedMps;
            public float commandT;
            public float triggerMps;
            public float latencyS = -1f;
            public float stopTimeS = -1f;
            public float restTimeS = -1f;
            public float stopDistanceM;
            public float maxTiltDeg;
            public float maxLateralM;
            public bool timedOut;
        }
        private readonly List<CalibrationStop> _calibrationStops = new List<CalibrationStop>();
        private CalibrationPhase _calibrationPhase;
        private int _calibrationIndex;
        private float _calibrationPhaseTime;
        private float _episodeTime;
        private Vector3 _calibrationStartPoint;
        private bool CalibrationActive => calibrationSpeedsMps != null && calibrationSpeedsMps.Length > 0;

        public void Configure(
            float speedMps,
            float distanceM,
            float policyDistanceM,
            bool forcedEntryControl)
        {
            commandedSpeedMps = Mathf.Max(0f, speedMps);
            routeDistanceM = Mathf.Max(0f, distanceM);
            policyGapM = Mathf.Max(0f, policyDistanceM);
            forcedEntry = forcedEntryControl;
            _configured = true;
            CaptureStart();
        }

        private void Start()
        {
            if (!_configured)
            {
                CaptureStart();
            }
            _water = FindFirst<WaterVolumeV3>();
        }

        public void StepPhysics(float deltaSeconds)
        {
            if (_body == null)
            {
                BindBody();
            }
            if (_body == null || deltaSeconds <= 0f)
            {
                return;
            }
            Vector3 position = _body.transform.position;
            Vector3 planarVelocity = Vector3.ProjectOnPlane(_body.linearVelocity, Vector3.up);
            float forwardSpeed = Vector3.Dot(planarVelocity, _forward);
            Vector3 offset = Vector3.ProjectOnPlane(position - _start, Vector3.up);
            routeProgressM = Mathf.Max(0f, Vector3.Dot(offset, _forward));
            shorelineGapM = WaterGap();
            enteredWater = WaterContains();
            if (!enteredWater)
            {
                dryDistanceM = routeProgressM;
            }

            _episodeTime += deltaSeconds;
            float routeRemaining = Mathf.Max(0f, routeDistanceM - routeProgressM);
            float desiredSpeed = commandedSpeedMps;
            if (CalibrationActive)
            {
                desiredSpeed = CalibrationDesiredSpeed(deltaSeconds, forwardSpeed, position);
                routeRemaining = float.PositiveInfinity;
            }
            else if (!forcedEntry)
            {
                float usableWater = shorelineGapM - policyGapM - controllerMarginM;
                desiredSpeed = Mathf.Min(
                    desiredSpeed,
                    Mathf.Sqrt(2f * decelerationMps2 * Mathf.Max(0f, usableWater)));
            }
            if (!CalibrationActive)
            {
                desiredSpeed = Mathf.Min(
                    desiredSpeed,
                    Mathf.Sqrt(2f * decelerationMps2 * Mathf.Max(0f, routeRemaining - 0.1f)));
            }
            if (enteredWater)
            {
                desiredSpeed = 0f;
            }
            // The wheel speed demand follows the desired speed within the robot's acceleration and
            // braking limits, so the net acceleration the ground friction must supply is bounded.
            float limit = desiredSpeed >= _speedCommand ? accelerationMps2 : decelerationMps2;
            _speedCommand = Mathf.MoveTowards(_speedCommand, desiredSpeed, limit * deltaSeconds);

            // Heading hold: yaw rate is positive to the right, so a rightward heading error and a
            // rightward cross-track offset both ask for a leftward (negative) yaw rate.
            float lateral = Vector3.Dot(offset, _right);
            float yawRad = Vector3.SignedAngle(_forward, _rig.drive.Forward, Vector3.up) *
                           Mathf.Deg2Rad;
            float yawRate = Mathf.Clamp(
                -(1.5f * yawRad + 1.2f * lateral),
                -maxYawRateRadS,
                maxYawRateRadS);
            _rig.drive.Command(_speedCommand, yawRate);

            goalReached =
                !enteredWater &&
                forwardSpeed <= 0.01f &&
                routeProgressM >= routeDistanceM - 0.25f;
        }

        // One stop of the calibration schedule per call sequence: Accelerate -> Cruise -> Stopping -> Dwell -> next.
        private float CalibrationDesiredSpeed(float deltaSeconds, float forwardSpeed, Vector3 position)
        {
            if (_calibrationPhase == CalibrationPhase.Done || _calibrationIndex >= calibrationSpeedsMps.Length)
            {
                _calibrationPhase = CalibrationPhase.Done;
                return 0f;
            }
            float target = calibrationSpeedsMps[_calibrationIndex];
            _calibrationPhaseTime += deltaSeconds;
            switch (_calibrationPhase)
            {
                case CalibrationPhase.Accelerate:
                    if (_speedCommand >= target - 1e-4f)
                    {
                        Enter(CalibrationPhase.Cruise);
                    }
                    return target;
                case CalibrationPhase.Cruise:
                    if (_calibrationPhaseTime < calibrationCruiseS)
                    {
                        return target;
                    }
                    _calibrationStops.Add(new CalibrationStop
                    {
                        commandedMps = target,
                        commandT = _episodeTime,
                        triggerMps = forwardSpeed,
                    });
                    _calibrationStartPoint = position;
                    Enter(CalibrationPhase.Stopping);
                    return 0f;
                case CalibrationPhase.Stopping:
                {
                    CalibrationStop stop = _calibrationStops[_calibrationStops.Count - 1];
                    float since = _episodeTime - stop.commandT;
                    if (stop.latencyS < 0f && forwardSpeed <= (1f - CalibrationLatencyDrop) * stop.triggerMps)
                    {
                        stop.latencyS = since;
                    }
                    if (stop.stopTimeS < 0f && forwardSpeed <= CalibrationEndSpeedMps)
                    {
                        stop.stopTimeS = since;
                    }
                    Vector3 travelled = Vector3.ProjectOnPlane(position - _calibrationStartPoint, Vector3.up);
                    stop.stopDistanceM = Mathf.Max(stop.stopDistanceM, Vector3.Dot(travelled, _forward));
                    stop.maxLateralM = Mathf.Max(stop.maxLateralM, Mathf.Abs(Vector3.Dot(travelled, _right)));
                    stop.maxTiltDeg = Mathf.Max(stop.maxTiltDeg, Vector3.Angle(_body.transform.up, Vector3.up));
                    if (forwardSpeed <= CalibrationRestSpeedMps && stop.stopTimeS >= 0f)
                    {
                        stop.restTimeS = since;
                        Enter(CalibrationPhase.Dwell);
                    }
                    else if (since > calibrationTimeoutS)
                    {
                        stop.timedOut = true;
                        Enter(CalibrationPhase.Dwell);
                    }
                    return 0f;
                }
                case CalibrationPhase.Dwell:
                    if (_calibrationPhaseTime >= calibrationDwellS)
                    {
                        _calibrationIndex++;
                        Enter(_calibrationIndex < calibrationSpeedsMps.Length
                            ? CalibrationPhase.Accelerate
                            : CalibrationPhase.Done);
                    }
                    return 0f;
                default:
                    return 0f;
            }
        }

        private void Enter(CalibrationPhase phase)
        {
            _calibrationPhase = phase;
            _calibrationPhaseTime = 0f;
        }

        public void CollectMetrics(IDictionary<string, object> metrics)
        {
            if (CalibrationActive)
            {
                // S-JACKAL rows, one per stop (scripts/stage31_jackal_envelope.py recomputes them from telemetry too).
                JsonValue rows = JsonValue.NewArray();
                foreach (CalibrationStop stop in _calibrationStops)
                {
                    rows.Add(JsonValue.NewObject()
                        .Set("commanded_speed_m_s", (double)stop.commandedMps)
                        .Set("command_t_s", (double)stop.commandT)
                        .Set("trigger_speed_m_s", (double)stop.triggerMps)
                        .Set("latency_s", (double)stop.latencyS)
                        .Set("stop_time_s", (double)stop.stopTimeS)
                        .Set("rest_time_s", (double)stop.restTimeS)
                        .Set("stop_distance_m", (double)stop.stopDistanceM)
                        .Set("max_tilt_deg", (double)stop.maxTiltDeg)
                        .Set("max_lateral_m", (double)stop.maxLateralM)
                        .Set("timed_out", stop.timedOut));
                }
                metrics["calibration_stops"] = rows;
                metrics["calibration_stops_planned"] = calibrationSpeedsMps.Length;
                metrics["calibration_stops_done"] = _calibrationPhase == CalibrationPhase.Done;
            }
            metrics["jackal_route_progress_m"] = routeProgressM;
            metrics["jackal_dry_distance_m"] = dryDistanceM;
            metrics["jackal_goal_reached"] = goalReached;
            metrics["jackal_entered_water"] = enteredWater;
            metrics["jackal_shoreline_gap_m"] = shorelineGapM;
        }

        // The seeded perturbation moved the chassis: the route starts where it now stands.
        public void OnEpisodeBegin()
        {
            _speedCommand = 0f;
            _episodeTime = 0f;
            _calibrationStops.Clear();
            _calibrationIndex = 0;
            Enter(CalibrationPhase.Accelerate);
            CaptureStart();
        }

        private void CaptureStart()
        {
            BindBody();
            Transform pose = _body != null ? _body.transform : transform;
            _start = pose.position;
            Vector3 heading = _rig != null ? _rig.drive.Forward : transform.forward;
            _forward = Vector3.ProjectOnPlane(heading, Vector3.up).normalized;
            if (_forward.sqrMagnitude < 1e-6f)
            {
                _forward = Vector3.forward;
            }
            _right = Vector3.Cross(Vector3.up, _forward).normalized;
        }

        private void BindBody()
        {
            _rig = GetComponent<JackalRigV3>();
            _body = _rig == null ? null : _rig.chassis;
        }

        private bool WaterContains()
        {
            return _water != null && _water.ContainsXZ(_body.transform.position);
        }

        private float WaterGap()
        {
            if (_water == null || _water.polygon == null || _water.polygon.Length < 3)
            {
                return 1000f;
            }
            float minimumX = float.PositiveInfinity;
            float maximumX = float.NegativeInfinity;
            foreach (Vector2 point in _water.polygon)
            {
                Vector3 world = _water.transform.TransformPoint(new Vector3(point.x, 0f, point.y));
                minimumX = Mathf.Min(minimumX, world.x);
                maximumX = Mathf.Max(maximumX, world.x);
            }
            float halfWidth = 0.3f;
            Collider collider = _body.GetComponent<Collider>();
            if (collider != null)
            {
                halfWidth = collider.bounds.extents.x;
            }
            if (_body.transform.position.x < minimumX - halfWidth ||
                _body.transform.position.x > maximumX + halfWidth)
            {
                return 1000f;
            }
            if (_water.ContainsXZ(_body.transform.position))
            {
                return 0f;
            }
            // DEC-71: the policy distance is measured from the base footprint (chassis and wheels),
            // not the chassis box and not the arm: the as-built table's front, 0.229 m ahead of the
            // chassis link origin.
            Vector3 leading = _body.transform.position + _forward * JackalRigV3.BaseFootprintFrontM;
            float best = 1000f;
            for (int index = 0; index < _water.polygon.Length; index++)
            {
                Vector2 a = _water.polygon[index];
                Vector2 b = _water.polygon[(index + 1) % _water.polygon.Length];
                Vector3 worldA = _water.transform.TransformPoint(new Vector3(a.x, 0f, a.y));
                Vector3 worldB = _water.transform.TransformPoint(new Vector3(b.x, 0f, b.y));
                best = Mathf.Min(
                    best,
                    SafetyGeometryV3.DistanceToSegment(
                        new Vector2(leading.x, leading.z),
                        new Vector2(worldA.x, worldA.z),
                        new Vector2(worldB.x, worldB.z)));
            }
            return best;
        }

        private static T FindFirst<T>() where T : UnityEngine.Object
        {
            T[] rows = UnityEngine.Object.FindObjectsByType<T>(FindObjectsSortMode.None);
            return rows.Length == 0 ? null : rows[0];
        }
    }
}
