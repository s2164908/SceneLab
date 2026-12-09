// Spike S-PROBE (S3-B30, the W0 half; 05 §11.1 and 07 §3.2).
//
// Answers the spike's two questions on the real renderer:
//   1. Do shadow casters still render into the shadow map when the probe renderer's opaque filter is
//      Nothing (so the probe sees a caster's shadow without drawing the caster's beauty pass)?
//   2. How many core-footprint pixels does a caster's shadow cover on the support surface at each
//      camera distance, for the stream-A, doorway (stream B indoors) and yard (stream B outdoors)
//      rigs, and where does the 200-pixel measurability floor cut off? The shadow-distance fade (G)
//      at long range is the camera-distance shadow loss defect D2 exercises.
// It builds its own scene (a floor on the Support layer, two box casters on the Furniture layer, the
// sun at the fixtures' 250 / 30 degrees), renders the probe through a SingleCameraRequest with the
// probe renderer selected, and writes s_probe.json (plus R' images) to -sceneLabOut. Design values
// (rig heights, fields of view, distances) are proposals that S3-B30 fixes with the capture profile.
//   Unity -batchmode -quit -projectPath WORKSPACE -executeMethod SceneLab.V2.Editor.Probe.SProbeSpike.Run -sceneLabOut OUT

using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using SceneLab.V2.Editor.Build;
using SceneLab.V2.Json;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using Object = UnityEngine.Object;

namespace SceneLab.V2.Editor.Probe
{
    public static class SProbeSpike
    {
        public const int MeasurableFloorPx = 200;
        public const float CoreShrink = 0.30f;
        public const float SunAzimuthDeg = 250f;
        public const float SunElevationDeg = 30f;
        /// <summary>Bearing from the caster to the camera: side-on to the shadow, which falls towards 70 degrees.</summary>
        public const float CameraBearingDeg = 160f;

        private sealed class Rig
        {
            public string Name;
            public float HeightM;
            public float FovDeg;
            public int Width;
            public int Height;
            public float[] DistancesM;
        }

        private static readonly Rig[] Rigs =
        {
            new Rig { Name = "stream_a_chase", HeightM = 1.8f, FovDeg = 60f, Width = 640, Height = 360, DistancesM = new[] { 2.5f, 3.5f, 5f } },
            new Rig { Name = "stream_b_doorway", HeightM = 1.6f, FovDeg = 60f, Width = 1280, Height = 720, DistancesM = new[] { 2f, 3f, 5f, 8f, 12f } },
            new Rig { Name = "stream_b_yard", HeightM = 6f, FovDeg = 40f, Width = 1280, Height = 720, DistancesM = new[] { 5f, 8f, 12f, 18f, 25f, 35f, 45f, 55f, 70f } },
        };

        private sealed class Caster
        {
            public string Name;
            public Vector3 Size;
            public GameObject Go;
        }

        public static void Run()
        {
            string outDir = CommandLine.Value("-sceneLabOut");
            int code = 1;
            try
            {
                Directory.CreateDirectory(outDir);
                var report = Execute(outDir);
                BuildEntryV2.Write(outDir, "s_probe.json", report);
                code = 0;
            }
            catch (Exception exception)
            {
                Debug.LogException(exception);
                if (!string.IsNullOrEmpty(outDir))
                {
                    File.WriteAllText(Path.Combine(outDir, "s_probe_error.txt"), exception.ToString(), new UTF8Encoding(false));
                }
            }
            EditorApplication.Exit(code);
        }

