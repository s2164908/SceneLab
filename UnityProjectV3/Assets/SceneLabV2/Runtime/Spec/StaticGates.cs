// The static gates of a scene at t = 0 (S3-B28): box overlap, out of bounds, support and the straight route corridor.
//
// A port of scenelab.contracts.v2.precheck (the shared t = 0 pre-check, 03 section 7.6 and 05 section 9.1) and of the plane geometry it uses
// (scenelab.contracts.v2.geometry), pure C# with no UnityEngine so that the offline tool (tools/SceneSpecV2Check, command static-gates) compiles the same
// source and CI compares its findings with Python's on the fixtures and on seeded perturbations (tests/unity_v2/test_static_gates.py). The builder's P3
// runs the same check on the bodies it BUILT (the catalogue boxes' colliders as placed in the scene), so a placement the builder got wrong against the
// spec is a finding there; BodiesFromSpec is the spec's own geometry, the reference both are compared with.
// Everything works in the floor plane (x, z) with yaw-only boxes and the vertical interval of each body, the catalogue's collision boxes at their
// t = 0 poses (movers included), as the Python does; the thresholds are the Python's.

using System;
using System.Collections.Generic;

namespace SceneLab.V2.Spec
{
    /// <summary>A yaw-only box in the x-z plane with its vertical interval.</summary>
    public sealed class GateBody
    {
        public string Pointer;
        public string Ident;
        public double Cx;
        public double Cz;
        public double Hx;
        public double Hz;
        public double YawDeg;
        public double Y0;
        public double Y1;
        public bool IsRobot;
    }

    public sealed class GateFinding
    {
        public string Code;
        public string Pointer;
        public string Message;
    }

    public static class StaticGates
    {
        // From the registry the Python gates read (TestProfiles, generated from scenelab.verify_v2.registry): a penetration above H.static_penetration's threshold and
        // a support gap above H.support's fail. The parity test against the Python pre-check also guards that the registry and the pre-check's constants agree.
        public static readonly double OverlapTolM = TestProfiles.Threshold("H.static_penetration");
        public static readonly double SupportTolM = TestProfiles.Threshold("H.support");
        public const double WallSupportTolM = 0.02;
        public const double BoundsTolM = 0.01;
        public const double CorridorMarginM = 0.05;
        public const double FloorYM = 0.0;
        private const double Eps = 1e-9;

        // ---- bodies from the spec ---------------------------------------------------------------

        /// <summary>The spec's objects, then its motif members, as the Python pre-check builds them (the catalogue's boxes at their poses).</summary>
        public static List<GateBody> ObjectBodiesFromSpec(SceneSpecV2Dto spec, CatalogueV2Dto catalogue, IList<MotifMember> members)
        {
            var bodies = new List<GateBody>();
            foreach (var entry in spec.objects)
            {
                var size = catalogue.assets[entry.Value.asset_id].size_m;
                double s = entry.Value.transform.uniform_scale;
                var p = entry.Value.transform.position;
                bodies.Add(new GateBody
                {
                    Pointer = "/objects/" + entry.Key,
                    Ident = entry.Key,
                    Cx = p.x,
                    Cz = p.z,
                    Hx = size.x * s / 2,
                    Hz = size.z * s / 2,
                    YawDeg = entry.Value.transform.yaw_deg,
                    Y0 = p.y,
                    Y1 = p.y + size.y * s,
                });
            }
            foreach (var m in members)
            {
                var size = catalogue.assets[m.AssetId].size_m;
                bodies.Add(new GateBody
                {
                    Pointer = "/motifs/" + m.MotifId + "/params",
                    Ident = m.Id,
                    Cx = m.X,
                    Cz = m.Z,
                    Hx = size.x / 2,
                    Hz = size.z / 2,
                    YawDeg = m.YawDeg,
                    Y0 = m.Y,
                    Y1 = m.Y + size.y,
                });
            }
            return bodies;
        }

        /// <summary>The robots' catalogue footprint boxes at their spawn poses.</summary>
        public static List<GateBody> RobotBodiesFromSpec(SceneSpecV2Dto spec, CatalogueV2Dto catalogue)
        {
            var bodies = new List<GateBody>();
            foreach (var entry in spec.robots)
            {
                var info = catalogue.robot_prefabs[entry.Value.prefab_id];
                var p = entry.Value.spawn.position;
                bodies.Add(new GateBody
                {
                    Pointer = "/robots/" + entry.Key + "/spawn",
                    Ident = entry.Key,
                    Cx = p.x,
                    Cz = p.z,
                    Hx = info.half_width_m,
                    Hz = info.length_m / 2,
                    YawDeg = entry.Value.spawn.yaw_deg,
                    Y0 = p.y,
                    Y1 = p.y + info.height_m,
                    IsRobot = true,
                });
            }
            return bodies;
        }

