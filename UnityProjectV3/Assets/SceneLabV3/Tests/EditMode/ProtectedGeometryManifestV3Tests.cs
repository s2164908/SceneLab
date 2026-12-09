using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Episode;
using SceneLab.V3.Spec;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    // Plan section 2, "zero contact", is checked twice: every collider has providesContacts set
    // (these tests, for the car and the protected pedestrian) and a geometric overlap check runs on
    // the poses (the verifier, from the "parts" rows asserted here).
    public sealed class ProtectedGeometryManifestV3Tests
    {
        private static SceneBuildResultV3 BuildStreet()
        {
            return SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(
                    new UTF8Encoding(false).GetBytes(StreetDressingV3Tests.PedestrianScene(-4f, 4f))),
                null);
        }

        private static JsonValue BodyRow(SceneBuildResultV3 result, string id)
        {
            foreach (JsonValue body in result.Bodies)
            {
                if (body.TryGet("id", out JsonValue builtId) && builtId.AsString == id)
                {
                    return body;
                }
            }

            Assert.Fail("no manifest row for " + id);
            return null;
        }

        [Test]
        public void EveryColliderOfTheCarAndOfTheProtectedPedestrianProvidesContacts()
        {
            SceneBuildResultV3 result = BuildStreet();
            try
            {
                foreach (string actorId in new[] { "car", "pedestrian" })
                {
                    GameObject actor = null;
                    foreach (SceneEntity entity in result.Root.GetComponentsInChildren<SceneEntity>(true))
                    {
                        if (entity.entityId == actorId)
                        {
                            actor = entity.gameObject;
                        }
                    }

                    Assert.IsNotNull(actor, actorId);
                    int counted = 0;
                    foreach (Collider collider in actor.GetComponentsInChildren<Collider>(true))
                    {
                        counted++;
                        Assert.IsTrue(collider.providesContacts, actorId + "/" + collider.name);
                    }

                    Assert.Greater(counted, 0, actorId);
                    Assert.IsTrue(
                        BodyRow(result, actorId).TryGet("provides_contacts", out JsonValue flag) &&
                        flag.AsBool,
                        actorId + " manifest provides_contacts");
                }
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void TheManifestListsEveryColliderOfTheCarAndThePedestrianAsBuilt()
        {
            SceneBuildResultV3 result = BuildStreet();
            try
            {
                JsonValue car = BodyRow(result, "car");
                Assert.IsTrue(car.TryGet("parts", out JsonValue carParts));
                Assert.Greater(carParts.Items.Count, 0);
                bool sawChassisBox = false;
                foreach (JsonValue row in carParts.Items)
                {
                    Assert.IsTrue(row.TryGet("provides_contacts", out JsonValue provides) && provides.AsBool);
                    Assert.IsTrue(row.TryGet("offset_m", out JsonValue offset) && offset.Items.Count == 3);
                    Assert.IsTrue(
                        row.TryGet("rotation_xyzw", out JsonValue rotation) && rotation.Items.Count == 4);
                    if (row.TryGet("collider_type", out JsonValue type) &&
                        type.AsString == "BoxCollider" &&
                        row.TryGet("size_m", out JsonValue size))
                    {
                        sawChassisBox = size.Items.Count == 3 &&
                                        Mathf.Abs((float)size.Items[0].AsDouble - 1.8f) < 1e-4f &&
                                        Mathf.Abs((float)size.Items[2].AsDouble - 4.2f) < 1e-4f;
                    }
                }

                Assert.IsTrue(sawChassisBox, "the declared 1.8 x 4.2 chassis box, as built");

                JsonValue pedestrian = BodyRow(result, "pedestrian");
                Assert.IsTrue(pedestrian.TryGet("parts", out JsonValue pedestrianParts));
                Assert.Greater(pedestrianParts.Items.Count, 0);
                foreach (JsonValue row in pedestrianParts.Items)
                {
                    Assert.IsTrue(row.TryGet("part_id", out JsonValue partId) && partId.AsString.Length > 0);
                    Assert.IsTrue(row.TryGet("collider_type", out JsonValue type));
                    Assert.GreaterOrEqual(
                        System.Array.IndexOf(
                            new[] { "BoxCollider", "SphereCollider", "CapsuleCollider", "WheelCollider" },
                            type.AsString),
                        0,
                        "every collider of a protected actor has an analytic shape: " + type.AsString);
                    Assert.IsTrue(row.TryGet("provides_contacts", out JsonValue provides) && provides.AsBool);
                }
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }
    }
}
