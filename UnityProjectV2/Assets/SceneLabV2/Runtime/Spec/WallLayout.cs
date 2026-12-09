// Room walls from polygons and openings (S3-B23, phase P1).
//
// The Python pre-check treats walls as zero-thickness polygon edges (precheck.wall_pieces). Unity
// needs solid walls, laid out so that every room's interior still ends at its polygon edges:
//   - an edge with a room on one side only is an exterior wall, 0.1 m thick, placed on the outer
//     side so its inner face lies on the edge;
//   - an edge two rooms share is a 0.02 m partition centred on the line (0.01 m into each room).
// Edges are grouped by the infinite line they lie on, so a wall that two rooms share only in part,
// and an opening that must cut "any collinear wall of a neighbouring room" (schemas/v2/README.md),
// are handled on one axis. A door (sill_m = 0) removes the wall from the floor to its top; a window
// leaves the wall below its sill and above its top. Pure C#, deterministic, no UnityEngine.

using System;
using System.Collections.Generic;
using System.Globalization;

namespace SceneLab.V2.Spec
{
    public sealed class WallPiece
    {
        /// <summary>Box centre on the floor plane and its vertical extent (metres).</summary>
        public double CenterX;
        public double CenterZ;
        public double Bottom;
        public double Top;
        /// <summary>Length along the wall, thickness across it; local +z of the box runs along the wall.</summary>
        public double Length;
        public double Thickness;
        public double YawDeg;
        public bool Shared;
    }

    public sealed class OpeningPlacement
    {
        public string Id;
        public double CenterX;
        public double CenterZ;
        public double YawDeg;
        public double Bottom;
        public double Top;
        public double Width;
    }

    public sealed class WallLayoutResult
    {
        public readonly List<WallPiece> Pieces = new List<WallPiece>();
        public readonly List<OpeningPlacement> Openings = new List<OpeningPlacement>();
    }

    public static class WallLayout
    {
        public const double ExteriorThicknessM = 0.1;
        public const double PartitionThicknessM = 0.02;
        private const double Eps = 1e-6;

        private sealed class Line
        {
            public double Dx;
            public double Dz;
            public double Nx;
            public double Nz;
            public double C;
            public readonly List<Interval> Intervals = new List<Interval>();
            public readonly List<Gap> Gaps = new List<Gap>();
        }

        private struct Interval
        {
            public double From;
            public double To;
            public int Side;
            public double Height;
        }

        private struct Gap
        {
            public double From;
            public double To;
            public double Bottom;
            public double Top;
        }

        public static WallLayoutResult Compute(RoomShellDto shell)
        {
            var lines = new SortedDictionary<string, Line>(StringComparer.Ordinal);
            var result = new WallLayoutResult();
            foreach (var room in shell.rooms)
            {
                var poly = room.Value.polygon;
                bool interiorLeft = MotifExpansion.SignedArea(poly) > 0;
                for (int i = 0; i < poly.Count; i++)
                {
                    var a = poly[i];
                    var b = poly[(i + 1) % poly.Count];
                    var line = LineOf(lines, a, b, out double dx, out double dz);
                    // The room's interior normal, compared with the line's left normal.
                    double inx = interiorLeft ? -dz : dz;
                    double inz = interiorLeft ? dx : -dx;
                    int side = inx * line.Nx + inz * line.Nz > 0 ? 1 : -1;
                    double ta = a.x * line.Dx + a.z * line.Dz;
                    double tb = b.x * line.Dx + b.z * line.Dz;
                    line.Intervals.Add(new Interval
                    {
                        From = Math.Min(ta, tb),
                        To = Math.Max(ta, tb),
                        Side = side,
                        Height = room.Value.height_m,
                    });
                }
            }
            foreach (var entry in shell.openings)
            {
                var opening = entry.Value;
                if (!shell.rooms.TryGetValue(opening.wall_ref.room_id, out var room) || opening.wall_ref.edge < 0
                    || opening.wall_ref.edge >= room.polygon.Count)
                {
                    throw new ArgumentException($"/shell/openings/{entry.Key}/wall_ref names no edge of an existing room");
                }
                int edge = (int)opening.wall_ref.edge;
                var a = room.polygon[edge];
                var b = room.polygon[(edge + 1) % room.polygon.Count];
                var line = LineOf(lines, a, b, out double dx, out double dz);
                double px = a.x + opening.wall_ref.offset_m * dx;
                double pz = a.z + opening.wall_ref.offset_m * dz;
                double t = px * line.Dx + pz * line.Dz;
                double half = opening.width_m / 2;
                line.Gaps.Add(new Gap { From = t - half, To = t + half, Bottom = opening.sill_m, Top = opening.sill_m + opening.height_m });
                result.Openings.Add(new OpeningPlacement
                {
                    Id = entry.Key,
                    CenterX = px,
                    CenterZ = pz,
                    YawDeg = Math.Atan2(line.Dx, line.Dz) * (180.0 / Math.PI),
                    Bottom = opening.sill_m,
                    Top = opening.sill_m + opening.height_m,
                    Width = opening.width_m,
                });
            }
            foreach (var line in lines.Values)
            {
                Lay(line, result);
            }
            return result;
        }

