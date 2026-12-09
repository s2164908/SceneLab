// Forward and inverse kinematics of one humanoid arm in the torso frame (x right, y up, z forward).
// The shoulder is a spherical joint with three degrees of freedom (the builder's pitch about X, axial
// rotation about the arm's own axis, abduction about Z), the elbow a revolute joint about the hand's
// X axis; the arm hangs along -Y at rest. The numbers are the builder's (PhysHumanoidBuilderV3):
// shoulders 0.21 m either side and 0.26 m above the torso centre, upper arm 0.30 m, forearm 0.26 m to
// the hand centre. The shoulder composition is fitted to the simulated hands and pad normals
// (HumanoidArmCalibrationV3Tests.ShoulderTwistMeasurement, 32 poses, rms 1 cm / 2 cm):
//   R = Rx(pitch / 2) * Rotation(rotation vector (0, axial, abduction)) * Rx(pitch / 2).
// The upper arm points along R * (0, -1, 0); the elbow axis, which is also the hand's pad normal, is
// R * (1, 0, 0). Pure functions, no scene access.

using System;
using UnityEngine;

namespace SceneLab.V3.Humanoid
{
    public readonly struct ArmPoseV3
    {
        public readonly float pitchRad;
        public readonly float abductionRad;
        public readonly float elbowRad;
        public readonly float twistRad;
        public readonly float wristRad;

        public ArmPoseV3(
            float pitchRad,
            float abductionRad,
            float elbowRad,
            float twistRad = 0f,
            float wristRad = 0f)
        {
            this.wristRad = wristRad;
            this.pitchRad = pitchRad;
            this.abductionRad = abductionRad;
            this.elbowRad = elbowRad;
            this.twistRad = twistRad;
        }
    }

    public static class HumanoidArmKinematicsV3
    {
        public const float UpperArmM = 0.30f;
        public const float ForearmM = 0.26f;
        public const float ShoulderHalfWidthM = 0.21f;
        public const float ShoulderAboveTorsoCentreM = 0.26f;
        public const float ReachM = UpperArmM + ForearmM;

        // The builder's drive limits (degrees): shoulder pitch, abduction, axial rotation, elbow.
        public const float PitchMinDeg = -80f;
        public const float PitchMaxDeg = 75f;
        // Body parameter (docs/stage31/humanoid_limits.md): the shoulder swings out to 90 deg, as a real shoulder does;
        // 60 deg left an off-midline pick with a 25 deg pad toe-in out of reach.
        public const float AbductionLimitDeg = 90f;
        public const float TwistLimitDeg = 100f;
        public const float WristLimitDeg = 90f;
        // Sign of the wrist roll about the forearm axis against the Unity hinge (measured).
        public const float WristSign = -1f;
        public const float ElbowMinDeg = -130f;
        public const float ElbowMaxDeg = 5f;

        // Weights of the pad-normal terms against the hand position (metres per unit of the normal's
        // component): the vertical component (a rolled pad pinches the box by an edge) matters most.
        public const float DefaultPadWeightM = 0.02f;

        /// <summary>side: -1 for the left arm (x &lt; 0), +1 for the right.</summary>
        public static Vector3 Shoulder(int side)
        {
            return new Vector3(side * ShoulderHalfWidthM, ShoulderAboveTorsoCentreM, 0f);
        }

        private static Quaternion ShoulderRotation(ArmPoseV3 pose)
        {
            Quaternion half = Quaternion.AngleAxis(pose.pitchRad * 0.5f * Mathf.Rad2Deg, Vector3.right);
            Vector3 swing = new Vector3(0f, pose.twistRad, pose.abductionRad);
            float angle = swing.magnitude;
            Quaternion middle = angle < 1e-6f
                ? Quaternion.identity
                : Quaternion.AngleAxis(angle * Mathf.Rad2Deg, swing / angle);
            return half * middle * half;
        }

        public static Vector3 UpperArmDirection(ArmPoseV3 pose)
        {
            return ShoulderRotation(pose) * new Vector3(0f, -1f, 0f);
        }

        /// <summary>The elbow's hinge axis, which is also the hand's pad normal, in the torso frame.</summary>
        public static Vector3 ElbowAxis(ArmPoseV3 pose)
        {
            return ShoulderRotation(pose) * Vector3.right;
        }

