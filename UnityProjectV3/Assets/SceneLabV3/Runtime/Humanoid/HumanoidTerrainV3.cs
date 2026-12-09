// Ground-shape rule of the humanoid walk's landing (S1, cap 6 bridge entrance, 30 Oct). A pure function of
// probed heights, no scene access, so the EditMode tests and an offline harness exercise it directly; the gait
// feeds it raycast samples. The arithmetic is written as Unity's Mathf does it
// (a > b ? a : b, (float)Math.Atan2, ...), so the build that was validated on the worker is reproduced exactly.

using System;

namespace SceneLab.V3.Humanoid
{
    public static class HumanoidTerrainV3
    {
        /// <summary>
        /// The landing sole over the ground probed at x (m along the heading from the ankle, heel first, toe last)
        /// with heights y. Returns false (the old level, pressed landing applies) when the ground is level within
        /// <paramref name="deadband"/> or does not rise toward the toe: a toe can only meet a surface from the side
        /// on ground rising toward it. Otherwise slope (rad, positive = toe higher) is the heel-to-toe pitch,
        /// clamped to <paramref name="maxSlopeRad"/>, and soleAtAnkle the sole's height at the ankle with that pitch
        /// and no probed point above it; planar is whether every point lies within <paramref name="planarTolerance"/>
        /// of that line (a ramp). Across an edge (not planar) the sole is level over the highest point.
        /// </summary>
        public static bool LandingFrame(
            float[] x,
            float[] y,
            int count,
            float deadband,
            float maxSlopeRad,
            float planarTolerance,
            out float slope,
            out float soleAtAnkle,
            out bool planar)
        {
            slope = 0f;
            soleAtAnkle = 0f;
            planar = true;
            float lowest = float.PositiveInfinity;
            float highest = float.NegativeInfinity;
            for (int index = 0; index < count; index++)
            {
                lowest = Min(lowest, y[index]);
                highest = Max(highest, y[index]);
            }
            if (highest - lowest < deadband || y[count - 1] - y[0] < deadband)
            {
                return false;
            }
            slope = Clamp((float)Math.Atan2(y[count - 1] - y[0], x[count - 1] - x[0]), -maxSlopeRad, maxSlopeRad);
            float tan = (float)Math.Tan(slope);
            soleAtAnkle = float.NegativeInfinity;
            for (int index = 0; index < count; index++)
            {
                soleAtAnkle = Max(soleAtAnkle, y[index] - x[index] * tan);
            }
            for (int index = 0; index < count; index++)
            {
                if (soleAtAnkle + x[index] * tan - y[index] > planarTolerance)
                {
                    planar = false;
                }
            }
            if (!planar)
            {
                slope = 0f;
                soleAtAnkle = highest;
            }
            return true;
        }

        /// <summary>
        /// How far the hip must come down for a leg of length <paramref name="reachM"/> to reach a landing point
        /// <paramref name="aheadM"/> ahead of it and <paramref name="belowM"/> below it: 0 (exactly) when the point is
        /// within reach, otherwise the drop that puts it at full reach. A point further ahead than the reach brings the
        /// hip down to the point's level.
        /// </summary>
        public static float HipDropToReach(float aheadM, float belowM, float reachM)
        {
            if (aheadM * aheadM + belowM * belowM <= reachM * reachM)
            {
                return 0f;
            }
            float ahead = aheadM < 0f ? -aheadM : aheadM;
            if (ahead >= reachM)
            {
                return belowM;
            }
            return belowM - (float)Math.Sqrt(reachM * reachM - ahead * ahead);
        }

        /// <summary>
        /// The stance hip's drop for a step down: 0 (exactly) unless the landing is ahead of the stance ankle
        /// (<paramref name="landingAheadOfStanceM"/> &gt; 0: on an up-ramp a landing under the hip is behind the
        /// stance ankle and so lower, which is not a step down) and its ground is lower than the ground under the
        /// stance ankle by more than <paramref name="deadbandM"/>; then the drop that brings a landing
        /// <paramref name="aheadM"/> ahead of and <paramref name="belowM"/> below the hip to full reach
        /// (<see cref="HipDropToReach"/>), at most <paramref name="maxDropM"/>. The ground under the ankle, not under
        /// the foot's lowest corner: a stance foot pitched down a ramp has its toe corner as low as the landing. Ground
        /// more than <paramref name="maxStepM"/> lower (a cliff or a pit floor) is not a step: 0.
        /// </summary>
        public static float StepDownDrop(
            float landingAheadOfStanceM,
            float stanceGroundM,
            float landingGroundM,
            float deadbandM,
            float aheadM,
            float belowM,
            float reachM,
            float maxDropM,
            float maxStepM)
        {
            if (!(landingAheadOfStanceM > 0f) ||
                !(landingGroundM < stanceGroundM - deadbandM) ||
                stanceGroundM - landingGroundM > maxStepM)
            {
                return 0f;
            }
            return Min(HipDropToReach(aheadM, belowM, reachM), maxDropM);
        }

        /// <summary>
        /// The knee flexion (rad) that makes a two-link leg (thigh, shin) <paramref name="lengthM"/> long from hip to
        /// ankle; a length beyond the straight leg gives 0 (straight), so the inverse is continuous from any stance
        /// flexion (unlike the swing leg's inverse kinematics, which stops 2 mm short of straight).
        /// </summary>
        public static float KneeFlexForLength(float thighM, float shinM, float lengthM)
        {
            float d = Clamp(lengthM, Math.Abs(thighM - shinM) + 0.01f, thighM + shinM);
            float cosKnee = Clamp((thighM * thighM + shinM * shinM - d * d) / (2f * thighM * shinM), -1f, 1f);
            return (float)Math.PI - (float)Math.Acos(cosKnee);
        }

        private static float Min(float a, float b)
        {
            return a < b ? a : b;
        }

        private static float Max(float a, float b)
        {
            return a > b ? a : b;
        }

        private static float Clamp(float value, float min, float max)
        {
            if (value < min)
            {
                value = min;
            }
            else if (value > max)
            {
                value = max;
            }
            return value;
        }
    }
}
