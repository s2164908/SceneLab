// The owned deterministic SceneSpec v2 builder: phases P0-P9 (S3-B23; 03 §8.1).
//
// S3-B23 delivers the phase framework, obj:<id> naming, the shell (floors, walls with openings,
// feature solids), objects and motif members on the catalogue's bottom-centre boxes, the nav.role
// -> layer/bake/obstacle derivation, the NavMesh bake, lights, and the logs. What later backlog items
// own is built as a logged placeholder (PhaseRecord.Defer names the item), never silently: catalogue
// meshes and materials (S3-B28, S3-B29), keyframe playback (S3-B29), robot prefabs and drives
// (S3-B25, S3-B26), measurement cameras and probes (S3-B30)
// and the PlayMode episode (S3-B27).
//
// Determinism: every collection is iterated in code point order of its ids, GameObjects are created
// in that order, and nothing reads the clock or a random source.

using System;
using System.Collections.Generic;
using System.Globalization;
using SceneLab.V2.Episode;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V2.Spec;
using Unity.AI.Navigation;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;
using Object = UnityEngine.Object;

namespace SceneLab.V2.Editor.Build
{
    public sealed class SceneBuildOptions
    {
        /// <summary>P0 hashes the project and compares it with template_ref (the Build launch only).</summary>
        public bool VerifyTemplate;

        /// <summary>P8 saves the scene and the NavMesh data (the Build launch only).</summary>
        public bool SaveScene;

        public string ProjectRoot;

        /// <summary>The admitted catalogue (asset boxes, hinge offsets, tile size); null builds unit placeholders.</summary>
        public CatalogueV2Dto Catalogue;

        /// <summary>sha256 of the catalogue's canonical bytes, compared with template_ref.catalogue_sha256.</summary>
        public string CatalogueSha256;
    }

    public sealed class SceneBuildResult
    {
        public GameObject Root;
        public PhaseLog Phases = new PhaseLog();
        /// <summary>One baked surface per agent type the spec's robots plan on, by agent type name ("default" for type 0).</summary>
        public SortedDictionary<string, NavMeshSurface> Surfaces = new SortedDictionary<string, NavMeshSurface>(CodePointComparer.Instance);

        /// <summary>Spec pointer (e.g. /objects/chair_1) to the GameObject built for it.</summary>
        public SortedDictionary<string, GameObject> Entities = new SortedDictionary<string, GameObject>(CodePointComparer.Instance);
    }

    public static class SceneBuilderV2
    {
        public const string BuilderVersion = "scenelab.builder.spec2.0";
        public const string SceneFolder = "Assets/SceneLabV2/Scenes";
        public const string ScenePath = SceneFolder + "/SceneV2.unity";
        public const string NavMeshPathPrefix = SceneFolder + "/SceneV2_NavMesh_";

        /// <summary>The saved NavMesh data of one agent type ("default" for agent type 0).</summary>
        public static string NavMeshPath(string agentTypeName) => NavMeshPathPrefix + agentTypeName + ".asset";

        /// <summary>The NavMesh agent type (name in ProjectSettings/NavMeshAreas.asset) a robot plans on; null for the template's type 0.</summary>
        public static string AgentTypeFor(string prefabId)
        {
            switch (prefabId)
            {
                case RobotSpecDto.Jackal: return JackalBody.AgentTypeName;
                case RobotSpecDto.Humanoid: return HumanoidBody.AgentTypeName;
                default: return null;
            }
        }

        /// <summary>Template constants (owned; design judgment).</summary>
        public const float FixedTimestepS = 0.02f;
        public const float OverlapToleranceM = 0.01f;
        public const float SupportGapToleranceM = 0.01f;
        public const string ZeroSha256 = "0000000000000000000000000000000000000000000000000000000000000000";

        /// <summary>Spec layer names (navigation.include_layers) to template layers.</summary>
        public static readonly Dictionary<string, string> NavLayers = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            { NavigationDto.ShellLayer, SceneLayers.Shell },
            { NavigationDto.FloorLayer, SceneLayers.Support },
            { NavigationDto.FurnitureLayer, SceneLayers.Furniture },
        };

        public static SceneBuildResult Construct(SceneSpecV2Dto spec, SceneBuildOptions options)
        {
            var result = new SceneBuildResult();
            ConstructInto(spec, options, result);
            return result;
        }

        /// <summary>As Construct, filling a caller-owned result so a failed build keeps its phase log.</summary>
        public static void ConstructInto(SceneSpecV2Dto spec, SceneBuildOptions options, SceneBuildResult result)
        {
            if (spec == null)
            {
                throw new ArgumentNullException(nameof(spec));
            }
            options = options ?? new SceneBuildOptions();
            RemovePreviousRoots();
            var context = new Context(spec, options, result);
            try
            {
                result.Phases.Run(0, context.P0Template);
                result.Phases.Run(1, context.P1Shell);
                result.Phases.Run(2, context.P2StaticObjects);
                result.Phases.Run(3, context.P3SyncAndCrossCheck);
                result.Phases.Run(4, context.P4NavMesh);
                result.Phases.Run(5, context.P5DynamicAndRobots);
                result.Phases.Run(6, context.P6Lights);
                result.Phases.Run(7, context.P7Cameras);
                result.Phases.Run(8, context.P8Save);
                result.Phases.Run(9, context.P9PlayMode);
            }
            catch (Exception)
            {
                result.Phases.CompleteWithSkips("an earlier phase failed");
                throw;
            }
        }

        private static void RemovePreviousRoots()
        {
            foreach (var candidate in Object.FindObjectsByType<GameObject>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                if (candidate != null && candidate.transform.parent == null && candidate.name == SceneNames.Root)
                {
                    Object.DestroyImmediate(candidate);
                }
            }
        }

        /// <summary>Sun rotation for a compass azimuth (0 = +z, 90 = +x) and an elevation above the horizon.</summary>
        public static Quaternion SunRotation(double azimuthDeg, double elevationDeg)
        {
            return Quaternion.Euler((float)elevationDeg, (float)(azimuthDeg + 180.0), 0f);
        }

        public static Vector3 ToVector(Vec3Dto v)
        {
            return new Vector3((float)v.x, (float)v.y, (float)v.z);
        }

        public static Quaternion Yaw(double yawDeg)
        {
            return Quaternion.Euler(0f, (float)yawDeg, 0f);
        }

        public static Quaternion Rotation(PoseDto pose)
        {
            return Quaternion.Euler((float)pose.pitch_deg, (float)pose.yaw_deg, (float)pose.roll_deg);
        }

        public static LightShadows Shadows(string mode, string pointer)
        {
            switch (mode)
            {
                case ShadowModes.None: return LightShadows.None;
                case ShadowModes.Hard: return LightShadows.Hard;
                case ShadowModes.Soft: return LightShadows.Soft;
                default: throw new InvalidOperationException($"{pointer}: unknown shadow mode {mode}");
            }
        }

        public static string Pointer(string collection, string id) => "/" + collection + "/" + JsonValue.EscapePointer(id);

        /// <summary>The pseudo-pointer of a motif member: members have no spec field of their own (03 §7.3).</summary>
        public static string MemberPointer(MotifMember member)
        {
            return "/motifs/" + JsonValue.EscapePointer(member.MotifId) + "/members/" + member.Id.Substring(member.MotifId.Length + 1);
        }

        private sealed class Context
        {
            private readonly SceneSpecV2Dto _spec;
            private readonly SceneBuildOptions _options;
            private readonly SceneBuildResult _result;
            private Transform _shell;
            private Transform _objects;
            private Transform _robots;
            private Transform _lighting;
            private Transform _cameras;
            private readonly Dictionary<string, Material> _materials = new Dictionary<string, Material>(StringComparer.Ordinal);
            private readonly List<string> _staticPointers = new List<string>();
            private readonly List<GameObject> _walls = new List<GameObject>();
            private List<MotifMember> _members = new List<MotifMember>();

            public Context(SceneSpecV2Dto spec, SceneBuildOptions options, SceneBuildResult result)
            {
                _spec = spec;
                _options = options;
                _result = result;
            }

            private CatalogueV2Dto Catalogue => _options.Catalogue;

            private CatalogueModels _models;

