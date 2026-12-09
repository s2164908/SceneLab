// Mover keyframe interpolation (S3-B29; schemas/v2 Keyframe, tests/verify_v2/trace_support._object_pose).
//
// An object with a motion holds its own transform before the first keyframe, interpolates position and yaw
// linearly between keyframes (yaw by the plain difference, no wrapping), and holds the last keyframe after it.
// scripted_path keyframes carry a world position; hinge keyframes carry a yaw only, the leaf's absolute heading,
// and turn the leaf about the hinge axis. No UnityEngine dependency: tools/SceneSpecV2Check compiles it, so
// tests/unity_v2 can compare it with the Python reference.

using System;
using System.Collections.Generic;
using SceneLab.V2.Spec;

namespace SceneLab.V2.Episode
{
    public static class KeyframeMath
    {
        public struct Pose
        {
            public double X;
            public double Y;
            public double Z;
            public double YawDeg;
        }

        /// <summary>The object's pose at <paramref name="t"/>; for a hinge only YawDeg is a motion, X, Y, Z stay the base position.</summary>
        public static Pose At(string kind, IList<KeyframeDto> keyframes, double baseX, double baseY, double baseZ, double baseYawDeg, double t)
        {
            var pose = new Pose { X = baseX, Y = baseY, Z = baseZ, YawDeg = baseYawDeg };
            if (kind == MotionDto.None || keyframes == null || keyframes.Count == 0 || t < keyframes[0].t_s)
            {
                return pose;
            }
            KeyframeDto k0;
            KeyframeDto k1;
            double f;
            if (t >= keyframes[keyframes.Count - 1].t_s)
            {
                k0 = k1 = keyframes[keyframes.Count - 1];
                f = 0.0;
            }
            else
            {
                int i = 0;
                for (int j = 0; j < keyframes.Count; j++)
                {
                    if (keyframes[j].t_s <= t)
                    {
                        i = j;
                    }
                }
                k0 = keyframes[i];
                k1 = keyframes[i + 1];
                f = (t - k0.t_s) / (k1.t_s - k0.t_s);
            }
            pose.YawDeg = k0.yaw_deg + f * (k1.yaw_deg - k0.yaw_deg);
            if (kind == MotionDto.ScriptedPath)
            {
                if (k0.position == null || k1.position == null)
                {
                    throw new InvalidOperationException("a scripted_path keyframe needs a position");
                }
                pose.X = k0.position.x + f * (k1.position.x - k0.position.x);
                pose.Y = k0.position.y + f * (k1.position.y - k0.position.y);
                pose.Z = k0.position.z + f * (k1.position.z - k0.position.z);
            }
            return pose;
        }
    }
}
