// PlayMode tests of the Jackal's drive and follower (S3-B25, smoke tests T4 and T7 in miniature, the free-spin test).
//
// Each test builds its own scene from template code and the baked prefab (JackalAssembler, the builder's own path);
// nothing here reads a fixture. Numbers are written to -sceneLabOut/jackal_drive.json for the ledger. The tests
// assert the plan's criteria (05 §5.5): T4 distance error below 5%, heading error below 3 degrees, wheel slip below
// 5%, rest drift below 1 mm/s, identical telemetry over three replays; T7 a 0.40 m door is flagged and a 1.00 m door is
// not, identical paths over three replays; a doorway walk by the follower with a margin of 0.05 m; and the step rule (DEC-50):
// no turn in place with a wheel on a threshold.

using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using NUnit.Framework;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using Unity.AI.Navigation;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.TestTools;

namespace SceneLab.V2.PlayModeTests
{
    public sealed class JackalDriveTests
    {
        private const float StepS = 0.02f;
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

        /// <summary>
        /// Ground friction above the wheels' (the wheels combine by the minimum, so the wheel friction decides): the drive tests (T4, T5, the
        /// follower) measure the drive itself, not the floor. The template's floors carry TemplatePhysics.Floor() (0.8, S3-B29); the friction test
        /// below uses that material.
        /// </summary>
        private static PhysicsMaterial _grip;

        private static PhysicsMaterial Grip()
        {
            if (_grip == null)
            {
                _grip = new PhysicsMaterial("test_ground") { dynamicFriction = 2.0f, staticFriction = 2.0f, frictionCombine = PhysicsMaterialCombine.Average };
            }
            return _grip;
        }