        // ---- the check --------------------------------------------------------------------------

        public static List<GateFinding> Check(SceneSpecV2Dto spec, CatalogueV2Dto catalogue, IList<GateBody> objects, IList<GateBody> robots)
        {
            var errors = new List<GateFinding>();
            var bodies = new List<GateBody>(objects);
            bodies.AddRange(robots);
            var byId = new Dictionary<string, GateBody>(StringComparer.Ordinal);
            foreach (var body in bodies)
            {
                byId[body.Ident] = body;
            }

            // (1) Box overlap above 0.01 m at t = 0.
            for (int i = 0; i < bodies.Count; i++)
            {
                for (int j = i + 1; j < bodies.Count; j++)
                {
                    double depth = Math.Min(ObbOverlapDepth(bodies[i], bodies[j]), IntervalOverlap(bodies[i].Y0, bodies[i].Y1, bodies[j].Y0, bodies[j].Y1));
                    if (depth > OverlapTolM)
                    {
                        errors.Add(Finding(bodies[i].Pointer, "overlap", $"{bodies[i].Ident} and {bodies[j].Ident} overlap by {depth:0.000} m at t = 0"));
                    }
                }
            }

            // (2) Out of bounds: every footprint corner, and every robot route point.
            foreach (var body in bodies)
            {
                foreach (var corner in Corners(body))
                {
                    if (!InBounds(spec, corner.x, corner.z))
                    {
                        errors.Add(Finding(body.Pointer, "out_of_bounds", $"{body.Ident} leaves the shell at t = 0"));
                        break;
                    }
                }
            }
            foreach (var entry in spec.robots)
            {
                var goal = entry.Value.goal;
                if (!InBounds(spec, goal.x, goal.z))
                {
                    errors.Add(Finding("/robots/" + entry.Key + "/goal", "out_of_bounds", $"{entry.Key} goal is outside the shell"));
                }
                for (int k = 0; k < entry.Value.waypoints.Count; k++)
                {
                    var w = entry.Value.waypoints[k];
                    if (!InBounds(spec, w.x, w.z))
                    {
                        errors.Add(Finding("/robots/" + entry.Key + "/waypoints/" + k, "out_of_bounds", $"{entry.Key} waypoints is outside the shell"));
                    }
                }
            }

            // (3) Support.
            var room = spec.shell as RoomShellDto;
            var walls = room == null ? new List<Seg>() : WallPieces(room);
            foreach (var body in objects)
            {
                string kind = "floor";
                string refId = null;
                if (spec.objects.TryGetValue(body.Ident, out var obj))
                {
                    kind = obj.support.kind;
                    refId = obj.support.ref_id;
                }
                if (kind == "floor")
                {
                    double gap = body.Y0 - FloorYM;
                    if (Math.Abs(gap) > SupportTolM)
                    {
                        errors.Add(Finding(body.Pointer, "support", $"{body.Ident} should rest on the floor but is {gap:+0.000;-0.000} m off it"));
                    }
                }
                else if (kind == "instance" && refId != null && byId.TryGetValue(refId, out var under))
                {
                    double gap = body.Y0 - under.Y1;
                    bool centreInside = PointInPolygon(body.Cx, body.Cz, Corners(under), 0.0);
                    if (Math.Abs(gap) > SupportTolM || !centreInside)
                    {
                        errors.Add(Finding(body.Pointer, "support", $"{body.Ident} does not rest on {refId} (gap {gap:+0.000;-0.000} m, centre over it: {centreInside})"));
                    }
                }
                else if (kind == "wall" && room != null && refId != null && room.rooms.TryGetValue(refId, out var wallRoom))
                {
                    var poly = new List<Pt>();
                    foreach (var v in wallRoom.polygon)
                    {
                        poly.Add(new Pt(v.x, v.z));
                    }
                    double dist = double.PositiveInfinity;
                    for (int i = 0; i < poly.Count; i++)
                    {
                        dist = Math.Min(dist, SegmentObbDistance(poly[i], poly[(i + 1) % poly.Count], body));
                    }
                    if (dist > WallSupportTolM)
                    {
                        errors.Add(Finding(body.Pointer, "support", $"{body.Ident} is {dist:0.000} m from the nearest wall of {refId}"));
                    }
                }
            }

            // (4) Straight route-corridor clearance at t = 0 (no turn sweep).
            foreach (var entry in spec.robots)
            {
                var robot = entry.Value;
                var info = catalogue.robot_prefabs[robot.prefab_id];
                double half = info.half_width_m + CorridorMarginM;
                double band0 = robot.spawn.position.y;
                double band1 = robot.spawn.position.y + info.height_m;
                var route = new List<Pt> { new Pt(robot.spawn.position.x, robot.spawn.position.z) };
                foreach (var w in robot.waypoints)
                {
                    route.Add(new Pt(w.x, w.z));
                }
                route.Add(new Pt(robot.goal.x, robot.goal.z));
                for (int k = 0; k < route.Count - 1; k++)
                {
                    var rect = SegmentRect(route[k], route[k + 1], half);
                    if (rect == null)
                    {
                        continue;
                    }
                    string segPointer = "/robots/" + entry.Key + "/" + (robot.waypoints.Count > 0 ? "waypoints" : "goal");
                    foreach (var body in bodies)
                    {
                        if (body.Ident == entry.Key)
                        {
                            continue;
                        }
                        if (IntervalOverlap(band0, band1, body.Y0, body.Y1) <= OverlapTolM)
                        {
                            continue;
                        }
                        if (ObbOverlapDepth(rect, body) > 1e-6)
                        {
                            errors.Add(Finding(body.Pointer, "corridor", $"{body.Ident} blocks the straight corridor of {entry.Key} segment {k} (half-width {half:0.00} m)"));
                        }
                    }
                    foreach (var wall in walls)
                    {
                        if (SegmentHitsObb(wall.A, wall.B, rect, 1e-6))
                        {
                            errors.Add(Finding(segPointer, "corridor", $"a wall crosses the straight corridor of {entry.Key} segment {k} (half-width {half:0.00} m; doorway too narrow or missing)"));
                            break;
                        }
                    }
                }
            }
            return errors;
        }

