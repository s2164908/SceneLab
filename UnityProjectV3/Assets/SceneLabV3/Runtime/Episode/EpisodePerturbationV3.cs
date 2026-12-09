// Seed-owned perturbations of a V3 episode (plan §1: the seed draws the spawn, timing and
// start-state jitter of every execution and of the replay). Every declared actor and dynamic prop
// gets a bounded lateral / along / yaw offset, a ball gets a release-height and release-velocity
// offset, and the controllers start a few frames late. Magnitudes come from the frozen profile
// (config/stage31_perturbations.json). The draws are SplitMix64 on the seed mixed with the entity's
// id, so an entity's draw does not depend on which other entities the scene holds (the hazard,
// control and forced-entry scenes of one launch see the same draw for the same id), and a replay
// with the same seed is identical. All writes happen before the episode starts (pre-roll); the
// physics-driven audit covers everything after.

using System;
using System.Collections.Generic;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using UnityEngine;

namespace SceneLab.V3.Episode
{
    public static class EpisodePerturbationV3
    {
        public const string SchemaVersion = "stage31-perturbation/v2";

        public sealed class Result
        {
            public JsonValue Receipt;
            public int ExtraPreRollFrames;
        }

        public static Result Apply(GameObject root, long seed, PerturbationProfileV3 profile)
        {
            if (root == null)
            {
                throw new ArgumentNullException(nameof(root));
            }
            if (profile == null)
            {
                throw new ArgumentNullException(nameof(profile));
            }
            var entities = new List<SceneEntity>();
            foreach (SceneEntity entity in root.GetComponentsInChildren<SceneEntity>(true))
            {
                if (Group(entity) != PerturbationGroup.None)
                {
                    entities.Add(entity);
                }
            }
            entities.Sort(
                (left, right) =>
                {
                    int byCollection = string.CompareOrdinal(left.collection, right.collection);
                    return byCollection != 0
                        ? byCollection
                        : string.CompareOrdinal(left.entityId, right.entityId);
                });

            var applied = JsonValue.NewObject();
            foreach (SceneEntity entity in entities)
            {
                PerturbationGroup group = Group(entity);
                Rigidbody ballBody = entity.GetComponent<Rigidbody>();
                bool isBall = group == PerturbationGroup.Actor &&
                              ballBody != null &&
                              ballBody.GetComponent<SphereCollider>() != null;
                float lateralMax;
                float alongMax;
                float yawMax;
                switch (group)
                {
                    case PerturbationGroup.Actor:
                        // A ball's release point is jittered by the ball magnitude (millimetres),
                        // not by the robot-sized one.
                        lateralMax = isBall ? profile.ballLateralM : profile.actorLateralM;
                        alongMax = isBall ? profile.ballLateralM : profile.actorAlongM;
                        yawMax = profile.actorYawDeg;
                        break;
                    case PerturbationGroup.Prop:
                        lateralMax = profile.propLateralM;
                        alongMax = profile.propAlongM;
                        yawMax = profile.propYawDeg;
                        break;
                    default:
                        lateralMax = profile.fixtureLateralM;
                        alongMax = profile.fixtureAlongM;
                        yawMax = profile.fixtureYawDeg;
                        break;
                }
                ulong state = EntityState(seed, entity.entityId);
                // Six draws for every entity, used or not, so the sequence has a fixed shape.
                float lateral = Signed(ref state) * lateralMax;
                float along = Signed(ref state) * alongMax;
                float yaw = Signed(ref state) * yawMax;
                float heightDraw = Signed(ref state);
                float speedDraw = (float)NextUnit(ref state);
                float directionDraw = (float)NextUnit(ref state);

                Transform frame = entity.transform;
                Vector3 right = Vector3.ProjectOnPlane(frame.right, Vector3.up).normalized;
                Vector3 forward = Vector3.ProjectOnPlane(frame.forward, Vector3.up).normalized;
                Vector3 offset = right * lateral + forward * along;

                ArticulationBody articulationRoot = RootArticulation(entity);
                Rigidbody body = entity.GetComponent<Rigidbody>();
                bool ball = body != null && body.GetComponent<SphereCollider>() != null;
                float height = ball ? heightDraw * profile.releaseHeightM : 0f;
                offset += Vector3.up * height;
                Vector3 velocity = Vector3.zero;
                if (ball && profile.releaseSpeedMps > 0f)
                {
                    float angle = directionDraw * 2f * Mathf.PI;
                    velocity = new Vector3(Mathf.Cos(angle), 0f, Mathf.Sin(angle)) *
                               (speedDraw * profile.releaseSpeedMps);
                }

                Vector3 position;
                if (articulationRoot != null)
                {
                    Quaternion rotation =
                        Quaternion.AngleAxis(yaw, Vector3.up) * articulationRoot.transform.rotation;
                    position = articulationRoot.transform.position + offset;
                    articulationRoot.TeleportRoot(position, rotation);
                    articulationRoot.linearVelocity = Vector3.zero;
                    articulationRoot.angularVelocity = Vector3.zero;
                }
                else
                {
                    Quaternion rotation =
                        Quaternion.AngleAxis(yaw, Vector3.up) * frame.rotation;
                    position = frame.position + offset;
                    frame.SetPositionAndRotation(position, rotation);
                    HeldUntilEpisodeV3 held = body != null ? body.GetComponent<HeldUntilEpisodeV3>() : null;
                    if (held != null)
                    {
                        // A held body has no velocity until the release at t = 0.
                        held.ReleaseVelocity = velocity;
                    }
                    else if (body != null)
                    {
                        body.linearVelocity = velocity;
                        body.angularVelocity = Vector3.zero;
                    }
                }

                JsonValue row = JsonValue.NewObject()
                    .Set(
                        "group",
                        group == PerturbationGroup.Actor
                            ? "actor"
                            : group == PerturbationGroup.Prop ? "prop" : "fixture")
                    .Set("lateral_m", Round(lateral))
                    .Set("along_m", Round(along))
                    .Set("yaw_deg", Round(yaw))
                    .Set(
                        "position",
                        JsonValue.NewArray()
                            .Add(JsonValue.From(RoundPosition(position.x)))
                            .Add(JsonValue.From(RoundPosition(position.y)))
                            .Add(JsonValue.From(RoundPosition(position.z))));
                if (ball)
                {
                    row.Set("release_height_m", Round(height));
                    row.Set(
                        "release_velocity_m_s",
                        JsonValue.NewArray()
                            .Add(JsonValue.From(Round(velocity.x)))
                            .Add(JsonValue.From(Round(velocity.y)))
                            .Add(JsonValue.From(Round(velocity.z))));
                }
                applied.Set(entity.entityId, row);
            }

            ulong delayState = EntityState(seed, "__start_delay__");
            int delayFrames = Mathf.FloorToInt(
                (float)NextUnit(ref delayState) * profile.startDelayS / ManualFrameSeconds);
            Physics.SyncTransforms();
            return new Result
            {
                ExtraPreRollFrames = delayFrames,
                Receipt = JsonValue.NewObject()
                    .Set("schema_version", SchemaVersion)
                    .Set("seed", seed)
                    .Set("capability", (long)profile.capability)
                    .Set("profile_sha256", profile.profileSha256)
                    .Set("profile", profile.ToJson())
                    .Set("start_delay_frames", (long)delayFrames)
                    .Set("entities", applied),
            };
        }

