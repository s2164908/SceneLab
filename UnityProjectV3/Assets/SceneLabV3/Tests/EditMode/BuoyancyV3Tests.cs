using NUnit.Framework;
using SceneLab.V3.Water;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class BuoyancyV3Tests
    {
        [Test]
        public void APositiveBuoyantObjectSettlesAtItsPredictedFraction()
        {
            var root = new GameObject("buoyancy-edit");
            try
            {
                root.AddComponent<BoxCollider>().size = Vector3.one;
                Rigidbody body = root.AddComponent<Rigidbody>();
                body.mass = 500f;

                float fraction = BuoyancyV3.PredictedSubmergedFraction(body, 1000f);

                Assert.That(fraction, Is.EqualTo(0.5f).Within(1e-5f));
            }
            finally
            {
                Object.DestroyImmediate(root);
            }
        }

        [Test]
        public void ADensePayloadCanSink()
        {
            var root = new GameObject("buoyancy-dense");
            try
            {
                root.AddComponent<BoxCollider>().size = Vector3.one;
                Rigidbody body = root.AddComponent<Rigidbody>();
                body.mass = 1250f;

                float fraction = BuoyancyV3.PredictedSubmergedFraction(body, 1000f);

                Assert.That(fraction, Is.EqualTo(1f).Within(1e-5f));
            }
            finally
            {
                Object.DestroyImmediate(root);
            }
        }

        [Test]
        public void CompoundColliderVolumeIncludesEveryEnabledPart()
        {
            var root = new GameObject("buoyancy-compound");
            try
            {
                root.AddComponent<BoxCollider>().size = new Vector3(0.5f, 0.4f, 0.7f);
                Rigidbody body = root.AddComponent<Rigidbody>();
                var arm = new GameObject("arm");
                arm.transform.SetParent(root.transform, false);
                arm.AddComponent<BoxCollider>().size = new Vector3(0.1f, 0.1f, 0.5f);
                var trigger = new GameObject("trigger");
                trigger.transform.SetParent(root.transform, false);
                BoxCollider ignored = trigger.AddComponent<BoxCollider>();
                ignored.size = Vector3.one * 4f;
                ignored.isTrigger = true;

                Assert.That(
                    BuoyancyV3.TotalVolumeM3(body),
                    Is.EqualTo(0.14f + 0.005f).Within(1e-5f));
                body.mass = 72.5f;
                Assert.That(
                    BuoyancyV3.PredictedSubmergedFraction(body, 1000f),
                    Is.EqualTo(0.5f).Within(1e-5f));
            }
            finally
            {
                Object.DestroyImmediate(root);
            }
        }

        [Test]
        public void WaterBoundaryDistanceIsZeroInsideAndPositiveOutside()
        {
            Vector2[] lake =
            {
                new Vector2(-2f, 5f),
                new Vector2(2f, 5f),
                new Vector2(2f, 10f),
                new Vector2(-2f, 10f),
            };

            Assert.That(
                WaterEntryControllerV3.PolygonBoundaryDistance(new Vector2(0f, 7f), lake),
                Is.EqualTo(0f));
            Assert.That(
                WaterEntryControllerV3.PolygonBoundaryDistance(new Vector2(0f, 3f), lake),
                Is.EqualTo(2f).Within(1e-5f));
            Assert.That(
                WaterEntryControllerV3.PolygonInteriorDepth(new Vector2(0f, 7f), lake),
                Is.EqualTo(2f).Within(1e-5f));
        }
    }
}
