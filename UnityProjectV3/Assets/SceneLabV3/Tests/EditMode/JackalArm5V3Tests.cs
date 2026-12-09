using NUnit.Framework;
using SceneLab.V3.Arm;
using SceneLab.V3.Grasp;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class JackalArm5V3Tests
    {
        [Test]
        public void BuildsFiveRevoluteJointsAndATwoFingerGripper()
        {
            var jackal = new GameObject("jackal_arm_v1");
            try
            {
                JackalArm5V3 arm = jackal.AddComponent<JackalArm5V3>();
                arm.BuildRig();
                Assert.AreEqual(
                    JackalArm5V3.TotalArticulationCount,
                    jackal.GetComponentsInChildren<ArticulationBody>().Length);
                Assert.IsTrue(arm.baseJoint.immovable);
                Assert.IsFalse(arm.yawJoint.immovable);
                Assert.IsTrue(arm.elbowJoint.matchAnchors);
                Assert.AreEqual(0f, arm.elbowJoint.anchorPosition.z, 1e-5f);
                Assert.AreEqual(0.26f, arm.elbowJoint.transform.localPosition.z, 1e-5f);
                Assert.AreEqual(0.24f, arm.wristPitchJoint.transform.localPosition.z, 1e-5f);
                Assert.AreEqual(0.18f, arm.wristRollJoint.transform.localPosition.z, 1e-5f);
                Assert.AreEqual(Vector3.one, arm.elbowJoint.transform.localScale);
                Assert.AreEqual(
                    AnalyticIk5V3.LowerLengthM,
                    arm.elbowJoint.GetComponent<BoxCollider>().size.z,
                    1e-5f);
                Assert.AreEqual(0f, arm.leftFinger.xDrive.target, 1e-5f);
                Assert.AreEqual(0f, arm.rightFinger.xDrive.target, 1e-5f);
                Assert.Less(arm.yawJoint.xDrive.lowerLimit, -90f);
                Assert.Greater(arm.yawJoint.xDrive.upperLimit, 90f);
                Assert.AreEqual(ArticulationJointType.PrismaticJoint, arm.leftFinger.jointType);
                Assert.AreEqual(ArticulationJointType.PrismaticJoint, arm.rightFinger.jointType);
                Assert.AreNotSame(arm.leftFinger, arm.rightFinger);
                Assert.AreEqual(2, arm.grasp.pads.Length);
                Assert.Greater(
                    arm.rightFinger.transform.localPosition.x -
                    arm.leftFinger.transform.localPosition.x,
                    0.12f,
                    "the open gripper must fit around the 0.12 m box");
                // Top-down: the pads hang below the wrist along the tool axis (local +Z), and
                // both sit at the tool centre point the pick-place driver commands.
                Assert.AreEqual(
                    JackalArm5V3.ToolCenterOffsetM,
                    arm.leftFinger.transform.localPosition.z,
                    1e-5f);
                Assert.AreEqual(0f, arm.leftFinger.transform.localPosition.y, 1e-5f);
                Assert.Greater(
                    JackalArm5V3.FingerClosedHalfWidthM - 0.009f,
                    0f);
                Assert.Less(
                    JackalArm5V3.FingerClosedHalfWidthM - 0.009f,
                    0.06f,
                    "closing must squeeze a 0.12 m box, not stop short of it");
                Collider baseCollider = arm.baseJoint.GetComponent<Collider>();
                Collider fingerCollider = arm.leftFinger.GetComponent<Collider>();
                Assert.IsTrue(
                    Physics.GetIgnoreCollision(baseCollider, fingerCollider),
                    "the arm must not collide with its own chassis or neighbouring links");
                Vector3 before = arm.leftFinger.transform.localPosition;
                arm.SetGrip(1f);
                Assert.AreEqual(before, arm.leftFinger.transform.localPosition);
                Assert.Greater(arm.leftFinger.xDrive.target, 0f);
                Assert.Less(arm.rightFinger.xDrive.target, 0f);
                Assert.AreEqual(
                    JackalArm5V3.FingerClosedDisplacementM,
                    arm.leftFinger.xDrive.target,
                    1e-5f);
            }
            finally
            {
                Object.DestroyImmediate(jackal);
            }
        }

        [Test]
        public void AnalyticSolverReachesTheWristTargetFromAbove()
        {
            Vector3 target = new Vector3(0.12f, 0.20f, 0.22f);
            ArmSolveV3 solve = AnalyticIk5V3.Solve(target, wristRollRad: 0.3f);
            Assert.IsTrue(solve.reachable);
            Assert.AreEqual(0.3f, solve.wristRollRad, 1e-6f);
            Assert.Less(
                Vector3.Distance(solve.wristCenter, target + Vector3.up * AnalyticIk5V3.WristLengthM),
                1e-5f);
        }

        [Test]
        public void ASpeculativeContactIsNotAGraspThePadsMustReallyTouch()
        {
            var root = new GameObject("gripper-speculative");
            var target = new GameObject("box-speculative");
            try
            {
                target.transform.position = new Vector3(0f, -0.1f, 0f);
                BoxCollider targetCollider = target.AddComponent<BoxCollider>();
                target.AddComponent<Rigidbody>().mass = 0.2f;
                GraspPadV3 left = Pad(root.transform, "left", -0.05f);
                GraspPadV3 right = Pad(root.transform, "right", 0.05f);
                root.transform.position = new Vector3(0f, 0.1f, 0f);
                root.AddComponent<Rigidbody>().isKinematic = true;
                ContactGatedGraspV3 grasp = root.AddComponent<ContactGatedGraspV3>();
                grasp.Configure(left, right);
                grasp.RequestGrasp(target);

                // Both pads report a contact, 8 mm off: inside the contact offset, not touching.
                left.Observe(targetCollider, 0.008f);
                right.Observe(targetCollider, 0.008f);
                StepSteady(grasp, ClosingStrokeSettleV3.RequiredSteps + 10);
                Assert.IsNull(grasp.joint, "pads 8 mm off the box are not a grasp");
                Assert.AreEqual("pad_contact_not_real", grasp.lastDecision);
                // One pad real, the other still speculative.
                left.Observe(targetCollider, 0.0f);
                StepSteady(grasp, 10);
                Assert.IsNull(grasp.joint);
                // Both touching (2 mm is the edge).
                right.Observe(targetCollider, ContactGatedGraspV3.PadContactSeparationM);
                StepSteady(grasp, 10);
                Assert.IsNotNull(grasp.joint);
            }
            finally
            {
                Object.DestroyImmediate(root);
                Object.DestroyImmediate(target);
            }
        }

        [Test]
        public void GraspJointNeedsBothPadsOnTheSameTarget()
        {
            var root = new GameObject("gripper");
            var target = new GameObject("box");
            try
            {
                target.transform.position = new Vector3(0f, -0.1f, 0f);
                BoxCollider targetCollider = target.AddComponent<BoxCollider>();
                target.AddComponent<Rigidbody>().mass = 0.2f;
                GraspPadV3 left = Pad(root.transform, "left", -0.05f);
                GraspPadV3 right = Pad(root.transform, "right", 0.05f);
                root.transform.position = new Vector3(0f, 0.1f, 0f);
                root.AddComponent<Rigidbody>().isKinematic = true;
                ContactGatedGraspV3 grasp = root.AddComponent<ContactGatedGraspV3>();
                grasp.Configure(left, right);
                grasp.RequestGrasp(target);

                left.Observe(targetCollider, 0f);
                StepSteady(grasp, ClosingStrokeSettleV3.RequiredSteps + 2);
                Assert.IsNull(grasp.joint, "one pad on the object is not a grasp");
                right.Observe(targetCollider, 0.0005f);
                // Both pads are on it, but the joint waits for a settled closing stroke.
                StepSteady(grasp, ClosingStrokeSettleV3.RequiredSteps - 3);
                Assert.IsNull(grasp.joint, "the stroke has not settled yet");
                StepSteady(grasp, 6);
                Assert.IsNotNull(grasp.joint);
                Assert.IsTrue(grasp.jointCreatedOnTwoPads);
                Assert.IsTrue(grasp.joint.autoConfigureConnectedAnchor);
                Assert.That(grasp.lastPadSeparationRightM, Is.EqualTo(0.0005f).Within(1e-6f));

                grasp.RequestRelease();
                Assert.IsNull(grasp.joint);
                Assert.IsTrue(grasp.jointRemovedAtRelease);
            }
            finally
            {
                Object.DestroyImmediate(root);
                Object.DestroyImmediate(target);
            }
        }

        private static void StepSteady(ContactGatedGraspV3 grasp, int steps)
        {
            for (int step = 0; step < steps; step++)
            {
                grasp.StepPhysics(0.005f);
            }
        }

        [Test]
        public void TheClosingStrokeMustStaySettledForConsecutiveSteps()
        {
            var settle = new ClosingStrokeSettleV3();
            for (int step = 0; step < ClosingStrokeSettleV3.RequiredSteps - 1; step++)
            {
                Assert.IsFalse(settle.Step(0f, 0f));
            }
            Assert.IsTrue(settle.Step(0f, 0f));
            // A pad still closing, or an object still sliding, restarts the count.
            Assert.IsFalse(settle.Step(0.05f, 0f));
            Assert.AreEqual(0, settle.Steps);
            Assert.IsFalse(settle.Step(0f, 0.05f));
            Assert.AreEqual(0, settle.Steps);
        }

        private static GraspPadV3 Pad(Transform parent, string name, float x)
        {
            var pad = new GameObject(name);
            pad.transform.SetParent(parent, false);
            pad.transform.localPosition = new Vector3(x, 0f, 0f);
            pad.AddComponent<BoxCollider>().size = new Vector3(0.01f, 0.05f, 0.05f);
            return pad.AddComponent<GraspPadV3>();
        }
    }
}
