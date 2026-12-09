// The drive sign conventions of the spherical shoulder and the elbow, against the physics. The
// humanoid's pelvis is held immovable so the arms swing against a fixed torso; for each pose the
// forward kinematics (HumanoidArmKinematicsV3) and the simulated hand are compared in the torso frame.

using System.Collections;
using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class HumanoidArmCalibrationV3Tests
    {
        private readonly List<GameObject> _created = new List<GameObject>();

        [TearDown]
        public void Clean()
        {
            foreach (GameObject created in _created)
            {
                if (created != null)
                {
                    Object.DestroyImmediate(created);
                }
            }
            _created.Clear();
            ManualStepClock.Restore();
        }

        private static ArticulationBody WristJoint(PhysHumanoidV3 humanoid, int side)
        {
            return humanoid.handColliders[side].GetComponentInParent<ArticulationBody>();
        }

        // Measures what the shoulder's third degree of freedom (swing Y, about the upper arm's own
        // axis) does to the hand: its centre and the hand's X axis (the pad normal), in the torso frame.
        // The expected pad normal assumes the wrist roll at 0, so the test holds it there with the
        // runtime's own wrist drive. The built wrist has no stiffness (damping only, +-90 deg), a
        // neutrally stable hinge: one run in the RC0 suites (30 Oct, cap 8 job) left the left wrist
        // 10.6 deg off in all 24 poses (pad error 0.18-0.24 against 0.15, hand centre unchanged, the
        // right arm exact) and nothing in the test pinned it.
        [UnityTest]
        public IEnumerator ShoulderTwistMeasurement()
        {
            ManualStepClock.Configure();
            GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(actor);
            actor.name = "robot:humanoid_phys_v1";
            actor.transform.position = new Vector3(0f, PhysHumanoidV3.HeightM * 0.5f + 1f, 0f);
            PhysHumanoidV3 humanoid = PhysHumanoidBuilderV3.Build(actor, "humanoid_phys_v1", 4, null, 85f);
            humanoid.pelvis.immovable = true;
            Transform torso = StandingReachV3.UpperArm(humanoid, 0).transform.parent;
            var poses = new[]
            {
                new ArmPoseV3(-0.15f, 0.0f, -1.3f),
                new ArmPoseV3(-0.5f, 0.2f, -0.6f),
                new ArmPoseV3(-0.9f, 0.5f, -1.0f),
                new ArmPoseV3(-1.2f, 0.3f, -0.8f),
                // Inward abduction (the arm crosses the chest), which the carry needs.
                new ArmPoseV3(-0.7f, -0.25f, -0.9f),
                new ArmPoseV3(-0.6f, -0.15f, -1.1f),
            };
            float worstHand = 0f;
            float worstPad = 0f;
            float worstWrist = 0f;
            foreach (ArmPoseV3 pose in poses)
            {
                foreach (float twist in new[] { 0f, -0.6f, 0.6f, 1.0f })
                {
                    ArmPoseV3[] applied = new ArmPoseV3[2];
                    for (int side = 0; side < 2; side++)
                    {
                        // Mirror abduction and axial rotation for the left arm.
                        float sign = side == 0 ? -1f : 1f;
                        applied[side] = new ArmPoseV3(
                            pose.pitchRad,
                            sign * pose.abductionRad,
                            pose.elbowRad,
                            sign * twist);
                        StandingReachV3.DriveArm(
                            StandingReachV3.UpperArm(humanoid, side),
                            StandingReachV3.Forearm(humanoid, side),
                            applied[side]);
                        StandingReachV3.DriveWrist(WristJoint(humanoid, side), 0f);
                    }
                    for (int frame = 0; frame < 200; frame++)
                    {
                        ManualStepClock.StepFrame(null);
                        humanoid.pelvis.WakeUp();
                    }
                    Physics.SyncTransforms();
                    ManualStepClock.PublishArticulationTransforms();
                    for (int side = 0; side < 2; side++)
                    {
                        Transform hand = humanoid.handColliders[side].transform;
                        Vector3 position = torso.InverseTransformPoint(hand.position);
                        Vector3 padNormal = torso.InverseTransformDirection(hand.right);
                        Vector3 expected = HumanoidArmKinematicsV3.Hand(side == 0 ? -1 : 1, applied[side]);
                        Vector3 expectedPad = HumanoidArmKinematicsV3.PadNormal(applied[side]);
                        worstHand = Mathf.Max(worstHand, Vector3.Distance(expected, position));
                        worstPad = Mathf.Max(worstPad, Vector3.Distance(expectedPad, padNormal));
                        float wrist = WristJoint(humanoid, side).jointPosition[0];
                        worstWrist = Mathf.Max(worstWrist, Mathf.Abs(wrist));
                        TestContext.WriteLine(
                            "twist measurement side=" + side +
                            " pose(rad)=" + applied[side].pitchRad.ToString("F2") + "/" +
                            applied[side].abductionRad.ToString("F2") + "/" +
                            applied[side].elbowRad.ToString("F2") +
                            " twist=" + applied[side].twistRad.ToString("F2") +
                            " hand=" + position.ToString("F3") +
                            " expected=" + expected.ToString("F3") +
                            " pad=" + padNormal.ToString("F3") +
                            " expectedPad=" + expectedPad.ToString("F3") +
                            " wrist=" + wrist.ToString("F3"));
                    }
                }
            }
            yield return null;
            Assert.Less(worstWrist, 0.1f, "a wrist roll is off the 0 the expected pad normal assumes");
            Assert.Less(worstHand, 0.06f, "the simulated hands do not follow the 4-DoF kinematics");
            Assert.Less(worstPad, 0.15f, "the simulated pad normals do not follow the 4-DoF kinematics");
        }

        // The wrist rolls the hand about the forearm axis: what it does to the hand's pad normal
        // and to its position, for a few arm poses.
        [UnityTest]
        public IEnumerator WristRollMeasurement()
        {
            ManualStepClock.Configure();
            GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(actor);
            actor.name = "robot:humanoid_phys_v1";
            actor.transform.position = new Vector3(0f, PhysHumanoidV3.HeightM * 0.5f + 1f, 0f);
            PhysHumanoidV3 humanoid = PhysHumanoidBuilderV3.Build(actor, "humanoid_phys_v1", 4, null, 85f);
            humanoid.pelvis.immovable = true;
            Transform torso = StandingReachV3.UpperArm(humanoid, 0).transform.parent;
            var poses = new[]
            {
                new ArmPoseV3(-0.5f, 0.2f, -0.6f),
                new ArmPoseV3(-0.9f, 0.5f, -1.0f, 0.5f),
                new ArmPoseV3(-0.7f, -0.25f, -0.9f, -0.6f),
            };
            foreach (ArmPoseV3 pose in poses)
            {
                foreach (float wrist in new[] { 0f, -0.7f, 0.7f, 0f })
                {
                    for (int side = 0; side < 2; side++)
                    {
                        float sign = side == 0 ? -1f : 1f;
                        var applied = new ArmPoseV3(
                            pose.pitchRad,
                            sign * pose.abductionRad,
                            pose.elbowRad,
                            sign * pose.twistRad,
                            sign * wrist);
                        StandingReachV3.DriveArm(
                            StandingReachV3.UpperArm(humanoid, side),
                            StandingReachV3.Forearm(humanoid, side),
                            applied);
                        StandingReachV3.DriveWrist(
                            humanoid.handColliders[side].GetComponentInParent<ArticulationBody>(),
                            applied.wristRad);
                    }
                    for (int frame = 0; frame < 200; frame++)
                    {
                        ManualStepClock.StepFrame(null);
                        humanoid.pelvis.WakeUp();
                    }
                    Physics.SyncTransforms();
                    ManualStepClock.PublishArticulationTransforms();
                    for (int side = 0; side < 2; side++)
                    {
                        float sign = side == 0 ? -1f : 1f;
                        Transform hand = humanoid.handColliders[side].transform;
                        Vector3 position = torso.InverseTransformPoint(hand.position);
                        Vector3 padNormal = torso.InverseTransformDirection(hand.right);
                        Vector3 along = torso.InverseTransformDirection(-hand.up);
                        TestContext.WriteLine(
                            "wrist measurement side=" + side +
                            " pose(rad)=" + pose.pitchRad.ToString("F2") + "/" +
                            (sign * pose.abductionRad).ToString("F2") + "/" +
                            pose.elbowRad.ToString("F2") +
                            " twist=" + (sign * pose.twistRad).ToString("F2") +
                            " wrist=" + (sign * wrist).ToString("F2") +
                            " hand=" + position.ToString("F3") +
                            " pad=" + padNormal.ToString("F3") +
                            " along=" + along.ToString("F3"));
                    }
                }
            }
            yield return null;
        }

        [UnityTest]
        public IEnumerator SimulatedHandsMatchTheForwardKinematics()
        {
            ManualStepClock.Configure();
            GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(actor);
            actor.name = "robot:humanoid_phys_v1";
            actor.transform.position = new Vector3(0f, PhysHumanoidV3.HeightM * 0.5f + 1f, 0f);
            PhysHumanoidV3 humanoid = PhysHumanoidBuilderV3.Build(actor, "humanoid_phys_v1", 4, null, 85f);
            humanoid.pelvis.immovable = true;
            Transform torso = StandingReachV3.UpperArm(humanoid, 0).transform.parent;
            var poses = new[]
            {
                new ArmPoseV3(-0.15f, -0.75f, -1.3f),
                new ArmPoseV3(-0.5f, 0.2f, -0.6f),
                new ArmPoseV3(-0.9f, 0.5f, -1.0f),
            };
            float worst = 0f;
            foreach (ArmPoseV3 pose in poses)
            {
                for (int side = 0; side < 2; side++)
                {
                    // Mirror abduction for the left arm so both reach the same side-relative pose.
                    ArmPoseV3 applied = new ArmPoseV3(
                        pose.pitchRad,
                        (side == 0 ? -1f : 1f) * pose.abductionRad,
                        pose.elbowRad);
                    StandingReachV3.DriveArm(
                        StandingReachV3.UpperArm(humanoid, side),
                        StandingReachV3.Forearm(humanoid, side),
                        applied);
                }
                for (int frame = 0; frame < 120; frame++)
                {
                    ManualStepClock.StepFrame(null);
                    humanoid.pelvis.WakeUp();
                }
                Physics.SyncTransforms();
                ManualStepClock.PublishArticulationTransforms();
                for (int side = 0; side < 2; side++)
                {
                    ArmPoseV3 applied = new ArmPoseV3(
                        pose.pitchRad,
                        (side == 0 ? -1f : 1f) * pose.abductionRad,
                        pose.elbowRad);
                    Vector3 expected = HumanoidArmKinematicsV3.Hand(side == 0 ? -1 : 1, applied);
                    Vector3 simulated = torso.InverseTransformPoint(
                        humanoid.handColliders[side].transform.position);
                    float error = Vector3.Distance(expected, simulated);
                    worst = Mathf.Max(worst, error);
                    TestContext.WriteLine(
                        "arm calibration side=" + side +
                        " pose(deg)=" + (pose.pitchRad * Mathf.Rad2Deg).ToString("0") + "/" +
                        (applied.abductionRad * Mathf.Rad2Deg).ToString("0") + "/" +
                        (pose.elbowRad * Mathf.Rad2Deg).ToString("0") +
                        " expected=" + expected.ToString("F3") +
                        " simulated=" + simulated.ToString("F3") +
                        " error=" + error.ToString("F3"));
                }
            }
            yield return null;
            Assert.Less(worst, 0.04f, "the simulated hands do not follow the forward kinematics");
        }
    }
}
