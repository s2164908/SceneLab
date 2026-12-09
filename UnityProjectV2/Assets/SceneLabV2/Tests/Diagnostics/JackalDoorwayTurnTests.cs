// Does the Jackal flip when it rotates in place just past a doorway threshold? (S3-B25 / S3-B33 diagnostic, 2026-10-20.)
//
// The clean store_route control of the apartment validation (artifacts/apartment-validation-r1/d4_doorway_flip.json) crossed the living-room doorway's 3 cm threshold at 6 s, had the path's next corner 0.2 m beyond it,
// rotated in place with the front wheels on the floor and the rear wheels airborne (wheel_grounded 1 1 0 0) and flipped at about 8 s. If that is a property of the Jackal and not of one layout, any campaign layout with a turn just
// past a threshold would flip it in a clean scene, so this grid measures it on its own: the Jackal (the builder's own assembly: wheel friction 1.0, 0.8 m/s, the template's floor and feature materials, solver iterations 150)
// drives along +x across a threshold of height 0, 1.5, 3 and 5 cm (0 is the bare-floor control) and turns 90 degrees at a route corner 0.1, 0.2, 0.4 and 0.8 m past the threshold's far edge, through the FOLLOWER's own rotation
// law (JackalDriver: a corner more than 30 degrees off the heading is a stop-and-rotate). Per cell it records the grounded wheels over time (the same WheelContact flags as telemetry's wheel_grounded_*), the minimum of the
// chassis' up_y, whether the chassis tilted past 45 degrees (DM5's tilt) or flipped (up_y below 0), how long the follower rotated and the sampled trace. Nothing asserts a result: the numbers go to
// -sceneLabOut/jackal_doorway_turn.json (and the traces to jackal_doorway_turn_<height>_<distance>.csv) and decide whether the fix belongs to the follower or is a property of the articulation's contact model.
// Two kinds of floor are measured. "box": one solid 0.1 m box ground (what the Jackal's other tests use). "room_meshes": what the builder makes of an apartment, two ROOM FLOORS that are zero-thickness polygon meshes (a
// non-convex MeshCollider on the Support layer, `PolygonMesh.Floor`) meeting at the doorway, the threshold on the seam. The first grid, on the box floor, did not flip in any of its 48 runs; the apartment's rear wheels did leave
// the floor at the doorway, and the mesh floors are the one thing the box did not copy, hence the second kind.
// One launch runs the whole grid once; the report asks for three fresh launches.

using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using NUnit.Framework;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using Unity.AI.Navigation;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.TestTools;

namespace SceneLab.V2.DiagnosticTests
{
    public sealed class JackalDoorwayTurnTests
    {
        private const float StepS = 0.02f;
        private const float ThresholdCentreX = 3.0f;
        private const float ThresholdDepthM = 0.1f;
        private const float ThresholdWidthM = 1.0f;
        private const float TurnLegM = 3.0f;
        private const int MaxSteps = 1200;
        private const int SettleSteps = 50;
        private static readonly float[] HeightsM = { 0f, 0.015f, 0.03f, 0.05f };
        private static readonly float[] DistancesM = { 0.1f, 0.2f, 0.4f, 0.8f };
        private static readonly string[] FloorKinds = { "box", "room_meshes" };
        private static readonly Dictionary<string, JsonValue> Report = new Dictionary<string, JsonValue>();
        private static readonly Dictionary<string, string> Traces = new Dictionary<string, string>();
        private readonly List<GameObject> _created = new List<GameObject>();
        // "single_corner": the open-floor grid, one 90 degree corner past the threshold. "corner_chain": the apartment's own doorway: a partition wall at x = 3 with a 1.0 m door at z 1.5 to 2.5, the 3 cm
        // threshold in it, the Jackal coming along z = 2.12 and its goal at the kitchen door (3.9, 3.95), so that the NavMesh itself plans the apartment's corners around the jamb (3.05, 2.12), (3.25, 2.23), (3.4, 2.48).
        private bool _chain;

        [SetUp]
        public void SetUp()
        {
            Time.captureDeltaTime = StepS;
        }

