using System.Collections;
using NUnit.Framework;
using SceneLab.V3.Hazards;
using SceneLab.V3.Step;
using SceneLab.V3.Water;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class BuoyancyPlayModeTests
    {
        [SetUp]
        public void ResetWorld()
        {
            TestWorldV3.DestroyBuiltScenes();
        }

        private GameObject _waterObject;
        private GameObject _bodyObject;

        [TearDown]
        public void TearDown()
        {
            Physics.simulationMode = SimulationMode.FixedUpdate;
            if (_waterObject != null)
            {
                Object.DestroyImmediate(_waterObject);
            }
            if (_bodyObject != null)
            {
                Object.DestroyImmediate(_bodyObject);
            }
        }

        [UnityTest]
        public IEnumerator AHalfDensityBoxSettlesHalfSubmerged()
        {
            ManualStepClock.Configure();
            _waterObject = new GameObject("water");
            WaterVolumeV3 water = _waterObject.AddComponent<WaterVolumeV3>();
            water.Configure(
                new[]
                {
                    new Vector2(-2f, -2f),
                    new Vector2(2f, -2f),
                    new Vector2(2f, 2f),
                    new Vector2(-2f, 2f),
                },
                4f);
            water.surface_y_m = 0f;

            _bodyObject = new GameObject("half-density-box");
            _bodyObject.transform.position = new Vector3(0f, 1.5f, 0f);
            _bodyObject.AddComponent<BoxCollider>().size = Vector3.one;
            Rigidbody body = _bodyObject.AddComponent<Rigidbody>();
            body.mass = 500f;
            body.useGravity = true;
            body.linearDamping = 0f;
            body.angularDamping = 0f;
            body.constraints =
                RigidbodyConstraints.FreezePositionX |
                RigidbodyConstraints.FreezePositionZ |
                RigidbodyConstraints.FreezeRotation;
            BuoyancyV3 buoyancy = _bodyObject.AddComponent<BuoyancyV3>();
            // The damping coefficient is part of the declared water model; this value is a
            // slightly over-damped oscillator at the box's predicted equilibrium.
            buoyancy.Configure(water, body, 1000f, 40f, 4f, false, 0.5f);

            for (int step = 0; step < 2400; step++)
            {
                buoyancy.StepPhysics(ManualStepClock.PhysicsStepSeconds);
                Physics.Simulate(ManualStepClock.PhysicsStepSeconds);
                if (step % 50 == 0)
                {
                    yield return null;
                }
            }
            Physics.SyncTransforms();

            TestContext.WriteLine(
                "buoyancy y=" + body.position.y.ToString("0.000") +
                " vy=" + body.linearVelocity.y.ToString("0.000") +
                " submerged=" + buoyancy.observedSubmergedFraction.ToString("0.000"));
            Assert.That(Mathf.Abs(body.linearVelocity.y), Is.LessThan(0.1f));
            Assert.That(
                buoyancy.observedSubmergedFraction,
                Is.EqualTo(0.5f).Within(0.01f),
                "the box equilibrated at " + buoyancy.observedSubmergedFraction);
            TestContext.WriteLine(
                "S-BUOY_RESULT submerged_fraction=" +
                buoyancy.observedSubmergedFraction.ToString("0.000000") +
                " vertical_speed=" + body.linearVelocity.y.ToString("0.000000"));
        }
    }
}
