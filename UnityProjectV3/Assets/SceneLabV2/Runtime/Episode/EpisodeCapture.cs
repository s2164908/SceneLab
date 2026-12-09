// The episode's camera capture (S3-B30; 05 §11.1 and §12.1): the template's measurement cameras placed from the
// task's capture profile, the canonical frame triplets and the shadow-probe streams A and B.
//
// The job stages in/capture_profile.json (scenelab.contracts.v2.capture: the cameras are a function of the frozen
// GoalSpec, never of a candidate). The runner calls Sample after every episode row; on the profile's steps it renders
//   canonical   every family camera at t = 0, 10 and 20 s, a triplet (05 §12.1): canonical/<camera>_t<tt>.exr, the
//               linear radiance (beauty renderer, HDR, the scene's fixed exposure 2^EV applied; half float, ZIP
//               compression), canonical/<camera>_t<tt>.png, the same pixels clamped and sRGB-encoded, and
//               canonical/<camera>_t<tt>_mask.png, an 8-bit label mask (the profile's mask_labels); plus the same
//               view through the probe renderer, canonical/<camera>_t<tt>_probe.png
//   stream A    the chase rig every 0.5 s through the probe renderer: probe_a/<step>.png (61 samples, 640 x 360)
//   stream B    the family's shadow-reference camera every 1.0 s: probe_b/<step>.png (31 samples, 1280 x 720)
//   beauty A    for a stream whose profile entry says beauty (stream A): the same view through the beauty renderer on the
//               same steps, beauty_a/<step>.png (61 samples, 640 x 360), an sRGB PNG with the scene's fixed exposure 2^EV
//               as the canonical PNGs: the frames the roles are shown between the canonical times (violation-time frames,
//               03 §6.2); a probe image is never shown to a model
//   held-out    only when the episode's inputs ask for it (a DVC-heldout replay with DM1a promoted, S3-B35): the profile's
//               heldout_camera, stream B's camera mirrored about the start-goal axis, on stream B's schedule:
//               probe_heldout/<step>.png, camera "heldout" (05 §12.1); it is never a canonical frame
// A probe pixel is R = the main light's realtime shadow (0 shadowed, 1 lit), G = the shadow-distance fade (0 none, 1
// fully faded), B = the cascade index / 4, A = 1 on the Support layer and 0 elsewhere (ShadowProbe.shader); the
// verifier reads R' = lerp(R, 1, G) < 0.5 as shadowed. frames.json holds, per sample, the camera's position, its
// world-to-camera and projection matrices (row-major; OpenGL clip space, so pixel u = (x/w + 1) / 2 * width and
// v = (1 - (y/w + 1) / 2) * height from the PNG's top-left corner), the sun's forward vector and each robot's shadow
// proxy (DM1a's caster boxes, below); walls are listed once (the DM1b footprint set's shell part). Rendering by
// request does not advance a frame or a physics step, so the capture leaves telemetry untouched.
//
// The label mask: every renderer of the scene gets one class (LabelClass: robot, floor, wall, feature, mover, prop,
// object, other; none where nothing is drawn), and two unlit passes draw each class's value in bits (three per pass,
// one bit per colour channel, so only exact 0 and 1 cross the colour path); the depth test leaves each pixel to the
// first surface the camera sees. Alpha-clipped surfaces (foliage) are drawn whole, without their clip.
//
// The shadow proxy (05 §11.1's caster boxes for a robot): the box of every mesh a robot renders (its mesh bounds through
// the renderer's transform), whatever its shadow mode (a shadow switched off, D1, must still have a footprint), so the
// footprints follow what the robot draws rather than its catalogue box; for a Mecanim avatar, whose one skinned mesh
// has no parts, its limb capsules plus a torso capsule from the hips bone to the neck bone and a head sphere (the
// profile's shadow_proxy constants). Each part is a centre and three half-axis vectors in the world.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using Object = UnityEngine.Object;

namespace SceneLab.V2.Episode
{
    public sealed class CaptureCameraSpec
    {
        public string Name;
        public string Kind; // "fixed" or "chase"
        public Vector3 Position;
        public Vector3 LookAt;
        public float VfovDeg;
        public string RobotId;
        public float BackM;
        public float UpM;
        public float AheadM;
    }

    public sealed class CaptureStreamSpec
    {
        public string Name;
        public string Camera;
        public double PeriodS;
        public int Samples;
        public int Width;
        public int Height;
        /// <summary>Also a beauty render on every sample (kind beauty_&lt;name&gt;): the stream's viewable frames.</summary>
        public bool Beauty;
    }

    /// <summary>in/capture_profile.json, as the episode needs it (scenelab.contracts.v2.capture.CaptureProfile).</summary>
    public sealed class CaptureProfile
    {
        public string Profile;
        public string Sha256;
        public readonly SortedDictionary<string, CaptureCameraSpec> Cameras = new SortedDictionary<string, CaptureCameraSpec>(CodePointComparer.Instance);
        public readonly List<double> CanonicalTimesS = new List<double>();
        public readonly List<string> CanonicalCameras = new List<string>();
        public int CanonicalWidth;
        public int CanonicalHeight;
        public readonly List<CaptureStreamSpec> Streams = new List<CaptureStreamSpec>();
        /// <summary>The label mask's classes and their values (/canonical/mask_labels).</summary>
        public readonly SortedDictionary<string, int> MaskLabels = new SortedDictionary<string, int>(CodePointComparer.Instance);
        public float TorsoRadiusM;
        public float HeadRadiusM;
        public float HeadLiftM;
        public float NearClipM;
        public float FarClipM;

        /// <summary>The held-out camera (heldout_camera, S3-B35), placed only in an episode whose inputs ask for it; null if the profile has none.</summary>
        public CaptureCameraSpec HeldOut;

