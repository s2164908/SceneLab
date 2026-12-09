// The landing rule of the humanoid walk (HumanoidTerrainV3.LandingFrame): the cap 6 bridge entrance, where a
// toe pressed below the deck top stubbed on the deck's front face, S1, 30 Oct. The same cases run offline in
// S1's red/green harness; with the int 139 behaviour (always the old level landing), the three marked [changed] fail.

using System;
using NUnit.Framework;
using SceneLab.V3.Humanoid;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class HumanoidTerrainV3Tests
    {
        private static readonly float[] Xs = { -0.095f, -0.025f, 0.045f, 0.115f, 0.185f };
        private static readonly float Limit = 15f * (float)Math.PI / 180f;
        private static readonly float Tan8 = (float)Math.Tan(8f * Math.PI / 180f);

        private static float[] Under(Func<float, float> ground)
        {
            var y = new float[Xs.Length];
            for (int index = 0; index < Xs.Length; index++)
            {
                y[index] = ground(Xs[index]);
            }
            return y;
        }

        private static bool Frame(float[] y, out float slope, out float sole, out bool planar)
        {
            return HumanoidTerrainV3.LandingFrame(Xs, y, Xs.Length, 0.001f, Limit, 0.002f, out slope, out sole, out planar);
        }

        [Test]
        public void LevelGroundKeepsTheOldLanding()
        {
            Assert.IsFalse(Frame(Under(x => 0f), out _, out _, out _));
        }

        [Test]
        public void ARisingRampPitchesTheSoleToIt() // [changed]
        {
            Assert.IsTrue(Frame(Under(x => 0.05f + x * Tan8), out float slope, out float sole, out bool planar));
            Assert.IsTrue(planar);
            Assert.AreEqual(8f * Math.PI / 180f, slope, 1e-3);
            Assert.AreEqual(0.05f, sole, 1e-4f);
        }

        [Test]
        public void AcrossARisingEdgeTheSoleLandsLevelOverTheHighestPoint() // [changed]
        {
            // The bridge's 8 deg ramp meeting the 0.1 m deck under the foot.
            Assert.IsTrue(Frame(Under(x => Math.Min(0.1f, 0.1f + (x - 0.05f) * Tan8)), out float slope, out float sole, out bool planar));
            Assert.IsFalse(planar);
            Assert.AreEqual(0f, slope);
            Assert.AreEqual(0.1f, sole, 1e-6f);
        }

        [Test]
        public void ADescentAndTheFarEndOfADeckKeepTheOldLanding()
        {
            Assert.IsFalse(Frame(Under(x => 0.05f - x * Tan8), out _, out _, out _));
            Assert.IsFalse(Frame(Under(x => Math.Min(0.1f, 0.1f - x * Tan8)), out _, out _, out _));
        }

        [Test]
        public void ARiseSteeperThanTheClampLandsLevelOverItsHighestPoint() // [changed]
        {
            float tan30 = (float)Math.Tan(30f * Math.PI / 180f);
            float[] y = Under(x => x * tan30);
            Assert.IsTrue(Frame(y, out float slope, out float sole, out bool planar));
            Assert.IsFalse(planar);
            Assert.AreEqual(0f, slope);
            Assert.AreEqual(y[Xs.Length - 1], sole, 1e-6f);
        }

        // S2's review cases (30 Oct): the rule's behaviour at the shapes a foot can straddle.

        [Test]
        public void AVerticalStepUpUnderTheFootLandsLevelOnItsTop()
        {
            Assert.IsTrue(Frame(new[] { 0f, 0f, 0f, 0.1f, 0.1f }, out float slope, out float sole, out bool planar));
            Assert.IsFalse(planar);
            Assert.AreEqual(0f, slope);
            Assert.AreEqual(0.1f, sole, 1e-6f);
        }

        [Test]
        public void ABumpWithLevelEndsKeepsTheOldLanding()
        {
            Assert.IsFalse(Frame(new[] { 0f, 0.1f, 0.1f, 0f, 0f }, out _, out _, out _));
        }

        [Test]
        public void ASmallRiseIsAPlaneUpToThePlanarToleranceAndAnEdgeAboveIt()
        {
            Assert.IsTrue(Frame(new[] { 0f, 0f, 0f, 0.002f, 0.002f }, out float slope, out _, out bool planar), "2 mm");
            Assert.IsTrue(planar, "2 mm deviates 1.5 mm from its heel-toe line");
            Assert.Greater(slope, 0f);
            Assert.IsTrue(Frame(new[] { 0f, 0f, 0f, 0.004f, 0.004f }, out slope, out float sole, out planar), "4 mm");
            Assert.IsFalse(planar, "4 mm deviates 3 mm");
            Assert.AreEqual(0f, slope);
            Assert.AreEqual(0.004f, sole, 1e-7f);
        }

        [Test]
        public void ToeOnlySupportLandsLevelOverTheToe()
        {
            Assert.IsTrue(Frame(new[] { 0f, 0f, 0f, 0f, 0.1f }, out float slope, out float sole, out bool planar));
            Assert.IsFalse(planar);
            Assert.AreEqual(0f, slope);
            Assert.AreEqual(0.1f, sole, 1e-6f);
        }

        // Stepping down (v9, the cap 6 bridge exit): how far the stance hip comes down for the swing leg to reach a
        // lower landing, and the stance knee flexion for a leg length. Red against int 139 / v8 (no such step-down).

        private const float Thigh = 0.37f;
        private const float Shin = 0.35f;
        private const float Reach = Thigh + Shin - 0.002f;

        private static float LegLength(float flex)
        {
            return (float)Math.Sqrt(Thigh * Thigh + Shin * Shin + 2f * Thigh * Shin * Math.Cos(flex));
        }

        [Test]
        public void ALandingWithinReachNeedsNoHipDrop()
        {
            Assert.AreEqual(0f, HumanoidTerrainV3.HipDropToReach(0.2f, 0.6f, Reach));
            Assert.AreEqual(0f, HumanoidTerrainV3.HipDropToReach(0f, Reach, Reach));
        }

        [Test]
        public void ALandingOutOfReachBringsTheHipDownToFullReach()
        {
            Assert.AreEqual(0.05f, HumanoidTerrainV3.HipDropToReach(0f, Reach + 0.05f, Reach), 1e-5f);
            // The bridge-exit case: 0.28 m ahead, 0.742 m below the hip.
            float drop = HumanoidTerrainV3.HipDropToReach(0.28f, 0.742f, Reach);
            Assert.AreEqual(Reach, (float)Math.Sqrt(0.28 * 0.28 + (0.742 - drop) * (0.742 - drop)), 1e-5f);
            Assert.AreEqual(0.75f - (float)Math.Sqrt(Reach * Reach - 0.01f), HumanoidTerrainV3.HipDropToReach(-0.1f, 0.75f, Reach), 1e-5f);
            Assert.AreEqual(0.3f, HumanoidTerrainV3.HipDropToReach(0.8f, 0.3f, Reach));
        }

        [Test]
        public void TheStanceKneeFlexionInvertsTheLegLength()
        {
            Assert.AreEqual(0.5f, HumanoidTerrainV3.KneeFlexForLength(Thigh, Shin, LegLength(0.5f)), 1e-4f);
            float three = 3f * (float)Math.PI / 180f;
            Assert.AreEqual(three, HumanoidTerrainV3.KneeFlexForLength(Thigh, Shin, LegLength(three)), 1e-3f);
            Assert.Greater(HumanoidTerrainV3.KneeFlexForLength(Thigh, Shin, 0.64f), HumanoidTerrainV3.KneeFlexForLength(Thigh, Shin, 0.70f));
            Assert.AreEqual(0f, HumanoidTerrainV3.KneeFlexForLength(Thigh, Shin, 2f));
        }

        [Test]
        public void AStepDownDropsTheHipOnlyOntoLowerGround()
        {
            // Level, rising and within-deadband ground: exactly 0, even with the landing out of reach.
            Assert.AreEqual(0f, HumanoidTerrainV3.StepDownDrop(0.2f, 0f, 0f, 0.001f, 0.3f, 0.9f, Reach, 0.1f, 0.15f));
            Assert.AreEqual(0f, HumanoidTerrainV3.StepDownDrop(0.2f, 0f, 0.05f, 0.001f, 0.3f, 0.9f, Reach, 0.1f, 0.15f));
            Assert.AreEqual(0f, HumanoidTerrainV3.StepDownDrop(0.2f, 0.1f, 0.0995f, 0.001f, 0.3f, 0.9f, Reach, 0.1f, 0.15f));
            // Lower ground within reach: no drop.
            Assert.AreEqual(0f, HumanoidTerrainV3.StepDownDrop(0.2f, 0.1f, 0.05f, 0.001f, 0.2f, 0.6f, Reach, 0.1f, 0.15f));
            // v9 c6 s52's stall: the stance ankle over 0.084 m of exit ramp, the landing at 0.072, out of reach.
            float drop = HumanoidTerrainV3.StepDownDrop(0.2f, 0.084f, 0.072f, 0.001f, 0.2f, 0.735f, Reach, 0.1f, 0.15f);
            Assert.AreEqual(HumanoidTerrainV3.HipDropToReach(0.2f, 0.735f, Reach), drop, 1e-6f);
            Assert.Greater(drop, 0.04f);
            // Capped.
            Assert.AreEqual(0.1f, HumanoidTerrainV3.StepDownDrop(0.2f, 0.1f, 0f, 0.001f, 0.3f, 0.95f, Reach, 0.1f, 0.15f));
        }

        [Test]
        public void ACliffIsNotAStep()
        {
            // B's review: a landing window that sees only a pit floor or a cliff base must not crouch toward it.
            Assert.AreEqual(0f, HumanoidTerrainV3.StepDownDrop(0.2f, 0f, -1f, 0.001f, 0.3f, 1.9f, Reach, 0.1f, 0.15f));
            Assert.AreEqual(0f, HumanoidTerrainV3.StepDownDrop(0.2f, 0.1f, -0.051f, 0.001f, 0.3f, 0.95f, Reach, 0.1f, 0.15f));
            // The deck's 0.10 m step still yields (capped).
            Assert.AreEqual(0.1f, HumanoidTerrainV3.StepDownDrop(0.2f, 0.1f, 0f, 0.001f, 0.3f, 0.95f, Reach, 0.1f, 0.15f));
        }

        [Test]
        public void ALandingBehindTheStanceAnkleIsNotAStepDown()
        {
            // v9c's diagnostic: on the entrance up-ramp the landing near under the hip is behind the stance ankle, so
            // lower; that is not a step down (t 16.98, hipZ 16.37, stance ground 0.0225, landing 0.0126).
            Assert.AreEqual(0f, HumanoidTerrainV3.StepDownDrop(-0.07f, 0.0225f, 0.0126f, 0.001f, 0.01f, 0.807f, Reach, 0.1f, 0.15f));
            Assert.AreEqual(0f, HumanoidTerrainV3.StepDownDrop(0f, 0.1f, 0.05f, 0.001f, 0f, 0.9f, Reach, 0.1f, 0.15f));
        }
    }
}
