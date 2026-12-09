// Gives the Jackal's route controller a calibration stop schedule (S-JACKAL, docs/stage31/jackal_envelope_prereg.md):
// job.calibration_stops is {speeds_m_s: [...], cruise_s, dwell_s, timeout_s}. Each speed is one discrete stop through the
// controller's own braking law. A job-level declaration, never a scene field, refused unless the job's purpose is
// "calibration"; a counted bundle that carries it is rejected by the verifier (no_demo_operation).

using System;
using SceneLab.V2.Json;
using SceneLab.V3.Arm;
using UnityEngine;

namespace SceneLab.V3.Editor.Build
{
    public static class CalibrationStopsBuilderV3
    {
        public const string JobKey = "calibration_stops";

        public static void Attach(GameObject root, JsonValue job)
        {
            if (!job.TryGet(JobKey, out JsonValue schedule) || schedule == null || schedule.Kind == JsonKind.Null)
            {
                return;
            }
            string purpose = job.TryGet("purpose", out JsonValue purposeValue) &&
                             purposeValue.Kind == JsonKind.String
                ? purposeValue.AsString
                : "";
            if (purpose != "calibration")
            {
                throw new InvalidOperationException(JobKey + " is only for calibration jobs");
            }
            if (schedule.Kind != JsonKind.Object ||
                !schedule.TryGet("speeds_m_s", out JsonValue speeds) ||
                speeds.Kind != JsonKind.Array ||
                speeds.Items.Count == 0)
            {
                throw new InvalidOperationException(JobKey + " needs speeds_m_s, a non-empty array");
            }
            JackalDriveV3[] drives = root.GetComponentsInChildren<JackalDriveV3>(true);
            if (drives.Length != 1)
            {
                throw new InvalidOperationException(JobKey + " needs exactly one Jackal route controller, found " + drives.Length);
            }
            JackalDriveV3 drive = drives[0];
            var values = new float[speeds.Items.Count];
            for (int index = 0; index < values.Length; index++)
            {
                float speed = (float)speeds.Items[index].AsDouble;
                // Within the task's own commanded speed (s31-c7: 1.2 m/s): the envelope's domain is what the route uses.
                if (!(speed > 0f) || speed > drive.commandedSpeedMps + 1e-4f)
                {
                    throw new InvalidOperationException(JobKey + " speed out of range: " + speed);
                }
                values[index] = speed;
            }
            drive.calibrationSpeedsMps = values;
            drive.calibrationCruiseS = Seconds(schedule, "cruise_s", drive.calibrationCruiseS);
            drive.calibrationDwellS = Seconds(schedule, "dwell_s", drive.calibrationDwellS);
            drive.calibrationTimeoutS = Seconds(schedule, "timeout_s", drive.calibrationTimeoutS);
        }

        private static float Seconds(JsonValue schedule, string key, float fallback)
        {
            if (!schedule.TryGet(key, out JsonValue value) || value.Kind == JsonKind.Null)
            {
                return fallback;
            }
            float seconds = (float)value.AsDouble;
            if (!(seconds > 0f))
            {
                throw new InvalidOperationException(JobKey + "." + key + " must be positive");
            }
            return seconds;
        }
    }
}
