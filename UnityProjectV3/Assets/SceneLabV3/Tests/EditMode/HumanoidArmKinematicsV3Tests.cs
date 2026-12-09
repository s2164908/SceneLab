using NUnit.Framework;
using SceneLab.V3.Humanoid;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class HumanoidArmKinematicsV3Tests
    {
        [Test]
        public void AnArmAtRestHangsStraightDownFromItsShoulder()
        {
            foreach (int side in new[] { -1, 1 })
            {
                Vector3 hand = HumanoidArmKinematicsV3.Hand(side, new ArmPoseV3(0f, 0f, 0f));
                Vector3 shoulder = HumanoidArmKinematicsV3.Shoulder(side);
                Assert.AreEqual(shoulder.x, hand.x, 1e-5f);
                Assert.AreEqual(shoulder.y - HumanoidArmKinematicsV3.ReachM, hand.y, 1e-5f);
                Assert.AreEqual(0f, hand.z, 1e-5f);
            }
        }

        [Test]
        public void NegativePitchSwingsTheArmForwardAndAbductionMovesItOutward()
        {
            Vector3 forward = HumanoidArmKinematicsV3.UpperArmDirection(
                new ArmPoseV3(-90f * Mathf.Deg2Rad, 0f, 0f));
            Assert.AreEqual(1f, forward.z, 1e-5f);
            Vector3 right = HumanoidArmKinematicsV3.UpperArmDirection(
                new ArmPoseV3(0f, 30f * Mathf.Deg2Rad, 0f));
            Assert.Greater(right.x, 0.4f, "positive abduction moves a right arm outward");
        }

        [Test]
        public void ABentElbowBringsTheHandForwardOfAStraightHangingArm()
        {
            Vector3 hand = HumanoidArmKinematicsV3.Hand(
                1,
                new ArmPoseV3(0f, 0f, -90f * Mathf.Deg2Rad));
            Assert.Greater(hand.z, 0.2f);
            Assert.AreEqual(
                HumanoidArmKinematicsV3.Elbow(1, new ArmPoseV3(0f, 0f, 0f)).y,
                hand.y,
                0.05f);
        }

        [Test]
        public void TheSolverReachesEveryCap4HandTargetOnBothSides()
        {
            // Hand centres 0.1875 m either side of a box centre; the box centres of the cap 4
            // layout, in the torso frame (the torso centre is 0.875 + 0.22 = 1.095 m high).
            Vector3[] boxCentres =
            {
                new Vector3(-0.24f, 1.20f - 1.095f, 0.38f),
                new Vector3(0.24f, 1.15f - 1.095f, 0.38f),
                new Vector3(0.0f, 1.20f - 1.095f, 0.38f),
            };
            foreach (Vector3 box in boxCentres)
            {
                for (int side = -1; side <= 1; side += 2)
                {
                    Vector3 target = box + new Vector3(side * 0.1875f, 0f, 0f);
                    ArmPoseV3 seed = new ArmPoseV3(-0.8f, side * 0.2f, -1.0f);
                    ArmPoseV3 pose = HumanoidArmKinematicsV3.Solve(side, target, seed, out float residual);
                    Assert.Less(residual, 0.015f, "side " + side + " target " + target);
                    Assert.Less(
                        Vector3.Distance(HumanoidArmKinematicsV3.Hand(side, pose), target),
                        0.015f);
                    // The fourth degree of freedom keeps the pad flat: a rolled pad pinches by an edge.
                    Vector3 pad = HumanoidArmKinematicsV3.PadNormal(pose);
                    Assert.Less(Mathf.Abs(pad.y), 0.2f, "pad normal " + pad + " side " + side + " " + target);
                }
            }
        }

        [Test]
        public void AToeInIsSolvedAsAToeInNotItsMirror()
        {
            // S2: constraining only the pad normal's y and z let the x-mirrored normal fit, which is a toe-out.
            foreach (int side in new[] { -1, 1 })
            {
                float toe = 20f * Mathf.Deg2Rad;
                Vector3 wanted = new Vector3(Mathf.Cos(toe), 0f, -Mathf.Sin(toe));
                Vector3 target = new Vector3(side * 0.20f, -0.10f, 0.35f);
                ArmPoseV3 seed = new ArmPoseV3(-0.8f, side * 0.2f, -1.0f);
                ArmPoseV3 pose = HumanoidArmKinematicsV3.Solve(
                    side, target, seed, out float residual, wanted, HumanoidArmKinematicsV3.DefaultPadWeightM);
                Vector3 pad = HumanoidArmKinematicsV3.PadNormal(pose);
                float along = Mathf.Max(Vector3.Dot(pad, wanted), Vector3.Dot(pad, -wanted));
                Assert.Greater(along, 0.97f, "side " + side + " pad " + pad + " wanted " + wanted + " residual " + residual);
                // Same sign as the target on x either way round: a mirrored solution would have the z component of the
                // opposite sign relative to x.
                Assert.Greater(pad.x * pad.z * wanted.x * wanted.z, 0f, "side " + side + " pad " + pad);
            }
        }

        [Test]
        public void ANarrowedAbductionLimitIsRespected()
        {
            ArmPoseV3 pose = HumanoidArmKinematicsV3.Solve(
                -1,
                new Vector3(-0.50f, 0.20f, 0.10f),
                new ArmPoseV3(-0.4f, -0.5f, -1.0f),
                out float residual,
                default,
                HumanoidArmKinematicsV3.DefaultPadWeightM,
                60f);
            Assert.LessOrEqual(Mathf.Abs(pose.abductionRad), 60f * Mathf.Deg2Rad + 1e-4f);
        }

        [Test]
        public void TheRearEdgeGripReachesItsPadPlaneFromTheStandPose()
        {
            // docs/stage31/cap4_grasp_geometry_senior.md: hands 0.18 m behind and 0.02 m below the box centre (the
            // wrist 30 mm behind the rear face), the holder (right) pad yawed by a small stance-compensating toe-in,
            // the follower straight across; seeded from the Stand poses logged with the 60 deg IK cap (lane C,
            // stage31-cap4-diag3-abd60-toe0). The pad normal must lie in the requested plane, not in its x-mirror.
            Vector3 box = new Vector3(-0.231f, 0.106f, 0.381f);
            foreach (float toeDeg in new[] { -6f, -3f, 0f, 3f, 6f })
            {
                for (int side = -1; side <= 1; side += 2)
                {
                    float yaw = side == 1 ? -toeDeg * Mathf.Deg2Rad : 0f;
                    Vector3 padTarget = new Vector3(Mathf.Cos(yaw), 0f, -Mathf.Sin(yaw));
                    float weight = side == 1 ? 0.3f : HumanoidArmKinematicsV3.DefaultPadWeightM;
                    ArmPoseV3 seed = side == 1
                        ? Degrees(-47.4f, -16.2f, -119.9f, -22.1f, -25.8f)
                        : Degrees(-37.2f, -60.0f, -79.5f, -33.4f, -69.6f);
                    foreach (float outward in new[] { 0.05f, -0.012f })
                    {
                        Vector3 target = box + new Vector3(side * (0.1875f + outward), -0.02f, -0.18f);
                        seed = HumanoidArmKinematicsV3.Solve(side, target, seed, out float residual, padTarget, weight);
                        string where = "side " + side + " toe " + toeDeg + " outward " + outward;
                        Assert.Less(residual, 0.005f, where);
                        Assert.Greater(
                            Mathf.Abs(Vector3.Dot(HumanoidArmKinematicsV3.PadNormal(seed), padTarget)),
                            0.998f,
                            where + ": pad " + HumanoidArmKinematicsV3.PadNormal(seed));
                    }
                }
            }
        }

        private static ArmPoseV3 Degrees(float pitch, float abduction, float elbow, float twist, float wrist)
        {
            return new ArmPoseV3(
                pitch * Mathf.Deg2Rad,
                abduction * Mathf.Deg2Rad,
                elbow * Mathf.Deg2Rad,
                twist * Mathf.Deg2Rad,
                wrist * Mathf.Deg2Rad);
        }

        [Test]
        public void ATargetBeyondTheReachIsReportedNotHidden()
        {
            HumanoidArmKinematicsV3.Solve(
                1,
                new Vector3(0.21f, 0.26f, 1.2f),
                new ArmPoseV3(-0.8f, 0.2f, -1.0f),
                out float residual);
            Assert.Greater(residual, 0.5f);
        }
    }
}
