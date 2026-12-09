// Every humanoid link collider must reach the contact stream against a support collider, so the
// plan's fall rule for capability 3 ("the ground touching any link other than a foot or hand") can
// be recomputed from contacts.jsonl. The rows come from the support side's ContactForwarderV3; the
// links carry none. Until now only the feet had ever touched the ground in a retained run.

using System.Collections;
using System.Collections.Generic;
using System.IO;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class HumanoidLinkContactsV3Tests
    {
        private static readonly string[] Links =
        {
            "pelvis", "torso", "head",
            "upper_arm_l", "upper_arm_r", "forearm_l", "forearm_r", "hand_l", "hand_r",
            "thigh_l", "thigh_r", "shin_l", "shin_r", "foot_l", "foot_r",
        };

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
            Physics.simulationMode = SimulationMode.Update;
        }

        // The humanoid is built on a support box made the way SceneBuilderV3.Box() makes one
        // (Support layer, providesContacts, ContactForwarderV3), its controller never stepped, and
        // laid down in `rotation`; the set of its parts that logged a begin row against the ground
        // is returned.
        private HashSet<string> PartsThatTouchedGround(Quaternion rotation, Vector3 position, out float[] soleHeightsM)
        {
            soleHeightsM = new float[0];
            TestWorldV3.DestroyBuiltScenes();
            ManualStepClock.Configure();
            var root = new GameObject("humanoid-link-contacts-root");
            _created.Add(root);
            ContactLoggerV3 logger = root.AddComponent<ContactLoggerV3>();
            string directory = Path.Combine(
                Path.GetTempPath(),
                "scenelab-v3-links-" + System.Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(directory);
            string path = Path.Combine(directory, "contacts.jsonl");
            try
            {
                GameObject ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
                ground.name = "ground";
                ground.transform.SetParent(root.transform, false);
                ground.transform.localPosition = new Vector3(0f, -0.05f, 0f);
                ground.transform.localScale = new Vector3(20f, 0.1f, 20f);
                ground.layer = LayerMask.NameToLayer("Support");
                ground.GetComponent<Collider>().providesContacts = true;
                ContactPartV3 groundPart = ground.AddComponent<ContactPartV3>();
                groundPart.actor_id = "ground";
                groundPart.part_id = "pad";
                groundPart.material_id = "concrete";
                ground.AddComponent<ContactForwarderV3>();

                GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
                actor.name = "robot:humanoid";
                actor.transform.SetParent(root.transform, false);
                actor.transform.position = position;
                PhysHumanoidV3 humanoid = PhysHumanoidBuilderV3.Build(actor, "humanoid", 3, null, 85f);
                humanoid.enabled = false;
                ArticulationBody pelvis = actor.GetComponent<ArticulationBody>();
                pelvis.TeleportRoot(position, rotation);
                Physics.SyncTransforms();
                // Where the soles are before the first step (the lowest point of each foot collider; the ground top is y = 0).
                soleHeightsM = new float[humanoid.footColliders.Count];
                for (int index = 0; index < soleHeightsM.Length; index++)
                {
                    soleHeightsM[index] = humanoid.footColliders[index].bounds.min.y;
                }

                logger.Open(path, 11);
                logger.BeginEpisode();
                var none = new List<IManualStepV3>();
                for (int frame = 0; frame < 150; frame++)
                {
                    logger.EpisodeTime = (frame + 1) * ManualStepClock.FrameSeconds;
                    ManualStepClock.StepFrame(none);
                }
                logger.Close();

                var touched = new HashSet<string>();
                foreach (string line in File.ReadAllLines(path))
                {
                    JsonValue row = JsonValue.Parse(line);
                    if (!row.TryGet("event", out JsonValue kind) || kind.AsString != "begin")
                    {
                        continue;
                    }
                    foreach (string side in new[] { "a", "b" })
                    {
                        row.TryGet("actor_" + side, out JsonValue actorId);
                        row.TryGet("part_" + side, out JsonValue partId);
                        if (actorId.AsString == "humanoid")
                        {
                            touched.Add(partId.AsString);
                        }
                    }
                }
                return touched;
            }
            finally
            {
                logger.Close();
                if (Directory.Exists(directory))
                {
                    Directory.Delete(directory, true);
                }
            }
        }

        [UnityTest]
        public IEnumerator EveryLinkLogsABeginRowAgainstTheGroundWhenTheBodyLiesDown()
        {
            // On its back (face up), on each side, on its front, standing on its soles and dropped upright: a limp body, so
            // the arms and legs settle wherever the joints let them.
            //
            // The feet are covered by the "standing" pose, whose geometry guarantees it: both soles start within 5 mm of the
            // ground, inside the contact offset, so both foot colliders log a begin row at the first step, before the limp body
            // collapses. They used to rest on the dropped-upright pose alone (a free fall from 0.95 m). That landing is
            // reproducible within one process (lane C: 40 of 40 drops logged both feet) but depends on process and scene state
            // left by earlier fixtures: in full runs it logged foot_r and not foot_l in about one run in three (30 Oct). The
            // dropped pose stays as an extra: the assertion is on the union of the poses, so it can add links but never remove
            // one, and it no longer carries the feet.
            var union = new HashSet<string>();
            foreach ((string name, Quaternion rotation, Vector3 position) in new[]
                     {
                         ("back", Quaternion.Euler(-90f, 0f, 0f), new Vector3(0f, 0.30f, 0f)),
                         ("left side", Quaternion.Euler(0f, 0f, 90f), new Vector3(0f, 0.30f, 0f)),
                         ("right side", Quaternion.Euler(0f, 0f, -90f), new Vector3(0f, 0.30f, 0f)),
                         ("front", Quaternion.Euler(90f, 0f, 0f), new Vector3(0f, 0.30f, 0f)),
                         // Both soles 2 mm above the ground (the rest-pose pelvis height 0.875 m plus 2 mm).
                         ("standing", Quaternion.identity, new Vector3(0f, 0.877f, 0f)),
                         // Dropped upright from 0.95 m: the soles land (chaotically; see above).
                         ("upright", Quaternion.identity, new Vector3(0f, 0.95f, 0f)),
                     })
            {
                HashSet<string> touched = PartsThatTouchedGround(rotation, position, out float[] soles);
                TestContext.WriteLine(name + ": " + string.Join(",", touched) + " | sole heights " + string.Join(",", System.Array.ConvertAll(soles, h => h.ToString("0.0000"))));
                if (name == "standing")
                {
                    Assert.AreEqual(2, soles.Length, "two foot colliders");
                    foreach (float sole in soles)
                    {
                        Assert.That(sole, Is.InRange(-0.001f, 0.005f), "the standing pose puts each sole within 5 mm of the ground");
                    }
                    CollectionAssert.IsSupersetOf(touched, new[] { "foot_l", "foot_r" }, "the standing pose logs both feet");
                }
                union.UnionWith(touched);
                yield return null;
            }
            var missing = new List<string>();
            foreach (string link in Links)
            {
                if (!union.Contains(link))
                {
                    missing.Add(link);
                }
            }
            Assert.IsEmpty(missing, "humanoid links that never logged a ground contact: " + string.Join(",", missing));
        }
    }
}
