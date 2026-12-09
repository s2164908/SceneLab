// Why the Jackal does not slip at wheel friction 0.1 on a 10 degree ramp (S3-B25 diagnostic, 22 Oct; for the operator's G2b reserve choice).
//
// Yard reserve RR6 (wheel friction 0.1 on a 10 degree ramp, tan 10 = 0.18 > 0.1) was detected on 0 of 3 perturbed seeds: the Jackal climbed at 0.66 to
// 0.68 m/s and held at its goal on the slope. D10b (0.1 on 15 degrees, tan 15 = 0.27) was caught by arrival only, the Jackal creeping up at 0.12 to 0.15 m/s.
// Under Coulomb friction neither can happen: holding still needs mu >= tan(theta), and a steady climb needs a traction of m g sin(theta), more than
// mu m g cos(theta). This measures the builder's own Jackal (JackalAssembler: the wheel material on Minimum, the reference yard's payload of 2 kg at 0.15 m
// and its 0.7 m/s) on the template's surface material (TemplatePhysics.Floor(), 0.8 on Minimum, Support layer):
//   readback  the material of every collider of the robot, the ramp and the ground, the project's friction type and solver, and the friction PhysX itself
//             puts on each contact (Physics.ContactModifyEvent: static and dynamic friction, normal, separation), with the contacts per pair, on a follower
//             run up a 10 degree ramp at 0.1;
//   follower  the reference follower (JackalDriver on a NavMesh baked as the tests bake it) up a D10b-style ramp (FeatureMeshes.Ramp, 1.4 m wide, 2.4 m of
//             run, the goal 0.5 m below the top edge) at 8, 10, 12, 14, 16 and 20 degrees with wheel friction 0.1, 10 degrees at 0.05 and at 0, controls at
//             1.0 (10 and 15 degrees); what a telemetry speed gate would see (the chassis's planar speed per step, as EpisodeRunner writes speed_m_s) next to
//             the commanded and the wheel-rim speeds;
//   incline   an endless tilted plane (no ramp foot, no top edge): a static hold with the wheels commanded still (4 to 14 degrees) and a driven climb at
//             0.7 m/s (8 to 20 degrees), with each contact's impulse split into the part along its normal and the rest (TractionContactProbe), and the
//             traction the chassis's motion requires (the total mass times its acceleration along the slope plus g sin(theta));
// each once with plain patch friction (the project's setting until DEC-47, 23 Oct) and once with improved patch friction (the project's setting since),
// forced at runtime, on fresh materials in case the flag is read when a material is created. Two variants separate the wheel's shape from the solver: a sphere of the wheel's radius in place of the baked convex
// 30-sided cylinder (one contact point instead of a line), and 20 solver iterations in place of the template's 150. A fourth part (curve) leaves the setting as
// the project loaded it and maps holds and climbs over 2 to 20 degrees and wheel frictions 0.05 to 0.5 (jackal-traction-r2). Nothing asserts a result except that every
// run was measured: the numbers go to -sceneLabOut/jackal_traction.json and the follower traces to jackal_traction_follower_*.csv. No fixture is read.

using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using NUnit.Framework;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using Unity.AI.Navigation;
using Unity.Collections;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.TestTools;

namespace SceneLab.V2.DiagnosticTests
{
    public sealed class JackalTractionTests
    {
        private const float StepS = 0.02f;
        private const float Gravity = 9.81f;
        private const float PayloadKg = 2f;
        private const float PayloadComM = 0.15f;
        private const float SpeedLimitMS = 0.7f; // the reference yard's max_speed_m_s
        private const float RampWidthM = 1.4f;
        private const float RampRunM = 2.4f;
        private const float RampFootZ = 3.0f;
        private const float GoalBelowTopM = 0.5f;
        private const int FollowerSteps = 1000;
        private const int HoldSettleSteps = 50;
        private const int HoldSteps = 200;
        private const int ClimbSettleSteps = 25;
        private const int ClimbSteps = 300;
        private const int ClimbWindowSteps = 100; // the steady window: the climb's last 2 s
        private static readonly Dictionary<string, JsonValue> Report = new Dictionary<string, JsonValue>();
        private readonly List<GameObject> _created = new List<GameObject>();
        private bool _improvedBefore;

        [SetUp]
        public void SetUp()
        {
            Time.captureDeltaTime = StepS;
            _improvedBefore = Physics.improvedPatchFriction;
        }

        [TearDown]
        public void TearDown()
        {
            Clear();
            Physics.improvedPatchFriction = _improvedBefore;
            Time.captureDeltaTime = 0f;
            WriteReport();
        }

        private void Clear()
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
        }

        private static int Layer(string name)
        {
            int layer = LayerMask.NameToLayer(name);
            Assert.GreaterOrEqual(layer, 0, name);
            return layer;
        }

        private static double R(float value, int digits = 4) => System.Math.Round(value, digits);

        /// <summary>A forced mode (true: improved patch friction, false: patch friction), or null: the project's own setting, untouched.</summary>
        private static string Mode(bool? improved) => improved == null
            ? (Physics.improvedPatchFriction ? "project_improved_patch" : "project_patch")
            : improved.Value ? "improved_patch" : "patch_friction";

