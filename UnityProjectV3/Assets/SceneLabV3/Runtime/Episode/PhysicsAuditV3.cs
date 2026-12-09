// Physics-driven audit (plan §1). Once the episode starts nothing may write the transform of a
// non-kinematic body, switch a body to kinematic, or teleport. Controllers run between two reads of
// each body's transform with no simulation in between, so any pose write by a controller shows up
// as a difference. The counters go into episode_receipt.json for verify_v3.

using System.Collections.Generic;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using UnityEngine;

namespace SceneLab.V3.Episode
{
    public sealed class PhysicsAuditV3
    {
        private const float PoseEpsilon = 1e-6f;

        // Set by EpisodeRunnerV3 for the episode only; null in pre-roll and in unit tests.
        public static PhysicsAuditV3 Active { get; set; }

        private sealed class Tracked
        {
            public string id;
            public Transform transform;
            public Rigidbody rigidbody;
            public ArticulationBody articulation;
            public bool wasKinematic;
            public Vector3 position;
            public Quaternion rotation;
            public int transformWrites;
            public int kinematicSwitches;
        }

        private readonly List<Tracked> _tracked = new List<Tracked>();
        public int ScriptedTeleports { get; private set; }

        public static PhysicsAuditV3 Begin(GameObject root)
        {
            var audit = new PhysicsAuditV3();
            foreach (Rigidbody body in root.GetComponentsInChildren<Rigidbody>(true))
            {
                if (!body.isKinematic)
                {
                    audit.Add(body.transform, body, null);
                }
            }
            foreach (ArticulationBody link in root.GetComponentsInChildren<ArticulationBody>(true))
            {
                audit.Add(link.transform, null, link);
            }
            return audit;
        }

        public void NoteTeleport()
        {
            ScriptedTeleports++;
        }

        public void BeforeControllers()
        {
            foreach (Tracked item in _tracked)
            {
                item.position = item.transform.position;
                item.rotation = item.transform.rotation;
            }
        }

        public void AfterControllers()
        {
            foreach (Tracked item in _tracked)
            {
                if ((item.transform.position - item.position).sqrMagnitude >
                        PoseEpsilon * PoseEpsilon ||
                    Quaternion.Angle(item.transform.rotation, item.rotation) > 1e-4f)
                {
                    item.transformWrites++;
                }
                if (item.rigidbody != null && item.rigidbody.isKinematic != item.wasKinematic)
                {
                    item.kinematicSwitches++;
                    item.wasKinematic = item.rigidbody.isKinematic;
                }
            }
        }

        public JsonValue ToJson()
        {
            JsonValue writes = JsonValue.NewObject();
            JsonValue switches = JsonValue.NewObject();
            var seen = new Dictionary<string, int>(System.StringComparer.Ordinal);
            foreach (Tracked item in _tracked)
            {
                seen.TryGetValue(item.id, out int count);
                seen[item.id] = count + 1;
                string key = count == 0 ? item.id : item.id + "#" + count;
                writes.Set(key, (long)item.transformWrites);
                switches.Set(key, (long)item.kinematicSwitches);
            }
            return JsonValue.NewObject()
                .Set("transform_writes_after_start", writes)
                .Set("kinematic_switches_after_start", switches)
                .Set("scripted_teleports", (long)ScriptedTeleports);
        }

        private void Add(Transform transform, Rigidbody body, ArticulationBody articulation)
        {
            SceneEntity entity = transform.GetComponentInParent<SceneEntity>(true);
            _tracked.Add(new Tracked
            {
                id = entity != null ? entity.entityId + "/" + transform.name : transform.name,
                transform = transform,
                rigidbody = body,
                articulation = articulation,
                wasKinematic = body != null && body.isKinematic,
                position = transform.position,
                rotation = transform.rotation,
            });
        }
    }
}
