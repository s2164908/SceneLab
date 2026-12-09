// Standardized evidence capture (plan T04): nine frame triplets (RGB PNG, linear EXR, label mask),
// frames.json, telemetry.csv and a diagnostic gate report, all written into -sceneLabOut.
//
// Masks come from owned label proxies on a dedicated layer rendered by a camera that copies the
// view camera; the view cameras exclude that layer, so the displayed frames are unaffected.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using UnityEngine;
using UnityEngine.Rendering;

namespace SceneLab
{
    [Serializable]
    public sealed class FrameEntryDto
    {
        public string camera_id;
        public float sim_time_s;
        public string rgb;
        public string linear_hdr;
        public string mask;
        public float[] camera_matrix = new float[16];
        public float[] projection_matrix = new float[16];
        public PoseDto camera_pose = new PoseDto();
        public PoseDto robot_pose = new PoseDto();
        public float fixed_exposure_ev;
        public int width = EvidenceCapture.Width;
        public int height = EvidenceCapture.Height;
    }

    [Serializable]
    public sealed class FramesDto
    {
        public string schema_version = "1.0";
        public List<FrameEntryDto> frames = new List<FrameEntryDto>();
    }

    [Serializable]
    public sealed class GateChecksDto
    {
        public bool compile_ok;
        public bool pipe_length_ok;
        public bool robot_reached_goal;
        public bool no_wall_contact;
        public bool penetration_ok;
        public bool clearance_ok;
        public bool telemetry_rows;
        public bool nine_frames;
        public bool no_missing_scripts;
    }

    [Serializable]
    public sealed class GateReportDto
    {
        public bool passed;
        public GateChecksDto checks = new GateChecksDto();
    }

    public static class EvidenceCapture
    {
        public const int Width = 1280;
        public const int Height = 720;
        public static readonly int[] CaptureTimes = { 0, 10, 20 };

        private const byte LabelBackground = 0;
        private const byte LabelPipeOther = 1;
        private const byte LabelPipeMid = 2;
        private const byte LabelPipeOpening = 3;
        private const byte LabelOutdoorGround = 4;
        private const byte LabelRobot = 5;
        private const byte LabelSupportDeck = 6;
        private const byte LabelCount = 6;

        public static bool Run(
            SceneBuildResult scene, string outDir, SceneSpecDto spec, EpisodeInputsDto episode)
        {
            Directory.CreateDirectory(outDir);
            Directory.CreateDirectory(Path.Combine(outDir, "frames"));
            var samples = new Dictionary<int, RobotStep>();
            var sampleSteps = new List<int>();
            foreach (int seconds in CaptureTimes)
            {
                sampleSteps.Add(seconds * 50);
            }
            var telemetry = RobotSimulation.RunWithSamples(scene, sampleSteps, samples);
            if (telemetry.rows.Count != RobotSimulation.ExpectedRows || samples.Count != 3)
            {
                Debug.LogError(
                    $"capture requires {RobotSimulation.ExpectedRows} telemetry rows and three "
                    + $"samples; got {telemetry.rows.Count} and {samples.Count}");
                return false;
            }
            telemetry.WriteCsv(Path.Combine(outDir, "telemetry.csv"));

            var frames = new FramesDto();
            var maskStage = MaskStage.Build(scene);
            try
            {
                foreach (var pair in scene.cameras)
                {
                    foreach (int seconds in CaptureTimes)
                    {
                        var sample = samples[seconds * 50];
                        PlaceRobot(scene, sample);
                        var chase = pair.Value.GetComponent<ChaseCamera>();
                        if (chase != null)
                        {
                            chase.PlaceAtTarget();
                        }
                        frames.frames.Add(
                            CaptureOne(
                                pair.Key,
                                seconds,
                                pair.Value,
                                scene,
                                maskStage,
                                Path.Combine(outDir, "frames"),
                                spec));
                    }
                }
            }
            finally
            {
                maskStage.Dispose();
            }
            File.WriteAllText(
                Path.Combine(outDir, "frames", "frames.json"),
                JsonUtility.ToJson(frames, true),
                new UTF8Encoding(false));

            var checks = BuildGateChecks(scene, telemetry, frames);
            var report = new GateReportDto
            {
                checks = checks,
                passed = checks.compile_ok
                    && checks.pipe_length_ok
                    && checks.robot_reached_goal
                    && checks.no_wall_contact
                    && checks.penetration_ok
                    && checks.clearance_ok
                    && checks.telemetry_rows
                    && checks.nine_frames
                    && checks.no_missing_scripts,
            };
            File.WriteAllText(
                Path.Combine(outDir, "gate_report.json"),
                JsonUtility.ToJson(report, true),
                new UTF8Encoding(false));
            return report.passed;
        }

