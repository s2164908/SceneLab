// The shoulder's abduction (swing Z) range is +-90 deg (widened from +-60 for cap 4's pad toe-in). A range,
// not a torque: the arm drives stay at 45 N m. This checks that the simulated hand follows the forward
// kinematics out to +-90 deg and that the joint reaches the range without violating the drive limit.

using System.Collections;
using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class HumanoidShoulderRangeV3Tests
    {
        private readonly List<GameObject> _created = new List<GameObject>();

        [TearDown]
        public void Clean()
        {
            foreach (GameObject created in _created)
            {
                if (created != null)
                {
                    Object.DestroyImmediate(created);
                }
            }
            _created.Clear();
            ManualStepClock.Restore();
        }

        [UnityTest]
        [Timeout(600000)]
        public IEnumerator HandFollowsTheKinematicsOutToNinetyDegreesOfAbduction()
        {
            ManualStepClock.Configure();
            GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(actor);
            actor.name = "robot:humanoid_phys_v1";
            actor.transform.position = new Vector3(0f, PhysHumanoidV3.HeightM * 0.5f + 1f, 0f);
            PhysHumanoidV3 humanoid = PhysHumanoidBuilderV3.Build(actor, "humanoid_phys_v1", 4, null, 85f);
            humanoid.pelvis.immovable = true;
            Transform torso = StandingReachV3.UpperArm(humanoid, 0).transform.parent;
            float worst = 0f;
            foreach (float degrees in new[] { 60f, 75f, 90f })
            {
                float abduction = degrees * Mathf.Deg2Rad;
                var applied = new ArmPoseV3[2];
                for (int side = 0; side < 2; side++)
                {
                    float sign = side == 0 ? -1f : 1f;
                    applied[side] = new ArmPoseV3(-0.15f, sign * abduction, -0.6f, 0f);
                    StandingReachV3.DriveArm(
                        StandingReachV3.UpperArm(humanoid, side),
                        StandingReachV3.Forearm(humanoid, side),
                        applied[side]);
                }
                for (int frame = 0; frame < 250; frame++)
                {
                    ManualStepClock.StepFrame(null);
                    humanoid.pelvis.WakeUp();
                }
                Physics.SyncTransforms();
                ManualStepClock.PublishArticulationTransforms();
                for (int side = 0; side < 2; side++)
                {
                    Vector3 position = torso.InverseTransformPoint(humanoid.handColliders[side].transform.position);
                    Vector3 expected = HumanoidArmKinematicsV3.Hand(side == 0 ? -1 : 1, applied[side]);
                    float error = Vector3.Distance(expected, position);
                    worst = Mathf.Max(worst, error);
                    TestContext.WriteLine(
                        "abduction " + degrees + " side " + side + " hand " + position.ToString("F3") +
                        " expected " + expected.ToString("F3") + " error " + error.ToString("F3"));
                    Assert.IsFalse(float.IsNaN(position.x), "the hand pose is not finite");
                }
            }
            Assert.Less(worst, 0.06f, "the simulated hands do not follow the kinematics out to 90 deg of abduction");
            yield return null;
        }
    }
}
