using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using NUnit.Framework;
using SceneLab.V3.Vehicle;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    // S-CAR1 measurements for the car: how hard it really brakes (a_cal is the 5th percentile of
    // the per-launch mean deceleration) and how long the brake takes to bite (t_lat). The test
    // prints one S-CAR1_DECEL line per launch; scripts/stage31_scar1.py turns the log into the
    // frozen numbers. It asserts only that every launch stops: the numbers are the result.
    public sealed class CarBrakingMeasurementTests
    {
        private GameObject _root;

        [TearDown]
        public void TearDown()
        {
            Physics.simulationMode = SimulationMode.FixedUpdate;
            if (_root != null)
            {
                Object.DestroyImmediate(_root);
                _root = null;
            }
        }

        [UnityTest]
        public IEnumerator SCar1MeasuresDecelerationAndLatency()
        {
            foreach (float speed in new[] { 8f, 10f, 12f })
            {
                for (int launch = 0; launch < 5; launch++)
                {
                    yield return Trial("scar1", speed, launch, 6.5f);
                }
            }
        }

        [UnityTest]
        public IEnumerator SCar1ProbesTheBrakeLimit()
        {
            foreach (float target in new[] { 3f, 5f, 8f, 12f })
            {
                yield return Trial("probe", 10f, 0, target);
            }
        }

        private IEnumerator Trial(string label, float speed, int launch, float brakeTarget)
        {
            var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ground.name = "box-ground";
            ground.transform.position = new Vector3(0f, -0.05f, 190f);
            ground.transform.localScale = new Vector3(20f, 0.1f, 400f);
            _root = new GameObject("s-car1-measure-root");
            ground.transform.SetParent(_root.transform, true);

            CarControllerV3 car = CarControllerV3.Build("car_v1", null, null);
            car.transform.SetParent(_root.transform, true);
            car.transform.position = new Vector3(0f, 0.02f + launch * 0.001f, 0f);
            car.commandedSpeedMps = speed;
            car.brakeDecelerationMps2 = brakeTarget;
            car.sensorEnabled = false;

            Physics.simulationMode = SimulationMode.Script;
            Physics.SyncTransforms();
            yield return null;
            int step = 0;
            while (step < 8000 &&
                   Vector3.Dot(car.chassis.linearVelocity, car.transform.forward) < speed - 0.05f)
            {
                car.Tick(0.005f);
                Physics.Simulate(0.005f);
                step++;
                if (step % 50 == 0)
                {
                    yield return null;
                }
            }
            float v0 = Vector3.Dot(car.chassis.linearVelocity, car.transform.forward);
            Assert.That(v0, Is.GreaterThan(speed - 0.5f), "the car did not reach " + speed);
            Vector3 start = car.chassis.position;
            int runUpSteps = step;
            car.ForceStop(true);
            float onset = float.NaN;
            float stopTime = float.NaN;
            float maxSlip = 0f;
            for (int index = 0; index < 4000; index++)
            {
                car.Tick(0.005f);
                Physics.Simulate(0.005f);
                float t = (index + 1) * 0.005f;
                float v = Vector3.Dot(car.chassis.linearVelocity, car.transform.forward);
                maxSlip = Mathf.Max(maxSlip, car.MaxForwardSlip);
                if (float.IsNaN(onset) && v <= v0 - 0.1f)
                {
                    onset = t;
                }
                if (v < 0.01f)
                {
                    stopTime = t;
                    break;
                }
                if (index % 50 == 0)
                {
                    yield return null;
                }
            }
            Assert.IsFalse(float.IsNaN(stopTime), label + " " + speed + " never stopped");
            float distance = Vector3.Dot(car.chassis.position - start, car.transform.forward);
            Vector3 end = car.chassis.position;
            float meanDecel = (v0 - 0.1f) / Mathf.Max(0.01f, stopTime - onset);
            TestContext.WriteLine(string.Format(
                CultureInfo.InvariantCulture,
                "S-CAR1_DECEL label={0} speed={1} launch={2} brake_target={3} v0={4:0.000} " +
                "t_lat={5:0.000} t_stop={6:0.000} mean_decel={7:0.000} stop_distance={8:0.000} " +
                "max_slip={9:0.000} run_up_steps={10} z0={11:0.00} z1={12:0.00} y1={13:0.000} " +
                "x1={14:0.000} grounded={15}",
                label,
                speed,
                launch,
                brakeTarget,
                v0,
                onset,
                stopTime,
                meanDecel,
                distance,
                maxSlip,
                runUpSteps,
                start.z,
                end.z,
                end.y,
                end.x,
                car.wheels[0].isGrounded));
            Object.DestroyImmediate(_root);
            _root = null;
            yield return null;
        }
    }
}
