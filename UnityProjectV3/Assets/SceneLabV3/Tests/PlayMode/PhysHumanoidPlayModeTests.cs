// Physical smoke test for the V3 humanoid body. This qualifies the bounded stabiliser and contact
// dynamics only; dynamic walking and hurdle clearance remain unqualified until the gait controller
// clears S-HUM0 and S-HUM1.

using System.Collections;
using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class PhysHumanoidPlayModeTests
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
        }

        [UnityTest]
        public IEnumerator HumanoidStaysUprightUnderBoundedStabiliserTorque()
        {
            ManualStepClock.Configure();
            GameObject floor = GameObject.CreatePrimitive(PrimitiveType.Cube);
            _created.Add(floor);
            floor.name = "ground";
            floor.layer = LayerMask.NameToLayer("Support");
            floor.transform.position = new Vector3(0f, -0.05f, 16f);
            floor.transform.localScale = new Vector3(8f, 0.1f, 36f);
            floor.GetComponent<Collider>().providesContacts = true;

            GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(actor);
            actor.name = "robot:humanoid_phys_v1";
            actor.transform.position = new Vector3(0f, PhysHumanoidV3.HeightM * 0.5f, 0f);
            PhysHumanoidV3 humanoid = PhysHumanoidBuilderV3.Build(
                actor,
                "humanoid_phys_v1",
                3,
                null,
                85f);
            var controllers = new List<IManualStepV3> { humanoid };
            Vector3 started = actor.transform.position;
            float worstTilt = 0f;

            for (int frame = 0; frame < 250; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                worstTilt = Mathf.Max(
                    worstTilt,
                    Vector3.Angle(actor.transform.up, Vector3.up));
            }
            Physics.SyncTransforms();
            var metrics = new SortedDictionary<string, object>();
            humanoid.CollectMetrics(metrics);
            TestContext.WriteLine(
                "humanoid stability only advance=" +
                (actor.transform.position.z - started.z).ToString("0.000") +
                " tilt=" + worstTilt.ToString("0.000") +
                " torque=" + humanoid.humanoidMetrics.stabiliserMaxNm.ToString("0.000"));

            Assert.Less(worstTilt, 45f, "the stabiliser did not hold the body upright");
            Assert.Greater(humanoid.humanoidMetrics.stabiliserMaxNm, 0f);
            Assert.LessOrEqual(humanoid.humanoidMetrics.stabiliserMaxNm, 85.001f);
            Assert.AreEqual(true, metrics["stabiliser_torque_only"]);
            yield return null;
        }
    }
}
