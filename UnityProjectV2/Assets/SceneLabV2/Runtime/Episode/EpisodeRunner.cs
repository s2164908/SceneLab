// The PlayMode phase P9: a 2 s pre-roll, then the 30 s episode, with telemetry v2 and the traces (S3-B27).
//
// 05 §12.1 "Time origin": the pre-roll holds robots and movers frozen (dynamic props settle under physics),
// the episode follows it, and t = 0 is the end of the pre-roll. The run steps with
// Time.captureDeltaTime = fixedDeltaTime = 0.02 s, so every frame is exactly one physics step (spike
// S-STEP); the runner counts FixedUpdate calls and puts the count of each row in physics_steps, so a
// job whose stepping drifted shows it in its own evidence. Rows are taken after each step, in the order
//   steps  1..101   the 100 pre-roll rows (step -100..-1) and the t = 0 row (step 0)
//   steps 102..1601 episode rows 1..1500 (t = 0.02 .. 30.0)
// The robots' controllers are armed just before the step that yields the t = 0 row: the arming step
// warps and plans, the body first moves in the next one, so t = 0 is the robots' start state with its
// plan made.
//
// Outputs (EpisodeResult.WriteTo):
//   telemetry/<robot_id>.csv     one file per robot, 100 + 1,501 rows, TelemetryColumns
//   trace/trace_header.json, trace/objects.jsonl, trace/navtrace.jsonl (every 0.5 s), trace/lights.jsonl (every step)
//   episode_receipt.json         row counts, the physics-step check, determinism hashes, the step counter, and
//                                episode_inputs: what in/episode.json asked for and what was applied (S3-B35)
// Before the first counted step the seed's inputs are applied (EpisodePerturbation: spawn offsets, light gain, mover
// time offsets, the controller swap of seed 66), so one saved scene serves every seed.
// The runner reads the scene's SceneEntity markers, not names: robots are collection "robots", objects and
// motif members "objects" and "motifs", lights "lighting".

using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V2.Spec;
using UnityEngine;
using UnityEngine.AI;

namespace SceneLab.V2.Episode
{
    public sealed class EpisodeOptions
    {
        /// <summary>sha256 of the spec's bytes; written to trace_header.json.</summary>
        public string SpecSha256 = TemplateHash.Sha256Hex(new byte[0]);

        public long Seed;

        /// <summary>Called when a row of telemetry is complete; tests use it to watch the run. May be null.</summary>
        public Action<int> OnStep;

        /// <summary>The task's capture profile (in/capture_profile.json, S3-B30); null records no camera frames.</summary>
        public CaptureProfile Capture;

        /// <summary>The spec's /lighting/exposure/fixed_ev: the canonical frames' linear radiance is scaled by 2^EV at capture.</summary>
        public double CaptureExposureEv;

        /// <summary>The spec's /lighting/urp, applied for the run (UrpOverride); null leaves the pipeline asset's value.</summary>
        public double? UrpShadowDistanceM;
        public long? UrpCascadeCount;

        /// <summary>in/episode.json (S3-B35): the perturbations, the controller and the held-out camera; null is the nominal episode.</summary>
        public EpisodeInputs Inputs;
    }

    public sealed class EpisodeResult
    {
        public readonly SortedDictionary<string, TelemetryTable> Tables = new SortedDictionary<string, TelemetryTable>(CodePointComparer.Instance);
        public readonly TraceLog Trace = new TraceLog();
        public readonly List<string> Problems = new List<string>();

        /// <summary>The robots the physics engine integrates (IRobotTelemetry.PhysicsDriven).</summary>
        public readonly SortedSet<string> PhysicsRobots = new SortedSet<string>(CodePointComparer.Instance);

        public string SpecSha256;
        public long Seed;

        /// <summary>The camera capture (S3-B30), when the options carried a profile; written to capture/.</summary>
        public EpisodeCapture Capture;

        /// <summary>The spec's /lighting/urp as the run applied it (UrpOverride); written to episode_receipt.json.</summary>
        public JsonValue Urp = JsonValue.NewObject().Set("applied", false);
        public float UrpShadowDistanceM = float.NaN;
        public int UrpCascadeCount = -1;

        /// <summary>What in/episode.json asked for and what the episode applied (S3-B35, EpisodePerturbation); null without inputs.</summary>
        public JsonValue AppliedInputs;

