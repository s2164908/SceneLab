// Editor entry point of the v2 builder: SceneLab.V2.Editor.BuildEntryV2.Build (S3-B23).
//
// Launch (docs/unity_io_contract_v2.md):
//   Unity -batchmode -quit -projectPath WORKSPACE -executeMethod SceneLab.V2.Editor.BuildEntryV2.Build
//         -sceneLabSpec <abs in/spec.json> [-sceneLabCatalogue <abs in/catalogue.json>]
//         -sceneLabOut <abs out> -logFile <abs out/editor.log>
// Reads the canonical SceneSpec v2 bytes (and the admitted catalogue), runs phases P0-P9 and writes
// build_receipt.json, build_phases.json and hierarchy.json into -sceneLabOut. Exits 0 only when every
// phase succeeded.

using System;
using System.IO;
using System.Text;
using SceneLab.V2.Editor.Build;
using SceneLab.V2.Json;
using SceneLab.V2.Spec;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace SceneLab.V2.Editor
{
    public static class BuildEntryV2
    {
        public const string ReceiptSchemaVersion = "2.0";

        public static void Build()
        {
            string specPath = CommandLine.Value("-sceneLabSpec");
            string outDir = CommandLine.Value("-sceneLabOut");
            if (string.IsNullOrEmpty(specPath) || string.IsNullOrEmpty(outDir))
            {
                Debug.LogError("BuildEntryV2.Build requires -sceneLabSpec and -sceneLabOut");
                EditorApplication.Exit(2);
                return;
            }
            Directory.CreateDirectory(outDir);
            var errors = JsonValue.NewArray();
            string specSha256 = null;
            string sceneId = null;
            string family = null;
            SceneBuildResult build = null;
            var phases = new PhaseLog();
            bool success = false;
            try
            {
                byte[] specBytes = File.ReadAllBytes(specPath);
                specSha256 = TemplateHash.Sha256Hex(specBytes);
                var spec = SceneSpecV2Dto.ParseUtf8(specBytes);
                sceneId = spec.scene_id;
                family = spec.family;
                var options = new SceneBuildOptions
                {
                    VerifyTemplate = true,
                    SaveScene = true,
                    ProjectRoot = CommandLine.ProjectRoot(),
                };
                ReadCatalogue(CommandLine.Value("-sceneLabCatalogue"), options);
                EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                build = new SceneBuildResult();
                SceneBuilderV2.ConstructInto(spec, options, build);
                phases = build.Phases;
                success = !phases.Failed;
            }
            catch (Exception exception)
            {
                errors.Add(JsonValue.From(exception.GetType().Name + ": " + exception.Message));
                Debug.LogException(exception);
                if (build != null)
                {
                    phases = build.Phases;
                }
                if (phases.Records.Count == 0)
                {
                    phases.CompleteWithSkips("the spec could not be read");
                }
            }

            Write(outDir, "build_phases.json", phases.ToJson(SceneBuilderV2.BuilderVersion, sceneId, family, specSha256));
            long entityCount = 0;
            if (build != null && build.Root != null)
            {
                var hierarchy = HierarchyLog.Inspect(build, sceneId, family, specSha256);
                Write(outDir, "hierarchy.json", hierarchy);
                entityCount = build.Entities.Count;
            }
            var receipt = JsonValue.NewObject()
                .Set("schema_version", ReceiptSchemaVersion)
                .Set("success", success)
                .Set("scene_path", SceneBuilderV2.ScenePath)
                .Set("spec_sha256", specSha256)
                .Set("builder_version", SceneBuilderV2.BuilderVersion)
                .Set("unity_version", Application.unityVersion)
                .Set("entity_count", entityCount)
                .Set("errors", errors)
                .Set("warnings", Warnings(phases));
            Write(outDir, "build_receipt.json", receipt);
            EditorApplication.Exit(success ? 0 : 1);
        }

        /// <summary>Reads the catalogue and hashes its canonical form (what template_ref.catalogue_sha256 pins).</summary>
        public static void ReadCatalogue(string path, SceneBuildOptions options)
        {
            if (string.IsNullOrEmpty(path))
            {
                return;
            }
            var tree = JsonValue.ParseUtf8(File.ReadAllBytes(path));
            options.Catalogue = CatalogueV2Dto.Read(tree);
            options.CatalogueSha256 = TemplateHash.Sha256Hex(tree.ToCanonicalBytes());
        }

        private static JsonValue Warnings(PhaseLog phases)
        {
            var warnings = JsonValue.NewArray();
            foreach (var record in phases.Records)
            {
                foreach (string warning in record.Warnings)
                {
                    warnings.Add(JsonValue.From(record.Phase + ": " + warning));
                }
            }
            return warnings;
        }

        public static void Write(string outDir, string name, JsonValue value)
        {
            File.WriteAllText(Path.Combine(outDir, name), value.ToPrettyString(), new UTF8Encoding(false));
        }
    }

    public static class CommandLine
    {
        public static string Value(string flag)
        {
            var args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == flag)
                {
                    return args[i + 1];
                }
            }
            return null;
        }

        public static string ProjectRoot()
        {
            return Directory.GetParent(Application.dataPath).FullName;
        }
    }
}
