// What each robot kind contributes to its telemetry row (S3-B27; 05 §12.1).
//
// The runner fills the columns every robot has (time, root pose, tilt, velocity, speed, the cost, the
// props' penetration); a robot source fills its own groups: navigation, penetration and contacts, the
// humanoid's feet and limbs, the Jackal's wheels (S3-B25 adds JackalTelemetry). A group that does not
// apply is left empty, never zero.

using System;
using System.Collections.Generic;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Jackal;
using SceneLab.V2.Scene;
using UnityEngine;
using UnityEngine.AI;

namespace SceneLab.V2.Episode
{
    /// <summary>State the runner computes once per step and every robot source reads.</summary>
    public sealed class StepContext
    {
        public int Step;
        public double TimeS;

        /// <summary>The worst penetration of any prop (mover or dynamic object) this step, scene-wide.</summary>
        public float PropMaxPenetrationM;
    }

    public interface IRobotTelemetry
    {
        string RobotId { get; }

        /// <summary>The body whose pose is the robot's: the CharacterController's object, the Jackal's chassis (its ArticulationBody root).</summary>
        Transform Root { get; }

        /// <summary>The direction the robot faces, projected on the ground plane and normalised.</summary>
        Vector3 PlanarForward { get; }

        /// <summary>The NavMesh agent type the robot plans on, used for the navtrace's route.</summary>
        int AgentTypeId { get; }

        /// <summary>
        /// True when the physics engine integrates the robot (an ArticulationBody): its telemetry follows a run's first physics
        /// steps, so two runs in one editor session are not bit-identical (artifacts/jackal-reproducibility-r1). False for a robot
        /// the controller places (the humanoid, the placeholder box).
        /// </summary>
        bool PhysicsDriven { get; }

        /// <summary>Starts the robot's controller; called once, just before the step that ends the pre-roll.</summary>
        void BeginEpisode();

        /// <summary>The route targets still ahead of the robot (the next waypoint onwards, then the goal); empty when it has none.</summary>
        void RemainingTargets(List<Vector3> into);

        /// <summary>Fills the robot-specific groups of <paramref name="row"/> (the common columns are set already).</summary>
        void Fill(TelemetryRow row, StepContext context);
    }

    public static class RobotTelemetryFactory
    {
        public static IRobotTelemetry For(GameObject robot, string robotId)
        {
            var humanoid = robot.GetComponent<HumanoidDriver>();
            if (humanoid != null)
            {
                return new HumanoidTelemetry(robot, robotId, humanoid);
            }
            var jackal = robot.GetComponent<JackalDriver>();
            if (jackal != null)
            {
                return new JackalTelemetry(robot, robotId, jackal);
            }
            return new PlainRobotTelemetry(robot, robotId);
        }

        public static Vector3 Planar(Vector3 forward)
        {
            forward.y = 0f;
            return forward.sqrMagnitude > 1e-12f ? forward.normalized : Vector3.forward;
        }

        public static string PathStatusName(NavMeshPathStatus status)
        {
            switch (status)
            {
                case NavMeshPathStatus.PathComplete: return "complete";
                case NavMeshPathStatus.PathPartial: return "partial";
                default: return "invalid";
            }
        }
    }

    /// <summary>A robot with no driver (the placeholder box): pose, contacts of its colliders, no navigation.</summary>
    public sealed class PlainRobotTelemetry : IRobotTelemetry
    {
        private readonly List<Collider> _colliders = new List<Collider>();
        private readonly ContactAccumulator _contacts = new ContactAccumulator();
        private readonly int _allowed = ContactProbe.RobotAllowedMask();

        public PlainRobotTelemetry(GameObject robot, string robotId)
        {
            RobotId = robotId;
            Root = robot.transform;
            foreach (var collider in robot.GetComponentsInChildren<Collider>())
            {
                if (!collider.isTrigger && !(collider is CharacterController))
                {
                    _colliders.Add(collider);
                }
            }
        }

        public string RobotId { get; }

        public Transform Root { get; }

        public Vector3 PlanarForward => RobotTelemetryFactory.Planar(Root.forward);

        public int AgentTypeId => 0;

        public bool PhysicsDriven => false;

