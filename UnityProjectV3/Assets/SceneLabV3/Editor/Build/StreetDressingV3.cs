// Visual-only fidelity for the street shell (plan section 2): a two-lane road with sidewalks, lane
// markings and A06 street props, and the A09 sedan mesh over the car's verified body. Nothing here
// has a collider or a body: the colliders, mass and WheelColliders stay exactly as verified, and a
// VisualOnlyV3 marker on every dressing root lets the build and its tests prove it.

using System.Collections.Generic;
using SceneLab.V3.Hazards;
using UnityEditor;
using UnityEngine;

namespace SceneLab.V3.Editor.Build
{
    public static class StreetDressingV3
    {
        public const string CatalogueRoot = "Assets/SceneLabV2/Catalogue/";
        public const string CarModel = "A09/sedan.fbx";
        public const float LaneWidthM = 3.6f;
        public const float RoadMinX = -1.8f;
        public const float RoadMaxX = 5.4f;
        public const string DressingName = "StreetDressing";

        // The car's verified collider footprint (CarControllerV3.Build): the mesh is fitted to it.
        private const float CarWidthM = 1.8f;
        private const float CarLengthM = 4.2f;

        private static readonly (string model, float x, float zOffset)[] Props =
        {
            ("A06/light-curved.fbx", -5.2f, 0f),
            ("A06/light-curved.fbx", 6.0f, 15f),
            ("A06/road-sign-warning.fbx", -5.0f, 5f),
            ("A06/road-sign-stop.fbx", 6.0f, 45f),
            ("A06/traffic-light.fbx", -5.0f, 30f),
            ("A06/construction-cone.fbx", 5.8f, 25f),
            ("A06/construction-barrier.fbx", 5.8f, 28f),
        };

        public const float RoadStartZ = -5f;
        public const float RoadLengthM = 60f;
        public const float SidewalkWidthM = 4f;

        // The 60 m road along +z, lanes at x -1.8..1.8 (the car's lane) and 1.8..5.4, a sidewalk
        // on each side. Returns the number of dressing objects added.
        public static int Apply(Transform parent)
        {
            var group = new GameObject(DressingName);
            group.transform.SetParent(parent, false);
            group.AddComponent<VisualOnlyV3>().source = "owned road + A06 props";
            Material asphalt = Owned("street-asphalt", new Color(0.16f, 0.16f, 0.17f));
            Material paint = Owned("street-paint", new Color(0.9f, 0.9f, 0.85f));
            Material walk = Owned("street-sidewalk", new Color(0.62f, 0.62f, 0.6f));
            float zMin = RoadStartZ;
            float zMax = RoadStartZ + RoadLengthM;
            float zMid = (zMin + zMax) * 0.5f;
            int count = 0;
            Quad(group.transform, "road", asphalt,
                new Vector3((RoadMinX + RoadMaxX) * 0.5f, 0.005f, zMid),
                new Vector2(RoadMaxX - RoadMinX, RoadLengthM));
            Quad(group.transform, "sidewalk-left", walk,
                new Vector3(RoadMinX - SidewalkWidthM * 0.5f, 0.003f, zMid),
                new Vector2(SidewalkWidthM, RoadLengthM));
            Quad(group.transform, "sidewalk-right", walk,
                new Vector3(RoadMaxX + SidewalkWidthM * 0.5f, 0.003f, zMid),
                new Vector2(SidewalkWidthM, RoadLengthM));
            count += 3;
            float centreLine = RoadMinX + LaneWidthM;
            for (float z = zMin + 1f; z < zMax - 2f; z += 4f)
            {
                Quad(group.transform, "marking", paint, new Vector3(centreLine, 0.008f, z + 1f),
                    new Vector2(0.12f, 2f));
                count++;
            }
            Quad(group.transform, "edge-left", paint, new Vector3(RoadMinX + 0.15f, 0.008f, zMid),
                new Vector2(0.1f, RoadLengthM));
            Quad(group.transform, "edge-right", paint, new Vector3(RoadMaxX - 0.15f, 0.008f, zMid),
                new Vector2(0.1f, RoadLengthM));
            count += 2;
            Texture2D colormap = AssetDatabase.LoadAssetAtPath<Texture2D>(
                CatalogueRoot + "A06/textures/colormap.png");
            Material props = Owned("a06-colormap", Color.white, colormap);
            foreach ((string model, float x, float zOffset) in Props)
            {
                GameObject asset = AssetDatabase.LoadAssetAtPath<GameObject>(CatalogueRoot + model);
                if (asset == null)
                {
                    continue;
                }
                GameObject prop = Object.Instantiate(asset, group.transform);
                prop.name = "prop:" + System.IO.Path.GetFileNameWithoutExtension(model);
                prop.transform.localPosition = new Vector3(x, 0f, zMin + 2f + zOffset);
                prop.transform.localRotation = Quaternion.Euler(0f, x < 0f ? 90f : -90f, 0f);
                Dress(prop, props);
                count++;
            }
            return count;
        }

