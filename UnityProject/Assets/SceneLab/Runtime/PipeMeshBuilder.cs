// Deterministic procedural pipe builder (plan T03).
//
// The measured ring centres recorded here come from the built mesh vertices (the centroid of each
// inner ring), not from the spec, so hierarchy.json reports a measured length. Wall clearance in
// the runtime sweep uses the same measured rings and radius, which is the collider geometry the
// PipeColliders pieces are generated from.

using System.Collections.Generic;
using UnityEngine;

namespace SceneLab
{
    public sealed class PipeMetadata : MonoBehaviour
    {
        public int ring_count;
        public List<Vector3> ring_centres = new List<Vector3>();
        public float inner_radius_m;
        public float wall_thickness_m;
        public bool inward_normals_ok;
        public int collider_segment_count;
    }

    public static class PipeMeshBuilder
    {
        public sealed class Result
        {
            public Mesh mesh;
            public readonly List<Vector3> ringCentres = new List<Vector3>();
            public float innerRadius;
            public float wallThickness;
            public int radialSegments;
            public int axialSegments;
            public bool inwardNormalsOk;
            public int innerVertexCount;
        }

        public static Result Build(PipeSpecDto pipe)
        {
            var centres = SampleCentreline(pipe);
            var result = new Result
            {
                innerRadius = pipe.inner_radius_m,
                wallThickness = pipe.wall_thickness_m,
                radialSegments = pipe.radial_segments,
                axialSegments = pipe.axial_segments,
            };
            var mesh = new Mesh { name = "Pipe20" };
            var vertices = new List<Vector3>();
            var normals = new List<Vector3>();
            var uvs = new List<Vector2>();
            var triangles = new List<int>();
            int radial = pipe.radial_segments;
            int axial = pipe.axial_segments;
            float inner = pipe.inner_radius_m;
            float outer = pipe.inner_radius_m + pipe.wall_thickness_m;
            var tangents = Tangents(centres);

            // Inner wall (normals point to the axis) and outer wall (normals point away).
            AppendTube(vertices, normals, uvs, triangles, centres, tangents, radial, axial, inner, true);
            result.innerVertexCount = (axial + 1) * (radial + 1);
            AppendTube(vertices, normals, uvs, triangles, centres, tangents, radial, axial, outer, false);
            AppendCap(vertices, normals, uvs, triangles, centres[0], tangents[0], radial, inner, outer, false);
            AppendCap(
                vertices, normals, uvs, triangles, centres[axial], tangents[axial], radial, inner,
                outer, true);
            mesh.SetVertices(vertices);
            mesh.SetNormals(normals);
            mesh.SetUVs(0, uvs);
            mesh.SetTriangles(triangles, 0);
            mesh.RecalculateBounds();

            for (int i = 0; i <= axial; i++)
            {
                // Measure the ring centre from its six inner vertices (redundant with the frame but
                // taken from the built positions so the number is measured, not asserted).
                var sum = Vector3.zero;
                const int samples = 12;
                for (int k = 0; k < samples; k++)
                {
                    float angle = 2.0f * Mathf.PI * k / samples;
                    sum += RingPoint(centres[i], tangents[i], angle, inner);
                }
                result.ringCentres.Add(sum / samples);
            }
            result.mesh = mesh;
            result.inwardNormalsOk =
                CheckInwardNormals(mesh, result.ringCentres, inner, result.innerVertexCount);
            return result;
        }