        /// <summary>
        /// The template's surface material (TemplatePhysics.Floor()'s coefficients and combine modes), made fresh after the mode is set, in case the
        /// engine reads the patch friction setting when a material is created. jackal-traction-r1 used the cached Floor() for its "template" rows.
        /// </summary>
        private static PhysicsMaterial Surface(bool? improved)
        {
            return TemplatePhysics.Make("template_floor_fresh", TemplatePhysics.FloorFriction, TemplatePhysics.FloorFriction, TemplatePhysics.FloorBounciness);
        }

        private static void SetMode(bool? improved)
        {
            if (improved != null)
            {
                Physics.improvedPatchFriction = improved.Value;
            }
        }

        // ---- scenes ---------------------------------------------------------------------------------

        private GameObject Ground(Transform parent, Vector3 centre, Vector3 size, Quaternion rotation, PhysicsMaterial surface)
        {
            var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ground.name = "ground";
            ground.transform.SetParent(parent, false);
            ground.transform.SetPositionAndRotation(centre, rotation);
            ground.transform.localScale = size;
            ground.GetComponent<Collider>().sharedMaterial = surface;
            ground.layer = Layer("Support");
            return ground;
        }

        /// <summary>Flat ground and a D10b-style ramp rising along +z from z = RampFootZ, with a NavMesh baked for the Jackal.</summary>
        private GameObject RampScene(float slopeDeg, PhysicsMaterial surface, out Collider rampCollider, out Collider groundCollider)
        {
            var root = new GameObject("scene:ramp");
            _created.Add(root);
            groundCollider = Ground(root.transform, new Vector3(0f, -0.5f, 4f), new Vector3(6f, 1f, 16f), Quaternion.identity, surface).GetComponent<Collider>();
            var feature = new GameObject("ramp");
            feature.transform.SetParent(root.transform, false);
            feature.transform.position = new Vector3(0f, 0f, RampFootZ + 0.5f * RampRunM);
            Mesh mesh = FeatureMeshes.Ramp("ramp", RampWidthM, RampRunM, slopeDeg);
            feature.AddComponent<MeshFilter>().sharedMesh = mesh;
            feature.AddComponent<MeshRenderer>();
            var collider = feature.AddComponent<MeshCollider>();
            collider.sharedMesh = mesh;
            collider.convex = true;
            collider.sharedMaterial = surface;
            feature.layer = Layer("Support");
            rampCollider = collider;
            var navSurface = root.AddComponent<NavMeshSurface>();
            navSurface.agentTypeID = NavBake.AgentTypeId(JackalBody.AgentTypeName);
            navSurface.collectObjects = CollectObjects.Children;
            navSurface.layerMask = 1 << Layer("Support");
            navSurface.useGeometry = NavMeshCollectGeometry.PhysicsColliders;
            navSurface.overrideVoxelSize = true;
            navSurface.voxelSize = NavBake.VoxelSizeM;
            navSurface.BuildNavMesh();
            Assert.IsNotNull(navSurface.navMeshData, "the NavMesh did not bake");
            return root;
        }

        private static Quaternion Tilt(float slopeDeg) => Quaternion.Euler(-slopeDeg, 0f, 0f);

        /// <summary>A 6 m wide plane of the given length tilted so that +z rises at the slope, its top surface through the origin.</summary>
        private Collider InclineScene(float slopeDeg, PhysicsMaterial surface, float lengthM = 40f)
        {
            var root = new GameObject("scene:incline");
            _created.Add(root);
            Quaternion tilt = Tilt(slopeDeg);
            return Ground(root.transform, tilt * new Vector3(0f, -0.5f, 0f), new Vector3(6f, 1f, lengthM), tilt, surface).GetComponent<Collider>();
        }

        private JackalDriver Spawn(Vector3 position, Quaternion rotation, float wheelMu, List<Vector3> route)
        {
            GameObject prefab = null;
#if UNITY_EDITOR
            prefab = UnityEditor.AssetDatabase.LoadAssetAtPath<GameObject>(JackalBody.PrefabPath);
#endif
            Assert.IsNotNull(prefab, JackalBody.PrefabPath);
            var holder = new GameObject("robot:jackal_traction");
            holder.transform.SetPositionAndRotation(position, rotation);
            _created.Add(holder);
            var options = new JackalAssembler.Options
            {
                WheelFriction = wheelMu,
                MaxSpeedMS = SpeedLimitMS,
                PayloadMassKg = PayloadKg,
                PayloadComHeightM = PayloadComM,
                AgentTypeId = NavBake.AgentTypeId(JackalBody.AgentTypeName),
                RobotLayer = Layer("Robot"),
            };
            options.Route.AddRange(route);
            var driver = JackalAssembler.Assemble(holder, prefab, options);
            Physics.SyncTransforms();
            return driver;
        }

        /// <summary>Replaces each wheel's baked collider (a convex 30-sided cylinder) by a sphere of the wheel's radius with the same material.</summary>
        private static void SphereWheels(JackalDrive drive)
        {
            foreach (var wheel in drive.wheels)
            {
                PhysicsMaterial material = null;
                foreach (var collider in wheel.GetComponentsInChildren<Collider>(true))
                {
                    material = collider.sharedMaterial;
                    collider.enabled = false;
                }
                var sphere = wheel.gameObject.AddComponent<SphereCollider>();
                sphere.radius = JackalBody.WheelRadiusM / Mathf.Max(1e-6f, wheel.transform.lossyScale.x);
                sphere.sharedMaterial = material;
            }
            Physics.SyncTransforms();
        }

