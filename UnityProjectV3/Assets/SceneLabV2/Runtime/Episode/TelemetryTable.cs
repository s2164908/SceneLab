// Telemetry v2: the columns, the row and the per-robot CSV table (S3-B27; 05 §12.1).
//
// One CSV per robot, telemetry/<robot_id>.csv, one row per physics step: 100 pre-roll rows with t in
// [-2, 0) (step -100 to -1) and 1,501 episode rows at 0.02 s (step 0 to 1500, t = 0 is the end of the
// pre-roll). The column names and their order are the contract E1's reader checks
// (src/scenelab/verify_v2/telemetry.py, COLUMNS; tests/unity_v2/ compares the two lists). A cell is
// empty when its group does not apply to the robot (wheels for the humanoid, feet and limbs for the
// Jackal), never zero. Every number is finite, rounded to 1e-6, and written the way Python's repr
// writes a float. This file has no UnityEngine dependency, so it compiles in tools/SceneSpecV2Check.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using SceneLab.V2.Json;

namespace SceneLab.V2.Episode
{
    public static class TelemetryColumns
    {
        public const string Step = "step";
        public const string T = "t";
        public const string PhysicsSteps = "physics_steps";
        public const string RobotX = "robot_x";
        public const string RobotY = "robot_y";
        public const string RobotZ = "robot_z";
        public const string RobotYawDeg = "robot_yaw_deg";
        public const string UpY = "up_y";
        public const string SupportTiltDeg = "support_tilt_deg";
        public const string VLong = "v_long";
        public const string VLat = "v_lat";
        public const string WheelGroundedFl = "wheel_grounded_fl";
        public const string WheelGroundedFr = "wheel_grounded_fr";
        public const string WheelGroundedRl = "wheel_grounded_rl";
        public const string WheelGroundedRr = "wheel_grounded_rr";
        public const string PathStatus = "path_status";
        public const string RemainingDistanceM = "remaining_distance_m";
        public const string CornerIndex = "corner_index";
        public const string SpeedMS = "speed_m_s";
        public const string RobotMaxPenM = "robot_max_pen_m";
        public const string LimbMaxPenM = "limb_max_pen_m";
        public const string LimbMinMarginM = "limb_min_margin_m";
        public const string PropMaxPenM = "prop_max_pen_m";
        public const string ContactCount = "contact_count";
        public const string WorstPairId = "worst_pair_id";
        public const string FootLY = "foot_l_y";
        public const string FootRY = "foot_r_y";
        public const string FloorLY = "floor_l_y";
        public const string FloorRY = "floor_r_y";
        public const string PelvisY = "pelvis_y";
        public const string TorsoUpY = "torso_up_y";
        // Toe bones (humanoid, DM4a; 2026-10-20, before the G1c freeze): world metres at the instant the row is complete;
        // ToeFloor*Y is the floor under the toe itself; AnimSpeed is the Animator's Speed parameter of the step. Empty for
        // the Jackal and for a humanoid without toe bones (the writer of these cells is a later change, S3-B33 follow-up).
        public const string ToeLX = "toe_l_x";
        public const string ToeLY = "toe_l_y";
        public const string ToeLZ = "toe_l_z";
        public const string ToeRX = "toe_r_x";
        public const string ToeRY = "toe_r_y";
        public const string ToeRZ = "toe_r_z";
        public const string ToeFloorLY = "toe_floor_l_y";
        public const string ToeFloorRY = "toe_floor_r_y";
        public const string AnimSpeed = "anim_speed";
        public const string MetricUs = "metric_us";

        /// <summary>The CSV header, in order: scenelab.verify_v2.telemetry.COLUMNS.</summary>
        public static readonly string[] All =
        {
            Step, T, PhysicsSteps,
            RobotX, RobotY, RobotZ, RobotYawDeg, UpY, SupportTiltDeg, VLong, VLat,
            WheelGroundedFl, WheelGroundedFr, WheelGroundedRl, WheelGroundedRr,
            PathStatus, RemainingDistanceM, CornerIndex, SpeedMS,
            RobotMaxPenM, LimbMaxPenM, LimbMinMarginM, PropMaxPenM, ContactCount, WorstPairId,
            FootLY, FootRY, FloorLY, FloorRY, PelvisY, TorsoUpY,
            ToeLX, ToeLY, ToeLZ, ToeRX, ToeRY, ToeRZ, ToeFloorLY, ToeFloorRY, AnimSpeed,
            MetricUs,
        };

