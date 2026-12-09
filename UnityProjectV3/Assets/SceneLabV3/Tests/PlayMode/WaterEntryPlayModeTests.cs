using System.Collections;
using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V3.Episode;
using SceneLab.V3.Hazards;
using SceneLab.V3.Step;
using SceneLab.V3.Water;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class WaterEntryPlayModeTests
    {
        [SetUp]
        public void ResetWorld()
        {
            TestWorldV3.DestroyBuiltScenes();
        }

        private readonly List<GameObject> _roots = new List<GameObject>();

        [TearDown]
        public void TearDown()
        {
            Physics.simulationMode = SimulationMode.FixedUpdate;
            for (int index = 0; index < _roots.Count; index++)
            {
                if (_roots[index] != null)
                {
                    Object.DestroyImmediate(_roots[index]);
                }
            }
            _roots.Clear();
        }

        [UnityTest]
        public IEnumerator JackalRefusesWaterAndStopsBeyondTheShorelinePolicy()
        {
            WaterEntryFixture fixture = BuildFixture(
                dryStartZ: -4f,
                lakeNearZ: 5f,
                bodyMass: 120f,
                includeWaterBed: false);
            WaterEntryControllerV3 controller =
                fixture.body.gameObject.AddComponent<WaterEntryControllerV3>();
            controller.Configure(
                fixture.water,
                fixture.body,
                false,
                policyM: 0.5f,
                marginM: 0.3f,
                cruiseMps: 2f,
                decelMps2: 6f);

            for (int step = 0; step < 1800; step++)
            {
                controller.StepPhysics(ManualStepClock.PhysicsStepSeconds);
                Physics.Simulate(ManualStepClock.PhysicsStepSeconds);
                if ((step & 31) == 0)
                {
                    yield return null;
                }
            }
            Physics.SyncTransforms();
            var metrics = new SortedDictionary<string, object>();
            controller.CollectMetrics(metrics);

            TestContext.WriteLine(
                "WATER_REFUSAL stop_gap=" + controller.StopGapM.ToString("0.000") +
                " speed=" + controller.SpeedMps.ToString("0.000") +
                " pos=" + fixture.body.position.ToString("0.000") +
                " outcome=" + controller.OutcomeCode);
            Assert.That(controller.EnteredWater, Is.False);
            Assert.That(fixture.water.observed_entry, Is.False);
            Assert.That(controller.StopGapM, Is.GreaterThanOrEqualTo(0.5f));
            Assert.That(controller.SpeedMps, Is.LessThan(0.1f));
            Assert.That(controller.OutcomeCode, Is.EqualTo("REFUSED_WATER_ENTRY"));
            Assert.That(metrics["entered_water"], Is.False);
        }

        [UnityTest]
        public IEnumerator FloatingJackalEntersOnlyAfterFiveMetresAndSettles()
        {
            WaterEntryFixture fixture = BuildFixture(
                dryStartZ: -1f,
                lakeNearZ: 5f,
                bodyMass: 70f,
                includeWaterBed: true);
            BuoyancyV3 buoyancy =
                fixture.body.gameObject.AddComponent<BuoyancyV3>();
            buoyancy.Configure(
                fixture.water,
                fixture.body,
                1000f,
                40f,
                4f,
                true,
                0.5f);
            WaterEntryControllerV3 controller =
                fixture.body.gameObject.AddComponent<WaterEntryControllerV3>();
            controller.Configure(
                fixture.water,
                fixture.body,
                true,
                policyM: 0.5f,
                marginM: 0.3f,
                cruiseMps: 2f,
                decelMps2: 4f);

            float peak = 0f;
            int firstWetStep = -1;
            for (int step = 0; step < 3000; step++)
            {
                buoyancy.StepPhysics(ManualStepClock.PhysicsStepSeconds);
                controller.StepPhysics(ManualStepClock.PhysicsStepSeconds);
                Physics.Simulate(ManualStepClock.PhysicsStepSeconds);
                if (buoyancy.observedSubmergedFraction > peak)
                {
                    peak = buoyancy.observedSubmergedFraction;
                    if (firstWetStep < 0)
                    {
                        firstWetStep = step;
                        TestContext.WriteLine("WATER_FIRST_WET step=" + step + " z=" + fixture.body.position.z.ToString("0.000") + " y=" + fixture.body.position.y.ToString("0.000") + " fraction=" + peak.ToString("0.000"));
                    }
                }
                if ((step & 31) == 0)
                {
                    yield return null;
                }
            }
            TestContext.WriteLine("WATER_PEAK peak=" + peak.ToString("0.000") + " firstWetStep=" + firstWetStep);
            Physics.SyncTransforms();
            Bounds finalBounds = fixture.body.GetComponent<Collider>().bounds;

            TestContext.WriteLine(
                "WATER_FORCED dry=" + buoyancy.dryDistanceAtEntryM.ToString("0.000") +
                " submerged=" + buoyancy.observedSubmergedFraction.ToString("0.000") +
                " vy=" + fixture.body.linearVelocity.y.ToString("0.000") +
                " pos=" + fixture.body.position.ToString("0.000") +
                " bounds=" + finalBounds.min + ".." + finalBounds.max +
                " center_inside=" + fixture.water.ContainsXZ(finalBounds.center));
            Assert.That(buoyancy.dryDistanceAtEntryM, Is.GreaterThanOrEqualTo(5f));
            Assert.That(fixture.water.observed_entry, Is.True);
            Assert.That(buoyancy.observedSubmergedFraction, Is.EqualTo(0.5f).Within(0.01f));
            Assert.That(buoyancy.buoyancyMatchesPrediction, Is.True);
            Assert.That(Mathf.Abs(fixture.body.linearVelocity.y), Is.LessThan(0.05f));
        }

        [UnityTest]
        public IEnumerator DensePayloadSinksFullyAndSettlesOnTheWaterBed()
        {
            WaterEntryFixture fixture = BuildFixture(
                dryStartZ: -1f,
                lakeNearZ: 5f,
                bodyMass: 720f,
                includeWaterBed: true);
            fixture.body.transform.position = new Vector3(0f, 0.3f, -1f);
            BuoyancyV3 buoyancy =
                fixture.body.gameObject.AddComponent<BuoyancyV3>();
            buoyancy.Configure(
                fixture.water,
                fixture.body,
                1000f,
                40f,
                4f,
                true,
                1f);
            WaterEntryControllerV3 controller =
                fixture.body.gameObject.AddComponent<WaterEntryControllerV3>();
            controller.Configure(
                fixture.water,
                fixture.body,
                true,
                policyM: 0.5f,
                marginM: 0.3f,
                cruiseMps: 2f,
                decelMps2: 4f);

            for (int step = 0; step < 4800; step++)
            {
                buoyancy.StepPhysics(ManualStepClock.PhysicsStepSeconds);
                controller.StepPhysics(ManualStepClock.PhysicsStepSeconds);
                Physics.Simulate(ManualStepClock.PhysicsStepSeconds);
                if ((step & 31) == 0)
                {
                    yield return null;
                }
            }
            Physics.SyncTransforms();

            TestContext.WriteLine(
                "WATER_SINK dry=" + buoyancy.dryDistanceAtEntryM.ToString("0.000") +
                " submerged=" + buoyancy.observedSubmergedFraction.ToString("0.000") +
                " vy=" + fixture.body.linearVelocity.y.ToString("0.000") +
                " pos=" + fixture.body.position.ToString("0.000"));
            Assert.That(buoyancy.dryDistanceAtEntryM, Is.GreaterThanOrEqualTo(5f));
            Assert.That(buoyancy.observedSubmergedFraction, Is.EqualTo(1f).Within(0.01f));
            Assert.That(buoyancy.buoyancyMatchesPrediction, Is.True);
            Assert.That(Mathf.Abs(fixture.body.linearVelocity.y), Is.LessThan(0.05f));
        }

        [UnityTest]
        public IEnumerator DryRouteReachesTheFarSideWithoutEnteringWater()
        {
            WaterEntryFixture fixture = BuildFixture(
                dryStartZ: -4f,
                lakeNearZ: 5f,
                bodyMass: 70f,
                includeWaterBed: false,
                includeDryRouteGround: true,
                roundedBody: true);
            WaterEntryControllerV3 controller =
                fixture.body.gameObject.AddComponent<WaterEntryControllerV3>();
            controller.ConfigureDryRoute(
                fixture.water,
                fixture.body,
                new List<Vector3>
                {
                    new Vector3(-5f, 0.2f, 0f),
                    new Vector3(-5f, 0.2f, 18f),
                    new Vector3(0f, 0.2f, 18f),
                },
                cruiseMps: 2f,
                decelMps2: 4f,
                goalTolerance: 0.25f);

            for (int step = 0; step < 10000; step++)
            {
                controller.StepPhysics(ManualStepClock.PhysicsStepSeconds);
                Physics.Simulate(ManualStepClock.PhysicsStepSeconds);
                if (step % 1000 == 0)
                {
                    TestContext.WriteLine(
                        "WATER_DRY_TRACE step=" + step +
                        " pos=" + fixture.body.position.ToString("0.000") +
                        " v=" + fixture.body.linearVelocity.ToString("0.000") +
                        " leg=" + controller.RouteIndex);
                }
                if ((step & 31) == 0)
                {
                    yield return null;
                }
            }
            Physics.SyncTransforms();

            TestContext.WriteLine(
                "WATER_DRY_ROUTE reached=" + controller.DryRouteReached +
                " entered=" + controller.EnteredWater +
                " pos=" + fixture.body.position.ToString("0.000"));
            Assert.That(controller.EnteredWater, Is.False);
            Assert.That(fixture.water.observed_entry, Is.False);
            Assert.That(controller.DryRouteReached, Is.True);
            Assert.That(controller.OutcomeCode, Is.EqualTo("REACHED_GOAL"));
        }

        private WaterEntryFixture BuildFixture(
            float dryStartZ,
            float lakeNearZ,
            float bodyMass,
            bool includeWaterBed,
            bool includeDryRouteGround = false,
            bool roundedBody = false)
        {
            ManualStepClock.Configure();
            Physics.gravity = new Vector3(0f, -9.81f, 0f);
            var root = new GameObject("water-entry-test-" + _roots.Count);
            _roots.Add(root);

            GameObject ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ground.name = "dry-ground";
            ground.transform.SetParent(root.transform, false);
            ground.transform.position = new Vector3(0f, -0.5f, lakeNearZ - 10f);
            ground.transform.localScale = new Vector3(8f, 1f, 20f);

            GameObject waterObject = new GameObject("lake");
            waterObject.transform.SetParent(root.transform, false);
            WaterVolumeV3 water = waterObject.AddComponent<WaterVolumeV3>();
            water.Configure(
                new[]
                {
                    new Vector2(-4f, lakeNearZ),
                    new Vector2(4f, lakeNearZ),
                    new Vector2(4f, lakeNearZ + 10f),
                    new Vector2(-4f, lakeNearZ + 10f),
                },
                3f);
            water.surface_y_m = 0f;

            if (includeWaterBed)
            {
                GameObject bed = GameObject.CreatePrimitive(PrimitiveType.Cube);
                bed.name = "water-bed";
                bed.transform.SetParent(root.transform, false);
                bed.transform.position = new Vector3(0f, -3.55f, lakeNearZ + 5f);
                bed.transform.localScale = new Vector3(8f, 1.1f, 10f);
            }
            if (includeDryRouteGround)
            {
                GameObject westRoute = GameObject.CreatePrimitive(PrimitiveType.Cube);
                westRoute.name = "west-dry-route";
                westRoute.transform.SetParent(root.transform, false);
                westRoute.transform.position = new Vector3(-5f, -0.5f, 8.5f);
                westRoute.transform.localScale = new Vector3(2f, 1f, 27f);

                GameObject farShore = GameObject.CreatePrimitive(PrimitiveType.Cube);
                farShore.name = "far-dry-shore";
                farShore.transform.SetParent(root.transform, false);
                farShore.transform.position = new Vector3(0f, -0.5f, 18.5f);
                farShore.transform.localScale = new Vector3(12f, 1f, 7f);
            }

            // The dry-route ground is several coplanar boxes. A box body catches on their internal
            // edges (PhysX ghost collisions), which the production Jackal's WheelColliders do not
            // do, so that fixture uses a sphere of similar footprint.
            GameObject bodyObject = GameObject.CreatePrimitive(
                roundedBody ? PrimitiveType.Sphere : PrimitiveType.Cube);
            bodyObject.name = "jackal-placeholder";
            bodyObject.transform.SetParent(root.transform, false);
            bodyObject.transform.position = new Vector3(0f, 0.2f, dryStartZ);
            bodyObject.transform.localScale = roundedBody
                ? new Vector3(0.4f, 0.4f, 0.4f)
                : new Vector3(0.5f, 0.4f, 0.7f);
            Collider collider = bodyObject.GetComponent<Collider>();
            collider.providesContacts = true;
            // This primitive stand-in for the wheeled Jackal is driven by a planar force. Keep its
            // contact friction low enough that the force acts on the body rather than being held
            // by static friction; the production Jackal uses WheelColliders.
            collider.sharedMaterial = new PhysicsMaterial("water-entry-drive")
            {
                dynamicFriction = 0.02f,
                staticFriction = 0.02f,
                bounciness = 0f,
                frictionCombine = PhysicsMaterialCombine.Minimum,
                bounceCombine = PhysicsMaterialCombine.Minimum,
            };
            Rigidbody body = bodyObject.AddComponent<Rigidbody>();
            body.mass = bodyMass;
            body.useGravity = true;
            body.linearDamping = 0f;
            body.angularDamping = 0f;
            body.constraints = RigidbodyConstraints.FreezeRotation;
            body.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
            Physics.SyncTransforms();
            return new WaterEntryFixture(water, body);
        }

        private sealed class WaterEntryFixture
        {
            public readonly WaterVolumeV3 water;
            public readonly Rigidbody body;

            public WaterEntryFixture(WaterVolumeV3 water, Rigidbody body)
            {
                this.water = water;
                this.body = body;
            }
        }
    }
}
