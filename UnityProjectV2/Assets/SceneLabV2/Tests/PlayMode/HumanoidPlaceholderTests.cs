// PlayMode smoke tests of the humanoid's placeholder body and reference driver (S3-B26).
//
// T9 in miniature, on the owned capsule rig until the avatar is admitted (OD-11): the swing envelope
// on straight walking and turns up to 90 degrees, a walk through a doorway sized by the plan's rule
// (max(1.0, 2 r_h + 0.10) m, 05 §4.2) with the limb clearance logged every step, and identical
// replays. Each test builds its own scene from template code; nothing here reads a fixture. Results
// are written to -sceneLabOut/humanoid_placeholder.json and labelled placeholder.

using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using NUnit.Framework;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Json;
using Unity.AI.Navigation;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.TestTools;

namespace SceneLab.V2.PlayModeTests
{
    public sealed class HumanoidPlaceholderTests
    {
        private const float StepS = 0.02f;
        private const int MaxSteps = 1500; // 30 s
        private static readonly Dictionary<string, JsonValue> Report = new Dictionary<string, JsonValue>();

        private readonly List<GameObject> _created = new List<GameObject>();

        [SetUp]
        public void SetUp()
        {
            Time.captureDeltaTime = StepS;
            Assert.AreEqual(StepS, Time.fixedDeltaTime, 1e-6f, "the template's fixed timestep");
        }

        [TearDown]
        public void TearDown()
        {
            foreach (var go in _created)
            {
                if (go != null)
                {
                    Object.DestroyImmediate(go);
                }
            }
            _created.Clear();
            NavMesh.RemoveAllNavMeshData();
            Time.captureDeltaTime = 0f;
            WriteReport();
        }

        private static int Layer(string name)
        {
            int layer = LayerMask.NameToLayer(name);
            Assert.GreaterOrEqual(layer, 0, $"the template has no layer {name}");
            return layer;
        }

