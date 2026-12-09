// An avatar's swing envelope on real walks: the walk clips on straight routes and on turns of 45 and 90 degrees (S3-B26, T9).
//
// A03 (the admitted CC0 fallback, KayKit Rogue; artifacts/humanoid-a03-turns-r4) and A02 (Unity Starter Assets, the primary avatar, which the
// operator imports outside the repository: docs/stage3/assets/t8_starter_assets_licence_record.md) share one measurement: the avatar walking
// through the humanoid driver as a job would run it (a NavMeshAgent plans, the CharacterController moves the body at the walk speed, the clip
// plays on the Animator through an AnimatorController with one looping state), on a straight route and on routes with one turn of 45 and one of
// 90 degrees, sampling SwingEnvelope every step (the limb and hand capsules bound to the bones, HumanoidAvatarBinding). The figure is scaled to
// the template's 1.8 m, so the numbers are at the template height. r_h = envelope + 0.05 m (05 section 5.2); a door is max(1.0, 2 r_h + 0.10) m
// (05 section 4.2). Nothing asserts a threshold: the numbers go to -sceneLabOut/<a03|a02>_turns.json, and the decision on the doors is the
// operator's (G1a, 6 Nov).
//
// A02's bytes are Tier 2 and stay outside git (/data/scenelab-assets/admitted/unity-starter-assets-thirdperson/): the runner stages them into the
// disposable workspace under Assets/SceneLabV2/Catalogue/A02 (scripts/unity_v2_playmode.py --stage), and A02TurnTests finds what it needs there:
// the skinned armature model and its humanoid Avatar, the controller's blend tree (its Walk threshold is the walk speed, 05 section 5.2) and the
// walk clip. The first runs of the A03 diagnostic left the avatar in its bind pose (reach constant at 0.721 m): a model prefab's Animator culls by
// renderers and the test has no camera; HumanoidAvatarBinding.Bind now sets Always Animate.

using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using NUnit.Framework;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using Unity.AI.Navigation;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.TestTools;
#if UNITY_EDITOR
using UnityEditor;
using UnityEditor.Animations;
#endif

namespace SceneLab.V2.DiagnosticTests
{
    /// <summary>What a measurement needs of an avatar: its model, its Avatar, the walk clips to play and the speed to walk at.</summary>
    public sealed class AvatarSource
    {
        public string Name;
        public string ModelPath;
        public GameObject Prefab;
        public Avatar Avatar;
        public string[] Hidden = new string[0];
        public List<KeyValuePair<string, AnimationClip>> WalkClips = new List<KeyValuePair<string, AnimationClip>>();
        public float WalkSpeedMS = 1.2f;
        public JsonValue Notes = JsonValue.NewObject();

        /// <summary>Further clips whose foot skating is measured at their own drive speeds (A02's run clip at its blend-tree threshold); the radius measurement does not use them.</summary>
        public List<KeyValuePair<string, KeyValuePair<AnimationClip, float>>> SkatingExtras = new List<KeyValuePair<string, KeyValuePair<AnimationClip, float>>>();
    }

    /// <summary>Receives the animation events a packaged clip carries (Starter Assets: <c>OnFootstep</c> on the walk and run clips, <c>OnLand</c> on the landing ones), which would otherwise be logged
    /// as errors ("has no receiver") and fail the test; counts them so that the run records that the clip's events fired. An event with any other name is still an error.</summary>
    public sealed class AnimationEventSink : MonoBehaviour
    {
        public int Footsteps;
        public int Lands;

        public void OnFootstep(AnimationEvent animationEvent) { Footsteps++; }

        public void OnLand(AnimationEvent animationEvent) { Lands++; }
    }

    /// <summary>
    /// Foot skating on a walk (DM4a, T9: 05 section 10 and the T9 row of section 4): the share of steps in which a foot moves horizontally faster than 0.5 m/s while its sole is within 0.05 m of its resting height,
    /// from the foot capsules the avatar binding hangs on the feet (the same capsules and the same lowest-point rule as the telemetry's <c>foot_l_y</c> and <c>foot_r_y</c>; the test's floor is at y = 0). The horizontal
    /// position of a foot is the middle of its capsule. The resting height is read two ways, and both are reported: at the first sample (the plan's "rest height at t = 0", where the clip's first frame decides) and the lowest sole height over the walk (a planted foot).
    /// A ratio is taken over all steps in which the agent moves (speed above 0.1 m/s) and over the steady steps (90 percent of the drive speed or more).
    /// </summary>
    public sealed class FootSkatingProbe
    {
        public const double SpeedThresholdMS = 0.5;
        public const double ContactHeightM = 0.05;
        public const double T9RatioLimit = 0.10;

        private readonly List<double>[] _soleY = { new List<double>(), new List<double>() };
        private readonly List<double>[] _x = { new List<double>(), new List<double>() };
        private readonly List<double>[] _z = { new List<double>(), new List<double>() };
        private readonly List<double> _agentSpeed = new List<double>();
        private CapsuleCollider[] _feet;
        private double _stepS;
        private readonly StringBuilder _trace = new StringBuilder();
        private static readonly string[] Side = { "l", "r" };

        /// <summary>One line per step with every position a foot-skating definition could need: the agent's, and for each foot the capsule's middle and lowest point, the ankle bone and the toe bone (empty when the avatar has no toe bone).</summary>
        public string TraceCsv()
        {
            var header = new StringBuilder("step,agent_speed_m_s,agent_x,agent_z");
            foreach (string side in Side)
            {
                foreach (string column in new[] { "cap_mid_x", "cap_mid_z", "sole_y", "ankle_x", "ankle_y", "ankle_z", "toe_x", "toe_y", "toe_z" })
                {
                    header.Append(',').Append(side).Append('_').Append(column);
                }
            }
            return header.Append('\n').Append(_trace).ToString();
        }

