// Solids of the shell features (S3-B23, phase P1).
//
// Local frame: +z is the direction of travel (the feature's yaw), x runs across it, y is up, and the
// origin is the centre of the footprint on the floor (schemas/v2/README.md, "Shell").
//   - threshold and curb: a box width_m x height_m x depth_m standing on the floor;
//   - ramp: a wedge rising along +z from 0 to depth_m x tan(slope_deg) over its horizontal run depth_m.
// Faces carry their own vertices so normals are flat; each face is wound to face outwards.

using UnityEngine;

namespace SceneLab.V2.Scene
{
    public static class FeatureMeshes
    {
        public static Mesh Box(string name, float width, float height, float depth)
        {
            float x = 0.5f * width;
            float z = 0.5f * depth;
            var builder = new FaceBuilder(new Vector3(0f, 0.5f * height, 0f));
            var p000 = new Vector3(-x, 0f, -z);
            var p100 = new Vector3(x, 0f, -z);
            var p001 = new Vector3(-x, 0f, z);
            var p101 = new Vector3(x, 0f, z);
            var p010 = new Vector3(-x, height, -z);
            var p110 = new Vector3(x, height, -z);
            var p011 = new Vector3(-x, height, z);
            var p111 = new Vector3(x, height, z);
            builder.Quad(p010, p110, p111, p011);
            builder.Quad(p000, p100, p101, p001);
            builder.Quad(p000, p100, p110, p010);
            builder.Quad(p001, p101, p111, p011);
            builder.Quad(p000, p001, p011, p010);
            builder.Quad(p100, p101, p111, p110);
            return builder.Build("feature:" + name);
        }

        public static Mesh Ramp(string name, float width, float depth, float slopeDeg)
        {
            float x = 0.5f * width;
            float z = 0.5f * depth;
            float rise = depth * Mathf.Tan(slopeDeg * Mathf.Deg2Rad);
            var builder = new FaceBuilder(new Vector3(0f, rise / 3f, z / 3f));
            var frontLeft = new Vector3(-x, 0f, -z);
            var frontRight = new Vector3(x, 0f, -z);
            var backLeft = new Vector3(-x, 0f, z);
            var backRight = new Vector3(x, 0f, z);
            var topLeft = new Vector3(-x, rise, z);
            var topRight = new Vector3(x, rise, z);
            builder.Quad(frontLeft, frontRight, topRight, topLeft);
            builder.Quad(frontLeft, frontRight, backRight, backLeft);
            builder.Quad(backLeft, backRight, topRight, topLeft);
            builder.Triangle(frontLeft, backLeft, topLeft);
            builder.Triangle(frontRight, backRight, topRight);
            return builder.Build("feature:" + name);
        }

        /// <summary>Collects faces of a convex solid, winding each to face away from an interior point.</summary>
        private sealed class FaceBuilder
        {
            private readonly Vector3 _inside;
            private readonly System.Collections.Generic.List<Vector3> _vertices = new System.Collections.Generic.List<Vector3>();
            private readonly System.Collections.Generic.List<int> _triangles = new System.Collections.Generic.List<int>();

            public FaceBuilder(Vector3 inside)
            {
                _inside = inside;
            }

            public void Quad(Vector3 a, Vector3 b, Vector3 c, Vector3 d)
            {
                Triangle(a, b, c);
                Triangle(a, c, d);
            }

            public void Triangle(Vector3 a, Vector3 b, Vector3 c)
            {
                Vector3 outward = (a + b + c) / 3f - _inside;
                // Unity's front face is clockwise seen from outside, i.e. Cross(b - a, c - a) points out.
                if (Vector3.Dot(Vector3.Cross(b - a, c - a), outward) < 0f)
                {
                    (b, c) = (c, b);
                }
                int start = _vertices.Count;
                _vertices.Add(a);
                _vertices.Add(b);
                _vertices.Add(c);
                _triangles.Add(start);
                _triangles.Add(start + 1);
                _triangles.Add(start + 2);
            }

            public Mesh Build(string name)
            {
                var mesh = new Mesh { name = name };
                mesh.SetVertices(_vertices);
                mesh.SetTriangles(_triangles, 0);
                mesh.RecalculateNormals();
                mesh.RecalculateBounds();
                return mesh;
            }
        }
    }
}
