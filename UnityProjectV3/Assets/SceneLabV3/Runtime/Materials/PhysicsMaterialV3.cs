// Stage 3.1 physics materials are declared per part and built at runtime. The declarative values
// are retained next to the Unity PhysicsMaterial so the build manifest can report what was built.

using System;
using System.Collections.Generic;
using SceneLab.V2.Json;
using UnityEngine;

namespace SceneLab.V3.Materials
{
    [Serializable]
    public sealed class PhysicsMaterialSpecV3
    {
        public string material_id;
        public float dynamic_friction;
        public float static_friction;
        public float bounciness;
        public string friction_combine;
        public string bounce_combine;

        public static PhysicsMaterialSpecV3 Parse(string id, JsonValue value)
        {
            if (value == null || value.Kind != JsonKind.Object)
            {
                throw new InvalidOperationException("physics material " + id + " must be an object");
            }
            var spec = new PhysicsMaterialSpecV3
            {
                material_id = String(value, "material_id", id),
                dynamic_friction = Float(value, "dynamic_friction", 0f),
                static_friction = Float(value, "static_friction", 0f),
                bounciness = Float(value, "bounciness", 0f),
                friction_combine = String(value, "friction_combine", "average"),
                bounce_combine = String(value, "bounce_combine", "average"),
            };
            if (spec.material_id != id)
            {
                throw new InvalidOperationException(
                    "physics material table key " + id + " differs from " + spec.material_id);
            }
            if (spec.dynamic_friction < 0f || spec.dynamic_friction > 2f ||
                spec.static_friction < spec.dynamic_friction || spec.static_friction > 2f ||
                spec.bounciness < 0f || spec.bounciness > 1f)
            {
                throw new InvalidOperationException("physics material " + id + " is out of range");
            }
            spec.friction_combine = CanonicalCombine(spec.friction_combine, id);
            spec.bounce_combine = CanonicalCombine(spec.bounce_combine, id);
            return spec;
        }

        public PhysicsMaterial Build()
        {
            return new PhysicsMaterial("V3 " + material_id)
            {
                dynamicFriction = dynamic_friction,
                staticFriction = static_friction,
                bounciness = bounciness,
                frictionCombine = Combine(friction_combine),
                bounceCombine = Combine(bounce_combine),
            };
        }

        public JsonValue ToManifest()
        {
            return JsonValue.NewObject()
                .Set("material_id", material_id)
                .Set("dynamic_friction", (double)dynamic_friction)
                .Set("static_friction", (double)static_friction)
                .Set("bounciness", (double)bounciness)
                .Set("friction_combine", friction_combine)
                .Set("bounce_combine", bounce_combine);
        }

        public static PhysicsMaterialCombine Combine(string mode)
        {
            switch (CanonicalCombine(mode, "?"))
            {
                case "minimum": return PhysicsMaterialCombine.Minimum;
                case "maximum": return PhysicsMaterialCombine.Maximum;
                case "multiply": return PhysicsMaterialCombine.Multiply;
                default: return PhysicsMaterialCombine.Average;
            }
        }

        private static string CanonicalCombine(string mode, string material)
        {
            switch ((mode ?? "average").ToLowerInvariant())
            {
                case "average":
                case "minimum":
                case "maximum":
                case "multiply":
                    return mode.ToLowerInvariant();
                default:
                    throw new InvalidOperationException(
                        "physics material " + material + " has unknown combine mode " + mode);
            }
        }

        internal static string String(JsonValue value, string key, string fallback)
        {
            return value != null && value.TryGet(key, out JsonValue child) &&
                   child.Kind == JsonKind.String
                ? child.AsString
                : fallback;
        }

        internal static float Float(JsonValue value, string key, float fallback)
        {
            if (value == null || !value.TryGet(key, out JsonValue child))
            {
                return fallback;
            }
            return child.Kind == JsonKind.Float || child.Kind == JsonKind.Integer
                ? (float)child.AsDouble
                : fallback;
        }
    }

    [Serializable]
    public sealed class MaterialPairV3
    {
        public string material_a;
        public string material_b;
        public float restitution;
        public float friction;

        public bool Matches(string left, string right)
        {
            return (left == material_a && right == material_b) ||
                   (left == material_b && right == material_a);
        }

        public JsonValue ToManifest()
        {
            return JsonValue.NewObject()
                .Set("material_a", material_a)
                .Set("material_b", material_b)
                .Set("restitution", (double)restitution)
                .Set("friction", (double)friction);
        }

        public static MaterialPairV3 NormativePvcConcrete()
        {
            return new MaterialPairV3
            {
                material_a = "pvc",
                material_b = "concrete",
                restitution = 0.55f,
                friction = 0.6f,
            };
        }

