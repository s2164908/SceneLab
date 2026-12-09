// Editor entry point: SceneLab.Editor.SceneBuildEntry.Build (plan T03).
//
// Reads in/spec.json (+ optional in/episode.json), constructs the deterministic scene, saves it at
// Assets/SceneLab/Scenes/Pipe20.unity, writes the owned robot prefab, and writes build_receipt.json
// and hierarchy.json into -sceneLabOut. Exits non-zero on any failure.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace SceneLab.Editor
{
    [Serializable]
    public sealed class BuildReceiptDto
    {
        public string schema_version = "1.0";
        public bool success;
        public string scene_path = "Assets/SceneLab/Scenes/Pipe20.unity";
        public string spec_sha256;
        public string builder_version = "scenelab.builder.v2";
        public string unity_version;
        public int object_count;
        public List<string> errors = new List<string>();
        public List<string> warnings = new List<string>();
    }

    public static class SceneBuildEntry
    {
        public static void Build()
        {
            string specPath = CommandLineArgs.Value("-sceneLabSpec");
            string episodePath = CommandLineArgs.Value("-sceneLabEpisode");
            string outDir = CommandLineArgs.Value("-sceneLabOut");
            if (string.IsNullOrEmpty(specPath) || string.IsNullOrEmpty(outDir))
            {
                Debug.LogError("SceneBuildEntry.Build requires -sceneLabSpec and -sceneLabOut");
                EditorApplication.Exit(2);
                return;
            }
            var receipt = new BuildReceiptDto { unity_version = Application.unityVersion };
            try
            {
                Directory.CreateDirectory(outDir);
                byte[] specBytes = File.ReadAllBytes(specPath);
                var spec = JsonUtility.FromJson<SceneSpecDto>(Encoding.UTF8.GetString(specBytes));
                var episode = ReadEpisode(episodePath, spec);
                if (spec == null || spec.pipe == null || spec.robot == null)
                {
                    throw new InvalidDataException("spec did not parse into a SceneSpecDto");
                }
                EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                var scene = SceneBuilder.Construct(spec, episode);
                SaveRobotPrefab(scene);
                const string scenePath = "Assets/SceneLab/Scenes/Pipe20.unity";
                if (!AssetDatabase.IsValidFolder("Assets/SceneLab/Scenes"))
                {
                    AssetDatabase.CreateFolder("Assets/SceneLab", "Scenes");
                }
                if (!EditorSceneManager.SaveScene(SceneManager.GetActiveScene(), scenePath))
                {
                    throw new IOException($"SaveScene returned false for {scenePath}");
                }
                var inspection = SceneInspector.Inspect(scene);
                File.WriteAllText(
                    Path.Combine(outDir, "hierarchy.json"), JsonUtility.ToJson(inspection, true),
                    new UTF8Encoding(false));
                receipt.success = true;
                receipt.spec_sha256 = Sha256(specBytes);
                receipt.object_count = inspection.objects.Count;
            }
            catch (Exception exception)
            {
                receipt.success = false;
                receipt.errors.Add(exception.ToString());
                Debug.LogException(exception);
            }
            File.WriteAllText(
                Path.Combine(outDir, "build_receipt.json"), JsonUtility.ToJson(receipt, true),
                new UTF8Encoding(false));
            EditorApplication.Exit(receipt.success ? 0 : 1);
        }

        private static EpisodeInputsDto ReadEpisode(string episodePath, SceneSpecDto spec)
        {
            if (!string.IsNullOrEmpty(episodePath) && File.Exists(episodePath))
            {
                var episode = JsonUtility.FromJson<EpisodeInputsDto>(
                    File.ReadAllText(episodePath, Encoding.UTF8));
                if (episode != null && episode.effective_robot_pose != null)
                {
                    return episode;
                }
            }
            return new EpisodeInputsDto
            {
                seed = spec.seed,
                effective_robot_pose = spec.robot.spawn,
                effective_lamp_intensity = spec.robot.headlight_intensity,
                lamp_gain = 1.0f,
            };
        }

        private static void SaveRobotPrefab(SceneBuildResult scene)
        {
            string directory = Path.Combine(Application.dataPath, "SceneLab", "Prefabs");
            if (!Directory.Exists(directory))
            {
                Directory.CreateDirectory(directory);
            }
            string path = "Assets/SceneLab/Prefabs/InspectionRobot.prefab";
            if (!File.Exists(Path.Combine(CommandLineArgs.ProjectRoot(), path)))
            {
                PrefabUtility.SaveAsPrefabAsset(scene.robot, path);
            }
        }

        private static string Sha256(byte[] payload)
        {
            using (var sha = SHA256.Create())
            {
                var digest = sha.ComputeHash(payload);
                var builder = new StringBuilder(digest.Length * 2);
                foreach (var value in digest)
                {
                    builder.Append(value.ToString("x2", CultureInfo.InvariantCulture));
                }
                return builder.ToString();
            }
        }
    }
}