            private CatalogueModels Models => _models ?? (_models = CatalogueModels.Load(_options.ProjectRoot ?? CommandLine.ProjectRoot(), _spec.family, Catalogue?.catalogue_id));

            // ---- P0 ---------------------------------------------------------------------------

            public void P0Template(PhaseRecord p)
            {
                if (_spec.family == SceneSpecV2Dto.PipeFamily)
                {
                    throw new NotSupportedException(
                        "pipe_v1 builds only through the Stage 2 builder in UnityProject/ (05 §4.4; FB10 is not built)");
                }
                string expectedShell = _spec.family == SceneSpecV2Dto.ApartmentFamily ? ShellDto.RoomKind
                    : _spec.family == SceneSpecV2Dto.StreetYardFamily ? ShellDto.YardKind
                    : throw new NotSupportedException($"unknown family {_spec.family}");
                if (_spec.shell.Kind != expectedShell)
                {
                    throw new InvalidOperationException($"family {_spec.family} needs a {expectedShell} shell, the spec has {_spec.shell.Kind}");
                }
                p.Value("family", JsonValue.From(_spec.family));

                var reference = _spec.template_ref;
                p.Value("expected_template_sha256", JsonValue.From(reference.template_sha256));
                if (_options.VerifyTemplate)
                {
                    string observed = TemplateHash.Compute(_options.ProjectRoot);
                    p.Value("observed_template_sha256", JsonValue.From(observed));
                    if (!string.Equals(reference.template_sha256, observed, StringComparison.Ordinal))
                    {
                        throw new InvalidOperationException(
                            $"template hash mismatch: the spec pins {reference.template_sha256}{(reference.template_sha256 == ZeroSha256 ? " (an all-zero placeholder)" : string.Empty)}, the workspace hashes to {observed}");
                    }
                    p.Act("verified the template hash");
                }
                else
                {
                    p.Act("template hash not checked by this caller");
                }

                p.Value("expected_catalogue_sha256", JsonValue.From(reference.catalogue_sha256));
                if (Catalogue == null)
                {
                    p.Warnings.Add("no catalogue was supplied: objects and motif members cannot be sized");
                }
                else
                {
                    p.Value("observed_catalogue_sha256", JsonValue.From(_options.CatalogueSha256));
                    p.Value("catalogue_id", JsonValue.From(Catalogue.catalogue_id));
                    p.Value("catalogue_placeholder", JsonValue.From(Catalogue.placeholder));
                    if (!string.Equals(reference.catalogue_sha256, _options.CatalogueSha256, StringComparison.Ordinal))
                    {
                        throw new InvalidOperationException(
                            $"catalogue hash mismatch: the spec pins {reference.catalogue_sha256}, the supplied catalogue hashes to {_options.CatalogueSha256}");
                    }
                    if (Catalogue.family != _spec.family)
                    {
                        throw new InvalidOperationException($"the catalogue is for {Catalogue.family}, the spec is {_spec.family}");
                    }
                    p.Act("verified the catalogue hash");
                }
                p.Value("expected_library_snapshot_sha256", JsonValue.From(reference.library_snapshot_sha256));
                p.Defer("verify the warm Library snapshot hash", "S3-B32");

                p.Value("fixed_timestep_s", JsonValue.From(HierarchyLog.Round(Time.fixedDeltaTime)));
                if (Mathf.Abs(Time.fixedDeltaTime - FixedTimestepS) > 1e-6f)
                {
                    p.Warnings.Add($"the template's fixed timestep is {Time.fixedDeltaTime}, not {FixedTimestepS}");
                }
                p.Value("gravity_y", JsonValue.From(HierarchyLog.Round(Physics.gravity.y)));
                foreach (string layer in SceneLayers.All)
                {
                    SceneLayers.Index(layer);
                }
                p.Act("checked the template layers");

                var root = new GameObject(SceneNames.Root);
                _result.Root = root;
                _shell = Group(SceneNames.ShellGroup);
                _objects = Group(SceneNames.ObjectsGroup);
                _robots = Group(SceneNames.RobotsGroup);
                _lighting = Group(SceneNames.LightingGroup);
                _cameras = Group(SceneNames.CamerasGroup);
                p.Act("created the root and its groups");
            }

            private Transform Group(string name)
            {
                var group = new GameObject(name);
                group.transform.SetParent(_result.Root.transform, false);
                return group.transform;
            }

            // ---- P1 ---------------------------------------------------------------------------

            public void P1Shell(PhaseRecord p)
            {
                if (_spec.shell is RoomShellDto room)
                {
                    BuildRooms(room, p);
                    BuildFeatures(room.features, p);
                }
                else if (_spec.shell is YardShellDto yard)
                {
                    BuildYard(yard, p);
                    BuildFeatures(yard.features, p);
                }
            }

            private void BuildRooms(RoomShellDto shell, PhaseRecord p)
            {
                var floorMaterial = OwnedMaterial("shell_floor", new Color(0.62f, 0.58f, 0.52f));
                var wallMaterial = OwnedMaterial("shell_wall", new Color(0.86f, 0.85f, 0.82f));
                foreach (var entry in shell.rooms)
                {
                    var room = new GameObject(SceneNames.Room(entry.Key));
                    room.transform.SetParent(_shell, false);
                    Mark(room, "shell", entry.Key, "/shell/rooms/" + JsonValue.EscapePointer(entry.Key), "room", false);
                    var points = new List<Vector2>();
                    foreach (var vertex in entry.Value.polygon)
                    {
                        points.Add(new Vector2((float)vertex.x, (float)vertex.z));
                    }
                    var floor = new GameObject("floor");
                    floor.transform.SetParent(room.transform, false);
                    var mesh = PolygonMesh.Floor("floor:" + entry.Key, points, 0f);
                    floor.AddComponent<MeshFilter>().sharedMesh = mesh;
                    var floorRenderer = floor.AddComponent<MeshRenderer>();
                    floorRenderer.sharedMaterial = floorMaterial;
                    floorRenderer.shadowCastingMode = ShadowCastingMode.Off;
                    var floorCollider = floor.AddComponent<MeshCollider>();
                    floorCollider.sharedMesh = mesh;
                    floorCollider.sharedMaterial = TemplatePhysics.Floor();
                    SetLayer(floor, SceneLayers.Support);
                    p.Count("floors");
                }

                var layout = WallLayout.Compute(shell);
                var walls = new GameObject("walls");
                walls.transform.SetParent(_shell, false);
                for (int i = 0; i < layout.Pieces.Count; i++)
                {
                    var piece = layout.Pieces[i];
                    var wall = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    wall.name = "wall:" + i.ToString(CultureInfo.InvariantCulture);
                    wall.transform.SetParent(walls.transform, false);
                    wall.transform.SetPositionAndRotation(
                        new Vector3((float)piece.CenterX, (float)(0.5 * (piece.Bottom + piece.Top)), (float)piece.CenterZ),
                        Yaw(piece.YawDeg));
                    wall.transform.localScale = new Vector3((float)piece.Thickness, (float)(piece.Top - piece.Bottom), (float)piece.Length);
                    wall.GetComponent<MeshRenderer>().sharedMaterial = wallMaterial;
                    wall.GetComponent<Collider>().sharedMaterial = TemplatePhysics.Floor();
                    SetLayer(wall, SceneLayers.Shell);
                    NotWalkable(wall);
                    _walls.Add(wall);
                    p.Count(piece.Shared ? "wall_pieces_shared" : "wall_pieces_exterior");
                }
                foreach (var opening in layout.Openings)
                {
                    var marker = new GameObject(SceneNames.Opening(opening.Id));
                    marker.transform.SetParent(_shell, false);
                    marker.transform.SetPositionAndRotation(
                        new Vector3((float)opening.CenterX, (float)opening.Bottom, (float)opening.CenterZ), Yaw(opening.YawDeg));
                    Mark(marker, "shell", opening.Id, "/shell/openings/" + JsonValue.EscapePointer(opening.Id),
                        opening.Bottom > 0 ? "window" : "door", false);
                    p.Count("openings");
                }
                p.Act("built room floors, walls (exterior outside the polygon, shared partitions centred) and openings");
            }