        private static float TotalMass(JackalDrive drive)
        {
            float total = 0f;
            foreach (var body in drive.chassis.GetComponentsInChildren<ArticulationBody>(true))
            {
                total += body.mass;
            }
            return total;
        }

        /// <summary>The forward speed the drives are commanded to (m/s), from the wheels' target velocities.</summary>
        private static float Commanded(JackalDrive drive)
        {
            float sum = 0f;
            for (int i = 0; i < 4; i++)
            {
                sum += drive.wheels[i].xDrive.targetVelocity / JackalDrive.TargetVelocityPerRadS * drive.WheelSign(i);
            }
            return 0.25f * sum * JackalBody.WheelRadiusM;
        }

        /// <summary>The wheels' mean forward rim speed (m/s), from their joint velocities.</summary>
        private static float Rim(JackalDrive drive)
        {
            float sum = 0f;
            for (int i = 0; i < 4; i++)
            {
                sum += drive.WheelJointVelocity(i) * drive.WheelSign(i);
            }
            return 0.25f * sum * JackalBody.WheelRadiusM;
        }

        private static int Grounded(JackalDrive drive)
        {
            int grounded = 0;
            foreach (var contact in drive.contacts)
            {
                grounded += contact.Consume() ? 1 : 0;
            }
            return grounded;
        }

        private static JsonValue MaterialOf(Collider collider)
        {
            var material = collider.sharedMaterial;
            var row = JsonValue.NewObject()
                .Set("collider", collider.name)
                .Set("owner", collider.attachedArticulationBody != null ? collider.attachedArticulationBody.name : collider.transform.root.name)
                .Set("type", collider.GetType().Name)
                .Set("enabled", collider.enabled);
            if (collider is MeshCollider mesh)
            {
                row.Set("convex", mesh.convex).Set("mesh_vertices", mesh.sharedMesh != null ? (long)mesh.sharedMesh.vertexCount : 0L);
            }
            if (material == null)
            {
                return row.Set("material", JsonValue.Null);
            }
            return row.Set("material", JsonValue.NewObject()
                .Set("name", material.name)
                .Set("static_friction", (double)material.staticFriction)
                .Set("dynamic_friction", (double)material.dynamicFriction)
                .Set("friction_combine", material.frictionCombine.ToString())
                .Set("bounciness", (double)material.bounciness)
                .Set("bounce_combine", material.bounceCombine.ToString()));
        }

        // ---- the contact readback (Physics.ContactModifyEvent) ------------------------------------------

        private sealed class ContactStats
        {
            public long Pairs;
            public long Contacts;
            public float MinStatic = float.PositiveInfinity;
            public float MaxStatic = float.NegativeInfinity;
            public float MinDynamic = float.PositiveInfinity;
            public float MaxDynamic = float.NegativeInfinity;
            public float MinSeparation = float.PositiveInfinity;
            public float MaxSeparation = float.NegativeInfinity;
            public readonly SortedDictionary<int, long> PerPair = new SortedDictionary<int, long>();
            public Vector3 NormalSum;
        }

        private static readonly object ModifyLock = new object();
        private static readonly Dictionary<int, string> ModifyNames = new Dictionary<int, string>();
        private static readonly SortedDictionary<string, ContactStats> ModifyStats = new SortedDictionary<string, ContactStats>(System.StringComparer.Ordinal);

        private static void OnContactModify(PhysicsScene scene, NativeArray<ModifiableContactPair> pairs)
        {
            lock (ModifyLock)
            {
                foreach (var pair in pairs)
                {
                    if (!ModifyNames.TryGetValue(pair.colliderInstanceID, out string a))
                    {
                        a = "other";
                    }
                    if (!ModifyNames.TryGetValue(pair.otherColliderInstanceID, out string b))
                    {
                        b = "other";
                    }
                    string key = string.CompareOrdinal(a, b) <= 0 ? a + " | " + b : b + " | " + a;
                    if (!ModifyStats.TryGetValue(key, out var stats))
                    {
                        stats = new ContactStats();
                        ModifyStats[key] = stats;
                    }
                    stats.Pairs++;
                    stats.PerPair.TryGetValue(pair.contactCount, out long seen);
                    stats.PerPair[pair.contactCount] = seen + 1;
                    for (int i = 0; i < pair.contactCount; i++)
                    {
                        float sf = pair.GetStaticFriction(i);
                        float df = pair.GetDynamicFriction(i);
                        float separation = pair.GetSeparation(i);
                        Vector3 normal = pair.GetNormal(i);
                        stats.Contacts++;
                        stats.MinStatic = Mathf.Min(stats.MinStatic, sf);
                        stats.MaxStatic = Mathf.Max(stats.MaxStatic, sf);
                        stats.MinDynamic = Mathf.Min(stats.MinDynamic, df);
                        stats.MaxDynamic = Mathf.Max(stats.MaxDynamic, df);
                        stats.MinSeparation = Mathf.Min(stats.MinSeparation, separation);
                        stats.MaxSeparation = Mathf.Max(stats.MaxSeparation, separation);
                        stats.NormalSum += normal.y >= 0f ? normal : -normal;
                    }
                }
            }
        }

