using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V3.Arm;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Spec;
using SceneLab.V3.Water;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class BuoyancyWiringV3Tests
    {
        [Test]
        public void DeclaredBuoyancyIsAttachedToItsActorAndBuiltWater()
        {
            const string scene =
                "{\"actors\":[{\"actor_id\":\"jackal_0\",\"actor_kind\":\"jackal\"," +
                "\"capability\":{\"actions\":[\"drive\"]},\"controller\":\"refuse_water_v1\"}]," +
                "\"bodies\":[{\"body_id\":\"jackal_0\",\"body_kind\":\"dynamic\"," +
                "\"mass_kg\":20,\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.5,0.4,0.7]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}]," +
                "\"buoyancy\":{\"enabled\":true,\"actor_id\":\"jackal_0\"," +
                "\"fluid_density_kg_m3\":1000,\"linear_drag\":12,\"angular_drag\":8," +
                "\"predicted_equilibrium_submerged_fraction\":0.5}," +
                "\"capability\":7,\"hazards\":[{\"kind\":\"water\",\"depth_m\":2," +
                "\"polygon\":[{\"x\":3,\"z\":-3},{\"x\":9,\"z\":-3},{\"x\":9,\"z\":3}," +
                "{\"x\":3,\"z\":3}]}],\"scene_id\":\"water-wire\"," +
                "\"schema_version\":\"3.0\",\"safety_policy\":{\"forced_entry_allowed\":true}," +
                "\"task_id\":\"water-wire-task\"}";
            SceneSpecV3Dto dto = SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(scene));
            SceneBuildResultV3 result = SceneBuilderV3.Construct(dto, null);
            try
            {
                Transform actor = result.Root.transform.Find(
                    SceneNames.RobotsGroup + "/" + SceneNames.Robot("jackal_0"));
                Assert.IsNotNull(actor);
                BuoyancyV3 buoyancy = actor.GetComponent<BuoyancyV3>();
                Assert.IsNotNull(buoyancy);
                Assert.IsTrue(buoyancy.forcedEntry);
                Assert.That(buoyancy.fluidDensityKgM3, Is.EqualTo(1000f));
                Assert.That(buoyancy.linearDrag, Is.EqualTo(12f));
                // The prediction is made from the as-built colliders and mass; the scene's own claim
                // (0.5) is only recorded. The wheeled Jackal's mass is every link's, its volume the
                // chassis box.
                JackalRigV3 rig = actor.GetComponent<JackalRigV3>();
                float expected;
                if (rig != null)
                {
                    float mass = 0f;
                    foreach (ArticulationBody link in
                             actor.GetComponentsInChildren<ArticulationBody>(true))
                    {
                        if (link.useGravity)
                        {
                            mass += link.mass;
                        }
                    }
                    // Displaced volume: every collider that can enter the water, summed.
                    expected = Mathf.Clamp01(
                        mass / (1000f * BuoyancyV3.TotalVolumeM3(
                            actor.GetComponentInChildren<ArticulationBody>(true))));
                }
                else
                {
                    expected = BuoyancyV3.PredictedSubmergedFraction(
                        actor.GetComponent<Rigidbody>(),
                        1000f);
                }
                Assert.That(
                    buoyancy.predictedEquilibriumSubmergedFraction,
                    Is.EqualTo(expected).Within(1e-6f));
                Assert.That(
                    System.Math.Abs(buoyancy.predictedEquilibriumSubmergedFraction - 0.5f),
                    Is.GreaterThan(0.05f));
                JsonValue built = result.Bodies.Find(
                    body => body.TryGet("id", out JsonValue id) && id.AsString == "jackal_0");
                Assert.IsNotNull(built);
                Assert.That(
                    built.TryGet("buoyancy_claimed_fraction", out JsonValue claimed) &&
                    System.Math.Abs(claimed.AsDouble - 0.5) < 1e-6);
                Assert.That(
                    built.TryGet("buoyancy_predicted_fraction", out JsonValue recorded) &&
                    System.Math.Abs(recorded.AsDouble - expected) < 1e-5);
                Assert.That(
                    built.TryGet("buoyancy_volume_m3", out JsonValue volume) &&
                    volume.AsDouble > 0.0);
                Assert.IsNotNull(buoyancy.water);
                Assert.IsNull(buoyancy.water.GetComponent<Collider>());
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ACarriedPayloadIsDeadMassOnTheChassisAndSinksTheJackal()
        {
            string scene = SceneWith(15.5);
            SceneBuildResultV3 result = SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(scene)),
                null);
            try
            {
                Transform actor = result.Root.transform.Find(
                    SceneNames.RobotsGroup + "/" + SceneNames.Robot("jackal_0"));
                Assert.IsNotNull(actor);
                BuoyancyV3 buoyancy = actor.GetComponent<BuoyancyV3>();
                Assert.IsNotNull(buoyancy);
                JsonValue built = result.Bodies.Find(
                    body => body.TryGet("id", out JsonValue id) && id.AsString == "jackal_0");
                Assert.IsNotNull(built);
                Assert.IsTrue(built.TryGet("carried_payload_kg", out JsonValue payload));
                Assert.AreEqual(15.5, payload.AsDouble, 1e-6);
                // Dead mass: an explicit record with no collider and no displaced volume.
                Assert.IsTrue(built.TryGet("carried_payload", out JsonValue record));
                Assert.IsTrue(record.TryGet("mass_kg", out JsonValue recordMass));
                Assert.AreEqual(15.5, recordMass.AsDouble, 1e-6);
                Assert.IsTrue(record.TryGet("volume_m3", out JsonValue recordVolume));
                Assert.AreEqual(0.0, recordVolume.AsDouble, 1e-12);
                Assert.IsTrue(record.TryGet("collider", out JsonValue recordCollider));
                Assert.AreEqual(JsonKind.Null, recordCollider.Kind);
                Assert.IsTrue(record.TryGet("attached_link", out JsonValue link));
                Assert.IsFalse(string.IsNullOrEmpty(link.AsString));
                Assert.IsTrue(built.TryGet("mass_kg", out JsonValue mass));
                Assert.IsTrue(built.TryGet("buoyancy_volume_m3", out JsonValue volume));
                // Heavier than the water its colliders can displace: predicted to sink.
                Assert.Greater(buoyancy.GravityMassKg() / (1000.0 * volume.AsDouble), 1.0);
                Assert.AreEqual(1f, buoyancy.predictedEquilibriumSubmergedFraction, 1e-6f);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        private static string SceneWith(double carriedPayloadKg)
        {
            return
                "{\"actors\":[{\"actor_id\":\"jackal_0\",\"actor_kind\":\"jackal\"," +
                "\"capability\":{\"actions\":[\"drive\"]},\"controller\":\"refuse_water_v1\"," +
                "\"carried_payload_kg\":" + carriedPayloadKg.ToString(
                    System.Globalization.CultureInfo.InvariantCulture) + "}]," +
                "\"bodies\":[{\"body_id\":\"jackal_0\",\"body_kind\":\"dynamic\"," +
                "\"mass_kg\":20,\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.5,0.4,0.7]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}]," +
                "\"buoyancy\":{\"enabled\":true,\"actor_id\":\"jackal_0\"," +
                "\"fluid_density_kg_m3\":1000,\"linear_drag\":12,\"angular_drag\":8," +
                "\"predicted_equilibrium_submerged_fraction\":0.5}," +
                "\"capability\":7,\"hazards\":[{\"kind\":\"water\",\"depth_m\":2," +
                "\"polygon\":[{\"x\":3,\"z\":-3},{\"x\":9,\"z\":-3},{\"x\":9,\"z\":3}," +
                "{\"x\":3,\"z\":3}]}],\"scene_id\":\"water-wire\"," +
                "\"schema_version\":\"3.0\",\"safety_policy\":{\"forced_entry_allowed\":true}," +
                "\"task_id\":\"water-wire-task\"}";
        }
    }
}