        private static void PlaceRobot(SceneBuildResult scene, RobotStep sample)
        {
            scene.robot.transform.position = sample.position;
            scene.robot.transform.rotation = Quaternion.Euler(0.0f, sample.yawDeg, 0.0f);
        }

        private static FrameEntryDto CaptureOne(
            string cameraId,
            int seconds,
            Camera view,
            SceneBuildResult scene,
            MaskStage maskStage,
            string framesDir,
            SceneSpecDto spec)
        {
            string stem = $"{cameraId}_t{seconds}";

            maskStage.PlaceRobotProxy(scene.robot.transform);
            WriteMask(view, scene, maskStage, Path.Combine(framesDir, stem + "_mask.png"));

            var rt = new RenderTexture(
                Width, Height, 24, RenderTextureFormat.ARGBFloat, RenderTextureReadWrite.Linear);
            rt.Create();
            var previous = RenderTexture.active;
            try
            {
                view.targetTexture = rt;
                view.Render();
                RenderTexture.active = rt;
                var linear = new Texture2D(Width, Height, TextureFormat.RGBAFloat, false, true);
                linear.ReadPixels(new Rect(0, 0, Width, Height), 0, 0, false);
                // Fixed exposure: the scene-referred radiance is scaled by 2^EV once, here, and
                // both the EXR and the display PNG are derived from the scaled pixels, so the two
                // always agree. EV 0 (the reference) is the identity. No auto exposure, tonemapping
                // or post-processing touches this path.
                var linearPixels = linear.GetPixels();
                float gain = Mathf.Pow(2.0f, spec.lighting.fixed_exposure_ev);
                if (gain != 1.0f)
                {
                    for (int i = 0; i < linearPixels.Length; i++)
                    {
                        linearPixels[i] = new Color(
                            linearPixels[i].r * gain,
                            linearPixels[i].g * gain,
                            linearPixels[i].b * gain,
                            linearPixels[i].a);
                    }
                    linear.SetPixels(linearPixels);
                }
                linear.Apply();
                File.WriteAllBytes(
                    Path.Combine(framesDir, stem + ".exr"),
                    linear.EncodeToEXR(Texture2D.EXRFlags.OutputAsFloat));
                var display = new Texture2D(Width, Height, TextureFormat.RGB24, false, false);
                var displayPixels = new Color[linearPixels.Length];
                for (int i = 0; i < linearPixels.Length; i++)
                {
                    displayPixels[i] = new Color(
                        ToDisplay(linearPixels[i].r),
                        ToDisplay(linearPixels[i].g),
                        ToDisplay(linearPixels[i].b));
                }
                display.SetPixels(displayPixels);
                display.Apply();
                File.WriteAllBytes(Path.Combine(framesDir, stem + ".png"), display.EncodeToPNG());
            }
            finally
            {
                view.targetTexture = null;
                RenderTexture.active = previous;
                rt.Release();
            }

            var cameraPose = PoseDto.From(view.transform);
            var robotPose = PoseDto.From(scene.robot.transform);
            return new FrameEntryDto
            {
                camera_id = cameraId,
                sim_time_s = seconds,
                rgb = stem + ".png",
                linear_hdr = stem + ".exr",
                mask = stem + "_mask.png",
                camera_matrix = Flatten(view.worldToCameraMatrix),
                projection_matrix = Flatten(view.projectionMatrix),
                camera_pose = cameraPose,
                robot_pose = robotPose,
                fixed_exposure_ev = spec.lighting.fixed_exposure_ev,
            };
        }

