using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Episode;
using SceneLab.V3.Spec;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class RuntimePhysicsSettingsV3Tests
    {
        private sealed class FakeVehicleReadback : MonoBehaviour, IRuntimePhysicsReadbackV3
        {
            public void CollectRuntimePhysics(RuntimePhysicsReadbackV3 sink)
            {
                sink.AddVehicle("car", true, 5.0, 4, 8);
            }
        }

        private static RuntimePhysicsSettingsV3 Settings(GameObject target, int iterations, int velocity, float sleep)
        {
            var settings = target.AddComponent<RuntimePhysicsSettingsV3>();
            settings.subjectId = target.name;
            settings.solverIterations = iterations;
            settings.solverVelocityIterations = velocity;
            settings.sleepThreshold = sleep;
            return settings;
        }

        [Test]
        public void ApplySetsTheDeclaredValuesOnARigidbody()
        {
            var body = new GameObject("body");
            try
            {
                var rigidbody = body.AddComponent<Rigidbody>();
                rigidbody.solverIterations = 6;
                rigidbody.solverVelocityIterations = 1;
                rigidbody.sleepThreshold = 0f;
                RuntimePhysicsSettingsV3 settings = Settings(body, 8, 2, 0.005f);
                Assert.IsFalse(settings.applied);
                settings.Apply();
                Assert.IsTrue(settings.applied);
                Assert.AreEqual(8, rigidbody.solverIterations);
                Assert.AreEqual(2, rigidbody.solverVelocityIterations);
                Assert.AreEqual(0.005f, rigidbody.sleepThreshold, 1e-7f);
            }
            finally
            {
                Object.DestroyImmediate(body);
            }
        }

        [Test]
        public void ApplySetsTheDeclaredValuesOnAnArticulationRoot()
        {
            var body = new GameObject("pelvis");
            try
            {
                var articulation = body.AddComponent<ArticulationBody>();
                RuntimePhysicsSettingsV3 settings = Settings(body, 32, 8, 0f);
                settings.kind = RuntimePhysicsSettingsV3.Humanoid;
                settings.Apply();
                Assert.AreEqual(32, articulation.solverIterations);
                Assert.AreEqual(8, articulation.solverVelocityIterations);
                Assert.AreEqual(0f, articulation.sleepThreshold, 1e-7f);
            }
            finally
            {
                Object.DestroyImmediate(body);
            }
        }

        [Test]
        public void AFieldLeftAtMinusOneIsOnlyRecordedNotApplied()
        {
            var body = new GameObject("chassis");
            try
            {
                var articulation = body.AddComponent<ArticulationBody>();
                articulation.solverIterations = 150;
                articulation.solverVelocityIterations = 150;
                RuntimePhysicsSettingsV3 settings = Settings(body, -1, -1, -1f);
                settings.kind = RuntimePhysicsSettingsV3.JackalArticulation;
                settings.Apply();
                Assert.AreEqual(150, articulation.solverIterations);
                Assert.AreEqual(150, articulation.solverVelocityIterations);
            }
            finally
            {
                Object.DestroyImmediate(body);
            }
        }

        [Test]
        public void TheReadBackHoldsTheLiveValuesInTheAgreedShape()
        {
            var root = new GameObject("root");
            try
            {
                var prop = new GameObject("prop");
                prop.transform.SetParent(root.transform, false);
                var rigidbody = prop.AddComponent<Rigidbody>();
                RuntimePhysicsSettingsV3 settings = Settings(prop, 8, 2, 0.005f);
                var pelvis = new GameObject("pelvis");
                pelvis.transform.SetParent(root.transform, false);
                pelvis.AddComponent<ArticulationBody>();
                RuntimePhysicsSettingsV3 humanoid = Settings(pelvis, 32, 8, 0f);
                humanoid.kind = RuntimePhysicsSettingsV3.Humanoid;
                root.AddComponent<FakeVehicleReadback>();

                JsonValue before = RuntimePhysicsSettingsV3.ReadBack(root);
                Assert.IsTrue(before.TryGet("applied", out JsonValue notYet));
                Assert.IsFalse(notYet.AsBool, "nothing has applied yet");

                settings.Apply();
                humanoid.Apply();
                rigidbody.solverIterations = 9; // the read-back is the LIVE value, not the intended one
                JsonValue readBack = RuntimePhysicsSettingsV3.ReadBack(root);
                Assert.IsTrue(readBack.TryGet("applied", out JsonValue applied));
                Assert.IsTrue(applied.AsBool);
                Assert.IsTrue(readBack.TryGet("bodies", out JsonValue bodies));
                Assert.AreEqual(1, bodies.Items.Count);
                Assert.IsTrue(bodies.Items[0].TryGet("solver_iterations", out JsonValue live));
                Assert.AreEqual(9.0, live.AsDouble, 1e-9, "live read-back, not the intended 8");
                Assert.IsTrue(bodies.Items[0].TryGet("kind", out JsonValue kind));
                Assert.AreEqual("dynamic_body", kind.AsString);
                Assert.IsTrue(bodies.Items[0].TryGet("sleep_threshold", out JsonValue sleep));
                Assert.AreEqual(0.005, sleep.AsDouble, 1e-6);
                Assert.IsTrue(readBack.TryGet("articulations", out JsonValue articulations));
                Assert.AreEqual(1, articulations.Items.Count);
                Assert.IsTrue(articulations.Items[0].TryGet("kind", out JsonValue articulationKind));
                Assert.AreEqual("humanoid", articulationKind.AsString);
                Assert.IsTrue(articulations.Items[0].TryGet("solver_iterations", out JsonValue humanoidIterations));
                Assert.AreEqual(32.0, humanoidIterations.AsDouble, 1e-9);
                Assert.IsTrue(readBack.TryGet("vehicles", out JsonValue vehicles));
                Assert.AreEqual(1, vehicles.Items.Count, "a component that owns other settings reports them");
                Assert.IsTrue(vehicles.Items[0].TryGet("steps_above", out JsonValue stepsAbove));
                Assert.AreEqual(8.0, stepsAbove.AsDouble, 1e-9);
            }
            finally
            {
                Object.DestroyImmediate(root);
            }
        }

        [Test]
        public void AGraspIsRecordedLiveOnTheEntryOfTheBodyItRaised()
        {
            var root = new GameObject("root");
            try
            {
                var prop = new GameObject("held");
                prop.transform.SetParent(root.transform, false);
                var rigidbody = prop.AddComponent<Rigidbody>();
                RuntimePhysicsSettingsV3 settings = Settings(prop, 8, 2, 0.005f);
                settings.Apply();
                rigidbody.solverIterations = 60; // what ContactGatedGraspV3 does at the joint
                rigidbody.solverVelocityIterations = 20;
                RuntimePhysicsSettingsV3.RecordGrasp(prop);
                rigidbody.solverIterations = 8; // released again
                rigidbody.solverVelocityIterations = 2;
                JsonValue readBack = RuntimePhysicsSettingsV3.ReadBack(root);
                readBack.TryGet("bodies", out JsonValue bodies);
                Assert.IsTrue(bodies.Items[0].TryGet("solver_iterations", out JsonValue baseValue));
                Assert.AreEqual(8.0, baseValue.AsDouble, 1e-9, "the base fields are the live values now");
                Assert.IsTrue(bodies.Items[0].TryGet("grasp", out JsonValue grasp));
                Assert.IsTrue(grasp.TryGet("solver_iterations", out JsonValue graspIterations));
                Assert.AreEqual(60.0, graspIterations.AsDouble, 1e-9);
                Assert.IsTrue(grasp.TryGet("solver_velocity_iterations", out JsonValue graspVelocity));
                Assert.AreEqual(20.0, graspVelocity.AsDouble, 1e-9);
            }
            finally
            {
                Object.DestroyImmediate(root);
            }
        }

        [Test]
        public void TheBuilderGivesEveryDynamicBodyIncludingTheHeldBallTheExplicitValues()
        {
            const string scene =
                "{\"actors\":[{\"actor_id\":\"ball\",\"actor_kind\":\"ball\"," +
                "\"capability\":{\"actions\":[\"drop\"]},\"controller\":\"drop_v1\"," +
                "\"pose\":{\"position\":{\"x\":0,\"y\":1.05,\"z\":0},\"yaw_deg\":0}}]," +
                "\"bodies\":[" +
                "{\"body_id\":\"ball\",\"body_kind\":\"dynamic\",\"mass_kg\":0.72," +
                "\"colliders\":[{\"kind\":\"sphere\",\"size_m\":[0.1,0.1,0.1]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}," +
                "{\"body_id\":\"crate\",\"body_kind\":\"dynamic\",\"mass_kg\":2," +
                "\"pose\":{\"position\":{\"x\":2,\"y\":0.3,\"z\":1},\"yaw_deg\":0}," +
                "\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.6,0.6,0.6]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}," +
                "{\"body_id\":\"pipe\",\"body_kind\":\"static\",\"mass_kg\":2," +
                "\"pose\":{\"position\":{\"x\":0,\"y\":0.06,\"z\":2},\"yaw_deg\":0}," +
                "\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.2,0.1,1.0]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}]," +
                "\"capability\":1,\"materials\":{}," +
                "\"scene_id\":\"rps\",\"schema_version\":\"3.0\",\"task_id\":\"rps-task\"}";
            SceneBuildResultV3 result = SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(scene)),
                null);
            try
            {
                var seen = new HashSet<string>();
                foreach (RuntimePhysicsSettingsV3 settings in
                         result.Root.GetComponentsInChildren<RuntimePhysicsSettingsV3>(true))
                {
                    seen.Add(settings.name);
                    Assert.AreEqual("dynamic_body", settings.kind);
                    Assert.AreEqual(8, settings.solverIterations);
                    Assert.AreEqual(2, settings.solverVelocityIterations);
                    Assert.AreEqual(0.005f, settings.sleepThreshold, 1e-7f);
                    settings.Apply();
                    var body = settings.GetComponent<Rigidbody>();
                    Assert.AreEqual(8, body.solverIterations);
                    Assert.AreEqual(2, body.solverVelocityIterations);
                }
                Assert.IsTrue(seen.Contains("prop:crate"), "the dynamic crate");
                Assert.IsTrue(System.Linq.Enumerable.Any(seen, name => name.Contains("ball")), "the ball, while it is held");
                Assert.IsFalse(seen.Contains("prop:pipe"), "a static (kinematic) body gets none");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        // Guard: a runtime-only property set in builder or runtime code is lost when the built scene is
        // saved and loaded. Every use of one of these setters must be in the list below with the reason it
        // is re-applied on load; a new one fails here until it is.
        private static readonly string[] RuntimeOnlySetters =
        {
            @"\.sleepThreshold\s*=[^=]",
            @"\.solverIterations\s*=[^=]",
            @"\.solverVelocityIterations\s*=[^=]",
            @"\.maxAngularVelocity\s*=[^=]",
            @"\.maxDepenetrationVelocity\s*=[^=]",
            @"\.contactOffset\s*=[^=]",
            @"ConfigureVehicleSubsteps\(",
        };

        private static readonly Dictionary<string, string> Reapplied = new Dictionary<string, string>
        {
            { "Runtime/Episode/RuntimePhysicsSettingsV3.cs", "the applier itself" },
            { "Runtime/Grasp/ContactGatedGraspV3.cs", "a grasp-time transient set while the episode runs and restored after" },
            { "Runtime/Humanoid/PhysHumanoidV3.cs", "build-time humanoid root iterations; RuntimePhysicsSettingsV3 re-applies 32/8/0 on load" },
            { "Editor/Build/CalibrationProjectilesBuilderV3.cs", "sets the SERIALISED sleepThreshold field of the body's RuntimePhysicsSettingsV3 (re-applied on load), not Rigidbody.sleepThreshold" },
            { "Runtime/Vehicle/CarControllerV3.cs", "the vehicle substeps are re-applied in Awake and at episode start through IRuntimePhysicsV3 (lane C)" },
        };

        [Test]
        public void NoRuntimeOnlySetterIsUsedWithoutAReApply()
        {
            string root = Path.GetFullPath(Path.Combine(Application.dataPath, "SceneLabV3"));
            var offenders = new List<string>();
            foreach (string folder in new[] { "Editor", "Runtime" })
            {
                foreach (string file in Directory.GetFiles(Path.Combine(root, folder), "*.cs", SearchOption.AllDirectories))
                {
                    string relative = file.Substring(root.Length + 1).Replace('\\', '/');
                    if (Reapplied.ContainsKey(relative))
                    {
                        continue;
                    }
                    string[] lines = File.ReadAllLines(file);
                    for (int index = 0; index < lines.Length; index++)
                    {
                        string line = lines[index].Trim();
                        if (line.StartsWith("//"))
                        {
                            continue;
                        }
                        foreach (string pattern in RuntimeOnlySetters)
                        {
                            if (Regex.IsMatch(line, pattern))
                            {
                                offenders.Add(relative + ":" + (index + 1) + " " + line);
                            }
                        }
                    }
                }
            }
            Assert.IsEmpty(
                offenders,
                "runtime-only physics properties set without a re-apply on load (add them to " +
                "RuntimePhysicsSettingsV3, or to the Reapplied list with the reason): " +
                string.Join("; ", offenders));
        }
    }
}
