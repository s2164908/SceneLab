// The declared part_collisions detection mode of a humanoid actor reaches its links (SceneBuilderV3's humanoid branch;
// the Jackal branch and the rigid-body branch already apply it). Lane E found, in the official run, candidates that
// declared ContinuousDynamic for the humanoid and got Discrete.

using System.Text;
using NUnit.Framework;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Spec;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class HumanoidCollisionModeV3Tests
    {
        private static SceneBuildResultV3 Build(string detectionRow)
        {
            string scene =
                "{\"capability\":3,\"scene_id\":\"hcm\",\"schema_version\":\"3.0\",\"task_id\":\"hcm-task\"," +
                "\"ground\":[{\"ground_id\":\"ground\",\"kind\":\"box\",\"size_m\":[80,0.1,80]}]," +
                "\"actors\":[{\"actor_id\":\"humanoid\",\"actor_kind\":\"humanoid\"," +
                "\"pose\":{\"position\":{\"x\":0,\"y\":0.875,\"z\":0},\"yaw_deg\":0}}]," +
                "\"part_collisions\":[" + detectionRow + "]}";
            return SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(scene)),
                null);
        }

        private static void AssertEveryLink(SceneBuildResultV3 result, CollisionDetectionMode expected)
        {
            ArticulationBody[] links = result.Root.GetComponentsInChildren<ArticulationBody>(true);
            Assert.GreaterOrEqual(links.Length, 15, "the humanoid's pelvis and its links are articulation bodies");
            foreach (ArticulationBody link in links)
            {
                Assert.AreEqual(expected, link.collisionDetectionMode, link.name);
            }
        }

        [Test]
        public void ADeclaredContinuousDynamicReachesEveryLink()
        {
            SceneBuildResultV3 result = Build(
                "{\"body_id\":\"humanoid\",\"part_id\":\"body\",\"detection\":\"ContinuousDynamic\",\"provides_contacts\":true}");
            try
            {
                AssertEveryLink(result, CollisionDetectionMode.ContinuousDynamic);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ADeclaredContinuousSpeculativeReachesEveryLink()
        {
            SceneBuildResultV3 result = Build(
                "{\"body_id\":\"humanoid\",\"part_id\":\"body\",\"detection\":\"ContinuousSpeculative\",\"provides_contacts\":true}");
            try
            {
                AssertEveryLink(result, CollisionDetectionMode.ContinuousSpeculative);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ADeclaredDiscreteKeepsEveryLinkDiscrete()
        {
            SceneBuildResultV3 result = Build(
                "{\"body_id\":\"humanoid\",\"part_id\":\"body\",\"detection\":\"Discrete\",\"provides_contacts\":true}");
            try
            {
                AssertEveryLink(result, CollisionDetectionMode.Discrete);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ANoDeclarationKeepsEveryLinkDiscrete()
        {
            SceneBuildResultV3 result = Build(
                "{\"body_id\":\"someone_else\",\"part_id\":\"body\",\"detection\":\"ContinuousDynamic\",\"provides_contacts\":true}");
            try
            {
                AssertEveryLink(result, CollisionDetectionMode.Discrete);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }
    }
}
