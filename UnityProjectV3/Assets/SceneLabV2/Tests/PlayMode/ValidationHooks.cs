// Validation-only hooks of the apartment validation (S3-B33). They live in the PlayMode test assembly and nowhere else: not in the runtime, not in the spec, not in telemetry v2.
//
// Two things the validation needs that telemetry v2 does not carry:
//
//  * The feet side file. DM4a (05 section 10, the foot-skating ratio) needs the toe bones' horizontal position, and the telemetry has the feet's HEIGHTS only (foot_l_y and foot_r_y are the
//    capsule's sole, not the toe bone). FeetRecorder writes, per physics step and per humanoid whose avatar has toe bones, the toe bones' world positions under the column names the telemetry's
//    contract will get (toe_l_x, toe_l_y, toe_l_z, toe_r_x, toe_r_y, toe_r_z), with the telemetry's own floor_l_y and floor_r_y, speed_m_s, step and t of the same row. It samples in the runner's
//    OnStep, the moment the row of the step is complete: the same instant, and the same bones, as the T9 diagnostic's traces (FootSkating_OnAStraightWalk). The file is a side file of the
//    validation (seed_<n>/validation_feet/<robot>.csv); scripts/stage3_foot_skating.py computes DM4a from it offline.
//
//  * Fault injections that the spec cannot express (05 section 9.2: D1, D5, D8, D17 are "fixture-injected"). The environment variable SCENELAB_INJECT names one; the scene and the spec are
//    untouched, and the injection is written to injection.json next to the episode so that a run says what was done to it.
//      d8   the humanoid walks at 1.6 times its clip's speed with the blend pinned: the agent's speed becomes 1.6 x the spec's, and the Animator's Speed parameter is held at the spec's
//           speed (the walk clip's own), so the feet are carried over the ground faster than the clip moves them.
//      d5:<object id>   that object is left out of the NavMesh bake: its layer becomes NavIgnored (outside every surface's layer mask, still a physical collider) and every NavMeshSurface of the
//           scene is rebuilt, so the planned path no longer avoids it. The injection records the NavMesh's vertex count before and after.
//      d1, d1:<robot id>   the robot's shadow switched off (DM1a's validation): every renderer of every robot (or of the named one) gets ShadowCastingMode.Off; the robot still draws, and its
//           shadow proxy (EpisodeCapture) still has footprints, so DM1a reads the shadow's absence. The injection records each renderer's mode before.
//      d17:<x>,<z>[,<sx>,<sy>,<sz>]   an invisible shadows-only proxy (DM1b's validation): a box (1.0 x 1.5 x 1.0 m unless sized) standing on the floor at (x, z), drawn only into the shadow
//           map (ShadowCastingMode.ShadowsOnly), with no collider and no spec entry, so it casts a shadow that no caster in the footprint set explains (a ghost).

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using SceneLab.V2.Episode;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Scene;
using Unity.AI.Navigation;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.Rendering;

namespace SceneLab.V2.PlayModeTests
{
    internal static class ValidationHooks
    {
        public const string InjectVariable = "SCENELAB_INJECT";
        public const string D8 = "d8";
        public const float D8SpeedFactor = 1.6f;
        public const string D5Prefix = "d5:";
        public const string D1 = "d1";
        public const string D1Prefix = "d1:";
        public const string D17Prefix = "d17:";
        public static readonly Vector3 D17SizeM = new Vector3(1.0f, 1.5f, 1.0f);

        public static string Injection => Environment.GetEnvironmentVariable(InjectVariable) ?? string.Empty;

        /// <summary>
        /// SCENELAB_REPLAY_DUMP=1: Episode_ReplaysAreIdentical writes each replay's episode to replay_dump/run_<k>/ before it
        /// compares them, so a failing comparison leaves the tables to diff (a diagnosis switch; off in every job).
        /// </summary>
        public const string ReplayDumpVariable = "SCENELAB_REPLAY_DUMP";

