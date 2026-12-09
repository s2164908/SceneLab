// Spike S-URP (S3-B24; 05 §4.2 "Lighting", RK4): apply the URP shadow distance and cascade count at
// runtime, without persisting anything to the template.
//
// The plan lets a spec set /lighting/urp/shadow_distance_m (5 to 150) and shadow_cascades (1 to 4) and
// applies them at runtime in the PlayMode phase, so the template's Assets, Packages and ProjectSettings
// keep their hashes from job to job. Two routes (spine v1 P6):
//   clone    an in-memory copy of the active pipeline asset, edited and made the current quality level's
//            pipeline for the run, then put back
//   restore  the active pipeline asset itself edited in memory, its values put back at the end
// "none" is the control: nothing is applied. The route and the values come from the command line
// (-sceneLabUrpRoute, -sceneLabUrpDistance, -sceneLabUrpCascades); scripts/unity_v2_surp.py runs ten
// launches per route in one workspace and compares the template hash after every launch.
// Each launch also checks the override took effect on the renderer: a 3 m cube's shadow is rendered from
// camera distances out to 140 m and compared with the same view without shadow casting, and the largest
// distance that still shows the shadow is logged against the applied distance (URP measures the shadow
// distance from the camera). Results go to -sceneLabOut/s_urp.json.

using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.TestTools;

namespace SceneLab.V2.SpikeTests
{
    public sealed class UrpOverrideSpikeTests
    {
        private const float SunAzimuthDeg = 250f;
        private const float SunElevationDeg = 30f;
        private const float CaptureBearingDeg = 160f;
        private const float CasterSizeM = 3f;
        private const float ShadowFraction = 0.15f;
        private static readonly float[] CameraDistancesM = { 6f, 12f, 25f, 40f, 55f, 70f, 100f, 140f };

        private readonly List<Object> _created = new List<Object>();

        [TearDown]
        public void TearDown()
        {
            foreach (var o in _created)
            {
                if (o != null)
                {
                    Object.DestroyImmediate(o);
                }
            }
            _created.Clear();
        }

