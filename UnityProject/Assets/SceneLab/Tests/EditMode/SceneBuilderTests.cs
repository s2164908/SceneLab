using System.Collections.Generic;
using System.IO;
using NUnit.Framework;
using SceneLab;
using SceneLab.Editor;
using UnityEngine;
using UnityEngine.Rendering;

namespace SceneLab.EditModeTests
{
    public static class TestEpisode
    {
        public static EpisodeInputsDto For(SceneSpecDto spec)
        {
            return new EpisodeInputsDto
            {
                seed = spec.seed,
                effective_robot_pose = spec.robot.spawn,
                effective_lamp_intensity = spec.robot.headlight_intensity,
                lamp_gain = 1.0f,
            };
        }
    }

    public sealed class SceneBuilderTests
    {
        private static SceneSpecDto LoadSpec()
        {
            string path = Path.Combine(CommandLineArgs.ProjectRoot(), "in", "spec.json");
            return JsonUtility.FromJson<SceneSpecDto>(File.ReadAllText(path));
        }

        [Test]
        public void NoMissingScripts()
        {
            var spec = LoadSpec();
            var scene = SceneBuilder.Construct(spec, TestEpisode.For(spec));
            try
            {
                var inspection = SceneInspector.Inspect(scene);
                Assert.Zero(inspection.missing_script_count);
            }
            finally
            {
                Object.DestroyImmediate(scene.root);
            }
        }

        [Test]
        public void ExactlyThreeNamedCameras()
        {
            var spec = LoadSpec();
            var scene = SceneBuilder.Construct(spec, TestEpisode.For(spec));
            try
            {
                var inspection = SceneInspector.Inspect(scene);
                CollectionAssert.AreEquivalent(
                    new[] { "chase", "interior_fixed", "exterior_fixed" }, inspection.camera_ids);
            }
            finally
            {
                Object.DestroyImmediate(scene.root);
            }
        }

        [Test]
        public void RebuildTwice_NoDuplicates()
        {
            var spec = LoadSpec();
            var first = SceneBuilder.Construct(spec, TestEpisode.For(spec));
            var firstCount = SceneInspector.Inspect(first).objects.Count;
            var second = SceneBuilder.Construct(spec, TestEpisode.For(spec));
            try
            {
                var roots = new List<GameObject>();
                foreach (var candidate in Object.FindObjectsByType<GameObject>(
                             FindObjectsSortMode.None))
                {
                    if (candidate.name == "SceneLabRoot" && candidate.transform.parent == null)
                    {
                        roots.Add(candidate);
                    }
                }
                Assert.AreEqual(1, roots.Count, "rebuilding must replace, not duplicate, the root");
                Assert.AreEqual(firstCount, SceneInspector.Inspect(second).objects.Count);
                Assert.AreSame(second.root, roots[0]);
            }
            finally
            {
                Object.DestroyImmediate(second.root);
            }
        }

        [Test]
        public void RequiredObjectsPresent()
        {
            var spec = LoadSpec();
            var scene = SceneBuilder.Construct(spec, TestEpisode.For(spec));
            try
            {
                foreach (string name in new[]
                         {
                             "Pipe", "PipeColliders", "SupportDeck", "ExitZone", "Robot",
                             "Headlight", "EntryProxyLight", "Sun", "Ground", "chase",
                             "interior_fixed", "exterior_fixed",
                         })
                {
                    Assert.IsNotNull(
                        GameObject.Find(name), $"required scene object {name} is missing");
                }
            }
            finally
            {
                Object.DestroyImmediate(scene.root);
            }
        }

        private static Light LightOf(string name)
        {
            var found = GameObject.Find(name);
            Assert.IsNotNull(found, $"{name} is missing");
            var light = found.GetComponent<Light>();
            Assert.IsNotNull(light, $"{name} has no Light");
            return light;
        }

