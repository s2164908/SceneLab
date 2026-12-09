// The spec read back from the built scene (the spec-apply audit, docs/unity_io_contract_v2.md §17, the field table).
//
// A DTO round trip proves that the template read the bytes, not that it built them: on 22 Oct two inputs (EpisodeInputsV2's
// perturbations and /lighting/urp) were found ignored while the round trip passed. Each test here takes a group of SceneSpec v2
// fields the builder applies and compares them with what the build made: the shell's floors, walls, openings, features, ground
// and tiles; every object's and motif member's pose, body, shadows and keyframe playback; every robot's body, driver, route,
// speed, payload and shadows; every light; the NavMesh surfaces' layers; the presentation camera. Values applied at runtime (the
// URP shadow settings, EpisodeInputsV2, exposure at capture) are PlayMode's (EpisodeTelemetryTests). One build serves every test
// (OneTimeSetUp), so the group costs one build. Spec-agnostic: each test runs on whatever spec and catalogue the job supplies and
// asserts a rule, never a fixture's value.

using System;
using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V2.Editor;
using SceneLab.V2.Editor.Build;
using SceneLab.V2.Episode;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V2.Spec;
using Unity.AI.Navigation;
using UnityEditor;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

namespace SceneLab.V2.EditModeTests
{
    public sealed class SpecApplicationTests
    {
        /// <summary>Float precision of a pose that went through a Transform (metres), and of a unit direction vector.</summary>
        private const float PoseM = 1e-4f;
        private const float DirectionTolerance = 1e-4f;
        private const float AngleDeg = 1e-3f;

        /// <summary>How far from an edge's ends and an opening's sides a wall probe stays (the exterior walls are 0.1 m thick).</summary>
        private const double CornerClearM = 0.15;
        private const double SideProbeM = 0.03;
        private const float ProbeReachM = 0.3f;

        private SceneSpecV2Dto _spec;
        private SceneBuildOptions _options;
        private SceneBuildResult _build;
        private List<MotifMember> _members;

        [OneTimeSetUp]
        public void BuildOnce()
        {
            _spec = TestSpec.Load();
            _options = TestSpec.Options();
            _build = SceneBuilderV2.Construct(_spec, _options);
            _members = _options.Catalogue != null && _spec.motifs.Count > 0
                ? MotifExpansion.ExpandAll(_spec, _options.Catalogue)
                : new List<MotifMember>();
            Physics.SyncTransforms();
        }

        [OneTimeTearDown]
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

        // ---- the shell ----------------------------------------------------------------------------

