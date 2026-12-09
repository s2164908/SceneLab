// Catalogue v2 DTO (S3-B23): the admitted catalogue a spec is built against.
//
// Follows src/scenelab/contracts/v2/catalogue.py. The builder reads the asset boxes (pivot at the
// bottom centre), hinge offsets and the yard tile size from it; the Build launch receives it as
// -sceneLabCatalogue. Same strict read and full write-back as SceneSpecV2Dto.

using System.Collections.Generic;
using SceneLab.V2.Json;

namespace SceneLab.V2.Spec
{
    public sealed class AssetBoxDto
    {
        public double x;
        public double y;
        public double z;

        public static AssetBoxDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new AssetBoxDto { x = r.Double("x"), y = r.Double("y"), z = r.Double("z") };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject().Set("x", x).Set("y", y).Set("z", z);
    }

    public sealed class CatalogueAssetDto
    {
        public AssetBoxDto size_m;
        public List<string> material_variants = new List<string>();
        public PhysicsDto default_physics;
        public RenderDto default_render;
        public NavDto default_nav;
        public string licence_tier;
        public double? hinge_offset_x_m;

        public static CatalogueAssetDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new CatalogueAssetDto
            {
                size_m = r.Object("size_m", AssetBoxDto.Read),
                material_variants = r.StringList("material_variants"),
                default_physics = r.Object("default_physics", PhysicsDto.Read),
                default_render = r.Object("default_render", RenderDto.Read),
                default_nav = r.Object("default_nav", NavDto.Read),
                licence_tier = r.String("licence_tier"),
                hinge_offset_x_m = r.DoubleOrNull("hinge_offset_x_m"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("size_m", size_m.ToJson())
            .Set("material_variants", JsonWrite.Strings(material_variants))
            .Set("default_physics", default_physics.ToJson())
            .Set("default_render", default_render.ToJson())
            .Set("default_nav", default_nav.ToJson())
            .Set("licence_tier", licence_tier)
            .Set("hinge_offset_x_m", JsonWrite.Nullable(hinge_offset_x_m));
    }

    public sealed class PhysicsMaterialInfoDto
    {
        public double dynamic_friction;
        public double static_friction;
        public double bounciness;

        public static PhysicsMaterialInfoDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new PhysicsMaterialInfoDto
            {
                dynamic_friction = r.Double("dynamic_friction"),
                static_friction = r.Double("static_friction"),
                bounciness = r.Double("bounciness"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("dynamic_friction", dynamic_friction).Set("static_friction", static_friction).Set("bounciness", bounciness);
    }

    public sealed class RobotPrefabInfoDto
    {
        public double half_width_m;
        public double length_m;
        public double height_m;
        public List<string> drivers = new List<string>();

        public static RobotPrefabInfoDto Read(JsonValue value, string pointer)
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new RobotPrefabInfoDto
            {
                half_width_m = r.Double("half_width_m"),
                length_m = r.Double("length_m"),
                height_m = r.Double("height_m"),
                drivers = r.StringList("drivers"),
            };
            r.Finish();
            return dto;
        }

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("half_width_m", half_width_m).Set("length_m", length_m).Set("height_m", height_m)
            .Set("drivers", JsonWrite.Strings(drivers));
    }

    public sealed class CatalogueV2Dto
    {
        public string schema_version;
        public string catalogue_id;
        public string family;
        public bool placeholder;
        public SortedDictionary<string, CatalogueAssetDto> assets = new SortedDictionary<string, CatalogueAssetDto>(CodePointComparer.Instance);
        public SortedDictionary<string, PhysicsMaterialInfoDto> physics_materials = new SortedDictionary<string, PhysicsMaterialInfoDto>(CodePointComparer.Instance);
        public List<string> tiles = new List<string>();
        public double? tile_size_m;
        public List<string> pipe_materials = new List<string>();
        public SortedDictionary<string, RobotPrefabInfoDto> robot_prefabs = new SortedDictionary<string, RobotPrefabInfoDto>(CodePointComparer.Instance);
        public List<string> layers = new List<string>();

        public static CatalogueV2Dto Read(JsonValue value, string pointer = "")
        {
            var r = new JsonObjectReader(value, pointer);
            var dto = new CatalogueV2Dto
            {
                schema_version = r.String("schema_version"),
                catalogue_id = r.String("catalogue_id"),
                family = r.String("family"),
                placeholder = r.Bool("placeholder"),
                assets = r.Map("assets", CatalogueAssetDto.Read),
                physics_materials = r.Map("physics_materials", PhysicsMaterialInfoDto.Read),
                tiles = r.StringList("tiles"),
                tile_size_m = r.DoubleOrNull("tile_size_m"),
                pipe_materials = r.StringList("pipe_materials"),
                robot_prefabs = r.Map("robot_prefabs", RobotPrefabInfoDto.Read),
                layers = r.StringList("layers"),
            };
            r.Finish();
            if (dto.schema_version != SceneSpecV2Dto.SchemaVersion)
            {
                throw new SpecFormatException("/schema_version", $"expected {JsonValue.Quote(SceneSpecV2Dto.SchemaVersion)}");
            }
            return dto;
        }

        public static CatalogueV2Dto ParseUtf8(byte[] bytes) => Read(JsonValue.ParseUtf8(bytes));

        public JsonValue ToJson() => JsonValue.NewObject()
            .Set("schema_version", schema_version)
            .Set("catalogue_id", catalogue_id)
            .Set("family", family)
            .Set("placeholder", placeholder)
            .Set("assets", JsonWrite.Map(assets, v => v.ToJson()))
            .Set("physics_materials", JsonWrite.Map(physics_materials, v => v.ToJson()))
            .Set("tiles", JsonWrite.Strings(tiles))
            .Set("tile_size_m", JsonWrite.Nullable(tile_size_m))
            .Set("pipe_materials", JsonWrite.Strings(pipe_materials))
            .Set("robot_prefabs", JsonWrite.Map(robot_prefabs, v => v.ToJson()))
            .Set("layers", JsonWrite.Strings(layers));
    }
}