        public void BeginEpisode()
        {
        }

        public void RemainingTargets(List<Vector3> into)
        {
        }

        public void Fill(TelemetryRow row, StepContext context)
        {
            _contacts.Reset();
            foreach (var collider in _colliders)
            {
                ContactProbe.Query(collider, _allowed, Root, RobotId, _contacts);
            }
            row.Set(TelemetryColumns.PathStatus, "none");
            row.Set(TelemetryColumns.RobotMaxPenM, _contacts.MaxPenetrationM);
            row.Set(TelemetryColumns.ContactCount, _contacts.PairCount);
            row.Set(TelemetryColumns.WorstPairId, _contacts.WorstPair);
        }
    }

    /// <summary>The kinematic humanoid: its controller's path, the body mirror and limb capsules, the feet.</summary>
    public sealed class HumanoidTelemetry : IRobotTelemetry
    {
        private readonly HumanoidDriver _driver;
        private readonly HumanoidRig _rig;
        private readonly ContactAccumulator _contacts = new ContactAccumulator();
        private readonly int _allowed = ContactProbe.RobotAllowedMask();
        private readonly int _support = ContactProbe.Mask(SceneLayers.Support);
        private readonly CapsuleCollider _footL;
        private readonly CapsuleCollider _footR;
        private readonly Transform _toeL;
        private readonly Transform _toeR;
        private readonly Animator _animator;
        private readonly bool _hasSpeedParameter;
        private PathProgress.Point[] _points = new PathProgress.Point[32];

        public HumanoidTelemetry(GameObject robot, string robotId, HumanoidDriver driver)
        {
            RobotId = robotId;
            Root = robot.transform;
            _driver = driver;
            _rig = robot.GetComponent<HumanoidRig>();
            if (_rig == null)
            {
                throw new InvalidOperationException($"{robotId}: a humanoid driver without a HumanoidRig");
            }
            _footL = Foot("foot_l");
            _footR = Foot("foot_r");
            // The toe bones and the Animator's Speed parameter (DM4a, the soft foot-skating gate): only an avatar with a Humanoid rig has toe bones, and only a controller with a Speed
            // parameter has anim_speed; the placeholder rig has neither and leaves the nine cells empty, like the Jackal.
            _animator = robot.GetComponentInChildren<Animator>();
            if (_animator != null && _animator.avatar != null && _animator.avatar.isHuman)
            {
                _toeL = _animator.GetBoneTransform(HumanBodyBones.LeftToes);
                _toeR = _animator.GetBoneTransform(HumanBodyBones.RightToes);
                if (_toeL == null || _toeR == null)
                {
                    _toeL = null;
                    _toeR = null;
                }
            }
            if (_animator != null && _animator.runtimeAnimatorController != null)
            {
                foreach (var parameter in _animator.parameters)
                {
                    if (parameter.type == AnimatorControllerParameterType.Float && parameter.name == HumanoidDriver.SpeedParameter)
                    {
                        _hasSpeedParameter = true;
                    }
                }
            }
        }

        public string RobotId { get; }

        public Transform Root { get; }

        public Vector3 PlanarForward => RobotTelemetryFactory.Planar(Root.forward);

        public int AgentTypeId => _driver.AgentTypeId;

        public bool PhysicsDriven => false;

        public void BeginEpisode()
        {
            _driver.Begin();
        }

        public void RemainingTargets(List<Vector3> into)
        {
            if (_driver.Arrived)
            {
                return;
            }
            for (int i = _driver.TargetIndex; i < _driver.route.Count; i++)
            {
                into.Add(_driver.route[i]);
            }
        }

        private CapsuleCollider Foot(string segment)
        {
            string name = HumanoidBody.Limb(segment);
            foreach (var capsule in _rig.limbs)
            {
                if (capsule.name == name)
                {
                    return capsule;
                }
            }
            return null;
        }

