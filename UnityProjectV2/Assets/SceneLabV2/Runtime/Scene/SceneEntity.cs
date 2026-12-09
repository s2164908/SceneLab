// Marks a GameObject the v2 builder made from a spec entry (S3-B23).
//
// Every spec entity's GameObject carries one, so telemetry, probes and hierarchy.json can map a
// GameObject back to the spec by its JSON pointer instead of parsing names.

using UnityEngine;

namespace SceneLab.V2.Scene
{
    [DisallowMultipleComponent]
    public sealed class SceneEntity : MonoBehaviour
    {
        /// <summary>The spec collection: objects, robots, lights, shell, cameras.</summary>
        public string collection;

        /// <summary>The id inside its collection (for the sun: "sun").</summary>
        public string entityId;

        /// <summary>RFC 6901 pointer of the entry in the spec, e.g. /objects/chair_1.</summary>
        public string pointer;

        /// <summary>A short role: static, kinematic_mover, dynamic_prop, robot, light, room, feature, ...</summary>
        public string role;

        /// <summary>True when the builder used a placeholder (the catalogue asset or prefab is not baked yet).</summary>
        public bool placeholder;
    }
}