        public int Samples => _agentSpeed.Count;

        private static CapsuleCollider Find(HumanoidRig rig, string segment)
        {
            foreach (var limb in rig.limbs)
            {
                if (limb != null && limb.name == HumanoidBody.Limb(segment))
                {
                    return limb;
                }
            }
            return null;
        }

        private static void Position(StringBuilder line, Transform bone)
        {
            if (bone == null)
            {
                line.Append(",,,");
                return;
            }
            Vector3 p = bone.position;
            line.Append(',').Append(p.x.ToString("R", CultureInfo.InvariantCulture)).Append(',').Append(p.y.ToString("R", CultureInfo.InvariantCulture)).Append(',').Append(p.z.ToString("R", CultureInfo.InvariantCulture));
        }

        public void Sample(HumanoidRig rig, Animator animator, Transform agent, float agentSpeed, float stepS)
        {
            if (_feet == null)
            {
                _feet = new[] { Find(rig, "foot_l"), Find(rig, "foot_r") };
                Assert.IsNotNull(_feet[0], "the rig has no left foot capsule");
                Assert.IsNotNull(_feet[1], "the rig has no right foot capsule");
            }
            _stepS = stepS;
            var line = new StringBuilder();
            line.Append(_agentSpeed.Count).Append(',').Append(agentSpeed.ToString("R", CultureInfo.InvariantCulture))
                .Append(',').Append(agent.position.x.ToString("R", CultureInfo.InvariantCulture)).Append(',').Append(agent.position.z.ToString("R", CultureInfo.InvariantCulture));
            for (int f = 0; f < 2; f++)
            {
                SwingEnvelope.Ends(_feet[f], out Vector3 a, out Vector3 b, out float radius);
                float sole = Mathf.Min(a.y, b.y) - radius;
                _soleY[f].Add(sole);
                Vector3 middle = 0.5f * (a + b);
                _x[f].Add(middle.x);
                _z[f].Add(middle.z);
                line.Append(',').Append(middle.x.ToString("R", CultureInfo.InvariantCulture)).Append(',').Append(middle.z.ToString("R", CultureInfo.InvariantCulture)).Append(',').Append(sole.ToString("R", CultureInfo.InvariantCulture));
                Position(line, animator.GetBoneTransform(f == 0 ? HumanBodyBones.LeftFoot : HumanBodyBones.RightFoot));
                Position(line, animator.GetBoneTransform(f == 0 ? HumanBodyBones.LeftToes : HumanBodyBones.RightToes));
            }
            _trace.Append(line).Append('\n');
            _agentSpeed.Add(agentSpeed);
        }

        private double FootSpeed(int foot, int i) =>
            System.Math.Sqrt(System.Math.Pow(_x[foot][i] - _x[foot][i - 1], 2) + System.Math.Pow(_z[foot][i] - _z[foot][i - 1], 2)) / _stepS;

        private sealed class Share
        {
            public int Steps;
            public int SkatingSteps;
            public int[] PerFoot = new int[2];

            public double Ratio => Steps == 0 ? 0.0 : (double)SkatingSteps / Steps;
        }

        private Share Measure(double[] rest, System.Func<int, bool> counted)
        {
            var share = new Share();
            for (int i = 1; i < Samples; i++)
            {
                if (!counted(i))
                {
                    continue;
                }
                share.Steps++;
                bool any = false;
                for (int f = 0; f < 2; f++)
                {
                    if (FootSpeed(f, i) > SpeedThresholdMS && _soleY[f][i] - rest[f] < ContactHeightM)
                    {
                        share.PerFoot[f]++;
                        any = true;
                    }
                }
                if (any)
                {
                    share.SkatingSteps++;
                }
            }
            return share;
        }

        private static JsonValue Pair(double a, double b)
        {
            var array = JsonValue.NewArray();
            array.Add(JsonValue.From(System.Math.Round(a, 5)));
            array.Add(JsonValue.From(System.Math.Round(b, 5)));
            return array;
        }