        private static JsonValue Execute(string outDir)
        {
            int rendererIndex = ProbeRendererSetup.Ensure();
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            int support = LayerMask.NameToLayer("Support");
            int furniture = LayerMask.NameToLayer("Furniture");

            var floor = GameObject.CreatePrimitive(PrimitiveType.Cube);
            floor.name = "floor";
            floor.layer = support;
            floor.transform.position = new Vector3(0f, -0.05f, 0f);
            floor.transform.localScale = new Vector3(200f, 0.1f, 200f);

            var casters = new List<Caster>
            {
                new Caster { Name = "box_1m", Size = new Vector3(0.5f, 1.0f, 0.5f) },
                new Caster { Name = "robot_0_25m", Size = new Vector3(0.42f, 0.25f, 0.51f) },
            };

            var sun = new GameObject("light:sun").AddComponent<Light>();
            sun.type = LightType.Directional;
            sun.shadows = LightShadows.Soft;
            sun.intensity = 1f;
            sun.transform.rotation = SceneBuilderV2.SunRotation(SunAzimuthDeg, SunElevationDeg);
            Vector3 light = sun.transform.forward;

            var pipeline = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
            if (pipeline == null)
            {
                throw new InvalidOperationException("the template's active pipeline is not URP");
            }

            var cameraGo = new GameObject("cam:probe");
            var camera = cameraGo.AddComponent<Camera>();
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color(0f, 0f, 0f, 0f);
            camera.nearClipPlane = 0.05f;
            camera.farClipPlane = 500f;
            camera.allowMSAA = false;
            camera.allowHDR = true;
            var cameraData = camera.GetUniversalAdditionalCameraData();
            cameraData.SetRenderer(rendererIndex);
            cameraData.renderPostProcessing = false;
            cameraData.antialiasing = AntialiasingMode.None;
            cameraData.renderShadows = true;

            var rows = JsonValue.NewArray();
            bool castersRender = false;
            foreach (var caster in casters)
            {
                foreach (var other in casters)
                {
                    if (other.Go != null)
                    {
                        Object.DestroyImmediate(other.Go);
                        other.Go = null;
                    }
                }
                var go = GameObject.CreatePrimitive(PrimitiveType.Cube);
                go.name = "caster:" + caster.Name;
                go.layer = furniture;
                go.transform.localScale = caster.Size;
                go.transform.position = new Vector3(0f, 0.5f * caster.Size.y, 0f);
                caster.Go = go;
                Vector2[] footprint = CoreFootprint(go, light);
                Vector3 shadowCentre = Centroid3(footprint);
                foreach (var rig in Rigs)
                {
                    foreach (float distance in rig.DistancesM)
                    {
                        float bearing = CameraBearingDeg * Mathf.Deg2Rad;
                        var position = new Vector3(Mathf.Sin(bearing) * distance, rig.HeightM, Mathf.Cos(bearing) * distance);
                        camera.transform.position = position;
                        camera.transform.rotation = Quaternion.LookRotation(0.5f * (shadowCentre + Vector3.zero) - position, Vector3.up);
                        camera.fieldOfView = rig.FovDeg;
                        camera.aspect = (float)rig.Width / rig.Height;
                        var row = Measure(camera, rig, footprint, out bool anyShadow, out Texture2D image);
                        castersRender |= anyShadow;
                        row.Set("caster", caster.Name).Set("rig", rig.Name).Set("distance_m", distance)
                            .Set("camera_height_m", rig.HeightM).Set("fov_deg", rig.FovDeg)
                            .Set("width", (long)rig.Width).Set("height", (long)rig.Height);
                        rows.Add(row);
                        if (caster.Name == "box_1m" && (distance == rig.DistancesM[0] || distance == rig.DistancesM[rig.DistancesM.Length - 1]))
                        {
                            File.WriteAllBytes(Path.Combine(outDir, $"probe_{rig.Name}_{distance:0.#}m.png"), image.EncodeToPNG());
                        }
                        Object.DestroyImmediate(image);
                    }
                }
            }

            return JsonValue.NewObject()
                .Set("schema_version", "1.0")
                .Set("item", "S3-B30 S-PROBE (W0 half)")
                .Set("unity_version", Application.unityVersion)
                .Set("graphics_device", SystemInfo.graphicsDeviceName)
                .Set("graphics_api", SystemInfo.graphicsDeviceType.ToString())
                .Set("probe_renderer_index", (long)rendererIndex)
                .Set("shadow_distance_m", pipeline.shadowDistance)
                .Set("shadow_cascades", (long)pipeline.shadowCascadeCount)
                .Set("sun", JsonValue.NewObject().Set("azimuth_deg", SunAzimuthDeg).Set("elevation_deg", SunElevationDeg))
                .Set("measurable_floor_px", (long)MeasurableFloorPx)
                .Set("core_shrink", CoreShrink)
                .Set("casters_render_under_empty_filter", castersRender)
                .Set("rows", rows);
        }

