// Simple deterministic waypoint controller and the tagged measurement recorders (plan T03).
//
// The controller is a kinematic simulation (plan Global Constraints: "a simple simulation
// controller rather than claiming full differential-drive dynamics"). Each proposed move is
// checked with a conservative envelope sweep against the measured pipe rings; a move that would
// take the 0.25 m envelope within MIN_CLEARANCE of the wall is rejected, so the nominal fixture
// never penetrates. Clearance is derived from the built pipe geometry (ring centres + inner
// radius), which is exactly what the PipeColliders pieces are generated from.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.IO;
using System.Text;
using UnityEngine;
using Debug = UnityEngine.Debug;

namespace SceneLab
{
    public struct RobotStep
    {
        public Vector3 position;
        public float yawDeg;
        public float velocity;
        public float clearance;
        public float penetration;
        public int wallContactCount;
        public bool goalReached;
    }

    public static class EnvelopeSweep
    {
        public const float MinimumClearance = 0.05f;
        public const float ClearanceCap = 10.0f;

        public static float Clearance(Vector3 point, PipeMetadata pipe, float envelopeRadius)
        {
            if (pipe == null || pipe.ring_centres.Count < 2)
            {
                return ClearanceCap;
            }
            var centres = pipe.ring_centres;
            float best = float.MaxValue;
            for (int i = 0; i < centres.Count - 1; i++)
            {
                Vector3 a = centres[i];
                Vector3 b = centres[i + 1];
                Vector3 ab = b - a;
                float lengthSquared = ab.sqrMagnitude;
                if (lengthSquared < 1e-12f)
                {
                    continue;
                }
                float t = Vector3.Dot(point - a, ab) / lengthSquared;
                if (t <= 0.0f || t >= 1.0f)
                {
                    // The closest point is an endpoint; the end rims below own that geometry, and
                    // treating the axial offset as a radial distance would be wrong here.
                    continue;
                }
                float radial = Vector3.Distance(point, a + ab * t);
                best = Mathf.Min(best, Mathf.Abs(radial - pipe.inner_radius_m));
            }
            // Annular end rims are part of the wall.
            best = Mathf.Min(
                best,
                DistanceToCircle(
                    point, centres[0], Direction(centres, 0), pipe.inner_radius_m));
            best = Mathf.Min(
                best,
                DistanceToCircle(
                    point, centres[centres.Count - 1], Direction(centres, centres.Count - 1),
                    pipe.inner_radius_m));
            return Mathf.Min(ClearanceCap, best - envelopeRadius);
        }

        private static Vector3 Direction(List<Vector3> centres, int index)
        {
            if (index == 0)
            {
                return (centres[1] - centres[0]).normalized;
            }
            if (index == centres.Count - 1)
            {
                return (centres[index] - centres[index - 1]).normalized;
            }
            return (centres[index + 1] - centres[index - 1]).normalized;
        }

        /// <summary>True distance from a point to a circle in 3D (plane offset and in-plane radius).</summary>
        public static float DistanceToCircle(
            Vector3 point, Vector3 centre, Vector3 tangent, float radius)
        {
            Vector3 offset = point - centre;
            float height = Vector3.Dot(offset, tangent);
            Vector3 inPlane = offset - height * tangent;
            float planar = (inPlane.magnitude - radius);
            return Mathf.Sqrt(height * height + planar * planar);
        }

    }

    public sealed class RobotController : MonoBehaviour
    {
        public readonly List<Vector3> waypoints = new List<Vector3>();
        public float maxSpeed = 1.0f;
        public float envelopeRadius = 0.25f;
        public float goalZ = 20.5f;
        public PipeMetadata pipe;
        public Vector3 simPosition;
        public float headingYawDeg;
        public int waypointIndex;
        public bool arrived;
        public bool blocked;
        public float travelled;
        private Vector3 startPosition;
        private float startYawDeg;