        /// <summary>Reads the profile; null when the job staged none (no GoalSpec, so no measurement cameras).</summary>
        public static CaptureProfile Read(string path)
        {
            if (string.IsNullOrEmpty(path) || !File.Exists(path))
            {
                return null;
            }
            byte[] bytes = File.ReadAllBytes(path);
            var tree = JsonValue.ParseUtf8(bytes);
            var profile = new CaptureProfile
            {
                Profile = Get(tree, "profile").AsString,
                Sha256 = Hex(bytes),
                NearClipM = (float)Get(tree, "near_clip_m").AsDouble,
                FarClipM = (float)Get(tree, "far_clip_m").AsDouble,
            };
            foreach (var entry in Get(tree, "cameras").Members)
            {
                var c = entry.Value;
                var spec = new CaptureCameraSpec { Name = entry.Key, Kind = Get(c, "kind").AsString, VfovDeg = (float)Get(c, "vfov_deg").AsDouble };
                if (spec.Kind == "fixed")
                {
                    spec.Position = Vec(Get(c, "position"));
                    spec.LookAt = Vec(Get(c, "look_at"));
                }
                else if (spec.Kind == "chase")
                {
                    spec.RobotId = Get(c, "robot_id").AsString;
                    spec.BackM = (float)Get(c, "back_m").AsDouble;
                    spec.UpM = (float)Get(c, "up_m").AsDouble;
                    spec.AheadM = (float)Get(c, "ahead_m").AsDouble;
                }
                else
                {
                    throw new JsonFormatException($"/cameras/{entry.Key}/kind: unknown camera kind {spec.Kind}");
                }
                profile.Cameras[entry.Key] = spec;
            }
            var canonical = Get(tree, "canonical");
            foreach (var t in Get(canonical, "times_s").Items)
            {
                profile.CanonicalTimesS.Add(t.AsDouble);
            }
            foreach (var name in Get(canonical, "cameras").Items)
            {
                profile.CanonicalCameras.Add(name.AsString);
            }
            profile.CanonicalWidth = (int)Get(canonical, "width").AsInteger;
            profile.CanonicalHeight = (int)Get(canonical, "height").AsInteger;
            foreach (var label in Get(canonical, "mask_labels").Members)
            {
                profile.MaskLabels[label.Key] = (int)label.Value.AsInteger;
            }
            var proxy = Get(tree, "shadow_proxy");
            profile.TorsoRadiusM = (float)Get(proxy, "torso_radius_m").AsDouble;
            profile.HeadRadiusM = (float)Get(proxy, "head_radius_m").AsDouble;
            profile.HeadLiftM = (float)Get(proxy, "head_lift_m").AsDouble;
            foreach (var s in Get(tree, "streams").Items)
            {
                profile.Streams.Add(new CaptureStreamSpec
                {
                    Name = Get(s, "name").AsString,
                    Camera = Get(s, "camera").AsString,
                    PeriodS = Get(s, "period_s").AsDouble,
                    Samples = (int)Get(s, "samples").AsInteger,
                    Width = (int)Get(s, "width").AsInteger,
                    Height = (int)Get(s, "height").AsInteger,
                    Beauty = s.TryGet("beauty", out var beauty) && beauty.AsBool,
                });
            }
            if (tree.TryGet("heldout_camera", out var heldOut))
            {
                profile.HeldOut = new CaptureCameraSpec
                {
                    Name = EpisodeCapture.HeldOutCamera,
                    Kind = Get(heldOut, "kind").AsString,
                    Position = Vec(Get(heldOut, "position")),
                    LookAt = Vec(Get(heldOut, "look_at")),
                    VfovDeg = (float)Get(heldOut, "vfov_deg").AsDouble,
                };
                if (profile.HeldOut.Kind != "fixed")
                {
                    throw new JsonFormatException($"/heldout_camera/kind: the held-out camera is fixed, not {profile.HeldOut.Kind}");
                }
            }
            return profile;
        }

        private static JsonValue Get(JsonValue tree, string key)
        {
            if (!tree.TryGet(key, out var value))
            {
                throw new JsonFormatException($"capture profile: missing key {key}");
            }
            return value;
        }

        private static Vector3 Vec(JsonValue v) => new Vector3((float)Get(v, "x").AsDouble, (float)Get(v, "y").AsDouble, (float)Get(v, "z").AsDouble);

        private static string Hex(byte[] bytes)
        {
            using (var sha = SHA256.Create())
            {
                var builder = new StringBuilder(64);
                foreach (byte b in sha.ComputeHash(bytes))
                {
                    builder.Append(b.ToString("x2"));
                }
                return builder.ToString();
            }
        }
    }

    public sealed class EpisodeCapture
    {
        public const int BeautyRendererIndex = 0;
        /// <summary>The probe renderer's index in the template's pipeline asset (ProbeRendererSetup registers it after the beauty renderer).</summary>
        public const int ProbeRendererIndex = 1;

        /// <summary>The label classes LabelClass assigns; the profile's mask_labels gives each its value.</summary>
        public static readonly string[] LabelClasses = { "none", "robot", "floor", "wall", "feature", "mover", "prop", "object", "other" };

        private const int BitsPerPass = 3;
        private const int MaskPasses = 2;

        /// <summary>The held-out camera's name in frames.json, and its stream's (probe_heldout/).</summary>
        public const string HeldOutCamera = "heldout";

        /// <summary>The family's shadow-reference stream, whose schedule the held-out camera keeps.</summary>
        public const string ShadowStream = "B";

        private sealed class Shot
        {
            public string Kind;
            public string Camera;
            public int Width;
            public int Height;
            public bool Probe;
            /// <summary>A beauty PNG alone (a stream's viewable frame): no EXR, no label mask.</summary>
            public bool BeautyOnly;
            public string File;
            public string Stem;
        }

        /// <summary>A box of a robot's shadow proxy: a mesh's bounds through its renderer, an avatar's capsule, or the torso and head the profile defines.</summary>
        private sealed class ProxyPart
        {
            public string Name;
            public Renderer Mesh;
            public CapsuleCollider Capsule;
            public Transform From;
            public Transform To;
            public float Radius;
            public float Lift;
        }

        private sealed class RobotProxy
        {
            public string RobotId;
            public IRobotTelemetry Source;
            public readonly List<ProxyPart> Parts = new List<ProxyPart>();
        }

