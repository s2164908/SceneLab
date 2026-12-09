// Offline checks of the v2 template's pure C# (S3-B23). Used by tests/unity_v2/.
//
//   roundtrip <spec.json> [--out <dto_roundtrip.json>]
//       Read the spec into SceneSpecV2Dto strictly and write it back; prints a JSON report and exits
//       0 only when the DTO reproduces the spec structurally (floats bit for bit). bytes_identical
//       compares the DTO's canonical bytes with the canonical form of the input.
//   roundtrip-dir <directory>
//       roundtrip for every *.json in the directory, one compact report per line (exit 1 if any fails).
//   catalogue-roundtrip <catalogue.json>
//       The same for CatalogueV2Dto; also prints the catalogue's canonical sha256.
//   expand-motifs <spec.json> <catalogue.json>
//       Prints MotifExpansion.ExpandAll as JSON (compared with scenelab.contracts.v2.motifs).
//   walls <spec.json>
//       Prints WallLayout.Compute for a room shell as JSON.
//   repr <bits-file>
//       Each line is a float64 as 16 hex digits of its IEEE bits; prints PythonFloat.Repr per line.
//   canonical <file.json>
//       Prints the canonical bytes of any JSON document (sorted keys, no whitespace).
//   template-hash <project-root>
//       Prints TemplateHash.Compute(project-root).
//   telemetry-columns
//       Prints the telemetry v2 columns, the text and integer columns and the episode constants (S3-B27).
//   telemetry-demo <out-dir> [rows] [prop-settle-m] [robot-x-offset-m]
//       (prop-settle-m: prop_max_pen_m on the first ten pre-roll rows, a dynamic prop's settling; robot-x-offset-m: added to
//       robot_x on the first row; both 0 by default, so tests can show which cells the determinism hash covers)
//       Writes a synthetic episode through the telemetry and trace writers (a humanoid-like and a
//       Jackal-like robot, every group filled or left empty as the real ones do) and prints each table's
//       Check() verdict and hashes; tests/unity_v2/ reads the files back with E1's readers.
//   keyframe-pose <spec.json> <object-id> <t>
//       Prints KeyframeMath.At for the object's motion at time t (compared with the Python reference).
//   path-progress <x,z;x,z;...> <px> <pz>
//       Prints PathProgress.Locate for a polyline and a position.
//   episode-inputs <episode.json>
//       Prints what EpisodeInputs reads from in/episode.json (S3-B35), as canonical JSON; a malformed file exits 1.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using SceneLab.V2.Episode;
using SceneLab.V2.Json;
using SceneLab.V2.Spec;

