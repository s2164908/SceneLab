// Attaches a demo-only declared operation (job.operation) to the built scene root.

using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using UnityEngine;

namespace SceneLab.V3.Editor.Build
{
    public static class DemoOperationBuilderV3
    {
        public static void Attach(GameObject root, JsonValue job)
        {
            if (!job.TryGet("operation", out JsonValue operation) ||
                operation == null ||
                operation.Kind != JsonKind.Object)
            {
                return;
            }
            var component = root.AddComponent<DemoOperationV3>();
            component.kind = Text(operation, "kind");
            component.targetId = Text(operation, "target_actor_id");
            if (string.IsNullOrEmpty(component.targetId))
            {
                component.targetId = Text(operation, "body_id");
            }
            component.impulseNs = Number(operation, "impulse_ns", 0f);
            component.speedMps = Number(operation, "speed_m_s", 0f);
            component.atSeconds = Number(operation, "at_s", component.kind == "launch" ? 0.1f : 1f);
            if (operation.TryGet("direction", out JsonValue direction) &&
                direction.Kind == JsonKind.Array &&
                direction.Items.Count == 3)
            {
                component.direction = new Vector3(
                    (float)direction.Items[0].AsDouble,
                    (float)direction.Items[1].AsDouble,
                    (float)direction.Items[2].AsDouble);
            }
        }

        private static string Text(JsonValue value, string key)
        {
            return value.TryGet(key, out JsonValue child) && child.Kind == JsonKind.String
                ? child.AsString
                : "";
        }

        private static float Number(JsonValue value, string key, float fallback)
        {
            return value.TryGet(key, out JsonValue child) &&
                   (child.Kind == JsonKind.Float || child.Kind == JsonKind.Integer)
                ? (float)child.AsDouble
                : fallback;
        }
    }
}
