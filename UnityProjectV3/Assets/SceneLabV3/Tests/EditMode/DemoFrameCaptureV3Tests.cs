using System;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    // The demo-only frame capture's configuration and framing. A job without demo_frames means no capture at all.
    public sealed class DemoFrameCaptureV3Tests
    {
        private static JsonValue Job(string json) => JsonValue.Parse(json);

        [Test]
        public void AJobWithoutDemoFramesAsksForNoCapture()
        {
            Assert.IsNull(DemoFrameConfigV3.FromJob(Job("{\"capability\":6,\"purpose\":\"demo\"}")));
        }

        [Test]
        public void TheKeyIsReadWithItsStrideAndTheFrameCountOfAFullEpisode()
        {
            DemoFrameConfigV3 config = DemoFrameConfigV3.FromJob(Job(
                "{\"demo_frames\":{\"dir\":\"/data/x\",\"fps\":25,\"width\":960,\"height\":540,\"max_frames\":1500}}"));
            Assert.AreEqual("/data/x", config.directory);
            Assert.AreEqual(2, config.StrideFrames);
            Assert.AreEqual(960, config.width);
            Assert.AreEqual(540, config.height);
            Assert.AreEqual(750, config.FrameCount(1500));
            Assert.AreEqual(100, DemoFrameConfigV3.Parse("/data/x", 25, 960, 540, 100).FrameCount(1500));
        }

        [TestCase(30)]
        [TestCase(0)]
        [TestCase(100)]
        public void AFpsThatDoesNotDivideTheTwentyMillisecondFrameIsRefused(int fps)
        {
            Assert.Throws<ArgumentException>(() => DemoFrameConfigV3.Parse("/data/x", fps, 960, 540, 1500));
        }

        [Test]
        public void ARelativeDirectoryAndAnOversizeFrameAreRefused()
        {
            Assert.Throws<ArgumentException>(() => DemoFrameConfigV3.Parse("rel/dir", 25, 960, 540, 1500));
            Assert.Throws<ArgumentException>(() => DemoFrameConfigV3.Parse("/data/x", 25, 4000, 540, 1500));
        }

        private static Vector3 ToCamera(Pose camera, Vector3 world)
        {
            return Quaternion.Inverse(camera.rotation) * (world - camera.position);
        }

        [Test]
        public void TheFitKeepsEveryCornerOfTheBoundsInFrame()
        {
            var bounds = new Bounds(new Vector3(1f, 0.8f, 2f), new Vector3(1.4f, 1.6f, 0.9f));
            Pose camera = DemoFramingV3.Fit(bounds, 40f, 16f / 9f);
            float tanV = Mathf.Tan(20f * Mathf.Deg2Rad);
            float tanH = tanV * 16f / 9f;
            for (int corner = 0; corner < 8; corner++)
            {
                Vector3 offset = new Vector3(
                    (corner & 1) == 0 ? -1f : 1f,
                    (corner & 2) == 0 ? -1f : 1f,
                    (corner & 4) == 0 ? -1f : 1f);
                Vector3 point = bounds.center + Vector3.Scale(bounds.extents, offset);
                Vector3 view = ToCamera(camera, point);
                Assert.Greater(view.z, 0.1f, "corner behind the camera");
                Assert.LessOrEqual(Mathf.Abs(view.x) / view.z, tanH, "corner outside the frame horizontally");
                Assert.LessOrEqual(Mathf.Abs(view.y) / view.z, tanV, "corner outside the frame vertically");
            }
        }

        [Test]
        public void TheFollowDistanceScalesWithTheSubjectAndHasAFloor()
        {
            Assert.AreEqual(6f, DemoFramingV3.FollowDistance(0.4f), 1e-5f);
            Assert.AreEqual(5f * 4.5f, DemoFramingV3.FollowDistance(4.5f), 1e-5f);
        }

        [Test]
        public void TheFollowCameraLooksAtTheSubjectFromAboveAndBehindAndIgnoresItsBob()
        {
            var subject = new Bounds(new Vector3(0f, 0.9f, 3f), new Vector3(0.5f, 1.8f, 0.4f));
            Pose start = DemoFramingV3.Follow(subject, 0.9f);
            var moved = new Bounds(new Vector3(0f, 0.95f, 8f), subject.size);   // 5 m on and 5 cm of gait bob
            Pose later = DemoFramingV3.Follow(moved, 0.9f);
            Assert.AreEqual(start.position.y, later.position.y, 1e-5f, "the camera height must not follow the bob");
            Assert.AreEqual(5f, later.position.z - start.position.z, 1e-4f);
            Vector3 view = ToCamera(start, subject.center);
            Assert.Greater(view.z, 1f);
            Assert.Less(Mathf.Abs(view.x) / view.z, 0.5f, "the subject is near the middle of the frame");
        }
    }
}
