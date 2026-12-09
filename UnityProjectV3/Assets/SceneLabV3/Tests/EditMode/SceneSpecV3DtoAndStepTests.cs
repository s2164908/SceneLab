using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using SceneLab.V3.Hazards;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Spec;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class SceneSpecV3DtoAndStepTests
    {
        private const string Minimal =
            "{\"capability\":1,\"scene_id\":\"s1\",\"schema_version\":\"3.0\",\"shell\":{\"id\":\"test_pad_v1\"},\"task_id\":\"t1\"}";

        [Test]
        public void MeanAngularVelocityIntegratesBackToTheOrientation()
        {
            Quaternion start = Quaternion.Euler(10f, 30f, -5f);
            Quaternion turn = Quaternion.AngleAxis(0.5f * Mathf.Rad2Deg * 0.02f, Vector3.up);
            Quaternion end = turn * start;
            Vector3 omega = EpisodeRunnerV3.MeanAngularVelocity(start, end, 0.02f);
            Assert.AreEqual(0f, omega.x, 1e-4f);
            Assert.AreEqual(0.5f, omega.y, 1e-3f);
            Assert.AreEqual(0f, omega.z, 1e-4f);
            Assert.AreEqual(
                Vector3.zero,
                EpisodeRunnerV3.MeanAngularVelocity(start, start, 0.02f));
        }

        [Test]
        public void Dto_RoundTripsCanonicalBytes()
        {
            byte[] bytes = new UTF8Encoding(false).GetBytes(Minimal);
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(bytes);
            Assert.AreEqual("s1", dto.scene_id);
            CollectionAssert.AreEqual(bytes, dto.ToCanonicalBytes());
        }

        [Test]
        public void Dto_RejectsAnotherSchema()
        {
            byte[] bytes = new UTF8Encoding(false).GetBytes(Minimal.Replace("\"3.0\"", "\"2.0\""));
            var error = Assert.Throws<SpecFormatException>(() => SceneSpecV3Dto.ParseUtf8(bytes));
            StringAssert.Contains("/schema_version", error.Message);
        }

        [Test]
        public void ManualStepClock_PinsTwentyMillisecondsToFourSimulations()
        {
            Assert.AreEqual(0.02f, ManualStepClock.FrameSeconds, 0f);
            Assert.AreEqual(0.005f, ManualStepClock.PhysicsStepSeconds, 0f);
            Assert.AreEqual(4, ManualStepClock.StepsPerFrame);
            Assert.AreEqual(6000, ManualStepClock.StepsForFrames(1500));
        }

        [Test]
        public void SceneBuilder_MakesEveryColliderProvideContacts()
        {
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(Minimal));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(dto, null);
            try
            {
                Collider[] colliders = result.Root.GetComponentsInChildren<Collider>(true);
                Assert.Greater(colliders.Length, 0);
                foreach (Collider collider in colliders)
                {
                    Assert.IsTrue(collider.providesContacts, collider.name);
                }
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void MetricsWriterCollectsTypedProviderValues()
        {
            var root = new GameObject("metrics-root");
            MetricProviderV3Test provider = root.AddComponent<MetricProviderV3Test>();
            provider.value = 1.25f;
            string directory = System.IO.Path.Combine(
                System.IO.Path.GetTempPath(),
                "scenelab-v3-metrics-" + System.Guid.NewGuid().ToString("N"));
            try
            {
                EpisodeMetricsWriterV3.Write(root, directory);
                JsonValue written = JsonValue.ParseUtf8(
                    System.IO.File.ReadAllBytes(System.IO.Path.Combine(directory, "metrics.json")));
                Assert.IsTrue(written.TryGet("test_value", out JsonValue value));
                Assert.AreEqual(1.25, value.AsDouble, 1e-6);
            }
            finally
            {
                Object.DestroyImmediate(root);
                if (System.IO.Directory.Exists(directory))
                {
                    System.IO.Directory.Delete(directory, true);
                }
            }
        }

        [Test]
        public void SceneBuilderBuildsWaterAsATypedVolumeWithoutACollider()
        {
            const string waterScene =
                "{\"capability\":6,\"hazards\":[{\"kind\":\"water\",\"depth_m\":2.0," +
                "\"polygon\":[{\"x\":0,\"z\":0},{\"x\":4,\"z\":0}," +
                "{\"x\":4,\"z\":4},{\"x\":0,\"z\":4}]}]," +
                "\"scene_id\":\"water\",\"schema_version\":\"3.0\",\"task_id\":\"water-task\"}";
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(
                System.Text.Encoding.UTF8.GetBytes(waterScene));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(dto, null);
            try
            {
                WaterVolumeV3 water = result.Root.GetComponentInChildren<WaterVolumeV3>(true);
                Assert.IsNotNull(water);
                Assert.IsNull(water.GetComponent<Collider>());
                Assert.IsTrue(water.ContainsLocalXZ(new Vector2(2f, 2f)));
                Assert.IsFalse(water.ContainsLocalXZ(new Vector2(5f, 2f)));
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }
    }

    public sealed class MetricProviderV3Test : MonoBehaviour, IEpisodeMetricsV3
    {
        public float value;

        public void CollectMetrics(System.Collections.Generic.IDictionary<string, object> metrics)
        {
            metrics["test_value"] = value;
        }
    }
}
