// GameObject names and template-owned layers of the v2 builder (S3-B23).
//
// Spec objects are named obj:<id> (03 §7); the other collections get their own prefix, so an id
// may repeat across collections without two GameObjects sharing a name. The layers are the
// template's (ProjectSettings/TagManager.asset); the builder derives every layer from nav.role and
// the entity kind, because SceneSpec v2 has no layer field (03 §8.1).

using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;

namespace SceneLab.V2.Scene
{
    public static class SceneNames
    {
        public const string Root = "SceneLabRoot";
        public const string ShellGroup = "Shell";
        public const string ObjectsGroup = "Objects";
        public const string RobotsGroup = "Robots";
        public const string LightingGroup = "Lighting";
        public const string CamerasGroup = "Cameras";
        public const string NavigationGroup = "Navigation";

        public static string Object(string id) => "obj:" + id;

        public static string Robot(string id) => "robot:" + id;

        public static string Light(string id) => "light:" + id;

        public const string Sun = "light:sun";

        public static string Room(string id) => "shell:room:" + id;

        public static string Opening(string id) => "shell:opening:" + id;

        public static string Feature(string id) => "shell:feature:" + id;

        public static string Tile(string cell) => "shell:tile:" + cell;

        public const string YardGround = "shell:ground";

        public static string Camera(string id) => "cam:" + id;
    }

    public static class NavBake
    {
        /// <summary>
        /// Voxel size of every NavMesh bake (template-owned; design judgment). The doorway rule
        /// max(1.0, 2 r + 0.10) leaves a corridor 0.10 m wide once the agent radius is eroded, and Unity's
        /// default voxel (a third of the radius, about 0.15 m) is coarser than that. The doorway sweep of
        /// S3-B26 (artifacts/humanoid-doorway-sweep-r1) kept a 0.05 m corridor open from a 0.025 m voxel
        /// downwards and a 0.10 m one up to 0.05 m, so 0.025 m leaves the rule's corridor three to four voxels wide.
        /// </summary>
        public const float VoxelSizeM = 0.025f;

        /// <summary>
        /// The id of the agent type named <paramref name="name"/> in ProjectSettings/NavMeshAreas.asset.
        /// Bake settings come from that registry: NavMesh.CreateSettings() returns a copy of the defaults
        /// (radius 0.5 m, height 2 m), and changing the copy changes nothing a NavMeshSurface bakes with,
        /// which is how the first humanoid doorway runs baked a 0.5 m agent for a 0.45 m body.
        /// </summary>
        public static int AgentTypeId(string name)
        {
            for (int i = 0; i < NavMesh.GetSettingsCount(); i++)
            {
                int id = NavMesh.GetSettingsByIndex(i).agentTypeID;
                if (NavMesh.GetSettingsNameFromID(id) == name)
                {
                    return id;
                }
            }
            throw new System.InvalidOperationException($"ProjectSettings/NavMeshAreas.asset has no agent type {name}");
        }
    }

    public static class SceneLayers
    {
        /// <summary>Floors, yard ground, ramps, thresholds and curbs: walkable receivers (probe support mask, DM5 grounding).</summary>
        public const string Support = "Support";

        /// <summary>Room walls: baked as unwalkable.</summary>
        public const string Shell = "Shell";

        /// <summary>Static objects with nav.role obstacle_static: baked as unwalkable.</summary>
        public const string Furniture = "Furniture";

        /// <summary>Static objects with nav.role obstacle_carving: outside the bake, carved by a NavMeshObstacle.</summary>
        public const string NavCarving = "NavCarving";

        /// <summary>Static objects with nav.role ignored: outside the bake, no obstacle.</summary>
        public const string NavIgnored = "NavIgnored";

        /// <summary>Kinematic movers and dynamic props (placed at P5, never baked).</summary>
        public const string Mover = "Mover";

        public const string Robot = "Robot";

        /// <summary>Humanoid limb and hand capsules (S3-B26), ignored by the CharacterController.</summary>
        public const string Limb = "Limb";

        /// <summary>The only layers /navigation/include_layers may name (03 §8.1).</summary>
        public static readonly string[] Bakeable = { Support, Shell, Furniture };

        public static readonly string[] All = { Support, Shell, Furniture, NavCarving, NavIgnored, Mover, Robot, Limb };

        public static int Index(string name)
        {
            int layer = LayerMask.NameToLayer(name);
            if (layer < 0)
            {
                throw new KeyNotFoundException($"the template has no layer {name} (ProjectSettings/TagManager.asset)");
            }
            return layer;
        }
    }
}