        /// <summary>Rows whose physics_steps was not 1 (the run's stepping route drifted).</summary>
        public int StepViolations;

        /// <summary>FixedUpdate calls between the first and the last row.</summary>
        public int FixedSteps;

        public double WallSeconds;
        public bool Completed;

        public string TraceSha256()
        {
            var bytes = new UTF8Encoding(false).GetBytes(Trace.Objects + "\n--\n" + Trace.Nav + "\n--\n" + Trace.Lights);
            return Hex(bytes);
        }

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

        /// <summary>One line per replay comparison: every robot's determinism hash and the trace hash.</summary>
        public string DeterminismSummary()
        {
            var builder = new StringBuilder();
            foreach (var entry in Tables)
            {
                builder.Append(entry.Key).Append(':').Append(entry.Value.DeterminismSha256()).Append(';');
            }
            builder.Append("trace:").Append(TraceSha256());
            return builder.ToString();
        }

        public JsonValue Receipt()
        {
            var robots = JsonValue.NewObject();
            foreach (var entry in Tables)
            {
                string problem = entry.Value.Check();
                var record = JsonValue.NewObject()
                    .Set("rows", (long)entry.Value.RowCount)
                    .Set("pre_roll_rows", (long)TelemetryColumns.PreRollRows)
                    .Set("episode_rows", (long)TelemetryColumns.EpisodeRows)
                    .Set("determinism_sha256", entry.Value.DeterminismSha256())
                    .Set("csv_sha256", Hex(entry.Value.ToCsvBytes()))
                    .Set("complete", problem == null);
                if (problem != null)
                {
                    record.Set("problem", problem);
                }
                robots.Set(entry.Key, record);
            }
            var problems = JsonValue.NewArray();
            foreach (string problem in Problems)
            {
                problems.Add(JsonValue.From(problem));
            }
            return JsonValue.NewObject()
                .Set("schema_version", "1.0")
                .Set("completed", Completed)
                .Set("spec_sha256", SpecSha256)
                .Set("episode_seed", Seed)
                .Set("columns", (long)TelemetryColumns.All.Length)
                .Set("urp", Urp)
                .Set("robots", robots)
                .Set("step_violations", (long)StepViolations)
                .Set("fixed_steps", (long)FixedSteps)
                .Set("fixed_timestep_s", Math.Round(Time.fixedDeltaTime, 6))
                .Set("wall_seconds", Math.Round(WallSeconds, 3))
                .Set("trace", JsonValue.NewObject()
                    .Set("objects_lines", (long)Trace.ObjectLines)
                    .Set("navtrace_lines", (long)Trace.NavLines)
                    .Set("lights_lines", (long)Trace.LightLines)
                    .Set("clamped_values", (long)Trace.Clamped)
                    .Set("sha256", TraceSha256()))
                .Set("unsupported_contact_pairs", (long)ContactProbe.UnsupportedPairs)
                .Set("capture", Capture == null ? JsonValue.Null : JsonValue.NewObject()
                    .Set("shots", (long)Capture.Shots)
                    .Set("wall_seconds", Math.Round(Capture.WallSeconds, 3)))
                .Set("episode_inputs", AppliedInputs ?? JsonValue.Null)
                .Set("problems", problems);
        }

        public void WriteTo(string directory)
        {
            string telemetry = Path.Combine(directory, "telemetry");
            string trace = Path.Combine(directory, "trace");
            Directory.CreateDirectory(telemetry);
            Directory.CreateDirectory(trace);
            foreach (var entry in Tables)
            {
                File.WriteAllBytes(Path.Combine(telemetry, entry.Key + ".csv"), entry.Value.ToCsvBytes());
            }
            var utf8 = new UTF8Encoding(false);
            File.WriteAllText(Path.Combine(trace, "trace_header.json"), TraceLog.Header(SpecSha256, Seed, false), utf8);
            File.WriteAllText(Path.Combine(trace, "objects.jsonl"), Trace.Objects, utf8);
            File.WriteAllText(Path.Combine(trace, "navtrace.jsonl"), Trace.Nav, utf8);
            File.WriteAllText(Path.Combine(trace, "lights.jsonl"), Trace.Lights, utf8);
            File.WriteAllText(Path.Combine(directory, "episode_receipt.json"), Receipt().ToPrettyString(), utf8);
            Capture?.WriteTo(Path.Combine(directory, "capture"));
        }
    }

