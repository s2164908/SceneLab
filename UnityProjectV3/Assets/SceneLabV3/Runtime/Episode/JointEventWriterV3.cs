// joint_events.jsonl: when each grasp joint was created and removed, on the same clock as
// telemetry/actors.csv (the frame time), so verify_v3 can measure the held error over the interval the
// joint exists (DEC-70) and check that both pads were on the object at creation.
//
//   {"type":"header","schema_version":"stage31-joint-events/v1"}
//   {"type":"joint","event":"created"|"removed","t":<seconds>,"object_id":"pick_box"[,"holder":"hand_r"]}
//
// ``holder`` (created events only) is the part id of the body the FixedJoint is attached to: the body whose
// own frame the held error is measured in (hand_r for the humanoid, the wrist/pad link for the Jackal arm).

using System;
using System.Globalization;
using System.IO;
using System.Text;
using SceneLab.V2.Scene;
using SceneLab.V3.Grasp;

namespace SceneLab.V3.Episode
{
    public sealed class JointEventWriterV3 : IDisposable
    {
        public const string SchemaVersion = "stage31-joint-events/v1";

        private StreamWriter _writer;

        public JointEventWriterV3(string path)
        {
            _writer = new StreamWriter(path, false, new UTF8Encoding(false));
            _writer.WriteLine("{\"type\":\"header\",\"schema_version\":\"" + SchemaVersion + "\"}");
            _writer.Flush();
        }

        public void Write(string kind, double t, string objectId, string holder = null, string extra = null)
        {
            if (_writer == null)
            {
                return;
            }
            _writer.WriteLine(
                "{\"type\":\"joint\",\"event\":\"" + kind + "\",\"t\":" +
                t.ToString("0.####", CultureInfo.InvariantCulture) +
                ",\"object_id\":\"" + objectId.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"" +
                (holder != null
                    ? ",\"holder\":\"" + holder.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\""
                    : string.Empty) +
                (extra ?? string.Empty) +
                "}");
            _writer.Flush();
        }

        // The values the creation gate saw: both pads' contact separation and the smallest arm clearance (m).
        public static string GateExtra(ContactGatedGraspV3 grasp)
        {
            return ",\"pad_separation_m\":[" + Num(grasp.lastPadSeparationLeftM) + "," +
                   Num(grasp.lastPadSeparationRightM) + "],\"arm_clearance_m\":" +
                   Num(grasp.lastArmClearanceM);
        }

        private static string Num(float value)
        {
            return float.IsNaN(value) || float.IsInfinity(value)
                ? "null"
                : value.ToString("0.#####", CultureInfo.InvariantCulture);
        }

        public static string HolderId(UnityEngine.Joint joint)
        {
            if (joint == null)
            {
                return null;
            }
            UnityEngine.Component body = joint.connectedArticulationBody != null
                ? (UnityEngine.Component)joint.connectedArticulationBody
                : joint.connectedBody;
            if (body == null)
            {
                return null;
            }
            ContactPartV3 part = body.GetComponent<ContactPartV3>();
            return part != null ? part.part_id : body.name;
        }

        public static string ObjectId(ContactGatedGraspV3 grasp)
        {
            if (grasp.target == null)
            {
                return "unknown";
            }
            SceneEntity entity = grasp.target.GetComponentInParent<SceneEntity>();
            return entity != null ? entity.entityId : grasp.target.name;
        }

        public void Dispose()
        {
            _writer?.Dispose();
            _writer = null;
        }
    }
}
