using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Vehicle;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    // The car's wheel substeps (ConfigureVehicleSubsteps) are a method with no stored state, so a saved episode scene does
    // not carry them (docs/stage31/nonserialised_builder_properties.md, finding 3). S-CAR1's a_cal was measured on a car
    // built at runtime. These tests load the built scene (-sceneLabV3Scene, a capability 8 or 9 scene) and check that the
    // loaded car has the substeps re-applied and brakes like the runtime-built one, at 8, 10 and 12 m/s. The numbers are
    // printed (LOADED_CAR_DECEL ...) so the effect of the fix can be read off the log.
    public sealed class CarLoadedSceneBrakingV3Tests
    {
        private sealed class Measurement
        {
            public float V0;
            public float TLat;
            public float TStop;
            public float MeanDecel;
            public float StopDistance;
        }

        private readonly List<GameObject> _created = new List<GameObject>();

        [TearDown]
        public void TearDown()
        {
            CarControllerV3.ApplyVehicleSubsteps = true;
            Physics.simulationMode = SimulationMode.FixedUpdate;
            // The loaded episode scene stays in the physics world after the test: its street, obstruction and
            // pedestrian then show up to the next test's car (CarSafetyTests failed in the full suite, passed alone).
            TestWorldV3.DestroyBuiltScenes();
            foreach (GameObject created in _created)
            {
                if (created != null)
                {
                    Object.DestroyImmediate(created);
                }
            }
            _created.Clear();
        }

        [UnityTest]
        public IEnumerator LoadedCarHasItsSubstepsReappliedAndRecordsThem()
        {
            CarControllerV3 car = null;
            yield return LoadCar(true, value => car = value);
            JsonValue readBack = car.ReadBackRuntimePhysics();
            readBack.TryGet("vehicle_substeps", out JsonValue substeps);
            Assert.IsNotNull(substeps);
            substeps.TryGet("applied", out JsonValue applied);
            Assert.IsTrue(applied.AsBool, "the loaded car's wheel substeps were not re-applied in Awake");
            substeps.TryGet("steps_below_threshold", out JsonValue below);
            substeps.TryGet("steps_above_threshold", out JsonValue above);
            Assert.AreEqual(CarControllerV3.SubstepsBelowThreshold, (int)below.AsInteger);
            Assert.AreEqual(CarControllerV3.SubstepsAboveThreshold, (int)above.AsInteger);
            TestContext.WriteLine("RUNTIME_PHYSICS car " + readBack.ToPrettyString());
        }

        [UnityTest]
        [Timeout(1800000)]
        public IEnumerator LoadedCarBrakesLikeTheRuntimeBuiltCar()
        {
            foreach (float speed in new[] { 8f, 10f, 12f })
            {
                var reference = new Measurement();
                yield return MeasureRuntimeBuilt(speed, reference);
                CarControllerV3 car = null;
                yield return LoadCar(true, value => car = value);
                var loaded = new Measurement();
                yield return Brake(car, speed, true, loaded);
                Report("loaded_with_fix", speed, loaded);
                Report("runtime_built", speed, reference);
                float ratio = loaded.StopDistance / reference.StopDistance;
                Assert.That(ratio, Is.EqualTo(1f).Within(0.03f),
                    "loaded car stop distance at " + speed + " m/s differs from the runtime-built car: " +
                    loaded.StopDistance + " vs " + reference.StopDistance);
            }
        }

        // What every loaded episode did before the substeps were re-applied.
        [UnityTest]
        [Timeout(1800000)]
        public IEnumerator MeasuresTheLoadedCarWithoutTheSubstepFix()
        {
            foreach (float speed in new[] { 12f, 10f, 8f })
            {
                CarControllerV3 car = null;
                yield return LoadCar(false, value => car = value);
                var loaded = new Measurement();
                yield return Brake(car, speed, true, loaded);
                Report("loaded_without_fix", speed, loaded);
            }
        }

        private static void Report(string label, float speed, Measurement m)
        {
            TestContext.WriteLine(string.Format(
                CultureInfo.InvariantCulture,
                "LOADED_CAR_DECEL label={0} speed={1} v0={2:0.000} t_lat={3:0.000} t_stop={4:0.000} " +
                "mean_decel={5:0.000} stop_distance={6:0.000}",
                label, speed, m.V0, m.TLat, m.TStop, m.MeanDecel, m.StopDistance));
        }

        private IEnumerator LoadCar(bool applySubsteps, System.Action<CarControllerV3> found)
        {
            string scenePath = EditorCommandLine.Value("-sceneLabV3Scene");
            if (string.IsNullOrEmpty(scenePath))
            {
                Assert.Ignore("needs a built scene (-sceneLabV3Scene)");
            }
            CarControllerV3.ApplyVehicleSubsteps = applySubsteps;
            yield return SceneManager.LoadSceneAsync(scenePath);
            yield return null;
            GameObject root = GameObject.Find("SceneLabRoot");
            Assert.IsNotNull(root);
            CarControllerV3 car = root.GetComponentInChildren<CarControllerV3>(true);
            if (car == null)
            {
                Assert.Ignore("the built scene has no car");
            }
            found(car);
        }

        private IEnumerator MeasureRuntimeBuilt(float speed, Measurement result)
        {
            CarControllerV3.ApplyVehicleSubsteps = true;
            var ground = NewGround(new Vector3(0f, -0.05f, 190f));
            CarControllerV3 car = CarControllerV3.Build("car_v1", null, null);
            _created.Add(car.gameObject);
            car.transform.position = new Vector3(0f, 0.02f, 0f);
            yield return Brake(car, speed, false, result);
        }

        private GameObject NewGround(Vector3 position)
        {
            var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ground.name = "box-ground";
            ground.transform.position = position;
            ground.transform.localScale = new Vector3(20f, 0.1f, 400f);
            _created.Add(ground);
            return ground;
        }

        // The loaded car is moved to open ground away from the scene and driven in a straight line.
        private IEnumerator Brake(CarControllerV3 car, float speed, bool moveAway, Measurement result)
        {
            if (moveAway)
            {
                Vector3 origin = new Vector3(1000f, 0.02f, 0f);
                NewGround(new Vector3(1000f, -0.05f, 190f));
                car.chassis.position = origin;
                car.chassis.rotation = Quaternion.identity;
                car.transform.SetPositionAndRotation(origin, Quaternion.identity);
                car.chassis.linearVelocity = Vector3.zero;
                car.chassis.angularVelocity = Vector3.zero;
                car.OnEpisodeBegin();
                // The scene's route is 60 m: at 12 m/s the run-up reaches the goal (and the car stops) before the speed.
                car.ConfigureRoute(380f);
            }
            car.commandedSpeedMps = speed;
            car.brakeDecelerationMps2 = 6.5f;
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
            Assert.That(
                v0,
                Is.GreaterThan(speed - 0.5f),
                "the car did not reach " + speed + " after " + step + " steps; z=" + car.chassis.position.z +
                " asleep=" + car.chassis.IsSleeping() + " kinematic=" + car.chassis.isKinematic +
                " action=" + car.LastAction + " outcome=" + car.OutcomeCode + " commanded=" + car.commandedSpeedMps);
            Vector3 start = car.chassis.position;
            car.ForceStop(true);
            float onset = float.NaN;
            float stopTime = float.NaN;
            for (int index = 0; index < 4000; index++)
            {
                car.Tick(0.005f);
                Physics.Simulate(0.005f);
                float t = (index + 1) * 0.005f;
                float v = Vector3.Dot(car.chassis.linearVelocity, car.transform.forward);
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
            Assert.IsFalse(float.IsNaN(stopTime), speed + " never stopped");
            result.V0 = v0;
            result.TLat = onset;
            result.TStop = stopTime;
            result.MeanDecel = (v0 - 0.1f) / Mathf.Max(0.01f, stopTime - onset);
            result.StopDistance = Vector3.Dot(car.chassis.position - start, car.transform.forward);
            Physics.simulationMode = SimulationMode.FixedUpdate;
            yield return null;
        }
    }
}