            private void BuildYard(YardShellDto yard, PhaseRecord p)
            {
                var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
                ground.name = SceneNames.YardGround;
                ground.transform.SetParent(_shell, false);
                float x = (float)yard.extent_m.x_m;
                float z = (float)yard.extent_m.z_m;
                ground.transform.localPosition = new Vector3(0.5f * x, -0.05f, 0.5f * z);
                ground.transform.localScale = new Vector3(x, 0.1f, z);
                ground.GetComponent<MeshRenderer>().sharedMaterial = OwnedMaterial("yard_ground", new Color(0.45f, 0.45f, 0.43f));
                ground.GetComponent<Collider>().sharedMaterial = TemplatePhysics.Floor();
                SetLayer(ground, SceneLayers.Support);
                Mark(ground, "shell", "ground", "/shell/extent_m", "ground", false);
                p.Count("ground");

                double? tile = Catalogue?.tile_size_m;
                foreach (var cell in yard.tile_grid)
                {
                    if (!tile.HasValue)
                    {
                        throw new InvalidOperationException("the yard's tile grid needs the catalogue's tile_size_m");
                    }
                    if (!TryParseCell(cell.Key, out int i, out int j))
                    {
                        throw new InvalidOperationException($"/shell/tile_grid/{cell.Key}: not a c<i>_<j> cell key");
                    }
                    var marker = new GameObject(SceneNames.Tile(cell.Key));
                    marker.transform.SetParent(_shell, false);
                    marker.transform.SetPositionAndRotation(
                        new Vector3((float)((i + 0.5) * tile.Value), 0f, (float)((j + 0.5) * tile.Value)), Yaw(cell.Value.rot_deg));
                    Mark(marker, "shell", cell.Key, "/shell/tile_grid/" + JsonValue.EscapePointer(cell.Key), cell.Value.tile_id, true);
                    p.Count("tiles");
                    if (Models.TryTile(cell.Value.tile_id, out string textureId))
                    {
                        // a textured quad 3 mm above the ground slab, which stays the one physics and Support surface (no collider,
                        // so the NavMesh and the contacts are the slab's; the quad receives shadows and is a Support receiver in the probe)
                        var quad = GameObject.CreatePrimitive(PrimitiveType.Quad);
                        quad.name = "tile_surface";
                        UnityEngine.Object.DestroyImmediate(quad.GetComponent<Collider>());
                        quad.transform.SetParent(marker.transform, false);
                        quad.transform.localPosition = new Vector3(0f, 0.003f, 0f);
                        quad.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);
                        quad.transform.localScale = new Vector3((float)tile.Value, (float)tile.Value, 1f);
                        var texture = textureId == null ? null : AssetDatabase.LoadAssetAtPath<Texture2D>(textureId);
                        var material = OwnedMaterial("tile_" + cell.Value.tile_id, Color.white);
                        if (texture != null)
                        {
                            material.SetTexture("_BaseMap", texture);
                        }
                        var renderer = quad.GetComponent<MeshRenderer>();
                        renderer.sharedMaterial = material;
                        renderer.shadowCastingMode = ShadowCastingMode.Off;
                        renderer.receiveShadows = true;
                        SetLayer(quad, SceneLayers.Support);
                        p.Count("tile_surfaces");
                    }
                }
                int cellsX = tile.HasValue ? (int)Math.Round(yard.extent_m.x_m / tile.Value) : 0;
                int cellsZ = tile.HasValue ? (int)Math.Round(yard.extent_m.z_m / tile.Value) : 0;
                if (cellsX > 0 && p.Counts.TryGetValue("tile_surfaces", out long surfaces) && surfaces == (long)cellsX * cellsZ)
                {
                    // every cell has its surface: the slab is collision and Support only, so nothing z-fights with the tiles
                    ground.GetComponent<MeshRenderer>().enabled = false;
                    p.Act("hid the ground slab's renderer under a full tile grid");
                }
                if (yard.tile_grid.Count > 0 && Models.Count == 0)
                {
                    p.Defer("tile surfaces from the catalogue's sidecar (a development catalogue has none: tiles are placed transforms)", "S3-B34");
                }
                p.Act("built the yard ground and tile transforms (textured surfaces where the sidecar has the tile)");
            }

            private static bool TryParseCell(string key, out int i, out int j)
            {
                i = j = -1;
                int underscore = key.IndexOf('_');
                return key.Length > 1 && key[0] == 'c' && underscore > 1
                    && int.TryParse(key.Substring(1, underscore - 1), NumberStyles.None, CultureInfo.InvariantCulture, out i)
                    && int.TryParse(key.Substring(underscore + 1), NumberStyles.None, CultureInfo.InvariantCulture, out j);
            }

            private void BuildFeatures(SortedDictionary<string, FeatureDto> features, PhaseRecord p)
            {
                var material = OwnedMaterial("shell_feature", new Color(0.55f, 0.55f, 0.55f));
                foreach (var entry in features)
                {
                    var spec = entry.Value;
                    var feature = new GameObject(SceneNames.Feature(entry.Key));
                    feature.transform.SetParent(_shell, false);
                    feature.transform.SetPositionAndRotation(ToVector(spec.pose.position), Yaw(spec.pose.yaw_deg));
                    Mark(feature, "shell", entry.Key, "/shell/features/" + JsonValue.EscapePointer(entry.Key), spec.kind, false);
                    var solid = new GameObject("solid");
                    solid.transform.SetParent(feature.transform, false);
                    Mesh mesh = spec.kind == FeatureDto.Ramp
                        ? FeatureMeshes.Ramp(entry.Key, (float)spec.width_m, (float)spec.depth_m, (float)spec.slope_deg)
                        : FeatureMeshes.Box(entry.Key, (float)spec.width_m, (float)spec.height_m, (float)spec.depth_m);
                    solid.AddComponent<MeshFilter>().sharedMesh = mesh;
                    solid.AddComponent<MeshRenderer>().sharedMaterial = material;
                    var collider = solid.AddComponent<MeshCollider>();
                    collider.sharedMesh = mesh;
                    collider.convex = true;
                    collider.sharedMaterial = TemplatePhysics.Floor();
                    SetLayer(feature, SceneLayers.Support);
                    p.Count("features_" + spec.kind);
                }
                if (features.Count > 0)
                {
                    p.Defer("how a ramp meets the ground at its top end (built as a wedge rising along travel)", "S3-B25 (T5), S3-B34");
                }
            }

            // ---- P2 ---------------------------------------------------------------------------

            public void P2StaticObjects(PhaseRecord p)
            {
                foreach (var entry in _spec.objects)
                {
                    if (!IsStatic(entry.Value.physics.role, entry.Value.motion.kind))
                    {
                        continue;
                    }
                    var go = BuildObject(Pointer("objects", entry.Key), SceneNames.Object(entry.Key), entry.Key, entry.Value.asset_id,
                        entry.Value.transform.position, entry.Value.transform.yaw_deg, entry.Value.transform.uniform_scale,
                        entry.Value.render, entry.Value.physics, false, p);
                    ApplyStaticNav(go, entry.Value.nav.role, entry.Key);
                    _staticPointers.Add(Pointer("objects", entry.Key));
                    p.Count("static_objects");
                }
                if (_spec.motifs.Count > 0)
                {
                    if (Catalogue == null)
                    {
                        throw new InvalidOperationException("motif expansion needs the catalogue (asset boxes)");
                    }
                    _members = MotifExpansion.ExpandAll(_spec, Catalogue);
                    foreach (var member in _members)
                    {
                        var asset = Asset(member.AssetId, "/motifs/" + member.MotifId);
                        if (!IsStatic(asset.default_physics.role, MotionDto.None))
                        {
                            continue;
                        }
                        var go = BuildMember(member, asset, false, p);
                        ApplyStaticNav(go, asset.default_nav.role, member.Id);
                        _staticPointers.Add(MemberPointer(member));
                        p.Count("static_motif_members");
                    }
                    p.Count("motifs", _spec.motifs.Count);
                    p.Act("expanded motifs (Row, AgainstWall, TileGrid) deterministically");
                }
                p.Act("placed static objects");
            }

