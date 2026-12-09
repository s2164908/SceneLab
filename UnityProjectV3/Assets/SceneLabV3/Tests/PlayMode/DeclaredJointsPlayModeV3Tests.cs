using System.Collections;
using System.IO;
using NUnit.Framework;
using SceneLab.V2.Scene;
using SceneLab.V3.Episode;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    // A declared fixed joint exists at t = 0 and holds the object to the articulated robot: the box
    // moves with the robot (and the gripper it carries) with no grasp ever commanded.
    public sealed class DeclaredJointsPlayModeV3Tests
    {
        [TearDown]
        public void RestoreTheClock()
        {
            ManualStepClock.Restore();
        }

        private sealed class PushV3 : MonoBehaviour, IManualStepV3
        {
            public ArticulationBody body;
            public Rigidbody box;
            public bool jointOnTheFirstStep;
            public bool seen;

            public void StepPhysics(float deltaSeconds)
            {
                if (!seen)
                {
                    seen = true;
                    jointOnTheFirstStep = box.GetComponent<FixedJoint>() != null;
                }
                body.AddForce(new Vector3(20f, 0f, 0f));
            }
        }

        private static IEnumerator Run(bool declared, string directory, System.Action<float, float, bool> report)
        {
            ManualStepClock.Configure();
            var root = new GameObject("declared-joints-root");
            try
            {
                var robot = new GameObject("jackal");
                robot.transform.SetParent(root.transform);
                robot.transform.position = new Vector3(0f, 0.3f, 0f);
                robot.AddComponent<BoxCollider>().size = new Vector3(0.5f, 0.2f, 0.5f);
                ArticulationBody chassis = robot.AddComponent<ArticulationBody>();
                chassis.mass = 10f;
                chassis.useGravity = false;
                chassis.linearDamping = 0f;
                ContactPartV3 part = robot.AddComponent<ContactPartV3>();
                part.actor_id = "jackal";
                part.part_id = "chassis";
                var entity = robot.AddComponent<SceneEntity>();
                entity.entityId = "jackal";
                entity.collection = "actors";
                // The gripper rides on the chassis.
                var gripper = new GameObject("gripper");
                gripper.transform.SetParent(robot.transform);
                gripper.transform.position = new Vector3(0.4f, 0.3f, 0f);
                ArticulationBody gripperBody = gripper.AddComponent<ArticulationBody>();
                gripperBody.jointType = ArticulationJointType.FixedJoint;
                gripperBody.mass = 0.5f;
                gripperBody.useGravity = false;

                var boxObject = new GameObject("prop:pick_box");
                boxObject.transform.SetParent(root.transform);
                boxObject.transform.position = new Vector3(0.6f, 0.3f, 0.5f);
                boxObject.AddComponent<BoxCollider>().size = new Vector3(0.2f, 0.2f, 0.2f);
                Rigidbody box = boxObject.AddComponent<Rigidbody>();
                box.mass = 0.3f;
                box.useGravity = false;
                var boxEntity = boxObject.AddComponent<SceneEntity>();
                boxEntity.entityId = "pick_box";
                boxEntity.collection = "props";
                if (declared)
                {
                    root.AddComponent<DeclaredJointsV3>().joints.Add(
                        new DeclaredJointV3
                        {
                            joint_id = "seeded_pre_grasp_1",
                            kind = "fixed",
                            body_a = "jackal",
                            body_b = "pick_box",
                            connected_articulation_body = true,
                        });
                }
                PushV3 push = root.AddComponent<PushV3>();
                push.body = chassis;
                push.box = box;
                Physics.SyncTransforms();
                float robotStart = chassis.transform.position.x;
                Vector3 boxLocal = chassis.transform.InverseTransformPoint(box.position);
                float boxStart = box.position.x;
                EpisodeRunResultV3 result = null;
                yield return EpisodeRunnerV3.Run(
                    root, 11, directory, value => result = value, preRollFrames: 2, episodeFrames: 60);
                Assert.IsNotNull(result);
                // Declared: how far the box has drifted from its place in the robot's frame (the
                // robot may turn a little under the box's lever). Undeclared: how far it moved.
                float boxMoved = declared
                    ? Vector3.Distance(box.position, chassis.transform.TransformPoint(boxLocal))
                    : box.position.x - boxStart;
                report(chassis.transform.position.x - robotStart, boxMoved, push.jointOnTheFirstStep);
            }
            finally
            {
                Object.DestroyImmediate(root);
            }
        }

        [UnityTest]
        public IEnumerator ADeclaredFixedJointExistsAtTimeZeroAndTheBoxFollowsTheRobot()
        {
            string directory = Path.Combine(
                Path.GetTempPath(), "scenelab-v3-declared-" + System.Guid.NewGuid().ToString("N"));
            float robotMoved = 0f;
            float boxMoved = 0f;
            bool jointAtStart = false;
            yield return Run(true, directory, (r, b, j) => { robotMoved = r; boxMoved = b; jointAtStart = j; });
            Assert.IsTrue(jointAtStart, "the FixedJoint must exist when the first task step runs");
            Assert.Greater(robotMoved, 0.5f, "the robot was pushed");
            Assert.Less(boxMoved, 0.03f, "the box keeps its place in the robot's frame");
            string[] lines = File.ReadAllLines(Path.Combine(directory, "joint_events.jsonl"));
            Assert.AreEqual(2, lines.Length, "a header and one creation row");
            StringAssert.Contains("\"event\":\"created\"", lines[1]);
            StringAssert.Contains("\"t\":0,", lines[1]);
            StringAssert.Contains("\"object_id\":\"pick_box\"", lines[1]);
            StringAssert.Contains("\"holder\":\"chassis\"", lines[1]);
            Directory.Delete(directory, true);
        }

        [UnityTest]
        public IEnumerator WithoutTheDeclarationTheBoxStaysWhereItWas()
        {
            string directory = Path.Combine(
                Path.GetTempPath(), "scenelab-v3-undeclared-" + System.Guid.NewGuid().ToString("N"));
            float robotMoved = 0f;
            float boxMoved = 0f;
            bool jointAtStart = true;
            yield return Run(false, directory, (r, b, j) => { robotMoved = r; boxMoved = b; jointAtStart = j; });
            Assert.IsFalse(jointAtStart);
            Assert.Greater(robotMoved, 0.5f);
            Assert.Less(Mathf.Abs(boxMoved), 0.02f, "no joint, so the box stays where it was");
            Assert.IsFalse(File.Exists(Path.Combine(directory, "joint_events.jsonl")));
            Directory.Delete(directory, true);
        }
    }
}
