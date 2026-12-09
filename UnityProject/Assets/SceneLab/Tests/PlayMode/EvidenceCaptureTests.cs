using System.IO;
using NUnit.Framework;
using SceneLab;
using UnityEngine;

namespace SceneLab.PlayModeTests
{
    public sealed class EvidenceCaptureTests
    {
        [Test]
        public void CaptureNineFrames()
        {
            string outDir = CommandLineArgs.Value("-sceneLabOut");
            Assert.IsFalse(
                string.IsNullOrEmpty(outDir), "the PlayMode capture launch requires -sceneLabOut");
            string root = CommandLineArgs.ProjectRoot();
            var spec = JsonUtility.FromJson<SceneSpecDto>(
                File.ReadAllText(Path.Combine(root, "in", "spec.json")));
            string episodePath = Path.Combine(root, "in", "episode.json");
            var episode = File.Exists(episodePath)
                ? JsonUtility.FromJson<EpisodeInputsDto>(File.ReadAllText(episodePath))
                : new EpisodeInputsDto
                {
                    seed = spec.seed,
                    effective_robot_pose = spec.robot.spawn,
                    lamp_gain = 1.0f,
                    effective_lamp_intensity = spec.robot.headlight_intensity,
                };
            var scene = SceneBuilder.Construct(spec, episode);
            try
            {
                Assert.IsTrue(
                    EvidenceCapture.Run(scene, outDir, spec, episode),
                    "the diagnostic gate report did not pass for the reference scene");
                string framesDir = Path.Combine(outDir, "frames");
                Assert.AreEqual(9, Directory.GetFiles(framesDir, "*.exr").Length);
                Assert.AreEqual(9, Directory.GetFiles(framesDir, "*_mask.png").Length);
                Assert.IsTrue(File.Exists(Path.Combine(outDir, "telemetry.csv")));
                Assert.IsTrue(File.Exists(Path.Combine(framesDir, "frames.json")));
            }
            finally
            {
                Object.DestroyImmediate(scene.root);
            }
        }
    }
}
