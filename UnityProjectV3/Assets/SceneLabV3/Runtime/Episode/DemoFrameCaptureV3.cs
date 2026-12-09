// Demo-only frame capture (DEC-114). Counted runs never create any of this: the job carries `demo_frames` only for a
// demo execution, and without it EpisodeRunnerV3 is handed no request, so no camera, render texture or file exists.
//
// The frames are rendered by a dedicated camera with a manual Camera.Render() into a RenderTexture, after the
// episode's physics frame has been stepped (the runner's own clock: a frame is 20 ms of simulated time), and read
// back with AsyncGPUReadback. Nothing here touches Time.captureFramerate, the physics settings, or any scene object,
// and the camera lives outside the scene root, so the telemetry is the same with or without it.
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using Unity.Collections;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using Object = UnityEngine.Object;

namespace SceneLab.V3.Episode
{
    /// <summary>The job's `demo_frames` key: where and how the demo's frames are written.</summary>
    public sealed class DemoFrameConfigV3
    {
        /// <summary>The episode frame is 20 ms (ManualStepClock.FrameSeconds): a capture rate must divide 50.</summary>
        public const int SimFrameFps = 50;
        public const int MaxSide = 1920;

        public string directory;
        public int fps;
        public int width;
        public int height;
        public int maxFrames;

        public int StrideFrames => SimFrameFps / fps;

        /// <summary>Null when the job asks for no capture (the key is absent).</summary>
        public static DemoFrameConfigV3 FromJob(JsonValue job)
        {
            if (!job.TryGet("demo_frames", out JsonValue block) || block == null || block.Kind == JsonKind.Null)
            {
                return null;
            }
            return Parse(
                block.TryGet("dir", out JsonValue dir) ? dir.AsString : "",
                (int)Integer(block, "fps"),
                (int)Integer(block, "width"),
                (int)Integer(block, "height"),
                block.TryGet("max_frames", out JsonValue max) ? (int)max.AsInteger : 1500);
        }

        public static DemoFrameConfigV3 Parse(string directory, int fps, int width, int height, int maxFrames)
        {
            if (string.IsNullOrEmpty(directory) || !Path.IsPathRooted(directory))
            {
                throw new ArgumentException("demo_frames.dir must be an absolute path: " + directory);
            }
            if (fps <= 0 || SimFrameFps % fps != 0)
            {
                throw new ArgumentException("demo_frames.fps " + fps + " must divide " + SimFrameFps);
            }
            if (width < 16 || height < 16 || width > MaxSide || height > MaxSide || width % 2 != 0 || height % 2 != 0)
            {
                throw new ArgumentException("demo_frames size " + width + "x" + height + " is not allowed");
            }
            if (maxFrames <= 0)
            {
                throw new ArgumentException("demo_frames.max_frames must be positive");
            }
            return new DemoFrameConfigV3
            {
                directory = directory,
                fps = fps,
                width = width,
                height = height,
                maxFrames = maxFrames,
            };
        }

        /// <summary>How many frames an episode of this many simulation frames yields.</summary>
        public int FrameCount(int episodeFrames) => Math.Min(maxFrames, episodeFrames / StrideFrames);

        private static long Integer(JsonValue block, string key)
        {
            JsonValue value = block.TryGet(key, out JsonValue found) ? found : throw new ArgumentException("demo_frames." + key + " is missing");
            return value.Kind == JsonKind.Integer ? value.AsInteger : (long)value.AsDouble;
        }
    }

    /// <summary>What the runner is asked to capture in one episode.</summary>
    public sealed class DemoCaptureRequestV3
    {
        public readonly DemoFrameConfigV3 config;
        public readonly int capability;
        public readonly string episodeName;

        public DemoCaptureRequestV3(DemoFrameConfigV3 config, int capability, string episodeName)
        {
            this.config = config ?? throw new ArgumentNullException(nameof(config));
            this.capability = capability;
            this.episodeName = episodeName;
        }
    }

    /// <summary>
    /// The framing rule, derived from the scene's declared geometry only. Capabilities 2 and 4 (a manipulation from a
    /// fixed stance) get one static camera fitted to everything but the shell; every other capability gets a camera
    /// that follows the first actor or robot at a distance scaled to its size, so the route unfolds in frame. There is
    /// no per-task tuning.
    /// </summary>
    public static class DemoFramingV3
    {
        public const float VerticalFovDeg = 40f;
        private const float Margin = 0.9f;
        private static readonly Vector3 ViewDirection = new Vector3(1.0f, 0.5f, -0.45f).normalized;

        public static bool IsStatic(int capability) => capability == 2 || capability == 4;

