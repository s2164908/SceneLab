// Owned JSON value model, strict parser and canonical writer for SceneSpec v2 (S3-B23).
//
// UnityEngine.JsonUtility cannot read id-keyed maps, and the v1 DTO round-trip lost null-ness and
// float64 precision. This file has no UnityEngine dependency, so it compiles both in the Unity
// template and in tools/SceneSpecV2Check (the offline .NET check CI runs).
//
// The canonical writer reproduces scenelab.contracts.common.canonical_json_bytes byte for byte:
// sorted keys (code point order), no whitespace, ensure_ascii=False string escaping and Python's
// repr() for floats, so sha256(canonical bytes) equals the Python spec_sha256.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace SceneLab.V2.Json
{
    public enum JsonKind
    {
        Null,
        Bool,
        Integer,
        Float,
        String,
        Array,
        Object,
    }

    public sealed class JsonFormatException : Exception
    {
        public JsonFormatException(string message) : base(message)
        {
        }
    }

    public sealed class JsonValue
    {
        private readonly bool _bool;
        private readonly long _integer;
        private readonly double _float;
        private readonly string _string;
        private readonly List<JsonValue> _items;
        private readonly List<KeyValuePair<string, JsonValue>> _members;
        private readonly Dictionary<string, JsonValue> _index;

        public static readonly JsonValue Null = new JsonValue(JsonKind.Null);

        public JsonKind Kind { get; }

        private JsonValue(JsonKind kind)
        {
            Kind = kind;
            if (kind == JsonKind.Array)
            {
                _items = new List<JsonValue>();
            }
            else if (kind == JsonKind.Object)
            {
                _members = new List<KeyValuePair<string, JsonValue>>();
                _index = new Dictionary<string, JsonValue>(StringComparer.Ordinal);
            }
        }

        private JsonValue(bool value) : this(JsonKind.Bool)
        {
            _bool = value;
        }

        private JsonValue(long value) : this(JsonKind.Integer)
        {
            _integer = value;
        }

        private JsonValue(double value) : this(JsonKind.Float)
        {
            if (double.IsNaN(value) || double.IsInfinity(value))
            {
                throw new JsonFormatException("non-finite numbers are not allowed in JSON");
            }
            _float = value;
        }

        private JsonValue(string value) : this(JsonKind.String)
        {
            _string = value ?? throw new ArgumentNullException(nameof(value));
        }

        public static JsonValue From(bool value) => new JsonValue(value);

        public static JsonValue From(long value) => new JsonValue(value);

        public static JsonValue From(double value) => new JsonValue(value);

        public static JsonValue From(string value) => value == null ? Null : new JsonValue(value);

        public static JsonValue NewArray() => new JsonValue(JsonKind.Array);

        public static JsonValue NewObject() => new JsonValue(JsonKind.Object);

        public bool AsBool => Kind == JsonKind.Bool ? _bool : throw Wrong("a boolean");

        public long AsInteger => Kind == JsonKind.Integer ? _integer : throw Wrong("an integer");

        /// <summary>A number as float64; an integer literal is accepted where a float is expected.</summary>
        public double AsDouble
        {
            get
            {
                if (Kind == JsonKind.Float)
                {
                    return _float;
                }
                if (Kind == JsonKind.Integer)
                {
                    return _integer;
                }
                throw Wrong("a number");
            }
        }

        public string AsString => Kind == JsonKind.String ? _string : throw Wrong("a string");

        public IReadOnlyList<JsonValue> Items => Kind == JsonKind.Array ? _items : throw Wrong("an array");

        public IReadOnlyList<KeyValuePair<string, JsonValue>> Members =>
            Kind == JsonKind.Object ? _members : throw Wrong("an object");

        public int Count => Kind == JsonKind.Array ? _items.Count : Members.Count;

        public bool TryGet(string key, out JsonValue value)
        {
            if (Kind != JsonKind.Object)
            {
                throw Wrong("an object");
            }
            return _index.TryGetValue(key, out value);
        }

        public JsonValue Add(JsonValue item)
        {
            if (Kind != JsonKind.Array)
            {
                throw Wrong("an array");
            }
            _items.Add(item ?? Null);
            return this;
        }

        public JsonValue Set(string key, JsonValue value)
        {
            if (Kind != JsonKind.Object)
            {
                throw Wrong("an object");
            }
            if (key == null)
            {
                throw new ArgumentNullException(nameof(key));
            }
            if (_index.ContainsKey(key))
            {
                throw new JsonFormatException($"duplicate key {Quote(key)}");
            }
            value = value ?? Null;
            _index[key] = value;
            _members.Add(new KeyValuePair<string, JsonValue>(key, value));
            return this;
        }

        public JsonValue Set(string key, string value) => Set(key, From(value));

        public JsonValue Set(string key, double value) => Set(key, From(value));

        public JsonValue Set(string key, long value) => Set(key, From(value));

        public JsonValue Set(string key, bool value) => Set(key, From(value));

        private JsonFormatException Wrong(string expected)
        {
            return new JsonFormatException($"expected {expected}, found {KindName(Kind)}");
        }

        public static string KindName(JsonKind kind)
        {
            switch (kind)
            {
                case JsonKind.Null: return "null";
                case JsonKind.Bool: return "a boolean";
                case JsonKind.Integer: return "an integer";
                case JsonKind.Float: return "a float";
                case JsonKind.String: return "a string";
                case JsonKind.Array: return "an array";
                default: return "an object";
            }
        }

        // ---- parsing --------------------------------------------------------------------------

        /// <summary>Strict RFC 8259 parse: duplicate keys, NaN/Infinity and trailing data are errors.</summary>
        public static JsonValue Parse(string text)
        {
            if (text == null)
            {
                throw new ArgumentNullException(nameof(text));
            }
            var parser = new Parser(text);
            return parser.ParseDocument();
        }

        public static JsonValue ParseUtf8(byte[] bytes)
        {
            var encoding = new UTF8Encoding(false, true);
            int offset = bytes.Length >= 3 && bytes[0] == 0xEF && bytes[1] == 0xBB && bytes[2] == 0xBF ? 3 : 0;
            return Parse(encoding.GetString(bytes, offset, bytes.Length - offset));
        }

        private sealed class Parser
        {
            private readonly string _text;
            private int _pos;
            private int _depth;
            private const int MaxDepth = 256;

            public Parser(string text)
            {
                _text = text;
            }

            public JsonValue ParseDocument()
            {
                SkipWhitespace();
                var value = ParseValue();
                SkipWhitespace();
                if (_pos != _text.Length)
                {
                    throw Error("trailing data after the JSON document");
                }
                return value;
            }

            private JsonFormatException Error(string message)
            {
                return new JsonFormatException($"{message} at offset {_pos}");
            }

            private void SkipWhitespace()
            {
                while (_pos < _text.Length)
                {
                    char c = _text[_pos];
                    if (c == ' ' || c == '\t' || c == '\n' || c == '\r')
                    {
                        _pos++;
                    }
                    else
                    {
                        break;
                    }
                }
            }

            private JsonValue ParseValue()
            {
                if (_pos >= _text.Length)
                {
                    throw Error("unexpected end of input");
                }
                char c = _text[_pos];
                switch (c)
                {
                    case '{':
                        return ParseObject();
                    case '[':
                        return ParseArray();
                    case '"':
                        return From(ParseString());
                    case 't':
                        Expect("true");
                        return From(true);
                    case 'f':
                        Expect("false");
                        return From(false);
                    case 'n':
                        Expect("null");
                        return Null;
                    default:
                        if (c == '-' || (c >= '0' && c <= '9'))
                        {
                            return ParseNumber();
                        }
                        throw Error($"unexpected character {Quote(c.ToString())}");
                }
            }

            private void Expect(string literal)
            {
                if (string.CompareOrdinal(_text, _pos, literal, 0, literal.Length) != 0)
                {
                    throw Error($"expected {literal}");
                }
                _pos += literal.Length;
            }

            private void Enter()
            {
                if (++_depth > MaxDepth)
                {
                    throw Error("JSON nesting is too deep");
                }
            }

            private JsonValue ParseObject()
            {
                Enter();
                var result = NewObject();
                _pos++;
                SkipWhitespace();
                if (_pos < _text.Length && _text[_pos] == '}')
                {
                    _pos++;
                    _depth--;
                    return result;
                }
                while (true)
                {
                    SkipWhitespace();
                    if (_pos >= _text.Length || _text[_pos] != '"')
                    {
                        throw Error("expected a string key");
                    }
                    int keyAt = _pos;
                    string key = ParseString();
                    SkipWhitespace();
                    if (_pos >= _text.Length || _text[_pos] != ':')
                    {
                        throw Error("expected ':'");
                    }
                    _pos++;
                    SkipWhitespace();
                    var value = ParseValue();
                    if (result._index.ContainsKey(key))
                    {
                        throw new JsonFormatException($"duplicate key {Quote(key)} at offset {keyAt}");
                    }
                    result.Set(key, value);
                    SkipWhitespace();
                    if (_pos >= _text.Length)
                    {
                        throw Error("unterminated object");
                    }
                    if (_text[_pos] == ',')
                    {
                        _pos++;
                        continue;
                    }
                    if (_text[_pos] == '}')
                    {
                        _pos++;
                        _depth--;
                        return result;
                    }
                    throw Error("expected ',' or '}'");
                }
            }

            private JsonValue ParseArray()
            {
                Enter();
                var result = NewArray();
                _pos++;
                SkipWhitespace();
                if (_pos < _text.Length && _text[_pos] == ']')
                {
                    _pos++;
                    _depth--;
                    return result;
                }
                while (true)
                {
                    SkipWhitespace();
                    result.Add(ParseValue());
                    SkipWhitespace();
                    if (_pos >= _text.Length)
                    {
                        throw Error("unterminated array");
                    }
                    if (_text[_pos] == ',')
                    {
                        _pos++;
                        continue;
                    }
                    if (_text[_pos] == ']')
                    {
                        _pos++;
                        _depth--;
                        return result;
                    }
                    throw Error("expected ',' or ']'");
                }
            }

            private string ParseString()
            {
                _pos++;
                var builder = new StringBuilder();
                while (true)
                {
                    if (_pos >= _text.Length)
                    {
                        throw Error("unterminated string");
                    }
                    char c = _text[_pos++];
                    if (c == '"')
                    {
                        break;
                    }
                    if (c < 0x20)
                    {
                        throw Error("unescaped control character in a string");
                    }
                    if (c != '\\')
                    {
                        builder.Append(c);
                        continue;
                    }
                    if (_pos >= _text.Length)
                    {
                        throw Error("unterminated escape");
                    }
                    char e = _text[_pos++];
                    switch (e)
                    {
                        case '"': builder.Append('"'); break;
                        case '\\': builder.Append('\\'); break;
                        case '/': builder.Append('/'); break;
                        case 'b': builder.Append('\b'); break;
                        case 'f': builder.Append('\f'); break;
                        case 'n': builder.Append('\n'); break;
                        case 'r': builder.Append('\r'); break;
                        case 't': builder.Append('\t'); break;
                        case 'u':
                            if (_pos + 4 > _text.Length)
                            {
                                throw Error("truncated \\u escape");
                            }
                            int code = 0;
                            for (int i = 0; i < 4; i++)
                            {
                                int digit = HexDigit(_text[_pos + i]);
                                if (digit < 0)
                                {
                                    throw Error("invalid \\u escape");
                                }
                                code = code * 16 + digit;
                            }
                            _pos += 4;
                            builder.Append((char)code);
                            break;
                        default:
                            throw Error($"invalid escape \\{e}");
                    }
                }
                string value = builder.ToString();
                for (int i = 0; i < value.Length; i++)
                {
                    if (char.IsHighSurrogate(value[i]))
                    {
                        if (i + 1 >= value.Length || !char.IsLowSurrogate(value[i + 1]))
                        {
                            throw Error("lone surrogate in a string");
                        }
                        i++;
                    }
                    else if (char.IsLowSurrogate(value[i]))
                    {
                        throw Error("lone surrogate in a string");
                    }
                }
                return value;
            }

            private static int HexDigit(char c)
            {
                if (c >= '0' && c <= '9') return c - '0';
                if (c >= 'a' && c <= 'f') return c - 'a' + 10;
                if (c >= 'A' && c <= 'F') return c - 'A' + 10;
                return -1;
            }

            private JsonValue ParseNumber()
            {
                int start = _pos;
                if (_text[_pos] == '-')
                {
                    _pos++;
                }
                if (_pos >= _text.Length)
                {
                    throw Error("truncated number");
                }
                if (_text[_pos] == '0')
                {
                    _pos++;
                }
                else if (_text[_pos] >= '1' && _text[_pos] <= '9')
                {
                    while (_pos < _text.Length && char.IsDigit(_text[_pos]) && _text[_pos] < 128)
                    {
                        _pos++;
                    }
                }
                else
                {
                    throw Error("invalid number");
                }
                bool isFloat = false;
                if (_pos < _text.Length && _text[_pos] == '.')
                {
                    isFloat = true;
                    _pos++;
                    int digits = ConsumeDigits();
                    if (digits == 0)
                    {
                        throw Error("a decimal point needs digits");
                    }
                }
                if (_pos < _text.Length && (_text[_pos] == 'e' || _text[_pos] == 'E'))
                {
                    isFloat = true;
                    _pos++;
                    if (_pos < _text.Length && (_text[_pos] == '+' || _text[_pos] == '-'))
                    {
                        _pos++;
                    }
                    if (ConsumeDigits() == 0)
                    {
                        throw Error("an exponent needs digits");
                    }
                }
                string token = _text.Substring(start, _pos - start);
                if (!isFloat)
                {
                    if (long.TryParse(token, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long integer))
                    {
                        return From(integer);
                    }
                    throw Error($"integer {token} does not fit in 64 bits");
                }
                double value;
                try
                {
                    value = double.Parse(token, NumberStyles.Float, CultureInfo.InvariantCulture);
                }
                catch (OverflowException)
                {
                    // Mono (Unity's runtime) throws where CoreCLR returns infinity.
                    throw Error($"number {token} is not finite in float64");
                }
                if (double.IsInfinity(value) || double.IsNaN(value))
                {
                    throw Error($"number {token} is not finite in float64");
                }
                return From(value);
            }

            private int ConsumeDigits()
            {
                int count = 0;
                while (_pos < _text.Length && _text[_pos] >= '0' && _text[_pos] <= '9')
                {
                    _pos++;
                    count++;
                }
                return count;
            }
        }

        // ---- writing --------------------------------------------------------------------------

        /// <summary>Python's canonical_json_bytes: sorted keys, no whitespace, UTF-8.</summary>
        public byte[] ToCanonicalBytes()
        {
            return new UTF8Encoding(false, true).GetBytes(ToCanonicalString());
        }

        public string ToCanonicalString()
        {
            var builder = new StringBuilder();
            Write(builder, -1, 0);
            return builder.ToString();
        }

        /// <summary>Sorted keys with two-space indentation, for human-readable logs.</summary>
        public string ToPrettyString()
        {
            var builder = new StringBuilder();
            Write(builder, 2, 0);
            builder.Append('\n');
            return builder.ToString();
        }

        private void Write(StringBuilder builder, int indent, int level)
        {
            switch (Kind)
            {
                case JsonKind.Null:
                    builder.Append("null");
                    return;
                case JsonKind.Bool:
                    builder.Append(_bool ? "true" : "false");
                    return;
                case JsonKind.Integer:
                    builder.Append(_integer.ToString(CultureInfo.InvariantCulture));
                    return;
                case JsonKind.Float:
                    builder.Append(PythonFloat.Repr(_float));
                    return;
                case JsonKind.String:
                    AppendQuoted(builder, _string);
                    return;
                case JsonKind.Array:
                    if (_items.Count == 0)
                    {
                        builder.Append("[]");
                        return;
                    }
                    builder.Append('[');
                    for (int i = 0; i < _items.Count; i++)
                    {
                        if (i > 0)
                        {
                            builder.Append(',');
                        }
                        NewLine(builder, indent, level + 1);
                        _items[i].Write(builder, indent, level + 1);
                    }
                    NewLine(builder, indent, level);
                    builder.Append(']');
                    return;
                default:
                    if (_members.Count == 0)
                    {
                        builder.Append("{}");
                        return;
                    }
                    var keys = new List<string>(_index.Keys);
                    keys.Sort(CodePointComparer.Instance);
                    builder.Append('{');
                    for (int i = 0; i < keys.Count; i++)
                    {
                        if (i > 0)
                        {
                            builder.Append(',');
                        }
                        NewLine(builder, indent, level + 1);
                        AppendQuoted(builder, keys[i]);
                        builder.Append(indent < 0 ? ":" : ": ");
                        _index[keys[i]].Write(builder, indent, level + 1);
                    }
                    NewLine(builder, indent, level);
                    builder.Append('}');
                    return;
            }
        }

        private static void NewLine(StringBuilder builder, int indent, int level)
        {
            if (indent < 0)
            {
                return;
            }
            builder.Append('\n');
            builder.Append(' ', indent * level);
        }

        /// <summary>json.dumps(ensure_ascii=False) string escaping.</summary>
        public static void AppendQuoted(StringBuilder builder, string value)
        {
            builder.Append('"');
            foreach (char c in value)
            {
                switch (c)
                {
                    case '"': builder.Append("\\\""); break;
                    case '\\': builder.Append("\\\\"); break;
                    case '\n': builder.Append("\\n"); break;
                    case '\r': builder.Append("\\r"); break;
                    case '\t': builder.Append("\\t"); break;
                    case '\b': builder.Append("\\b"); break;
                    case '\f': builder.Append("\\f"); break;
                    default:
                        if (c < 0x20)
                        {
                            builder.Append("\\u");
                            builder.Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
                        }
                        else
                        {
                            builder.Append(c);
                        }
                        break;
                }
            }
            builder.Append('"');
        }

        public static string Quote(string value)
        {
            var builder = new StringBuilder();
            AppendQuoted(builder, value);
            return builder.ToString();
        }

        // ---- comparison -----------------------------------------------------------------------

        /// <summary>
        /// Structural equality: same kinds, same keys, same items in order; floats compare by their
        /// float64 value. Returns null when equal, otherwise the JSON pointer of the first difference
        /// and what differs there.
        /// </summary>
        public static string FirstDifference(JsonValue expected, JsonValue actual, string path = "")
        {
            if (expected.Kind != actual.Kind)
            {
                return $"{PathOrRoot(path)}: expected {KindName(expected.Kind)}, found {KindName(actual.Kind)}";
            }
            switch (expected.Kind)
            {
                case JsonKind.Null:
                    return null;
                case JsonKind.Bool:
                    return expected._bool == actual._bool ? null : $"{PathOrRoot(path)}: {expected._bool} != {actual._bool}";
                case JsonKind.Integer:
                    return expected._integer == actual._integer ? null : $"{PathOrRoot(path)}: {expected._integer} != {actual._integer}";
                case JsonKind.Float:
                    return BitConverter.DoubleToInt64Bits(expected._float) == BitConverter.DoubleToInt64Bits(actual._float)
                        ? null
                        : $"{PathOrRoot(path)}: {PythonFloat.Repr(expected._float)} != {PythonFloat.Repr(actual._float)}";
                case JsonKind.String:
                    return string.Equals(expected._string, actual._string, StringComparison.Ordinal)
                        ? null
                        : $"{PathOrRoot(path)}: {Quote(expected._string)} != {Quote(actual._string)}";
                case JsonKind.Array:
                    if (expected._items.Count != actual._items.Count)
                    {
                        return $"{PathOrRoot(path)}: {expected._items.Count} items != {actual._items.Count} items";
                    }
                    for (int i = 0; i < expected._items.Count; i++)
                    {
                        string difference = FirstDifference(
                            expected._items[i], actual._items[i], path + "/" + i.ToString(CultureInfo.InvariantCulture));
                        if (difference != null)
                        {
                            return difference;
                        }
                    }
                    return null;
                default:
                    var keys = new List<string>(expected._index.Keys);
                    keys.Sort(CodePointComparer.Instance);
                    foreach (string key in keys)
                    {
                        if (!actual._index.TryGetValue(key, out JsonValue other))
                        {
                            return $"{PathOrRoot(path)}: key {Quote(key)} is missing";
                        }
                        string difference = FirstDifference(expected._index[key], other, path + "/" + EscapePointer(key));
                        if (difference != null)
                        {
                            return difference;
                        }
                    }
                    var extra = new List<string>();
                    foreach (string key in actual._index.Keys)
                    {
                        if (!expected._index.ContainsKey(key))
                        {
                            extra.Add(key);
                        }
                    }
                    if (extra.Count > 0)
                    {
                        extra.Sort(CodePointComparer.Instance);
                        return $"{PathOrRoot(path)}: unexpected key {Quote(extra[0])}";
                    }
                    return null;
            }
        }

        private static string PathOrRoot(string path) => path.Length == 0 ? "(root)" : path;

        /// <summary>RFC 6901 reference-token escaping.</summary>
        public static string EscapePointer(string token)
        {
            return token.Replace("~", "~0").Replace("/", "~1");
        }
    }

    /// <summary>Orders strings by Unicode code point, as Python's sorted() does.</summary>
    public sealed class CodePointComparer : IComparer<string>
    {
        public static readonly CodePointComparer Instance = new CodePointComparer();

        public int Compare(string x, string y)
        {
            if (ReferenceEquals(x, y)) return 0;
            if (x == null) return -1;
            if (y == null) return 1;
            int i = 0;
            int j = 0;
            while (i < x.Length && j < y.Length)
            {
                int a = NextCodePoint(x, ref i);
                int b = NextCodePoint(y, ref j);
                if (a != b)
                {
                    return a < b ? -1 : 1;
                }
            }
            if (i < x.Length) return 1;
            if (j < y.Length) return -1;
            return 0;
        }

        // Advances past one code point and returns it (a lone surrogate is returned as itself).
        private static int NextCodePoint(string s, ref int index)
        {
            char c = s[index];
            if (char.IsHighSurrogate(c) && index + 1 < s.Length && char.IsLowSurrogate(s[index + 1]))
            {
                int code = char.ConvertToUtf32(c, s[index + 1]);
                index += 2;
                return code;
            }
            index++;
            return c;
        }
    }
}