        [TearDown]
        public void TearDown()
        {
            Clear();
            Time.captureDeltaTime = 0f;
            WriteReport();
        }

        private void Clear()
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

        private static int Layer(string name)
        {
            int layer = LayerMask.NameToLayer(name);
            Assert.GreaterOrEqual(layer, 0, name);
            return layer;
        }

        private sealed class CellResult
        {
            public string Scenario;
            public string Floor;
            public float HeightM;
            public float DistanceM;
            public int Steps;
            public bool Arrived;
            public float MinUpY = 1f;
            public float MinUpYAtS;
            public int StepsBelow45Degrees;
            public bool Tilted45;
            public bool Flipped;
            public int StepsWithAnAirborneWheel;
            public int StepsWithARearWheelAirborne;
            public int MinGroundedWheels = 4;
            public int RotatingSteps;
            public float FirstRotatingS = -1f;
            public float RotatingEndS = -1f;
            public float RotationStartDistanceFromEdgeM = float.NaN;
            public float MaxYawRateDegPerS;
            public readonly StringBuilder Trace = new StringBuilder("step,t,x,z,yaw_deg,up_y,speed_m_s,rotating,grounded_fl,grounded_fr,grounded_rl,grounded_rr\n");
        }

        private GameObject BuildGround(string floorKind)
        {
            if (floorKind == "box")
            {
                var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
                ground.name = "ground";
                ground.GetComponent<Collider>().sharedMaterial = TemplatePhysics.Floor();
                ground.transform.position = _chain ? new Vector3(4f, -0.05f, 3f) : new Vector3(5f, -0.05f, 1.5f);
                ground.transform.localScale = _chain ? new Vector3(10f, 0.1f, 8f) : new Vector3(14f, 0.1f, 8f);
                ground.layer = Layer("Support");
                _created.Add(ground);
                return ground;
            }
            // The builder's own floors: one zero-thickness polygon mesh per room (the hall west of x = 3, the living room east of it), each a non-convex MeshCollider with the template floor's material on the Support layer.
            var root = new GameObject("rooms");
            _created.Add(root);
            void Room(string name, float x0, float x1)
            {
                float z0 = _chain ? 0f : -2f;
                float z1 = _chain ? 6f : 5f;
                var points = new List<Vector2> { new Vector2(x0, z0), new Vector2(x1, z0), new Vector2(x1, z1), new Vector2(x0, z1) };
                var floor = new GameObject("floor:" + name);
                floor.transform.SetParent(root.transform, false);
                var mesh = PolygonMesh.Floor("floor:" + name, points, 0f);
                floor.AddComponent<MeshFilter>().sharedMesh = mesh;
                var collider = floor.AddComponent<MeshCollider>();
                collider.sharedMesh = mesh;
                collider.sharedMaterial = TemplatePhysics.Floor();
                floor.layer = Layer("Support");
            }
            Room("west", _chain ? 0f : -1f, 3f);
            Room("east", 3f, _chain ? 8f : 9f);
            return root;
        }

        /// <summary>The partition wall between the hall and the living room (x = 3, 0.1 m thick) with the apartment's door at z 1.5 to 2.5: baked as unwalkable like the builder's walls.</summary>
        private void BuildPartition()
        {
            void Piece(string name, float z0, float z1)
            {
                var wall = GameObject.CreatePrimitive(PrimitiveType.Cube);
                wall.name = name;
                wall.GetComponent<Collider>().sharedMaterial = TemplatePhysics.Floor();
                wall.transform.position = new Vector3(3.0f, 1.3f, 0.5f * (z0 + z1));
                wall.transform.localScale = new Vector3(0.1f, 2.6f, z1 - z0);
                wall.layer = Layer("Shell");
                var modifier = wall.AddComponent<NavMeshModifier>();
                modifier.overrideArea = true;
                modifier.area = 1;
                _created.Add(wall);
            }
            Piece("partition_south", 0f, 1.5f);
            Piece("partition_north", 2.5f, 6f);
        }

