// The catalogue bake, editor half (S3-B28): import scale and measured bounds of the admitted furniture models.
//
// The Python half (scripts/stage3_catalogue_bake.py) copies each admitted model into Assets/SceneLabV2/Catalogue/<A05|A10..A13>/.
// ConfigureFromCommandLine sets every model's importer so that the model comes in at metres (file units ignored, one uniform import
// scale per model, the one that brings its height to the target's: the defs' native size times the fixed 2.0 of the stylised Kenney kit,
// or the published height of a Poly Haven model) and lets Unity write the .meta, which is committed and never written by hand.
// ProbeFromCommandLine, in a fresh editor that reads those .meta, measures every model's bounds at its final scale (keeping the
// rotation the importer leaves on a model's root) and writes probe.json: the size of the collision box the catalogue promises (the
// model's bounds), the offset that puts the bounds' bottom centre at the object's pivot, the triangle count.
//   Unity -batchmode -quit -projectPath WORKSPACE -executeMethod SceneLab.V2.Editor.Catalogue.CatalogueBake.ConfigureFromCommandLine -sceneLabDefs DEFS -sceneLabOut OUT
//   Unity -batchmode -quit -projectPath WORKSPACE -executeMethod SceneLab.V2.Editor.Catalogue.CatalogueBake.ProbeFromCommandLine -sceneLabDefs DEFS -sceneLabOut OUT

using System;
using System.Collections.Generic;
using System.IO;
using SceneLab.V2.Json;
using UnityEditor;
using UnityEngine;
using Object = UnityEngine.Object;

namespace SceneLab.V2.Editor.Catalogue
{
    public static class CatalogueBake
    {
        public const string Root = "Assets/SceneLabV2/Catalogue";

        public sealed class ModelDef
        {
            public string Id;
            public string Source;
            public string ModelFile;
            public double? FixedScale;
            public Vector3? NativeSize;
            public Vector3? TargetSize;

            public string Path => $"{Root}/{Source}/{ModelFile}";
        }

        public static void ConfigureFromCommandLine()
        {
            Exit(() => Configure(LoadDefs(CommandLine.Value("-sceneLabDefs"))));
        }

        public static void ProbeFromCommandLine()
        {
            Exit(() =>
            {
                string outDir = CommandLine.Value("-sceneLabOut");
                Directory.CreateDirectory(outDir);
                BuildEntryV2.Write(outDir, "probe.json", Probe(LoadDefs(CommandLine.Value("-sceneLabDefs"))));
            });
        }

        private static void Exit(Action body)
        {
            try
            {
                body();
                EditorApplication.Exit(0);
            }
            catch (Exception exception)
            {
                Debug.LogException(exception);
                EditorApplication.Exit(1);
            }
        }

        public static List<ModelDef> LoadDefs(string path)
        {
            var defs = JsonValue.Parse(File.ReadAllText(path));
            defs.TryGet("assets", out var assets);
            var list = new List<ModelDef>();
            foreach (var entry in assets.Members)
            {
                var asset = entry.Value;
                var def = new ModelDef { Id = entry.Key, Source = String(asset, "source"), ModelFile = System.IO.Path.GetFileName(String(asset, "model")) };
                asset.TryGet("scale", out var scale);
                def.FixedScale = scale != null && scale.Kind != JsonKind.Null ? scale.AsDouble : (double?)null;
                if (asset.TryGet("native_size_xyz", out var native))
                {
                    def.NativeSize = Triple(native);
                }
                if (asset.TryGet("size_m_api_xyz", out var api))
                {
                    def.TargetSize = Triple(api);
                }
                if (def.FixedScale.HasValue && def.NativeSize.HasValue)
                {
                    def.TargetSize = def.NativeSize.Value * (float)def.FixedScale.Value;
                }
                if (!def.TargetSize.HasValue)
                {
                    throw new InvalidOperationException($"{def.Id}: neither a native size with a scale nor an API size");
                }
                list.Add(def);
            }
            list.Sort((a, b) => string.CompareOrdinal(a.Id, b.Id));
            return list;
        }

        private static string String(JsonValue value, string key)
        {
            value.TryGet(key, out var found);
            return found.AsString;
        }

        private static Vector3 Triple(JsonValue array)
        {
            var items = array.Items;
            return new Vector3((float)items[0].AsDouble, (float)items[1].AsDouble, (float)items[2].AsDouble);
        }

