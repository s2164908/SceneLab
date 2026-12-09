using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using SceneLab.V3.Materials;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class PhysicsMaterialV3Tests
    {
        private const string SceneJson =
            "{\"materials\":{" +
            "\"concrete\":{\"material_id\":\"concrete\",\"dynamic_friction\":0.7," +
            "\"static_friction\":0.8,\"bounciness\":0.0," +
            "\"friction_combine\":\"average\",\"bounce_combine\":\"average\"}," +
            "\"pvc\":{\"material_id\":\"pvc\",\"dynamic_friction\":0.4," +
            "\"static_friction\":0.5,\"bounciness\":0.55," +
            "\"friction_combine\":\"average\",\"bounce_combine\":\"average\"}}," +
            "\"material_pairs\":[{\"material_a\":\"pvc\",\"material_b\":\"concrete\"," +
            "\"restitution\":0.55,\"friction\":0.6}]}";

        [Test]
        public void MaterialsAreBuiltPerPartAndKeepDeclaredCombineModes()
        {
            PhysicsMaterialLibraryV3 library =
                PhysicsMaterialLibraryV3.FromScene(JsonValue.ParseUtf8(
                    System.Text.Encoding.UTF8.GetBytes(SceneJson)));

            PhysicsMaterial concrete = library.Material("concrete");
            PhysicsMaterial pvc = library.Material("pvc");

            Assert.AreEqual(0.0f, concrete.bounciness, 1e-6f);
            Assert.AreEqual(0.55f, pvc.bounciness, 1e-6f);
            Assert.AreEqual(PhysicsMaterialCombine.Average, pvc.bounceCombine);
        }

        [Test]
        public void TheNormativePairIsAvailableAsAContactOverride()
        {
            PhysicsMaterialLibraryV3 library =
                PhysicsMaterialLibraryV3.FromScene(JsonValue.ParseUtf8(
                    System.Text.Encoding.UTF8.GetBytes(SceneJson)));

            MaterialPairV3 pair = library.Pair("concrete", "pvc");
            Assert.NotNull(pair);
            Assert.AreEqual(0.55f, pair.restitution, 1e-6f);
            Assert.AreEqual(0.6f, pair.friction, 1e-6f);
            Assert.AreEqual(1, library.Pairs.Count);
        }

        [Test]
        public void TheNormativePairIsAddedWhenASceneOmitsAnExplicitOverride()
        {
            var root = JsonValue.ParseUtf8(System.Text.Encoding.UTF8.GetBytes(
                "{\"materials\":{" +
                "\"concrete\":{\"material_id\":\"concrete\",\"dynamic_friction\":0.7," +
                "\"static_friction\":0.8,\"bounciness\":0.0}," +
                "\"pvc\":{\"material_id\":\"pvc\",\"dynamic_friction\":0.4," +
                "\"static_friction\":0.5,\"bounciness\":0.55}}}"));

            PhysicsMaterialLibraryV3 library = PhysicsMaterialLibraryV3.FromScene(root);

            Assert.NotNull(library.Pair("pvc", "concrete"));
            Assert.AreEqual(0.55f, library.Pair("pvc", "concrete").restitution, 1e-6f);
        }

        [Test]
        public void DuplicateMaterialsAndPairsAreRejected()
        {
            PhysicsMaterialLibraryV3 library = PhysicsMaterialLibraryV3.FromScene(
                JsonValue.ParseUtf8(System.Text.Encoding.UTF8.GetBytes(SceneJson)));

            Assert.Throws<System.InvalidOperationException>(() =>
                library.AddPair(MaterialPairV3.NormativePvcConcrete()));
        }

        [Test]
        public void ConfiguredPairModifierSerializesTheTablesNeededAfterSceneLoad()
        {
            var root = new GameObject("material-root");
            var ball = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            try
            {
                ball.transform.SetParent(root.transform, false);
                ball.GetComponent<Collider>().providesContacts = true;
                var part = ball.AddComponent<ContactPartV3>();
                part.actor_id = "ball";
                part.part_id = "ball";
                part.material_id = "pvc";
                var modifier = root.AddComponent<ContactPairModifierV3>();
                PhysicsMaterialLibraryV3 library = PhysicsMaterialLibraryV3.FromScene(
                    JsonValue.ParseUtf8(System.Text.Encoding.UTF8.GetBytes(SceneJson)));

                modifier.Configure(library, new[] { ball.GetComponent<Collider>() });

                Assert.AreEqual(2, modifier.materialSpecs.Length);
                Assert.AreEqual(1, modifier.materialPairs.Length);
                Assert.IsTrue(ball.GetComponent<Collider>().hasModifiableContacts);
            }
            finally
            {
                Object.DestroyImmediate(root);
            }
        }

        [Test]
        public void OnlyCollidersThatCanTakePartInADeclaredPairAreModifiable()
        {
            var root = new GameObject("modifiable-root");
            try
            {
                Collider Make(string name, string actor, string material)
                {
                    GameObject item = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    item.name = name;
                    item.transform.SetParent(root.transform, false);
                    var part = item.AddComponent<ContactPartV3>();
                    part.actor_id = actor;
                    part.part_id = name;
                    part.material_id = material;
                    return item.GetComponent<Collider>();
                }

                Collider ball = Make("ball", "ball", "pvc");
                Collider ground = Make("pad", "ground", "concrete");
                Collider foot = Make("foot", "humanoid", "rubber");
                var modifier = root.AddComponent<ContactPairModifierV3>();
                PhysicsMaterialLibraryV3 library = PhysicsMaterialLibraryV3.FromScene(
                    JsonValue.ParseUtf8(System.Text.Encoding.UTF8.GetBytes(SceneJson)));
                modifier.Configure(library, new[] { ball, ground, foot });

                Assert.IsTrue(ball.hasModifiableContacts, "pvc is in the pvc/concrete pair");
                Assert.IsFalse(ground.hasModifiableContacts, "the shell ground is the passive partner");
                Assert.AreEqual("concrete", modifier.MaterialFor(ground.GetInstanceID()), "but registered");
                Assert.IsFalse(foot.hasModifiableContacts, "rubber is in no declared pair");
                Assert.AreEqual("rubber", modifier.MaterialFor(foot.GetInstanceID()));
            }
            finally
            {
                Object.DestroyImmediate(root);
            }
        }
    }
}