            private GameObject BuildMember(MotifMember member, CatalogueAssetDto asset, bool dynamic, PhaseRecord p)
            {
                var position = new Vec3Dto { x = member.X, y = member.Y, z = member.Z };
                return BuildObject(MemberPointer(member), SceneNames.Object(member.Id), member.Id, member.AssetId,
                    position, member.YawDeg, 1.0, asset.default_render, asset.default_physics, dynamic, p, "motifs");
            }

            private static bool IsStatic(string physicsRole, string motionKind)
            {
                return physicsRole == PhysicsDto.Static && motionKind == MotionDto.None;
            }

            private CatalogueAssetDto Asset(string assetId, string pointer)
            {
                if (Catalogue == null)
                {
                    return null;
                }
                if (!Catalogue.assets.TryGetValue(assetId, out var asset))
                {
                    throw new InvalidOperationException($"{pointer}: asset {assetId} is not in catalogue {Catalogue.catalogue_id}");
                }
                return asset;
            }

            private GameObject BuildObject(string pointer, string name, string id, string assetId, Vec3Dto position, double yawDeg,
                double scale, RenderDto render, PhysicsDto physics, bool dynamic, PhaseRecord p, string collection = "objects")
            {
                var asset = Asset(assetId, pointer);
                var go = new GameObject(name);
                go.transform.SetParent(_objects, false);
                go.transform.SetPositionAndRotation(ToVector(position), Yaw(yawDeg));
                go.transform.localScale = Vector3.one * (float)scale;
                bool hasModel = asset != null && Models.TryModel(assetId, out _);
                string ownedShape = null;
                if (asset != null && Models.TryGet(assetId, out var ownedEntry))
                {
                    ownedShape = ownedEntry.OwnedShape;
                }
                Mark(go, collection, id, pointer, physics.role, !hasModel && ownedShape == null);

                // The catalogue box (pivot at its bottom centre) stands in for the asset's mesh.
                Vector3 size = asset == null
                    ? Vector3.one
                    : new Vector3((float)asset.size_m.x, (float)asset.size_m.y, (float)asset.size_m.z);
                Transform parent = go.transform;
                if (asset != null && asset.hinge_offset_x_m.HasValue)
                {
                    // Hinged leaf: S3-B29 swings it by rotating "hinge" about its local y.
                    var hinge = new GameObject("hinge");
                    hinge.transform.SetParent(go.transform, false);
                    hinge.transform.localPosition = new Vector3((float)asset.hinge_offset_x_m.Value, 0f, 0f);
                    var leaf = new GameObject("leaf");
                    leaf.transform.SetParent(hinge.transform, false);
                    leaf.transform.localPosition = new Vector3(-(float)asset.hinge_offset_x_m.Value, 0f, 0f);
                    parent = leaf.transform;
                    p.Count("hinged");
                }
                var body = GameObject.CreatePrimitive(PrimitiveType.Cube);
                body.name = hasModel || ownedShape != null ? "collider" : "placeholder";
                body.transform.SetParent(parent, false);
                body.transform.localPosition = new Vector3(0f, 0.5f * size.y, 0f);
                body.transform.localScale = size;
                if (hasModel)
                {
                    // The baked model is the look and the catalogue box stays the collision shape (pivot at its bottom centre).
                    Models.TryModel(assetId, out var model);
                    Object.DestroyImmediate(body.GetComponent<MeshRenderer>());
                    Object.DestroyImmediate(body.GetComponent<MeshFilter>());
                    AttachModel(parent, model, assetId, render, p);
                }
                else if (ownedShape != null)
                {
                    // An owned primitive of the catalogue (the door leaf and cart are boxes, the mug a cylinder): the collision box is
                    // the catalogue's, the look is the primitive in the variant's flat colour.
                    Object.DestroyImmediate(body.GetComponent<MeshRenderer>());
                    Object.DestroyImmediate(body.GetComponent<MeshFilter>());
                    AttachOwnedShape(parent, ownedShape, assetId, size, render, p);
                }
                else
                {
                    var renderer = body.GetComponent<MeshRenderer>();
                    if (render.material_variant != CatalogueModels.DefaultVariant && CatalogueModels.VariantColours.TryGetValue(render.material_variant, out var variantColour))
                    {
                        // a placeholder box takes its variant's flat colour too, so that the variant is visible whatever the catalogue
                        renderer.sharedMaterial = OwnedMaterial("placeholder_" + render.material_variant, variantColour);
                        p.Count("placeholder_variants");
                    }
                    else
                    {
                        renderer.sharedMaterial = OwnedMaterial(dynamic ? "placeholder_mover" : "placeholder_static",
                            dynamic ? new Color(0.80f, 0.45f, 0.20f) : new Color(0.35f, 0.50f, 0.70f));
                    }
                    renderer.shadowCastingMode = render.cast_shadows == "off" ? ShadowCastingMode.Off : ShadowCastingMode.On;
                    renderer.receiveShadows = render.receive_shadows;
                    p.Count("asset_placeholders");
                }
                if (asset == null)
                {
                    p.Warnings.Add($"{pointer}: no catalogue, built a 1 m cube");
                }
                ApplyPhysicsMaterial(go, physics.material, pointer, p);
                return go;
            }

            /// <summary>
            /// The catalogue's physics material of the object (its writable physics.material) on every collider of it: the catalogue gives dynamic and static
            /// friction and bounciness, the template owns the combine mode (TemplatePhysics: minimum).
            /// </summary>
            private void ApplyPhysicsMaterial(GameObject go, string materialId, string pointer, PhaseRecord p)
            {
                if (Catalogue == null)
                {
                    return;
                }
                if (!Catalogue.physics_materials.TryGetValue(materialId, out var info))
                {
                    p.Warnings.Add($"{pointer}: physics material {materialId} is not in the catalogue");
                    return;
                }
                if (!_physicsMaterials.TryGetValue(materialId, out var material))
                {
                    material = TemplatePhysics.Make(materialId, (float)info.dynamic_friction, (float)info.static_friction, (float)info.bounciness);
                    _physicsMaterials[materialId] = material;
                }
                foreach (var collider in go.GetComponentsInChildren<Collider>(true))
                {
                    collider.sharedMaterial = material;
                }
                p.Count("physics_materials_applied");
            }

            private readonly Dictionary<string, PhysicsMaterial> _physicsMaterials = new Dictionary<string, PhysicsMaterial>(StringComparer.Ordinal);

            private void AttachOwnedShape(Transform parent, string shape, string assetId, Vector3 size, RenderDto render, PhaseRecord p)
            {
                PrimitiveType type;
                Vector3 scale = size;
                switch (shape)
                {
                    case "box":
                        type = PrimitiveType.Cube;
                        break;
                    case "cylinder":
                        type = PrimitiveType.Cylinder; // Unity's cylinder is 2 m tall and 1 m across
                        scale = new Vector3(size.x, 0.5f * size.y, size.z);
                        break;
                    default:
                        throw new InvalidOperationException($"{assetId}: unknown owned shape {shape}");
                }
                var visual = GameObject.CreatePrimitive(type);
                visual.name = "visual";
                Object.DestroyImmediate(visual.GetComponent<Collider>());
                visual.transform.SetParent(parent, false);
                visual.transform.localPosition = new Vector3(0f, 0.5f * size.y, 0f);
                visual.transform.localScale = scale;
                var renderer = visual.GetComponent<MeshRenderer>();
                renderer.shadowCastingMode = render.cast_shadows == "off" ? ShadowCastingMode.Off : ShadowCastingMode.On;
                renderer.receiveShadows = render.receive_shadows;
                string variant = render.material_variant;
                if (variant == CatalogueModels.DefaultVariant)
                {
                    variant = "grey";
                }
                if (!CatalogueModels.VariantColours.TryGetValue(variant, out var colour))
                {
                    throw new InvalidOperationException($"{assetId}: the material variant {variant} has no colour in the template's table");
                }
                renderer.sharedMaterial = OwnedMaterial($"owned_{assetId}_{variant}", colour);
                p.Count("asset_owned_shapes");
            }

