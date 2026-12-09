// Applies in/episode.json's EpisodeInputsV2 to the loaded scene before the pre-roll (S3-B35; 05 §13; 03 §15).
//
// The scene a Build launch saved is the nominal one, so one build serves every seed: each PlayMode launch moves the
// robots, scales the lights, shifts the movers and swaps the controllers from the values Python sampled, and never
// samples anything itself. Applied, in this order, after the drivers are configured and before the first counted step:
//   robots      each robot's body moved lateral_m along its spawn's right and turned yaw_deg about +y: the Jackal's
//               chassis with ArticulationBody.TeleportRoot (an articulation root does not follow a transform change),
//               the humanoid's CharacterController object with the controller disabled for the move; the pose reached
//               is checked against Python's effective_spawn (a problem when they differ by more than 1 mm or 0.01 deg)
//   lights      every light of the spec (the sun and each punctual light: SceneEntity collection "lighting") times one gain
//   movers      each mover's schedule moved later by its offset (MoverPlayback.timeOffsetS = -offset): its pose at t is
//               the keyframes' pose at t - offset, and the pre-roll holds it at its t = 0 pose (MoverPlayback.HoldAtStart)
//   controller  "swapped" (seed 66): the humanoid's two fields (HumanoidDriver.ApplyHeldOutSwap) and the Jackal's
//               NavMeshAgent steering with avoidance (JackalDriver.ApplyHeldOutSwap)
// The held-out camera is the capture's (EpisodeCapture). A seed-only file applies nothing. What was applied is returned
// for episode_receipt.json's "episode_inputs".

using System.Collections.Generic;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V2.Spec;
using UnityEngine;

namespace SceneLab.V2.Episode
{
    public static class EpisodePerturbation
    {
        private const float PoseToleranceM = 1e-3f;
        private const float YawToleranceDeg = 0.01f;

        /// <summary>Applies <paramref name="inputs"/> to the scene under <paramref name="sceneRoot"/>; returns the receipt's record of it.</summary>
        public static JsonValue Apply(Transform sceneRoot, EpisodeInputs inputs, List<string> problems)
        {
            var record = inputs.ToJson();
            if (!inputs.Full)
            {
                record.Set("applied", JsonValue.Null);
                return record;
            }
            var entities = new List<SceneEntity>(sceneRoot.GetComponentsInChildren<SceneEntity>(true));
            entities.Sort((a, b) => CodePointComparer.Instance.Compare(a.entityId, b.entityId));
            var robots = JsonValue.NewObject();
            var controllers = JsonValue.NewObject();
            int lights = 0;
            int movers = 0;
            var seenRobots = new HashSet<string>();
            var seenMovers = new HashSet<string>();
            foreach (var entity in entities)
            {
                switch (entity.collection)
                {
                    case "robots":
                        seenRobots.Add(entity.entityId);
                        if (!inputs.Robots.TryGetValue(entity.entityId, out var perturbation))
                        {
                            problems.Add($"episode inputs: no perturbation for robot {entity.entityId}");
                            break;
                        }
                        robots.Set(entity.entityId, MoveRobot(entity, perturbation, problems));
                        controllers.Set(entity.entityId, SetController(entity, inputs.ControllerSwapped));
                        break;
                    case "lighting":
                        var light = entity.GetComponent<Light>();
                        if (light != null)
                        {
                            light.intensity = (float)(light.intensity * inputs.LightGain);
                            lights++;
                        }
                        break;
                    case "objects":
                    case "motifs":
                        var playback = entity.GetComponent<MoverPlayback>();
                        if (playback == null || playback.kind == MotionDto.None)
                        {
                            break;
                        }
                        seenMovers.Add(entity.entityId);
                        if (!inputs.MoverTimeOffsetsS.TryGetValue(entity.entityId, out double offset))
                        {
                            problems.Add($"episode inputs: no time offset for mover {entity.entityId}");
                            break;
                        }
                        playback.timeOffsetS = (float)-offset;
                        playback.HoldAtStart();
                        movers++;
                        break;
                }
            }
            foreach (string id in inputs.Robots.Keys)
            {
                if (!seenRobots.Contains(id))
                {
                    problems.Add($"episode inputs: robot {id} is not in the scene");
                }
            }
            foreach (string id in inputs.MoverTimeOffsetsS.Keys)
            {
                if (!seenMovers.Contains(id))
                {
                    problems.Add($"episode inputs: mover {id} is not in the scene");
                }
            }
            record.Set("applied", JsonValue.NewObject()
                .Set("robots", robots)
                .Set("lights_scaled", (long)lights)
                .Set("movers_shifted", (long)movers)
                .Set("controllers", controllers));
            return record;
        }