        private static GateFinding Finding(string pointer, string code, string message)
        {
            return new GateFinding { Pointer = pointer, Code = code, Message = message };
        }

        // ---- the shell ---------------------------------------------------------------------------

        public readonly struct Pt
        {
            public readonly double x;
            public readonly double z;

            public Pt(double x, double z)
            {
                this.x = x;
                this.z = z;
            }
        }

        public readonly struct Seg
        {
            public readonly Pt A;
            public readonly Pt B;

            public Seg(Pt a, Pt b)
            {
                A = a;
                B = b;
            }
        }

        private static bool InBounds(SceneSpecV2Dto spec, double x, double z)
        {
            if (spec.shell is RoomShellDto room)
            {
                foreach (var r in room.rooms.Values)
                {
                    var poly = new List<Pt>();
                    foreach (var v in r.polygon)
                    {
                        poly.Add(new Pt(v.x, v.z));
                    }
                    if (PointInPolygon(x, z, poly, BoundsTolM))
                    {
                        return true;
                    }
                }
                return false;
            }
            if (spec.shell is YardShellDto yard)
            {
                return -BoundsTolM <= x && x <= yard.extent_m.x_m + BoundsTolM && -BoundsTolM <= z && z <= yard.extent_m.z_m + BoundsTolM;
            }
            return true;
        }

