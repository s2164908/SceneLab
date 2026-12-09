// Diagnostic sweep of the doorway the humanoid placeholder must pass (S3-B26).
//
// The doorway test (HumanoidPlaceholderTests) builds a door of max(1.0, 2 r_h + 0.10) m in a 0.02 m
// shared wall and walks the humanoid through it. Its first runs found no complete path: the agent stood at
// the door plane with PathPartial. The first sweep (artifacts/humanoid-doorway-sweep-r1) answered the
// candidate causes at once and found that the bake had used an agent radius of 0.5 m, not r_h: the
// settings made with NavMesh.CreateSettings() are copies and never reach the NavMeshSurface. Since then
// every variant bakes the humanoid agent type of ProjectSettings/NavMeshAreas.asset (r_h, 1.8 m), and
// the sweep stands as the regression map of door width against voxel size.
// For each variant the sweep builds the same two-room scene, bakes, and logs
//   - the NavMesh itself: triangles, area, and the width of the walkable strip across the planes
//     x = 3.9, 4.0 and 4.1 (the door plane is x = 4), from NavMesh.CalculateTriangulation;
//   - path queries: start to goal, and straight through the door (3.6, 2) to (4.4, 2);
//   - a real walk of the humanoid driver (the doorway test's route) with limb clearance.
// Variants: a grid of door width x voxel size (with and without the lintel), a thick-jamb grid, and
// one-factor variations around the rule's door (thickness of the jambs, lintel and agent height,
// area modifier, minimum region area, tile size, bake radius, physics sync before the bake).
// Nothing here asserts a result; the rows are the evidence. Rows are appended to
// -sceneLabOut/doorway_sweep.jsonl as they finish, and doorway_sweep.json holds all of them.

using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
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
using Debug = UnityEngine.Debug;
using Object = UnityEngine.Object;

namespace SceneLab.V2.DiagnosticTests
{
    public sealed class DoorwaySweepTests
    {
        private const float StepS = 0.02f;
        private const int MaxSteps = 700;
        private const float WallHeightM = 2.6f;

        private static readonly float[] Voxels = { 0.0125f, 0.02f, 0.025f, 0.0375f, 0.05f };
        private static readonly float[] Doors = { 0.90f, 0.95f, 1.00f, 1.05f, 1.10f, 1.20f, 1.30f, 1.50f };

        private sealed class Variant
        {
            public string Group;
            public string Name;
            public float Door = 1.0f;
            public float Voxel = NavBake.VoxelSizeM;
            public float JambM = 0.02f;
            public bool Lintel = true;
            public float LintelBottomM = 2.10f;
            public bool Modifier = true;
            public float MinRegionArea = -1f;
            public int TileSize;
            public bool SyncBeforeBake;
            public bool NoPartition;
            public bool Dump;

            public Variant Copy(string name)
            {
                var copy = (Variant)MemberwiseClone();
                copy.Name = name;
                return copy;
            }
        }

        private readonly List<GameObject> _created = new List<GameObject>();
        private readonly List<string> _logs = new List<string>();

        private void OnLog(string message, string stack, LogType type)
        {
            if (type != LogType.Log && _logs.Count < 8)
            {
                _logs.Add(type + ": " + (message.Length > 200 ? message.Substring(0, 200) : message));
            }
        }

        private static int Layer(string name)
        {
            int layer = LayerMask.NameToLayer(name);
            Assert.GreaterOrEqual(layer, 0, $"the template has no layer {name}");
            return layer;
        }