    public static class EpisodeRunner
    {
        private const int CollidePropsEvery = 5;
        private const int NavTraceEvery = 25; // 0.5 s

        private sealed class StepCounter : MonoBehaviour
        {
            public int FixedCount;

            private void FixedUpdate()
            {
                FixedCount++;
            }
        }

        private sealed class Channel
        {
            public IRobotTelemetry Source;
            public TelemetryTable Table;
            public Vector3 Previous;
            public bool HasPrevious;
            public double SpeedMS;
        }

        private sealed class Subject
        {
            public string Id;
            public GameObject Object;
            public MoverPlayback Playback;
        }

        /// <summary>
        /// Runs the pre-roll and the episode on the scene under <paramref name="sceneRoot"/> (SceneLabRoot, built
        /// or loaded), filling <paramref name="result"/>. Drive it with StartCoroutine or a [UnityTest]; it never
        /// leaves a time setting behind. It returns early with a Problem when the scene has no robot.
        /// </summary>
        public static IEnumerator Run(Transform sceneRoot, EpisodeOptions options, EpisodeResult result)
        {
            var wall = Stopwatch.StartNew();
            result.SpecSha256 = options.SpecSha256;
            result.Seed = options.Seed;
            var robots = new List<Channel>();
            var objects = new List<Subject>();
            var props = new List<Subject>();
            var lights = new List<Subject>();
            Collect(sceneRoot, robots, objects, props, lights, result);
            if (robots.Count == 0)
            {
                result.Problems.Add("the scene has no robot (no SceneEntity in collection robots)");
                yield break;
            }
            // The seed's perturbations and controller (S3-B35): after the drivers are configured, before the first counted step.
            var inputs = options.Inputs ?? new EpisodeInputs();
            result.AppliedInputs = EpisodePerturbation.Apply(sceneRoot, inputs, result.Problems);

            var counterObject = new GameObject("episode-step-counter");
            var counter = counterObject.AddComponent<StepCounter>();
            float previousCapture = Time.captureDeltaTime;
            Time.captureDeltaTime = (float)TelemetryColumns.StepS;
            var context = new StepContext();
            var supportMask = ContactProbe.Mask(SceneLayers.Support);
            var propAllowed = ContactProbe.Mask(SceneLayers.Support, SceneLayers.Robot, SceneLayers.Limb);
            var propAllowedWithProps = propAllowed | ContactProbe.Mask(SceneLayers.Mover);
            var contacts = new ContactAccumulator();
            var targets = new List<Vector3>();
            var corners = new List<Vec3Dto>();
            var stepWatch = new Stopwatch();
            // the spec's URP shadow distance and cascade count, for this run only (a copy of the pipeline asset, put back in the finally)
            var urp = UrpOverride.Apply(options.UrpShadowDistanceM, options.UrpCascadeCount);
            result.Urp = urp.Record;
            result.UrpShadowDistanceM = urp.AppliedShadowDistanceM;
            result.UrpCascadeCount = urp.AppliedCascadeCount;
            if (urp.Problem != null)
            {
                result.Problems.Add(urp.Problem);
            }
            EpisodeCapture capture = null;
            if (options.Capture != null)
            {
                var sources = new SortedDictionary<string, IRobotTelemetry>(CodePointComparer.Instance);
                foreach (var robot in robots)
                {
                    sources[robot.Source.RobotId] = robot.Source;
                }
                capture = new EpisodeCapture(options.Capture, sceneRoot, sources, exposureEv: options.CaptureExposureEv,
                    heldOutCamera: inputs.Full && inputs.HeldOutCamera);
                result.Capture = capture;
            }
            else if (inputs.Full && inputs.HeldOutCamera)
            {
                result.Problems.Add("episode inputs: the held-out camera was asked for, but the job staged no capture profile");
            }
            try
            {
                yield return null; // the first frame after the change is not a counted step (S-STEP)
                // An avatar's Animator has been evaluated by however many frames and fixed steps the scene load happened to take, which differs between two runs of one session (a pose apart by up to 4 mm in the feet): both
                // start from the clips' first frame, so that the pose at every counted step is a function of the step alone.
                foreach (var robot in robots)
                {
                    foreach (var animator in robot.Source.Root.GetComponentsInChildren<Animator>(true))
                    {
                        animator.Rebind();
                        animator.Update(0f);
                    }
                }
                int counted = counter.FixedCount;
                for (int step = -TelemetryColumns.PreRollRows; step < TelemetryColumns.EpisodeRows; step++)
                {
                    if (step == 0)
                    {
                        foreach (var robot in robots)
                        {
                            robot.Source.BeginEpisode();
                        }
                        foreach (var subject in objects)
                        {
                            if (subject.Playback != null)
                            {
                                subject.Playback.Begin();
                            }
                        }
                    }
                    yield return new WaitForFixedUpdate();
                    Physics.SyncTransforms();

                    int physicsSteps = counter.FixedCount - counted;
                    counted = counter.FixedCount;
                    if (physicsSteps != 1)
                    {
                        result.StepViolations++;
                    }
                    context.Step = step;
                    context.TimeS = TelemetryRow.TimeOfStep(step);
                    context.PropMaxPenetrationM = MeasureProps(props, contacts, step % CollidePropsEvery == 0 ? propAllowed : propAllowedWithProps);
                    foreach (var robot in robots)
                    {
                        stepWatch.Restart();
                        var row = new TelemetryRow(step);
                        row.Set(TelemetryColumns.PhysicsSteps, physicsSteps);
                        FillCommon(row, robot, supportMask, context);
                        robot.Source.Fill(row, context);
                        stepWatch.Stop();
                        row.Set(TelemetryColumns.MetricUs, Math.Round(stepWatch.Elapsed.TotalMilliseconds * 1000.0));
                        robot.Table.Add(row);
                    }
                    SampleLights(result.Trace, lights, context.TimeS);
                    if (step % NavTraceEvery == 0)
                    {
                        SampleObjects(result.Trace, objects, context.TimeS);
                        foreach (var robot in robots)
                        {
                            SampleNav(result.Trace, robot, context.TimeS, targets, corners);
                        }
                    }
                    options.OnStep?.Invoke(step);
                    if (capture != null && step >= 0)
                    {
                        capture.Sample(step, context.TimeS);
                    }
                }
                result.FixedSteps = counter.FixedCount;
                result.Completed = true;
            }
            finally
            {
                Time.captureDeltaTime = previousCapture;
                UnityEngine.Object.Destroy(counterObject);
                capture?.Dispose();
                urp.Restore();
                wall.Stop();
                result.WallSeconds = wall.Elapsed.TotalSeconds;
            }
            foreach (var robot in robots)
            {
                string problem = robot.Table.Check();
                if (problem != null)
                {
                    result.Problems.Add(problem);
                }
            }
            if (capture != null)
            {
                result.Problems.AddRange(capture.Problems);
            }
            if (result.StepViolations > 0)
            {
                result.Problems.Add($"{result.StepViolations} rows did not advance exactly one physics step; the stepping route drifted");
            }
        }