        /// <summary>
        /// Every room's floor covers its polygon (the same area and extent, its top at y = 0); along every edge the wall stands to the
        /// room's height_m (to the taller room's where two rooms share it); every opening is cut through the wall at its wall_ref, its
        /// width and from its sill to sill + height, with wall left beside it, below a window's sill and above its top.
        /// </summary>
        [Test]
        public void Shell_FloorsWallsAndOpenings_AreTheSpecs()
        {
            if (!(_spec.shell is RoomShellDto shell))
            {
                Assert.Pass("the spec's shell has no rooms");
                return;
            }
            int wallMask = 1 << SceneLayers.Index(SceneLayers.Shell);
            int wallProbes = 0;
            foreach (var room in shell.rooms)
            {
                string pointer = "/shell/rooms/" + JsonValue.EscapePointer(room.Key);
                var floor = Entity(pointer).transform.Find("floor");
                Assert.IsNotNull(floor, $"{pointer}: no floor");
                var collider = floor.GetComponent<MeshCollider>();
                Assert.IsNotNull(collider, $"{pointer}: the floor has no collider");
                var poly = room.Value.polygon;
                Assert.AreEqual(Math.Abs(MotifExpansion.SignedArea(poly)), PlanArea(collider), 1e-3, $"{pointer}: floor area against the polygon's");
                var bounds = collider.bounds;
                Assert.AreEqual(Min(poly, true), bounds.min.x, PoseM, $"{pointer}: floor min x");
                Assert.AreEqual(Max(poly, true), bounds.max.x, PoseM, $"{pointer}: floor max x");
                Assert.AreEqual(Min(poly, false), bounds.min.z, PoseM, $"{pointer}: floor min z");
                Assert.AreEqual(Max(poly, false), bounds.max.z, PoseM, $"{pointer}: floor max z");
                Assert.AreEqual(0f, bounds.max.y, PoseM, $"{pointer}: the floor's top");

                bool interiorLeft = MotifExpansion.SignedArea(poly) > 0;
                for (int i = 0; i < poly.Count; i++)
                {
                    Edge(poly, i, interiorLeft, out var a, out var dir, out var inward, out double length);
                    foreach (double fraction in new[] { 0.25, 0.5, 0.75 })
                    {
                        double along = fraction * length;
                        if (along < CornerClearM || length - along < CornerClearM)
                        {
                            continue;
                        }
                        var p = a + dir * (float)along;
                        if (InAnOpening(shell, p, 0.05))
                        {
                            continue;
                        }
                        double top = WallTopAt(shell, p);
                        // straight down onto the wall just outside the room's edge (inside an exterior wall, or the room's far half of a partition)
                        var origin = new Vector3(p.x - inward.x * 0.005f, (float)top + 1f, p.y - inward.y * 0.005f);
                        Assert.IsTrue(Physics.Raycast(origin, Vector3.down, out var hit, (float)top + 2f, wallMask, QueryTriggerInteraction.Ignore),
                            $"{pointer}: no wall on edge {i} at ({p.x:0.00}, {p.y:0.00})");
                        Assert.AreEqual(top, hit.point.y, 1e-3, $"{pointer}: the wall's top on edge {i} at ({p.x:0.00}, {p.y:0.00})");
                        Assert.IsTrue(Across(p, inward, 0.05f, wallMask), $"{pointer}: the wall on edge {i} does not reach the floor at ({p.x:0.00}, {p.y:0.00})");
                        wallProbes++;
                    }
                }
            }

            foreach (var entry in shell.openings)
            {
                var opening = entry.Value;
                string pointer = "/shell/openings/" + JsonValue.EscapePointer(entry.Key);
                Assert.IsTrue(_build.Entities.ContainsKey(pointer), $"{pointer} was not built");
                var room = shell.rooms[opening.wall_ref.room_id];
                Edge(room.polygon, (int)opening.wall_ref.edge, MotifExpansion.SignedArea(room.polygon) > 0, out var a, out var dir, out var inward, out double length);
                double offset = opening.wall_ref.offset_m;
                var centre = a + dir * (float)offset;
                double wallTop = WallTopAt(shell, centre);
                double top = Math.Min(opening.sill_m + opening.height_m, wallTop);
                float middle = (float)(0.5 * (opening.sill_m + top));
                double half = 0.5 * opening.width_m;
                foreach (double side in new[] { -1.0, 1.0 })
                {
                    var inside = a + dir * (float)(offset + side * (half - SideProbeM));
                    Assert.IsFalse(Across(inside, inward, middle, wallMask), $"{pointer}: wall inside the opening, {half - SideProbeM:0.00} m from its centre");
                    double beside = offset + side * (half + SideProbeM);
                    var outside = a + dir * (float)beside;
                    if (beside > CornerClearM && length - beside > CornerClearM && !InAnOpening(shell, outside, 0.0))
                    {
                        Assert.IsTrue(Across(outside, inward, middle, wallMask), $"{pointer}: no wall beside the opening, {half + SideProbeM:0.00} m from its centre (the opening is wider than width_m)");
                    }
                }
                Assert.IsFalse(Across(centre, inward, middle, wallMask), $"{pointer}: wall at the opening's centre");
                if (opening.sill_m > 2 * SideProbeM)
                {
                    Assert.IsTrue(Across(centre, inward, (float)(opening.sill_m - SideProbeM), wallMask), $"{pointer}: no wall below the sill");
                    Assert.IsFalse(Across(centre, inward, (float)(opening.sill_m + SideProbeM), wallMask), $"{pointer}: wall just above the sill");
                }
                if (opening.sill_m + opening.height_m + 2 * SideProbeM < wallTop)
                {
                    Assert.IsTrue(Across(centre, inward, (float)(opening.sill_m + opening.height_m + SideProbeM), wallMask), $"{pointer}: no wall above the opening's top");
                    Assert.IsFalse(Across(centre, inward, (float)(opening.sill_m + opening.height_m - SideProbeM), wallMask), $"{pointer}: wall just below the opening's top");
                }
            }
            Assert.Greater(wallProbes, 0, "no wall was probed");
        }