        private static void WriteMask(
            Camera view, SceneBuildResult scene, MaskStage maskStage, string path)
        {
            var maskGo = new GameObject("MaskCamera");
            var maskCamera = maskGo.AddComponent<Camera>();
            var rt = new RenderTexture(
                Width, Height, 24, RenderTextureFormat.ARGBFloat, RenderTextureReadWrite.Linear);
            rt.Create();
            var previous = RenderTexture.active;
            var renderers = scene.root.GetComponentsInChildren<MeshRenderer>(true);
            var wasEnabled = new bool[renderers.Length];
            try
            {
                maskCamera.CopyFrom(view);
                maskCamera.transform.SetPositionAndRotation(
                    view.transform.position, view.transform.rotation);
                maskCamera.cullingMask = ~0;
                maskCamera.clearFlags = CameraClearFlags.SolidColor;
                maskCamera.backgroundColor = Color.black;
                maskCamera.allowHDR = true;
                maskCamera.allowMSAA = false;
                maskCamera.targetTexture = rt;
                // The mask pass shows only the owned label proxies: disabling every other scene
                // renderer is deterministic and independent of layer/culling behaviour.
                for (int i = 0; i < renderers.Length; i++)
                {
                    wasEnabled[i] = renderers[i].enabled;
                    renderers[i].enabled = maskStage.Owns(renderers[i].transform);
                }
                maskStage.SetActive(true);
                var readback = new Texture2D(Width, Height, TextureFormat.RGBAFloat, false, true);
                var labels = new byte[Width * Height];
                // One binary visibility pass per label: the label's proxies are white and every other
                // proxy is black but still rendered, so a nearer surface of another label occludes it
                // (a label's pixels are exactly where its surface is the first thing the camera
                // sees). A white constant is stable through URP's colour path, and per-label passes
                // avoid any dependency on exact colour values.
                for (byte label = 1; label <= LabelCount; label++)
                {
                    maskStage.SetOnly(label);
                    maskCamera.Render();
                    RenderTexture.active = rt;
                    readback.ReadPixels(new Rect(0, 0, Width, Height), 0, 0, false);
                    var pixels = readback.GetPixels();
                    for (int i = 0; i < labels.Length; i++)
                    {
                        if (pixels[i].r >= 0.5f)
                        {
                            labels[i] = label;
                        }
                    }
                }
                if (!labels.Any(value => value != 0))
                {
                    Debug.LogWarning($"mask render for {view.name} is empty");
                }
                var mask = new Texture2D(Width, Height, TextureFormat.R8, false, true);
                mask.LoadRawTextureData(labels);
                mask.Apply();
                File.WriteAllBytes(path, mask.EncodeToPNG());
            }
            finally
            {
                for (int i = 0; i < renderers.Length; i++)
                {
                    if (renderers[i] != null)
                    {
                        renderers[i].enabled = wasEnabled[i];
                    }
                }
                maskStage.SetActive(false);
                maskCamera.targetTexture = null;
                RenderTexture.active = previous;
                rt.Release();
                UnityEngine.Object.DestroyImmediate(maskGo);
            }
        }

