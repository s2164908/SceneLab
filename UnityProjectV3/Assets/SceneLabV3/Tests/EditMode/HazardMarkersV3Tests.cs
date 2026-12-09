using NUnit.Framework;
using SceneLab.V3.Hazards;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class HazardMarkersV3Tests
    {
        [Test]
        public void WaterContainsOnlyItsDeclaredPolygonAndHasNoCollider()
        {
            var water = new GameObject("lake");
            WaterVolumeV3 volume = water.AddComponent<WaterVolumeV3>();
            volume.Configure(
                new[]
                {
                    new Vector2(0f, 0f),
                    new Vector2(4f, 0f),
                    new Vector2(4f, 4f),
                    new Vector2(0f, 4f),
                },
                2f);
            try
            {
                Assert.IsTrue(volume.ContainsLocalXZ(new Vector2(2f, 2f)));
                Assert.IsFalse(volume.ContainsLocalXZ(new Vector2(5f, 2f)));
                Assert.IsNull(water.GetComponent<Collider>());
            }
            finally
            {
                Object.DestroyImmediate(water);
            }
        }

        [Test]
        public void BuiltHazardsKeepTheirTypedIdentity()
        {
            var bridge = new GameObject("bridge").AddComponent<BridgeDeckV3>();
            try
            {
                bridge.shore_a = Vector2.zero;
                bridge.shore_b = new Vector2(10f, 0f);
                bridge.width_m = 1.2f;
                bridge.slope_deg = 3f;
                bridge.valid = SafetyGeometryV3.BridgeValid(
                    bridge.width_m,
                    bridge.slope_deg);
                Assert.IsTrue(bridge.valid);
            }
            finally
            {
                Object.DestroyImmediate(bridge.gameObject);
            }
        }
    }
}