        [UnityTest, Timeout(900000)]
        public IEnumerator Traction_A_Readback()
        {
            SetMode(false);
            const float slope = 10f;
            var surface = Surface(false);
            RampScene(slope, surface, out var ramp, out var ground);
            float tan = Mathf.Tan(slope * Mathf.Deg2Rad);
            var goal = new Vector3(0f, (RampRunM - GoalBelowTopM) * tan, RampFootZ + RampRunM - GoalBelowTopM);
            var driver = Spawn(Vector3.zero, Quaternion.identity, 0.1f, new List<Vector3> { goal });
            var drive = driver.GetComponent<JackalDrive>();
            var colliders = JsonValue.NewArray();
            lock (ModifyLock)
            {
                ModifyNames.Clear();
                ModifyStats.Clear();
                ModifyNames[ramp.GetInstanceID()] = "ramp";
                ModifyNames[ground.GetInstanceID()] = "ground";
                foreach (var collider in drive.chassis.GetComponentsInChildren<Collider>(true))
                {
                    string owner = collider.attachedArticulationBody != null ? collider.attachedArticulationBody.name : "robot";
                    ModifyNames[collider.GetInstanceID()] = owner.Contains("wheel") ? "wheel" : "chassis:" + owner;
                    collider.hasModifiableContacts = true;
                    colliders.Add(MaterialOf(collider));
                }
            }
            Physics.ContactModifyEvent += OnContactModify;
            try
            {
                driver.Begin();
                for (int step = 0; step < FollowerSteps; step++)
                {
                    yield return new WaitForFixedUpdate();
                    Grounded(drive);
                }
            }
            finally
            {
                Physics.ContactModifyEvent -= OnContactModify;
            }
            var pairs = JsonValue.NewObject();
            lock (ModifyLock)
            {
                foreach (var entry in ModifyStats)
                {
                    var s = entry.Value;
                    var perPair = JsonValue.NewObject();
                    foreach (var count in s.PerPair)
                    {
                        perPair.Set(count.Key.ToString(CultureInfo.InvariantCulture), count.Value);
                    }
                    Vector3 n = s.Contacts > 0 ? s.NormalSum / s.Contacts : Vector3.zero;
                    pairs.Set(entry.Key, JsonValue.NewObject()
                        .Set("pair_reports", s.Pairs)
                        .Set("contacts", s.Contacts)
                        .Set("contacts_per_pair_histogram", perPair)
                        .Set("static_friction_min", R(s.MinStatic, 5))
                        .Set("static_friction_max", R(s.MaxStatic, 5))
                        .Set("dynamic_friction_min", R(s.MinDynamic, 5))
                        .Set("dynamic_friction_max", R(s.MaxDynamic, 5))
                        .Set("separation_min_m", R(s.MinSeparation, 5))
                        .Set("separation_max_m", R(s.MaxSeparation, 5))
                        .Set("mean_normal", JsonValue.NewArray().Add(JsonValue.From(R(n.x))).Add(JsonValue.From(R(n.y))).Add(JsonValue.From(R(n.z)))));
                }
            }
            string settings = "";
            string dynamicsPath = Path.Combine(Directory.GetCurrentDirectory(), "ProjectSettings", "DynamicsManager.asset");
            if (File.Exists(dynamicsPath))
            {
                foreach (string line in File.ReadAllLines(dynamicsPath))
                {
                    string t = line.Trim();
                    if (t.StartsWith("m_FrictionType") || t.StartsWith("m_SolverType") || t.StartsWith("m_ImprovedPatchFriction")
                        || t.StartsWith("m_EnableEnhancedDeterminism") || t.StartsWith("m_DefaultContactOffset") || t.StartsWith("m_BounceThreshold"))
                    {
                        settings += t + "; ";
                    }
                }
            }
            Report["readback"] = JsonValue.NewObject()
                .Set("run", "follower up a 10 degree D10b-style ramp, wheel friction 0.1, 20 s")
                .Set("improved_patch_friction", Physics.improvedPatchFriction)
                .Set("dynamics_manager", settings)
                .Set("default_solver_iterations", (long)Physics.defaultSolverIterations)
                .Set("default_solver_velocity_iterations", (long)Physics.defaultSolverVelocityIterations)
                .Set("default_contact_offset_m", (double)Physics.defaultContactOffset)
                .Set("chassis_solver_iterations", (long)drive.chassis.solverIterations)
                .Set("chassis_solver_velocity_iterations", (long)drive.chassis.solverVelocityIterations)
                .Set("wheel_joint_friction", (double)drive.wheels[0].jointFriction)
                .Set("wheel_drive_damping", (double)drive.wheels[0].xDrive.damping)
                .Set("wheel_drive_force_limit", (double)drive.wheels[0].xDrive.forceLimit)
                .Set("wheel_drive_stiffness", (double)drive.wheels[0].xDrive.stiffness)
                .Set("total_mass_kg", R(TotalMass(drive), 3))
                .Set("robot_colliders", colliders)
                .Set("ramp_collider", MaterialOf(ramp))
                .Set("ground_collider", MaterialOf(ground))
                .Set("end_z_m", R(drive.Position.z))
                .Set("arrived", driver.Arrived)
                .Set("physx_contacts_by_pair", pairs);
            Assert.Greater(ModifyStats.Count, 0, "no contact reached the modification callback");
        }

        // ---- the follower sweep -----------------------------------------------------------------------

        private sealed class FollowerCase
        {
            public float SlopeDeg;
            public float WheelMu;
        }

