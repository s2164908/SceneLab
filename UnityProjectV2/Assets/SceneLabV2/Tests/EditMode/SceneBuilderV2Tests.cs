// EditMode tests of the v2 builder's phases, naming and derivations (S3-B23).
//
// Spec-agnostic: each test iterates whatever entities the supplied spec has.

using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V2.Editor.Build;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V2.Spec;
using UnityEngine;
using UnityEngine.AI;

namespace SceneLab.V2.EditModeTests
{
    public sealed class SceneBuilderV2Tests
    {
        [TearDown]
        public void RemoveRoots()
        {
            foreach (var candidate in Object.FindObjectsByType<GameObject>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                if (candidate != null && candidate.transform.parent == null && candidate.name == SceneNames.Root)
                {
                    Object.DestroyImmediate(candidate);
                }
            }
        }

        private static SceneBuildResult Build(SceneSpecV2Dto spec)
        {
            return SceneBuilderV2.Construct(spec, TestSpec.Options());
        }

        [Test]
        public void Builder_LogsPhasesP0ToP9_InOrder()
        {
            var build = Build(TestSpec.Load());
            Assert.AreEqual(PhaseLog.Phases.Length, build.Phases.Records.Count);
            for (int i = 0; i < PhaseLog.Phases.Length; i++)
            {
                Assert.AreEqual("P" + i, build.Phases.Records[i].Phase);
                Assert.AreNotEqual(PhaseStatus.Failed, build.Phases.Records[i].Status, build.Phases.Records[i].Phase);
            }
            Assert.IsFalse(build.Phases.Failed);
        }

        [Test]
        public void EveryEntity_IsNamedByItsId_AndCarriesItsPointer()
        {
            var spec = TestSpec.Load();
            var build = Build(spec);
            foreach (string id in spec.objects.Keys)
            {
                AssertEntity(build, "/objects/" + JsonValue.EscapePointer(id), SceneNames.Object(id), SceneNames.ObjectsGroup);
            }
            foreach (string id in spec.robots.Keys)
            {
                AssertEntity(build, "/robots/" + JsonValue.EscapePointer(id), SceneNames.Robot(id), SceneNames.RobotsGroup);
            }
            foreach (string id in spec.lighting.lights.Keys)
            {
                string pointer = "/lighting/lights/" + JsonValue.EscapePointer(id);
                Assert.IsTrue(build.Entities.ContainsKey(pointer), pointer);
                Assert.AreEqual(SceneNames.Light(id), build.Entities[pointer].name);
            }
            Assert.AreEqual(SceneNames.Sun, build.Entities["/lighting/sun"].name);
        }

        private static void AssertEntity(SceneBuildResult build, string pointer, string name, string group)
        {
            Assert.IsTrue(build.Entities.TryGetValue(pointer, out var go), $"{pointer} was not built");
            Assert.AreEqual(name, go.name);
            Assert.AreEqual(group, go.transform.parent.name);
            var entity = go.GetComponent<SceneEntity>();
            Assert.IsNotNull(entity, $"{name} has no SceneEntity");
            Assert.AreEqual(pointer, entity.pointer);
        }

        [Test]
        public void RebuildTwice_GivesOneRootAndAnIdenticalHierarchy()
        {
            var spec = TestSpec.Load();
            string first = HierarchyLog.Inspect(Build(spec), spec.scene_id, spec.family, null).ToCanonicalString();
            var second = Build(spec);
            int roots = 0;
            foreach (var candidate in Object.FindObjectsByType<GameObject>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                if (candidate.transform.parent == null && candidate.name == SceneNames.Root)
                {
                    roots++;
                }
            }
            Assert.AreEqual(1, roots, "rebuilding must replace, not duplicate, the root");
            Assert.AreEqual(first, HierarchyLog.Inspect(second, spec.scene_id, spec.family, null).ToCanonicalString());
        }