        public void Configure(RobotSpecDto spec, PoseDto effectivePose, PipeMetadata pipeMetadata)
        {
            waypoints.Clear();
            foreach (var waypoint in spec.waypoints)
            {
                waypoints.Add(waypoint.ToVector3());
            }
            maxSpeed = spec.max_speed_m_s;
            envelopeRadius = spec.envelope_radius_m;
            pipe = pipeMetadata;
            simPosition = effectivePose.Position();
            headingYawDeg = effectivePose.yaw_deg;
            startPosition = simPosition;
            startYawDeg = headingYawDeg;
            waypointIndex = 1 < waypoints.Count ? 1 : 0;
            arrived = false;
            blocked = false;
            travelled = 0.0f;
            transform.position = simPosition;
            transform.rotation = Quaternion.Euler(0.0f, headingYawDeg, 0.0f);
        }

        public void ResetToStart()
        {
            simPosition = startPosition;
            headingYawDeg = startYawDeg;
            waypointIndex = 1 < waypoints.Count ? 1 : 0;
            arrived = false;
            blocked = false;
            travelled = 0.0f;
            transform.position = simPosition;
            transform.rotation = Quaternion.Euler(0.0f, headingYawDeg, 0.0f);
        }

        public RobotStep Step(float deltaTime)
        {
            float clearance = EnvelopeSweep.Clearance(simPosition, pipe, envelopeRadius);
            float velocity = 0.0f;
            blocked = false;
            if (!arrived && waypoints.Count > 0)
            {
                Vector3 target = waypoints[waypointIndex];
                Vector3 toTarget = target - simPosition;
                if (toTarget.magnitude <= 1e-3f)
                {
                    if (waypointIndex >= waypoints.Count - 1)
                    {
                        arrived = true;
                    }
                    else
                    {
                        waypointIndex++;
                    }
                }
                else
                {
                    float distance = maxSpeed * deltaTime;
                    Vector3 direction = toTarget.normalized;
                    Vector3 proposed = simPosition + direction * Mathf.Min(distance, toTarget.magnitude);
                    float proposedClearance =
                        EnvelopeSweep.Clearance(proposed, pipe, envelopeRadius);
                    if (proposedClearance >= EnvelopeSweep.MinimumClearance)
                    {
                        travelled += Vector3.Distance(simPosition, proposed);
                        simPosition = proposed;
                        headingYawDeg = Mathf.Atan2(direction.x, direction.z) * Mathf.Rad2Deg;
                        velocity = deltaTime > 0.0f
                            ? Mathf.Min(distance, toTarget.magnitude) / deltaTime
                            : 0.0f;
                        clearance = proposedClearance;
                    }
                    else
                    {
                        blocked = true; // reject a move into the wall; never penetrate
                    }
                    if (Vector3.Distance(simPosition, waypoints[waypointIndex]) <= 1e-3f &&
                        waypointIndex >= waypoints.Count - 1)
                    {
                        arrived = true;
                    }
                }
            }
            transform.position = simPosition;
            transform.rotation = Quaternion.Euler(0.0f, headingYawDeg, 0.0f);
            return new RobotStep
            {
                position = simPosition,
                yawDeg = headingYawDeg,
                velocity = velocity,
                clearance = clearance,
                penetration = Mathf.Max(0.0f, -clearance),
                goalReached = simPosition.z >= goalZ,
            };
        }
    }

    public sealed class WallContactRecorder : MonoBehaviour
    {
        public int wallContactCount;
        public float maxPenetration;
        public float minClearance = float.MaxValue;
        private bool wasClear = true;

        public void Reset()
        {
            wallContactCount = 0;
            maxPenetration = 0.0f;
            minClearance = float.MaxValue;
            wasClear = true;
        }

        public void Record(RobotStep step)
        {
            minClearance = Mathf.Min(minClearance, step.clearance);
            maxPenetration = Mathf.Max(maxPenetration, step.penetration);
            bool clear = step.clearance > 0.0f;
            if (!clear && wasClear)
            {
                wallContactCount++;
            }
            wasClear = clear;
        }
    }

