// Attaches the humanoid's driven-reach program of a unintended-contact CALIBRATION job (job.calibration_reach, DEC-82
// classes C and D) to the built scene. Like the demo operation it is a job-level declaration, never a scene field,
// and it is refused unless the job's purpose is "calibration"; a counted job that carries it is rejected by the
// verifier. Each entry is one condition, run in order with a retreat between:
//   link (hand_r | hand_l | forearm_r | forearm_l | pelvis), target (entity id of a table/box/support),
//   closing_speed_mps, hold_s, push_extra_m, start_gap_m, walk (pelvis), move_target (the target closes on the link),
//   approach_dir [x,y,z] (default down for an arm link, forward for the pelvis),
//   contact_point [x,y,z] (default the middle of the target's top face, or its facing face for a horizontal approach).

using System;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V3.Humanoid;
using UnityEngine;

namespace SceneLab.V3.Editor.Build
{
    public static class CalibrationReachBuilderV3
    {
        public static void Attach(GameObject root, JsonValue job)
        {
            if (!job.TryGet("calibration_reach", out JsonValue program) ||
                program == null ||
                program.Kind != JsonKind.Array)
            {
                return;
            }
            string purpose = job.TryGet("purpose", out JsonValue purposeValue) && purposeValue.Kind == JsonKind.String
                ? purposeValue.AsString
                : "";
            if (purpose != "calibration")
            {
                throw new InvalidOperationException("calibration_reach is only for calibration jobs");
            }
            PhysHumanoidV3 humanoid = root.GetComponentInChildren<PhysHumanoidV3>(true);
            if (humanoid == null)
            {
                throw new InvalidOperationException("calibration_reach needs a humanoid actor in the scene");
            }
            var drive = humanoid.gameObject.AddComponent<ContactReachDriveV3>();
            drive.humanoid = humanoid;
            drive.settleS = 1.0f;
            foreach (JsonValue entry in program.Items)
            {
                string link = Text(entry, "link", "hand_r");
                string targetId = Text(entry, "target", "");
                Collider target = FindTarget(root, targetId);
                if (target == null)
                {
                    throw new InvalidOperationException("calibration_reach target not found: " + targetId);
                }
                bool arm = link != "pelvis";
                Vector3 direction = Vector(entry, "approach_dir", arm ? Vector3.down : Vector3.forward);
                Bounds bounds = target.bounds;
                Vector3 defaultPoint = Mathf.Abs(direction.y) > 0.5f
                    ? new Vector3(bounds.center.x, direction.y < 0f ? bounds.max.y : bounds.min.y, bounds.center.z)
                    : new Vector3(
                        bounds.center.x - Mathf.Sign(direction.x) * (Mathf.Abs(direction.x) > 0.5f ? bounds.extents.x : 0f),
                        bounds.center.y,
                        bounds.center.z - Mathf.Sign(direction.z) * (Mathf.Abs(direction.z) > 0.5f ? bounds.extents.z : 0f));
                var condition = new ReachCondition
                {
                    link = link,
                    target = target,
                    approachDir = direction,
                    contactPoint = Vector(entry, "contact_point", defaultPoint),
                    closingSpeedMps = Number(entry, "closing_speed_mps", 0.05f),
                    holdS = Number(entry, "hold_s", 1f),
                    pushExtraM = Number(entry, "push_extra_m", 0f),
                    startGapM = Number(entry, "start_gap_m", 0.1f),
                    walk = Flag(entry, "walk"),
                    moveTarget = Flag(entry, "move_target"),
                };
                drive.program.Add(condition);
            }
        }

        private static Collider FindTarget(GameObject root, string entityId)
        {
            foreach (SceneEntity entity in root.GetComponentsInChildren<SceneEntity>(true))
            {
                if (entity.entityId == entityId)
                {
                    return entity.GetComponentInChildren<Collider>(true);
                }
            }
            return null;
        }

        private static string Text(JsonValue value, string key, string fallback)
        {
            return value.TryGet(key, out JsonValue child) && child.Kind == JsonKind.String ? child.AsString : fallback;
        }

        private static float Number(JsonValue value, string key, float fallback)
        {
            return value.TryGet(key, out JsonValue child) &&
                   (child.Kind == JsonKind.Float || child.Kind == JsonKind.Integer)
                ? (float)child.AsDouble
                : fallback;
        }

        private static bool Flag(JsonValue value, string key)
        {
            return value.TryGet(key, out JsonValue child) && child.Kind == JsonKind.Bool && child.AsBool;
        }

        private static Vector3 Vector(JsonValue value, string key, Vector3 fallback)
        {
            if (value.TryGet(key, out JsonValue child) && child.Kind == JsonKind.Array && child.Items.Count == 3)
            {
                return new Vector3(
                    (float)child.Items[0].AsDouble,
                    (float)child.Items[1].AsDouble,
                    (float)child.Items[2].AsDouble);
            }
            return fallback;
        }
    }
}
