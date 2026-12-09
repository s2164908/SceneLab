// Five revolute joints and a two-finger prismatic gripper mounted on the admitted Jackal.
// The analytic solver chooses joint targets; PhysX owns the actual link motion.

using System;
using System.Collections.Generic;
using SceneLab.V3.Episode;
using SceneLab.V3.Grasp;
using SceneLab.V3.Materials;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Arm
{
    public readonly struct ArmSolveV3
    {
        public readonly bool reachable;
        public readonly float baseYawRad;
        public readonly float shoulderPitchRad;
        public readonly float elbowPitchRad;
        public readonly float wristPitchRad;
        public readonly float wristRollRad;
        public readonly Vector3 wristCenter;

        public ArmSolveV3(
            bool reachable,
            float baseYawRad,
            float shoulderPitchRad,
            float elbowPitchRad,
            float wristPitchRad,
            float wristRollRad,
            Vector3 wristCenter)
        {
            this.reachable = reachable;
            this.baseYawRad = baseYawRad;
            this.shoulderPitchRad = shoulderPitchRad;
            this.elbowPitchRad = elbowPitchRad;
            this.wristPitchRad = wristPitchRad;
            this.wristRollRad = wristRollRad;
            this.wristCenter = wristCenter;
        }
    }

    public static class AnalyticIk5V3
    {
        public const float UpperLengthM = 0.26f;
        public const float LowerLengthM = 0.24f;
        public const float WristLengthM = 0.18f;

        public static ArmSolveV3 Solve(
            Vector3 targetLocal,
            float wristRollRad = 0f,
            float upperLengthM = UpperLengthM,
            float lowerLengthM = LowerLengthM,
            float wristLengthM = WristLengthM)
        {
            if (upperLengthM <= 0f || lowerLengthM <= 0f || wristLengthM < 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(upperLengthM));
            }

            // The wrist points down so every grasp is top-down, as required by grammar v1.
            Vector3 wristTarget = targetLocal + Vector3.up * wristLengthM;
            float horizontal = Mathf.Sqrt(
                wristTarget.x * wristTarget.x + wristTarget.z * wristTarget.z);
            float yaw = horizontal > 1e-6f ? Mathf.Atan2(wristTarget.x, wristTarget.z) : 0f;
            float radial = Mathf.Sqrt(horizontal * horizontal + wristTarget.y * wristTarget.y);
            float minimum = Mathf.Abs(upperLengthM - lowerLengthM);
            float maximum = upperLengthM + lowerLengthM;
            bool reachable = radial >= minimum && radial <= maximum;
            float constrained = Mathf.Clamp(radial, minimum + 1e-5f, maximum - 1e-5f);
            float elbowCos = Mathf.Clamp(
                (constrained * constrained - upperLengthM * upperLengthM -
                 lowerLengthM * lowerLengthM) /
                (2f * upperLengthM * lowerLengthM),
                -1f,
                1f);
            float elbow = Mathf.Acos(elbowCos);
            float shoulder =
                Mathf.Atan2(wristTarget.y, horizontal) -
                Mathf.Atan2(
                    lowerLengthM * Mathf.Sin(elbow),
                    upperLengthM + lowerLengthM * Mathf.Cos(elbow));
            float chainPitch = shoulder + elbow;
            const float toolPitch = -Mathf.PI * 0.5f;
            return new ArmSolveV3(
                reachable,
                yaw,
                -shoulder,
                -elbow,
                -(toolPitch - chainPitch),
                wristRollRad,
                wristTarget);
        }
    }

    public sealed class JackalArm5V3 : MonoBehaviour, IActuatorSourceV3, IEpisodeMetricsV3
    {
        public const string RigName = "jackal_arm_5dof";
        public const int RevoluteJointCount = 5;
        public const int TotalArticulationCount =
            RevoluteJointCount + 3; // immovable mount, five driven revolute links, two fingers
        // Pads hang below the wrist along the tool axis (local +Z, which IK points straight
        // down). Their centre is the tool centre point that SetTargetWorld places.
        // Open: the inner pad faces are 0.101 m from the centre, 41 mm clear of a 0.12 m object on each
        // side, so the descent beside it touches nothing even with the tool a centimetre off.
        public const float FingerOpenHalfWidthM = 0.11f;
        public const float FingerClosedDisplacementM = 0.05f;
        public const float FingerClosedHalfWidthM =
            FingerOpenHalfWidthM - FingerClosedDisplacementM;
        // Half the 0.045 m wrist cube plus half the 0.12 m box and margin: the wrist must clear the
        // top of an object whose mid-height the pads straddle.
        public const float ToolCenterOffsetM = 0.11f;
        // Mount height above the chassis origin. The placeholder chassis top is 0.45 m above the
        // ground; the shoulder sits 0.10 m above it so a held 0.12 m object can be lifted clear.
        public const float MountHeightM = 0.30f;
        public const float YawLimitDegrees = 270f;

        // (stiffness N.m/rad, damping N.m.s/rad, force limit N.m). A 4 kg arm on a 22 kg robot: the
        // limits are sized to the arm's inertia, not to a rigid mount, so the reaction torque on
        // the chassis stays below what the wheels' friction holds (about 40 N.m).
        // The links carry gravity. Worst case, fully extended with the 0.4 kg object, the holding
        // torques are about 11 N.m (shoulder), 6 N.m (elbow) and 2.2 N.m (wrist pitch); the force
        // limits are the class of a small research arm (50 / 40 / 15 N.m) and the stiffness is
        // chosen so the droop is a few millimetres at the tool (0.5 deg at the shoulder).
        private static readonly Vector3 YawDrive = new Vector3(600f, 45f, 30f);
        private static readonly Vector3 ShoulderDrive = new Vector3(1500f, 120f, 50f);
        private static readonly Vector3 ElbowDrive = new Vector3(1000f, 80f, 40f);
        private static readonly Vector3 WristPitchDrive = new Vector3(300f, 25f, 15f);
        private static readonly Vector3 WristRollDrive = new Vector3(60f, 8f, 6f);
        // Finger force limit, N (docs/stage31/actuator_limits.md).
        public const float FingerForceLimitN = 20f;
        public static readonly Vector3 PadSizeM = new Vector3(0.018f, 0.04f, 0.08f);

        // The drive force the solver applied to each arm joint and finger in the step just simulated (K2),
        // against the force limits above.
        public void SampleActuators(ActuatorSinkV3 sink)
        {
            sink.Add("arm_yaw_nm", sink.DriveForce(yawJoint), YawDrive.z);
            sink.Add("arm_shoulder_nm", sink.DriveForce(shoulderJoint), ShoulderDrive.z);
            sink.Add("arm_elbow_nm", sink.DriveForce(elbowJoint), ElbowDrive.z);
            sink.Add("arm_wrist_pitch_nm", sink.DriveForce(wristPitchJoint), WristPitchDrive.z);
            sink.Add("arm_wrist_roll_nm", sink.DriveForce(wristRollJoint), WristRollDrive.z);
            sink.Add("finger_left_n", sink.DriveForce(leftFinger), FingerForceLimitN);
            sink.Add("finger_right_n", sink.DriveForce(rightFinger), FingerForceLimitN);
        }

        public ArticulationBody baseJoint;
        public ArticulationBody yawJoint;
        public ArticulationBody shoulderJoint;
        public ArticulationBody elbowJoint;
        public ArticulationBody wristPitchJoint;
        public ArticulationBody wristRollJoint;
        public ArticulationBody leftFinger;
        public ArticulationBody rightFinger;
        public ContactGatedGraspV3 grasp;

        [Range(0f, 1f)]
        public float gripClosed;
        public bool lastTargetReachable;
        public Vector3 lastTargetLocal;

        private float _wristRollTarget;

        private void Start()
        {
            Transform existing = FindDescendant(transform, RigName);
            if (existing == null)
            {
                return;
            }
            Bind(existing.gameObject);
            RestoreRigLayout();
            HoldPose();
            // IgnoreCollision is a Physics runtime state, not serialized scene data. Reapply the
            // internal pair table after every scene load, including the contact-gated pads.
            IgnoreInternalCollisions();
        }

        // mount: the Jackal's mid_mount frame. With a mount the arm joins the robot's articulation
        // (a fixed mount joint on the chassis); without one the arm is a free-standing articulation
        // with an immovable base (the standalone arm tests).
        public void BuildRig(PhysicsMaterialLibraryV3 materials = null, Transform mount = null)
        {
            Transform existing = FindDescendant(transform, RigName);
            if (existing != null)
            {
                Bind(existing.gameObject);
                IgnoreInternalCollisions();
                return;
            }

            var rig = new GameObject(RigName);
            if (mount != null)
            {
                rig.transform.SetParent(mount, false);
                rig.transform.position = mount.position;
                // World-aligned like the holder, whatever frame the importer gave the chassis.
                rig.transform.rotation = transform.rotation;
            }
            else
            {
                rig.transform.SetParent(transform, false);
                rig.transform.localPosition = new Vector3(0f, MountHeightM, -0.12f);
            }

            baseJoint = Joint(
                rig.transform,
                "base_yaw",
                Vector3.zero,
                Vector3.up,
                new Vector3(0.08f, 0.08f, 0.08f),
                mount == null,
                materials,
                "arm_link_0");
            if (mount != null)
            {
                baseJoint.jointType = ArticulationJointType.FixedJoint;
            }
            yawJoint = Joint(
                baseJoint.transform,
                "arm_yaw",
                Vector3.zero,
                Vector3.up,
                new Vector3(0.07f, 0.07f, 0.07f),
                false,
                materials,
                "arm_link_0_yaw");
            shoulderJoint = Joint(
                yawJoint.transform,
                "shoulder_pitch",
                Vector3.zero,
                Vector3.right,
                new Vector3(0.05f, 0.05f, AnalyticIk5V3.UpperLengthM),
                false,
                materials,
                "arm_link_1");
            elbowJoint = Joint(
                shoulderJoint.transform,
                "elbow_pitch",
                new Vector3(0f, 0f, AnalyticIk5V3.UpperLengthM),
                Vector3.right,
                new Vector3(0.045f, 0.045f, AnalyticIk5V3.LowerLengthM),
                false,
                materials,
                "arm_link_2");
            wristPitchJoint = Joint(
                elbowJoint.transform,
                "wrist_pitch",
                new Vector3(0f, 0f, AnalyticIk5V3.LowerLengthM),
                Vector3.right,
                new Vector3(0.04f, 0.04f, AnalyticIk5V3.WristLengthM),
                false,
                materials,
                "arm_link_3");
            wristRollJoint = Joint(
                wristPitchJoint.transform,
                "wrist_roll",
                new Vector3(0f, 0f, AnalyticIk5V3.WristLengthM),
                Vector3.forward,
                new Vector3(0.045f, 0.045f, 0.045f),
                false,
                materials,
                "arm_link_4");

            leftFinger = Joint(
                wristRollJoint.transform,
                "left_finger",
                new Vector3(-FingerOpenHalfWidthM, 0f, ToolCenterOffsetM),
                Vector3.right,
                PadSizeM,
                false,
                materials,
                "left_pad");
            rightFinger = Joint(
                wristRollJoint.transform,
                "right_finger",
                new Vector3(FingerOpenHalfWidthM, 0f, ToolCenterOffsetM),
                Vector3.right,
                PadSizeM,
                false,
                materials,
                "right_pad");
            ConfigureFinger(
                leftFinger,
                closedDisplacement: FingerClosedDisplacementM);
            ConfigureFinger(
                rightFinger,
                closedDisplacement: -FingerClosedDisplacementM);
            RestoreRigLayout();

            grasp = gameObject.GetComponent<ContactGatedGraspV3>();
            if (grasp == null)
            {
                grasp = gameObject.AddComponent<ContactGatedGraspV3>();
            }
            grasp.Configure(
                leftFinger.GetComponentInChildren<GraspPadV3>(),
                rightFinger.GetComponentInChildren<GraspPadV3>());
            grasp.holder = wristRollJoint;
            SetGrip(0f);
            HoldPose();
            IgnoreInternalCollisions();
        }

        // Midpoint between the two pads: the point SetTargetWorld places.
        public Vector3 ToolCenterWorld
        {
            get
            {
                if (leftFinger == null || rightFinger == null)
                {
                    return transform.position;
                }
                return (leftFinger.transform.position + rightFinger.transform.position) * 0.5f;
            }
        }

        // The highest tool-centre height reachable at a horizontal radius from the arm axis
        // while the wrist centre stays within reachM of the shoulder.
        public float MaxToolHeightAtRadius(float radiusM, float reachM)
        {
            float vertical = Mathf.Sqrt(Mathf.Max(0f, reachM * reachM - radiusM * radiusM));
            return baseJoint.transform.position.y + vertical -
                   AnalyticIk5V3.WristLengthM - ToolCenterOffsetM;
        }

        // targetWorld is the tool centre point (the pad midpoint), not the wrist.
        // yawHintRad: the commanded yaw may be any equivalent angle within the joint's +/-270 degree
        // range; it takes the one nearest the hint, so a swing can go round the back of the robot.
        public ArmSolveV3 SetTargetWorld(
            Vector3 targetWorld,
            float wristRollRad = 0f,
            float yawHintRad = float.NaN)
        {
            if (baseJoint == null)
            {
                throw new InvalidOperationException("BuildRig must run before SetTargetWorld");
            }
            Vector3 local = baseJoint.transform.parent.InverseTransformPoint(targetWorld);
            local -= baseJoint.transform.localPosition;
            ArmSolveV3 solve = AnalyticIk5V3.Solve(
                local + Vector3.up * ToolCenterOffsetM,
                wristRollRad);
            if (!float.IsNaN(yawHintRad))
            {
                float yaw = solve.baseYawRad;
                while (yaw - yawHintRad > Mathf.PI)
                {
                    yaw -= 2f * Mathf.PI;
                }
                while (yawHintRad - yaw > Mathf.PI)
                {
                    yaw += 2f * Mathf.PI;
                }
                solve = new ArmSolveV3(
                    solve.reachable,
                    yaw,
                    solve.shoulderPitchRad,
                    solve.elbowPitchRad,
                    solve.wristPitchRad,
                    solve.wristRollRad,
                    solve.wristCenter);
            }
            lastTargetReachable = solve.reachable;
            lastTargetLocal = local;
            if (!solve.reachable)
            {
                return solve;
            }
            SetDrive(yawJoint, solve.baseYawRad * Mathf.Rad2Deg, YawDrive, YawLimitDegrees);
            SetDrive(shoulderJoint, solve.shoulderPitchRad * Mathf.Rad2Deg, ShoulderDrive);
            SetDrive(elbowJoint, solve.elbowPitchRad * Mathf.Rad2Deg, ElbowDrive);
            SetDrive(wristPitchJoint, solve.wristPitchRad * Mathf.Rad2Deg, WristPitchDrive);
            _wristRollTarget = wristRollRad * Mathf.Rad2Deg;
            // The full 180 degree swing needs 180 degrees of counter-roll plus a feedback trim.
            SetDrive(wristRollJoint, _wristRollTarget, WristRollDrive, 270f);
            return solve;
        }

        public void RequestGrasp(GameObject target)
        {
            if (grasp == null)
            {
                throw new InvalidOperationException("BuildRig must run before RequestGrasp");
            }
            grasp.RequestGrasp(target);
        }

        public void RequestRelease()
        {
            grasp?.RequestRelease();
        }

        public void SetGrip(float closed01)
        {
            gripClosed = Mathf.Clamp01(closed01);
            if (leftFinger == null || rightFinger == null)
            {
                return;
            }
            SetFingerDrive(
                leftFinger,
                FingerClosedDisplacementM * gripClosed);
            SetFingerDrive(
                rightFinger,
                -FingerClosedDisplacementM * gripClosed);
        }

        public void CollectMetrics(IDictionary<string, object> metrics)
        {
            bool hasJoint = grasp != null && grasp.joint != null;
            metrics["joint_created_on_two_pads"] =
                grasp != null && grasp.jointCreatedOnTwoPads;
            metrics["joint_removed_at_release"] =
                grasp != null && grasp.jointRemovedAtRelease;
            metrics["held_object_tracks_gripper"] =
                hasJoint && grasp.heldObjectTracksGripper;
            metrics["arm_target_reachable"] = lastTargetReachable;
            metrics["arm_target_x_m"] = lastTargetLocal.x;
            metrics["arm_target_y_m"] = lastTargetLocal.y;
            metrics["arm_target_z_m"] = lastTargetLocal.z;
            if (baseJoint != null)
            {
                metrics["arm_base_yaw_target_deg"] = yawJoint.xDrive.target;
                metrics["arm_base_yaw_actual_deg"] = JointAngleDegrees(yawJoint);
                metrics["arm_shoulder_target_deg"] = shoulderJoint.xDrive.target;
                metrics["arm_shoulder_actual_deg"] = JointAngleDegrees(shoulderJoint);
                metrics["arm_elbow_target_deg"] = elbowJoint.xDrive.target;
                metrics["arm_elbow_actual_deg"] = JointAngleDegrees(elbowJoint);
                metrics["arm_elbow_immovable"] = elbowJoint.immovable;
                metrics["arm_elbow_joint_type"] = elbowJoint.jointType.ToString();
                metrics["arm_elbow_lower_limit"] = elbowJoint.xDrive.lowerLimit;
                metrics["arm_elbow_upper_limit"] = elbowJoint.xDrive.upperLimit;
            }
            metrics["grip_closed"] = gripClosed;
            metrics["grasp_last_decision"] =
                grasp != null ? grasp.lastDecision : "no_grasp_controller";
            metrics["grasp_joint_created_t"] = grasp != null ? grasp.jointCreatedT : -1f;
            metrics["grasp_joint_removed_t"] = grasp != null ? grasp.jointRemovedT : -1f;
            metrics["grasp_pad_contact_count"] =
                grasp != null ? grasp.lastPadContactCount : 0;
        }

        private void Bind(GameObject rig)
        {
            baseJoint = FindJoint(rig.transform, "base_yaw");
            yawJoint = FindJoint(rig.transform, "arm_yaw");
            shoulderJoint = FindJoint(rig.transform, "shoulder_pitch");
            elbowJoint = FindJoint(rig.transform, "elbow_pitch");
            wristPitchJoint = FindJoint(rig.transform, "wrist_pitch");
            wristRollJoint = FindJoint(rig.transform, "wrist_roll");
            leftFinger = FindJoint(rig.transform, "left_finger");
            rightFinger = FindJoint(rig.transform, "right_finger");
            grasp = GetComponent<ContactGatedGraspV3>();
            if (grasp != null)
            {
                grasp.holder = wristRollJoint;
            }
        }

        private static ArticulationBody Joint(
            Transform parent,
            string name,
            Vector3 localPosition,
            Vector3 axis,
            Vector3 size,
            bool immovable,
            PhysicsMaterialLibraryV3 materials,
            string partId)
        {
            GameObject body = GameObject.CreatePrimitive(PrimitiveType.Cube);
            body.name = name;
            body.transform.SetParent(parent, false);
            body.transform.localPosition = localPosition;
            body.transform.localRotation = Quaternion.identity;
            body.transform.localScale = Vector3.one;
            BoxCollider collider = body.GetComponent<BoxCollider>();
            Vector3 visualCenter =
                partId == "arm_link_1" || partId == "arm_link_2" || partId == "arm_link_3"
                    ? Vector3.forward * size.z * 0.5f
                    : Vector3.zero;
            collider.size = size;
            collider.center = visualCenter;
            collider.providesContacts = true;
            if (materials != null && materials.TryMaterial("steel", out PhysicsMaterial material))
            {
                collider.sharedMaterial = material;
            }
            MeshFilter primitiveMesh = body.GetComponent<MeshFilter>();
            MeshRenderer primitiveRenderer = body.GetComponent<MeshRenderer>();
            if (primitiveMesh != null)
            {
                UnityEngine.Object.DestroyImmediate(primitiveMesh);
            }
            if (primitiveRenderer != null)
            {
                UnityEngine.Object.DestroyImmediate(primitiveRenderer);
            }
            GameObject visual = GameObject.CreatePrimitive(PrimitiveType.Cube);
            visual.name = "visual";
            visual.transform.SetParent(body.transform, false);
            visual.transform.localPosition = visualCenter;
            visual.transform.localRotation = Quaternion.identity;
            visual.transform.localScale = size;
            Collider visualCollider = visual.GetComponent<Collider>();
            if (visualCollider != null)
            {
                UnityEngine.Object.DestroyImmediate(visualCollider);
            }
            // No forwarder on the arm links and pads: the held object's own forwarder logs each
            // pad pair once. Logging it from both sides doubles the hand-contact intervals.
            var part = body.AddComponent<ContactPartV3>();
            part.actor_id = "jackal_arm_v1";
            part.part_id = partId;
            part.material_id = "steel";
            if (partId.EndsWith("pad", StringComparison.Ordinal))
            {
                part.material_id = "rubber";
                collider.sharedMaterial = materials != null &&
                                          materials.TryMaterial("rubber", out PhysicsMaterial rubber)
                    ? rubber
                    : collider.sharedMaterial;
                body.AddComponent<GraspPadV3>();
            }
            var articulation = body.AddComponent<ArticulationBody>();
            articulation.jointType = ArticulationJointType.RevoluteJoint;
            articulation.anchorPosition = Vector3.zero;
            articulation.anchorRotation = Quaternion.FromToRotation(Vector3.right, axis.normalized);
            // Both anchors carry the intended axis: a joint without an explicit rotation can get
            // a vertical twist axis (the humanoid's legs yawed instead of pitching).
            articulation.parentAnchorRotation = articulation.anchorRotation;
            articulation.twistLock = ArticulationDofLock.LimitedMotion;
            ArticulationDrive drive = articulation.xDrive;
            drive.lowerLimit = -180f;
            drive.upperLimit = 180f;
            articulation.xDrive = drive;
            if (immovable)
            {
                articulation.immovable = true;
            }
            // A child transform at the proximal joint keeps the declared segment length while
            // Unity derives the parent-side anchor from the matched child anchor.
            articulation.matchAnchors = true;
            articulation.mass = LinkMassKg(partId);
            // Every link weighs on the chassis, the wheels, the water and the grasp.
            articulation.useGravity = true;
            articulation.linearDamping = 0.2f;
            articulation.angularDamping = 0.8f;
            articulation.collisionDetectionMode = CollisionDetectionMode.ContinuousSpeculative;
            // ArticulationBody property changes can normalize the mount. Restore the explicit
            // chain length after the complete configuration has been applied.
            body.transform.localPosition = localPosition;
            body.transform.localRotation = Quaternion.identity;
            return articulation;
        }

        private static float LinkMassKg(string partId)
        {
            switch (partId)
            {
                case "arm_link_0": return 0.5f;
                case "arm_link_0_yaw": return 0.5f;
                case "arm_link_1": return 1.0f;
                case "arm_link_2": return 0.8f;
                case "arm_link_3": return 0.5f;
                case "arm_link_4": return 0.3f;
                default: return 0.1f;
            }
        }

        private static void ConfigureFinger(
            ArticulationBody finger,
            float closedDisplacement)
        {
            // Fingers move along their parent-local X axis. The same public API is used by the
            // analytic build path and by tests that inspect the joint without stepping physics.
            finger.jointType = ArticulationJointType.PrismaticJoint;
            finger.anchorPosition = Vector3.zero;
            finger.anchorRotation = Quaternion.identity;
            finger.twistLock = ArticulationDofLock.LimitedMotion;
            ArticulationDrive drive = finger.xDrive;
            drive.lowerLimit = Mathf.Min(0f, closedDisplacement);
            drive.upperLimit = Mathf.Max(0f, closedDisplacement);
            drive.stiffness = 4000f;
            drive.damping = 180f;
            drive.forceLimit = FingerForceLimitN;
            drive.target = 0f;
            finger.xDrive = drive;
        }

        // Applies the holding gains to every joint's current target. With gravity on, an arm whose
        // drives have no stiffness hangs; this keeps the stowed pose from the moment the rig exists
        // (and after a scene load, which does not keep what Configure computed).
        public void HoldPose()
        {
            if (yawJoint == null)
            {
                return;
            }
            SetDrive(yawJoint, yawJoint.xDrive.target, YawDrive, YawLimitDegrees);
            SetDrive(shoulderJoint, shoulderJoint.xDrive.target, ShoulderDrive);
            SetDrive(elbowJoint, elbowJoint.xDrive.target, ElbowDrive);
            SetDrive(wristPitchJoint, wristPitchJoint.xDrive.target, WristPitchDrive);
            SetDrive(wristRollJoint, wristRollJoint.xDrive.target, WristRollDrive, 270f);
        }

        // Turns only the base yaw, leaving the other joints where they are (the stowed pose).
        public void SetYawOnly(float yawRad)
        {
            SetDrive(yawJoint, yawRad * Mathf.Rad2Deg, YawDrive, YawLimitDegrees);
        }

        public float YawDegrees => JointAngleDegrees(yawJoint);

        private static void SetDrive(
            ArticulationBody body,
            float targetDegrees,
            Vector3 gains,
            float limitDegrees = 180f)
        {
            ArticulationDrive drive = body.xDrive;
            // Unity's default revolute drive has zero-width limits. Set the travel explicitly or
            // the stiffest possible drive still cannot move the link away from its start pose.
            drive.lowerLimit = -limitDegrees;
            drive.upperLimit = limitDegrees;
            drive.target = targetDegrees;
            drive.stiffness = gains.x;
            drive.damping = gains.y;
            drive.forceLimit = gains.z;
            body.xDrive = drive;
            body.WakeUp();
        }

        private static void SetFingerDrive(ArticulationBody finger, float targetMetres)
        {
            ArticulationDrive drive = finger.xDrive;
            // Fingers are prismatic; preserve the displacement limits configured at build time.
            drive.target = targetMetres;
            drive.stiffness = 4000f;
            drive.damping = 180f;
            drive.forceLimit = FingerForceLimitN;
            finger.xDrive = drive;
            finger.WakeUp();
        }

        private static float JointAngleDegrees(ArticulationBody joint)
        {
            if (joint == null || joint.jointPosition.dofCount == 0)
            {
                return 0f;
            }
            return joint.jointPosition[0] * Mathf.Rad2Deg;
        }

        private static ArticulationBody FindJoint(Transform root, string name)
        {
            Transform found = FindDescendant(root, name);
            if (found == null)
            {
                throw new InvalidOperationException("arm joint " + name + " is missing");
            }
            ArticulationBody body = found.GetComponent<ArticulationBody>();
            if (body == null)
            {
                throw new InvalidOperationException("arm joint " + name + " is not articulated");
            }
            return body;
        }

        private static Transform FindDescendant(Transform root, string name)
        {
            if (root.name == name)
            {
                return root;
            }
            foreach (Transform child in root)
            {
                Transform found = FindDescendant(child, name);
                if (found != null)
                {
                    return found;
                }
            }
            return null;
        }

        private void IgnoreInternalCollisions()
        {
            // The base is mounted through the Jackal chassis and adjacent links share their joint
            // volume. Leaving those colliders enabled produces contact impulses far beyond any
            // drive force, which appears as a physical teleport in the evidence stream.
            Collider[] colliders = GetComponentsInChildren<Collider>(true);
            for (int left = 0; left < colliders.Length; left++)
            {
                for (int right = left + 1; right < colliders.Length; right++)
                {
                    Physics.IgnoreCollision(colliders[left], colliders[right], true);
                }
            }
        }

        public void RestoreRigLayout()
        {
            if (baseJoint == null || yawJoint == null || shoulderJoint == null)
            {
                return;
            }
            baseJoint.transform.localPosition = Vector3.zero;
            baseJoint.transform.localRotation = Quaternion.identity;
            yawJoint.transform.localPosition = Vector3.zero;
            yawJoint.transform.localRotation = Quaternion.identity;
            shoulderJoint.transform.localPosition = Vector3.zero;
            shoulderJoint.transform.localRotation = Quaternion.identity;
            shoulderJoint.anchorPosition = Vector3.zero;
            shoulderJoint.matchAnchors = true;
            elbowJoint.transform.localPosition =
                new Vector3(0f, 0f, AnalyticIk5V3.UpperLengthM);
            elbowJoint.transform.localRotation = Quaternion.identity;
            elbowJoint.anchorPosition = Vector3.zero;
            elbowJoint.matchAnchors = true;
            wristPitchJoint.transform.localPosition =
                new Vector3(0f, 0f, AnalyticIk5V3.LowerLengthM);
            wristPitchJoint.transform.localRotation = Quaternion.identity;
            wristPitchJoint.anchorPosition = Vector3.zero;
            wristPitchJoint.matchAnchors = true;
            wristRollJoint.transform.localPosition =
                new Vector3(0f, 0f, AnalyticIk5V3.WristLengthM);
            wristRollJoint.transform.localRotation = Quaternion.identity;
            wristRollJoint.anchorPosition = Vector3.zero;
            wristRollJoint.matchAnchors = true;
            if (leftFinger != null)
            {
                leftFinger.transform.localPosition =
                    new Vector3(-FingerOpenHalfWidthM, 0f, ToolCenterOffsetM);
                leftFinger.anchorPosition = Vector3.zero;
                leftFinger.matchAnchors = true;
            }
            if (rightFinger != null)
            {
                rightFinger.transform.localPosition =
                    new Vector3(FingerOpenHalfWidthM, 0f, ToolCenterOffsetM);
                rightFinger.anchorPosition = Vector3.zero;
                rightFinger.matchAnchors = true;
            }
        }
    }
}
