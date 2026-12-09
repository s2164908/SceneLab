// Strict, pointer-reporting reads from a JSON object into a DTO (S3-B23).
//
// Mirrors the Python models' extra="forbid": every key must be read (Finish() rejects the rest)
// and every required key must be present. Errors carry the RFC 6901 pointer of the offending value,
// which is how a field-name drift between schemas/v2 and the C# DTO is reported.

using System;
using System.Collections.Generic;

namespace SceneLab.V2.Json
{
    public sealed class SpecFormatException : Exception
    {
        public string Pointer { get; }

        public SpecFormatException(string pointer, string message)
            : base($"{(pointer.Length == 0 ? "(root)" : pointer)}: {message}")
        {
            Pointer = pointer;
        }
    }

    public delegate T JsonRead<T>(JsonValue value, string pointer);

    public sealed class JsonObjectReader
    {
        private readonly JsonValue _object;
        private readonly HashSet<string> _read = new HashSet<string>(StringComparer.Ordinal);

        public string Pointer { get; }

        public JsonObjectReader(JsonValue value, string pointer)
        {
            Pointer = pointer;
            if (value == null || value.Kind != JsonKind.Object)
            {
                throw new SpecFormatException(pointer, $"expected an object, found {JsonValue.KindName(value?.Kind ?? JsonKind.Null)}");
            }
            _object = value;
        }

        public string Child(string key) => Pointer + "/" + JsonValue.EscapePointer(key);

        public JsonValue Required(string key)
        {
            _read.Add(key);
            if (!_object.TryGet(key, out JsonValue value))
            {
                throw new SpecFormatException(Pointer, $"missing required key {JsonValue.Quote(key)}");
            }
            return value;
        }

        public bool Has(string key)
        {
            return _object.TryGet(key, out _);
        }

        public string String(string key)
        {
            var value = Required(key);
            return Expect(value, JsonKind.String, key).AsString;
        }

        public string StringOrNull(string key)
        {
            var value = Required(key);
            return value.Kind == JsonKind.Null ? null : Expect(value, JsonKind.String, key).AsString;
        }

        public double Double(string key)
        {
            var value = Required(key);
            if (value.Kind != JsonKind.Float && value.Kind != JsonKind.Integer)
            {
                throw new SpecFormatException(Child(key), $"expected a number, found {JsonValue.KindName(value.Kind)}");
            }
            return value.AsDouble;
        }

        public double? DoubleOrNull(string key)
        {
            var value = Required(key);
            if (value.Kind == JsonKind.Null)
            {
                return null;
            }
            if (value.Kind != JsonKind.Float && value.Kind != JsonKind.Integer)
            {
                throw new SpecFormatException(Child(key), $"expected a number or null, found {JsonValue.KindName(value.Kind)}");
            }
            return value.AsDouble;
        }

        public long Integer(string key)
        {
            var value = Required(key);
            return Expect(value, JsonKind.Integer, key).AsInteger;
        }

        public long? IntegerOrNull(string key)
        {
            var value = Required(key);
            return value.Kind == JsonKind.Null ? (long?)null : Expect(value, JsonKind.Integer, key).AsInteger;
        }

        public bool Bool(string key)
        {
            var value = Required(key);
            return Expect(value, JsonKind.Bool, key).AsBool;
        }

        public bool? BoolOrNull(string key)
        {
            var value = Required(key);
            return value.Kind == JsonKind.Null ? (bool?)null : Expect(value, JsonKind.Bool, key).AsBool;
        }

        public T Object<T>(string key, JsonRead<T> read)
        {
            var value = Required(key);
            return read(value, Child(key));
        }

        public T ObjectOrNull<T>(string key, JsonRead<T> read) where T : class
        {
            var value = Required(key);
            return value.Kind == JsonKind.Null ? null : read(value, Child(key));
        }

        public List<T> List<T>(string key, JsonRead<T> read)
        {
            var value = Required(key);
            string pointer = Child(key);
            if (value.Kind != JsonKind.Array)
            {
                throw new SpecFormatException(pointer, $"expected an array, found {JsonValue.KindName(value.Kind)}");
            }
            var result = new List<T>(value.Count);
            for (int i = 0; i < value.Items.Count; i++)
            {
                result.Add(read(value.Items[i], pointer + "/" + i));
            }
            return result;
        }