        /// <summary>Room walls as segments, with every doorway (an opening with no sill) cut out of each wall collinear with it.</summary>
        public static List<Seg> WallPieces(RoomShellDto shell)
        {
            var cuts = new List<Seg>();
            foreach (var opening in shell.openings.Values)
            {
                if (opening.sill_m > SupportTolM)
                {
                    continue; // a window: the wall below its sill still blocks a robot
                }
                var wallRef = opening.wall_ref;
                if (!shell.rooms.TryGetValue(wallRef.room_id, out var room) || wallRef.edge >= room.polygon.Count)
                {
                    continue;
                }
                int edge = (int)wallRef.edge;
                var va = room.polygon[edge];
                var vb = room.polygon[(edge + 1) % room.polygon.Count];
                double span = Math.Sqrt((vb.x - va.x) * (vb.x - va.x) + (vb.z - va.z) * (vb.z - va.z));
                double dx = (vb.x - va.x) / span;
                double dz = (vb.z - va.z) / span;
                double s0 = wallRef.offset_m - opening.width_m / 2;
                double s1 = wallRef.offset_m + opening.width_m / 2;
                cuts.Add(new Seg(new Pt(va.x + s0 * dx, va.z + s0 * dz), new Pt(va.x + s1 * dx, va.z + s1 * dz)));
            }
            var pieces = new List<Seg>();
            foreach (var room in shell.rooms.Values)
            {
                var poly = new List<Pt>();
                foreach (var v in room.polygon)
                {
                    poly.Add(new Pt(v.x, v.z));
                }
                for (int i = 0; i < poly.Count; i++)
                {
                    var a = poly[i];
                    var b = poly[(i + 1) % poly.Count];
                    double length = Math.Sqrt((b.x - a.x) * (b.x - a.x) + (b.z - a.z) * (b.z - a.z));
                    double ux = (b.x - a.x) / length;
                    double uz = (b.z - a.z) / length;
                    var removed = new List<double[]>();
                    foreach (var cut in cuts)
                    {
                        if (OffLine(cut.A, a, ux, uz) > 1e-6 || OffLine(cut.B, a, ux, uz) > 1e-6)
                        {
                            continue;
                        }
                        double t0 = (cut.A.x - a.x) * ux + (cut.A.z - a.z) * uz;
                        double t1 = (cut.B.x - a.x) * ux + (cut.B.z - a.z) * uz;
                        double lo = Math.Max(0.0, Math.Min(t0, t1));
                        double hi = Math.Min(length, Math.Max(t0, t1));
                        if (hi > lo)
                        {
                            removed.Add(new[] { lo, hi });
                        }
                    }
                    removed.Sort((p, q) => p[0] != q[0] ? p[0].CompareTo(q[0]) : p[1].CompareTo(q[1]));
                    double t = 0.0;
                    foreach (var interval in removed)
                    {
                        if (interval[0] > t)
                        {
                            pieces.Add(new Seg(new Pt(a.x + t * ux, a.z + t * uz), new Pt(a.x + interval[0] * ux, a.z + interval[0] * uz)));
                        }
                        t = Math.Max(t, interval[1]);
                    }
                    if (t < length)
                    {
                        pieces.Add(new Seg(new Pt(a.x + t * ux, a.z + t * uz), b));
                    }
                }
            }
            return pieces;
        }

        private static double OffLine(Pt pt, Pt a, double ux, double uz)
        {
            return Math.Abs((pt.x - a.x) * uz - (pt.z - a.z) * ux);
        }

        // ---- plane geometry (scenelab.contracts.v2.geometry) ------------------------------------

        private static (double x, double z) Heading(double yawDeg)
        {
            double r = yawDeg * Math.PI / 180.0;
            return (Math.Sin(r), Math.Cos(r));
        }

        private static (double x, double z) RightOf(double yawDeg)
        {
            double r = yawDeg * Math.PI / 180.0;
            return (Math.Cos(r), -Math.Sin(r));
        }

        public static List<Pt> Corners(GateBody b)
        {
            var right = RightOf(b.YawDeg);
            var fwd = Heading(b.YawDeg);
            var corners = new List<Pt>(4);
            foreach (var (sx, sz) in new[] { (-1, -1), (1, -1), (1, 1), (-1, 1) })
            {
                corners.Add(new Pt(b.Cx + sx * b.Hx * right.x + sz * b.Hz * fwd.x, b.Cz + sx * b.Hx * right.z + sz * b.Hz * fwd.z));
            }
            return corners;
        }

        private static (double min, double max) Project(IList<Pt> points, (double x, double z) axis)
        {
            double lo = double.PositiveInfinity;
            double hi = double.NegativeInfinity;
            foreach (var p in points)
            {
                double v = p.x * axis.x + p.z * axis.z;
                lo = Math.Min(lo, v);
                hi = Math.Max(hi, v);
            }
            return (lo, hi);
        }

        /// <summary>Smallest separating-axis overlap of two boxes (at most 0 when they are apart or touching).</summary>
        public static double ObbOverlapDepth(GateBody a, GateBody b)
        {
            var ca = Corners(a);
            var cb = Corners(b);
            double depth = double.PositiveInfinity;
            foreach (var axis in new[] { RightOf(a.YawDeg), Heading(a.YawDeg), RightOf(b.YawDeg), Heading(b.YawDeg) })
            {
                var pa = Project(ca, axis);
                var pb = Project(cb, axis);
                depth = Math.Min(depth, Math.Min(pa.max, pb.max) - Math.Max(pa.min, pb.min));
            }
            return depth;
        }

        private static double IntervalOverlap(double a0, double a1, double b0, double b1)
        {
            return Math.Min(a1, b1) - Math.Max(a0, b0);
        }

