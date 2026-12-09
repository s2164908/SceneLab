// DEC-82 world fixes: a lake or a cliff pit has walls (a sunk body used to drift under the shore slab and
// fall for ever), and a bridge deck has approach ramps (a 0.1 m lip made a walking humanoid stumble).

using System.Text;
using NUnit.Framework;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Spec;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class PitLinerAndRampV3Tests
    {
        private static SceneBuildResultV3 Build(string hazardsJson, int capability)
        {
            string scene =
                "{\"capability\":" + capability + ",\"scene_id\":\"liner\",\"schema_version\":\"3.0\"," +
                "\"ground\":[{\"ground_id\":\"ground\",\"kind\":\"box\",\"size_m\":[80,0.1,80]}]," +
                "\"task_id\":\"liner-task\",\"hazards\":" + hazardsJson + "}";
            return SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(scene)),
                null);
        }

        private const string Lake =
            "{\"kind\":\"water\",\"depth_m\":4,\"polygon\":[{\"x\":-10,\"z\":18},{\"x\":10,\"z\":18}," +
            "{\"x\":10,\"z\":28},{\"x\":-10,\"z\":28}]}";

        // The hit point's coordinate along `direction` (so a wall at x = -10 hit going -x reads +10).
        private static float HitAlong(Vector3 origin, Vector3 direction)
        {
            Physics.SyncTransforms();
            Assert.IsTrue(
                Physics.Raycast(origin, direction, out RaycastHit hit, 40f),
                "no wall in direction " + direction + " from " + origin);
            return Vector3.Dot(hit.point, direction);
        }

        [Test]
        public void ALakeHasWallsOnAllFourSidesBelowTheShore()
        {
            SceneBuildResultV3 result = Build("[" + Lake + "]", 6);
            try
            {
                Vector3 inside = new Vector3(0f, -2f, 23f);
                Assert.AreEqual(-18f, HitAlong(inside, Vector3.back), 1e-3, "south wall face at z = 18");
                Assert.AreEqual(28f, HitAlong(inside, Vector3.forward), 1e-3, "north wall face at z = 28");
                Assert.AreEqual(10f, HitAlong(inside, Vector3.left), 1e-3, "west wall face at x = -10 (-x direction)");
                Assert.AreEqual(10f, HitAlong(inside, Vector3.right), 1e-3, "east wall face at x = 10");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void TheLinerIsInvisibleFromAbove()
        {
            SceneBuildResultV3 result = Build("[" + Lake + "]", 6);
            try
            {
                Physics.SyncTransforms();
                // On the shore slab right beside the lake edge the first thing a ray from above hits is the
                // slab top (y = 0), and over the lake it is the bed (y = -4): both as before.
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, 60f, 17.9f), Vector3.down, out RaycastHit shore));
                Assert.AreEqual(0.0, shore.point.y, 1e-4);
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, 60f, 18.1f), Vector3.down, out RaycastHit water));
                Assert.AreEqual(-4.0, water.point.y, 1e-4);
                // The bed reaches under the walls, so nothing falls between bed and wall.
                Assert.IsTrue(Physics.Raycast(new Vector3(0f, -2f, 17.85f), Vector3.down, out RaycastHit under));
                Assert.AreEqual(-4.0, under.point.y, 1e-4);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void ACliffPitHasWallsOnItsSides()
        {
            SceneBuildResultV3 result = Build(
                "[{\"kind\":\"cliff\",\"edge_start\":{\"x\":-10,\"z\":15},\"edge_end\":{\"x\":10,\"z\":15},\"drop_m\":15}]",
                5);
            try
            {
                Vector3 inside = new Vector3(0f, -8f, 25f);
                Assert.AreEqual(-15f, HitAlong(inside, Vector3.back), 1e-3, "the edge wall face at z = 15");
                Assert.AreEqual(10f, HitAlong(inside, Vector3.left), 1e-3);
                Assert.AreEqual(10f, HitAlong(inside, Vector3.right), 1e-3);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        private const string FlatBridge =
            "{\"kind\":\"bridge\",\"shore_a\":{\"x\":0,\"z\":17},\"shore_b\":{\"x\":0,\"z\":29}," +
            "\"width_m\":1.2,\"slope_deg\":0,\"deck_top_y_m\":0.1}";

        private static float TopAt(float x, float z)
        {
            Physics.SyncTransforms();
            Assert.IsTrue(
                Physics.Raycast(new Vector3(x, 60f, z), Vector3.down, out RaycastHit hit),
                "no surface at x = " + x + ", z = " + z);
            return hit.point.y;
        }

        [Test]
        public void ABridgeDeckHasRampsDownToTheGroundAtBothShores()
        {
            SceneBuildResultV3 result = Build("[" + Lake + "," + FlatBridge + "]", 6);
            try
            {
                float run = 0.1f / Mathf.Tan(SceneBuilderV3.BridgeRampSlopeDeg * Mathf.Deg2Rad);
                Assert.AreEqual(0.1f, TopAt(0f, 17.001f), 0.012f, "deck start");
                Assert.AreEqual(0.05f, TopAt(0f, 17f - run * 0.5f), 0.012f, "halfway up the near ramp");
                Assert.AreEqual(0.0f, TopAt(0f, 17f - run - 0.05f), 0.005f, "ground beyond the near ramp");
                Assert.AreEqual(0.1f, TopAt(0f, 28.999f), 0.012f, "deck end");
                Assert.AreEqual(0.05f, TopAt(0f, 29f + run * 0.5f), 0.012f, "halfway down the far ramp");
                Assert.AreEqual(0.0f, TopAt(0f, 29f + run + 0.05f), 0.005f, "ground beyond the far ramp");
                // Within the bridge width, and no wider.
                Assert.AreEqual(0.05f, TopAt(0.55f, 17f - run * 0.5f), 0.012f);
                Assert.AreEqual(0.0f, TopAt(0.7f, 17f - run * 0.5f), 0.005f);
                Assert.Less(SceneBuilderV3.BridgeRampSlopeDeg, 15f, "gentler than the plan's bridge limit");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }

        [Test]
        public void TheDeckItselfIsAsDeclared()
        {
            SceneBuildResultV3 result = Build("[" + Lake + "," + FlatBridge + "]", 6);
            try
            {
                var measured = HazardManifestV3.Measure(result.Root);
                Assert.IsTrue(measured.TryGet("hazards", out SceneLab.V2.Json.JsonValue rows));
                SceneLab.V2.Json.JsonValue bridge = null;
                foreach (SceneLab.V2.Json.JsonValue row in rows.Items)
                {
                    row.TryGet("kind", out SceneLab.V2.Json.JsonValue kind);
                    if (kind.AsString == "bridge")
                    {
                        bridge = row;
                    }
                }
                Assert.IsNotNull(bridge, "one bridge row; the ramps are not hazards");
                Assert.IsTrue(bridge.TryGet("width_m", out SceneLab.V2.Json.JsonValue width));
                Assert.AreEqual(1.2, width.AsDouble, 1e-3);
                Assert.IsTrue(bridge.TryGet("slope_deg", out SceneLab.V2.Json.JsonValue slope));
                Assert.AreEqual(0.0, slope.AsDouble, 0.05);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }
    }
}