        public JsonValue Summary(string clipName, AnimationClip clip, double driveSpeed)
        {
            Assert.Greater(Samples, 50, "too few steps to measure");
            double[] rest0 = { _soleY[0][0], _soleY[1][0] };
            double[] restMin = { double.MaxValue, double.MaxValue };
            for (int f = 0; f < 2; f++)
            {
                foreach (double y in _soleY[f])
                {
                    restMin[f] = System.Math.Min(restMin[f], y);
                }
            }
            System.Func<int, bool> walking = i => _agentSpeed[i] > 0.1;
            System.Func<int, bool> steady = i => _agentSpeed[i] >= 0.9 * driveSpeed;
            var results = new[]
            {
                new KeyValuePair<string, Share>("plan_rest_at_t0_all_walking_steps", Measure(rest0, walking)),
                new KeyValuePair<string, Share>("plan_rest_at_t0_steady_steps", Measure(rest0, steady)),
                new KeyValuePair<string, Share>("planted_minimum_all_walking_steps", Measure(restMin, walking)),
                new KeyValuePair<string, Share>("planted_minimum_steady_steps", Measure(restMin, steady)),
            };
            var ratios = JsonValue.NewObject();
            var counts = JsonValue.NewObject();
            var below = JsonValue.NewObject();
            foreach (var pair in results)
            {
                ratios.Set(pair.Key, System.Math.Round(pair.Value.Ratio, 4));
                counts.Set(pair.Key, JsonValue.NewObject().Set("steps", (long)pair.Value.Steps).Set("skating_steps", (long)pair.Value.SkatingSteps)
                    .Set("left_foot_steps", (long)pair.Value.PerFoot[0]).Set("right_foot_steps", (long)pair.Value.PerFoot[1]));
                below.Set(pair.Key, pair.Value.Ratio < T9RatioLimit);
            }
            // The foot's horizontal speed while it is in contact (planted reference, steady steps): what the skating is made of.
            var contactSpeeds = new List<double>();
            for (int i = 1; i < Samples; i++)
            {
                for (int f = 0; f < 2; f++)
                {
                    if (steady(i) && _soleY[f][i] - restMin[f] < ContactHeightM)
                    {
                        contactSpeeds.Add(FootSpeed(f, i));
                    }
                }
            }
            contactSpeeds.Sort();
            double mean = 0;
            foreach (double v in contactSpeeds)
            {
                mean += v;
            }
            mean = contactSpeeds.Count == 0 ? 0 : mean / contactSpeeds.Count;
            var contact = JsonValue.NewObject()
                .Set("samples", (long)contactSpeeds.Count)
                .Set("mean_m_s", System.Math.Round(mean, 4))
                .Set("median_m_s", System.Math.Round(contactSpeeds.Count == 0 ? 0 : contactSpeeds[contactSpeeds.Count / 2], 4))
                .Set("p95_m_s", System.Math.Round(contactSpeeds.Count == 0 ? 0 : contactSpeeds[(int)(0.95 * (contactSpeeds.Count - 1))], 4))
                .Set("max_m_s", System.Math.Round(contactSpeeds.Count == 0 ? 0 : contactSpeeds[contactSpeeds.Count - 1], 4));
            int walkingSteps = 0;
            int steadySteps = 0;
            for (int i = 1; i < Samples; i++)
            {
                walkingSteps += walking(i) ? 1 : 0;
                steadySteps += steady(i) ? 1 : 0;
            }
            return JsonValue.NewObject()
                .Set("clip", clipName)
                .Set("clip_length_s", System.Math.Round((double)clip.length, 4))
                .Set("clip_average_speed_m_s", System.Math.Round((double)clip.averageSpeed.magnitude, 4))
                .Set("clip_loops_time", clip.isLooping)
                .Set("drive_speed_m_s", System.Math.Round(driveSpeed, 4))
                .Set("step_s", System.Math.Round(_stepS, 4))
                .Set("samples", (long)Samples)
                .Set("walking_steps", (long)walkingSteps)
                .Set("steady_steps", (long)steadySteps)
                .Set("speed_threshold_m_s", SpeedThresholdMS)
                .Set("contact_height_m", ContactHeightM)
                .Set("rest_sole_height_at_t0_m", Pair(rest0[0], rest0[1]))
                .Set("lowest_sole_height_m", Pair(restMin[0], restMin[1]))
                .Set("ratio", ratios)
                .Set("counts", counts)
                .Set("below_t9_limit_0_10", below)
                .Set("foot_speed_in_contact", contact);
        }
    }

    public abstract class AvatarTurnTestsBase
    {
        private const float StepS = 0.02f;
        private const int MaxSteps = 1500;

        private readonly List<GameObject> _created = new List<GameObject>();
        private static readonly Dictionary<string, JsonValue> Report = new Dictionary<string, JsonValue>();
        private static readonly Dictionary<string, JsonValue> SkatingReport = new Dictionary<string, JsonValue>();
        private static readonly Dictionary<string, JsonValue> HairpinReport = new Dictionary<string, JsonValue>();
        private static readonly Dictionary<string, string> SkatingTraces = new Dictionary<string, string>();

        /// <summary>The avatar under measurement; fails the test with a clear message when its files are not where they should be.</summary>
        protected abstract AvatarSource Source();

        [SetUp]
        public void SetUp()
        {
            Time.captureDeltaTime = StepS;
        }

        [TearDown]
        public void TearDown()
        {
            foreach (var go in _created)
            {
                if (go != null)
                {
                    Object.DestroyImmediate(go);
                }
            }
            _created.Clear();
            NavMesh.RemoveAllNavMeshData();
            Time.captureDeltaTime = 0f;
            WriteReport();
        }

        private static int Layer(string name)
        {
            int layer = LayerMask.NameToLayer(name);
            Assert.GreaterOrEqual(layer, 0, name);
            return layer;
        }

        private sealed class Run
        {
            public string Clip;
            public string Route;
            public float EnvelopeStraight;
            public float EnvelopeTurning;
            public int StraightSamples;
            public int TurningSamples;
            public float Distance;
            public int Steps;
            public bool Arrived;
            public float ReachMin = float.MaxValue;
            public float ReachMax;
            public float AnimatorTime;
            public string CullingBefore;
            public string CullingAfter;
            public int ClipInfoCount;
            public bool ControllerAssigned;
            public AnimationEventSink EventSink;
        }