        private static readonly FollowerCase[] FollowerCases =
        {
            new FollowerCase { SlopeDeg = 8f, WheelMu = 0.1f },
            new FollowerCase { SlopeDeg = 10f, WheelMu = 0.1f },
            new FollowerCase { SlopeDeg = 12f, WheelMu = 0.1f },
            new FollowerCase { SlopeDeg = 14f, WheelMu = 0.1f },
            new FollowerCase { SlopeDeg = 16f, WheelMu = 0.1f },
            new FollowerCase { SlopeDeg = 20f, WheelMu = 0.1f },
            new FollowerCase { SlopeDeg = 10f, WheelMu = 0.05f },
            new FollowerCase { SlopeDeg = 10f, WheelMu = 0.0f },
            new FollowerCase { SlopeDeg = 10f, WheelMu = 1.0f },
            new FollowerCase { SlopeDeg = 15f, WheelMu = 1.0f },
        };

        private IEnumerator Follow(FollowerCase c, bool? improved, JsonValue rows)
        {
            SetMode(improved);
            RampScene(c.SlopeDeg, Surface(improved), out _, out _);
            float tan = Mathf.Tan(c.SlopeDeg * Mathf.Deg2Rad);
            float cos = Mathf.Cos(c.SlopeDeg * Mathf.Deg2Rad);
            var goal = new Vector3(0f, (RampRunM - GoalBelowTopM) * tan, RampFootZ + RampRunM - GoalBelowTopM);
            var driver = Spawn(Vector3.zero, Quaternion.identity, c.WheelMu, new List<Vector3> { goal });
            var drive = driver.GetComponent<JackalDrive>();
            driver.Begin();
            var csv = new StringBuilder("t_s,z_m,y_m,planar_speed_m_s,commanded_m_s,rim_m_s,grounded,arrived\n");
            Vector3 previous = drive.Position;
            float maxProgress = float.NegativeInfinity;
            float arrivalT = -1f;
            float gateArrivalT = -1f;
            int climbSteps = 0;
            float climbPlanar = 0f;
            float climbCommanded = 0f;
            float climbRim = 0f;
            int stuckRun = 0;
            int stuckLongest = 0;
            float minSpeedOnSlope = float.PositiveInfinity;
            var positions = new List<Vector3>();
            for (int step = 0; step < FollowerSteps; step++)
            {
                yield return new WaitForFixedUpdate();
                float t = (step + 1) * StepS;
                Vector3 p = drive.Position;
                Vector3 d = p - previous;
                d.y = 0f;
                previous = p;
                positions.Add(p);
                float planar = d.magnitude / StepS;
                float commanded = Commanded(drive);
                float rim = Rim(drive);
                int grounded = Grounded(drive);
                float progress = p.z - RampFootZ;
                maxProgress = Mathf.Max(maxProgress, progress);
                if (driver.Arrived && arrivalT < 0f)
                {
                    arrivalT = t;
                }
                float toGoal = new Vector2(p.x - goal.x, p.z - goal.z).magnitude;
                if (gateArrivalT < 0f && toGoal <= 0.25f)
                {
                    gateArrivalT = t;
                }
                // H.dyn_stuck's reading: planar speed below 0.05 m/s outside the goal radius of 0.25 m
                stuckRun = planar < 0.05f && toGoal > 0.25f ? stuckRun + 1 : 0;
                stuckLongest = Mathf.Max(stuckLongest, stuckRun);
                // the climb: the chassis on the slope (rear wheels past the foot), the drive commanding at least 60 percent of the limit
                if (progress > 0.3f && !driver.Arrived && commanded >= 0.6f * SpeedLimitMS && !driver.Rotating)
                {
                    climbSteps++;
                    climbPlanar += planar;
                    climbCommanded += commanded;
                    climbRim += rim;
                    minSpeedOnSlope = Mathf.Min(minSpeedOnSlope, planar);
                }
                if (step % 5 == 4)
                {
                    csv.Append(string.Format(CultureInfo.InvariantCulture, "{0:F2},{1:F4},{2:F4},{3:F4},{4:F4},{5:F4},{6},{7}\n",
                        t, p.z, p.y, planar, commanded, rim, grounded, driver.Arrived ? 1 : 0));
                }
            }
            Vector3 end = drive.Position;
            Vector3 twoSecondsBefore = positions[positions.Count - 101];
            float drift = (end.z - twoSecondsBefore.z) / 2f;
            float meanPlanar = climbSteps > 0 ? climbPlanar / climbSteps : 0f;
            float meanCommanded = climbSteps > 0 ? climbCommanded / climbSteps : 0f;
            float meanRim = climbSteps > 0 ? climbRim / climbSteps : 0f;
            string verdict = arrivalT >= 0f
                ? (end.z - RampFootZ < maxProgress - 0.05f ? "climbs, then slides back" : (Mathf.Abs(drift) < 0.005f ? "climbs and holds" : "climbs, drifts at the goal"))
                : (end.z - RampFootZ < maxProgress - 0.05f ? "stalls and slides back" : "does not arrive");
            rows.Add(JsonValue.NewObject()
                .Set("mode", Mode(improved))
                .Set("slope_deg", (double)c.SlopeDeg)
                .Set("tan_slope", R(Mathf.Tan(c.SlopeDeg * Mathf.Deg2Rad)))
                .Set("wheel_friction", (double)c.WheelMu)
                .Set("verdict", verdict)
                .Set("arrived", arrivalT >= 0f)
                .Set("arrival_t_s", arrivalT >= 0f ? JsonValue.From(R(arrivalT, 2)) : JsonValue.Null)
                .Set("gate_arrival_t_s", gateArrivalT >= 0f ? JsonValue.From(R(gateArrivalT, 2)) : JsonValue.Null)
                .Set("stuck_longest_s", R(stuckLongest * StepS, 2))
                .Set("max_progress_m", R(maxProgress))
                .Set("end_progress_m", R(end.z - RampFootZ))
                .Set("slide_back_m", R(maxProgress - (end.z - RampFootZ)))
                .Set("drift_last_2s_m_s", R(drift))
                .Set("climb_steps", (long)climbSteps)
                .Set("climb_planar_speed_m_s", R(meanPlanar))
                .Set("climb_along_slope_speed_m_s", R(meanPlanar / cos))
                .Set("climb_min_planar_speed_m_s", climbSteps > 0 ? JsonValue.From(R(minSpeedOnSlope)) : JsonValue.Null)
                .Set("climb_commanded_m_s", R(meanCommanded))
                .Set("climb_rim_m_s", R(meanRim))
                .Set("climb_slip", meanRim > 1e-3f ? JsonValue.From(R(1f - meanPlanar / cos / meanRim)) : JsonValue.Null));
            WriteTrace(string.Format(CultureInfo.InvariantCulture, "jackal_traction_follower_{0}_{1:F0}deg_mu{2:F2}.csv", Mode(improved), c.SlopeDeg, c.WheelMu), csv.ToString());
            Clear();
        }

