using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V3.Hazards;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class SafetyGeometryV3Tests
    {
        [Test]
        public void StoppingDistanceMatchesTheFrozenFormula()
        {
            Assert.AreEqual(12f, SafetyGeometryV3.StoppingDistance(10f, 0.2f, 5f), 1e-5f);
        }

        [Test]
        public void PolylineAndWaterTestsAreDeterministic()
        {
            var path = new List<Vector2>
            {
                new Vector2(0f, 0f),
                new Vector2(10f, 0f),
            };
            Assert.AreEqual(2f, SafetyGeometryV3.DistanceToPolyline(new Vector2(4f, 2f), path), 1e-6f);
            var water = new List<Vector2>
            {
                new Vector2(0f, 0f),
                new Vector2(4f, 0f),
                new Vector2(4f, 4f),
                new Vector2(0f, 4f),
            };
            Assert.IsTrue(SafetyGeometryV3.PointInPolygon(new Vector2(2f, 2f), water));
            Assert.IsFalse(SafetyGeometryV3.PointInPolygon(new Vector2(5f, 2f), water));
        }

        [Test]
        public void SweepCatchesAnObstacleBetweenSparseWaypoints()
        {
            var path = new List<Vector2>
            {
                new Vector2(0f, 0f),
                new Vector2(10f, 0f),
            };
            var obstacles = new List<Aabb2V3>
            {
                new Aabb2V3(4.1f, -0.1f, 4.2f, 0.1f),
            };
            Assert.IsFalse(SafetyGeometryV3.SweptVehicleClear(
                path,
                0.5f,
                1f,
                obstacles));
        }

        [Test]
        public void BridgeAndBuoyancyBoundsMatchThePolicy()
        {
            Assert.IsTrue(SafetyGeometryV3.BridgeValid(1f, 15f));
            Assert.IsFalse(SafetyGeometryV3.BridgeValid(0.99f, 0f));
            Assert.AreEqual(
                0.5f,
                SafetyGeometryV3.EquilibriumSubmergedFraction(500f, 1f),
                1e-6f);
        }
    }
}
