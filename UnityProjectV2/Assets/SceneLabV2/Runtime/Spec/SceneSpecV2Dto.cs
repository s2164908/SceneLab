// SceneSpec v2 DTO (S3-B23; docs/stage3/03_agent_architecture.md §7.1).
//
// Follows E1's contract verbatim: src/scenelab/contracts/v2/scene.py and schemas/v2/SceneSpec.json
// (conventions in schemas/v2/README.md). Field names are the JSON names (snake_case). Every class
// reads strictly (an unknown or missing key is an error carrying its JSON pointer) and writes every
// field back, nulls included, so canonical(Read(spec)) reproduces the canonical spec bytes: the
// SceneSpecV2Dto_RoundTrips_CanonicalFixture contract. Unions carry their discriminator and only the
// chosen variant's members. Collections are id-keyed maps iterated in code point order of the ids,
// so the builder creates GameObjects in a deterministic order. Bounds and cross-references are the
// Python validator's job; the DTO checks structure and the discriminators only.

using System.Collections.Generic;
using SceneLab.V2.Json;

namespace SceneLab.V2.Spec
{
    public sealed class Vec3Dto
    {
        public double x;
        public double y;
        public double z;

        public static Vec3Dto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new Vec3Dto { x = r.Double("x"), y = r.Double("y"), z = r.Double("z") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("x", x).Set("y", y).Set("z", z);
    }

    /// <summary>A point on the floor plane (Unity x and z).</summary>
    public sealed class Vec2Dto
    {
        public double x;
        public double z;

        public static Vec2Dto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new Vec2Dto { x = r.Double("x"), z = r.Double("z") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("x", x).Set("z", z);
    }

    /// <summary>Position plus a heading about +y (robots, features): Quaternion.Euler(0, yaw, 0).</summary>
    public sealed class PlanarPoseDto
    {
        public Vec3Dto position;
        public double yaw_deg;

        public static PlanarPoseDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new PlanarPoseDto { position = r.Object("position", Vec3Dto.Read), yaw_deg = r.Double("yaw_deg") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("position", position.ToJson()).Set("yaw_deg", yaw_deg);
    }

    /// <summary>Position plus Unity Euler angles (lights, cameras): Quaternion.Euler(pitch, yaw, roll).</summary>
    public sealed class PoseDto
    {
        public Vec3Dto position;
        public double yaw_deg;
        public double pitch_deg;
        public double roll_deg;

