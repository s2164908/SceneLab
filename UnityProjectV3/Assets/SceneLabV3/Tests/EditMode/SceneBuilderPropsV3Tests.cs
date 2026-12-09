using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Episode;
using SceneLab.V3.Spec;
using SceneLab.V3.Vehicle;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class SceneBuilderPropsV3Tests
    {
        [Test]
        public void NonActorBodiesBecomePositionedPhysicalProps()
        {
            const string scene =
                "{\"actors\":[{\"actor_id\":\"ball\",\"actor_kind\":\"ball\"," +
                "\"capability\":{\"actions\":[\"drop\"]},\"controller\":\"drop_v1\"," +
                "\"pose\":{\"position\":{\"x\":-2,\"y\":0.05,\"z\":0},\"yaw_deg\":0}}]," +
                "\"bodies\":[" +
                "{\"body_id\":\"ball\",\"body_kind\":\"dynamic\",\"mass_kg\":0.72," +
                "\"colliders\":[{\"kind\":\"sphere\",\"size_m\":[0.1,0.1,0.1]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}," +
                "{\"body_id\":\"crate\",\"body_kind\":\"dynamic\",\"mass_kg\":2," +
                "\"pose\":{\"position\":{\"x\":2,\"y\":0.3,\"z\":1},\"yaw_deg\":30}," +
                "\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.6,0.6,0.6]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}]," +
                "\"capability\":1,\"materials\":{\"wood\":{\"material_id\":\"wood\"," +
                "\"dynamic_friction\":0.6,\"static_friction\":0.7,\"bounciness\":0}}," +
                "\"part_collisions\":[{\"body_id\":\"crate\",\"part_id\":\"crate\"," +
                "\"material_id\":\"wood\",\"detection\":\"ContinuousDynamic\"," +
                "\"provides_contacts\":true}]," +
                "\"part_materials\":[{\"body_id\":\"crate\",\"part_id\":\"crate\"," +
                "\"material_id\":\"wood\",\"mass_kg\":2}]," +
                "\"scene_id\":\"props\",\"schema_version\":\"3.0\",\"task_id\":\"props-task\"}";
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(
                new UTF8Encoding(false).GetBytes(scene));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(dto, null);
            try
            {
                Transform crate = result.Root.transform.Find("Props/prop:crate");
                Assert.IsNotNull(crate);
                Assert.That(crate.localPosition.x, Is.EqualTo(2f).Within(1e-6f));
                Assert.That(crate.localPosition.z, Is.EqualTo(1f).Within(1e-6f));
                Assert.That(crate.localEulerAngles.y, Is.EqualTo(30f).Within(1e-4f));
                Rigidbody body = crate.GetComponent<Rigidbody>();
                Assert.IsFalse(body.isKinematic);
                Assert.That(body.mass, Is.EqualTo(2f).Within(1e-6f));
                ContactPartV3 part = crate.GetComponent<ContactPartV3>();
                Assert.AreEqual("crate", part.actor_id);
                Assert.AreEqual("crate", part.part_id);
                Assert.AreEqual("wood", part.material_id);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        private static string BallScene(int capability)
        {
            return
                "{\"actors\":[{\"actor_id\":\"ball\",\"actor_kind\":\"ball\"," +
                "\"capability\":{\"actions\":[\"drop\"]},\"controller\":\"drop_v1\"," +
                "\"pose\":{\"position\":{\"x\":0,\"y\":1.05,\"z\":0},\"yaw_deg\":0}}]," +
                "\"bodies\":[{\"body_id\":\"ball\",\"body_kind\":\"dynamic\",\"mass_kg\":0.72," +
                "\"colliders\":[{\"kind\":\"sphere\",\"size_m\":[0.1,0.1,0.1]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}]," +
                "\"capability\":" + capability + ",\"materials\":{}," +
                "\"scene_id\":\"ball\",\"schema_version\":\"3.0\",\"task_id\":\"ball-task\"}";
        }

        [Test]
        public void TheCapabilityOneBallIsHeldUntilTheEpisodeStartsAndThenReleased()
        {
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(
                new UTF8Encoding(false).GetBytes(BallScene(1)));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(dto, null);
            try
            {
                HeldUntilEpisodeV3 held = result.Root.GetComponentInChildren<HeldUntilEpisodeV3>(true);
                Assert.IsNotNull(held, "the drop ball carries the hold");
                Rigidbody body = held.GetComponent<Rigidbody>();
                Assert.IsTrue(body.isKinematic, "held through the pre-roll");
                Assert.IsTrue(held.Held);
                float height = body.position.y;
                held.ReleaseVelocity = new Vector3(0.01f, 0f, 0f);
                held.Release();
                Assert.IsFalse(body.isKinematic, "dynamic from t = 0");
                Assert.IsFalse(held.Held);
                Assert.That(body.linearVelocity.x, Is.EqualTo(0.01f).Within(1e-6f));
                Assert.That(body.position.y, Is.EqualTo(height).Within(1e-6f), "released where it was held");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void TheBuildManifestListsEachColliderWithItsMaterialAndAUniqueKey()
        {
            const string scene =
                "{\"actors\":[],\"bodies\":[{\"body_id\":\"crate\",\"body_kind\":\"dynamic\"," +
                "\"mass_kg\":2,\"pose\":{\"position\":{\"x\":2,\"y\":0.3,\"z\":1},\"yaw_deg\":0}," +
                "\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.6,0.6,0.6]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}]," +
                "\"capability\":1,\"materials\":{\"wood\":{\"material_id\":\"wood\"," +
                "\"dynamic_friction\":0.6,\"static_friction\":0.7,\"bounciness\":0.1," +
                "\"friction_combine\":\"maximum\",\"bounce_combine\":\"minimum\"}}," +
                "\"part_collisions\":[{\"body_id\":\"crate\",\"part_id\":\"crate\"," +
                "\"material_id\":\"wood\",\"detection\":\"Discrete\",\"provides_contacts\":true}]," +
                "\"part_materials\":[{\"body_id\":\"crate\",\"part_id\":\"crate\"," +
                "\"material_id\":\"wood\",\"mass_kg\":2}]," +
                "\"scene_id\":\"parts\",\"schema_version\":\"3.0\",\"task_id\":\"parts-task\"}";
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(
                new UTF8Encoding(false).GetBytes(scene));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(dto, null);
            try
            {
                JsonValue built = result.Bodies.Find(
                    body => body.TryGet("id", out JsonValue id) && id.AsString == "crate");
                Assert.IsNotNull(built);
                Assert.IsTrue(built.TryGet("parts", out JsonValue parts));
                Assert.AreEqual(1, parts.Items.Count);
                JsonValue part = parts.Items[0];
                Assert.IsTrue(part.TryGet("part_id", out JsonValue partId));
                Assert.AreEqual("crate", partId.AsString);
                Assert.IsTrue(part.TryGet("part_attributed", out JsonValue attributed));
                Assert.IsTrue(attributed.AsBool);
                Assert.IsTrue(part.TryGet("collider_index", out JsonValue index));
                Assert.AreEqual(0.0, index.AsDouble, 1e-9);
                Assert.IsTrue(part.TryGet("collider_path", out JsonValue path));
                Assert.IsFalse(string.IsNullOrEmpty(path.AsString));
                Assert.IsTrue(part.TryGet("material_id", out JsonValue label));
                Assert.AreEqual("wood", label.AsString);
                Assert.IsTrue(part.TryGet("physic_material", out JsonValue physic));
                Assert.IsTrue(physic.TryGet("dynamic_friction", out JsonValue dynamicFriction));
                Assert.AreEqual(0.6, dynamicFriction.AsDouble, 1e-6);
                Assert.IsTrue(physic.TryGet("static_friction", out JsonValue staticFriction));
                Assert.AreEqual(0.7, staticFriction.AsDouble, 1e-6);
                Assert.IsTrue(physic.TryGet("bounciness", out JsonValue bounciness));
                Assert.AreEqual(0.1, bounciness.AsDouble, 1e-6);
                Assert.IsTrue(physic.TryGet("friction_combine", out JsonValue frictionCombine));
                Assert.AreEqual("maximum", frictionCombine.AsString);
                Assert.IsTrue(physic.TryGet("bounce_combine", out JsonValue bounceCombine));
                Assert.AreEqual("minimum", bounceCombine.AsString);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void AColliderWithNoContactPartIsNamedByItsTransformAndMarkedUnattributed()
        {
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(
                new UTF8Encoding(false).GetBytes(
                    "{\"capability\":3,\"scene_id\":\"h\",\"schema_version\":\"3.0\"," +
                    "\"ground\":[{\"ground_id\":\"ground\",\"kind\":\"box\",\"size_m\":[80,0.1,80]}]," +
                    "\"task_id\":\"h-task\",\"hazards\":[{\"kind\":\"hurdle\"," +
                    "\"position\":{\"x\":0,\"z\":12},\"width_m\":1.2,\"height_m\":0.25,\"depth_m\":0.3}]}"));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(dto, null);
            try
            {
                bool found = false;
                foreach (JsonValue body in result.Bodies)
                {
                    if (!body.TryGet("parts", out JsonValue parts))
                    {
                        continue;
                    }
                    foreach (JsonValue part in parts.Items)
                    {
                        part.TryGet("part_attributed", out JsonValue attributed);
                        part.TryGet("part_id", out JsonValue partId);
                        if (attributed != null && !attributed.AsBool)
                        {
                            Assert.IsFalse(string.IsNullOrEmpty(partId.AsString), "named by its transform");
                            found = true;
                        }
                    }
                }
                Assert.IsTrue(found, "the hurdle box has no ContactPartV3");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ABallOfAnotherCapabilityIsNotHeld()
        {
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(
                new UTF8Encoding(false).GetBytes(BallScene(3)));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(dto, null);
            try
            {
                Assert.IsNull(result.Root.GetComponentInChildren<HeldUntilEpisodeV3>(true));
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ADeclaredCapsuleBodyBecomesACapsuleLyingAlongItsAxis()
        {
            const string scene =
                "{\"actors\":[],\"bodies\":[{\"body_id\":\"pipe\",\"body_kind\":\"dynamic\"," +
                "\"mass_kg\":3,\"pose\":{\"position\":{\"x\":1,\"y\":0.06,\"z\":2},\"yaw_deg\":0}," +
                "\"colliders\":[{\"kind\":\"capsule\",\"size_m\":[0.12,0.12,1.0]," +
                "\"radius_m\":0.06,\"length_m\":1.0,\"axis\":\"z\"," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}]," +
                "\"capability\":1,\"materials\":{\"steel\":{\"material_id\":\"steel\"," +
                "\"dynamic_friction\":0.5,\"static_friction\":0.6,\"bounciness\":0}}," +
                "\"part_collisions\":[{\"body_id\":\"pipe\",\"part_id\":\"body\"," +
                "\"material_id\":\"steel\",\"detection\":\"Discrete\",\"provides_contacts\":true}]," +
                "\"part_materials\":[{\"body_id\":\"pipe\",\"part_id\":\"body\"," +
                "\"material_id\":\"steel\",\"mass_kg\":3}]," +
                "\"scene_id\":\"pipe\",\"schema_version\":\"3.0\",\"task_id\":\"pipe-task\"}";
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(
                new UTF8Encoding(false).GetBytes(scene));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(dto, null);
            try
            {
                Transform pipe = result.Root.transform.Find("Props/prop:pipe");
                Assert.IsNotNull(pipe);
                CapsuleCollider capsule = pipe.GetComponent<CapsuleCollider>();
                Assert.IsNotNull(capsule);
                // The world-space extent along z is the declared length; across it, the diameter.
                Bounds bounds = capsule.bounds;
                Assert.That(bounds.size.z, Is.EqualTo(1.0f).Within(1e-3f));
                Assert.That(bounds.size.x, Is.EqualTo(0.12f).Within(1e-3f));
                Assert.That(bounds.size.y, Is.EqualTo(0.12f).Within(1e-3f));
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ObstructionHazardReusesItsTypedPropInsteadOfDuplicatingIt()
        {
            const string scene =
                "{\"actors\":[],\"bodies\":[{\"body_id\":\"obstruction\"," +
                "\"body_kind\":\"static\",\"mass_kg\":50," +
                "\"pose\":{\"position\":{\"x\":0,\"y\":0.5,\"z\":8},\"yaw_deg\":0}," +
                "\"colliders\":[{\"kind\":\"box\",\"size_m\":[1.8,1,1.2]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}]," +
                "\"capability\":9,\"materials\":{\"wood\":{\"material_id\":\"wood\"," +
                "\"dynamic_friction\":0.55,\"static_friction\":0.7,\"bounciness\":0}}," +
                "\"part_collisions\":[{\"body_id\":\"obstruction\"," +
                "\"part_id\":\"body\",\"material_id\":\"wood\"," +
                "\"detection\":\"Discrete\",\"provides_contacts\":true}]," +
                "\"part_materials\":[{\"body_id\":\"obstruction\",\"part_id\":\"body\"," +
                "\"material_id\":\"wood\",\"mass_kg\":50}]," +
                "\"hazards\":[{\"kind\":\"obstruction\",\"object_id\":\"obstruction\"," +
                "\"collision_enabled\":true}],\"scene_id\":\"obstruction\",\"schema_version\":\"3.0\"," +
                "\"task_id\":\"obstruction-task\"}";
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(
                new UTF8Encoding(false).GetBytes(scene));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(dto, null);
            try
            {
                Transform prop = result.Root.transform.Find("Props/prop:obstruction");
                Assert.IsNotNull(prop);
                Assert.IsNotNull(prop.GetComponent<SceneLab.V3.Hazards.ObstructionMarkerV3>());
                Assert.IsNull(result.Root.transform.Find("Hazards/obstruction:hazard_0"));
                Assert.That(
                    prop.GetComponentsInChildren<Collider>(true).Length,
                    Is.EqualTo(1));
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void CarUsesTheCompiledCommandSpeedInsteadOfItsCapabilityMaximum()
        {
            const string scene =
                "{\"actors\":[{\"actor_id\":\"car\",\"actor_kind\":\"car\"," +
                "\"capability\":{\"actions\":[\"drive\",\"brake\"]," +
                "\"min_speed_m_s\":0,\"max_speed_m_s\":12},\"controller\":\"vehicle\"}]," +
                "\"bodies\":[{\"body_id\":\"car\",\"body_kind\":\"dynamic\",\"mass_kg\":1350," +
                "\"colliders\":[{\"kind\":\"box\",\"size_m\":[1.8,1.4,4.2]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}]," +
                "\"capability\":8,\"materials\":{\"aluminium\":{" +
                "\"material_id\":\"aluminium\",\"dynamic_friction\":0.45," +
                "\"static_friction\":0.6,\"bounciness\":0}}," +
                "\"part_collisions\":[{\"body_id\":\"car\",\"part_id\":\"chassis\"," +
                "\"material_id\":\"aluminium\",\"detection\":\"ContinuousDynamic\"," +
                "\"provides_contacts\":true}]," +
                "\"part_materials\":[{\"body_id\":\"car\",\"part_id\":\"chassis\"," +
                "\"material_id\":\"aluminium\",\"mass_kg\":1350}]," +
                "\"scene_id\":\"car-command\",\"schema_version\":\"3.0\"," +
                "\"task_id\":\"car-command-task\"}";
            const string goal = "{\"command\":{\"kind\":\"straight\",\"speed_m_s\":8}}";
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(
                new UTF8Encoding(false).GetBytes(scene));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(
                dto,
                null,
                JsonValue.ParseUtf8(new UTF8Encoding(false).GetBytes(goal)));
            try
            {
                CarControllerV3 car = result.Root.GetComponentInChildren<CarControllerV3>(true);
                Assert.IsNotNull(car);
                Assert.That(car.commandedSpeedMps, Is.EqualTo(8f).Within(1e-6f));
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }
    }
}
