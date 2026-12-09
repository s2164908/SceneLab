// SceneLab.V3.Editor.BuildEntryV3.Build
//
// Unity -batchmode -quit -projectPath UnityProjectV3
//   -executeMethod SceneLab.V3.Editor.BuildEntryV3.Build
//   -sceneLabV3Job /abs/job.json -sceneLabOut /abs/out
//
// The job's scene is read as SceneSpecV3Dto, built deterministically and saved. The receipt is a
// build result only; episodes are run by the V3 PlayMode entry and verified in Python.

using System;
using System.IO;
using System.Text;
using SceneLab.V2.Json;
using SceneLab.V2.Spec;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Episode;
using SceneLab.V3.Spec;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace SceneLab.V3.Editor
{
    public static class BuildEntryV3
    {
        public const string ReceiptSchemaVersion = "3.0";
        public const string ScenePath = "Assets/SceneLabV3/Scenes/episode.unity";
        public const string ControlScenePath = "Assets/SceneLabV3/Scenes/control.unity";
        public const string ForcedEntryScenePath = "Assets/SceneLabV3/Scenes/forced_entry.unity";

        public static void Build()
        {
            string jobPath = CommandLine.Value("-sceneLabV3Job");
            string outDir = CommandLine.Value("-sceneLabOut");
            if (string.IsNullOrEmpty(jobPath) || string.IsNullOrEmpty(outDir))
            {
                Debug.LogError("BuildEntryV3.Build requires -sceneLabV3Job and -sceneLabOut");
                EditorApplication.Exit(2);
                return;
            }
            Directory.CreateDirectory(outDir);
            bool success = false;
            string sceneSha = null;
            string controlSceneSha = null;
            string specSha = null;
            string controlSpecSha = null;
            string forcedEntrySceneSha = null;
            string forcedEntrySpecSha = null;
            string goalSha = null;
            string error = null;
            SceneSpecV3Dto spec = null;
            SceneSpecV3Dto controlSpec = null;
            JsonValue goal = null;
            var manifest = JsonValue.NewObject();
            var forcedBodies = JsonValue.NewArray();
            var controlBodies = JsonValue.NewArray();
            JsonValue hazardGeometry = null;
            JsonValue visualOnly = null;
            JsonValue controlHazardGeometry = null;
            JsonValue forcedHazardGeometry = null;
            try
            {
                JsonValue job = JsonValue.ParseUtf8(File.ReadAllBytes(jobPath));
                if (!job.TryGet("scene", out JsonValue scene) || scene.Kind != JsonKind.Object)
                {
                    throw new InvalidDataException("job.scene must be an object");
                }
                AdversarialBuildV3.Spec =
                    job.TryGet("adversarial_build", out JsonValue adversarial) &&
                    adversarial != null &&
                    adversarial.Kind == JsonKind.Object
                        ? adversarial
                        : null;
                byte[] specBytes = scene.ToCanonicalBytes();
                specSha = TemplateHash.Sha256Hex(specBytes);
                spec = SceneSpecV3Dto.ParseUtf8(specBytes);
                if (job.TryGet("goal", out JsonValue goalValue) &&
                    goalValue != null &&
                    goalValue.Kind == JsonKind.Object)
                {
                    goal = goalValue;
                    goalSha = TemplateHash.Sha256Hex(goal.ToCanonicalBytes());
                }
                // A clean clone imports V2's warm Library before it has any AssetDatabase records
                // for the new V3 runtime scripts.  Import those assets synchronously so scene
                // serialization references MonoScripts rather than unresolved transient types.
                AssetDatabase.ImportAsset(
                    "Assets/SceneLabV3/Runtime",
                    ImportAssetOptions.ImportRecursive |
                    ImportAssetOptions.ForceSynchronousImport |
                    ImportAssetOptions.ForceUpdate);
                EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                SceneBuildResultV3 build = SceneBuilderV3.Construct(spec, null, goal);
                DemoOperationBuilderV3.Attach(build.Root, job);
                CalibrationReachBuilderV3.Attach(build.Root, job);
                CalibrationProjectilesBuilderV3.Attach(build.Root, job);
                CalibrationStopsBuilderV3.Attach(build.Root, job);
                Directory.CreateDirectory(Path.GetDirectoryName(ScenePath) ?? "Assets/SceneLabV3/Scenes");
                EditorSceneManager.SaveScene(build.Root.scene, ScenePath);
                sceneSha = TemplateHash.Sha256Hex(File.ReadAllBytes(ScenePath));
                hazardGeometry = HazardManifestV3.Measure(build.Root);
                visualOnly = HazardManifestV3.MeasureVisualOnly(build.Root);
                if (job.TryGet("control_scene", out JsonValue controlScene) &&
                    controlScene != null &&
                    controlScene.Kind != JsonKind.Null)
                {
                    if (controlScene.Kind != JsonKind.Object)
                    {
                        throw new InvalidDataException("job.control_scene must be an object");
                    }
                    byte[] controlSpecBytes = controlScene.ToCanonicalBytes();
                    controlSpecSha = TemplateHash.Sha256Hex(controlSpecBytes);
                    controlSpec = SceneSpecV3Dto.ParseUtf8(controlSpecBytes);
                    EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                    SceneBuildResultV3 controlBuild =
                        SceneBuilderV3.Construct(controlSpec, null, goal);
                    EditorSceneManager.SaveScene(controlBuild.Root.scene, ControlScenePath);
                    controlSceneSha =
                        TemplateHash.Sha256Hex(File.ReadAllBytes(ControlScenePath));
                    controlHazardGeometry = HazardManifestV3.Measure(controlBuild.Root);
                    foreach (JsonValue controlBody in controlBuild.Bodies)
                    {
                        controlBodies.Add(controlBody);
                    }
                }
                // DEC-65: a capability-7 launch carries a third, declared forced-entry episode.
                if (job.TryGet("forced_entry_scene", out JsonValue forcedScene) &&
                    forcedScene != null &&
                    forcedScene.Kind != JsonKind.Null)
                {
                    if (forcedScene.Kind != JsonKind.Object)
                    {
                        throw new InvalidDataException("job.forced_entry_scene must be an object");
                    }
                    byte[] forcedSpecBytes = forcedScene.ToCanonicalBytes();
                    forcedEntrySpecSha = TemplateHash.Sha256Hex(forcedSpecBytes);
                    SceneSpecV3Dto forcedSpec = SceneSpecV3Dto.ParseUtf8(forcedSpecBytes);
                    EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                    SceneBuildResultV3 forcedBuild =
                        SceneBuilderV3.Construct(forcedSpec, null, goal);
                    EditorSceneManager.SaveScene(forcedBuild.Root.scene, ForcedEntryScenePath);
                    forcedEntrySceneSha =
                        TemplateHash.Sha256Hex(File.ReadAllBytes(ForcedEntryScenePath));
                    forcedHazardGeometry = HazardManifestV3.Measure(forcedBuild.Root);
                    foreach (JsonValue forcedBody in forcedBuild.Bodies)
                    {
                        forcedBodies.Add(forcedBody);
                    }
                }
                var builtScenes = new System.Collections.Generic.List<EditorBuildSettingsScene>
                {
                    new EditorBuildSettingsScene(ScenePath, true),
                };
                if (controlSceneSha != null)
                {
                    builtScenes.Add(new EditorBuildSettingsScene(ControlScenePath, true));
                }
                if (forcedEntrySceneSha != null)
                {
                    builtScenes.Add(new EditorBuildSettingsScene(ForcedEntryScenePath, true));
                }
                EditorBuildSettings.scenes = builtScenes.ToArray();
                var bodies = JsonValue.NewArray();
                foreach (JsonValue body in build.Bodies)
                {
                    bodies.Add(body);
                }
                var joints = JsonValue.NewArray();
                foreach (JsonValue joint in build.Joints)
                {
                    joints.Add(joint);
                }
                manifest = JsonValue.NewObject()
                    .Set("schema_version", "stage31-build-manifest/v1")
                    .Set("builder_version", SceneBuilderV3.BuilderVersion)
                    .Set("scene_id", spec.scene_id)
                    .Set("task_id", spec.task_id)
                    .Set("capability", spec.capability)
                    .Set("goal_sha256", goalSha)
                    .Set("spec_sha256", specSha)
                    .Set("scene_path", ScenePath)
                    .Set("scene_sha256", sceneSha)
                    .Set(
                        "control_scene_path",
                        controlSceneSha == null ? null : ControlScenePath)
                    .Set("control_spec_sha256", controlSpecSha)
                    .Set("control_scene_sha256", controlSceneSha)
                    .Set(
                        "forced_entry_scene_path",
                        forcedEntrySceneSha == null ? null : ForcedEntryScenePath)
                    .Set("forced_entry_spec_sha256", forcedEntrySpecSha)
                    .Set("forced_entry_scene_sha256", forcedEntrySceneSha)
                    .Set("control_bodies", controlSceneSha == null ? JsonValue.Null : controlBodies)
                    .Set("forced_entry_bodies", forcedBodies)
                    .Set("adversarial_build", AdversarialBuildV3.Spec ?? JsonValue.Null)
                    .Set("as_built", hazardGeometry ?? JsonValue.Null)
                    .Set("visual_only", visualOnly ?? JsonValue.Null)
                    .Set("control_as_built", controlHazardGeometry ?? JsonValue.Null)
                    .Set("forced_entry_as_built", forcedHazardGeometry ?? JsonValue.Null)
                    .Set("navmesh_queries_during_episode", 0L)
                    .Set("fixed_step_s", (double)SceneLab.V3.Step.ManualStepClock.FrameSeconds)
                    .Set("physics_step_s", (double)SceneLab.V3.Step.ManualStepClock.PhysicsStepSeconds)
                    .Set("steps_per_frame", (long)SceneLab.V3.Step.ManualStepClock.StepsPerFrame)
                    .Set("materials", build.MaterialManifest)
                    .Set("joints", joints)
                    .Set("bodies", bodies);
                Write(outDir, "build_manifest.json", manifest);
                success = true;
            }
            catch (Exception exception)
            {
                error = exception.GetType().Name + ": " + exception.Message;
                Debug.LogException(exception);
            }
            var receipt = JsonValue.NewObject()
                .Set("schema_version", ReceiptSchemaVersion)
                .Set("success", success)
                .Set("scene_path", ScenePath)
                .Set("spec_sha256", specSha)
                .Set("goal_sha256", goalSha)
                .Set("scene_sha256", sceneSha)
                .Set("control_spec_sha256", controlSpecSha)
                .Set("control_scene_sha256", controlSceneSha)
                .Set("forced_entry_spec_sha256", forcedEntrySpecSha)
                .Set("forced_entry_scene_sha256", forcedEntrySceneSha)
                .Set("builder_version", SceneBuilderV3.BuilderVersion)
                .Set("unity_version", Application.unityVersion)
                .Set("error", error);
            Write(outDir, "build_receipt.json", receipt);
            Write(outDir, "build_manifest.json", manifest);
            EditorApplication.Exit(success ? 0 : 1);
        }

        public static void Write(string outDir, string name, JsonValue value)
        {
            File.WriteAllText(
                Path.Combine(outDir, name),
                value.ToPrettyString(),
                new UTF8Encoding(false));
        }

        public static class CommandLine
        {
            public static string Value(string flag)
            {
                string[] args = Environment.GetCommandLineArgs();
                for (int i = 0; i < args.Length - 1; i++)
                {
                    if (args[i] == flag)
                    {
                        return args[i + 1];
                    }
                }
                return null;
            }
        }
    }
}