        private IEnumerator Walk(AvatarSource source, string clipName, AnimationClip clip, string routeName, Vector3[] route, Run run, FootSkatingProbe probe = null, float speedMS = 0f)
        {
            var floor = GameObject.CreatePrimitive(PrimitiveType.Cube);
            floor.name = "floor";
            floor.transform.position = new Vector3(0f, -0.05f, 0f);
            floor.transform.localScale = new Vector3(40f, 0.1f, 40f);
            floor.layer = Layer("Support");
            _created.Add(floor);
            var surface = floor.AddComponent<NavMeshSurface>();
            surface.agentTypeID = NavBake.AgentTypeId(HumanoidBody.AgentTypeName);
            surface.collectObjects = CollectObjects.All;
            surface.layerMask = 1 << Layer("Support");
            surface.useGeometry = NavMeshCollectGeometry.PhysicsColliders;
            surface.overrideVoxelSize = true;
            surface.voxelSize = NavBake.VoxelSizeM;
            surface.BuildNavMesh();

            var robot = new GameObject("robot:avatar");
            _created.Add(robot);
            robot.transform.SetPositionAndRotation(route[0], Quaternion.LookRotation(route[1] - route[0], Vector3.up));
            robot.layer = Layer("Robot");
            var controller = robot.AddComponent<CharacterController>();
            controller.height = HumanoidBody.Height;
            controller.radius = HumanoidBody.BodyRadius;
            controller.center = new Vector3(0f, 0.5f * HumanoidBody.Height, 0f);
            controller.stepOffset = HumanoidBody.StepOffset;
            controller.slopeLimit = HumanoidBody.SlopeLimitDeg;
            controller.skinWidth = HumanoidBody.SkinWidth;

            var model = Object.Instantiate(source.Prefab, robot.transform);
            model.name = "model";
            var sink = model.AddComponent<AnimationEventSink>();
            run.EventSink = sink;
            foreach (var t in model.GetComponentsInChildren<Transform>(true))
            {
                if (System.Array.IndexOf(source.Hidden, t.name) >= 0)
                {
                    t.gameObject.SetActive(false);
                }
            }
            // The figure's height at import scale is whatever the model has; scale it to the template's 1.8 m by its visible mesh bounds.
            Bounds? bounds = null;
            foreach (var renderer in model.GetComponentsInChildren<SkinnedMeshRenderer>(false))
            {
                if (!renderer.gameObject.activeInHierarchy || renderer.sharedMesh == null)
                {
                    continue;
                }
                if (bounds.HasValue)
                {
                    var merged = bounds.Value;
                    merged.Encapsulate(renderer.bounds);
                    bounds = merged;
                }
                else
                {
                    bounds = renderer.bounds;
                }
            }
            float scale = bounds.HasValue && bounds.Value.size.y > 0f ? HumanoidBody.Height / bounds.Value.size.y : 1f;
            model.transform.localScale = Vector3.one * scale;
            var animator = model.GetComponent<Animator>();
            if (animator == null)
            {
                animator = model.AddComponent<Animator>();
            }
            animator.avatar = source.Avatar;
            animator.applyRootMotion = false;
            run.CullingBefore = animator.cullingMode.ToString();
            var rig = HumanoidAvatarBinding.Bind(robot, animator, Layer("Limb"));
            run.CullingAfter = animator.cullingMode.ToString();

            var driver = robot.AddComponent<HumanoidDriver>();
            driver.maxSpeed = speedMS > 0f ? speedMS : source.WalkSpeedMS;
            for (int i = 1; i < route.Length; i++)
            {
                driver.route.Add(route[i]);
            }
            driver.Configure(NavBake.AgentTypeId(HumanoidBody.AgentTypeName), HumanoidBody.NavigationRadiusM);
            // The clip plays through an AnimatorController with one looping state, as the Starter Assets avatar will; the first A03 run
            // played it through a PlayableGraph and the avatar stayed in its bind pose (reach constant at 0.721 m).
            RuntimeAnimatorController animController = null;
#if UNITY_EDITOR
            var editorController = new AnimatorController { name = "avatar_walk" };
            editorController.AddLayer("Base");
            var machine = editorController.layers[0].stateMachine;
            var state = machine.AddState("walk");
            state.motion = clip;
            machine.defaultState = state;
            animController = editorController;
#endif
            Assert.IsNotNull(animController, "no controller could be made");
            animator.runtimeAnimatorController = animController;
            yield return null;
            Physics.SyncTransforms();
            var envelope = new SwingEnvelope();
            driver.Begin();
            for (run.Steps = 0; run.Steps < MaxSteps && !driver.Arrived; run.Steps++)
            {
                yield return new WaitForFixedUpdate();
                Physics.SyncTransforms();
                float reach = envelope.Sample(driver.transform, rig, driver.YawRateDegPerS);
                run.ReachMin = Mathf.Min(run.ReachMin, reach);
                run.ReachMax = Mathf.Max(run.ReachMax, reach);
                probe?.Sample(rig, animator, driver.transform, driver.Speed, StepS);
            }
            run.Clip = clipName;
            run.Route = routeName;
            run.EnvelopeStraight = envelope.StraightM;
            run.EnvelopeTurning = envelope.TurningM;
            run.StraightSamples = envelope.StraightSamples;
            run.TurningSamples = envelope.TurningSamples;
            run.Distance = driver.DistanceWalked;
            run.Arrived = driver.Arrived;
            run.AnimatorTime = animator.GetCurrentAnimatorStateInfo(0).normalizedTime;
            run.ClipInfoCount = animator.GetCurrentAnimatorClipInfo(0).Length;
            run.ControllerAssigned = animator.runtimeAnimatorController != null;
        }

        private static Vector3[] Route(float turnDeg)
        {
            // 6 m along +z, then a turn of turnDeg to the right, 6 m on.
            var start = new Vector3(-8f, 0f, -8f);
            var corner = start + new Vector3(0f, 0f, 6f);
            var end = corner + Quaternion.AngleAxis(turnDeg, Vector3.up) * Vector3.forward * 6f;
            return turnDeg == 0f ? new[] { start, start + new Vector3(0f, 0f, 12f) } : new[] { start, corner, end };
        }

