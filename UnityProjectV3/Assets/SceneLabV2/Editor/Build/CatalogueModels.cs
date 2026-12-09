// The baked models of a family's catalogue and the material variants (S3-B28).
//
// scripts/stage3_catalogue_bake.py writes Assets/SceneLabV2/Catalogue/<family>.models.json beside the models: for each catalogue
// asset that has a baked model, the model's path, the path of its diffuse texture (Poly Haven models), and the offset that puts the
// model's bounds on a bottom-centre pivot, as the catalogue's collision box has. An asset with no entry (the owned door leaf,
// cart and mug, and the development catalogues' invented assets) is built as a primitive. The variants are the template's
// colour table: "default" keeps the model's own materials, any other variant id paints the model in that flat colour.

using System;
using System.Collections.Generic;
using System.IO;
using SceneLab.V2.Json;
using UnityEngine;

namespace SceneLab.V2.Editor.Build
{
    public sealed class CatalogueModels
    {
        public sealed class Entry
        {
            public string Model;
            public string Texture;
            public Vector3 Offset;
            public Vector3 Size;
            public string OwnedShape;
        }

        public const string Folder = "Assets/SceneLabV2/Catalogue";
        public const string DefaultVariant = "default";

        private readonly Dictionary<string, Entry> _entries = new Dictionary<string, Entry>(StringComparer.Ordinal);

        public static readonly Dictionary<string, Color> VariantColours = new Dictionary<string, Color>(StringComparer.Ordinal)
        {
            { "oak", new Color(0.60f, 0.42f, 0.25f) },
            { "white", new Color(0.90f, 0.90f, 0.88f) },
            { "black", new Color(0.10f, 0.10f, 0.11f) },
            { "grey", new Color(0.50f, 0.50f, 0.52f) },
            { "steel", new Color(0.70f, 0.72f, 0.75f) },
            { "blue", new Color(0.25f, 0.40f, 0.75f) },
            { "terracotta", new Color(0.76f, 0.42f, 0.30f) },
        };

        public static string SidecarPath(string family) => $"{Folder}/{family}.models.json";

        public int Count => _entries.Count;

        private readonly Dictionary<string, string> _tiles = new Dictionary<string, string>(StringComparer.Ordinal);

        /// <summary>
        /// The family's sidecar, or an empty set when there is none or it belongs to another catalogue (the development catalogues
        /// share the family and some asset ids but not the boxes the models were measured for).
        /// </summary>
        public static CatalogueModels Load(string projectRoot, string family, string catalogueId)
        {
            var models = new CatalogueModels();
            string path = Path.Combine(projectRoot, SidecarPath(family));
            if (!File.Exists(path))
            {
                return models;
            }
            var root = JsonValue.Parse(File.ReadAllText(path));
            root.TryGet("catalogue_id", out var id);
            if (id == null || id.AsString != catalogueId)
            {
                return models;
            }
            root.TryGet("assets", out var assets);
            foreach (var member in assets.Members)
            {
                var value = member.Value;
                var entry = new Entry { Size = Vec(value, "size_m") };
                if (value.TryGet("owned", out var owned))
                {
                    entry.OwnedShape = owned.AsString;
                }
                else
                {
                    value.TryGet("model", out var model);
                    entry.Model = model.AsString;
                    if (value.TryGet("texture", out var texture) && texture.Kind != JsonKind.Null)
                    {
                        entry.Texture = texture.AsString;
                    }
                    entry.Offset = Vec(value, "offset_m");
                }
                models._entries[member.Key] = entry;
            }
            // the yard's ground tiles (S3-B34): tile id -> the admitted ground texture of an owned slab
            if (root.TryGet("tiles", out var tiles) && tiles.Kind == JsonKind.Object)
            {
                foreach (var member in tiles.Members)
                {
                    member.Value.TryGet("texture", out var texture);
                    models._tiles[member.Key] = texture != null && texture.Kind == JsonKind.String ? texture.AsString : null;
                }
            }
            return models;
        }

        /// <summary>The ground texture of a yard tile id (null for an untextured tile); false when the sidecar has no such tile.</summary>
        public bool TryTile(string tileId, out string texture) => _tiles.TryGetValue(tileId, out texture);

        /// <summary>True when the asset has a baked model (an owned primitive's entry carries a shape instead).</summary>
        public bool TryModel(string assetId, out Entry entry)
        {
            return _entries.TryGetValue(assetId, out entry) && entry.Model != null;
        }

        public bool TryGet(string assetId, out Entry entry) => _entries.TryGetValue(assetId, out entry);

        public IEnumerable<KeyValuePair<string, Entry>> Entries => _entries;

        private static Vector3 Vec(JsonValue parent, string key)
        {
            parent.TryGet(key, out var v);
            v.TryGet("x", out var x);
            v.TryGet("y", out var y);
            v.TryGet("z", out var z);
            return new Vector3((float)x.AsDouble, (float)y.AsDouble, (float)z.AsDouble);
        }
    }
}