        /// <summary>The two columns that hold text; every other column is a finite number.</summary>
        public static readonly string[] Text = { PathStatus, WorstPairId };

        /// <summary>The columns written as integers (counts, indices, 0/1 flags and the cost in microseconds).</summary>
        public static readonly string[] Integer =
        {
            Step, PhysicsSteps, WheelGroundedFl, WheelGroundedFr, WheelGroundedRl, WheelGroundedRr, CornerIndex, ContactCount, MetricUs,
        };

        public const double LimbMarginCapM = 0.25;
        public const double StepS = 0.02;
        public const int PreRollRows = 100;
        public const int EpisodeRows = 1501;
        public const int TotalRows = PreRollRows + EpisodeRows;

        /// <summary>The values path_status takes (the same four as NavSample.path_status).</summary>
        public static readonly string[] PathStatuses = { "complete", "partial", "invalid", "none" };

        public static int IndexOf(string column)
        {
            int index = Array.IndexOf(All, column);
            if (index < 0)
            {
                throw new ArgumentException($"{column} is not a telemetry v2 column", nameof(column));
            }
            return index;
        }
    }

    /// <summary>One telemetry row. A cell nobody sets stays empty.</summary>
    public sealed class TelemetryRow
    {
        private readonly string[] _cells = new string[TelemetryColumns.All.Length];

        public TelemetryRow(int step)
        {
            Step = step;
            Set(TelemetryColumns.Step, step);
            Set(TelemetryColumns.T, TimeOfStep(step));
        }

        public int Step { get; }

        public double TimeS => TimeOfStep(Step);

        /// <summary>t = step * 0.02 s, rounded to 1e-6 so the pre-roll and episode times are exact decimals.</summary>
        public static double TimeOfStep(int step) => Math.Round(step * TelemetryColumns.StepS, 6);

        public bool Has(string column) => _cells[TelemetryColumns.IndexOf(column)] != null;

        public string Cell(string column) => _cells[TelemetryColumns.IndexOf(column)] ?? string.Empty;

        public TelemetryRow Set(string column, double value)
        {
            int index = TelemetryColumns.IndexOf(column);
            if (Array.IndexOf(TelemetryColumns.Text, column) >= 0)
            {
                throw new ArgumentException($"{column} holds text");
            }
            if (double.IsNaN(value) || double.IsInfinity(value))
            {
                throw new InvalidOperationException($"step {Step}: {column} is not finite ({value}); telemetry holds finite numbers only");
            }
            if (column == TelemetryColumns.LimbMinMarginM && (value < 0.0 || value > TelemetryColumns.LimbMarginCapM + 1e-9))
            {
                throw new InvalidOperationException(
                    $"step {Step}: limb_min_margin_m {value} is outside [0, {TelemetryColumns.LimbMarginCapM}] (cap it; a touching pair is 0)");
            }
            _cells[index] = Array.IndexOf(TelemetryColumns.Integer, column) >= 0 ? Integer(value, column) : Number(value);
            return this;
        }

        public TelemetryRow Set(string column, int value) => Set(column, (double)value);

        public TelemetryRow Set(string column, string value)
        {
            int index = TelemetryColumns.IndexOf(column);
            if (Array.IndexOf(TelemetryColumns.Text, column) < 0)
            {
                throw new ArgumentException($"{column} is a number");
            }
            if (value == null)
            {
                _cells[index] = null;
                return this;
            }
            if (value.IndexOfAny(new[] { ',', '"', '\n', '\r' }) >= 0)
            {
                throw new ArgumentException($"{column} value {value} needs CSV quoting; ids never carry commas, quotes or newlines");
            }
            _cells[index] = value;
            return this;
        }

        private static string Number(double value)
        {
            double rounded = Math.Round(value, 6);
            return PythonFloat.Repr(rounded == 0.0 ? 0.0 : rounded);
        }

        private static string Integer(double value, string column)
        {
            double rounded = Math.Round(value);
            if (Math.Abs(rounded - value) > 1e-9)
            {
                throw new ArgumentException($"{column} is an integer column, got {value}");
            }
            return ((long)rounded).ToString(CultureInfo.InvariantCulture);
        }

