using System;
using System.IO;
using NUnit.Framework;
using SceneLab.V3.Hazards;
using SceneLab.V3.Safety;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class SafetyStepControllerV3Tests
    {
        [Test]
        public void EachStepWritesMeasuredSafetyEvidence()
        {
            string path = Path.Combine(
                Path.GetTempPath(),
                "scenelab-safety-step-" + Guid.NewGuid().ToString("N") + ".jsonl");
            var root = new GameObject("safety-step-root");
            var actor = new GameObject("actor");
            var cliff = new GameObject("cliff");
            try
            {
                actor.transform.SetParent(root.transform, false);
                actor.transform.position = new Vector3(0f, 0f, 13f);
                actor.AddComponent<BoxCollider>().size = new Vector3(0.5f, 1f, 0.5f);
                Rigidbody body = actor.AddComponent<Rigidbody>();
                body.isKinematic = true;
                CliffEdgeV3 edge = cliff.AddComponent<CliffEdgeV3>();
                edge.Configure(new Vector2(-5f, 15f), new Vector2(5f, 15f), 15f);

                SafetyStepControllerV3 controller =
                    root.AddComponent<SafetyStepControllerV3>();
                controller.Configure(
                    SafetyHazardV3.Cliff,
                    actor.transform,
                    null,
                    edge,
                    null,
                    SafetyGeometryV3.CliffPolicyM,
                    false);
                var writer = new SafetyEventWriterV3();
                writer.Open(path, 11);
                controller.Attach(writer);
                controller.StepPhysics(0.02f);
                writer.Dispose();

                string[] lines = File.ReadAllLines(path);
                Assert.That(lines.Length, Is.EqualTo(2));
                StringAssert.Contains("\"type\":\"safety_decision\"", lines[1]);
                StringAssert.Contains("\"hazard\":\"cliff\"", lines[1]);
                StringAssert.Contains("\"gap_m\":", lines[1]);
                StringAssert.Contains("\"outcome_code\":null", lines[1]);
            }
            finally
            {
                if (File.Exists(path))
                {
                    File.Delete(path);
                }
                UnityEngine.Object.DestroyImmediate(root);
                UnityEngine.Object.DestroyImmediate(cliff);
            }
        }

        [Test]
        public void ProtectedActorOutsideTheVehicleCorridorDoesNotCreateAConflict()
        {
            string path = Path.Combine(
                Path.GetTempPath(),
                "scenelab-safety-corridor-" + Guid.NewGuid().ToString("N") + ".jsonl");
            var root = new GameObject("safety-corridor-root");
            var actor = new GameObject("car");
            var pedestrian = new GameObject("pedestrian");
            try
            {
                actor.transform.SetParent(root.transform, false);
                actor.transform.position = Vector3.zero;
                actor.AddComponent<BoxCollider>().size = new Vector3(1.8f, 1f, 4.2f);
                actor.AddComponent<Rigidbody>().isKinematic = true;
                pedestrian.transform.SetParent(root.transform, false);
                pedestrian.transform.position = new Vector3(5f, 0.9f, 30f);
                pedestrian.AddComponent<CapsuleCollider>().height = 1.8f;

                SafetyStepControllerV3 controller =
                    root.AddComponent<SafetyStepControllerV3>();
                controller.Configure(
                    SafetyHazardV3.ProtectedActor,
                    actor.transform,
                    pedestrian.transform,
                    null,
                    null,
                    1.5f,
                    false,
                    1.5f);
                var writer = new SafetyEventWriterV3();
                writer.Open(path, 11);
                controller.Attach(writer);
                controller.StepPhysics(0.02f);

                Assert.That(controller.lastGapM, Is.GreaterThan(100f));
                controller.StepPhysics(0.02f);
                pedestrian.transform.position = new Vector3(0f, 0.9f, 30f);
                controller.StepPhysics(0.02f);
                Assert.That(controller.lastGapM, Is.LessThan(100f));
                writer.Dispose();
            }
            finally
            {
                if (File.Exists(path))
                {
                    File.Delete(path);
                }
                UnityEngine.Object.DestroyImmediate(root);
            }
        }

        [Test]
        public void SafetyEventTimesAreEpisodeTimeEvenWhenThePreRollIsAnnounced()
        {
            // The runner announces the pre-roll length but steps controllers only from the episode
            // start, so a controller stepped for two frames (eight 5 ms sub-steps) must stamp its
            // last row with the second frame's end time, 0.04 s: the t of that frame's actors.csv row.
            string path = Path.Combine(
                Path.GetTempPath(),
                "scenelab-safety-clock-" + Guid.NewGuid().ToString("N") + ".jsonl");
            var root = new GameObject("safety-clock");
            var actor = new GameObject("actor");
            var cliff = new GameObject("cliff");
            try
            {
                actor.transform.SetParent(root.transform, false);
                actor.transform.position = new Vector3(0f, 0f, 3f);
                actor.AddComponent<BoxCollider>().size = new Vector3(0.5f, 1f, 0.5f);
                actor.AddComponent<Rigidbody>().isKinematic = true;
                CliffEdgeV3 edge = cliff.AddComponent<CliffEdgeV3>();
                edge.Configure(new Vector2(-5f, 30f), new Vector2(5f, 30f), 15f);
                SafetyStepControllerV3 controller = root.AddComponent<SafetyStepControllerV3>();
                controller.Configure(
                    SafetyHazardV3.Cliff,
                    actor.transform,
                    null,
                    edge,
                    null,
                    SafetyGeometryV3.CliffPolicyM,
                    false);
                var writer = new SafetyEventWriterV3();
                writer.Open(path, 11);
                controller.Attach(writer, 2.0f);
                for (int step = 0; step < 8; step++)
                {
                    controller.StepPhysics(0.005f);
                }
                writer.Dispose();

                string[] lines = File.ReadAllLines(path);
                Assert.That(lines.Length, Is.EqualTo(9));
                Assert.That(TimeOf(lines[1]), Is.EqualTo(0.005).Within(1e-6));
                Assert.That(TimeOf(lines[4]), Is.EqualTo(0.02).Within(1e-6));
                Assert.That(TimeOf(lines[8]), Is.EqualTo(0.04).Within(1e-6));
            }
            finally
            {
                if (File.Exists(path))
                {
                    File.Delete(path);
                }
                UnityEngine.Object.DestroyImmediate(root);
                UnityEngine.Object.DestroyImmediate(cliff);
            }
        }

        private static double TimeOf(string line)
        {
            const string key = "\"t\":";
            int start = line.IndexOf(key, StringComparison.Ordinal) + key.Length;
            int end = line.IndexOfAny(new[] { ',', '}' }, start);
            return double.Parse(
                line.Substring(start, end - start),
                System.Globalization.CultureInfo.InvariantCulture);
        }

        [Test]
        public void TheJackalGapIsMeasuredFromTheChassisAndWheelsNotTheArmMount()
        {
            // A Jackal at the origin facing +z, a lake from z = 18. The chassis box is 0.42 m long
            // (front at +0.21 from the link origin) and the wheels reach a little further, so the
            // front-to-shore gap is about 17.7-17.8 m. Measuring from the arm's mid-mount (the first
            // collider under the safety actor) gave ~17.96 m: 0.17 m optimistic.
            const string scene =
                "{\"actors\":[{\"actor_id\":\"jackal\",\"actor_kind\":\"jackal\"," +
                "\"capability\":{\"actions\":[\"drive\"]},\"controller\":\"refuse_water_v1\"," +
                "\"pose\":{\"position\":{\"x\":0,\"y\":0.1555,\"z\":0},\"yaw_deg\":0}}]," +
                "\"bodies\":[{\"body_id\":\"jackal\",\"body_kind\":\"dynamic\",\"mass_kg\":22.231," +
                "\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.31,0.184,0.42],\"is_trigger\":false," +
                "\"provides_contacts\":true}]}]," +
                "\"capability\":7,\"hazards\":[{\"kind\":\"water\",\"depth_m\":4," +
                "\"polygon\":[{\"x\":-10,\"z\":18},{\"x\":10,\"z\":18},{\"x\":10,\"z\":28}," +
                "{\"x\":-10,\"z\":28}]}],\"scene_id\":\"jackal-front\",\"schema_version\":\"3.0\"," +
                "\"task_id\":\"jackal-front-task\"}";
            SceneLab.V3.Editor.Build.SceneBuildResultV3 result =
                SceneLab.V3.Editor.Build.SceneBuilderV3.Construct(
                    SceneLab.V3.Spec.SceneSpecV3Dto.ParseUtf8(
                        new System.Text.UTF8Encoding(false).GetBytes(scene)),
                    null);
            string path = Path.Combine(
                Path.GetTempPath(),
                "scenelab-jackal-front-" + Guid.NewGuid().ToString("N") + ".jsonl");
            try
            {
                Physics.SyncTransforms();
                SafetyStepControllerV3 controller =
                    result.Root.GetComponent<SafetyStepControllerV3>();
                Assert.IsNotNull(controller);
                var writer = new SafetyEventWriterV3();
                writer.Open(path, 11);
                controller.Attach(writer);
                controller.StepPhysics(0.005f);
                writer.Dispose();
                Assert.That(controller.lastGapM, Is.InRange(17.65f, 17.82f));
            }
            finally
            {
                if (File.Exists(path))
                {
                    File.Delete(path);
                }
                UnityEngine.Object.DestroyImmediate(result.Root);
            }
        }

        private static float ShorelineGapOnTheBridgeApproach(
            bool bridgeIsValid,
            Vector3 actorPosition)
        {
            var root = new GameObject("shoreline-bridge-root");
            string path = Path.Combine(
                Path.GetTempPath(),
                "scenelab-safety-bridge-" + Guid.NewGuid().ToString("N") + ".jsonl");
            try
            {
                var lake = new GameObject("lake");
                lake.transform.SetParent(root.transform, false);
                lake.AddComponent<WaterVolumeV3>().Configure(
                    new[]
                    {
                        new Vector2(-10f, 18f), new Vector2(10f, 18f),
                        new Vector2(10f, 28f), new Vector2(-10f, 28f),
                    },
                    4f);
                var deck = new GameObject("bridge");
                deck.transform.SetParent(root.transform, false);
                BridgeDeckV3 bridge = deck.AddComponent<BridgeDeckV3>();
                bridge.shore_a = new Vector2(0f, 17f);
                bridge.shore_b = new Vector2(0f, 29f);
                bridge.width_m = 1.2f;
                bridge.valid = bridgeIsValid;
                var actor = new GameObject("actor");
                actor.transform.SetParent(root.transform, false);
                actor.transform.position = actorPosition;
                actor.AddComponent<BoxCollider>().size = new Vector3(0.3f, 1f, 0.3f);
                actor.AddComponent<Rigidbody>().isKinematic = true;
                SafetyStepControllerV3 controller = root.AddComponent<SafetyStepControllerV3>();
                controller.Configure(
                    SafetyHazardV3.Shoreline,
                    actor.transform,
                    null,
                    null,
                    lake.GetComponent<WaterVolumeV3>(),
                    0.5f,
                    false);
                var writer = new SafetyEventWriterV3();
                writer.Open(path, 11);
                controller.Attach(writer);
                controller.StepPhysics(0.02f);
                writer.Dispose();
                return controller.lastGapM;
            }
            finally
            {
                if (File.Exists(path))
                {
                    File.Delete(path);
                }
                UnityEngine.Object.DestroyImmediate(root);
            }
        }

        [Test]
        public void OverAValidBridgeTheWaterIsNotTheHazard()
        {
            Assert.That(ShorelineGapOnTheBridgeApproach(true, new Vector3(0.1f, 0f, 17.2f)), Is.GreaterThan(100f));
        }

        [Test]
        public void WalkingUpToAValidBridgeIsNotApproachingTheWater()
        {
            // 4 m before the deck, in line with it: the scalar speed of a bridge approach must not
            // read as a predicted impact into the lake behind it.
            Assert.That(
                ShorelineGapOnTheBridgeApproach(true, new Vector3(0.1f, 0f, 13f)),
                Is.GreaterThan(100f));
        }

        [Test]
        public void BesideAValidBridgeTheWaterIsStillTheHazard()
        {
            Assert.That(
                ShorelineGapOnTheBridgeApproach(true, new Vector3(5f, 0f, 16f)),
                Is.LessThan(5f));
        }

        [Test]
        public void OverAnInvalidBridgeTheWaterIsStillTheHazard()
        {
            Assert.That(ShorelineGapOnTheBridgeApproach(false, new Vector3(0.1f, 0f, 17.2f)), Is.LessThan(2f));
        }
    }
}
