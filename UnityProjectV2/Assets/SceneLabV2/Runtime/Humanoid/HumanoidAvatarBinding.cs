// Limb and hand capsules on an admitted Mecanim humanoid (S3-B26, T8 and T9).
//
// When the operator admits the avatar (OD-11), its Animator drives the bones and this binding hangs
// the same capsules the placeholder has on them: upper arm, forearm and hand, thigh, shin and foot on
// each side, each spanning its bone to the next bone (the hand to the middle finger's first joint,
// the foot to the toes; a template length when the avatar lacks that bone), plus the kinematic body
// mirror. SwingEnvelope and the limb clearance then read the avatar exactly as they read the
// placeholder, and the rig is marked non-procedural so the driver leaves the pose to the Animator.

using System;
using System.Collections.Generic;
using UnityEngine;

namespace SceneLab.V2.Humanoid
{
    public static class HumanoidAvatarBinding
    {
        private struct Segment
        {
            public string Name;
            public HumanBodyBones From;
            public HumanBodyBones To;
            public float FallbackLength;
            public float Radius;
        }

        private static readonly Segment[] Segments =
        {
            new Segment { Name = "upper_arm_l", From = HumanBodyBones.LeftUpperArm, To = HumanBodyBones.LeftLowerArm, Radius = HumanoidBody.UpperArmRadius },
            new Segment { Name = "forearm_l", From = HumanBodyBones.LeftLowerArm, To = HumanBodyBones.LeftHand, Radius = HumanoidBody.ForearmRadius },
            new Segment { Name = "hand_l", From = HumanBodyBones.LeftHand, To = HumanBodyBones.LeftMiddleProximal, FallbackLength = HumanoidBody.HandLength, Radius = HumanoidBody.HandRadius },
            new Segment { Name = "upper_arm_r", From = HumanBodyBones.RightUpperArm, To = HumanBodyBones.RightLowerArm, Radius = HumanoidBody.UpperArmRadius },
            new Segment { Name = "forearm_r", From = HumanBodyBones.RightLowerArm, To = HumanBodyBones.RightHand, Radius = HumanoidBody.ForearmRadius },
            new Segment { Name = "hand_r", From = HumanBodyBones.RightHand, To = HumanBodyBones.RightMiddleProximal, FallbackLength = HumanoidBody.HandLength, Radius = HumanoidBody.HandRadius },
            new Segment { Name = "thigh_l", From = HumanBodyBones.LeftUpperLeg, To = HumanBodyBones.LeftLowerLeg, Radius = HumanoidBody.ThighRadius },
            new Segment { Name = "shin_l", From = HumanBodyBones.LeftLowerLeg, To = HumanBodyBones.LeftFoot, Radius = HumanoidBody.ShinRadius },
            new Segment { Name = "foot_l", From = HumanBodyBones.LeftFoot, To = HumanBodyBones.LeftToes, FallbackLength = HumanoidBody.FootLength, Radius = HumanoidBody.FootRadius },
            new Segment { Name = "thigh_r", From = HumanBodyBones.RightUpperLeg, To = HumanBodyBones.RightLowerLeg, Radius = HumanoidBody.ThighRadius },
            new Segment { Name = "shin_r", From = HumanBodyBones.RightLowerLeg, To = HumanBodyBones.RightFoot, Radius = HumanoidBody.ShinRadius },
            new Segment { Name = "foot_r", From = HumanBodyBones.RightFoot, To = HumanBodyBones.RightToes, FallbackLength = HumanoidBody.FootLength, Radius = HumanoidBody.FootRadius },
        };