        /// <summary>
        /// Every shell feature stands at its pose, and its solid spans width_m across and depth_m along travel, from the floor to height_m
        /// (a threshold or curb) or to depth_m tan(slope_deg) at its far end (a ramp, rising along travel); the yard's ground spans its
        /// extent with its top at y = 0; every tile cell sits at its cell's centre turned by rot_deg, with its tile's texture where the
        /// catalogue's sidecar has one.
        /// </summary>
        [Test]
        public void Shell_FeaturesGroundAndTiles_AreTheSpecs()
        {
            SortedDictionary<string, FeatureDto> features = null;
            if (_spec.shell is RoomShellDto rooms)
            {
                features = rooms.features;
            }
            else if (_spec.shell is YardShellDto yardShell)
            {
                features = yardShell.features;
            }
            int checkedParts = 0;
            foreach (var entry in features ?? new SortedDictionary<string, FeatureDto>())
            {
                var spec = entry.Value;
                string pointer = "/shell/features/" + JsonValue.EscapePointer(entry.Key);
                var go = Entity(pointer);
                AssertPose(go.transform, spec.pose.position, spec.pose.yaw_deg, pointer);
                var solid = go.transform.Find("solid");
                Assert.IsNotNull(solid, $"{pointer}: no solid");
                var collider = solid.GetComponent<MeshCollider>();
                Assert.IsNotNull(collider, $"{pointer}: the solid has no collider");
                Assert.AreEqual(SceneLayers.Support, LayerMask.LayerToName(solid.gameObject.layer), $"{pointer}: layer");
                // the collider's vertices in the spec's own frame of the feature
                var frame = Matrix4x4.TRS(SceneBuilderV2.ToVector(spec.pose.position), SceneBuilderV2.Yaw(spec.pose.yaw_deg), Vector3.one).inverse;
                var min = new Vector3(float.MaxValue, float.MaxValue, float.MaxValue);
                var max = new Vector3(float.MinValue, float.MinValue, float.MinValue);
                float topZ = float.MaxValue;
                foreach (var vertex in collider.sharedMesh.vertices)
                {
                    var local = frame.MultiplyPoint3x4(solid.TransformPoint(vertex));
                    min = Vector3.Min(min, local);
                    max = Vector3.Max(max, local);
                }
                double height = spec.kind == FeatureDto.Ramp ? spec.depth_m * Math.Tan(spec.slope_deg * Math.PI / 180.0) : spec.height_m;
                foreach (var vertex in collider.sharedMesh.vertices)
                {
                    var local = frame.MultiplyPoint3x4(solid.TransformPoint(vertex));
                    if (local.y > max.y - PoseM)
                    {
                        topZ = Mathf.Min(topZ, local.z);
                    }
                }
                Assert.AreEqual(-0.5 * spec.width_m, min.x, PoseM, $"{pointer}: width_m (its -x side)");
                Assert.AreEqual(0.5 * spec.width_m, max.x, PoseM, $"{pointer}: width_m (its +x side)");
                Assert.AreEqual(-0.5 * spec.depth_m, min.z, PoseM, $"{pointer}: depth_m (its near side)");
                Assert.AreEqual(0.5 * spec.depth_m, max.z, PoseM, $"{pointer}: depth_m (its far side)");
                Assert.AreEqual(0f, min.y, PoseM, $"{pointer}: its bottom on the floor");
                Assert.AreEqual(height, max.y, PoseM, spec.kind == FeatureDto.Ramp ? $"{pointer}: the ramp's rise, depth_m tan(slope_deg)" : $"{pointer}: height_m");
                if (spec.kind == FeatureDto.Ramp && height > PoseM)
                {
                    Assert.AreEqual(0.5 * spec.depth_m, topZ, PoseM, $"{pointer}: the ramp's high end is not its far end (it must rise along travel)");
                }
                checkedParts++;
            }

            if (_spec.shell is YardShellDto yard)
            {
                var ground = Entity("/shell/extent_m").GetComponent<Collider>();
                Assert.IsNotNull(ground, "the yard's ground has no collider");
                var bounds = ground.bounds;
                Assert.AreEqual(0f, bounds.min.x, PoseM, "the ground's min x");
                Assert.AreEqual(yard.extent_m.x_m, bounds.max.x, PoseM, "the ground's x_m");
                Assert.AreEqual(0f, bounds.min.z, PoseM, "the ground's min z");
                Assert.AreEqual(yard.extent_m.z_m, bounds.max.z, PoseM, "the ground's z_m");
                Assert.AreEqual(0f, bounds.max.y, PoseM, "the ground's top");
                checkedParts++;
                double? tile = _options.Catalogue?.tile_size_m;
                var models = yard.tile_grid.Count > 0 ? CatalogueModels.Load(CommandLine.ProjectRoot(), _spec.family, _options.Catalogue?.catalogue_id) : null;
                foreach (var cell in yard.tile_grid)
                {
                    string pointer = "/shell/tile_grid/" + JsonValue.EscapePointer(cell.Key);
                    Assert.IsTrue(tile.HasValue, "the yard's tiles need the catalogue's tile_size_m");
                    int underscore = cell.Key.IndexOf('_');
                    int i = int.Parse(cell.Key.Substring(1, underscore - 1), System.Globalization.CultureInfo.InvariantCulture);
                    int j = int.Parse(cell.Key.Substring(underscore + 1), System.Globalization.CultureInfo.InvariantCulture);
                    var marker = Entity(pointer);
                    var centre = new Vec3Dto { x = (i + 0.5) * tile.Value, y = 0.0, z = (j + 0.5) * tile.Value };
                    AssertPose(marker.transform, centre, cell.Value.rot_deg, pointer);
                    Assert.AreEqual(cell.Value.tile_id, marker.GetComponent<SceneEntity>().role, $"{pointer}: tile_id");
                    if (models.TryTile(cell.Value.tile_id, out string texture) && texture != null)
                    {
                        var surface = marker.transform.Find("tile_surface");
                        Assert.IsNotNull(surface, $"{pointer}: no tile surface for a tile the sidecar has");
                        var material = surface.GetComponent<MeshRenderer>().sharedMaterial;
                        Assert.AreEqual(texture, AssetDatabase.GetAssetPath(material.GetTexture("_BaseMap")), $"{pointer}: the tile's texture");
                    }
                    checkedParts++;
                }
            }
            if (checkedParts == 0)
            {
                Assert.Pass("the spec has no shell feature and no yard");
            }
        }