        private static JsonValue Row(Run run)
        {
            float template = HumanoidBody.NavigationRadiusM;
            var row = JsonValue.NewObject()
                .Set("clip", run.Clip)
                .Set("route", run.Route)
                .Set("arrived", run.Arrived)
                .Set("steps", (long)run.Steps)
                .Set("distance_m", System.Math.Round(run.Distance, 3))
                .Set("straight_envelope_m", System.Math.Round(run.EnvelopeStraight, 4))
                .Set("turning_envelope_m", System.Math.Round(run.EnvelopeTurning, 4))
                .Set("envelope_m", System.Math.Round(System.Math.Max(run.EnvelopeStraight, run.EnvelopeTurning), 4))
                .Set("r_h_m", System.Math.Round(System.Math.Max(run.EnvelopeStraight, run.EnvelopeTurning) + SwingEnvelope.NavRadiusMarginM, 4))
                .Set("straight_samples", (long)run.StraightSamples)
                .Set("turning_samples", (long)run.TurningSamples)
                .Set("reach_min_m", System.Math.Round(run.ReachMin, 4))
                .Set("reach_max_m", System.Math.Round(run.ReachMax, 4))
                .Set("animator_normalised_time_at_end", System.Math.Round(run.AnimatorTime, 3))
                .Set("animator_culling_mode_before_binding", run.CullingBefore)
                .Set("animator_culling_mode_after_binding", run.CullingAfter)
                .Set("animator_clip_infos", (long)run.ClipInfoCount)
                .Set("animator_controller_assigned", run.ControllerAssigned)
                .Set("template_navigation_radius_m", (double)template);
            if (run.EventSink != null && run.EventSink.Footsteps + run.EventSink.Lands > 0)
            {
                // Only a clip that carries events shows these (A03's has none, so its table is unchanged).
                row.Set("animation_events_received", JsonValue.NewObject().Set("OnFootstep", (long)run.EventSink.Footsteps).Set("OnLand", (long)run.EventSink.Lands));
            }
            return row;
        }

        [UnityTest]
        public IEnumerator FootSkating_OnAStraightWalk()
        {
            var source = Source();
            Assert.IsNotNull(source.Prefab, $"{source.Name}: no model");
            Assert.IsNotNull(source.Avatar, $"{source.Name}: no avatar");
            Assert.IsTrue(source.Avatar.isHuman, $"{source.Name}: the avatar is not a Mecanim humanoid");
            Assert.IsNotEmpty(source.WalkClips, $"{source.Name}: no walk clip");
            SkatingReport["source"] = JsonValue.From(source.Name);
            SkatingReport["model"] = JsonValue.From(source.ModelPath);
            SkatingReport["notes"] = source.Notes;
            SkatingReport["rule"] = JsonValue.From("DM4a skating = share of steps with a foot's horizontal speed > 0.5 m/s while its sole is within 0.05 m of its resting height; T9 asks for < 10 percent on a straight walk (05 s4, s10)");
            var rows = JsonValue.NewArray();
            SkatingReport["clips"] = rows;
            foreach (var pair in source.WalkClips)
            {
                var run = new Run();
                var probe = new FootSkatingProbe();
                yield return Walk(source, pair.Key, pair.Value, "straight", Route(0f), run, probe);
                Assert.IsTrue(run.Arrived, $"{pair.Key}: did not arrive in 30 s");
                rows.Add(probe.Summary(pair.Key, pair.Value, source.WalkSpeedMS));
                SkatingTraces[$"{source.Name.ToLowerInvariant()}_skating_{pair.Key}.csv"] = probe.TraceCsv();
                TearDown();
                SetUp();
            }
            foreach (var extra in source.SkatingExtras)
            {
                var run = new Run();
                var probe = new FootSkatingProbe();
                float speed = extra.Value.Value;
                yield return Walk(source, extra.Key, extra.Value.Key, "straight", Route(0f), run, probe, speed);
                Assert.IsTrue(run.Arrived, $"{extra.Key}: did not arrive in 30 s");
                rows.Add(probe.Summary(extra.Key, extra.Value.Key, speed));
                SkatingTraces[$"{source.Name.ToLowerInvariant()}_skating_{extra.Key}.csv"] = probe.TraceCsv();
                TearDown();
                SetUp();
            }
        }

        /// <summary>
        /// D7's premise (05 section 9.2): in a hairpin the turning animation's hand sweeps beyond r_h by 0.05 to 0.10 m (an estimate "measured at T9", which measured straight walking and turns up to 90 degrees). This walks the
        /// same route family with a 180 degree turn (out 6 m, back 6 m along the same line) and reports the lateral forearm and hand envelope in the turn and in the straight parts next to the r_h that the 90 degree
        /// routes gave. It is a diagnostic of its own: its report is <c>*_hairpin.json</c>, and the radius test, its report and the r_h of the contract are not touched by it.
        /// </summary>
        [UnityTest]
        public IEnumerator WalkClips_OnAHairpinTurnOf180Degrees()
        {
            var source = Source();
            Assert.IsNotNull(source.Prefab, $"{source.Name}: no model");
            Assert.IsTrue(source.Avatar != null && source.Avatar.isHuman, $"{source.Name}: no humanoid avatar");
            Assert.IsNotEmpty(source.WalkClips, $"{source.Name}: no walk clip");
            HairpinReport["source"] = JsonValue.From(source.Name);
            HairpinReport["walk_speed_m_s"] = JsonValue.From(System.Math.Round(source.WalkSpeedMS, 4));
            var rows = JsonValue.NewArray();
            HairpinReport["runs"] = rows;
            var problems = new List<string>();
            foreach (var pair in source.WalkClips)
            {
                var run = new Run();
                yield return Walk(source, pair.Key, pair.Value, "turn_180", Route(180f), run);
                rows.Add(Row(run));
                if (!run.Arrived)
                {
                    problems.Add($"{pair.Key} turn_180: did not arrive in 30 s");
                }
                if (run.TurningSamples == 0)
                {
                    problems.Add($"{pair.Key} turn_180: no sample of the turn (the yaw-rate rule never fired)");
                }
                TearDown();
                SetUp();
            }
            HairpinReport["rule"] = JsonValue.From("the same envelope as the radius test (lateral forearm and hand reach at the template height) on a 180 degree turn; r_h of the contract = the worst of the straight, 45 and 90 degree routes + 0.05 m");
            Assert.IsEmpty(problems, string.Join("\n", problems));
        }