namespace SceneLab.V2.Check
{
    public static class Program
    {
        public static int Main(string[] args)
        {
            Console.OutputEncoding = new UTF8Encoding(false);
            if (args.Length < 1 || (args.Length < 2 && args[0] != "telemetry-columns" && args[0] != "profile-registry"))
            {
                Console.Error.WriteLine("usage: SceneSpecV2Check roundtrip|catalogue-roundtrip|expand-motifs|walls|repr|canonical|template-hash <path> ...");
                return 2;
            }
            try
            {
                switch (args[0])
                {
                    case "roundtrip":
                        return RoundTrip(args, false);
                    case "roundtrip-dir":
                    {
                        int failed = 0;
                        var files = Directory.GetFiles(args[1], "*.json");
                        Array.Sort(files, StringComparer.Ordinal);
                        foreach (string file in files)
                        {
                            failed += RoundTrip(new[] { "roundtrip", file }, false, compact: true);
                        }
                        return failed == 0 ? 0 : 1;
                    }
                    case "catalogue-roundtrip":
                        return RoundTrip(args, true);
                    case "expand-motifs":
                        return ExpandMotifs(args[1], args[2]);
                    case "walls":
                        return Walls(args[1]);
                    case "profile-registry":
                        return ProfileRegistryReport();
                    case "gate-mirrors":
                        return GateMirrorsReport(args[1], args[2], args[3]);
                    case "static-gates":
                        return StaticGatesReport(new[] { (args[1], args[2], args[1]) });
                    case "static-gates-batch":
                        return StaticGatesBatch(args[1]);
                    case "repr":
                        foreach (string line in File.ReadAllLines(args[1]))
                        {
                            if (line.Length == 0)
                            {
                                continue;
                            }
                            long bits = long.Parse(line, NumberStyles.HexNumber, CultureInfo.InvariantCulture);
                            Console.Out.Write(PythonFloat.Repr(BitConverter.Int64BitsToDouble(bits)));
                            Console.Out.Write('\n');
                        }
                        return 0;
                    case "canonical":
                        Console.Out.Write(JsonValue.ParseUtf8(File.ReadAllBytes(args[1])).ToCanonicalString());
                        return 0;
                    case "template-hash":
                        Console.Out.Write(TemplateHash.Compute(args[1]));
                        Console.Out.Write('\n');
                        return 0;
                    case "telemetry-columns":
                        return TelemetryColumnsReport();
                    case "telemetry-demo":
                        return TelemetryDemo(args[1], args.Length > 2 ? int.Parse(args[2], CultureInfo.InvariantCulture) : TelemetryColumns.TotalRows,
                            args.Length > 3 ? double.Parse(args[3], CultureInfo.InvariantCulture) : 0.0,
                            args.Length > 4 ? double.Parse(args[4], CultureInfo.InvariantCulture) : 0.0);
                    case "keyframe-pose":
                        return KeyframePose(args[1], args[2], double.Parse(args[3], CultureInfo.InvariantCulture));
                    case "episode-inputs":
                        Console.Out.Write(EpisodeInputs.Parse(File.ReadAllBytes(args[1])).ToJson().ToCanonicalString());
                        return 0;
                    case "path-progress":
                        return PathProgressReport(args[1], double.Parse(args[2], CultureInfo.InvariantCulture), double.Parse(args[3], CultureInfo.InvariantCulture));
                    default:
                        Console.Error.WriteLine($"unknown command {args[0]}");
                        return 2;
                }
            }
            catch (Exception exception) when (exception is JsonFormatException || exception is SpecFormatException
                || exception is IOException || exception is MotifException || exception is ArgumentException)
            {
                Console.Error.WriteLine(exception.GetType().Name + ": " + exception.Message);
                return 1;
            }
        }

        private static int RoundTrip(string[] args, bool catalogue, bool compact = false)
        {
            byte[] bytes = File.ReadAllBytes(args[1]);
            var input = JsonValue.ParseUtf8(bytes);
            byte[] canonicalInput = input.ToCanonicalBytes();
            var report = JsonValue.NewObject();
            report.Set("file", Path.GetFileName(args[1]));
            report.Set("canonical_sha256", TemplateHash.Sha256Hex(canonicalInput));
            JsonValue written;
            try
            {
                written = catalogue ? CatalogueV2Dto.Read(input).ToJson() : SceneSpecV2Dto.Read(input).ToJson();
            }
            catch (SpecFormatException exception)
            {
                report.Set("read_error", exception.Message);
                report.Set("pointer", exception.Pointer);
                report.Set("passed", false);
                Console.Out.Write(compact ? report.ToCanonicalString() + "\n" : report.ToPrettyString());
                return 1;
            }
            var result = SceneSpecV2RoundTrip.Compare(input, written, canonicalInput);
            byte[] canonical = written.ToCanonicalBytes();
            report.Set("dto_sha256", TemplateHash.Sha256Hex(canonical));
            report.Set("structural_difference", result.StructuralDifference);
            report.Set("bytes_identical", result.BytesIdentical);
            report.Set("passed", result.StructuralDifference == null && result.BytesIdentical);
            for (int i = 2; i + 1 < args.Length; i++)
            {
                if (args[i] == "--out")
                {
                    File.WriteAllBytes(args[i + 1], canonical);
                }
            }
            Console.Out.Write(compact ? report.ToCanonicalString() + "\n" : report.ToPrettyString());
            return result.StructuralDifference == null && result.BytesIdentical ? 0 : 1;
        }