        // ---- objects ------------------------------------------------------------------------------

        /// <summary>
        /// Every object stands at its transform (position, yaw exactly, uniform_scale); its physics.role decides its body (static: none;
        /// kinematic_mover: a kinematic Rigidbody without gravity; dynamic_prop: a dynamic Rigidbody with gravity) at its mass_kg; every
        /// renderer of it casts and receives shadows as render says; a mover's playback carries its keyframes, its own pose as the base and,
        /// for a hinge, the hinged asset's hinge at hinge_offset_x_m. A motif member is the same with its asset's defaults at its expanded pose.
        /// </summary>
        [Test]
        public void Objects_PoseBodyShadowsAndPlayback_AreTheSpecs()
        {
            foreach (var entry in _spec.objects)
            {
                var spec = entry.Value;
                string pointer = SceneBuilderV2.Pointer("objects", entry.Key);
                var go = Entity(pointer);
                AssertPose(go.transform, spec.transform.position, spec.transform.yaw_deg, pointer);
                Assert.AreEqual(Vector3.one * (float)spec.transform.uniform_scale, go.transform.localScale, $"{pointer}: uniform_scale");
                AssertBody(go, spec.physics, spec.motion.kind, pointer);
                AssertShadows(go, spec.render.cast_shadows, spec.render.receive_shadows, pointer);
                AssertPlayback(go, spec, pointer);
            }
            foreach (var member in _members)
            {
                string pointer = SceneBuilderV2.MemberPointer(member);
                var go = Entity(pointer);
                var asset = _options.Catalogue.assets[member.AssetId];
                AssertPose(go.transform, new Vec3Dto { x = member.X, y = member.Y, z = member.Z }, member.YawDeg, pointer);
                Assert.AreEqual(Vector3.one, go.transform.localScale, $"{pointer}: a member's scale");
                AssertBody(go, asset.default_physics, MotionDto.None, pointer);
                AssertShadows(go, asset.default_render.cast_shadows, asset.default_render.receive_shadows, pointer);
                Assert.IsNull(go.GetComponent<MoverPlayback>(), $"{pointer}: a motif member has no motion");
            }
            if (_spec.objects.Count == 0 && _members.Count == 0)
            {
                Assert.Pass("the spec has no objects and no motif members");
            }
        }

        private static void AssertBody(GameObject go, PhysicsDto physics, string motionKind, string pointer)
        {
            var body = go.GetComponent<Rigidbody>();
            if (physics.role == PhysicsDto.Static && motionKind == MotionDto.None)
            {
                Assert.IsNull(body, $"{pointer}: a static object has no Rigidbody");
                return;
            }
            Assert.IsNotNull(body, $"{pointer}: physics.role {physics.role} needs a Rigidbody");
            bool dynamic = physics.role == PhysicsDto.DynamicProp;
            Assert.AreEqual(!dynamic, body.isKinematic, $"{pointer}: isKinematic for physics.role {physics.role}");
            Assert.AreEqual(dynamic, body.useGravity, $"{pointer}: useGravity for physics.role {physics.role}");
            Assert.AreEqual(physics.mass_kg, body.mass, 1e-6 * Math.Max(1.0, physics.mass_kg), $"{pointer}: mass_kg");
            Assert.AreEqual(SceneLayers.Mover, LayerMask.LayerToName(go.layer), $"{pointer}: a body's layer");
        }

        private static void AssertShadows(GameObject go, string castShadows, bool receiveShadows, string pointer)
        {
            var renderers = go.GetComponentsInChildren<Renderer>(true);
            Assert.Greater(renderers.Length, 0, $"{pointer}: nothing renders it");
            var cast = castShadows == "off" ? ShadowCastingMode.Off : ShadowCastingMode.On;
            foreach (var renderer in renderers)
            {
                Assert.AreEqual(cast, renderer.shadowCastingMode, $"{pointer}: render.cast_shadows on {renderer.name}");
                Assert.AreEqual(receiveShadows, renderer.receiveShadows, $"{pointer}: render.receive_shadows on {renderer.name}");
            }
        }

