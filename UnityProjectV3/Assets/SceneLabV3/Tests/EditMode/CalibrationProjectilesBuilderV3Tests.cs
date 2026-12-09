// DEC-82 class D: job.calibration_projectiles turns dynamic scene bodies into free, held-then-launched boxes.

using System;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Episode;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class CalibrationProjectilesBuilderV3Tests
    {
        private GameObject _root;

        [TearDown]
        public void TearDown()
        {
            if (_root != null)
            {
                UnityEngine.Object.DestroyImmediate(_root);
            }
        }

        private GameObject Box(string id)
        {
            _root = new GameObject("projectile-root");
            var box = new GameObject("box");
            box.transform.SetParent(_root.transform, false);
            box.AddComponent<SceneEntity>().entityId = id;
            box.AddComponent<BoxCollider>();
            box.AddComponent<Rigidbody>();
            box.AddComponent<RuntimePhysicsSettingsV3>();
            return box;
        }

        private static JsonValue Job(string purpose, string bodyId, string velocity = "[0.5,0,0]")
        {
            return JsonValue.Parse(
                "{\"purpose\":\"" + purpose + "\",\"calibration_projectiles\":" +
                "[{\"body_id\":\"" + bodyId + "\",\"velocity_m_s\":" + velocity + "}]}");
        }

        [Test]
        public void AProjectileIsAHeldFreeBodyWithTheLaunchVelocityAndNoSleep()
        {
            GameObject box = Box("cal_box");
            CalibrationProjectilesBuilderV3.Attach(_root, Job("calibration", "cal_box"));
            var body = box.GetComponent<Rigidbody>();
            Assert.IsFalse(body.useGravity, "a free body between the release and the impact");
            Assert.IsTrue(body.isKinematic, "held through the pre-roll");
            var held = box.GetComponent<HeldUntilEpisodeV3>();
            Assert.IsNotNull(held);
            Assert.AreEqual(new Vector3(0.5f, 0f, 0f), held.calibrationVelocity);
            Assert.AreEqual(0f, box.GetComponent<RuntimePhysicsSettingsV3>().sleepThreshold);
        }

        [Test]
        public void AJobThatIsNotACalibrationJobIsRefused()
        {
            Box("cal_box");
            Assert.Throws<InvalidOperationException>(
                () => CalibrationProjectilesBuilderV3.Attach(_root, Job("hazard", "cal_box")));
        }

        [Test]
        public void AnUnknownBodyOrAMissingVelocityIsRefused()
        {
            Box("cal_box");
            Assert.Throws<InvalidOperationException>(
                () => CalibrationProjectilesBuilderV3.Attach(_root, Job("calibration", "nope")));
            Assert.Throws<InvalidOperationException>(
                () => CalibrationProjectilesBuilderV3.Attach(_root, Job("calibration", "cal_box", "[1,2]")));
        }

        [Test]
        public void ATaskWithoutTheKeyIsUntouched()
        {
            GameObject box = Box("cal_box");
            CalibrationProjectilesBuilderV3.Attach(_root, JsonValue.Parse("{\"purpose\":\"hazard\"}"));
            Assert.IsTrue(box.GetComponent<Rigidbody>().useGravity);
            Assert.IsNull(box.GetComponent<HeldUntilEpisodeV3>());
        }
    }
}