        [Test]
        public void NavRole_DerivesLayerBakeAndObstacle()
        {
            var spec = TestSpec.Load();
            var build = Build(spec);
            foreach (var entry in spec.objects)
            {
                var go = build.Entities["/objects/" + JsonValue.EscapePointer(entry.Key)];
                bool isStatic = entry.Value.physics.role == PhysicsDto.Static && entry.Value.motion.kind == MotionDto.None;
                // a hinged mover carries its obstacle on its leaf (HingedMover_CarvesWithItsLeaf), any other object on itself
                var obstacle = go.GetComponent<NavMeshObstacle>();
                if (obstacle == null && go.transform.Find("hinge/leaf") != null)
                {
                    obstacle = go.transform.Find("hinge/leaf").GetComponent<NavMeshObstacle>();
                }
                string layer = LayerMask.LayerToName(go.layer);
                switch (entry.Value.nav.role)
                {
                    case NavDto.ObstacleStatic:
                        Assert.AreEqual(isStatic ? SceneLayers.Furniture : SceneLayers.Mover, layer, entry.Key);
                        if (isStatic)
                        {
                            Assert.IsNull(obstacle, $"{entry.Key}: a baked static obstacle needs no NavMeshObstacle");
                        }
                        else
                        {
                            Assert.IsNotNull(obstacle, entry.Key);
                            Assert.IsFalse(obstacle.carving, $"{entry.Key}: obstacle_static movers do not carve");
                        }
                        break;
                    case NavDto.ObstacleCarving:
                        Assert.AreEqual(isStatic ? SceneLayers.NavCarving : SceneLayers.Mover, layer, entry.Key);
                        Assert.IsNotNull(obstacle, entry.Key);
                        Assert.IsTrue(obstacle.carving, entry.Key);
                        break;
                    default:
                        Assert.AreEqual(isStatic ? SceneLayers.NavIgnored : SceneLayers.Mover, layer, entry.Key);
                        Assert.IsNull(obstacle, entry.Key);
                        break;
                }
            }
            foreach (string included in spec.navigation.include_layers)
            {
                // Spec layer names (shell, floor, furniture) map onto bakeable template layers.
                Assert.IsTrue(SceneBuilderV2.NavLayers.TryGetValue(included, out string templateLayer), included);
                CollectionAssert.Contains(SceneLayers.Bakeable, templateLayer);
            }
        }

        [Test]
        public void NoMissingScripts()
        {
            var spec = TestSpec.Load();
            var hierarchy = HierarchyLog.Inspect(Build(spec), spec.scene_id, spec.family, null);
            Assert.IsTrue(hierarchy.TryGet("missing_script_count", out var missing));
            Assert.AreEqual(0, missing.AsInteger);
        }

        [Test]
        public void Sun_PointsAwayFromItsCompassBearing()
        {
            // azimuth 90 (east, +x) at elevation 0: the light travels towards -x.
            var forward = SceneBuilderV2.SunRotation(90.0, 0.0) * Vector3.forward;
            Assert.Less(Vector3.Distance(forward, Vector3.left), 1e-5f);
            // elevation 90: straight down.
            var down = SceneBuilderV2.SunRotation(0.0, 90.0) * Vector3.forward;
            Assert.Less(Vector3.Distance(down, Vector3.down), 1e-5f);
        }

        [Test]
        public void MotifMembers_AreNamedObjMotifSlashK()
        {
            var spec = TestSpec.Load();
            var options = TestSpec.Options();
            var build = Build(spec);
            if (spec.motifs.Count == 0)
            {
                Assert.Pass("the spec has no motifs");
            }
            foreach (var member in MotifExpansion.ExpandAll(spec, options.Catalogue))
            {
                string pointer = SceneBuilderV2.MemberPointer(member);
                Assert.IsTrue(build.Entities.TryGetValue(pointer, out var go), $"{pointer} was not built");
                Assert.AreEqual(SceneNames.Object(member.Id), go.name);
                StringAssert.StartsWith(member.MotifId + "/", member.Id);
            }
        }