        private void AssertPlayback(GameObject go, ObjectSpecDto spec, string pointer)
        {
            var playback = go.GetComponent<MoverPlayback>();
            if (spec.motion.kind == MotionDto.None)
            {
                Assert.IsNull(playback, $"{pointer}: an object without motion has no playback");
                return;
            }
            Assert.IsNotNull(playback, $"{pointer}: motion {spec.motion.kind} has no playback");
            Assert.AreEqual(spec.motion.kind, playback.kind, $"{pointer}: motion.kind");
            Assert.AreEqual(spec.motion.keyframes.Count, playback.times.Length, $"{pointer}: keyframe count");
            for (int i = 0; i < spec.motion.keyframes.Count; i++)
            {
                var frame = spec.motion.keyframes[i];
                Assert.AreEqual((float)frame.t_s, playback.times[i], $"{pointer}: keyframe {i} t_s");
                Assert.AreEqual((float)frame.yaw_deg, playback.yaws[i], $"{pointer}: keyframe {i} yaw_deg");
                if (frame.position != null)
                {
                    Assert.AreEqual(SceneBuilderV2.ToVector(frame.position), playback.positions[i], $"{pointer}: keyframe {i} position");
                }
            }
            Assert.AreEqual(SceneBuilderV2.ToVector(spec.transform.position), playback.basePosition, $"{pointer}: the playback's base position");
            Assert.AreEqual((float)spec.transform.yaw_deg, playback.baseYawDeg, $"{pointer}: the playback's base yaw");
            Assert.AreEqual(0f, playback.timeOffsetS, $"{pointer}: a built scene's schedule is the nominal one (the episode shifts it, S3-B35)");
            if (spec.motion.kind == MotionDto.Hinge)
            {
                Assert.IsNotNull(playback.hinge, $"{pointer}: a hinge mover's playback has no hinge");
                Assert.AreSame(go.transform.Find("hinge"), playback.hinge, $"{pointer}: the playback turns the asset's hinge");
                var asset = _options.Catalogue?.assets[spec.asset_id];
                if (asset != null && asset.hinge_offset_x_m.HasValue)
                {
                    Assert.AreEqual((float)asset.hinge_offset_x_m.Value, playback.hinge.localPosition.x, PoseM, $"{pointer}: the hinge axis at the catalogue's hinge_offset_x_m");
                }
            }
        }

        // ---- robots -------------------------------------------------------------------------------

        /// <summary>
        /// Every robot's holder stands at its spawn (yaw exactly); its prefab_id decides its body and its driver the controller; the
        /// controller's route is the waypoints then the goal and its speed max_speed_m_s (a Jackal's follower also caps it at
        /// JackalBody.MaxSpeedMS); a Jackal's articulation carries its payload's mass and puts the loaded robot's centre of mass at
        /// com_height_m above the floor; every renderer of the robot casts shadows as render.cast_shadows says. The wheel friction and the
        /// humanoid's base offset are PhysicsMaterialTests'.
        /// </summary>
        [Test]
        public void Robots_BodyDriverRouteSpeedPayloadAndShadows_AreTheSpecs()
        {
            foreach (var entry in _spec.robots)
            {
                var spec = entry.Value;
                string pointer = SceneBuilderV2.Pointer("robots", entry.Key);
                var go = Entity(pointer);
                AssertPose(go.transform, spec.spawn.position, spec.spawn.yaw_deg, pointer);
                Assert.AreEqual(spec.prefab_id, go.GetComponent<SceneEntity>().role, $"{pointer}: prefab_id");
                var route = new List<Vector3>();
                foreach (var waypoint in spec.waypoints)
                {
                    route.Add(SceneBuilderV2.ToVector(waypoint));
                }
                route.Add(SceneBuilderV2.ToVector(spec.goal));
                var cast = spec.render.cast_shadows == "off" ? ShadowCastingMode.Off : ShadowCastingMode.On;
                int renderers = 0;
                foreach (var renderer in go.GetComponentsInChildren<Renderer>(true))
                {
                    if (renderer is MeshRenderer || renderer is SkinnedMeshRenderer)
                    {
                        Assert.AreEqual(cast, renderer.shadowCastingMode, $"{pointer}: render.cast_shadows on {renderer.name}");
                        renderers++;
                    }
                }
                Assert.Greater(renderers, 0, $"{pointer}: nothing renders it");

                if (spec.prefab_id == RobotSpecDto.Jackal)
                {
                    var drive = go.GetComponent<JackalDrive>();
                    if (AssetDatabase.LoadAssetAtPath<GameObject>(JackalBody.PrefabPath) == null)
                    {
                        Assert.IsNull(drive, $"{pointer}: a drive without the baked prefab");
                        Assert.IsNotNull(go.transform.Find("placeholder"), $"{pointer}: the Jackal's stand-in box (the prefab is not baked)");
                        continue;
                    }
                    Assert.AreEqual(JackalBody.Driver, spec.driver, $"{pointer}: only {JackalBody.Driver} is built (the fallbacks refuse to build)");
                    Assert.IsNotNull(drive, $"{pointer}: no Jackal drive");
                    var driver = go.GetComponent<JackalDriver>();
                    Assert.IsNotNull(driver, $"{pointer}: no Jackal follower for driver {spec.driver}");
                    CollectionAssert.AreEqual(route, driver.route, $"{pointer}: the follower's route (waypoints, then the goal)");
                    Assert.AreEqual((float)spec.max_speed_m_s, driver.maxSpeed, $"{pointer}: max_speed_m_s");
                    // both controllers drive at SpeedLimitMS, min(max_speed_m_s, JackalBody.MaxSpeedMS); validation refuses a spec above the cap
                    Assert.AreEqual((float)spec.max_speed_m_s, driver.SpeedLimitMS, $"{pointer}: max_speed_m_s above the follower's {JackalBody.MaxSpeedMS} m/s cap");
                    Assert.AreEqual(NavBake.AgentTypeId(JackalBody.AgentTypeName), driver.AgentTypeId, $"{pointer}: the follower's agent type");
                    AssertPayload(go, drive, spec.payload, pointer);
                }
                else
                {
                    Assert.AreEqual(HumanoidBody.Driver, spec.driver, $"{pointer}: driver");
                    var driver = go.GetComponent<HumanoidDriver>();
                    Assert.IsNotNull(driver, $"{pointer}: no humanoid driver");
                    Assert.IsNotNull(go.GetComponent<CharacterController>(), $"{pointer}: no CharacterController");
                    CollectionAssert.AreEqual(route, driver.route, $"{pointer}: the driver's route (waypoints, then the goal)");
                    Assert.AreEqual((float)spec.max_speed_m_s, driver.maxSpeed, $"{pointer}: max_speed_m_s");
                    var agent = go.GetComponent<NavMeshAgent>();
                    Assert.IsNotNull(agent, $"{pointer}: no NavMeshAgent");
                    Assert.AreEqual((float)spec.max_speed_m_s, agent.speed, $"{pointer}: the agent's speed");
                    Assert.AreEqual(NavBake.AgentTypeId(HumanoidBody.AgentTypeName), agent.agentTypeID, $"{pointer}: the agent's type");
                }
            }
        }

