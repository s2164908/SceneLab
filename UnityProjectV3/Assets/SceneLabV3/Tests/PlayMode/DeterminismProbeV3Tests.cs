using System;
using System.Collections;
using System.Text;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    // Diagnostic (not part of any gate filter): loads the built scene several times in one launch, steps the
    // physics with the clock in Script mode and prints a hash of every articulation body's state after 1, 4
    // and 40 steps. Distinct hashes between loads (or launches) of identical bytes are the engine's
    // non-determinism. SCENELAB_PROBE_MODE picks the lever: async | sync | explicit | sync_explicit.
    public sealed class DeterminismProbeV3Tests
    {
        [UnityTest]
        public IEnumerator Probe_ArticulationStateAfterLoad()
        {
            string scenePath = EditorCommandLine.Value("-sceneLabV3Scene");
            if (string.IsNullOrEmpty(scenePath))
            {
                Assert.Ignore("needs a built scene");
            }
            string mode = Environment.GetEnvironmentVariable("SCENELAB_PROBE_MODE") ?? "async";
            int loads = int.Parse(Environment.GetEnvironmentVariable("SCENELAB_PROBE_LOADS") ?? "6");
            SimulationMode before = Physics.simulationMode;
            Time.fixedDeltaTime = 0.005f;
            for (int load = 0; load < loads; load++)
            {
                Physics.simulationMode = SimulationMode.Script;
                if (mode.StartsWith("sync"))
                {
                    SceneManager.LoadScene(scenePath);
                    yield return null;
                }
                else
                {
                    yield return SceneManager.LoadSceneAsync(scenePath);
                }
                for (int settle = 0; settle < 5; settle++)
                {
                    yield return null;
                }
                GameObject root = GameObject.Find("SceneLabRoot");
                Assert.IsNotNull(root);
                var bodies = root.GetComponentsInChildren<ArticulationBody>(true);
                if (mode.EndsWith("explicit"))
                {
                    foreach (ArticulationBody body in bodies)
                    {
                        if (!body.isRoot)
                        {
                            continue;
                        }
                        var list = new System.Collections.Generic.List<float>();
                        body.GetJointPositions(list);
                        body.SetJointPositions(list);
                        var zeros = new System.Collections.Generic.List<float>(new float[list.Count]);
                        body.SetJointVelocities(zeros);
                        body.SetJointForces(zeros);
                        body.TeleportRoot(body.transform.position, body.transform.rotation);
                        body.linearVelocity = Vector3.zero;
                        body.angularVelocity = Vector3.zero;
                    }
                }
                var line = new StringBuilder("PROBE mode=" + mode + " load=" + load + " bodies=" + bodies.Length);
                int[] marks = { 1, 4, 40 };
                int step = 0;
                foreach (int mark in marks)
                {
                    while (step < mark)
                    {
                        Physics.Simulate(0.005f);
                        step++;
                    }
                    ulong hash = 14695981039346656037UL;
                    foreach (ArticulationBody body in bodies)
                    {
                        Mix(ref hash, body.transform.position);
                        Mix(ref hash, body.transform.rotation);
                        Mix(ref hash, body.linearVelocity);
                        Mix(ref hash, body.angularVelocity);
                    }
                    line.Append(" h" + mark + "=" + hash.ToString("x16"));
                }
                TestContext.WriteLine(line.ToString());
                Debug.Log(line.ToString());
            }
            Physics.simulationMode = before;
        }

        private static void Mix(ref ulong hash, Vector3 value)
        {
            Mix(ref hash, value.x);
            Mix(ref hash, value.y);
            Mix(ref hash, value.z);
        }

        private static void Mix(ref ulong hash, Quaternion value)
        {
            Mix(ref hash, value.x);
            Mix(ref hash, value.y);
            Mix(ref hash, value.z);
            Mix(ref hash, value.w);
        }

        private static void Mix(ref ulong hash, float value)
        {
            hash ^= (uint)BitConverter.SingleToInt32Bits(value);
            hash *= 1099511628211UL;
        }
    }
}