        private struct Labelled
        {
            public Renderer Renderer;
            public int Value;
        }

        private readonly CaptureProfile _profile;
        private readonly IReadOnlyDictionary<string, IRobotTelemetry> _robots;
        private readonly SortedDictionary<string, Camera> _cameras = new SortedDictionary<string, Camera>(CodePointComparer.Instance);
        private readonly SortedDictionary<string, CaptureCameraSpec> _specs;
        private readonly Dictionary<int, List<Shot>> _schedule = new Dictionary<int, List<Shot>>();
        private readonly SortedDictionary<string, byte[]> _files = new SortedDictionary<string, byte[]>(CodePointComparer.Instance);
        private readonly JsonValue _samples = JsonValue.NewArray();
        private readonly JsonValue _walls = JsonValue.NewArray();
        private readonly List<RobotProxy> _proxies = new List<RobotProxy>();
        private readonly List<Labelled> _labelled = new List<Labelled>();
        private readonly Material[][] _labelMaterials = new Material[MaskPasses][];
        private readonly Transform _sun;
        private readonly GameObject _group;
        private readonly int _supportMask;
        private readonly double _exposureEv;
        private bool _warmed;
        private readonly Stopwatch _wall = new Stopwatch();
        // Where the capture's wall goes (frames.json wall_seconds_by_part, first_seconds_by_part): per sample kind, the warm-up, the casters,
        // and inside a canonical triplet its EXR encode and label mask. A diagnosis of the cost, never read by a gate.
        private readonly SortedDictionary<string, double> _secondsByPart = new SortedDictionary<string, double>(CodePointComparer.Instance);
        private readonly SortedDictionary<string, double> _firstByPart = new SortedDictionary<string, double>(CodePointComparer.Instance);

        private void Charge(string part, Stopwatch watch)
        {
            double seconds = watch.Elapsed.TotalSeconds;
            _secondsByPart[part] = (_secondsByPart.TryGetValue(part, out double sum) ? sum : 0.0) + seconds;
            if (!_firstByPart.ContainsKey(part))
            {
                _firstByPart[part] = seconds;
            }
        }

        public readonly List<string> Problems = new List<string>();

        public EpisodeCapture(CaptureProfile profile, Transform sceneRoot, IReadOnlyDictionary<string, IRobotTelemetry> robots, double exposureEv = 0.0,
            bool heldOutCamera = false)
        {
            _profile = profile;
            _robots = robots;
            _exposureEv = exposureEv;
            _supportMask = ContactProbe.Mask(SceneLayers.Support);
            var sun = sceneRoot.GetComponentsInChildren<Light>(true);
            foreach (var light in sun)
            {
                if (light.type == LightType.Directional && light.gameObject.name == SceneNames.Sun)
                {
                    _sun = light.transform;
                }
            }
            Transform cameras = sceneRoot.Find(SceneNames.CamerasGroup);
            _group = new GameObject("measurement-cameras");
            _group.transform.SetParent(cameras != null ? cameras : sceneRoot, false);
            _specs = CamerasOf(profile, heldOutCamera, Problems);
            foreach (var entry in _specs)
            {
                var go = new GameObject(SceneNames.Camera(entry.Key));
                go.transform.SetParent(_group.transform, false);
                var camera = go.AddComponent<Camera>();
                camera.enabled = false;
                camera.nearClipPlane = profile.NearClipM;
                camera.farClipPlane = profile.FarClipM;
                camera.fieldOfView = entry.Value.VfovDeg;
                camera.allowMSAA = false;
                camera.allowHDR = false;
                var data = camera.GetUniversalAdditionalCameraData();
                data.renderPostProcessing = false;
                data.antialiasing = AntialiasingMode.None;
                data.renderShadows = true;
                if (entry.Value.Kind == "chase" && !robots.ContainsKey(entry.Value.RobotId))
                {
                    Problems.Add($"capture: the chase camera follows {entry.Value.RobotId}, which the scene does not have");
                }
                _cameras[entry.Key] = camera;
            }
            foreach (double t in profile.CanonicalTimesS)
            {
                int step = StepOf(t);
                foreach (string name in profile.CanonicalCameras)
                {
                    string stem = $"canonical/{name}_t{(int)Math.Round(t):00}";
                    Add(step, new Shot { Kind = "canonical", Camera = name, Width = profile.CanonicalWidth, Height = profile.CanonicalHeight, Probe = false, File = stem + ".png", Stem = stem });
                    Add(step, new Shot { Kind = "canonical_probe", Camera = name, Width = profile.CanonicalWidth, Height = profile.CanonicalHeight, Probe = true, File = stem + "_probe.png", Stem = stem });
                }
            }
            foreach (var stream in StreamsOf(profile, heldOutCamera && _specs.ContainsKey(HeldOutCamera)))
            {
                for (int k = 0; k < stream.Samples; k++)
                {
                    int step = StepOf(k * stream.PeriodS);
                    string dir = "probe_" + stream.Name.ToLowerInvariant();
                    Add(step, new Shot { Kind = dir, Camera = stream.Camera, Width = stream.Width, Height = stream.Height, Probe = true, File = $"{dir}/{step:0000}.png" });
                    if (stream.Beauty)
                    {
                        string beauty = "beauty_" + stream.Name.ToLowerInvariant();
                        Add(step, new Shot { Kind = beauty, Camera = stream.Camera, Width = stream.Width, Height = stream.Height, BeautyOnly = true, File = $"{beauty}/{step:0000}.png" });
                    }
                }
            }
            LogWalls(sceneRoot);
            CollectProxies(sceneRoot);
            CollectLabels(sceneRoot);
        }

        public int Shots => _samples.Count;

        /// <summary>The number of samples of one kind recorded so far (canonical, canonical_probe, probe_a, beauty_a, probe_b, probe_heldout).</summary>
        public int SamplesOfKind(string kind)
        {
            int count = 0;
            foreach (var sample in _samples.Items)
            {
                if (sample.TryGet("kind", out var value) && value.AsString == kind)
                {
                    count++;
                }
            }
            return count;
        }