        private static void AssertPayload(GameObject go, JackalDrive drive, PayloadDto payload, string pointer)
        {
            double mass = 0.0;
            foreach (var body in go.GetComponentsInChildren<ArticulationBody>(true))
            {
                mass += body.mass;
            }
            Assert.AreEqual(JackalBody.MassKg + payload.mass_kg, mass, 1e-3, $"{pointer}/payload/mass_kg: the robot's mass with the payload");
            if (payload.com_height_m > 0.0)
            {
                // the loaded robot's centre of mass (chassis with the payload, wheels) above the floor it spawns on (contract §9, 05 §9.2)
                double height = drive.LoadedCentreOfMass.y - go.transform.position.y;
                Assert.AreEqual(payload.com_height_m, height, 1e-3, $"{pointer}/payload/com_height_m: the loaded robot's centre of mass above the floor");
            }
        }

        // ---- lights -------------------------------------------------------------------------------

        /// <summary>
        /// The sun is a directional light at its compass bearing and elevation with its intensity and shadow mode; every punctual light has
        /// its type, pose, range, intensity, spot angle and shadow mode; each hangs where attach_to says (world: the Lighting group; a Jackal:
        /// its chassis; else the body's holder) and keeps its world pose; every light is realtime (lighting.mode realtime_only).
        /// </summary>
        [Test]
        public void Lights_TypeIntensityShadowsPoseAndAttachment_AreTheSpecs()
        {
            var lighting = _spec.lighting;
            var sun = Entity("/lighting/sun");
            var sunLight = sun.GetComponent<Light>();
            Assert.IsNotNull(sunLight, "the sun has no Light");
            Assert.AreEqual(LightType.Directional, sunLight.type, "the sun's type");
            Assert.AreEqual((float)lighting.sun.intensity, sunLight.intensity, "/lighting/sun/intensity");
            Assert.AreEqual(SceneBuilderV2.Shadows(lighting.sun.shadows, "/lighting/sun/shadows"), sunLight.shadows, "/lighting/sun/shadows");
            AssertRotation(sun.transform.rotation, SceneBuilderV2.SunRotation(lighting.sun.azimuth_deg, lighting.sun.elevation_deg), "/lighting/sun azimuth_deg and elevation_deg");
            Assert.AreSame(AttachParent(lighting.sun.attach_to), sun.transform.parent, "/lighting/sun/attach_to");
            foreach (var entry in lighting.lights)
            {
                var spec = entry.Value;
                string pointer = "/lighting/lights/" + JsonValue.EscapePointer(entry.Key);
                var go = Entity(pointer);
                var light = go.GetComponent<Light>();
                Assert.IsNotNull(light, $"{pointer}: no Light");
                Assert.AreEqual(spec.type == LightSpecDto.Spot ? LightType.Spot : LightType.Point, light.type, $"{pointer}/type");
                Assert.AreEqual((float)spec.range_m, light.range, $"{pointer}/range_m");
                Assert.AreEqual((float)spec.intensity, light.intensity, $"{pointer}/intensity");
                if (spec.spot_angle_deg.HasValue)
                {
                    Assert.AreEqual((float)spec.spot_angle_deg.Value, light.spotAngle, $"{pointer}/spot_angle_deg");
                }
                Assert.AreEqual(SceneBuilderV2.Shadows(spec.shadows, pointer), light.shadows, $"{pointer}/shadows");
                Assert.Less(Vector3.Distance(SceneBuilderV2.ToVector(spec.pose.position), go.transform.position), PoseM, $"{pointer}/pose/position");
                AssertRotation(go.transform.rotation, SceneBuilderV2.Rotation(spec.pose), $"{pointer}/pose yaw, pitch and roll");
                Assert.AreSame(AttachParent(spec.attach_to), go.transform.parent, $"{pointer}/attach_to");
            }
            int lights = 0;
            foreach (var light in _build.Root.GetComponentsInChildren<Light>(true))
            {
                Assert.AreEqual(LightmapBakeType.Realtime, light.lightmapBakeType, $"{light.name}: lighting.mode realtime_only");
                lights++;
            }
            Assert.AreEqual(1 + lighting.lights.Count, lights, "the scene's lights against the spec's (the sun and every punctual light)");
        }

