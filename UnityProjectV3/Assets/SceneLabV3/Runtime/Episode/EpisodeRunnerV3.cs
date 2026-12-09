// The v3 manual-step episode. Controllers are expected to advance once per StepFrame; this runner
// owns the physics loop and writes the canonical actor/contact/safety streams and receipt.

using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V3.Arm;
using SceneLab.V3.Grasp;
using SceneLab.V3.Hazards;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Materials;
using SceneLab.V3.Safety;
using SceneLab.V3.Step;
using SceneLab.V3.Vehicle;
using UnityEngine;

namespace SceneLab.V3.Episode
{
    public sealed class EpisodeRunResultV3
    {
        public long Seed;
        public int PreRollFrames;
        public int EpisodeFrames;
        public long PhysicsSteps;
        public double WallSeconds;
        public bool Completed;
        public string EvidenceDirectory;
        public PhysicsAuditV3 Audit;
        public int PairsSeen;
        public int PairsModified;
        public int PairsWithoutOverride;
        public int PairTableDeclared;
        public JsonValue PairTable;
        public JsonValue Perturbation;
        public JsonValue RollingStarts;
        public JsonValue RuntimePhysics;
        public JsonValue StartPoses;
        public readonly List<KeyValuePair<string, JsonValue>> ReceiptExtras = new List<KeyValuePair<string, JsonValue>>();
    }

    public static class EpisodeRunnerV3
    {
        public const int PreRollFrames = 100;
        public const int EpisodeFrames = 1500;

        // Inputs that exist for harnesses and tests only are refused in an episode run (loophole review LR-13): the
        // humanoid's gait override can replace the stabiliser clamp, and is not reachable from a spec.
        public static void RefuseHarnessInputs(GameObject root)
        {
            foreach (PhysHumanoidV3 humanoid in root.GetComponentsInChildren<PhysHumanoidV3>(true))
            {
                if (humanoid.HasGaitOverride)
                {
                    throw new InvalidOperationException(
                        "PhysHumanoidV3.gaitOverrideJson is a harness input and is refused in an episode run");
                }
            }
        }