        [UnityTest]
        public IEnumerator WalkClips_OnStraightRoutesAndTurnsUpTo90Degrees()
        {
            var source = Source();
            Assert.IsNotNull(source.Prefab, $"{source.Name}: no model");
            Assert.IsNotNull(source.Avatar, $"{source.Name}: no avatar");
            Assert.IsTrue(source.Avatar.isHuman, $"{source.Name}: the avatar is not a Mecanim humanoid");
            Assert.IsNotEmpty(source.WalkClips, $"{source.Name}: no walk clip");
            Report["source"] = JsonValue.From(source.Name);
            Report["model"] = JsonValue.From(source.ModelPath);
            Report["walk_speed_m_s"] = JsonValue.From(System.Math.Round(source.WalkSpeedMS, 4));
            Report["notes"] = source.Notes;
            var rows = JsonValue.NewArray();
            Report["runs"] = rows;
            var problems = new List<string>();
            double worst = 0;
            foreach (var pair in source.WalkClips)
            {
                foreach (float turn in new[] { 0f, 45f, 90f })
                {
                    var run = new Run();
                    yield return Walk(source, pair.Key, pair.Value, turn == 0f ? "straight" : $"turn_{turn:0}", Route(turn), run);
                    rows.Add(Row(run));
                    worst = System.Math.Max(worst, System.Math.Max(run.EnvelopeStraight, run.EnvelopeTurning) + SwingEnvelope.NavRadiusMarginM);
                    // Collected, not asserted at once: the table is the result, and one bad run must not hide the others.
                    // The clips swing the arms mostly fore and aft, so the lateral reach varies by millimetres (6 mm on A03's Walking_B): the
                    // animator having looped is the test that the clip plays, the reach range that the pose follows it.
                    if (run.ReachMax - run.ReachMin <= 0.003f || run.AnimatorTime <= 1f)
                    {
                        problems.Add($"{pair.Key} {run.Route}: the clip did not play (reach {run.ReachMin} to {run.ReachMax}, normalised time {run.AnimatorTime})");
                    }
                    if (!run.Arrived)
                    {
                        problems.Add($"{pair.Key} {run.Route}: did not arrive in 30 s");
                    }
                    TearDown();
                    SetUp();
                }
            }
            Report["worst_r_h_m"] = JsonValue.From(System.Math.Round(worst, 4));
            Report["rule"] = JsonValue.From("r_h = lateral forearm and hand envelope at the template height (1.8 m) + 0.05 m; trigger 0.50 m (05 s4.2)");
            Assert.IsEmpty(problems, string.Join("\n", problems));
        }

