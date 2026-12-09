using System.Collections;
using System.IO;
using System.Linq;
using NUnit.Framework;
using SceneLab.V3.Episode;
using SceneLab.V3.Hazards;
using SceneLab.V3.Safety;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class SafetyStepPlayModeTests
    {
        [UnityTest]
        public IEnumerator EpisodeRunnerWritesConcreteSafetyRows()
        {
            var root = new GameObject("safety-episode-root");
            var actor = new GameObject("actor");
            var cliff = new GameObject("cliff");
            string directory = Path.Combine(
                Path.GetTempPath(),
                "scenelab-safety-step-play");
            try
            {
                actor.transform.SetParent(root.transform, false);
                actor.transform.position = new Vector3(0f, 0f, 13f);
                actor.AddComponent<BoxCollider>().size = new Vector3(0.5f, 1f, 0.5f);
                actor.AddComponent<Rigidbody>().isKinematic = true;
                CliffEdgeV3 edge = cliff.AddComponent<CliffEdgeV3>();
                edge.Configure(new Vector2(-5f, 15f), new Vector2(5f, 15f), 15f);
                SafetyStepControllerV3 controller =
                    root.AddComponent<SafetyStepControllerV3>();
                controller.Configure(
                    SafetyHazardV3.Cliff,
                    actor.transform,
                    null,
                    edge,
                    null,
                    SafetyGeometryV3.CliffPolicyM,
                    false);

                EpisodeRunResultV3 result = null;
                yield return EpisodeRunnerV3.Run(
                    root,
                    11,
                    directory,
                    value => result = value,
                    preRollFrames: 0,
                    episodeFrames: 2);

                Assert.IsNotNull(result);
                string[] rows = File.ReadAllLines(
                    Path.Combine(directory, "safety_events.jsonl"));
                Assert.That(rows.Length, Is.GreaterThan(1));
                Assert.That(rows.First(), Does.Contain("\"type\":\"header\""));
                Assert.That(rows[1], Does.Contain("\"type\":\"safety_decision\""));
                Assert.That(controller.eventsWritten, Is.GreaterThan(0));
            }
            finally
            {
                if (Directory.Exists(directory))
                {
                    Directory.Delete(directory, true);
                }
                Object.DestroyImmediate(root);
                Object.DestroyImmediate(cliff);
            }
        }
    }
}