        /// <summary>The profile's cameras, plus the held-out camera when the episode asks for it (S3-B35).</summary>
        private static SortedDictionary<string, CaptureCameraSpec> CamerasOf(CaptureProfile profile, bool heldOut, List<string> problems)
        {
            var cameras = new SortedDictionary<string, CaptureCameraSpec>(profile.Cameras, CodePointComparer.Instance);
            if (heldOut)
            {
                if (profile.HeldOut == null)
                {
                    problems.Add("capture: the episode asks for the held-out camera, but the profile has no heldout_camera");
                }
                else
                {
                    cameras[HeldOutCamera] = profile.HeldOut;
                }
            }
            return cameras;
        }

        /// <summary>The profile's streams, plus the held-out camera's on stream B's schedule when it is placed (S3-B35).</summary>
        private static List<CaptureStreamSpec> StreamsOf(CaptureProfile profile, bool heldOut)
        {
            var streams = new List<CaptureStreamSpec>(profile.Streams);
            var shadow = profile.Streams.Find(s => s.Name == ShadowStream);
            if (heldOut && shadow != null)
            {
                streams.Add(new CaptureStreamSpec
                {
                    Name = HeldOutCamera,
                    Camera = HeldOutCamera,
                    PeriodS = shadow.PeriodS,
                    Samples = shadow.Samples,
                    Width = shadow.Width,
                    Height = shadow.Height,
                });
            }
            return streams;
        }

        public double WallSeconds => _wall.Elapsed.TotalSeconds;

        private static int StepOf(double t) => (int)Math.Round(t / TelemetryColumns.StepS);

        private void Add(int step, Shot shot)
        {
            if (!_schedule.TryGetValue(step, out var list))
            {
                list = new List<Shot>();
                _schedule[step] = list;
            }
            list.Add(shot);
        }

        /// <summary>Renders what the profile asks for at this step (called after the step's telemetry row).</summary>
        public void Sample(int step, double t)
        {
            if (!_schedule.TryGetValue(step, out var shots))
            {
                return;
            }
            _wall.Start();
            try
            {
                WarmUp();
                var castersWatch = Stopwatch.StartNew();
                JsonValue casters = Casters();
                Charge("casters", castersWatch);
                foreach (var shot in shots)
                {
                    var shotWatch = Stopwatch.StartNew();
                    if (!_cameras.TryGetValue(shot.Camera, out var camera))
                    {
                        Problems.Add($"capture: {shot.File} names camera {shot.Camera}, which the profile does not place");
                        continue;
                    }
                    if (!Place(camera, _specs[shot.Camera]))
                    {
                        Problems.Add($"capture: {shot.File}: the chase camera's robot is missing");
                        continue;
                    }
                    camera.aspect = (float)shot.Width / shot.Height;
                    var sample = JsonValue.NewObject()
                        .Set("kind", shot.Kind)
                        .Set("camera", shot.Camera)
                        .Set("step", (long)step)
                        .Set("t", t)
                        .Set("file", shot.File);
                    if (shot.Probe)
                    {
                        byte[] png = RenderProbe(camera, shot);
                        if (png == null)
                        {
                            continue;
                        }
                        _files[shot.File] = png;
                    }
                    else if (shot.BeautyOnly)
                    {
                        if (!RenderBeauty(camera, shot, false, out _, out byte[] png))
                        {
                            continue;
                        }
                        _files[shot.File] = png;
                        sample.Set("exposure_ev", _exposureEv);
                    }
                    else
                    {
                        if (!RenderTriplet(camera, shot, out byte[] png, out byte[] exr, out byte[] mask))
                        {
                            continue;
                        }
                        _files[shot.File] = png;
                        _files[shot.Stem + ".exr"] = exr;
                        _files[shot.Stem + "_mask.png"] = mask;
                        sample.Set("exr", shot.Stem + ".exr").Set("mask", shot.Stem + "_mask.png").Set("exposure_ev", _exposureEv);
                    }
                    _samples.Add(sample
                        .Set("width", (long)shot.Width)
                        .Set("height", (long)shot.Height)
                        .Set("position", Vec(camera.transform.position))
                        .Set("world_to_camera", Matrix(camera.worldToCameraMatrix))
                        .Set("projection", Matrix(camera.projectionMatrix))
                        .Set("sun_forward", _sun != null ? Vec(_sun.forward) : JsonValue.Null)
                        .Set("casters", casters));
                    Charge(shot.Kind, shotWatch);
                }
            }
            finally
            {
                _wall.Stop();
            }
        }

        /// <summary>
        /// One discarded beauty and probe render per camera before the first kept shot: the session's first render by request came out untextured and dark
        /// (capture r1, 22 Oct: yard_fixed_t00 in the yard, room_fixed_t00 in the apartment, and the same in every capture before), the second one never did.
        /// Rendering by request advances no frame and no physics step, so the warm-up changes nothing else.
        /// </summary>
        private void WarmUp()
        {
            if (_warmed)
            {
                return;
            }
            _warmed = true;
            var warmWatch = Stopwatch.StartNew();
            foreach (var entry in _cameras)
            {
                if (!Place(entry.Value, _specs[entry.Key])) // the held-out camera, when placed, is not in the profile's cameras
                {
                    continue;
                }
                entry.Value.aspect = (float)_profile.CanonicalWidth / _profile.CanonicalHeight;
                var data = entry.Value.GetUniversalAdditionalCameraData();
                foreach (bool probe in new[] { false, true })
                {
                    data.SetRenderer(probe ? ProbeRendererIndex : BeautyRendererIndex);
                    entry.Value.allowHDR = !probe;
                    entry.Value.clearFlags = probe ? CameraClearFlags.SolidColor : CameraClearFlags.Skybox;
                    var target = RenderTexture.GetTemporary(_profile.CanonicalWidth, _profile.CanonicalHeight, 24,
                        probe ? RenderTextureFormat.ARGBFloat : RenderTextureFormat.ARGBHalf, RenderTextureReadWrite.Linear);
                    try
                    {
                        Submit(entry.Value, target);
                        Object.Destroy(Read(target, probe ? TextureFormat.RGBA32 : TextureFormat.RGBAHalf, true));
                    }
                    finally
                    {
                        RenderTexture.ReleaseTemporary(target);
                    }
                }
                entry.Value.allowHDR = false;
            }
            Charge("warm_up", warmWatch);
        }

