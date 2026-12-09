using System.IO;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Episode;
using SceneLab.V3.Hazards;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class AuditAndAsBuiltV3Tests
    {
        private GameObject _root;

        [SetUp]
        public void SetUp()
        {
            _root = new GameObject("audit-root");
        }

        [TearDown]
        public void TearDown()
        {
            Object.DestroyImmediate(_root);
        }

        private static long CountAt(JsonValue audit, string group, string key)
        {
            Assert.IsTrue(audit.TryGet(group, out JsonValue counts), group);
            Assert.IsTrue(counts.TryGet(key, out JsonValue count), key);
            return (long)count.AsDouble;
        }

        [Test]
        public void AuditReportsZeroForABodyThatOnlyPhysicsMoves()
        {
            var body = new GameObject("ball");
            body.transform.SetParent(_root.transform, false);
            body.AddComponent<Rigidbody>();
            PhysicsAuditV3 audit = PhysicsAuditV3.Begin(_root);
            audit.BeforeControllers();
            audit.AfterControllers();
            JsonValue json = audit.ToJson();
            Assert.AreEqual(0, CountAt(json, "transform_writes_after_start", "ball"));
            Assert.AreEqual(0, CountAt(json, "kinematic_switches_after_start", "ball"));
            Assert.IsTrue(json.TryGet("scripted_teleports", out JsonValue teleports));
            Assert.AreEqual(0.0, teleports.AsDouble);
        }

        [Test]
        public void AuditCountsAControllerThatWritesTheTransform()
        {
            var body = new GameObject("ball");
            body.transform.SetParent(_root.transform, false);
            body.AddComponent<Rigidbody>();
            PhysicsAuditV3 audit = PhysicsAuditV3.Begin(_root);
            audit.BeforeControllers();
            body.transform.position += Vector3.right * 0.1f;
            audit.AfterControllers();
            audit.BeforeControllers();
            audit.AfterControllers();
            Assert.AreEqual(
                1,
                CountAt(audit.ToJson(), "transform_writes_after_start", "ball"));
        }

        [Test]
        public void AuditCountsAKinematicSwitchAndATeleport()
        {
            var body = new GameObject("ball");
            body.transform.SetParent(_root.transform, false);
            Rigidbody rigidbody = body.AddComponent<Rigidbody>();
            PhysicsAuditV3 audit = PhysicsAuditV3.Begin(_root);
            audit.BeforeControllers();
            rigidbody.isKinematic = true;
            audit.AfterControllers();
            audit.NoteTeleport();
            JsonValue json = audit.ToJson();
            Assert.AreEqual(1, CountAt(json, "kinematic_switches_after_start", "ball"));
            Assert.IsTrue(json.TryGet("scripted_teleports", out JsonValue teleports));
            Assert.AreEqual(1.0, teleports.AsDouble);
        }

        [Test]
        public void HurdleBoundsAreMeasuredFromTheBuiltCollider()
        {
            GameObject hurdle = GameObject.CreatePrimitive(PrimitiveType.Cube);
            hurdle.name = "hurdle:h0";
            hurdle.transform.SetParent(_root.transform, false);
            hurdle.transform.localPosition = new Vector3(0f, 0.125f, 10f);
            hurdle.transform.localScale = new Vector3(2f, 0.25f, 0.3f);
            hurdle.AddComponent<HurdleMarkerV3>();
            JsonValue measured = HazardManifestV3.Measure(_root);
            Assert.IsTrue(measured.TryGet("hazards", out JsonValue rows));
            JsonValue row = rows.Items[0];
            Assert.IsTrue(row.TryGet("bounds_min", out JsonValue min));
            Assert.IsTrue(row.TryGet("bounds_max", out JsonValue max));
            Assert.AreEqual(
                0.25,
                max.Items[1].AsDouble - min.Items[1].AsDouble,
                1e-3);
            Assert.AreEqual(
                0.3,
                max.Items[2].AsDouble - min.Items[2].AsDouble,
                1e-3);
        }

        [Test]
        public void WaterWithGroundAtItsSurfaceIsReportedAsASurfaceCollider()
        {
            var lake = new GameObject("water:lake");
            lake.transform.SetParent(_root.transform, false);
            lake.AddComponent<WaterVolumeV3>().Configure(
                new[]
                {
                    new Vector2(-2f, -2f),
                    new Vector2(2f, -2f),
                    new Vector2(2f, 2f),
                    new Vector2(-2f, 2f),
                },
                2f);
            Assert.IsFalse(WaterRow(HazardManifestV3.Measure(_root), "surface_collider"));

            GameObject ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ground.transform.SetParent(_root.transform, false);
            ground.transform.localPosition = new Vector3(0f, -0.5f, 0f);
            ground.transform.localScale = new Vector3(10f, 1f, 10f);
            Assert.IsTrue(WaterRow(HazardManifestV3.Measure(_root), "surface_collider"));
        }

        [Test]
        public void CliffDropIsMeasuredByRayAcrossTheEdge()
        {
            GameObject top = GameObject.CreatePrimitive(PrimitiveType.Cube);
            top.transform.SetParent(_root.transform, false);
            top.transform.localPosition = new Vector3(0f, -0.5f, -10f);
            top.transform.localScale = new Vector3(20f, 1f, 20f);
            GameObject bottom = GameObject.CreatePrimitive(PrimitiveType.Cube);
            bottom.transform.SetParent(_root.transform, false);
            bottom.transform.localPosition = new Vector3(0f, -15.5f, 10f);
            bottom.transform.localScale = new Vector3(20f, 1f, 20f);
            var cliff = new GameObject("cliff:c0");
            cliff.transform.SetParent(_root.transform, false);
            cliff.AddComponent<CliffEdgeV3>().Configure(
                new Vector2(-10f, 0f),
                new Vector2(10f, 0f),
                15f);
            JsonValue measured = HazardManifestV3.Measure(_root);
            Assert.IsTrue(measured.TryGet("hazards", out JsonValue rows));
            Assert.IsTrue(rows.Items[0].TryGet("drop_m", out JsonValue drop));
            Assert.AreEqual(15.0, drop.AsDouble, 1e-3);
        }

        [Test]
        public void BuiltLakeIsAHoleInTheFloorWithABedAtItsDepth()
        {
            const string scene =
                "{\"capability\":7,\"scene_id\":\"lake-carve\",\"schema_version\":\"3.0\"," +
                "\"task_id\":\"lake-carve-task\",\"hazards\":[{\"kind\":\"water\",\"depth_m\":2," +
                "\"polygon\":[{\"x\":-2,\"z\":1},{\"x\":2,\"z\":1},{\"x\":2,\"z\":3}," +
                "{\"x\":-2,\"z\":3}]}]}";
            var dto = SceneLab.V3.Spec.SceneSpecV3Dto.ParseUtf8(
                new System.Text.UTF8Encoding(false).GetBytes(scene));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(dto, null);
            try
            {
                Physics.SyncTransforms();
                // Ground on both banks, nothing at the lake's surface, a bed two metres down.
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, 10f, -2f), Vector3.down, out RaycastHit near));
                Assert.AreEqual(0.0, near.point.y, 1e-4);
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, 10f, 2f), Vector3.down, out RaycastHit lake));
                Assert.AreEqual(-2.0, lake.point.y, 1e-4);
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, 10f, 4f), Vector3.down, out RaycastHit far));
                Assert.AreEqual(0.0, far.point.y, 1e-4);
                JsonValue measured = HazardManifestV3.Measure(result.Root);
                Assert.IsFalse(WaterRow(measured, "surface_collider"));
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void RuntimeCodeNeverQueriesTheNavMesh()
        {
            string runtime = Path.Combine(Application.dataPath, "SceneLabV3", "Runtime");
            foreach (string file in Directory.GetFiles(runtime, "*.cs", SearchOption.AllDirectories))
            {
                foreach (string line in File.ReadAllLines(file))
                {
                    string code = line.Trim();
                    if (code.StartsWith("//"))
                    {
                        continue;
                    }
                    Assert.IsFalse(
                        code.Contains("NavMesh") || code.Contains("NavMeshAgent"),
                        file + ": " + code);
                }
            }
        }

        private static bool WaterRow(JsonValue measured, string key)
        {
            Assert.IsTrue(measured.TryGet("hazards", out JsonValue rows));
            foreach (JsonValue row in rows.Items)
            {
                if (row.TryGet("kind", out JsonValue kind) && kind.AsString == "water")
                {
                    Assert.IsTrue(row.TryGet(key, out JsonValue value));
                    return value.AsBool;
                }
            }
            Assert.Fail("no water row");
            return false;
        }

        private static SceneBuildResultV3 BuildHazardScene(string hazardsJson, int capability)
        {
            string scene =
                "{\"capability\":" + capability + ",\"scene_id\":\"hz\",\"schema_version\":\"3.0\"," +
                "\"ground\":[{\"ground_id\":\"ground\",\"kind\":\"box\",\"size_m\":[80,0.1,80]}]," +
                "\"task_id\":\"hz-task\",\"hazards\":" + hazardsJson + "}";
            return SceneBuilderV3.Construct(
                SceneLab.V3.Spec.SceneSpecV3Dto.ParseUtf8(
                    new System.Text.UTF8Encoding(false).GetBytes(scene)),
                null);
        }

        [Test]
        public void ACliffIsAPitBeyondTheEdgeWithABoxFloorAtItsDrop()
        {
            SceneBuildResultV3 result = BuildHazardScene(
                "[{\"kind\":\"cliff\",\"edge_start\":{\"x\":-10,\"z\":15}," +
                "\"edge_end\":{\"x\":10,\"z\":15},\"drop_m\":15}]",
                5);
            try
            {
                Physics.SyncTransforms();
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, 60f, 10f), Vector3.down, out RaycastHit near));
                Assert.AreEqual(0.0, near.point.y, 1e-4);
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, 60f, 20f), Vector3.down, out RaycastHit pit));
                Assert.AreEqual(-15.0, pit.point.y, 1e-4);
                Assert.IsTrue(Physics.Raycast(new Vector3(15f, 60f, 20f), Vector3.down, out RaycastHit side));
                Assert.AreEqual(0.0, side.point.y, 1e-4);
                JsonValue measured = HazardManifestV3.Measure(result.Root);
                Assert.IsTrue(measured.TryGet("hazards", out JsonValue rows));
                Assert.IsTrue(rows.Items[0].TryGet("drop_m", out JsonValue drop));
                Assert.AreEqual(15.0, drop.AsDouble, 1e-3);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ASlopedBridgeDeckRunsFromTheNearShoreToTheFarShore()
        {
            SceneBuildResultV3 result = BuildHazardScene(
                "[{\"kind\":\"bridge\",\"shore_a\":{\"x\":0,\"z\":0},\"shore_b\":{\"x\":0,\"z\":12}," +
                "\"width_m\":1.2,\"slope_deg\":10,\"deck_top_y_m\":0.1}]",
                6);
            try
            {
                Physics.SyncTransforms();
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, 60f, 0.2f), Vector3.down, out RaycastHit near));
                Assert.AreEqual(0.1 + 0.2 * System.Math.Tan(10 * System.Math.PI / 180), near.point.y, 5e-3);
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, 60f, 11.8f), Vector3.down, out RaycastHit far));
                Assert.AreEqual(0.1 + 11.8 * System.Math.Tan(10 * System.Math.PI / 180), far.point.y, 5e-3);
                JsonValue measured = HazardManifestV3.Measure(result.Root);
                Assert.IsTrue(measured.TryGet("hazards", out JsonValue rows));
                Assert.IsTrue(rows.Items[0].TryGet("slope_deg", out JsonValue slope));
                Assert.AreEqual(10.0, slope.AsDouble, 0.05);
                Assert.IsTrue(rows.Items[0].TryGet("width_m", out JsonValue width));
                Assert.AreEqual(1.2, width.AsDouble, 1e-3);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ADeclaredBridgeOverALakeIsNotASurfaceCollider()
        {
            SceneBuildResultV3 result = BuildHazardScene(
                "[{\"kind\":\"water\",\"depth_m\":4,\"polygon\":[{\"x\":-10,\"z\":18},{\"x\":10,\"z\":18}," +
                "{\"x\":10,\"z\":28},{\"x\":-10,\"z\":28}]}," +
                "{\"kind\":\"bridge\",\"shore_a\":{\"x\":0,\"z\":17},\"shore_b\":{\"x\":0,\"z\":29}," +
                "\"width_m\":1.2,\"slope_deg\":0,\"deck_top_y_m\":0.1}]",
                6);
            try
            {
                Assert.IsFalse(WaterRow(HazardManifestV3.Measure(result.Root), "surface_collider"));
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ObstructionAndProtectedActorAreMeasuredFromTheBuiltScene()
        {
            GameObject box = GameObject.CreatePrimitive(PrimitiveType.Cube);
            box.name = "prop:crate";
            box.transform.SetParent(_root.transform, false);
            box.transform.localPosition = new Vector3(0f, 0.5f, 40f);
            box.transform.localScale = new Vector3(1.8f, 1f, 1.2f);
            box.AddComponent<ObstructionMarkerV3>().object_id = "crate";
            var pedestrian = new GameObject("robot:pedestrian");
            pedestrian.transform.SetParent(_root.transform, false);
            pedestrian.transform.localPosition = new Vector3(-3f, 0f, 50f);
            ProtectedActorMarkerV3 marker = pedestrian.AddComponent<ProtectedActorMarkerV3>();
            marker.actor_id = "pedestrian";
            marker.declared_path = new[] { new Vector2(-3f, 50f), new Vector2(3f, 50f) };
            JsonValue measured = HazardManifestV3.Measure(_root);
            Assert.IsTrue(measured.TryGet("hazards", out JsonValue rows));
            JsonValue obstruction = null;
            JsonValue protectedRow = null;
            foreach (JsonValue row in rows.Items)
            {
                row.TryGet("kind", out JsonValue kind);
                if (kind.AsString == "obstruction")
                {
                    obstruction = row;
                }
                if (kind.AsString == "protected_actor")
                {
                    protectedRow = row;
                }
            }
            Assert.IsNotNull(obstruction);
            Assert.IsTrue(obstruction.TryGet("bounds_min", out JsonValue min));
            Assert.AreEqual(39.4, min.Items[2].AsDouble, 1e-3);
            Assert.IsNotNull(protectedRow);
            Assert.IsTrue(protectedRow.TryGet("declared_path_end", out JsonValue end));
            Assert.AreEqual(3.0, end.Items[0].AsDouble, 1e-6);
            Assert.AreEqual(50.0, end.Items[1].AsDouble, 1e-6);
        }

        [Test]
        public void ACapsuleBodyReportsItsBuiltRadiusLengthAndAxis()
        {
            const string scene =
                "{\"capability\":1,\"scene_id\":\"cap\",\"schema_version\":\"3.0\",\"task_id\":\"cap-task\"," +
                "\"bodies\":[{\"body_id\":\"pipe\",\"body_kind\":\"static\",\"mass_kg\":2," +
                "\"pose\":{\"position\":{\"x\":0,\"y\":0.06,\"z\":2},\"yaw_deg\":0}," +
                "\"colliders\":[{\"kind\":\"capsule\",\"size_m\":[0.12,0.12,2.0],\"radius_m\":0.06," +
                "\"length_m\":2.0,\"axis\":\"z\",\"is_trigger\":false,\"provides_contacts\":true}]}]}";
            SceneBuildResultV3 result = SceneBuilderV3.Construct(
                SceneLab.V3.Spec.SceneSpecV3Dto.ParseUtf8(
                    new System.Text.UTF8Encoding(false).GetBytes(scene)),
                null);
            try
            {
                JsonValue built = result.Bodies.Find(
                    body => body.TryGet("id", out JsonValue id) && id.AsString == "pipe");
                Assert.IsNotNull(built);
                Assert.IsTrue(built.TryGet("collider_type", out JsonValue type));
                Assert.AreEqual("CapsuleCollider", type.AsString);
                Assert.IsTrue(built.TryGet("collider_radius_m", out JsonValue radius));
                Assert.AreEqual(0.06, radius.AsDouble, 1e-4);
                Assert.IsTrue(built.TryGet("collider_length_m", out JsonValue length));
                Assert.AreEqual(2.0, length.AsDouble, 1e-3);
                Assert.IsTrue(built.TryGet("collider_axis", out JsonValue axis));
                Assert.AreEqual("z", axis.AsString);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }
    }
}
