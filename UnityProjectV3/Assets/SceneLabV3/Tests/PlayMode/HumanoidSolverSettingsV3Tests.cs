// A humanoid that is LOADED (here: instantiated from a built one, which keeps only serialised state, as a scene load
// does) runs the articulation solver settings of the builder: 32 position / 8 velocity iterations, no sleeping. The
// editor build does not serialise them (S1, 29 Oct), so PhysHumanoidV3.Awake re-applies them; the manifest records
// the values that actually run.

using System.Collections;
using System.Collections.Generic;
using System.IO;
using NUnit.Framework;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class HumanoidSolverSettingsV3Tests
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
        public IEnumerator ALoadedHumanoidRunsTheBuildersSolverSettingsAndTheManifestSaysSo()
        {
            ManualStepClock.Configure();
            GameObject source = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(source);
            source.name = "robot:humanoid_phys_v1";
            source.transform.position = new Vector3(0f, PhysHumanoidV3.HeightM * 0.5f, 0f);
            PhysHumanoidV3 built = PhysHumanoidBuilderV3.Build(source, "humanoid_phys_v1", 5, null, 85f);
            // Right after Build the live value is not asserted: Unity resets an articulation root's solver settings when
            // child bodies are added under it, which is the same loss a scene load shows. What counts is the loaded copy.
            TestContext.WriteLine("pelvis solver iterations right after Build: " + built.pelvis.solverIterations);
            // What a scene load keeps is the serialised state only: instantiate a copy and make the lost properties
            // visibly default first, so the test would fail if nothing re-applied them.
            built.pelvis.solverIterations = 6;
            built.pelvis.solverVelocityIterations = 1;
            built.pelvis.sleepThreshold = 0.005f;
            GameObject loaded = Object.Instantiate(source);
            _created.Add(loaded);
            loaded.name = "robot:humanoid_phys_v1 (loaded)";
            loaded.transform.position = new Vector3(2f, PhysHumanoidV3.HeightM * 0.5f, 0f);
            PhysHumanoidV3 humanoid = loaded.GetComponent<PhysHumanoidV3>();
            yield return null;
            Assert.AreEqual(PhysHumanoidV3.SolverIterations, humanoid.pelvis.solverIterations);
            Assert.AreEqual(PhysHumanoidV3.SolverVelocityIterations, humanoid.pelvis.solverVelocityIterations);
            Assert.AreEqual(0f, humanoid.pelvis.sleepThreshold);
            string directory = Path.Combine(Application.temporaryCachePath, "solver_settings");
            Directory.CreateDirectory(directory);
            humanoid.OpenAudit(directory);
            humanoid.CloseAudit();
            string manifest = File.ReadAllText(Path.Combine(directory, "humanoid_manifest.json"));
            StringAssert.Contains("\"pelvis_solver_iterations\":32", manifest);
            StringAssert.Contains("\"pelvis_solver_velocity_iterations\":8", manifest);
            StringAssert.Contains("\"pelvis_sleep_threshold\":0", manifest);
            yield return null;
        }
    }
}