        private static GateChecksDto BuildGateChecks(
            SceneBuildResult scene, TelemetryRecorder telemetry, FramesDto frames)
        {
            float length = 0.0f;
            var centres = scene.pipe.ring_centres;
            for (int i = 1; i < centres.Count; i++)
            {
                length += Vector3.Distance(centres[i - 1], centres[i]);
            }
            var contacts = scene.robot.GetComponent<WallContactRecorder>();
            int missing = 0;
            foreach (var component in scene.root.GetComponentsInChildren<Component>(true))
            {
                if (component == null)
                {
                    missing++;
                }
            }
            return new GateChecksDto
            {
                compile_ok = true,
                pipe_length_ok = Mathf.Abs(length - 20.0f) <= 0.05f,
                robot_reached_goal = telemetry.goalReached,
                no_wall_contact = contacts.wallContactCount == 0,
                penetration_ok = contacts.maxPenetration <= 0.01f,
                clearance_ok = contacts.minClearance >= 0.05f,
                telemetry_rows = telemetry.rows.Count == RobotSimulation.ExpectedRows,
                nine_frames = frames.frames.Count == 9,
                no_missing_scripts = missing == 0,
            };
        }

        private static float ToDisplay(float value)
        {
            return Mathf.Pow(Mathf.Clamp(value, 0.0f, 1.0f), 1.0f / 2.2f);
        }

        private static float[] Flatten(Matrix4x4 matrix)
        {
            return new[]
            {
                matrix.m00, matrix.m01, matrix.m02, matrix.m03,
                matrix.m10, matrix.m11, matrix.m12, matrix.m13,
                matrix.m20, matrix.m21, matrix.m22, matrix.m23,
                matrix.m30, matrix.m31, matrix.m32, matrix.m33,
            };
        }

        private sealed class MaskStage : IDisposable
        {
            private GameObject root;
            private Material white;
            private Material black;
            private readonly List<(byte Label, MeshRenderer Renderer)> proxies =
                new List<(byte, MeshRenderer)>();
            // Robot parts follow the real robot: each proxy copies the transform of the named child.
            private readonly List<(string Source, Transform Proxy)> robotParts =
                new List<(string, Transform)>();

            public static MaskStage Build(SceneBuildResult scene)
            {
                var stage = new MaskStage { root = new GameObject("MaskStage") };
                stage.root.transform.SetParent(scene.root.transform, false);
                stage.root.SetActive(false);
                var centres = scene.pipe.ring_centres;
                for (int i = 0; i < scene.pipeColliderSegments.Length; i++)
                {
                    var mesh = scene.pipeColliderSegments[i].GetComponent<MeshCollider>().sharedMesh;
                    var proxy = new GameObject($"mask_pipe_{i:000}");
                    proxy.transform.SetParent(stage.root.transform, false);
                    proxy.AddComponent<MeshFilter>().sharedMesh = mesh;
                    byte label = LabelForSegment(centres, i);
                    var renderer = proxy.AddComponent<MeshRenderer>();
                    renderer.sharedMaterial = stage.White();
                    stage.proxies.Add((label, renderer));
                }
                stage.AddRobotPart("Body", PrimitiveType.Capsule);
                stage.AddRobotPart("WheelLeft", PrimitiveType.Cylinder);
                stage.AddRobotPart("WheelRight", PrimitiveType.Cylinder);
                stage.AddRobotPart("Beacon", PrimitiveType.Sphere);
                stage.AddRobotPart("TailLampLeft", PrimitiveType.Sphere);
                stage.AddRobotPart("TailLampRight", PrimitiveType.Sphere);
                var deckSource = scene.root.transform.Find("SupportDeck");
                if (deckSource != null)
                {
                    // The deck is a solid object inside the pipe: it occludes the pipe wall behind
                    // it, so it must exist in the mask (SUPPORT_DECK) or those pixels would be
                    // labelled as the wall they hide.
                    var deck = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    deck.name = "mask_deck";
                    UnityEngine.Object.DestroyImmediate(deck.GetComponent<Collider>());
                    deck.transform.SetParent(stage.root.transform, false);
                    deck.transform.SetPositionAndRotation(deckSource.position, deckSource.rotation);
                    deck.transform.localScale = deckSource.lossyScale;
                    var deckRenderer = deck.GetComponent<MeshRenderer>();
                    deckRenderer.sharedMaterial = stage.White();
                    stage.proxies.Add((LabelSupportDeck, deckRenderer));
                }
                var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
                ground.name = "mask_ground";
                UnityEngine.Object.DestroyImmediate(ground.GetComponent<Collider>());
                ground.transform.SetParent(stage.root.transform, false);
                // OUTDOOR_GROUND is the outdoor ground beyond the exit, z 20 to the ground asset's far
                // edge at z 33. Calibration amendment (docs/unity_io_contract.md section 5): the
                // plan's z 20..24 band is about 0.65 degrees tall from the interior camera, so it
                // yields at most a few pixels (8 per frame measured against the 100-pixel minimum).
                ground.transform.position = new Vector3(0.0f, -1.10f, 26.5f);
                ground.transform.localScale = new Vector3(16.0f, 0.10f, 13.0f);
                var groundRenderer = ground.GetComponent<MeshRenderer>();
                groundRenderer.sharedMaterial = stage.White();
                stage.proxies.Add((LabelOutdoorGround, groundRenderer));
                return stage;
            }