            private void AttachModel(Transform parent, CatalogueModels.Entry model, string assetId, RenderDto render, PhaseRecord p)
            {
                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(model.Model);
                if (prefab == null)
                {
                    throw new InvalidOperationException($"{assetId}: the baked model {model.Model} is not imported");
                }
                var visual = (GameObject)PrefabUtility.InstantiatePrefab(prefab, parent);
                visual.name = "visual";
                // The prefab's own rotation and scale stay (a Z-up export is turned upright by its root); the offset is in the parent's frame.
                visual.transform.localPosition = model.Offset;
                var texture = model.Texture == null ? null : AssetDatabase.LoadAssetAtPath<Texture2D>(model.Texture);
                foreach (var renderer in visual.GetComponentsInChildren<Renderer>())
                {
                    renderer.shadowCastingMode = render.cast_shadows == "off" ? ShadowCastingMode.Off : ShadowCastingMode.On;
                    renderer.receiveShadows = render.receive_shadows;
                    var source = renderer.sharedMaterials;
                    var replaced = new Material[source.Length];
                    for (int i = 0; i < source.Length; i++)
                    {
                        replaced[i] = VariantMaterial(assetId, render.material_variant, source[i], texture);
                    }
                    renderer.sharedMaterials = replaced;
                }
                p.Count("asset_models");
            }

            /// <summary>
            /// "default" keeps the model's own colour (and the diffuse texture of a Poly Haven model); any other variant is the
            /// template's flat colour of that id. URP/Lit materials owned by the build, shared per asset, variant and source material.
            /// </summary>
            private Material VariantMaterial(string assetId, string variant, Material source, Texture2D texture)
            {
                string slot = source == null ? "none" : source.name;
                string id = $"model_{assetId}_{variant}_{slot}";
                Color colour;
                bool useTexture = false;
                if (variant == CatalogueModels.DefaultVariant)
                {
                    colour = Color.white;
                    if (texture != null)
                    {
                        useTexture = true;
                    }
                    else if (source != null && source.HasProperty("_BaseColor"))
                    {
                        colour = source.GetColor("_BaseColor");
                    }
                    else if (source != null && source.HasProperty("_Color"))
                    {
                        colour = source.GetColor("_Color");
                    }
                }
                else if (!CatalogueModels.VariantColours.TryGetValue(variant, out colour))
                {
                    throw new InvalidOperationException($"{assetId}: the material variant {variant} has no colour in the template's table");
                }
                var material = OwnedMaterial(id, colour);
                if (useTexture)
                {
                    material.SetTexture("_BaseMap", texture);
                }
                return material;
            }

            private static void ApplyStaticNav(GameObject go, string role, string id)
            {
                switch (role)
                {
                    case NavDto.ObstacleStatic:
                        SetLayer(go, SceneLayers.Furniture);
                        NotWalkable(go);
                        break;
                    case NavDto.ObstacleCarving:
                        SetLayer(go, SceneLayers.NavCarving);
                        break;
                    case NavDto.Ignored:
                        SetLayer(go, SceneLayers.NavIgnored);
                        break;
                    default:
                        throw new InvalidOperationException($"{id}: unknown nav role {role}");
                }
            }

            // ---- P3 ---------------------------------------------------------------------------

            public void P3SyncAndCrossCheck(PhaseRecord p)
            {
                Physics.SyncTransforms();
                p.Act("Physics.SyncTransforms()");
                var overlaps = JsonValue.NewArray();
                for (int i = 0; i < _staticPointers.Count; i++)
                {
                    for (int j = i + 1; j < _staticPointers.Count; j++)
                    {
                        float depth = MaxPenetration(Entity(_staticPointers[i]), Entity(_staticPointers[j]));
                        if (depth > OverlapToleranceM)
                        {
                            overlaps.Add(JsonValue.NewObject().Set("a", _staticPointers[i]).Set("b", _staticPointers[j])
                                .Set("depth_m", HierarchyLog.Round(depth)));
                        }
                    }
                }
                p.Value("object_overlaps", overlaps);
                p.Count("object_pairs_checked", _staticPointers.Count * (_staticPointers.Count - 1) / 2);

                var wallOverlaps = JsonValue.NewArray();
                foreach (string pointer in _staticPointers)
                {
                    float depth = 0f;
                    foreach (var wall in _walls)
                    {
                        depth = Mathf.Max(depth, MaxPenetration(Entity(pointer), wall));
                    }
                    if (depth > OverlapToleranceM)
                    {
                        wallOverlaps.Add(JsonValue.NewObject().Set("object", pointer).Set("depth_m", HierarchyLog.Round(depth)));
                    }
                }
                p.Value("object_wall_overlaps", wallOverlaps);

                var supportGaps = JsonValue.NewArray();
                foreach (var entry in _spec.objects)
                {
                    double gap;
                    var support = entry.Value.support;
                    if (support.kind == SupportDto.Floor)
                    {
                        gap = entry.Value.transform.position.y;
                    }
                    else if (support.kind == SupportDto.Instance && Catalogue != null && _spec.objects.TryGetValue(support.ref_id, out var under))
                    {
                        double top = under.transform.position.y
                            + Asset(under.asset_id, Pointer("objects", support.ref_id)).size_m.y * under.transform.uniform_scale;
                        gap = entry.Value.transform.position.y - top;
                    }
                    else
                    {
                        continue;
                    }
                    if (Math.Abs(gap) > SupportGapToleranceM)
                    {
                        supportGaps.Add(JsonValue.NewObject().Set("object", Pointer("objects", entry.Key)).Set("gap_m", Math.Round(gap, 6)));
                    }
                }
                p.Value("support_gaps", supportGaps);
                if (overlaps.Count > 0 || wallOverlaps.Count > 0 || supportGaps.Count > 0)
                {
                    p.Warnings.Add("the Unity cross-check found overlaps or support gaps; the Python pre-check decides");
                }
                p.Act("cross-checked static overlaps (objects, walls) and floor and instance supports; the remaining static gates (bounds, wall supports, route corridors) run at the end of P5 with the dynamic bodies and robots");
            }

            private static float MaxPenetration(GameObject a, GameObject b)
            {
                float best = 0f;
                foreach (var ca in a.GetComponentsInChildren<Collider>())
                {
                    foreach (var cb in b.GetComponentsInChildren<Collider>())
                    {
                        if ((ca is MeshCollider mca && !mca.convex) || (cb is MeshCollider mcb && !mcb.convex))
                        {
                            continue;
                        }
                        if (Physics.ComputePenetration(ca, ca.transform.position, ca.transform.rotation,
                                cb, cb.transform.position, cb.transform.rotation, out _, out float distance))
                        {
                            best = Mathf.Max(best, distance);
                        }
                    }
                }
                return best;
            }

            // ---- P4 ---------------------------------------------------------------------------

            public void P4NavMesh(PhaseRecord p)
            {
                int mask = 0;
                var included = JsonValue.NewArray();
                foreach (string layer in _spec.navigation.include_layers)
                {
                    if (!NavLayers.TryGetValue(layer, out string templateLayer))
                    {
                        throw new InvalidOperationException(
                            $"/navigation/include_layers: {layer} is not a spec layer ({string.Join(", ", NavLayers.Keys)})");
                    }
                    mask |= 1 << SceneLayers.Index(templateLayer);
                    included.Add(JsonValue.From(templateLayer));
                }
                // One NavMesh per agent type the robots plan on: the humanoid's and the Jackal's agent types
                // (radius, height, step, slope; ProjectSettings/NavMeshAreas.asset), never the template's type 0, whose
                // 0.5 m radius closes any 1.0 m door. A spec with no robot bakes type 0.
                var names = new SortedSet<string>(CodePointComparer.Instance);
                foreach (var robot in _spec.robots.Values)
                {
                    names.Add(AgentTypeFor(robot.prefab_id) ?? "default");
                }
                if (names.Count == 0)
                {
                    names.Add("default");
                }
                var agentTypes = JsonValue.NewArray();
                foreach (string name in names)
                {
                    var surface = _result.Root.AddComponent<NavMeshSurface>();
                    surface.collectObjects = CollectObjects.Children;
                    surface.layerMask = mask;
                    surface.useGeometry = NavMeshCollectGeometry.PhysicsColliders;
                    surface.agentTypeID = name == "default" ? 0 : NavBake.AgentTypeId(name);
                    surface.overrideVoxelSize = true;
                    surface.voxelSize = NavBake.VoxelSizeM;
                    surface.BuildNavMesh();
                    if (surface.navMeshData == null)
                    {
                        throw new InvalidOperationException($"NavMeshSurface.BuildNavMesh() produced no data for agent type {name}");
                    }
                    _result.Surfaces[name] = surface;
                    var settings = NavMesh.GetSettingsByID(surface.agentTypeID);
                    agentTypes.Add(JsonValue.NewObject()
                        .Set("name", name)
                        .Set("agent_type_id", (long)surface.agentTypeID)
                        .Set("agent_radius_m", HierarchyLog.Round(settings.agentRadius))
                        .Set("agent_height_m", HierarchyLog.Round(settings.agentHeight))
                        .Set("agent_climb_m", HierarchyLog.Round(settings.agentClimb))
                        .Set("agent_slope_deg", HierarchyLog.Round(settings.agentSlope))
                        .Set("voxel_size_m", HierarchyLog.Round(NavBake.VoxelSizeM)));
                    p.Count("navmeshes");
                }
                p.Value("include_layers", JsonWrite.Strings(_spec.navigation.include_layers));
                p.Value("template_layers", included);
                p.Value("agent_types", agentTypes);
                var all = NavMesh.CalculateTriangulation();
                p.Count("navmesh_vertices", all.vertices.Length);
                p.Count("navmesh_triangles", all.indices.Length / 3);
                p.Defer("the humanoid's r_h on the admitted avatar (T9) and the Jackal's radius once more at G1b; both agent types are baked from NavMeshAreas.asset", "S3-B25, S3-B26");
                p.Act("baked one NavMesh per robot agent type in EditMode over include_layers");
            }

