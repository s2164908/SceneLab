// The humanoid's reference controller, humanoid_navmesh_cc_v1 (S3-B26; 05 §5.2).
//
// A NavMeshAgent with updatePosition = false plans the path and gives the desired velocity; the
// CharacterController moves the body, so there is one transform authority. Reference settings
// (design judgment, frozen after T9): no local avoidance, autoRepath on plus an owned replan every
// 1.0 s, stoppingDistance 0.1 m, acceleration 8 m/s^2, angularSpeed 120 deg/s, autoBraking on. Held-out
// seed 66 changes exactly avoidance (high quality) and the replan interval (0.5 s): ApplyHeldOutSwap.
// The driver steps only from FixedUpdate, so with Time.captureDeltaTime = fixedDeltaTime = 0.02 each
// frame is one deterministic step. Begin() only arms the driver: the first FixedUpdate after it warps the
// agent and plans, and the body moves from the next one, whatever point in the frame Begin() was called
// from (the first real run found replays offset by one step when it mattered). Paths come from a
// synchronous NavMesh.CalculatePath handed to the agent with SetPath, never from the asynchronous
// SetDestination. Waypoints are visited in order, then the goal.

using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;

namespace SceneLab.V2.Humanoid
{
    [DisallowMultipleComponent]
    [RequireComponent(typeof(CharacterController))]
    public sealed class HumanoidDriver : MonoBehaviour
    {
        public const float StoppingDistanceM = 0.1f;
        public const float AccelerationMS2 = 8f;
        public const float AngularSpeedDegS = 120f;
        public const float ReplanIntervalS = 1.0f;
        public const float HeldOutReplanIntervalS = 0.5f;
        /// <summary>An intermediate waypoint counts as reached within this distance.</summary>
        public const float WaypointReachM = 0.3f;

        public float maxSpeed = 1.2f;
        public List<Vector3> route = new List<Vector3>();
        public float replanIntervalS = ReplanIntervalS;
        public bool running;

        public int TargetIndex { get; private set; }
        public bool Arrived { get; private set; }
        public float YawRateDegPerS { get; private set; }
        public float Speed { get; private set; }
        public float DistanceWalked { get; private set; }
        public CollisionFlags LastFlags { get; private set; }

        /// <summary>The corners of the path the agent follows now (the last successful Plan), or null before the first.</summary>
        public Vector3[] PathCorners { get; private set; }

        public int AgentTypeId => _agent == null ? 0 : _agent.agentTypeID;

        /// <summary>
        /// The colliders outside the Support, Robot and Limb layers that the CharacterController touched in the
        /// last step (OnControllerColliderHit): telemetry v2 counts them as contacts, because a controller
        /// slides along a wall and so reports no penetration (05 §11.2).
        /// </summary>
        public IReadOnlyList<Collider> StepContacts => _stepContacts;

        public const string SpeedParameter = "Speed";
        public const string MotionSpeedParameter = "MotionSpeed";

        private Animator _animator;
        private NavMeshAgent _agent;
        private CharacterController _controller;
        private HumanoidRig _rig;
        private float _sinceReplan;

        /// <summary>Configures the NavMeshAgent with the reference settings; call once before Begin.</summary>
        public NavMeshAgent Configure(int agentTypeId, float agentRadius)
        {
            _controller = GetComponent<CharacterController>();
            _rig = GetComponent<HumanoidRig>();
            _animator = GetComponentInChildren<Animator>();
            _agent = GetComponent<NavMeshAgent>();
            if (_agent == null)
            {
                // An agent added to an active object binds at once to agent type 0, which the bake may not
                // have; add it inactive and let it bind when the object is re-enabled with the right type.
                bool active = gameObject.activeSelf;
                gameObject.SetActive(false);
                _agent = gameObject.AddComponent<NavMeshAgent>();
                _agent.agentTypeID = agentTypeId;
                gameObject.SetActive(active);
            }
            _agent.agentTypeID = agentTypeId;
            _agent.radius = agentRadius;
            _agent.height = HumanoidBody.Height;
            _agent.speed = maxSpeed;
            _agent.acceleration = AccelerationMS2;
            _agent.angularSpeed = AngularSpeedDegS;
            _agent.stoppingDistance = StoppingDistanceM;
            _agent.autoBraking = true;
            _agent.autoRepath = true;
            _agent.obstacleAvoidanceType = ObstacleAvoidanceType.NoObstacleAvoidance;
            _agent.updatePosition = false;
            _agent.updateRotation = false;
            return _agent;
        }

        /// <summary>The held-out controller swap of seed 66 (05 §13): exactly two fields change.</summary>
        public void ApplyHeldOutSwap()
        {
            _agent.obstacleAvoidanceType = ObstacleAvoidanceType.HighQualityObstacleAvoidance;
            replanIntervalS = HeldOutReplanIntervalS;
        }