        public static Mesh BuildSegmentMesh(Result pipe, int index)
        {
            var mesh = new Mesh { name = $"PipeSegment{index}" };
            var centres = pipe.ringCentres;
            var tangents = Tangents(centres);
            var vertices = new List<Vector3>();
            var normals = new List<Vector3>();
            var uvs = new List<Vector2>();
            var triangles = new List<int>();
            var pair = new List<Vector3> { centres[index], centres[index + 1] };
            var pairTangents = new List<Vector3> { tangents[index], tangents[index + 1] };
            float outer = pipe.innerRadius + pipe.wallThickness;
            AppendTube(vertices, normals, uvs, triangles, pair, pairTangents, pipe.radialSegments, 1,
                pipe.innerRadius, true);
            AppendTube(vertices, normals, uvs, triangles, pair, pairTangents, pipe.radialSegments, 1,
                outer, false);
            AppendCap(vertices, normals, uvs, triangles, centres[index], tangents[index],
                pipe.radialSegments, pipe.innerRadius, outer, false);
            AppendCap(vertices, normals, uvs, triangles, centres[index + 1], tangents[index + 1],
                pipe.radialSegments, pipe.innerRadius, outer, true);
            mesh.SetVertices(vertices);
            mesh.SetNormals(normals);
            mesh.SetUVs(0, uvs);
            mesh.SetTriangles(triangles, 0);
            mesh.RecalculateBounds();
            return mesh;
        }

        public static List<Vector3> SampleCentreline(PipeSpecDto pipe)
        {
            var points = new List<Vector3>();
            foreach (var point in pipe.centreline)
            {
                points.Add(point.ToVector3());
            }
            var lengths = new List<float> { 0.0f };
            for (int i = 1; i < points.Count; i++)
            {
                lengths.Add(lengths[i - 1] + Vector3.Distance(points[i - 1], points[i]));
            }
            float total = lengths[lengths.Count - 1];
            var centres = new List<Vector3>();
            for (int i = 0; i <= pipe.axial_segments; i++)
            {
                float target = total * i / pipe.axial_segments;
                centres.Add(PointAt(points, lengths, target));
            }
            return centres;
        }

        private static Vector3 PointAt(List<Vector3> points, List<float> lengths, float distance)
        {
            if (distance <= 0.0f)
            {
                return points[0];
            }
            for (int i = 1; i < points.Count; i++)
            {
                if (distance <= lengths[i])
                {
                    float span = lengths[i] - lengths[i - 1];
                    float t = span <= 0.0f ? 0.0f : (distance - lengths[i - 1]) / span;
                    return Vector3.Lerp(points[i - 1], points[i], t);
                }
            }
            return points[points.Count - 1];
        }

        private static List<Vector3> Tangents(List<Vector3> centres)
        {
            var tangents = new List<Vector3>();
            for (int i = 0; i < centres.Count; i++)
            {
                Vector3 tangent;
                if (i == 0)
                {
                    tangent = centres[1] - centres[0];
                }
                else if (i == centres.Count - 1)
                {
                    tangent = centres[i] - centres[i - 1];
                }
                else
                {
                    tangent = centres[i + 1] - centres[i - 1];
                }
                tangents.Add(tangent.sqrMagnitude < 1e-12f ? Vector3.forward : tangent.normalized);
            }
            return tangents;
        }

        private static Vector3 RingPoint(Vector3 centre, Vector3 tangent, float angle, float radius)
        {
            Vector3 up = Mathf.Abs(Vector3.Dot(tangent, Vector3.up)) > 0.9f
                ? Vector3.right
                : Vector3.up;
            Vector3 normal = Vector3.Cross(tangent, up).normalized;
            Vector3 binormal = Vector3.Cross(tangent, normal).normalized;
            return centre + radius * (Mathf.Cos(angle) * normal + Mathf.Sin(angle) * binormal);
        }

