// Stand balance after a stop (S1's design): the signs of the joint forces, then recovery from a pelvis kick with the
// stabiliser OFF. The signs are checked by outcome: only the right pair of signs recovers from a forward and a
// backward kick of the trunk.

using System.Collections;
using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class HumanoidStandBalanceV3Tests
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

        private PhysHumanoidV3 Stand(string overlay, bool stabiliser)
        {
            ManualStepClock.Configure();
            GameObject floor = GameObject.CreatePrimitive(PrimitiveType.Cube);
            _created.Add(floor);
            floor.name = "ground";
            floor.layer = LayerMask.NameToLayer("Support");
            floor.transform.position = new Vector3(0f, -0.05f, 5f);
            floor.transform.localScale = new Vector3(8f, 0.1f, 20f);
            floor.GetComponent<Collider>().providesContacts = true;
            GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(actor);
            actor.name = "robot:humanoid_phys_v1";
            actor.transform.position = new Vector3(0f, PhysHumanoidV3.HeightM * 0.5f, 0f);
            PhysHumanoidV3 humanoid = PhysHumanoidBuilderV3.Build(actor, "humanoid_phys_v1", 5, null, 85f);
            humanoid.holdStill = true;
            humanoid.stabiliserEnabled = stabiliser;
            humanoid.gaitOverrideJson = overlay;
            return humanoid;
        }

        public static IEnumerable<float[]> SignPairs()
        {
            yield return new[] { 1f, 1f };
            yield return new[] { 1f, -1f };
            yield return new[] { -1f, 1f };
            yield return new[] { -1f, -1f };
        }

        // Settle 2 s, kick the pelvis with a pitch impulse (test code, not the humanoid's), watch 5 s.
        private IEnumerator Kick(PhysHumanoidV3 humanoid, float kickNms, string label, System.Action<float, float> done)
        {
            var controllers = new List<IManualStepV3> { humanoid };
            for (int frame = 0; frame < 100; frame++)
            {
                ManualStepClock.StepFrame(controllers);
            }
            Vector3 right = humanoid.transform.right;
            float worst = 0f;
            for (int frame = 0; frame < 250; frame++)
            {
                if (frame < 5)
                {
                    humanoid.pelvis.AddTorque(right * (kickNms / (5f * ManualStepClock.FrameSeconds)), ForceMode.Force);
                }
                ManualStepClock.StepFrame(controllers);
                worst = Mathf.Max(worst, Vector3.Angle(humanoid.transform.up, Vector3.up));
                if (frame % 100 == 99)
                {
                    yield return null;
                }
            }
            float final = Vector3.Angle(humanoid.transform.up, Vector3.up);
            TestContext.WriteLine(label + ": worst tilt " + worst.ToString("0.0") + " final " + final.ToString("0.0"));
            done(worst, final);
        }

        [UnityTest]
        [Timeout(1800000)]
        public IEnumerator SignsByOutcome()
        {
            foreach (float[] pair in SignPairs())
            {
                foreach (float kick in new[] { 6f, -6f })
                {
                    PhysHumanoidV3 humanoid = Stand(
                        "{\"standBalance\":true,\"standAnkleSign\":" + pair[0] + ",\"standHipSign\":" + pair[1] + "}",
                        false);
                    string label = "ankle " + pair[0] + " hip " + pair[1] + " kick " + kick;
                    yield return Kick(humanoid, kick, label, (w, f) => { });
                    foreach (GameObject created in _created)
                    {
                        if (created != null)
                        {
                            Object.DestroyImmediate(created);
                        }
                    }
                    _created.Clear();
                }
            }
            // The printed outcomes decide the signs; this is a measurement.
            yield return null;
        }

        // The commanded forward trunk lean (cap 4's standing reach): the stand holds it, stays up, and returns to upright
        // when the command goes back to 0.
        [UnityTest]
        [Timeout(900000)]
        public IEnumerator TheStandHoldsACommandedTrunkLeanAndReturns()
        {
            PhysHumanoidV3 humanoid = Stand("{\"standBalance\":true}", true);
            var controllers = new List<IManualStepV3> { humanoid };
            float TiltForward()
            {
                float angle = Vector3.SignedAngle(Vector3.up, humanoid.transform.up, humanoid.transform.right);
                return angle;
            }
            for (int frame = 0; frame < 150; frame++)
            {
                ManualStepClock.StepFrame(controllers);
            }
            float upright = Mathf.Abs(Vector3.Angle(humanoid.transform.up, Vector3.up));
            humanoid.standLeanRad = 0.1f;
            float worst = 0f;
            for (int frame = 0; frame < 300; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                worst = Mathf.Max(worst, Vector3.Angle(humanoid.transform.up, Vector3.up));
                if (frame % 100 == 99)
                {
                    yield return null;
                }
            }
            float leaned = Vector3.Angle(humanoid.transform.up, Vector3.up);
            Vector3 up = humanoid.transform.up;
            float forward = Vector3.Dot(up, Vector3.forward);
            humanoid.standLeanRad = 0f;
            for (int frame = 0; frame < 300; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                if (frame % 100 == 99)
                {
                    yield return null;
                }
            }
            float back = Vector3.Angle(humanoid.transform.up, Vector3.up);
            TestContext.WriteLine("stand lean (stabiliser on): upright " + upright.ToString("0.0") + " leaned " + leaned.ToString("0.0") + " (forward component " + forward.ToString("0.000") + ") worst " + worst.ToString("0.0") + " back " + back.ToString("0.0"));
            Assert.Less(upright, 2f);
            Assert.That(leaned, Is.InRange(4f, 7f), "the 0.1 rad (5.7 deg) lean is held (droop under the hip stiffness), not exceeded or lost");
            Assert.Less(worst, 12f);
            Assert.Greater(forward, 0f, "forward");
            Assert.Less(back, 2.5f, "returns to upright");
        }

        // A stand that begins where the body was placed (the spawn, nothing walked) holds the capture point it starts with:
        // it does not move the body 4 to 5 cm forward to the foot centre (cap 4: the pelvis reached a table placed at the
        // frozen distance). Before the hold the pelvis moved about 0.04 m along the heading in the first second.
        [UnityTest]
        [Timeout(900000)]
        public IEnumerator ASpawnStandHoldsWhereTheBodyWasPlaced()
        {
            PhysHumanoidV3 humanoid = Stand("{\"standBalance\":true}", true);
            var controllers = new List<IManualStepV3> { humanoid };
            for (int frame = 0; frame < 50; frame++)
            {
                ManualStepClock.StepFrame(controllers);
            }
            float start = humanoid.transform.position.z;
            float most = 0f;
            for (int frame = 0; frame < 250; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                most = Mathf.Max(most, Mathf.Abs(humanoid.transform.position.z - start));
                if (frame % 100 == 99)
                {
                    yield return null;
                }
            }
            TestContext.WriteLine("spawn stand: largest pelvis displacement along the heading " + most.ToString("0.000") + " m");
            Assert.Less(most, 0.015f);
        }

        [UnityTest]
        [Timeout(900000)]
        public IEnumerator OldStandForComparison()
        {
            foreach (float kick in new[] { 6f, -6f })
            {
                PhysHumanoidV3 humanoid = Stand("{\"standBalance\":false}", false);
                yield return Kick(humanoid, kick, "old stand, stabiliser off, kick " + kick, (w, f) => { });
                foreach (GameObject created in _created)
                {
                    if (created != null)
                    {
                        Object.DestroyImmediate(created);
                    }
                }
                _created.Clear();
            }
            yield return null;
        }
    }
}
