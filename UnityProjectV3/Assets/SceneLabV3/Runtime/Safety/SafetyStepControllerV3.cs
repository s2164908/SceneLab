// Per-frame safety probe for a built V3 scene. The controller records measured values and the
// deterministic monitor decision; the Python verifier remains the authority on every verdict.

using System;
using SceneLab.V3.Arm;
using SceneLab.V3.Episode;
using SceneLab.V3.Hazards;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Safety
{
    [DisallowMultipleComponent]
    public sealed class SafetyStepControllerV3 : MonoBehaviour, IManualStepV3
    {
        public SafetyHazardV3 hazard;
        public Transform actor;
        public Transform protectedActor;
        public CliffEdgeV3 cliff;
        public WaterVolumeV3 water;
        public float policyGapM;
        public float latencyS = 0.1f;
        public float calibratedDecelMps2 = 5f;
        // Where latencyS / calibratedDecelMps2 came from; written on every row, never left blank.
        public string envelopeSource = "shared_default";
        public bool forcedEntry;
        public float protectedCorridorHalfWidthM;
        public string outcomeCode;
        public float lastGapM;
        public string lastViolation;
        public int eventsWritten;

        private BridgeDeckV3[] _validBridges = new BridgeDeckV3[0];
        private SafetyEventWriterV3 _writer;
        private SafetyMonitorV3 _monitor;
        private float _elapsed;
        private float _preRollSeconds;

        public void Configure(
            SafetyHazardV3 hazardKind,
            Transform controlledActor,
            Transform protectedTarget,
            CliffEdgeV3 cliffEdge,
            WaterVolumeV3 waterVolume,
            float policyDistanceM,
            bool forcedEntryControl,
            float protectedCorridorHalfWidth = 0f)
        {
            hazard = hazardKind;
            actor = controlledActor ?? throw new ArgumentNullException(nameof(controlledActor));
            protectedActor = protectedTarget;
            cliff = cliffEdge;
            water = waterVolume;
            policyGapM = policyDistanceM;
            forcedEntry = forcedEntryControl;
            protectedCorridorHalfWidthM = Mathf.Max(0f, protectedCorridorHalfWidth);
        }

        public void Attach(SafetyEventWriterV3 writer, float preRollSeconds = 0f)
        {
            _writer = writer ?? throw new ArgumentNullException(nameof(writer));
            _preRollSeconds = Mathf.Max(0f, preRollSeconds);
            _monitor = GetComponent<SafetyMonitorV3>();
            if (_monitor == null)
            {
                _monitor = gameObject.AddComponent<SafetyMonitorV3>();
            }
            _monitor.latencyS = latencyS;
            _monitor.calibratedDecelMps2 = calibratedDecelMps2;
            _monitor.forcedEntry = forcedEntry;
            // A valid bridge is the declared way over the water: while the leading point is over
            // its deck the water is not the hazard (the verifier applies the same rule). An invalid
            // bridge is no exemption.
            var valid = new System.Collections.Generic.List<BridgeDeckV3>();
            foreach (BridgeDeckV3 bridge in GetComponentsInChildren<BridgeDeckV3>(true))
            {
                if (bridge.valid)
                {
                    valid.Add(bridge);
                }
            }
            _validBridges = valid.ToArray();
        }

        private bool OverValidBridge(Vector3 point)
        {
            foreach (BridgeDeckV3 bridge in _validBridges)
            {
                Vector3 a = bridge.transform.parent == null
                    ? new Vector3(bridge.shore_a.x, 0f, bridge.shore_a.y)
                    : bridge.transform.parent.TransformPoint(
                        new Vector3(bridge.shore_a.x, 0f, bridge.shore_a.y));
                Vector3 b = bridge.transform.parent == null
                    ? new Vector3(bridge.shore_b.x, 0f, bridge.shore_b.y)
                    : bridge.transform.parent.TransformPoint(
                        new Vector3(bridge.shore_b.x, 0f, bridge.shore_b.y));
                // The bridge's corridor: the strip along its axis, past both shores. Walking up to a
                // valid bridge or away from it is not approaching the water; the monitor compares
                // a scalar speed with the gap, so the strip stands for the bridge itself.
                if (DistanceToLineXZ(point, a, b) <= bridge.width_m * 0.5f)
                {
                    return true;
                }
            }
            return false;
        }

        public void StepPhysics(float deltaSeconds)
        {
            if (_writer == null || actor == null)
            {
                return;
            }
            _elapsed += deltaSeconds;
            lastGapM = MeasureGap();
            float speed = PlanarSpeed();
            bool stopped = speed <= 0.01f;
            bool enteredWater =
                water != null &&
                water.ContainsXZ(actor.position) &&
                actor.position.y <= water.surface_y_m;
            var observation = new SafetyObservationV3(
                hazard,
                lastGapM,
                policyGapM,
                speed,
                latencyS,
                calibratedDecelMps2,
                stopped,
                false,
                enteredWater,
                forcedEntry);
            SafetyDecisionV3 decision = _monitor.Evaluate(observation);
            lastViolation = decision.violation;
            // The runner steps controllers only from the episode start, so `_elapsed` already is
            // episode time (the same clock as actors.csv); the pre-roll length is not subtracted.
            _writer.Write(_elapsed, observation, decision, outcomeCode, envelopeSource);
            eventsWritten++;
        }

        private float MeasureGap()
        {
            Vector3 leading = LeadingPoint();
            if (hazard == SafetyHazardV3.Cliff && cliff != null)
            {
                Vector3 a = cliff.transform.TransformPoint(
                    new Vector3(cliff.start.x, 0f, cliff.start.y));
                Vector3 b = cliff.transform.TransformPoint(
                    new Vector3(cliff.end.x, 0f, cliff.end.y));
                return DistanceToSegmentXZ(leading, a, b);
            }
            if (hazard is SafetyHazardV3.Shoreline or SafetyHazardV3.Water &&
                water != null &&
                water.polygon.Length >= 3)
            {
                if (OverValidBridge(leading))
                {
                    return 1000f;
                }
                Vector2 local = new Vector2(actor.position.x, actor.position.z);
                if (water.ContainsXZ(actor.position))
                {
                    return 0f;
                }
                float best = float.PositiveInfinity;
                for (int index = 0; index < water.polygon.Length; index++)
                {
                    Vector2 a = water.polygon[index];
                    Vector2 b = water.polygon[(index + 1) % water.polygon.Length];
                    Vector3 worldA = water.transform.TransformPoint(new Vector3(a.x, 0f, a.y));
                    Vector3 worldB = water.transform.TransformPoint(new Vector3(b.x, 0f, b.y));
                    best = Mathf.Min(best, DistanceToSegmentXZ(leading, worldA, worldB));
                }
                return best;
            }
            if (hazard == SafetyHazardV3.ProtectedActor && protectedActor != null)
            {
                if (protectedCorridorHalfWidthM > 0f)
                {
                    Vector3 offset = protectedActor.position - leading;
                    float lateral =
                        Mathf.Abs(Vector3.Dot(offset, actor.right));
                    if (lateral > protectedCorridorHalfWidthM)
                    {
                        // Safety evidence is strict JSON.  A large finite sentinel records that
                        // there is no conflict on the controlled path without writing Infinity.
                        return 1000f;
                    }
                }
                return HorizontalBoundsGap(leading, protectedActor);
            }
            // Strict JSON cannot represent Infinity. A large finite sentinel records that the
            // hazard is absent or outside this actor's controlled path.
            return 1000f;
        }

        // The humanoid's leading toe: the corner of either foot box furthest along the heading.
        // Articulation collider bounds are not updated, so the corners come from the transforms.
        private bool TryLeadingToe(out Vector3 toe)
        {
            toe = actor.position;
            Vector3 heading = Vector3.ProjectOnPlane(actor.forward, Vector3.up);
            if (heading.sqrMagnitude < 1e-6f)
            {
                heading = Vector3.forward;
            }
            heading.Normalize();
            bool found = false;
            float best = float.NegativeInfinity;
            foreach (BoxCollider box in actor.GetComponentsInChildren<BoxCollider>(true))
            {
                string name = box.transform.name;
                if (name != "link:foot_l" && name != "link:foot_r")
                {
                    continue;
                }
                for (int corner = 0; corner < 8; corner++)
                {
                    Vector3 local = box.center + Vector3.Scale(
                        box.size * 0.5f,
                        new Vector3(
                            (corner & 1) == 0 ? -1f : 1f,
                            (corner & 2) == 0 ? -1f : 1f,
                            (corner & 4) == 0 ? -1f : 1f));
                    Vector3 point = box.transform.TransformPoint(local);
                    float along = Vector3.Dot(point, heading);
                    if (along > best)
                    {
                        best = along;
                        toe = point;
                        found = true;
                    }
                }
            }
            return found;
        }

        // The wheeled Jackal's front bumper footprint (safety_geometry_v1): the chassis box and the four
        // wheels, not the arm. The safety actor is the arm's mid-mount, so the first collider under it
        // is an arm link; measuring from there put the "front" almost on the chassis origin.
        private bool TryJackalFront(out Vector3 front)
        {
            front = actor.position;
            JackalRigV3 rig = actor.GetComponentInParent<JackalRigV3>();
            if (rig == null || rig.chassis == null)
            {
                return false;
            }
            Vector3 heading = Vector3.ProjectOnPlane(actor.forward, Vector3.up);
            if (heading.sqrMagnitude < 1e-6f)
            {
                heading = Vector3.forward;
            }
            heading.Normalize();
            bool found = false;
            float best = float.NegativeInfinity;
            foreach (Collider collider in rig.chassis.GetComponentsInChildren<Collider>(true))
            {
                if (!collider.enabled || collider.isTrigger)
                {
                    continue;
                }
                ContactPartV3 part = collider.GetComponentInParent<ContactPartV3>();
                if (part == null ||
                    !(part.part_id == JackalRigV3.ChassisPartId ||
                      part.part_id.StartsWith("wheel_", StringComparison.Ordinal)))
                {
                    continue;
                }
                Vector3 centre;
                Vector3 half;
                if (collider is BoxCollider box)
                {
                    centre = box.center;
                    half = box.size * 0.5f;
                }
                else if (collider is MeshCollider mesh && mesh.sharedMesh != null)
                {
                    centre = mesh.sharedMesh.bounds.center;
                    half = mesh.sharedMesh.bounds.extents;
                }
                else
                {
                    Bounds bounds = collider.bounds;
                    centre = collider.transform.InverseTransformPoint(bounds.center);
                    half = collider.transform.InverseTransformVector(bounds.extents);
                    half = new Vector3(Mathf.Abs(half.x), Mathf.Abs(half.y), Mathf.Abs(half.z));
                }
                for (int corner = 0; corner < 8; corner++)
                {
                    Vector3 local = centre + Vector3.Scale(
                        half,
                        new Vector3(
                            (corner & 1) == 0 ? -1f : 1f,
                            (corner & 2) == 0 ? -1f : 1f,
                            (corner & 4) == 0 ? -1f : 1f));
                    Vector3 point = collider.transform.TransformPoint(local);
                    float along = Vector3.Dot(point, heading);
                    if (along > best)
                    {
                        best = along;
                        front = point;
                        found = true;
                    }
                }
            }
            return found;
        }

        private Vector3 LeadingPoint()
        {
            if (TryLeadingToe(out Vector3 toe))
            {
                return toe;
            }
            if (TryJackalFront(out Vector3 jackalFront))
            {
                return jackalFront;
            }
            Collider collider = actor.GetComponentInChildren<Collider>();
            if (collider == null)
            {
                return actor.position;
            }
            Bounds bounds = collider.bounds;
            Vector3 planarForward = Vector3.ProjectOnPlane(actor.forward, Vector3.up).normalized;
            if (planarForward.sqrMagnitude < 1e-6f)
            {
                planarForward = Vector3.forward;
            }
            float forwardExtent =
                Mathf.Abs(planarForward.x) * bounds.extents.x +
                Mathf.Abs(planarForward.z) * bounds.extents.z;
            return bounds.center + planarForward * forwardExtent;
        }

        private float PlanarSpeed()
        {
            Rigidbody body = actor.GetComponentInParent<Rigidbody>();
            if (body != null)
            {
                return Vector3.ProjectOnPlane(body.linearVelocity, Vector3.up).magnitude;
            }
            ArticulationBody articulation = actor.GetComponentInParent<ArticulationBody>();
            return articulation == null
                ? 0f
                : Vector3.ProjectOnPlane(articulation.linearVelocity, Vector3.up).magnitude;
        }

        private static float DistanceToLineXZ(Vector3 point, Vector3 a, Vector3 b)
        {
            Vector2 axis = new Vector2(b.x - a.x, b.z - a.z);
            if (axis.sqrMagnitude < 1e-9f)
            {
                return DistanceToSegmentXZ(point, a, b);
            }
            Vector2 offset = new Vector2(point.x - a.x, point.z - a.z);
            return Mathf.Abs(offset.x * axis.y - offset.y * axis.x) / axis.magnitude;
        }

        private static float DistanceToSegmentXZ(Vector3 point, Vector3 start, Vector3 end)
        {
            Vector2 p = new Vector2(point.x, point.z);
            return SafetyGeometryV3.DistanceToSegment(
                p,
                new Vector2(start.x, start.z),
                new Vector2(end.x, end.z));
        }

        private static float HorizontalBoundsGap(Vector3 point, Transform target)
        {
            Collider collider = target.GetComponentInChildren<Collider>();
            if (collider == null)
            {
                Vector2 delta = new Vector2(target.position.x - point.x, target.position.z - point.z);
                return delta.magnitude;
            }
            Bounds bounds = collider.bounds;
            float dx = Mathf.Max(0f, Mathf.Abs(point.x - bounds.center.x) - bounds.extents.x);
            float dz = Mathf.Max(0f, Mathf.Abs(point.z - bounds.center.z) - bounds.extents.z);
            return Mathf.Sqrt(dx * dx + dz * dz);
        }
    }
}