        public static bool ReplayDump => Environment.GetEnvironmentVariable(ReplayDumpVariable) == "1";

        /// <summary>Applies the injection the job names (none: nothing) to the loaded scene; returns what was done, for injection.json.</summary>
        public static string Inject(GameObject sceneRoot, string injection)
        {
            switch (injection)
            {
                case "":
                    return null;
                case D8:
                    return InjectD8(sceneRoot);
                case D1:
                    return InjectD1(sceneRoot, null);
                default:
                    if (injection.StartsWith(D5Prefix, StringComparison.Ordinal))
                    {
                        return InjectD5(sceneRoot, injection.Substring(D5Prefix.Length));
                    }
                    if (injection.StartsWith(D1Prefix, StringComparison.Ordinal))
                    {
                        return InjectD1(sceneRoot, injection.Substring(D1Prefix.Length));
                    }
                    if (injection.StartsWith(D17Prefix, StringComparison.Ordinal))
                    {
                        return InjectD17(sceneRoot, injection.Substring(D17Prefix.Length));
                    }
                    throw new ArgumentException($"{InjectVariable}={injection}: an unknown injection (known: {D8}, {D5Prefix}<object id>, {D1}, {D1Prefix}<robot id>, {D17Prefix}<x>,<z>[,<sx>,<sy>,<sz>])");
            }
        }

        private static string InjectD8(GameObject sceneRoot)
        {
            var applied = new StringBuilder();
            foreach (var driver in sceneRoot.GetComponentsInChildren<HumanoidDriver>(true))
            {
                float clipSpeed = driver.maxSpeed;
                driver.maxSpeed = clipSpeed * D8SpeedFactor;
                var agent = driver.GetComponent<NavMeshAgent>();
                if (agent != null)
                {
                    agent.speed = driver.maxSpeed;
                }
                var pin = driver.gameObject.AddComponent<D8BlendPin>();
                pin.pinnedSpeed = clipSpeed;
                string id = driver.GetComponent<SceneEntity>()?.entityId ?? driver.name;
                applied.Append(applied.Length == 0 ? "" : ",")
                    .Append(HumanoidJson(id, clipSpeed, driver.maxSpeed));
            }
            if (applied.Length == 0)
            {
                throw new InvalidOperationException("the d8 injection found no humanoid in the scene");
            }
            return "{\"injection\":\"d8\",\"humanoids\":[" + applied + "]}";
        }

        private static string InjectD5(GameObject sceneRoot, string objectId)
        {
            SceneEntity target = null;
            foreach (var entity in sceneRoot.GetComponentsInChildren<SceneEntity>(true))
            {
                if (entity.collection == "objects" && entity.entityId == objectId)
                {
                    target = entity;
                    break;
                }
            }
            if (target == null)
            {
                throw new InvalidOperationException($"the d5 injection found no object '{objectId}' in the scene");
            }
            int before = NavMesh.CalculateTriangulation().vertices.Length;
            int fromLayer = target.gameObject.layer;
            int toLayer = SceneLayers.Index(SceneLayers.NavIgnored);
            foreach (var transform in target.GetComponentsInChildren<Transform>(true))
            {
                transform.gameObject.layer = toLayer;
            }
            int surfaces = 0;
            foreach (var surface in sceneRoot.GetComponents<NavMeshSurface>())
            {
                surface.BuildNavMesh();
                surfaces++;
            }
            int after = NavMesh.CalculateTriangulation().vertices.Length;
            return string.Format(CultureInfo.InvariantCulture,
                "{{\"injection\":\"d5\",\"object\":\"{0}\",\"layer_before\":\"{1}\",\"layer_after\":\"{2}\",\"navmesh_surfaces_rebuilt\":{3},\"navmesh_vertices_before\":{4},\"navmesh_vertices_after\":{5}}}",
                objectId, LayerMask.LayerToName(fromLayer), LayerMask.LayerToName(toLayer), surfaces, before, after);
        }

