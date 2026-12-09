using System.Collections;
using NUnit.Framework;
using SceneLab.V3.Step;
using SceneLab.V3.Vehicle;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    // DEC-81: the car stands on its parking brake through the pre-roll and starts the episode already
    // moving at the commanded speed, with its wheels spinning to match: no run-up, no slip transient.
    public sealed class CarRollingStartV3Tests
    {
        private const float Step = 0.005f;
        private GameObject _root;

        [TearDown]
        public void TearDown()
        {
            Physics.simulationMode = SimulationMode.FixedUpdate;
            ManualStepClock.Restore();
            if (_root != null)
            {
                Object.DestroyImmediate(_root);
                _root = null;
            }
        }

        private CarControllerV3 BuildCar(float speed)
        {
            ManualStepClock.Configure();
            var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ground.name = "box-ground";
            ground.transform.position = new Vector3(0f, -0.05f, 190f);
            ground.transform.localScale = new Vector3(20f, 0.1f, 400f);
            _root = new GameObject("rolling-start-root");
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

        private static float SlipOf(CarControllerV3 car) =>
            car.wheels[0].GetGroundHit(out WheelHit hit) ? hit.forwardSlip : float.NaN;

        private static float Forward(CarControllerV3 car) =>
            Vector3.Dot(car.chassis.linearVelocity, car.transform.forward);

        [UnityTest]
        public IEnumerator TheCarStandsStillThroughThePreRoll([Values(8f, 12f)] float speed)
        {
            CarControllerV3 car = BuildCar(speed);
            yield return null;
            for (int step = 0; step < 400; step++)
            {
                car.StepPreRoll(Step);
                Physics.Simulate(Step);
            }
            Assert.That(car.chassis.linearVelocity.magnitude, Is.LessThan(0.05f));
            Assert.That(car.chassis.position.z, Is.EqualTo(0f).Within(0.05f));
            Assert.That(car.ReleasedSpeedMps, Is.LessThan(0f), "nothing is released before t = 0");
        }

        [UnityTest]
        public IEnumerator TheCarKeeps95PercentOfTheCommandFromTheReleaseAndIsWithin2PercentByHalfASecond(
            [Values(8f, 10f, 12f)] float speed)
        {
            CarControllerV3 car = BuildCar(speed);
            yield return null;
            for (int step = 0; step < 400; step++)
            {
                car.StepPreRoll(Step);
                Physics.Simulate(Step);
            }
            float restHeight = car.chassis.position.y;
            car.OnEpisodeRelease();
            Assert.That(car.ReleasedSpeedMps, Is.EqualTo(speed).Within(1e-4f));
            float worstPitchDeg = 0f;
            float worstLift = 0f;
            float worstVertical = 0f;
            float slowest = float.MaxValue;
            for (int step = 0; step < 100; step++)
            {
                car.Tick(Step);
                Physics.Simulate(Step);
                slowest = Mathf.Min(slowest, Forward(car));
                TestContext.WriteLine(
                    "ROLLING_TRACE speed=" + speed + " step=" + step + " v=" + Forward(car).ToString("0.0000") +
                    " rpm=" + car.wheels[0].rotationSpeed.ToString("0.0") +
                    " slip=" + SlipOf(car).ToString("0.000"));
                worstPitchDeg = Mathf.Max(
                    worstPitchDeg,
                    Mathf.Abs(Mathf.DeltaAngle(car.transform.eulerAngles.x, 0f)),
                    Mathf.Abs(Mathf.DeltaAngle(car.transform.eulerAngles.z, 0f)));
                worstLift = Mathf.Max(worstLift, car.chassis.position.y - restHeight);
                worstVertical = Mathf.Max(worstVertical, Mathf.Abs(car.chassis.linearVelocity.y));
            }
            // The wheels leave the brake spinning at the road speed: no slip transient, no speed loss.
            Assert.That(slowest, Is.GreaterThanOrEqualTo(0.98f * speed), "speed in [0, 0.5] s");
            Assert.That(car.RollingMinSpeedMps, Is.EqualTo(slowest).Within(0.05f), "the reported dip");
            Assert.That(Forward(car), Is.EqualTo(speed).Within(0.02f * speed), "speed at t = 0.5 s");
            Assert.That(worstLift, Is.LessThan(0.03f), "the car left the ground");
            Assert.That(worstVertical, Is.LessThan(0.3f), "the car jolted vertically");
            Assert.That(worstPitchDeg, Is.LessThan(1.5f), "the car pitched or rolled");
            foreach (WheelCollider wheel in car.wheels)
            {
                Assert.IsTrue(wheel.isGrounded);
            }
        }

        [UnityTest]
        public IEnumerator TheCarKeepsItsSpeedForTwoSeconds([Values(8f, 12f)] float speed)
        {
            CarControllerV3 car = BuildCar(speed);
            yield return null;
            for (int step = 0; step < 400; step++)
            {
                car.StepPreRoll(Step);
                Physics.Simulate(Step);
            }
            car.OnEpisodeRelease();
            float slowest = float.MaxValue;
            for (int step = 0; step < 400; step++)
            {
                car.Tick(Step);
                Physics.Simulate(Step);
                slowest = Mathf.Min(slowest, Forward(car));
                if (step % 100 == 0)
                {
                    yield return null;
                }
            }
            Assert.That(slowest, Is.GreaterThan(0.95f * speed), "the cruise controller held the command");
        }
    }
}
