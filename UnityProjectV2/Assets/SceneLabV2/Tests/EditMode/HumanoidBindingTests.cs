// EditMode tests of the humanoid's capsule binding on a Mecanim avatar (S3-B26, T8 preparation).
//
// No avatar is admitted yet (OD-11), so the test builds a synthetic humanoid skeleton in a T-pose and
// turns it into a Mecanim humanoid with AvatarBuilder; the binding must then hang one capsule on each
// arm and leg segment between the right bones, and the swing envelope must read the result.

using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Scene;
using UnityEngine;
using UnityEngine.AI;

namespace SceneLab.V2.EditModeTests
{
    public sealed class HumanoidBindingTests
    {
        private readonly List<GameObject> _created = new List<GameObject>();

        [TearDown]
        public void Clean()
        {
            foreach (var go in _created)
            {
                if (go != null)
                {
                    Object.DestroyImmediate(go);
                }
            }
            _created.Clear();
        }

        private static Transform Bone(Transform parent, HumanBodyBones bone, Vector3 local, List<HumanBone> human)
        {
            var go = new GameObject(bone.ToString());
            go.transform.SetParent(parent, false);
            go.transform.localPosition = local;
            human.Add(new HumanBone
            {
                boneName = go.name,
                humanName = HumanTrait.BoneName[(int)bone],
                limit = new HumanLimit { useDefaultValues = true },
            });
            return go.transform;
        }

        /// <summary>A 1.8 m T-pose skeleton with arms along x, as a valid Mecanim humanoid.</summary>
        private Animator Synthetic(Transform robot)
        {
            var model = new GameObject("synthetic");
            model.transform.SetParent(robot, false);
            var human = new List<HumanBone>();
            var hips = Bone(model.transform, HumanBodyBones.Hips, new Vector3(0f, 0.92f, 0f), human);
            var spine = Bone(hips, HumanBodyBones.Spine, new Vector3(0f, 0.15f, 0f), human);
            var chest = Bone(spine, HumanBodyBones.Chest, new Vector3(0f, 0.2f, 0f), human);
            var neck = Bone(chest, HumanBodyBones.Neck, new Vector3(0f, 0.18f, 0f), human);
            Bone(neck, HumanBodyBones.Head, new Vector3(0f, 0.1f, 0f), human);
            foreach (int side in new[] { -1, 1 })
            {
                bool left = side < 0;
                var shoulder = Bone(chest, left ? HumanBodyBones.LeftShoulder : HumanBodyBones.RightShoulder, new Vector3(side * 0.05f, 0.15f, 0f), human);
                var upper = Bone(shoulder, left ? HumanBodyBones.LeftUpperArm : HumanBodyBones.RightUpperArm, new Vector3(side * 0.15f, 0f, 0f), human);
                var lower = Bone(upper, left ? HumanBodyBones.LeftLowerArm : HumanBodyBones.RightLowerArm, new Vector3(side * 0.30f, 0f, 0f), human);
                var hand = Bone(lower, left ? HumanBodyBones.LeftHand : HumanBodyBones.RightHand, new Vector3(side * 0.26f, 0f, 0f), human);
                Bone(hand, left ? HumanBodyBones.LeftMiddleProximal : HumanBodyBones.RightMiddleProximal, new Vector3(side * 0.10f, 0f, 0f), human);
                var thigh = Bone(hips, left ? HumanBodyBones.LeftUpperLeg : HumanBodyBones.RightUpperLeg, new Vector3(side * 0.10f, -0.05f, 0f), human);
                var shin = Bone(thigh, left ? HumanBodyBones.LeftLowerLeg : HumanBodyBones.RightLowerLeg, new Vector3(0f, -0.45f, 0f), human);
                var foot = Bone(shin, left ? HumanBodyBones.LeftFoot : HumanBodyBones.RightFoot, new Vector3(0f, -0.38f, 0f), human);
                Bone(foot, left ? HumanBodyBones.LeftToes : HumanBodyBones.RightToes, new Vector3(0f, -0.04f, 0.15f), human);
            }
            var skeleton = new List<SkeletonBone>();
            foreach (var t in model.GetComponentsInChildren<Transform>())
            {
                skeleton.Add(new SkeletonBone { name = t.name, position = t.localPosition, rotation = t.localRotation, scale = t.localScale });
            }
            var description = new HumanDescription
            {
                human = human.ToArray(),
                skeleton = skeleton.ToArray(),
                upperArmTwist = 0.5f,
                lowerArmTwist = 0.5f,
                upperLegTwist = 0.5f,
                lowerLegTwist = 0.5f,
                armStretch = 0.05f,
                legStretch = 0.05f,
                feetSpacing = 0f,
                hasTranslationDoF = false,
            };
            var avatar = AvatarBuilder.BuildHumanAvatar(model, description);
            Assert.IsTrue(avatar.isValid && avatar.isHuman, "the synthetic skeleton is not a Mecanim humanoid");
            var animator = model.AddComponent<Animator>();
            animator.avatar = avatar;
            return animator;
        }