        private GameObject Box(string name, Vector3 centre, Vector3 size, string layer, Transform parent = null, PhysicsMaterial material = null)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Cube);
            go.GetComponent<Collider>().sharedMaterial = material != null ? material : Grip();
            go.name = name;
            go.transform.position = centre;
            go.transform.localScale = size;
            go.layer = Layer(layer);
            if (parent != null)
            {
                go.transform.SetParent(parent, true);
            }
            _created.Add(go);
            return go;
        }

        private static JackalDriver Spawn(Vector3 position, float yawDeg, List<Vector3> route, float wheelFriction = 1.5f,
            float payloadKg = 0f, float comHeightM = 0f, float maxSpeedMS = 0.8f)
        {
            GameObject prefab = null;
#if UNITY_EDITOR
            prefab = UnityEditor.AssetDatabase.LoadAssetAtPath<GameObject>(JackalBody.PrefabPath);
#endif
            Assert.IsNotNull(prefab, $"the baked Jackal is not at {JackalBody.PrefabPath} (S3-B25 T3)");
            var holder = new GameObject("robot:jackal_test");
            holder.transform.SetPositionAndRotation(position, Quaternion.Euler(0f, yawDeg, 0f));
            var options = new JackalAssembler.Options
            {
                WheelFriction = wheelFriction,
                MaxSpeedMS = maxSpeedMS,
                AgentTypeId = NavBake.AgentTypeId(JackalBody.AgentTypeName),
                RobotLayer = Layer("Robot"),
                PayloadMassKg = payloadKg,
                PayloadComHeightM = comHeightM,
            };
            options.Route.AddRange(route);
            var driver = JackalAssembler.Assemble(holder, prefab, options);
            Physics.SyncTransforms();
            return driver;
        }

        private IEnumerator Steps(int count)
        {
            for (int i = 0; i < count; i++)
            {
                yield return new WaitForFixedUpdate();
            }
        }

        // ---- the free-spin test ---------------------------------------------------------------------------

        private static bool _calibrated;
        private static double _defaultFactor;
        private static double _measuredRatio = double.NaN;
        private static double[] _measuredSpeeds = new double[4];

        /// <summary>
        /// Holds a Jackal in the air, commands 5 rad/s of forward rolling at the wheels and reads their joint velocity back: the
        /// ratio of measured to commanded says whether ArticulationDrive.targetVelocity is in rad/s or deg/s. The first call also
        /// sets JackalDrive.TargetVelocityPerRadS to the measured factor, so that the rest of the tests run with a drive that
        /// does what it is told even when the template's default is wrong; WheelDriveUnits_AreSettledByAFreeSpin then fails if
        /// the default was wrong (and says what to change).
        /// </summary>
        private IEnumerator EnsureCalibrated()
        {
            if (_calibrated)
            {
                yield break;
            }
            _defaultFactor = JackalDrive.TargetVelocityPerRadS;
            var driver = Spawn(new Vector3(0f, 3f, 0f), 0f, new List<Vector3>());
            _created.Add(driver.gameObject);
            var drive = driver.GetComponent<JackalDrive>();
            drive.chassis.immovable = true; // held in the air: the wheels spin freely
            const float commanded = 5f; // rad/s of forward rolling
            for (int i = 0; i < 4; i++)
            {
                drive.SetWheel(i, commanded);
            }
            yield return Steps(150);
            double sum = 0;
            for (int i = 0; i < 4; i++)
            {
                _measuredSpeeds[i] = drive.WheelJointVelocity(i) * drive.WheelSign(i);
                sum += _measuredSpeeds[i];
            }
            _measuredRatio = (sum / 4.0) / commanded;
            if (_measuredRatio > 0.05 && !double.IsInfinity(_measuredRatio))
            {
                JackalDrive.TargetVelocityPerRadS = (float)(_defaultFactor / _measuredRatio);
            }
            _calibrated = true;
            var holder = driver.gameObject;
            _created.Remove(holder);
            Object.DestroyImmediate(holder);
        }

        [UnityTest]
        public IEnumerator WheelDriveUnits_AreSettledByAFreeSpin()
        {
            yield return EnsureCalibrated();
            var entry = JsonValue.NewArray();
            foreach (double v in _measuredSpeeds)
            {
                entry.Add(JsonValue.From(System.Math.Round(v, 6)));
            }
            Report["free_spin"] = JsonValue.NewObject()
                .Set("commanded_rad_s", 5.0)
                .Set("template_target_velocity_per_rad_s", System.Math.Round(_defaultFactor, 6))
                .Set("measured_joint_velocity_rad_s", entry)
                .Set("ratio_measured_over_commanded", System.Math.Round(_measuredRatio, 6))
                .Set("corrected_target_velocity_per_rad_s", System.Math.Round(_defaultFactor / _measuredRatio, 6));
            Assert.AreEqual(1.0, _measuredRatio, 0.02,
                $"ArticulationDrive.targetVelocity is not {_defaultFactor} per rad/s of jointVelocity: set JackalDrive.TargetVelocityPerRadS to {_defaultFactor / _measuredRatio}");
        }

        // ---- T4 -------------------------------------------------------------------------------------------

        private sealed class DriveResult
        {
            public double Distance;
            public double SlipMean;
            public double HeadingErrorDeg;
            public double StraightHeadingDriftDeg;
            public double RestDriftMPerS;
            public int TurnSteps;
            public readonly StringBuilder Trace = new StringBuilder();
        }

        private IEnumerator DriveStraightThenTurn(DriveResult result)
        {
            Box("ground", new Vector3(0f, -0.5f, 0f), new Vector3(60f, 1f, 60f), "Support");
            var driver = Spawn(new Vector3(0f, 0f, -10f), 0f, new List<Vector3>());
            _created.Add(driver.gameObject);
            var drive = driver.GetComponent<JackalDrive>();
            yield return Steps(50); // settle on the ground
            Vector3 start = drive.Position;
            Vector3 heading0 = drive.Forward;
            double slipSum = 0;
            int slipCount = 0;
            for (int step = 0; step < 500; step++)
            {
                drive.Command(0.5f, 0f);
                yield return new WaitForFixedUpdate();
                if (step >= 150)
                {
                    double wheelSpeed = 0;
                    for (int i = 0; i < 4; i++)
                    {
                        wheelSpeed += drive.WheelJointVelocity(i) * drive.WheelSign(i) * JackalBody.WheelRadiusM;
                    }
                    wheelSpeed /= 4.0;
                    double speed = Vector3.Dot(drive.Velocity, drive.Forward);
                    slipSum += System.Math.Abs(wheelSpeed - speed) / System.Math.Max(0.1, System.Math.Max(System.Math.Abs(speed), System.Math.Abs(wheelSpeed)));
                    slipCount++;
                }
                if (step % 10 == 0)
                {
                    Append(result.Trace, drive.Position, drive.Forward);
                }
            }
            result.Distance = Vector3.Dot(drive.Position - start, heading0);
            result.SlipMean = slipSum / System.Math.Max(1, slipCount);
            result.StraightHeadingDriftDeg = Vector3.Angle(heading0, drive.Forward);

            // A 90 degree turn to the right, closed loop on the yaw error with the follower's own rotation law.
            Vector3 target = Quaternion.AngleAxis(90f, Vector3.up) * heading0;
            int settled = 0;
            for (int step = 0; step < 600 && settled < 25; step++)
            {
                float error = Vector3.SignedAngle(drive.Forward, target, Vector3.up);
                drive.Command(0f, JackalDriver.RotationCommand(error, drive.YawRateRadS));
                yield return new WaitForFixedUpdate();
                result.TurnSteps++;
                settled = Mathf.Abs(error) <= JackalBody.RotateDoneDeg ? settled + 1 : 0;
                if (step % 10 == 0)
                {
                    Append(result.Trace, drive.Position, drive.Forward);
                }
            }
            drive.Command(0f, 0f);
            yield return Steps(100);
            result.HeadingErrorDeg = Vector3.Angle(drive.Forward, target);
            Vector3 rest = drive.Position;
            yield return Steps(50);
            result.RestDriftMPerS = Vector3.Distance(drive.Position, rest) / (50 * StepS);
            Append(result.Trace, drive.Position, drive.Forward);
        }

        private static void Append(StringBuilder trace, Vector3 p, Vector3 f)
        {
            trace.Append(p.x.ToString("R")).Append(',').Append(p.z.ToString("R")).Append(',')
                .Append(f.x.ToString("R")).Append(',').Append(f.z.ToString("R")).Append(';');
        }

        [UnityTest]
        public IEnumerator T4_Drives5m_At0_5MPerSecond_ThenTurns90Degrees_AndReplaysAreIdentical()
        {
            yield return EnsureCalibrated();
            var results = new List<DriveResult>();
            for (int run = 0; run < 3; run++)
            {
                var result = new DriveResult();
                yield return DriveStraightThenTurn(result);
                results.Add(result);
                TearDown();
                SetUp();
            }
            var first = results[0];
            Report["t4"] = JsonValue.NewObject()
                .Set("distance_m", System.Math.Round(first.Distance, 6))
                .Set("distance_error_percent", System.Math.Round(100.0 * System.Math.Abs(first.Distance - 5.0) / 5.0, 4))
                .Set("slip_mean_percent", System.Math.Round(100.0 * first.SlipMean, 4))
                .Set("straight_heading_drift_deg", System.Math.Round(first.StraightHeadingDriftDeg, 4))
                .Set("turn_heading_error_deg", System.Math.Round(first.HeadingErrorDeg, 4))
                .Set("turn_steps", (long)first.TurnSteps)
                .Set("rest_drift_mm_per_s", System.Math.Round(1000.0 * first.RestDriftMPerS, 4))
                .Set("replays_identical", results[1].Trace.ToString() == first.Trace.ToString() && results[2].Trace.ToString() == first.Trace.ToString());
            Assert.Less(System.Math.Abs(first.Distance - 5.0) / 5.0, 0.05, $"distance {first.Distance} m, error over 5%");
            Assert.Less(first.HeadingErrorDeg, 3.0, "heading error after the 90 degree turn");
            Assert.Less(first.SlipMean, 0.05, "wheel slip on the straight");
            Assert.Less(first.RestDriftMPerS, 0.001, "rest drift (1 mm/s)");
            Assert.AreEqual(first.Trace.ToString(), results[1].Trace.ToString(), "replay 2 differs");
            Assert.AreEqual(first.Trace.ToString(), results[2].Trace.ToString(), "replay 3 differs");
        }

        // ---- T5: curbs and ramps -----------------------------------------------------------------------------

        private GameObject Feature(string name, Mesh mesh, Vector3 position, float yawDeg, PhysicsMaterial material = null)
        {
            var go = new GameObject(name);
            go.transform.SetPositionAndRotation(position, Quaternion.Euler(0f, yawDeg, 0f));
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            var collider = go.AddComponent<MeshCollider>();
            collider.sharedMesh = mesh;
            collider.convex = true;
            collider.sharedMaterial = material != null ? material : Grip();
            go.layer = Layer("Support");
            _created.Add(go);
            return go;
        }

        private sealed class CurbResult
        {
            public float MaxZ;
            public float MinChassisY = float.PositiveInfinity;
            public bool InsideCurb;
        }

        private IEnumerator DriveOverCurb(float heightM, CurbResult result)
        {
            Box("ground", new Vector3(0f, -0.5f, 0f), new Vector3(60f, 1f, 60f), "Support");
            var curb = Feature("curb", FeatureMeshes.Box("curb", 4f, heightM, 0.3f), new Vector3(0f, 0f, 3f), 0f);
            var driver = Spawn(new Vector3(0f, 0f, 0f), 0f, new List<Vector3>());
            _created.Add(driver.gameObject);
            var drive = driver.GetComponent<JackalDrive>();
            yield return Steps(50);
            var curbCollider = curb.GetComponent<Collider>();
            for (int step = 0; step < 600; step++)
            {
                drive.Command(0.5f, 0f);
                yield return new WaitForFixedUpdate();
                Vector3 p = drive.Position;
                result.MaxZ = Mathf.Max(result.MaxZ, p.z);
                result.MinChassisY = Mathf.Min(result.MinChassisY, p.y);
                if (curbCollider.bounds.Contains(new Vector3(p.x, 0.5f * heightM, p.z)) && p.y < heightM)
                {
                    result.InsideCurb = true; // the chassis origin is inside the curb's box: tunnelling
                }
            }
        }

        private sealed class RampResult
        {
            public float MaxTiltDeg;
            public float EndZ;
        }

        private IEnumerator DriveUpRamp(float comHeightM, RampResult result)
        {
            Box("ground", new Vector3(0f, -0.5f, 0f), new Vector3(60f, 1f, 60f), "Support");
            const float slope = 20f;
            const float run = 2.0f;
            // The ramp's low edge is at z = 2.0; it rises along +z.
            Feature("ramp", FeatureMeshes.Ramp("ramp", 1.5f, run, slope), new Vector3(0f, 0f, 2.0f + 0.5f * run), 0f);
            var driver = Spawn(new Vector3(0f, 0f, 0f), 0f, new List<Vector3>(), 1.5f, 2f, comHeightM);
            _created.Add(driver.gameObject);
            var drive = driver.GetComponent<JackalDrive>();
            Vector3 rampNormal = Quaternion.AngleAxis(-slope, Vector3.right) * Vector3.up; // tilted back by the slope
            yield return Steps(50);
            for (int step = 0; step < 500; step++)
            {
                // drive onto the ramp for 6 s, then hold still for 4 s
                if (step < 300)
                {
                    drive.Command(0.5f, 0f);
                }
                else
                {
                    drive.Command(0f, 0f);
                }
                yield return new WaitForFixedUpdate();
                // the tilt against the surface under the robot: against the ramp's normal on the slope, against up elsewhere
                float onRamp = Mathf.Clamp01((drive.Position.z - 2.0f) / 0.3f);
                Vector3 support = Vector3.Slerp(Vector3.up, rampNormal, onRamp);
                result.MaxTiltDeg = Mathf.Max(result.MaxTiltDeg, Vector3.Angle(drive.chassis.transform.up, support));
            }
            result.EndZ = drive.Position.z;
        }

        [UnityTest]
        public IEnumerator T5_Curb5cm_IsClimbed_Curb12cm_IsNot_RampTipsOnlyWithAHighCentreOfMass()
        {
            yield return EnsureCalibrated();
            var low = new CurbResult();
            yield return DriveOverCurb(0.05f, low);
            TearDown();
            SetUp();
            var high = new CurbResult();
            yield return DriveOverCurb(0.12f, high);
            TearDown();
            SetUp();
            var control = new RampResult();
            yield return DriveUpRamp(0.15f, control);
            TearDown();
            SetUp();
            var tall = new RampResult();
            yield return DriveUpRamp(0.6f, tall);
            Report["t5"] = JsonValue.NewObject()
                .Set("curb_5cm_max_z_m", System.Math.Round(low.MaxZ, 4))
                .Set("curb_5cm_min_chassis_y_m", System.Math.Round(low.MinChassisY, 4))
                .Set("curb_5cm_chassis_inside_curb", low.InsideCurb)
                .Set("curb_12cm_max_z_m", System.Math.Round(high.MaxZ, 4))
                .Set("curb_12cm_chassis_inside_curb", high.InsideCurb)
                .Set("ramp_20deg_com_0_15m_max_tilt_deg", System.Math.Round(control.MaxTiltDeg, 3))
                .Set("ramp_20deg_com_0_15m_end_z_m", System.Math.Round(control.EndZ, 3))
                .Set("ramp_20deg_com_0_60m_max_tilt_deg", System.Math.Round(tall.MaxTiltDeg, 3))
                .Set("ramp_20deg_com_0_60m_end_z_m", System.Math.Round(tall.EndZ, 3));
            // The curb's far face is at z = 3.15: past it by a chassis length means climbed.
            Assert.Greater(low.MaxZ, 3.15f + 0.3f, "the 5 cm curb must be climbed");
            Assert.Less(high.MaxZ, 3.0f - 0.15f + 0.15f, "the 0.12 m curb must not be climbed (the front face is at z = 2.85)");
            Assert.IsFalse(low.InsideCurb || high.InsideCurb, "the chassis went through a curb");
            Assert.Less(low.MinChassisY, 1f);
            Assert.Greater(low.MinChassisY, JackalBody.RootHeightM - 0.03f, "the chassis sank into the ground");
            Assert.Less(control.MaxTiltDeg, 45f, "a 0.15 m centre of mass must not tip on a 20 degree ramp");
            Assert.GreaterOrEqual(tall.MaxTiltDeg, 45f, "a 0.6 m centre of mass must tip on a 20 degree ramp (D10a)");
        }

        // ---- wheel friction on the template's floor (S3-B29; D10b) ---------------------------------------------------

        private sealed class FrictionRamp
        {
            public float MaxProgressM;
            public float EndProgressM;
            public float MaxWheelSpeedRadS;
        }

        /// <summary>
        /// A 15 degree ramp (tan = 0.268) on the template's floor material: the wheels combine by the minimum, so the wheel friction decides
        /// up to the floor's 0.8. Progress is the distance driven past the ramp's low edge, in the plane.
        /// </summary>
        private IEnumerator DriveUpFrictionRamp(float wheelFriction, FrictionRamp result)
        {
            var surface = TemplatePhysics.Floor();
            Box("ground", new Vector3(0f, -0.5f, 0f), new Vector3(60f, 1f, 60f), "Support", null, surface);
            const float slope = 15f;
            const float run = 3.0f;
            Feature("ramp", FeatureMeshes.Ramp("ramp", 1.5f, run, slope), new Vector3(0f, 0f, 2.0f + 0.5f * run), 0f, surface);
            var driver = Spawn(new Vector3(0f, 0f, 0f), 0f, new List<Vector3>(), wheelFriction);
            _created.Add(driver.gameObject);
            var drive = driver.GetComponent<JackalDrive>();
            yield return Steps(50);
            for (int step = 0; step < 600; step++)
            {
                // drive at the ramp for 8 s, then hold still for 4 s
                drive.Command(step < 400 ? 0.5f : 0f, 0f);
                yield return new WaitForFixedUpdate();
                float progress = drive.Position.z - 2.0f;
                result.MaxProgressM = Mathf.Max(result.MaxProgressM, progress);
                for (int i = 0; i < 4; i++)
                {
                    result.MaxWheelSpeedRadS = Mathf.Max(result.MaxWheelSpeedRadS, Mathf.Abs(drive.WheelJointVelocity(i)));
                }
            }
            result.EndProgressM = drive.Position.z - 2.0f;
        }

        [UnityTest]
        public IEnumerator Friction_OnTheTemplateFloor_DecidesWhetherA15DegreeRampIsClimbed()
        {
            yield return EnsureCalibrated();
            var grips = new FrictionRamp();
            yield return DriveUpFrictionRamp(1.0f, grips);
            TearDown();
            SetUp();
            var slips = new FrictionRamp();
            yield return DriveUpFrictionRamp(0.1f, slips);
            Report["friction_ramp"] = JsonValue.NewObject()
                .Set("floor_friction", (double)TemplatePhysics.FloorFriction)
                .Set("ramp_slope_deg", 15.0)
                .Set("wheel_friction_1_0_max_progress_m", System.Math.Round(grips.MaxProgressM, 3))
                .Set("wheel_friction_1_0_end_progress_m", System.Math.Round(grips.EndProgressM, 3))
                .Set("wheel_friction_0_1_max_progress_m", System.Math.Round(slips.MaxProgressM, 3))
                .Set("wheel_friction_0_1_end_progress_m", System.Math.Round(slips.EndProgressM, 3))
                .Set("wheel_friction_0_1_max_wheel_speed_rad_s", System.Math.Round(slips.MaxWheelSpeedRadS, 3));
            // mu_eff = min(wheel, floor): 0.8 > tan 15 = 0.27 climbs; 0.1 < 0.27 does not (D10b). Thresholds from the first run (three launches, under the
            // plain patch friction the template had before DEC-47): a wheel friction of 1.0 reached 1.89 m up the ramp (the commanded 0.5 m/s for the 4 s left
            // after the 2 m approach, about 1.9 m of progress) and held it (end 1.89 m); 0.1 reached 0.98 to 1.02 m and slid back to 0.65 to 0.82 m once the
            // drive stopped. That climb was traction, not momentum (momentum at 0.5 m/s carries the robot about 8 cm up 15 degrees): plain patch friction gave
            // the wheels' four-point contact about 2.1 to 2.9 times mu (artifacts/jackal-traction-r1).
            // Amended under DEC-47 (23 Oct; the manager's decision, the one assertion changed after its result): the fourth assertion was "a wheel friction of
            // 0.1 must slide back more than 0.1 m once the drive stops", which measured that patch-friction climb. Under improved patch friction 0.1 reaches
            // only 0.176 m past the ramp's foot and slides back 0.053 m (artifacts/jackal-traction-r2), so it now asserts the test's purpose: 0.1 does not
            // climb, its maximum progress stays under 0.5 m. The bound is the test's geometry, not that reading: 0.5 m is about a quarter of the 1.9 m
            // the commanded speed covers on the ramp, and a chassis centre 0.5 m past the foot has its rear wheels (0.131 m behind it) well on the slope,
            // so a robot that gets there is climbing rather than stalling at the foot.
            Assert.Greater(grips.EndProgressM, 1.7f, "a wheel friction of 1.0 on the 0.8 floor must climb a 15 degree ramp at the commanded speed");
            Assert.Less(grips.MaxProgressM - grips.EndProgressM, 0.05f, "a wheel friction of 1.0 must hold on the ramp when the drive stops");
            Assert.Less(slips.MaxProgressM, grips.MaxProgressM - 0.5f, "a wheel friction of 0.1 must lose at least half a metre of the climb");
            Assert.Less(slips.MaxProgressM, 0.5f, "a wheel friction of 0.1 must not climb a 15 degree ramp (its maximum progress stays under 0.5 m; DEC-47)");
            Assert.Less(slips.EndProgressM, 1.2f, "a wheel friction of 0.1 must not end up high on the ramp");
        }

        // ---- T7 and the follower ----------------------------------------------------------------------------

        private NavMeshBuildSettings _baked;

        private void Bake(GameObject root)
        {
            int agentType = NavBake.AgentTypeId(JackalBody.AgentTypeName);
            var surface = root.AddComponent<NavMeshSurface>();
            surface.agentTypeID = agentType;
            surface.collectObjects = CollectObjects.All;
            surface.layerMask = (1 << Layer("Support")) | (1 << Layer("Shell"));
            surface.useGeometry = NavMeshCollectGeometry.PhysicsColliders;
            surface.overrideVoxelSize = true;
            surface.voxelSize = NavBake.VoxelSizeM;
            _baked = surface.GetBuildSettings();
            Assert.AreEqual(JackalBody.NavigationRadiusM, _baked.agentRadius, 1e-4f, "the NavMesh is not baked for the Jackal's radius");
            Assert.AreEqual(JackalBody.AgentHeightM, _baked.agentHeight, 1e-4f);
            surface.BuildNavMesh();
            Assert.IsNotNull(surface.navMeshData, "the NavMesh did not bake");
        }

        /// <summary>Two 4 x 4 m rooms side by side; the shared wall at x = 4 has a door of the given width centred at z = 2.</summary>
        private GameObject TwoRooms(float door)
        {
            var root = new GameObject("scene:rooms");
            _created.Add(root);
            Box("floor", new Vector3(4f, -0.05f, 2f), new Vector3(8f, 0.1f, 4f), "Support", root.transform);
            float jamb = 0.5f * (4f - door);
            void Wall(string name, Vector3 centre, Vector3 size)
            {
                var wall = Box(name, centre, size, "Shell", root.transform);
                var modifier = wall.AddComponent<NavMeshModifier>();
                modifier.overrideArea = true;
                modifier.area = 1;
            }
            Wall("south", new Vector3(4f, 1.3f, -0.05f), new Vector3(8.2f, 2.6f, 0.1f));
            Wall("north", new Vector3(4f, 1.3f, 4.05f), new Vector3(8.2f, 2.6f, 0.1f));
            Wall("west", new Vector3(-0.05f, 1.3f, 2f), new Vector3(0.1f, 2.6f, 4f));
            Wall("east", new Vector3(8.05f, 1.3f, 2f), new Vector3(0.1f, 2.6f, 4f));
            Wall("jamb_south", new Vector3(4f, 1.3f, 0.5f * jamb), new Vector3(0.02f, 2.6f, jamb));
            Wall("jamb_north", new Vector3(4f, 1.3f, 4f - 0.5f * jamb), new Vector3(0.02f, 2.6f, jamb));
            Bake(root);
            return root;
        }

        private static string PathSignature(Vector3 from, Vector3 to, out NavMeshPathStatus status)
        {
            var path = new NavMeshPath();
            var filter = new NavMeshQueryFilter { agentTypeID = NavBake.AgentTypeId(JackalBody.AgentTypeName), areaMask = NavMesh.AllAreas };
            bool found = NavMesh.CalculatePath(from, to, filter, path);
            status = found ? path.status : NavMeshPathStatus.PathInvalid;
            var builder = new StringBuilder();
            foreach (var corner in path.corners)
            {
                builder.Append(corner.x.ToString("R")).Append(',').Append(corner.z.ToString("R")).Append(';');
            }
            return builder.ToString();
        }

        [UnityTest]
        public IEnumerator T7_NavMesh_FlagsA040mDoor_PassesA100mDoor_AndReplaysAreIdentical()
        {
            var from = new Vector3(1.5f, 0f, 2f);
            var to = new Vector3(6.5f, 0f, 2f);
            var narrow = new List<string>();
            var wide = new List<string>();
            NavMeshPathStatus narrowStatus = NavMeshPathStatus.PathComplete;
            NavMeshPathStatus wideStatus = NavMeshPathStatus.PathInvalid;
            for (int replay = 0; replay < 3; replay++)
            {
                TwoRooms(0.40f);
                narrow.Add(PathSignature(from, to, out narrowStatus));
                TearDown();
                SetUp();
                TwoRooms(1.00f);
                wide.Add(PathSignature(from, to, out wideStatus));
                TearDown();
                SetUp();
                yield return null;
            }
            Report["t7"] = JsonValue.NewObject()
                .Set("agent_radius_m", System.Math.Round(JackalBody.NavigationRadiusM, 4))
                .Set("narrow_door_m", 0.40)
                .Set("narrow_door_status", narrowStatus.ToString())
                .Set("wide_door_m", 1.00)
                .Set("wide_door_status", wideStatus.ToString())
                .Set("wide_path", wide[0])
                .Set("replays_identical", narrow[0] == narrow[1] && narrow[1] == narrow[2] && wide[0] == wide[1] && wide[1] == wide[2]);
            Assert.AreNotEqual(NavMeshPathStatus.PathComplete, narrowStatus, "a 0.40 m door must be flagged (no complete path for a 0.36 m radius)");
            Assert.AreEqual(NavMeshPathStatus.PathComplete, wideStatus, "a 1.00 m door must pass");
            Assert.AreEqual(narrow[0], narrow[1]);
            Assert.AreEqual(narrow[1], narrow[2]);
            Assert.AreEqual(wide[0], wide[1]);
            Assert.AreEqual(wide[1], wide[2]);
        }

        private sealed class WalkResult
        {
            public bool Arrived;
            public int Steps;
            public int RotatingSteps;
            public int MarginViolations;
            public double MaxSpeedWhileRotating;
            public double MinMargin = double.PositiveInfinity;
            public readonly StringBuilder Trace = new StringBuilder();
        }

        private IEnumerator Doorway(WalkResult result)
        {
            TwoRooms(1.0f);
            // From the west room's south-west area to the east room's north-east: a 90 degree turn at the door.
            var driver = Spawn(new Vector3(1.5f, 0f, 1.0f), 0f, new List<Vector3> { new Vector3(6.5f, 0f, 3.0f) });
            _created.Add(driver.gameObject);
            var drive = driver.GetComponent<JackalDrive>();
            driver.Begin();
            int shell = 1 << Layer("Shell");
            for (result.Steps = 0; result.Steps < 1500 && !driver.Arrived; result.Steps++)
            {
                yield return new WaitForFixedUpdate();
                Physics.SyncTransforms();
                if (driver.Rotating)
                {
                    result.RotatingSteps++;
                    result.MaxSpeedWhileRotating = System.Math.Max(result.MaxSpeedWhileRotating, drive.Velocity.magnitude);
                }
                // The footprint with wheels (0.4156 x 0.4569 m) inflated by the 0.05 m margin must stay clear of the walls.
                Vector3 centre = drive.Position;
                Quaternion facing = Quaternion.LookRotation(drive.Forward, Vector3.up);
                var half = new Vector3(0.5f * 0.4156f + 0.05f, 0.1f, 0.5f * 0.4569f + 0.05f);
                if (Physics.CheckBox(centre + Vector3.up * 0.05f, half, facing, shell, QueryTriggerInteraction.Ignore))
                {
                    result.MarginViolations++;
                }
                if (result.Steps % 10 == 0)
                {
                    Append(result.Trace, drive.Position, drive.Forward);
                }
            }
            result.Arrived = driver.Arrived;
        }

        [UnityTest]
        public IEnumerator Follower_WalksADoorway_StopsToRotate_KeepsTheMargin_AndReplaysAreIdentical()
        {
            yield return EnsureCalibrated();
            var first = new WalkResult();
            yield return Doorway(first);
            TearDown();
            SetUp();
            var second = new WalkResult();
            yield return Doorway(second);
            Report["follower_doorway"] = JsonValue.NewObject()
                .Set("arrived", first.Arrived)
                .Set("steps", (long)first.Steps)
                .Set("rotating_steps", (long)first.RotatingSteps)
                .Set("max_speed_while_rotating_m_s", System.Math.Round(first.MaxSpeedWhileRotating, 4))
                .Set("margin_violations_0_05_m", (long)first.MarginViolations)
                .Set("replays_identical", first.Trace.ToString() == second.Trace.ToString() && first.Steps == second.Steps);
            Assert.IsTrue(first.Arrived, $"the follower did not arrive in 30 s ({first.Steps} steps)");
            Assert.Greater(first.RotatingSteps, 0, "the route has a turn of more than 30 degrees: the robot must stop and rotate");
            Assert.AreEqual(0, first.MarginViolations, "the footprint came within 0.05 m of a wall");
            Assert.IsTrue(second.Arrived && first.Steps == second.Steps, "the replays took different numbers of steps");
            Assert.AreEqual(first.Trace.ToString(), second.Trace.ToString(), "the replays' traces differ");
        }

        /// <summary>
        /// Held-out seed 66's Jackal (S3-B35): the swapped controller keeps the speed limit the spec gives the reference follower. A spec at
        /// 0.7 m/s, the reference yard's speed, is driven at 0.7 m/s, not at the template's 1.0 m/s cap. It walks the follower test's doorway
        /// with the NavMeshAgent's avoidance on, arrives, and needs no stop-and-rotate at the door's corner. Its margin to the walls is
        /// reported, not asserted: it is a property of the swapped controller, which the held-out replays measure.
        /// </summary>
        [UnityTest]
        public IEnumerator HeldOutSwap_KeepsTheSpecsSpeedLimit_AndArrives()
        {
            yield return EnsureCalibrated();
            const float limit = 0.7f;
            TwoRooms(1.0f);
            var driver = Spawn(new Vector3(1.5f, 0f, 1.0f), 0f, new List<Vector3> { new Vector3(6.5f, 0f, 3.0f) }, maxSpeedMS: limit);
            _created.Add(driver.gameObject);
            var drive = driver.GetComponent<JackalDrive>();
            Assert.AreEqual(limit, driver.SpeedLimitMS, 1e-6f, "the controllers' speed limit is the spec's");
            driver.ApplyHeldOutSwap();
            Assert.IsTrue(driver.Swapped, "the swap did not take");
            Assert.AreEqual(ObstacleAvoidanceType.HighQualityObstacleAvoidance, driver.HeldOutAgent.obstacleAvoidanceType);
            Assert.AreEqual(limit, driver.HeldOutAgent.speed, 1e-6f, "the agent's speed is the spec's limit");
            driver.Begin();
            int shell = 1 << Layer("Shell");
            var speeds = new List<double>();
            int steps;
            int marginViolations = 0;
            int rotatingSteps = 0;
            for (steps = 0; steps < 1500 && !driver.Arrived; steps++)
            {
                yield return new WaitForFixedUpdate();
                Physics.SyncTransforms();
                double speed = drive.Velocity.magnitude;
                if (speed > 0.05)
                {
                    speeds.Add(speed);
                }
                if (driver.Rotating)
                {
                    rotatingSteps++;
                }
                var half = new Vector3(0.5f * 0.4156f + 0.05f, 0.1f, 0.5f * 0.4569f + 0.05f);
                if (Physics.CheckBox(drive.Position + Vector3.up * 0.05f, half, Quaternion.LookRotation(drive.Forward, Vector3.up), shell, QueryTriggerInteraction.Ignore))
                {
                    marginViolations++;
                }
            }
            speeds.Sort();
            double p95 = speeds.Count > 0 ? speeds[(int)(0.95 * (speeds.Count - 1))] : 0.0;
            double max = speeds.Count > 0 ? speeds[speeds.Count - 1] : 0.0;
            Report["heldout_swap_speed_limit"] = JsonValue.NewObject()
                .Set("spec_speed_m_s", limit)
                .Set("arrived", driver.Arrived)
                .Set("steps", (long)steps)
                .Set("p95_speed_m_s", System.Math.Round(p95, 4))
                .Set("max_speed_m_s", System.Math.Round(max, 4))
                .Set("in_place_rotation_steps", (long)rotatingSteps)
                .Set("margin_violations_0_05_m", (long)marginViolations);
            Assert.IsTrue(driver.Arrived, $"the swapped controller did not arrive in 30 s ({steps} steps)");
            Assert.LessOrEqual(p95, limit + 0.02, $"the swapped controller drove at {p95:0.000} m/s (95th percentile) on a {limit} m/s spec");
            Assert.LessOrEqual(max, limit + 0.08, $"the swapped controller reached {max:0.000} m/s on a {limit} m/s spec");
        }

        // ---- DEC-50: the step rule --------------------------------------------------------------------------------

        private sealed class StepResult
        {
            public bool Arrived;
            public int Steps;
            public int Engagements;
            public int TurnStepsWithAWheelOnTheStep;
            public float MinUpY = 1f;
            public JsonValue Trace = JsonValue.NewArray();
        }

        /// <summary>A wheel centre's distance in plan outside a step's bounds (0 inside).</summary>
        private static float PlanDistance(Vector3 c, Bounds b)
        {
            float dx = Mathf.Max(0f, Mathf.Max(b.min.x - c.x, c.x - b.max.x));
            float dz = Mathf.Max(0f, Mathf.Max(b.min.z - c.z, c.z - b.max.z));
            return Mathf.Sqrt(dx * dx + dz * dz);
        }

        /// <summary>
        /// The Jackal drives +x over a threshold of the given height (none at 0) and turns 90 degrees at a corner 0.1 m past its far edge, where
        /// the stop-and-rotate would begin with the rear wheels on the step (threshold-flip-r1's case, as the doorway diagnostic builds it). Counts
        /// the steps in which it turns in place (over 15 degrees per second) with a wheel over the step.
        /// </summary>
        private IEnumerator TurnPastAThreshold(float heightM, StepResult result)
        {
            const float centreX = 3.0f;
            const float depthM = 0.1f;
            var root = new GameObject("scene:step_rule");
            _created.Add(root);
            Box("ground", new Vector3(3f, -0.5f, 0f), new Vector3(12f, 1f, 12f), "Support", root.transform);
            if (heightM > 0f)
            {
                var step = Feature("threshold", FeatureMeshes.Box("threshold", 1.2f, heightM, depthM), new Vector3(centreX, 0f, 0f), 90f);
                step.transform.SetParent(root.transform, true);
                // marked as the builder marks a spec feature (collection shell, role = its kind), so the follower knows it for a step
                var entity = step.AddComponent<SceneEntity>();
                entity.collection = "shell";
                entity.entityId = "thr_test";
                entity.pointer = "/shell/features/thr_test";
                entity.role = "threshold";
            }
            Bake(root);
            Bounds stepBounds = default;
            bool hasStep = false;
            foreach (var c in root.GetComponentsInChildren<Collider>())
            {
                if (c.GetComponentInParent<SceneEntity>() != null)
                {
                    stepBounds = c.bounds;
                    hasStep = true;
                }
            }
            var corner = new Vector3(centreX + 0.5f * depthM + 0.1f, 0f, 0f);
            var driver = Spawn(new Vector3(1.5f, 0f, 0f), 90f, new List<Vector3> { corner, corner + new Vector3(0f, 0f, 2.0f) }, wheelFriction: 1.0f);
            _created.Add(driver.gameObject);
            var drive = driver.GetComponent<JackalDrive>();
            yield return Steps(50);
            driver.Begin();
            for (result.Steps = 0; result.Steps < 1500 && !driver.Arrived; result.Steps++)
            {
                yield return new WaitForFixedUpdate();
                Physics.SyncTransforms();
                result.MinUpY = Mathf.Min(result.MinUpY, drive.Root.up.y);
                if (hasStep && (driver.Rotating || drive.Position.x > 2.6f && drive.Position.x < 3.6f && drive.Position.z < 0.8f))
                {
                    // diagnostic trace (lane B, 25 Oct): each wheel's plan distance outside the step's bounds; the rule's band is WheelRadiusM + StepClearanceM
                    var wheels = JsonValue.NewArray();
                    foreach (var w in drive.wheels)
                    {
                        wheels.Add(JsonValue.From(System.Math.Round(PlanDistance(w.transform.position, stepBounds), 4)));
                    }
                    result.Trace.Add(JsonValue.NewObject()
                        .Set("step", (long)result.Steps)
                        .Set("x", System.Math.Round(drive.Position.x, 4))
                        .Set("z", System.Math.Round(drive.Position.z, 4))
                        .Set("heading_deg", System.Math.Round(Vector3.SignedAngle(Vector3.forward, drive.Forward, Vector3.up), 2))
                        .Set("speed_m_s", System.Math.Round(Vector3.Dot(drive.Velocity, drive.Forward), 4))
                        .Set("yaw_deg_s", System.Math.Round(drive.YawRateRadS * Mathf.Rad2Deg, 2))
                        .Set("rotating", driver.Rotating)
                        .Set("engagements", (long)driver.StepRuleEngagements)
                        .Set("wheel_on_step", driver.WheelOnStep())
                        .Set("wheel_plan_distance_m", wheels)
                        .Set("up_y", System.Math.Round(drive.Root.up.y, 5)));
                }
                if (driver.Rotating && Mathf.Abs(drive.YawRateRadS * Mathf.Rad2Deg) > 15f && driver.WheelOnStep())
                {
                    result.TurnStepsWithAWheelOnTheStep++;
                }
            }
            result.Arrived = driver.Arrived;
            result.Engagements = driver.StepRuleEngagements;
        }

        /// <summary>
        /// DEC-50: the follower never turns in place while a wheel is on a step; it drives off first. On a 3 cm threshold the rule engages, no turn
        /// happens with a wheel over the step, the Jackal does not tip and it arrives; on the bare floor the rule never engages.
        /// </summary>
        [UnityTest]
        public IEnumerator StepRule_NoTurnInPlaceWithAWheelOnAThreshold_DrivesOffFirst()
        {
            yield return EnsureCalibrated();
            var step = new StepResult();
            yield return TurnPastAThreshold(0.03f, step);
            TearDown();
            SetUp();
            var bare = new StepResult();
            yield return TurnPastAThreshold(0f, bare);
            Report["step_rule"] = JsonValue.NewObject()
                .Set("threshold_m", 0.03)
                .Set("arrived", step.Arrived)
                .Set("steps", (long)step.Steps)
                .Set("engagements", (long)step.Engagements)
                .Set("turn_steps_with_a_wheel_on_the_step", (long)step.TurnStepsWithAWheelOnTheStep)
                .Set("min_up_y", System.Math.Round(step.MinUpY, 4))
                .Set("bare_floor_engagements", (long)bare.Engagements)
                .Set("bare_floor_steps", (long)bare.Steps)
                .Set("trace", step.Trace);
            Assert.GreaterOrEqual(step.Engagements, 1, "the turn began with a wheel over the threshold, so the rule must defer it");
            Assert.AreEqual(0, step.TurnStepsWithAWheelOnTheStep, "the Jackal turned in place with a wheel over the step");
            Assert.Greater(step.MinUpY, 0.9f, "the Jackal tipped crossing the threshold");
            Assert.IsTrue(step.Arrived, $"the Jackal did not arrive in 30 s ({step.Steps} steps)");
            Assert.AreEqual(0, bare.Engagements, "on the bare floor there is no step, so the rule must not engage");
            Assert.IsTrue(bare.Arrived, $"the bare-floor run did not arrive in 30 s ({bare.Steps} steps)");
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
            var json = JsonValue.NewObject().Set("schema_version", "1.0").Set("item", "S3-B25");
            foreach (var entry in Report)
            {
                json.Set(entry.Key, entry.Value);
            }
            Directory.CreateDirectory(outDir);
            File.WriteAllText(Path.Combine(outDir, "jackal_drive.json"), json.ToPrettyString(), new UTF8Encoding(false));
        }
    }
}
