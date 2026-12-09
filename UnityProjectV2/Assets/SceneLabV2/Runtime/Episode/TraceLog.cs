// The episode traces E1's verifier reads (S3-B27; 05 §12.1): trace_header.json, objects.jsonl,
// navtrace.jsonl and lights.jsonl, in the shapes of schemas/v2/{TraceHeader,ObjectSample,NavSample,
// LightSample}.json. One canonical JSON object per line (sorted keys, Python's float repr), metres, the
// Unity frame, yaw about +y, t = 0 at the end of the 2 s pre-roll. Values are rounded to 1e-6 and clamped
// to the schemas' ranges (positions to +-100 m, angles to +-360 degrees); a clamp is counted, so the
// receipt can say that the trace was cut. No UnityEngine dependency (tools/SceneSpecV2Check compiles it).

using System;
using System.Collections.Generic;
using System.Text;
using SceneLab.V2.Json;
using SceneLab.V2.Spec;

namespace SceneLab.V2.Episode
{
    public sealed class TraceLog
    {
        /// <summary>objects.jsonl and navtrace.jsonl are sampled every 0.5 s; lights.jsonl every step.</summary>
        public const double PeriodS = 0.5;
        public const int MaxCorners = 256;
        public const double PositionLimitM = 100.0;
        public const double AngleLimitDeg = 360.0;
        public const double TimeMinS = -2.0;
        public const double TimeMaxS = 32.0;

        private readonly StringBuilder _objects = new StringBuilder();
        private readonly StringBuilder _nav = new StringBuilder();
        private readonly StringBuilder _lights = new StringBuilder();

        public int ObjectLines { get; private set; }
        public int NavLines { get; private set; }
        public int LightLines { get; private set; }

        /// <summary>How many values were cut to the schema range; a non-zero count is reported in the receipt.</summary>
        public int Clamped { get; private set; }

        public string Objects => _objects.ToString();
        public string Nav => _nav.ToString();
        public string Lights => _lights.ToString();

        public static string Header(string specSha256, long episodeSeed, bool simulated)
        {
            return JsonValue.NewObject()
                .Set("spec_sha256", specSha256)
                .Set("episode_seed", episodeSeed)
                .Set("simulated", simulated)
                .ToCanonicalString() + "\n";
        }

        public void AddObject(double t, string id, Vec3Dto center, Vec3Dto halfExtents, double yawDeg)
        {
            var line = JsonValue.NewObject()
                .Set("t", Time(t))
                .Set("id", Id(id))
                .Set("center", Vector(center))
                .Set("half_extents", Vector(halfExtents))
                .Set("yaw_deg", Angle(yawDeg));
            _objects.Append(line.ToCanonicalString()).Append('\n');
            ObjectLines++;
        }

        public void AddNav(double t, string robotId, Vec3Dto position, double yawDeg, double speedMS, string pathStatus, IList<Vec3Dto> corners)
        {
            if (Array.IndexOf(TelemetryColumns.PathStatuses, pathStatus) < 0)
            {
                throw new ArgumentException($"{pathStatus} is not a path status ({string.Join(", ", TelemetryColumns.PathStatuses)})");
            }
            var list = JsonValue.NewArray();
            int count = Math.Min(corners == null ? 0 : corners.Count, MaxCorners);
            for (int i = 0; i < count; i++)
            {
                list.Add(Vector(corners[i]));
            }
            var line = JsonValue.NewObject()
                .Set("t", Time(t))
                .Set("robot_id", Id(robotId))
                .Set("position", Vector(position))
                .Set("yaw_deg", Angle(yawDeg))
                .Set("speed_m_s", Math.Min(20.0, Math.Max(0.0, Round(speedMS))))
                .Set("path_status", pathStatus)
                .Set("corners", list);
            _nav.Append(line.ToCanonicalString()).Append('\n');
            NavLines++;
        }