        private static JsonValue MoveRobot(SceneEntity entity, RobotPerturbation perturbation, List<string> problems)
        {
            Transform holder = entity.transform;
            Vector3 offset = holder.right * (float)perturbation.LateralM;
            Quaternion turn = Quaternion.AngleAxis((float)perturbation.YawDeg, Vector3.up);
            // The holder stands at the spec's spawn (the builder put it there): it is where Python's effective_spawn starts from.
            Vector3 expected = holder.position + offset;
            float expectedYaw = holder.eulerAngles.y + (float)perturbation.YawDeg;
            float planarError = new Vector2(expected.x - (float)perturbation.EffectiveX, expected.z - (float)perturbation.EffectiveZ).magnitude;
            float yawError = Mathf.Abs(Mathf.DeltaAngle(expectedYaw, (float)perturbation.EffectiveYawDeg));
            if (planarError > PoseToleranceM || yawError > YawToleranceDeg)
            {
                problems.Add($"episode inputs: {entity.entityId}'s built spawn plus its offsets is {planarError:0.0000} m and {yawError:0.000} deg from Python's effective_spawn");
            }
            string body;
            Vector3 target;
            var drive = entity.GetComponent<JackalDrive>();
            if (drive != null && drive.chassis != null)
            {
                // The chassis's transform follows the teleport only after the next physics step: the target is recorded, and the
                // telemetry's first pre-roll row shows where the body stands (Episode_AppliesTheEpisodeInputs checks it).
                body = "jackal_chassis_teleport";
                ArticulationBody chassis = drive.chassis;
                target = chassis.transform.position + offset;
                chassis.TeleportRoot(target, turn * chassis.transform.rotation);
                chassis.linearVelocity = Vector3.zero;
                chassis.angularVelocity = Vector3.zero;
            }
            else
            {
                var controller = entity.GetComponent<CharacterController>();
                body = controller != null ? "character_controller" : "transform";
                bool enabled = controller != null && controller.enabled;
                if (controller != null)
                {
                    controller.enabled = false;
                }
                target = holder.position + offset;
                holder.SetPositionAndRotation(target, turn * holder.rotation);
                if (controller != null)
                {
                    controller.enabled = enabled;
                }
            }
            Physics.SyncTransforms();
            Vector3 p = target;
            return JsonValue.NewObject()
                .Set("body", body)
                .Set("lateral_m", perturbation.LateralM)
                .Set("yaw_deg", perturbation.YawDeg)
                .Set("position_target", JsonValue.NewArray()
                    .Add(JsonValue.From(System.Math.Round(p.x, 6)))
                    .Add(JsonValue.From(System.Math.Round(p.y, 6)))
                    .Add(JsonValue.From(System.Math.Round(p.z, 6))))
                .Set("spawn_error_m", System.Math.Round(planarError, 6))
                .Set("spawn_error_deg", System.Math.Round(yawError, 6));
        }

        private static string SetController(SceneEntity entity, bool swapped)
        {
            var humanoid = entity.GetComponent<HumanoidDriver>();
            if (humanoid != null)
            {
                if (swapped)
                {
                    humanoid.ApplyHeldOutSwap();
                }
                return HumanoidBody.Driver + (swapped ? "/swapped" : "/reference");
            }
            var jackal = entity.GetComponent<JackalDriver>();
            if (jackal != null)
            {
                if (swapped)
                {
                    jackal.ApplyHeldOutSwap();
                }
                return JackalBody.Driver + (swapped ? "/swapped" : "/reference");
            }
            return "none";
        }
    }
}