        public static MaterialPairV3 Parse(JsonValue value)
        {
            if (value == null || value.Kind != JsonKind.Object)
            {
                throw new InvalidOperationException("material pair must be an object");
            }
            var pair = new MaterialPairV3
            {
                material_a = PhysicsMaterialSpecV3.String(value, "material_a", ""),
                material_b = PhysicsMaterialSpecV3.String(value, "material_b", ""),
                restitution = PhysicsMaterialSpecV3.Float(value, "restitution", -1f),
                friction = PhysicsMaterialSpecV3.Float(value, "friction", -1f),
            };
            if (pair.material_a.Length == 0 || pair.material_b.Length == 0 ||
                pair.restitution < 0f || pair.restitution > 1f ||
                pair.friction < 0f || pair.friction > 2f)
            {
                throw new InvalidOperationException("material pair is invalid");
            }
            return pair;
        }
    }

    public sealed class PhysicsMaterialLibraryV3
    {
        private readonly Dictionary<string, PhysicsMaterialSpecV3> _specs =
            new Dictionary<string, PhysicsMaterialSpecV3>(StringComparer.Ordinal);
        private readonly Dictionary<string, PhysicsMaterial> _materials =
            new Dictionary<string, PhysicsMaterial>(StringComparer.Ordinal);
        private readonly List<MaterialPairV3> _pairs = new List<MaterialPairV3>();

        public IReadOnlyList<MaterialPairV3> Pairs => _pairs;

        public PhysicsMaterialSpecV3[] SpecsSnapshot()
        {
            var snapshot = new PhysicsMaterialSpecV3[_specs.Count];
            _specs.Values.CopyTo(snapshot, 0);
            return snapshot;
        }

        public MaterialPairV3[] PairsSnapshot()
        {
            return _pairs.ToArray();
        }

        public static PhysicsMaterialLibraryV3 FromScene(JsonValue scene)
        {
            var library = new PhysicsMaterialLibraryV3();
            if (scene != null && scene.TryGet("materials", out JsonValue materials) &&
                materials.Kind == JsonKind.Object)
            {
                foreach (KeyValuePair<string, JsonValue> row in materials.Members)
                {
                    library.Add(PhysicsMaterialSpecV3.Parse(row.Key, row.Value));
                }
            }
            if (scene != null && scene.TryGet("material_pairs", out JsonValue pairs) &&
                pairs.Kind == JsonKind.Array)
            {
                foreach (JsonValue row in pairs.Items)
                {
                    library.AddPair(MaterialPairV3.Parse(row));
                }
            }
            if (library._specs.ContainsKey("pvc") && library._specs.ContainsKey("concrete") &&
                !library.HasPair("pvc", "concrete"))
            {
                library.AddPair(MaterialPairV3.NormativePvcConcrete());
            }
            return library;
        }

        public void Add(PhysicsMaterialSpecV3 spec)
        {
            if (_specs.ContainsKey(spec.material_id))
            {
                throw new InvalidOperationException(
                    "physics material " + spec.material_id + " is declared twice");
            }
            _specs.Add(spec.material_id, spec);
            _materials.Add(spec.material_id, spec.Build());
        }

        public void AddPair(MaterialPairV3 pair)
        {
            if (HasPair(pair.material_a, pair.material_b))
            {
                throw new InvalidOperationException(
                    "material pair " + pair.material_a + "/" + pair.material_b + " is declared twice");
            }
            _pairs.Add(pair);
        }

        public bool HasPair(string left, string right)
        {
            foreach (MaterialPairV3 pair in _pairs)
            {
                if (pair.Matches(left, right))
                {
                    return true;
                }
            }
            return false;
        }

        public PhysicsMaterial Material(string materialId)
        {
            if (!_materials.TryGetValue(materialId, out PhysicsMaterial material))
            {
                throw new KeyNotFoundException("undeclared physics material " + materialId);
            }
            return material;
        }

        public bool TryMaterial(string materialId, out PhysicsMaterial material)
        {
            return _materials.TryGetValue(materialId ?? string.Empty, out material);
        }

        public bool HasMaterial(string materialId)
        {
            return _specs.ContainsKey(materialId ?? string.Empty);
        }

        public MaterialPairV3 Pair(string left, string right)
        {
            foreach (MaterialPairV3 pair in _pairs)
            {
                if (pair.Matches(left, right))
                {
                    return pair;
                }
            }
            return null;
        }

        public JsonValue ToManifest()
        {
            JsonValue rows = JsonValue.NewArray();
            var ids = new List<string>(_specs.Keys);
            ids.Sort(StringComparer.Ordinal);
            foreach (string id in ids)
            {
                rows.Add(_specs[id].ToManifest());
            }
            JsonValue pairs = JsonValue.NewArray();
            foreach (MaterialPairV3 pair in _pairs)
            {
                pairs.Add(pair.ToManifest());
            }
            return JsonValue.NewObject()
                .Set("materials", rows)
                .Set("pair_overrides", pairs);
        }
    }
}