        /// <summary>The caster's box projected along the light onto y = 0, convex hull, shrunk 30% about its centroid.</summary>
        private static Vector2[] CoreFootprint(GameObject caster, Vector3 light)
        {
            var points = new List<Vector2>();
            // The caster is an axis-aligned primitive cube: its box is its transform. (Collider.bounds
            // is stale until the physics scene syncs, which the first spike run hit.)
            var bounds = new Bounds(caster.transform.position, caster.transform.lossyScale);
            for (int i = 0; i < 8; i++)
            {
                var corner = new Vector3(
                    (i & 1) == 0 ? bounds.min.x : bounds.max.x,
                    (i & 2) == 0 ? bounds.min.y : bounds.max.y,
                    (i & 4) == 0 ? bounds.min.z : bounds.max.z);
                float t = -corner.y / light.y;
                var hit = corner + light * t;
                points.Add(new Vector2(hit.x, hit.z));
            }
            var hull = ConvexHull(points);
            var centre = Vector2.zero;
            foreach (var p in hull)
            {
                centre += p;
            }
            centre /= hull.Count;
            var core = new Vector2[hull.Count];
            for (int i = 0; i < hull.Count; i++)
            {
                core[i] = centre + (1f - CoreShrink) * (hull[i] - centre);
            }
            return core;
        }

        private static Vector3 Centroid3(Vector2[] polygon)
        {
            var c = Vector2.zero;
            foreach (var p in polygon)
            {
                c += p;
            }
            c /= polygon.Length;
            return new Vector3(c.x, 0f, c.y);
        }

        private static List<Vector2> ConvexHull(List<Vector2> points)
        {
            points.Sort((a, b) => a.x != b.x ? a.x.CompareTo(b.x) : a.y.CompareTo(b.y));
            var hull = new List<Vector2>();
            for (int pass = 0; pass < 2; pass++)
            {
                int start = hull.Count;
                for (int i = 0; i < points.Count; i++)
                {
                    var p = pass == 0 ? points[i] : points[points.Count - 1 - i];
                    while (hull.Count >= start + 2 && Cross(hull[hull.Count - 2], hull[hull.Count - 1], p) <= 0f)
                    {
                        hull.RemoveAt(hull.Count - 1);
                    }
                    hull.Add(p);
                }
                hull.RemoveAt(hull.Count - 1);
            }
            return hull;
        }

        private static float Cross(Vector2 o, Vector2 a, Vector2 b)
        {
            return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
        }