        public static IEnumerator Run(
            GameObject root,
            long seed,
            string evidenceDirectory,
            Action<EpisodeRunResultV3> completed,
            int preRollFrames = PreRollFrames,
            int episodeFrames = EpisodeFrames,
            PerturbationProfileV3 perturbation = null,
            DemoCaptureRequestV3 demoCapture = null)
        {
            RefuseHarnessInputs(root);
            var stopwatch = Stopwatch.StartNew();
            Directory.CreateDirectory(evidenceDirectory);
            string telemetryDirectory = Path.Combine(evidenceDirectory, "telemetry");
            Directory.CreateDirectory(telemetryDirectory);
            SimulationMode previousMode = Physics.simulationMode;
            float previousFixedDelta = Time.fixedDeltaTime;
            ManualStepClock.Configure();
            // An earlier episode's audit is not this episode's; the pre-roll runs with none.
            PhysicsAuditV3.Active = null;
            // The seed draws the jitter of this execution: spawn pose, start state and the
            // controllers' start time (extra pre-roll frames). Applied before anything else
            // reads a pose; controllers then re-read their start poses.
            JsonValue perturbationReceipt = null;
            if (perturbation != null)
            {
                EpisodePerturbationV3.Result drawn =
                    EpisodePerturbationV3.Apply(root, seed, perturbation);
                perturbationReceipt = drawn.Receipt;
                preRollFrames += drawn.ExtraPreRollFrames;
                foreach (MonoBehaviour component in
                         root.GetComponentsInChildren<MonoBehaviour>(true))
                {
                    if (component is IEpisodeBeginV3 begin)
                    {
                        begin.OnEpisodeBegin();
                    }
                }
            }
            // Settings the saved scene does not store are written again now (DEC-82): first what the actors
            // own (the car's wheel substeps, through IRuntimePhysicsV3), then the explicit defaults of the
            // plain dynamic bodies and the humanoid root (RuntimePhysicsSettingsV3). The receipt's
            // runtime_physics_settings is written once, by RuntimePhysicsSettingsV3.ReadBack, at t = 0, and
            // completed with the grasp-phase read-back (AttachGrasp) at the end of the episode.
            foreach (MonoBehaviour component in root.GetComponentsInChildren<MonoBehaviour>(true))
            {
                if (component is IRuntimePhysicsV3 physics)
                {
                    physics.ApplyRuntimePhysics();
                }
            }
            RuntimePhysicsSettingsV3.ApplyAll(root);
            var entities = new List<SceneEntity>();
            foreach (SceneEntity entity in root.GetComponentsInChildren<SceneEntity>(true))
            {
                entities.Add(entity);
            }
            entities.Sort(
                (left, right) =>
                {
                    int byId = string.CompareOrdinal(left.entityId, right.entityId);
                    return byId != 0
                        ? byId
                        : string.CompareOrdinal(left.collection, right.collection);
                });
            var controllers = new List<IManualStepV3>();
            foreach (MonoBehaviour component in root.GetComponentsInChildren<MonoBehaviour>(true))
            {
                if (component is IManualStepV3 controller)
                {
                    controllers.Add(controller);
                }
            }
            controllers.Sort(
                (left, right) =>
                {
                    MonoBehaviour leftComponent = (MonoBehaviour)left;
                    MonoBehaviour rightComponent = (MonoBehaviour)right;
                    int byName = string.CompareOrdinal(
                        leftComponent.gameObject.name,
                        rightComponent.gameObject.name);
                    return byName != 0
                        ? byName
                        : string.CompareOrdinal(
                            leftComponent.GetType().FullName,
                            rightComponent.GetType().FullName);
                });
            ContactLoggerV3 contacts = root.GetComponent<ContactLoggerV3>() ?? root.AddComponent<ContactLoggerV3>();
            contacts.Open(Path.Combine(evidenceDirectory, "contacts.jsonl"), seed);
            // Grasp joints: created / removed times on the frame clock (verify_v3, DEC-70).
            JointEventWriterV3 jointEvents = null;
            ContactGatedGraspV3[] grasps = root.GetComponentsInChildren<ContactGatedGraspV3>(true);
            var jointHandlers = new List<(ContactGatedGraspV3, Action<Joint>, Action)>();
            DeclaredJointsV3 declaredJoints = root.GetComponent<DeclaredJointsV3>();
            bool anyDeclared = declaredJoints != null && declaredJoints.joints.Count > 0;
            if (grasps.Length > 0 || anyDeclared)
            {
                jointEvents = new JointEventWriterV3(
                    Path.Combine(evidenceDirectory, "joint_events.jsonl"));
                foreach (ContactGatedGraspV3 grasp in grasps)
                {
                    ContactGatedGraspV3 captured = grasp;
                    Action<Joint> created = madeJoint =>
                        jointEvents.Write(
                            "created",
                            contacts.EpisodeTime,
                            JointEventWriterV3.ObjectId(captured),
                            JointEventWriterV3.HolderId(madeJoint),
                            JointEventWriterV3.GateExtra(captured));
                    Action removed = () =>
                        jointEvents.Write(
                            "removed",
                            contacts.EpisodeTime,
                            JointEventWriterV3.ObjectId(captured));
                    grasp.JointCreated += created;
                    grasp.JointReleased += removed;
                    jointHandlers.Add((grasp, created, removed));
                }
            }
            ContactPairModifierV3 pairModifier = root.GetComponent<ContactPairModifierV3>();
            pairModifier?.EnsureConfigured();
            var safetyEvents = new SafetyEventWriterV3();
            safetyEvents.Open(Path.Combine(evidenceDirectory, "safety_events.jsonl"), seed);
            PhysHumanoidV3[] humanoids =
                root.GetComponentsInChildren<PhysHumanoidV3>(true);
            SafetyStepControllerV3[] safetySteps =
                root.GetComponentsInChildren<SafetyStepControllerV3>(true);
            JackalArm5V3[] armRigs =
                root.GetComponentsInChildren<JackalArm5V3>(true);
            PreviousRotations.Clear();
            List<IManualStepV3> preRollControllers = PreRollAdapterV3.For(controllers);
            float preRollSeconds = preRollFrames * ManualStepClock.FrameSeconds;
            for (int index = 0; index < safetySteps.Length; index++)
            {
                safetySteps[index].Attach(safetyEvents, preRollSeconds);
            }
            for (int index = 0; index < humanoids.Length; index++)
            {
                humanoids[index].OpenAudit(evidenceDirectory);
            }
            for (int index = 0; index < armRigs.Length; index++)
            {
                armRigs[index].RestoreRigLayout();
                armRigs[index].HoldPose();
            }
            string csvPath = Path.Combine(telemetryDirectory, "actors.csv");
            var csv = new StreamWriter(csvPath, false, new UTF8Encoding(false));
            csv.WriteLine("frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state");
            // Orientation of every attributed part, one row per row of actors.csv (additive file:
            // actors.csv is unchanged). A verifier that needs a tilted body's true volume reads it.
            _rotations = new StreamWriter(
                Path.Combine(telemetryDirectory, "rotations.csv"),
                false,
                new UTF8Encoding(false));
            _rotations.WriteLine("frame,t,actor_id,part_id,qx,qy,qz,qw");
            // Every entity's pose at the episode start, after the seeded perturbation and before the
            // pre-roll physics, so a verifier can read the jittered spawn from the bytes.
            JsonValue startPoses = JsonValue.NewObject();
            foreach (SceneEntity entity in entities)
            {
                Vector3 at = entity.transform.position;
                startPoses.Set(
                    entity.entityId,
                    JsonValue.NewObject()
                        .Set("position", JsonValue.NewArray()
                            .Add(JsonValue.From((double)at.x))
                            .Add(JsonValue.From((double)at.y))
                            .Add(JsonValue.From((double)at.z)))
                        .Set("yaw_deg", (double)entity.transform.eulerAngles.y));
            }
            JsonValue rollingStarts = JsonValue.NewObject();
            var result = new EpisodeRunResultV3
            {
                StartPoses = startPoses,
                Seed = seed,
                PreRollFrames = preRollFrames,
                EpisodeFrames = episodeFrames,
                EvidenceDirectory = evidenceDirectory,
                Perturbation = perturbationReceipt,
                RollingStarts = rollingStarts,
            };
            // Demo only (DEC-114): no request, no camera and no file. The camera stands outside `root`.
            DemoFrameCaptureV3 frames = demoCapture == null ? null : DemoFrameCaptureV3.Begin(root, demoCapture);
            long frame = 0;
            PhysicsAuditV3 audit = null;
            ActuatorStepLogV3 actuatorLog = null;
            for (int i = 0; i < preRollFrames + episodeFrames; i++)
            {
                if (i == preRollFrames)
                {
                    // The live physics settings as the episode starts (DEC-82): the receipt records what
                    // really ran, not what the builder intended.
                    result.RuntimePhysics = RuntimePhysicsSettingsV3.ReadBack(root);
                    // Bodies held through the pre-roll (the cap-1 ball) are released here, at the
                    // boundary: their motion is measured from t = 0 and the audit below starts
                    // after the release.
                    foreach (HeldUntilEpisodeV3 held in
                             root.GetComponentsInChildren<HeldUntilEpisodeV3>(true))
                    {
                        held.Release();
                    }
                    // Bodies that start the episode already moving (the car, DEC-81) get their
                    // velocity here; the receipt records what each was released at.
                    foreach (MonoBehaviour component in
                             root.GetComponentsInChildren<MonoBehaviour>(true))
                    {
                        if (component is IEpisodeReleaseV3 release)
                        {
                            release.OnEpisodeRelease();
                            if (component is CarControllerV3 car)
                            {
                                rollingStarts.Set(
                                    car.gameObject.name,
                                    JsonValue.NewObject()
                                        .Set("released_speed_m_s", (double)car.ReleasedSpeedMps)
                                        .Set("commanded_speed_m_s", (double)car.commandedSpeedMps));
                            }
                        }
                    }
                    // K2: the actuators of the Jackal and the car are logged every physics step.
                    var actuatorSources = new List<IActuatorSourceV3>();
                    foreach (MonoBehaviour component in
                             root.GetComponentsInChildren<MonoBehaviour>(true))
                    {
                        if (component is IActuatorSourceV3 actuatorSource)
                        {
                            actuatorSources.Add(actuatorSource);
                        }
                    }
                    if (actuatorSources.Count > 0)
                    {
                        actuatorLog = new ActuatorStepLogV3(
                            Path.Combine(evidenceDirectory, "actuator_steps.jsonl"),
                            actuatorSources);
                        if (actuatorLog.HasChannels)
                        {
                            ActuatorStepLogV3 captured = actuatorLog;
                            ManualStepClock.AfterSimulate = () => captured.Step(contacts.EpisodeTime);
                        }
                    }
                    contacts.BeginEpisode();
                    audit = PhysicsAuditV3.Begin(root);
                    PhysicsAuditV3.Active = audit;
                    if (anyDeclared)
                    {
                        // Declared joints exist from t = 0: created at the spawn poses, before any
                        // task controller has stepped, and logged on the same clock as the grasps.
                        foreach (DeclaredJointsV3.Created made in declaredJoints.CreateAll())
                        {
                            jointEvents.Write(
                                "created",
                                0.0,
                                made.plan.declaration.body_b,
                                made.plan.holder);
                        }
                    }
                }
                double t = (i - preRollFrames + 1) * ManualStepClock.FrameSeconds;
                contacts.EpisodeTime = t;
                // The episode starts after the pre-roll. Let rigid bodies settle first, but do not
                // execute task controllers or mutate physical state before t=0.
                ManualStepClock.StepFrame(i < preRollFrames ? preRollControllers : controllers);
                frame++;
                if (frames != null && i >= preRollFrames)
                {
                    frames.OnFrame(i - preRollFrames);
                }
                foreach (SceneEntity entity in entities)
                {
                    ContactPartV3[] parts =
                        entity.GetComponentsInChildren<ContactPartV3>(true);
                    System.Array.Sort(
                        parts,
                        (left, right) => string.CompareOrdinal(left.part_id, right.part_id));
                    if (parts.Length == 0)
                    {
                        WritePart(
                            csv,
                            frame,
                            t,
                            null,
                            entity.transform,
                            entity.entityId,
                            "body",
                            entity.role);
                    }
                    foreach (ContactPartV3 part in parts)
                    {
                        WritePart(
                            csv,
                            frame,
                            t,
                            part,
                            part.transform,
                            entity.entityId,
                            part.part_id,
                            entity.role);
                    }
                    if (entity.collection == "actors" || entity.collection == "robots")
                    {
                        WriteActorMetrics(root, entity.transform);
                    }
                }
                if ((i & 1) == 0)
                {
                    yield return null;
                }
            }
            ManualStepClock.AfterSimulate = null;
            if (frames != null)
            {
                yield return frames.Finish();
            }
            actuatorLog?.Dispose();
            csv.Flush();
            csv.Dispose();
            _rotations.Dispose();
            _rotations = null;
            contacts.Close();
            foreach ((ContactGatedGraspV3 grasp, Action<Joint> created, Action removed) in
                     jointHandlers)
            {
                if (grasp != null)
                {
                    // A joint still standing at the end writes no removal: the verifier fails a
                    // window that never closes.
                    grasp.JointCreated -= created;
                    grasp.JointReleased -= removed;
                }
            }
            jointEvents?.Dispose();
            safetyEvents.Dispose();
            for (int index = 0; index < humanoids.Length; index++)
            {
                humanoids[index].CloseAudit();
            }
            PhysicsAuditV3.Active = null;
            result.Audit = audit;
            if (pairModifier != null)
            {
                result.PairsSeen = pairModifier.pairsSeen;
                result.PairsModified = pairModifier.pairsModified;
                result.PairsWithoutOverride = pairModifier.pairsWithoutOverride;
                result.PairTableDeclared = pairModifier.materialPairs.Length;
                result.PairTable = pairModifier.PairTableJson();
            }
            // The grasp raises the held object and the holder after the t = 0 read-back: add what it read then.
            RuntimePhysicsSettingsV3.AttachGrasp(result.RuntimePhysics, root);
            foreach (MonoBehaviour component in root.GetComponentsInChildren<MonoBehaviour>(true))
            {
                if (component is IEpisodeReceiptV3 provider)
                {
                    result.ReceiptExtras.Add(new KeyValuePair<string, JsonValue>(provider.ReceiptKey, provider.ReceiptValue()));
                }
            }
            EpisodeMetricsWriterV3.Write(root, evidenceDirectory);
            result.PhysicsSteps = frame * ManualStepClock.StepsPerFrame;
            result.WallSeconds = stopwatch.Elapsed.TotalSeconds;
            result.Completed = true;
            Physics.simulationMode = previousMode;
            Time.fixedDeltaTime = previousFixedDelta;
            WriteReceipt(evidenceDirectory, result);
            completed?.Invoke(result);
        }