        [UnityTest, Timeout(1800000)]
        public IEnumerator Traction_B_FollowerSweep()
        {
            var rows = JsonValue.NewArray();
            foreach (bool improved in new[] { false, true })
            {
                foreach (var c in FollowerCases)
                {
                    yield return Follow(c, improved, rows);
                }
            }
            SetMode(false);
            Report["follower"] = rows;
            Assert.AreEqual(2 * FollowerCases.Length, rows.Count);
        }

        // ---- the incline: static hold and driven climb ------------------------------------------------

        private sealed class InclineCase
        {
            public float SlopeDeg;
            public float WheelMu;
            public bool Sphere;
            public int Solver = JackalBody.SolverIterations;
            public bool Climb;
            public float PlaneLengthM = 40f;
            public float SpawnAlongM = -8f;
        }

        private static readonly InclineCase[] InclineCases =
        {
            new InclineCase { SlopeDeg = 4f, WheelMu = 0.1f },
            new InclineCase { SlopeDeg = 6f, WheelMu = 0.1f },
            new InclineCase { SlopeDeg = 8f, WheelMu = 0.1f },
            new InclineCase { SlopeDeg = 10f, WheelMu = 0.1f },
            new InclineCase { SlopeDeg = 12f, WheelMu = 0.1f },
            new InclineCase { SlopeDeg = 14f, WheelMu = 0.1f },
            new InclineCase { SlopeDeg = 4f, WheelMu = 0.0f },
            new InclineCase { SlopeDeg = 6f, WheelMu = 0.1f, Sphere = true },
            new InclineCase { SlopeDeg = 10f, WheelMu = 0.1f, Sphere = true },
            new InclineCase { SlopeDeg = 10f, WheelMu = 0.1f, Solver = 20 },
            new InclineCase { SlopeDeg = 8f, WheelMu = 0.1f, Climb = true },
            new InclineCase { SlopeDeg = 10f, WheelMu = 0.1f, Climb = true },
            new InclineCase { SlopeDeg = 12f, WheelMu = 0.1f, Climb = true },
            new InclineCase { SlopeDeg = 14f, WheelMu = 0.1f, Climb = true },
            new InclineCase { SlopeDeg = 16f, WheelMu = 0.1f, Climb = true },
            new InclineCase { SlopeDeg = 20f, WheelMu = 0.1f, Climb = true },
            new InclineCase { SlopeDeg = 10f, WheelMu = 0.0f, Climb = true },
            new InclineCase { SlopeDeg = 10f, WheelMu = 0.1f, Sphere = true, Climb = true },
            new InclineCase { SlopeDeg = 10f, WheelMu = 1.0f, Climb = true },
        };