        public void AppendTo(StringBuilder builder)
        {
            for (int i = 0; i < _cells.Length; i++)
            {
                if (i > 0)
                {
                    builder.Append(',');
                }
                builder.Append(_cells[i] ?? string.Empty);
            }
            builder.Append('\n');
        }

        public string[] Cells => (string[])_cells.Clone();
    }

    /// <summary>The rows of one robot, written as telemetry/&lt;robot_id&gt;.csv.</summary>
    public sealed class TelemetryTable
    {
        private readonly List<TelemetryRow> _rows = new List<TelemetryRow>();

        public TelemetryTable(string robotId)
        {
            RobotId = robotId;
        }

        public string RobotId { get; }

        public int RowCount => _rows.Count;

        public IReadOnlyList<TelemetryRow> Rows => _rows;

        /// <summary>Appends a row; steps must follow one another (-100, -99, ..., 1500).</summary>
        public void Add(TelemetryRow row)
        {
            if (_rows.Count > 0 && row.Step != _rows[_rows.Count - 1].Step + 1)
            {
                throw new InvalidOperationException(
                    $"{RobotId}: step {row.Step} does not follow step {_rows[_rows.Count - 1].Step}");
            }
            _rows.Add(row);
        }

        public static string Header => string.Join(",", TelemetryColumns.All) + "\n";

        public string ToCsv()
        {
            var builder = new StringBuilder(_rows.Count * 160 + 512);
            builder.Append(Header);
            foreach (var row in _rows)
            {
                row.AppendTo(builder);
            }
            return builder.ToString();
        }

        public byte[] ToCsvBytes() => new UTF8Encoding(false).GetBytes(ToCsv());

        /// <summary>
        /// sha256 of the CSV with the cost column and the scene-wide prop column emptied, so that it hashes the robot's own state.
        /// metric_us is wall-clock time and differs between replays by design. prop_max_pen_m is the deepest penetration of any
        /// mover or dynamic prop, the same value in every robot's file: it carries a dynamic prop's settling in the first pre-roll
        /// steps, one of two states per scene load (about 1e-6 m, HANDOFF §7), which is scene state and is compared apart within the
        /// props' settling bound (Episode_ReplaysAreIdentical, E1's compare_replays). Every other cell must not differ. Until 22 Oct
        /// the prop column was hashed too, so the receipts' determinism hashes changed once then (contract §8).
        /// </summary>
        public string DeterminismSha256()
        {
            int cost = TelemetryColumns.IndexOf(TelemetryColumns.MetricUs);
            int props = TelemetryColumns.IndexOf(TelemetryColumns.PropMaxPenM);
            var builder = new StringBuilder(_rows.Count * 160 + 512);
            builder.Append(Header);
            foreach (var row in _rows)
            {
                string[] cells = row.Cells;
                cells[cost] = string.Empty;
                cells[props] = string.Empty;
                builder.Append(string.Join(",", cells)).Append('\n');
            }
            using (var sha = SHA256.Create())
            {
                byte[] digest = sha.ComputeHash(new UTF8Encoding(false).GetBytes(builder.ToString()));
                var hex = new StringBuilder(64);
                foreach (byte b in digest)
                {
                    hex.Append(b.ToString("x2", CultureInfo.InvariantCulture));
                }
                return hex.ToString();
            }
        }

        /// <summary>
        /// The evidence-completeness shape (05 §10.2): 100 pre-roll rows at step -100..-1, 1,501 episode rows at
        /// step 0..1500, one physics step per row. Returns null when it holds, else what is wrong.
        /// </summary>
        public string Check()
        {
            if (_rows.Count != TelemetryColumns.TotalRows)
            {
                return $"{RobotId}: {_rows.Count} rows, expected {TelemetryColumns.TotalRows}";
            }
            if (_rows[0].Step != -TelemetryColumns.PreRollRows || _rows[_rows.Count - 1].Step != TelemetryColumns.EpisodeRows - 1)
            {
                return $"{RobotId}: steps run {_rows[0].Step}..{_rows[_rows.Count - 1].Step}, expected {-TelemetryColumns.PreRollRows}..{TelemetryColumns.EpisodeRows - 1}";
            }
            foreach (var row in _rows)
            {
                if (row.Cell(TelemetryColumns.PhysicsSteps) != "1")
                {
                    return $"{RobotId}: step {row.Step} advanced {row.Cell(TelemetryColumns.PhysicsSteps)} physics steps, expected 1";
                }
            }
            return null;
        }
    }
}
