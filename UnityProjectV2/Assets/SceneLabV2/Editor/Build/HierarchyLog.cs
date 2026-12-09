// hierarchy.json v2: every GameObject under SceneLabRoot, plus one record per spec entity (S3-B23).
//
// Node paths join names with "/", escaping "~" and "/" inside a name as in RFC 6901, so a motif
// member id such as row1/0 stays unambiguous. Nodes are listed in hierarchy order (the builder's
// deterministic creation order); numbers are rounded to 1e-6 so float noise cannot change the bytes.

using System;
using System.Collections.Generic;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using UnityEngine;

namespace SceneLab.V2.Editor.Build
{
    public static class HierarchyLog
    {
        public const string SchemaVersion = "2.0";

        public static JsonValue Inspect(SceneBuildResult build, string sceneId, string family, string specSha256)
        {
            var nodes = JsonValue.NewArray();
            int missing = 0;
            var cameras = new List<string>();
            Walk(build.Root.transform, string.Empty, nodes, ref missing, cameras);
            cameras.Sort(CodePointComparer.Instance);

            var entities = JsonValue.NewArray();
            var counts = new SortedDictionary<string, long>(CodePointComparer.Instance);
            foreach (var entry in build.Entities)
            {
                var go = entry.Value;
                var entity = go.GetComponent<SceneEntity>();
                counts.TryGetValue(entity.collection, out long count);
                counts[entity.collection] = count + 1;
                entities.Add(JsonValue.NewObject()
                    .Set("pointer", entity.pointer)
                    .Set("collection", entity.collection)
                    .Set("id", entity.entityId)
                    .Set("name", go.name)
                    .Set("role", entity.role)
                    .Set("placeholder", entity.placeholder)
                    .Set("layer", LayerMask.LayerToName(go.layer))
                    .Set("position", Vector(go.transform.position))
                    .Set("euler_deg", Vector(go.transform.eulerAngles))
                    .Set("lossy_scale", Vector(go.transform.lossyScale))
                    .Set("render_bounds", RenderBounds(go))
                    .Set("collider_bounds", ColliderBounds(go))
                    .Set("nav", Nav(go)));
            }
            var countJson = JsonValue.NewObject();
            foreach (var entry in counts)
            {
                countJson.Set(entry.Key, entry.Value);
            }
            return JsonValue.NewObject()
                .Set("schema_version", SchemaVersion)
                .Set("builder_version", SceneBuilderV2.BuilderVersion)
                .Set("scene_id", sceneId)
                .Set("family", family)
                .Set("spec_sha256", specSha256)
                .Set("unity_version", Application.unityVersion)
                .Set("fixed_timestep_s", Round(Time.fixedDeltaTime))
                .Set("root", SceneNames.Root)
                .Set("entities", entities)
                .Set("entity_counts", countJson)
                .Set("nodes", nodes)
                .Set("node_count", (long)nodes.Count)
                .Set("missing_script_count", (long)missing)
                .Set("camera_ids", JsonWrite.Strings(cameras));
        }

        private static void Walk(Transform transform, string parentPath, JsonValue nodes, ref int missing, List<string> cameras)
        {
            string path = parentPath.Length == 0 ? Escape(transform.name) : parentPath + "/" + Escape(transform.name);
            var components = new List<string>();
            int nodeMissing = 0;
            foreach (var component in transform.GetComponents<Component>())
            {
                if (component == null)
                {
                    nodeMissing++;
                    components.Add("(missing script)");
                    continue;
                }
                components.Add(component.GetType().Name);
                if (component is Camera)
                {
                    cameras.Add(transform.name);
                }
            }
            missing += nodeMissing;
            nodes.Add(JsonValue.NewObject()
                .Set("path", path)
                .Set("name", transform.name)
                .Set("layer", LayerMask.LayerToName(transform.gameObject.layer))
                .Set("tag", transform.tag)
                .Set("active", transform.gameObject.activeSelf)
                .Set("components", JsonWrite.Strings(components))
                .Set("local_position", Vector(transform.localPosition))
                .Set("local_euler_deg", Vector(transform.localEulerAngles))
                .Set("local_scale", Vector(transform.localScale))
                .Set("missing_script_count", (long)nodeMissing));
            for (int i = 0; i < transform.childCount; i++)
            {
                Walk(transform.GetChild(i), path, nodes, ref missing, cameras);
            }
        }

        public static string Escape(string name)
        {
            return JsonValue.EscapePointer(name);
        }

        private static JsonValue RenderBounds(GameObject go)
        {
            var renderers = go.GetComponentsInChildren<Renderer>();
            if (renderers.Length == 0)
            {
                return JsonValue.Null;
            }
            var bounds = renderers[0].bounds;
            for (int i = 1; i < renderers.Length; i++)
            {
                bounds.Encapsulate(renderers[i].bounds);
            }
            return BoundsJson(bounds);
        }

        private static JsonValue ColliderBounds(GameObject go)
        {
            var colliders = go.GetComponentsInChildren<Collider>();
            if (colliders.Length == 0)
            {
                return JsonValue.Null;
            }
            var bounds = colliders[0].bounds;
            for (int i = 1; i < colliders.Length; i++)
            {
                bounds.Encapsulate(colliders[i].bounds);
            }
            return BoundsJson(bounds);
        }

        private static JsonValue Nav(GameObject go)
        {
            var obstacle = go.GetComponent<UnityEngine.AI.NavMeshObstacle>();
            var modifier = go.GetComponent<Unity.AI.Navigation.NavMeshModifier>();
            return JsonValue.NewObject()
                .Set("obstacle", obstacle == null ? "none" : obstacle.carving ? "carving" : "not_carving")
                .Set("not_walkable_modifier", modifier != null && modifier.overrideArea && modifier.area == 1);
        }

        private static JsonValue BoundsJson(Bounds bounds)
        {
            return JsonValue.NewObject().Set("center", Vector(bounds.center)).Set("size", Vector(bounds.size));
        }

        private static JsonValue Vector(Vector3 v)
        {
            return JsonValue.NewObject().Set("x", Round(v.x)).Set("y", Round(v.y)).Set("z", Round(v.z));
        }

        public static double Round(float value)
        {
            double rounded = Math.Round((double)value, 6);
            return rounded == 0.0 ? 0.0 : rounded;
        }
    }
}
