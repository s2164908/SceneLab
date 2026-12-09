// EditMode tests of the catalogue bake (S3-B28): the baked models come in at metres with the pivot the catalogue's boxes assume,
// and the builder gives each its look without touching the collision box.
//
// The first two tests read the committed sidecar (Assets/SceneLabV2/Catalogue/apartment_v1.models.json), so they check the bake
// and not a fixture; the build test runs on whatever spec and catalogue the job supplies and passes when none of its assets is baked.

using System.Collections.Generic;
using System.IO;
using NUnit.Framework;
using SceneLab.V2.Editor;
using SceneLab.V2.Editor.Build;
using SceneLab.V2.Editor.Catalogue;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using UnityEditor;
using UnityEngine;

namespace SceneLab.V2.EditModeTests
{
    public sealed class CatalogueBakeTests
    {
        private const string Family = "apartment_v1";
        private const float Tolerance = 0.001f;

        private static CatalogueModels LoadSidecar()
        {
            string path = Path.Combine(CommandLine.ProjectRoot(), CatalogueModels.SidecarPath(Family));
            Assert.IsTrue(File.Exists(path), $"the bake's sidecar {path} is not committed");
            string catalogueId = null;
            var root = JsonValue.Parse(File.ReadAllText(path));
            if (root.TryGet("catalogue_id", out var id))
            {
                catalogueId = id.AsString;
            }
            var models = CatalogueModels.Load(CommandLine.ProjectRoot(), Family, catalogueId);
            Assert.Greater(models.Count, 0, "the sidecar has no entries");
            return models;
        }

        [Test]
        public void BakedModels_MeasureAsTheSidecarSays_WithABottomCentrePivot()
        {
            var models = LoadSidecar();
            int checkedModels = 0;
            foreach (var pair in models.Entries)
            {
                var entry = pair.Value;
                if (entry.Model == null)
                {
                    continue;
                }
                var importer = AssetImporter.GetAtPath(entry.Model) as ModelImporter;
                Assert.IsNotNull(importer, $"{pair.Key}: {entry.Model} is not an imported model");
                Assert.IsFalse(importer.useFileScale, $"{pair.Key}: the importer still applies the file's unit scale");
                Assert.IsFalse(importer.importCameras || importer.importLights, $"{pair.Key}: the model imports cameras or lights");
                Vector3 size = CatalogueBake.Measure(entry.Model, out Vector3 offset, out int triangles);
                AssertNear(entry.Size, size, $"{pair.Key}: size_m");
                AssertNear(entry.Offset, offset, $"{pair.Key}: offset_m");
                Assert.Greater(triangles, 0, pair.Key);
                if (entry.Texture != null)
                {
                    Assert.IsNotNull(AssetDatabase.LoadAssetAtPath<Texture2D>(entry.Texture), $"{pair.Key}: {entry.Texture} is not a texture");
                }
                checkedModels++;
            }
            Assert.Greater(checkedModels, 0, "the sidecar has no baked model");
        }

        [Test]
        public void VariantColours_AreDistinct_AndLeaveTheDefaultToTheModel()
        {
            Assert.IsFalse(CatalogueModels.VariantColours.ContainsKey(CatalogueModels.DefaultVariant));
            var seen = new HashSet<Color>();
            foreach (var pair in CatalogueModels.VariantColours)
            {
                Assert.IsTrue(seen.Add(pair.Value), $"{pair.Key} repeats another variant's colour");
            }
        }

        [Test]
        public void ABuiltBakedObject_IsALookOverTheCataloguesBox()
        {
            var spec = TestSpec.Load();
            var options = TestSpec.Options();
            options.ProjectRoot = CommandLine.ProjectRoot();
            var models = options.Catalogue == null ? null : CatalogueModels.Load(options.ProjectRoot, spec.family, options.Catalogue.catalogue_id);
            var build = SceneBuilderV2.Construct(spec, options);
            var assetIds = AssetsByPointer(spec);
            try
            {
                int baked = 0;
                foreach (var entry in build.Entities)
                {
                    var go = entry.Value;
                    var scene = go.GetComponent<SceneEntity>();
                    Assert.IsNotNull(scene, entry.Key);
                    if (models == null || !assetIds.TryGetValue(entry.Key, out string assetId) || !models.TryGet(assetId, out var model))
                    {
                        continue;
                    }
                    Assert.IsFalse(scene.placeholder, $"{entry.Key}: a catalogue asset with a baked look is still marked a placeholder");
                    var visual = go.transform.Find("visual") ?? FindDeep(go.transform, "visual");
                    Assert.IsNotNull(visual, $"{entry.Key}: no visual");
                    var box = FindDeep(go.transform, "collider");
                    Assert.IsNotNull(box, $"{entry.Key}: no collision box");
                    Assert.IsNotNull(box.GetComponent<BoxCollider>(), entry.Key);
                    Assert.IsNull(box.GetComponent<MeshRenderer>(), $"{entry.Key}: the collision box is drawn");
                    Assert.AreEqual(0, visual.GetComponentsInChildren<Collider>().Length, $"{entry.Key}: the visual has colliders");
                    Assert.Greater(visual.GetComponentsInChildren<Renderer>().Length, 0, entry.Key);
                    if (model.Model != null)
                    {
                        // The model's bounds sit in the collision box: the catalogue's size was measured from the same model.
                        var bounds = RendererBounds(visual);
                        var colliderBounds = box.GetComponent<BoxCollider>().bounds;
                        Assert.Less(Vector3.Distance(bounds.center, colliderBounds.center), 0.01f * Mathf.Max(1f, go.transform.lossyScale.x),
                            $"{entry.Key}: the model is off its box");
                    }
                    baked++;
                }
                if (baked == 0)
                {
                    Assert.Pass("none of the spec's assets has a baked model");
                }
            }
            finally
            {
                if (build.Root != null)
                {
                    Object.DestroyImmediate(build.Root);
                }
            }
        }

        private static Dictionary<string, string> AssetsByPointer(SceneLab.V2.Spec.SceneSpecV2Dto spec)
        {
            var map = new Dictionary<string, string>();
            foreach (var pair in spec.objects)
            {
                map["/objects/" + JsonValue.EscapePointer(pair.Key)] = pair.Value.asset_id;
            }
            return map;
        }

        private static Transform FindDeep(Transform root, string name)
        {
            foreach (var t in root.GetComponentsInChildren<Transform>(true))
            {
                if (t.name == name)
                {
                    return t;
                }
            }
            return null;
        }

        private static Bounds RendererBounds(Transform root)
        {
            bool first = true;
            var bounds = new Bounds();
            foreach (var renderer in root.GetComponentsInChildren<Renderer>())
            {
                if (first)
                {
                    bounds = renderer.bounds;
                    first = false;
                }
                else
                {
                    bounds.Encapsulate(renderer.bounds);
                }
            }
            return bounds;
        }

        private static void AssertNear(Vector3 expected, Vector3 actual, string what)
        {
            Assert.AreEqual(expected.x, actual.x, Tolerance, what + " x");
            Assert.AreEqual(expected.y, actual.y, Tolerance, what + " y");
            Assert.AreEqual(expected.z, actual.z, Tolerance, what + " z");
        }
    }
}
