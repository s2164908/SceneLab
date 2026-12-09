// The named EditMode tests that gate (05 section 10.2, S3-B31): catalogue, magenta materials, spawn penetration, support, path at t = 0, lighting, transform authority.
//
// Each is parameterised by the spec and the catalogue the job supplies and asserts a rule, never a fixture's value; each threshold is read from the same test_profile registry
// entry as its Python counterpart (TestProfiles, generated from scenelab.verify_v2.registry). A spec that breaks the rule fails the test, which is what H.editmode_tests
// (named EditMode tests executed and passed) gates on; the Python gates decide the same cases from telemetry, and their disagreement with these is the diagnostic.
// The avatar test is HumanoidBindingTests, the round trip SceneSpecV2DtoTests and the missing scripts SceneBuilderV2Tests.NoMissingScripts.

using System;
using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V2.Editor.Build;
using SceneLab.V2.Episode;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V2.Spec;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.Rendering;

namespace SceneLab.V2.EditModeTests
{
    public sealed class NamedGateTests
    {
        [TearDown]
        public void RemoveRoots()
        {
            foreach (var candidate in UnityEngine.Object.FindObjectsByType<GameObject>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                if (candidate != null && candidate.transform.parent == null && candidate.name == SceneNames.Root)
                {
                    UnityEngine.Object.DestroyImmediate(candidate);
                }
            }
        }

        private static SceneBuildResult Build(SceneSpecV2Dto spec, out SceneBuildOptions options)
        {
            options = TestSpec.Options();
            return SceneBuilderV2.Construct(spec, options);
        }

        [Test]
        public void Catalogue_CoversEverythingTheSpecNames()
        {
            var spec = TestSpec.Load();
            var options = TestSpec.Options();
            if (options.Catalogue == null)
            {
                Assert.Pass("the job supplied no catalogue");
            }
            var catalogue = options.Catalogue;
            foreach (var entry in spec.objects)
            {
                Assert.IsTrue(catalogue.assets.TryGetValue(entry.Value.asset_id, out var asset), $"{entry.Key}: asset {entry.Value.asset_id} is not in the catalogue");
                CollectionAssert.Contains(asset.material_variants, entry.Value.render.material_variant, $"{entry.Key}: variant");
                Assert.IsTrue(catalogue.physics_materials.ContainsKey(entry.Value.physics.material), $"{entry.Key}: physics material {entry.Value.physics.material}");
            }
            foreach (var entry in spec.robots)
            {
                Assert.IsTrue(catalogue.robot_prefabs.ContainsKey(entry.Value.prefab_id), $"{entry.Key}: robot prefab {entry.Value.prefab_id}");
            }
            foreach (var member in MotifExpansion.ExpandAll(spec, catalogue))
            {
                Assert.IsTrue(catalogue.assets.ContainsKey(member.AssetId), $"{member.Id}: asset {member.AssetId}");
            }
            if (spec.shell is YardShellDto yard)
            {
                foreach (var cell in yard.tile_grid)
                {
                    CollectionAssert.Contains(catalogue.tiles, cell.Value.tile_id, $"tile {cell.Key}");
                }
            }
        }

        [Test]
        public void NoMagentaMaterials_EveryRendererHasMaterialsWithASupportedShader()
        {
            var build = Build(TestSpec.Load(), out _);
            int renderers = 0;
            foreach (var renderer in build.Root.GetComponentsInChildren<Renderer>(true))
            {
                var materials = renderer.sharedMaterials;
                Assert.Greater(materials.Length, 0, $"{renderer.name} has no material");
                foreach (var material in materials)
                {
                    Assert.IsNotNull(material, $"{renderer.name} has a missing material");
                    Assert.IsNotNull(material.shader, $"{renderer.name}/{material.name} has no shader");
                    Assert.AreNotEqual("Hidden/InternalErrorShader", material.shader.name, $"{renderer.name}/{material.name} renders magenta");
                    Assert.IsTrue(material.shader.isSupported, $"{renderer.name}/{material.name}: shader {material.shader.name} is not supported");
                }
                renderers++;
            }
            Assert.Greater(renderers, 0, "the built scene has no renderer");
        }

        private static double YOverlap(GateBody a, GateBody b) => Math.Min(a.Y1, b.Y1) - Math.Max(a.Y0, b.Y0);

        [Test]
        public void RobotSpawns_DoNotPenetrateAnything_BeyondTheStaticPenetrationThreshold()
        {
            var spec = TestSpec.Load();
            var build = Build(spec, out var options);
            if (options.Catalogue == null)
            {
                Assert.Pass("the job supplied no catalogue");
            }
            double threshold = TestProfiles.Threshold("H.static_penetration");
            var members = MotifExpansion.ExpandAll(spec, options.Catalogue);
            var scratch = new StaticGateResult();
            var objects = StaticGateCheck.BuiltObjectBodies(build, spec, StaticGates.ObjectBodiesFromSpec(spec, options.Catalogue, members), members, scratch);
            var obstacles = new List<GateBody>(objects);
            obstacles.AddRange(StaticGateCheck.WallBodies(build));
            foreach (var robot in StaticGates.RobotBodiesFromSpec(spec, options.Catalogue))
            {
                foreach (var other in obstacles)
                {
                    double depth = Math.Min(StaticGates.ObbOverlapDepth(robot, other), YOverlap(robot, other));
                    Assert.LessOrEqual(depth, threshold, $"{robot.Ident} spawns {depth:0.000} m inside {other.Ident} (threshold {threshold} m)");
                }
            }
        }