        private static JsonValue Measure(Camera camera, Rig rig, Vector2[] footprint, out bool anyShadow, out Texture2D image)
        {
            var target = new RenderTexture(rig.Width, rig.Height, 24, RenderTextureFormat.ARGBFloat, RenderTextureReadWrite.Linear);
            target.Create();
            var request = new UniversalRenderPipeline.SingleCameraRequest { destination = target };
            if (!RenderPipeline.SupportsRenderRequest(camera, request))
            {
                throw new InvalidOperationException("the pipeline does not support a SingleCameraRequest");
            }
            RenderPipeline.SubmitRenderRequest(camera, request);
            var readback = new Texture2D(rig.Width, rig.Height, TextureFormat.RGBAFloat, false, true);
            var previous = RenderTexture.active;
            RenderTexture.active = target;
            readback.ReadPixels(new Rect(0, 0, rig.Width, rig.Height), 0, 0);
            readback.Apply();
            RenderTexture.active = previous;
            target.Release();
            Object.DestroyImmediate(target);

            // The core footprint in pixel coordinates (origin bottom-left, as ReadPixels).
            var screen = new Vector2[footprint.Length];
            float minX = float.MaxValue, minY = float.MaxValue, maxX = float.MinValue, maxY = float.MinValue;
            bool behind = false;
            for (int i = 0; i < footprint.Length; i++)
            {
                var s = ToPixel(camera, rig, new Vector3(footprint[i].x, 0f, footprint[i].y));
                behind |= s.z <= 0f;
                screen[i] = new Vector2(s.x, s.y);
                minX = Mathf.Min(minX, s.x);
                minY = Mathf.Min(minY, s.y);
                maxX = Mathf.Max(maxX, s.x);
                maxY = Mathf.Max(maxY, s.y);
            }
            var pixels = readback.GetPixels();
            long supportPx = 0;
            long shadowedSupportPx = 0;
            long footprintPx = 0;
            long shadowedFootprintPx = 0;
            double fadeSum = 0.0;
            var cascades = new long[5];
            var grey = new Color[pixels.Length];
            for (int i = 0; i < pixels.Length; i++)
            {
                var c = pixels[i];
                float shadowed = Mathf.Lerp(c.r, 1f, c.g);
                grey[i] = new Color(shadowed, shadowed, shadowed, 1f);
                if (c.a < 0.5f)
                {
                    continue;
                }
                supportPx++;
                bool dark = shadowed < 0.5f;
                if (dark)
                {
                    shadowedSupportPx++;
                }
                int x = i % rig.Width;
                int y = i / rig.Width;
                if (behind || x + 0.5f < minX || x + 0.5f > maxX || y + 0.5f < minY || y + 0.5f > maxY)
                {
                    continue;
                }
                if (!Inside(screen, new Vector2(x + 0.5f, y + 0.5f)))
                {
                    continue;
                }
                footprintPx++;
                fadeSum += c.g;
                cascades[Mathf.Clamp(Mathf.RoundToInt(c.b * 4f), 0, 4)]++;
                if (dark)
                {
                    shadowedFootprintPx++;
                }
            }
            Object.DestroyImmediate(readback);
            image = new Texture2D(rig.Width, rig.Height, TextureFormat.RGB24, false, true);
            image.SetPixels(grey);
            image.Apply();
            anyShadow = shadowedSupportPx > 0;
            int cascade = 0;
            for (int i = 1; i < cascades.Length; i++)
            {
                if (cascades[i] > cascades[cascade])
                {
                    cascade = i;
                }
            }
            return JsonValue.NewObject()
                .Set("support_px", supportPx)
                .Set("shadowed_support_px", shadowedSupportPx)
                .Set("footprint_px", footprintPx)
                .Set("shadowed_footprint_px", shadowedFootprintPx)
                .Set("presence", footprintPx > 0 ? Math.Round((double)shadowedFootprintPx / footprintPx, 4) : 0.0)
                .Set("mean_fade", footprintPx > 0 ? Math.Round(fadeSum / footprintPx, 4) : 0.0)
                .Set("cascade_mode", (long)cascade)
                .Set("measurable", footprintPx >= MeasurableFloorPx);
        }

        /// <summary>
        /// A world point in the render target's pixels (origin bottom-left, z = view depth). Projected
        /// by hand: Camera.WorldToScreenPoint uses the camera's own pixel rect, which a camera rendering
        /// through a SingleCameraRequest does not take from the render target, so the second S-PROBE run
        /// placed the footprints at the wrong pixels (shadowed footprint 0 in every row).
        /// </summary>
        private static Vector3 ToPixel(Camera camera, Rig rig, Vector3 world)
        {
            camera.aspect = (float)rig.Width / rig.Height;
            Vector4 clip = camera.projectionMatrix * camera.worldToCameraMatrix * new Vector4(world.x, world.y, world.z, 1f);
            if (clip.w <= 1e-6f)
            {
                return new Vector3(0f, 0f, -1f);
            }
            return new Vector3((clip.x / clip.w * 0.5f + 0.5f) * rig.Width, (clip.y / clip.w * 0.5f + 0.5f) * rig.Height, clip.w);
        }

        // Point in a convex polygon of either winding.
        private static bool Inside(Vector2[] polygon, Vector2 point)
        {
            int sign = 0;
            for (int i = 0; i < polygon.Length; i++)
            {
                float cross = Cross(polygon[i], polygon[(i + 1) % polygon.Length], point);
                int s = cross > 0f ? 1 : cross < 0f ? -1 : 0;
                if (s == 0)
                {
                    continue;
                }
                if (sign == 0)
                {
                    sign = s;
                }
                else if (s != sign)
                {
                    return false;
                }
            }
            return true;
        }
    }
}
