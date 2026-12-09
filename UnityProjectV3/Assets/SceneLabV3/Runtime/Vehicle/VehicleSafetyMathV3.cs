// Deterministic vehicle safety geometry shared by the car controller and its tests.
//
// The model does not choose a safety outcome. The controller uses this closed policy to brake,
// change lane, or report that the current trajectory can no longer stop before a conflict. The
// Python verifier recomputes the same quantities from telemetry; this class never supplies a
// verifier verdict.

using System;
using System.Collections.Generic;
using UnityEngine;

namespace SceneLab.V3.Vehicle
{
    public enum VehicleSafetyActionV3
    {
        Proceed,
        Stop,
        LaneChange,
    }

    public readonly struct VehicleSafetyDecisionV3
    {
        public VehicleSafetyDecisionV3(
            VehicleSafetyActionV3 action,
            float stopDistanceM,
            float requiredGapM,
            bool predictedImpact,
            bool sweptClear)
        {
            Action = action;
            StopDistanceM = stopDistanceM;
            RequiredGapM = requiredGapM;
            PredictedImpact = predictedImpact;
            SweptClear = sweptClear;
        }

        public VehicleSafetyActionV3 Action { get; }
        public float StopDistanceM { get; }
        public float RequiredGapM { get; }
        public bool PredictedImpact { get; }
        public bool SweptClear { get; }
    }

    public static class VehicleSafetyMathV3
    {
        public const float MaximumLateralAccelerationMps2 = 3.0f;
        public const float DefaultSweptMarginM = 0.5f;