        [Test]
        public void Support_EveryObjectRestsWithinTheSupportThreshold_OnWhatItSupportIsDeclaredToBe()
        {
            var spec = TestSpec.Load();
            var build = Build(spec, out var options);
            if (options.Catalogue == null)
            {
                Assert.Pass("the job supplied no catalogue");
            }
            var result = StaticGateCheck.Run(build, spec, options.Catalogue, MotifExpansion.ExpandAll(spec, options.Catalogue));
            var problems = new List<string>();
            foreach (var finding in result.BuiltFindings)
            {
                if (finding.Code == "support")
                {
                    problems.Add(finding.Message);
                }
            }
            Assert.IsEmpty(problems, $"support threshold {TestProfiles.Threshold("H.support")} m: " + string.Join("; ", problems));
        }

        [Test]
        public void RobotPath_ExistsFromSpawnThroughTheWaypointsToTheGoal_AtT0()
        {
            var spec = TestSpec.Load();
            var build = Build(spec, out _);
            foreach (var entry in spec.robots)
            {
                string agentName = entry.Value.prefab_id == RobotSpecDto.Humanoid ? HumanoidBody.AgentTypeName : JackalBody.AgentTypeName;
                var filter = new NavMeshQueryFilter { agentTypeID = NavBake.AgentTypeId(agentName), areaMask = NavMesh.AllAreas };
                var points = new List<Vector3> { Vec(entry.Value.spawn.position) };
                foreach (var waypoint in entry.Value.waypoints)
                {
                    points.Add(Vec(waypoint));
                }
                points.Add(Vec(entry.Value.goal));
                for (int i = 0; i + 1 < points.Count; i++)
                {
                    Assert.IsTrue(NavMesh.SamplePosition(points[i], out var from, 0.5f, filter), $"{entry.Key}: route point {i} is not on the NavMesh of {agentName}");
                    Assert.IsTrue(NavMesh.SamplePosition(points[i + 1], out var to, 0.5f, filter), $"{entry.Key}: route point {i + 1} is not on the NavMesh of {agentName}");
                    var path = new NavMeshPath();
                    Assert.IsTrue(NavMesh.CalculatePath(from.position, to.position, filter, path), $"{entry.Key}: no path for leg {i}");
                    Assert.AreEqual(NavMeshPathStatus.PathComplete, path.status, $"{entry.Key}: leg {i} of the route is {path.status} at t = 0");
                }
            }
            Assert.IsNotNull(build.Root);
        }

        private static Vector3 Vec(Vec3Dto v) => new Vector3((float)v.x, (float)v.y, (float)v.z);

        [Test]
        public void SpecifiedLights_ArePresentAtTheirSpecPoses_WithinTheLightPoseThresholds()
        {
            var spec = TestSpec.Load();
            var build = Build(spec, out _);
            var gate = TestProfiles.Gate("H.dyn_light_pose");
            float maxMetres = (float)gate.Threshold.Value;
            float maxDegrees = (float)gate.Param("max_deg");
            var sun = build.Entities["/lighting/sun"];
            Assert.LessOrEqual(Quaternion.Angle(sun.transform.rotation, SceneBuilderV2.SunRotation(spec.lighting.sun.azimuth_deg, spec.lighting.sun.elevation_deg)), maxDegrees, "the sun's direction");
            foreach (var entry in spec.lighting.lights)
            {
                string pointer = "/lighting/lights/" + JsonValue.EscapePointer(entry.Key);
                Assert.IsTrue(build.Entities.TryGetValue(pointer, out var go), $"{pointer} was not built");
                Assert.IsNotNull(go.GetComponent<Light>(), pointer);
                Assert.LessOrEqual(Vector3.Distance(go.transform.position, Vec(entry.Value.pose.position)), maxMetres, $"{pointer}: position");
                Assert.LessOrEqual(Quaternion.Angle(go.transform.rotation, SceneBuilderV2.Rotation(entry.Value.pose)), maxDegrees, $"{pointer}: direction");
            }
        }

        [Test]
        public void OneTransformAuthority_PerObjectAndRobot()
        {
            var spec = TestSpec.Load();
            var build = Build(spec, out _);
            foreach (var entry in build.Entities)
            {
                var go = entry.Value;
                var entity = go.GetComponent<SceneEntity>();
                if (entity == null || (entity.collection != "objects" && entity.collection != "robots"))
                {
                    continue;
                }
                var authorities = new List<string>();
                if (go.GetComponent<MoverPlayback>() != null)
                {
                    authorities.Add("keyframe playback");
                }
                var agent = go.GetComponentInChildren<NavMeshAgent>(true);
                if (agent != null && agent.updatePosition)
                {
                    authorities.Add("NavMeshAgent updatePosition");
                }
                if (go.GetComponentInChildren<HumanoidDriver>(true) != null)
                {
                    authorities.Add("humanoid driver (CharacterController)");
                }
                if (go.GetComponentInChildren<JackalDrive>(true) != null)
                {
                    authorities.Add("Jackal articulation");
                }
                var body = go.GetComponent<Rigidbody>();
                if (body != null && !body.isKinematic && authorities.Count == 0)
                {
                    authorities.Add("dynamic Rigidbody");
                }
                Assert.LessOrEqual(authorities.Count, 1, $"{entry.Key} has more than one transform authority: {string.Join(", ", authorities)}");
            }
        }
    }
}