        private static Line LineOf(SortedDictionary<string, Line> lines, Vec2Dto a, Vec2Dto b, out double dx, out double dz)
        {
            double length = MotifExpansion.Hypot(b.x - a.x, b.z - a.z);
            if (length < Eps)
            {
                throw new ArgumentException("a room polygon has a zero-length edge");
            }
            dx = (b.x - a.x) / length;
            dz = (b.z - a.z) / length;
            double cx = dx;
            double cz = dz;
            if (cx < -1e-12 || (Math.Abs(cx) <= 1e-12 && cz < 0))
            {
                cx = -cx;
                cz = -cz;
            }
            double nx = -cz;
            double nz = cx;
            double c = nx * a.x + nz * a.z;
            string key = Fixed(cx, "F6") + "," + Fixed(cz, "F6") + "," + Fixed(c, "F4");
            if (!lines.TryGetValue(key, out var line))
            {
                line = new Line { Dx = cx, Dz = cz, Nx = nx, Nz = nz, C = c };
                lines.Add(key, line);
            }
            return line;
        }

        private static string Fixed(double value, string format)
        {
            string text = value.ToString(format, CultureInfo.InvariantCulture);
            return text.StartsWith("-", StringComparison.Ordinal) && double.Parse(text, CultureInfo.InvariantCulture) == 0.0
                ? text.Substring(1)
                : text;
        }

        private static void Lay(Line line, WallLayoutResult result)
        {
            var cuts = new List<double>();
            foreach (var interval in line.Intervals)
            {
                cuts.Add(interval.From);
                cuts.Add(interval.To);
            }
            foreach (var gap in line.Gaps)
            {
                cuts.Add(gap.From);
                cuts.Add(gap.To);
            }
            cuts.Sort();
            var unique = new List<double>();
            foreach (double cut in cuts)
            {
                if (unique.Count == 0 || cut - unique[unique.Count - 1] > Eps)
                {
                    unique.Add(cut);
                }
            }
            // Elementary spans between consecutive cuts, classified, then merged when alike.
            Span open = null;
            for (int i = 0; i + 1 < unique.Count; i++)
            {
                double from = unique[i];
                double to = unique[i + 1];
                double mid = 0.5 * (from + to);
                bool plus = false;
                bool minus = false;
                double height = 0.0;
                foreach (var interval in line.Intervals)
                {
                    if (interval.From - Eps <= mid && mid <= interval.To + Eps)
                    {
                        plus |= interval.Side > 0;
                        minus |= interval.Side < 0;
                        height = Math.Max(height, interval.Height);
                    }
                }
                var solid = new List<double[]>();
                if (plus || minus)
                {
                    solid.Add(new[] { 0.0, height });
                    foreach (var gap in line.Gaps)
                    {
                        if (gap.From - Eps <= mid && mid <= gap.To + Eps)
                        {
                            solid = Subtract(solid, gap.Bottom, Math.Min(gap.Top, height));
                        }
                    }
                }
                var span = new Span { From = from, To = to, Plus = plus, Minus = minus, Solid = solid };
                if (open != null && open.Alike(span) && Math.Abs(open.To - from) <= Eps)
                {
                    open.To = to;
                    continue;
                }
                Emit(open, line, result);
                open = span;
            }
            Emit(open, line, result);
        }

        private sealed class Span
        {
            public double From;
            public double To;
            public bool Plus;
            public bool Minus;
            public List<double[]> Solid;

            public bool Alike(Span other)
            {
                if (Plus != other.Plus || Minus != other.Minus || Solid.Count != other.Solid.Count)
                {
                    return false;
                }
                for (int i = 0; i < Solid.Count; i++)
                {
                    if (Math.Abs(Solid[i][0] - other.Solid[i][0]) > Eps || Math.Abs(Solid[i][1] - other.Solid[i][1]) > Eps)
                    {
                        return false;
                    }
                }
                return true;
            }
        }

        private static List<double[]> Subtract(List<double[]> ranges, double bottom, double top)
        {
            var result = new List<double[]>();
            foreach (var range in ranges)
            {
                if (top <= range[0] + Eps || bottom >= range[1] - Eps)
                {
                    result.Add(range);
                    continue;
                }
                if (bottom > range[0] + Eps)
                {
                    result.Add(new[] { range[0], bottom });
                }
                if (top < range[1] - Eps)
                {
                    result.Add(new[] { top, range[1] });
                }
            }
            return result;
        }

        private static void Emit(Span span, Line line, WallLayoutResult result)
        {
            if (span == null || !(span.Plus || span.Minus) || span.To - span.From <= Eps)
            {
                return;
            }
            bool shared = span.Plus && span.Minus;
            double thickness = shared ? PartitionThicknessM : ExteriorThicknessM;
            // An exterior wall goes on the side away from its room.
            double offset = shared ? 0.0 : span.Plus ? -ExteriorThicknessM / 2 : ExteriorThicknessM / 2;
            double t = 0.5 * (span.From + span.To);
            double baseX = line.Dx * t + line.Nx * line.C;
            double baseZ = line.Dz * t + line.Nz * line.C;
            foreach (var range in span.Solid)
            {
                if (range[1] - range[0] <= Eps)
                {
                    continue;
                }
                result.Pieces.Add(new WallPiece
                {
                    CenterX = baseX + line.Nx * offset,
                    CenterZ = baseZ + line.Nz * offset,
                    Bottom = range[0],
                    Top = range[1],
                    Length = span.To - span.From,
                    Thickness = thickness,
                    YawDeg = Math.Atan2(line.Dx, line.Dz) * (180.0 / Math.PI),
                    Shared = shared,
                });
            }
        }
    }
}
