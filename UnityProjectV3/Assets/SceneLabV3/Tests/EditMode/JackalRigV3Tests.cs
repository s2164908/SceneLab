using NUnit.Framework;
using SceneLab.V2.Jackal;
using SceneLab.V3.Arm;
using SceneLab.V3.Episode;
using UnityEditor;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class JackalRigV3Tests
    {
        private static JackalRigV3 Assemble(GameObject holder)
        {
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(JackalBody.PrefabPath);
            Assert.IsNotNull(prefab, "the A01 Jackal prefab must be baked");
            JackalRigV3 rig = JackalRigV3.Assemble(
                holder,
                prefab,
                "jackal",
                null,
                JackalRigV3.ChassisPartId,
                JackalRigV3.ChassisMaterialId);
            holder.AddComponent<JackalArm5V3>().BuildRig(null, rig.MidMount);
            return rig;
        }

        [Test]
        public void TheWheelDrivesAreLoggedAsFourChannelsWithTheTwentyNewtonMetreLimit()
        {
            var holder = new GameObject("jackal-rig-actuators");
            try
            {
                JackalRigV3 rig = Assemble(holder);
                var sink = new SceneLab.V3.Step.ActuatorSinkV3();
                rig.SampleActuators(sink);
                holder.GetComponent<JackalArm5V3>().SampleActuators(sink);
                Assert.AreEqual(4 + 7, sink.Channels.Count);
                foreach (string wheel in new[] { "wheel_lf_nm", "wheel_rf_nm", "wheel_lr_nm", "wheel_rr_nm" })
                {
                    Assert.AreEqual(20f, sink.LimitOf(wheel), 1e-6f, wheel);
                }
                Assert.AreEqual(50f, sink.LimitOf("arm_shoulder_nm"), 1e-6f);
                Assert.AreEqual(20f, sink.LimitOf("finger_right_n"), 1e-6f);
            }
            finally
            {
                Object.DestroyImmediate(holder);
            }
        }

        [Test]
        public void TheJackalIsOneArticulationOfChassisWheelsAndArm()
        {
            var holder = new GameObject("jackal-rig-test");
            try
            {
                JackalRigV3 rig = Assemble(holder);
                ArticulationBody[] links = holder.GetComponentsInChildren<ArticulationBody>();
                // chassis + four wheels + base mount, yaw, shoulder, elbow, wrist pitch, roll, two fingers
                Assert.AreEqual(13, links.Length);
                Assert.IsFalse(rig.chassis.immovable);
                Assert.AreEqual(4, rig.drive.wheels.Length);
                var arm = holder.GetComponent<JackalArm5V3>();
                Assert.AreEqual(ArticulationJointType.FixedJoint, arm.baseJoint.jointType);
                Assert.IsFalse(arm.baseJoint.immovable);
                float total = 0f;
                foreach (ArticulationBody link in links)
                {
                    total += link.mass;
                }
                Assert.AreEqual(22.231f, total, 1e-3f);
            }
            finally
            {
                Object.DestroyImmediate(holder);
            }
        }

        [Test]
        public void EveryLinkOfTheJackalCarriesGravity()
        {
            var holder = new GameObject("jackal-rig-test");
            try
            {
                Assemble(holder);
                foreach (ArticulationBody link in holder.GetComponentsInChildren<ArticulationBody>())
                {
                    Assert.IsTrue(link.useGravity, link.name + " must carry gravity");
                }
            }
            finally
            {
                Object.DestroyImmediate(holder);
            }
        }

        [Test]
        public void EveryPartIsAttributedAndProvidesContacts()
        {
            var holder = new GameObject("jackal-rig-test");
            try
            {
                JackalRigV3 rig = Assemble(holder);
                var parts = new System.Collections.Generic.Dictionary<string, string>();
                foreach (ContactPartV3 part in holder.GetComponentsInChildren<ContactPartV3>())
                {
                    parts[part.part_id] = part.material_id;
                }
                Assert.AreEqual("aluminium", parts["jackal_chassis"]);
                foreach (string wheel in JackalRigV3.WheelPartIds)
                {
                    Assert.AreEqual("rubber", parts[wheel]);
                }
                Assert.AreEqual("steel", parts["arm_link_2"]);
                Assert.AreEqual("rubber", parts["left_pad"]);
                foreach (Collider collider in holder.GetComponentsInChildren<Collider>(true))
                {
                    Assert.IsTrue(
                        collider.providesContacts,
                        collider.name + " must provide contacts");
                    Assert.IsNotNull(
                        collider.GetComponentInParent<ContactPartV3>(),
                        collider.name + " must belong to an attributed part");
                }
                Assert.IsNotNull(rig.ChassisCollider);
            }
            finally
            {
                Object.DestroyImmediate(holder);
            }
        }

        private static Vector3 WorldAxis(ArticulationBody joint)
        {
            return joint.transform.rotation * joint.anchorRotation * Vector3.right;
        }

        [Test]
        public void EveryJointTurnsAboutItsIntendedWorldAxis()
        {
            var holder = new GameObject("jackal-rig-test");
            try
            {
                JackalRigV3 rig = Assemble(holder);
                var arm = holder.GetComponent<JackalArm5V3>();
                // The holder faces +z with +y up, so at the rest pose: the arm yaws about up, its
                // three pitch joints turn about the lateral axis, the wrist rolls about the tool
                // axis (forward at rest); the wheels roll about the lateral axis.
                Assert.AreEqual(0f, Vector3.Angle(WorldAxis(arm.yawJoint), Vector3.up), 0.5f, "yaw");
                foreach (ArticulationBody pitch in new[]
                         {
                             arm.shoulderJoint, arm.elbowJoint, arm.wristPitchJoint,
                         })
                {
                    Assert.AreEqual(
                        0f,
                        Vector3.Angle(WorldAxis(pitch), Vector3.right),
                        0.5f,
                        pitch.name);
                }
                Assert.AreEqual(
                    0f,
                    Vector3.Angle(WorldAxis(arm.wristRollJoint), Vector3.forward),
                    0.5f,
                    "wrist roll");
                foreach (ArticulationBody wheel in rig.drive.wheels)
                {
                    Assert.AreEqual(
                        1f,
                        Mathf.Abs(Vector3.Dot(WorldAxis(wheel), Vector3.right)),
                        0.01f,
                        wheel.name + " must roll about the lateral axis");
                }
                // Finger drives slide along the lateral axis (the pads close across the tool).
                Assert.AreEqual(
                    1f,
                    Mathf.Abs(Vector3.Dot(arm.leftFinger.transform.right, Vector3.right)),
                    0.01f);
            }
            finally
            {
                Object.DestroyImmediate(holder);
            }
        }

        [Test]
        public void TheArmSitsOnTheMidMountFrame()
        {
            var holder = new GameObject("jackal-rig-test");
            try
            {
                JackalRigV3 rig = Assemble(holder);
                var arm = holder.GetComponent<JackalArm5V3>();
                float above = arm.baseJoint.transform.position.y - rig.chassis.transform.position.y;
                Assert.AreEqual(JackalRigV3.MidMountHeightM, above, 1e-3f);
                Assert.AreEqual(
                    JackalBody.RootHeightM,
                    rig.chassis.transform.position.y - holder.transform.position.y,
                    1e-3f);
                // The rig is world-aligned with the holder whatever frame the importer used.
                Assert.AreEqual(0f, Vector3.Angle(arm.baseJoint.transform.up, Vector3.up), 0.1f);
                Assert.AreEqual(0f, Vector3.Angle(arm.baseJoint.transform.forward, Vector3.forward), 0.1f);
            }
            finally
            {
                Object.DestroyImmediate(holder);
            }
        }
    }
}
