// EditMode tests of the SceneSpec v2 DTO and the owned JSON layer (S3-B23).
//
// They run against whatever spec the job supplies (in/spec.json): a test may encode the contract
// (schema version, strictness, canonical form), never a value of a fixture (docs/unity_io_contract.md
// §6, the stage 2 lesson).

using System.IO;
using NUnit.Framework;
using SceneLab.V2.Editor;
using SceneLab.V2.Editor.Build;
using SceneLab.V2.Json;
using SceneLab.V2.Spec;

namespace SceneLab.V2.EditModeTests
{
    public static class TestSpec
    {
        public static string Path()
        {
            return System.IO.Path.Combine(CommandLine.ProjectRoot(), "in", "spec.json");
        }

        public static byte[] Bytes()
        {
            string path = Path();
            Assert.IsTrue(File.Exists(path), $"the job supplied no spec at {path}");
            return File.ReadAllBytes(path);
        }

        public static SceneSpecV2Dto Load()
        {
            return SceneSpecV2Dto.ParseUtf8(Bytes());
        }

        /// <summary>Build options with the job's catalogue (in/catalogue.json) when it supplied one.</summary>
        public static SceneBuildOptions Options()
        {
            var options = new SceneBuildOptions { VerifyTemplate = false, SaveScene = false };
            string path = System.IO.Path.Combine(CommandLine.ProjectRoot(), "in", "catalogue.json");
            BuildEntryV2.ReadCatalogue(File.Exists(path) ? path : null, options);
            return options;
        }
    }

    public sealed class SceneSpecV2DtoTests
    {
        [Test]
        public void SceneSpecV2Dto_RoundTrips_CanonicalFixture()
        {
            byte[] bytes = TestSpec.Bytes();
            var result = SceneSpecV2RoundTrip.Run(bytes, out var dto);
            string outDir = CommandLine.Value("-sceneLabOut");
            if (!string.IsNullOrEmpty(outDir))
            {
                Directory.CreateDirectory(outDir);
                File.WriteAllBytes(System.IO.Path.Combine(outDir, "dto_roundtrip.json"), result.Written.ToCanonicalBytes());
                var report = JsonValue.NewObject()
                    .Set("spec_sha256", TemplateHash.Sha256Hex(bytes))
                    .Set("dto_sha256", TemplateHash.Sha256Hex(result.Written.ToCanonicalBytes()))
                    .Set("structural_difference", result.StructuralDifference)
                    .Set("bytes_identical", result.BytesIdentical);
                BuildEntryV2.Write(outDir, "dto_roundtrip_report.json", report);
            }
            Assert.IsNull(result.StructuralDifference, "the DTO did not reproduce the spec: " + result.StructuralDifference);
            Assert.AreEqual(SceneSpecV2Dto.SchemaVersion, dto.schema_version);
            Assert.IsFalse(string.IsNullOrEmpty(dto.scene_id), "the DTO lost scene_id");
        }

        [Test]
        public void SceneSpecV2Dto_CanonicalBytes_EqualTheSpecBytes()
        {
            // The runner writes the spec as canonical_json_bytes; the DTO must write the same bytes,
            // so sha256 over the DTO's output is the spec_sha256 Python computed.
            var result = SceneSpecV2RoundTrip.Run(TestSpec.Bytes(), out _);
            Assert.IsTrue(result.BytesIdentical, "the DTO's canonical bytes differ from the spec's bytes");
        }

        [Test]
        public void SceneSpecV2Dto_RejectsAnUnknownKey()
        {
            var tree = JsonValue.ParseUtf8(TestSpec.Bytes());
            tree.Set("not_a_field", JsonValue.From(true));
            var error = Assert.Throws<SpecFormatException>(() => SceneSpecV2Dto.Read(tree));
            Assert.AreEqual(string.Empty, error.Pointer);
            StringAssert.Contains("not_a_field", error.Message);
        }

        [Test]
        public void Json_RejectsDuplicateKeysAndNonFiniteNumbers()
        {
            Assert.Throws<JsonFormatException>(() => JsonValue.Parse("{\"a\":1,\"a\":2}"));
            Assert.Throws<JsonFormatException>(() => JsonValue.Parse("{\"a\":NaN}"));
            Assert.Throws<JsonFormatException>(() => JsonValue.Parse("{\"a\":1e999}"));
            Assert.Throws<JsonFormatException>(() => JsonValue.Parse("[1,]"));
        }

        [TestCase(0.1, "0.1")]
        [TestCase(20.0, "20.0")]
        [TestCase(-0.0, "-0.0")]
        [TestCase(1e-05, "1e-05")]
        [TestCase(0.0001, "0.0001")]
        [TestCase(1e16, "1e+16")]
        [TestCase(1e15, "1000000000000000.0")]
        [TestCase(0.30000000000000004, "0.30000000000000004")]
        [TestCase(5e-324, "5e-324")]
        [TestCase(1.7976931348623157e308, "1.7976931348623157e+308")]
        public void Json_WritesFloatsAsPythonRepr(double value, string expected)
        {
            Assert.AreEqual(expected, PythonFloat.Repr(value));
        }

        [Test]
        public void Json_CanonicalForm_SortsKeysByCodePointAndEscapesLikePython()
        {
            var value = JsonValue.Parse("{\"b\":[1,2.5,\"\\u00e9\\n\\u0001\"],\"a\":{\"\\ud83d\\ude00\":null,\"\\uffff\":false}}");
            Assert.AreEqual("{\"a\":{\"\uffff\":false,\"\ud83d\ude00\":null},\"b\":[1,2.5,\"\u00e9\\n\\u0001\"]}", value.ToCanonicalString());
        }
    }
}