        private Transform AttachParent(string attachTo)
        {
            if (attachTo == SunDto.World)
            {
                return _build.Root.transform.Find(SceneNames.LightingGroup);
            }
            if (!_build.Entities.TryGetValue(SceneBuilderV2.Pointer("objects", attachTo), out var target))
            {
                target = Entity(SceneBuilderV2.Pointer("robots", attachTo));
            }
            var drive = target.GetComponentInChildren<JackalDrive>(true);
            return drive != null ? drive.Root : target.transform;
        }

        // ---- navigation and the presentation camera -------------------------------------------------

        /// <summary>One NavMesh surface per agent type of the spec's robots, each baking exactly navigation.include_layers' template layers from physics colliders.</summary>
        [Test]
        public void Navigation_EverySurfaceBakesTheSpecsLayers()
        {
            int mask = 0;
            foreach (string layer in _spec.navigation.include_layers)
            {
                mask |= 1 << SceneLayers.Index(SceneBuilderV2.NavLayers[layer]);
            }
            var types = new SortedSet<string>(CodePointComparer.Instance);
            foreach (var robot in _spec.robots.Values)
            {
                types.Add(SceneBuilderV2.AgentTypeFor(robot.prefab_id) ?? "default");
            }
            CollectionAssert.AreEqual(types, _build.Surfaces.Keys, "a surface per agent type of the spec's robots");
            foreach (var entry in _build.Surfaces)
            {
                NavMeshSurface surface = entry.Value;
                Assert.AreEqual(mask, surface.layerMask.value, $"{entry.Key}: navigation.include_layers");
                Assert.AreEqual(NavMeshCollectGeometry.PhysicsColliders, surface.useGeometry, $"{entry.Key}: geometry");
                Assert.AreEqual(entry.Key == "default" ? 0 : NavBake.AgentTypeId(entry.Key), surface.agentTypeID, $"{entry.Key}: agent type");
                Assert.IsNotNull(surface.navMeshData, $"{entry.Key}: nothing baked");
            }
        }

        /// <summary>The presentation camera has the spec's pose and field of view and is disabled (never read by a gate).</summary>
        [Test]
        public void PresentationCamera_IsTheSpecs()
        {
            var spec = _spec.presentation_camera;
            var go = Entity("/presentation_camera");
            var camera = go.GetComponent<Camera>();
            Assert.IsNotNull(camera, "no Camera");
            Assert.Less(Vector3.Distance(SceneBuilderV2.ToVector(spec.pose.position), go.transform.position), PoseM, "/presentation_camera/pose/position");
            AssertRotation(go.transform.rotation, SceneBuilderV2.Rotation(spec.pose), "/presentation_camera/pose yaw, pitch and roll");
            Assert.AreEqual((float)spec.fov_deg, camera.fieldOfView, 1e-4f, "/presentation_camera/fov_deg");
            Assert.IsFalse(camera.enabled, "the presentation camera renders nothing a gate reads");
        }

        // ---- helpers ------------------------------------------------------------------------------

        private GameObject Entity(string pointer)
        {
            Assert.IsTrue(_build.Entities.TryGetValue(pointer, out var go), $"{pointer} was not built");
            return go;
        }

        /// <summary>Position to float precision; yaw exactly (not folded: a body turned by 180 degrees is a different robot, and a different look).</summary>
        private static void AssertPose(Transform transform, Vec3Dto position, double yawDeg, string pointer)
        {
            Assert.Less(Vector3.Distance(SceneBuilderV2.ToVector(position), transform.position), PoseM, $"{pointer}: position");
            Assert.Less(Mathf.Abs(Mathf.DeltaAngle(transform.eulerAngles.y, (float)yawDeg)), AngleDeg, $"{pointer}: yaw_deg");
            Assert.Less(Vector3.Distance(transform.up, Vector3.up), DirectionTolerance, $"{pointer}: it stands upright");
        }