        private static int ExpandMotifs(string specPath, string cataloguePath)
        {
            var spec = SceneSpecV2Dto.ParseUtf8(File.ReadAllBytes(specPath));
            var catalogue = CatalogueV2Dto.ParseUtf8(File.ReadAllBytes(cataloguePath));
            var members = JsonValue.NewArray();
            foreach (var member in MotifExpansion.ExpandAll(spec, catalogue))
            {
                members.Add(JsonValue.NewObject()
                    .Set("id", member.Id).Set("motif_id", member.MotifId).Set("asset_id", member.AssetId)
                    .Set("x", member.X).Set("y", member.Y).Set("z", member.Z).Set("yaw_deg", member.YawDeg));
            }
            Console.Out.Write(members.ToCanonicalString());
            return 0;
        }

        private static int TelemetryColumnsReport()
        {
            var columns = JsonValue.NewArray();
            foreach (string column in TelemetryColumns.All)
            {
                columns.Add(JsonValue.From(column));
            }
            var text = JsonValue.NewArray();
            foreach (string column in TelemetryColumns.Text)
            {
                text.Add(JsonValue.From(column));
            }
            var integer = JsonValue.NewArray();
            foreach (string column in TelemetryColumns.Integer)
            {
                integer.Add(JsonValue.From(column));
            }
            Console.Out.Write(JsonValue.NewObject()
                .Set("columns", columns)
                .Set("text_columns", text)
                .Set("integer_columns", integer)
                .Set("limb_margin_cap_m", TelemetryColumns.LimbMarginCapM)
                .Set("step_s", TelemetryColumns.StepS)
                .Set("pre_roll_rows", (long)TelemetryColumns.PreRollRows)
                .Set("episode_rows", (long)TelemetryColumns.EpisodeRows)
                .ToCanonicalString());
            return 0;
        }

