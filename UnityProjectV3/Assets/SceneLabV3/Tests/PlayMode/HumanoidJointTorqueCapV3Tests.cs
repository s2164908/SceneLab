// The preregistered joint torque limits (hip 260 / knee 240 / ankle 160 N m) are limits on the TOTAL torque at a
// joint. The drive (PD) torque and the commanded joint force add, so each is clamped to the limit separately
// they could sum to twice the limit (lane S1: hip up to 404 N m in hur13). The gait now clamps the joint force to
// the limit and gives the drive only what is left. These tests run the humanoid with ordinary run commands and with
// commands that saturate every joint, and read the per-step totals the audit logs (estimate and solver read-back).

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
    public sealed class HumanoidJointTorqueCapV3Tests
    {
        private readonly List<GameObject> _created = new List<GameObject>();
        private static readonly string[] Groups = { "hip_l", "hip_r", "knee_l", "knee_r", "ankle_l", "ankle_r" };
        private static readonly float[] Limits = { 260f, 260f, 240f, 240f, 160f, 160f };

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

        private IEnumerator Run(string label, string overlay, float seconds, int capability = 3, float speed = 3.4f)
        {
            ManualStepClock.Configure();
            GameObject floor = GameObject.CreatePrimitive(PrimitiveType.Cube);
            _created.Add(floor);
            floor.name = "ground";
            floor.layer = LayerMask.NameToLayer("Support");
            floor.transform.position = new Vector3(0f, -0.05f, 30f);
            floor.transform.localScale = new Vector3(8f, 0.1f, 80f);
            floor.GetComponent<Collider>().providesContacts = true;
            GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(actor);
            actor.name = "robot:humanoid_phys_v1";
            actor.transform.position = new Vector3(0f, PhysHumanoidV3.HeightM * 0.5f, 0f);
            PhysHumanoidV3 humanoid = PhysHumanoidBuilderV3.Build(actor, "humanoid_phys_v1", capability, null, 85f, speed);
            humanoid.gaitOverrideJson = overlay;
            string directory = Path.Combine(Application.temporaryCachePath, "torque_cap_" + label);
            Directory.CreateDirectory(directory);
            humanoid.OpenAudit(directory);
            var controllers = new List<IManualStepV3> { humanoid };
            int frames = Mathf.RoundToInt(seconds / ManualStepClock.FrameSeconds);
            for (int frame = 0; frame < frames; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                if (frame % 400 == 399)
                {
                    yield return null;
                }
            }
            humanoid.CloseAudit();
            string[] rows = File.ReadAllLines(Path.Combine(directory, "humanoid_steps.jsonl"));
            var maxEstimate = new float[6];
            var maxReadback = new float[6];
            foreach (string row in rows)
            {
                for (int group = 0; group < 6; group++)
                {
                    Match estimate = Regex.Match(row, "\"joint_torque_nm\":\\{[^}]*\"" + Groups[group] + "\":(-?[0-9.]+)");
                    if (estimate.Success)
                    {
                        maxEstimate[group] = Mathf.Max(maxEstimate[group], Mathf.Abs(float.Parse(estimate.Groups[1].Value, CultureInfo.InvariantCulture)));
                    }
                    // The hip limit is on the norm of its pitch and yaw entries; the other groups use entry 0.
                    Match read = Regex.Match(row, "\"joint_torque_readback_nm\":\\{.*?\"" + Groups[group] + "\":\\[(-?[0-9.]+),(-?[0-9.]+)");
                    Match single = Regex.Match(row, "\"joint_torque_readback_nm\":\\{.*?\"" + Groups[group] + "\":\\[(-?[0-9.]+)");
                    if (group < 2 && read.Success)
                    {
                        float pitch = float.Parse(read.Groups[1].Value, CultureInfo.InvariantCulture);
                        float yaw = float.Parse(read.Groups[2].Value, CultureInfo.InvariantCulture);
                        maxReadback[group] = Mathf.Max(maxReadback[group], Mathf.Sqrt(pitch * pitch + yaw * yaw));
                    }
                    else if (group >= 2 && single.Success)
                    {
                        maxReadback[group] = Mathf.Max(maxReadback[group], Mathf.Abs(float.Parse(single.Groups[1].Value, CultureInfo.InvariantCulture)));
                    }
                }
            }
            string line = label + ": " + rows.Length + " rows; max |total| estimate / read-back (limit):";
            for (int group = 0; group < 6; group++)
            {
                line += " " + Groups[group] + " " + maxEstimate[group].ToString("0.0") + " / " + maxReadback[group].ToString("0.0") + " (" + Limits[group] + ")";
            }
            TestContext.WriteLine(line);
            Assert.Greater(rows.Length, 100, "no audit rows");
            // Sanity: the read-back (drive force + joint force) is of the order of the estimate, and bounded by the limit.
            for (int group = 0; group < 6; group++)
            {
                Assert.LessOrEqual(maxReadback[group], Limits[group] * 1.001f, Groups[group] + " read-back total exceeds its limit (verifier tolerance 1.001)");
            }
            for (int group = 0; group < 6; group++)
            {
                Assert.LessOrEqual(maxEstimate[group], Limits[group] + 0.01f, Groups[group] + " commanded total exceeds its limit");
            }
        }

        [UnityTest]
        [Timeout(900000)]
        public IEnumerator RunProfileStaysWithinTheJointLimits()
        {
            yield return Run("run", "", 10f);
        }

        // The walking gait (default parameters, 1.2 m/s, capability 5 as in the counted runs).
        [UnityTest]
        [Timeout(900000)]
        public IEnumerator WalkStaysWithinTheJointLimits()
        {
            yield return Run("walk", "", 10f, 5, 1.2f);
        }

        // Every thrust, push-off and knee push is asked for ten times the limit and the stance gains are raised: the
        // commands saturate; the total must not.
        [UnityTest]
        [Timeout(900000)]
        public IEnumerator SaturatingCommandsStayWithinTheJointLimits()
        {
            string overlay = "{\"thrustMaxNm\":3000,\"ankleThrustMaxNm\":2000,\"pushoffNm\":2000,\"kneePushNm\":2400," +
                             "\"stanceKneeKp\":8000,\"stanceKneeKd\":400,\"stanceAnkleKp\":3000,\"stanceAnkleKd\":100,\"stanceHipKd\":400," +
                             "\"pitchHipKp\":3000,\"pitchHipMaxNm\":2000,\"swingHipKp\":9000,\"swingKneeKp\":9000,\"swingAnkleKp\":3000}";
            yield return Run("saturate", overlay, 8f);
        }
    }
}