        /// <summary>The straight corridor of a route segment: a box from p to q, half_width either side; null for a zero-length segment.</summary>
        private static GateBody SegmentRect(Pt p, Pt q, double halfWidth)
        {
            double dx = q.x - p.x;
            double dz = q.z - p.z;
            double length = Math.Sqrt(dx * dx + dz * dz);
            if (length < Eps)
            {
                return null;
            }
            return new GateBody
            {
                Cx = (p.x + q.x) / 2,
                Cz = (p.z + q.z) / 2,
                Hx = halfWidth,
                Hz = length / 2,
                YawDeg = Math.Atan2(dx, dz) * 180.0 / Math.PI,
            };
        }

        /// <summary>True when segment pq passes through the interior of the box (touching is not a hit).</summary>
        private static bool SegmentHitsObb(Pt p, Pt q, GateBody box, double tol)
        {
            if (Math.Sqrt((q.x - p.x) * (q.x - p.x) + (q.z - p.z) * (q.z - p.z)) < Eps)
            {
                return false;
            }
            var ax = RightOf(box.YawDeg);
            var fz = Heading(box.YawDeg);
            double[] lp = Local(p, box, ax, fz);
            double[] lq = Local(q, box, ax, fz);
            double t0 = 0.0;
            double t1 = 1.0;
            for (int i = 0; i < 2; i++)
            {
                double half = (i == 0 ? box.Hx : box.Hz) - tol;
                if (half <= 0)
                {
                    return false;
                }
                double d = lq[i] - lp[i];
                if (Math.Abs(d) < Eps)
                {
                    if (!(-half < lp[i] && lp[i] < half))
                    {
                        return false;
                    }
                    continue;
                }
                double ta = (-half - lp[i]) / d;
                double tb = (half - lp[i]) / d;
                if (ta > tb)
                {
                    double swap = ta;
                    ta = tb;
                    tb = swap;
                }
                t0 = Math.Max(t0, ta);
                t1 = Math.Min(t1, tb);
                if (t0 >= t1)
                {
                    return false;
                }
            }
            return true;
        }

        private static double[] Local(Pt pt, GateBody box, (double x, double z) ax, (double x, double z) fz)
        {
            double dx = pt.x - box.Cx;
            double dz = pt.z - box.Cz;
            return new[] { dx * ax.x + dz * ax.z, dx * fz.x + dz * fz.z };
        }

        private static double PointSegmentDistance(double px, double pz, Pt a, Pt b)
        {
            double dx = b.x - a.x;
            double dz = b.z - a.z;
            double length2 = dx * dx + dz * dz;
            if (length2 < Eps)
            {
                return Math.Sqrt((px - a.x) * (px - a.x) + (pz - a.z) * (pz - a.z));
            }
            double t = Math.Max(0.0, Math.Min(1.0, ((px - a.x) * dx + (pz - a.z) * dz) / length2));
            double cx = a.x + t * dx;
            double cz = a.z + t * dz;
            return Math.Sqrt((px - cx) * (px - cx) + (pz - cz) * (pz - cz));
        }

        /// <summary>Distance between a segment and a box (0 when they touch or cross).</summary>
        private static double SegmentObbDistance(Pt a, Pt b, GateBody box)
        {
            if (SegmentHitsObb(a, b, box, 0.0))
            {
                return 0.0;
            }
            var corners = Corners(box);
            double best = double.PositiveInfinity;
            foreach (var c in corners)
            {
                best = Math.Min(best, PointSegmentDistance(c.x, c.z, a, b));
            }
            for (int i = 0; i < 4; i++)
            {
                var c0 = corners[i];
                var c1 = corners[(i + 1) % 4];
                best = Math.Min(best, PointSegmentDistance(a.x, a.z, c0, c1));
                best = Math.Min(best, PointSegmentDistance(b.x, b.z, c0, c1));
            }
            return best;
        }

        /// <summary>Inside or on the boundary (within tol).</summary>
        public static bool PointInPolygon(double x, double z, IList<Pt> poly, double tol)
        {
            for (int i = 0; i < poly.Count; i++)
            {
                if (PointSegmentDistance(x, z, poly[i], poly[(i + 1) % poly.Count]) <= tol)
                {
                    return true;
                }
            }
            bool inside = false;
            int j = poly.Count - 1;
            for (int i = 0; i < poly.Count; i++)
            {
                double xi = poly[i].x;
                double zi = poly[i].z;
                double xj = poly[j].x;
                double zj = poly[j].z;
                if ((zi > z) != (zj > z) && x < (xj - xi) * (z - zi) / (zj - zi) + xi)
                {
                    inside = !inside;
                }
                j = i;
            }
            return inside;
        }
    }
}