        private static int TelemetryDemo(string outDir, int rows, double propSettleM = 0.0, double robotXOffsetM = 0.0)
        {
            Directory.CreateDirectory(Path.Combine(outDir, "telemetry"));
            Directory.CreateDirectory(Path.Combine(outDir, "trace"));
            var report = JsonValue.NewObject();
            var tables = JsonValue.NewObject();
            var trace = new TraceLog();
            string[] robots = { "hum_0", "jackal_0" };
            foreach (string id in robots)
            {
                bool jackal = id.StartsWith("jackal", StringComparison.Ordinal);
                var table = new TelemetryTable(id);
                for (int i = 0; i < rows; i++)
                {
                    int step = i - TelemetryColumns.PreRollRows;
                    double t = TelemetryRow.TimeOfStep(step);
                    double moved = Math.Max(0.0, t) * 0.8;
                    var row = new TelemetryRow(step)
                        .Set(TelemetryColumns.PhysicsSteps, 1)
                        .Set(TelemetryColumns.RobotX, 1.0 + moved + (i == 0 ? robotXOffsetM : 0.0))
                        .Set(TelemetryColumns.RobotY, 0.0)
                        .Set(TelemetryColumns.RobotZ, 1.5)
                        .Set(TelemetryColumns.RobotYawDeg, 90.0)
                        .Set(TelemetryColumns.UpY, 1.0)
                        .Set(TelemetryColumns.SupportTiltDeg, 0.0)
                        .Set(TelemetryColumns.VLong, t > 0 ? 0.8 : 0.0)
                        .Set(TelemetryColumns.VLat, 0.0)
                        .Set(TelemetryColumns.PathStatus, "complete")
                        .Set(TelemetryColumns.RemainingDistanceM, Math.Max(0.0, 5.0 - moved))
                        .Set(TelemetryColumns.CornerIndex, 1)
                        .Set(TelemetryColumns.SpeedMS, t > 0 ? 0.8 : 0.0)
                        .Set(TelemetryColumns.RobotMaxPenM, 0.0)
                        .Set(TelemetryColumns.PropMaxPenM, i < 10 ? propSettleM : 0.0)
                        .Set(TelemetryColumns.ContactCount, 0)
                        .Set(TelemetryColumns.MetricUs, 40 + i % 7);
                    if (jackal)
                    {
                        row.Set(TelemetryColumns.WheelGroundedFl, 1).Set(TelemetryColumns.WheelGroundedFr, 1)
                            .Set(TelemetryColumns.WheelGroundedRl, 1).Set(TelemetryColumns.WheelGroundedRr, 1);
                    }
                    else
                    {
                        row.Set(TelemetryColumns.LimbMaxPenM, 0.0)
                            .Set(TelemetryColumns.LimbMinMarginM, TelemetryColumns.LimbMarginCapM)
                            .Set(TelemetryColumns.FootLY, 0.0).Set(TelemetryColumns.FootRY, 0.0)
                            .Set(TelemetryColumns.FloorLY, 0.0).Set(TelemetryColumns.FloorRY, 0.0)
                            .Set(TelemetryColumns.PelvisY, 0.92).Set(TelemetryColumns.TorsoUpY, 1.0)
                            .Set(TelemetryColumns.WorstPairId, i % 3 == 0 ? id + "|table_1" : null);
                    }
                    table.Add(row);
                    if (step % 25 == 0 && step >= -TelemetryColumns.PreRollRows)
                    {
                        trace.AddNav(t, id, new Vec3Dto { x = 1.0 + moved, y = 0.0, z = 1.5 }, 90.0, t > 0 ? 0.8 : 0.0, "complete",
                            new[] { new Vec3Dto { x = 1.0, y = 0.0, z = 1.5 }, new Vec3Dto { x = 6.0, y = 0.0, z = 1.5 } });
                    }
                }
                File.WriteAllBytes(Path.Combine(outDir, "telemetry", id + ".csv"), table.ToCsvBytes());
                tables.Set(id, JsonValue.NewObject()
                    .Set("rows", (long)table.RowCount)
                    .Set("check", table.Check())
                    .Set("determinism_sha256", table.DeterminismSha256()));
            }
            for (int step = -TelemetryColumns.PreRollRows; step < TelemetryColumns.EpisodeRows && step - -TelemetryColumns.PreRollRows < rows; step++)
            {
                double t = TelemetryRow.TimeOfStep(step);
                trace.AddLight(t, "sun", new Vec3Dto { x = 0.0, y = 0.0, z = 0.0 }, -110.0, 30.0, 0.0);
                if (step % 25 == 0)
                {
                    trace.AddObject(t, "table_1", new Vec3Dto { x = 3.0, y = 0.375, z = 2.0 }, new Vec3Dto { x = 0.6, y = 0.375, z = 0.4 }, 20.0);
                }
            }
            var utf8 = new System.Text.UTF8Encoding(false);
            File.WriteAllText(Path.Combine(outDir, "trace", "trace_header.json"), TraceLog.Header(new string('a', 64), 0, false), utf8);
            File.WriteAllText(Path.Combine(outDir, "trace", "objects.jsonl"), trace.Objects, utf8);
            File.WriteAllText(Path.Combine(outDir, "trace", "navtrace.jsonl"), trace.Nav, utf8);
            File.WriteAllText(Path.Combine(outDir, "trace", "lights.jsonl"), trace.Lights, utf8);
            report.Set("tables", tables);
            report.Set("objects_lines", (long)trace.ObjectLines);
            report.Set("navtrace_lines", (long)trace.NavLines);
            report.Set("lights_lines", (long)trace.LightLines);
            report.Set("clamped", (long)trace.Clamped);
            Console.Out.Write(report.ToCanonicalString());
            return 0;
        }