            public static byte LabelForSegment(List<Vector3> centres, int index)
            {
                float a = centres[index].z;
                float b = centres[index + 1].z;
                float low = Mathf.Min(a, b);
                float high = Mathf.Max(a, b);
                if (low >= 8.0f && high <= 12.0f)
                {
                    return LabelPipeMid;
                }
                if (low >= 17.0f && high <= 20.0f)
                {
                    return LabelPipeOpening;
                }
                return LabelPipeOther;
            }

            private void AddRobotPart(string sourceName, PrimitiveType shape)
            {
                var part = GameObject.CreatePrimitive(shape);
                part.name = "mask_robot_" + sourceName;
                UnityEngine.Object.DestroyImmediate(part.GetComponent<Collider>());
                part.transform.SetParent(root.transform, false);
                var renderer = part.GetComponent<MeshRenderer>();
                renderer.sharedMaterial = White();
                proxies.Add((LabelRobot, renderer));
                robotParts.Add((sourceName, part.transform));
            }

            public void PlaceRobotProxy(Transform robot)
            {
                foreach (var part in robotParts)
                {
                    // The proxy copies the real part's world transform, so the mask silhouette is
                    // the robot's silhouette at the sampled pose (wheels included).
                    var source = robot.Find(part.Source);
                    if (source != null)
                    {
                        part.Proxy.SetPositionAndRotation(source.position, source.rotation);
                        part.Proxy.localScale = source.lossyScale;
                    }
                    else
                    {
                        part.Proxy.SetPositionAndRotation(robot.position, robot.rotation);
                    }
                }
            }

            public void SetActive(bool active)
            {
                root.SetActive(active);
            }

            public bool Owns(Transform candidate)
            {
                return candidate != null && candidate.IsChildOf(root.transform);
            }

            public void SetOnly(byte label)
            {
                // Every proxy stays rendered so it can occlude: the selected label is white, all
                // others are black. Depth testing then decides which surface owns each pixel.
                foreach (var proxy in proxies)
                {
                    proxy.Renderer.enabled = true;
                    proxy.Renderer.sharedMaterial = proxy.Label == label ? White() : Black();
                }
            }

            private Material White()
            {
                if (white != null)
                {
                    return white;
                }
                white = NewUnlit("mask_white", Color.white);
                return white;
            }

            private Material Black()
            {
                if (black != null)
                {
                    return black;
                }
                black = NewUnlit("mask_black", Color.black);
                return black;
            }

            private static Material NewUnlit(string name, Color color)
            {
                var shader = Shader.Find("Universal Render Pipeline/Unlit");
                var material = new Material(shader) { name = name };
                material.SetColor("_BaseColor", color);
                material.SetFloat("_Cull", 0.0f);
                return material;
            }

            public void Dispose()
            {
                if (root != null)
                {
                    UnityEngine.Object.DestroyImmediate(root);
                }
                if (white != null)
                {
                    UnityEngine.Object.DestroyImmediate(white);
                }
                if (black != null)
                {
                    UnityEngine.Object.DestroyImmediate(black);
                }
            }
        }
    }
}
