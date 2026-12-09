// Floor meshes from room polygons (S3-B23, phase P1).
//
// Ear clipping on the XZ plane; the polygon may be concave (an L-shaped room) but must be simple.
// Winding is normalised so the floor faces +y. Deterministic: the result depends only on the
// vertex list.

using System;
using System.Collections.Generic;
using UnityEngine;

namespace SceneLab.V2.Scene
{
    public static class PolygonMesh
    {
        /// <summary>Signed area in XZ (positive when counter-clockwise seen from +y).</summary>
        public static double SignedArea(IReadOnlyList<Vector2> points)
        {
            double area = 0.0;
            for (int i = 0; i < points.Count; i++)
            {
                var a = points[i];
                var b = points[(i + 1) % points.Count];
                area += (double)a.x * b.y - (double)b.x * a.y;
            }
            return area * 0.5;
        }

        /// <summary>Triangle indices into <paramref name="points"/> (x, z), wound to face +y in Unity.</summary>
        public static List<int> Triangulate(IReadOnlyList<Vector2> points)
        {
            int n = points.Count;
            if (n < 3)
            {
                throw new ArgumentException("a room polygon needs at least 3 vertices");
            }
            var order = new List<int>(n);
            bool counterClockwise = SignedArea(points) > 0;
            for (int i = 0; i < n; i++)
            {
                order.Add(counterClockwise ? i : n - 1 - i);
            }
            var triangles = new List<int>(3 * (n - 2));
            int guard = 0;
            while (order.Count > 3)
            {
                if (++guard > 4 * n * n)
                {
                    throw new ArgumentException("the room polygon is not simple (ear clipping did not converge)");
                }
                bool clipped = false;
                for (int i = 0; i < order.Count; i++)
                {
                    int prev = order[(i + order.Count - 1) % order.Count];
                    int curr = order[i];
                    int next = order[(i + 1) % order.Count];
                    if (!IsEar(points, order, prev, curr, next))
                    {
                        continue;
                    }
                    AddTriangle(triangles, prev, curr, next);
                    order.RemoveAt(i);
                    clipped = true;
                    break;
                }
                if (!clipped)
                {
                    throw new ArgumentException("the room polygon is not simple (no ear found)");
                }
            }
            AddTriangle(triangles, order[0], order[1], order[2]);
            return triangles;
        }

        // Counter-clockwise in (x, z) seen from +y is clockwise in Unity's left-handed view from
        // above, which is the front face for a +y normal; emit as is.
        private static void AddTriangle(List<int> triangles, int a, int b, int c)
        {
            triangles.Add(a);
            triangles.Add(c);
            triangles.Add(b);
        }

        private static bool IsEar(IReadOnlyList<Vector2> p, List<int> order, int prev, int curr, int next)
        {
            if (Cross(p[prev], p[curr], p[next]) <= 1e-12)
            {
                return false;
            }
            foreach (int other in order)
            {
                if (other == prev || other == curr || other == next)
                {
                    continue;
                }
                if (Inside(p[other], p[prev], p[curr], p[next]))
                {
                    return false;
                }
            }
            return true;
        }

        private static double Cross(Vector2 a, Vector2 b, Vector2 c)
        {
            return ((double)b.x - a.x) * ((double)c.y - a.y) - ((double)b.y - a.y) * ((double)c.x - a.x);
        }

        private static bool Inside(Vector2 q, Vector2 a, Vector2 b, Vector2 c)
        {
            return Cross(a, b, q) >= 0 && Cross(b, c, q) >= 0 && Cross(c, a, q) >= 0;
        }

        /// <summary>A flat floor slab top at y = <paramref name="topY"/>.</summary>
        public static Mesh Floor(string name, IReadOnlyList<Vector2> points, float topY)
        {
            var vertices = new Vector3[points.Count];
            var normals = new Vector3[points.Count];
            var uvs = new Vector2[points.Count];
            for (int i = 0; i < points.Count; i++)
            {
                vertices[i] = new Vector3(points[i].x, topY, points[i].y);
                normals[i] = Vector3.up;
                uvs[i] = points[i];
            }
            var mesh = new Mesh { name = name };
            mesh.vertices = vertices;
            mesh.normals = normals;
            mesh.uv = uvs;
            mesh.triangles = Triangulate(points).ToArray();
            mesh.RecalculateBounds();
            return mesh;
        }
    }
}