        private static void Collect(Transform sceneRoot, List<Channel> robots, List<Subject> objects, List<Subject> props,
            List<Subject> lights, EpisodeResult result)
        {
            var found = new List<SceneEntity>(sceneRoot.GetComponentsInChildren<SceneEntity>(true));
            found.Sort((a, b) => CodePointComparer.Instance.Compare(a.entityId, b.entityId));
            foreach (var entity in found)
            {
                switch (entity.collection)
                {
                    case "robots":
                    {
                        // A drivers' Configure binds the agent and controller; the serialized agent says how.
                        var humanoid = entity.GetComponent<HumanoidDriver>();
                        if (humanoid != null)
                        {
                            var agent = entity.GetComponent<NavMeshAgent>();
                            humanoid.Configure(agent != null ? agent.agentTypeID : 0, agent != null ? agent.radius : HumanoidBody.NavigationRadiusM);
                        }
                        var jackal = entity.GetComponent<JackalDriver>();
                        if (jackal != null)
                        {
                            jackal.Configure();
                        }
                        var source = RobotTelemetryFactory.For(entity.gameObject, entity.entityId);
                        var table = new TelemetryTable(entity.entityId);
                        result.Tables[entity.entityId] = table;
                        if (source.PhysicsDriven)
                        {
                            result.PhysicsRobots.Add(entity.entityId);
                        }
                        robots.Add(new Channel { Source = source, Table = table });
                        break;
                    }
                    case "objects":
                    case "motifs":
                    {
                        var subject = new Subject { Id = entity.entityId, Object = entity.gameObject, Playback = entity.GetComponent<MoverPlayback>() };
                        objects.Add(subject);
                        if (entity.GetComponent<Rigidbody>() != null)
                        {
                            props.Add(subject);
                        }
                        break;
                    }
                    case "lighting":
                        if (entity.GetComponent<Light>() != null)
                        {
                            lights.Add(new Subject { Id = entity.entityId, Object = entity.gameObject });
                        }
                        break;
                }
            }
        }

