using System.Collections;
using System.IO;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class ContactLoggerV3Tests
    {
        [UnityTest]
        public IEnumerator AContactCarriesBothPartsMaterialsAndRestitution()
        {
            SimulationMode previous = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            var root = new GameObject("contact-logger-root");
            ContactLoggerV3 logger = root.AddComponent<ContactLoggerV3>();
            string directory = Path.Combine(
                Path.GetTempPath(),
                "scenelab-v3-contacts-" + System.Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(directory);
            string path = Path.Combine(directory, "contacts.jsonl");
            try
            {
                PhysicsMaterial pvc = new PhysicsMaterial("pvc")
                {
                    bounciness = 0.55f,
                    bounceCombine = PhysicsMaterialCombine.Maximum,
                };
                GameObject pad = GameObject.CreatePrimitive(PrimitiveType.Cube);
                pad.name = "pad";
                pad.transform.SetParent(root.transform, false);
                pad.transform.localPosition = new Vector3(0f, -0.05f, 0f);
                pad.transform.localScale = new Vector3(5f, 0.1f, 5f);
                pad.GetComponent<Collider>().sharedMaterial = pvc;
                ContactPartV3 padPart = pad.AddComponent<ContactPartV3>();
                padPart.actor_id = "ground";
                padPart.part_id = "pad";
                padPart.material_id = "concrete";
                pad.AddComponent<ContactForwarderV3>();

                GameObject ball = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                ball.name = "ball";
                ball.transform.SetParent(root.transform, false);
                ball.transform.localScale = Vector3.one * 0.1f;
                ball.transform.localPosition = new Vector3(0f, 0.4f, 0f);
                ball.GetComponent<Collider>().sharedMaterial = pvc;
                Rigidbody body = ball.AddComponent<Rigidbody>();
                body.mass = 0.72f;
                body.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
                ContactPartV3 ballPart = ball.AddComponent<ContactPartV3>();
                ballPart.actor_id = "ball";
                ballPart.part_id = "ball";
                ballPart.material_id = "pvc";
                ballPart.SetPairMaterial("concrete", 0.55f, 0.6f);
                ball.AddComponent<ContactForwarderV3>();

                logger.Open(path, 11);
                Physics.SyncTransforms();
                for (int step = 0; step < 200; step++)
                {
                    logger.EpisodeTime = (step + 1) * 0.005;
                    Physics.Simulate(0.005f);
                }
                logger.Close();
                string[] lines = File.ReadAllLines(path);
                Assert.GreaterOrEqual(lines.Length, 2);
                JsonValue contact = JsonValue.Parse(lines[1]);
                Assert.IsTrue(contact.TryGet("material_a", out JsonValue material));
                Assert.IsFalse(string.IsNullOrEmpty(material.AsString));
                // `restitution` is observed from the bodies' post-solve velocities; the table value
                // is logged separately as declared_restitution.
                Assert.IsTrue(contact.TryGet("declared_restitution", out JsonValue declared));
                Assert.AreEqual(0.55, declared.AsDouble, 1e-5);
                Assert.IsTrue(contact.TryGet("restitution", out JsonValue restitution));
                Assert.IsTrue(contact.TryGet("normal_speed_before", out JsonValue before));
                Assert.IsTrue(contact.TryGet("normal_speed_after", out JsonValue after));
                Assert.Less(before.AsDouble, 0);
                Assert.Greater(after.AsDouble, 0);
                Assert.AreEqual(
                    after.AsDouble / -before.AsDouble,
                    restitution.AsDouble,
                    1e-5);
                Assert.That(restitution.AsDouble, Is.InRange(0.50, 0.60));
                yield return null;
            }
            finally
            {
                logger.Close();
                Object.DestroyImmediate(root);
                Physics.simulationMode = previous;
                if (Directory.Exists(directory))
                {
                    Directory.Delete(directory, true);
                }
            }
        }

        [UnityTest]
        public IEnumerator APairAlreadyTouchingWhenTheLoggerOpensIsStampedAtZeroWithTheFlag()
        {
            SimulationMode previous = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            var root = new GameObject("contact-at-start-root");
            ContactLoggerV3 logger = root.AddComponent<ContactLoggerV3>();
            string directory = Path.Combine(
                Path.GetTempPath(),
                "scenelab-v3-contacts-" + System.Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(directory);
            string path = Path.Combine(directory, "contacts.jsonl");
            try
            {
                GameObject pad = GameObject.CreatePrimitive(PrimitiveType.Cube);
                pad.transform.SetParent(root.transform, false);
                pad.transform.localPosition = new Vector3(0f, -0.05f, 0f);
                pad.transform.localScale = new Vector3(5f, 0.1f, 5f);
                ContactPartV3 padPart = pad.AddComponent<ContactPartV3>();
                padPart.actor_id = "ground";
                padPart.part_id = "pad";
                padPart.material_id = "concrete";
                pad.AddComponent<ContactForwarderV3>();

                GameObject box = GameObject.CreatePrimitive(PrimitiveType.Cube);
                box.transform.SetParent(root.transform, false);
                box.transform.localScale = Vector3.one * 0.2f;
                box.transform.localPosition = new Vector3(0f, 0.1f, 0f);
                box.AddComponent<Rigidbody>().mass = 1f;
                ContactPartV3 boxPart = box.AddComponent<ContactPartV3>();
                boxPart.actor_id = "box";
                boxPart.part_id = "box";
                boxPart.material_id = "pvc";
                box.AddComponent<ContactForwarderV3>();

                Physics.SyncTransforms();
                // The engine raises the box's Enter before the logger is open (as for wheels on
                // the ground at spawn); the logger then opens and the pre-roll runs on a negative clock.
                for (int step = 0; step < 4; step++)
                {
                    Physics.Simulate(0.005f);
                }
                logger.Open(path, 11);
                for (int step = 0; step < 60; step++)
                {
                    logger.EpisodeTime = -0.3 + step * 0.005;
                    Physics.Simulate(0.005f);
                }
                for (int step = 0; step < 20; step++)
                {
                    logger.EpisodeTime = (step + 1) * 0.005;
                    Physics.Simulate(0.005f);
                }
                logger.Close();
                int begins = 0;
                foreach (string line in File.ReadAllLines(path))
                {
                    JsonValue row = JsonValue.Parse(line);
                    if (!row.TryGet("event", out JsonValue kind) || kind.AsString != "begin")
                    {
                        continue;
                    }
                    begins++;
                    Assert.IsTrue(row.TryGet("t", out JsonValue t));
                    Assert.AreEqual(0.0, t.AsDouble, 1e-9);
                    Assert.IsTrue(row.TryGet("first_contact_t", out JsonValue first));
                    Assert.AreEqual(0.0, first.AsDouble, 1e-9);
                    Assert.IsTrue(row.TryGet("at_start", out JsonValue flag));
                    Assert.IsTrue(flag.AsBool);
                }
                Assert.GreaterOrEqual(begins, 1);
                yield return null;
            }
            finally
            {
                logger.Close();
                Object.DestroyImmediate(root);
                Physics.simulationMode = previous;
                if (Directory.Exists(directory))
                {
                    Directory.Delete(directory, true);
                }
            }
        }

        private static string[] _lastPreRollFile;

        private static string[] PreRollRows(bool padLeavesBeforeTheEpisode)
        {
            SimulationMode previous = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            var root = new GameObject("contact-preroll-root");
            ContactLoggerV3 logger = root.AddComponent<ContactLoggerV3>();
            string directory = Path.Combine(
                Path.GetTempPath(),
                "scenelab-v3-contacts-" + System.Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(directory);
            string path = Path.Combine(directory, "contacts.jsonl");
            try
            {
                GameObject pad = GameObject.CreatePrimitive(PrimitiveType.Cube);
                pad.transform.SetParent(root.transform, false);
                pad.transform.localPosition = new Vector3(0f, -0.05f, 0f);
                pad.transform.localScale = new Vector3(5f, 0.1f, 5f);
                ContactPartV3 padPart = pad.AddComponent<ContactPartV3>();
                padPart.actor_id = "ground";
                padPart.part_id = "pad";
                padPart.material_id = "concrete";
                pad.AddComponent<ContactForwarderV3>();
                GameObject box = GameObject.CreatePrimitive(PrimitiveType.Cube);
                box.transform.SetParent(root.transform, false);
                box.transform.localScale = Vector3.one * 0.2f;
                box.transform.localPosition = new Vector3(0f, 0.2f, 0f);
                box.AddComponent<Rigidbody>().mass = 1f;
                ContactPartV3 boxPart = box.AddComponent<ContactPartV3>();
                boxPart.actor_id = "box";
                boxPart.part_id = "box";
                boxPart.material_id = "pvc";
                box.AddComponent<ContactForwarderV3>();
                logger.Open(path, 11);
                Physics.SyncTransforms();
                // The box falls onto the pad inside the pre-roll, on the negative clock.
                for (int step = 0; step < 80; step++)
                {
                    logger.EpisodeTime = -0.4 + step * 0.005;
                    Physics.Simulate(0.005f);
                }
                if (padLeavesBeforeTheEpisode)
                {
                    pad.transform.localPosition = new Vector3(0f, -9f, 0f);
                    Physics.SyncTransforms();
                    for (int step = 0; step < 20; step++)
                    {
                        logger.EpisodeTime = step * 0.005 - 0.1;
                        Physics.Simulate(0.005f);
                    }
                }
                logger.BeginEpisode();
                for (int step = 0; step < 20; step++)
                {
                    logger.EpisodeTime = (step + 1) * 0.005;
                    Physics.Simulate(0.005f);
                }
                logger.Close();
                _lastPreRollFile = File.ReadAllLines(Path.Combine(directory, "preroll_contacts.jsonl"));
                return File.ReadAllLines(path);
            }
            finally
            {
                logger.Close();
                Object.DestroyImmediate(root);
                Physics.simulationMode = previous;
                if (Directory.Exists(directory))
                {
                    Directory.Delete(directory, true);
                }
            }
        }

        [UnityTest]
        public IEnumerator AContactThatBeginsInThePreRollAndLastsIsLoggedOnceAtZero()
        {
            string[] lines = PreRollRows(false);
            int begins = 0;
            for (int line = 1; line < lines.Length; line++)
            {
                JsonValue row = JsonValue.Parse(lines[line]);
                Assert.IsTrue(row.TryGet("t", out JsonValue t));
                Assert.GreaterOrEqual(t.AsDouble, 0.0, "no row before t = 0");
                if (row.TryGet("event", out JsonValue kind) && kind.AsString == "begin")
                {
                    begins++;
                    Assert.AreEqual(0.0, t.AsDouble, 1e-9);
                    Assert.IsTrue(row.TryGet("at_start", out JsonValue flag));
                    Assert.IsTrue(flag.AsBool);
                }
            }
            Assert.AreEqual(2, begins, "one begin per side of the pair");
            yield return null;
        }

        private static int PreRollImpactsOf(float boxHeight, out string[] prerollRows)
        {
            SimulationMode previous = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            var root = new GameObject("contact-impact-count-root");
            ContactLoggerV3 logger = root.AddComponent<ContactLoggerV3>();
            string directory = Path.Combine(
                Path.GetTempPath(),
                "scenelab-v3-contacts-" + System.Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(directory);
            try
            {
                GameObject pad = GameObject.CreatePrimitive(PrimitiveType.Cube);
                pad.transform.SetParent(root.transform, false);
                pad.transform.localPosition = new Vector3(0f, -0.05f, 0f);
                pad.transform.localScale = new Vector3(5f, 0.1f, 5f);
                ContactPartV3 padPart = pad.AddComponent<ContactPartV3>();
                padPart.actor_id = "ground";
                padPart.part_id = "pad";
                padPart.material_id = "concrete";
                pad.AddComponent<ContactForwarderV3>();
                GameObject box = GameObject.CreatePrimitive(PrimitiveType.Cube);
                box.transform.SetParent(root.transform, false);
                box.transform.localScale = Vector3.one * 0.2f;
                box.transform.localPosition = new Vector3(0f, boxHeight, 0f);
                box.AddComponent<Rigidbody>().mass = 1f;
                ContactPartV3 boxPart = box.AddComponent<ContactPartV3>();
                boxPart.actor_id = "box";
                boxPart.part_id = "box";
                boxPart.material_id = "pvc";
                box.AddComponent<ContactForwarderV3>();
                logger.Open(Path.Combine(directory, "contacts.jsonl"), 11);
                Physics.SyncTransforms();
                for (int step = 0; step < 120; step++)
                {
                    logger.EpisodeTime = -0.6 + step * 0.005;
                    Physics.Simulate(0.005f);
                }
                logger.BeginEpisode();
                for (int step = 0; step < 20; step++)
                {
                    logger.EpisodeTime = (step + 1) * 0.005;
                    Physics.Simulate(0.005f);
                }
                logger.Close();
                prerollRows = File.ReadAllLines(Path.Combine(directory, "preroll_contacts.jsonl"));
                return logger.PreRollImpacts;
            }
            finally
            {
                logger.Close();
                Object.DestroyImmediate(root);
                Physics.simulationMode = previous;
                if (Directory.Exists(directory))
                {
                    Directory.Delete(directory, true);
                }
            }
        }

        [UnityTest]
        public IEnumerator ADropInThePreRollIsCountedOnceAndWrittenToThePreRollFile()
        {
            // 0.5 m above the pad: it lands inside the pre-roll at about 3 m/s.
            int impacts = PreRollImpactsOf(0.5f, out string[] rows);
            Assert.AreEqual(1, impacts, "one impact, not one per side of the pair");
            Assert.AreEqual(2, rows.Length, "header and one row for the pair");
            JsonValue row = JsonValue.Parse(rows[1]);
            Assert.IsTrue(row.TryGet("t", out JsonValue t));
            Assert.Less(t.AsDouble, 0.0, "real pre-roll time, never folded to 0");
            Assert.IsTrue(row.TryGet("relative_normal_speed_mps", out JsonValue speed));
            Assert.Greater(speed.AsDouble, 0.05);
            Assert.IsTrue(row.TryGet("collider_a", out JsonValue colliderA));
            Assert.IsFalse(string.IsNullOrEmpty(colliderA.AsString));
            Assert.IsTrue(row.TryGet("impulse", out JsonValue impulse));
            yield return null;
        }

        [UnityTest]
        public IEnumerator ABodyThatStartsAtRestIsNotAPreRollImpact()
        {
            int impacts = PreRollImpactsOf(0.1f, out string[] rows);
            Assert.AreEqual(0, impacts, "a settling contact stays under 0.05 m/s");
            foreach (string line in rows)
            {
                JsonValue row = JsonValue.Parse(line);
                if (row.TryGet("relative_normal_speed_mps", out JsonValue speed))
                {
                    Assert.LessOrEqual(speed.AsDouble, 0.05);
                }
            }
            yield return null;
        }

        // DEC-82. A box on a pad, every step on the episode clock (t > 0). `startHeight` is the
        // height of the box centre (0.1 = resting on the pad, bigger = dropped). The pad leaves after
        // `padLeavesAtStep` steps (-1 = never) so the contact ends inside the episode.
        private static string[] LifeRows(
            float startHeight, int steps, int padLeavesAtStep, bool kinematicSupport = false,
            bool modifiable = false)
        {
            SimulationMode previous = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            var root = new GameObject("contact-life-root");
            ContactLoggerV3 logger = root.AddComponent<ContactLoggerV3>();
            string directory = Path.Combine(
                Path.GetTempPath(),
                "scenelab-v3-contacts-" + System.Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(directory);
            string path = Path.Combine(directory, "contacts.jsonl");
            try
            {
                GameObject pad = GameObject.CreatePrimitive(PrimitiveType.Cube);
                pad.transform.SetParent(root.transform, false);
                pad.transform.localPosition = new Vector3(0f, -0.05f, 0f);
                pad.transform.localScale = new Vector3(5f, 0.1f, 5f);
                ContactPartV3 padPart = pad.AddComponent<ContactPartV3>();
                padPart.actor_id = "table";
                padPart.part_id = "top";
                padPart.material_id = "wood";
                pad.AddComponent<ContactForwarderV3>();
                if (kinematicSupport)
                {
                    // The scene builder makes every 'static' body a kinematic Rigidbody.
                    Rigidbody support = pad.AddComponent<Rigidbody>();
                    support.isKinematic = true;
                    support.useGravity = false;
                }
                GameObject box = GameObject.CreatePrimitive(PrimitiveType.Cube);
                box.transform.SetParent(root.transform, false);
                box.transform.localScale = Vector3.one * 0.2f;
                box.transform.localPosition = new Vector3(0f, startHeight, 0f);
                Rigidbody body = box.AddComponent<Rigidbody>();
                body.mass = 1f;
                body.sleepThreshold = 0f;
                ContactPartV3 boxPart = box.AddComponent<ContactPartV3>();
                boxPart.actor_id = "box";
                boxPart.part_id = "box";
                boxPart.material_id = "pvc";
                box.AddComponent<ContactForwarderV3>();
                if (modifiable)
                {
                    // As the pair modifier does for every collider of a built scene.
                    pad.GetComponent<Collider>().hasModifiableContacts = true;
                    box.GetComponent<Collider>().hasModifiableContacts = true;
                }
                logger.Open(path, 11);
                Physics.SyncTransforms();
                for (int step = 0; step < steps; step++)
                {
                    if (step == padLeavesAtStep)
                    {
                        pad.transform.localPosition = new Vector3(0f, -9f, 0f);
                        Physics.SyncTransforms();
                    }
                    logger.EpisodeTime = (step + 1) * 0.005;
                    Physics.Simulate(0.005f);
                }
                logger.Close();
                return File.ReadAllLines(path);
            }
            finally
            {
                logger.Close();
                Object.DestroyImmediate(root);
                Physics.simulationMode = previous;
                if (Directory.Exists(directory))
                {
                    Directory.Delete(directory, true);
                }
            }
        }

        private static JsonValue FirstRow(string[] lines, string eventKind, string actorA)
        {
            foreach (string line in lines)
            {
                JsonValue row = JsonValue.Parse(line);
                if (row.TryGet("event", out JsonValue kind) && kind.AsString == eventKind &&
                    row.TryGet("actor_a", out JsonValue actor) && actor.AsString == actorA)
                {
                    return row;
                }
            }
            return null;
        }

        // DEC-82 class D: the impulse of a free box's hit is m x the change of its own velocity, known without
        // the logger. The logger's total over the pair's life must equal it (the plan's accuracy criterion,
        // median ratio 0.75..1.25; a clean wall must be much closer). Gravity off, so the vertical axis is quiet.
        private static double FreeBoxHit(float mass, float speed, out double jTrue, out double peak)
        {
            SimulationMode previous = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            var root = new GameObject("free-box-root");
            ContactLoggerV3 logger = root.AddComponent<ContactLoggerV3>();
            string directory = Path.Combine(
                Path.GetTempPath(),
                "scenelab-v3-contacts-" + System.Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(directory);
            string path = Path.Combine(directory, "contacts.jsonl");
            try
            {
                GameObject wall = GameObject.CreatePrimitive(PrimitiveType.Cube);
                wall.transform.SetParent(root.transform, false);
                wall.transform.localPosition = new Vector3(1.1f, 0f, 0f);
                wall.transform.localScale = new Vector3(0.2f, 2f, 2f);
                ContactPartV3 wallPart = wall.AddComponent<ContactPartV3>();
                wallPart.actor_id = "wall";
                wallPart.part_id = "face";
                wallPart.material_id = "wood";
                wall.AddComponent<ContactForwarderV3>();
                Rigidbody support = wall.AddComponent<Rigidbody>();
                support.isKinematic = true;
                support.useGravity = false;
                GameObject box = GameObject.CreatePrimitive(PrimitiveType.Cube);
                box.transform.SetParent(root.transform, false);
                box.transform.localScale = Vector3.one * 0.08f;
                box.transform.localPosition = Vector3.zero;
                Rigidbody body = box.AddComponent<Rigidbody>();
                body.mass = mass;
                body.useGravity = false;
                body.sleepThreshold = 0f;
                ContactPartV3 boxPart = box.AddComponent<ContactPartV3>();
                boxPart.actor_id = "box";
                boxPart.part_id = "box";
                boxPart.material_id = "wood";
                box.AddComponent<ContactForwarderV3>();
                logger.Open(path, 11);
                Physics.SyncTransforms();
                body.linearVelocity = new Vector3(speed, 0f, 0f);
                float vBefore = speed;
                // 0.96 m to the wall face: run until it has hit and rested.
                int steps = Mathf.CeilToInt((1.0f / speed + 0.5f) / 0.005f);
                for (int step = 0; step < steps; step++)
                {
                    logger.EpisodeTime = (step + 1) * 0.005;
                    Physics.Simulate(0.005f);
                }
                logger.Close();
                jTrue = mass * Mathf.Abs(vBefore - body.linearVelocity.x);
                double total = 0.0;
                peak = 0.0;
                foreach (string line in File.ReadAllLines(path))
                {
                    JsonValue row = JsonValue.Parse(line);
                    // A pair is logged once from each side (the reader counts one side): the box's.
                    if (!row.TryGet("event", out JsonValue kind) ||
                        (kind.AsString != "end" && kind.AsString != "persist") ||
                        !row.TryGet("actor_a", out JsonValue actorA) || actorA.AsString != "box" ||
                        !row.TryGet("impulse_total_ns", out JsonValue sum))
                    {
                        continue;
                    }
                    total += sum.AsDouble;
                    if (row.TryGet("impulse_peak_ns", out JsonValue pk))
                    {
                        peak = System.Math.Max(peak, pk.AsDouble);
                    }
                }
                return total;
            }
            finally
            {
                logger.Close();
                Object.DestroyImmediate(root);
                Physics.simulationMode = previous;
                if (Directory.Exists(directory))
                {
                    Directory.Delete(directory, true);
                }
            }
        }

        [UnityTest]
        public IEnumerator AFreeBoxHitReadsItsOwnMomentumChangeInTheLoggerTotal()
        {
            foreach ((float mass, float speed) in new[] { (0.5f, 0.1f), (0.5f, 0.3f), (2f, 1f), (8f, 1.8f) })
            {
                double total = FreeBoxHit(mass, speed, out double jTrue, out double peak);
                TestContext.WriteLine(
                    "CLASSD m=" + mass + " v=" + speed + " J_true=" + jTrue + " logged_total=" + total +
                    " ratio=" + (total / jTrue) + " peak=" + peak);
                Assert.Greater(jTrue, 0.5 * mass * speed, "the box lost its momentum in the wall");
                Assert.That(total / jTrue, Is.InRange(0.9, 1.1), "m=" + mass + " v=" + speed);
                Assert.That(peak, Is.InRange(0.3 * jTrue, 1.0001 * total));
            }
            yield return null;
        }

        [UnityTest]
        public IEnumerator ABoxDroppedOntoATableHasANonzeroPeakImpulseOverItsLife()
        {
            // 0.5 m above the top: it lands at about 3 m/s (a 3 N s change of momentum for 1 kg).
            string[] lines = LifeRows(0.6f, 240, -1);
            JsonValue closing = FirstRow(lines, "persist", "box");
            Assert.IsNotNull(closing, "the contact is still open at the episode end: one closing row");
            Assert.IsTrue(closing.TryGet("at_episode_end", out JsonValue flag));
            Assert.IsTrue(flag.AsBool);
            Assert.IsTrue(closing.TryGet("impulse_peak_ns", out JsonValue peak));
            Assert.IsTrue(closing.TryGet("impulse_total_ns", out JsonValue sum));
            Assert.Greater(peak.AsDouble, 0.5, "the landing is a real impulse");
            Assert.GreaterOrEqual(sum.AsDouble, peak.AsDouble);
            // The landing impulse (about m v) plus the weight over the rest of the run.
            Assert.Greater(sum.AsDouble, 3.0 * 0.8);
            JsonValue begin = FirstRow(lines, "begin", "box");
            Assert.IsNotNull(begin);
            // A fast impact (3 m/s covers 0.015 m per 5 ms step, more than the 0.01 m contact offset)
            // is created already loaded: its begin row carries the impulse.
            Assert.IsTrue(begin.TryGet("impulse", out JsonValue beginImpulse));
            Assert.IsTrue(begin.TryGet("t", out JsonValue beginT));
            Assert.IsTrue(closing.TryGet("first_impulse_t", out JsonValue firstImpulseT));
            TestContext.WriteLine(
                "DEC82 fast begin t=" + beginT.AsDouble + " begin impulse=" + beginImpulse.AsDouble +
                " first_impulse_t=" + firstImpulseT.AsDouble + " peak=" + peak.AsDouble +
                " total=" + sum.AsDouble);
            Assert.Greater(beginImpulse.AsDouble, 0.5, "a fast impact reads its impulse on the begin row");
            yield return null;
        }

        [UnityTest]
        public IEnumerator ASlowSetDownBeginsWithZeroImpulseAndLoadsInALaterStep()
        {
            // Why a begin row can read 0 (DEC-82): a body set down slowly (0.8 m/s covers 0.004 m per
            // step, inside the 0.01 m contact offset) is paired while still apart, as a speculative
            // contact the solver has not loaded. The impulse arrives in a later step.
            string[] lines = LifeRows(0.13f, 160, -1);
            JsonValue begin = FirstRow(lines, "begin", "box");
            JsonValue closing = FirstRow(lines, "persist", "box");
            Assert.IsNotNull(begin);
            Assert.IsNotNull(closing);
            Assert.IsTrue(begin.TryGet("impulse", out JsonValue beginImpulse));
            Assert.IsTrue(begin.TryGet("t", out JsonValue beginT));
            Assert.IsTrue(closing.TryGet("first_impulse_t", out JsonValue firstImpulseT));
            TestContext.WriteLine(
                "DEC82 slow begin t=" + beginT.AsDouble + " begin impulse=" + beginImpulse.AsDouble +
                " first_impulse_t=" + firstImpulseT.AsDouble);
            Assert.AreEqual(0.0, beginImpulse.AsDouble, 1e-6, "a slow set-down reads 0 on its begin row");
            Assert.Greater(firstImpulseT.AsDouble, beginT.AsDouble, "the impulse comes in a later step");
            yield return null;
        }

        [UnityTest]
        public IEnumerator ARestingBoxReadsMassTimesGravityTimesTheStepPerStep()
        {
            // Resting on the pad from the first step; 1 kg, g = 9.81, dt = 0.005 s.
            string[] lines = LifeRows(0.1f, 80, -1);
            JsonValue closing = FirstRow(lines, "persist", "box");
            Assert.IsNotNull(closing);
            Assert.IsTrue(closing.TryGet("impulse_total_ns", out JsonValue sum));
            Assert.IsTrue(closing.TryGet("life_steps", out JsonValue steps));
            Assert.Greater(steps.AsDouble, 40.0);
            double perStep = sum.AsDouble / steps.AsDouble;
            TestContext.WriteLine("DEC82 resting per-step=" + perStep + " steps=" + steps.AsDouble);
            Assert.AreEqual(9.81 * 0.005, perStep, 9.81 * 0.005 * 0.15, "m g dt per physics step");
            yield return null;
        }

        [UnityTest]
        public IEnumerator AClosingRowCarriesTheFinalEpisodeTimeSoTheStreamStaysOrdered()
        {
            // The box rests for the whole run; the clock keeps running after its last callback would
            // have been, so the closing row's t must be the final time, not an earlier one.
            string[] lines = LifeRows(0.1f, 100, -1);
            double previous = double.NegativeInfinity;
            JsonValue closing = null;
            for (int line = 1; line < lines.Length; line++)
            {
                JsonValue row = JsonValue.Parse(lines[line]);
                Assert.IsTrue(row.TryGet("t", out JsonValue t));
                Assert.GreaterOrEqual(t.AsDouble, previous, "contacts.jsonl time never goes backwards");
                previous = t.AsDouble;
                if (row.TryGet("event", out JsonValue kind) && kind.AsString == "persist")
                {
                    closing = row;
                }
            }
            Assert.IsNotNull(closing);
            Assert.IsTrue(closing.TryGet("t", out JsonValue closeT));
            Assert.AreEqual(100 * 0.005, closeT.AsDouble, 1e-6, "the final episode time");
            yield return null;
        }

        [UnityTest]
        public IEnumerator ARestingBoxWithSleepThresholdZeroKeepsReportingForFiveSeconds()
        {
            // 1000 steps = 5 s. If the box fell asleep, Unity would stop sending Stay callbacks and the
            // life of the contact would end long before.
            string[] lines = LifeRows(0.1f, 1000, -1);
            JsonValue closing = FirstRow(lines, "persist", "box");
            Assert.IsNotNull(closing);
            Assert.IsTrue(closing.TryGet("life_steps", out JsonValue steps));
            Assert.IsTrue(closing.TryGet("impulse_total_ns", out JsonValue total));
            TestContext.WriteLine("SLEEP5S life_steps=" + steps.AsDouble + " total=" + total.AsDouble);
            Assert.Greater(steps.AsDouble, 950.0, "the resting box kept reporting for the whole run");
            yield return null;
        }

        [UnityTest]
        public IEnumerator ARestingBoxOnAKinematicSupportKeepsReportingForFiveSeconds()
        {
            string[] lines = LifeRows(0.1f, 1000, -1, kinematicSupport: true);
            JsonValue closing = FirstRow(lines, "persist", "box");
            int steps = -1;
            double total = 0.0;
            if (closing != null)
            {
                closing.TryGet("life_steps", out JsonValue stepsValue);
                closing.TryGet("impulse_total_ns", out JsonValue totalValue);
                steps = (int)stepsValue.AsDouble;
                total = totalValue.AsDouble;
            }
            TestContext.WriteLine("SLEEPKIN life_steps=" + steps + " total=" + total);
            Assert.Greater(steps, 950, "the box on a kinematic support kept reporting for the whole run");
            yield return null;
        }

        [UnityTest]
        public IEnumerator ARestingBoxWithModifiableContactsKeepsReportingForFiveSeconds()
        {
            Physics.ContactModifyEvent += Modify;
            string[] lines;
            try
            {
                lines = LifeRows(0.1f, 1000, -1, kinematicSupport: true, modifiable: true);
            }
            finally
            {
                Physics.ContactModifyEvent -= Modify;
            }
            JsonValue closing = FirstRow(lines, "persist", "box");
            int steps = -1;
            double total = 0.0;
            if (closing != null)
            {
                closing.TryGet("life_steps", out JsonValue stepsValue);
                closing.TryGet("impulse_total_ns", out JsonValue totalValue);
                steps = (int)stepsValue.AsDouble;
                total = totalValue.AsDouble;
            }
            TestContext.WriteLine("SLEEPMOD life_steps=" + steps + " total=" + total);
            Assert.Greater(steps, 950, "modifiable contacts: the box kept reporting");
            yield return null;
        }

        private static void Modify(
            PhysicsScene scene,
            Unity.Collections.NativeArray<ModifiableContactPair> pairs)
        {
        }

        [UnityTest]
        public IEnumerator AnEndRowCarriesThePeakAndSumOfItsLife()
        {
            string[] lines = LifeRows(0.6f, 240, 160);
            JsonValue end = FirstRow(lines, "end", "box");
            Assert.IsNotNull(end, "the pad leaves, the contact ends inside the episode");
            Assert.IsTrue(end.TryGet("impulse_peak_ns", out JsonValue peak));
            Assert.IsTrue(end.TryGet("impulse_total_ns", out JsonValue sum));
            Assert.IsTrue(end.TryGet("life_s", out JsonValue life));
            Assert.Greater(peak.AsDouble, 0.5);
            Assert.GreaterOrEqual(sum.AsDouble, peak.AsDouble);
            Assert.Greater(life.AsDouble, 0.0);
            Assert.IsNull(
                FirstRow(lines, "persist", "box"),
                "a contact that ended has no closing row");
            yield return null;
        }

        [UnityTest]
        public IEnumerator AContactThatBeginsAndEndsInThePreRollIsNotLogged()
        {
            string[] lines = PreRollRows(true);
            Assert.AreEqual(1, lines.Length, "only the header: nothing touched at t = 0");
            // The pre-roll file still holds the begin that ended inside the pre-roll.
            Assert.AreEqual(2, _lastPreRollFile.Length, "header and the dropped begin");
            Assert.IsTrue(JsonValue.Parse(_lastPreRollFile[1]).TryGet("t", out JsonValue t));
            Assert.Less(t.AsDouble, 0.0);
            yield return null;
        }
    }
}