        public List<string> StringList(string key)
        {
            return List(key, ReadString);
        }

        /// <summary>An id-keyed map; iteration order is code point order of the ids.</summary>
        public SortedDictionary<string, T> Map<T>(string key, JsonRead<T> read)
        {
            var value = Required(key);
            string pointer = Child(key);
            if (value.Kind != JsonKind.Object)
            {
                throw new SpecFormatException(pointer, $"expected an id-keyed object, found {JsonValue.KindName(value.Kind)}");
            }
            var result = new SortedDictionary<string, T>(CodePointComparer.Instance);
            foreach (var member in value.Members)
            {
                result.Add(member.Key, read(member.Value, pointer + "/" + JsonValue.EscapePointer(member.Key)));
            }
            return result;
        }

        /// <summary>A value kept as raw JSON (free-form parameters).</summary>
        public JsonValue Raw(string key)
        {
            return Required(key);
        }

        /// <summary>Rejects every key that was not read: the DTO does not know it.</summary>
        public void Finish()
        {
            var unknown = new List<string>();
            foreach (var member in _object.Members)
            {
                if (!_read.Contains(member.Key))
                {
                    unknown.Add(member.Key);
                }
            }
            if (unknown.Count > 0)
            {
                unknown.Sort(CodePointComparer.Instance);
                throw new SpecFormatException(Pointer, $"unknown key(s) {string.Join(", ", unknown.ConvertAll(JsonValue.Quote))}");
            }
        }

        private JsonValue Expect(JsonValue value, JsonKind kind, string key)
        {
            if (value.Kind != kind)
            {
                throw new SpecFormatException(Child(key), $"expected {JsonValue.KindName(kind)}, found {JsonValue.KindName(value.Kind)}");
            }
            return value;
        }

        public static string ReadString(JsonValue value, string pointer)
        {
            if (value.Kind != JsonKind.String)
            {
                throw new SpecFormatException(pointer, $"expected a string, found {JsonValue.KindName(value.Kind)}");
            }
            return value.AsString;
        }

        public static double ReadDouble(JsonValue value, string pointer)
        {
            if (value.Kind != JsonKind.Float && value.Kind != JsonKind.Integer)
            {
                throw new SpecFormatException(pointer, $"expected a number, found {JsonValue.KindName(value.Kind)}");
            }
            return value.AsDouble;
        }
    }

    /// <summary>Builds DTO output objects; doubles are always written as floats ("1.0").</summary>
    public static class JsonWrite
    {
        public static JsonValue Nullable(double? value) => value.HasValue ? JsonValue.From(value.Value) : JsonValue.Null;

        public static JsonValue Nullable(long? value) => value.HasValue ? JsonValue.From(value.Value) : JsonValue.Null;

        public static JsonValue Nullable(bool? value) => value.HasValue ? JsonValue.From(value.Value) : JsonValue.Null;

        public static JsonValue Strings(IEnumerable<string> values)
        {
            var array = JsonValue.NewArray();
            foreach (string value in values)
            {
                array.Add(JsonValue.From(value));
            }
            return array;
        }

        public static JsonValue Doubles(IEnumerable<double> values)
        {
            var array = JsonValue.NewArray();
            foreach (double value in values)
            {
                array.Add(JsonValue.From(value));
            }
            return array;
        }

        public static JsonValue List<T>(IEnumerable<T> values, Func<T, JsonValue> write)
        {
            var array = JsonValue.NewArray();
            foreach (T value in values)
            {
                array.Add(write(value));
            }
            return array;
        }

        public static JsonValue Map<T>(IDictionary<string, T> values, Func<T, JsonValue> write)
        {
            var map = JsonValue.NewObject();
            foreach (var pair in values)
            {
                map.Set(pair.Key, write(pair.Value));
            }
            return map;
        }

        public static JsonValue OrNull<T>(T value, Func<T, JsonValue> write) where T : class
        {
            return value == null ? JsonValue.Null : write(value);
        }
    }
}