        private static void FillCommon(TelemetryRow row, Channel robot, int supportMask, StepContext context)
        {
            Transform root = robot.Source.Root;
            Vector3 p = root.position;
            row.Set(TelemetryColumns.RobotX, p.x);
            row.Set(TelemetryColumns.RobotY, p.y);
            row.Set(TelemetryColumns.RobotZ, p.z);
            Vector3 facing = robot.Source.PlanarForward;
            double yawDeg = WrapDegrees(Math.Atan2(facing.x, facing.z) * 180.0 / Math.PI);
            row.Set(TelemetryColumns.RobotYawDeg, yawDeg);
            row.Set(TelemetryColumns.UpY, root.up.y);
            if (Physics.Raycast(p + Vector3.up * 0.5f, Vector3.down, out RaycastHit hit, 2.5f, supportMask, QueryTriggerInteraction.Ignore))
            {
                row.Set(TelemetryColumns.SupportTiltDeg, Vector3.Angle(hit.normal, Vector3.up));
            }
            double dt = TelemetryColumns.StepS;
            Vector3 delta = robot.HasPrevious ? p - robot.Previous : Vector3.zero;
            Vector3 forward = facing;
            Vector3 right = new Vector3(forward.z, 0f, -forward.x);
            Vector3 planar = new Vector3(delta.x, 0f, delta.z);
            row.Set(TelemetryColumns.VLong, Vector3.Dot(planar, forward) / dt);
            row.Set(TelemetryColumns.VLat, Vector3.Dot(planar, right) / dt);
            robot.SpeedMS = planar.magnitude / dt;
            row.Set(TelemetryColumns.SpeedMS, robot.SpeedMS);
            row.Set(TelemetryColumns.PropMaxPenM, context.PropMaxPenetrationM);
            robot.Previous = p;
            robot.HasPrevious = true;
        }

        /// <summary>
        /// The worst penetration of any prop (a mover or dynamic object) into a collider outside
        /// <paramref name="allowed"/>; prop against prop is in the mask on four of every five steps, so it is
        /// measured every fifth (05 §11.2).
        /// </summary>
        private static float MeasureProps(List<Subject> props, ContactAccumulator contacts, int allowed)
        {
            float worst = 0f;
            foreach (var prop in props)
            {
                int hingeAllowed = prop.Object.transform.Find("hinge") != null ? allowed | ContactProbe.Mask(SceneLayers.Shell) : allowed;
                contacts.Reset();
                foreach (var collider in prop.Object.GetComponentsInChildren<Collider>())
                {
                    ContactProbe.Query(collider, hingeAllowed, prop.Object.transform, prop.Id, contacts);
                }
                worst = Mathf.Max(worst, contacts.MaxPenetrationM);
            }
            return worst;
        }

        private static void SampleLights(TraceLog trace, List<Subject> lights, double t)
        {
            foreach (var light in lights)
            {
                Transform transform = light.Object.transform;
                Vector3 e = transform.eulerAngles;
                trace.AddLight(t, light.Id, Vec(transform.position), WrapDegrees(e.y), WrapDegrees(e.x), WrapDegrees(e.z));
            }
        }

        private static void SampleObjects(TraceLog trace, List<Subject> objects, double t)
        {
            foreach (var subject in objects)
            {
                if (ObjectObb.TryRead(subject.Object, out Vector3 center, out Vector3 half, out float yaw))
                {
                    trace.AddObject(t, subject.Id, Vec(center), Vec(half), WrapDegrees(yaw));
                }
            }
        }

