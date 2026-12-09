// The Jackal's reference controller, jackal_skid_steer_v1: an owned stop-and-rotate follower (S3-B25; 05 §5.1).
//
// NavMesh.CalculatePath corners at t = 0 (planned in the first step after Begin, like the humanoid's); a replan every
// 1.0 s and at once when the next corner stops being reachable; at every path vertex whose heading change exceeds
// 30 degrees the robot stops and rotates in place; between vertices, pure pursuit with a lookahead of at most 0.25 m,
// v at most 1.0 m/s and w at most 1.5 rad/s. No local avoidance: avoiding obstacles is the scene's job, which is
// what makes choreography defects measurable. Waypoints are visited in order, then the goal: the path is planned
// through every remaining route point as one chain of corners, so a heading change at a waypoint is a vertex like
// any other (a stop-and-rotate when it exceeds 30 degrees).
//
// The driver steps only from FixedUpdate (one deterministic step per frame under Time.captureDeltaTime) and
// reads the chassis, the ArticulationBody root, through JackalDrive. Begin only arms it: the first FixedUpdate
// after it plans, and the body moves from the next one.
//
// Held-out seed 66 swaps the controller (05 §13; S3-B35): ApplyHeldOutSwap, before Begin, hands the steering to a
// NavMeshAgent with obstacle avoidance on (JackalBody's Swap* constants). The agent sits on a child object of its own and
// never moves a transform (updatePosition and updateRotation off); every step it is put where the chassis is, and its
// desired velocity, avoidance included, is turned into the drive's (v, w) under the reference's limits. The drive and
// the arrival rule are unchanged, and the spec's driver id stays jackal_skid_steer_v1: the swap is the episode's input,
// never the candidate's.

using System;
using System.Collections.Generic;
using SceneLab.V2.Scene;
using UnityEngine;
using UnityEngine.AI;

namespace SceneLab.V2.Jackal
{
    [DisallowMultipleComponent]
    [RequireComponent(typeof(JackalDrive))]
    public sealed class JackalDriver : MonoBehaviour
    {
        public float maxSpeed = 0.8f;
        public List<Vector3> route = new List<Vector3>();
        public float replanIntervalS = JackalBody.ReplanIntervalS;
        public bool running;

        /// <summary>The NavMesh agent type the robot plans on (NavBake.AgentTypeId of jackal_ab_v1), set by the builder.</summary>
        public int agentTypeId;

        public int TargetIndex { get; private set; }
        public bool Arrived { get; private set; }
        public Vector3[] PathCorners { get; private set; }
        public NavMeshPathStatus PathStatus => PathCorners == null ? NavMeshPathStatus.PathInvalid : _planStatus;
        public bool Rotating => _rotating;
        public int AgentTypeId => agentTypeId;

        /// <summary>
        /// The speed limit of both controllers: the spec's max_speed_m_s (the builder sets maxSpeed from it) capped by the template's
        /// JackalBody.MaxSpeedMS. The held-out swap reads it here too, so seed 66 drives a scene at the speed its reference does (the
        /// reference yard's 0.7 m/s keeps the Jackal from flipping backward on a 5 cm curb, S3-B25).
        /// </summary>
        public float SpeedLimitMS => Mathf.Min(maxSpeed, JackalBody.MaxSpeedMS);

        /// <summary>True after ApplyHeldOutSwap: a NavMeshAgent with avoidance steers instead of the stop-and-rotate follower.</summary>
        public bool Swapped => _agent != null;

        /// <summary>The swapped controller's agent (null for the reference follower).</summary>
        public NavMeshAgent HeldOutAgent => _agent;

        /// <summary>The name of the child object that carries the swapped controller's NavMeshAgent.</summary>
        public const string HeldOutAgentName = "heldout-agent";