        private IEnumerator Cell(string floorKind, float heightM, float distanceM, CellResult result)
        {
            result.Scenario = _chain ? "corner_chain" : "single_corner";
            result.Floor = floorKind;
            result.HeightM = heightM;
            result.DistanceM = distanceM;
            // The ground (a box, or the builder's room meshes) and the threshold as the builder makes them: the template floor's material on the Support layer, a convex mesh box for the feature.
            var ground = BuildGround(floorKind);
            if (_chain)
            {
                BuildPartition();
            }
            if (heightM > 0f)
            {
                var feature = new GameObject("threshold");
                // marked as the builder marks a spec feature (collection shell, role = its kind), so the follower knows it for a step
                var entity = feature.AddComponent<SceneEntity>();
                entity.collection = "shell";
                entity.entityId = "thr_test";
                entity.pointer = "/shell/features/thr_test";
                entity.role = "threshold";
                var mesh = FeatureMeshes.Box("threshold", ThresholdWidthM, heightM, ThresholdDepthM);
                feature.transform.SetPositionAndRotation(new Vector3(ThresholdCentreX, 0f, _chain ? 2.0f : 0f), Quaternion.Euler(0f, 90f, 0f));
                var solid = new GameObject("solid");
                solid.transform.SetParent(feature.transform, false);
                solid.AddComponent<MeshFilter>().sharedMesh = mesh;
                var collider = solid.AddComponent<MeshCollider>();
                collider.sharedMesh = mesh;
                collider.convex = true;
                collider.sharedMaterial = TemplatePhysics.Floor();
                foreach (var t in feature.GetComponentsInChildren<Transform>(true))
                {
                    t.gameObject.layer = Layer("Support");
                }
                _created.Add(feature);
            }
            var surface = ground.AddComponent<NavMeshSurface>();
            surface.agentTypeID = NavBake.AgentTypeId(JackalBody.AgentTypeName);
            surface.collectObjects = CollectObjects.All;
            surface.layerMask = _chain ? (1 << Layer("Support")) | (1 << Layer("Shell")) : 1 << Layer("Support");
            surface.useGeometry = NavMeshCollectGeometry.PhysicsColliders;
            surface.overrideVoxelSize = true;
            surface.voxelSize = NavBake.VoxelSizeM;
            surface.BuildNavMesh();
            Assert.IsNotNull(surface.navMeshData, "the NavMesh did not bake");

            GameObject prefab = null;
#if UNITY_EDITOR
            prefab = UnityEditor.AssetDatabase.LoadAssetAtPath<GameObject>(JackalBody.PrefabPath);
#endif
            Assert.IsNotNull(prefab, JackalBody.PrefabPath);
            float farEdgeX = ThresholdCentreX + 0.5f * ThresholdDepthM;
            var corner = new Vector3(farEdgeX + distanceM, 0f, 0f);
            var options = new JackalAssembler.Options
            {
                WheelFriction = 1.0f,
                MaxSpeedMS = 0.8f,
                AgentTypeId = NavBake.AgentTypeId(JackalBody.AgentTypeName),
                RobotLayer = Layer("Robot"),
            };
            if (_chain)
            {
                options.Route.Add(new Vector3(3.9f, 0f, 3.95f)); // the kitchen door: the NavMesh plans the corners around the jamb
            }
            else
            {
                options.Route.Add(corner);
                options.Route.Add(corner + new Vector3(0f, 0f, TurnLegM));
            }
            var holder = new GameObject("robot:jackal_doorway_turn");
            holder.transform.SetPositionAndRotation(_chain ? new Vector3(1.0f, 0f, 2.12f) : new Vector3(1.5f, 0f, 0f), Quaternion.Euler(0f, 90f, 0f));
            _created.Add(holder);
            var driver = JackalAssembler.Assemble(holder, prefab, options);
            Physics.SyncTransforms();
            var drive = holder.GetComponent<JackalDrive>();
            for (int i = 0; i < SettleSteps; i++)
            {
                yield return new WaitForFixedUpdate();
            }
            driver.Begin();
            bool wasRotating = false;
            for (result.Steps = 0; result.Steps < MaxSteps && !driver.Arrived; result.Steps++)
            {
                yield return new WaitForFixedUpdate();
                Physics.SyncTransforms();
                float t = result.Steps * StepS;
                float up = drive.Root.up.y;
                int grounded = 0;
                var flags = new bool[4];
                for (int w = 0; w < 4; w++)
                {
                    flags[w] = drive.contacts[w].Consume();
                    grounded += flags[w] ? 1 : 0;
                }
                result.MinGroundedWheels = Mathf.Min(result.MinGroundedWheels, grounded);
                if (grounded < 4)
                {
                    result.StepsWithAnAirborneWheel++;
                }
                if (!flags[2] || !flags[3])
                {
                    result.StepsWithARearWheelAirborne++;
                }
                if (up < result.MinUpY)
                {
                    result.MinUpY = up;
                    result.MinUpYAtS = t;
                }
                if (up < 0.7071f)
                {
                    result.StepsBelow45Degrees++;
                }
                bool rotating = driver.Rotating;
                if (rotating)
                {
                    result.RotatingSteps++;
                    if (!wasRotating && drive.Position.x > farEdgeX - 0.5f && result.FirstRotatingS < 0f)
                    {
                        result.FirstRotatingS = t;
                        result.RotationStartDistanceFromEdgeM = drive.Position.x - farEdgeX;
                    }
                }
                if (wasRotating && !rotating && result.FirstRotatingS >= 0f && result.RotatingEndS < 0f)
                {
                    result.RotatingEndS = t;
                }
                wasRotating = rotating;
                result.MaxYawRateDegPerS = Mathf.Max(result.MaxYawRateDegPerS, Mathf.Abs(drive.YawRateRadS * Mathf.Rad2Deg));
                if (result.Steps % 5 == 0)
                {
                    Vector3 p = drive.Position;
                    Vector3 f = drive.Forward;
                    result.Trace.Append(result.Steps.ToString(CultureInfo.InvariantCulture)).Append(',')
                        .Append(t.ToString("0.00", CultureInfo.InvariantCulture)).Append(',')
                        .Append(p.x.ToString("0.0000", CultureInfo.InvariantCulture)).Append(',')
                        .Append(p.z.ToString("0.0000", CultureInfo.InvariantCulture)).Append(',')
                        .Append((Mathf.Atan2(f.x, f.z) * Mathf.Rad2Deg).ToString("0.0", CultureInfo.InvariantCulture)).Append(',')
                        .Append(up.ToString("0.000", CultureInfo.InvariantCulture)).Append(',')
                        .Append(drive.Velocity.magnitude.ToString("0.000", CultureInfo.InvariantCulture)).Append(',')
                        .Append(rotating ? 1 : 0).Append(',')
                        .Append(flags[0] ? 1 : 0).Append(',').Append(flags[1] ? 1 : 0).Append(',').Append(flags[2] ? 1 : 0).Append(',').Append(flags[3] ? 1 : 0).Append('\n');
                }
                if (up < -0.2f)
                {
                    break; // upside down: nothing more to measure
                }
            }
            result.Arrived = driver.Arrived;
            result.Tilted45 = result.StepsBelow45Degrees > 25;
            result.Flipped = result.MinUpY < 0f;
        }

