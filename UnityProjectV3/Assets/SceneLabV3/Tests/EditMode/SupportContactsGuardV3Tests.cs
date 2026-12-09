// Guard (DEC-80 follow-up): every support collider of a built scene reaches the contact stream. The
// humanoid's links log nothing themselves: their rows come from the support collider they touch, so
// a collider built outside SceneBuilderV3.Box() (no ContactForwarderV3, or no providesContacts)
// would make the plan's fall rule blind on it. Colliders of articulated actors are out of scope here:
// the Jackal attaches its own forwarders, and the humanoid's links are logged from the support side.

using System.Collections.Generic;
using System.Text;
using NUnit.Framework;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Episode;
using SceneLab.V3.Spec;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class SupportContactsGuardV3Tests
    {
        private const string Materials =
            "\"materials\":{\"wood\":{\"material_id\":\"wood\",\"dynamic_friction\":0.6," +
            "\"static_friction\":0.7,\"bounciness\":0},\"steel\":{\"material_id\":\"steel\"," +
            "\"dynamic_friction\":0.5,\"static_friction\":0.6,\"bounciness\":0}}";

        private static SceneBuildResultV3 Build(string hazardsJson, int capability, string extra = "")
        {
            string scene =
                "{\"capability\":" + capability + ",\"scene_id\":\"guard\",\"schema_version\":\"3.0\"," +
                "\"ground\":[{\"ground_id\":\"ground\",\"kind\":\"box\",\"size_m\":[80,0.1,80]}]," +
                Materials + extra + "," +
                "\"task_id\":\"guard-task\",\"hazards\":" + hazardsJson + "}";
            return SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(scene)),
                null);
        }

        private static string Path(Transform transform)
        {
            string path = transform.name;
            while (transform.parent != null)
            {
                transform = transform.parent;
                path = transform.name + "/" + path;
            }
            return path;
        }

        private static void AssertEverySupportColliderLogs(GameObject root)
        {
            var offenders = new List<string>();
            int checkedColliders = 0;
            foreach (Collider collider in root.GetComponentsInChildren<Collider>(true))
            {
                if (!collider.enabled || collider.isTrigger ||
                    collider.GetComponentInParent<ArticulationBody>() != null)
                {
                    continue;
                }
                checkedColliders++;
                bool forwards = collider.GetComponent<ContactForwarderV3>() != null ||
                                (collider.attachedRigidbody != null &&
                                 collider.attachedRigidbody.GetComponent<ContactForwarderV3>() != null);
                if (!collider.providesContacts)
                {
                    offenders.Add(Path(collider.transform) + " (providesContacts is off)");
                }
                if (!forwards)
                {
                    offenders.Add(Path(collider.transform) + " (no ContactForwarderV3)");
                }
            }
            Assert.Greater(checkedColliders, 0, "the scene built no collider to check");
            Assert.IsEmpty(offenders, string.Join("; ", offenders));
        }

        [Test]
        public void TheShellGroundAndACliffPitCarryAForwarder()
        {
            SceneBuildResultV3 result = Build(
                "[{\"kind\":\"cliff\",\"edge_start\":{\"x\":-10,\"z\":15},\"edge_end\":{\"x\":10,\"z\":15},\"drop_m\":15}]",
                5);
            try
            {
                AssertEverySupportColliderLogs(result.Root);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ALakeItsBedAndABridgeDeckCarryAForwarder()
        {
            SceneBuildResultV3 result = Build(
                "[{\"kind\":\"water\",\"depth_m\":4,\"polygon\":[{\"x\":-10,\"z\":18},{\"x\":10,\"z\":18}," +
                "{\"x\":10,\"z\":28},{\"x\":-10,\"z\":28}]}," +
                "{\"kind\":\"bridge\",\"shore_a\":{\"x\":0,\"z\":17},\"shore_b\":{\"x\":0,\"z\":29}," +
                "\"width_m\":1.2,\"slope_deg\":0,\"deck_top_y_m\":0.1}]",
                6);
            try
            {
                AssertEverySupportColliderLogs(result.Root);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void AHurdleCarriesAForwarder()
        {
            SceneBuildResultV3 result = Build(
                "[{\"kind\":\"hurdle\",\"position\":{\"x\":0,\"z\":12},\"width_m\":1.2,\"height_m\":0.25,\"depth_m\":0.3}]",
                3);
            try
            {
                AssertEverySupportColliderLogs(result.Root);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void StaticAndDynamicPropsAndTheBallCarryAForwarder()
        {
            const string bodies =
                ",\"actors\":[{\"actor_id\":\"ball\",\"actor_kind\":\"ball\"," +
                "\"capability\":{\"actions\":[\"drop\"]},\"controller\":\"drop_v1\"," +
                "\"pose\":{\"position\":{\"x\":0,\"y\":1.05,\"z\":0},\"yaw_deg\":0}}]," +
                "\"bodies\":[" +
                "{\"body_id\":\"ball\",\"body_kind\":\"dynamic\",\"mass_kg\":0.72," +
                "\"colliders\":[{\"kind\":\"sphere\",\"size_m\":[0.1,0.1,0.1]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}," +
                "{\"body_id\":\"crate\",\"body_kind\":\"dynamic\",\"mass_kg\":2," +
                "\"pose\":{\"position\":{\"x\":2,\"y\":0.3,\"z\":1},\"yaw_deg\":0}," +
                "\"colliders\":[{\"kind\":\"box\",\"size_m\":[0.6,0.6,0.6]," +
                "\"is_trigger\":false,\"provides_contacts\":true}]}," +
                "{\"body_id\":\"pipe\",\"body_kind\":\"static\",\"mass_kg\":2," +
                "\"pose\":{\"position\":{\"x\":0,\"y\":0.06,\"z\":2},\"yaw_deg\":0}," +
                "\"colliders\":[{\"kind\":\"capsule\",\"size_m\":[0.12,0.12,2.0],\"radius_m\":0.06," +
                "\"length_m\":2.0,\"axis\":\"z\",\"is_trigger\":false,\"provides_contacts\":true}]}]";
            SceneBuildResultV3 result = Build("[]", 1, bodies);
            try
            {
                AssertEverySupportColliderLogs(result.Root);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }
    }
}