    public sealed class TelemetryRecorder : MonoBehaviour
    {
        public readonly List<string> rows = new List<string>();
        public bool goalReached;
        public int goalReachedStep = -1;
        public float finalZ;
        private static readonly string[] Header =
        {
            "step",
            "sim_time_s",
            "robot_x",
            "robot_y",
            "robot_z",
            "robot_v_m_s",
            "envelope_clearance_m",
            "wall_penetration_m",
            "wall_contact_count",
            "goal_reached",
            "frame_ms",
        };

        public void Reset()
        {
            rows.Clear();
            goalReached = false;
            goalReachedStep = -1;
            finalZ = 0.0f;
        }

        public void Add(int step, float simTime, RobotStep sample, double frameMs)
        {
            if (sample.goalReached)
            {
                goalReached = true;
                if (goalReachedStep < 0)
                {
                    goalReachedStep = step;
                }
            }
            finalZ = sample.position.z;
            var builder = new StringBuilder();
            builder.Append(step.ToString(CultureInfo.InvariantCulture)).Append(',');
            builder.Append(Format(simTime)).Append(',');
            builder.Append(Format(sample.position.x)).Append(',');
            builder.Append(Format(sample.position.y)).Append(',');
            builder.Append(Format(sample.position.z)).Append(',');
            builder.Append(Format(sample.velocity)).Append(',');
            builder.Append(Format(sample.clearance)).Append(',');
            builder.Append(Format(sample.penetration)).Append(',');
            builder.Append(sample.wallContactCount.ToString(CultureInfo.InvariantCulture)
            ).Append(',');
            builder.Append(goalReached ? "1" : "0").Append(',');
            builder.Append(frameMs.ToString("0.###", CultureInfo.InvariantCulture));
            rows.Add(builder.ToString());
        }

        public void WriteCsv(string path)
        {
            using (var stream = new StreamWriter(path, false, new UTF8Encoding(false)))
            {
                stream.Write(string.Join(",", Header));
                stream.Write('\n');
                foreach (var row in rows)
                {
                    stream.Write(row);
                    stream.Write('\n');
                }
            }
        }

        private static string Format(float value)
        {
            return value.ToString("0.######", CultureInfo.InvariantCulture);
        }
    }

    public static class RobotSimulation
    {
        public const float FixedTimestep = 0.02f;
        public const float TestWindowSeconds = 30.0f;
        public const int ExpectedRows = 1501;

        public static TelemetryRecorder Run(
            SceneBuildResult scene, float durationSeconds = TestWindowSeconds)
        {
            return RunInternal(scene, durationSeconds, null, null);
        }

        /// <summary>Run the fixture and keep the robot state at the requested steps (capture).</summary>
        public static TelemetryRecorder RunWithSamples(
            SceneBuildResult scene,
            IReadOnlyCollection<int> sampleSteps,
            Dictionary<int, RobotStep> samples,
            float durationSeconds = TestWindowSeconds)
        {
            return RunInternal(scene, durationSeconds, sampleSteps, samples);
        }

        private static TelemetryRecorder RunInternal(
            SceneBuildResult scene,
            float durationSeconds,
            IReadOnlyCollection<int> sampleSteps,
            Dictionary<int, RobotStep> samples)
        {
            var controller = scene.robot.GetComponent<RobotController>();
            var contacts = scene.robot.GetComponent<WallContactRecorder>();
            var telemetry = scene.robot.GetComponent<TelemetryRecorder>();
            contacts.Reset();
            telemetry.Reset();
            controller.ResetToStart();
            var stopwatch = new Stopwatch();
            int steps = Mathf.RoundToInt(durationSeconds / FixedTimestep);
            for (int step = 0; step <= steps; step++)
            {
                stopwatch.Restart();
                var sample = controller.Step(step == 0 ? 0.0f : FixedTimestep);
                stopwatch.Stop();
                contacts.Record(sample);
                sample.wallContactCount = contacts.wallContactCount;
                telemetry.Add(step, step * FixedTimestep, sample, stopwatch.Elapsed.TotalMilliseconds);
                if (samples != null && sampleSteps != null && sampleSteps.Contains(step))
                {
                    samples[step] = sample;
                }
            }
            return telemetry;
        }
    }
}