        public void Fill(TelemetryRow row, StepContext context)
        {
            FillNavigation(row);

            // DM2a: the kinematic body mirror's depth plus the controller's own contacts with non-support colliders.
            _contacts.Reset();
            ContactProbe.Query(_rig.body, _allowed, Root, RobotId, _contacts);
            foreach (var other in _driver.StepContacts)
            {
                _contacts.AddTouch(RobotId + "|" + ContactProbe.OwnerId(other));
            }
            float bodyPenetration = _contacts.MaxPenetrationM;
            string worstPair = _contacts.WorstPair;
            row.Set(TelemetryColumns.RobotMaxPenM, bodyPenetration);
            row.Set(TelemetryColumns.ContactCount, _contacts.PairCount);

            // DM2b: the limb and hand capsules' depth and the smallest surface distance, capped at 0.25 m.
            float limbPenetration = SwingEnvelope.LimbPenetration(_rig, _allowed, out _, out Collider limbOther);
            float margin = SwingEnvelope.MinLimbMargin(_rig, _allowed, (float)TelemetryColumns.LimbMarginCapM, out _);
            margin = float.IsInfinity(margin) ? (float)TelemetryColumns.LimbMarginCapM
                : Mathf.Clamp(margin, 0f, (float)TelemetryColumns.LimbMarginCapM);
            row.Set(TelemetryColumns.LimbMaxPenM, limbPenetration);
            row.Set(TelemetryColumns.LimbMinMarginM, margin);
            if (limbOther != null && limbPenetration > bodyPenetration)
            {
                worstPair = RobotId + "|" + ContactProbe.OwnerId(limbOther);
            }
            row.Set(TelemetryColumns.WorstPairId, worstPair);

            // Feet: the lowest point of each foot capsule, and the support surface under it (D9 sinks the feet).
            FillFoot(row, _footL, TelemetryColumns.FootLY, TelemetryColumns.FloorLY);
            FillFoot(row, _footR, TelemetryColumns.FootRY, TelemetryColumns.FloorRY);
            if (_rig.pelvis != null)
            {
                row.Set(TelemetryColumns.PelvisY, _rig.pelvis.position.y);
            }
            if (_rig.chest != null)
            {
                row.Set(TelemetryColumns.TorsoUpY, _rig.chest.up.y);
            }

            // The toe bones (DM4a): world metres at the instant the row is complete (after this step's animation), and the support surface under each toe itself (the floor_* columns are under the
            // capsule's middle); the Animator's Speed parameter of the step (the value the blend tree was driven with: it differs from speed_m_s when the clip is not driven by the path's speed).
            if (_toeL != null && _toeR != null)
            {
                FillToe(row, _toeL, TelemetryColumns.ToeLX, TelemetryColumns.ToeLY, TelemetryColumns.ToeLZ, TelemetryColumns.ToeFloorLY);
                FillToe(row, _toeR, TelemetryColumns.ToeRX, TelemetryColumns.ToeRY, TelemetryColumns.ToeRZ, TelemetryColumns.ToeFloorRY);
            }
            if (_hasSpeedParameter)
            {
                row.Set(TelemetryColumns.AnimSpeed, _animator.GetFloat(HumanoidDriver.SpeedParameter));
            }
        }

        private void FillToe(TelemetryRow row, Transform toe, string xColumn, string yColumn, string zColumn, string floorColumn)
        {
            Vector3 position = toe.position;
            row.Set(xColumn, position.x);
            row.Set(yColumn, position.y);
            row.Set(zColumn, position.z);
            if (Physics.Raycast(position + Vector3.up * 1.0f, Vector3.down, out RaycastHit hit, 3f, _support, QueryTriggerInteraction.Ignore))
            {
                row.Set(floorColumn, hit.point.y);
            }
        }

        private void FillNavigation(TelemetryRow row)
        {
            NavigationColumns.Fill(row, _driver.running, _driver.Arrived, _driver.PathCorners,
                _driver.PathStatus, Root.position, ref _points);
        }

        private void FillFoot(TelemetryRow row, CapsuleCollider foot, string footColumn, string floorColumn)
        {
            if (foot == null)
            {
                return;
            }
            SwingEnvelope.Ends(foot, out Vector3 a, out Vector3 b, out float radius);
            float sole = Mathf.Min(a.y, b.y) - radius;
            row.Set(footColumn, sole);
            Vector3 origin = 0.5f * (a + b) + Vector3.up * 1.0f;
            if (Physics.Raycast(origin, Vector3.down, out RaycastHit hit, 3f, _support, QueryTriggerInteraction.Ignore))
            {
                row.Set(floorColumn, hit.point.y);
            }
        }
    }

