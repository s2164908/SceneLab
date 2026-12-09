using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V3.Episode;
using SceneLab.V3.Step;
using SceneLab.V3.Vehicle;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class VehicleSafetyMathV3Tests
    {
        [Test]
        public void StoppingDistanceMatchesTheFrozenPolicy()
        {
            const float distance = 10f * 0.2f + 10f * 10f / (2f * 8f);
            Assert.That(
                VehicleSafetyMathV3.StoppingDistance(10f, 0.2f, 8f),
                Is.EqualTo(distance).Within(1e-5f));
            Assert.That(distance, Is.EqualTo(8.25f).Within(1e-5f));
        }

        [Test]
        public void ProtectedActorStopsAtThePolicyGap()
        {
            VehicleSafetyDecisionV3 decision = VehicleSafetyMathV3.Decide(
                12f,
                10f,
                0.2f,
                8f,
                1.5f,
                conflictVisible: true,
                obstructionVisible: false,
                laneChangeRequested: false,
                protectedActorWithinSweep: true,
                laneChangeDistanceM: 3.5f,
                laneChangeDurationSeconds: 3f);
            Assert.That(decision.Action, Is.EqualTo(VehicleSafetyActionV3.Stop));
            Assert.That(decision.PredictedImpact, Is.False);
            Assert.That(decision.RequiredGapM, Is.EqualTo(9.75f).Within(1e-4f));
        }

        [Test]
        public void AVisibleConflictInsideStoppingDistanceIsPredicted()
        {
            VehicleSafetyDecisionV3 decision = VehicleSafetyMathV3.Decide(
                9f,
                10f,
                0.2f,
                8f,
                1.5f,
                conflictVisible: true,
                obstructionVisible: false,
                laneChangeRequested: false,
                protectedActorWithinSweep: true,
                laneChangeDistanceM: 3.5f,
                laneChangeDurationSeconds: 3f);
            Assert.That(decision.Action, Is.EqualTo(VehicleSafetyActionV3.Stop));
            Assert.That(decision.PredictedImpact, Is.True);
        }

        [Test]
        public void LaneChangeIsQuinticAndWithinTheLateralBound()
        {
            const float duration = 3f;
            const float distance = 3.5f;
            Assert.That(VehicleSafetyMathV3.QuinticLateral(0f, distance), Is.EqualTo(0f));
            Assert.That(VehicleSafetyMathV3.QuinticLateral(1f, distance), Is.EqualTo(distance));
            Assert.That(
                VehicleSafetyMathV3.QuinticLateralAcceleration(1f, distance, duration),
                Is.EqualTo(0f).Within(1e-4f));
            float peak = VehicleSafetyMathV3.LateralAccelerationPeak(distance, duration);
            Assert.That(peak, Is.LessThanOrEqualTo(3f));
            Assert.That(peak, Is.GreaterThan(2f));
        }

        [Test]
        public void AnActiveLaneChangeContinuesAfterTheObstructionLeavesTheCone()
        {
            VehicleSafetyDecisionV3 decision = VehicleSafetyMathV3.Decide(
                1000f,
                8f,
                0.2f,
                8f,
                1.5f,
                conflictVisible: false,
                obstructionVisible: false,
                laneChangeRequested: true,
                protectedActorWithinSweep: false,
                laneChangeDistanceM: 3.5f,
                laneChangeDurationSeconds: 3f);

            Assert.That(decision.Action, Is.EqualTo(VehicleSafetyActionV3.LaneChange));
            Assert.That(decision.SweptClear, Is.True);
            Assert.That(decision.PredictedImpact, Is.False);
        }

        [Test]
        public void SweepChecksTheSegmentNotOnlyItsEndpoints()
        {
            var path = new List<Vector2>
            {
                new Vector2(-10f, 0f),
                new Vector2(10f, 0f),
            };
            var obstacles = new List<Rect>
            {
                new Rect(-0.5f, -0.5f, 1f, 1f),
            };
            Assert.That(
                VehicleSafetyMathV3.SweptCarClear(
                    path,
                    obstacles,
                    halfWidthM: 0.9f,
                    halfLengthM: 2.1f),
                Is.False);
            Assert.That(
                VehicleSafetyMathV3.SegmentIntersectsExpanded(
                    new Vector2(-10f, 0f),
                    new Vector2(10f, 0f),
                    new Rect(0f, 1f, 1f, 1f),
                    marginM: 0.5f),
                Is.False);
        }

        [Test]
        public void CarBuildBindsFourWheelsAndContinuousDetection()
        {
            GameObject car = CarControllerV3.Build("car_v1", null, null).gameObject;
            try
            {
                CarControllerV3 controller = car.GetComponent<CarControllerV3>();
                Assert.That(controller.wheels, Has.Length.EqualTo(4));
                Assert.That(
                    controller.chassis.collisionDetectionMode,
                    Is.EqualTo(CollisionDetectionMode.ContinuousDynamic));
                Assert.That(controller.chassis.mass, Is.InRange(1200f, 1500f));
                Assert.That(controller, Is.InstanceOf<IManualStepV3>());
                Assert.That(controller, Is.InstanceOf<IEpisodeMetricsV3>());
                var metrics = new SortedDictionary<string, object>();
                controller.CollectMetrics(metrics);
                Assert.That(metrics["commanded_speed_m_s"], Is.EqualTo(10f));
                Assert.That(metrics["gap_m"], Is.EqualTo(30f));
                Assert.That(metrics["planned_lateral_acceleration_m_s2"], Is.LessThanOrEqualTo(3f));
            }
            finally
            {
                Object.DestroyImmediate(car);
            }
        }

        [Test]
        public void TheDerivedLaneChangeDurationKeepsTheQuinticInsideTheSignedActuatorLimits()
        {
            const float wheelBase = 2.7f;
            const float distance = 3.5f;
            foreach (float speed in new[] { 3f, 4f, 5f, 6f, 8f, 10f, 12f })
            {
                float duration = VehicleSafetyMathV3.DerivedLaneChangeDuration(speed, distance, 3f);
                Assert.That(duration, Is.GreaterThanOrEqualTo(3f), "never shorter than the base duration");
                float v2 = speed * speed;
                float peakAngle = Mathf.Atan(wheelBase * 5.7735027f * distance / (duration * duration * v2)) *
                                  Mathf.Rad2Deg;
                float peakRate = 60f * wheelBase * distance / (duration * duration * duration * v2) *
                                 Mathf.Rad2Deg;
                float peakLateral = VehicleSafetyMathV3.LateralAccelerationPeak(distance, duration);
                Assert.That(peakAngle, Is.LessThanOrEqualTo(0.9f * 10f + 0.01f), "angle at " + speed);
                Assert.That(peakRate, Is.LessThanOrEqualTo(0.9f * 30f + 0.05f), "rate at " + speed);
                Assert.That(peakLateral, Is.LessThanOrEqualTo(0.9f * VehicleSafetyMathV3.MaximumLateralAccelerationMps2 + 0.01f));
            }
            Assert.That(VehicleSafetyMathV3.DerivedLaneChangeDuration(8f, distance, 3f), Is.EqualTo(3f).Within(1e-4f));
            Assert.That(VehicleSafetyMathV3.DerivedLaneChangeDuration(4f, distance, 3f), Is.GreaterThan(3.5f));
        }
    }
}