        [Test]
        public void Photometry_ScalesPunctualLightsByTheDocumentedConstants()
        {
            var spec = LoadSpec();
            var episode = TestEpisode.For(spec);
            episode.lamp_gain = 1.05f;
            episode.effective_lamp_intensity = spec.robot.headlight_intensity * 1.05f;
            var scene = SceneBuilder.Construct(spec, episode);
            try
            {
                // The headlight uses the episode's effective (gain-scaled) intensity, so replays
                // with different lamp gains differ in their lamp as EpisodeProtocol v1 requires.
                Assert.AreEqual(
                    episode.effective_lamp_intensity / Photometry.HeadlightUnitsPerUrpIntensity,
                    LightOf("Headlight").intensity, 1e-4f);
                Assert.AreEqual(
                    spec.lighting.entry_proxy_intensity
                        / Photometry.DaylightSpillUnitsPerUrpIntensity,
                    LightOf("EntryProxyLight").intensity, 1e-4f);
                Assert.AreEqual(
                    spec.environment.outside_sun_intensity, LightOf("Sun").intensity, 1e-4f);
            }
            finally
            {
                Object.DestroyImmediate(scene.root);
            }
        }

        [Test]
        public void EntryProxy_SitsAtTheCentrelineEndFacingInward()
        {
            var spec = LoadSpec();
            var scene = SceneBuilder.Construct(spec, TestEpisode.For(spec));
            try
            {
                var centres = scene.pipe.ring_centres;
                Vector3 end = centres[centres.Count - 1];
                Vector3 inward = (centres[centres.Count - 2] - end).normalized;
                var proxy = LightOf("EntryProxyLight");
                Assert.Less(Vector3.Distance(proxy.transform.position, end), 1e-3f);
                Assert.Greater(Vector3.Dot(proxy.transform.forward, inward), 0.999f);
                Assert.AreEqual(LightType.Spot, proxy.type);
                Assert.AreEqual(spec.lighting.entry_proxy_enabled, proxy.enabled);
            }
            finally
            {
                Object.DestroyImmediate(scene.root);
            }
        }

        [Test]
        public void InteriorIsShadedFromTheSun()
        {
            var spec = LoadSpec();
            var scene = SceneBuilder.Construct(spec, TestEpisode.For(spec));
            try
            {
                Assert.AreNotEqual(LightShadows.None, LightOf("Sun").shadows);
                var pipe = GameObject.Find("Pipe").GetComponent<MeshRenderer>();
                Assert.AreEqual(ShadowCastingMode.TwoSided, pipe.shadowCastingMode);
                Assert.AreEqual(0.0f, RenderSettings.reflectionIntensity, 1e-6f);
            }
            finally
            {
                Object.DestroyImmediate(scene.root);
            }
        }

        [Test]
        public void RobotLamps_AreEmissiveOnlyAndPartOfTheRobot()
        {
            var spec = LoadSpec();
            var scene = SceneBuilder.Construct(spec, TestEpisode.For(spec));
            try
            {
                foreach (string name in new[] { "Beacon", "TailLampLeft", "TailLampRight" })
                {
                    var lamp = scene.robot.transform.Find(name);
                    Assert.IsNotNull(lamp, $"robot lamp {name} is missing");
                    Assert.IsNull(lamp.GetComponent<Light>(), $"{name} must not light the scene");
                    Assert.IsNull(lamp.GetComponent<Collider>(), $"{name} must not collide");
                }
            }
            finally
            {
                Object.DestroyImmediate(scene.root);
            }
        }

        [Test]
        public void SceneSpecDto_RoundTrips_CanonicalFixture()
        {
            // The spec is whatever the job supplied: the canonical fixture for the reference runs, a
            // planner-written scene otherwise. Nothing asserted here may therefore be a value of the
            // fixture; value drift between schemas/v1 and the DTO classes is caught by the runner,
            // which compares dto_roundtrip.json with the spec's canonical bytes.
            string specPath = Path.Combine(CommandLineArgs.ProjectRoot(), "in", "spec.json");
            string outDir = CommandLineArgs.Value("-sceneLabOut");
            var spec = JsonUtility.FromJson<SceneSpecDto>(File.ReadAllText(specPath));
            Assert.IsFalse(string.IsNullOrEmpty(spec.scene_id), "the DTO lost scene_id");
            Assert.Greater(spec.pipe.radial_segments, 0, "the DTO lost pipe.radial_segments");
            Assert.Greater(spec.pipe.axial_segments, 0, "the DTO lost pipe.axial_segments");
            Assert.AreEqual(3, spec.cameras.Count);
            Assert.AreEqual("waypoint_v1", spec.robot.controller);
            if (!string.IsNullOrEmpty(outDir))
            {
                Directory.CreateDirectory(outDir);
                File.WriteAllText(
                    Path.Combine(outDir, "dto_roundtrip.json"), JsonUtility.ToJson(spec, true));
            }
        }
    }
}