    /// <summary>The navigation columns every controller with a corner list fills the same way.</summary>
    public static class NavigationColumns
    {
        public static void Fill(TelemetryRow row, bool started, bool arrived, Vector3[] corners, NavMeshPathStatus status,
            Vector3 position, ref PathProgress.Point[] buffer)
        {
            if (!started || corners == null || corners.Length == 0)
            {
                row.Set(TelemetryColumns.PathStatus, "none");
                return;
            }
            row.Set(TelemetryColumns.PathStatus, RobotTelemetryFactory.PathStatusName(status));
            if (arrived)
            {
                row.Set(TelemetryColumns.RemainingDistanceM, 0.0);
                row.Set(TelemetryColumns.CornerIndex, corners.Length - 1);
                return;
            }
            if (buffer.Length < corners.Length)
            {
                buffer = new PathProgress.Point[corners.Length];
            }
            for (int i = 0; i < corners.Length; i++)
            {
                buffer[i].X = corners[i].x;
                buffer[i].Z = corners[i].z;
            }
            PathProgress.Locate(buffer, corners.Length, position.x, position.z, out double remaining, out int next);
            row.Set(TelemetryColumns.RemainingDistanceM, remaining);
            row.Set(TelemetryColumns.CornerIndex, next);
        }
    }

    /// <summary>The Jackal: wheel contacts, the follower's path, contacts of its colliders against everything but the ground.</summary>
    public sealed class JackalTelemetry : IRobotTelemetry
    {
        private readonly JackalDriver _driver;
        private readonly JackalDrive _drive;
        private readonly Transform _holder;
        private readonly List<Collider> _colliders = new List<Collider>();
        private readonly ContactAccumulator _contacts = new ContactAccumulator();
        private readonly int _allowed = ContactProbe.RobotAllowedMask();
        private PathProgress.Point[] _points = new PathProgress.Point[32];

        public JackalTelemetry(GameObject robot, string robotId, JackalDriver driver)
        {
            RobotId = robotId;
            _holder = robot.transform;
            _driver = driver;
            _drive = robot.GetComponent<JackalDrive>();
            foreach (var collider in robot.GetComponentsInChildren<Collider>())
            {
                if (!collider.isTrigger && !(collider is CharacterController))
                {
                    _colliders.Add(collider);
                }
            }
        }

        public string RobotId { get; }

        public Transform Root => _drive.Root;

        public Vector3 PlanarForward => _drive.Forward;

        public int AgentTypeId => _driver.AgentTypeId;

        public bool PhysicsDriven => true;

        public void BeginEpisode()
        {
            _driver.Begin();
        }

        public void RemainingTargets(List<Vector3> into)
        {
            if (_driver.Arrived)
            {
                return;
            }
            for (int i = _driver.TargetIndex; i < _driver.route.Count; i++)
            {
                into.Add(_driver.route[i]);
            }
        }

        public void Fill(TelemetryRow row, StepContext context)
        {
            row.Set(TelemetryColumns.WheelGroundedFl, _drive.contacts[0].Consume() ? 1 : 0);
            row.Set(TelemetryColumns.WheelGroundedFr, _drive.contacts[1].Consume() ? 1 : 0);
            row.Set(TelemetryColumns.WheelGroundedRl, _drive.contacts[2].Consume() ? 1 : 0);
            row.Set(TelemetryColumns.WheelGroundedRr, _drive.contacts[3].Consume() ? 1 : 0);
            NavigationColumns.Fill(row, _driver.running, _driver.Arrived, _driver.PathCorners,
                _driver.PathStatus, Root.position, ref _points);
            _contacts.Reset();
            foreach (var collider in _colliders)
            {
                ContactProbe.Query(collider, _allowed, _holder, RobotId, _contacts);
            }
            row.Set(TelemetryColumns.RobotMaxPenM, _contacts.MaxPenetrationM);
            row.Set(TelemetryColumns.ContactCount, _contacts.PairCount);
            row.Set(TelemetryColumns.WorstPairId, _contacts.WorstPair);
        }
    }
}
