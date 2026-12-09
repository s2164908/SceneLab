using NUnit.Framework;
using SceneLab.V3.Grasp;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    // The grasp joint is gated on real pad contact and on arm clearance (docs/stage31/cap4_forearm_clearance.md).
    public sealed class GraspGateV3Tests
    {
        private static BoxCollider Box(string name, Vector3 at, Vector3 size, float yawDeg = 0f)
        {
            var holder = new GameObject(name);
            holder.transform.position = at;
            holder.transform.rotation = Quaternion.Euler(0f, yawDeg, 0f);
            BoxCollider collider = holder.AddComponent<BoxCollider>();
            collider.size = size;
            return collider;
        }

        [Test]
        public void TheDistanceBetweenTwoBoxesIsTheGapBetweenTheirFaces()
        {
            BoxCollider a = Box("a", Vector3.zero, Vector3.one);
            BoxCollider b = Box("b", new Vector3(1.25f, 0f, 0f), Vector3.one);
            try
            {
                Assert.That(ContactGatedGraspV3.ColliderDistance(a, b), Is.EqualTo(0.25f).Within(1e-3f));
                Assert.That(ContactGatedGraspV3.ColliderDistance(b, a), Is.EqualTo(0.25f).Within(1e-3f));
            }
            finally
            {
                Object.DestroyImmediate(a.gameObject);
                Object.DestroyImmediate(b.gameObject);
            }
        }

        [Test]
        public void ARotatedBoxCornerIsMeasuredNotItsBoundingBox()
        {
            BoxCollider a = Box("a", Vector3.zero, Vector3.one);
            // A cube turned 45 degrees about y points its edge at the first box: gap = 2 - 0.5 - 0.7071.
            BoxCollider b = Box("b", new Vector3(2f, 0f, 0f), Vector3.one, 45f);
            try
            {
                Assert.That(
                    ContactGatedGraspV3.ColliderDistance(a, b),
                    Is.EqualTo(2f - 0.5f - 0.70710678f).Within(2e-3f));
            }
            finally
            {
                Object.DestroyImmediate(a.gameObject);
                Object.DestroyImmediate(b.gameObject);
            }
        }

        [Test]
        public void TouchingOrOverlappingBoxesAreAtDistanceZero()
        {
            BoxCollider a = Box("a", Vector3.zero, Vector3.one);
            BoxCollider b = Box("b", new Vector3(0.9f, 0f, 0f), Vector3.one);
            try
            {
                Assert.That(ContactGatedGraspV3.ColliderDistance(a, b), Is.EqualTo(0f).Within(1e-4f));
            }
            finally
            {
                Object.DestroyImmediate(a.gameObject);
                Object.DestroyImmediate(b.gameObject);
            }
        }
    }
}