        private static int KeyframePose(string specPath, string objectId, double t)
        {
            var spec = SceneSpecV2Dto.ParseUtf8(File.ReadAllBytes(specPath));
            var obj = spec.objects[objectId];
            var pose = KeyframeMath.At(obj.motion.kind, obj.motion.keyframes, obj.transform.position.x, obj.transform.position.y,
                obj.transform.position.z, obj.transform.yaw_deg, t);
            Console.Out.Write(JsonValue.NewObject().Set("x", pose.X).Set("y", pose.Y).Set("z", pose.Z).Set("yaw_deg", pose.YawDeg).ToCanonicalString());
            return 0;
        }

        private static int PathProgressReport(string polyline, double px, double pz)
        {
            string[] pairs = polyline.Split(';');
            var points = new PathProgress.Point[pairs.Length];
            for (int i = 0; i < pairs.Length; i++)
            {
                string[] xz = pairs[i].Split(',');
                points[i].X = double.Parse(xz[0], CultureInfo.InvariantCulture);
                points[i].Z = double.Parse(xz[1], CultureInfo.InvariantCulture);
            }
            PathProgress.Locate(points, points.Length, px, pz, out double remaining, out int next);
            Console.Out.Write(JsonValue.NewObject().Set("remaining", remaining).Set("next_corner", (long)next).ToCanonicalString());
            return 0;
        }

        /// <summary>The telemetry gate mirrors (GateMirrors) over one robot's telemetry CSV, with the robot's goal from the spec: one canonical JSON object.</summary>
        private static int GateMirrorsReport(string specPath, string robotId, string csvPath)
        {
            var spec = SceneSpecV2Dto.ParseUtf8(File.ReadAllBytes(specPath));
            var goal = spec.robots[robotId].goal;
            string[] lines = File.ReadAllLines(csvPath);
            string[] header = lines[0].Split(',');
            var rows = new List<Dictionary<string, double>>();
            for (int i = 1; i < lines.Length; i++)
            {
                if (lines[i].Length == 0)
                {
                    continue;
                }
                string[] cells = lines[i].Split(',');
                var row = new Dictionary<string, double>(StringComparer.Ordinal);
                for (int c = 0; c < header.Length; c++)
                {
                    if (cells[c].Length > 0 && Array.IndexOf(TelemetryColumns.Text, header[c]) < 0)
                    {
                        row[header[c]] = double.Parse(cells[c], CultureInfo.InvariantCulture);
                    }
                }
                rows.Add(row);
            }
            var verdicts = new[]
            {
                GateMirrors.Arrival(rows, goal.x, goal.z),
                GateMirrors.Stuck(rows, goal.x, goal.z),
                GateMirrors.RobotPenetration(rows),
                GateMirrors.FootPenetration(rows),
                GateMirrors.TipOver(rows),
            };
            var report = JsonValue.NewObject();
            foreach (var verdict in verdicts)
            {
                var entry = JsonValue.NewObject().Set("passed", verdict.Passed);
                entry.Set("value", verdict.Value.HasValue ? JsonValue.From(verdict.Value.Value) : JsonValue.Null);
                entry.Set("first_t", verdict.FirstT.HasValue ? JsonValue.From(verdict.FirstT.Value) : JsonValue.Null);
                report.Set(verdict.Gate, entry);
            }
            Console.Out.Write(report.ToCanonicalString());
            return 0;
        }

