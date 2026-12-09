// Strict envelope for a SceneSpec v3 document.
//
// The Python V3 contract owns the complete field set and validation. This DTO owns the immutable
// envelope Unity must check before touching any scene state: schema 3.0, scene identity, task
// identity and capability. It retains the parsed JSON and round-trips canonical bytes so a C#
// re-encoding cannot silently change the declared scene.

using System;
using SceneLab.V2.Json;

namespace SceneLab.V3.Spec
{
    public sealed class SceneSpecV3Dto
    {
        public const string SchemaVersion = "3.0";

        public string schema_version;
        public string scene_id;
        public string task_id;
        public long capability;
        public JsonValue root;

        public static SceneSpecV3Dto ParseUtf8(byte[] bytes)
        {
            JsonValue value;
            try
            {
                value = JsonValue.ParseUtf8(bytes);
            }
            catch (JsonFormatException exception)
            {
                throw new SpecFormatException("", "invalid JSON: " + exception.Message);
            }
            if (value.Kind != JsonKind.Object)
            {
                throw new SpecFormatException("", "SceneSpecV3 must be an object");
            }
            string version = RequiredString(value, "schema_version", "");
            if (version != SchemaVersion)
            {
                throw new SpecFormatException("/schema_version", "expected \"3.0\", found " + JsonValue.Quote(version));
            }
            string sceneId = RequiredString(value, "scene_id", "");
            string taskId = RequiredString(value, "task_id", "");
            long capability = RequiredInteger(value, "capability", "");
            if (capability < 1 || capability > 9)
            {
                throw new SpecFormatException("/capability", "must be between 1 and 9");
            }
            return new SceneSpecV3Dto
            {
                schema_version = version,
                scene_id = sceneId,
                task_id = taskId,
                capability = capability,
                root = value,
            };
        }

        public byte[] ToCanonicalBytes() => root.ToCanonicalBytes();

        private static JsonValue Required(JsonValue value, string key, string pointer)
        {
            if (!value.TryGet(key, out JsonValue child))
            {
                throw new SpecFormatException(pointer, "missing required key " + JsonValue.Quote(key));
            }
            return child;
        }

        private static string RequiredString(JsonValue value, string key, string pointer)
        {
            JsonValue child = Required(value, key, pointer);
            if (child.Kind != JsonKind.String)
            {
                throw new SpecFormatException(pointer + "/" + key, "expected a string");
            }
            return child.AsString;
        }

        private static long RequiredInteger(JsonValue value, string key, string pointer)
        {
            JsonValue child = Required(value, key, pointer);
            if (child.Kind != JsonKind.Integer)
            {
                throw new SpecFormatException(pointer + "/" + key, "expected an integer");
            }
            return child.AsInteger;
        }
    }
}
