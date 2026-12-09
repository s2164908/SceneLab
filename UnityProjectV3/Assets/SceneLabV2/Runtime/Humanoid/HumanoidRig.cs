// Procedural walk pose of the placeholder humanoid (S3-B26).
//
// A deterministic stand-in for the Animator's walk blend tree until the avatar is admitted: the pose
// is a function of the gait phase (advanced by distance walked), the walking speed and the yaw rate.
// Arms swing in opposition to the legs and splay outwards a little more in turns, which is what makes
// the lateral forearm and hand envelope (r_h, 05 §5.2) larger on turns than on straight walking.
// Constants are design judgment, chosen so the placeholder's envelope falls inside the plan's
// estimate for r_h (0.35-0.45 m); T9 replaces them with the admitted clip's measured motion.

using UnityEngine;

namespace SceneLab.V2.Humanoid
{
    [DisallowMultipleComponent]
    public sealed class HumanoidRig : MonoBehaviour
    {
        /// <summary>Distance walked per full gait cycle (two steps), metres.</summary>
        public const float StrideLengthM = 1.3f;
        public const float ArmSwingDeg = 25f;
        public const float ArmAbductionDeg = 6f;
        /// <summary>Extra arm abduction per degree per second of yaw rate, capped below.</summary>
        public const float TurnAbductionPerDegPerS = 0.03f;
        public const float MaxTurnAbductionDeg = 4f;
        public const float ElbowFlexDeg = 20f;
        public const float ElbowSwingDeg = 10f;
        public const float HipSwingDeg = 25f;
        public const float KneeFlexDeg = 35f;
        /// <summary>Below this speed the figure stands (arms hang, legs straight).</summary>
        public const float WalkingSpeedM = 0.05f;

        /// <summary>True for the placeholder (Pose sets the joints); false when an Animator drives an admitted avatar.</summary>
        public bool procedural = true;

        public Transform model;
        public CapsuleCollider body;

        /// <summary>The pelvis and the chest (torso) joints or bones: telemetry v2's pelvis_y and torso_up_y read them.</summary>
        public Transform pelvis;
        public Transform chest;
        public CapsuleCollider[] limbs;
        public Transform shoulderL;
        public Transform shoulderR;
        public Transform elbowL;
        public Transform elbowR;
        public Transform hipL;
        public Transform hipR;
        public Transform kneeL;
        public Transform kneeR;

        /// <summary>Gait phase in radians, advanced by Advance().</summary>
        public float phase;

        public void Advance(float distanceM)
        {
            phase = Mathf.Repeat(phase + 2f * Mathf.PI * distanceM / StrideLengthM, 2f * Mathf.PI);
        }

        /// <summary>Sets every joint for this phase, speed (m/s) and yaw rate (deg/s, signed).</summary>
        public void Pose(float gaitPhase, float speed, float yawRateDegPerS)
        {
            if (!procedural)
            {
                return;
            }
            float walking = speed > WalkingSpeedM ? 1f : 0f;
            float swing = Mathf.Sin(gaitPhase) * walking;
            float turn = Mathf.Min(Mathf.Abs(yawRateDegPerS) * TurnAbductionPerDegPerS, MaxTurnAbductionDeg);
            float abduction = ArmAbductionDeg + turn;
            // Positive z rotation swings a hanging limb towards +x (the figure's right).
            shoulderL.localRotation = Quaternion.Euler(-ArmSwingDeg * swing, 0f, -abduction);
            shoulderR.localRotation = Quaternion.Euler(ArmSwingDeg * swing, 0f, abduction);
            float elbowL = ElbowFlexDeg + ElbowSwingDeg * Mathf.Max(0f, -swing);
            float elbowR = ElbowFlexDeg + ElbowSwingDeg * Mathf.Max(0f, swing);
            // Negative x rotation bends the forearm forwards (+z).
            this.elbowL.localRotation = Quaternion.Euler(-elbowL, 0f, 0f);
            this.elbowR.localRotation = Quaternion.Euler(-elbowR, 0f, 0f);
            hipL.localRotation = Quaternion.Euler(-HipSwingDeg * -swing, 0f, 0f);
            hipR.localRotation = Quaternion.Euler(-HipSwingDeg * swing, 0f, 0f);
            kneeL.localRotation = Quaternion.Euler(KneeFlexDeg * Mathf.Max(0f, swing) * walking, 0f, 0f);
            kneeR.localRotation = Quaternion.Euler(KneeFlexDeg * Mathf.Max(0f, -swing) * walking, 0f, 0f);
        }
    }
}
