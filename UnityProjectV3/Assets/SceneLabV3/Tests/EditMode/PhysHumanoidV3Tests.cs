// Structural checks for the physical humanoid seam: one ArticulationBody tree, 15 declared
// links, contact-bearing colliders and a torque-only stabiliser bounded below the DEC-61 ceiling.

using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Episode;
using SceneLab.V3.Humanoid;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class PhysHumanoidV3Tests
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
        }

        private PhysHumanoidV3 Build(float bound = 85f, float commandedSpeedMps = 0f)
        {
            GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(actor);
            actor.name = "robot:humanoid_phys_v1";
            actor.transform.position = new Vector3(0f, 0.875f, 0f);
            return PhysHumanoidBuilderV3.Build(
                actor,
                "humanoid_phys_v1",
                3,
                null,
                bound,
                commandedSpeedMps);
        }

        [Test]
        public void BuildsOneFifteenLinkArticulationTree()
        {
            PhysHumanoidV3 controller = Build();
            ArticulationBody[] tree =
                controller.GetComponentsInChildren<ArticulationBody>(true);
            Assert.AreEqual(PhysHumanoidV3.LinkCount, tree.Length);
            Assert.AreEqual(PhysHumanoidV3.LinkCount - 1, controller.links.Count);
            Assert.IsNull(controller.GetComponent<Rigidbody>());
            Assert.AreSame(controller.GetComponent<ArticulationBody>(), controller.pelvis);
            CollectionAssert.AreEquivalent(
                new[]
                {
                    "pelvis",
                    "torso",
                    "head",
                    "upper_arm_l",
                    "forearm_l",
                    "hand_l",
                    "upper_arm_r",
                    "forearm_r",
                    "hand_r",
                    "thigh_l",
                    "shin_l",
                    "foot_l",
                    "thigh_r",
                    "shin_r",
                    "foot_r",
                },
                tree.Select(body => body.GetComponent<ContactPartV3>()?.part_id).ToArray());
        }

        [Test]
        public void EveryLinkHasContactAttributionAndAFiniteMass()
        {
            PhysHumanoidV3 controller = Build();
            ArticulationBody[] tree =
                controller.GetComponentsInChildren<ArticulationBody>(true);
            float total = 0f;
            foreach (ArticulationBody body in tree)
            {
                Assert.Greater(body.mass, 0f, body.name);
                total += body.mass;
                ContactPartV3 part = body.GetComponent<ContactPartV3>();
                Assert.IsNotNull(part, body.name);
                Assert.AreEqual("humanoid_phys_v1", part.actor_id, body.name);
                Collider collider = body.GetComponent<Collider>();
                Assert.IsNotNull(collider, body.name);
                Assert.IsTrue(collider.providesContacts, body.name);
            }
            Assert.That(total, Is.InRange(55f, 85f), "the placeholder uses adult segment masses");
            Assert.AreEqual(2, controller.footColliders.Count);
            Assert.AreEqual(2, controller.handColliders.Count);
        }

        // The scene's declared stabiliser bound reaches the humanoid as min(declared, the signed 80 N m); a scene that
        // declares none keeps the default 85 and so runs the signed 80.
        [TestCase("{\"stabiliser\":{\"bound_nm\":85.0}}", 80f)]
        [TestCase("{\"stabiliser\":{\"bound_nm\":100.0}}", 80f)]
        [TestCase("{\"stabiliser\":{\"bound_nm\":80.0}}", 80f)]
        [TestCase("{\"stabiliser\":{\"bound_nm\":20.0}}", 20f)]
        [TestCase("{\"stabiliser\":{\"bound_nm\":0.3}}", 0.3f)]
        [TestCase("{\"stabiliser\":{\"bound_nm\":0.01}}", 0.01f)]
        [TestCase("{\"capability\":5}", 80f)]
        public void TheSceneDeclaredStabiliserBoundIsEffectiveAtRuntime(string scene, float expected)
        {
            float declared = SceneBuilderV3.StabiliserBoundNm(
                JsonValue.ParseUtf8(System.Text.Encoding.UTF8.GetBytes(scene)));
            PhysHumanoidV3 controller = Build(declared);
            Assert.AreEqual(expected, controller.stabiliserBoundNm, 1e-6f);
        }

        // The stand's commanded trunk lean (cap 4's standing reach) is a strict no-op at 0: the stand's trunk reference
        // target keeps the hip strategy's value with the same bits, so the stand's outputs are those of the stand without
        // the input. A non-zero lean adds to it and is limited to +-StandLeanMaxDeg.
        [TestCase(0f)]
        [TestCase(-0f)]
        [TestCase(0.013f)]
        [TestCase(-0.4f)]
        [TestCase(float.MaxValue)]
        [TestCase(float.NaN)]
        public void AZeroStandLeanLeavesTheTrunkReferenceTargetBitIdentical(float hipStrategyTarget)
        {
            float result = HumanoidGaitV3.StandTrunkTarget(hipStrategyTarget, 0f);
            Assert.AreEqual(
                System.BitConverter.SingleToInt32Bits(hipStrategyTarget),
                System.BitConverter.SingleToInt32Bits(result));
            float negativeZero = HumanoidGaitV3.StandTrunkTarget(hipStrategyTarget, -0f);
            Assert.AreEqual(
                System.BitConverter.SingleToInt32Bits(hipStrategyTarget),
                System.BitConverter.SingleToInt32Bits(negativeZero));
        }

        [Test]
        public void ANonZeroStandLeanIsAddedAndLimited()
        {
            Assert.AreEqual(0.1f, HumanoidGaitV3.StandTrunkTarget(0f, 0.1f), 1e-7f);
            Assert.AreEqual(0.12f, HumanoidGaitV3.StandTrunkTarget(0.02f, 0.1f), 1e-7f);
            float limit = HumanoidGaitV3.StandLeanMaxDeg * Mathf.Deg2Rad;
            Assert.AreEqual(limit, HumanoidGaitV3.StandTrunkTarget(0f, 1f), 1e-7f);
            Assert.AreEqual(-limit, HumanoidGaitV3.StandTrunkTarget(0f, -1f), 1e-7f);
            Assert.AreEqual(0f, Build().standLeanRad);
        }

        // LR-13: the gait override (harness input, can replace the stabiliser clamp) is recorded in the manifest and is
        // refused in an episode run.
        [Test]
        public void AGaitOverrideIsRefusedInAnEpisodeRunAndRecordedInTheManifest()
        {
            PhysHumanoidV3 controller = Build();
            Assert.IsFalse(controller.HasGaitOverride);
            EpisodeRunnerV3.RefuseHarnessInputs(controller.gameObject);
            controller.gaitOverrideJson = "{\"stabMeasureBoundNm\":1000}";
            Assert.IsTrue(controller.HasGaitOverride);
            Assert.Throws<System.InvalidOperationException>(
                () => EpisodeRunnerV3.RefuseHarnessInputs(controller.gameObject));
            string directory = System.IO.Path.Combine(Application.temporaryCachePath, "gait_override_manifest");
            controller.OpenAudit(directory);
            controller.CloseAudit();
            string manifest = System.IO.File.ReadAllText(System.IO.Path.Combine(directory, "humanoid_manifest.json"));
            StringAssert.Contains("\"gait_override\":\"{\\\"stabMeasureBoundNm\\\":1000}\"", manifest);
            controller.gaitOverrideJson = "";
            controller.OpenAudit(directory);
            controller.CloseAudit();
            manifest = System.IO.File.ReadAllText(System.IO.Path.Combine(directory, "humanoid_manifest.json"));
            StringAssert.Contains("\"gait_override\":null", manifest);
        }

        // The route law (goal stop latch at 3 cm with the 5 cm bias; bounded cross-track steering) is declared, not tuned
        // per task: pin the constants so a change is a visible decision (docs/stage31/humanoid_goal_stop.md).
        [Test]
        public void TheRouteLawConstantsArePinned()
        {
            Assert.AreEqual(0.2f, PhysHumanoidV3.RouteSteerGainRadPerM);
            Assert.AreEqual(0.05f, PhysHumanoidV3.RouteSteerMaxRad);
            Assert.AreEqual(0.15f, PhysHumanoidV3.RouteSteerRateRadPerS);
            Assert.AreEqual(1.5f, PhysHumanoidV3.RouteSteerHoldRemainingM);
            Assert.AreEqual(0.03f, PhysHumanoidV3.GoalStopSettleM);
            Assert.AreEqual(0.05f, PhysHumanoidV3.RouteStopBiasM);
            Assert.AreEqual(0.25f, PhysHumanoidV3.RouteCreepMps);
            // The steering cannot turn the heading more than 0.05 rad (2.9 deg): bounded by construction.
            Assert.Less(PhysHumanoidV3.RouteSteerMaxRad, 0.06f);
        }

        // DEC-94 (provisional): the stand balance after a stop is on by default; the signs are the measured ones.
        [Test]
        public void StandBalanceIsOnByDefaultWithTheMeasuredSigns()
        {
            var gait = new GaitParamsV3();
            Assert.IsTrue(gait.standBalance);
            Assert.AreEqual(1f, gait.standAnkleSign);
            Assert.AreEqual(1f, gait.standHipSign);
        }

        // DEC-89 (provisional): the forearm is a capsule, radius 0.0225 m, height 0.26 m, centre (0, -0.13, 0),
        // 1.2 kg, with the former box's inertia. It is thinner than a human forearm, which favours a grasp.
        [Test]
        public void TheForearmIsACapsuleOfTheDeclaredSizeAndMass()
        {
            PhysHumanoidV3 controller = Build();
            foreach (string suffix in new[] { "l", "r" })
            {
                Transform link = controller.transform.Find("link:torso/link:upper_arm_" + suffix + "/link:forearm_" + suffix);
                Assert.IsNotNull(link, suffix);
                Assert.IsNull(link.GetComponent<BoxCollider>(), suffix);
                var capsule = link.GetComponent<CapsuleCollider>();
                Assert.IsNotNull(capsule, suffix);
                Assert.AreEqual(1, capsule.direction, "along the forearm's own Y axis");
                Assert.AreEqual(0.0225f, capsule.radius, 1e-6f);
                Assert.AreEqual(0.26f, capsule.height, 1e-6f);
                Assert.AreEqual(0f, capsule.center.x, 1e-6f);
                Assert.AreEqual(-0.13f, capsule.center.y, 1e-6f);
                Assert.AreEqual(0f, capsule.center.z, 1e-6f);
                Assert.IsTrue(capsule.providesContacts);
                ArticulationBody body = link.GetComponent<ArticulationBody>();
                Assert.AreEqual(1.2f, body.mass, 1e-6f);
                Assert.IsFalse(body.automaticInertiaTensor);
                Assert.AreEqual(PhysHumanoidV3.ForearmInertiaKgM2.x, body.inertiaTensor.x, 1e-6f);
                Assert.AreEqual(PhysHumanoidV3.ForearmInertiaKgM2.y, body.inertiaTensor.y, 1e-6f);
                Assert.AreEqual(PhysHumanoidV3.ForearmInertiaKgM2.z, body.inertiaTensor.z, 1e-6f);
                // The box's inertia: m/12 (w^2 + l^2) across, m/12 (2 w^2) along the axis.
                Assert.AreEqual(1.2f / 12f * (0.065f * 0.065f + 0.26f * 0.26f), body.inertiaTensor.x, 2e-6f);
                Assert.AreEqual(1.2f / 12f * (2f * 0.065f * 0.065f), body.inertiaTensor.y, 2e-6f);
            }
        }

        [Test]
        public void DrivenJointsAreEightRevoluteAndFourSphericalHipsAndShoulders()
        {
            PhysHumanoidV3 controller = Build();
            ArticulationBody[] tree =
                controller.GetComponentsInChildren<ArticulationBody>(true);
            Assert.AreEqual(
                8,
                tree.Count(body => body != controller.pelvis &&
                                   body.jointType == ArticulationJointType.RevoluteJoint));
            Assert.AreEqual(
                4,
                tree.Count(body => body.jointType == ArticulationJointType.SphericalJoint));
            Assert.AreEqual(2, controller.links.Count(body => body.jointType == ArticulationJointType.FixedJoint));
        }

        [Test]
        public void StabiliserCannotExceedTheCeilingAndLogsTorqueOnly()
        {
            PhysHumanoidV3 controller = Build(250f);
            Assert.AreEqual(PhysHumanoidV3.ProvisionalBoundCapNm, controller.stabiliserBoundNm);
            Assert.LessOrEqual(controller.stabiliserBoundNm, PhysHumanoidV3.CeilingTorqueNm);
            var metrics = new SortedDictionary<string, object>();
            controller.humanoidMetrics.runSpeedBeforeTakeoffMps = 3.2f;
            controller.humanoidMetrics.hurdleClearanceM = 0.12f;
            controller.CollectMetrics(metrics);
            Assert.AreEqual(true, metrics["stabiliser_torque_only"]);
            Assert.AreEqual(true, metrics["stabiliser_within_bound"]);
            Assert.AreEqual(3.2f, metrics["pelvis_speed_m_s"]);
        }

        [Test]
        public void JointAnchorsAreExplicitSoASavedSceneLoadsUnstressed()
        {
            PhysHumanoidV3 controller = Build();
            foreach (ArticulationBody body in controller.links)
            {
                Assert.IsFalse(body.matchAnchors, body.name);
                Assert.AreEqual(Vector3.zero, body.anchorPosition, body.name);
                Assert.AreEqual(
                    body.transform.localPosition,
                    body.parentAnchorPosition,
                    body.name);
                // The wrist turns about the forearm's own axis; every other joint about X.
                Quaternion expected = body.name.Contains("hand")
                    ? Quaternion.Euler(0f, 0f, 90f)
                    : Quaternion.identity;
                Assert.AreEqual(0f, Quaternion.Angle(expected, body.anchorRotation), 1e-3f, body.name);
                Assert.AreEqual(
                    0f,
                    Quaternion.Angle(expected, body.parentAnchorRotation),
                    1e-3f,
                    body.name);
            }
        }

        [Test]
        public void BuildUsesTheCompiledCommandSpeed()
        {
            PhysHumanoidV3 controller = Build(commandedSpeedMps: 1.4f);

            Assert.AreEqual(1.4f, controller.commandedSpeedMps, 1e-6f);
        }

        // The humanoid's sources may apply a force, a velocity or a torque to a link only through
        // HumanoidForceGateV3, whose counters go to humanoid_audit_summary.json.
        [Test]
        public void HumanoidSourcesUseForcesAndVelocitiesOnlyThroughTheGate()
        {
            string directory = System.IO.Path.Combine(
                UnityEngine.Application.dataPath, "SceneLabV3", "Runtime", "Humanoid");
            string[] forbidden =
            {
                ".AddForce(", ".AddRelativeForce(", ".AddForceAtPosition(", ".AddTorque(", ".AddRelativeTorque(",
                ".linearVelocity =", ".angularVelocity =", ".velocity =",
            };
            var offences = new List<string>();
            foreach (string file in System.IO.Directory.GetFiles(directory, "*.cs"))
            {
                if (System.IO.Path.GetFileName(file) == "HumanoidForceGateV3.cs")
                {
                    continue;
                }
                string[] lines = System.IO.File.ReadAllLines(file);
                for (int index = 0; index < lines.Length; index++)
                {
                    string code = lines[index];
                    int comment = code.IndexOf("//", System.StringComparison.Ordinal);
                    if (comment >= 0)
                    {
                        code = code.Substring(0, comment);
                    }
                    foreach (string call in forbidden)
                    {
                        if (code.Contains(call) && !code.Contains("forceGate."))
                        {
                            offences.Add(System.IO.Path.GetFileName(file) + ":" + (index + 1) + " " + call);
                        }
                    }
                }
            }

            Assert.IsEmpty(offences, string.Join("\n", offences));
        }
    }
}