        public static Vector3 ForearmDirection(ArmPoseV3 pose)
        {
            Quaternion shoulder = ShoulderRotation(pose);
            Vector3 upper = shoulder * new Vector3(0f, -1f, 0f);
            Vector3 axis = shoulder * Vector3.right;
            float c = Mathf.Cos(pose.elbowRad);
            float s = Mathf.Sin(pose.elbowRad);
            return upper * c + Vector3.Cross(axis, upper) * s + axis * (Vector3.Dot(axis, upper) * (1f - c));
        }

        public static Vector3 Elbow(int side, ArmPoseV3 pose)
        {
            return Shoulder(side) + UpperArmDirection(pose) * UpperArmM;
        }

        /// <summary>The hand centre in the torso frame.</summary>
        public static Vector3 Hand(int side, ArmPoseV3 pose)
        {
            return Elbow(side, pose) + ForearmDirection(pose) * ForearmM;
        }

        /// <summary>The hand's pad normal in the torso frame (ideally horizontal, along X).</summary>
        public static Vector3 PadNormal(ArmPoseV3 pose)
        {
            // The wrist rolls the hand about the forearm's own axis.
            Vector3 forearm = ForearmDirection(pose);
            Quaternion roll = Quaternion.AngleAxis(WristSign * pose.wristRad * Mathf.Rad2Deg, forearm);
            return roll * ElbowAxis(pose);
        }

        public static ArmPoseV3 Clamp(ArmPoseV3 pose)
        {
            return Clamp(pose, AbductionLimitDeg);
        }

        // abductionLimitDeg narrows the swing for a phase that must not use the full range (cap 4 Stand).
        public static ArmPoseV3 Clamp(ArmPoseV3 pose, float abductionLimitDeg)
        {
            return new ArmPoseV3(
                Mathf.Clamp(pose.pitchRad, PitchMinDeg * Mathf.Deg2Rad, PitchMaxDeg * Mathf.Deg2Rad),
                Mathf.Clamp(
                    pose.abductionRad,
                    -abductionLimitDeg * Mathf.Deg2Rad,
                    abductionLimitDeg * Mathf.Deg2Rad),
                Mathf.Clamp(pose.elbowRad, ElbowMinDeg * Mathf.Deg2Rad, ElbowMaxDeg * Mathf.Deg2Rad),
                Mathf.Clamp(pose.twistRad, -TwistLimitDeg * Mathf.Deg2Rad, TwistLimitDeg * Mathf.Deg2Rad),
                Mathf.Clamp(pose.wristRad, -WristLimitDeg * Mathf.Deg2Rad, WristLimitDeg * Mathf.Deg2Rad));
        }

        private const int Joints = 5;
        private const int Rows = 6;

        private static void Residuals(
            int side,
            ArmPoseV3 pose,
            Vector3 target,
            Vector3 padTarget,
            float padWeight,
            float[] result)
        {
            Vector3 error = target - Hand(side, pose);
            Vector3 pad = PadNormal(pose);
            result[0] = error.x;
            result[1] = error.y;
            result[2] = error.z;
            // The pad normal wanted (horizontal, along X unless the caller steers its yaw). The pad is symmetric about
            // its face, so the normal may point either way along the target: compare with whichever is nearer, on all
            // three components. Comparing only y and z let a toe-in solve as its x-mirror, a toe-out (S2, cap 4).
            Vector3 toward = pad - padTarget;
            Vector3 away = pad + padTarget;
            Vector3 padError = toward.sqrMagnitude <= away.sqrMagnitude ? toward : away;
            result[3] = -padError.x * padWeight;
            result[4] = -padError.y * padWeight;
            result[5] = -padError.z * padWeight;
        }

        private static ArmPoseV3 Offset(ArmPoseV3 pose, int index, float delta)
        {
            return new ArmPoseV3(
                pose.pitchRad + (index == 0 ? delta : 0f),
                pose.abductionRad + (index == 1 ? delta : 0f),
                pose.elbowRad + (index == 2 ? delta : 0f),
                pose.twistRad + (index == 3 ? delta : 0f),
                pose.wristRad + (index == 4 ? delta : 0f));
        }