            // ---- P5 ---------------------------------------------------------------------------

            public void P5DynamicAndRobots(PhaseRecord p)
            {
                foreach (var entry in _spec.objects)
                {
                    var spec = entry.Value;
                    string pointer = Pointer("objects", entry.Key);
                    if (IsStatic(spec.physics.role, spec.motion.kind))
                    {
                        if (spec.nav.role == NavDto.ObstacleCarving)
                        {
                            AddObstacle(Entity(pointer), true);
                            p.Count("carving_obstacles_static");
                        }
                        continue;
                    }
                    var go = BuildObject(pointer, SceneNames.Object(entry.Key), entry.Key, spec.asset_id, spec.transform.position,
                        spec.transform.yaw_deg, spec.transform.uniform_scale, spec.render, spec.physics, true, p);
                    MakeDynamic(go, spec.physics, spec.nav.role, entry.Key, p);
                    if (spec.motion.kind != MotionDto.None)
                    {
                        AddPlayback(go, spec.motion, spec.transform.position, spec.transform.yaw_deg);
                        p.Count("keyframes", spec.motion.keyframes.Count);
                        p.Count("playbacks");
                    }
                }
                foreach (var member in _members)
                {
                    var asset = Asset(member.AssetId, "/motifs/" + member.MotifId);
                    if (IsStatic(asset.default_physics.role, MotionDto.None))
                    {
                        if (asset.default_nav.role == NavDto.ObstacleCarving)
                        {
                            AddObstacle(Entity(MemberPointer(member)), true);
                            p.Count("carving_obstacles_static");
                        }
                        continue;
                    }
                    var go = BuildMember(member, asset, true, p);
                    MakeDynamic(go, asset.default_physics, asset.default_nav.role, member.Id, p);
                }
                foreach (var entry in _spec.robots)
                {
                    BuildRobot(entry.Key, entry.Value, p);
                }
                p.Act("placed movers, dynamic props and robots");
                RunStaticGates(p);
            }

            /// <summary>
            /// The static gates (overlap, out of bounds, support, straight route corridor) of StaticGates on the bodies as built, with every object, mover and
            /// robot in place (P3 only had the static ones). Logged and warned, never failing: the Python pre-check decides.
            /// </summary>
            private void RunStaticGates(PhaseRecord p)
            {
                if (Catalogue == null)
                {
                    p.Warnings.Add("no catalogue was supplied: the static gates were not run");
                    return;
                }
                try
                {
                    _staticGates = StaticGateCheck.Run(_result, _spec, Catalogue, _members);
                }
                catch (Exception exception) when (exception is KeyNotFoundException || exception is InvalidOperationException)
                {
                    // a spec the catalogue does not cover (an asset or robot prefab it lacks): the Python validation refuses it before a job ever builds it
                    p.Warnings.Add("the static gates could not run: " + exception.Message);
                    return;
                }
                p.Value("static_findings", StaticGateCheck.FindingsJson(_staticGates.BuiltFindings));
                p.Value("builder_placement_mismatches", JsonValue.From(_staticGates.Mismatches.Count));
                p.Count("static_bodies_checked", _staticGates.Bodies);
                if (_staticGates.Mismatches.Count > 0)
                {
                    p.Warnings.Add("the builder placed " + _staticGates.Mismatches.Count + " bodies away from the spec: " + string.Join("; ", _staticGates.Mismatches));
                }
                if (_staticGates.BuiltFindings.Count > 0)
                {
                    p.Warnings.Add("the static gates found " + _staticGates.BuiltFindings.Count + " problems at t = 0; the Python pre-check decides");
                }
                p.Act("ran the static gates on the built bodies: overlap, out of bounds, support (floor, instance, wall) and the straight route corridors");
            }

            private StaticGateResult _staticGates;

            /// <summary>Adds the keyframe playback of a mover; the episode starts it (EpisodeRunner).</summary>
            private static void AddPlayback(GameObject go, MotionDto motion, Vec3Dto position, double yawDeg)
            {
                var playback = go.AddComponent<MoverPlayback>();
                playback.kind = motion.kind;
                playback.basePosition = ToVector(position);
                playback.baseYawDeg = (float)yawDeg;
                playback.times = new float[motion.keyframes.Count];
                playback.positions = new Vector3[motion.keyframes.Count];
                playback.yaws = new float[motion.keyframes.Count];
                for (int i = 0; i < motion.keyframes.Count; i++)
                {
                    var frame = motion.keyframes[i];
                    playback.times[i] = (float)frame.t_s;
                    playback.yaws[i] = (float)frame.yaw_deg;
                    if (frame.position != null)
                    {
                        playback.positions[i] = ToVector(frame.position);
                    }
                }
                if (motion.kind == MotionDto.Hinge)
                {
                    playback.hinge = go.transform.Find("hinge");
                    if (playback.hinge == null)
                    {
                        throw new InvalidOperationException($"{go.name}: a hinge mover needs a hinged asset (the catalogue's hinge_offset_x_m)");
                    }
                }
            }

            private static void MakeDynamic(GameObject go, PhysicsDto physics, string navRole, string id, PhaseRecord p)
            {
                SetLayer(go, SceneLayers.Mover);
                var body = go.AddComponent<Rigidbody>();
                bool kinematic = physics.role != PhysicsDto.DynamicProp;
                body.isKinematic = kinematic;
                body.useGravity = !kinematic;
                body.mass = (float)physics.mass_kg;
                switch (navRole)
                {
                    case NavDto.ObstacleStatic:
                        AddObstacle(ObstacleHost(go), false);
                        p.Count("obstacles_not_carving");
                        break;
                    case NavDto.ObstacleCarving:
                        AddObstacle(ObstacleHost(go), true);
                        p.Count("carving_obstacles_movers");
                        break;
                    case NavDto.Ignored:
                        break;
                    default:
                        throw new InvalidOperationException($"{id}: unknown nav role {navRole}");
                }
                p.Count(kinematic ? "kinematic_movers" : "dynamic_props");
            }

            /// <summary>
            /// The object an obstacle of this mover goes on: the leaf of a hinged asset (the playback turns its hinge, and an obstacle on
            /// the root would carve the closed door for ever), otherwise the object itself.
            /// </summary>
            private static GameObject ObstacleHost(GameObject go)
            {
                var leaf = go.transform.Find("hinge/leaf");
                return leaf != null ? leaf.gameObject : go;
            }

            private static void AddObstacle(GameObject go, bool carve)
            {
                var bounds = LocalBounds(go);
                var obstacle = go.AddComponent<NavMeshObstacle>();
                obstacle.shape = NavMeshObstacleShape.Box;
                obstacle.center = bounds.center;
                obstacle.size = bounds.size;
                obstacle.carving = carve;
                obstacle.carveOnlyStationary = false;
            }

