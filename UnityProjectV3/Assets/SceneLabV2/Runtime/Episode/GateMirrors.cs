// The telemetry gates of the Python verifier, mirrored in C# (S3-B31): goal arrival, stuck, robot penetration with contacts (DM2a), feet in the floor (DM4b) and tip-over (DM5).
//
// 05 section 10.2: PlayMode named tests mirror the Python dynamic gates; they must execute (evidence completeness), their verdict is diagnostic, and where a test and its
// Python gate disagree the Python gate decides and the disagreement is logged. This is the mirror: the same definitions as scenelab.verify_v2.verifier (_arrival, _stuck, _dm2a,
// _foot_penetration, _tipover) over the same telemetry rows, with the thresholds and parameters of the same registry entry (TestProfiles, generated from the Python registry). Pure C#
// (rows are dictionaries of the numeric columns, empty cells absent), so that the offline tool compiles it and tests/unity_v2/test_gate_mirrors.py compares it with Python on
// recorded Jackal telemetry and on seeded synthetic telemetry.

using System;
using System.Collections.Generic;
using System.Globalization;
using SceneLab.V2.Spec;

namespace SceneLab.V2.Episode
{
    public sealed class GateVerdict
    {
        public string Gate;
        public bool Passed;
        public double? Value;
        public double? FirstT;
    }

    public static class GateMirrors
    {
        public const double StepS = 0.02;

        /// <summary>The numeric cells of every row of a table, empty cells absent (text columns are not needed by these gates).</summary>
        public static List<Dictionary<string, double>> RowsOf(TelemetryTable table)
        {
            var rows = new List<Dictionary<string, double>>();
            foreach (var source in table.Rows)
            {
                var row = new Dictionary<string, double>(StringComparer.Ordinal);
                foreach (string column in TelemetryColumns.All)
                {
                    if (Array.IndexOf(TelemetryColumns.Text, column) >= 0 || !source.Has(column))
                    {
                        continue;
                    }
                    row[column] = double.Parse(source.Cell(column), CultureInfo.InvariantCulture);
                }
                rows.Add(row);
            }
            return rows;
        }

        private static double Time(Dictionary<string, double> row) => row[TelemetryColumns.T];

        private static List<Dictionary<string, double>> Episode(IList<Dictionary<string, double>> rows)
        {
            var episode = new List<Dictionary<string, double>>();
            foreach (var row in rows)
            {
                if (row.ContainsKey(TelemetryColumns.T) && Time(row) >= -1e-9)
                {
                    episode.Add(row);
                }
            }
            return episode;
        }

        private static bool Has(Dictionary<string, double> row, string column) => row.ContainsKey(column);

        private static double Get(Dictionary<string, double> row, string column, double fallback) => row.TryGetValue(column, out double v) ? v : fallback;

        private static GateVerdict Verdict(string gate, bool passed, double? value, double? firstT)
        {
            return new GateVerdict { Gate = gate, Passed = passed, Value = value.HasValue ? Math.Round(value.Value, 6) : (double?)null, FirstT = firstT };
        }

        /// <summary>The start time of the first run of at least minLen consecutive true flags, and the longest run.</summary>
        private static double? FirstRun(IList<bool> flags, IList<double> times, int minLen, out int longest)
        {
            int run = 0;
            longest = 0;
            double? first = null;
            for (int i = 0; i < flags.Count; i++)
            {
                run = flags[i] ? run + 1 : 0;
                longest = Math.Max(longest, run);
                if (!first.HasValue && run >= minLen)
                {
                    first = times[i - minLen + 1];
                }
            }
            return first;
        }

        private sealed class Track
        {
            public readonly List<double> T = new List<double>();
            public readonly List<double> X = new List<double>();
            public readonly List<double> Z = new List<double>();
            public readonly List<double?> Speed = new List<double?>();
        }

        private static Track TrackOf(IList<Dictionary<string, double>> rows)
        {
            var track = new Track();
            foreach (var row in Episode(rows))
            {
                if (Has(row, TelemetryColumns.RobotX) && Has(row, TelemetryColumns.RobotZ))
                {
                    track.T.Add(Time(row));
                    track.X.Add(row[TelemetryColumns.RobotX]);
                    track.Z.Add(row[TelemetryColumns.RobotZ]);
                    track.Speed.Add(Has(row, TelemetryColumns.SpeedMS) ? row[TelemetryColumns.SpeedMS] : (double?)null);
                }
            }
            return track;
        }

        private static double Distance(double x, double z, double goalX, double goalZ) => Math.Sqrt((x - goalX) * (x - goalX) + (z - goalZ) * (z - goalZ));

        /// <summary>H.dyn_arrival: the first time the robot is within the goal radius, no later than the threshold (30 s).</summary>
        public static GateVerdict Arrival(IList<Dictionary<string, double>> rows, double goalX, double goalZ)
        {
            var gate = TestProfiles.Gate("H.dyn_arrival");
            double radius = gate.Param("goal_radius_m");
            var track = TrackOf(rows);
            for (int i = 0; i < track.T.Count; i++)
            {
                if (Distance(track.X[i], track.Z[i], goalX, goalZ) <= radius)
                {
                    return Verdict(gate.Gate, track.T[i] <= gate.Threshold.Value, track.T[i], null);
                }
            }
            return Verdict(gate.Gate, false, null, null);
        }

