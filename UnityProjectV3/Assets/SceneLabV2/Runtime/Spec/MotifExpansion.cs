// Deterministic motif expansion, mirroring src/scenelab/contracts/v2/motifs.py (S3-B23, P2).
//
// Members get ids <motif_id>/<k>, sit on the catalogue's bottom-centre pivot and use no randomness,
// so the episode seed never changes an expansion. tools/SceneSpecV2Check compares this with the
// Python reference (tests/unity_v2/test_scenespec_v2_check.py).

using System;
using System.Collections.Generic;

namespace SceneLab.V2.Spec
{
    public sealed class MotifMember
    {
        public string Id;
        public string MotifId;
        public string AssetId;
        public double X;
        public double Y;
        public double Z;
        public double YawDeg;
    }

    public sealed class MotifException : Exception
    {
        public MotifException(string message) : base(message)
        {
        }
    }

    public static class MotifExpansion
    {
        // CPython's math.radians and math.degrees multiply by these constants.
        private const double DegToRad = Math.PI / 180.0;
        private const double RadToDeg = 180.0 / Math.PI;

        public static string MemberId(string motifId, int k) => motifId + "/" + k.ToString(System.Globalization.CultureInfo.InvariantCulture);

        /// <summary>Unit forward (+z local) of a body with this yaw: (sin, cos).</summary>
        public static void Heading(double yawDeg, out double x, out double z)
        {
            double r = yawDeg * DegToRad;
            x = Math.Sin(r);
            z = Math.Cos(r);
        }

        /// <summary>Unit local +x of a body with this yaw: (cos, -sin).</summary>
        public static void RightOf(double yawDeg, out double x, out double z)
        {
            double r = yawDeg * DegToRad;
            x = Math.Cos(r);
            z = -Math.Sin(r);
        }

        public static double SignedArea(IList<Vec2Dto> polygon)
        {
            double s = 0.0;
            for (int i = 0; i < polygon.Count; i++)
            {
                var a = polygon[i];
                var b = polygon[(i + 1) % polygon.Count];
                s += a.x * b.z - b.x * a.z;
            }
            return s / 2;
        }

        public static void InwardNormal(IList<Vec2Dto> polygon, int edge, out double nx, out double nz)
        {
            var a = polygon[edge];
            var b = polygon[(edge + 1) % polygon.Count];
            double dx = b.x - a.x;
            double dz = b.z - a.z;
            double length = Hypot(dx, dz);
            double lx = -dz / length;
            double lz = dx / length;
            if (SignedArea(polygon) > 0)
            {
                nx = lx;
                nz = lz;
            }
            else
            {
                nx = -lx;
                nz = -lz;
            }
        }

        public static double Hypot(double x, double y)
        {
            return Math.Sqrt(x * x + y * y);
        }

        public static List<MotifMember> Expand(string motifId, MotifCallDto call, SceneSpecV2Dto spec, CatalogueV2Dto catalogue)
        {
            var members = new List<MotifMember>();
            if (call.motif == MotifCallDto.Row)
            {
                var p = call.row;
                Heading(p.direction_yaw_deg, out double dx, out double dz);
                for (int k = 0; k < p.count; k++)
                {
                    members.Add(new MotifMember
                    {
                        Id = MemberId(motifId, k),
                        MotifId = motifId,
                        AssetId = p.asset_id,
                        X = p.start.x + k * p.spacing_m * dx,
                        Y = p.start.y,
                        Z = p.start.z + k * p.spacing_m * dz,
                        YawDeg = p.member_yaw_deg,
                    });
                }
                return members;
            }
            if (call.motif == MotifCallDto.TileGrid)
            {
                var tp = call.tile_grid;
                RightOf(tp.yaw_deg, out double ax, out double az);
                Heading(tp.yaw_deg, out double fx, out double fz);
                for (int r = 0; r < tp.rows; r++)
                {
                    for (int c = 0; c < tp.cols; c++)
                    {
                        double u = c * tp.spacing_x_m;
                        double v = r * tp.spacing_z_m;
                        members.Add(new MotifMember
                        {
                            Id = MemberId(motifId, (int)(r * tp.cols + c)),
                            MotifId = motifId,
                            AssetId = tp.asset_id,
                            X = tp.origin.x + u * ax + v * fx,
                            Y = tp.origin.y,
                            Z = tp.origin.z + u * az + v * fz,
                            YawDeg = tp.yaw_deg,
                        });
                    }
                }
                return members;
            }
            if (call.motif != MotifCallDto.AgainstWall)
            {
                throw new MotifException($"unknown motif {call.motif}");
            }
            var wp = call.against_wall;
            if (!(spec.shell is RoomShellDto shell) || !shell.rooms.TryGetValue(call.anchor_ref, out var room))
            {
                throw new MotifException("AgainstWall needs a room of the shell as its anchor");
            }
            var poly = room.polygon;
            if (wp.edge >= poly.Count)
            {
                throw new MotifException($"edge {wp.edge} is out of range for room {call.anchor_ref}");
            }
            int edge = (int)wp.edge;
            var a = poly[edge];
            var b = poly[(edge + 1) % poly.Count];
            double length = Hypot(b.x - a.x, b.z - a.z);
            double ux = (b.x - a.x) / length;
            double uz = (b.z - a.z) / length;
            InwardNormal(poly, edge, out double nx, out double nz);
            double yaw = Math.Atan2(nx, nz) * RadToDeg;
            double s = wp.start_offset_m;
            for (int k = 0; k < wp.asset_ids.Count; k++)
            {
                string assetId = wp.asset_ids[k];
                if (catalogue == null || !catalogue.assets.TryGetValue(assetId, out var asset))
                {
                    throw new MotifException($"asset {assetId} is not admitted");
                }
                double width = asset.size_m.x;
                double depth = asset.size_m.z;
                double centre = s + width / 2;
                if (s + width > length + 1e-9)
                {
                    throw new MotifException($"AgainstWall members overrun edge {wp.edge} ({length:F2} m)");
                }
                double inset = wp.wall_clearance_m + depth / 2;
                members.Add(new MotifMember
                {
                    Id = MemberId(motifId, k),
                    MotifId = motifId,
                    AssetId = assetId,
                    X = a.x + centre * ux + inset * nx,
                    Y = 0.0,
                    Z = a.z + centre * uz + inset * nz,
                    YawDeg = yaw,
                });
                s += width + wp.gap_m;
            }
            return members;
        }

        /// <summary>Every motif's members, motifs in code point order of their ids (Python's sorted()).</summary>
        public static List<MotifMember> ExpandAll(SceneSpecV2Dto spec, CatalogueV2Dto catalogue)
        {
            var all = new List<MotifMember>();
            foreach (var entry in spec.motifs)
            {
                all.AddRange(Expand(entry.Key, entry.Value, spec, catalogue));
            }
            return all;
        }
    }
}