        private GameObject Box(string name, Vector3 centre, Vector3 size, string layer)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Cube);
            go.name = name;
            go.transform.position = centre;
            go.transform.localScale = size;
            go.layer = Layer(layer);
            _created.Add(go);
            return go;
        }

        private NavMeshBuildSettings _baked;

        /// <summary>
        /// A NavMesh baked for the humanoid's agent type, the one in ProjectSettings/NavMeshAreas.asset. The
        /// settings are read back and checked: NavMesh.CreateSettings() hands out a copy of the defaults
        /// (radius 0.5 m, height 2 m), and the first doorway runs baked that for a 0.45 m body (S3-B26).
        /// </summary>
        private void Bake(GameObject root, out int agentTypeId)
        {
            agentTypeId = SceneLab.V2.Scene.NavBake.AgentTypeId(HumanoidBody.AgentTypeName);
            var surface = root.AddComponent<NavMeshSurface>();
            surface.agentTypeID = agentTypeId;
            surface.collectObjects = CollectObjects.All;
            surface.layerMask = (1 << Layer("Support")) | (1 << Layer("Shell"));
            surface.useGeometry = NavMeshCollectGeometry.PhysicsColliders;
            surface.overrideVoxelSize = true;
            surface.voxelSize = SceneLab.V2.Scene.NavBake.VoxelSizeM;
            _baked = surface.GetBuildSettings();
            Assert.AreEqual(HumanoidBody.NavigationRadiusM, _baked.agentRadius, 1e-4f, "the NavMesh is not baked for r_h");
            Assert.AreEqual(HumanoidBody.Height, _baked.agentHeight, 1e-4f, "the NavMesh is not baked for the figure's height");
            Assert.AreEqual(HumanoidBody.StepOffset, _baked.agentClimb, 1e-4f, "the NavMesh is not baked for the step height");
            surface.BuildNavMesh();
            Assert.IsNotNull(surface.navMeshData, "the NavMesh did not bake");
        }

        private GameObject Wall(string name, Vector3 centre, Vector3 size)
        {
            var wall = Box(name, centre, size, "Shell");
            var modifier = wall.AddComponent<NavMeshModifier>();
            modifier.overrideArea = true;
            modifier.area = 1;
            return wall;
        }

        private HumanoidDriver Spawn(Vector3 position, float yawDeg, IEnumerable<Vector3> route, int agentTypeId, float radius)
        {
            var go = new GameObject("robot:placeholder");
            _created.Add(go);
            go.transform.SetPositionAndRotation(position, Quaternion.Euler(0f, yawDeg, 0f));
            HumanoidBody.Build(go, Layer("Robot"), Layer("Limb"), null, 0f);
            var driver = go.AddComponent<HumanoidDriver>();
            driver.maxSpeed = 1.2f;
            driver.route.AddRange(route);
            driver.Configure(agentTypeId, radius);
            driver.Begin();
            return driver;
        }

        private sealed class Walk
        {
            public readonly SwingEnvelope Envelope = new SwingEnvelope();
            public float MinMargin = float.PositiveInfinity;
            public string MinMarginPair;
            public float MaxPenetration;
            public int Steps;
            public bool Arrived;
            public NavMeshPathStatus LastPathStatus;
            public Vector3 LastPosition;
            public readonly StringBuilder Trace = new StringBuilder();
            /// <summary>The colliders the controller reported touching (outside Support, Robot and Limb): a body that fits a door touches none.</summary>
            public readonly SortedSet<string> Contacts = new SortedSet<string>();
        }

        private static IEnumerator Run(HumanoidDriver driver, Walk walk, int allowedLayers)
        {
            var rig = driver.GetComponent<HumanoidRig>();
            for (walk.Steps = 0; walk.Steps < MaxSteps && !driver.Arrived; walk.Steps++)
            {
                yield return new WaitForFixedUpdate();
                Physics.SyncTransforms();
                walk.Envelope.Sample(driver.transform, rig, driver.YawRateDegPerS);
                float margin = SwingEnvelope.MinLimbMargin(rig, allowedLayers, 0.25f, out string pair);
                if (margin < walk.MinMargin)
                {
                    walk.MinMargin = margin;
                    walk.MinMarginPair = pair;
                }
                walk.MaxPenetration = Mathf.Max(walk.MaxPenetration,
                    SwingEnvelope.LimbClearance(rig, allowedLayers, 0f, null));
                foreach (var contact in driver.StepContacts)
                {
                    walk.Contacts.Add(contact.name);
                }
                var p = driver.transform.position;
                walk.Trace.Append(p.x.ToString("R")).Append(',').Append(p.z.ToString("R")).Append(',')
                    .Append(driver.transform.eulerAngles.y.ToString("R")).Append(';');
            }
            walk.Arrived = driver.Arrived;
            walk.LastPathStatus = driver.PathStatus;
            walk.LastPosition = driver.transform.position;
        }

        private int AllowedLayers => (1 << Layer("Support")) | (1 << Layer("Robot")) | (1 << Layer("Limb"));

        [Test]
        public void Placeholder_HandsHangOutsideTheShoulders()
        {
            var go = new GameObject("robot:rest");
            _created.Add(go);
            var rig = HumanoidBody.Build(go, Layer("Robot"), Layer("Limb"), null, 0f);
            rig.Pose(0f, 0f, 0f);
            float reach = SwingEnvelope.LateralReach(go.transform, rig);
            Assert.Greater(reach, HumanoidBody.ShoulderHalfWidth, "the arms must hang outside the shoulders");
            Assert.Less(reach, HumanoidBody.NavigationRadiusM, "the resting reach must fit inside r_h");
        }

        [UnityTest]
        public IEnumerator Placeholder_SwingEnvelope_StraightAndTurnsUpTo90Deg()
        {
            var root = new GameObject("scene:open");
            _created.Add(root);
            Box("floor", new Vector3(0f, -0.05f, 0f), new Vector3(30f, 0.1f, 30f), "Support").transform.SetParent(root.transform, true);
            Bake(root, out int agentType);
            // 6 m straight along +z, a 45 degree turn, then a 90 degree turn.
            var route = new[] { new Vector3(0f, 0f, 6f), new Vector3(3f, 0f, 9f), new Vector3(6f, 0f, 6f) };
            var driver = Spawn(new Vector3(0f, 0f, -6f), 0f, route, agentType, HumanoidBody.NavigationRadiusM);
            var walk = new Walk();
            yield return Run(driver, walk, AllowedLayers);
            Assert.IsTrue(walk.Arrived, $"the placeholder did not arrive in 30 s ({walk.Steps} steps)");
            Assert.Greater(walk.Envelope.StraightSamples, 0);
            Assert.Greater(walk.Envelope.TurningSamples, 0, "no step counted as a turn");
            Assert.GreaterOrEqual(walk.Envelope.TurningM, walk.Envelope.StraightM, "turns must not narrow the envelope");
            Assert.LessOrEqual(walk.Envelope.NavigationRadiusM, HumanoidBody.NavigationRadiusM + 1e-3f,
                "the placeholder's measured r_h exceeds the template's navigation radius");
            Report["envelope"] = JsonValue.NewObject()
                .Set("label", "placeholder capsule rig, procedural walk (not the admitted avatar)")
                .Set("straight_m", Round(walk.Envelope.StraightM))
                .Set("turning_m", Round(walk.Envelope.TurningM))
                .Set("envelope_m", Round(walk.Envelope.EnvelopeM))
                .Set("r_h_m", Round(walk.Envelope.NavigationRadiusM))
                .Set("template_navigation_radius_m", Round(HumanoidBody.NavigationRadiusM))
                .Set("straight_samples", (long)walk.Envelope.StraightSamples)
                .Set("turning_samples", (long)walk.Envelope.TurningSamples)
                .Set("steps", (long)walk.Steps)
                .Set("distance_m", Round(driver.DistanceWalked));
        }

        private IEnumerator Doorway(Walk walk, float thresholdHeight = 0f)
        {
            float rh = HumanoidBody.NavigationRadiusM;
            float door = Mathf.Max(1.0f, 2f * rh + 0.10f);
            var root = new GameObject("scene:doorway");
            _created.Add(root);
            Box("floor", new Vector3(4f, -0.05f, 2f), new Vector3(8f, 0.1f, 4f), "Support").transform.SetParent(root.transform, true);
            // Two 4 x 4 m rooms; the shared wall at x = 4 has the door centred at z = 2.
            float jamb = 0.5f * (4f - door);
            Wall("wall:south", new Vector3(4f, 1.3f, -0.05f), new Vector3(8.2f, 2.6f, 0.1f)).transform.SetParent(root.transform, true);
            Wall("wall:north", new Vector3(4f, 1.3f, 4.05f), new Vector3(8.2f, 2.6f, 0.1f)).transform.SetParent(root.transform, true);
            Wall("wall:west", new Vector3(-0.05f, 1.3f, 2f), new Vector3(0.1f, 2.6f, 4f)).transform.SetParent(root.transform, true);
            Wall("wall:east", new Vector3(8.05f, 1.3f, 2f), new Vector3(0.1f, 2.6f, 4f)).transform.SetParent(root.transform, true);
            Wall("wall:jamb_south", new Vector3(4f, 1.3f, 0.5f * jamb), new Vector3(0.02f, 2.6f, jamb)).transform.SetParent(root.transform, true);
            Wall("wall:jamb_north", new Vector3(4f, 1.3f, 4f - 0.5f * jamb), new Vector3(0.02f, 2.6f, jamb)).transform.SetParent(root.transform, true);
            Wall("wall:lintel", new Vector3(4f, 2.35f, 2f), new Vector3(0.02f, 0.5f, door)).transform.SetParent(root.transform, true);
            if (thresholdHeight > 0f)
            {
                // The draft apartment's threshold under its door: the controller's root stands higher while it is on it, and so does the top of its step-up probe.
                Box("threshold", new Vector3(4f, 0.5f * thresholdHeight, 2f), new Vector3(0.1f, thresholdHeight, door), "Support").transform.SetParent(root.transform, true);
            }
            Bake(root, out int agentType);
            // From the west room's south-west corner area to the east room's north-east: two turns.
            var driver = Spawn(new Vector3(1.5f, 0f, 1.0f), 0f, new[] { new Vector3(6.5f, 0f, 3.0f) }, agentType, rh);
            yield return Run(driver, walk, AllowedLayers);
        }

        [UnityTest]
        public IEnumerator Placeholder_WalksThroughADoorwaySizedByTheRule()
        {
            var walk = new Walk();
            yield return Doorway(walk);
            Assert.IsTrue(walk.Arrived, $"the placeholder did not pass the doorway in 30 s ({walk.Steps} steps, last path {walk.LastPathStatus}, at {walk.LastPosition})");
            Assert.LessOrEqual(walk.MaxPenetration, 0.01f, "a limb penetrated a wall or jamb (DM2b)");
            // The controller's step-up probe reaches Height + SkinWidth + StepOffset: it must stay under the lintel of a 2.1 m door (2.10 m), or every humanoid through every door is reported as a contact (DM2a).
            Assert.IsEmpty(walk.Contacts, $"the controller reported touching {string.Join(", ", walk.Contacts)} (its step-up probe reaches {0.05f + HumanoidBody.Height + HumanoidBody.SkinWidth + HumanoidBody.StepOffset:0.00} m on a 3 cm threshold; the lintel's underside is at 2.10 m)");
            Report["doorway"] = JsonValue.NewObject()
                .Set("label", "placeholder capsule rig, procedural walk (not the admitted avatar)")
                .Set("door_width_m", Round(Mathf.Max(1.0f, 2f * HumanoidBody.NavigationRadiusM + 0.10f)))
                .Set("r_h_m", Round(HumanoidBody.NavigationRadiusM))
                .Set("bake_agent_radius_m", Round(_baked.agentRadius))
                .Set("bake_agent_height_m", Round(_baked.agentHeight))
                .Set("bake_voxel_size_m", Round(_baked.voxelSize))
                .Set("min_limb_margin_m", float.IsInfinity(walk.MinMargin) ? JsonValue.Null : JsonValue.From(Round(walk.MinMargin)))
                .Set("min_limb_margin_pair", walk.MinMarginPair)
                .Set("margin_ok_0_05", walk.MinMargin >= SwingEnvelope.ClearanceMarginM)
                .Set("max_limb_penetration_m", Round(walk.MaxPenetration))
                .Set("steps", (long)walk.Steps);
        }

        [UnityTest]
        public IEnumerator Placeholder_PassesAThresholdedDoorUnderA2p1mLintel_WithoutAContact()
        {
            var walk = new Walk();
            yield return Doorway(walk, 0.03f);
            Assert.IsTrue(walk.Arrived, $"the humanoid did not pass a thresholded doorway in 30 s ({walk.Steps} steps, last path {walk.LastPathStatus}, at {walk.LastPosition})");
            Assert.IsEmpty(walk.Contacts, $"the controller reported touching {string.Join(", ", walk.Contacts)} on a 3 cm threshold under a 2.1 m lintel (the probe's top is {0.05f + HumanoidBody.Height + HumanoidBody.SkinWidth + HumanoidBody.StepOffset:0.00} m)");
            Assert.LessOrEqual(walk.MaxPenetration, 0.01f, "a limb penetrated a wall or jamb (DM2b)");
        }

        [UnityTest]
        public IEnumerator Placeholder_ClimbsAThresholdACurbAndARamp_WithoutAContactOrADetour()
        {
            var root = new GameObject("scene:steps");
            _created.Add(root);
            Box("floor", new Vector3(5f, -0.05f, 2f), new Vector3(10f, 0.1f, 4f), "Support").transform.SetParent(root.transform, true);
            // A 3 cm threshold across the way at x = 3 (the draft apartment's) and a 5 cm curb at x = 6 (the yard's), both wider than the route.
            Box("step:threshold_3cm", new Vector3(3f, 0.015f, 2f), new Vector3(0.1f, 0.03f, 4f), "Support").transform.SetParent(root.transform, true);
            Box("step:curb_5cm", new Vector3(6f, 0.025f, 2f), new Vector3(0.1f, 0.05f, 4f), "Support").transform.SetParent(root.transform, true);
            // A 15 degree ramp (the template's feature wedge: 2.4 m of run, 2 m wide, rising along +x) and a goal on it, at the slope's height there.
            var ramp = new GameObject("ramp:15deg");
            ramp.transform.SetPositionAndRotation(new Vector3(8.0f, 0f, 2.0f), Quaternion.Euler(0f, 90f, 0f));
            var rampMesh = SceneLab.V2.Scene.FeatureMeshes.Ramp("ramp15", 2.0f, 2.4f, 15f);
            ramp.AddComponent<MeshFilter>().sharedMesh = rampMesh;
            var rampCollider = ramp.AddComponent<MeshCollider>();
            rampCollider.sharedMesh = rampMesh;
            rampCollider.convex = true;
            ramp.layer = Layer("Support");
            ramp.transform.SetParent(root.transform, true);
            float goalHeight = (8.6f - 6.8f) * Mathf.Tan(15f * Mathf.Deg2Rad);
            Bake(root, out int agentType);
            var driver = Spawn(new Vector3(1.0f, 0f, 2.0f), 90f, new[] { new Vector3(8.6f, goalHeight, 2.0f) }, agentType, HumanoidBody.NavigationRadiusM);
            var walk = new Walk();
            yield return Run(driver, walk, AllowedLayers);
            Assert.IsTrue(walk.Arrived, $"the humanoid did not cross a 3 cm threshold, a 5 cm curb and a 15 degree ramp in 30 s ({walk.Steps} steps, last path {walk.LastPathStatus}, at {walk.LastPosition})");
            Assert.IsEmpty(walk.Contacts, $"the controller reported touching {string.Join(", ", walk.Contacts)}");
            Assert.Less(driver.DistanceWalked, 7.6f + 0.6f, "the humanoid took a detour around a step");
            // The probe's top on the 3 cm threshold (root at 0.05 m) must stay under the lintel of a 2.1 m door (2.10 m).
            Assert.Less(0.05f + HumanoidBody.Height + HumanoidBody.SkinWidth + HumanoidBody.StepOffset, 2.10f);
            Assert.GreaterOrEqual(HumanoidBody.StepOffset, 0.05f, "the step offset must clear the curb");
        }

        [UnityTest]
        public IEnumerator Placeholder_ReplaysAreIdentical()
        {
            var first = new Walk();
            yield return Doorway(first);
            TearDown();
            SetUp();
            var second = new Walk();
            yield return Doorway(second);
            Assert.IsTrue(first.Arrived && second.Arrived, "a replay that never arrives proves nothing");
            Assert.AreEqual(first.Steps, second.Steps, "the replays took different numbers of steps");
            Assert.AreEqual(first.Trace.ToString(), second.Trace.ToString(), "the replays' root traces differ");
            Report["replays"] = JsonValue.NewObject()
                .Set("identical", true)
                .Set("steps", (long)first.Steps)
                .Set("trace_sha256", Sha256(first.Trace.ToString()));
        }

        private static double Round(float value)
        {
            double rounded = System.Math.Round((double)value, 6);
            return rounded == 0.0 ? 0.0 : rounded;
        }

        private static string Sha256(string text)
        {
            using (var sha = System.Security.Cryptography.SHA256.Create())
            {
                var digest = sha.ComputeHash(Encoding.UTF8.GetBytes(text));
                var builder = new StringBuilder();
                foreach (byte b in digest)
                {
                    builder.Append(b.ToString("x2"));
                }
                return builder.ToString();
            }
        }

        private static void WriteReport()
        {
            string outDir = null;
            var args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == "-sceneLabOut")
                {
                    outDir = args[i + 1];
                }
            }
            if (string.IsNullOrEmpty(outDir) || Report.Count == 0)
            {
                return;
            }
            var json = JsonValue.NewObject().Set("schema_version", "1.0").Set("item", "S3-B26");
            foreach (var entry in Report)
            {
                json.Set(entry.Key, entry.Value);
            }
            Directory.CreateDirectory(outDir);
            File.WriteAllText(Path.Combine(outDir, "humanoid_placeholder.json"), json.ToPrettyString(), new UTF8Encoding(false));
        }
    }
}