        [Test]
        public void NavAgentType_Humanoid_MatchesTheBodyAndTheBake()
        {
            int id = NavBake.AgentTypeId(HumanoidBody.AgentTypeName);
            var settings = NavMesh.GetSettingsByID(id);
            Assert.AreEqual(HumanoidBody.NavigationRadiusM, settings.agentRadius, 1e-5f, "agent radius in NavMeshAreas.asset");
            Assert.AreEqual(HumanoidBody.Height, settings.agentHeight, 1e-5f, "agent height");
            Assert.AreEqual(HumanoidBody.StepOffset, settings.agentClimb, 1e-5f, "agent climb");
            Assert.AreEqual(HumanoidBody.SlopeLimitDeg, settings.agentSlope, 1e-5f, "agent slope");
            Assert.IsTrue(settings.overrideVoxelSize, "the agent type fixes its own voxel size");
            Assert.AreEqual(NavBake.VoxelSizeM, settings.voxelSize, 1e-6f, "agent voxel size");
        }

        [Test]
        public void Binding_HangsOneCapsuleOnEachArmAndLegSegment()
        {
            var robot = new GameObject("robot:binding");
            _created.Add(robot);
            var animator = Synthetic(robot.transform);
            int limbLayer = LayerMask.NameToLayer("Limb");
            var rig = HumanoidAvatarBinding.Bind(robot, animator, limbLayer);
            Assert.IsFalse(rig.procedural, "an Animator-driven rig is not posed procedurally");
            Assert.AreEqual(12, rig.limbs.Length);
            foreach (var capsule in rig.limbs)
            {
                Assert.AreEqual(limbLayer, capsule.gameObject.layer, capsule.name);
            }
            var lower = animator.GetBoneTransform(HumanBodyBones.LeftLowerArm).position;
            var hand = animator.GetBoneTransform(HumanBodyBones.LeftHand).position;
            CapsuleCollider forearm = null;
            foreach (var capsule in rig.limbs)
            {
                if (capsule.name == HumanoidBody.Limb("forearm_l"))
                {
                    forearm = capsule;
                }
            }
            Assert.IsNotNull(forearm);
            Assert.Less(Vector3.Distance(forearm.transform.position, 0.5f * (lower + hand)), 1e-4f, "the forearm capsule must sit between elbow and wrist");
            Assert.Greater(Mathf.Abs(Vector3.Dot(forearm.transform.up, (hand - lower).normalized)), 0.9999f, "the capsule must lie along the bone");
            Assert.AreEqual(Vector3.Distance(lower, hand), forearm.height, 1e-4f);
        }

        [Test]
        public void Envelope_ReadsTheBoundAvatar()
        {
            var robot = new GameObject("robot:envelope");
            _created.Add(robot);
            var rig = HumanoidAvatarBinding.Bind(robot, Synthetic(robot.transform), LayerMask.NameToLayer("Limb"));
            // T-pose: the hand capsule ends 0.86 m out (0.05 + 0.15 + 0.30 + 0.26 + 0.10), radius included.
            Assert.AreEqual(0.86f, SwingEnvelope.LateralReach(robot.transform, rig), 1e-3f);
        }
    }
}
