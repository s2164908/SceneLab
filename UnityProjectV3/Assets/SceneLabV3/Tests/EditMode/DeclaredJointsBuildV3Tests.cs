using System.IO;
using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Episode;
using SceneLab.V3.Spec;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    // scene.joints is built, not dropped: a declared fixed joint is validated and recorded in the build
    // manifest, and a declaration that cannot be built as declared fails the build.
    public sealed class DeclaredJointsBuildV3Tests
    {
        private static string Scene(string joints)
        {
            string crate(string id, int x) =>
                "{\"body_id\":\"" + id + "\",\"body_kind\":\"dynamic\",\"mass_kg\":1," +
                "\"pose\":{\"position\":{\"x\":" + x + ",\"y\":0.3,\"z\":0},\"yaw_deg\":0}," +
                "\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.3,0.3,0.3]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}";
            string part(string id) =>
                "{\"body_id\":\"" + id + "\",\"part_id\":\"" + id + "\"," +
                "\"material_id\":\"wood\",\"detection\":\"Discrete\",\"provides_contacts\":true}";
            string mass(string id) =>
                "{\"body_id\":\"" + id + "\",\"part_id\":\"" + id + "\"," +
                "\"material_id\":\"wood\",\"mass_kg\":1}";
            return "{\"actors\":[],\"bodies\":[" + crate("crate_a", 0) + "," + crate("crate_b", 1) + "]," +
                   "\"joints\":" + joints + "," +
                   "\"capability\":1,\"materials\":{\"wood\":{\"material_id\":\"wood\"," +
                   "\"dynamic_friction\":0.6,\"static_friction\":0.7,\"bounciness\":0}}," +
                   "\"part_collisions\":[" + part("crate_a") + "," + part("crate_b") + "]," +
                   "\"part_materials\":[" + mass("crate_a") + "," + mass("crate_b") + "]," +
                   "\"scene_id\":\"joints\",\"schema_version\":\"3.0\",\"task_id\":\"joints-task\"}";
        }

        private static string Joint(string kind, string a = "crate_a", string b = "crate_b",
            string articulation = "false", string afterContact = "false", string onRelease = "false") =>
            "[{\"joint_id\":\"j1\",\"kind\":\"" + kind + "\",\"body_a\":\"" + a + "\",\"body_b\":\"" + b +
            "\",\"connected_articulation_body\":" + articulation +
            ",\"created_after_contact\":" + afterContact +
            ",\"removed_on_release\":" + onRelease + "}]";

        private static string Text(JsonValue row, string key)
        {
            Assert.IsTrue(row.TryGet(key, out JsonValue value), key);
            return value.AsString;
        }

        private static SceneBuildResultV3 Build(string joints) =>
            SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(Scene(joints))),
                null);

        [Test]
        public void ADeclaredFixedJointIsRecordedInTheBuildManifest()
        {
            SceneBuildResultV3 result = Build(Joint("fixed"));
            try
            {
                Assert.AreEqual(1, result.Joints.Count);
                JsonValue row = result.Joints[0];
                Assert.AreEqual("j1", Text(row, "joint_id"));
                Assert.AreEqual("fixed", Text(row, "kind"));
                Assert.AreEqual("crate_a", Text(row, "body_a"));
                Assert.AreEqual("crate_b", Text(row, "body_b"));
                Assert.IsTrue(row.TryGet("exists_at_start", out JsonValue atStart));
                Assert.IsTrue(atStart.AsBool);
                DeclaredJointsV3 declared = result.Root.GetComponent<DeclaredJointsV3>();
                Assert.IsNotNull(declared);
                Assert.AreEqual(1, declared.joints.Count);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ASceneWithoutJointsRecordsNone()
        {
            SceneBuildResultV3 result = Build("[]");
            try
            {
                Assert.AreEqual(0, result.Joints.Count);
                Assert.IsNull(result.Root.GetComponent<DeclaredJointsV3>());
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [TestCase("revolute")]
        [TestCase("prismatic")]
        [TestCase("spherical")]
        public void ANonFixedJointFailsTheBuild(string kind)
        {
            InvalidDataException error = Assert.Throws<InvalidDataException>(() => Build(Joint(kind)));
            StringAssert.Contains(kind, error.Message);
        }

        [Test]
        public void AJointToAMissingBodyFailsTheBuild()
        {
            InvalidDataException error =
                Assert.Throws<InvalidDataException>(() => Build(Joint("fixed", b: "ghost")));
            StringAssert.Contains("ghost", error.Message);
        }

        [Test]
        public void AJointThatWaitsForAContactOrAReleaseFailsTheBuild()
        {
            Assert.Throws<InvalidDataException>(() => Build(Joint("fixed", afterContact: "true")));
            Assert.Throws<InvalidDataException>(() => Build(Joint("fixed", onRelease: "true")));
        }

        [Test]
        public void TheArticulationFlagMustMatchTheBodies()
        {
            Assert.Throws<InvalidDataException>(() => Build(Joint("fixed", articulation: "true")));
        }
    }
}