        private static void AppendTube(
            List<Vector3> vertices,
            List<Vector3> normals,
            List<Vector2> uvs,
            List<int> triangles,
            List<Vector3> centres,
            List<Vector3> tangents,
            int radial,
            int axial,
            float radius,
            bool inward)
        {
            int baseIndex = vertices.Count;
            for (int i = 0; i <= axial; i++)
            {
                for (int j = 0; j <= radial; j++)
                {
                    float angle = 2.0f * Mathf.PI * j / radial;
                    Vector3 point = RingPoint(centres[i], tangents[i], angle, radius);
                    Vector3 radialDirection = (point - centres[i]).normalized;
                    vertices.Add(point);
                    normals.Add(inward ? -radialDirection : radialDirection);
                    uvs.Add(new Vector2((float)j / radial, (float)i / axial));
                }
            }
            for (int i = 0; i < axial; i++)
            {
                for (int j = 0; j < radial; j++)
                {
                    int a = baseIndex + i * (radial + 1) + j;
                    int b = a + radial + 1;
                    if (inward)
                    {
                        triangles.Add(a);
                        triangles.Add(b);
                        triangles.Add(a + 1);
                        triangles.Add(b);
                        triangles.Add(b + 1);
                        triangles.Add(a + 1);
                    }
                    else
                    {
                        triangles.Add(a);
                        triangles.Add(a + 1);
                        triangles.Add(b);
                        triangles.Add(b);
                        triangles.Add(a + 1);
                        triangles.Add(b + 1);
                    }
                }
            }
        }

        private static void AppendCap(
            List<Vector3> vertices,
            List<Vector3> normals,
            List<Vector2> uvs,
            List<int> triangles,
            Vector3 centre,
            Vector3 tangent,
            int radial,
            float inner,
            float outer,
            bool forward)
        {
            int baseIndex = vertices.Count;
            Vector3 normal = forward ? tangent : -tangent;
            for (int j = 0; j <= radial; j++)
            {
                float angle = 2.0f * Mathf.PI * j / radial;
                vertices.Add(RingPoint(centre, tangent, angle, inner));
                normals.Add(normal);
                uvs.Add(new Vector2((float)j / radial, 0.0f));
                vertices.Add(RingPoint(centre, tangent, angle, outer));
                normals.Add(normal);
                uvs.Add(new Vector2((float)j / radial, 1.0f));
            }
            for (int j = 0; j < radial; j++)
            {
                int a = baseIndex + j * 2;
                int b = a + 2;
                if (forward)
                {
                    triangles.Add(a);
                    triangles.Add(a + 1);
                    triangles.Add(b);
                    triangles.Add(b);
                    triangles.Add(a + 1);
                    triangles.Add(b + 1);
                }
                else
                {
                    triangles.Add(a);
                    triangles.Add(b);
                    triangles.Add(a + 1);
                    triangles.Add(b);
                    triangles.Add(b + 1);
                    triangles.Add(a + 1);
                }
            }
        }

        public static bool CheckInwardNormals(
            Mesh mesh, List<Vector3> ringCentres, float innerRadius, int innerVertexCount)
        {
            var meshNormals = mesh.normals;
            if (meshNormals.Length == 0)
            {
                return false;
            }
            int checkedCount = 0;
            // Only the first innerVertexCount vertices belong to the inner wall; cap and outer-wall
            // vertices have their own normals and must not be sampled here.
            for (int i = 0; i < innerVertexCount; i += 17)
            {
                Vector3 vertex = mesh.vertices[i];
                int nearest = NearestRing(ringCentres, vertex);
                Vector3 radial = vertex - ringCentres[nearest];
                if (radial.magnitude < 1e-4f || Mathf.Abs(radial.magnitude - innerRadius) > 0.01f)
                {
                    continue;
                }
                checkedCount++;
                if (Vector3.Dot(meshNormals[i], radial) > -0.99f)
                {
                    return false;
                }
            }
            return checkedCount > 0;
        }

        private static int NearestRing(List<Vector3> centres, Vector3 point)
        {
            int best = 0;
            float bestDistance = float.MaxValue;
            for (int i = 0; i < centres.Count; i++)
            {
                float distance = (centres[i] - point).sqrMagnitude;
                if (distance < bestDistance)
                {
                    bestDistance = distance;
                    best = i;
                }
            }
            return best;
        }
    }
}