        public static Pose Fit(Bounds bounds, float verticalFovDeg, float aspect)
        {
            Quaternion rotation = Quaternion.LookRotation(-ViewDirection, Vector3.up);
            Vector3 right = rotation * Vector3.right;
            Vector3 up = rotation * Vector3.up;
            Vector3 forward = rotation * Vector3.forward;
            float tanV = Mathf.Tan(0.5f * verticalFovDeg * Mathf.Deg2Rad) * Margin;
            float tanH = tanV * aspect;
            float distance = 1.5f;
            for (int corner = 0; corner < 8; corner++)
            {
                Vector3 offset = Vector3.Scale(
                    bounds.extents,
                    new Vector3(
                        (corner & 1) == 0 ? -1f : 1f,
                        (corner & 2) == 0 ? -1f : 1f,
                        (corner & 4) == 0 ? -1f : 1f));
                float across = Mathf.Abs(Vector3.Dot(offset, right));
                float high = Mathf.Abs(Vector3.Dot(offset, up));
                float along = Vector3.Dot(offset, forward);
                distance = Mathf.Max(distance, across / tanH - along, high / tanV - along);
            }
            return new Pose(bounds.center + ViewDirection * distance, rotation);
        }

        public static float FollowDistance(float subjectExtent) => Mathf.Max(6f, 5f * subjectExtent);

        /// <summary>
        /// The following camera for a subject: above, beside and behind it (along -z, the way every route runs),
        /// looking a quarter of the distance ahead of it. Only its horizontal position is followed, so a gait's bob
        /// does not shake the picture; `anchorY` is the subject's height at the start.
        /// </summary>
        public static Pose Follow(Bounds subject, float anchorY)
        {
            float extent = Mathf.Max(subject.size.x, Mathf.Max(subject.size.y, subject.size.z));
            float distance = FollowDistance(extent);
            Vector3 center = subject.center;
            var position = new Vector3(center.x + 0.55f * distance, anchorY + 0.45f * distance, center.z - 0.8f * distance);
            var target = new Vector3(center.x, anchorY, center.z + 0.25f * distance);
            return new Pose(position, Quaternion.LookRotation(target - position, Vector3.up));
        }
    }

    public sealed class DemoFrameCaptureV3 : IDisposable
    {
        public const string CameraName = "DemoCaptureCamera";

        private readonly DemoCaptureRequestV3 _request;
        private readonly string _directory;
        private readonly Camera _camera;
        private readonly RenderTexture _target;
        private readonly Transform _subject;
        private readonly bool _static;
        private readonly float _anchorY;
        private int _taken;
        private int _pending;
        private bool _failed;
        private string _failure;

        private DemoFrameCaptureV3(DemoCaptureRequestV3 request, GameObject root)
        {
            _request = request;
            DemoFrameConfigV3 config = request.config;
            _directory = Path.Combine(config.directory, request.episodeName);
            Directory.CreateDirectory(_directory);
            foreach (string stale in Directory.GetFiles(_directory, "frame_*.png"))
            {
                File.Delete(stale);
            }
            var go = new GameObject(CameraName);
            _camera = go.AddComponent<Camera>();
            _camera.enabled = false;
            _camera.fieldOfView = DemoFramingV3.VerticalFovDeg;
            _camera.nearClipPlane = 0.1f;
            _camera.farClipPlane = 500f;
            _camera.allowHDR = false;
            _camera.allowMSAA = false;
            _camera.clearFlags = CameraClearFlags.SolidColor;
            _camera.backgroundColor = new Color(0.55f, 0.68f, 0.82f);
            UniversalAdditionalCameraData data = _camera.GetUniversalAdditionalCameraData();
            data.renderPostProcessing = false;
            _target = new RenderTexture(config.width, config.height, 24, GraphicsFormat.R8G8B8A8_SRGB)
            {
                name = "DemoCaptureTarget",
                antiAliasing = 1,
            };
            _target.Create();
            _camera.targetTexture = _target;
            float aspect = (float)config.width / config.height;
            _static = DemoFramingV3.IsStatic(request.capability);
            _subject = _static ? null : FindSubject(root);
            Bounds sceneBounds = BoundsOf(root, entity => entity.collection != "shell");
            if (_subject == null)
            {
                _static = true;
            }
            _anchorY = _subject != null ? BoundsOfTransform(_subject).center.y : 0f;
            if (_static)
            {
                Pose fit = DemoFramingV3.Fit(sceneBounds, DemoFramingV3.VerticalFovDeg, aspect);
                _camera.transform.position = fit.position;
                _camera.transform.rotation = fit.rotation;
            }
        }

        /// <summary>Starts a capture for one episode of the scene under `root`, after the seed's jitter was applied.</summary>
        public static DemoFrameCaptureV3 Begin(GameObject root, DemoCaptureRequestV3 request)
        {
            return new DemoFrameCaptureV3(request, root);
        }