        [Test]
        public void HingedMover_CarvesWithItsLeaf()
        {
            var spec = TestSpec.Load();
            var build = Build(spec);
            int hinged = 0;
            foreach (var entry in spec.objects)
            {
                if (entry.Value.motion.kind != MotionDto.Hinge)
                {
                    continue;
                }
                var go = build.Entities["/objects/" + JsonValue.EscapePointer(entry.Key)];
                var obstacles = go.GetComponentsInChildren<NavMeshObstacle>(true);
                if (entry.Value.nav.role == NavDto.Ignored)
                {
                    Assert.AreEqual(0, obstacles.Length, entry.Key);
                    continue;
                }
                Assert.AreEqual(1, obstacles.Length, $"{entry.Key}: one obstacle");
                var hinge = go.transform.Find("hinge");
                Assert.IsNotNull(hinge, $"{entry.Key}: no hinge");
                Assert.IsTrue(obstacles[0].transform.IsChildOf(hinge), $"{entry.Key}: the obstacle is not on the swinging leaf");
                Vector3 before = obstacles[0].transform.TransformPoint(obstacles[0].center);
                hinge.localRotation = Quaternion.Euler(0f, 90f, 0f);
                Vector3 after = obstacles[0].transform.TransformPoint(obstacles[0].center);
                Assert.Greater(Vector3.Distance(before, after), 0.1f, $"{entry.Key}: the obstacle did not follow the leaf");
                hinged++;
            }
            if (hinged == 0)
            {
                Assert.Pass("the spec has no hinged mover with an obstacle");
            }
        }

        [Test]
        public void LightAttachedToAJackal_FollowsItsChassis()
        {
            var spec = TestSpec.Load();
            string jackal = null;
            foreach (var entry in spec.robots)
            {
                if (entry.Value.prefab_id == RobotSpecDto.Jackal)
                {
                    jackal = entry.Key;
                    break;
                }
            }
            if (jackal == null || spec.lighting.lights.Count == 0)
            {
                Assert.Pass("the spec has no Jackal or no light");
            }
            string lightId = null;
            foreach (var key in spec.lighting.lights.Keys)
            {
                lightId = key;
                break;
            }
            spec.lighting.lights[lightId].attach_to = jackal;
            var build = Build(spec);
            var light = build.Entities["/lighting/lights/" + JsonValue.EscapePointer(lightId)];
            var drive = build.Entities["/robots/" + JsonValue.EscapePointer(jackal)].GetComponentInChildren<SceneLab.V2.Jackal.JackalDrive>(true);
            if (drive == null)
            {
                Assert.Pass("the Jackal prefab is not baked in this template");
            }
            Assert.IsTrue(light.transform.IsChildOf(drive.Root), "the light is not under the chassis, so it would stay behind when the robot drives");
        }

        [Test]
        public void FeatureSolids_FaceOutward()
        {
            foreach (var mesh in new[] { FeatureMeshes.Box("box", 1.0f, 0.05f, 0.3f), FeatureMeshes.Ramp("ramp", 1.5f, 2.0f, 10f) })
            {
                var centre = mesh.bounds.center;
                var vertices = mesh.vertices;
                var normals = mesh.normals;
                var triangles = mesh.triangles;
                for (int t = 0; t < triangles.Length; t += 3)
                {
                    var face = (vertices[triangles[t]] + vertices[triangles[t + 1]] + vertices[triangles[t + 2]]) / 3f;
                    Assert.Greater(Vector3.Dot(normals[triangles[t]], face - centre), 0f, $"{mesh.name}: a face points inwards");
                }
                Assert.Less(Mathf.Abs(mesh.bounds.min.y), 1e-6f, $"{mesh.name} must stand on the floor");
                Object.DestroyImmediate(mesh);
            }
        }

        [Test]
        public void Floor_TriangulatesAConcaveRoom()
        {
            var lShape = new List<Vector2>
            {
                new Vector2(0, 0), new Vector2(4, 0), new Vector2(4, 2), new Vector2(2, 2), new Vector2(2, 4), new Vector2(0, 4),
            };
            var triangles = PolygonMesh.Triangulate(lShape);
            Assert.AreEqual(3 * (lShape.Count - 2), triangles.Count);
            var mesh = PolygonMesh.Floor("test", lShape, 0f);
            mesh.RecalculateNormals();
            foreach (var normal in mesh.normals)
            {
                Assert.Greater(normal.y, 0.99f, "the floor must face +y");
            }
            Object.DestroyImmediate(mesh);
        }
    }
}
