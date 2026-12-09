// Driven reach for the unintended-contact calibration (DEC-82 classes C and D): the humanoid's hand,
// forearm and pelvis are brought to a table top and to the pick box at set closing speeds. These
// tests are measurements: they print, per condition, the speed the link actually had before its
// first contact, the contact pair and the per-step normal impulses, and fail only when a condition
// did not run.

using System.Collections;
using System.Collections.Generic;
using System.Text;
using NUnit.Framework;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class ContactReachDriveV3Tests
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

        private const float TableTopY = 0.90f;
        private static readonly float[] GrazeSpeeds = { 0.01f, 0.02f, 0.05f };
        private static readonly float[] PushSpeeds = { 0.1f, 0.3f, 1.0f };

        private Collider Cube(string name, Vector3 centre, Vector3 size, bool dynamic, float mass)
        {
            GameObject cube = GameObject.CreatePrimitive(PrimitiveType.Cube);
            _created.Add(cube);
            cube.name = name;
            cube.transform.position = centre;
            cube.transform.localScale = size;
            cube.layer = LayerMask.NameToLayer("Support");
            Collider collider = cube.GetComponent<Collider>();
            collider.providesContacts = true;
            if (dynamic)
            {
                Rigidbody body = cube.AddComponent<Rigidbody>();
                body.mass = mass;
            }
            return collider;
        }

        private PhysHumanoidV3 World(float humanoidZ, out Collider table, out Collider box, float tableShiftZ = 0f, float tableTop = TableTopY, int capability = 4)
        {
            ManualStepClock.Configure();
            Cube("ground", new Vector3(0f, -0.05f, 3f), new Vector3(10f, 0.1f, 14f), false, 0f);
            // Front face at z = 0.25, 1.4 m wide, 0.9 m high.
            table = Cube("table", new Vector3(0f, tableTop * 0.5f, 0.25f + 0.4f + tableShiftZ), new Vector3(1.4f, tableTop, 0.8f), false, 0f);
            box = Cube("box", new Vector3(0f, tableTop + 0.06f, 0.40f + tableShiftZ), new Vector3(0.20f, 0.12f, 0.20f), true, 0.4f);
            GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(actor);
            actor.name = "robot:humanoid_phys_v1";
            actor.transform.position = new Vector3(0f, PhysHumanoidV3.HeightM * 0.5f, humanoidZ);
            PhysHumanoidV3 humanoid = PhysHumanoidBuilderV3.Build(actor, "humanoid_phys_v1", capability, null, 85f);
            humanoid.holdStill = true;
            return humanoid;
        }

        private static ReachCondition Reach(string link, Collider target, Vector3 dir, Vector3 contact, float speed, bool push)
        {
            return new ReachCondition
            {
                link = link,
                target = target,
                approachDir = dir,
                contactPoint = contact,
                closingSpeedMps = speed,
                holdS = push ? 0.3f : 1f,
                pushExtraM = push ? 0.03f : 0f,
                startGapM = Mathf.Clamp(speed * 4f, 0.06f, 0.15f),
            };
        }

        private IEnumerator Run(PhysHumanoidV3 humanoid, ContactReachDriveV3 drive, int maxFrames, string title)
        {
            var controllers = new List<IManualStepV3> { humanoid, drive };
            int frame = 0;
            for (; frame < maxFrames && !drive.finished; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                if (frame % 500 == 499)
                {
                    yield return null;
                }
            }
            var report = new StringBuilder();
            report.AppendLine(title + ": " + drive.records.Count + "/" + drive.program.Count + " conditions in " + (frame * 0.02f).ToString("0.0") + " s");
            foreach (ReachRecord r in drive.records)
            {
                report.AppendLine(
                    "  #" + r.index + " " + r.link + " -> " + r.targetName + " cmd " + r.commandedSpeedMps.ToString("0.00") +
                    " m/s: contact " + r.contacted + " t " + r.firstContactT.ToString("0.00") +
                    " speed before " + r.speedBeforeContactMps.ToString("0.000") +
                    " pair " + r.contactPair + " peak step N s " + r.peakStepImpulseNs.ToString("0.0000") +
                    " hold peak " + r.holdPeakStepImpulseNs.ToString("0.0000") +
                    " hold mean " + r.holdMeanStepImpulseNs.ToString("0.0000") +
                    " IK residual " + r.residualM.ToString("0.000"));
            }
            TestContext.WriteLine(report.ToString());
            Assert.IsTrue(drive.finished, title + ": the program did not finish");
        }

        [UnityTest]
        [Timeout(1800000)]
        public IEnumerator HandReach()
        {
            PhysHumanoidV3 humanoid = World(0f, out Collider table, out Collider box, 0f, 1.05f);
            var drive = humanoid.gameObject.AddComponent<ContactReachDriveV3>();
            drive.humanoid = humanoid;
            drive.settleS = 1.0f;
            drive.debugLog = true;
            foreach (float v in GrazeSpeeds)
            {
                drive.program.Add(Reach("hand_r", table, Vector3.down, new Vector3(0.30f, 1.05f, 0.40f), v, false));
            }
            foreach (float v in PushSpeeds)
            {
                drive.program.Add(Reach("hand_r", table, Vector3.down, new Vector3(0.30f, 1.05f, 0.40f), v, true));
            }
            foreach (float v in GrazeSpeeds)
            {
                drive.program.Add(Reach("hand_r", box, Vector3.left, new Vector3(0.10f, 1.05f + 0.06f, 0.38f), v, false));
            }
            foreach (float v in PushSpeeds)
            {
                drive.program.Add(Reach("hand_r", box, Vector3.left, new Vector3(0.10f, 1.05f + 0.06f, 0.38f), v, true));
            }
            yield return Run(humanoid, drive, 20000, "hand");
        }

        [UnityTest]
        [Timeout(1800000)]
        public IEnumerator ForearmReach()
        {
            PhysHumanoidV3 humanoid = World(0f, out Collider table, out Collider box, 0f, 1.15f);
            var drive = humanoid.gameObject.AddComponent<ContactReachDriveV3>();
            drive.humanoid = humanoid;
            drive.settleS = 1.0f;
            drive.debugLog = true;
            foreach (float v in GrazeSpeeds)
            {
                drive.program.Add(Reach("forearm_r", table, Vector3.down, new Vector3(0.30f, 1.15f, 0.35f), v, false));
            }
            foreach (float v in PushSpeeds)
            {
                drive.program.Add(Reach("forearm_r", table, Vector3.down, new Vector3(0.30f, 1.15f, 0.35f), v, true));
            }
            foreach (float v in GrazeSpeeds)
            {
                drive.program.Add(Reach("forearm_r", box, Vector3.left, new Vector3(0.10f, 1.15f + 0.06f, 0.36f), v, false));
            }
            foreach (float v in PushSpeeds)
            {
                drive.program.Add(Reach("forearm_r", box, Vector3.left, new Vector3(0.10f, 1.15f + 0.06f, 0.36f), v, true));
            }
            yield return Run(humanoid, drive, 20000, "forearm");
        }

        // Diagnostics: does the free-space reach itself topple the body? Table and box 6 m away.
        [UnityTest]
        [Timeout(1800000)]
        public IEnumerator FreeReach([ValueSource(nameof(FfModes))] bool feedForward)
        {
            PhysHumanoidV3 humanoid = World(0f, out Collider table, out Collider box, 6f);
            var drive = humanoid.gameObject.AddComponent<ContactReachDriveV3>();
            drive.humanoid = humanoid;
            drive.settleS = 1.0f;
            drive.debugLog = true;
            drive.feedForward = feedForward;
            // Target points are where the table would be: the arm reaches into free space.
            drive.program.Add(Reach("hand_r", table, Vector3.down, new Vector3(0.30f, TableTopY, 0.40f), 0.3f, false));
            yield return Run(humanoid, drive, 1500, "free reach ff=" + feedForward);
        }

        public static bool[] FfModes => new[] { true, false };

        [UnityTest]
        [Timeout(1800000)]
        public IEnumerator StandOnly()
        {
            PhysHumanoidV3 humanoid = World(0f, out Collider table, out Collider box, 6f);
            var controllers = new List<IManualStepV3> { humanoid };
            float worst = 0f;
            for (int frame = 0; frame < 400; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                worst = Mathf.Max(worst, Vector3.Angle(humanoid.transform.up, Vector3.up));
            }
            TestContext.WriteLine("stand only 8 s: worst tilt " + worst.ToString("0.0"));
            yield return null;
        }

        // The pelvis cannot be moved slowly by the body (a lean does not translate it, the hips keep the legs
        // vertical), so the table closes on it: the relative speed is what the contact sees.
        [UnityTest]
        [Timeout(1800000)]
        public IEnumerator PelvisTableMoves()
        {
            PhysHumanoidV3 humanoid = World(0f, out Collider table, out Collider box);
            Object.DestroyImmediate(box.gameObject);
            Rigidbody body = table.gameObject.AddComponent<Rigidbody>();
            body.isKinematic = true;
            var drive = humanoid.gameObject.AddComponent<ContactReachDriveV3>();
            drive.humanoid = humanoid;
            drive.settleS = 1.0f;
            drive.debugLog = true;
            foreach (float v in new[] { 0.01f, 0.02f, 0.05f, 0.1f, 0.3f, 1.0f })
            {
                ReachCondition c = Reach("pelvis", table, Vector3.forward, new Vector3(0f, 0.875f, 0.25f), v, v >= 0.1f);
                c.moveTarget = true;
                drive.program.Add(c);
            }
            yield return Run(humanoid, drive, 12000, "pelvis, table moves");
        }

        // Walking into the table: one episode per speed (the body cannot back away).
        [UnityTest]
        [Timeout(1800000)]
        public IEnumerator PelvisWalk([ValueSource(nameof(WalkSpeeds))] float speed)
        {
            float distance = speed >= 0.9f ? 3.5f : speed >= 0.25f ? 2.0f : 1.0f;
            PhysHumanoidV3 humanoid = World(-distance, out Collider table, out Collider box, 0f, TableTopY, 5);
            Object.DestroyImmediate(box.gameObject);
            var drive = humanoid.gameObject.AddComponent<ContactReachDriveV3>();
            drive.humanoid = humanoid;
            drive.settleS = 1.0f;
            drive.debugLog = true;
            ReachCondition c = Reach("pelvis", table, Vector3.forward, new Vector3(0f, 0.875f, 0.25f), speed, true);
            c.walk = true;
            c.holdS = 1.0f;
            drive.program.Add(c);
            yield return Run(humanoid, drive, 4000, "pelvis walk " + speed);
        }

        public static float[] WalkSpeeds => new[] { 0.1f, 0.3f, 1.0f };
    }
}