        private static string InjectD1(GameObject sceneRoot, string robotId)
        {
            var applied = new StringBuilder();
            int robots = 0;
            foreach (var entity in sceneRoot.GetComponentsInChildren<SceneEntity>(true))
            {
                if (entity.collection != "robots" || (robotId != null && entity.entityId != robotId))
                {
                    continue;
                }
                robots++;
                foreach (var renderer in entity.GetComponentsInChildren<Renderer>(true))
                {
                    applied.Append(applied.Length == 0 ? "" : ",")
                        .Append(string.Format(CultureInfo.InvariantCulture, "{{\"robot\":\"{0}\",\"renderer\":\"{1}\",\"mode_before\":\"{2}\"}}", entity.entityId, renderer.name, renderer.shadowCastingMode));
                    renderer.shadowCastingMode = ShadowCastingMode.Off;
                }
            }
            if (robots == 0 || applied.Length == 0)
            {
                throw new InvalidOperationException($"the d1 injection found no robot renderer{(robotId != null ? $" of '{robotId}'" : "")} in the scene");
            }
            return "{\"injection\":\"d1\",\"robots\":" + robots.ToString(CultureInfo.InvariantCulture) + ",\"renderers\":[" + applied + "]}";
        }

        private static string InjectD17(GameObject sceneRoot, string where)
        {
            string[] parts = where.Split(',');
            var values = new float[parts.Length];
            bool parsed = parts.Length == 2 || parts.Length == 5;
            for (int i = 0; parsed && i < parts.Length; i++)
            {
                parsed = float.TryParse(parts[i], NumberStyles.Float, CultureInfo.InvariantCulture, out values[i]) && (i < 2 || values[i] > 0f);
            }
            if (!parsed)
            {
                throw new ArgumentException($"{InjectVariable}={D17Prefix}{where}: expected {D17Prefix}<x>,<z> or {D17Prefix}<x>,<z>,<sx>,<sy>,<sz> in metres");
            }
            float x = values[0], z = values[1];
            Vector3 size = parts.Length == 5 ? new Vector3(values[2], values[3], values[4]) : D17SizeM;
            var ghost = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ghost.name = "validation:d17-ghost";
            UnityEngine.Object.DestroyImmediate(ghost.GetComponent<Collider>());
            ghost.transform.SetParent(sceneRoot.transform, false);
            ghost.transform.position = new Vector3(x, 0.5f * size.y, z);
            ghost.transform.localScale = size;
            var renderer = ghost.GetComponent<MeshRenderer>();
            renderer.sharedMaterial = new Material(Shader.Find("Universal Render Pipeline/Lit")) { name = "validation_d17_ghost" };
            renderer.shadowCastingMode = ShadowCastingMode.ShadowsOnly;
            renderer.receiveShadows = false;
            return string.Format(CultureInfo.InvariantCulture,
                "{{\"injection\":\"d17\",\"center\":[{0:R},{1:R},{2:R}],\"size_m\":[{3:R},{4:R},{5:R}],\"shadow_casting_mode\":\"ShadowsOnly\",\"collider\":false}}",
                x, 0.5f * size.y, z, size.x, size.y, size.z);
        }

        private static string HumanoidJson(string id, float clipSpeed, float driveSpeed)
        {
            return string.Format(CultureInfo.InvariantCulture,
                "{{\"robot\":\"{0}\",\"clip_speed_m_s\":{1:R},\"agent_speed_m_s\":{2:R},\"animator_speed_parameter_pinned_at\":{1:R}}}", id, clipSpeed, driveSpeed);
        }

        public static void WriteInjection(string outDir, string description)
        {
            if (string.IsNullOrEmpty(outDir) || description == null)
            {
                return;
            }
            Directory.CreateDirectory(outDir);
            File.WriteAllText(Path.Combine(outDir, "injection.json"), description + "\n");
        }
    }