        private JackalDrive _drive;
        private NavMeshPath _path;
        private NavMeshPathStatus _planStatus = NavMeshPathStatus.PathInvalid;
        private bool _armed;
        private bool _rotating;
        private Vector3 _rotateTo;
        private int _next = 1;
        private int _planBase;
        private readonly List<int> _legEnds = new List<int>();
        private float _sinceReplan;
        private float _speed;
        private float _yawRate;
        private NavMeshAgent _agent;

        public void Configure()
        {
            _drive = GetComponent<JackalDrive>();
            _drive.Configure();
        }

        /// <summary>How often the step rule (DEC-50) deferred a turn in place this episode.</summary>
        public int StepRuleEngagements { get; private set; }

        private readonly List<Bounds> _steps = new List<Bounds>();
        private float _stepCreepM;
        private float _wheelCircleM;
        private bool _turnStarted;

        /// <summary>The scene's steps: the colliders of every shell feature whose kind is a threshold or a curb (SceneEntity role), as world bounds.</summary>
        private void FindSteps()
        {
            _steps.Clear();
            foreach (var entity in FindObjectsByType<SceneEntity>(FindObjectsInactive.Exclude, FindObjectsSortMode.None))
            {
                if (entity.collection != "shell" || (entity.role != "threshold" && entity.role != "curb"))
                {
                    continue;
                }
                foreach (var collider in entity.GetComponentsInChildren<Collider>())
                {
                    _steps.Add(collider.bounds);
                }
            }
        }

        /// <summary>
        /// True while any wheel's centre lies over a step's footprint in plan, widened by the wheel's radius and JackalBody.StepClearanceM (a wheel touching
        /// the step's edge counts). The bounds are axis-aligned, so a step at an angle counts over its bounding box.
        /// </summary>
        public bool WheelOnStep()
        {
            float reach = JackalBody.WheelRadiusM + JackalBody.StepClearanceM;
            foreach (var wheel in _drive.wheels)
            {
                Vector3 c = wheel.transform.position;
                foreach (var b in _steps)
                {
                    if (c.x >= b.min.x - reach && c.x <= b.max.x + reach && c.z >= b.min.z - reach && c.z <= b.max.z + reach)
                    {
                        return true;
                    }
                }
            }
            return false;
        }

        /// <summary>
        /// True while a turn in place from here would sweep a wheel into a step's band (DEC-54): the chassis centre lies within the wheel circle
        /// (the farthest wheel centre from it, measured at Begin) of a step's footprint widened as WheelOnStep widens it. A turn begun outside
        /// keeps every wheel out of the band for the whole turn.
        /// </summary>
        public bool TurnSweepsAStep()
        {
            float reach = JackalBody.WheelRadiusM + JackalBody.StepClearanceM;
            Vector3 c = _drive.Position;
            foreach (var b in _steps)
            {
                float dx = Mathf.Max(0f, Mathf.Max(b.min.x - reach - c.x, c.x - b.max.x - reach));
                float dz = Mathf.Max(0f, Mathf.Max(b.min.z - reach - c.z, c.z - b.max.z - reach));
                if (dx * dx + dz * dz <= _wheelCircleM * _wheelCircleM)
                {
                    return true;
                }
            }
            return false;
        }

        public void Begin()
        {
            if (_drive == null)
            {
                throw new InvalidOperationException("JackalDriver.Configure must run before Begin");
            }
            FindSteps();
            _wheelCircleM = 0f;
            foreach (var wheel in _drive.wheels)
            {
                _wheelCircleM = Mathf.Max(_wheelCircleM, Planar(wheel.transform.position - _drive.Position).magnitude);
            }
            _stepCreepM = 0f;
            _turnStarted = false;
            StepRuleEngagements = 0;
            TargetIndex = 0;
            Arrived = route.Count == 0;
            _armed = true;
            running = true;
            _speed = 0f;
            _yawRate = 0f;
        }

