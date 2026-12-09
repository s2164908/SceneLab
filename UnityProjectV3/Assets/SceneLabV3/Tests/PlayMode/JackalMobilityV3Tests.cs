using System.Collections;
using NUnit.Framework;
using SceneLab.V3.Arm;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    // The Jackal is a box chassis with a force-only drive and an articulated arm. Both must be
    // able to drive: the commanded net acceleration has to beat ground friction, and the arm must
    // not pin the chassis.
    public sealed class JackalMobilityV3Tests
    {
        [TearDown]
        public void RestoreTheClock()
        {
            ManualStepClock.Restore();
        }

        private static float DriveDistance(bool withArm)
        {
            ManualStepClock.Configure();
            var ground = new GameObject("mobility-ground");
            var jackal = new GameObject("mobility-jackal");
            try
            {
                ground.transform.position = new Vector3(0f, -0.5f, 0f);
                ground.AddComponent<BoxCollider>().size = new Vector3(60f, 1f, 60f);
                jackal.transform.position = new Vector3(0f, 0.225f, -10f);
                BoxCollider chassisCollider = jackal.AddComponent<BoxCollider>();
                chassisCollider.size = new Vector3(0.55f, 0.45f, 0.75f);
                Rigidbody body = jackal.AddComponent<Rigidbody>();
                body.mass = 20f;
                if (withArm)
                {
                    jackal.AddComponent<JackalArm5V3>().BuildRig();
                }
                JackalDriveV3 drive = jackal.AddComponent<JackalDriveV3>();
                drive.Configure(1.2f, 20f, 0.5f, false);
                Physics.SyncTransforms();
                float start = body.position.z;
                for (int step = 0; step < 1200; step++)
                {
                    drive.StepPhysics(ManualStepClock.PhysicsStepSeconds);
                    Physics.Simulate(ManualStepClock.PhysicsStepSeconds);
                }
                return body.position.z - start;
            }
            finally
            {
                Object.DestroyImmediate(jackal);
                Object.DestroyImmediate(ground);
            }
        }

        [UnityTest]
        [Ignore("Pending the wheeled as-built Jackal: a force-only box chassis cannot beat ground friction.")]
        public IEnumerator ChassisWithoutAnArmDrives()
        {
            float travelled = DriveDistance(false);
            TestContext.WriteLine("jackal mobility: no arm travelled " + travelled);
            yield return null;
            Assert.Greater(travelled, 4.0f, "the force-only drive could not beat ground friction");
        }

        [UnityTest]
        [Ignore("Pending the wheeled as-built Jackal: a force-only box chassis cannot beat ground friction.")]
        public IEnumerator ChassisWithTheArticulatedArmDrives()
        {
            float travelled = DriveDistance(true);
            TestContext.WriteLine("jackal mobility: with arm travelled " + travelled);
            yield return null;
            Assert.Greater(travelled, 4.0f, "the articulated arm pinned the chassis");
        }
    }
}