        private static Transform FindSubject(GameObject root)
        {
            Transform best = null;
            string bestId = null;
            foreach (SceneEntity entity in root.GetComponentsInChildren<SceneEntity>(true))
            {
                if (entity.collection != "actors" && entity.collection != "robots")
                {
                    continue;
                }
                if (bestId == null || string.CompareOrdinal(entity.entityId, bestId) < 0)
                {
                    best = entity.transform;
                    bestId = entity.entityId;
                }
            }
            return best;
        }

        private static Bounds BoundsOf(GameObject root, Func<SceneEntity, bool> include)
        {
            bool any = false;
            var total = new Bounds(Vector3.zero, Vector3.zero);
            foreach (SceneEntity entity in root.GetComponentsInChildren<SceneEntity>(true))
            {
                if (!include(entity))
                {
                    continue;
                }
                Bounds one = BoundsOfTransform(entity.transform);
                if (!any)
                {
                    total = one;
                    any = true;
                }
                else
                {
                    total.Encapsulate(one);
                }
            }
            if (!any)
            {
                return new Bounds(root.transform.position, Vector3.one * 2f);
            }
            return total;
        }

        private static Bounds BoundsOfTransform(Transform subject)
        {
            bool any = false;
            var total = new Bounds(subject.position, Vector3.zero);
            foreach (Renderer renderer in subject.GetComponentsInChildren<Renderer>(false))
            {
                if (!any) { total = renderer.bounds; any = true; } else { total.Encapsulate(renderer.bounds); }
            }
            if (!any)
            {
                foreach (Collider collider in subject.GetComponentsInChildren<Collider>(false))
                {
                    if (!any) { total = collider.bounds; any = true; } else { total.Encapsulate(collider.bounds); }
                }
            }
            if (total.size.sqrMagnitude < 0.01f)
            {
                total.size = Vector3.one * 0.5f;
            }
            return total;
        }

        /// <summary>
        /// Called after every episode frame (episodeFrame counts from 0 at t = 0). Renders on every stride-th frame, at
        /// simulated time (episodeFrame + 1) * 20 ms.
        /// </summary>
        public void OnFrame(int episodeFrame)
        {
            DemoFrameConfigV3 config = _request.config;
            if ((episodeFrame + 1) % config.StrideFrames != 0 || _taken >= config.maxFrames || _failed)
            {
                return;
            }
            if (!_static)
            {
                Pose follow = DemoFramingV3.Follow(BoundsOfTransform(_subject), _anchorY);
                _camera.transform.position = follow.position;
                _camera.transform.rotation = follow.rotation;
            }
            _camera.Render();
            int index = _taken++;
            _pending++;
            AsyncGPUReadback.Request(_target, 0, TextureFormat.RGBA32, request => Written(request, index));
        }

        private void Written(AsyncGPUReadbackRequest request, int index)
        {
            try
            {
                if (request.hasError)
                {
                    throw new IOException("GPU readback of frame " + index + " failed");
                }
                NativeArray<byte> png = ImageConversion.EncodeNativeArrayToPNG(
                    request.GetData<byte>(),
                    _target.graphicsFormat,
                    (uint)_target.width,
                    (uint)_target.height);
                try
                {
                    File.WriteAllBytes(
                        Path.Combine(_directory, "frame_" + index.ToString("D6") + ".png"), png.ToArray());
                }
                finally
                {
                    png.Dispose();
                }
            }
            catch (Exception exception)
            {
                _failed = true;
                _failure = exception.Message;
            }
            finally
            {
                _pending--;
            }
        }

        /// <summary>Waits for the readbacks, writes frames.json and releases the camera and the target.</summary>
        public IEnumerator Finish()
        {
            for (int wait = 0; _pending > 0 && wait < 600; wait++)
            {
                yield return null;
            }
            Dispose();
            if (_pending > 0 || _failed)
            {
                throw new IOException("demo frame capture failed: " + (_failure ?? (_pending + " readbacks outstanding")));
            }
            DemoFrameConfigV3 config = _request.config;
            JsonValue manifest = JsonValue.NewObject()
                .Set("schema_version", "stage31-demo-frames/v1")
                .Set("episode", _request.episodeName)
                .Set("capability", (long)_request.capability)
                .Set("fps", (long)config.fps)
                .Set("count", (long)_taken)
                .Set("width", (long)config.width)
                .Set("height", (long)config.height)
                .Set("stride_frames", (long)config.StrideFrames)
                .Set("first_frame_t_s", config.StrideFrames * (double)SceneLab.V3.Step.ManualStepClock.FrameSeconds)
                .Set("framing", _static ? "static_fit" : "follow");
            File.WriteAllText(Path.Combine(_directory, "frames.json"), manifest.ToCanonicalString());
        }

        public void Dispose()
        {
            if (_camera != null)
            {
                _camera.targetTexture = null;
                Object.DestroyImmediate(_camera.gameObject);
            }
            if (_target != null)
            {
                _target.Release();
                Object.DestroyImmediate(_target);
            }
        }
    }
}