        private static JsonValue Row(CellResult r)
        {
            return JsonValue.NewObject()
                .Set("scenario", r.Scenario)
                .Set("floor", r.Floor)
                .Set("threshold_height_m", System.Math.Round(r.HeightM, 4))
                .Set("corner_distance_past_the_far_edge_m", System.Math.Round(r.DistanceM, 3))
                .Set("rotation_start_distance_from_the_far_edge_m", float.IsNaN(r.RotationStartDistanceFromEdgeM) ? JsonValue.Null : JsonValue.From(System.Math.Round(r.RotationStartDistanceFromEdgeM, 3)))
                .Set("steps", (long)r.Steps)
                .Set("arrived", r.Arrived)
                .Set("min_up_y", System.Math.Round(r.MinUpY, 4))
                .Set("min_up_y_at_s", System.Math.Round(r.MinUpYAtS, 2))
                .Set("tilted_past_45_degrees_for_more_than_0_5_s", r.Tilted45)
                .Set("flipped", r.Flipped)
                .Set("steps_below_45_degrees", (long)r.StepsBelow45Degrees)
                .Set("min_grounded_wheels", (long)r.MinGroundedWheels)
                .Set("steps_with_an_airborne_wheel", (long)r.StepsWithAnAirborneWheel)
                .Set("steps_with_a_rear_wheel_airborne", (long)r.StepsWithARearWheelAirborne)
                .Set("rotating_steps", (long)r.RotatingSteps)
                .Set("rotation_first_s", System.Math.Round(r.FirstRotatingS, 2))
                .Set("rotation_end_s", System.Math.Round(r.RotatingEndS, 2))
                .Set("max_yaw_rate_deg_per_s", System.Math.Round(r.MaxYawRateDegPerS, 1));
        }

