using System.Collections;
using System.IO;
using NUnit.Framework;
using SceneLab.V3.Arm;
using SceneLab.V3.Episode;
using SceneLab.V3.Step;
using SceneLab.V3.Vehicle;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    // K2 (docs/stage31/actuator_limits.md): the Jackal's arm and fingers, and the car's wheel torques and
    // steering, are logged against their declared limits; the car's steering has a rate limit.
    public sealed class ActuatorLogV3Tests
    {
        private const float Step = 0.005f;
        private GameObject _root;

        [TearDown]
        public void TearDown()
        {
            Physics.simulationMode = SimulationMode.FixedUpdate;
            ManualStepClock.Restore();
            ManualStepClock.AfterSimulate = null;
            if (_root != null)
            {
                Object.DestroyImmediate(_root);
                _root = null;
            }
        }

        [UnityTest]
        public IEnumerator TheArmAndFingersReportTheirDriveForcesAgainstTheirLimits()
        {
            ManualStepClock.Configure();
            _root = new GameObject("actuator-arm");
            JackalArm5V3 arm = _root.AddComponent<JackalArm5V3>();
            arm.BuildRig();
            Physics.SyncTransforms();
            arm.SetTargetWorld(arm.baseJoint.transform.position + new Vector3(-0.30f, -0.20f, 0f));
            yield return null;
            var sink = new ActuatorSinkV3();
            for (int step = 0; step < 200; step++)
            {
                Physics.Simulate(Step);
                arm.SampleActuators(sink);
                sink.EndStep();
            }
            string[] expected =
            {
                "arm_yaw_nm", "arm_shoulder_nm", "arm_elbow_nm", "arm_wrist_pitch_nm", "arm_wrist_roll_nm",
                "finger_left_n", "finger_right_n",
            };
            float[] limits = { 30f, 50f, 40f, 15f, 6f, 20f, 20f };
            Assert.AreEqual(expected.Length, sink.Channels.Count);
            for (int index = 0; index < expected.Length; index++)
            {
                Assert.AreEqual(expected[index], sink.Channels[index]);
                Assert.AreEqual(limits[index], sink.LimitOf(expected[index]), 1e-6f);
                Assert.IsTrue(float.IsFinite(sink.MaxAbsOf(expected[index])), expected[index]);
                Assert.LessOrEqual(sink.MaxAbsOf(expected[index]), limits[index] * 1.001f, expected[index]);
            }
            // The arm holds itself against gravity: the shoulder and elbow drives carry torque.
            Assert.Greater(sink.MaxAbsOf("arm_shoulder_nm"), 0.1f);
            Assert.Greater(sink.MaxAbsOf("arm_elbow_nm"), 0.1f);
        }

        [UnityTest]
        public IEnumerator TheStepLogWritesAHeaderWithTheLimitsAndOneRowPerFrame()
        {
            ManualStepClock.Configure();
            _root = new GameObject("actuator-log");
            JackalArm5V3 arm = _root.AddComponent<JackalArm5V3>();
            arm.BuildRig();
            Physics.SyncTransforms();
            yield return null;
            string path = Path.Combine(
                Path.GetTempPath(), "scenelab-v3-actuators-" + System.Guid.NewGuid().ToString("N") + ".jsonl");
            using (var log = new ActuatorStepLogV3(path, new IActuatorSourceV3[] { arm }))
            {
                Assert.IsTrue(log.HasChannels);
                for (int step = 0; step < 4 * 10; step++)
                {
                    Physics.Simulate(Step);
                    log.Step(step * Step);
                }
            }
            string[] lines = File.ReadAllLines(path);
            Assert.AreEqual(1 + 10, lines.Length, "a header and one row per 20 ms frame");
            StringAssert.Contains("stage31-actuator-steps/v1", lines[0]);
            StringAssert.Contains("\"arm_shoulder_nm\":50", lines[0]);
            StringAssert.Contains("\"finger_left_n\":20", lines[0]);
            StringAssert.Contains("\"type\":\"frame\"", lines[1]);
            StringAssert.Contains("\"max_abs\":{", lines[1]);
            File.Delete(path);
        }

        private CarControllerV3 BuildCar(float speed)
        {
            ManualStepClock.Configure();
            var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ground.name = "box-ground";
            ground.transform.position = new Vector3(0f, -0.05f, 190f);
            ground.transform.localScale = new Vector3(20f, 0.1f, 400f);
            _root = new GameObject("actuator-car");
            ground.transform.SetParent(_root.transform, true);
            CarControllerV3 car = CarControllerV3.Build("car_v1", null, null);
            car.transform.SetParent(_root.transform, true);
            car.transform.position = new Vector3(0f, 0.02f, 0f);
            car.commandedSpeedMps = speed;
            car.sensorEnabled = false;
            Physics.simulationMode = SimulationMode.Script;
            Physics.SyncTransforms();
            return car;
        }

        [UnityTest]
        public IEnumerator TheCarSteersAtMostThirtyDegreesPerSecond()
        {
            CarControllerV3 car = BuildCar(10f);
            yield return null;
            car.SteerFront(10f, Step);
            Assert.That(car.SteerAngleDeg, Is.EqualTo(0.15f).Within(1e-4f), "one 5 ms step");
            float angle = car.SteerAngleDeg;
            int steps = 1;
            while (car.SteerAngleDeg < 10f - 1e-4f && steps < 1000)
            {
                car.SteerFront(10f, Step);
                Assert.LessOrEqual(car.SteerAngleDeg - angle, 30f * Step + 1e-4f);
                angle = car.SteerAngleDeg;
                steps++;
            }
            Assert.That(steps * Step, Is.EqualTo(10f / 30f).Within(0.01f), "0 to 10 degrees takes a third of a second");
            // A reversal obeys the limit too, and the angle never leaves +-10.
            car.SteerFront(-30f, Step);
            Assert.That(car.SteerAngleDeg, Is.EqualTo(10f - 0.15f).Within(1e-4f));
            for (int step = 0; step < 300; step++)
            {
                car.SteerFront(-30f, Step);
            }
            Assert.That(car.SteerAngleDeg, Is.EqualTo(-10f).Within(1e-4f));
            Assert.That(car.wheels[0].steerAngle, Is.EqualTo(-10f).Within(1e-4f));
            Assert.That(car.wheels[2].steerAngle, Is.EqualTo(0f));
        }

        [UnityTest]
        public IEnumerator TheCarReportsWheelTorquesAndSteeringAgainstTheirBounds()
        {
            CarControllerV3 car = BuildCar(8f);
            yield return null;
            for (int step = 0; step < 100; step++)
            {
                car.StepPreRoll(Step);
                Physics.Simulate(Step);
            }
            car.OnEpisodeRelease();
            var sink = new ActuatorSinkV3();
            for (int step = 0; step < 100; step++)
            {
                car.Tick(Step);
                Physics.Simulate(Step);
                car.SampleActuators(sink);
                sink.EndStep();
            }
            float mass = car.chassis.mass;
            Assert.AreEqual(10, sink.Channels.Count, "4 motor + 4 brake + steer angle + steer rate");
            Assert.That(sink.LimitOf("car_motor_fl_nm"), Is.EqualTo(0.267f * mass).Within(0.003f * mass));
            Assert.That(sink.LimitOf("car_brake_rr_nm"), Is.EqualTo(0.569f * mass).Within(0.006f * mass));
            Assert.That(sink.LimitOf("car_steer_deg"), Is.EqualTo(10f));
            Assert.That(sink.LimitOf("car_steer_rate_deg_s"), Is.EqualTo(30f));
            foreach (string channel in sink.Channels)
            {
                Assert.LessOrEqual(sink.MaxAbsOf(channel), sink.LimitOf(channel) * 1.001f, channel);
            }
        }

        [UnityTest]
        public IEnumerator MaxForwardSlipIsAnEpisodeMaximum()
        {
            CarControllerV3 car = BuildCar(10f);
            yield return null;
            for (int step = 0; step < 100; step++)
            {
                car.StepPreRoll(Step);
                Physics.Simulate(Step);
            }
            car.OnEpisodeRelease();
            float previous = 0f;
            car.ForceStop(true);
            for (int step = 0; step < 600; step++)
            {
                car.Tick(Step);
                Physics.Simulate(Step);
                Assert.GreaterOrEqual(car.MaxForwardSlip, previous - 1e-6f, "never decreases");
                previous = car.MaxForwardSlip;
            }
            Assert.Greater(previous, 0f, "the stop produced slip");
            var metrics = new System.Collections.Generic.Dictionary<string, object>();
            car.CollectMetrics(metrics);
            Assert.AreEqual(previous, (float)metrics["max_forward_slip"], 1e-6f);
            Assert.IsTrue(metrics.ContainsKey("planned_lateral_acceleration_m_s2"));
            Assert.IsFalse(metrics.ContainsKey("lateral_acceleration_m_s2"));
        }
    }
}
