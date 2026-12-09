// Turns scene bodies into calibration projectiles (DEC-82 class D, detection power): job.calibration_projectiles
// is a list of {body_id, velocity_m_s: [x, y, z]}. Each named dynamic body is held through the pre-roll and
// launched at t = 0 with that velocity, with gravity off and its sleep threshold at 0, so it is a FREE body
// between release and impact: the impulse the part it hits receives is mass x the change of the box's own
// velocity, known independently of the contact logger. A job-level declaration, never a scene field, refused
// unless the job's purpose is "calibration"; a counted bundle that carries it is rejected by the verifier.

using System;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V3.Episode;
using UnityEngine;

namespace SceneLab.V3.Editor.Build
{
    public static class CalibrationProjectilesBuilderV3
    {
        public const string JobKey = "calibration_projectiles";

        public static void Attach(GameObject root, JsonValue job)
        {
            if (!job.TryGet(JobKey, out JsonValue projectiles) ||
                projectiles == null ||
                projectiles.Kind != JsonKind.Array)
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
            foreach (JsonValue entry in projectiles.Items)
            {
                string bodyId = entry.TryGet("body_id", out JsonValue id) && id.Kind == JsonKind.String
                    ? id.AsString
                    : "";
                if (!entry.TryGet("velocity_m_s", out JsonValue velocity) ||
                    velocity.Kind != JsonKind.Array ||
                    velocity.Items.Count != 3)
                {
                    throw new InvalidOperationException(JobKey + " entry " + bodyId + " needs velocity_m_s [x, y, z]");
                }
                Rigidbody body = FindBody(root, bodyId);
                if (body == null)
                {
                    throw new InvalidOperationException(JobKey + " body not found (a dynamic scene body): " + bodyId);
                }
                body.useGravity = false;
                var settings = body.GetComponent<RuntimePhysicsSettingsV3>();
                if (settings != null)
                {
                    // A slow projectile (0.5 v^2 below the default sleep threshold 0.005) would fall asleep.
                    settings.sleepThreshold = 0f;
                }
                var held = body.GetComponent<HeldUntilEpisodeV3>();
                if (held == null)
                {
                    held = body.gameObject.AddComponent<HeldUntilEpisodeV3>();
                }
                held.calibrationVelocity = new Vector3(
                    (float)velocity.Items[0].AsDouble,
                    (float)velocity.Items[1].AsDouble,
                    (float)velocity.Items[2].AsDouble);
                held.Hold();
            }
        }

        private static Rigidbody FindBody(GameObject root, string entityId)
        {
            foreach (SceneEntity entity in root.GetComponentsInChildren<SceneEntity>(true))
            {
                if (entity.entityId == entityId)
                {
                    return entity.GetComponent<Rigidbody>();
                }
            }
            return null;
        }
    }
}