        private static readonly Dictionary<int, Quaternion> PreviousRotations =
            new Dictionary<int, Quaternion>();

        // Mean world-frame angular velocity over one frame, from the change of orientation. The
        // instantaneous Rigidbody value is sampled once per four physics steps and aliases the
        // solver's step-to-step jitter, so its integral does not return the real orientation.
        public static Vector3 MeanAngularVelocity(
            Quaternion previous,
            Quaternion current,
            float seconds)
        {
            Quaternion delta = current * Quaternion.Inverse(previous);
            delta.ToAngleAxis(out float degrees, out Vector3 axis);
            if (float.IsNaN(axis.x) || float.IsInfinity(axis.x) || seconds <= 0f)
            {
                return Vector3.zero;
            }
            if (degrees > 180f)
            {
                degrees -= 360f;
            }
            return axis * (degrees * Mathf.Deg2Rad / seconds);
        }

        private static StreamWriter _rotations;

        private static void WritePart(
            StreamWriter csv,
            long frame,
            double t,
            ContactPartV3 part,
            Transform partTransform,
            string actorId,
            string fallbackPartId,
            string role)
        {
            Rigidbody body = partTransform.GetComponentInParent<Rigidbody>();
            ArticulationBody articulation =
                partTransform.GetComponentInParent<ArticulationBody>();
            Vector3 velocity = articulation != null
                ? articulation.linearVelocity
                : body != null
                    ? body.linearVelocity
                    : Vector3.zero;
            Vector3 angular = articulation != null
                ? articulation.angularVelocity
                : body != null
                    ? body.angularVelocity
                    : Vector3.zero;
            if (articulation == null && body != null)
            {
                int key = partTransform.GetInstanceID();
                Quaternion now = partTransform.rotation;
                angular = PreviousRotations.TryGetValue(key, out Quaternion before)
                    ? MeanAngularVelocity(before, now, ManualStepClock.FrameSeconds)
                    : Vector3.zero;
                PreviousRotations[key] = now;
            }
            if (articulation != null)
            {
                // Articulations mounted on a moving Rigidbody report joint-local velocity. Add the
                // parent body velocity at the link origin so every world pose has the matching
                // world velocity, including immovable and fixed-joint links.
                Rigidbody parentBody = partTransform.GetComponentInParent<Rigidbody>();
                if (parentBody != null)
                {
                    velocity += parentBody.GetPointVelocity(partTransform.position);
                    angular += parentBody.angularVelocity;
                }
            }
            if (_rotations != null)
            {
                Quaternion q = partTransform.rotation;
                _rotations.WriteLine(
                    frame.ToString(CultureInfo.InvariantCulture) + "," +
                    t.ToString("0.###", CultureInfo.InvariantCulture) + "," +
                    (part == null ? actorId : part.actor_id) + "," +
                    (part == null ? fallbackPartId : part.part_id) + "," +
                    q.x.ToString("0.#####", CultureInfo.InvariantCulture) + "," +
                    q.y.ToString("0.#####", CultureInfo.InvariantCulture) + "," +
                    q.z.ToString("0.#####", CultureInfo.InvariantCulture) + "," +
                    q.w.ToString("0.#####", CultureInfo.InvariantCulture));
            }
            csv.Write(frame.ToString(CultureInfo.InvariantCulture));
            csv.Write(",");
            csv.Write(t.ToString("0.###", CultureInfo.InvariantCulture));
            csv.Write(",");
            csv.Write(part == null ? actorId : part.actor_id);
            csv.Write(",");
            csv.Write(part == null ? fallbackPartId : part.part_id);
            csv.Write(",");
            csv.Write(role);
            csv.Write(",");
            WriteVector(csv, partTransform.position);
            csv.Write(",");
            WriteVector(csv, velocity);
            csv.Write(",");
            WriteVector(csv, angular);
            csv.WriteLine(",active");
        }