        private void WriteReport()
        {
            string outDir = null;
            var args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == "-sceneLabOut")
                {
                    outDir = args[i + 1];
                }
            }
            if (string.IsNullOrEmpty(outDir))
            {
                return;
            }
            WriteOne(outDir, Report, "turns", "turns");
            WriteOne(outDir, SkatingReport, "foot skating", "skating");
            WriteOne(outDir, HairpinReport, "hairpin", "hairpin");
            foreach (var trace in SkatingTraces)
            {
                Directory.CreateDirectory(outDir);
                File.WriteAllText(Path.Combine(outDir, trace.Key), trace.Value, new UTF8Encoding(false));
            }
        }

        private static void WriteOne(string outDir, Dictionary<string, JsonValue> report, string label, string suffix)
        {
            if (report.Count == 0)
            {
                return;
            }
            string name = report.TryGetValue("source", out var source) ? source.AsString.ToLowerInvariant() : "avatar";
            var json = JsonValue.NewObject().Set("schema_version", "1.0").Set("item", $"S3-B26 {name} {label}");
            foreach (var entry in report)
            {
                json.Set(entry.Key, entry.Value);
            }
            Directory.CreateDirectory(outDir);
            File.WriteAllText(Path.Combine(outDir, name + "_" + suffix + ".json"), json.ToPrettyString(), new UTF8Encoding(false));
        }
    }

    /// <summary>A03, the admitted CC0 fallback: committed in the template.</summary>
    public sealed class A03TurnTests : AvatarTurnTestsBase
    {
        private const string ModelPath = "Assets/SceneLabV2/Catalogue/A03/Rogue.fbx";

        protected override AvatarSource Source()
        {
            var source = new AvatarSource
            {
                Name = "A03",
                ModelPath = ModelPath,
                Hidden = new[] { "Knife", "Knife_Offhand", "1H_Crossbow", "2H_Crossbow", "Throwable", "Rogue_Cape" },
                WalkSpeedMS = 1.2f,
            };
#if UNITY_EDITOR
            source.Prefab = AssetDatabase.LoadAssetAtPath<GameObject>(ModelPath);
            var clips = new Dictionary<string, AnimationClip>();
            foreach (var asset in AssetDatabase.LoadAllAssetsAtPath(ModelPath))
            {
                if (asset is Avatar a)
                {
                    source.Avatar = a;
                }
                else if (asset is AnimationClip clip && !clip.name.StartsWith("__preview__"))
                {
                    clips[clip.name] = clip;
                }
            }
            foreach (string name in new[] { "Walking_A", "Walking_B", "Walking_C" })
            {
                Assert.IsTrue(clips.ContainsKey(name), name);
                source.WalkClips.Add(new KeyValuePair<string, AnimationClip>(name, clips[name]));
            }
#endif
            Assert.IsNotNull(source.Prefab, $"{ModelPath} is not imported");
            return source;
        }
    }

    /// <summary>
    /// A02, Unity Starter Assets Third Person: staged into the workspace under Assets/SceneLabV2/Catalogue/A02 by the runner (never committed).
    /// Nothing here names a file of the package: the armature is the skinned model that defines its own humanoid Avatar (then the one with the most triangles), the walk clip and the speed come
    /// from the controller's blend tree (the child whose motion is named Walk, its threshold being the speed at which the controller plays it),
    /// and without a controller every clip named walk is measured at the A03 speed. What was found is in the report's notes.
    /// </summary>
    public sealed class A02TurnTests : AvatarTurnTestsBase
    {
        public const string Root = "Assets/SceneLabV2/Catalogue/A02";

        protected override AvatarSource Source()
        {
            var source = new AvatarSource { Name = "A02" };
#if UNITY_EDITOR
            Assert.IsTrue(AssetDatabase.IsValidFolder(Root),
                $"A02 is not staged at {Root}: run the measurement through scripts/unity_v2_playmode.py --stage with the operator's copy under /data/scenelab-assets/admitted/unity-starter-assets-thirdperson/");
            var notes = source.Notes;
            string modelPath = null;
            int bestTriangles = -1;
            bool bestDefinesAvatar = false;
            var candidateList = JsonValue.NewArray();
            foreach (string guid in AssetDatabase.FindAssets("t:Model", new[] { Root }))
            {
                string path = AssetDatabase.GUIDToAssetPath(guid);
                var go = AssetDatabase.LoadAssetAtPath<GameObject>(path);
                int triangles = 0;
                var meshes = go == null ? new SkinnedMeshRenderer[0] : go.GetComponentsInChildren<SkinnedMeshRenderer>(true);
                foreach (var mesh in meshes)
                {
                    // index counts, not mesh.triangles: a model's meshes are not readable in PlayMode (the first dry run logged an error)
                    for (int sub = 0; mesh.sharedMesh != null && sub < mesh.sharedMesh.subMeshCount; sub++)
                    {
                        triangles += (int)(mesh.sharedMesh.GetIndexCount(sub) / 3);
                    }
                }
                if (meshes.Length == 0)
                {
                    continue;
                }
                // The armature is the skinned model that defines its own humanoid Avatar (a model of clips, with the mannequin's mesh in it, copies another
                // model's), then the one with the most triangles.
                var modelImporter = AssetImporter.GetAtPath(path) as ModelImporter;
                bool definesAvatar = modelImporter != null && modelImporter.animationType == ModelImporterAnimationType.Human
                    && modelImporter.avatarSetup == ModelImporterAvatarSetup.CreateFromThisModel;
                candidateList.Add(JsonValue.NewObject().Set("path", path).Set("triangles", (long)triangles).Set("defines_avatar", definesAvatar));
                bool better = modelPath == null || (definesAvatar && !bestDefinesAvatar) || (definesAvatar == bestDefinesAvatar && triangles > bestTriangles);
                if (better)
                {
                    bestTriangles = triangles;
                    bestDefinesAvatar = definesAvatar;
                    modelPath = path;
                }
            }
            notes.Set("skinned_models", candidateList);
            Assert.IsNotNull(modelPath, $"no skinned model under {Root}");
            source.ModelPath = modelPath;
            notes.Set("armature_triangles", (long)bestTriangles);
            var importer = AssetImporter.GetAtPath(modelPath) as ModelImporter;
            notes.Set("importer_animation_type", importer.animationType.ToString());
            if (importer.animationType != ModelImporterAnimationType.Human)
            {
                // The package's .meta should already say Humanoid; if it was staged without it, say so and make the model one.
                importer.animationType = ModelImporterAnimationType.Human;
                importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
                importer.SaveAndReimport();
                notes.Set("importer_made_humanoid_by_the_test", true);
            }
            source.Prefab = AssetDatabase.LoadAssetAtPath<GameObject>(modelPath);
            foreach (var asset in AssetDatabase.LoadAllAssetsAtPath(modelPath))
            {
                if (asset is Avatar a)
                {
                    source.Avatar = a;
                }
            }
            if (source.Avatar == null)
            {
                // an Avatar may sit in another asset (an .asset or another model) of the package
                foreach (string guid in AssetDatabase.FindAssets("t:Avatar", new[] { Root }))
                {
                    source.Avatar = AssetDatabase.LoadAssetAtPath<Avatar>(AssetDatabase.GUIDToAssetPath(guid));
                    break;
                }
            }
            var all = new List<AnimationClip>();
            foreach (string guid in AssetDatabase.FindAssets("t:AnimationClip", new[] { Root }))
            {
                foreach (var asset in AssetDatabase.LoadAllAssetsAtPath(AssetDatabase.GUIDToAssetPath(guid)))
                {
                    if (asset is AnimationClip clip && !clip.name.StartsWith("__preview__") && !all.Contains(clip))
                    {
                        all.Add(clip);
                    }
                }
            }
            var clipNames = JsonValue.NewArray();
            all.Sort((x, y) => string.CompareOrdinal(x.name, y.name));
            foreach (var clip in all)
            {
                clipNames.Add(JsonValue.From(clip.name));
            }
            notes.Set("clips", clipNames);

            // The controller: its blend tree gives the walk clip and the speed it is played at.
            AnimatorController chosen = null;
            foreach (string guid in AssetDatabase.FindAssets("t:AnimatorController", new[] { Root }))
            {
                var candidate = AssetDatabase.LoadAssetAtPath<AnimatorController>(AssetDatabase.GUIDToAssetPath(guid));
                if (candidate != null && (chosen == null || candidate.name.ToLowerInvariant().Contains("walk")))
                {
                    chosen = candidate;
                }
            }
            AnimationClip walk = null;
            if (chosen != null)
            {
                notes.Set("controller", chosen.name);
                // Every blend tree of the controller is listed; the locomotion tree is the one in the state named like walk (Starter Assets: "Idle Walk Run Blend"),
                // else one with both an idle-like and a run-like child. A landing tree has a walk-like child too (a walk landing), which is not the clip to measure.
                var allTrees = JsonValue.NewArray();
                BlendTree bestTree = null;
                string bestState = null;
                int bestRank = int.MaxValue;
                foreach (var layer in chosen.layers)
                {
                    foreach (var state in layer.stateMachine.states)
                    {
                        var tree = state.state.motion as BlendTree;
                        if (tree == null)
                        {
                            continue;
                        }
                        var children = JsonValue.NewArray();
                        bool idle = false;
                        bool run = false;
                        foreach (var child in tree.children)
                        {
                            string name = child.motion == null ? "" : child.motion.name;
                            children.Add(JsonValue.NewObject().Set("motion", name).Set("threshold", System.Math.Round((double)child.threshold, 4)));
                            idle |= name.ToLowerInvariant().Contains("idle");
                            run |= name.ToLowerInvariant().Contains("run");
                        }
                        allTrees.Add(JsonValue.NewObject().Set("state", state.state.name).Set("parameter", tree.blendParameter).Set("children", children));
                        int rank = state.state.name.ToLowerInvariant().Contains("walk") ? 0 : idle && run ? 1 : 2;
                        if (rank < bestRank)
                        {
                            bestRank = rank;
                            bestTree = tree;
                            bestState = state.state.name;
                        }
                    }
                }
                notes.Set("blend_trees", allTrees);
                if (bestTree != null)
                {
                    notes.Set("locomotion_state", bestState);
                    notes.Set("blend_parameter", bestTree.blendParameter);
                    foreach (var child in bestTree.children)
                    {
                        string lower = child.motion == null ? "" : child.motion.name.ToLowerInvariant();
                        if (walk == null && child.motion is AnimationClip candidate && lower.Contains("walk")
                            && !lower.Contains("land") && !lower.Contains("jump") && !lower.Contains("turn") && !lower.Contains("start") && !lower.Contains("stop"))
                        {
                            walk = candidate;
                            if (bestTree.blendParameter.ToLowerInvariant().Contains("speed"))
                            {
                                source.WalkSpeedMS = child.threshold;
                                notes.Set("walk_speed_from", "the locomotion blend tree's threshold of the walk clip");
                            }
                        }
                        else if (child.motion is AnimationClip runClip && lower.Contains("run") && !lower.Contains("land") && !lower.Contains("jump") && !lower.Contains("turn")
                            && !lower.Contains("start") && !lower.Contains("stop") && bestTree.blendParameter.ToLowerInvariant().Contains("speed") && source.SkatingExtras.Count == 0)
                        {
                            source.SkatingExtras.Add(new KeyValuePair<string, KeyValuePair<AnimationClip, float>>(runClip.name, new KeyValuePair<AnimationClip, float>(runClip, child.threshold)));
                            notes.Set("run_clip_for_skating", runClip.name);
                            notes.Set("run_speed_m_s_from_the_tree", System.Math.Round((double)child.threshold, 4));
                        }
                    }
                }
            }
            if (walk != null)
            {
                source.WalkClips.Add(new KeyValuePair<string, AnimationClip>(walk.name, walk));
                var events = JsonValue.NewArray();
                foreach (var animationEvent in walk.events)
                {
                    events.Add(JsonValue.NewObject().Set("function", animationEvent.functionName).Set("time_s", System.Math.Round((double)animationEvent.time, 4)));
                }
                notes.Set("walk_clip_events", events);
                notes.Set("walk_clip_length_s", System.Math.Round((double)walk.length, 4));
            }
            else
            {
                foreach (var clip in all)
                {
                    string lower = clip.name.ToLowerInvariant();
                    if (lower.Contains("walk") && !lower.Contains("turn") && !lower.Contains("start") && !lower.Contains("stop") && !lower.Contains("land") && !lower.Contains("jump"))
                    {
                        source.WalkClips.Add(new KeyValuePair<string, AnimationClip>(clip.name, clip));
                    }
                }
                notes.Set("walk_speed_from", "the A03 walk speed (no locomotion blend tree found)");
            }
            notes.Set("avatar_found", source.Avatar != null);
            notes.Set("avatar_is_human", source.Avatar != null && source.Avatar.isHuman);
            notes.Set("height_scale_note", "the figure is scaled to the template's 1.8 m by its visible skinned mesh bounds");
#endif
            return source;
        }
    }
}
