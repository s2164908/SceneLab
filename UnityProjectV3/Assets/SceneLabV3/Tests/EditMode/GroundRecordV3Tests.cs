using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Spec;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    // The manifest's `ground` body describes the whole shell, not the first slab piece (DEC-82).
    public sealed class GroundRecordV3Tests
    {
        [Test]
        public void ASplitShellIsRecordedAsItsUnionWithEveryPieceListed()
        {
            const string scene =
                "{\"capability\":5,\"scene_id\":\"g\",\"schema_version\":\"3.0\"," +
                "\"ground\":[{\"ground_id\":\"ground\",\"kind\":\"box\",\"size_m\":[80,0.1,80]}]," +
                "\"task_id\":\"g-task\",\"hazards\":[{\"kind\":\"cliff\",\"edge_start\":{\"x\":-10,\"z\":15}," +
                "\"edge_end\":{\"x\":10,\"z\":15},\"drop_m\":15}]}";
            SceneBuildResultV3 result = SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(new UTF8Encoding(false).GetBytes(scene)),
                null);
            try
            {
                JsonValue ground = result.Bodies.Find(
                    body => body.TryGet("id", out JsonValue id) && id.AsString == "ground");
                Assert.IsNotNull(ground);
                Assert.IsTrue(ground.TryGet("collider_size_m", out JsonValue size));
                Assert.AreEqual(80.0, size.Items[0].AsDouble, 1e-3, "the union spans the shell in x");
                Assert.AreEqual(80.0, size.Items[2].AsDouble, 1e-3, "and in z");
                Assert.IsTrue(ground.TryGet("initial_position", out JsonValue centre));
                Assert.AreEqual(0.0, centre.Items[0].AsDouble, 1e-3);
                Assert.AreEqual(0.0, centre.Items[2].AsDouble, 1e-3);
                Assert.IsTrue(ground.TryGet("ground_pieces", out JsonValue pieces));
                Assert.GreaterOrEqual(pieces.Items.Count, 2, "the cliff pit splits the slab");
                double area = 0.0;
                foreach (JsonValue piece in pieces.Items)
                {
                    Assert.IsTrue(piece.TryGet("size_m", out JsonValue pieceSize));
                    area += pieceSize.Items[0].AsDouble * pieceSize.Items[2].AsDouble;
                }
                // 80 x 80 minus the pit (20 wide, 25 long to the shell's end).
                Assert.AreEqual(80.0 * 80.0 - 20.0 * 25.0, area, 1e-2, "the pieces tile the shell around the pit");
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }
    }
}