        /// <summary>H.dyn_stuck: no run of the threshold's length (3 s) below the speed floor while still outside the goal radius.</summary>
        public static GateVerdict Stuck(IList<Dictionary<string, double>> rows, double goalX, double goalZ)
        {
            var gate = TestProfiles.Gate("H.dyn_stuck");
            double radius = TestProfiles.Gate("H.dyn_arrival").Param("goal_radius_m");
            double speedFloor = gate.Param("speed_m_s");
            var track = TrackOf(rows);
            var flags = new List<bool>();
            for (int i = 0; i < track.T.Count; i++)
            {
                flags.Add(track.Speed[i].HasValue && track.Speed[i].Value < speedFloor && Distance(track.X[i], track.Z[i], goalX, goalZ) > radius);
            }
            int minLen = (int)Math.Round(gate.Threshold.Value / StepS, MidpointRounding.ToEven) + 1;
            double? first = FirstRun(flags, track.T, minLen, out int longest);
            return Verdict(gate.Gate, !first.HasValue, longest * StepS, first);
        }

        /// <summary>H.dyn_robot_penetration (DM2a): no episode row with a penetration above the threshold or a contact.</summary>
        public static GateVerdict RobotPenetration(IList<Dictionary<string, double>> rows)
        {
            var gate = TestProfiles.Gate("H.dyn_robot_penetration");
            double threshold = gate.Threshold.Value;
            double max = 0.0;
            bool any = false;
            foreach (var row in Episode(rows))
            {
                if (Has(row, TelemetryColumns.RobotMaxPenM))
                {
                    max = any ? Math.Max(max, row[TelemetryColumns.RobotMaxPenM]) : row[TelemetryColumns.RobotMaxPenM];
                    any = true;
                }
            }
            foreach (var row in Episode(rows))
            {
                if (Get(row, TelemetryColumns.RobotMaxPenM, 0.0) > threshold || Get(row, TelemetryColumns.ContactCount, 0.0) > 0)
                {
                    return Verdict(gate.Gate, false, max, Time(row));
                }
            }
            return Verdict(gate.Gate, true, max, null);
        }

        /// <summary>H.dyn_foot_penetration (DM4b): a sole more than 0.02 m below the floor for more than 10 consecutive steps; the pre-roll counts.</summary>
        public static GateVerdict FootPenetration(IList<Dictionary<string, double>> rows)
        {
            var gate = TestProfiles.Gate("H.dyn_foot_penetration");
            var depths = new List<double>();
            var times = new List<double>();
            var flags = new List<bool>();
            foreach (var row in rows)
            {
                double depth = 0.0;
                bool any = false;
                foreach (string side in new[] { "l", "r" })
                {
                    if (Has(row, "foot_" + side + "_y") && Has(row, "floor_" + side + "_y"))
                    {
                        double part = row["floor_" + side + "_y"] - row["foot_" + side + "_y"];
                        depth = any ? Math.Max(depth, part) : part;
                        any = true;
                    }
                }
                depths.Add(depth);
                times.Add(Time(row));
                flags.Add(depth > gate.Threshold.Value);
            }
            double? first = FirstRun(flags, times, (int)gate.Param("min_steps"), out _);
            double max = 0.0;
            for (int i = 0; i < depths.Count; i++)
            {
                max = i == 0 ? depths[i] : Math.Max(max, depths[i]);
            }
            return Verdict(gate.Gate, !first.HasValue, max, first);
        }

        /// <summary>H.dyn_tipover (DM5): the body tilted beyond the threshold (net of the surface's tilt) or with fewer than two wheels grounded for the threshold's time.</summary>
        public static GateVerdict TipOver(IList<Dictionary<string, double>> rows)
        {
            var gate = TestProfiles.Gate("H.dyn_tipover");
            var tilts = new List<double>();
            var flags = new List<bool>();
            var times = new List<double>();
            foreach (var row in Episode(rows))
            {
                double tilt = 0.0;
                if (Has(row, TelemetryColumns.UpY))
                {
                    double up = Math.Max(-1.0, Math.Min(1.0, row[TelemetryColumns.UpY]));
                    tilt = Math.Acos(up) * 180.0 / Math.PI;
                }
                tilt = Math.Max(0.0, tilt - Get(row, TelemetryColumns.SupportTiltDeg, 0.0));
                int grounded = 0;
                foreach (string wheel in new[] { TelemetryColumns.WheelGroundedFl, TelemetryColumns.WheelGroundedFr, TelemetryColumns.WheelGroundedRl, TelemetryColumns.WheelGroundedRr })
                {
                    if (Has(row, wheel) && row[wheel] == 1.0)
                    {
                        grounded++;
                    }
                }
                tilts.Add(tilt);
                flags.Add(tilt > gate.Threshold.Value || grounded < gate.Param("min_grounded"));
                times.Add(Time(row));
            }
            int minLen = (int)Math.Round(gate.Param("min_s") / StepS, MidpointRounding.ToEven) + 1;
            double? first = FirstRun(flags, times, minLen, out _);
            double max = 0.0;
            for (int i = 0; i < tilts.Count; i++)
            {
                max = i == 0 ? tilts[i] : Math.Max(max, tilts[i]);
            }
            return Verdict(gate.Gate, !first.HasValue, max, first);
        }
    }
}
