// The audit summary covers exactly the logged (episode) steps: a standing humanoid whose pre-roll settle needs more
// stabiliser torque than the episode does reports the episode peak in stabiliser_max_nm (equal to the log's maximum)
// and the pre-roll peak separately in stabiliser_preroll_max_nm; add_torque_calls counts the logged steps only.

using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text.RegularExpressions;
using NUnit.Framework;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class HumanoidStabiliserPreRollV3Tests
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

        private static double Number(string text, string key)
        {
            Match match = Regex.Match(text, "\"" + key + "\":(-?[0-9.]+)");
            Assert.IsTrue(match.Success, key + " missing");
            return double.Parse(match.Groups[1].Value, CultureInfo.InvariantCulture);
        }

        [UnityTest]
        [Timeout(600000)]
        public IEnumerator SummaryCoversTheLoggedStepsAndReportsThePreRollPeakSeparately()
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
            // Started leaning (4 deg): the pre-roll settle needs a large stabiliser torque, the upright episode does not.
            actor.transform.SetPositionAndRotation(
                new Vector3(0f, PhysHumanoidV3.HeightM * 0.5f, 0f),
                Quaternion.Euler(4f, 0f, 0f));
            PhysHumanoidV3 humanoid = PhysHumanoidBuilderV3.Build(actor, "humanoid_phys_v1", 4, null, 85f);
            humanoid.holdStill = true;
            string directory = Path.Combine(Application.temporaryCachePath, "stab_preroll");
            Directory.CreateDirectory(directory);
            humanoid.OpenAudit(directory);
            var controllers = new List<IManualStepV3> { humanoid };
            List<IManualStepV3> preRoll = PreRollAdapterV3.For(controllers);
            for (int frame = 0; frame < 100; frame++)
            {
                ManualStepClock.StepFrame(preRoll);
                if (frame % 50 == 49)
                {
                    yield return null;
                }
            }
            for (int frame = 0; frame < 100; frame++)
            {
                ManualStepClock.StepFrame(controllers);
            }
            humanoid.CloseAudit();
            string[] rows = File.ReadAllLines(Path.Combine(directory, "humanoid_steps.jsonl"));
            string summary = File.ReadAllText(Path.Combine(directory, "humanoid_audit_summary.json"));
            double logMax = 0;
            foreach (string row in rows)
            {
                logMax = System.Math.Max(logMax, Number(row, "stabiliser_nm"));
            }
            double summaryMax = Number(summary, "stabiliser_max_nm");
            double preRollMax = Number(summary, "stabiliser_preroll_max_nm");
            double torqueCalls = Number(summary, "add_torque_calls");
            TestContext.WriteLine(
                "pre-roll peak " + preRollMax.ToString("0.00") + " N m, episode peak (summary) " +
                summaryMax.ToString("0.00") + ", episode peak (log) " + logMax.ToString("0.00") +
                ", rows " + rows.Length + ", add_torque_calls " + torqueCalls);
            Assert.Greater(preRollMax, logMax + 1.0, "the test did not make the pre-roll peak exceed the episode peak");
            Assert.AreEqual(logMax, summaryMax, 1e-3, "the summary maximum must equal the logged maximum");
            Assert.That(torqueCalls, Is.InRange(rows.Length, rows.Length + 1), "add_torque_calls counts the logged steps");
            yield return null;
        }
    }
}
