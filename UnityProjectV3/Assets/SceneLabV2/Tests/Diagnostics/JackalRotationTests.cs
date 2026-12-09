// Why the Jackal does not turn in place (S3-B25 T4; diagnostic).
//
// The second real run (jm-r2) drove the straight line and turns on the move well, but a stop-and-rotate never finished: T4's
// closed-loop 90 degree turn ended 45 degrees off after 700 steps and the doorway follower rotated for all 1,500 steps. This
// sweep commands a pure yaw rate (v = 0) and reads back the yaw rate the chassis achieves, over the things that could decide
// it: the wheel and the ground friction (the wheel material combines by the minimum), the commanded rate, the wheel drive
// (the template's damping and force limit against a much stiffer and stronger one, joint friction), and whether the robot
// starts from rest or from a straight run. Nothing asserts a rate: the numbers go to -sceneLabOut/jackal_rotation.json and
// decide the fix. The run only asserts that every configuration was measured.

using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using NUnit.Framework;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V2.DiagnosticTests
{
    public sealed class JackalRotationTests
    {
        private const float StepS = 0.02f;
        private const int SettleSteps = 50;
        private const int RunUpSteps = 40;
        private const int TurnSteps = 150;
        private static readonly Dictionary<string, JsonValue> Report = new Dictionary<string, JsonValue>();
        private readonly List<GameObject> _created = new List<GameObject>();

        [SetUp]
        public void SetUp()
        {
            Time.captureDeltaTime = StepS;
        }

        [TearDown]
        public void TearDown()
        {
            Clear();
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
        }

        private static int Layer(string name)
        {
            int layer = LayerMask.NameToLayer(name);
            Assert.GreaterOrEqual(layer, 0, name);
            return layer;
        }

        private sealed class Config
        {
            public string Name;
            public float GroundMu;
            public float WheelMu;
            public float YawRate;
            public float Damping;
            public float ForceLimit;
            public float JointFriction;
            public bool FromMotion;
            public int Solver = JackalBody.SolverIterations;
        }

        private JackalDrive Build(Config config)
        {
            var groundMaterial = new PhysicsMaterial("diag_ground")
            {
                dynamicFriction = config.GroundMu,
                staticFriction = config.GroundMu,
                frictionCombine = PhysicsMaterialCombine.Average,
            };
            var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ground.name = "ground";
            ground.GetComponent<Collider>().sharedMaterial = groundMaterial;
            ground.transform.position = new Vector3(0f, -0.5f, 0f);
            ground.transform.localScale = new Vector3(60f, 1f, 60f);
            ground.layer = Layer("Support");
            _created.Add(ground);

            GameObject prefab = null;
#if UNITY_EDITOR
            prefab = UnityEditor.AssetDatabase.LoadAssetAtPath<GameObject>(JackalBody.PrefabPath);
#endif
            Assert.IsNotNull(prefab, JackalBody.PrefabPath);
            var holder = new GameObject("robot:jackal_rotation");
            holder.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            _created.Add(holder);
            var driver = JackalAssembler.Assemble(holder, prefab, new JackalAssembler.Options
            {
                WheelFriction = config.WheelMu,
                RobotLayer = Layer("Robot"),
            });
            var drive = holder.GetComponent<JackalDrive>();
            drive.chassis.solverIterations = config.Solver;
            foreach (var wheel in drive.wheels)
            {
                var d = wheel.xDrive;
                d.damping = config.Damping;
                d.forceLimit = config.ForceLimit;
                wheel.xDrive = d;
                wheel.jointFriction = config.JointFriction;
            }
            Physics.SyncTransforms();
            Destroy(driver);
            return drive;
        }

        private IEnumerator Measure(Config config, JsonValue rows)
        {
            var drive = Build(config);
            for (int i = 0; i < SettleSteps; i++)
            {
                yield return new WaitForFixedUpdate();
            }
            if (config.FromMotion)
            {
                for (int i = 0; i < RunUpSteps; i++)
                {
                    drive.Command(0.5f, 0f);
                    yield return new WaitForFixedUpdate();
                }
            }
            Vector3 start = drive.Position;
            float yawStart = drive.Root.eulerAngles.y;
            float unwrapped = 0f;
            float previous = yawStart;
            var series = new List<float>();
            float yaw50 = 0f;
            float minUp = 1f;
            int groundedMin = 4;
            float peakSpeed = 0f;
            for (int step = 0; step < TurnSteps; step++)
            {
                drive.Command(0f, config.YawRate);
                yield return new WaitForFixedUpdate();
                float now = drive.Root.eulerAngles.y;
                unwrapped += Mathf.DeltaAngle(previous, now);
                previous = now;
                if (step == 49)
                {
                    yaw50 = unwrapped;
                }
                if (step % 25 == 24)
                {
                    series.Add(unwrapped);
                }
                minUp = Mathf.Min(minUp, drive.Root.up.y);
                peakSpeed = Mathf.Max(peakSpeed, drive.Velocity.magnitude);
                int grounded = 0;
                foreach (var contact in drive.contacts)
                {
                    grounded += contact.Consume() ? 1 : 0;
                }
                groundedMin = Mathf.Min(groundedMin, grounded);
            }
            float left = 0.5f * (WheelMS(drive, 0) + WheelMS(drive, 2));
            float right = 0.5f * (WheelMS(drive, 1) + WheelMS(drive, 3));
            float lastRate = (unwrapped - yaw50) * Mathf.Deg2Rad / ((TurnSteps - 50) * StepS);
            float firstRate = yaw50 * Mathf.Deg2Rad / (50 * StepS);
            var yawSeries = JsonValue.NewArray();
            foreach (float value in series)
            {
                yawSeries.Add(JsonValue.From(System.Math.Round(value, 2)));
            }
            rows.Add(JsonValue.NewObject()
                .Set("name", config.Name)
                .Set("ground_mu", (double)config.GroundMu)
                .Set("wheel_mu", (double)config.WheelMu)
                .Set("effective_mu", (double)Mathf.Min(config.GroundMu, config.WheelMu))
                .Set("commanded_yaw_rate_rad_s", (double)config.YawRate)
                .Set("drive_damping", (double)config.Damping)
                .Set("drive_force_limit_nm", (double)config.ForceLimit)
                .Set("joint_friction", (double)config.JointFriction)
                .Set("solver_iterations", (long)config.Solver)
                .Set("from_motion", config.FromMotion)
                .Set("yaw_rate_first_1s_rad_s", System.Math.Round(firstRate, 4))
                .Set("yaw_rate_last_2s_rad_s", System.Math.Round(lastRate, 4))
                .Set("efficiency_last_2s", System.Math.Round(lastRate / config.YawRate, 4))
                .Set("yaw_deg_every_0_5s", yawSeries)
                .Set("left_wheels_m_s", System.Math.Round(left, 4))
                .Set("right_wheels_m_s", System.Math.Round(right, 4))
                .Set("centre_drift_m", System.Math.Round((drive.Position - start).magnitude, 4))
                .Set("peak_speed_m_s", System.Math.Round(peakSpeed, 4))
                .Set("min_up_y", System.Math.Round(minUp, 4))
                .Set("min_wheels_grounded", (long)groundedMin));
            Clear();
        }

        private sealed class LawRun
        {
            public string Name;
            public float TurnDeg;
            public bool Settled;
            public int Steps;
            public float FinalErrorDeg;
            public float OvershootDeg;
            public float PeakRateRadS;
        }

        private IEnumerator Converge(Config config, float turnDeg, LawRun run)
        {
            var drive = Build(config);
            for (int i = 0; i < SettleSteps; i++)
            {
                yield return new WaitForFixedUpdate();
            }
            Vector3 heading0 = drive.Forward;
            Vector3 target = Quaternion.AngleAxis(turnDeg, Vector3.up) * heading0;
            int settled = 0;
            float overshoot = 0f;
            float peak = 0f;
            for (run.Steps = 0; run.Steps < 600 && settled < 25; run.Steps++)
            {
                float error = Vector3.SignedAngle(drive.Forward, target, Vector3.up);
                drive.Command(0f, JackalDriver.RotationCommand(error, drive.YawRateRadS));
                yield return new WaitForFixedUpdate();
                settled = Mathf.Abs(error) <= JackalBody.RotateDoneDeg ? settled + 1 : 0;
                peak = Mathf.Max(peak, Mathf.Abs(drive.YawRateRadS));
                // overshoot: the error has changed sign (the robot passed the target)
                if (Mathf.Sign(error) != Mathf.Sign(turnDeg) && Mathf.Abs(error) > overshoot)
                {
                    overshoot = Mathf.Abs(error);
                }
            }
            run.Settled = settled >= 25;
            drive.Command(0f, 0f);
            for (int i = 0; i < 100; i++)
            {
                yield return new WaitForFixedUpdate();
            }
            run.FinalErrorDeg = Vector3.Angle(drive.Forward, target);
            run.OvershootDeg = overshoot;
            run.PeakRateRadS = peak;
            Clear();
        }

        [UnityTest]
        public IEnumerator Jackal_RotationLaw_ConvergesAcrossFriction()
        {
            var rows = JsonValue.NewArray();
            var problems = new List<string>();
            foreach (float ground in new[] { 0.6f, 2.0f })
            {
                foreach (float wheel in new[] { 0.3f, 1.0f, 1.5f })
                {
                    foreach (float turn in new[] { 45f, 90f, 180f, -90f })
                    {
                        var config = new Config
                        {
                            Name = $"law_mu{ground:0.0}_w{wheel:0.0}_turn{turn:0}",
                            GroundMu = ground,
                            WheelMu = wheel,
                            Damping = JackalBody.DriveDamping,
                            ForceLimit = JackalBody.DriveForceLimitNm,
                            JointFriction = JackalBody.JointFriction,
                        };
                        var run = new LawRun { Name = config.Name, TurnDeg = turn };
                        yield return Converge(config, turn, run);
                        rows.Add(JsonValue.NewObject()
                            .Set("name", run.Name)
                            .Set("ground_mu", (double)ground)
                            .Set("wheel_mu", (double)wheel)
                            .Set("effective_mu", (double)Mathf.Min(ground, wheel))
                            .Set("turn_deg", (double)turn)
                            .Set("settled", run.Settled)
                            .Set("steps_to_settle", (long)run.Steps)
                            .Set("seconds_to_settle", System.Math.Round(run.Steps * StepS, 2))
                            .Set("final_error_deg_after_2s", System.Math.Round(run.FinalErrorDeg, 3))
                            .Set("overshoot_deg", System.Math.Round(run.OvershootDeg, 3))
                            .Set("peak_yaw_rate_rad_s", System.Math.Round(run.PeakRateRadS, 3)));
                        if (!run.Settled || run.FinalErrorDeg >= 3f)
                        {
                            problems.Add($"{run.Name}: settled {run.Settled} after {run.Steps} steps, final error {run.FinalErrorDeg} degrees");
                        }
                    }
                }
            }
            Report["law_rows"] = rows;
            Assert.IsEmpty(problems, string.Join("\n", problems));
        }

        private static float WheelMS(JackalDrive drive, int index)
        {
            return drive.WheelJointVelocity(index) * drive.WheelSign(index) * JackalBody.WheelRadiusM;
        }

        private static void Destroy(JackalDriver driver)
        {
            // The follower would command the wheels; the sweep drives them itself.
            Object.DestroyImmediate(driver);
        }

        [UnityTest]
        public IEnumerator Jackal_InPlaceRotation_Sweep()
        {
            var rows = JsonValue.NewArray();
            int count = 0;
            foreach (bool motion in new[] { false, true })
            {
                foreach (float rate in new[] { 0.5f, 1.5f })
                {
                    foreach (float ground in new[] { 2.0f, 0.8f })
                    {
                        foreach (float wheel in new[] { 1.5f, 0.5f })
                        {
                            // the template's drive, a much stiffer and stronger one, and the template's without joint friction
                            var drives = new[]
                            {
                                new[] { JackalBody.DriveDamping, JackalBody.DriveForceLimitNm, JackalBody.JointFriction },
                                new[] { 5000f, 200f, JackalBody.JointFriction },
                                new[] { JackalBody.DriveDamping, JackalBody.DriveForceLimitNm, 0f },
                            };
                            foreach (var drive in drives)
                            {
                                var config = new Config
                                {
                                    Name = $"mu{ground:0.0}_w{wheel:0.0}_rate{rate:0.0}_d{drive[0]:0}_f{drive[1]:0}_j{drive[2]:0.00}_{(motion ? "moving" : "rest")}",
                                    GroundMu = ground,
                                    WheelMu = wheel,
                                    YawRate = rate,
                                    Damping = drive[0],
                                    ForceLimit = drive[1],
                                    JointFriction = drive[2],
                                    FromMotion = motion,
                                };
                                yield return Measure(config, rows);
                                count++;
                            }
                        }
                    }
                }
            }
            // The solver and a harder commanded turn, on the template's drive and a good floor.
            foreach (int solver in new[] { 8, 40 })
            {
                var config = new Config
                {
                    Name = $"solver{solver}",
                    GroundMu = 2.0f,
                    WheelMu = 1.5f,
                    YawRate = 1.0f,
                    Damping = JackalBody.DriveDamping,
                    ForceLimit = JackalBody.DriveForceLimitNm,
                    JointFriction = JackalBody.JointFriction,
                    Solver = solver,
                };
                yield return Measure(config, rows);
                count++;
            }
            Report["rows"] = rows;
            Report["configurations"] = JsonValue.From((long)count);
            Assert.AreEqual(rows.Count, count);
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
            var json = JsonValue.NewObject().Set("schema_version", "1.0").Set("item", "S3-B25 Jackal in-place rotation");
            foreach (var entry in Report)
            {
                json.Set(entry.Key, entry.Value);
            }
            Directory.CreateDirectory(outDir);
            File.WriteAllText(Path.Combine(outDir, "jackal_rotation.json"), json.ToPrettyString(), new UTF8Encoding(false));
        }
    }
}