        public void AddLight(double t, string lightId, Vec3Dto position, double yawDeg, double pitchDeg, double rollDeg)
        {
            var line = JsonValue.NewObject()
                .Set("t", Time(t))
                .Set("light_id", Id(lightId))
                .Set("position", Vector(position))
                .Set("yaw_deg", Angle(yawDeg))
                .Set("pitch_deg", Angle(pitchDeg))
                .Set("roll_deg", Angle(rollDeg));
            _lights.Append(line.ToCanonicalString()).Append('\n');
            LightLines++;
        }

        private static double Round(double value)
        {
            if (double.IsNaN(value) || double.IsInfinity(value))
            {
                throw new InvalidOperationException("a trace value is not finite");
            }
            double rounded = Math.Round(value, 6);
            return rounded == 0.0 ? 0.0 : rounded;
        }

        private double Time(double t)
        {
            double rounded = Round(t);
            if (rounded < TimeMinS || rounded > TimeMaxS)
            {
                throw new InvalidOperationException($"trace time {rounded} is outside the pre-roll and the episode");
            }
            return rounded;
        }

        private static string Id(string id)
        {
            if (string.IsNullOrEmpty(id) || id.Length > 64)
            {
                throw new InvalidOperationException($"trace id '{id}' is empty or longer than 64 characters");
            }
            return id;
        }

        private double Clamp(double value, double limit)
        {
            double rounded = Round(value);
            if (rounded > limit)
            {
                Clamped++;
                return limit;
            }
            if (rounded < -limit)
            {
                Clamped++;
                return -limit;
            }
            return rounded;
        }

        private double Angle(double degrees) => Clamp(degrees, AngleLimitDeg);

        private JsonValue Vector(Vec3Dto v)
        {
            return JsonValue.NewObject()
                .Set("x", Clamp(v.x, PositionLimitM))
                .Set("y", Clamp(v.y, PositionLimitM))
                .Set("z", Clamp(v.z, PositionLimitM));
        }
    }

    /// <summary>
    /// Progress along a path polyline in the ground plane, for the navigation columns of the telemetry:
    /// the length left from the robot to the end of the path and the next corner it heads for
    /// (NavMeshAgent.remainingDistance's definition, measured from the nearest point of the path).
    /// </summary>
    public static class PathProgress
    {
        public struct Point
        {
            public double X;
            public double Z;
        }

        /// <summary>
        /// remaining is the distance from (px, pz) to its nearest point on the polyline plus the polyline's
        /// length from that point to its end; nextCorner is the index of the corner at the end of that segment
        /// (0 for a one-point path). An empty path gives 0 and -1.
        /// </summary>
        public static void Locate(Point[] corners, int count, double px, double pz, out double remaining, out int nextCorner)
        {
            if (count <= 0)
            {
                remaining = 0.0;
                nextCorner = -1;
                return;
            }
            if (count == 1)
            {
                remaining = Distance(corners[0].X, corners[0].Z, px, pz);
                nextCorner = 0;
                return;
            }
            double best = double.PositiveInfinity;
            int segment = 0;
            double along = 0.0;
            for (int i = 0; i + 1 < count; i++)
            {
                double dx = corners[i + 1].X - corners[i].X;
                double dz = corners[i + 1].Z - corners[i].Z;
                double lengthSq = dx * dx + dz * dz;
                double u = lengthSq < 1e-18 ? 0.0 : Math.Max(0.0, Math.Min(1.0, ((px - corners[i].X) * dx + (pz - corners[i].Z) * dz) / lengthSq));
                double d = Distance(corners[i].X + u * dx, corners[i].Z + u * dz, px, pz);
                if (d < best - 1e-12)
                {
                    best = d;
                    segment = i;
                    along = u;
                }
            }
            double left = (1.0 - along) * Distance(corners[segment].X, corners[segment].Z, corners[segment + 1].X, corners[segment + 1].Z);
            for (int i = segment + 1; i + 1 < count; i++)
            {
                left += Distance(corners[i].X, corners[i].Z, corners[i + 1].X, corners[i + 1].Z);
            }
            remaining = best + left;
            nextCorner = segment + 1;
        }

        private static double Distance(double ax, double az, double bx, double bz)
        {
            double dx = ax - bx;
            double dz = az - bz;
            return Math.Sqrt(dx * dx + dz * dz);
        }
    }
}