        private bool Place(Camera camera, CaptureCameraSpec spec)
        {
            if (spec.Kind == "fixed")
            {
                camera.transform.position = spec.Position;
                camera.transform.LookAt(spec.LookAt, Vector3.up);
                return true;
            }
            if (!_robots.TryGetValue(spec.RobotId, out var robot))
            {
                return false;
            }
            Vector3 p = robot.Root.position;
            Vector3 forward = robot.PlanarForward;
            Vector3 aim = p + forward * spec.AheadM;
            // the floor point ahead: the support under it, else the root's own height
            aim.y = Physics.Raycast(aim + Vector3.up * 1.0f, Vector3.down, out RaycastHit hit, 3.0f, _supportMask, QueryTriggerInteraction.Ignore) ? hit.point.y : p.y;
            camera.transform.position = p - forward * spec.BackM + Vector3.up * spec.UpM;
            camera.transform.LookAt(aim, Vector3.up);
            return true;
        }

        /// <summary>Renders <paramref name="camera"/> into <paramref name="target"/> by request; false (with a problem) when the pipeline cannot.</summary>
        private bool Submit(Camera camera, RenderTexture target)
        {
            var request = new UniversalRenderPipeline.SingleCameraRequest { destination = target };
            try
            {
                camera.enabled = true;
                if (!RenderPipeline.SupportsRenderRequest(camera, request))
                {
                    Problems.Add("capture: the pipeline does not support a SingleCameraRequest");
                    return false;
                }
                RenderPipeline.SubmitRenderRequest(camera, request);
                return true;
            }
            finally
            {
                camera.enabled = false;
            }
        }

        private static Texture2D Read(RenderTexture target, TextureFormat format, bool linear)
        {
            var previous = RenderTexture.active;
            try
            {
                var readback = new Texture2D(target.width, target.height, format, false, linear);
                RenderTexture.active = target;
                readback.ReadPixels(new Rect(0, 0, target.width, target.height), 0, 0);
                readback.Apply();
                return readback;
            }
            finally
            {
                RenderTexture.active = previous;
            }
        }

        private byte[] RenderProbe(Camera camera, Shot shot)
        {
            var data = camera.GetUniversalAdditionalCameraData();
            data.SetRenderer(ProbeRendererIndex);
            data.renderShadows = true;
            camera.allowHDR = false;
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color(0f, 0f, 0f, 0f);
            var target = RenderTexture.GetTemporary(shot.Width, shot.Height, 24, RenderTextureFormat.ARGBFloat, RenderTextureReadWrite.Linear);
            try
            {
                if (!Submit(camera, target))
                {
                    return null;
                }
                var readback = Read(target, TextureFormat.RGBA32, true);
                byte[] png = readback.EncodeToPNG();
                Object.Destroy(readback);
                return png;
            }
            finally
            {
                RenderTexture.ReleaseTemporary(target);
            }
        }

        /// <summary>
        /// The canonical triplet: one HDR beauty render gives the EXR (linear radiance times 2^EV, half float, ZIP) and the PNG (the same pixels clamped to [0, 1]
        /// and sRGB-encoded); the label mask comes from two unlit passes of the same view.
        /// </summary>
        private bool RenderTriplet(Camera camera, Shot shot, out byte[] png, out byte[] exr, out byte[] mask)
        {
            exr = mask = null;
            if (!RenderBeauty(camera, shot, true, out Texture2D linear, out png))
            {
                return false;
            }
            var exrWatch = Stopwatch.StartNew();
            exr = linear.EncodeToEXR(Texture2D.EXRFlags.CompressZIP);
            Object.Destroy(linear);
            Charge("canonical_exr", exrWatch);
            var maskWatch = Stopwatch.StartNew();
            mask = RenderMask(camera, shot);
            Charge("canonical_mask", maskWatch);
            return mask != null;
        }

        /// <summary>
        /// One HDR beauty render of the view: <paramref name="png"/> holds the linear radiance times 2^EV clamped to [0, 1] and sRGB-encoded. The canonical
        /// triplet's PNG and a stream's beauty frame (beauty_a) come from here. With <paramref name="keepLinear"/> (the canonical triplet, whose EXR needs it)
        /// <paramref name="linear"/> holds the linear radiance times 2^EV and the caller destroys it; without it (a beauty frame) the readback is destroyed here
        /// and never re-uploaded: SetPixels and Apply cost a stream frame time and change nothing in its PNG, which is encoded from the same pixels either way.
        /// </summary>
        private bool RenderBeauty(Camera camera, Shot shot, bool keepLinear, out Texture2D linear, out byte[] png)
        {
            linear = null;
            png = null;
            var data = camera.GetUniversalAdditionalCameraData();
            data.SetRenderer(BeautyRendererIndex);
            data.renderShadows = true;
            camera.allowHDR = true;
            camera.clearFlags = CameraClearFlags.Skybox;
            var target = RenderTexture.GetTemporary(shot.Width, shot.Height, 24, RenderTextureFormat.ARGBHalf, RenderTextureReadWrite.Linear);
            try
            {
                if (!Submit(camera, target))
                {
                    return false;
                }
                linear = Read(target, TextureFormat.RGBAHalf, true);
                Color[] pixels = linear.GetPixels();
                var display = new Color32[pixels.Length];
                float gain = (float)Math.Pow(2.0, _exposureEv);
                for (int i = 0; i < pixels.Length; i++)
                {
                    var c = new Color(pixels[i].r * gain, pixels[i].g * gain, pixels[i].b * gain, 1f);
                    pixels[i] = c;
                    display[i] = new Color32(Srgb8(c.r), Srgb8(c.g), Srgb8(c.b), 255);
                }
                if (keepLinear)
                {
                    linear.SetPixels(pixels);
                    linear.Apply();
                }
                else
                {
                    Object.Destroy(linear);
                    linear = null;
                }
                var encoded = new Texture2D(shot.Width, shot.Height, TextureFormat.RGBA32, false, false);
                encoded.SetPixels32(display);
                encoded.Apply();
                png = encoded.EncodeToPNG();
                Object.Destroy(encoded);
            }
            finally
            {
                camera.allowHDR = false;
                RenderTexture.ReleaseTemporary(target);
            }
            return true;
        }