        /// <summary>
        /// The held-out controller swap of seed 66 (05 §13): NavMeshAgent-steered velocity commands with obstacle avoidance on. Call after
        /// Configure and before Begin. The agent is added to an inactive object so that it binds to the Jackal's agent type, not type 0.
        /// </summary>
        public void ApplyHeldOutSwap()
        {
            if (_drive == null)
            {
                throw new InvalidOperationException("JackalDriver.Configure must run before ApplyHeldOutSwap");
            }
            if (_agent != null)
            {
                return;
            }
            var holder = new GameObject(HeldOutAgentName);
            holder.SetActive(false);
            holder.transform.SetParent(transform, false);
            holder.transform.position = _drive.Position;
            _agent = holder.AddComponent<NavMeshAgent>();
            _agent.agentTypeID = agentTypeId;
            _agent.radius = JackalBody.NavigationRadiusM;
            _agent.height = JackalBody.AgentHeightM;
            _agent.speed = SpeedLimitMS;
            _agent.acceleration = JackalBody.AccelerationMS2;
            _agent.angularSpeed = JackalBody.MaxYawRateRadS * Mathf.Rad2Deg;
            _agent.stoppingDistance = JackalBody.SwapStoppingDistanceM;
            _agent.autoBraking = true;
            _agent.autoRepath = true;
            _agent.obstacleAvoidanceType = ObstacleAvoidanceType.HighQualityObstacleAvoidance;
            _agent.updatePosition = false;
            _agent.updateRotation = false;
            holder.SetActive(true);
        }

        private NavMeshQueryFilter Filter => new NavMeshQueryFilter { agentTypeID = agentTypeId, areaMask = NavMesh.AllAreas };

        private static Vector3 Planar(Vector3 v)
        {
            v.y = 0f;
            return v;
        }

        private void Plan()
        {
            _sinceReplan = 0f;
            if (TargetIndex >= route.Count)
            {
                return;
            }
            _path = _path ?? new NavMeshPath();
            var filter = Filter;
            var corners = new List<Vector3>();
            _legEnds.Clear();
            var status = NavMeshPathStatus.PathComplete;
            Vector3 from = _drive.Position;
            corners.Add(from);
            for (int i = TargetIndex; i < route.Count; i++)
            {
                if (!NavMesh.CalculatePath(from, route[i], filter, _path) || _path.corners.Length == 0
                    || _path.status == NavMeshPathStatus.PathInvalid)
                {
                    if (i == TargetIndex)
                    {
                        return; // no path to the next target: keep following the old one
                    }
                    status = NavMeshPathStatus.PathPartial;
                    break;
                }
                if (_path.status == NavMeshPathStatus.PathPartial)
                {
                    status = NavMeshPathStatus.PathPartial;
                }
                var leg = _path.corners;
                for (int k = 1; k < leg.Length; k++)
                {
                    corners.Add(leg[k]);
                }
                _legEnds.Add(corners.Count - 1);
                from = leg[leg.Length - 1];
            }
            PathCorners = corners.ToArray();
            _planStatus = status;
            _planBase = TargetIndex;
            _next = Math.Min(1, PathCorners.Length - 1);
            // A first segment more than 30 degrees off the heading is a stop-and-rotate before moving.
            if (PathCorners.Length >= 2)
            {
                Vector3 first = Planar(PathCorners[1] - PathCorners[0]);
                if (first.sqrMagnitude > 1e-6f)
                {
                    float error = Mathf.Abs(Vector3.SignedAngle(_drive.Forward, first, Vector3.up));
                    if (error > JackalBody.RotateAboveDeg || _rotating)
                    {
                        _rotating = error > JackalBody.RotateDoneDeg;
                        _rotateTo = first.normalized;
                    }
                }
            }
        }

