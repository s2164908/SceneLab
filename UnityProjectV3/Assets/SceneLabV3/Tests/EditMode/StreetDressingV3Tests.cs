using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Hazards;
using SceneLab.V3.Spec;
using SceneLab.V3.Vehicle;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class StreetDressingV3Tests
    {
        private const string StreetScene =
            "{\"actors\":[{\"actor_id\":\"car\",\"actor_kind\":\"car\",\"prefab_id\":\"car_v1\"," +
            "\"capability\":{\"actions\":[\"drive\",\"brake\"]},\"controller\":\"car_v1\"," +
            "\"pose\":{\"position\":{\"x\":0,\"y\":0.02,\"z\":0},\"yaw_deg\":0}}]," +
            "\"bodies\":[{\"body_id\":\"car\",\"body_kind\":\"dynamic\",\"mass_kg\":1350," +
            "\"colliders\":[{\"kind\":\"box\",\"size_m\":[1.8,1.4,4.2],\"is_trigger\":false," +
            "\"provides_contacts\":true}]}]," +
            "\"base_scene\":{\"family\":\"street_yard_v1\"}," +
            "\"ground\":[{\"ground_id\":\"ground\",\"kind\":\"box\",\"size_m\":[80,0.1,140]}]," +
            "\"capability\":8,\"materials\":{}," +
            "\"scene_id\":\"street\",\"schema_version\":\"3.0\",\"task_id\":\"street-task\"}";

        internal static string PedestrianScene(float pathStartX, float pathEndX)
        {
            // The car plus a protected pedestrian standing at (pathStartX, 50) with a declared path.
            string scene = StreetScene;
            scene = scene.Replace(
                "\"pose\":{\"position\":{\"x\":0,\"y\":0.02,\"z\":0},\"yaw_deg\":0}}],",
                "\"pose\":{\"position\":{\"x\":0,\"y\":0.02,\"z\":0},\"yaw_deg\":0}}," +
                "{\"actor_id\":\"pedestrian\",\"actor_kind\":\"pedestrian\"," +
                "\"prefab_id\":\"humanoid_phys_v1\"," +
                "\"capability\":{\"actions\":[\"stand\"]},\"controller\":\"humanoid_phys_v1\"," +
                "\"pose\":{\"position\":{\"x\":" + pathStartX + ",\"y\":0.875,\"z\":50},\"yaw_deg\":0}}],");
            scene = scene.Replace(
                "\"base_scene\":",
                "\"hazards\":[{\"kind\":\"protected_actor\",\"actor_id\":\"pedestrian\"," +
                "\"policy_gap_m\":1.5,\"path\":[{\"x\":" + pathStartX + ",\"z\":50}," +
                "{\"x\":" + pathEndX + ",\"z\":50}]}],\"base_scene\":");
            return scene;
        }

        [Test]
        public void EveryDeclaredPathPointAndActorStartLiesOnTheStreetGround()
        {
            SceneBuildResultV3 result = SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(PedestrianScene(-4f, 4f))),
                null);
            try
            {
                Physics.SyncTransforms();
                var points = new System.Collections.Generic.List<Vector2>();
                foreach (ProtectedActorMarkerV3 marker in
                         result.Root.GetComponentsInChildren<ProtectedActorMarkerV3>(true))
                {
                    points.AddRange(marker.declared_path);
                    points.Add(new Vector2(marker.transform.position.x, marker.transform.position.z));
                }
                foreach (CarControllerV3 car in result.Root.GetComponentsInChildren<CarControllerV3>(true))
                {
                    points.Add(new Vector2(car.transform.position.x, car.transform.position.z));
                    // The straight route of 60 m, 5 m inside the end of the ground.
                    points.Add(new Vector2(car.transform.position.x, car.transform.position.z + 60f));
                }
                Assert.GreaterOrEqual(points.Count, 4);
                foreach (Vector2 point in points)
                {
                    // An actor stands on the ground at its start, so look for the ground among
                    // everything the ray crosses, not just the first hit.
                    RaycastHit[] hits = Physics.RaycastAll(
                        new Vector3(point.x, 5f, point.y),
                        Vector3.down,
                        10f,
                        ~0,
                        QueryTriggerInteraction.Ignore);
                    bool onGround = false;
                    foreach (RaycastHit hit in hits)
                    {
                        onGround |= Mathf.Abs(hit.point.y) < 0.2f &&
                                    hit.collider.name.StartsWith("ground");
                    }
                    Assert.IsTrue(onGround, "no ground under (" + point.x + ", " + point.y + ")");
                }
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ANonCrossingProtectedPedestrianStandsInsteadOfWalking()
        {
            SceneBuildResultV3 result = SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(PedestrianScene(5f, 5f))),
                null);
            try
            {
                PhysHumanoidV3 humanoid =
                    result.Root.GetComponentInChildren<PhysHumanoidV3>(true);
                Assert.IsNotNull(humanoid, "the non-crossing pedestrian is the physical humanoid");
                Assert.IsTrue(humanoid.holdStill, "stand mode, not the default walk");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void TheStreetIsDressedWithVisualOnlyScenery()
        {
            SceneBuildResultV3 result = SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(StreetScene)),
                null);
            try
            {
                Transform dressing = result.Root.transform.Find(
                    "Shell/" + StreetDressingV3.DressingName);
                Assert.IsNotNull(dressing, "the street has its dressing group");
                JsonValue visual = HazardManifestV3.MeasureVisualOnly(result.Root);
                Assert.IsTrue(visual.TryGet("objects", out JsonValue objects));
                Assert.Greater(objects.AsInteger, 10);
                Assert.IsTrue(visual.TryGet("colliders", out JsonValue colliders));
                Assert.AreEqual(0, colliders.AsInteger, "dressing carries no collider");
                Assert.IsTrue(visual.TryGet("bodies", out JsonValue bodies));
                Assert.AreEqual(0, bodies.AsInteger, "dressing carries no body");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void TheCarKeepsItsVerifiedCollidersWhenItWearsTheA09Mesh()
        {
            SceneBuildResultV3 result = SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(StreetScene)),
                null);
            try
            {
                CarControllerV3 car = result.Root.GetComponentInChildren<CarControllerV3>(true);
                Assert.IsNotNull(car);
                Assert.AreEqual(1, car.GetComponents<BoxCollider>().Length);
                Assert.AreEqual(4, car.GetComponentsInChildren<WheelCollider>(true).Length);
                Assert.AreEqual(
                    0,
                    car.GetComponentsInChildren<Collider>(true).Length -
                    1 -
                    car.GetComponentsInChildren<WheelCollider>(true).Length,
                    "no collider beyond the chassis box and the four wheels");
                Transform visual = car.transform.Find("chassis-visual");
                Assert.IsNotNull(visual);
                Assert.IsNotNull(visual.GetComponent<VisualOnlyV3>(), "the A09 mesh replaced the cube");
                Assert.AreEqual(1350f, car.GetComponent<Rigidbody>().mass, 1e-3f);
                Bounds bounds = visual.GetComponentInChildren<Renderer>().bounds;
                Assert.Greater(bounds.size.y, 0.5f);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }
    }
}
