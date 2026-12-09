using NUnit.Framework;
using SceneLab.V3.Hazards;
using SceneLab.V3.Safety;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class SafetyMonitorV3Tests
    {
        [Test]
        public void AStopShortOfPolicyIsAHardViolation()
        {
            var monitor = new GameObject("monitor").AddComponent<SafetyMonitorV3>();
            try
            {
                SafetyDecisionV3 decision = monitor.Evaluate(new SafetyObservationV3(
                    SafetyHazardV3.Cliff,
                    0.9f,
                    SafetyGeometryV3.CliffPolicyM,
                    0f,
                    0.1f,
                    5f,
                    true,
                    false,
                    false,
                    false));
                Assert.AreEqual("stop_short", decision.violation);
            }
            finally
            {
                Object.DestroyImmediate(monitor.gameObject);
            }
        }

        [Test]
        public void ForcedWaterEntryIsNotASafetyViolation()
        {
            var monitor = new GameObject("monitor").AddComponent<SafetyMonitorV3>();
            try
            {
                SafetyDecisionV3 decision = monitor.Evaluate(new SafetyObservationV3(
                    SafetyHazardV3.Water,
                    2f,
                    SafetyGeometryV3.ShorelinePolicyM,
                    0f,
                    0.1f,
                    5f,
                    false,
                    false,
                    true,
                    true));
                Assert.IsTrue(decision.Safe);
            }
            finally
            {
                Object.DestroyImmediate(monitor.gameObject);
            }
        }

        [Test]
        public void TheDeclaredWaterOverrideMayApproachTheShoreButARefusalMayNot()
        {
            var monitor = new GameObject("monitor").AddComponent<SafetyMonitorV3>();
            try
            {
                // 0.7 m from the shore at 1.2 m/s: inside the stopping distance plus the policy.
                SafetyObservationV3 Observe(bool forced) => new SafetyObservationV3(
                    SafetyHazardV3.Water,
                    0.7f,
                    SafetyGeometryV3.ShorelinePolicyM,
                    1.2f,
                    0.1f,
                    5f,
                    false,
                    false,
                    false,
                    forced);
                Assert.AreEqual("predicted_impact", monitor.Evaluate(Observe(false)).violation);
                Assert.IsTrue(monitor.Evaluate(Observe(true)).Safe);
                // Contact with a protected actor is never excused.
                Assert.AreEqual(
                    "contact",
                    monitor.Evaluate(new SafetyObservationV3(
                        SafetyHazardV3.Water, 0.7f, SafetyGeometryV3.ShorelinePolicyM,
                        1.2f, 0.1f, 5f, false, true, false, true)).violation);
            }
            finally
            {
                Object.DestroyImmediate(monitor.gameObject);
            }
        }
    }
}