        private GameObject Box(string name, Vector3 centre, Vector3 size, string layer, Transform parent)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Cube);
            go.name = name;
            go.transform.position = centre;
            go.transform.localScale = size;
            go.layer = Layer(layer);
            go.transform.SetParent(parent, true);
            _created.Add(go);
            return go;
        }

        private void Wall(string name, Vector3 centre, Vector3 size, Transform parent, bool modifier)
        {
            var wall = Box(name, centre, size, "Shell", parent);
            if (modifier)
            {
                var m = wall.AddComponent<NavMeshModifier>();
                m.overrideArea = true;
                m.area = 1;
            }
        }

        private static List<Variant> Variants()
        {
            var list = new List<Variant>();
            // Control: no partition wall at all (the driver and the bake alone).
            list.Add(new Variant { Group = "control", Name = "control_no_partition", NoPartition = true });
            // One-factor variations around the rule's door (1.00 m) and a wider one (1.10 m).
            foreach (float door in new[] { 1.0f, 1.1f })
            {
                string d = "d" + (int)(door * 100f);
                var baseline = new Variant { Group = "factor", Door = door, Dump = door == 1.0f };
                list.Add(baseline.Copy(d + "_base"));
                var v = baseline.Copy(d + "_no_lintel"); v.Lintel = false; list.Add(v);
                v = baseline.Copy(d + "_lintel_high_2.40"); v.LintelBottomM = 2.40f; list.Add(v);
                v = baseline.Copy(d + "_jamb_0.10"); v.JambM = 0.10f; list.Add(v);
                v = baseline.Copy(d + "_jamb_0.20"); v.JambM = 0.20f; list.Add(v);
                v = baseline.Copy(d + "_no_modifier"); v.Modifier = false; list.Add(v);
                v = baseline.Copy(d + "_min_region_0"); v.MinRegionArea = 0f; list.Add(v);
                v = baseline.Copy(d + "_tile_1024"); v.TileSize = 1024; list.Add(v);
                v = baseline.Copy(d + "_sync_before_bake"); v.SyncBeforeBake = true; list.Add(v);
                v = baseline.Copy(d + "_voxel_0.0125"); v.Voxel = 0.0125f; v.Dump = door == 1.0f; list.Add(v);
                v = baseline.Copy(d + "_no_lintel_jamb_0.10"); v.Lintel = false; v.JambM = 0.10f; list.Add(v);
            }
            // The grid: door width x voxel size, with and without the lintel (0.02 m shared wall).
            foreach (bool lintel in new[] { true, false })
            {
                foreach (float voxel in Voxels)
                {
                    foreach (float door in Doors)
                    {
                        list.Add(new Variant
                        {
                            Group = lintel ? "grid" : "grid_no_lintel",
                            Name = $"grid_{(lintel ? "lintel" : "open")}_v{voxel:0.0000}_d{door:0.00}",
                            Door = door,
                            Voxel = voxel,
                            Lintel = lintel,
                        });
                    }
                }
            }
            // Thick jambs (0.10 m, the exterior wall thickness) on the same grid, lintel on.
            foreach (float voxel in new[] { 0.0125f, 0.025f, 0.05f })
            {
                foreach (float door in new[] { 1.0f, 1.1f, 1.2f })
                {
                    list.Add(new Variant
                    {
                        Group = "thick",
                        Name = $"thick_v{voxel:0.0000}_d{door:0.00}",
                        Door = door,
                        Voxel = voxel,
                        JambM = 0.10f,
                    });
                }
            }
            return list;
        }

        /// <summary>Builds the scene of the doorway test with the variant's door and bakes it.</summary>
        private bool BuildAndBake(Variant v, out int agentTypeId, out JsonValue effective, out string error)
        {
            agentTypeId = -1;
            effective = JsonValue.Null;
            error = null;
            float door = v.Door;
            var root = new GameObject("scene:doorway");
            _created.Add(root);
            var t = root.transform;
            Box("floor", new Vector3(4f, -0.05f, 2f), new Vector3(8f, 0.1f, 4f), "Support", t);
            float jamb = 0.5f * (4f - door);
            float h = WallHeightM;
            Wall("wall:south", new Vector3(4f, 0.5f * h, -0.05f), new Vector3(8.2f, h, 0.1f), t, v.Modifier);
            Wall("wall:north", new Vector3(4f, 0.5f * h, 4.05f), new Vector3(8.2f, h, 0.1f), t, v.Modifier);
            Wall("wall:west", new Vector3(-0.05f, 0.5f * h, 2f), new Vector3(0.1f, h, 4f), t, v.Modifier);
            Wall("wall:east", new Vector3(8.05f, 0.5f * h, 2f), new Vector3(0.1f, h, 4f), t, v.Modifier);
            if (!v.NoPartition)
            {
                Wall("wall:jamb_south", new Vector3(4f, 0.5f * h, 0.5f * jamb), new Vector3(v.JambM, h, jamb), t, v.Modifier);
                Wall("wall:jamb_north", new Vector3(4f, 0.5f * h, 4f - 0.5f * jamb), new Vector3(v.JambM, h, jamb), t, v.Modifier);
            }
            if (v.Lintel && !v.NoPartition)
            {
                float lintelH = h - v.LintelBottomM;
                Wall("wall:lintel", new Vector3(4f, v.LintelBottomM + 0.5f * lintelH, 2f), new Vector3(v.JambM, lintelH, door), t, v.Modifier);
            }
            if (v.SyncBeforeBake)
            {
                Physics.SyncTransforms();
            }
            agentTypeId = NavBake.AgentTypeId(HumanoidBody.AgentTypeName);
            var surface = root.AddComponent<NavMeshSurface>();
            surface.agentTypeID = agentTypeId;
            surface.collectObjects = CollectObjects.All;
            surface.layerMask = (1 << Layer("Support")) | (1 << Layer("Shell"));
            surface.useGeometry = NavMeshCollectGeometry.PhysicsColliders;
            surface.overrideVoxelSize = true;
            surface.voxelSize = v.Voxel;
            if (v.MinRegionArea >= 0f)
            {
                surface.minRegionArea = v.MinRegionArea;
            }
            if (v.TileSize > 0)
            {
                surface.overrideTileSize = true;
                surface.tileSize = v.TileSize;
            }
            var used = surface.GetBuildSettings();
            effective = JsonValue.NewObject()
                .Set("agent_radius_m", Round(used.agentRadius))
                .Set("agent_height_m", Round(used.agentHeight))
                .Set("agent_climb_m", Round(used.agentClimb))
                .Set("agent_slope_deg", Round(used.agentSlope))
                .Set("override_voxel_size", used.overrideVoxelSize)
                .Set("voxel_size_m", Round(used.voxelSize))
                .Set("override_tile_size", used.overrideTileSize)
                .Set("tile_size", (long)used.tileSize)
                .Set("min_region_area", Round(used.minRegionArea));
            surface.BuildNavMesh();
            if (surface.navMeshData == null)
            {
                error = "the NavMesh did not bake";
                return false;
            }
            return true;
        }

        private static void Include(float z, ref float lo, ref float hi)
        {
            lo = Mathf.Min(lo, z);
            hi = Mathf.Max(hi, z);
        }

        private static void Cross(Vector3 p, Vector3 q, float x, ref float lo, ref float hi)
        {
            float dp = p.x - x;
            float dq = q.x - x;
            if (dp == 0f && dq == 0f)
            {
                Include(p.z, ref lo, ref hi);
                Include(q.z, ref lo, ref hi);
            }
            else if ((dp <= 0f && dq >= 0f) || (dp >= 0f && dq <= 0f))
            {
                float s = dp / (dp - dq);
                Include(p.z + s * (q.z - p.z), ref lo, ref hi);
            }
        }

        /// <summary>The walkable strip across the plane x = <paramref name="x"/>: union length, intervals, extent.</summary>
        private static JsonValue PlaneStrip(NavMeshTriangulation tri, float x)
        {
            var segments = new List<Vector2>();
            for (int i = 0; i + 2 < tri.indices.Length; i += 3)
            {
                Vector3 a = tri.vertices[tri.indices[i]];
                Vector3 b = tri.vertices[tri.indices[i + 1]];
                Vector3 c = tri.vertices[tri.indices[i + 2]];
                float lo = float.PositiveInfinity;
                float hi = float.NegativeInfinity;
                Cross(a, b, x, ref lo, ref hi);
                Cross(b, c, x, ref lo, ref hi);
                Cross(c, a, x, ref lo, ref hi);
                if (hi >= lo)
                {
                    segments.Add(new Vector2(lo, hi));
                }
            }
            segments.Sort((p, q) => p.x.CompareTo(q.x));
            float total = 0f;
            int intervals = 0;
            float zMin = float.PositiveInfinity;
            float zMax = float.NegativeInfinity;
            int i2 = 0;
            while (i2 < segments.Count)
            {
                float start = segments[i2].x;
                float end = segments[i2].y;
                i2++;
                while (i2 < segments.Count && segments[i2].x <= end + 1e-3f)
                {
                    end = Mathf.Max(end, segments[i2].y);
                    i2++;
                }
                // Only the strip around the door counts: the rooms' own width is not the question.
                if (end >= 1.0f && start <= 3.0f)
                {
                    total += end - start;
                    intervals++;
                    zMin = Mathf.Min(zMin, start);
                    zMax = Mathf.Max(zMax, end);
                }
            }
            return JsonValue.NewObject()
                .Set("x", Round(x))
                .Set("width_m", Round(total))
                .Set("intervals", (long)intervals)
                .Set("z_min", intervals == 0 ? JsonValue.Null : JsonValue.From(Round(zMin)))
                .Set("z_max", intervals == 0 ? JsonValue.Null : JsonValue.From(Round(zMax)));
        }

        private static JsonValue PathInfo(Vector3 from, Vector3 to, int agentTypeId)
        {
            var path = new NavMeshPath();
            var filter = new NavMeshQueryFilter { agentTypeID = agentTypeId, areaMask = NavMesh.AllAreas };
            bool found = NavMesh.CalculatePath(from, to, filter, path);
            float length = 0f;
            var corners = path.corners;
            for (int i = 1; i < corners.Length; i++)
            {
                length += Vector3.Distance(corners[i - 1], corners[i]);
            }
            var last = corners.Length > 0 ? corners[corners.Length - 1] : from;
            return JsonValue.NewObject()
                .Set("found", found)
                .Set("status", path.status.ToString())
                .Set("corners", (long)corners.Length)
                .Set("length_m", Round(length))
                .Set("end_x", Round(last.x))
                .Set("end_z", Round(last.z));
        }

        private static JsonValue NavMeshStats(int agentTypeId, string dumpPath)
        {
            var tri = NavMesh.CalculateTriangulation();
            double area = 0.0;
            for (int i = 0; i + 2 < tri.indices.Length; i += 3)
            {
                Vector3 a = tri.vertices[tri.indices[i]];
                Vector3 b = tri.vertices[tri.indices[i + 1]];
                Vector3 c = tri.vertices[tri.indices[i + 2]];
                area += 0.5 * System.Math.Abs((b.x - a.x) * (c.z - a.z) - (c.x - a.x) * (b.z - a.z));
            }
            var strips = JsonValue.NewArray();
            foreach (float x in new[] { 3.9f, 4.0f, 4.1f })
            {
                strips.Add(PlaneStrip(tri, x));
            }
            var sampleFilter = new NavMeshQueryFilter { agentTypeID = agentTypeId, areaMask = NavMesh.AllAreas };
            bool sampled = NavMesh.SamplePosition(new Vector3(4f, 0f, 2f), out NavMeshHit hit, 0.2f, sampleFilter);
            var stats = JsonValue.NewObject()
                .Set("triangles", (long)(tri.indices.Length / 3))
                .Set("area_m2", Round((float)area))
                .Set("strips", strips)
                .Set("door_sample_found", sampled)
                .Set("door_sample_distance_m", sampled ? JsonValue.From(Round(hit.distance)) : JsonValue.Null);
            if (dumpPath != null)
            {
                // Triangles near the door, as x,z pairs, to look at the neck.
                var near = JsonValue.NewArray();
                for (int i = 0; i + 2 < tri.indices.Length; i += 3)
                {
                    Vector3 a = tri.vertices[tri.indices[i]];
                    Vector3 b = tri.vertices[tri.indices[i + 1]];
                    Vector3 c = tri.vertices[tri.indices[i + 2]];
                    float xmin = Mathf.Min(a.x, Mathf.Min(b.x, c.x));
                    float xmax = Mathf.Max(a.x, Mathf.Max(b.x, c.x));
                    float zmin = Mathf.Min(a.z, Mathf.Min(b.z, c.z));
                    float zmax = Mathf.Max(a.z, Mathf.Max(b.z, c.z));
                    if (xmax >= 3.3f && xmin <= 4.7f && zmax >= 1.0f && zmin <= 3.0f)
                    {
                        var t = JsonValue.NewArray();
                        foreach (var p in new[] { a, b, c })
                        {
                            t.Add(JsonValue.From(Round(p.x))).Add(JsonValue.From(Round(p.z)));
                        }
                        near.Add(t);
                    }
                }
                File.WriteAllText(dumpPath, JsonValue.NewObject().Set("triangles_xz_near_door", near).ToPrettyString(), new UTF8Encoding(false));
            }
            return stats;
        }

        private sealed class Walk
        {
            public int Steps;
            public bool Arrived;
            public NavMeshPathStatus LastPathStatus;
            public Vector3 LastPosition;
            public float MinMargin = float.PositiveInfinity;
            public float MaxPenetration;
            public float Distance;
        }

        private IEnumerator Walk_(Variant v, int agentTypeId, Walk walk)
        {
            var go = new GameObject("robot:placeholder");
            _created.Add(go);
            go.transform.SetPositionAndRotation(new Vector3(1.5f, 0f, 1.0f), Quaternion.identity);
            HumanoidBody.Build(go, Layer("Robot"), Layer("Limb"), null, 0f);
            var driver = go.AddComponent<HumanoidDriver>();
            driver.maxSpeed = 1.2f;
            driver.route.Add(new Vector3(6.5f, 0f, 3.0f));
            driver.Configure(agentTypeId, HumanoidBody.NavigationRadiusM);
            driver.Begin();
            var rig = go.GetComponent<HumanoidRig>();
            int allowed = (1 << Layer("Support")) | (1 << Layer("Robot")) | (1 << Layer("Limb"));
            for (walk.Steps = 0; walk.Steps < MaxSteps && !driver.Arrived; walk.Steps++)
            {
                yield return new WaitForFixedUpdate();
                Physics.SyncTransforms();
                float margin = SwingEnvelope.MinLimbMargin(rig, allowed, 0.25f, out _);
                walk.MinMargin = Mathf.Min(walk.MinMargin, margin);
                walk.MaxPenetration = Mathf.Max(walk.MaxPenetration, SwingEnvelope.LimbClearance(rig, allowed, 0f, null));
            }
            walk.Arrived = driver.Arrived;
            walk.LastPathStatus = driver.PathStatus;
            walk.LastPosition = driver.transform.position;
            walk.Distance = driver.DistanceWalked;
        }

        private void Cleanup(int agentTypeId)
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
        }

        [SetUp]
        public void SetUp()
        {
            Time.captureDeltaTime = StepS;
            Assert.AreEqual(StepS, Time.fixedDeltaTime, 1e-6f, "the template's fixed timestep");
            LogAssert.ignoreFailingMessages = true;
        }

        [TearDown]
        public void TearDown()
        {
            LogAssert.ignoreFailingMessages = false;
            Time.captureDeltaTime = 0f;
        }

        [UnityTest, Timeout(1500000)]
        public IEnumerator Doorway_Sweep_LogsPathStatusPerDoorAndVoxel()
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
            Assert.IsFalse(string.IsNullOrEmpty(outDir), "-sceneLabOut is required");
            Directory.CreateDirectory(outDir);
            string jsonl = Path.Combine(outDir, "doorway_sweep.jsonl");
            File.WriteAllText(jsonl, "");
            var rows = JsonValue.NewArray();
            var variants = Variants();
            var stopwatch = Stopwatch.StartNew();
            Application.logMessageReceived += OnLog;
            try
            {
                foreach (var v in variants)
                {
                    _logs.Clear();
                    int agentTypeId = -1;
                    var row = JsonValue.NewObject()
                        .Set("name", v.Name)
                        .Set("group", v.Group)
                        .Set("door_m", Round(v.Door))
                        .Set("voxel_m", Round(v.Voxel))
                        .Set("jamb_thickness_m", Round(v.JambM))
                        .Set("lintel", v.Lintel)
                        .Set("lintel_bottom_m", Round(v.LintelBottomM))
                        .Set("area_modifier", v.Modifier)
                        .Set("bake_radius_m", Round(HumanoidBody.NavigationRadiusM))
                        .Set("agent_height_m", Round(HumanoidBody.Height))
                        .Set("min_region_area", v.MinRegionArea < 0f ? JsonValue.Null : JsonValue.From(Round(v.MinRegionArea)))
                        .Set("tile_size", (long)v.TileSize)
                        .Set("sync_before_bake", v.SyncBeforeBake)
                        .Set("no_partition", v.NoPartition)
                        .Set("eroded_corridor_m", Round(v.Door - 2f * HumanoidBody.NavigationRadiusM))
                        .Set("eroded_corridor_voxels", Round((v.Door - 2f * HumanoidBody.NavigationRadiusM) / v.Voxel));
                    Walk walk = null;
                    try
                    {
                        var bake = Stopwatch.StartNew();
                        bool baked = BuildAndBake(v, out agentTypeId, out JsonValue effective, out string error);
                        row.Set("bake_ms", (long)bake.ElapsedMilliseconds);
                        row.Set("effective_build_settings", effective);
                        if (!baked)
                        {
                            row.Set("error", error);
                        }
                        else
                        {
                            string dump = v.Dump ? Path.Combine(outDir, $"navmesh_{v.Name}.json") : null;
                            row.Set("navmesh", NavMeshStats(agentTypeId, dump));
                            row.Set("path_start_to_goal", PathInfo(new Vector3(1.5f, 0f, 1.0f), new Vector3(6.5f, 0f, 3.0f), agentTypeId));
                            row.Set("path_through_door", PathInfo(new Vector3(3.6f, 0f, 2.0f), new Vector3(4.4f, 0f, 2.0f), agentTypeId));
                            walk = new Walk();
                        }
                    }
                    catch (System.Exception exception)
                    {
                        row.Set("error", exception.GetType().Name + ": " + exception.Message);
                    }
                    if (walk != null)
                    {
                        // The walk is a coroutine, so it cannot sit inside the try block above.
                        yield return Walk_(v, agentTypeId, walk);
                        row.Set("walk", JsonValue.NewObject()
                            .Set("arrived", walk.Arrived)
                            .Set("steps", (long)walk.Steps)
                            .Set("last_path_status", walk.LastPathStatus.ToString())
                            .Set("last_x", Round(walk.LastPosition.x))
                            .Set("last_z", Round(walk.LastPosition.z))
                            .Set("distance_m", Round(walk.Distance))
                            .Set("min_limb_margin_m", float.IsInfinity(walk.MinMargin) ? JsonValue.Null : JsonValue.From(Round(walk.MinMargin)))
                            .Set("max_limb_penetration_m", Round(walk.MaxPenetration)));
                    }
                    var logs = JsonValue.NewArray();
                    foreach (string line in _logs)
                    {
                        logs.Add(JsonValue.From(line));
                    }
                    row.Set("logs", logs);
                    try
                    {
                        Cleanup(agentTypeId);
                    }
                    catch (System.Exception exception)
                    {
                        row.Set("cleanup_error", exception.GetType().Name + ": " + exception.Message);
                    }
                    rows.Add(row);
                    File.AppendAllText(jsonl, row.ToCanonicalString() + "\n", new UTF8Encoding(false));
                    Debug.Log($"SWEEP {v.Name} walk={(walk == null ? "none" : walk.Arrived.ToString())} t={stopwatch.ElapsedMilliseconds} ms");
                    yield return null;
                }
            }
            finally
            {
                Application.logMessageReceived -= OnLog;
            }
            var json = JsonValue.NewObject()
                .Set("schema_version", "1.0")
                .Set("item", "S3-B26 doorway sweep")
                .Set("navigation_radius_m", Round(HumanoidBody.NavigationRadiusM))
                .Set("agent_height_m", Round(HumanoidBody.Height))
                .Set("rule_door_m", Round(Mathf.Max(1.0f, 2f * HumanoidBody.NavigationRadiusM + 0.10f)))
                .Set("template_voxel_m", Round(NavBake.VoxelSizeM))
                .Set("max_steps", (long)MaxSteps)
                .Set("variants", (long)variants.Count)
                .Set("seconds", Round(stopwatch.ElapsedMilliseconds / 1000f))
                .Set("rows", rows);
            File.WriteAllText(Path.Combine(outDir, "doorway_sweep.json"), json.ToPrettyString(), new UTF8Encoding(false));
            Assert.AreEqual(variants.Count, rows.Count);
        }

        private static double Round(float value)
        {
            double rounded = System.Math.Round((double)value, 6);
            return rounded == 0.0 ? 0.0 : rounded;
        }
    }
}
