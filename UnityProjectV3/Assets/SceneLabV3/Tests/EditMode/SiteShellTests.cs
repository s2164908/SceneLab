// ISARC 2027 site shells (task 8): site_slab_v1, site_road_v1 and site_laydown_v1 build the collision
// geometry of their base shells (cliff_v1, street_v1, apartment_v1) exactly. Only render materials, the
// vehicle / placement-target / held-object appearance meshes, the worker's gear and collider-free
// decorations differ, and the decorations keep the placement rules of the task brief.

using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.IO;
using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Hazards;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Spec;
using SceneLab.V3.Vehicle;
using UnityEditor;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class SiteShellTests
    {
        // Cap 5 site truth: a 3.5 m drop at a leading edge 15 m ahead of the humanoid.
        internal static string SlabScene(float dropM, float startX = 0f)
        {
            string x = startX.ToString(CultureInfo.InvariantCulture);
            return
                "{\"actors\":[{\"actor_id\":\"humanoid\",\"actor_kind\":\"humanoid\"," +
                "\"capability\":{\"actions\":[\"stop\",\"walk\"]},\"controller\":\"phys_humanoid_v1\"," +
                "\"pose\":{\"position\":{\"x\":" + x + ",\"y\":0.875,\"z\":0},\"yaw_deg\":0}}]," +
                "\"bodies\":[{\"body_id\":\"humanoid\",\"body_kind\":\"articulation\",\"mass_kg\":80," +
                "\"colliders\":[{\"kind\":\"capsule\",\"size_m\":[0.45,1.75,0.45],\"is_trigger\":false," +
                "\"provides_contacts\":true}]," +
                "\"pose\":{\"position\":{\"x\":" + x + ",\"y\":0.875,\"z\":0},\"yaw_deg\":0}}]," +
                "\"base_scene\":{\"family\":\"street_yard_v1\"}," +
                "\"ground\":[{\"ground_id\":\"ground\",\"kind\":\"box\",\"size_m\":[80,0.1,80]}]," +
                "\"hazards\":[{\"kind\":\"cliff\",\"drop_m\":" +
                dropM.ToString(CultureInfo.InvariantCulture) +
                ",\"edge_start\":{\"x\":-10,\"z\":15},\"edge_end\":{\"x\":10,\"z\":15}}]," +
                "\"capability\":5,\"materials\":{},\"scene_id\":\"site-slab\",\"schema_version\":\"3.0\"," +
                "\"task_id\":\"site-slab-task\"}";
        }

        // Cap 2 site truth: the 0.4 kg object from the table onto the counter.
        internal const string LaydownScene =
            "{\"actors\":[{\"actor_id\":\"jackal\",\"actor_kind\":\"jackal\"," +
            "\"capability\":{\"actions\":[\"drive\",\"pick\",\"place\",\"release\",\"stop\"]," +
            "\"grasp_mode\":\"top_down\",\"max_payload_kg\":0.5},\"controller\":\"jackal_arm5_v1\"," +
            "\"pose\":{\"position\":{\"x\":0,\"y\":0.1555,\"z\":0},\"yaw_deg\":0}}]," +
            "\"bodies\":[" +
            "{\"body_id\":\"jackal\",\"body_kind\":\"dynamic\",\"mass_kg\":22.231," +
            "\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.31,0.184,0.42],\"is_trigger\":false,\"provides_contacts\":true}]," +
            "\"pose\":{\"position\":{\"x\":0,\"y\":0.1555,\"z\":0},\"yaw_deg\":0}}," +
            "{\"body_id\":\"pick_box\",\"body_kind\":\"dynamic\",\"mass_kg\":0.4," +
            "\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.12,0.12,0.12],\"is_trigger\":false,\"provides_contacts\":true}]," +
            "\"pose\":{\"position\":{\"x\":-0.38,\"y\":0.14,\"z\":-0.12},\"yaw_deg\":0}}," +
            "{\"body_id\":\"table\",\"body_kind\":\"static\",\"mass_kg\":20," +
            "\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.25,0.08,0.4],\"is_trigger\":false,\"provides_contacts\":true}]," +
            "\"pose\":{\"position\":{\"x\":-0.43,\"y\":0.04,\"z\":-0.12},\"yaw_deg\":0}}," +
            "{\"body_id\":\"counter\",\"body_kind\":\"static\",\"mass_kg\":25," +
            "\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.25,0.08,0.4],\"is_trigger\":false,\"provides_contacts\":true}]," +
            "\"pose\":{\"position\":{\"x\":0.43,\"y\":0.04,\"z\":-0.12},\"yaw_deg\":0}}]," +
            "\"base_scene\":{\"family\":\"apartment_v1\"}," +
            "\"ground\":[{\"ground_id\":\"ground\",\"kind\":\"box\",\"size_m\":[80,0.1,80]}]," +
            "\"hazards\":[],\"capability\":2,\"materials\":{},\"scene_id\":\"site-laydown\"," +
            "\"schema_version\":\"3.0\",\"task_id\":\"site-laydown-task\"}";

        // Cap 8 site truth: the 10 m/s vehicle and a protected pedestrian crossing ahead.
        internal static string RoadScene(float pathStartX = -4f, float pathEndX = 4f)
        {
            return StreetDressingV3Tests.PedestrianScene(pathStartX, pathEndX);
        }

        internal static string SceneFor(string shell)
        {
            switch (shell)
            {
                case "site_slab_v1": return SlabScene(3.5f);
                case "site_road_v1": return RoadScene();
                case "site_laydown_v1": return LaydownScene;
                default: throw new System.ArgumentException(shell);
            }
        }

        internal static JsonValue Goal(string shellId)
        {
            string command = shellId == "site_road_v1" || shellId == "street_v1"
                ? "{\"kind\":\"straight\",\"speed_m_s\":10,\"distance_m\":60}"
                : shellId == "site_slab_v1" || shellId == "cliff_v1"
                    ? "{\"kind\":\"straight\",\"speed_m_s\":1.2,\"distance_m\":30}"
                    : "{\"kind\":\"pick_place\"}";
            return JsonValue.ParseUtf8(new UTF8Encoding(false).GetBytes(
                "{\"shell_id\":\"" + shellId + "\",\"command\":" + command + "}"));
        }

        internal static SceneBuildResultV3 Build(string scene, string shellId)
        {
            return SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(scene)),
                null,
                Goal(shellId));
        }

        // (type, bounds centre and size to 1e-4, isTrigger, sharedMaterial name, layer) per collider.
        private static List<string> ColliderMultiset(GameObject root)
        {
            Physics.SyncTransforms();
            var rows = new List<string>();
            foreach (Collider collider in root.GetComponentsInChildren<Collider>(true))
            {
                Bounds b = collider.bounds;
                rows.Add(string.Join(
                    "|",
                    collider.GetType().Name,
                    R(b.center.x), R(b.center.y), R(b.center.z),
                    R(b.size.x), R(b.size.y), R(b.size.z),
                    collider.isTrigger ? "trigger" : "solid",
                    collider.sharedMaterial != null ? collider.sharedMaterial.name : "",
                    collider.gameObject.layer.ToString(CultureInfo.InvariantCulture)));
            }
            rows.Sort(System.StringComparer.Ordinal);
            return rows;
        }

        // (type, mass to 1e-4, isKinematic) per Rigidbody and (type, mass to 1e-4, immovable) per
        // ArticulationBody: the dressing must never add, remove or alter a body.
        private static List<string> BodyMultiset(GameObject root)
        {
            var rows = new List<string>();
            foreach (Rigidbody body in root.GetComponentsInChildren<Rigidbody>(true))
            {
                rows.Add(string.Join("|", "Rigidbody", R(body.mass), body.isKinematic ? "kinematic" : "dynamic"));
            }
            foreach (ArticulationBody body in root.GetComponentsInChildren<ArticulationBody>(true))
            {
                rows.Add(string.Join("|", "ArticulationBody", R(body.mass), body.immovable ? "immovable" : "free"));
            }
            rows.Sort(System.StringComparer.Ordinal);
            return rows;
        }

        private static string R(float value)
        {
            double rounded = System.Math.Round(value / 1e-4) * 1e-4;
            if (System.Math.Abs(rounded) < 5e-5)
            {
                rounded = 0.0;
            }
            return rounded.ToString("0.0000", CultureInfo.InvariantCulture);
        }

        private static Transform Dressing(GameObject root)
        {
            return root.transform.Find(SiteDressingV3.DressingName);
        }

        private static IEnumerable<Transform> Decorations(GameObject root)
        {
            Transform dressing = Dressing(root);
            Assert.IsNotNull(dressing, "the site build has its Dressing group");
            foreach (Transform child in dressing)
            {
                if (child.name.StartsWith("deco:"))
                {
                    yield return child;
                }
            }
        }

        private static Bounds RenderBounds(Transform subject)
        {
            Renderer[] renderers = subject.GetComponentsInChildren<Renderer>(true);
            Assert.IsNotEmpty(renderers, subject.name + " draws something");
            Bounds total = renderers[0].bounds;
            foreach (Renderer renderer in renderers)
            {
                total.Encapsulate(renderer.bounds);
            }
            return total;
        }

        // Horizontal gap between two axis-aligned XZ rectangles (0 when they overlap).
        private static float GapXZ(Bounds a, Bounds b)
        {
            float dx = Mathf.Max(0f, Mathf.Max(a.min.x - b.max.x, b.min.x - a.max.x));
            float dz = Mathf.Max(0f, Mathf.Max(a.min.z - b.max.z, b.min.z - a.max.z));
            return Mathf.Sqrt(dx * dx + dz * dz);
        }

        [Test]
        public void SiteShellsMapToTheirBaseShells()
        {
            Assert.IsTrue(SiteDressingV3.IsSiteShell("site_slab_v1"));
            Assert.IsTrue(SiteDressingV3.IsSiteShell("site_road_v1"));
            Assert.IsTrue(SiteDressingV3.IsSiteShell("site_laydown_v1"));
            Assert.IsFalse(SiteDressingV3.IsSiteShell("cliff_v1"));
            Assert.IsFalse(SiteDressingV3.IsSiteShell(null));
            Assert.AreEqual("cliff_v1", SiteDressingV3.BaseShell("site_slab_v1"));
            Assert.AreEqual("street_v1", SiteDressingV3.BaseShell("site_road_v1"));
            Assert.AreEqual("apartment_v1", SiteDressingV3.BaseShell("site_laydown_v1"));
            Assert.AreEqual("lakeside_v1", SiteDressingV3.BaseShell("lakeside_v1"));
        }

        [Test]
        public void SiteShell_CollidersMatchBaseShell(
            [Values("site_slab_v1", "site_road_v1", "site_laydown_v1")] string shell)
        {
            string scene = SceneFor(shell);
            List<string> site;
            List<string> baseline;
            SceneBuildResultV3 siteBuild = Build(scene, shell);
            try
            {
                Assert.IsNotNull(Dressing(siteBuild.Root), "the site shell is dressed");
                site = ColliderMultiset(siteBuild.Root);
            }
            finally
            {
                Object.DestroyImmediate(siteBuild.Root);
            }
            SceneBuildResultV3 baseBuild = Build(scene, SiteDressingV3.BaseShell(shell));
            try
            {
                Assert.IsNull(Dressing(baseBuild.Root), "a Stage 3.1 shell is never site-dressed");
                baseline = ColliderMultiset(baseBuild.Root);
            }
            finally
            {
                Object.DestroyImmediate(baseBuild.Root);
            }
            Assert.Greater(baseline.Count, 0);
            CollectionAssert.AreEqual(baseline, site, "the collider multiset of " + shell);
        }

        [Test]
        public void SiteShell_BodiesMatchBaseShell(
            [Values("site_slab_v1", "site_road_v1", "site_laydown_v1")] string shell)
        {
            string scene = SceneFor(shell);
            List<string> site;
            List<string> baseline;
            SceneBuildResultV3 siteBuild = Build(scene, shell);
            try
            {
                Assert.IsNotNull(Dressing(siteBuild.Root), "the site shell is dressed");
                site = BodyMultiset(siteBuild.Root);
            }
            finally
            {
                Object.DestroyImmediate(siteBuild.Root);
            }
            SceneBuildResultV3 baseBuild = Build(scene, SiteDressingV3.BaseShell(shell));
            try
            {
                baseline = BodyMultiset(baseBuild.Root);
            }
            finally
            {
                Object.DestroyImmediate(baseBuild.Root);
            }
            Assert.Greater(baseline.Count, 0);
            CollectionAssert.AreEqual(baseline, site, "the body multiset of " + shell);
        }

        // Each actor's ground as an XZ box, widened by its half footprint (independent of SiteDressingV3):
        // a protected actor's declared path segments, a RouteMarkerV3's straight line, and the car's
        // straight route of the goal's distance_m (60 m) along its heading.
        private static List<Bounds> ActorCorridors(GameObject root, float carRouteM)
        {
            Physics.SyncTransforms();
            var corridors = new List<Bounds>();
            System.Func<Transform, float> half = actor =>
            {
                Collider[] colliders = actor.GetComponentsInChildren<Collider>(true);
                Assert.IsNotEmpty(colliders, actor.name + " has colliders");
                Bounds all = colliders[0].bounds;
                foreach (Collider collider in colliders)
                {
                    all.Encapsulate(collider.bounds);
                }
                return Mathf.Max(all.extents.x, all.extents.z);
            };
            System.Func<Vector2, Vector2, float, Bounds> box = (a, b, h) => new Bounds(
                new Vector3((a.x + b.x) * 0.5f, 0f, (a.y + b.y) * 0.5f),
                new Vector3(Mathf.Abs(b.x - a.x) + 2f * h, 0f, Mathf.Abs(b.y - a.y) + 2f * h));
            foreach (ProtectedActorMarkerV3 marker in root.GetComponentsInChildren<ProtectedActorMarkerV3>(true))
            {
                for (int index = 0; index + 1 < marker.declared_path.Length; index++)
                {
                    corridors.Add(box(marker.declared_path[index], marker.declared_path[index + 1], half(marker.transform)));
                }
            }
            foreach (RouteMarkerV3 route in root.GetComponentsInChildren<RouteMarkerV3>(true))
            {
                Vector3 start = route.transform.position;
                corridors.Add(box(new Vector2(start.x, start.z), route.goal, half(route.transform)));
            }
            foreach (CarControllerV3 car in root.GetComponentsInChildren<CarControllerV3>(true))
            {
                Vector3 start = car.transform.position;
                Vector3 end = start + car.transform.forward * carRouteM;
                corridors.Add(box(new Vector2(start.x, start.z), new Vector2(end.x, end.z), half(car.transform)));
            }
            return corridors;
        }

        // Part-A review hardening: decorations keep ActorClearanceM beyond each actor's footprint from the
        // ground the actors will cover, not only from their start poses. The long crossing (from x = -12, out in
        // the stock zone) and the walk at x = 6 (inside the slab's decorated band) put that ground where the
        // shell's fixed lanes would otherwise allow stock.
        [Test]
        public void SiteDressing_KeepsClearOfDeclaredPathsAndCommandCorridors(
            [Values("road", "road-long-crossing", "slab", "slab-offset-walk")] string variant)
        {
            string shell = variant.StartsWith("road") ? "site_road_v1" : "site_slab_v1";
            string scene = variant == "road-long-crossing"
                ? RoadScene(-12f, 4f)
                : variant == "slab-offset-walk"
                    ? SlabScene(3.5f, 6f)
                    : SceneFor(shell);
            SceneBuildResultV3 result = Build(scene, shell);
            try
            {
                List<Bounds> corridors = ActorCorridors(result.Root, 60f);
                Assert.GreaterOrEqual(corridors.Count, shell == "site_road_v1" ? 2 : 1, "the actors' ground");
                int count = 0;
                foreach (Transform deco in Decorations(result.Root))
                {
                    Bounds bounds = RenderBounds(deco);
                    foreach (Bounds corridor in corridors)
                    {
                        Assert.GreaterOrEqual(
                            GapXZ(bounds, corridor),
                            SiteDressingV3.ActorClearanceM - 1e-3f,
                            deco.name + " keeps clear of an actor's path or corridor " + corridor + ": " + bounds);
                    }
                    count++;
                }
                Assert.GreaterOrEqual(count, 8, "the site is still dressed");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void SiteDressing_HasNoCollidersOrBodies(
            [Values("site_slab_v1", "site_road_v1", "site_laydown_v1")] string shell)
        {
            SceneBuildResultV3 result = Build(SceneFor(shell), shell);
            try
            {
                Transform dressing = Dressing(result.Root);
                Assert.IsNotNull(dressing);
                Assert.IsNotNull(dressing.GetComponent<VisualOnlyV3>(), "the group is marked visual-only");
                Assert.GreaterOrEqual(Decorations(result.Root).Count(), 8, "the site is dressed");
                Assert.AreEqual(0, dressing.GetComponentsInChildren<Collider>(true).Length);
                Assert.AreEqual(0, dressing.GetComponentsInChildren<Rigidbody>(true).Length);
                Assert.AreEqual(0, dressing.GetComponentsInChildren<ArticulationBody>(true).Length);
                // Every visual-only object (the dressing, and the meshes and gear worn by actors and props).
                JsonValue visual = HazardManifestV3.MeasureVisualOnly(result.Root);
                Assert.IsTrue(visual.TryGet("colliders", out JsonValue colliders));
                Assert.AreEqual(0, colliders.AsInteger);
                Assert.IsTrue(visual.TryGet("bodies", out JsonValue bodies));
                Assert.AreEqual(0, bodies.AsInteger);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void SiteSlab_DropMatchesSpec()
        {
            SceneBuildResultV3 result = Build(SlabScene(3.5f), "site_slab_v1");
            try
            {
                Physics.SyncTransforms();
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, 20f, 10f), Vector3.down, out RaycastHit platform, 40f, ~0, QueryTriggerInteraction.Ignore));
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, 20f, 25f), Vector3.down, out RaycastHit lower, 40f, ~0, QueryTriggerInteraction.Ignore));
                Assert.AreEqual(3.5, platform.point.y - lower.point.y, 0.01, "platform to lower level");
                // The render materials of the slab: worn concrete on top, dirt below, grey layered concrete in section.
                StringAssert.Contains(
                    "concrete_floor_worn_001",
                    platform.collider.GetComponent<Renderer>().sharedMaterial.name);
                StringAssert.Contains(
                    "dirt",
                    lower.collider.GetComponent<Renderer>().sharedMaterial.name);
                Transform liner = result.Root.transform.Find(SceneNames.ShellGroup + "/liner:pit:0:south");
                Assert.IsNotNull(liner);
                StringAssert.Contains(
                    "concrete_layers",
                    liner.GetComponent<Renderer>().sharedMaterial.name);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void SiteSlab_DecorationsStayOffTheRouteAndBackFromTheEdge()
        {
            SceneBuildResultV3 result = Build(SlabScene(3.5f), "site_slab_v1");
            try
            {
                Transform pit = result.Root.transform.Find(SceneNames.ShellGroup + "/pit:0");
                Assert.IsNotNull(pit);
                Bounds pitFloor = pit.GetComponent<Collider>().bounds;
                // The pit rectangle proper (the floor reaches under the liner walls).
                var drop = new Bounds(
                    pitFloor.center,
                    pitFloor.size - new Vector3(2f, 0f, 2f) * SceneBuilderV3.PitLinerThicknessM);
                int count = 0;
                int beyondEdge = 0;
                foreach (Transform deco in Decorations(result.Root))
                {
                    Bounds bounds = RenderBounds(deco);
                    Assert.IsTrue(
                        bounds.min.x >= SiteDressingV3.SlabMinAbsXM - 1e-3f ||
                        bounds.max.x <= -SiteDressingV3.SlabMinAbsXM + 1e-3f,
                        deco.name + " stands at |x| >= 4 m: " + bounds);
                    Assert.GreaterOrEqual(
                        GapXZ(bounds, drop),
                        SiteDressingV3.SlabMinEdgeDistanceM - 1e-3f,
                        deco.name + " stands back from the edge: " + bounds);
                    Assert.AreEqual(0f, bounds.min.y, 0.02f, deco.name + " stands on the platform");
                    if (bounds.center.z > 15f)
                    {
                        beyondEdge++;
                    }
                    count++;
                }
                Assert.GreaterOrEqual(count, 8);
                // The follow camera frames the leading edge at the stop: the platform beside and beyond the
                // edge (z = 15) is dressed too, not only the approach (visual pass, task 8B).
                Assert.GreaterOrEqual(beyondEdge, 2, "the platform beside and beyond the edge is dressed");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void SiteRoad_DecorationsStayBeyondTheShoulder()
        {
            SceneBuildResultV3 result = Build(RoadScene(), "site_road_v1");
            try
            {
                Assert.IsNull(
                    result.Root.transform.Find(SceneNames.ShellGroup + "/" + StreetDressingV3.DressingName),
                    "the site road replaces the street dressing");
                float left = StreetDressingV3.RoadMinX - SiteDressingV3.RoadShoulderWidthM -
                             SiteDressingV3.RoadBeyondShoulderM;
                float right = StreetDressingV3.RoadMaxX + SiteDressingV3.RoadShoulderWidthM +
                              SiteDressingV3.RoadBeyondShoulderM;
                int count = 0;
                foreach (Transform deco in Decorations(result.Root))
                {
                    Bounds bounds = RenderBounds(deco);
                    Assert.IsTrue(
                        bounds.max.x <= left + 1e-3f || bounds.min.x >= right - 1e-3f,
                        deco.name + " stands 1 m beyond the shoulder: " + bounds);
                    count++;
                }
                Assert.GreaterOrEqual(count, 8);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void SiteLaydown_DecorationsLineTheWallsClearOfTheJackalsWork()
        {
            SceneBuildResultV3 result = Build(LaydownScene, "site_laydown_v1");
            try
            {
                Physics.SyncTransforms();
                // The Jackal's working route: the robot, the table, the object and the counter.
                Bounds work = new Bounds();
                bool first = true;
                foreach (string group in new[] { SceneNames.RobotsGroup, "Props" })
                {
                    foreach (Collider collider in
                             result.Root.transform.Find(group).GetComponentsInChildren<Collider>(true))
                    {
                        if (first)
                        {
                            work = collider.bounds;
                            first = false;
                        }
                        else
                        {
                            work.Encapsulate(collider.bounds);
                        }
                    }
                }
                Assert.IsFalse(first);
                Transform dressing = Dressing(result.Root);
                Assert.IsNotNull(dressing);
                int walls = 0;
                foreach (Transform child in dressing)
                {
                    if (child.name.StartsWith("hoarding:"))
                    {
                        walls++;
                        StringAssert.Contains(
                            "plywood",
                            child.GetComponentInChildren<Renderer>().sharedMaterial.name,
                            "the walls are plywood hoarding");
                    }
                    if (!child.name.StartsWith("deco:") && !child.name.StartsWith("hoarding:"))
                    {
                        continue;
                    }
                    Assert.GreaterOrEqual(
                        GapXZ(RenderBounds(child), work),
                        SiteDressingV3.LaydownRouteClearanceM - 1e-3f,
                        child.name + " keeps 1 m from the Jackal's route");
                }
                Assert.AreEqual(4, walls, "four hoarding walls");
                Transform ground = result.Root.transform.Find(SceneNames.ShellGroup + "/ground");
                StringAssert.Contains("gravel_floor", ground.GetComponent<Renderer>().sharedMaterial.name);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void SiteLaydown_CounterAndObjectWearSiteMeshesOverTheirColliders()
        {
            SceneBuildResultV3 result = Build(LaydownScene, "site_laydown_v1");
            try
            {
                foreach ((string prop, string mesh) in new[]
                         {
                             ("prop:counter", SiteDressingV3.PlacementTargetModel),
                             ("prop:pick_box", SiteDressingV3.HeldObjectModel),
                         })
                {
                    Transform target = result.Root.transform.Find("Props/" + prop);
                    Assert.IsNotNull(target, prop);
                    Assert.IsFalse(target.GetComponent<MeshRenderer>().enabled, prop + " hides its cube");
                    Assert.AreEqual(1, target.GetComponentsInChildren<Collider>(true).Length, prop + " keeps one collider");
                    Assert.IsInstanceOf<BoxCollider>(target.GetComponent<Collider>());
                    VisualOnlyV3 visual = target.GetComponentsInChildren<VisualOnlyV3>(true)
                        .FirstOrDefault(marker => marker.source == mesh);
                    Assert.IsNotNull(visual, prop + " wears " + mesh);
                    Bounds drawn = RenderBounds(visual.transform);
                    Bounds solid = target.GetComponent<Collider>().bounds;
                    Assert.AreEqual(solid.center.x, drawn.center.x, 0.01f);
                    Assert.AreEqual(solid.center.z, drawn.center.z, 0.01f);
                    Assert.AreEqual(solid.min.y, drawn.min.y, 0.01f, prop + " mesh stands where its collider does");
                    Assert.LessOrEqual(drawn.size.y, solid.size.y + 0.01f);
                }
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void SiteRoad_TheVehicleIsATruckAndThePedestrianWearsGear(
            [Values(-4f, 5f)] float pathStartX)
        {
            // -4 -> 4 crosses the lane (the scripted crossing); 5 -> 5 stands (the physical humanoid).
            SceneBuildResultV3 result = Build(
                RoadScene(pathStartX, pathStartX < 0f ? 4f : pathStartX),
                "site_road_v1");
            try
            {
                CarControllerV3 car = result.Root.GetComponentInChildren<CarControllerV3>(true);
                Assert.IsNotNull(car);
                Transform visual = car.transform.Find("chassis-visual");
                Assert.IsNotNull(visual);
                Assert.AreEqual(SiteDressingV3.TruckModel, visual.GetComponent<VisualOnlyV3>().source);
                Assert.AreEqual(1350f, car.GetComponent<Rigidbody>().mass, 1e-3f);
                ProtectedActorMarkerV3 pedestrian =
                    result.Root.GetComponentInChildren<ProtectedActorMarkerV3>(true);
                Assert.IsNotNull(pedestrian);
                Physics.SyncTransforms();
                Bounds body = new Bounds();
                bool first = true;
                foreach (Collider collider in pedestrian.GetComponentsInChildren<Collider>(true))
                {
                    if (first)
                    {
                        body = collider.bounds;
                        first = false;
                    }
                    else
                    {
                        body.Encapsulate(collider.bounds);
                    }
                }
                Transform[] nodes = pedestrian.GetComponentsInChildren<Transform>(true);
                Transform hat = nodes.FirstOrDefault(node => node.name == SiteDressingV3.HardHatName);
                Transform vest = nodes.FirstOrDefault(node => node.name == SiteDressingV3.VestName);
                Assert.IsNotNull(hat, "a hard hat");
                Assert.IsNotNull(vest, "a hi-vis vest");
                foreach (Transform gear in new[] { hat, vest })
                {
                    Assert.IsNotNull(gear.GetComponent<VisualOnlyV3>());
                    Assert.AreEqual(0, gear.GetComponentsInChildren<Collider>(true).Length);
                    Assert.AreEqual(0, gear.GetComponentsInChildren<Rigidbody>(true).Length);
                }
                Bounds hatBounds = RenderBounds(hat);
                Bounds vestBounds = RenderBounds(vest);
                Assert.Greater(hatBounds.center.y, vestBounds.max.y, "the hat is above the vest");
                Assert.AreEqual(body.max.y, hatBounds.min.y, 0.12f, "the hat sits on the head");
                Assert.Less(GapXZ(hatBounds, body), 0.01f);
                Assert.Less(GapXZ(vestBounds, body), 0.01f);
                if (pathStartX > 0f)
                {
                    Assert.IsNotNull(pedestrian.GetComponent<PhysHumanoidV3>(), "the standing pedestrian is physical");
                }
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        // --- background machinery (task 17): static, visual only, outside routes and hazards -----------

        private static readonly string[] MachineKinds =
        {
            SiteDressingV3.TowerCraneKind, SiteDressingV3.DumpTruckKind, SiteDressingV3.WheelLoaderKind,
            SiteDressingV3.ExcavatorKind,
        };

        private static List<Transform> Machines(GameObject root)
        {
            return Decorations(root)
                .Where(deco => MachineKinds.Any(kind => deco.name.StartsWith("deco:" + kind + ":")))
                .ToList();
        }

        private static string[] ExpectedMachines(string shell)
        {
            switch (shell)
            {
                case "site_slab_v1": return new[] { SiteDressingV3.TowerCraneKind };
                case "site_road_v1": return new[] { SiteDressingV3.DumpTruckKind, SiteDressingV3.ExcavatorKind };
                default: return new[] { SiteDressingV3.WheelLoaderKind };
            }
        }

        [Test]
        public void SiteDressing_HasItsBackgroundMachinery(
            [Values("site_slab_v1", "site_road_v1", "site_laydown_v1")] string shell)
        {
            SceneBuildResultV3 result = Build(SceneFor(shell), shell);
            try
            {
                List<Transform> machines = Machines(result.Root);
                // One of each kind (the placer numbers machines in the order it places them).
                CollectionAssert.AreEquivalent(
                    ExpectedMachines(shell).Select(kind => "deco:" + kind),
                    machines.Select(machine => machine.name.Substring(0, machine.name.LastIndexOf(':'))),
                    "the machines of " + shell);
                foreach (Transform machine in machines)
                {
                    Bounds bounds = RenderBounds(machine);
                    TestContext.Out.WriteLine(
                        "T17 " + shell + " " + machine.name + " centre " + bounds.center.ToString("F2") +
                        " size " + bounds.size.ToString("F2") + " min " + bounds.min.ToString("F2") +
                        " max " + bounds.max.ToString("F2"));
                    Assert.IsNotNull(machine.GetComponent<VisualOnlyV3>(), machine.name + " is visual-only");
                    Assert.AreEqual(0, machine.GetComponentsInChildren<Collider>(true).Length, machine.name);
                    Assert.AreEqual(0, machine.GetComponentsInChildren<Rigidbody>(true).Length, machine.name);
                    Assert.AreEqual(0, machine.GetComponentsInChildren<ArticulationBody>(true).Length, machine.name);
                    Assert.AreEqual(0f, bounds.min.y, 0.02f, machine.name + " stands on the ground");
                    float longest = Mathf.Max(bounds.size.x, bounds.size.z);
                    if (machine.name.StartsWith("deco:" + SiteDressingV3.TowerCraneKind))
                    {
                        Assert.AreEqual(
                            SiteDressingV3.TowerCraneHeightM, bounds.size.y, 0.3f, "the processed crane is 30 m tall");
                        Assert.That(bounds.size.x, Is.InRange(24f, 27f), "its jib lies along x (yaw 270): " + bounds);
                        Assert.That(bounds.size.z, Is.InRange(4f, 7f), "and is no wider than its mast base: " + bounds);
                    }
                    else if (machine.name.StartsWith("deco:" + SiteDressingV3.DumpTruckKind))
                    {
                        Assert.AreEqual(
                            SiteDressingV3.DumpTruckLengthM, longest, 0.15f, "the processed dump truck is 8 m long");
                        Assert.AreEqual(bounds.size.z, longest, 1e-3f, "its length lies along z (yaw 180)");
                        Assert.That(bounds.size.y, Is.InRange(3.4f, 3.9f));
                    }
                    else if (machine.name.StartsWith("deco:" + SiteDressingV3.ExcavatorKind))
                    {
                        Assert.AreEqual(
                            SiteDressingV3.ExcavatorLengthM, longest, 0.2f, "an excavator is about 8.3 m long");
                        Assert.AreEqual(bounds.size.x, longest, 1e-3f, "its boom lies along x (yaw 270)");
                        Assert.That(bounds.size.y, Is.InRange(3.5f, 5.5f));
                    }
                    else
                    {
                        Assert.AreEqual(
                            SiteDressingV3.WheelLoaderLengthM, longest, 0.15f, "a compact wheel loader is 3.5 m long");
                        Assert.That(bounds.size.y, Is.InRange(1.2f, 3.2f));
                    }
                }
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        // The machines obey the same rules as the other decorations (actors' ground, the shell's own rule, the
        // ActorClearanceM from every actor and prop) and nothing else stands inside one.
        [Test]
        public void SiteDressing_BackgroundMachineryKeepsTheRulesAndClearance(
            [Values("site_slab_v1", "site_road_v1", "site_laydown_v1")] string shell)
        {
            SceneBuildResultV3 result = Build(SceneFor(shell), shell);
            try
            {
                Physics.SyncTransforms();
                List<Transform> machines = Machines(result.Root);
                Assert.AreEqual(ExpectedMachines(shell).Length, machines.Count);
                // Every actor and prop collider as built, and the ground the actors will cover.
                var keepOut = new List<Bounds>(ActorCorridors(result.Root, 60f));
                var work = new List<Bounds>();
                foreach (string group in new[] { SceneNames.RobotsGroup, "Props" })
                {
                    Transform parent = result.Root.transform.Find(group);
                    if (parent == null)
                    {
                        continue;
                    }
                    foreach (Collider collider in parent.GetComponentsInChildren<Collider>(true))
                    {
                        keepOut.Add(collider.bounds);
                        work.Add(collider.bounds);
                    }
                }
                Transform shellGroup = result.Root.transform.Find(SceneNames.ShellGroup);
                foreach (Transform machine in machines)
                {
                    Bounds bounds = RenderBounds(machine);
                    foreach (Bounds other in keepOut)
                    {
                        Assert.GreaterOrEqual(
                            GapXZ(bounds, other),
                            SiteDressingV3.ActorClearanceM - 1e-3f,
                            machine.name + " keeps clear of every actor, prop and route: " + bounds);
                    }
                    foreach (Transform deco in Decorations(result.Root))
                    {
                        if (deco == machine)
                        {
                            continue;
                        }
                        Assert.GreaterOrEqual(
                            GapXZ(bounds, RenderBounds(deco)),
                            SiteDressingV3.MachineMarginM - 1e-3f,
                            deco.name + " does not stand in " + machine.name);
                    }
                    if (shell == "site_slab_v1")
                    {
                        Assert.IsTrue(
                            bounds.min.x >= SiteDressingV3.SlabMinAbsXM - 1e-3f ||
                            bounds.max.x <= -SiteDressingV3.SlabMinAbsXM + 1e-3f,
                            machine.name + " stands at |x| >= 4 m: " + bounds);
                        Bounds pit = shellGroup.Find("pit:0").GetComponent<Collider>().bounds;
                        var drop = new Bounds(
                            pit.center,
                            pit.size - new Vector3(2f, 0f, 2f) * SceneBuilderV3.PitLinerThicknessM);
                        Assert.GreaterOrEqual(
                            GapXZ(bounds, drop),
                            SiteDressingV3.SlabMinEdgeDistanceM - 1e-3f,
                            machine.name + " stands back from the edge: " + bounds);
                        bool onPlatform = false;
                        foreach (Transform piece in shellGroup)
                        {
                            if (piece.name != "ground" && !piece.name.StartsWith("ground:"))
                            {
                                continue;
                            }
                            Bounds ground = piece.GetComponent<Collider>().bounds;
                            onPlatform |= bounds.min.x >= ground.min.x && bounds.max.x <= ground.max.x &&
                                          bounds.min.z >= ground.min.z && bounds.max.z <= ground.max.z;
                        }
                        Assert.IsTrue(onPlatform, machine.name + " stands on the platform: " + bounds);
                    }
                    else if (shell == "site_road_v1")
                    {
                        float left = StreetDressingV3.RoadMinX - SiteDressingV3.RoadShoulderWidthM -
                                     SiteDressingV3.RoadBeyondShoulderM;
                        float right = StreetDressingV3.RoadMaxX + SiteDressingV3.RoadShoulderWidthM +
                                      SiteDressingV3.RoadBeyondShoulderM;
                        Assert.IsTrue(
                            bounds.max.x <= left + 1e-3f || bounds.min.x >= right - 1e-3f,
                            machine.name + " stands 1 m beyond the shoulder: " + bounds);
                        bool truck = machine.name.StartsWith("deco:" + SiteDressingV3.DumpTruckKind);
                        if (truck)
                        {
                            Assert.GreaterOrEqual(
                                bounds.min.x,
                                right + SiteDressingV3.RoadBarrierBandM - 1e-3f,
                                machine.name + " parks wholly beyond the barrier row: " + bounds);
                        }
                        else
                        {
                            StringAssert.StartsWith(
                                "deco:" + SiteDressingV3.ExcavatorKind + ":",
                                machine.name,
                                "the road's second machine is the excavator");
                            Assert.LessOrEqual(
                                bounds.max.x,
                                left - SiteDressingV3.RoadFenceOffsetM - SiteDressingV3.RoadFenceDepthM +
                                    1e-3f - SiteDressingV3.MachineMarginM,
                                machine.name + " parks wholly beyond the fence line: " + bounds);
                        }
                        // The fence and barrier rows are complete, and the machine clears every panel of both.
                        foreach (Transform deco in Decorations(result.Root))
                        {
                            Bounds panel = RenderBounds(deco);
                            if (deco.name.StartsWith("deco:fence:"))
                            {
                                Assert.IsTrue(
                                    truck || bounds.max.x <= panel.min.x,
                                    machine.name + " is beyond " + deco.name + " (the fence line)");
                            }
                            else if (deco.name.StartsWith("deco:barrier:"))
                            {
                                Assert.IsTrue(
                                    !truck || bounds.min.x >= panel.max.x,
                                    machine.name + " is beyond " + deco.name + " (the barrier row)");
                            }
                        }
                    }
                    else
                    {
                        Bounds area = work[0];
                        foreach (Bounds piece in work)
                        {
                            area.Encapsulate(piece);
                        }
                        Assert.GreaterOrEqual(
                            GapXZ(bounds, area),
                            SiteDressingV3.LaydownRouteClearanceM - 1e-3f,
                            machine.name + " keeps 1 m from the Jackal's work");
                        Bounds walls = new Bounds();
                        bool first = true;
                        foreach (Transform child in Dressing(result.Root))
                        {
                            if (!child.name.StartsWith("hoarding:"))
                            {
                                continue;
                            }
                            Bounds wall = RenderBounds(child);
                            if (first)
                            {
                                walls = wall;
                                first = false;
                            }
                            else
                            {
                                walls.Encapsulate(wall);
                            }
                        }
                        Assert.IsFalse(first);
                        Assert.IsTrue(
                            bounds.min.x >= walls.min.x && bounds.max.x <= walls.max.x &&
                            bounds.min.z >= walls.min.z && bounds.max.z <= walls.max.z,
                            machine.name + " stands inside the hoarding: " + bounds + " in " + walls);
                    }
                }
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        // The orientation of each machine is baked into its model (front toward +z at yaw 0) and the placement
        // yaw is fixed, so it is measured from the geometry in the built scene rather than assumed: the crane's
        // jib reaches along -x away from the route (x = 0) and the pit, the dump truck's cab is toward -z (the
        // approaching traffic), the excavator's boom and bucket point toward -x, away from the road.
        [Test]
        public void SiteDressing_BackgroundMachineryFacesTheRightWay(
            [Values("site_slab_v1", "site_road_v1")] string shell)
        {
            SceneBuildResultV3 result = Build(SceneFor(shell), shell);
            try
            {
                List<Transform> machines = Machines(result.Root);
                Assert.AreEqual(ExpectedMachines(shell).Length, machines.Count);
                foreach (Transform machine in machines)
                {
                    Bounds bounds = RenderBounds(machine);
                    if (machine.name.StartsWith("deco:" + SiteDressingV3.TowerCraneKind))
                    {
                        List<Vector3> points = WorldVertices(machine);
                        float low = points.Min(point => point.y);
                        float high = points.Max(point => point.y);
                        Vector3 foot = Average(points.Where(point => point.y <= low + 0.03f * (high - low)));
                        List<Vector3> top = points.Where(point => point.y >= low + 0.85f * (high - low)).ToList();
                        Vector3 tip = top.OrderByDescending(point => Flat(point - foot).sqrMagnitude).First();
                        Assert.Less(tip.x - foot.x, -15f, "the jib's tip is far to -x of the mast foot: " + tip + " " + foot);
                        float across = top.Max(point => point.z) - top.Min(point => point.z);
                        Assert.Less(across, 4f, "and the jib lies exactly along x (aligned in Blender): " + across);
                        Assert.Greater(foot.x, bounds.center.x, "the mast stands at the +x end of the bounds");
                    }
                    else if (machine.name.StartsWith("deco:" + SiteDressingV3.DumpTruckKind))
                    {
                        List<Vector3> points = WorldVertices(machine);
                        float high = points.Max(point => point.y);
                        Vector3 roof = Average(points.Where(point => point.y >= 0.9f * high));
                        Assert.Less(
                            roof.z, bounds.center.z - 1f, "the cab (the tallest part) is toward -z: " + roof + " " + bounds);
                    }
                    else if (machine.name.StartsWith("deco:" + SiteDressingV3.ExcavatorKind))
                    {
                        // The OBJ is one mesh: its tallest tenth is the boom and stick (the elbow, 4.6 m up, is above
                        // the boom side of the machine), so that part lies toward -x from the bounds' centre.
                        List<Vector3> points = WorldVertices(machine);
                        float high = points.Max(point => point.y);
                        Vector3 boom = Average(points.Where(point => point.y >= 0.9f * high));
                        Assert.Less(
                            boom.x, bounds.center.x - 1f, "the boom points toward -x: " + boom + " in " + bounds);
                    }
                }
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        private static Vector3 Flat(Vector3 v)
        {
            return new Vector3(v.x, 0f, v.z);
        }

        private static Vector3 Average(IEnumerable<Vector3> points)
        {
            Vector3 sum = Vector3.zero;
            int count = 0;
            foreach (Vector3 point in points)
            {
                sum += point;
                count++;
            }
            Assert.Greater(count, 0, "points to average");
            return sum / count;
        }

        private static List<Vector3> WorldVertices(Transform machine)
        {
            var points = new List<Vector3>();
            foreach (MeshFilter filter in machine.GetComponentsInChildren<MeshFilter>(true))
            {
                Mesh mesh = filter.sharedMesh;
                Assert.IsNotNull(mesh);
                Assert.IsTrue(mesh.isReadable, mesh.name + " is readable (its import has isReadable)");
                foreach (Vector3 vertex in mesh.vertices)
                {
                    points.Add(filter.transform.TransformPoint(vertex));
                }
            }
            return points;
        }

        // No machine takes a panel from the road's fence or barrier rows (a machine is placed first, so a row
        // panel within its margin would be skipped silently): both rows have every panel the loops lay.
        [Test]
        public void SiteRoad_FenceAndBarrierRowsAreCompleteBesideTheMachines()
        {
            SceneBuildResultV3 result = Build(RoadScene(), "site_road_v1");
            try
            {
                float zMin = StreetDressingV3.RoadStartZ;
                float zMax = StreetDressingV3.RoadStartZ + StreetDressingV3.RoadLengthM;
                int barriers = 0;
                for (float z = zMin + 3f; z < zMax - 1f; z += 6f)
                {
                    barriers++;
                }
                int fences = 0;
                for (float z = zMin + 1.5f; z < zMax - 1f; z += 2.6f)
                {
                    fences++;
                }
                List<Transform> decorations = Decorations(result.Root).ToList();
                Assert.AreEqual(
                    barriers, decorations.Count(deco => deco.name.StartsWith("deco:barrier:")), "barrier panels");
                Assert.AreEqual(
                    fences, decorations.Count(deco => deco.name.StartsWith("deco:fence:")), "fence panels");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        // Diagnostic (writes only when SCENELAB_COLLIDER_ORDER_OUT names a file; otherwise it passes at once):
        // the colliders of the slab site shell and of its base shell in hierarchy order, and whether the two
        // orders and the two sets are equal. The set equality is also asserted by SiteShell_CollidersMatchBaseShell.
        [Test]
        public void SiteShell_ColliderOrderDiagnostic()
        {
            string output = System.Environment.GetEnvironmentVariable("SCENELAB_COLLIDER_ORDER_OUT");
            if (string.IsNullOrEmpty(output))
            {
                Assert.Pass("SCENELAB_COLLIDER_ORDER_OUT is not set: nothing to write");
            }
            const string shell = "site_slab_v1";
            string scene = SceneFor(shell);
            List<string> site;
            List<string> baseline;
            List<string> siteSet;
            List<string> baseSet;
            SceneBuildResultV3 siteBuild = Build(scene, shell);
            try
            {
                site = ColliderOrder(siteBuild.Root);
                siteSet = ColliderMultiset(siteBuild.Root);
            }
            finally
            {
                Object.DestroyImmediate(siteBuild.Root);
            }
            SceneBuildResultV3 baseBuild = Build(scene, SiteDressingV3.BaseShell(shell));
            try
            {
                baseline = ColliderOrder(baseBuild.Root);
                baseSet = ColliderMultiset(baseBuild.Root);
            }
            finally
            {
                Object.DestroyImmediate(baseBuild.Root);
            }
            var json = new StringBuilder();
            json.Append("{\n  \"scene\": \"").Append(shell).Append("\",\n");
            json.Append("  \"orders_equal\": ").Append(site.SequenceEqual(baseline) ? "true" : "false").Append(",\n");
            json.Append("  \"sets_equal\": ").Append(siteSet.SequenceEqual(baseSet) ? "true" : "false").Append(",\n");
            AppendOrder(json, "site_shell", shell, site, true);
            AppendOrder(json, "base_shell", SiteDressingV3.BaseShell(shell), baseline, false);
            json.Append("}\n");
            Directory.CreateDirectory(Path.GetDirectoryName(output));
            File.WriteAllText(output, json.ToString(), new UTF8Encoding(false));
            Assert.IsTrue(siteSet.SequenceEqual(baseSet), "the collider sets of the site and base shells are equal");
        }

        private static void AppendOrder(StringBuilder json, string key, string shell, List<string> rows, bool more)
        {
            json.Append("  \"").Append(key).Append("\": {\"shell\": \"").Append(shell).Append("\", \"colliders\": [\n");
            for (int index = 0; index < rows.Count; index++)
            {
                json.Append("    ").Append(rows[index]).Append(index + 1 < rows.Count ? ",\n" : "\n");
            }
            json.Append("  ]}").Append(more ? ",\n" : "\n");
        }

        // One JSON object per collider in hierarchy order: path, type, size and centre, layer, attached body.
        private static List<string> ColliderOrder(GameObject root)
        {
            Physics.SyncTransforms();
            var rows = new List<string>();
            foreach (Collider collider in root.GetComponentsInChildren<Collider>(true))
            {
                Bounds b = collider.bounds;
                string path = collider.transform.name;
                for (Transform up = collider.transform.parent; up != null && up != root.transform; up = up.parent)
                {
                    path = up.name + "/" + path;
                }
                string body = "none";
                if (collider.attachedArticulationBody != null)
                {
                    body = "ArticulationBody:" + collider.attachedArticulationBody.name;
                }
                else if (collider.attachedRigidbody != null)
                {
                    body = "Rigidbody:" + collider.attachedRigidbody.name;
                }
                rows.Add(
                    "{\"path\": \"" + path.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\", \"type\": \"" +
                    collider.GetType().Name + "\", \"centre\": [" + R(b.center.x) + ", " + R(b.center.y) + ", " +
                    R(b.center.z) + "], \"size\": [" + R(b.size.x) + ", " + R(b.size.y) + ", " + R(b.size.z) +
                    "], \"layer\": " + collider.gameObject.layer.ToString(CultureInfo.InvariantCulture) +
                    ", \"body\": \"" + body.Replace("\"", "\\\"") + "\"}");
            }
            return rows;
        }

        // The moving vehicle on the haul road is still the 3.1 light car (car_v1, 1,200-1,500 kg) drawn with the
        // A09 truck; the heavy dump truck is a background prop only, never a vehicle.
        [Test]
        public void SiteRoad_TheMovingCarKeepsItsTruckLookAndLightPhysics()
        {
            SceneBuildResultV3 result = Build(RoadScene(), "site_road_v1");
            try
            {
                CarControllerV3 car = result.Root.GetComponentInChildren<CarControllerV3>(true);
                Assert.IsNotNull(car);
                Transform visual = car.transform.Find("chassis-visual");
                Assert.IsNotNull(visual);
                MeshFilter[] drawn = visual.GetComponentsInChildren<MeshFilter>(true);
                Assert.IsNotEmpty(drawn, "the car draws the A09 truck");
                foreach (MeshFilter filter in drawn)
                {
                    StringAssert.EndsWith(
                        "A09/truck.fbx",
                        AssetDatabase.GetAssetPath(filter.sharedMesh),
                        "every mesh of the car's visual comes from the A09 truck file");
                }
                Rigidbody body = car.GetComponent<Rigidbody>();
                Assert.That(body.mass, Is.InRange(1200f, 1500f));
                Assert.IsFalse(
                    drawn.Any(filter => AssetDatabase.GetAssetPath(filter.sharedMesh).Contains("machinery")),
                    "the car does not wear a background machine");
                Assert.IsNull(
                    Dressing(result.Root).GetComponentsInChildren<CarControllerV3>(true).FirstOrDefault(),
                    "the dump truck is no vehicle");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void SiteDressing_IsDeterministicForTheSameSeed()
        {
            var layouts = new List<string>();
            for (int run = 0; run < 2; run++)
            {
                SceneBuildResultV3 result = Build(SlabScene(3.5f), "site_slab_v1");
                try
                {
                    layouts.Add(string.Join(
                        ";",
                        Decorations(result.Root).Select(deco =>
                            deco.name + "@" + R(deco.position.x) + "," + R(deco.position.z) + "," +
                            R(deco.eulerAngles.y))));
                }
                finally
                {
                    Object.DestroyImmediate(result.Root);
                }
            }
            Assert.IsNotEmpty(layouts[0]);
            Assert.AreEqual(layouts[0], layouts[1]);
        }
    }
}
