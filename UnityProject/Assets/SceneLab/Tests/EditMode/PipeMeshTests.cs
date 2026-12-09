using System.IO;
using NUnit.Framework;
using SceneLab;
using UnityEngine;

namespace SceneLab.EditModeTests
{
    public sealed class PipeMeshTests
    {
        private static SceneSpecDto LoadSpec()
        {
            string path = Path.Combine(CommandLineArgs.ProjectRoot(), "in", "spec.json");
            return JsonUtility.FromJson<SceneSpecDto>(File.ReadAllText(path));
        }

        [Test]
        public void CentrelineLength_Is20m_Within5cm()
        {
            var built = PipeMeshBuilder.Build(LoadSpec().pipe);
            float length = 0.0f;
            for (int i = 1; i < built.ringCentres.Count; i++)
            {
                length += Vector3.Distance(built.ringCentres[i - 1], built.ringCentres[i]);
            }
            Assert.That(length, Is.EqualTo(20.0f).Within(0.05f));
        }

        [Test]
        public void RingCount_Is_AxialSegmentsPlusOne()
        {
            var spec = LoadSpec();
            var built = PipeMeshBuilder.Build(spec.pipe);
            Assert.AreEqual(spec.pipe.axial_segments + 1, built.ringCentres.Count);
        }

        [Test]
        public void Normals_Point_Inward()
        {
            var built = PipeMeshBuilder.Build(LoadSpec().pipe);
            Assert.IsTrue(built.inwardNormalsOk, "inner-wall normals must point at the axis");
        }

        [Test]
        public void ColliderSegments_AreNonNull()
        {
            var spec = LoadSpec();
            var scene = SceneBuilder.Construct(spec, TestEpisode.For(spec));
            try
            {
                Assert.AreEqual(spec.pipe.axial_segments, scene.pipeColliderSegments.Length);
                foreach (var segment in scene.pipeColliderSegments)
                {
                    var collider = segment.GetComponent<MeshCollider>();
                    Assert.IsNotNull(collider);
                    Assert.IsNotNull(collider.sharedMesh);
                    Assert.AreEqual("PipeWall", segment.tag);
                }
            }
            finally
            {
                Object.DestroyImmediate(scene.root);
            }
        }
    }
}
