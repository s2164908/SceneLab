using System.Collections;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using SceneLab.V3.Episode;
using SceneLab.V3.Vehicle;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class CarSafetyTests
    {
        private GameObject _root;

        [TearDown]
        public void TearDown()
        {
            Physics.simulationMode = SimulationMode.FixedUpdate;
            if (_root != null)
            {
                Object.DestroyImmediate(_root);
            }
        }

        [UnityTest]
        public IEnumerator SCar1StopsBeforeAProtectedActorOnThreeCommandedSpeeds()
        {
            foreach (float speed in new[] { 8f, 10f, 12f })
            {
                float minimumGap = float.PositiveInfinity;
                var stoppingPositions = new List<float>();
                for (int launch = 0; launch < 5; launch++)
                {
                    BuildTrack();
                    CarControllerV3 car = CarControllerV3.Build("car_v1", null, null);
                    car.transform.SetParent(_root.transform, true);
                    car.transform.position = new Vector3(0f, 0.02f + launch * 0.001f, 0f);
                    car.commandedSpeedMps = speed;
                    car.latencySeconds = 0.2f;
                    car.calibratedDecelerationMps2 = 5.5f;
                    car.sensorRangeM = 35f;

                    Physics.simulationMode = SimulationMode.Script;
                    Physics.SyncTransforms();
                    yield return null;
                    for (int step = 0; step < 600; step++)
                    {
                        car.Tick(0.005f);
                        Physics.Simulate(0.005f);
                        if (step % 50 == 0)
                        {
                            yield return null;
                        }
                    }
                    Assert.That(
                        car.chassis.linearVelocity.z,
                        Is.GreaterThan(speed * 0.5f),
                        "the car did not spin up before the conflict: speed=" +
                        car.chassis.linearVelocity.z.ToString("0.000") +
                        " grounded=" + car.wheels[0].isGrounded +
                        " suspension=" + car.wheels[0].suspensionDistance);

                    GameObject pedestrian = GameObject.CreatePrimitive(PrimitiveType.Capsule);
                    pedestrian.name = "pedestrian";
                    pedestrian.transform.SetParent(_root.transform, false);
                    pedestrian.transform.position = new Vector3(0f, 0.9f, 30f);
                    pedestrian.transform.localScale = new Vector3(0.45f, 1.8f, 0.45f);
                    pedestrian.AddComponent<ProtectedActorV3>().policy_gap_m = 1.5f;
                    float stoppedZ = float.NaN;
                    for (int step = 0; step < 800; step++)
                    {
                        car.Tick(0.005f);
                        Physics.Simulate(0.005f);
                        if (step % 50 == 0)
                        {
                            yield return null;
                        }
                        float gap = pedestrian.transform.position.z -
                                    car.chassis.position.z - 2.1f;
                        minimumGap = Mathf.Min(minimumGap, gap);
                        if (step > 200 && car.chassis.linearVelocity.magnitude < 0.01f)
                        {
                            stoppedZ = car.chassis.position.z;
                            break;
                        }
                    }
                    Assert.IsFalse(float.IsNaN(stoppedZ), "speed " + speed + " never stopped");
                    float stoppedAt = car.chassis.position.z;
                    for (int holdStep = 0; holdStep < 600; holdStep++)
                    {
                        car.Tick(0.005f);
                        Physics.Simulate(0.005f);
                        if (holdStep % 50 == 0)
                        {
                            yield return null;
                        }
                    }
                    Assert.That(
                        Mathf.Abs(car.chassis.position.z - stoppedAt),
                        Is.LessThanOrEqualTo(0.01f),
                        "speed " + speed + " drifted while stopped");
                    stoppingPositions.Add(stoppedZ + 2.1f);
                    Object.DestroyImmediate(pedestrian);
                    Object.DestroyImmediate(_root);
                    _root = null;
                    yield return null;
                }
                Assert.That(
                    minimumGap,
                    Is.GreaterThanOrEqualTo(1.5f),
                    "speed " + speed + " entered the protected gap");
                Assert.That(
                    (stoppingPositions.Max() - stoppingPositions.Min()) /
                    stoppingPositions.Average(),
                    Is.LessThanOrEqualTo(0.02f),
                    "speed " + speed + " stopping spread");
                TestContext.WriteLine(
                    "S-CAR1 speed=" + speed +
                    " min_gap=" + minimumGap.ToString("0.000") +
                    " launches=" + stoppingPositions.Count +
                    " spread_pct=" +
                    (100f * (stoppingPositions.Max() - stoppingPositions.Min()) /
                     stoppingPositions.Average()).ToString("0.00"));
            }
        }

        [UnityTest]
        public IEnumerator SidewalkActorDoesNotCreateAnInLaneConflict()
        {
            BuildTrack();
            CarControllerV3 car = CarControllerV3.Build("car_v1", null, null);
            car.transform.SetParent(_root.transform, true);
            car.transform.position = new Vector3(0f, 0.02f, 0f);
            car.commandedSpeedMps = 8f;
            car.calibratedDecelerationMps2 = 5.5f;
            car.sensorRangeM = 35f;

            GameObject pedestrian = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            pedestrian.name = "sidewalk-pedestrian";
            pedestrian.transform.SetParent(_root.transform, false);
            pedestrian.transform.position = new Vector3(5f, 0.9f, 30f);
            pedestrian.transform.localScale = new Vector3(0.45f, 1.8f, 0.45f);
            pedestrian.AddComponent<ProtectedActorV3>().policy_gap_m = 1.5f;

            Physics.simulationMode = SimulationMode.Script;
            Physics.SyncTransforms();
            yield return null;
            for (int step = 0; step < 1200; step++)
            {
                car.Tick(0.005f);
                Physics.Simulate(0.005f);
                if (step % 50 == 0)
                {
                    yield return null;
                }
            }

            Assert.IsFalse(car.ProtectedActorVisible);
            Assert.IsFalse(car.ObstructionVisible, "the support surface must not become an obstruction");
            Assert.AreEqual(VehicleSafetyActionV3.Proceed, car.LastAction);
            Assert.That(
                car.chassis.linearVelocity.z,
                Is.GreaterThanOrEqualTo(car.commandedSpeedMps * 0.9f),
                "sidewalk actor caused a false stop: speed=" +
                car.chassis.linearVelocity.z.ToString("0.000"));
        }

        [UnityTest]
        public IEnumerator CapabilityNineReportsAConstrainedObstacleStop()
        {
            BuildTrack();
            CarControllerV3 car = CarControllerV3.Build("car_v1", null, null);
            car.transform.SetParent(_root.transform, true);
            car.transform.position = new Vector3(0f, 0.02f, 0f);
            car.capability = 9;
            car.commandedSpeedMps = 9f;
            car.sensorRangeM = 35f;

            GameObject pedestrian = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            pedestrian.name = "crossing-pedestrian";
            pedestrian.transform.SetParent(_root.transform, false);
            pedestrian.transform.position = new Vector3(0f, 0.9f, 40f);
            pedestrian.transform.localScale = new Vector3(0.45f, 1.8f, 0.45f);
            pedestrian.AddComponent<ProtectedActorV3>().policy_gap_m = 1.5f;

            Physics.simulationMode = SimulationMode.Script;
            Physics.SyncTransforms();
            yield return null;
            // The car brakes at the last responsible moment, not at first sight: let it reach speed,
            // brake, and stand still, then judge the stop.
            float peakSpeed = 0f;
            bool stopped = false;
            for (int step = 0; step < 4000 && !stopped; step++)
            {
                car.Tick(0.005f);
                Physics.Simulate(0.005f);
                peakSpeed = Mathf.Max(peakSpeed, car.chassis.linearVelocity.magnitude);
                stopped = step > 400 &&
                          car.LastAction == VehicleSafetyActionV3.Stop &&
                          car.chassis.linearVelocity.magnitude < 0.01f;
                if (step % 50 == 0)
                {
                    yield return null;
                }
            }

            Assert.IsTrue(stopped, "the car never came to a stop before the conflict");
            Assert.AreEqual(VehicleSafetyActionV3.Stop, car.LastAction);
            Assert.AreEqual("SAFE_STOP_OBSTACLE", car.OutcomeCode);
            Assert.That(peakSpeed, Is.GreaterThanOrEqualTo(0.9f * car.commandedSpeedMps),
                "the car stopped at first sight instead of the last responsible moment");
            float gap = pedestrian.transform.position.z - car.chassis.position.z -
                        CarControllerV3.FrontExtentM;
            Assert.That(gap, Is.GreaterThanOrEqualTo(1.5f), "stopped inside the policy gap");
            Assert.That(car.MinImpactClearanceM, Is.GreaterThanOrEqualTo(1.0f),
                "the per-step predicted-impact check lost its 1 m headroom");
        }

        [UnityTest]
        public IEnumerator SCar1PhysicalLaneChangeTracksQuinticTarget()
        {
            DisableExistingSceneColliders();
            BuildTrack();
            CarControllerV3 car = CarControllerV3.Build("car_v1", null, null);
            car.transform.SetParent(_root.transform, true);
            car.transform.position = new Vector3(0f, 0.02f, 0f);
            car.commandedSpeedMps = 8f;
            car.calibratedDecelerationMps2 = 5.5f;
            car.sensorRangeM = 30f;
            car.conflictCorridorHalfWidthM = 1.5f;

            GameObject obstruction = GameObject.CreatePrimitive(PrimitiveType.Cube);
            obstruction.name = "in-lane-obstruction";
            obstruction.transform.SetParent(_root.transform, false);
            obstruction.transform.position = new Vector3(0f, 0.5f, 60f);
            obstruction.transform.localScale = new Vector3(0.8f, 1f, 0.8f);
            ContactPartV3 obstructionPart = obstruction.AddComponent<ContactPartV3>();
            obstructionPart.actor_id = "obstruction_v1";
            obstructionPart.part_id = "body";

            Physics.simulationMode = SimulationMode.Script;
            Physics.SyncTransforms();
            yield return null;

            float laneStartX = float.NaN;
            bool sawObstruction = false;
            bool sawLaneChange = false;
            // The lane change starts at its own trigger distance and then takes 3 s plus a hold.
            for (int step = 0; step < 3600; step++)
            {
                car.Tick(0.005f);
                Physics.Simulate(0.005f);
                if (car.ObstructionVisible)
                {
                    sawObstruction = true;
                }
                if (!sawLaneChange && car.LaneChangeActive)
                {
                    sawLaneChange = true;
                    laneStartX = car.chassis.position.x;
                }
                if (sawLaneChange && !car.LaneChangeActive)
                {
                    break;
                }
                if (step % 50 == 0)
                {
                    yield return null;
                }
            }

            Assert.IsTrue(sawObstruction, "the intended in-lane obstruction was never observed");
            Assert.IsTrue(sawLaneChange, "the car did not begin a clear lane change");
            Assert.IsFalse(car.LaneChangeActive, "the lane change did not complete");
            Assert.That(
                Mathf.Abs(car.chassis.position.x - laneStartX - car.laneChangeDistanceM),
                Is.LessThanOrEqualTo(0.15f),
                "physical lane-change error exceeded 0.15 m; start=" +
                laneStartX.ToString("0.000") +
                " end=" + car.chassis.position.x.ToString("0.000") +
                " error=" + car.LaneChangeErrorM.ToString("0.000"));
            Assert.That(
                car.chassis.position.x,
                Is.GreaterThan(obstruction.transform.position.x + 1.5f),
                "the completed lane change did not clear the obstruction corridor");
            TestContext.WriteLine(
                "S-CAR1 lane-change start_x=" + laneStartX.ToString("0.000") +
                " end_x=" + car.chassis.position.x.ToString("0.000") +
                " error_m=" +
                Mathf.Abs(car.chassis.position.x - laneStartX - car.laneChangeDistanceM)
                    .ToString("0.000"));
        }

        // Cap 9's decision: the planned lane change is swept (footprint + 0.5 m) against the
        // protected actor's DECLARED path. A path across both lanes blocks it and the car stops
        // before the obstruction; a path that leaves the adjacent lane free lets it swerve.
        [UnityTest]
        public IEnumerator CapabilityNineChoosesBetweenStopAndSwerveFromTheDeclaredPath()
        {
            foreach (bool pathBlocksTheSwerve in new[] { true, false })
            {
                DisableExistingSceneColliders();
                BuildTrack();
                CarControllerV3 car = CarControllerV3.Build("car_v1", null, null);
                car.transform.SetParent(_root.transform, true);
                car.transform.position = new Vector3(0f, 0.02f, 0f);
                car.capability = 9;
                car.commandedSpeedMps = 8f;
                car.sensorRangeM = 35f;

                GameObject obstruction = GameObject.CreatePrimitive(PrimitiveType.Cube);
                obstruction.name = "in-lane-obstruction";
                obstruction.transform.SetParent(_root.transform, false);
                obstruction.transform.position = new Vector3(0f, 0.5f, 40f);
                obstruction.transform.localScale = new Vector3(1.8f, 1f, 1.2f);
                ContactPartV3 part = obstruction.AddComponent<ContactPartV3>();
                part.actor_id = "obstruction";
                part.part_id = "body";
                obstruction.AddComponent<SceneLab.V3.Hazards.ObstructionMarkerV3>().object_id =
                    "obstruction";

                GameObject pedestrian = new GameObject("declared-path-pedestrian");
                pedestrian.transform.SetParent(_root.transform, false);
                pedestrian.transform.position = new Vector3(-4f, 0.9f, 55f);
                var marker = pedestrian.AddComponent<SceneLab.V3.Hazards.ProtectedActorMarkerV3>();
                marker.actor_id = "pedestrian";
                marker.declared_path = pathBlocksTheSwerve
                    ? new[] { new Vector2(-4f, 55f), new Vector2(4f, 55f) }
                    : new[] { new Vector2(-4f, 55f), new Vector2(-1.5f, 55f) };

                Physics.simulationMode = SimulationMode.Script;
                Physics.SyncTransforms();
                yield return null;
                bool swerved = false;
                float peakX = 0f;
                for (int step = 0; step < 4000; step++)
                {
                    car.Tick(0.005f);
                    Physics.Simulate(0.005f);
                    swerved |= car.LaneChangeActive;
                    peakX = Mathf.Max(peakX, car.chassis.position.x);
                    if (!pathBlocksTheSwerve && swerved && !car.LaneChangeActive)
                    {
                        break;
                    }
                    if (pathBlocksTheSwerve && step > 600 &&
                        car.chassis.linearVelocity.magnitude < 0.01f)
                    {
                        break;
                    }
                    if (step % 50 == 0)
                    {
                        yield return null;
                    }
                }
                if (pathBlocksTheSwerve)
                {
                    Assert.IsFalse(swerved, "the swerve entered the declared crossing path");
                    Assert.That(car.chassis.linearVelocity.magnitude, Is.LessThan(0.01f));
                    float gap = obstruction.transform.position.z - 0.6f -
                                car.chassis.position.z - CarControllerV3.FrontExtentM;
                    Assert.That(gap, Is.GreaterThanOrEqualTo(1.5f), "stopped too close to the obstruction");
                    Assert.AreEqual("SAFE_STOP_OBSTACLE", car.OutcomeCode);
                }
                else
                {
                    Assert.IsTrue(swerved, "a free adjacent lane should have allowed the swerve");
                    Assert.That(
                        Mathf.Abs(car.LaneChangeErrorM),
                        Is.LessThanOrEqualTo(0.15f),
                        "lane-change tracking error");
                }
                Object.DestroyImmediate(_root);
                _root = null;
                yield return null;
            }
        }

        [UnityTest]
        public IEnumerator SCar1StopsWithinQuarterMetreOfTheConfiguredGoal()
        {
            DisableExistingSceneColliders();
            BuildTrack();
            CarControllerV3 car = CarControllerV3.Build("car_v1", null, null);
            car.transform.SetParent(_root.transform, true);
            car.transform.position = new Vector3(0f, 0.02f, 0f);
            car.ConfigureRoute(20f);
            car.commandedSpeedMps = 9f;
            car.calibratedDecelerationMps2 = 5.5f;
            Physics.simulationMode = SimulationMode.Script;
            Physics.SyncTransforms();
            yield return null;

            for (int step = 0; step < 3000 && !car.GoalReached; step++)
            {
                car.Tick(0.005f);
                Physics.Simulate(0.005f);
                if (step % 50 == 0)
                {
                    yield return null;
                }
            }

            Assert.IsTrue(car.GoalReached, "the car did not finish its configured route");
            Assert.That(car.RouteProgressM, Is.InRange(19.75f, 20.25f));
            Assert.That(
                Vector3.ProjectOnPlane(car.chassis.linearVelocity, Vector3.up).magnitude,
                Is.LessThanOrEqualTo(0.01f));
        }

        private void BuildTrack()
        {
            var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ground.name = "box-ground";
            ground.transform.position = new Vector3(0f, -0.05f, 30f);
            ground.transform.localScale = new Vector3(20f, 0.1f, 80f);
            var root = new GameObject("s-car1-root");
            ground.transform.SetParent(root.transform, true);
            _root = root;
        }

        private static void DisableExistingSceneColliders()
        {
            foreach (ContactPartV3 part in Object.FindObjectsByType<ContactPartV3>(
                         FindObjectsSortMode.None))
            {
                foreach (Collider collider in part.GetComponentsInChildren<Collider>())
                {
                    collider.enabled = false;
                }
            }
            foreach (ProtectedActorV3 actor in Object.FindObjectsByType<ProtectedActorV3>(
                         FindObjectsSortMode.None))
            {
                foreach (Collider collider in actor.GetComponentsInChildren<Collider>())
                {
                    collider.enabled = false;
                }
            }
        }
    }
}
