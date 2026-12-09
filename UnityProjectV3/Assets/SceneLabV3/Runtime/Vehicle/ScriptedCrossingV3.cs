// INTERIM PLACEHOLDER (28 Oct 2026, lane A): a protected pedestrian that really crosses the lane along
// its declared path until lane B's walking humanoid exists (K2). It is a dynamic rigid capsule whose
// planar velocity is set each physics step, so its motion is physical (it collides, it can be struck,
// its telemetry velocity agrees with its displacement) and nothing writes its transform. It is
// labelled everywhere it appears (scene entity placeholder, metrics) and never counted as the
// walking humanoid.
//
// The crossing starts when the car is close enough that, at its commanded speed, the pedestrian
// would be in the car's lane as the car arrives: the dangerous case the protected-actor policy
// exists for. The car reacts to the DECLARED path, long before.

using System.Collections.Generic;
using SceneLab.V3.Episode;
using SceneLab.V3.Step;
using SceneLab.V3.Vehicle;
using UnityEngine;

namespace SceneLab.V3.Vehicle
{
    [DisallowMultipleComponent]
    public sealed class ScriptedCrossingV3 : MonoBehaviour, IManualStepV3, IEpisodeMetricsV3
    {
        public const string Label = "interim_scripted_crossing_placeholder";
        public const float WalkSpeedMps = 1.4f;
        public const float StartSafetyDistanceM = 5f;

        public Vector2[] path = new Vector2[0];
        public float speedMps = WalkSpeedMps;
        public Rigidbody body;
        public bool Started { get; private set; }
        public bool Finished { get; private set; }
        public float TravelledM { get; private set; }

        private int _target = 1;
        private CarControllerV3 _car;
        private float _pathLength;

        public static bool Crosses(Vector2[] declaredPath)
        {
            if (declaredPath == null || declaredPath.Length < 2)
            {
                return false;
            }
            return Vector2.Distance(declaredPath[0], declaredPath[declaredPath.Length - 1]) > 0.5f;
        }

        public void Configure(Rigidbody rigidbody, Vector2[] declaredPath, float walkSpeed)
        {
            body = rigidbody;
            path = declaredPath ?? new Vector2[0];
            speedMps = Mathf.Max(0.1f, walkSpeed);
            _pathLength = 0f;
            for (int index = 0; index + 1 < path.Length; index++)
            {
                _pathLength += Vector2.Distance(path[index], path[index + 1]);
            }
        }

        public void StepPhysics(float deltaSeconds)
        {
            if (body == null || !Crosses(path))
            {
                return;
            }
            if (!Started)
            {
                if (!ShouldStart())
                {
                    Hold();
                    return;
                }
                Started = true;
            }
            if (Finished)
            {
                Hold();
                return;
            }
            Vector3 position = body.position;
            Vector2 here = new Vector2(position.x, position.z);
            Vector2 goal = path[_target];
            Vector2 toGoal = goal - here;
            float step = speedMps * deltaSeconds;
            if (toGoal.magnitude <= step * 1.5f)
            {
                _target++;
                if (_target >= path.Length)
                {
                    Finished = true;
                    Hold();
                    return;
                }
                goal = path[_target];
                toGoal = goal - here;
            }
            Vector2 direction = toGoal.normalized;
            Vector3 velocity = body.linearVelocity;
            body.linearVelocity = new Vector3(
                direction.x * speedMps,
                velocity.y,
                direction.y * speedMps);
            TravelledM += step;
        }

        private void Hold()
        {
            Vector3 velocity = body.linearVelocity;
            body.linearVelocity = new Vector3(0f, velocity.y, 0f);
        }

        private bool ShouldStart()
        {
            if (_car == null)
            {
                _car = Object.FindFirstObjectByType<CarControllerV3>();
            }
            if (_car == null)
            {
                return true;
            }
            // Distance from the car's bumper to the crossing point along the car's axis.
            Vector3 local = _car.transform.InverseTransformPoint(
                new Vector3(path[0].x, _car.transform.position.y, path[0].y));
            float ahead = Mathf.Max(0f, local.z - CarControllerV3.FrontExtentM);
            // Time the pedestrian needs to reach the car's lane centre line from the path start.
            float lateral = Mathf.Abs(local.x);
            float timeToLane = lateral / speedMps;
            return ahead <= _car.commandedSpeedMps * timeToLane + StartSafetyDistanceM;
        }

        public void CollectMetrics(IDictionary<string, object> metrics)
        {
            metrics["pedestrian_placeholder"] = Label;
            metrics["pedestrian_crossing_started"] = Started;
            metrics["pedestrian_crossing_finished"] = Finished;
            metrics["pedestrian_crossing_travelled_m"] = TravelledM;
            metrics["pedestrian_declared_path_length_m"] = _pathLength;
        }
    }
}