    /// <summary>
    /// Holds the Animator's Speed parameter at the clip's own speed. It runs after the humanoid driver's FixedUpdate (which sets Speed from the distance moved), and the Animator evaluates after
    /// every FixedUpdate in AnimatorUpdateMode.Fixed, so the blend tree sees the pinned value.
    /// </summary>
    [DefaultExecutionOrder(1000)]
    internal sealed class D8BlendPin : MonoBehaviour
    {
        public float pinnedSpeed;
        private Animator _animator;

        private void FixedUpdate()
        {
            if (_animator == null)
            {
                _animator = GetComponentInChildren<Animator>();
            }
            if (_animator != null && _animator.runtimeAnimatorController != null)
            {
                _animator.SetFloat(HumanoidDriver.SpeedParameter, pinnedSpeed);
            }
        }
    }

    /// <summary>The toe bones' positions per step for every humanoid whose avatar has them (the placeholder rig has none, and writes no file).</summary>
    internal sealed class FeetRecorder
    {
        public const string Header = "step,t,speed_m_s,toe_l_x,toe_l_y,toe_l_z,toe_r_x,toe_r_y,toe_r_z,floor_l_y,floor_r_y\n";

        private sealed class Feet
        {
            public string RobotId;
            public Transform ToeL;
            public Transform ToeR;
            public readonly StringBuilder Csv = new StringBuilder(Header);
        }

        private readonly List<Feet> _feet = new List<Feet>();
        private readonly EpisodeResult _result;

        public FeetRecorder(GameObject sceneRoot, EpisodeResult result)
        {
            _result = result;
            foreach (var driver in sceneRoot.GetComponentsInChildren<HumanoidDriver>(true))
            {
                var animator = driver.GetComponentInChildren<Animator>();
                if (animator == null || animator.avatar == null || !animator.avatar.isHuman)
                {
                    continue;
                }
                var left = animator.GetBoneTransform(HumanBodyBones.LeftToes);
                var right = animator.GetBoneTransform(HumanBodyBones.RightToes);
                if (left == null || right == null)
                {
                    continue;
                }
                string id = driver.GetComponent<SceneEntity>()?.entityId ?? driver.name;
                _feet.Add(new Feet { RobotId = id, ToeL = left, ToeR = right });
            }
        }

        public int Robots => _feet.Count;

        /// <summary>Called from EpisodeOptions.OnStep: the row of this step is the last one in each robot's table.</summary>
        public void Sample(int step)
        {
            foreach (var feet in _feet)
            {
                if (!_result.Tables.TryGetValue(feet.RobotId, out var table) || table.RowCount == 0)
                {
                    continue;
                }
                var row = table.Rows[table.RowCount - 1];
                Vector3 l = feet.ToeL.position;
                Vector3 r = feet.ToeR.position;
                feet.Csv.Append(step.ToString(CultureInfo.InvariantCulture)).Append(',')
                    .Append(row.Cell(TelemetryColumns.T)).Append(',')
                    .Append(row.Cell(TelemetryColumns.SpeedMS)).Append(',')
                    .Append(R(l.x)).Append(',').Append(R(l.y)).Append(',').Append(R(l.z)).Append(',')
                    .Append(R(r.x)).Append(',').Append(R(r.y)).Append(',').Append(R(r.z)).Append(',')
                    .Append(row.Cell(TelemetryColumns.FloorLY)).Append(',')
                    .Append(row.Cell(TelemetryColumns.FloorRY)).Append('\n');
            }
        }

        private static string R(float value) => value.ToString("R", CultureInfo.InvariantCulture);

        public void WriteTo(string outDir)
        {
            if (string.IsNullOrEmpty(outDir) || _feet.Count == 0)
            {
                return;
            }
            string dir = Path.Combine(outDir, "validation_feet");
            Directory.CreateDirectory(dir);
            foreach (var feet in _feet)
            {
                File.WriteAllText(Path.Combine(dir, feet.RobotId + ".csv"), feet.Csv.ToString());
            }
        }
    }
}
