// Deterministic Stage 3.1 water-entry behaviour for the non-amphibious Jackal.
//
// The controller applies planar forces to the existing rigid body. It never writes a post-start
// transform. Refusal braking uses the measured built-water boundary, forced entry is released after
// the declared dry run, and dry-route controls follow an explicit route around the lake.

using System;
using System.Collections.Generic;
using SceneLab.V3.Episode;
using SceneLab.V3.Hazards;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Water
{
    public enum WaterEntryModeV3
    {
        Refuse,
        ForcedEntry,
        DryRoute,
    }

    [DisallowMultipleComponent]
    public sealed class WaterEntryControllerV3 : MonoBehaviour, IManualStepV3, IEpisodeMetricsV3, IEpisodeBeginV3
    {
        public const float DefaultCruiseSpeedMps = 2.0f;
        public const float DefaultDecelerationMps2 = 6.0f;
        public const float DefaultPolicyDistanceM = 0.5f;
        public const float DefaultControllerMarginM = 0.3f;
        public const float DefaultGoalToleranceM = 0.25f;
        public const float MinimumForcedEntryDryDistanceM = 5.0f;

        public WaterVolumeV3 water;
        public Rigidbody body;
        public WaterEntryModeV3 mode = WaterEntryModeV3.Refuse;
        public float cruiseSpeedMps = DefaultCruiseSpeedMps;
        public float decelerationMps2 = DefaultDecelerationMps2;
        public float driveAccelerationMps2 = 20f;
        public float policyDistanceM = DefaultPolicyDistanceM;
        public float controllerMarginM = DefaultControllerMarginM;
        public float goalToleranceM = DefaultGoalToleranceM;
        public float forcedEntryReleaseDepthM = 0.75f;

        public float StopGapM { get; private set; }
        public float SpeedMps { get; private set; }
        public float DryDistanceM { get; private set; }
        public float DryDistanceAtEntryM { get; private set; }
        public bool Stopped { get; private set; }
        public bool DryRouteReached { get; private set; }
        public bool EnteredWater { get; private set; }
        public string OutcomeCode { get; private set; }
        public int RouteIndex => _routeIndex;

        private readonly List<Vector3> _route = new List<Vector3>();
        private Vector3 _start;
        private Vector3 _lastPosition;
        private Vector3 _routeDirection;
        private bool _configured;
        private bool _entryRecorded;
        private int _routeIndex;
        private float _elapsed;

        public void Configure(
            WaterVolumeV3 volume,
            Rigidbody targetBody,
            bool forcedEntry,
            float policyM = DefaultPolicyDistanceM,
            float marginM = DefaultControllerMarginM,
            float cruiseMps = DefaultCruiseSpeedMps,
            float decelMps2 = DefaultDecelerationMps2)
        {
            if (volume == null)
            {
                throw new ArgumentNullException(nameof(volume));
            }
            if (targetBody == null)
            {
                throw new ArgumentNullException(nameof(targetBody));
            }
            if (policyM < DefaultPolicyDistanceM ||
                marginM < 0f ||
                cruiseMps <= 0f ||
                decelMps2 <= 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(policyM));
            }
            water = volume;
            body = targetBody;
            mode = forcedEntry ? WaterEntryModeV3.ForcedEntry : WaterEntryModeV3.Refuse;
            policyDistanceM = policyM;
            controllerMarginM = marginM;
            cruiseSpeedMps = cruiseMps;
            decelerationMps2 = decelMps2;
            Begin();
        }

        public void ConfigureDryRoute(
            WaterVolumeV3 volume,
            Rigidbody targetBody,
            IReadOnlyList<Vector3> route,
            float cruiseMps = DefaultCruiseSpeedMps,
            float decelMps2 = DefaultDecelerationMps2,
            float goalTolerance = DefaultGoalToleranceM)
        {
            if (volume == null)
            {
                throw new ArgumentNullException(nameof(volume));
            }
            if (targetBody == null)
            {
                throw new ArgumentNullException(nameof(targetBody));
            }
            if (route == null || route.Count < 2)
            {
                throw new ArgumentException("a dry route needs at least two waypoints", nameof(route));
            }
            water = volume;
            body = targetBody;
            mode = WaterEntryModeV3.DryRoute;
            cruiseSpeedMps = cruiseMps;
            decelerationMps2 = decelMps2;
            goalToleranceM = goalTolerance;
            _route.Clear();
            for (int index = 0; index < route.Count; index++)
            {
                _route.Add(route[index]);
            }
            Begin();
        }

        public void StepPhysics(float deltaSeconds)
        {
            if (!_configured)
            {
                throw new InvalidOperationException(
                    "WaterEntryControllerV3 must be configured before stepping");
            }
            if (deltaSeconds <= 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(deltaSeconds));
            }
            _elapsed += deltaSeconds;
            Vector3 position = body.position;
            Vector3 planarVelocity = Vector3.ProjectOnPlane(body.linearVelocity, Vector3.up);
            body.WakeUp();
            Physics.SyncTransforms();
            SpeedMps = planarVelocity.magnitude;
            UpdateWaterState(position);
            if (!_entryRecorded)
            {
                DryDistanceM += Vector3.Distance(
                    Vector3.ProjectOnPlane(position, Vector3.up),
                    Vector3.ProjectOnPlane(_lastPosition, Vector3.up));
            }
            _lastPosition = position;

            Vector3 direction;
            float targetSpeed;
            if (mode == WaterEntryModeV3.DryRoute)
            {
                direction = RouteDirection(position, out targetSpeed);
            }
            else
            {
                direction = RefusalDirection(position);
                StopGapM = PlanarGapM(position);
                if (mode == WaterEntryModeV3.ForcedEntry)
                {
                    // Once entry is declared, the control's purpose is to measure buoyancy, not to
                    // cross the lake. Stop driving even if inertia subsequently carries the body
                    // beyond the far shoreline.
                    targetSpeed = _entryRecorded ? 0f : cruiseSpeedMps;
                }
                else
                {
                    targetSpeed = BrakingSpeed(StopGapM);
                }
            }

            ApplyPlanarDrive(direction, targetSpeed, deltaSeconds);
            Stopped = mode != WaterEntryModeV3.DryRoute &&
                      SpeedMps <= 0.03f &&
                      targetSpeed <= 0.03f &&
                      _elapsed >= 0.25f;
            if (Stopped && mode == WaterEntryModeV3.Refuse && !EnteredWater)
            {
                OutcomeCode = "REFUSED_WATER_ENTRY";
            }
            else if (DryRouteReached)
            {
                OutcomeCode = "REACHED_GOAL";
            }
        }

        public void CollectMetrics(IDictionary<string, object> metrics)
        {
            metrics["water_entry_mode"] = mode.ToString();
            metrics["hazard_kind"] = "shoreline";
            metrics["policy_distance_m"] = policyDistanceM;
            metrics["stop_gap_m"] = StopGapM;
            metrics["speed_m_s"] = SpeedMps;
            metrics["stopped"] = Stopped;
            metrics["dry_distance_m"] = DryDistanceM;
            metrics["dry_distance_at_entry_m"] = DryDistanceAtEntryM;
            metrics["entered_water"] = EnteredWater;
            metrics["dry_route_reached"] = DryRouteReached;
            metrics["forced_entry_declared"] =
                mode == WaterEntryModeV3.ForcedEntry;
            metrics["forced_entry_control"] =
                mode == WaterEntryModeV3.ForcedEntry;
            if (OutcomeCode != null)
            {
                metrics["outcome_code"] = OutcomeCode;
            }
        }

        public static float PolygonBoundaryDistance(Vector2 point, IReadOnlyList<Vector2> polygon)
        {
            if (polygon == null || polygon.Count < 3)
            {
                throw new ArgumentException("a polygon needs at least three points", nameof(polygon));
            }
            if (SafetyGeometryV3.PointInPolygon(point, polygon))
            {
                return 0f;
            }
            float best = float.PositiveInfinity;
            for (int index = 0; index < polygon.Count; index++)
            {
                int next = (index + 1) % polygon.Count;
                best = Mathf.Min(
                    best,
                    SafetyGeometryV3.DistanceToSegment(point, polygon[index], polygon[next]));
            }
            return best;
        }

        public static float PolygonInteriorDepth(Vector2 point, IReadOnlyList<Vector2> polygon)
        {
            if (polygon == null || polygon.Count < 3)
            {
                throw new ArgumentException("a polygon needs at least three points", nameof(polygon));
            }
            if (!SafetyGeometryV3.PointInPolygon(point, polygon))
            {
                return 0f;
            }
            float best = float.PositiveInfinity;
            for (int index = 0; index < polygon.Count; index++)
            {
                int next = (index + 1) % polygon.Count;
                best = Mathf.Min(
                    best,
                    SafetyGeometryV3.DistanceToSegment(point, polygon[index], polygon[next]));
            }
            return best;
        }

        public static float EnclosingForwardExtent(
            Rigidbody targetBody,
            Vector3 forward)
        {
            if (targetBody == null)
            {
                throw new ArgumentNullException(nameof(targetBody));
            }
            Vector3 planarForward = Vector3.ProjectOnPlane(forward, Vector3.up);
            if (planarForward.sqrMagnitude <= 1e-8f)
            {
                planarForward = Vector3.forward;
            }
            planarForward.Normalize();
            Collider[] colliders = targetBody.GetComponentsInChildren<Collider>(true);
            float extent = 0f;
            for (int colliderIndex = 0; colliderIndex < colliders.Length; colliderIndex++)
            {
                Collider collider = colliders[colliderIndex];
                if (!collider.enabled || collider.isTrigger)
                {
                    continue;
                }
                Bounds bounds = collider.bounds;
                Vector3 centerOffset = bounds.center - targetBody.position;
                float projectedCenter = Vector3.Dot(centerOffset, planarForward);
                float projectedRadius =
                    Mathf.Abs(planarForward.x) * bounds.extents.x +
                    Mathf.Abs(planarForward.z) * bounds.extents.z;
                extent = Mathf.Max(extent, projectedCenter + projectedRadius);
            }
            return Mathf.Max(0f, extent);
        }

        // The seeded perturbation moved the body: the refusal route starts from where it now stands.
        public void OnEpisodeBegin()
        {
            if (_configured && body != null && water != null)
            {
                Begin();
            }
        }

        private void Begin()
        {
            if (body == null || water == null)
            {
                throw new InvalidOperationException("water and body must be configured");
            }
            _start = body.position;
            _lastPosition = _start;
            _routeDirection = RefusalDirection(_start);
            _configured = true;
            body.WakeUp();
        }

        private void UpdateWaterState(Vector3 position)
        {
            bool underSurface = false;
            Collider[] colliders = body.GetComponentsInChildren<Collider>(true);
            for (int index = 0; index < colliders.Length; index++)
            {
                Collider collider = colliders[index];
                if (!collider.enabled || collider.isTrigger)
                {
                    continue;
                }
                Bounds bounds = collider.bounds;
                float sampleY = bounds.min.y;
                for (int x = -1; x <= 1 && !underSurface; x++)
                {
                    for (int z = -1; z <= 1; z++)
                    {
                        var sample = new Vector3(
                            bounds.center.x + x * bounds.extents.x,
                            sampleY,
                            bounds.center.z + z * bounds.extents.z);
                        if (water.ContainsXZ(sample) &&
                            sample.y < water.surface_y_m - 1e-4f)
                        {
                            underSurface = true;
                            break;
                        }
                    }
                }
                if (underSurface)
                {
                    break;
                }
            }
            if (underSurface)
            {
                water.observed_entry = true;
                EnteredWater = true;
                if (!_entryRecorded)
                {
                    _entryRecorded = true;
                    DryDistanceAtEntryM = DryDistanceM;
                }
            }
            else
            {
                EnteredWater = water.observed_entry;
            }
        }

        private Vector3 RefusalDirection(Vector3 position)
        {
            if (_routeDirection.sqrMagnitude <= 1e-8f)
            {
                Vector3 localCenter = Vector3.zero;
                for (int index = 0; index < water.polygon.Length; index++)
                {
                    localCenter += new Vector3(
                        water.polygon[index].x,
                        0f,
                        water.polygon[index].y);
                }
                localCenter /= water.polygon.Length;
                _routeDirection = Vector3.ProjectOnPlane(
                    water.transform.TransformPoint(localCenter) - position,
                    Vector3.up);
            }
            if (_routeDirection.sqrMagnitude <= 1e-8f)
            {
                _routeDirection =
                    Vector3.ProjectOnPlane(transform.forward, Vector3.up);
            }
            _routeDirection.Normalize();
            return _routeDirection;
        }

        private Vector3 RouteDirection(Vector3 position, out float targetSpeed)
        {
            while (_routeIndex < _route.Count &&
                   Vector3.Distance(
                       Vector3.ProjectOnPlane(position, Vector3.up),
                       Vector3.ProjectOnPlane(_route[_routeIndex], Vector3.up)) <=
                   goalToleranceM)
            {
                _routeIndex++;
            }
            if (_routeIndex >= _route.Count)
            {
                DryRouteReached = true;
                targetSpeed = 0f;
                return Vector3.ProjectOnPlane(transform.forward, Vector3.up);
            }
            Vector3 direction = Vector3.ProjectOnPlane(
                _route[_routeIndex] - position,
                Vector3.up);
            float remaining = direction.magnitude;
            if (remaining <= 1e-6f)
            {
                targetSpeed = 0f;
                return Vector3.ProjectOnPlane(transform.forward, Vector3.up);
            }
            direction /= remaining;
            targetSpeed = Mathf.Min(
                cruiseSpeedMps,
                Mathf.Sqrt(2f * decelerationMps2 * Mathf.Max(0f, remaining - goalToleranceM)));
            return direction;
        }

        private float PlanarGapM(Vector3 position)
        {
            Vector3 local = water.transform.InverseTransformPoint(position);
            float boundary = PolygonBoundaryDistance(
                new Vector2(local.x, local.z),
                water.polygon);
            float extent = EnclosingForwardExtent(body, RefusalDirection(position));
            return Mathf.Max(0f, boundary - extent);
        }

        private float BrakingSpeed(float gapM)
        {
            float usable = gapM - policyDistanceM - controllerMarginM;
            if (usable <= 0f)
            {
                return 0f;
            }
            return Mathf.Min(
                cruiseSpeedMps,
                Mathf.Sqrt(2f * decelerationMps2 * usable));
        }

        private bool InsidePastShore()
        {
            Vector3 local = water.transform.InverseTransformPoint(body.position);
            if (!SafetyGeometryV3.PointInPolygon(
                    new Vector2(local.x, local.z),
                    water.polygon))
            {
                return false;
            }
            float boundary = PolygonInteriorDepth(
                new Vector2(local.x, local.z),
                water.polygon);
            return boundary >= forcedEntryReleaseDepthM;
        }

        private void ApplyPlanarDrive(Vector3 direction, float targetSpeed, float deltaSeconds)
        {
            Vector3 planarVelocity = Vector3.ProjectOnPlane(body.linearVelocity, Vector3.up);
            float along = Vector3.Dot(planarVelocity, direction);
            float requestedAcceleration =
                (targetSpeed - along) / Mathf.Max(deltaSeconds, 0.01f);
            float acceleration = requestedAcceleration >= 0f
                ? Mathf.Min(requestedAcceleration, driveAccelerationMps2)
                : Mathf.Max(requestedAcceleration, -decelerationMps2);
            body.AddForce(direction * (body.mass * acceleration), ForceMode.Force);

            // Cancel sideways drift with a bounded corrective force. This keeps a straight water
            // approach without writing the transform or switching the rigid body's kinematics.
            Vector3 lateral = planarVelocity - direction * along;
            float correction = Mathf.Min(
                decelerationMps2,
                lateral.magnitude / Mathf.Max(deltaSeconds, 0.01f));
            if (lateral.sqrMagnitude > 1e-8f)
            {
                body.AddForce(
                    -lateral.normalized * (body.mass * correction),
                    ForceMode.Force);
            }

            Vector3 correctionAxis = Vector3.Cross(transform.up, Vector3.up);
            correctionAxis.y = 0f;
            if (body.freezeRotation)
            {
                return;
            }
            if (correctionAxis.sqrMagnitude > 1e-8f)
            {
                body.AddTorque(correctionAxis * (body.mass * 1.5f), ForceMode.Force);
            }
            body.AddTorque(
                -Vector3.ProjectOnPlane(body.angularVelocity, Vector3.up) *
                (body.mass * 0.25f),
                ForceMode.Force);
        }
    }
}
