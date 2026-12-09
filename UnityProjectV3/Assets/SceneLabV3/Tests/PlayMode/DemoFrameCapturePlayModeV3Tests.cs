using System.Collections;
using System.IO;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V3.Episode;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    // The demo-only frame capture: the frames exist when it is asked for, no camera exists when it is not, and
    // asking for it does not change what the physics does.
    public sealed class DemoFrameCapturePlayModeV3Tests
    {
        [TearDown]
        public void RestoreTheClock()
        {
            ManualStepClock.Restore();
        }

        private static GameObject BuildScene()
        {
            var root = new GameObject("demo-capture-root");
            var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ground.name = "ground";
            ground.transform.SetParent(root.transform);
            ground.transform.position = new Vector3(0f, -0.5f, 0f);
            ground.transform.localScale = new Vector3(40f, 1f, 40f);
            var groundEntity = ground.AddComponent<SceneEntity>();
            groundEntity.entityId = "ground";
            groundEntity.collection = "shell";
            var ball = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            ball.name = "robot:ball";
            ball.transform.SetParent(root.transform);
            ball.transform.position = new Vector3(0f, 1.5f, 2f);
            Rigidbody body = ball.AddComponent<Rigidbody>();
            body.mass = 1f;
            body.linearVelocity = new Vector3(0.3f, 0f, 1.5f);
            var entity = ball.AddComponent<SceneEntity>();
            entity.entityId = "ball";
            entity.collection = "actors";
            return root;
        }

        private static IEnumerator RunEpisode(DemoCaptureRequestV3 request, string directory)
        {
            ManualStepClock.Configure();
            GameObject root = BuildScene();
            try
            {
                Physics.SyncTransforms();
                EpisodeRunResultV3 result = null;
                yield return EpisodeRunnerV3.Run(
                    root, 11, directory, value => result = value, preRollFrames: 2, episodeFrames: 100,
                    demoCapture: request);
                Assert.IsNotNull(result);
            }
            finally
            {
                Object.DestroyImmediate(root);
            }
        }

        private static string Temp(string name) =>
            Path.Combine(Path.GetTempPath(), "scenelab-v3-" + name + "-" + System.Guid.NewGuid().ToString("N"));

        [UnityTest]
        public IEnumerator AskedForTheEpisodeWritesItsFramesAndTheirManifest()
        {
            string frames = Temp("frames");
            string evidence = Temp("evidence");
            var request = new DemoCaptureRequestV3(
                DemoFrameConfigV3.Parse(frames, 25, 64, 36, 1500), 6, "hazard");
            yield return RunEpisode(request, evidence);
            string episodeDirectory = Path.Combine(frames, "hazard");
            Assert.AreEqual(50, Directory.GetFiles(episodeDirectory, "frame_*.png").Length);
            Assert.IsTrue(File.Exists(Path.Combine(episodeDirectory, "frame_000000.png")));
            Assert.IsTrue(File.Exists(Path.Combine(episodeDirectory, "frame_000049.png")));
            JsonValue manifest = JsonValue.ParseUtf8(File.ReadAllBytes(Path.Combine(episodeDirectory, "frames.json")));
            Assert.AreEqual(50, manifest.TryGet("count", out JsonValue count) ? count.AsInteger : -1);
            Assert.AreEqual(25, manifest.TryGet("fps", out JsonValue fps) ? fps.AsInteger : -1);
            var texture = new Texture2D(2, 2);
            Assert.IsTrue(texture.LoadImage(File.ReadAllBytes(Path.Combine(episodeDirectory, "frame_000025.png"))));
            Assert.AreEqual(64, texture.width);
            Assert.AreEqual(36, texture.height);
            Color32[] pixels = texture.GetPixels32();
            bool varies = false;
            for (int i = 1; i < pixels.Length && !varies; i++)
            {
                varies = pixels[i].r != pixels[0].r || pixels[i].g != pixels[0].g || pixels[i].b != pixels[0].b;
            }
            Assert.IsTrue(varies, "the frame is one flat colour: nothing was rendered");
            Object.DestroyImmediate(texture);
            Assert.AreEqual(0, Object.FindObjectsByType<Camera>(FindObjectsSortMode.None).Length, "the capture camera must be gone");
        }

        [UnityTest]
        public IEnumerator NotAskedForNoCameraIsCreatedAndNothingIsWritten()
        {
            string evidence = Temp("evidence");
            int camerasBefore = Object.FindObjectsByType<Camera>(FindObjectsSortMode.None).Length;
            yield return RunEpisode(null, evidence);
            Assert.AreEqual(camerasBefore, Object.FindObjectsByType<Camera>(FindObjectsSortMode.None).Length);
            Assert.IsNull(GameObject.Find("DemoCaptureCamera"));
        }

        [UnityTest]
        public IEnumerator AskingForFramesDoesNotChangeTheTelemetry()
        {
            string plainDirectory = Temp("plain");
            yield return RunEpisode(null, plainDirectory);
            var request = new DemoCaptureRequestV3(
                DemoFrameConfigV3.Parse(Temp("frames"), 25, 64, 36, 1500), 6, "hazard");
            string capturedDirectory = Temp("captured");
            yield return RunEpisode(request, capturedDirectory);
            string plain = File.ReadAllText(Path.Combine(plainDirectory, "telemetry", "actors.csv"));
            string captured = File.ReadAllText(Path.Combine(capturedDirectory, "telemetry", "actors.csv"));
            Assert.IsNotEmpty(plain);
            Assert.AreEqual(plain, captured, "rendering must not change a single telemetry byte");
        }
    }
}