        /// <summary>
        /// Damped Gauss-Newton on the hand centre and the pad normal. Returns the pose within the
        /// joint limits that puts the hand closest to <paramref name="target"/> with the pad normal
        /// horizontal and matching <paramref name="padTarget"/> (default along X); <paramref name="residualM"/> is the
        /// remaining distance of the hand (0 when reachable). The wrist rolls the pad normal's tilt
        /// away and the shoulder's axial rotation steers its yaw: five joints, five conditions.
        /// </summary>
        public static ArmPoseV3 Solve(
            int side,
            Vector3 target,
            ArmPoseV3 seed,
            out float residualM,
            Vector3 padTarget = default,
            float padWeight = DefaultPadWeightM,
            float abductionLimitDeg = AbductionLimitDeg)
        {
            if (padTarget == default)
            {
                padTarget = Vector3.right;
            }
            ArmPoseV3 pose = Clamp(seed, abductionLimitDeg);
            const float step = 1e-3f;
            const float lambda = 1e-3f;
            var base0 = new float[Rows];
            var shifted = new float[Rows];
            var jacobian = new float[Rows, Joints];
            var normal = new float[Joints, Joints];
            var rhs = new float[Joints];
            for (int iteration = 0; iteration < 100; iteration++)
            {
                Residuals(side, pose, target, padTarget, padWeight, base0);
                float hand2 = base0[0] * base0[0] + base0[1] * base0[1] + base0[2] * base0[2];
                float pad2 = base0[3] * base0[3] + base0[4] * base0[4] + base0[5] * base0[5];
                if (hand2 < 1e-10f && pad2 < 1e-8f)
                {
                    break;
                }
                for (int column = 0; column < Joints; column++)
                {
                    Residuals(side, Offset(pose, column, step), target, padTarget, padWeight, shifted);
                    for (int row = 0; row < Rows; row++)
                    {
                        jacobian[row, column] = (shifted[row] - base0[row]) / step;
                    }
                }
                for (int a = 0; a < Joints; a++)
                {
                    float sum = 0f;
                    for (int row = 0; row < Rows; row++)
                    {
                        sum += jacobian[row, a] * base0[row];
                    }
                    rhs[a] = -sum;
                    for (int b = 0; b < Joints; b++)
                    {
                        float entry = 0f;
                        for (int row = 0; row < Rows; row++)
                        {
                            entry += jacobian[row, a] * jacobian[row, b];
                        }
                        normal[a, b] = entry + (a == b ? lambda : 0f);
                    }
                }
                float[] delta = SolveN(normal, rhs);
                float maximum = 0f;
                for (int index = 0; index < Joints; index++)
                {
                    maximum = Mathf.Max(maximum, Mathf.Abs(delta[index]));
                }
                float scale = maximum > 0.3f ? 0.3f / maximum : 1f;
                pose = Clamp(new ArmPoseV3(
                    pose.pitchRad + delta[0] * scale,
                    pose.abductionRad + delta[1] * scale,
                    pose.elbowRad + delta[2] * scale,
                    pose.twistRad + delta[3] * scale,
                    pose.wristRad + delta[4] * scale), abductionLimitDeg);
            }
            residualM = Vector3.Distance(Hand(side, pose), target);
            return pose;
        }

        // Gaussian elimination with partial pivoting for the normal equations.
        private static float[] SolveN(float[,] a, float[] b)
        {
            int n = b.Length;
            var m = new float[n, n + 1];
            for (int row = 0; row < n; row++)
            {
                for (int column = 0; column < n; column++)
                {
                    m[row, column] = a[row, column];
                }
                m[row, n] = b[row];
            }
            for (int pivot = 0; pivot < n; pivot++)
            {
                int best = pivot;
                for (int row = pivot + 1; row < n; row++)
                {
                    if (Mathf.Abs(m[row, pivot]) > Mathf.Abs(m[best, pivot]))
                    {
                        best = row;
                    }
                }
                if (Mathf.Abs(m[best, pivot]) < 1e-12f)
                {
                    return new float[n];
                }
                if (best != pivot)
                {
                    for (int column = 0; column <= n; column++)
                    {
                        float swap = m[pivot, column];
                        m[pivot, column] = m[best, column];
                        m[best, column] = swap;
                    }
                }
                for (int row = pivot + 1; row < n; row++)
                {
                    float factor = m[row, pivot] / m[pivot, pivot];
                    for (int column = pivot; column <= n; column++)
                    {
                        m[row, column] -= factor * m[pivot, column];
                    }
                }
            }
            var result = new float[n];
            for (int row = n - 1; row >= 0; row--)
            {
                float sum = m[row, n];
                for (int column = row + 1; column < n; column++)
                {
                    sum -= m[row, column] * result[column];
                }
                result[row] = sum / m[row, row];
            }
            return result;
        }
    }
}