        private static void WriteActorMetrics(GameObject root, Transform actor)
        {
            WaterVolumeV3[] waterVolumes =
                root.GetComponentsInChildren<WaterVolumeV3>(true);
            foreach (WaterVolumeV3 water in waterVolumes)
            {
                Transform[] links = actor.GetComponentsInChildren<Transform>(true);
                foreach (Transform link in links)
                {
                    if (water.ContainsXZ(link.position) &&
                        link.position.y <= water.surface_y_m + 1e-5f)
                    {
                        water.observed_entry = true;
                        break;
                    }
                }
            }
        }

        private static void WriteVector(StreamWriter writer, Vector3 value)
        {
            writer.Write(value.x.ToString("0.######", CultureInfo.InvariantCulture));
            writer.Write(",");
            writer.Write(value.y.ToString("0.######", CultureInfo.InvariantCulture));
            writer.Write(",");
            writer.Write(value.z.ToString("0.######", CultureInfo.InvariantCulture));
        }

        private static void WriteReceipt(string directory, EpisodeRunResultV3 result)
        {
            JsonValue receipt = JsonValue.NewObject()
                .Set("schema_version", "stage31-episode-receipt/v1")
                .Set("seed", result.Seed)
                .Set("pre_roll_frames", (long)result.PreRollFrames)
                .Set("episode_frames", (long)result.EpisodeFrames)
                .Set("physics_steps", result.PhysicsSteps)
                .Set("pre_roll_physics_steps", (long)result.PreRollFrames * ManualStepClock.StepsPerFrame)
                .Set("episode_physics_steps", (long)result.EpisodeFrames * ManualStepClock.StepsPerFrame)
                .Set("frame_seconds", (double)ManualStepClock.FrameSeconds)
                .Set("physics_step_seconds", (double)ManualStepClock.PhysicsStepSeconds)
                .Set("steps_per_frame", (long)ManualStepClock.StepsPerFrame)
                .Set("wall_seconds", result.WallSeconds)
                .Set("completed", result.Completed);
            receipt.Set("start_poses_after_perturbation", result.StartPoses ?? JsonValue.NewObject());
            foreach (KeyValuePair<string, JsonValue> extra in result.ReceiptExtras)
            {
                receipt.Set(extra.Key, extra.Value);
            }
            // DEC-81: the speed each rolling-start body was released at, by actor id (empty if none).
            receipt.Set("rolling_starts", result.RollingStarts ?? JsonValue.NewObject());
            // Written by RuntimePhysicsSettingsV3 (the single writer): the live values at t = 0.
            receipt.Set("runtime_physics_settings", result.RuntimePhysics ?? JsonValue.NewObject());
            if (result.Perturbation != null)
            {
                receipt.Set("perturbation", result.Perturbation);
                result.Perturbation.TryGet("profile_sha256", out JsonValue profileHash);
                receipt.Set("perturbation_profile_sha256", profileHash);
            }
            receipt.Set(
                "contact_pair_table",
                JsonValue.NewObject()
                    .Set("declared_pairs", (long)result.PairTableDeclared)
                    .Set("pairs", result.PairTable ?? JsonValue.NewArray())
                    .Set("pairs_seen", (long)result.PairsSeen)
                    .Set("pairs_modified", (long)result.PairsModified)
                    .Set("pairs_without_override", (long)result.PairsWithoutOverride));
            if (result.Audit != null)
            {
                JsonValue audit = result.Audit.ToJson();
                foreach (string key in new[]
                {
                    "transform_writes_after_start",
                    "kinematic_switches_after_start",
                    "scripted_teleports",
                })
                {
                    audit.TryGet(key, out JsonValue value);
                    receipt.Set(key, value);
                }
            }
            File.WriteAllText(
                Path.Combine(directory, "episode_receipt.json"),
                receipt.ToPrettyString(),
                new UTF8Encoding(false));
        }
    }
}
