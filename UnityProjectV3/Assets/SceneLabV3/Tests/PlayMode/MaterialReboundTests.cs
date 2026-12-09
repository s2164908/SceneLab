using System.Collections;
using System.Collections.Generic;
using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using SceneLab.V3.Materials;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class MaterialReboundTests
    {
        [SetUp]
        public void ResetWorld()
        {
            TestWorldV3.DestroyBuiltScenes();
        }

        private const string SceneJson =
            "{\"materials\":{" +
            "\"concrete\":{\"material_id\":\"concrete\",\"dynamic_friction\":0.7," +
            "\"static_friction\":0.8,\"bounciness\":0.0}," +
            "\"pvc\":{\"material_id\":\"pvc\",\"dynamic_friction\":0.4," +
            "\"static_friction\":0.5,\"bounciness\":0.55}}," +
            "\"material_pairs\":[{\"material_a\":\"pvc\",\"material_b\":\"concrete\"," +
            "\"restitution\":0.55,\"friction\":0.6}]}";

        private GameObject _root;

        [TearDown]
        public void TearDown()
        {
            if (_root != null)
            {
                Object.DestroyImmediate(_root);
            }
        }

        [UnityTest]
        public IEnumerator TenDropsProduceTheNormativeRestitution()
        {
            PhysicsMaterialLibraryV3 library = PhysicsMaterialLibraryV3.FromScene(
                JsonValue.ParseUtf8(Encoding.UTF8.GetBytes(SceneJson)));
            _root = new GameObject("material-rebound-spike");
            ContactPairModifierV3 modifier = _root.AddComponent<ContactPairModifierV3>();

            GameObject pad = GameObject.CreatePrimitive(PrimitiveType.Cube);
            pad.name = "concrete-pad";
            pad.transform.SetParent(_root.transform, false);
            pad.transform.localPosition = new Vector3(0f, -0.05f, 0f);
            pad.transform.localScale = new Vector3(10f, 0.1f, 10f);
            Collider padCollider = pad.GetComponent<Collider>();
            padCollider.sharedMaterial = library.Material("concrete");
            ContactPartV3 padPart = pad.AddComponent<ContactPartV3>();
            padPart.actor_id = "pad";
            padPart.part_id = "surface";
            padPart.material_id = "concrete";

            var colliders = new System.Collections.Generic.List<Collider> { padCollider };
            modifier.Configure(library, colliders);

            Physics.simulationMode = SimulationMode.Script;
            Physics.SyncTransforms();
            yield return null;
            var observed = new List<float>();
            for (int trial = 0; trial < 10; trial++)
            {
                GameObject ball = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                ball.name = "pvc-ball-" + trial;
                ball.transform.SetParent(_root.transform, false);
                ball.transform.localScale = Vector3.one * 0.1f;
                ball.transform.localPosition = new Vector3(0f, 1.05f, 0f);
                Collider ballCollider = ball.GetComponent<Collider>();
                ballCollider.sharedMaterial = library.Material("pvc");
                Rigidbody body = ball.AddComponent<Rigidbody>();
                body.mass = 0.72f;
                body.useGravity = true;
                body.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
                ContactPartV3 part = ball.AddComponent<ContactPartV3>();
                part.actor_id = "ball-" + trial;
                part.part_id = "ball";
                part.material_id = "pvc";
                modifier.Register(ballCollider, "pvc");
                Physics.SyncTransforms();
                body.WakeUp();
                float incoming = 0f;
                float outgoing = 0f;
                bool bounced = false;
                for (int step = 0; step < 300; step++)
                {
                    float before = body.linearVelocity.y;
                    Physics.Simulate(0.005f);
                    float after = body.linearVelocity.y;
                    if (before < -0.05f && after > 0.05f)
                    {
                        incoming = -before;
                        outgoing = after;
                        bounced = true;
                        break;
                    }
                }
                Assert.IsTrue(bounced, "trial " + trial + " did not rebound");
                float restitution = outgoing / incoming;
                observed.Add(restitution);
                Assert.That(
                    restitution,
                    Is.InRange(0.53f, 0.57f),
                    "trial " + trial + " observed restitution " + restitution);
                Object.DestroyImmediate(ball);
                yield return null;
            }
            Assert.Greater(
                modifier.pairsSeen,
                0,
                "the pair table never engaged: a leftover scene may share the physics world");
            TestContext.WriteLine(
                "S-REB_RESULT solver=PGS trials=" + observed.Count +
                " pairs_seen=" + modifier.pairsSeen +
                " pairs_modified=" + modifier.pairsModified +
                " restitution=" + string.Join(",", observed.ConvertAll(
                    value => value.ToString("0.000000", System.Globalization.CultureInfo.InvariantCulture))));
        }
    }
}