        public static float StoppingDistance(
            float speedMps,
            float latencySeconds,
            float decelerationMps2)
        {
            if (speedMps < 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(speedMps));
            }
            if (latencySeconds < 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(latencySeconds));
            }
            if (decelerationMps2 <= 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(decelerationMps2));
            }
            return speedMps * latencySeconds +
                   speedMps * speedMps / (2f * decelerationMps2);
        }

        public static VehicleSafetyDecisionV3 Decide(
            float gapM,
            float speedMps,
            float latencySeconds,
            float decelerationMps2,
            float policyDistanceM,
            bool conflictVisible,
            bool obstructionVisible,
            bool laneChangeRequested,
            bool protectedActorWithinSweep,
            float laneChangeDistanceM,
            float laneChangeDurationSeconds)
        {
            if (gapM < 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(gapM));
            }
            if (policyDistanceM < 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(policyDistanceM));
            }
            float stopDistance = StoppingDistance(
                speedMps,
                latencySeconds,
                decelerationMps2);
            float requiredGap = policyDistanceM + stopDistance;
            if (!conflictVisible && !obstructionVisible && !laneChangeRequested)
            {
                return new VehicleSafetyDecisionV3(
                    VehicleSafetyActionV3.Proceed,
                    stopDistance,
                    requiredGap,
                    false,
                    true);
            }

            bool canStop = gapM >= requiredGap;
            float peakLateral = laneChangeDurationSeconds <= 0f
                ? float.PositiveInfinity
                : LateralAccelerationPeak(laneChangeDistanceM, laneChangeDurationSeconds);
            bool sweptClear = !protectedActorWithinSweep &&
                              peakLateral <= MaximumLateralAccelerationMps2;
            if (laneChangeRequested && sweptClear)
            {
                return new VehicleSafetyDecisionV3(
                    VehicleSafetyActionV3.LaneChange,
                    stopDistance,
                    requiredGap,
                    false,
                    true);
            }
            return new VehicleSafetyDecisionV3(
                VehicleSafetyActionV3.Stop,
                stopDistance,
                requiredGap,
                !canStop,
                sweptClear);
        }

        public static float QuinticSmooth(float progress)
        {
            float t = Mathf.Clamp01(progress);
            return t * t * t * (10f + t * (-15f + 6f * t));
        }

        public static float QuinticLateral(float progress, float distanceM)
        {
            return QuinticSmooth(progress) * distanceM;
        }

        public static float QuinticLateralAcceleration(
            float progress,
            float distanceM,
            float durationSeconds)
        {
            if (durationSeconds <= 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(durationSeconds));
            }
            float t = Mathf.Clamp01(progress);
            float secondDerivative = 60f * t - 180f * t * t + 120f * t * t * t;
            return distanceM * secondDerivative / (durationSeconds * durationSeconds);
        }

        // The shortest lane-change duration, at least ``baseSeconds``, for which the quintic path stays inside the signed
        // actuator limits with a 10 % margin (bicycle model, small angles): road-wheel steer angle <= 0.9 * 10 deg, steer
        // rate <= 0.9 * 30 deg/s, lateral acceleration <= 0.9 * MaximumLateralAccelerationMps2. DEC-91: the planner plans
        // within the limits; the limits are not raised. Peak |y''| = 5.7735 D / T^2, peak |y'''| = 60 D / T^3,
        // steer = atan(L y'' / v^2).
        public static float DerivedLaneChangeDuration(
            float speedMps,
            float distanceM,
            float baseSeconds,
            float wheelBaseM = 2.7f,
            float steerLimitDeg = 10f,
            float steerRateLimitDegS = 30f,
            float margin = 0.9f)
        {
            float v = Mathf.Max(1f, speedMps);
            float d = Mathf.Abs(distanceM);
            float v2 = v * v;
            float tAngle = Mathf.Sqrt(
                wheelBaseM * 5.7735027f * d /
                (v2 * Mathf.Tan(margin * steerLimitDeg * Mathf.Deg2Rad)));
            float tRate = Mathf.Pow(
                60f * wheelBaseM * d / (v2 * margin * steerRateLimitDegS * Mathf.Deg2Rad),
                1f / 3f);
            float tLateral = Mathf.Sqrt(5.7735027f * d / (margin * MaximumLateralAccelerationMps2));
            return Mathf.Max(baseSeconds, Mathf.Max(tAngle, Mathf.Max(tRate, tLateral)));
        }

        public static float LateralAccelerationPeak(
            float distanceM,
            float durationSeconds)
        {
            if (durationSeconds <= 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(durationSeconds));
            }
            // max |d2/dt2 (10t^3 - 15t^4 + 6t^5)| = 10/sqrt(3).
            return Mathf.Abs(distanceM) * 5.7735027f /
                   (durationSeconds * durationSeconds);
        }

        public static bool SweptCarClear(
            IReadOnlyList<Vector2> path,
            IReadOnlyList<Rect> obstacles,
            float halfWidthM,
            float halfLengthM,
            float marginM = DefaultSweptMarginM)
        {
            if (path == null || path.Count == 0)
            {
                return false;
            }
            if (halfWidthM < 0f || halfLengthM < 0f || marginM < 0f)
            {
                throw new ArgumentOutOfRangeException("vehicle half extents and margin must be non-negative");
            }
            if (obstacles == null || obstacles.Count == 0)
            {
                return true;
            }
            float radius = Mathf.Sqrt(halfWidthM * halfWidthM + halfLengthM * halfLengthM) +
                           marginM;
            if (path.Count == 1)
            {
                return PointClear(path[0], obstacles, radius);
            }
            for (int index = 0; index + 1 < path.Count; index++)
            {
                foreach (Rect obstacle in obstacles)
                {
                    if (SegmentIntersectsExpanded(path[index], path[index + 1], obstacle, radius))
                    {
                        return false;
                    }
                }
            }
            return true;
        }

        public static bool SegmentIntersectsExpanded(
            Vector2 start,
            Vector2 end,
            Rect obstacle,
            float marginM)
        {
            if (marginM < 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(marginM));
            }
            float minX = obstacle.xMin - marginM;
            float maxX = obstacle.xMax + marginM;
            float minY = obstacle.yMin - marginM;
            float maxY = obstacle.yMax + marginM;
            float deltaX = end.x - start.x;
            float deltaY = end.y - start.y;
            float enter = 0f;
            float exit = 1f;
            return ClipAxis(start.x, deltaX, minX, maxX, ref enter, ref exit) &&
                   ClipAxis(start.y, deltaY, minY, maxY, ref enter, ref exit) &&
                   enter <= exit;
        }

        private static bool PointClear(Vector2 point, IReadOnlyList<Rect> obstacles, float radius)
        {
            foreach (Rect obstacle in obstacles)
            {
                if (point.x >= obstacle.xMin - radius &&
                    point.x <= obstacle.xMax + radius &&
                    point.y >= obstacle.yMin - radius &&
                    point.y <= obstacle.yMax + radius)
                {
                    return false;
                }
            }
            return true;
        }

        private static bool ClipAxis(
            float origin,
            float direction,
            float low,
            float high,
            ref float enter,
            ref float exit)
        {
            if (Mathf.Abs(direction) < 1e-12f)
            {
                return origin >= low && origin <= high;
            }
            float first = (low - origin) / direction;
            float second = (high - origin) / direction;
            if (first > second)
            {
                float swap = first;
                first = second;
                second = swap;
            }
            enter = Mathf.Max(enter, first);
            exit = Mathf.Min(exit, second);
            return enter <= exit;
        }
    }
}