        public void Begin()
        {
            if (_agent == null)
            {
                throw new System.InvalidOperationException("HumanoidDriver.Configure must run before Begin");
            }
            int layer = gameObject.layer;
            int limb = LayerMask.NameToLayer("Limb");
            if (limb >= 0)
            {
                // The controller never collides with its own limb capsules (05 §5.2).
                Physics.IgnoreLayerCollision(layer, limb, true);
            }
            TargetIndex = 0;
            Arrived = route.Count == 0;
            _armed = true;
            running = true;
        }

        private bool _armed;
        private readonly List<Collider> _stepContacts = new List<Collider>();
        // Created on first use: Unity objects must not be built in a MonoBehaviour's field initialisers.
        private NavMeshPath _path;

        public NavMeshPathStatus PathStatus => _path == null ? NavMeshPathStatus.PathInvalid : _path.status;

        private void Plan()
        {
            if (TargetIndex < route.Count)
            {
                _path = _path ?? new NavMeshPath();
                var filter = new NavMeshQueryFilter { agentTypeID = _agent.agentTypeID, areaMask = _agent.areaMask };
                if (NavMesh.CalculatePath(transform.position, route[TargetIndex], filter, _path) && _path.corners.Length > 0)
                {
                    _agent.SetPath(_path);
                    PathCorners = _path.corners;
                }
            }
            _sinceReplan = 0f;
        }

        private void SetFloat(string name, float value)
        {
            foreach (var parameter in _animator.parameters)
            {
                if (parameter.type == AnimatorControllerParameterType.Float && parameter.name == name)
                {
                    _animator.SetFloat(name, value);
                    return;
                }
            }
        }

        private void OnControllerColliderHit(ControllerColliderHit hit)
        {
            var other = hit.collider;
            if (other == null || _stepContacts.Contains(other))
            {
                return;
            }
            int layer = other.gameObject.layer;
            if (layer == LayerMask.NameToLayer("Support") || layer == gameObject.layer || layer == LayerMask.NameToLayer("Limb"))
            {
                return;
            }
            _stepContacts.Add(other);
            if (_hitsLogged < MaxHitLogs)
            {
                // What the controller touched, for the first few contacts of a run (the contact column says only which collider): the collider's box, the contact point and normal, the controller's own box and the robot's position.
                _hitsLogged++;
                Debug.Log($"HUMANOID_HIT {other.name} collider_bounds={other.bounds} point={hit.point} normal={hit.normal} controller_bounds={_controller.bounds} root={transform.position} "
                    + $"controller(height={_controller.height} radius={_controller.radius} center={_controller.center} skin={_controller.skinWidth} step={_controller.stepOffset}) t={Time.fixedTime}");
            }
        }

        private const int MaxHitLogs = 12;
        private static int _hitsLogged;

        private void FixedUpdate()
        {
            if (!running || _agent == null)
            {
                return;
            }
            float dt = Time.fixedDeltaTime;
            if (_armed)
            {
                // The start step: warp and plan; the body first moves on the next step.
                _armed = false;
                _agent.Warp(transform.position);
                Plan();
                return;
            }
            _agent.nextPosition = transform.position;
            if (!Arrived)
            {
                Vector3 target = route[TargetIndex];
                Vector3 offset = target - transform.position;
                offset.y = 0f;
                bool last = TargetIndex == route.Count - 1;
                if (offset.magnitude <= (last ? StoppingDistanceM : WaypointReachM))
                {
                    if (last)
                    {
                        Arrived = true;
                    }
                    else
                    {
                        TargetIndex++;
                        Plan();
                    }
                }
                _sinceReplan += dt;
                if (_sinceReplan >= replanIntervalS - 1e-6f)
                {
                    Plan();
                }
            }
            Vector3 velocity = Arrived ? Vector3.zero : _agent.desiredVelocity;
            velocity.y = 0f;
            if (velocity.magnitude > maxSpeed)
            {
                velocity = velocity.normalized * maxSpeed;
            }
            float yawBefore = transform.eulerAngles.y;
            if (velocity.sqrMagnitude > 1e-6f)
            {
                var heading = Quaternion.LookRotation(velocity, Vector3.up);
                transform.rotation = Quaternion.RotateTowards(transform.rotation, heading, AngularSpeedDegS * dt);
            }
            Vector3 before = transform.position;
            _stepContacts.Clear();
            // A small downward component keeps the controller grounded on flat floors.
            LastFlags = _controller.Move(velocity * dt + Vector3.down * 0.01f);
            Vector3 moved = transform.position - before;
            moved.y = 0f;
            Speed = moved.magnitude / dt;
            DistanceWalked += moved.magnitude;
            YawRateDegPerS = Mathf.DeltaAngle(yawBefore, transform.eulerAngles.y) / dt;
            if (_rig != null && _rig.procedural)
            {
                _rig.Advance(moved.magnitude);
                _rig.Pose(_rig.phase, Speed, YawRateDegPerS);
            }
            else if (_animator != null && _animator.runtimeAnimatorController != null)
            {
                // Starter Assets' blend tree reads Speed and MotionSpeed (checked at T8).
                SetFloat(SpeedParameter, Speed);
                SetFloat(MotionSpeedParameter, 1f);
            }
        }
    }
}