        /// <summary>
        /// The yaw rate commanded to turn in place by <paramref name="errorDeg"/> (positive: the target is to the right) while the chassis
        /// turns at <paramref name="measuredYawRateRadS"/>: the full rate until the error is inside the deadband (with a brake lead
        /// from the measured rate), then zero. See JackalBody.RotateBrakeLeadS for why it does not slow down on approach.
        /// </summary>
        public static float RotationCommand(float errorDeg, float measuredYawRateRadS)
        {
            float lead = JackalBody.RotateBrakeLeadS * Mathf.Abs(measuredYawRateRadS) * Mathf.Rad2Deg;
            if (Mathf.Abs(errorDeg) <= JackalBody.RotateDoneDeg + lead)
            {
                return 0f;
            }
            return Mathf.Sign(errorDeg) * JackalBody.MaxYawRateRadS;
        }

        private bool IsStopCorner(int index)
        {
            if (PathCorners == null || index <= 0 || index >= PathCorners.Length - 1)
            {
                return index == PathCorners.Length - 1;
            }
            Vector3 a = Planar(PathCorners[index] - PathCorners[index - 1]);
            Vector3 b = Planar(PathCorners[index + 1] - PathCorners[index]);
            if (a.sqrMagnitude < 1e-6f || b.sqrMagnitude < 1e-6f)
            {
                return false;
            }
            return Vector3.Angle(a, b) > JackalBody.RotateAboveDeg;
        }

        private void FixedUpdate()
        {
            if (!running || _drive == null)
            {
                return;
            }
            float dt = Time.fixedDeltaTime;
            if (_armed)
            {
                _armed = false;
                if (_agent != null)
                {
                    _agent.Warp(_drive.Position);
                    PlanAgent();
                }
                else
                {
                    Plan();
                }
                return;
            }
            if (Arrived)
            {
                Hold(dt);
                return;
            }
            Vector3 p = _drive.Position;
            if (Planar(route[route.Count - 1] - p).magnitude <= JackalBody.ArrivalM)
            {
                Arrived = true;
                TargetIndex = route.Count - 1;
                Hold(dt);
                return;
            }
            if (_agent != null)
            {
                SteerByAgent(p, dt);
                return;
            }
            _sinceReplan += dt;
            bool blocked = NextCornerBlocked(p);
            if (_sinceReplan >= replanIntervalS - 1e-6f || blocked)
            {
                Plan();
            }
            if (PathCorners == null || PathCorners.Length < 2)
            {
                Hold(dt);
                return;
            }
            Follow(p, dt);
        }

        /// <summary>
        /// The next corner is unreachable when a NavMesh ray from the robot's spot on the mesh ends well short of it (a
        /// path corner sits on the mesh's edge, so ending within 0.1 m of it counts as reaching it).
        /// </summary>
        private bool NextCornerBlocked(Vector3 p)
        {
            if (PathCorners == null || _next >= PathCorners.Length || !NavMesh.SamplePosition(p, out NavMeshHit onMesh, 0.5f, Filter))
            {
                return false;
            }
            return NavMesh.Raycast(onMesh.position, PathCorners[_next], out NavMeshHit hit, Filter)
                && Planar(hit.position - PathCorners[_next]).magnitude > 0.1f;
        }

        /// <summary>The swapped controller's plan: the path to the next route point, handed to the agent (never the asynchronous SetDestination).</summary>
        private void PlanAgent()
        {
            _sinceReplan = 0f;
            if (TargetIndex >= route.Count)
            {
                return;
            }
            _path = _path ?? new NavMeshPath();
            if (NavMesh.CalculatePath(_drive.Position, route[TargetIndex], Filter, _path) && _path.corners.Length > 0
                && _path.status != NavMeshPathStatus.PathInvalid)
            {
                _agent.SetPath(_path);
                PathCorners = _path.corners;
                _planStatus = _path.status;
            }
        }