        /// <summary>
        /// The robot's remaining route planned from where it stands, through the targets it has not reached,
        /// on its own agent type: the executed route's corners and the worst status of any leg (05 §11.2, DM3).
        /// </summary>
        private static void SampleNav(TraceLog trace, Channel robot, double t, List<Vector3> targets, List<Vec3Dto> corners)
        {
            Transform root = robot.Source.Root;
            targets.Clear();
            corners.Clear();
            robot.Source.RemainingTargets(targets);
            string status = "none";
            if (targets.Count > 0)
            {
                status = "complete";
                var filter = new NavMeshQueryFilter { agentTypeID = robot.Source.AgentTypeId, areaMask = NavMesh.AllAreas };
                var path = new NavMeshPath();
                Vector3 from = root.position;
                corners.Add(Vec(from));
                foreach (var target in targets)
                {
                    bool found = NavMesh.CalculatePath(from, target, filter, path);
                    if (!found || path.status == NavMeshPathStatus.PathInvalid)
                    {
                        status = "invalid";
                        break;
                    }
                    if (path.status == NavMeshPathStatus.PathPartial)
                    {
                        status = "partial";
                    }
                    var leg = path.corners;
                    for (int i = 1; i < leg.Length; i++)
                    {
                        corners.Add(Vec(leg[i]));
                    }
                    from = leg.Length > 0 ? leg[leg.Length - 1] : target;
                }
            }
            Vector3 facing = robot.Source.PlanarForward;
            trace.AddNav(t, robot.Table.RobotId, Vec(root.position), WrapDegrees(Math.Atan2(facing.x, facing.z) * 180.0 / Math.PI),
                robot.SpeedMS, status, corners);
        }

        private static Vec3Dto Vec(Vector3 v) => new Vec3Dto { x = v.x, y = v.y, z = v.z };

        /// <summary>An angle in degrees mapped to (-180, 180].</summary>
        public static double WrapDegrees(double degrees)
        {
            double wrapped = degrees % 360.0;
            if (wrapped > 180.0)
            {
                wrapped -= 360.0;
            }
            else if (wrapped <= -180.0)
            {
                wrapped += 360.0;
            }
            return wrapped;
        }
    }

    /// <summary>The yaw-only world OBB of an object, as objects.jsonl records it.</summary>
    public static class ObjectObb
    {
        /// <summary>
        /// The first BoxCollider under the object gives centre, half extents (scaled) and the yaw of its own
        /// transform, so a hinged leaf reports the leaf, not the object's root. An object with no box falls back
        /// to the union of its renderers' bounds in the root's frame.
        /// </summary>
        public static bool TryRead(GameObject go, out Vector3 center, out Vector3 half, out float yawDeg)
        {
            var box = go.GetComponentInChildren<BoxCollider>();
            if (box != null)
            {
                Transform t = box.transform;
                center = t.TransformPoint(box.center);
                Vector3 scale = t.lossyScale;
                half = 0.5f * new Vector3(Mathf.Abs(box.size.x * scale.x), Mathf.Abs(box.size.y * scale.y), Mathf.Abs(box.size.z * scale.z));
                yawDeg = t.eulerAngles.y;
                return true;
            }
            var renderers = go.GetComponentsInChildren<Renderer>();
            if (renderers.Length == 0)
            {
                center = half = Vector3.zero;
                yawDeg = 0f;
                return false;
            }
            Quaternion yaw = Quaternion.Euler(0f, go.transform.eulerAngles.y, 0f);
            Quaternion inverse = Quaternion.Inverse(yaw);
            Bounds bounds = default;
            bool first = true;
            foreach (var renderer in renderers)
            {
                Bounds world = renderer.bounds;
                for (int i = 0; i < 8; i++)
                {
                    Vector3 corner = world.center + Vector3.Scale(world.extents, new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1));
                    Vector3 local = inverse * (corner - go.transform.position);
                    if (first)
                    {
                        bounds = new Bounds(local, Vector3.zero);
                        first = false;
                    }
                    else
                    {
                        bounds.Encapsulate(local);
                    }
                }
            }
            center = go.transform.position + yaw * bounds.center;
            half = bounds.extents;
            yawDeg = go.transform.eulerAngles.y;
            return true;
        }
    }
}