        // Replaces the car's cube visual with the A09 mesh fitted to the verified footprint.
        // The result is true when the mesh was found.
        public static bool ApplyCarVisual(GameObject car, string model = CarModel)
        {
            GameObject asset = AssetDatabase.LoadAssetAtPath<GameObject>(CatalogueRoot + model);
            if (asset == null)
            {
                return false;
            }
            Transform cube = car.transform.Find("chassis-visual");
            if (cube != null)
            {
                Object.DestroyImmediate(cube.gameObject);
            }
            GameObject mesh = Object.Instantiate(asset, car.transform);
            mesh.name = "chassis-visual";
            mesh.transform.localPosition = Vector3.zero;
            mesh.transform.localRotation = Quaternion.identity;
            mesh.transform.localScale = Vector3.one;
            Texture2D colormap = AssetDatabase.LoadAssetAtPath<Texture2D>(
                CatalogueRoot + "A09/textures/colormap.png");
            Dress(mesh, Owned("a09-colormap", Color.white, colormap));
            Physics.SyncTransforms();
            Bounds bounds = LocalBounds(car.transform, mesh);
            float scaleX = CarWidthM / Mathf.Max(bounds.size.x, 1e-3f);
            float scaleZ = CarLengthM / Mathf.Max(bounds.size.z, 1e-3f);
            // Height follows the width, so the body keeps its proportions; only the length is
            // stretched to the verified 4.2 m footprint.
            float scaleY = scaleX;
            mesh.transform.localScale = new Vector3(scaleX, scaleY, scaleZ);
            Physics.SyncTransforms();
            bounds = LocalBounds(car.transform, mesh);
            mesh.transform.localPosition = new Vector3(
                -bounds.center.x,
                -bounds.min.y,
                -bounds.center.z);
            return true;
        }

        private static Bounds LocalBounds(Transform space, GameObject target)
        {
            bool first = true;
            var bounds = new Bounds();
            foreach (Renderer renderer in target.GetComponentsInChildren<Renderer>(true))
            {
                Bounds world = renderer.bounds;
                for (int corner = 0; corner < 8; corner++)
                {
                    Vector3 point = space.InverseTransformPoint(new Vector3(
                        (corner & 1) == 0 ? world.min.x : world.max.x,
                        (corner & 2) == 0 ? world.min.y : world.max.y,
                        (corner & 4) == 0 ? world.min.z : world.max.z));
                    if (first)
                    {
                        bounds = new Bounds(point, Vector3.zero);
                        first = false;
                    }
                    else
                    {
                        bounds.Encapsulate(point);
                    }
                }
            }
            return bounds;
        }

        private static void Dress(GameObject root, Material material)
        {
            foreach (Collider collider in root.GetComponentsInChildren<Collider>(true))
            {
                Object.DestroyImmediate(collider);
            }
            foreach (Rigidbody body in root.GetComponentsInChildren<Rigidbody>(true))
            {
                Object.DestroyImmediate(body);
            }
            foreach (Renderer renderer in root.GetComponentsInChildren<Renderer>(true))
            {
                renderer.sharedMaterial = material;
            }
            root.AddComponent<VisualOnlyV3>().source = root.name;
        }

        private static void Quad(
            Transform parent, string name, Material material, Vector3 position, Vector2 size)
        {
            GameObject quad = GameObject.CreatePrimitive(PrimitiveType.Cube);
            quad.name = name;
            quad.transform.SetParent(parent, false);
            quad.transform.localPosition = position;
            quad.transform.localScale = new Vector3(size.x, 0.004f, size.y);
            Object.DestroyImmediate(quad.GetComponent<Collider>());
            quad.GetComponent<Renderer>().sharedMaterial = material;
            quad.AddComponent<VisualOnlyV3>().source = name;
        }

        private static readonly Dictionary<string, Material> Materials =
            new Dictionary<string, Material>();

        private static Material Owned(string id, Color colour, Texture2D texture = null)
        {
            if (Materials.TryGetValue(id, out Material cached) && cached != null)
            {
                return cached;
            }
            Shader shader = Shader.Find("Universal Render Pipeline/Lit");
            var material = new Material(shader != null ? shader : Shader.Find("Standard"))
            {
                name = id,
            };
            material.SetColor("_BaseColor", colour);
            material.color = colour;
            if (texture != null)
            {
                material.SetTexture("_BaseMap", texture);
                material.mainTexture = texture;
            }
            Materials[id] = material;
            return material;
        }
    }
}