        private static byte Srgb8(float linear)
        {
            float v = Mathf.LinearToGammaSpace(Mathf.Clamp01(linear));
            return (byte)Mathf.Clamp(Mathf.RoundToInt(v * 255f), 0, 255);
        }

        private byte[] RenderMask(Camera camera, Shot shot)
        {
            if (_labelMaterials[0] == null)
            {
                return null;
            }
            var data = camera.GetUniversalAdditionalCameraData();
            data.SetRenderer(BeautyRendererIndex);
            data.renderShadows = false;
            camera.allowHDR = false;
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color(0f, 0f, 0f, 0f);
            bool fog = RenderSettings.fog;
            var saved = new Material[_labelled.Count][];
            var labels = new byte[shot.Width * shot.Height];
            var target = RenderTexture.GetTemporary(shot.Width, shot.Height, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
            try
            {
                RenderSettings.fog = false;
                for (int pass = 0; pass < MaskPasses; pass++)
                {
                    for (int i = 0; i < _labelled.Count; i++)
                    {
                        var renderer = _labelled[i].Renderer;
                        if (renderer == null)
                        {
                            continue;
                        }
                        if (pass == 0)
                        {
                            saved[i] = renderer.sharedMaterials;
                        }
                        var materials = new Material[Math.Max(1, saved[i].Length)];
                        for (int m = 0; m < materials.Length; m++)
                        {
                            materials[m] = _labelMaterials[pass][_labelled[i].Value];
                        }
                        renderer.sharedMaterials = materials;
                    }
                    if (!Submit(camera, target))
                    {
                        return null;
                    }
                    var readback = Read(target, TextureFormat.RGBA32, true);
                    Color32[] pixels = readback.GetPixels32();
                    Object.Destroy(readback);
                    int shift = pass * BitsPerPass;
                    for (int i = 0; i < pixels.Length; i++)
                    {
                        int bits = (pixels[i].r >= 128 ? 1 : 0) | (pixels[i].g >= 128 ? 2 : 0) | (pixels[i].b >= 128 ? 4 : 0);
                        labels[i] |= (byte)(bits << shift);
                    }
                }
            }
            finally
            {
                for (int i = 0; i < _labelled.Count; i++)
                {
                    if (_labelled[i].Renderer != null && saved[i] != null)
                    {
                        _labelled[i].Renderer.sharedMaterials = saved[i];
                    }
                }
                RenderSettings.fog = fog;
                data.renderShadows = true;
                RenderTexture.ReleaseTemporary(target);
            }
            var mask = new Texture2D(shot.Width, shot.Height, TextureFormat.R8, false, true);
            mask.LoadRawTextureData(labels);
            mask.Apply();
            byte[] encoded = mask.EncodeToPNG();
            Object.Destroy(mask);
            return encoded;
        }

        /// <summary>
        /// The label class of a renderer of the built scene: robot (anything under a robot entity), mover, prop or object (a spec object or motif member by its
        /// physics role: kinematic_mover, dynamic_prop, static), feature (a /shell/features entry: threshold, curb, ramp), floor (the rest of the shell on the
        /// Support layer: room floors, the yard's ground and tiles), wall (the shell on the Shell layer), other (anything else; a scene should have none).
        /// </summary>
        public static string LabelClass(Renderer renderer, Transform sceneRoot)
        {
            var entity = renderer.GetComponentInParent<SceneEntity>(true);
            if (entity != null)
            {
                switch (entity.collection)
                {
                    case "robots":
                        return "robot";
                    case "objects":
                    case "motifs":
                        return entity.role == "kinematic_mover" ? "mover" : entity.role == "dynamic_prop" ? "prop" : "object";
                    case "shell":
                        if (entity.pointer != null && entity.pointer.StartsWith("/shell/features/", StringComparison.Ordinal))
                        {
                            return "feature";
                        }
                        break;
                }
            }
            Transform shell = sceneRoot.Find(SceneNames.ShellGroup);
            if (shell != null && renderer.transform.IsChildOf(shell))
            {
                int layer = renderer.gameObject.layer;
                if (layer == SceneLayers.Index(SceneLayers.Support))
                {
                    return "floor";
                }
                if (layer == SceneLayers.Index(SceneLayers.Shell))
                {
                    return "wall";
                }
            }
            return "other";
        }

        private void CollectLabels(Transform sceneRoot)
        {
            foreach (string name in LabelClasses)
            {
                if (!_profile.MaskLabels.TryGetValue(name, out int value) || value < 0 || value >= 1 << (BitsPerPass * MaskPasses))
                {
                    Problems.Add($"capture: the profile's mask_labels has no usable value for {name}: no label masks");
                    return;
                }
            }
            if (_profile.MaskLabels["none"] != 0)
            {
                Problems.Add("capture: the profile's mask_labels must give none the value 0 (the cleared background): no label masks");
                return;
            }
            var shader = Shader.Find("Universal Render Pipeline/Unlit");
            if (shader == null)
            {
                Problems.Add("capture: the URP Unlit shader is missing: no label masks");
                return;
            }
            int values = 1 << (BitsPerPass * MaskPasses);
            for (int pass = 0; pass < MaskPasses; pass++)
            {
                _labelMaterials[pass] = new Material[values];
                for (int value = 0; value < values; value++)
                {
                    int bits = (value >> (pass * BitsPerPass)) & 7;
                    var material = new Material(shader) { name = $"capture_label_p{pass}_{value}" };
                    material.SetColor("_BaseColor", new Color(bits & 1, (bits >> 1) & 1, (bits >> 2) & 1, 1f));
                    _labelMaterials[pass][value] = material;
                }
            }
            foreach (var renderer in sceneRoot.GetComponentsInChildren<Renderer>(true))
            {
                if (renderer.transform.IsChildOf(_group.transform))
                {
                    continue;
                }
                _labelled.Add(new Labelled { Renderer = renderer, Value = _profile.MaskLabels[LabelClass(renderer, sceneRoot)] });
            }
        }

        // ---- the robots' shadow proxy ----------------------------------------------------------------------------------

        private void CollectProxies(Transform sceneRoot)
        {
            foreach (var entity in sceneRoot.GetComponentsInChildren<SceneEntity>(true))
            {
                if (entity.collection != "robots" || !_robots.TryGetValue(entity.entityId, out var source))
                {
                    continue;
                }
                var proxy = new RobotProxy { RobotId = entity.entityId, Source = source };
                var rig = entity.GetComponent<HumanoidRig>();
                var animator = entity.GetComponentInChildren<Animator>();
                bool avatar = rig != null && !rig.procedural && rig.limbs != null && animator != null && animator.avatar != null && animator.avatar.isHuman;
                bool skinned = false;
                foreach (var renderer in entity.GetComponentsInChildren<Renderer>(true))
                {
                    if (renderer is SkinnedMeshRenderer)
                    {
                        skinned = true;
                        if (!avatar)
                        {
                            proxy.Parts.Add(new ProxyPart { Name = PathIn(entity.transform, renderer.transform), Mesh = renderer });
                        }
                        continue;
                    }
                    var filter = renderer.GetComponent<MeshFilter>();
                    if (renderer is MeshRenderer && filter != null && filter.sharedMesh != null)
                    {
                        proxy.Parts.Add(new ProxyPart { Name = PathIn(entity.transform, renderer.transform), Mesh = renderer });
                    }
                }
                if (avatar && skinned)
                {
                    foreach (var capsule in rig.limbs)
                    {
                        proxy.Parts.Add(new ProxyPart { Name = capsule.name, Capsule = capsule });
                    }
                    Transform hips = animator.GetBoneTransform(HumanBodyBones.Hips);
                    Transform head = animator.GetBoneTransform(HumanBodyBones.Head);
                    Transform neck = animator.GetBoneTransform(HumanBodyBones.Neck) ?? head;
                    if (hips != null && neck != null)
                    {
                        proxy.Parts.Add(new ProxyPart { Name = "torso", From = hips, To = neck, Radius = _profile.TorsoRadiusM });
                    }
                    if (head != null)
                    {
                        proxy.Parts.Add(new ProxyPart { Name = "head", From = head, Radius = _profile.HeadRadiusM, Lift = _profile.HeadLiftM });
                    }
                }
                if (proxy.Parts.Count == 0)
                {
                    Problems.Add($"capture: robot {entity.entityId} renders nothing the shadow proxy can box");
                }
                _proxies.Add(proxy);
            }
        }

        private static string PathIn(Transform root, Transform t)
        {
            string path = t.name;
            while (t.parent != null && t.parent != root)
            {
                t = t.parent;
                path = t.name + "/" + path;
            }
            return path;
        }

        /// <summary>Every robot's proxy boxes now: {robot id: [{part, center, axes}]}, axes the three half-axis vectors.</summary>
        private JsonValue Casters()
        {
            var casters = JsonValue.NewObject();
            foreach (var proxy in _proxies)
            {
                var parts = JsonValue.NewArray();
                Vector3 forward = proxy.Source.PlanarForward;
                foreach (var part in proxy.Parts)
                {
                    if (!Box(part, forward, out Vector3 centre, out Vector3 a, out Vector3 b, out Vector3 c))
                    {
                        continue;
                    }
                    parts.Add(JsonValue.NewObject()
                        .Set("part", part.Name)
                        .Set("center", Vec(centre))
                        .Set("axes", JsonValue.NewArray().Add(Vec(a)).Add(Vec(b)).Add(Vec(c))));
                }
                casters.Set(proxy.RobotId, parts);
            }
            return casters;
        }

        private static bool Box(ProxyPart part, Vector3 forward, out Vector3 centre, out Vector3 a, out Vector3 b, out Vector3 c)
        {
            centre = a = b = c = Vector3.zero;
            if (part.Mesh != null)
            {
                if (part.Mesh is SkinnedMeshRenderer)
                {
                    // a skinned mesh without an avatar: its world bounds, axis-aligned
                    Bounds world = part.Mesh.bounds;
                    centre = world.center;
                    a = new Vector3(world.extents.x, 0f, 0f);
                    b = new Vector3(0f, world.extents.y, 0f);
                    c = new Vector3(0f, 0f, world.extents.z);
                    return true;
                }
                var filter = part.Mesh.GetComponent<MeshFilter>();
                if (filter == null || filter.sharedMesh == null)
                {
                    return false;
                }
                Bounds local = filter.sharedMesh.bounds;
                Matrix4x4 m = part.Mesh.transform.localToWorldMatrix;
                centre = m.MultiplyPoint3x4(local.center);
                a = m.MultiplyVector(new Vector3(local.extents.x, 0f, 0f));
                b = m.MultiplyVector(new Vector3(0f, local.extents.y, 0f));
                c = m.MultiplyVector(new Vector3(0f, 0f, local.extents.z));
                return true;
            }
            if (part.Capsule != null)
            {
                Transform t = part.Capsule.transform;
                float half = Mathf.Max(0.5f * part.Capsule.height, part.Capsule.radius);
                float r = part.Capsule.radius;
                var axes = new[] { new Vector3(r, 0f, 0f), new Vector3(0f, r, 0f), new Vector3(0f, 0f, r) };
                axes[part.Capsule.direction] = axes[part.Capsule.direction].normalized * half;
                centre = t.TransformPoint(part.Capsule.center);
                a = t.TransformVector(axes[0]);
                b = t.TransformVector(axes[1]);
                c = t.TransformVector(axes[2]);
                return true;
            }
            if (part.From == null)
            {
                return false;
            }
            Vector3 side = Vector3.Cross(Vector3.up, forward);
            side = side.sqrMagnitude > 1e-12f ? side.normalized : Vector3.right;
            if (part.To == null)
            {
                // the head: a sphere's box above the head bone, square to the robot's heading
                centre = part.From.position + Vector3.up * part.Lift;
                a = side * part.Radius;
                b = Vector3.up * part.Radius;
                c = Vector3.Cross(side, Vector3.up).normalized * part.Radius;
                return true;
            }
            // the torso: a capsule's box from the hips bone to the neck bone
            Vector3 span = part.To.position - part.From.position;
            if (span.sqrMagnitude < 1e-8f)
            {
                return false;
            }
            Vector3 along = span.normalized;
            Vector3 across = Vector3.Cross(along, Vector3.Cross(side, along));
            across = across.sqrMagnitude > 1e-12f ? across.normalized : side;
            centre = part.From.position + 0.5f * span;
            a = 0.5f * span + along * part.Radius;
            b = across * part.Radius;
            c = Vector3.Cross(along, across).normalized * part.Radius;
            return true;
        }

        /// <summary>The shell's wall boxes (Shell-layer BoxColliders): the walls in DM1b's footprint set, logged once.</summary>
        private void LogWalls(Transform sceneRoot)
        {
            Transform shell = sceneRoot.Find(SceneNames.ShellGroup);
            if (shell == null)
            {
                return;
            }
            int layer = SceneLayers.Index(SceneLayers.Shell);
            var boxes = new List<BoxCollider>(shell.GetComponentsInChildren<BoxCollider>(true));
            boxes.RemoveAll(b => b.gameObject.layer != layer);
            boxes.Sort((a, b) => CodePointComparer.Instance.Compare(ShellPath(a.transform), ShellPath(b.transform)));
            foreach (var box in boxes)
            {
                Transform t = box.transform;
                Vector3 half = Vector3.Scale(box.size, t.lossyScale) * 0.5f;
                _walls.Add(JsonValue.NewObject()
                    .Set("name", ShellPath(t))
                    .Set("center", Vec(t.TransformPoint(box.center)))
                    .Set("half_extents", Vec(new Vector3(Mathf.Abs(half.x), Mathf.Abs(half.y), Mathf.Abs(half.z))))
                    .Set("yaw_deg", Math.Round(t.eulerAngles.y, 6)));
            }
        }

        private static string ShellPath(Transform t)
        {
            string path = t.name;
            while (t.parent != null && t.parent.name != SceneNames.ShellGroup)
            {
                t = t.parent;
                path = t.name + "/" + path;
            }
            return path;
        }

        public void WriteTo(string directory)
        {
            Directory.CreateDirectory(directory);
            foreach (var entry in _files)
            {
                string path = System.IO.Path.Combine(directory, entry.Key);
                Directory.CreateDirectory(System.IO.Path.GetDirectoryName(path));
                File.WriteAllBytes(path, entry.Value);
            }
            var problems = JsonValue.NewArray();
            foreach (string problem in Problems)
            {
                problems.Add(JsonValue.From(problem));
            }
            var frames = JsonValue.NewObject()
                .Set("schema_version", "1.0")
                .Set("profile", _profile.Profile)
                .Set("profile_sha256", _profile.Sha256)
                .Set("pixel_origin", "top_left")
                .Set("matrices", "row_major; world_to_camera is Camera.worldToCameraMatrix, projection is Camera.projectionMatrix (OpenGL clip space)")
                .Set("probe_channels", "R main-light shadow (0 shadowed), G shadow-distance fade (1 fully faded), B cascade index / 4, A 1 on the Support layer")
                .Set("canonical_triplet", "exr: linear radiance x 2^exposure_ev, half float, ZIP; png: the same pixels clamped and sRGB-encoded; mask: 8-bit label values (mask_labels)")
                .Set("beauty_frames", "beauty_<stream>: the stream's view through the beauty renderer on its probe steps, an sRGB png of linear radiance x 2^exposure_ev clamped, as the canonical png")
                .Set("mask_labels", MaskLabelsJson())
                .Set("casters", "per sample: each robot's shadow-proxy boxes (center and three half-axis vectors, world metres)")
                .Set("samples", _samples)
                .Set("walls", _walls)
                .Set("wall_seconds", Math.Round(WallSeconds, 3))
                .Set("wall_seconds_by_part", Seconds(_secondsByPart))
                .Set("first_seconds_by_part", Seconds(_firstByPart))
                .Set("problems", problems);
            File.WriteAllText(System.IO.Path.Combine(directory, "frames.json"), frames.ToPrettyString(), new UTF8Encoding(false));
        }

        /// <summary>Seconds per part, to the millisecond (a canonical sample's own part includes its canonical_exr and canonical_mask).</summary>
        private static JsonValue Seconds(SortedDictionary<string, double> parts)
        {
            var json = JsonValue.NewObject();
            foreach (var entry in parts)
            {
                json.Set(entry.Key, Math.Round(entry.Value, 3));
            }
            return json;
        }

        private JsonValue MaskLabelsJson()
        {
            var labels = JsonValue.NewObject();
            foreach (var entry in _profile.MaskLabels)
            {
                labels.Set(entry.Key, (long)entry.Value);
            }
            return labels;
        }

        public void Dispose()
        {
            if (_group != null)
            {
                Object.Destroy(_group);
            }
            foreach (var pass in _labelMaterials)
            {
                if (pass == null)
                {
                    continue;
                }
                foreach (var material in pass)
                {
                    Object.Destroy(material);
                }
            }
        }

        private static JsonValue Vec(Vector3 v)
        {
            return JsonValue.NewArray().Add(JsonValue.From(Math.Round(v.x, 6))).Add(JsonValue.From(Math.Round(v.y, 6))).Add(JsonValue.From(Math.Round(v.z, 6)));
        }

        private static JsonValue Matrix(Matrix4x4 m)
        {
            var array = JsonValue.NewArray();
            for (int row = 0; row < 4; row++)
            {
                for (int col = 0; col < 4; col++)
                {
                    array.Add(JsonValue.From((double)m[row, col]));
                }
            }
            return array;
        }
    }
}