        private static string Arg(string name, string fallback)
        {
            var args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == name)
                {
                    return args[i + 1];
                }
            }
            return fallback;
        }

        private static JsonValue State(string label, UniversalRenderPipelineAsset asset)
        {
            var q = QualitySettings.renderPipeline;
            var d = GraphicsSettings.defaultRenderPipeline;
            return JsonValue.NewObject()
                .Set("label", label)
                .Set("asset", asset == null ? null : asset.name)
                .Set("asset_instance_id", asset == null ? 0L : (long)asset.GetInstanceID())
                .Set("shadow_distance_m", asset == null ? 0.0 : System.Math.Round(asset.shadowDistance, 6))
                .Set("shadow_cascades", asset == null ? 0L : (long)asset.shadowCascadeCount)
                .Set("quality_level", (long)QualitySettings.GetQualityLevel())
                .Set("quality_pipeline", q == null ? null : q.name)
                .Set("default_pipeline", d == null ? null : d.name);
        }

        private float RenderLuminance(Camera camera, RenderTexture target, Texture2D readback)
        {
            camera.targetTexture = target;
            camera.Render();
            var previous = RenderTexture.active;
            RenderTexture.active = target;
            readback.ReadPixels(new Rect(0, 0, target.width, target.height), 0, 0);
            RenderTexture.active = previous;
            // A 3 x 3 window at the screen centre, where the camera aims: the shadow's middle.
            int cx = target.width / 2;
            int cy = target.height / 2;
            double sum = 0.0;
            for (int y = cy - 1; y <= cy + 1; y++)
            {
                for (int x = cx - 1; x <= cx + 1; x++)
                {
                    var c = readback.GetPixel(x, y);
                    sum += 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b;
                }
            }
            return (float)(sum / 9.0);
        }

        [UnityTest, Timeout(600000)]
        public IEnumerator Shadow_Override_TakesEffectAtRuntime_AndIsPutBack()
        {
            string route = Arg("-sceneLabUrpRoute", "none");
            float distance = float.Parse(Arg("-sceneLabUrpDistance", "50"), CultureInfo.InvariantCulture);
            int cascades = int.Parse(Arg("-sceneLabUrpCascades", "4"), CultureInfo.InvariantCulture);
            string outDir = Arg("-sceneLabOut", null);
            Assert.IsNotNull(outDir, "-sceneLabOut is required");
            Assert.Contains(route, new[] { "none", "clone", "restore" });

            var original = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
            Assert.IsNotNull(original, "the template's active pipeline is not URP");
            var report = JsonValue.NewObject()
                .Set("schema_version", "1.0")
                .Set("item", "S3-B24 S-URP")
                .Set("unity_version", Application.unityVersion)
                .Set("graphics_api", SystemInfo.graphicsDeviceType.ToString())
                .Set("route", route)
                .Set("requested_distance_m", distance)
                .Set("requested_cascades", (long)cascades)
                .Set("before", State("before", original));

            float originalDistance = original.shadowDistance;
            int originalCascades = original.shadowCascadeCount;
            var originalQuality = QualitySettings.renderPipeline;
            UniversalRenderPipelineAsset clone = null;
            var presence = JsonValue.NewArray();
            float cutoff = 0f;
            try
            {
                if (route == "clone")
                {
                    clone = Object.Instantiate(original);
                    clone.name = original.name + " (S-URP clone)";
                    clone.shadowDistance = distance;
                    clone.shadowCascadeCount = cascades;
                    QualitySettings.renderPipeline = clone;
                }
                else if (route == "restore")
                {
                    original.shadowDistance = distance;
                    original.shadowCascadeCount = cascades;
                }
                var active = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
                report.Set("applied", State("applied", active));

                // The scene: a floor, one cube that casts, the sun as in the fixtures.
                var floor = GameObject.CreatePrimitive(PrimitiveType.Cube);
                floor.name = "floor";
                floor.transform.position = new Vector3(0f, -0.05f, 0f);
                floor.transform.localScale = new Vector3(600f, 0.1f, 600f);
                _created.Add(floor);
                var caster = GameObject.CreatePrimitive(PrimitiveType.Cube);
                caster.name = "caster";
                caster.transform.localScale = Vector3.one * CasterSizeM;
                caster.transform.position = new Vector3(0f, 0.5f * CasterSizeM, 0f);
                _created.Add(caster);
                var sun = new GameObject("light:sun").AddComponent<Light>();
                _created.Add(sun.gameObject);
                sun.type = LightType.Directional;
                sun.shadows = LightShadows.Soft;
                sun.intensity = 1f;
                sun.transform.rotation = Quaternion.Euler(SunElevationDeg, SunAzimuthDeg + 180f, 0f);
                Vector3 light = sun.transform.forward;
                // The shadow's middle on the floor: the mean of the cube's eight corners cast along the light.
                var middle = Vector3.zero;
                for (int i = 0; i < 8; i++)
                {
                    var corner = new Vector3(
                        (i & 1) == 0 ? -0.5f * CasterSizeM : 0.5f * CasterSizeM,
                        (i & 2) == 0 ? 0f : CasterSizeM,
                        (i & 4) == 0 ? -0.5f * CasterSizeM : 0.5f * CasterSizeM);
                    middle += corner + light * (-corner.y / light.y);
                }
                middle /= 8f;
                middle.y = 0f;

                var cameraGo = new GameObject("cam:s-urp");
                _created.Add(cameraGo);
                var camera = cameraGo.AddComponent<Camera>();
                camera.fieldOfView = 40f;
                camera.nearClipPlane = 0.1f;
                camera.farClipPlane = 600f;
                camera.clearFlags = CameraClearFlags.SolidColor;
                camera.backgroundColor = Color.black;
                var target = new RenderTexture(640, 360, 24, RenderTextureFormat.ARGB32);
                target.Create();
                var readback = new Texture2D(640, 360, TextureFormat.RGBA32, false);
                _created.Add(readback);
                var renderer = caster.GetComponent<MeshRenderer>();
                yield return null;

                foreach (float d in CameraDistancesM)
                {
                    float bearing = CaptureBearingDeg * Mathf.Deg2Rad;
                    cameraGo.transform.position = middle + new Vector3(Mathf.Sin(bearing) * d, 1.8f + 0.04f * d, Mathf.Cos(bearing) * d);
                    cameraGo.transform.LookAt(middle);
                    renderer.shadowCastingMode = ShadowCastingMode.On;
                    float shadowed = RenderLuminance(camera, target, readback);
                    renderer.shadowCastingMode = ShadowCastingMode.Off;
                    float lit = RenderLuminance(camera, target, readback);
                    renderer.shadowCastingMode = ShadowCastingMode.On;
                    float drop = lit > 1e-4f ? (lit - shadowed) / lit : 0f;
                    bool present = drop > ShadowFraction;
                    if (present)
                    {
                        cutoff = Mathf.Max(cutoff, d);
                    }
                    presence.Add(JsonValue.NewObject()
                        .Set("camera_distance_m", d)
                        .Set("lit_luminance", System.Math.Round(lit, 5))
                        .Set("shadowed_luminance", System.Math.Round(shadowed, 5))
                        .Set("relative_drop", System.Math.Round(drop, 4))
                        .Set("shadow_present", present));
                }
                camera.targetTexture = null;
                target.Release();
                Object.DestroyImmediate(target);
            }
            finally
            {
                // Put everything back before the editor exits, whichever route ran.
                if (route == "clone")
                {
                    QualitySettings.renderPipeline = originalQuality;
                    if (clone != null)
                    {
                        Object.DestroyImmediate(clone);
                    }
                }
                else if (route == "restore")
                {
                    original.shadowDistance = originalDistance;
                    original.shadowCascadeCount = originalCascades;
                }
            }
            var after = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
            report.Set("after", State("after", after));
            report.Set("restored_exactly",
                after != null && after == original && after.shadowDistance == originalDistance
                && after.shadowCascadeCount == originalCascades && QualitySettings.renderPipeline == originalQuality);
            report.Set("presence", presence);
            report.Set("cutoff_distance_m", cutoff);
            // URP draws a shadow up to about the applied distance D from the camera: the first run saw
            // it out to 6 m with D = 5 m (a single cascade's bounding sphere reaches past D), and a
            // cut-off that rises with D (6, 12, 25, 40 m for D = 10, 20, 35, 50 m). The check is that no
            // shadow is drawn beyond 1.5 D; scripts/unity_v2_surp.py checks the cut-off rises with D.
            bool effective = route == "none" || cutoff <= 1.5f * distance;
            report.Set("effect_consistent_with_distance", effective);
            report.Set("cutoff_over_distance", distance > 0f ? System.Math.Round(cutoff / distance, 4) : 0.0);
            Directory.CreateDirectory(outDir);
            File.WriteAllText(Path.Combine(outDir, "s_urp.json"), report.ToPrettyString(), new UTF8Encoding(false));
            Assert.IsTrue(effective, $"a shadow is still drawn at {cutoff} m with the shadow distance at {distance} m");
        }
    }
}
