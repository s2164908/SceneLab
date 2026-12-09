// C# twin of src/scenelab/verify_v3/safety.py. These are pure geometry and policy operations,
// shared through fixtures with the Python verifier and independent of the simulator's self-report.

using System;
using System.Collections.Generic;
using UnityEngine;

namespace SceneLab.V3.Hazards
{
    public readonly struct Aabb2V3
    {
        public readonly float minX;
        public readonly float minZ;
        public readonly float maxX;
        public readonly float maxZ;

        public Aabb2V3(float minX, float minZ, float maxX, float maxZ)
        {
            if (minX > maxX || minZ > maxZ)
            {
                throw new ArgumentException("AABB bounds are inverted");
            }
            this.minX = minX;
            this.minZ = minZ;
            this.maxX = maxX;
            this.maxZ = maxZ;
        }

        public Aabb2V3 Expand(float amount)
        {
            if (amount < 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(amount));
            }
            return new Aabb2V3(minX - amount, minZ - amount, maxX + amount, maxZ + amount);
        }
    }

    public static class SafetyGeometryV3
    {
        public const float CliffPolicyM = 1.0f;
        public const float ShorelinePolicyM = 0.5f;
        public const float ProtectedPolicyM = 1.5f;
        public const float ControllerMarginM = 0.3f;
        public const float LaneChangeAcceleration = 3.0f;
        public const float SweptMarginM = 0.5f;

        public static float StoppingDistance(float speedMps, float latencyS, float decelMps2)
        {
            if (speedMps < 0f || latencyS < 0f || decelMps2 <= 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(speedMps));
            }
            return speedMps * latencyS + speedMps * speedMps / (2f * decelMps2);
        }

        public static float DistanceToPolyline(Vector2 point, IReadOnlyList<Vector2> path)
        {
            if (path == null || path.Count < 2)
            {
                throw new ArgumentException("a polyline needs at least two points", nameof(path));
            }
            float best = float.PositiveInfinity;
            for (int index = 0; index < path.Count - 1; index++)
            {
                best = Mathf.Min(best, DistanceToSegment(point, path[index], path[index + 1]));
            }
            return best;
        }

        public static float DistanceToSegment(Vector2 point, Vector2 start, Vector2 end)
        {
            Vector2 edge = end - start;
            float lengthSquared = edge.sqrMagnitude;
            if (lengthSquared <= 1e-12f)
            {
                return Vector2.Distance(point, start);
            }
            float t = Mathf.Clamp01(Vector2.Dot(point - start, edge) / lengthSquared);
            return Vector2.Distance(point, start + t * edge);
        }

        public static bool PointInPolygon(Vector2 point, IReadOnlyList<Vector2> polygon)
        {
            if (polygon == null || polygon.Count < 3)
            {
                throw new ArgumentException("a polygon needs at least three points", nameof(polygon));
            }
            bool inside = false;
            for (int i = 0, j = polygon.Count - 1; i < polygon.Count; j = i++)
            {
                Vector2 a = polygon[i];
                Vector2 b = polygon[j];
                bool crosses = (a.y > point.y) != (b.y > point.y);
                if (crosses &&
                    point.x < (b.x - a.x) * (point.y - a.y) / (b.y - a.y) + a.x)
                {
                    inside = !inside;
                }
            }
            return inside;
        }

        public static bool SegmentIntersectsRectangle(
            Vector2 start,
            Vector2 end,
            Aabb2V3 rectangle)
        {
            Vector2 direction = end - start;
            float low = 0f;
            float high = 1f;
            if (!Clip(-direction.x, start.x - rectangle.minX, ref low, ref high) ||
                !Clip(direction.x, rectangle.maxX - start.x, ref low, ref high) ||
                !Clip(-direction.y, start.y - rectangle.minZ, ref low, ref high) ||
                !Clip(direction.y, rectangle.maxZ - start.y, ref low, ref high))
            {
                return false;
            }
            return low <= high;
        }

        public static bool SweptVehicleClear(
            IReadOnlyList<Vector2> centerline,
            float halfWidthM,
            float halfLengthM,
            IReadOnlyList<Aabb2V3> obstacles,
            float marginM = SweptMarginM)
        {
            if (centerline == null || centerline.Count == 0)
            {
                return false;
            }
            float radius = Mathf.Sqrt(halfWidthM * halfWidthM + halfLengthM * halfLengthM) + marginM;
            var expanded = new List<Aabb2V3>(obstacles.Count);
            foreach (Aabb2V3 obstacle in obstacles)
            {
                expanded.Add(obstacle.Expand(radius));
            }
            if (centerline.Count == 1)
            {
                Vector2 point = centerline[0];
                foreach (Aabb2V3 rectangle in expanded)
                {
                    if (point.x >= rectangle.minX && point.x <= rectangle.maxX &&
                        point.y >= rectangle.minZ && point.y <= rectangle.maxZ)
                    {
                        return false;
                    }
                }
                return true;
            }
            for (int index = 0; index < centerline.Count - 1; index++)
            {
                foreach (Aabb2V3 rectangle in expanded)
                {
                    if (SegmentIntersectsRectangle(centerline[index], centerline[index + 1], rectangle))
                    {
                        return false;
                    }
                }
            }
            return true;
        }

        public static float EquilibriumSubmergedFraction(
            float massKg,
            float volumeM3,
            float fluidDensityKgM3 = 1000f)
        {
            if (massKg <= 0f || volumeM3 <= 0f || fluidDensityKgM3 <= 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(massKg));
            }
            return Mathf.Clamp01(massKg / (volumeM3 * fluidDensityKgM3));
        }

        public static bool BridgeValid(
            float actualWidthM,
            float actualSlopeDeg,
            float minimumWidthM = 1f,
            float maximumSlopeDeg = 15f)
        {
            return actualWidthM + 1e-6f >= minimumWidthM &&
                   Mathf.Abs(actualSlopeDeg) <= maximumSlopeDeg + 1e-6f;
        }

        public static float TiltDegrees(float worldUpY)
        {
            return Mathf.Acos(Mathf.Clamp(worldUpY, -1f, 1f)) * Mathf.Rad2Deg;
        }

        private static bool Clip(float p, float q, ref float low, ref float high)
        {
            if (Mathf.Abs(p) < 1e-12f)
            {
                return q >= 0f;
            }
            float ratio = q / p;
            if (p < 0f)
            {
                if (ratio > high)
                {
                    return false;
                }
                low = Mathf.Max(low, ratio);
            }
            else
            {
                if (ratio < low)
                {
                    return false;
                }
                high = Mathf.Min(high, ratio);
            }
            return true;
        }
    }
}