        private IEnumerator Incline(InclineCase c, bool? improved, JsonValue rows)
        {
            SetMode(improved);
            var plane = InclineScene(c.SlopeDeg, Surface(improved), c.PlaneLengthM);
            Quaternion tilt = Tilt(c.SlopeDeg);
            Vector3 up = tilt * Vector3.forward; // up the slope
            Vector3 normal = tilt * Vector3.up;
            float sin = Mathf.Sin(c.SlopeDeg * Mathf.Deg2Rad);
            float cos = Mathf.Cos(c.SlopeDeg * Mathf.Deg2Rad);
            var driver = Spawn(tilt * new Vector3(0f, 0f, c.SpawnAlongM), tilt, c.WheelMu, new List<Vector3>());
            var drive = driver.GetComponent<JackalDrive>();
            Object.Destroy(driver); // the test commands the drive itself
            if (c.Sphere)
            {
                SphereWheels(drive);
            }
            drive.chassis.solverIterations = c.Solver;
            drive.chassis.solverVelocityIterations = c.Solver;
            var probes = new List<TractionContactProbe>();
            foreach (var body in drive.chassis.GetComponentsInChildren<ArticulationBody>(true))
            {
                var probe = body.gameObject.AddComponent<TractionContactProbe>();
                probe.surfaces = new[] { plane };
                probes.Add(probe);
            }
            float mass = TotalMass(drive);
            int settle = c.Climb ? ClimbSettleSteps : HoldSettleSteps;
            int measure = c.Climb ? ClimbSteps : HoldSteps;
            int window = c.Climb ? ClimbWindowSteps : HoldSteps;
            Vector3 start = drive.Position;
            float command = 0f;
            Vector3 normalImpulse = Vector3.zero;
            Vector3 otherImpulse = Vector3.zero;
            Vector3 weightedNormal = Vector3.zero;
            float normalImpulseSum = 0f;
            long contacts = 0;
            long wheelSteps = 0;
            long otherContacts = 0;
            long chassisContacts = 0;
            float rimSum = 0f;
            Vector3 windowStartPosition = Vector3.zero;
            float windowStartSpeed = 0f;
            float speedAt1s = 0f;
            Vector3 positionAtMeasure = start;
            float minUp = 1f;
            float maxYaw = 0f;
            for (int step = 0; step < settle + measure; step++)
            {
                bool measuring = step >= settle;
                if (c.Climb && measuring)
                {
                    command = Mathf.MoveTowards(command, SpeedLimitMS, JackalBody.AccelerationMS2 * StepS);
                }
                drive.Command(command, 0f);
                foreach (var probe in probes)
                {
                    probe.Clear();
                }
                yield return new WaitForFixedUpdate();
                Grounded(drive);
                minUp = Mathf.Min(minUp, Vector3.Dot(drive.Root.up, normal));
                maxYaw = Mathf.Max(maxYaw, Mathf.Abs(Vector3.SignedAngle(drive.Forward, Vector3.forward, Vector3.up)));
                float along = Vector3.Dot(drive.chassis.linearVelocity, up);
                if (step == settle - 1)
                {
                    positionAtMeasure = drive.Position;
                }
                if (step == settle + 49)
                {
                    speedAt1s = along;
                }
                if (step == settle + measure - window - 1)
                {
                    windowStartPosition = drive.Position;
                    windowStartSpeed = along;
                }
                if (step >= settle + measure - window)
                {
                    rimSum += Rim(drive);
                    foreach (var probe in probes)
                    {
                        bool wheel = probe.gameObject.name.Contains("wheel");
                        if (!wheel)
                        {
                            chassisContacts += probe.Contacts;
                            continue;
                        }
                        normalImpulse += probe.NormalImpulse;
                        otherImpulse += probe.OtherImpulse;
                        weightedNormal += probe.WeightedNormal;
                        normalImpulseSum += probe.NormalImpulseSum;
                        contacts += probe.Contacts;
                        otherContacts += probe.OtherContacts;
                        wheelSteps++;
                    }
                }
            }
            float endSpeed = Vector3.Dot(drive.chassis.linearVelocity, up);
            float windowS = window * StepS;
            float windowDistance = Vector3.Dot(drive.Position - windowStartPosition, up);
            float meanSpeed = windowDistance / windowS;
            float acceleration = (endSpeed - windowStartSpeed) / windowS;
            // the contact force the chassis's motion needs, per unit of normal force: (a + g sin) / (g cos)
            float needed = (acceleration + Gravity * sin) / (Gravity * cos);
            float normalForce = Vector3.Dot(normalImpulse, normal) / windowS;
            float rim = rimSum / window;
            Vector3 meanNormal = normalImpulseSum > 0f ? weightedNormal / normalImpulseSum : Vector3.zero;
            float holdDistance = Vector3.Dot(drive.Position - positionAtMeasure, up);
            string verdict;
            if (c.Climb)
            {
                verdict = meanSpeed > 0.9f * SpeedLimitMS ? "climbs at the commanded speed" : meanSpeed > 0.02f ? "climbs slower" : meanSpeed > -0.02f ? "stalls" : "slides down";
            }
            else
            {
                verdict = Mathf.Abs(holdDistance) < 0.01f && Mathf.Abs(endSpeed) < 0.005f ? "holds" : holdDistance < 0f ? "slides down" : "moves up";
            }
            rows.Add(JsonValue.NewObject()
                .Set("mode", Mode(improved))
                .Set("test", c.Climb ? "climb" : "hold")
                .Set("slope_deg", (double)c.SlopeDeg)
                .Set("tan_slope", R(Mathf.Tan(c.SlopeDeg * Mathf.Deg2Rad)))
                .Set("wheel_friction", (double)c.WheelMu)
                .Set("wheel_shape", c.Sphere ? "sphere" : "baked convex cylinder")
                .Set("solver_iterations", (long)c.Solver)
                .Set("verdict", verdict)
                .Set("settle_displacement_m", R(Vector3.Dot(positionAtMeasure - start, up)))
                .Set("displacement_m", R(holdDistance))
                .Set("speed_at_1s_m_s", R(speedAt1s))
                .Set("end_speed_m_s", R(endSpeed))
                .Set("window_s", R(windowS, 2))
                .Set("window_mean_speed_m_s", R(meanSpeed))
                .Set("window_rim_m_s", R(rim))
                .Set("window_slip", Mathf.Abs(rim) > 1e-3f ? JsonValue.From(R(1f - meanSpeed / rim)) : JsonValue.Null)
                .Set("traction_needed_per_normal", R(needed))
                .Set("total_mass_kg", R(mass, 3))
                .Set("weight_normal_n", R(mass * Gravity * cos, 2))
                .Set("contact_normal_force_n", R(normalForce, 2))
                .Set("contact_normal_part_along_slope_n", R(Vector3.Dot(normalImpulse, up) / windowS, 3))
                .Set("contact_other_part_along_slope_n", R(Vector3.Dot(otherImpulse, up) / windowS, 3))
                .Set("contact_other_part_magnitude_n", R(otherImpulse.magnitude / windowS, 3))
                .Set("mean_contact_normal_tilt_along_slope_deg", R(Mathf.Asin(Mathf.Clamp(Vector3.Dot(meanNormal, up), -1f, 1f)) * Mathf.Rad2Deg, 3))
                .Set("contacts_per_wheel_step", wheelSteps > 0 ? JsonValue.From(R((float)contacts / wheelSteps, 3)) : JsonValue.Null)
                .Set("wheel_contacts_with_other_colliders", otherContacts)
                .Set("chassis_contacts_with_the_plane", chassisContacts)
                .Set("min_up_dot_normal", R(minUp))
                .Set("max_yaw_deviation_deg", R(maxYaw, 2))
                // the window's traction and contact columns describe the robot on its wheels on the plane: upright, all four wheels in contact, the chassis clear
                .Set("window_valid", minUp > 0.9f && wheelSteps > 0 && contacts >= 3 * wheelSteps && chassisContacts == 0));
            Clear();
        }

