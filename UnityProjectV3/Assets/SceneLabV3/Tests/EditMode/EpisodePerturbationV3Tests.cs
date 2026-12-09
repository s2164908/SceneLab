using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V3.Episode;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class EpisodePerturbationV3Tests
    {
        private const string Profile =
            "{\"schema_version\":\"stage31-perturbations/v1\",\"capabilities\":{\"3\":{" +
            "\"actor_lateral_m\":0.05,\"actor_along_m\":0.04,\"actor_yaw_deg\":2.0," +
            "\"prop_lateral_m\":0.01,\"prop_along_m\":0.01,\"prop_yaw_deg\":1.0," +
            "\"fixture_lateral_m\":0.0,\"fixture_along_m\":0.0,\"fixture_yaw_deg\":0.0," +
            "\"ball_lateral_m\":0.005," +
            "\"start_delay_s\":0.2,\"release_height_m\":0.02,\"release_speed_mps\":0.05}}}";

        private static PerturbationProfileV3 LoadProfile()
        {
            return PerturbationProfileV3.Parse(Encoding.UTF8.GetBytes(Profile), 3);
        }

        [Test]
        public void SameSeedAppliesTheSameBoundedPerturbation()
        {
            GameObject first = Scene("humanoid", "ball_0");
            GameObject second = Scene("humanoid", "ball_0");
            try
            {
                var left = EpisodePerturbationV3.Apply(first, 11, LoadProfile());
                var right = EpisodePerturbationV3.Apply(second, 11, LoadProfile());
                CollectionAssert.AreEqual(
                    left.Receipt.ToCanonicalBytes(),
                    right.Receipt.ToCanonicalBytes());
                Assert.AreEqual(left.ExtraPreRollFrames, right.ExtraPreRollFrames);
                Transform actor = first.transform.Find("humanoid");
                Assert.That(
                    Mathf.Abs(Mathf.DeltaAngle(0f, actor.eulerAngles.y)),
                    Is.LessThanOrEqualTo(2.0f + 1e-3f));
                Assert.That(Mathf.Abs(actor.position.x), Is.LessThanOrEqualTo(0.05f + 1e-5f));
                Assert.That(Mathf.Abs(actor.position.z), Is.LessThanOrEqualTo(0.04f + 1e-5f));
                Assert.That(left.ExtraPreRollFrames, Is.InRange(0, 10));
            }
            finally
            {
                Object.DestroyImmediate(first);
                Object.DestroyImmediate(second);
            }
        }

        [Test]
        public void DifferentSeedsGiveDifferentAppliedPerturbations()
        {
            GameObject first = Scene("humanoid", "ball_0");
            GameObject second = Scene("humanoid", "ball_0");
            try
            {
                var left = EpisodePerturbationV3.Apply(first, 11, LoadProfile());
                var right = EpisodePerturbationV3.Apply(second, 22, LoadProfile());
                CollectionAssert.AreNotEqual(
                    left.Receipt.ToCanonicalBytes(),
                    right.Receipt.ToCanonicalBytes());
                Assert.AreNotEqual(
                    first.transform.Find("humanoid").position,
                    second.transform.Find("humanoid").position);
            }
            finally
            {
                Object.DestroyImmediate(first);
                Object.DestroyImmediate(second);
            }
        }

        [Test]
        public void AnEntitysDrawDoesNotDependOnTheOtherEntitiesInTheScene()
        {
            GameObject alone = Scene("humanoid");
            GameObject crowded = Scene("humanoid", "ball_0", "zebra");
            try
            {
                EpisodePerturbationV3.Apply(alone, 11, LoadProfile());
                EpisodePerturbationV3.Apply(crowded, 11, LoadProfile());
                Assert.AreEqual(
                    alone.transform.Find("humanoid").position,
                    crowded.transform.Find("humanoid").position);
            }
            finally
            {
                Object.DestroyImmediate(alone);
                Object.DestroyImmediate(crowded);
            }
        }

        [Test]
        public void TheReceiptCarriesTheProfileHashAndASphereGetsReleaseJitter()
        {
            GameObject scene = Scene("ball_0");
            try
            {
                var applied = EpisodePerturbationV3.Apply(scene, 11, LoadProfile());
                Assert.IsTrue(applied.Receipt.TryGet("profile_sha256", out JsonValue hash));
                Assert.AreEqual(64, hash.AsString.Length);
                Assert.AreEqual(LoadProfile().profileSha256, hash.AsString);
                applied.Receipt.TryGet("entities", out JsonValue entities);
                entities.TryGet("ball_0", out JsonValue row);
                Assert.IsTrue(row.TryGet("release_height_m", out JsonValue height));
                Assert.That(System.Math.Abs(height.AsDouble), Is.LessThanOrEqualTo(0.02 + 1e-9));
                Assert.IsTrue(row.TryGet("release_velocity_m_s", out _));
            }
            finally
            {
                Object.DestroyImmediate(scene);
            }
        }

        [Test]
        public void AProfileWithoutTheCapabilityIsRefused()
        {
            Assert.Throws<System.IO.InvalidDataException>(
                () => PerturbationProfileV3.Parse(Encoding.UTF8.GetBytes(Profile), 8));
        }

        // A root with one actor entity per name: a sphere with a Rigidbody for a name starting with
        // "ball", a capsule with a Rigidbody otherwise.
        private static GameObject Scene(params string[] names)
        {
            var root = new GameObject("SceneLabRoot");
            foreach (string name in names)
            {
                GameObject actor = GameObject.CreatePrimitive(
                    name.StartsWith("ball") ? PrimitiveType.Sphere : PrimitiveType.Capsule);
                actor.name = name;
                actor.transform.SetParent(root.transform, false);
                actor.AddComponent<Rigidbody>();
                SceneEntity entity = actor.AddComponent<SceneEntity>();
                entity.collection = "actors";
                entity.entityId = name;
                entity.role = "dynamic_actor";
            }
            return root;
        }
    }
}