        /// <summary>One step of the swapped controller: the agent's desired velocity, avoidance included, as skid-steer commands.</summary>
        private void SteerByAgent(Vector3 p, float dt)
        {
            _agent.nextPosition = p;
            if (TargetIndex < route.Count - 1 && Planar(route[TargetIndex] - p).magnitude <= JackalBody.WaypointReachM)
            {
                TargetIndex++;
                PlanAgent();
            }
            _sinceReplan += dt;
            if (_sinceReplan >= replanIntervalS - 1e-6f)
            {
                PlanAgent();
            }
            Vector3 desired = Planar(_agent.desiredVelocity);
            float vmax = SpeedLimitMS;
            float target = 0f;
            float yawRate = 0f;
            _rotating = false;
            if (desired.sqrMagnitude > 1e-6f)
            {
                float error = Vector3.SignedAngle(_drive.Forward, desired, Vector3.up); // positive: the desired direction is to the right
                if (Mathf.Abs(error) > JackalBody.SwapRotateAboveDeg)
                {
                    _rotating = true;
                    yawRate = RotationCommand(error, _drive.YawRateRadS);
                }
                else
                {
                    target = Mathf.Min(desired.magnitude, vmax) * Mathf.Cos(error * Mathf.Deg2Rad);
                    yawRate = Mathf.Clamp(JackalBody.SwapHeadingGain * error * Mathf.Deg2Rad, -JackalBody.MaxYawRateRadS, JackalBody.MaxYawRateRadS);
                }
            }
            float rate = target > _speed ? JackalBody.AccelerationMS2 : JackalBody.DecelerationMS2;
            _speed = Mathf.MoveTowards(_speed, target, rate * dt);
            _yawRate = yawRate;
            _drive.Command(_speed, _yawRate);
        }

        private void Hold(float dt)
        {
            _speed = Mathf.MoveTowards(_speed, 0f, JackalBody.DecelerationMS2 * dt);
            _yawRate = 0f;
            _drive.Command(_speed, 0f);
        }

        private void Follow(Vector3 p, float dt)
        {
            Vector3 forward = _drive.Forward;
            // Reached corners: a stop corner starts a rotation towards the next segment.
            while (_next < PathCorners.Length - 1 && Planar(PathCorners[_next] - p).magnitude < JackalBody.CornerReachM)
            {
                bool stop = IsStopCorner(_next);
                _next++;
                if (stop)
                {
                    _rotating = true;
                    _rotateTo = Planar(PathCorners[_next] - PathCorners[_next - 1]).normalized;
                }
            }
            while (TargetIndex < route.Count - 1 && TargetIndex - _planBase < _legEnds.Count && _next > _legEnds[TargetIndex - _planBase])
            {
                TargetIndex++; // the corner list has left this leg: the next route point is the target
            }
            if (_rotating)
            {
                float error = Vector3.SignedAngle(forward, _rotateTo, Vector3.up); // positive: the target is to the right
                if (Mathf.Abs(error) <= JackalBody.RotateDoneDeg && Mathf.Abs(_speed) < 0.05f)
                {
                    _rotating = false;
                    _stepCreepM = 0f;
                    _turnStarted = false;
                }
                else if (!_turnStarted && Mathf.Abs(error) > JackalBody.RotateDoneDeg && _stepCreepM < JackalBody.StepCreepMaxM && TurnSweepsAStep())
                {
                    // The step rule (DEC-50, as DEC-54 implements it): no turn in place while a wheel is over a threshold or a curb; drive straight off
                    // first, until the turn's swept wheel circle clears every step, then turn without re-checking. A stop-and-rotate that starts with the
                    // rear wheels on the 3 cm step lifts them and rolls the Jackal (S3-B25; artifacts/threshold-flip-r1/); clearing the wheels alone let
                    // the turn sweep a rear wheel back to the band's edge and the rule chattered (artifacts/steprule-diag-r1/).
                    if (_stepCreepM == 0f)
                    {
                        StepRuleEngagements++;
                        Debug.Log($"[step-rule] {name}: rotation deferred at t={Time.timeSinceLevelLoad:F2} s, ({p.x:F3}, {p.z:F3}), error {error:F1} deg: driving off the step until the turn clears it");
                    }
                    _stepCreepM += Mathf.Abs(_speed) * dt;
                    _speed = Mathf.MoveTowards(_speed, JackalBody.StepCreepMS, (_speed < JackalBody.StepCreepMS ? JackalBody.AccelerationMS2 : JackalBody.DecelerationMS2) * dt);
                    _yawRate = 0f;
                    _drive.Command(_speed, 0f);
                    return;
                }
                else
                {
                    _turnStarted = true;
                    _speed = Mathf.MoveTowards(_speed, 0f, JackalBody.DecelerationMS2 * dt);
                    _yawRate = RotationCommand(error, _drive.YawRateRadS);
                    _drive.Command(_speed, _yawRate);
                    return;
                }
            }

            _stepCreepM = 0f;
            _turnStarted = false;
            // Pure pursuit: the point one lookahead ahead of the nearest point of the path, not past the next stop corner.
            Vector3 look = LookaheadPoint(p, out float distanceToStop);
            Vector3 toLook = Planar(look - p);
            float alpha = toLook.sqrMagnitude > 1e-8f ? Vector3.SignedAngle(forward, toLook, Vector3.up) * Mathf.Deg2Rad : 0f;
            float vmax = SpeedLimitMS;
            float target = vmax * Mathf.Max(0.15f, Mathf.Cos(alpha));
            if (Mathf.Abs(alpha) > 0.5f * Mathf.PI)
            {
                target = 0.15f * vmax;
            }
            target = Mathf.Min(target, Mathf.Sqrt(2f * JackalBody.DecelerationMS2 * Mathf.Max(0f, distanceToStop - JackalBody.CornerReachM)) + 0.05f);
            float rate = target > _speed ? JackalBody.AccelerationMS2 : JackalBody.DecelerationMS2;
            _speed = Mathf.MoveTowards(_speed, target, rate * dt);
            float lookahead = Mathf.Max(0.05f, Mathf.Min(JackalBody.LookaheadM, toLook.magnitude));
            float curvature = 2f * Mathf.Sin(alpha) / lookahead;
            _yawRate = Mathf.Clamp(_speed * curvature, -JackalBody.MaxYawRateRadS, JackalBody.MaxYawRateRadS);
            _drive.Command(_speed, _yawRate);
        }