        // ---- the full curve under the project's own setting ------------------------------------------

        private static readonly float[] CurveFrictions = { 0.05f, 0.1f, 0.2f, 0.3f, 0.5f };

        /// <summary>
        /// The traction curve as the project's settings have it (Physics.improvedPatchFriction is read, never set): locked-wheel holds and
        /// driven climbs on a 6 x 200 m incline (the robot starts 40 m above its middle, so a slide stays on the plane) at 2 to 20 degrees in
        /// steps of 2, for wheel frictions 0.05, 0.1, 0.2, 0.3 and 0.5, and the follower on the D10b-style ramp at 6 to 16 degrees at 0.1
        /// and 10 to 20 degrees at 0.2. The surface material is made fresh, after the settings are loaded, as the builder's is in a job.
        /// </summary>
        [UnityTest, Timeout(1800000)]
        public IEnumerator Traction_D_CurveUnderTheProjectSetting()
        {
            Report["project_setting"] = JsonValue.NewObject()
                .Set("improved_patch_friction_as_loaded", Physics.improvedPatchFriction)
                .Set("note", "read at the start of this test; tests A to C force each mode and restore the loaded value after each test");
            var holds = JsonValue.NewArray();
            var climbs = JsonValue.NewArray();
            foreach (float mu in CurveFrictions)
            {
                for (float slope = 2f; slope <= 20f; slope += 2f)
                {
                    yield return Incline(new InclineCase { SlopeDeg = slope, WheelMu = mu, PlaneLengthM = 200f, SpawnAlongM = 40f }, null, holds);
                    yield return Incline(new InclineCase { SlopeDeg = slope, WheelMu = mu, Climb = true, PlaneLengthM = 200f, SpawnAlongM = 40f }, null, climbs);
                }
            }
            var follower = JsonValue.NewArray();
            foreach (float slope in new[] { 6f, 8f, 10f, 12f, 14f, 16f })
            {
                yield return Follow(new FollowerCase { SlopeDeg = slope, WheelMu = 0.1f }, null, follower);
            }
            foreach (float slope in new[] { 10f, 15f, 20f })
            {
                yield return Follow(new FollowerCase { SlopeDeg = slope, WheelMu = 0.2f }, null, follower);
            }
            Report["curve_hold"] = holds;
            Report["curve_climb"] = climbs;
            Report["curve_follower"] = follower;
            Assert.AreEqual(CurveFrictions.Length * 10, holds.Count);
            Assert.AreEqual(CurveFrictions.Length * 10, climbs.Count);
        }

        [UnityTest, Timeout(1800000)]
        public IEnumerator Traction_C_Incline()
        {
            var rows = JsonValue.NewArray();
            foreach (bool improved in new[] { false, true })
            {
                foreach (var c in InclineCases)
                {
                    yield return Incline(c, improved, rows);
                }
            }
            SetMode(false);
            Report["incline"] = rows;
            Assert.AreEqual(2 * InclineCases.Length, rows.Count);
        }

        // ---- output ---------------------------------------------------------------------------------

        private static string OutDir()
        {
            var args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == "-sceneLabOut")
                {
                    return args[i + 1];
                }
            }
            return null;
        }

        private static void WriteTrace(string name, string text)
        {
            string outDir = OutDir();
            if (string.IsNullOrEmpty(outDir))
            {
                return;
            }
            Directory.CreateDirectory(outDir);
            File.WriteAllText(Path.Combine(outDir, name), text, new UTF8Encoding(false));
        }

        private static void WriteReport()
        {
            string outDir = OutDir();
            if (string.IsNullOrEmpty(outDir) || Report.Count == 0)
            {
                return;
            }
            var json = JsonValue.NewObject().Set("schema_version", "1.0").Set("item", "S3-B25 Jackal traction at low wheel friction");
            foreach (var entry in Report)
            {
                json.Set(entry.Key, entry.Value);
            }
            Directory.CreateDirectory(outDir);
            File.WriteAllText(Path.Combine(outDir, "jackal_traction.json"), json.ToPrettyString(), new UTF8Encoding(false));
        }
    }
}