        /// <summary>The C# test_profile registry (TestProfiles, generated from the Python registry): every profile's gates as canonical JSON.</summary>
        private static int ProfileRegistryReport()
        {
            var profiles = JsonValue.NewObject();
            foreach (string profile in TestProfiles.Profiles)
            {
                var list = JsonValue.NewArray();
                foreach (var gate in TestProfiles.For(profile))
                {
                    var parameters = JsonValue.NewObject();
                    foreach (var parameter in gate.Params)
                    {
                        parameters.Set(parameter.Name, parameter.Value);
                    }
                    var robots = JsonValue.NewArray();
                    foreach (string robot in gate.Robots)
                    {
                        robots.Add(JsonValue.From(robot));
                    }
                    var entry = JsonValue.NewObject()
                        .Set("gate", gate.Gate).Set("metric", gate.Metric).Set("kind", gate.Kind).Set("hard", gate.Hard)
                        .Set("promotable", gate.Promotable).Set("robots", robots).Set("params", parameters);
                    entry.Set("threshold", gate.Threshold.HasValue ? JsonValue.From(gate.Threshold.Value) : JsonValue.Null);
                    entry.Set("unit", gate.Unit == null ? JsonValue.Null : JsonValue.From(gate.Unit));
                    list.Add(entry);
                }
                profiles.Set(profile, list);
            }
            Console.Out.Write(JsonValue.NewObject().Set("profiles", profiles).ToCanonicalString());
            return 0;
        }

        /// <summary>The static gates (StaticGates, a port of the Python pre-check) of each spec on its catalogue: one canonical JSON line per case.</summary>
        private static int StaticGatesReport(IEnumerable<(string spec, string catalogue, string id)> cases)
        {
            foreach (var (specPath, cataloguePath, id) in cases)
            {
                var spec = SceneSpecV2Dto.ParseUtf8(File.ReadAllBytes(specPath));
                var catalogue = CatalogueV2Dto.ParseUtf8(File.ReadAllBytes(cataloguePath));
                var members = MotifExpansion.ExpandAll(spec, catalogue);
                var findings = StaticGates.Check(spec, catalogue, StaticGates.ObjectBodiesFromSpec(spec, catalogue, members),
                    StaticGates.RobotBodiesFromSpec(spec, catalogue));
                var list = JsonValue.NewArray();
                foreach (var finding in findings)
                {
                    list.Add(JsonValue.NewObject().Set("code", finding.Code).Set("pointer", finding.Pointer));
                }
                Console.Out.Write(JsonValue.NewObject().Set("id", id).Set("findings", list).ToCanonicalString() + "\n");
            }
            return 0;
        }

        /// <summary>A JSON array of {"id", "spec", "catalogue"} (paths) run through StaticGatesReport.</summary>
        private static int StaticGatesBatch(string manifestPath)
        {
            var manifest = JsonValue.Parse(File.ReadAllText(manifestPath));
            var cases = new List<(string, string, string)>();
            foreach (var item in manifest.Items)
            {
                item.TryGet("id", out var id);
                item.TryGet("spec", out var spec);
                item.TryGet("catalogue", out var catalogue);
                cases.Add((spec.AsString, catalogue.AsString, id.AsString));
            }
            return StaticGatesReport(cases);
        }

        private static int Walls(string specPath)
        {
            var spec = SceneSpecV2Dto.ParseUtf8(File.ReadAllBytes(specPath));
            if (!(spec.shell is RoomShellDto shell))
            {
                throw new ArgumentException("walls needs a room shell");
            }
            var layout = WallLayout.Compute(shell);
            var pieces = JsonValue.NewArray();
            foreach (var piece in layout.Pieces)
            {
                pieces.Add(JsonValue.NewObject()
                    .Set("cx", piece.CenterX).Set("cz", piece.CenterZ).Set("bottom", piece.Bottom).Set("top", piece.Top)
                    .Set("length", piece.Length).Set("thickness", piece.Thickness).Set("yaw_deg", piece.YawDeg)
                    .Set("shared", piece.Shared));
            }
            var openings = JsonValue.NewArray();
            foreach (var opening in layout.Openings)
            {
                openings.Add(JsonValue.NewObject()
                    .Set("id", opening.Id).Set("cx", opening.CenterX).Set("cz", opening.CenterZ).Set("yaw_deg", opening.YawDeg)
                    .Set("bottom", opening.Bottom).Set("top", opening.Top).Set("width", opening.Width));
            }
            Console.Out.Write(JsonValue.NewObject().Set("pieces", pieces).Set("openings", openings).ToCanonicalString());
            return 0;
        }
    }
}