        /// <summary>
        /// Hangs the limb capsules on <paramref name="animator"/>'s humanoid bones and returns the rig
        /// on <paramref name="root"/> (the robot's GameObject, which carries the CharacterController).
        /// </summary>
        public static HumanoidRig Bind(GameObject root, Animator animator, int limbLayer)
        {
            if (animator == null || animator.avatar == null || !animator.avatar.isValid || !animator.avatar.isHuman)
            {
                throw new InvalidOperationException("the avatar is not a valid Mecanim humanoid (Avatar.isHuman, T8)");
            }
            // A model prefab's Animator culls by renderers: with no camera seeing the figure (or one looking away) its bones
            // stop updating and the avatar stays in its bind pose, so the limb capsules, the envelope and the telemetry
            // would depend on where the cameras point. Every episode animates the avatar whether or not it is seen.
            animator.cullingMode = AnimatorCullingMode.AlwaysAnimate;
            animator.Rebind();
            var rig = root.GetComponent<HumanoidRig>() ?? root.AddComponent<HumanoidRig>();
            rig.procedural = false;
            rig.model = animator.transform;
            var limbs = new List<CapsuleCollider>();
            foreach (var segment in Segments)
            {
                var from = animator.GetBoneTransform(segment.From);
                if (from == null)
                {
                    throw new InvalidOperationException($"the avatar has no {segment.From} bone");
                }
                var to = animator.GetBoneTransform(segment.To);
                Vector3 direction;
                float length;
                if (to != null)
                {
                    direction = to.position - from.position;
                    length = direction.magnitude;
                }
                else if (segment.FallbackLength > 0f)
                {
                    // Continue the parent bone's direction (hand along the forearm; foot forwards).
                    direction = segment.From == HumanBodyBones.LeftFoot || segment.From == HumanBodyBones.RightFoot
                        ? root.transform.forward
                        : from.position - from.parent.position;
                    length = segment.FallbackLength;
                }
                else
                {
                    throw new InvalidOperationException($"the avatar has no {segment.To} bone");
                }
                if (length < 1e-4f)
                {
                    throw new InvalidOperationException($"{segment.From} to {segment.To} has zero length");
                }
                var go = new GameObject(HumanoidBody.Limb(segment.Name));
                go.layer = limbLayer;
                go.transform.SetParent(from, false);
                go.transform.position = from.position + 0.5f * length * direction.normalized;
                go.transform.rotation = Quaternion.FromToRotation(Vector3.up, direction.normalized);
                go.transform.localScale = Vector3.one;
                // Undo any bone scale so the capsule keeps its world radius and length.
                Vector3 lossy = go.transform.lossyScale;
                go.transform.localScale = new Vector3(1f / lossy.x, 1f / lossy.y, 1f / lossy.z);
                var capsule = go.AddComponent<CapsuleCollider>();
                capsule.direction = 1;
                capsule.radius = segment.Radius;
                capsule.height = Mathf.Max(length, 2f * segment.Radius);
                limbs.Add(capsule);
            }
            rig.limbs = limbs.ToArray();
            rig.pelvis = animator.GetBoneTransform(HumanBodyBones.Hips);
            rig.chest = animator.GetBoneTransform(HumanBodyBones.Chest)
                ?? animator.GetBoneTransform(HumanBodyBones.UpperChest)
                ?? animator.GetBoneTransform(HumanBodyBones.Spine)
                ?? rig.pelvis;

            // The body mirror and the one kinematic body live on the avatar model, never on the
            // GameObject that carries the CharacterController (the controller is its own collider).
            var holder = animator.transform == root.transform ? root.transform : animator.transform;
            var body = new GameObject("body");
            body.layer = limbLayer;
            body.transform.SetParent(holder, false);
            body.transform.position = root.transform.position + Vector3.up * (0.5f * HumanoidBody.Height);
            var mirror = body.AddComponent<CapsuleCollider>();
            mirror.radius = HumanoidBody.BodyRadius;
            mirror.height = HumanoidBody.Height;
            mirror.direction = 1;
            rig.body = mirror;
            if (holder != root.transform && holder.GetComponent<Rigidbody>() == null)
            {
                var kinematic = holder.gameObject.AddComponent<Rigidbody>();
                kinematic.isKinematic = true;
                kinematic.useGravity = false;
            }
            return rig;
        }
    }
}