        [UnityTest]
        public IEnumerator Jackal_RotatesInPlaceJustPastAThreshold_Grid()
        {
            var rows = JsonValue.NewArray();
            Report["rule"] = JsonValue.From("the builder's Jackal (wheel friction 1.0, 0.8 m/s, solver 150) drives +x across a threshold of the given height (0 = the bare floor control, 3 cm = the apartment's thr_living) and the follower turns 90 degrees at a corner the given distance past the threshold's far edge; floor 'box' = one solid box ground, 'room_meshes' = two zero-thickness polygon room floors meeting at the threshold, as the builder makes them");
            Report["cells"] = rows;
            foreach (string floorKind in FloorKinds)
            {
                foreach (float height in HeightsM)
                {
                    foreach (float distance in DistancesM)
                    {
                        var cell = new CellResult();
                        yield return Cell(floorKind, height, distance, cell);
                        rows.Add(Row(cell));
                        Traces[string.Format(CultureInfo.InvariantCulture, "jackal_doorway_turn_{0}_h{1:0.000}_d{2:0.00}.csv", floorKind, height, distance)] = cell.Trace.ToString();
                        Clear();
                        yield return null;
                    }
                }
            }
            Assert.AreEqual(FloorKinds.Length * HeightsM.Length * DistancesM.Length, rows.Count, "every cell of the grid was measured");
        }

        [UnityTest]
        public IEnumerator Jackal_ApartmentDoorwayCornerChain_Grid()
        {
            // The apartment's own doorway (see _chain): the 3 cm threshold of the apartment and none, on the box floor and on the builder's room meshes. The follower plans through the NavMesh and stops and rotates at each corner.
            var rows = JsonValue.NewArray();
            Report["rule_corner_chain"] = JsonValue.From("a partition wall at x = 3 with a 1.0 m door at z 1.5 to 2.5, the threshold (3 cm or none) in it, the Jackal (the builder's assembly) coming along z = 2.12 from x = 1.0 at 0.8 m/s with its goal at (3.9, 3.95); floors 'box' or 'room_meshes'");
            Report["cells_corner_chain"] = rows;
            _chain = true;
            try
            {
                foreach (string floorKind in FloorKinds)
                {
                    foreach (float height in new[] { 0f, 0.03f })
                    {
                        var cell = new CellResult();
                        yield return Cell(floorKind, height, 0f, cell);
                        rows.Add(Row(cell));
                        Traces[string.Format(CultureInfo.InvariantCulture, "jackal_doorway_chain_{0}_h{1:0.000}.csv", floorKind, height)] = cell.Trace.ToString();
                        Clear();
                        yield return null;
                    }
                }
            }
            finally
            {
                _chain = false;
            }
            Assert.AreEqual(FloorKinds.Length * 2, rows.Count, "every cell of the chain grid was measured");
        }

        private static void WriteReport()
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
            if (string.IsNullOrEmpty(outDir) || Report.Count == 0)
            {
                return;
            }
            var json = JsonValue.NewObject().Set("schema_version", "1.0").Set("item", "S3-B25 Jackal doorway turn grid");
            foreach (var entry in Report)
            {
                json.Set(entry.Key, entry.Value);
            }
            Directory.CreateDirectory(outDir);
            File.WriteAllText(Path.Combine(outDir, "jackal_doorway_turn.json"), json.ToPrettyString(), new UTF8Encoding(false));
            foreach (var trace in Traces)
            {
                File.WriteAllText(Path.Combine(outDir, trace.Key), trace.Value, new UTF8Encoding(false));
            }
        }
    }
}
