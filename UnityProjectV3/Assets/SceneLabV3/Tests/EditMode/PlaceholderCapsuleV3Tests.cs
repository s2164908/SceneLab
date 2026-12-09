// The protected pedestrian of caps 8 and 9 is a labelled scripted-crossing placeholder: a primitive capsule. A Unity primitive
// capsule is 2 m tall and 1 m across at scale 1, so a 1.75 m pedestrian needs scale.y 0.875. It was built with scale.y 1.75: a
// 3.5 m capsule whose bottom was 0.875 m below the ground, so it was pushed up to stand with its centre at 1.75 m.
// This pins the built capsule to the declared size.

using NUnit.Framework;
using SceneLab.V3.Editor.Build;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class PlaceholderCapsuleV3Tests
    {
        [Test]
        public void ThePlaceholderPedestrianIsBuiltAtItsDeclaredHeightAndStandsOnTheGround()
        {
            var size = new Vector3(0.45f, 1.75f, 0.45f);
            GameObject body = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            try
            {
                body.transform.localScale = SceneBuilderV3.PlaceholderCapsuleScale(size);
                body.transform.position = new Vector3(0f, size.y * 0.5f, 0f);
                var capsule = body.GetComponent<CapsuleCollider>();
                Assert.That(capsule.direction, Is.EqualTo(1), "the capsule is vertical");
                float length = capsule.height * body.transform.lossyScale.y;
                float radius = capsule.radius * body.transform.lossyScale.x;
                Assert.That(length, Is.EqualTo(1.75f).Within(1e-4f), "built length");
                Assert.That(radius, Is.EqualTo(0.225f).Within(1e-4f), "built radius");
                float bottom = body.transform.position.y - length * 0.5f;
                Assert.That(bottom, Is.EqualTo(0f).Within(1e-4f), "it stands on the ground, not in it");
            }
            finally
            {
                Object.DestroyImmediate(body);
            }
        }
    }
}