        public static PoseDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new PoseDto
            {
                position = r.Object("position", Vec3Dto.Read),
                yaw_deg = r.Double("yaw_deg"),
                pitch_deg = r.Double("pitch_deg"),
                roll_deg = r.Double("roll_deg"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("position", position.ToJson())
            .Set("yaw_deg", yaw_deg).Set("pitch_deg", pitch_deg).Set("roll_deg", roll_deg);
    }

    public sealed class AabbXzDto
    {
        public double min_x;
        public double min_z;
        public double max_x;
        public double max_z;

        public static AabbXzDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new AabbXzDto
            {
                min_x = r.Double("min_x"),
                min_z = r.Double("min_z"),
                max_x = r.Double("max_x"),
                max_z = r.Double("max_z"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("min_x", min_x).Set("min_z", min_z).Set("max_x", max_x).Set("max_z", max_z);
    }

    public sealed class TemplateRefDto
    {
        public string template_sha256;
        public string library_snapshot_sha256;
        public string catalogue_sha256;

        public static TemplateRefDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new TemplateRefDto
            {
                template_sha256 = r.String("template_sha256"),
                library_snapshot_sha256 = r.String("library_snapshot_sha256"),
                catalogue_sha256 = r.String("catalogue_sha256"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("template_sha256", template_sha256)
            .Set("library_snapshot_sha256", library_snapshot_sha256)
            .Set("catalogue_sha256", catalogue_sha256);
    }

    // ---- shell ------------------------------------------------------------------------------

    public abstract class ShellDto
    {
        public const string PipeKind = "pipe";
        public const string RoomKind = "room";
        public const string YardKind = "yard";

        public abstract string Kind { get; }

        public abstract JsonValue ToJson();

        public static ShellDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            string kind = r.String("kind");
            ShellDto shell;
            switch (kind)
            {
                case PipeKind:
                    shell = PipeShellDto.ReadBody(r);
                    break;
                case RoomKind:
                    shell = RoomShellDto.ReadBody(r);
                    break;
                case YardKind:
                    shell = YardShellDto.ReadBody(r);
                    break;
                default:
                    throw new SpecFormatException(r.Child("kind"), $"unknown shell kind {JsonValue.Quote(kind)}");
            }
            r.Finish();
            return shell;
        }
    }

    /// <summary>Stage 2's pipe under v2, for fallback FB10 only; the v2 builder does not build it (05 §4.4).</summary>
    public sealed class PipeShellDto : ShellDto
    {
        public List<Vec3Dto> centreline = new List<Vec3Dto>();
        public double inner_radius_m;
        public long radial_segments;
        public long axial_segments;
        public double wall_thickness_m;
        public string material_id;

        public override string Kind => PipeKind;

        internal static PipeShellDto ReadBody(JsonObjectReader r)
        {
            return new PipeShellDto
            {
                centreline = r.List("centreline", Vec3Dto.Read),
                inner_radius_m = r.Double("inner_radius_m"),
                radial_segments = r.Integer("radial_segments"),
                axial_segments = r.Integer("axial_segments"),
                wall_thickness_m = r.Double("wall_thickness_m"),
                material_id = r.String("material_id"),
            };
        }

        public override JsonValue ToJson() => JsonValue.NewObject()
            .Set("kind", Kind)
            .Set("centreline", JsonWrite.List(centreline, v => v.ToJson()))
            .Set("inner_radius_m", inner_radius_m)
            .Set("radial_segments", radial_segments)
            .Set("axial_segments", axial_segments)
            .Set("wall_thickness_m", wall_thickness_m)
            .Set("material_id", material_id);
    }

    /// <summary>A room's floor polygon (on the 0.1 m grid, either winding) and its ceiling height.</summary>
    public sealed class RoomDto
    {
        public List<Vec2Dto> polygon = new List<Vec2Dto>();
        public double height_m;

        public static RoomDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new RoomDto { polygon = r.List("polygon", Vec2Dto.Read), height_m = r.Double("height_m") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("polygon", JsonWrite.List(polygon, v => v.ToJson())).Set("height_m", height_m);
    }

    /// <summary>Edge `edge` of room `room_id` runs from polygon[edge] to the next vertex; offset_m is along it.</summary>
    public sealed class WallRefDto
    {
        public string room_id;
        public long edge;
        public double offset_m;

        public static WallRefDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new WallRefDto { room_id = r.String("room_id"), edge = r.Integer("edge"), offset_m = r.Double("offset_m") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("room_id", room_id).Set("edge", edge).Set("offset_m", offset_m);
    }

    /// <summary>A doorway (sill_m = 0) or window cut through the wall at wall_ref and any collinear wall.</summary>
    public sealed class OpeningDto
    {
        public WallRefDto wall_ref;
        public double width_m;
        public double height_m;
        public double sill_m;

        public static OpeningDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new OpeningDto
            {
                wall_ref = r.Object("wall_ref", WallRefDto.Read),
                width_m = r.Double("width_m"),
                height_m = r.Double("height_m"),
                sill_m = r.Double("sill_m"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("wall_ref", wall_ref.ToJson()).Set("width_m", width_m).Set("height_m", height_m).Set("sill_m", sill_m);
    }

    /// <summary>
    /// A threshold or curb (height_m) or a ramp (slope_deg). pose is the centre of the footprint with
    /// yaw along the direction of travel; width_m runs across travel (local x), depth_m along it.
    /// </summary>
    public sealed class FeatureDto
    {
        public const string Threshold = "threshold";
        public const string Curb = "curb";
        public const string Ramp = "ramp";

        public string kind;
        public PlanarPoseDto pose;
        public double width_m;
        public double depth_m;
        /// <summary>Threshold and curb only.</summary>
        public double height_m;
        /// <summary>Ramp only.</summary>
        public double slope_deg;

        public static JsonRead<FeatureDto> ReaderFor(params string[] kinds)
        {
            return (value, pointer) =>
            {
                var r = new JsonObjectReader(value, pointer);
                var dto = new FeatureDto { kind = r.String("kind") };
                if (System.Array.IndexOf(kinds, dto.kind) < 0)
                {
                    throw new SpecFormatException(r.Child("kind"), $"feature kind {JsonValue.Quote(dto.kind)} is not allowed here ({string.Join(", ", kinds)})");
                }
                dto.pose = r.Object("pose", PlanarPoseDto.Read);
                dto.width_m = r.Double("width_m");
                dto.depth_m = r.Double("depth_m");
                if (dto.kind == Ramp)
                {
                    dto.slope_deg = r.Double("slope_deg");
                }
                else
                {
                    dto.height_m = r.Double("height_m");
                }
                r.Finish();
                return dto;
            };
        }

        public JsonValue ToJson()
        {
            var json = JsonValue.NewObject()
                .Set("kind", kind).Set("pose", pose.ToJson()).Set("width_m", width_m).Set("depth_m", depth_m);
            return kind == Ramp ? json.Set("slope_deg", slope_deg) : json.Set("height_m", height_m);
        }
    }

    public sealed class RoomShellDto : ShellDto
    {
        public SortedDictionary<string, RoomDto> rooms = new SortedDictionary<string, RoomDto>(CodePointComparer.Instance);
        public SortedDictionary<string, OpeningDto> openings = new SortedDictionary<string, OpeningDto>(CodePointComparer.Instance);
        public SortedDictionary<string, FeatureDto> features = new SortedDictionary<string, FeatureDto>(CodePointComparer.Instance);

        public override string Kind => RoomKind;

        internal static RoomShellDto ReadBody(JsonObjectReader r)
        {
            return new RoomShellDto
            {
                rooms = r.Map("rooms", RoomDto.Read),
                openings = r.Map("openings", OpeningDto.Read),
                features = r.Map("features", FeatureDto.ReaderFor(FeatureDto.Threshold, FeatureDto.Ramp)),
            };
        }

        public override JsonValue ToJson() => JsonValue.NewObject()
            .Set("kind", Kind)
            .Set("rooms", JsonWrite.Map(rooms, v => v.ToJson()))
            .Set("openings", JsonWrite.Map(openings, v => v.ToJson()))
            .Set("features", JsonWrite.Map(features, v => v.ToJson()));
    }

    /// <summary>The yard spans x in [0, x_m] and z in [0, z_m].</summary>
    public sealed class YardExtentDto
    {
        public double x_m;
        public double z_m;

        public static YardExtentDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new YardExtentDto { x_m = r.Double("x_m"), z_m = r.Double("z_m") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("x_m", x_m).Set("z_m", z_m);
    }

    public sealed class TileCellDto
    {
        public string tile_id;
        public long rot_deg;

        public static TileCellDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new TileCellDto { tile_id = r.String("tile_id"), rot_deg = r.Integer("rot_deg") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("tile_id", tile_id).Set("rot_deg", rot_deg);
    }

    /// <summary>Cell c&lt;i&gt;_&lt;j&gt; covers [i t, (i+1) t] x [j t, (j+1) t] for the catalogue's tile_size_m t.</summary>
    public sealed class YardShellDto : ShellDto
    {
        public YardExtentDto extent_m;
        public SortedDictionary<string, TileCellDto> tile_grid = new SortedDictionary<string, TileCellDto>(CodePointComparer.Instance);
        public SortedDictionary<string, FeatureDto> features = new SortedDictionary<string, FeatureDto>(CodePointComparer.Instance);

        public override string Kind => YardKind;

        internal static YardShellDto ReadBody(JsonObjectReader r)
        {
            return new YardShellDto
            {
                extent_m = r.Object("extent_m", YardExtentDto.Read),
                tile_grid = r.Map("tile_grid", TileCellDto.Read),
                features = r.Map("features", FeatureDto.ReaderFor(FeatureDto.Curb, FeatureDto.Ramp)),
            };
        }

        public override JsonValue ToJson() => JsonValue.NewObject()
            .Set("kind", Kind)
            .Set("extent_m", extent_m.ToJson())
            .Set("tile_grid", JsonWrite.Map(tile_grid, v => v.ToJson()))
            .Set("features", JsonWrite.Map(features, v => v.ToJson()));
    }

    // ---- zones and objects --------------------------------------------------------------------

    public sealed class ZoneDto
    {
        public AabbXzDto aabb_xz;
        public string owner_role;

        public static ZoneDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new ZoneDto { aabb_xz = r.Object("aabb_xz", AabbXzDto.Read), owner_role = r.String("owner_role") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("aabb_xz", aabb_xz.ToJson()).Set("owner_role", owner_role);
    }

    public sealed class ObjectTransformDto
    {
        public Vec3Dto position;
        public double yaw_deg;
        public double uniform_scale;

        public static ObjectTransformDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new ObjectTransformDto
            {
                position = r.Object("position", Vec3Dto.Read),
                yaw_deg = r.Double("yaw_deg"),
                uniform_scale = r.Double("uniform_scale"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("position", position.ToJson()).Set("yaw_deg", yaw_deg).Set("uniform_scale", uniform_scale);
    }

    /// <summary>The floor (ref_id a room id, or null in a yard), another object (instance) or a wall (the room).</summary>
    public sealed class SupportDto
    {
        public const string Floor = "floor";
        public const string Instance = "instance";
        public const string Wall = "wall";

        public string kind;
        public string ref_id;

        public static SupportDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new SupportDto { kind = r.String("kind"), ref_id = r.StringOrNull("ref_id") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("kind", kind).Set("ref_id", ref_id);
    }

    public sealed class PhysicsDto
    {
        public const string Static = "static";
        public const string KinematicMover = "kinematic_mover";
        public const string DynamicProp = "dynamic_prop";

        public string role;
        public double mass_kg;
        public string material;

        public static PhysicsDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new PhysicsDto { role = r.String("role"), mass_kg = r.Double("mass_kg"), material = r.String("material") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("role", role).Set("mass_kg", mass_kg).Set("material", material);
    }

    public sealed class RenderDto
    {
        public string cast_shadows;
        public bool receive_shadows;
        public string material_variant;

        public static RenderDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new RenderDto
            {
                cast_shadows = r.String("cast_shadows"),
                receive_shadows = r.Bool("receive_shadows"),
                material_variant = r.String("material_variant"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("cast_shadows", cast_shadows).Set("receive_shadows", receive_shadows).Set("material_variant", material_variant);
    }

    public sealed class NavDto
    {
        public const string ObstacleStatic = "obstacle_static";
        public const string ObstacleCarving = "obstacle_carving";
        public const string Ignored = "ignored";

        public string role;

        public static NavDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new NavDto { role = r.String("role") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("role", role);
    }

    /// <summary>scripted_path: world position and yaw at t_s. hinge: the leaf's yaw about the hinge axis (position null).</summary>
    public sealed class KeyframeDto
    {
        public double t_s;
        public Vec3Dto position;
        public double yaw_deg;

        public static KeyframeDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new KeyframeDto { t_s = r.Double("t_s"), position = r.ObjectOrNull("position", Vec3Dto.Read), yaw_deg = r.Double("yaw_deg") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("t_s", t_s).Set("position", JsonWrite.OrNull(position, p => p.ToJson())).Set("yaw_deg", yaw_deg);
    }

    public sealed class MotionDto
    {
        public const string None = "none";
        public const string ScriptedPath = "scripted_path";
        public const string Hinge = "hinge";

        public string kind;
        public List<KeyframeDto> keyframes = new List<KeyframeDto>();

        public static MotionDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new MotionDto { kind = r.String("kind"), keyframes = r.List("keyframes", KeyframeDto.Read) };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("kind", kind).Set("keyframes", JsonWrite.List(keyframes, k => k.ToJson()));
    }

    public sealed class ObjectSpecDto
    {
        public string asset_id;
        public string zone_id;
        public ObjectTransformDto transform;
        public SupportDto support;
        public PhysicsDto physics;
        public RenderDto render;
        public NavDto nav;
        public MotionDto motion;

        public static ObjectSpecDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new ObjectSpecDto
            {
                asset_id = r.String("asset_id"),
                zone_id = r.String("zone_id"),
                transform = r.Object("transform", ObjectTransformDto.Read),
                support = r.Object("support", SupportDto.Read),
                physics = r.Object("physics", PhysicsDto.Read),
                render = r.Object("render", RenderDto.Read),
                nav = r.Object("nav", NavDto.Read),
                motion = r.Object("motion", MotionDto.Read),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("asset_id", asset_id)
            .Set("zone_id", zone_id)
            .Set("transform", transform.ToJson())
            .Set("support", support.ToJson())
            .Set("physics", physics.ToJson())
            .Set("render", render.ToJson())
            .Set("nav", nav.ToJson())
            .Set("motion", motion.ToJson());
    }

    // ---- robots -------------------------------------------------------------------------------

    public sealed class PayloadDto
    {
        public double mass_kg;
        public double com_height_m;

        public static PayloadDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new PayloadDto { mass_kg = r.Double("mass_kg"), com_height_m = r.Double("com_height_m") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("mass_kg", mass_kg).Set("com_height_m", com_height_m);
    }

    /// <summary>The humanoid's base_offset_m and the Jackal's wheel_friction; the other one is null.</summary>
    public sealed class RobotParamsDto
    {
        public double? base_offset_m;
        public double? wheel_friction;

        public static RobotParamsDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new RobotParamsDto { base_offset_m = r.DoubleOrNull("base_offset_m"), wheel_friction = r.DoubleOrNull("wheel_friction") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("base_offset_m", JsonWrite.Nullable(base_offset_m)).Set("wheel_friction", JsonWrite.Nullable(wheel_friction));
    }

    public sealed class RobotRenderDto
    {
        public string cast_shadows;

        public static RobotRenderDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new RobotRenderDto { cast_shadows = r.String("cast_shadows") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("cast_shadows", cast_shadows);
    }

    public sealed class RobotSpecDto
    {
        public const string Jackal = "jackal_ab_v1";
        public const string Humanoid = "humanoid_kin_v1";

        public string prefab_id;
        public string driver;
        public PlanarPoseDto spawn;
        public Vec3Dto goal;
        public List<Vec3Dto> waypoints = new List<Vec3Dto>();
        public double max_speed_m_s;
        public PayloadDto payload;
        public RobotParamsDto @params;
        public RobotRenderDto render;

        public static RobotSpecDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new RobotSpecDto
            {
                prefab_id = r.String("prefab_id"),
                driver = r.String("driver"),
                spawn = r.Object("spawn", PlanarPoseDto.Read),
                goal = r.Object("goal", Vec3Dto.Read),
                waypoints = r.List("waypoints", Vec3Dto.Read),
                max_speed_m_s = r.Double("max_speed_m_s"),
                payload = r.Object("payload", PayloadDto.Read),
                @params = r.Object("params", RobotParamsDto.Read),
                render = r.Object("render", RobotRenderDto.Read),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("prefab_id", prefab_id)
            .Set("driver", driver)
            .Set("spawn", spawn.ToJson())
            .Set("goal", goal.ToJson())
            .Set("waypoints", JsonWrite.List(waypoints, v => v.ToJson()))
            .Set("max_speed_m_s", max_speed_m_s)
            .Set("payload", payload.ToJson())
            .Set("params", @params.ToJson())
            .Set("render", render.ToJson());
    }

    // ---- lighting -----------------------------------------------------------------------------

    public static class ShadowModes
    {
        public const string None = "none";
        public const string Hard = "hard";
        public const string Soft = "soft";
    }

    /// <summary>The sun: azimuth is a bearing clockwise from +z (+x = 90), elevation above the horizon.</summary>
    public sealed class SunDto
    {
        public const string World = "world";

        public double azimuth_deg;
        public double elevation_deg;
        public double intensity;
        public string shadows;
        public string attach_to;

        public static SunDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new SunDto
            {
                azimuth_deg = r.Double("azimuth_deg"),
                elevation_deg = r.Double("elevation_deg"),
                intensity = r.Double("intensity"),
                shadows = r.String("shadows"),
                attach_to = r.String("attach_to"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("azimuth_deg", azimuth_deg).Set("elevation_deg", elevation_deg).Set("intensity", intensity)
            .Set("shadows", shadows).Set("attach_to", attach_to);
    }

    public sealed class LightSpecDto
    {
        public const string Point = "point";
        public const string Spot = "spot";

        public string type;
        public PoseDto pose;
        public string attach_to;
        public double range_m;
        public double intensity;
        public double? spot_angle_deg;
        public string shadows;

        public static LightSpecDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new LightSpecDto
            {
                type = r.String("type"),
                pose = r.Object("pose", PoseDto.Read),
                attach_to = r.String("attach_to"),
                range_m = r.Double("range_m"),
                intensity = r.Double("intensity"),
                spot_angle_deg = r.DoubleOrNull("spot_angle_deg"),
                shadows = r.String("shadows"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("type", type).Set("pose", pose.ToJson()).Set("attach_to", attach_to).Set("range_m", range_m)
            .Set("intensity", intensity).Set("spot_angle_deg", JsonWrite.Nullable(spot_angle_deg)).Set("shadows", shadows);
    }

    public sealed class UrpDto
    {
        public double shadow_distance_m;
        public long cascade_count;

        public static UrpDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new UrpDto { shadow_distance_m = r.Double("shadow_distance_m"), cascade_count = r.Integer("cascade_count") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("shadow_distance_m", shadow_distance_m).Set("cascade_count", cascade_count);
    }

    public sealed class ExposureDto
    {
        public double fixed_ev;

        public static ExposureDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new ExposureDto { fixed_ev = r.Double("fixed_ev") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("fixed_ev", fixed_ev);
    }

    public sealed class LightingDto
    {
        public string mode;
        public SunDto sun;
        public SortedDictionary<string, LightSpecDto> lights = new SortedDictionary<string, LightSpecDto>(CodePointComparer.Instance);
        public UrpDto urp;
        public ExposureDto exposure;

        public static LightingDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new LightingDto
            {
                mode = r.String("mode"),
                sun = r.Object("sun", SunDto.Read),
                lights = r.Map("lights", LightSpecDto.Read),
                urp = r.Object("urp", UrpDto.Read),
                exposure = r.Object("exposure", ExposureDto.Read),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("mode", mode)
            .Set("sun", sun.ToJson())
            .Set("lights", JsonWrite.Map(lights, v => v.ToJson()))
            .Set("urp", urp.ToJson())
            .Set("exposure", exposure.ToJson());
    }

    // ---- navigation, motifs, camera, provenance -------------------------------------------------

    /// <summary>include_layers names spec layers (shell, floor, furniture); the builder maps them to template layers.</summary>
    public sealed class NavigationDto
    {
        public const string ShellLayer = "shell";
        public const string FloorLayer = "floor";
        public const string FurnitureLayer = "furniture";

        public List<string> include_layers = new List<string>();

        public static NavigationDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new NavigationDto { include_layers = r.StringList("include_layers") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("include_layers", JsonWrite.Strings(include_layers));
    }

    /// <summary>count copies of one asset in a line: member k at start + k spacing_m along direction_yaw_deg.</summary>
    public sealed class RowParamsDto
    {
        public string asset_id;
        public long count;
        public Vec3Dto start;
        public double direction_yaw_deg;
        public double spacing_m;
        public double member_yaw_deg;

        public static RowParamsDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new RowParamsDto
            {
                asset_id = r.String("asset_id"),
                count = r.Integer("count"),
                start = r.Object("start", Vec3Dto.Read),
                direction_yaw_deg = r.Double("direction_yaw_deg"),
                spacing_m = r.Double("spacing_m"),
                member_yaw_deg = r.Double("member_yaw_deg"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("asset_id", asset_id).Set("count", count).Set("start", start.ToJson())
            .Set("direction_yaw_deg", direction_yaw_deg).Set("spacing_m", spacing_m).Set("member_yaw_deg", member_yaw_deg);
    }

    /// <summary>Assets side by side along edge `edge` of the anchor room, backs to the wall.</summary>
    public sealed class AgainstWallParamsDto
    {
        public List<string> asset_ids = new List<string>();
        public long edge;
        public double start_offset_m;
        public double gap_m;
        public double wall_clearance_m;

        public static AgainstWallParamsDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new AgainstWallParamsDto
            {
                asset_ids = r.StringList("asset_ids"),
                edge = r.Integer("edge"),
                start_offset_m = r.Double("start_offset_m"),
                gap_m = r.Double("gap_m"),
                wall_clearance_m = r.Double("wall_clearance_m"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("asset_ids", JsonWrite.Strings(asset_ids)).Set("edge", edge).Set("start_offset_m", start_offset_m)
            .Set("gap_m", gap_m).Set("wall_clearance_m", wall_clearance_m);
    }

    /// <summary>rows x cols copies of one asset on a grid turned by yaw_deg; member k = r cols + c.</summary>
    public sealed class TileGridParamsDto
    {
        public string asset_id;
        public Vec3Dto origin;
        public long rows;
        public long cols;
        public double spacing_x_m;
        public double spacing_z_m;
        public double yaw_deg;

        public static TileGridParamsDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new TileGridParamsDto
            {
                asset_id = r.String("asset_id"),
                origin = r.Object("origin", Vec3Dto.Read),
                rows = r.Integer("rows"),
                cols = r.Integer("cols"),
                spacing_x_m = r.Double("spacing_x_m"),
                spacing_z_m = r.Double("spacing_z_m"),
                yaw_deg = r.Double("yaw_deg"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("asset_id", asset_id).Set("origin", origin.ToJson()).Set("rows", rows).Set("cols", cols)
            .Set("spacing_x_m", spacing_x_m).Set("spacing_z_m", spacing_z_m).Set("yaw_deg", yaw_deg);
    }

    /// <summary>A motif call; exactly one of the params fields is set, chosen by `motif`.</summary>
    public sealed class MotifCallDto
    {
        public const string Row = "Row";
        public const string AgainstWall = "AgainstWall";
        public const string TileGrid = "TileGrid";

        public string motif;
        public string anchor_ref;
        public RowParamsDto row;
        public AgainstWallParamsDto against_wall;
        public TileGridParamsDto tile_grid;

        public static MotifCallDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new MotifCallDto { motif = r.String("motif"), anchor_ref = r.String("anchor_ref") };
            switch (dto.motif)
            {
                case Row:
                    dto.row = r.Object("params", RowParamsDto.Read);
                    break;
                case AgainstWall:
                    dto.against_wall = r.Object("params", AgainstWallParamsDto.Read);
                    break;
                case TileGrid:
                    dto.tile_grid = r.Object("params", TileGridParamsDto.Read);
                    break;
                default:
                    throw new SpecFormatException(r.Child("motif"), $"unknown motif {JsonValue.Quote(dto.motif)}");
            }
            r.Finish();
            return dto;
        }

        public JsonValue ToJson()
        {
            JsonValue parameters = motif == Row ? row.ToJson() : motif == AgainstWall ? against_wall.ToJson() : tile_grid.ToJson();
            return JsonValue.NewObject().Set("motif", motif).Set("anchor_ref", anchor_ref).Set("params", parameters);
        }
    }

    /// <summary>Writable framing for human viewing; never read by any gate.</summary>
    public sealed class PresentationCameraDto
    {
        public PoseDto pose;
        public double fov_deg;

        public static PresentationCameraDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new PresentationCameraDto { pose = r.Object("pose", PoseDto.Read), fov_deg = r.Double("fov_deg") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("pose", pose.ToJson()).Set("fov_deg", fov_deg);
    }

    public sealed class ProvenanceDto
    {
        public List<string> exemplar_ids = new List<string>();
        public List<string> asset_ids = new List<string>();

        public static ProvenanceDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new ProvenanceDto { exemplar_ids = r.StringList("exemplar_ids"), asset_ids = r.StringList("asset_ids") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("exemplar_ids", JsonWrite.Strings(exemplar_ids)).Set("asset_ids", JsonWrite.Strings(asset_ids));
    }

    // ---- the spec -----------------------------------------------------------------------------

    public sealed class SceneSpecV2Dto
    {
        public const string SchemaVersion = "2.0";
        public const string PipeFamily = "pipe_v1";
        public const string ApartmentFamily = "apartment_v1";
        public const string StreetYardFamily = "street_yard_v1";

        public string schema_version;
        public string scene_id;
        public string family;
        public string units;
        public string render_pipeline;
        public long seed;
        public TemplateRefDto template_ref;
        public ShellDto shell;
        public SortedDictionary<string, ZoneDto> zones = new SortedDictionary<string, ZoneDto>(CodePointComparer.Instance);
        public SortedDictionary<string, ObjectSpecDto> objects = new SortedDictionary<string, ObjectSpecDto>(CodePointComparer.Instance);
        public SortedDictionary<string, RobotSpecDto> robots = new SortedDictionary<string, RobotSpecDto>(CodePointComparer.Instance);
        public LightingDto lighting;
        public NavigationDto navigation;
        public SortedDictionary<string, MotifCallDto> motifs = new SortedDictionary<string, MotifCallDto>(CodePointComparer.Instance);
        public PresentationCameraDto presentation_camera;
        public ProvenanceDto provenance;

        public static SceneSpecV2Dto Read(JsonValue value, string pointer = "")
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new SceneSpecV2Dto
            {
                schema_version = r.String("schema_version"),
                scene_id = r.String("scene_id"),
                family = r.String("family"),
                units = r.String("units"),
                render_pipeline = r.String("render_pipeline"),
                seed = r.Integer("seed"),
                template_ref = r.Object("template_ref", TemplateRefDto.Read),
                shell = r.Object("shell", ShellDto.Read),
                zones = r.Map("zones", ZoneDto.Read),
                objects = r.Map("objects", ObjectSpecDto.Read),
                robots = r.Map("robots", RobotSpecDto.Read),
                lighting = r.Object("lighting", LightingDto.Read),
                navigation = r.Object("navigation", NavigationDto.Read),
                motifs = r.Map("motifs", MotifCallDto.Read),
                presentation_camera = r.Object("presentation_camera", PresentationCameraDto.Read),
                provenance = r.Object("provenance", ProvenanceDto.Read),
            };
            r.Finish();
            if (dto.schema_version != SchemaVersion)
            {
                throw new SpecFormatException("/schema_version", $"expected {JsonValue.Quote(SchemaVersion)}, found {JsonValue.Quote(dto.schema_version)}");
            }
            return dto;
        }

        public static SceneSpecV2Dto Parse(string text) => Read(JsonValue.Parse(text));

        public static SceneSpecV2Dto ParseUtf8(byte[] bytes) => Read(JsonValue.ParseUtf8(bytes));

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("schema_version", schema_version)
            .Set("scene_id", scene_id)
            .Set("family", family)
            .Set("units", units)
            .Set("render_pipeline", render_pipeline)
            .Set("seed", seed)
            .Set("template_ref", template_ref.ToJson())
            .Set("shell", shell.ToJson())
            .Set("zones", JsonWrite.Map(zones, v => v.ToJson()))
            .Set("objects", JsonWrite.Map(objects, v => v.ToJson()))
            .Set("robots", JsonWrite.Map(robots, v => v.ToJson()))
            .Set("lighting", lighting.ToJson())
            .Set("navigation", navigation.ToJson())
            .Set("motifs", JsonWrite.Map(motifs, v => v.ToJson()))
            .Set("presentation_camera", presentation_camera.ToJson())
            .Set("provenance", provenance.ToJson());
    }

    /// <summary>The round-trip check shared by the EditMode test and tools/SceneSpecV2Check.</summary>
    public static class SceneSpecV2RoundTrip
    {
        public sealed class Result
        {
            public JsonValue Written;
            /// <summary>Null when the DTO reproduces the input structurally (floats compared bit for bit).</summary>
            public string StructuralDifference;
            /// <summary>True when the DTO's canonical bytes equal the input bytes.</summary>
            public bool BytesIdentical;
        }

        public static Result Run(byte[] specBytes, out SceneSpecV2Dto dto)
        {
            var input = JsonValue.ParseUtf8(specBytes);
            dto = SceneSpecV2Dto.Read(input);
            return Compare(input, dto.ToJson(), specBytes);
        }

        public static Result Compare(JsonValue input, JsonValue written, byte[] inputBytes)
        {
            var result = new Result { Written = written };
            result.StructuralDifference = JsonValue.FirstDifference(input, written);
            byte[] canonical = written.ToCanonicalBytes();
            result.BytesIdentical = canonical.Length == inputBytes.Length;
            for (int i = 0; result.BytesIdentical && i < canonical.Length; i++)
            {
                result.BytesIdentical = canonical[i] == inputBytes[i];
            }
            return result;
        }
    }
}
