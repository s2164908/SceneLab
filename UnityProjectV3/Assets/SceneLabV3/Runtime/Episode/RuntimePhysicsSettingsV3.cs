// Physics properties that Unity does not save with a scene (DEC-82, S1's audit of the non-serialised
// builder properties). A property the builder sets at build time (Rigidbody.sleepThreshold, the
// solver iterations of a body that sets none, a WheelCollider's vehicle substeps) is lost when the
// built scene is saved and loaded for the episode, and the body falls back to Unity's creation-time
// default, which depends on load order (6/1 iterations in a loaded scene, 8/2 in a test that builds at
// runtime after ManualStepClock.Configure). This component holds the INTENDED values as serialised
// fields, applies them when the scene wakes and again when the episode begins, and the episode receipt
// carries the LIVE read-back (`runtime_physics_settings`), so the verifier checks what really ran.
//
// A field left at -1 is not applied: the component only records what the body has (the Jackal's
// articulation takes 150/150 from the frozen v2 JackalDrive, which runs on the load).

using System.Collections.Generic;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V3.Arm;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Episode
{
    // A component that owns other runtime-only settings (the car's vehicle substeps) reports them here.
    public interface IRuntimePhysicsReadbackV3
    {
        void CollectRuntimePhysics(RuntimePhysicsReadbackV3 sink);
    }

    public sealed class RuntimePhysicsReadbackV3
    {
        public readonly JsonValue Articulations = JsonValue.NewArray();
        public readonly JsonValue Bodies = JsonValue.NewArray();
        public readonly JsonValue Vehicles = JsonValue.NewArray();

        public void AddVehicle(string actorId, bool applied, double speedThreshold, int stepsBelow, int stepsAbove)
        {
            Vehicles.Add(
                JsonValue.NewObject()
                    .Set("actor_id", actorId)
                    .Set("kind", "car")
                    .Set("applied", applied)
                    .Set("speed_threshold", speedThreshold)
                    .Set("steps_below", (long)stepsBelow)
                    .Set("steps_above", (long)stepsAbove));
        }
    }

    public sealed class RuntimePhysicsSettingsV3 : MonoBehaviour, IEpisodeBeginV3, IRuntimePhysicsReadbackV3
    {
        public const string DynamicBody = "dynamic_body";
        public const string Humanoid = "humanoid";
        public const string JackalArticulation = "jackal_articulation";

        // ManualStepClock.Configure's iterations: what S-REB, S-ARM1 and S-CAR1 were calibrated at.
        public const int DynamicBodyIterations = 8;
        public const int DynamicBodyVelocityIterations = 2;
        // Unity's own default, stated explicitly (DEC-82: props sleep, decided case by case).
        public const float DynamicBodySleepThreshold = 0.005f;
        public const int HumanoidIterations = 32;
        public const int HumanoidVelocityIterations = 8;
        public const float HumanoidSleepThreshold = 0f;

        public string kind = DynamicBody;
        public string subjectId = "";
        public int solverIterations = -1;
        public int solverVelocityIterations = -1;
        public float sleepThreshold = -1f;

        // True once Apply has run in this scene instance; not serialised state of the build.
        [System.NonSerialized] public bool applied;

        // The LIVE solver iterations while a grasp joint exists, read at its creation (the grasp raises the
        // held object to 60/20 and the actor root to at least 60/20): -1 until a grasp has happened.
        [System.NonSerialized] public int graspIterations = -1;
        [System.NonSerialized] public int graspVelocityIterations = -1;

        public static void RecordGrasp(GameObject body)
        {
            var settings = body != null ? body.GetComponent<RuntimePhysicsSettingsV3>() : null;
            if (settings == null)
            {
                return;
            }
            var rigidbody = body.GetComponent<Rigidbody>();
            var articulation = body.GetComponent<ArticulationBody>();
            if (rigidbody != null)
            {
                settings.graspIterations = rigidbody.solverIterations;
                settings.graspVelocityIterations = rigidbody.solverVelocityIterations;
            }
            else if (articulation != null)
            {
                settings.graspIterations = articulation.solverIterations;
                settings.graspVelocityIterations = articulation.solverVelocityIterations;
            }
        }

        // The grasp happens after the t = 0 read-back, so the receipt's record is completed at the end of
        // the episode: every component that recorded a grasp adds its `grasp` sub-record to its entry.
        // The base values stay the t = 0 read (what the episode started with); only `grasp` is added.
        public static void AttachGrasp(JsonValue record, GameObject root)
        {
            if (record == null || root == null)
            {
                return;
            }
            foreach (RuntimePhysicsSettingsV3 settings in
                     root.GetComponentsInChildren<RuntimePhysicsSettingsV3>(true))
            {
                if (settings.graspIterations < 0)
                {
                    continue;
                }
                bool body = settings.kind == DynamicBody && settings.GetComponent<Rigidbody>() != null;
                if (!record.TryGet(body ? "bodies" : "articulations", out JsonValue entries))
                {
                    continue;
                }
                foreach (JsonValue entry in entries.Items)
                {
                    if (entry.TryGet(body ? "body_id" : "actor_id", out JsonValue id) &&
                        id.AsString == settings.subjectId &&
                        !entry.TryGet("grasp", out JsonValue _))
                    {
                        entry.Set("grasp", settings.GraspRecord());
                    }
                }
            }
        }

        private JsonValue GraspRecord()
        {
            return JsonValue.NewObject()
                .Set("solver_iterations", (long)graspIterations)
                .Set("solver_velocity_iterations", (long)graspVelocityIterations);
        }

        private void Awake()
        {
            Apply();
        }

        public void OnEpisodeBegin()
        {
            Apply();
        }

        public void Apply()
        {
            var rigidbody = GetComponent<Rigidbody>();
            var articulation = GetComponent<ArticulationBody>();
            if (rigidbody != null)
            {
                if (solverIterations >= 0)
                {
                    rigidbody.solverIterations = solverIterations;
                }
                if (solverVelocityIterations >= 0)
                {
                    rigidbody.solverVelocityIterations = solverVelocityIterations;
                }
                if (sleepThreshold >= 0f)
                {
                    rigidbody.sleepThreshold = sleepThreshold;
                }
            }
            if (articulation != null)
            {
                if (solverIterations >= 0)
                {
                    articulation.solverIterations = solverIterations;
                }
                if (solverVelocityIterations >= 0)
                {
                    articulation.solverVelocityIterations = solverVelocityIterations;
                }
                if (sleepThreshold >= 0f)
                {
                    articulation.sleepThreshold = sleepThreshold;
                }
            }
            applied = true;
        }

        public void CollectRuntimePhysics(RuntimePhysicsReadbackV3 sink)
        {
            var rigidbody = GetComponent<Rigidbody>();
            var articulation = GetComponent<ArticulationBody>();
            if (kind == DynamicBody && rigidbody != null)
            {
                JsonValue entry = JsonValue.NewObject()
                    .Set("body_id", subjectId)
                    .Set("kind", DynamicBody)
                    .Set("solver_iterations", (long)rigidbody.solverIterations)
                    .Set("solver_velocity_iterations", (long)rigidbody.solverVelocityIterations)
                    .Set("sleep_threshold", (double)rigidbody.sleepThreshold);
                if (graspIterations >= 0)
                {
                    entry.Set("grasp", GraspRecord());
                }
                sink.Bodies.Add(entry);
            }
            else if (articulation != null)
            {
                JsonValue entry = JsonValue.NewObject()
                    .Set("actor_id", subjectId)
                    .Set("body", articulation.name)
                    .Set("kind", kind)
                    .Set("solver_iterations", (long)articulation.solverIterations)
                    .Set("solver_velocity_iterations", (long)articulation.solverVelocityIterations)
                    .Set("sleep_threshold", (double)articulation.sleepThreshold);
                if (graspIterations >= 0)
                {
                    entry.Set("grasp", GraspRecord());
                }
                sink.Articulations.Add(entry);
            }
        }

        // The episode receipt's `runtime_physics_settings`: the live values of every component, and of
        // anything that implements IRuntimePhysicsReadbackV3. `applied` is true when at least one
        // component exists and every one of them has applied.
        public static JsonValue ReadBack(GameObject root)
        {
            var sink = new RuntimePhysicsReadbackV3();
            bool any = false;
            bool allApplied = true;
            foreach (MonoBehaviour behaviour in root.GetComponentsInChildren<MonoBehaviour>(true))
            {
                if (behaviour is RuntimePhysicsSettingsV3 settings)
                {
                    any = true;
                    allApplied &= settings.applied;
                }
                if (behaviour is IRuntimePhysicsReadbackV3 reader)
                {
                    reader.CollectRuntimePhysics(sink);
                }
                if (behaviour is IRuntimePhysicsV3 owner)
                {
                    CollectOwned(behaviour, owner, sink);
                }
            }
            return JsonValue.NewObject()
                .Set("applied", any && allApplied)
                .Set("articulations", sink.Articulations)
                .Set("bodies", sink.Bodies)
                .Set("vehicles", sink.Vehicles);
        }

        // An actor that owns its own runtime-only settings reports them through IRuntimePhysicsV3 (lane C's car:
        // the wheels' vehicle substeps have no getter, so the applied tuple is what is recorded). Its
        // `vehicle_substeps` becomes an entry of `vehicles` in the receipt's agreed shape.
        private static void CollectOwned(MonoBehaviour behaviour, IRuntimePhysicsV3 owner, RuntimePhysicsReadbackV3 sink)
        {
            JsonValue back = owner.ReadBackRuntimePhysics();
            if (back == null || !back.TryGet("kind", out JsonValue kind) || kind.AsString != "car" ||
                !back.TryGet("vehicle_substeps", out JsonValue substeps))
            {
                return;
            }
            substeps.TryGet("applied", out JsonValue applied);
            substeps.TryGet("speed_threshold_m_s", out JsonValue threshold);
            substeps.TryGet("steps_below_threshold", out JsonValue below);
            substeps.TryGet("steps_above_threshold", out JsonValue above);
            sink.AddVehicle(
                EntityId(behaviour.transform),
                applied != null && applied.AsBool,
                threshold != null ? threshold.AsDouble : 0.0,
                below != null ? (int)below.AsDouble : 0,
                above != null ? (int)above.AsDouble : 0);
        }

        // Applies every RuntimePhysicsSettingsV3 of the scene: called by the episode runner after the actors'
        // own IRuntimePhysicsV3, and by Awake on the load.
        public static void ApplyAll(GameObject root)
        {
            foreach (RuntimePhysicsSettingsV3 settings in root.GetComponentsInChildren<RuntimePhysicsSettingsV3>(true))
            {
                settings.Apply();
            }
        }

        // Attached by the scene builder after everything is built: explicit 8/2 and the stated sleep
        // threshold on every dynamic body (props, boxes, the ball also while it is held, the car body),
        // 32/8 and sleep 0 on the humanoid root, and a record-only entry on the Jackal's articulation
        // root. A body that already has the component is left alone.
        public static void AttachAll(GameObject root)
        {
            foreach (PhysHumanoidV3 humanoid in root.GetComponentsInChildren<PhysHumanoidV3>(true))
            {
                Attach(humanoid.gameObject, Humanoid, EntityId(humanoid.transform), HumanoidIterations,
                    HumanoidVelocityIterations, HumanoidSleepThreshold);
            }
            foreach (JackalRigV3 rig in root.GetComponentsInChildren<JackalRigV3>(true))
            {
                if (rig.chassis != null)
                {
                    Attach(rig.chassis.gameObject, JackalArticulation, EntityId(rig.transform), -1, -1, -1f);
                }
            }
            foreach (Rigidbody body in root.GetComponentsInChildren<Rigidbody>(true))
            {
                bool held = body.GetComponent<HeldUntilEpisodeV3>() != null;
                if ((body.isKinematic && !held) || body.GetComponent<ArticulationBody>() != null)
                {
                    continue;
                }
                Attach(body.gameObject, DynamicBody, EntityId(body.transform), DynamicBodyIterations,
                    DynamicBodyVelocityIterations, DynamicBodySleepThreshold);
            }
        }

        private static void Attach(
            GameObject target,
            string kind,
            string subject,
            int iterations,
            int velocityIterations,
            float sleep)
        {
            if (target.GetComponent<RuntimePhysicsSettingsV3>() != null)
            {
                return;
            }
            var settings = target.AddComponent<RuntimePhysicsSettingsV3>();
            settings.kind = kind;
            settings.subjectId = subject;
            settings.solverIterations = iterations;
            settings.solverVelocityIterations = velocityIterations;
            settings.sleepThreshold = sleep;
        }

        private static string EntityId(Transform transform)
        {
            SceneEntity entity = transform.GetComponentInParent<SceneEntity>(true);
            return entity != null ? entity.entityId : transform.name;
        }
    }
}