        public static void Configure(List<ModelDef> defs)
        {
            foreach (var def in defs)
            {
                var importer = AssetImporter.GetAtPath(def.Path) as ModelImporter;
                if (importer == null)
                {
                    throw new InvalidOperationException($"{def.Path} is not an imported model (is it copied into the template?)");
                }
                importer.importCameras = false;
                importer.importLights = false;
                importer.importBlendShapes = false;
                importer.importAnimation = false;
                importer.animationType = ModelImporterAnimationType.None;
                importer.useFileScale = false;
                importer.globalScale = 1f;
                importer.SaveAndReimport();
                // The raw size is in the file's own units (the Kenney kit's are ten times its metres, which is why its native size and a
                // fixed scale of 2.0 are given in metres), so the scale is always the one that brings the model's height to the target's.
                Vector3 raw = Measure(def.Path, out _, out _);
                float scale = def.TargetSize.Value.y / raw.y;
                importer.globalScale = scale;
                importer.SaveAndReimport();
                Debug.Log($"[CatalogueBake] {def.Id}: raw {raw.x:0.0000} x {raw.y:0.0000} x {raw.z:0.0000}, import scale {scale:0.00000}");
            }
        }

        public static JsonValue Probe(List<ModelDef> defs)
        {
            var assets = JsonValue.NewObject();
            foreach (var def in defs)
            {
                var importer = AssetImporter.GetAtPath(def.Path) as ModelImporter;
                if (importer == null)
                {
                    throw new InvalidOperationException($"{def.Path} is not an imported model");
                }
                Vector3 size = Measure(def.Path, out Vector3 offset, out int triangles);
                assets.Set(def.Id, JsonValue.NewObject()
                    .Set("import_scale", Math.Round(importer.globalScale, 6))
                    .Set("use_file_scale", importer.useFileScale)
                    .Set("size_m", Vec(size, 4))
                    .Set("offset_m", Vec(offset, 5))
                    .Set("triangles", (long)triangles));
            }
            return JsonValue.NewObject()
                .Set("schema_version", "1.0")
                .Set("item", "S3-B28 catalogue bake probe")
                .Set("unity_version", Application.unityVersion)
                .Set("assets", assets);
        }

        private static JsonValue Vec(Vector3 v, int digits)
        {
            return JsonValue.NewObject()
                .Set("x", Math.Round(v.x, digits))
                .Set("y", Math.Round(v.y, digits))
                .Set("z", Math.Round(v.z, digits));
        }

        /// <summary>
        /// The bounds of the imported model's meshes in its own frame: the size, the offset that moves the bounds' bottom centre
        /// to the origin, and the triangle count.
        /// </summary>
        public static Vector3 Measure(string path, out Vector3 offset, out int triangles)
        {
            var asset = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if (asset == null)
            {
                throw new InvalidOperationException($"{path} did not import as a model");
            }
            var instance = (GameObject)PrefabUtility.InstantiatePrefab(asset);
            try
            {
                // The importer may leave a rotation on the model's root (a Blender export is Z up: -90 degrees about x) and the meshes' own
                // axes are not the model's: keep the prefab's rotation and scale, move it to the origin only.
                instance.transform.position = Vector3.zero;
                bool first = true;
                var min = Vector3.zero;
                var max = Vector3.zero;
                triangles = 0;
                foreach (var filter in instance.GetComponentsInChildren<MeshFilter>())
                {
                    var mesh = filter.sharedMesh;
                    if (mesh == null)
                    {
                        continue;
                    }
                    for (int sub = 0; sub < mesh.subMeshCount; sub++)
                    {
                        if (mesh.GetTopology(sub) == MeshTopology.Triangles)
                        {
                            triangles += (int)(mesh.GetIndexCount(sub) / 3);
                        }
                    }
                    var matrix = filter.transform.localToWorldMatrix;
                    var b = mesh.bounds;
                    for (int i = 0; i < 8; i++)
                    {
                        var corner = b.center + Vector3.Scale(b.extents, new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1));
                        var world = matrix.MultiplyPoint3x4(corner);
                        if (first)
                        {
                            min = max = world;
                            first = false;
                        }
                        else
                        {
                            min = Vector3.Min(min, world);
                            max = Vector3.Max(max, world);
                        }
                    }
                }
                if (first)
                {
                    throw new InvalidOperationException($"{path} has no meshes");
                }
                var centre = 0.5f * (min + max);
                offset = new Vector3(-centre.x, -min.y, -centre.z);
                return max - min;
            }
            finally
            {
                Object.DestroyImmediate(instance);
            }
        }
    }
}
