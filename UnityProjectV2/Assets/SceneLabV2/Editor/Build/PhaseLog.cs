// build_phases.json: what each deterministic phase P0-P9 did (S3-B23; 03 §8.1).
//
// Every phase is always logged, in order, with a status:
//   done     the phase did everything it is specified to do;
//   partial  it ran, but parts wait on a later backlog item (listed in "pending");
//   pending  nothing of it is implemented yet (listed in "pending");
//   skipped  not this caller's job (for example P8's save outside the Build launch);
//   failed   it raised; later phases are logged as skipped.
// Everything except wall_ms is a function of the spec and the template, so two builds of the same
// spec write the same file apart from wall_ms.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using SceneLab.V2.Json;

namespace SceneLab.V2.Editor.Build
{
    public enum PhaseStatus
    {
        Done,
        Partial,
        Pending,
        Skipped,
        Failed,
    }

    public sealed class PhaseRecord
    {
        public readonly string Phase;
        public readonly string Name;
        public PhaseStatus Status = PhaseStatus.Done;
        public readonly List<string> Actions = new List<string>();
        public readonly SortedDictionary<string, long> Counts = new SortedDictionary<string, long>(CodePointComparer.Instance);
        public readonly SortedDictionary<string, JsonValue> Values = new SortedDictionary<string, JsonValue>(CodePointComparer.Instance);
        public readonly List<KeyValuePair<string, string>> Pending = new List<KeyValuePair<string, string>>();
        public readonly List<string> Warnings = new List<string>();
        public readonly List<string> Errors = new List<string>();
        public long WallMs;

        public PhaseRecord(string phase, string name)
        {
            Phase = phase;
            Name = name;
        }

        public void Act(string action) => Actions.Add(action);

        public void Count(string key, long delta = 1)
        {
            Counts.TryGetValue(key, out long current);
            Counts[key] = current + delta;
        }

        public void Value(string key, JsonValue value) => Values[key] = value;

        /// <summary>Records work this phase leaves to a later backlog item; done becomes partial.</summary>
        public void Defer(string what, string item)
        {
            Pending.Add(new KeyValuePair<string, string>(what, item));
            if (Status == PhaseStatus.Done)
            {
                Status = PhaseStatus.Partial;
            }
        }

        public JsonValue ToJson()
        {
            var pending = JsonValue.NewArray();
            foreach (var entry in Pending)
            {
                pending.Add(JsonValue.NewObject().Set("what", entry.Key).Set("item", entry.Value));
            }
            var values = JsonValue.NewObject();
            foreach (var entry in Values)
            {
                values.Set(entry.Key, entry.Value);
            }
            var counts = JsonValue.NewObject();
            foreach (var entry in Counts)
            {
                counts.Set(entry.Key, entry.Value);
            }
            return JsonValue.NewObject()
                .Set("phase", Phase)
                .Set("name", Name)
                .Set("status", StatusName(Status))
                .Set("actions", JsonWrite.Strings(Actions))
                .Set("counts", counts)
                .Set("values", values)
                .Set("pending", pending)
                .Set("warnings", JsonWrite.Strings(Warnings))
                .Set("errors", JsonWrite.Strings(Errors))
                .Set("wall_ms", WallMs);
        }

        public static string StatusName(PhaseStatus status)
        {
            switch (status)
            {
                case PhaseStatus.Done: return "done";
                case PhaseStatus.Partial: return "partial";
                case PhaseStatus.Pending: return "pending";
                case PhaseStatus.Skipped: return "skipped";
                default: return "failed";
            }
        }
    }

    public sealed class PhaseLog
    {
        public const string SchemaVersion = "1.0";

        /// <summary>The ten phases of 03 §8.1, in order.</summary>
        public static readonly string[][] Phases =
        {
            new[] { "P0", "template" },
            new[] { "P1", "shell" },
            new[] { "P2", "static_objects_motifs_materials" },
            new[] { "P3", "sync_transforms_and_precheck_crosscheck" },
            new[] { "P4", "navmesh_bake" },
            new[] { "P5", "dynamic_props_movers_robots" },
            new[] { "P6", "lights_and_urp" },
            new[] { "P7", "measurement_cameras" },
            new[] { "P8", "save_and_editmode_tests" },
            new[] { "P9", "playmode_episode" },
        };

        public readonly List<PhaseRecord> Records = new List<PhaseRecord>();

        public bool Failed
        {
            get
            {
                foreach (var record in Records)
                {
                    if (record.Status == PhaseStatus.Failed)
                    {
                        return true;
                    }
                }
                return false;
            }
        }

        /// <summary>Runs one phase body, timing it; an exception marks it failed and is rethrown.</summary>
        public PhaseRecord Run(int index, Action<PhaseRecord> body)
        {
            var record = new PhaseRecord(Phases[index][0], Phases[index][1]);
            Records.Add(record);
            var watch = Stopwatch.StartNew();
            try
            {
                body(record);
            }
            catch (Exception exception)
            {
                record.Status = PhaseStatus.Failed;
                record.Errors.Add(exception.GetType().Name + ": " + exception.Message);
                throw;
            }
            finally
            {
                record.WallMs = watch.ElapsedMilliseconds;
            }
            return record;
        }

        /// <summary>Logs every phase that did not run (after a failure) as skipped.</summary>
        public void CompleteWithSkips(string reason)
        {
            for (int i = Records.Count; i < Phases.Length; i++)
            {
                var record = new PhaseRecord(Phases[i][0], Phases[i][1]) { Status = PhaseStatus.Skipped };
                record.Warnings.Add(reason);
                Records.Add(record);
            }
        }

        public JsonValue ToJson(string builderVersion, string sceneId, string family, string specSha256)
        {
            var phases = JsonValue.NewArray();
            foreach (var record in Records)
            {
                phases.Add(record.ToJson());
            }
            return JsonValue.NewObject()
                .Set("schema_version", SchemaVersion)
                .Set("builder_version", builderVersion)
                .Set("scene_id", sceneId)
                .Set("family", family)
                .Set("spec_sha256", specSha256)
                .Set("success", !Failed)
                .Set("phases", phases);
        }
    }
}