        /// <summary>Compares two rotations through their forward and up axes (Quaternion.Angle reads 0 below about 0.16 degrees).</summary>
        private static void AssertRotation(Quaternion built, Quaternion expected, string what)
        {
            Assert.Less(Vector3.Distance(built * Vector3.forward, expected * Vector3.forward), DirectionTolerance, $"{what}: forward");
            Assert.Less(Vector3.Distance(built * Vector3.up, expected * Vector3.up), DirectionTolerance, $"{what}: up");
        }

        /// <summary>An edge from vertex i, its unit direction and the room's inward normal, both in the x-z plane (Vector2 x, y = world x, z).</summary>
        private static void Edge(IList<Vec2Dto> poly, int i, bool interiorLeft, out Vector2 a, out Vector2 dir, out Vector2 inward, out double length)
        {
            var p = poly[i];
            var q = poly[(i + 1) % poly.Count];
            a = new Vector2((float)p.x, (float)p.z);
            var b = new Vector2((float)q.x, (float)q.z);
            length = Vector2.Distance(a, b);
            dir = (b - a).normalized;
            // left of travel is (-dz, dx)
            var left = new Vector2(-dir.y, dir.x);
            inward = interiorLeft ? left : -left;
        }

        /// <summary>True when a horizontal ray across the wall line at <paramref name="p"/>, at height <paramref name="y"/>, hits a wall: from 0.3 m inside the room to 0.3 m outside.</summary>
        private static bool Across(Vector2 p, Vector2 inward, float y, int wallMask)
        {
            var origin = new Vector3(p.x + inward.x * ProbeReachM, y, p.y + inward.y * ProbeReachM);
            var direction = new Vector3(-inward.x, 0f, -inward.y);
            return Physics.Raycast(origin, direction, 2f * ProbeReachM, wallMask, QueryTriggerInteraction.Ignore);
        }

        /// <summary>The height the walls through <paramref name="p"/> stand to: the tallest room with an edge through it.</summary>
        private static double WallTopAt(RoomShellDto shell, Vector2 p)
        {
            double top = 0.0;
            foreach (var room in shell.rooms.Values)
            {
                for (int i = 0; i < room.polygon.Count; i++)
                {
                    Edge(room.polygon, i, true, out var a, out var dir, out _, out double length);
                    float along = Vector2.Dot(p - a, dir);
                    if (along >= -1e-4f && along <= length + 1e-4f && Vector2.Distance(a + dir * along, p) < 1e-3f)
                    {
                        top = Math.Max(top, room.height_m);
                    }
                }
            }
            return top;
        }

        /// <summary>True when <paramref name="p"/> lies on an opening's stretch of wall, widened by <paramref name="margin"/> on each side.</summary>
        private static bool InAnOpening(RoomShellDto shell, Vector2 p, double margin)
        {
            foreach (var opening in shell.openings.Values)
            {
                var room = shell.rooms[opening.wall_ref.room_id];
                Edge(room.polygon, (int)opening.wall_ref.edge, true, out var a, out var dir, out _, out _);
                var centre = a + dir * (float)opening.wall_ref.offset_m;
                float along = Vector2.Dot(p - centre, dir);
                if (Mathf.Abs(along) <= 0.5f * (float)opening.width_m + (float)margin && Vector2.Distance(centre + dir * along, p) < 1e-3f)
                {
                    return true;
                }
            }
            return false;
        }

        /// <summary>The area of a floor collider's triangles seen from above.</summary>
        private static double PlanArea(MeshCollider collider)
        {
            var mesh = collider.sharedMesh;
            var vertices = mesh.vertices;
            var triangles = mesh.triangles;
            double area = 0.0;
            for (int t = 0; t + 2 < triangles.Length; t += 3)
            {
                var a = collider.transform.TransformPoint(vertices[triangles[t]]);
                var b = collider.transform.TransformPoint(vertices[triangles[t + 1]]);
                var c = collider.transform.TransformPoint(vertices[triangles[t + 2]]);
                area += 0.5 * Math.Abs((b.x - a.x) * (c.z - a.z) - (c.x - a.x) * (b.z - a.z));
            }
            return area;
        }

        private static double Min(IList<Vec2Dto> poly, bool x)
        {
            double best = double.MaxValue;
            foreach (var v in poly)
            {
                best = Math.Min(best, x ? v.x : v.z);
            }
            return best;
        }

        private static double Max(IList<Vec2Dto> poly, bool x)
        {
            double best = double.MinValue;
            foreach (var v in poly)
            {
                best = Math.Max(best, x ? v.x : v.z);
            }
            return best;
        }
    }
}