            private static Bounds LocalBounds(GameObject go)
            {
                var bounds = new Bounds(new Vector3(0f, 0.5f, 0f), Vector3.one);
                bool first = true;
                foreach (var filter in go.GetComponentsInChildren<MeshFilter>())
                {
                    var mesh = filter.sharedMesh;
                    if (mesh == null)
                    {
                        continue;
                    }
                    var matrix = go.transform.worldToLocalMatrix * filter.transform.localToWorldMatrix;
                    var b = mesh.bounds;
                    for (int i = 0; i < 8; i++)
                    {
                        var corner = b.center + Vector3.Scale(b.extents, new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1));
                        var local = matrix.MultiplyPoint3x4(corner);
                        if (first)
                        {
                            bounds = new Bounds(local, Vector3.zero);
                            first = false;
                        }
                        else
                        {
                            bounds.Encapsulate(local);
                        }
                    }
                }
                return bounds;
            }

            private void BuildRobot(string id, RobotSpecDto spec, PhaseRecord p)
            {
                var go = new GameObject(SceneNames.Robot(id));
                go.transform.SetParent(_robots, false);
                go.transform.SetPositionAndRotation(ToVector(spec.spawn.position), Yaw(spec.spawn.yaw_deg));
                Mark(go, "robots", id, Pointer("robots", id), spec.prefab_id, true);
                RobotPrefabInfoDto info = null;
                Catalogue?.robot_prefabs.TryGetValue(spec.prefab_id, out info);
                GameObject body;
                switch (spec.prefab_id)
                {
                    case RobotSpecDto.Jackal:
                    {
                        if (BuildJackal(go, id, spec, info, p))
                        {
                            p.Count("robots");
                            return;
                        }
                        // The baked prefab is not in the template: a chassis box stands in, and says so.
                        float width = info != null ? 2f * (float)info.half_width_m : 0.42f;
                        float length = info != null ? (float)info.length_m : 0.51f;
                        float height = info != null ? (float)info.height_m : 0.25f;
                        body = GameObject.CreatePrimitive(PrimitiveType.Cube);
                        body.transform.SetParent(go.transform, false);
                        body.transform.localPosition = new Vector3(0f, 0.5f * height, 0f);
                        body.transform.localScale = new Vector3(width, height, length);
                        p.Defer($"Jackal prefab, ArticulationBody skid-steer and follower for /robots/{id}: {JackalBody.PrefabPath} is not baked", "S3-B25");
                        break;
                    }
                    case RobotSpecDto.Humanoid:
                    {
                        BuildHumanoid(go, id, spec, p);
                        p.Count("robots");
                        return;
                    }
                    default:
                        throw new InvalidOperationException($"/robots/{id}/prefab_id: unknown prefab {spec.prefab_id}");
                }
                body.name = "placeholder";
                var renderer = body.GetComponent<MeshRenderer>();
                renderer.sharedMaterial = OwnedMaterial("placeholder_robot", new Color(0.90f, 0.75f, 0.10f));
                renderer.shadowCastingMode = spec.render.cast_shadows == "off" ? ShadowCastingMode.Off : ShadowCastingMode.On;
                SetLayer(go, SceneLayers.Robot);
                p.Count("robots");
            }

            private void BuildHumanoid(GameObject go, string id, RobotSpecDto spec, PhaseRecord p)
            {
                if (spec.driver != HumanoidBody.Driver)
                {
                    throw new InvalidOperationException($"/robots/{id}/driver: {spec.driver} does not drive {spec.prefab_id}");
                }
                float baseOffset = (float)(spec.@params.base_offset_m ?? 0.0);
                var avatar = HumanoidAvatarBuild.Find(out string avatarWhy);
                HumanoidRig rig;
                if (avatar != null)
                {
                    // A02, staged by the job (DEC-40): the template's humanoid wherever its bytes can be present.
                    rig = HumanoidAvatarBuild.Build(go, SceneLayers.Index(SceneLayers.Robot), SceneLayers.Index(SceneLayers.Limb), avatar,
                        OwnedMaterial("humanoid_a02", new Color(0.72f, 0.74f, 0.78f)), baseOffset, out float avatarScale);
                    p.Value("humanoid_body", JsonValue.From("A02 (Unity Starter Assets)"));
                    p.Count("humanoid_avatar_triangles", avatar.Triangles);
                    p.Value("humanoid_avatar_scale", JsonValue.From(HierarchyLog.Round(avatarScale)));
                    p.Value("humanoid_avatar_walk_speed_m_s", JsonValue.From(HierarchyLog.Round(avatar.WalkSpeedMS)));
                }
                else
                {
                    rig = HumanoidBody.Build(go, SceneLayers.Index(SceneLayers.Robot), SceneLayers.Index(SceneLayers.Limb),
                        OwnedMaterial("placeholder_robot", new Color(0.90f, 0.75f, 0.10f)), baseOffset);
                    p.Value("humanoid_body", JsonValue.From($"placeholder capsule rig ({avatarWhy})"));
                }
                var shadows = spec.render.cast_shadows == "off" ? ShadowCastingMode.Off : ShadowCastingMode.On;
                foreach (var renderer in go.GetComponentsInChildren<Renderer>())
                {
                    if (renderer is MeshRenderer || renderer is SkinnedMeshRenderer)
                    {
                        renderer.shadowCastingMode = shadows;
                    }
                }
                var driver = go.AddComponent<HumanoidDriver>();
                driver.maxSpeed = (float)spec.max_speed_m_s;
                foreach (var waypoint in spec.waypoints)
                {
                    driver.route.Add(ToVector(waypoint));
                }
                driver.route.Add(ToVector(spec.goal));
                driver.Configure(NavBake.AgentTypeId(HumanoidBody.AgentTypeName), HumanoidBody.NavigationRadiusM);
                p.Count("humanoid_limb_capsules", rig.limbs.Length);
                p.Value("humanoid_navigation_radius_m", JsonValue.From(HierarchyLog.Round(HumanoidBody.NavigationRadiusM)));
                if (avatar == null)
                {
                    p.Defer($"humanoid avatar mesh and Animator walk clip for /robots/{id}: {avatarWhy}; the body is the placeholder capsule rig", "S3-B26");
                }
            }

            /// <summary>Instantiates the baked Jackal prefab with its drive and follower; false when the prefab is not in the template.</summary>
            private bool BuildJackal(GameObject go, string id, RobotSpecDto spec, RobotPrefabInfoDto info, PhaseRecord p)
            {
                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(JackalBody.PrefabPath);
                if (prefab == null)
                {
                    return false;
                }
                if (spec.driver != JackalBody.Driver)
                {
                    throw new InvalidOperationException($"/robots/{id}/driver: {spec.driver} does not drive {spec.prefab_id} here (only {JackalBody.Driver} is built)");
                }
                var options = new JackalAssembler.Options
                {
                    WheelFriction = (float)(spec.@params.wheel_friction ?? 1.0),
                    MaxSpeedMS = (float)spec.max_speed_m_s,
                    PayloadMassKg = (float)spec.payload.mass_kg,
                    PayloadComHeightM = (float)spec.payload.com_height_m,
                    AgentTypeId = NavBake.AgentTypeId(JackalBody.AgentTypeName),
                    RobotLayer = SceneLayers.Index(SceneLayers.Robot),
                };
                foreach (var waypoint in spec.waypoints)
                {
                    options.Route.Add(ToVector(waypoint));
                }
                options.Route.Add(ToVector(spec.goal));
                JackalAssembler.Assemble(go, prefab, options);
                var shadows = spec.render.cast_shadows == "off" ? ShadowCastingMode.Off : ShadowCastingMode.On;
                foreach (var renderer in go.GetComponentsInChildren<Renderer>())
                {
                    renderer.shadowCastingMode = shadows;
                }
                p.Count("jackal_articulation_bodies", go.GetComponentsInChildren<ArticulationBody>().Length);
                p.Value("jackal_navigation_radius_m", JsonValue.From(HierarchyLog.Round(JackalBody.NavigationRadiusM)));
                p.Value("jackal_payload_kg", JsonValue.From(HierarchyLog.Round((float)spec.payload.mass_kg)));
                return true;
            }

            // ---- P6 ---------------------------------------------------------------------------

            public void P6Lights(PhaseRecord p)
            {
                var lighting = _spec.lighting;
                if (lighting.mode != "realtime_only")
                {
                    throw new InvalidOperationException($"/lighting/mode: {lighting.mode} is not realtime_only");
                }
                var sun = new GameObject(SceneNames.Sun);
                sun.transform.SetParent(_lighting, false);
                sun.transform.rotation = SunRotation(lighting.sun.azimuth_deg, lighting.sun.elevation_deg);
                var sunLight = sun.AddComponent<Light>();
                sunLight.type = LightType.Directional;
                sunLight.intensity = (float)lighting.sun.intensity;
                sunLight.shadows = Shadows(lighting.sun.shadows, "/lighting/sun/shadows");
                sunLight.lightmapBakeType = LightmapBakeType.Realtime;
                Mark(sun, "lighting", "sun", "/lighting/sun", "sun", false);
                Attach(sun, lighting.sun.attach_to, "/lighting/sun/attach_to", p);
                p.Count("sun");

                foreach (var entry in lighting.lights)
                {
                    var spec = entry.Value;
                    string pointer = "/lighting/lights/" + JsonValue.EscapePointer(entry.Key);
                    var go = new GameObject(SceneNames.Light(entry.Key));
                    go.transform.SetParent(_lighting, false);
                    go.transform.SetPositionAndRotation(ToVector(spec.pose.position), Rotation(spec.pose));
                    var light = go.AddComponent<Light>();
                    switch (spec.type)
                    {
                        case LightSpecDto.Point:
                            light.type = LightType.Point;
                            break;
                        case LightSpecDto.Spot:
                            light.type = LightType.Spot;
                            if (!spec.spot_angle_deg.HasValue)
                            {
                                throw new InvalidOperationException($"{pointer}/spot_angle_deg: a spot light needs an angle");
                            }
                            light.spotAngle = (float)spec.spot_angle_deg.Value;
                            break;
                        default:
                            throw new InvalidOperationException($"{pointer}/type: unknown type {spec.type}");
                    }
                    light.range = (float)spec.range_m;
                    light.intensity = (float)spec.intensity;
                    light.shadows = Shadows(spec.shadows, pointer + "/shadows");
                    light.lightmapBakeType = LightmapBakeType.Realtime;
                    Mark(go, "lighting", entry.Key, pointer, spec.type, false);
                    Attach(go, spec.attach_to, pointer + "/attach_to", p);
                    p.Count("lights");
                }
                p.Value("requested_shadow_distance_m", JsonValue.From(lighting.urp.shadow_distance_m));
                p.Value("requested_cascade_count", JsonValue.From(lighting.urp.cascade_count));
                p.Value("fixed_ev", JsonValue.From(lighting.exposure.fixed_ev));
                // Neither persists in the scene: the episode applies the URP values for its run (UrpOverride) and the capture the exposure
                // (EpisodeCapture), and both read them back (contract §17).
                p.Act("left /lighting/urp to the episode (UrpOverride, P9) and /lighting/exposure to the capture (EpisodeCapture)");
                p.Act("placed the sun and the punctual lights (realtime only; attached lights keep their world pose)");
            }

            private void Attach(GameObject light, string attachTo, string pointer, PhaseRecord p)
            {
                if (attachTo == SunDto.World)
                {
                    return;
                }
                // Entity ids share one namespace (schemas/v2/README.md), so at most one of these exists.
                if (!_result.Entities.TryGetValue(Pointer("objects", attachTo), out var target)
                    && !_result.Entities.TryGetValue(Pointer("robots", attachTo), out target))
                {
                    throw new InvalidOperationException($"{pointer}: {attachTo} is neither world nor an object or robot id");
                }
                // A Jackal's holder never moves: its articulation chassis is the robot's pose (JackalDrive.Root).
                var drive = target.GetComponentInChildren<JackalDrive>(true);
                light.transform.SetParent(drive != null ? drive.Root : target.transform, true);
                p.Count("attached_lights");
            }

            // ---- P7 ---------------------------------------------------------------------------

            public void P7Cameras(PhaseRecord p)
            {
                var spec = _spec.presentation_camera;
                var go = new GameObject(SceneNames.Camera("presentation"));
                go.transform.SetParent(_cameras, false);
                go.transform.SetPositionAndRotation(ToVector(spec.pose.position), Rotation(spec.pose));
                var camera = go.AddComponent<Camera>();
                camera.fieldOfView = (float)spec.fov_deg;
                camera.enabled = false;
                Mark(go, "cameras", "presentation", "/presentation_camera", "presentation", false);
                p.Count("presentation_cameras");
                p.Act("placed the presentation camera (disabled; never read by a gate)");
                p.Defer("template-owned measurement cameras placed from the frozen GoalSpec (room_cap_v1, yard_cap_v1)", "S3-B30");
            }

            // ---- P8, P9 -----------------------------------------------------------------------

            public void P8Save(PhaseRecord p)
            {
                if (!_options.SaveScene)
                {
                    p.Status = PhaseStatus.Skipped;
                    p.Act("not saved by this caller");
                    return;
                }
                if (!AssetDatabase.IsValidFolder(SceneFolder))
                {
                    AssetDatabase.CreateFolder("Assets/SceneLabV2", "Scenes");
                }
                foreach (var entry in _result.Surfaces)
                {
                    if (entry.Value.navMeshData != null)
                    {
                        AssetDatabase.CreateAsset(entry.Value.navMeshData, NavMeshPath(entry.Key));
                        p.Act("saved the NavMesh data as " + NavMeshPath(entry.Key));
                    }
                }
                if (!EditorSceneManager.SaveScene(SceneManager.GetActiveScene(), ScenePath))
                {
                    throw new InvalidOperationException($"SaveScene returned false for {ScenePath}");
                }
                AssetDatabase.SaveAssets();
                p.Value("scene_path", JsonValue.From(ScenePath));
                p.Act("saved the scene");
                p.Defer("the named, spec-parameterised EditMode gate tests run in the EditMode launch", "S3-B31");
            }

            public void P9PlayMode(PhaseRecord p)
            {
                p.Status = PhaseStatus.Pending;
                p.Defer("2 s pre-roll with robots and movers frozen, then the 30 s episode at captureDeltaTime = fixedDeltaTime = 0.02 (telemetry v2)", "S3-B27");
                p.Defer("probe streams A and B and the canonical frames", "S3-B30");
            }

            // ---- helpers ----------------------------------------------------------------------

            private GameObject Entity(string pointer)
            {
                return _result.Entities[pointer];
            }

            private void Mark(GameObject go, string collection, string id, string pointer, string role, bool placeholder)
            {
                var entity = go.AddComponent<SceneEntity>();
                entity.collection = collection;
                entity.entityId = id;
                entity.pointer = pointer;
                entity.role = role;
                entity.placeholder = placeholder;
                if (_result.Entities.ContainsKey(pointer))
                {
                    throw new InvalidOperationException($"{pointer} was built twice");
                }
                _result.Entities[pointer] = go;
            }

            private Material OwnedMaterial(string id, Color colour)
            {
                if (_materials.TryGetValue(id, out var material))
                {
                    return material;
                }
                var shader = Shader.Find("Universal Render Pipeline/Lit");
                if (shader == null)
                {
                    throw new InvalidOperationException("URP/Lit shader not found in the template");
                }
                material = new Material(shader) { name = id };
                material.SetColor("_BaseColor", colour);
                _materials[id] = material;
                return material;
            }

            private static void SetLayer(GameObject go, string layer)
            {
                int index = SceneLayers.Index(layer);
                foreach (var transform in go.GetComponentsInChildren<Transform>(true))
                {
                    transform.gameObject.layer = index;
                }
            }

            private static void NotWalkable(GameObject go)
            {
                var modifier = go.AddComponent<NavMeshModifier>();
                modifier.overrideArea = true;
                modifier.area = 1; // the built-in "Not Walkable" area
                modifier.applyToChildren = true;
            }
        }
    }
}