        /// <summary>The lookahead point, and the path length from the robot to the next stop corner or the end.</summary>
        private Vector3 LookaheadPoint(Vector3 p, out float distanceToStop)
        {
            int last = PathCorners.Length - 1;
            Vector3 start = Planar(PathCorners[Math.Max(0, _next - 1)]);
            Vector3 end = Planar(PathCorners[_next]);
            Vector3 seg = end - start;
            float lengthSq = seg.sqrMagnitude;
            float u = lengthSq < 1e-8f ? 1f : Mathf.Clamp01(Vector3.Dot(Planar(p) - start, seg) / lengthSq);
            Vector3 from = start + u * seg;
            float remaining = JackalBody.LookaheadM;
            Vector3 point = from;
            int index = _next;
            distanceToStop = 0f;
            bool stopFound = false;
            float travelled = 0f;
            Vector3 cursor = from;
            while (index <= last)
            {
                Vector3 corner = Planar(PathCorners[index]);
                float step = (corner - cursor).magnitude;
                if (remaining > 0f)
                {
                    if (step >= remaining)
                    {
                        point = cursor + (corner - cursor).normalized * remaining;
                        remaining = 0f;
                    }
                    else
                    {
                        remaining -= step;
                        point = corner;
                    }
                }
                travelled += step;
                if (!stopFound && (index == last || IsStopCorner(index)))
                {
                    distanceToStop = travelled;
                    stopFound = true;
                    if (remaining > 0f)
                    {
                        remaining = 0f; // never cut past a stop corner
                    }
                }
                if (stopFound && remaining <= 0f)
                {
                    break;
                }
                cursor = corner;
                index++;
            }
            if (!stopFound)
            {
                distanceToStop = travelled;
            }
            return point;
        }
    }
}
