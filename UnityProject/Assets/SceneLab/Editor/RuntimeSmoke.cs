// T00 S0 smoke entry point. Batch-mode only; writes observed runtime identity plus a
// scene-referred linear EXR and a display-referred PNG from the same fixed-exposure render.
// The Python supervisor reads these files and never trusts in-editor booleans.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace SceneLab.Editor
{
    public static class RuntimeSmoke
    {
        private const int Width = 1280;
        private const int Height = 720;

        [Serializable]
        private sealed class ProbeInputs
        {
            public string gpu_driver_version;
        }

        [Serializable]
        private sealed class RuntimeCaptureJson
        {
            public string schema_version;
            public string editor_version;
            public string host_os;
            public string gpu_name;
            public string gpu_driver_version;
            public string render_mode;
            public string graphics_device_type;
            public string render_pipeline;
            public bool linear_color_space;
        }

        private static string ArgumentValue(string name)
        {
            var args = Environment.GetCommandLineArgs();
            for (var i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == name)
                {
                    return args[i + 1];
                }
            }
            return null;
        }

        private static string HostOs()
        {
            switch (Application.platform)
            {
                case RuntimePlatform.WindowsEditor:
                case RuntimePlatform.WindowsPlayer:
                    return "Windows";
                case RuntimePlatform.OSXEditor:
                case RuntimePlatform.OSXPlayer:
                    return "Darwin";
                case RuntimePlatform.LinuxEditor:
                case RuntimePlatform.LinuxPlayer:
                    return "Linux";
                default:
                    return Application.platform.ToString();
            }
        }

        private static string ObservedDriverVersion(string outDir)
        {
            // The supervisor observes the driver on the host (nvidia-smi / WMI) and writes this
            // input file; the editor records it as observed data rather than a requested pin.
            var path = Path.Combine(outDir, "probe_inputs.json");
            if (!File.Exists(path))
            {
                return "unknown";
            }
            var parsed = JsonUtility.FromJson<ProbeInputs>(File.ReadAllText(path));
            return parsed != null && !string.IsNullOrEmpty(parsed.gpu_driver_version)
                ? parsed.gpu_driver_version
                : "unknown";
        }

        public static void Capture()
        {
            var outDir = ArgumentValue("-sceneLabOut");
            if (string.IsNullOrEmpty(outDir))
            {
                Debug.LogError("RuntimeSmoke.Capture requires -sceneLabOut <absolute path>");
                EditorApplication.Exit(2);
                return;
            }
            Directory.CreateDirectory(outDir);
            try
            {
                WriteCapture(outDir);
                Debug.Log("RuntimeSmoke.Capture completed");
                EditorApplication.Exit(0);
            }
            catch (Exception exception)
            {
                Debug.LogException(exception);
                File.WriteAllText(
                    Path.Combine(outDir, "capture.error.log"), exception.ToString(), Encoding.UTF8);
                EditorApplication.Exit(1);
            }
        }

        private static void WriteCapture(string outDir)
        {
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            var sun = new GameObject("SmokeSun");
            var sunLight = sun.AddComponent<Light>();
            sunLight.type = LightType.Directional;
            sunLight.intensity = 1.0f;
            sunLight.color = new Color(1.0f, 0.96f, 0.9f);
            sun.transform.rotation = Quaternion.Euler(50.0f, -30.0f, 0.0f);

            var ground = GameObject.CreatePrimitive(PrimitiveType.Plane);
            ground.name = "SmokeGround";
            ground.transform.localScale = new Vector3(4.0f, 1.0f, 4.0f);
            ground.transform.position = new Vector3(0.0f, -0.01f, 5.0f);

            var shader = Shader.Find("Universal Render Pipeline/Lit");
            if (shader == null)
            {
                throw new InvalidOperationException("URP Lit shader is unavailable");
            }

            var cube = GameObject.CreatePrimitive(PrimitiveType.Cube);
            cube.name = "SmokeCube";
            cube.transform.position = new Vector3(0.0f, 0.5f, 5.0f);
            var material = new Material(shader);
            material.SetColor("_BaseColor", new Color(0.85f, 0.35f, 0.1f));
            cube.GetComponent<MeshRenderer>().material = material;

            var cameraObject = new GameObject("SmokeCamera");
            var camera = cameraObject.AddComponent<Camera>();
            cameraObject.transform.position = new Vector3(0.0f, 1.2f, 1.4f);
            cameraObject.transform.LookAt(new Vector3(0.0f, 0.5f, 5.0f));
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color(0.03f, 0.03f, 0.05f);
            camera.allowHDR = true;
            camera.allowMSAA = false;
            camera.fieldOfView = 60.0f;
            camera.nearClipPlane = 0.05f;
            camera.farClipPlane = 100.0f;
            // Ensure the URP per-camera data exists before rendering.
            camera.GetUniversalAdditionalCameraData();

            var renderTexture = new RenderTexture(
                Width, Height, 24, RenderTextureFormat.ARGBFloat, RenderTextureReadWrite.Linear);
            renderTexture.Create();
            var previous = RenderTexture.active;
            camera.targetTexture = renderTexture;
            try
            {
                camera.Render();
                RenderTexture.active = renderTexture;
                var linear = new Texture2D(Width, Height, TextureFormat.RGBAFloat, false, true);
                linear.ReadPixels(new Rect(0, 0, Width, Height), 0, 0, false);
                linear.Apply();
                var linearPixels = linear.GetPixels();
                if (!HasVisibleRadiance(linearPixels))
                {
                    throw new InvalidOperationException("Linear capture is completely black");
                }
                File.WriteAllBytes(
                    Path.Combine(outDir, "linear.exr"),
                    linear.EncodeToEXR(Texture2D.EXRFlags.OutputAsFloat));

                var display = new Texture2D(Width, Height, TextureFormat.RGB24, false, false);
                var displayPixels = new Color[linearPixels.Length];
                for (var i = 0; i < linearPixels.Length; i++)
                {
                    var source = linearPixels[i];
                    displayPixels[i] = new Color(
                        ToDisplayReferred(source.r),
                        ToDisplayReferred(source.g),
                        ToDisplayReferred(source.b),
                        1.0f);
                }
                display.SetPixels(displayPixels);
                display.Apply();
                File.WriteAllBytes(Path.Combine(outDir, "rgb.png"), display.EncodeToPNG());
            }
            finally
            {
                camera.targetTexture = null;
                RenderTexture.active = previous;
                renderTexture.Release();
            }

            var capture = new RuntimeCaptureJson
            {
                schema_version = "1.0",
                editor_version = Application.unityVersion,
                host_os = HostOs(),
                gpu_name = SystemInfo.graphicsDeviceName,
                gpu_driver_version = ObservedDriverVersion(outDir),
                render_mode = "gpu",
                graphics_device_type = SystemInfo.graphicsDeviceType.ToString(),
                render_pipeline = DescribePipeline(),
                linear_color_space = QualitySettings.activeColorSpace == ColorSpace.Linear,
            };
            File.WriteAllText(
                Path.Combine(outDir, "runtime.json"),
                JsonUtility.ToJson(capture, true),
                new UTF8Encoding(false));

            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            _ = scene;
        }

        private static string DescribePipeline()
        {
            var pipeline = GraphicsSettings.currentRenderPipeline;
            if (pipeline is UniversalRenderPipelineAsset)
            {
                return "UniversalRenderPipeline";
            }
            return pipeline == null ? "BuiltInRenderPipeline" : pipeline.GetType().Name;
        }

        private static bool HasVisibleRadiance(IReadOnlyList<Color> pixels)
        {
            for (var i = 0; i < pixels.Count; i++)
            {
                var pixel = pixels[i];
                if (pixel.r > 0.0f || pixel.g > 0.0f || pixel.b > 0.0f)
                {
                    return true;
                }
            }
            return false;
        }

        private static float ToDisplayReferred(float value)
        {
            var clamped = Mathf.Clamp(value, 0.0f, 1.0f);
            return Mathf.Pow(clamped, 1.0f / 2.2f);
        }
    }
}