        private const float ManualFrameSeconds = 0.02f;

        private enum PerturbationGroup
        {
            None,
            Actor,
            Prop,
            Fixture,
        }

        private static PerturbationGroup Group(SceneEntity entity)
        {
            if (entity.collection == "actors" || entity.collection == "robots")
            {
                return PerturbationGroup.Actor;
            }
            if (entity.collection == "bodies" && entity.role == "dynamic")
            {
                return PerturbationGroup.Prop;
            }
            // Static bodies (the cap 1 pipe) move only where the profile gives a fixture
            // magnitude; every other capability's profile has none, so its furniture stays put.
            if (entity.collection == "bodies" && entity.role == "static")
            {
                return PerturbationGroup.Fixture;
            }
            return PerturbationGroup.None;
        }

        // The articulation root under the entity (a Jackal or humanoid hangs its chain below the
        // holder object). TeleportRoot moves the whole chain; moving a parent transform would not.
        private static ArticulationBody RootArticulation(SceneEntity entity)
        {
            ArticulationBody found = entity.GetComponentInChildren<ArticulationBody>(true);
            if (found == null)
            {
                return null;
            }
            for (Transform node = found.transform.parent; node != null; node = node.parent)
            {
                ArticulationBody above = node.GetComponent<ArticulationBody>();
                if (above != null)
                {
                    found = above;
                }
            }
            return found;
        }

        private static ulong EntityState(long seed, string label)
        {
            ulong state = unchecked((ulong)seed) ^ 0x9e3779b97f4a7c15UL;
            // FNV-1a over the id: integer-only, independent of the runtime's string hashing.
            ulong hash = 14695981039346656037UL;
            foreach (char character in label)
            {
                hash ^= character;
                hash *= 1099511628211UL;
            }
            return state ^ hash;
        }

        private static float Signed(ref ulong state)
        {
            return (float)NextUnit(ref state) * 2f - 1f;
        }

        private static double NextUnit(ref ulong state)
        {
            // SplitMix64: integer-only, stable arithmetic with no runtime RNG version dependency.
            state += 0x9e3779b97f4a7c15UL;
            ulong value = state;
            value = (value ^ (value >> 30)) * 0xbf58476d1ce4e5b9UL;
            value = (value ^ (value >> 27)) * 0x94d049bb133111ebUL;
            value ^= value >> 31;
            return (value >> 11) * (1.0 / 9007199254740992.0);
        }

        // Absolute positions are recorded to a micrometre: the articulation root's pose carries
        // float noise between launches that is not part of the draw.
        private static double RoundPosition(double value)
        {
            return Math.Round(value, 6, MidpointRounding.AwayFromZero);
        }

        private static double Round(double value)
        {
            return Math.Round(value, 9, MidpointRounding.AwayFromZero);
        }
    }
}
