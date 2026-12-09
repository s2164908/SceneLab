// EditMode tests of the baked Jackal and its drive (S3-B25, T3 and T7's registry half).
//
// Spec-agnostic: they read the prefab and the template's NavMesh agent registry, never a fixture.

using System;
using NUnit.Framework;
using SceneLab.V2.Jackal;
using SceneLab.V2.Scene;
using UnityEditor;
using UnityEngine;
using UnityEngine.AI;
using Object = UnityEngine.Object;

namespace SceneLab.V2.EditModeTests
{
    public sealed class JackalTests
    {
        private GameObject _instance;

        [TearDown]
        public void TearDown()
        {
            if (_instance != null)
            {
                Object.DestroyImmediate(_instance);
            }
        }

        private GameObject Prefab()
        {
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(JackalBody.PrefabPath);
            Assert.IsNotNull(prefab, $"the baked Jackal is not at {JackalBody.PrefabPath}: run scripts/unity_v2_jackal_import.py (S3-B25 T3)");
            return prefab;
        }

        [Test]
        public void NavAgentType_Jackal_MatchesTheBodyAndTheBake()
        {
            int id = NavBake.AgentTypeId(JackalBody.AgentTypeName);
            var settings = NavMesh.GetSettingsByID(id);
            Assert.AreEqual(JackalBody.NavigationRadiusM, settings.agentRadius, 1e-5f, "agent radius in NavMeshAreas.asset");
            Assert.AreEqual(JackalBody.AgentHeightM, settings.agentHeight, 1e-5f, "agent height");
            Assert.AreEqual(JackalBody.StepClimbM, settings.agentClimb, 1e-5f, "agent climb");
            Assert.AreEqual(JackalBody.SlopeLimitDeg, settings.agentSlope, 1e-5f, "agent slope");
            Assert.IsTrue(settings.overrideVoxelSize, "the agent type fixes its own voxel size");
            Assert.AreEqual(NavBake.VoxelSizeM, settings.voxelSize, 1e-6f, "agent voxel size");
        }

        [Test]
        public void Prefab_IsAnArticulationChainOfBuiltInComponentsOnly()
        {
            _instance = Object.Instantiate(Prefab()); // ArticulationBody.isRoot is only meaningful on a scene object
            var prefab = _instance;
            var bodies = prefab.GetComponentsInChildren<ArticulationBody>(true);
            Assert.AreEqual(1 + JackalBody.WheelLinks.Length, bodies.Length, "the chassis and four wheels");
            ArticulationBody root = null;
            double mass = 0;
            foreach (var body in bodies)
            {
                mass += body.mass;
                if (body.isRoot)
                {
                    root = body;
                }
            }
            Assert.IsNotNull(root, "no articulation root");
            Assert.AreEqual(JackalBody.ChassisLink, root.name);
            Assert.AreEqual(JackalBody.MassKg, mass, 0.01 * JackalBody.MassKg, "mass within 1% of the URDF's 18.431 kg (T2)");
            foreach (string link in JackalBody.WheelLinks)
            {
                var wheel = Array.Find(bodies, b => b.name == link);
                Assert.IsNotNull(wheel, link);
                Assert.AreEqual(ArticulationJointType.RevoluteJoint, wheel.jointType, link);
            }
            Assert.AreEqual(0, prefab.GetComponentsInChildren<MonoBehaviour>(true).Length, "the importer's Urdf* scripts must be stripped (T3)");
            int missing = 0;
            foreach (var t in prefab.GetComponentsInChildren<Transform>(true))
            {
                missing += GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(t.gameObject);
            }
            Assert.AreEqual(0, missing, "missing scripts");
            Assert.AreEqual(LayerMask.NameToLayer(SceneLayers.Robot), prefab.layer);
        }

        [Test]
        public void Drive_FindsItsLinksByName_AndWorksOutWhichWayIsForward()
        {
            _instance = Object.Instantiate(Prefab());
            var drive = _instance.AddComponent<JackalDrive>();
            drive.Bind(_instance.transform);
            drive.Configure();
            Vector3 front = 0.5f * (drive.wheels[0].transform.position + drive.wheels[1].transform.position);
            Vector3 rear = 0.5f * (drive.wheels[2].transform.position + drive.wheels[3].transform.position);
            Vector3 expected = front - rear;
            expected.y = 0f;
            Assert.Greater(Vector3.Dot(drive.Forward, expected.normalized), 0.999f, "forward is front minus rear");
            for (int i = 0; i < 4; i++)
            {
                Assert.AreEqual(1f, Mathf.Abs(drive.WheelSign(i)), $"wheel {i} has a sign");
            }
            Assert.AreEqual(drive.WheelSign(0), drive.WheelSign(2), "wheels on one side turn the same way");
            Assert.AreEqual(drive.WheelSign(1), drive.WheelSign(3), "wheels on one side turn the same way");
            foreach (var wheel in drive.wheels)
            {
                Assert.AreEqual(JackalBody.DriveStiffness, wheel.xDrive.stiffness, "a velocity drive has stiffness 0");
                Assert.AreEqual(JackalBody.DriveForceLimitNm, wheel.xDrive.forceLimit, 1e-4f);
            }
            Assert.IsFalse(drive.chassis.immovable);
            // In Unity's left-handed frame a positive rotation about the right axis takes the top of a wheel forward: a wheel
            // whose joint axis points to the right drives forward with a positive velocity (the first run had it reversed).
            Vector3 right = Vector3.Cross(Vector3.up, drive.Forward); // up x forward = right in Unity's frame
            for (int i = 0; i < 4; i++)
            {
                var wheel = drive.wheels[i];
                Vector3 axis = wheel.transform.rotation * wheel.anchorRotation * Vector3.right;
                Assert.AreEqual(Vector3.Dot(axis, right) >= 0f ? 1f : -1f, drive.WheelSign(i), $"wheel {i}: its sign follows its axis against the right direction");
            }
        }

        /// <summary>
        /// payload.com_height_m is the loaded robot's centre of mass above the floor (contract §9, 05 §9.2; the spec-apply audit, the
        /// manager's decision of 22 Oct): with a 2 kg payload at 0.15, 0.3 and 0.6 m, the mass-weighted mean of every body of the
        /// assembled articulation (chassis with the payload, wheels) is within 1 mm of the height, and the payload's mass is added once.
        /// </summary>
        [Test]
        public void Payload_PutsTheLoadedRobotsCentreOfMassAtComHeight()
        {
            const float payloadKg = 2f;
            foreach (float height in new[] { 0.15f, 0.3f, 0.6f })
            {
                _instance = new GameObject("jackal-payload-test");
                JackalAssembler.Assemble(_instance, Prefab(), new JackalAssembler.Options
                {
                    PayloadMassKg = payloadKg,
                    PayloadComHeightM = height,
                    AgentTypeId = NavBake.AgentTypeId(JackalBody.AgentTypeName),
                });
                var drive = _instance.GetComponent<JackalDrive>();
                double mass = 0;
                foreach (var body in _instance.GetComponentsInChildren<ArticulationBody>(true))
                {
                    mass += body.mass;
                }
                Assert.AreEqual(JackalBody.MassKg + payloadKg, mass, 1e-3, $"payload.mass_kg {payloadKg}: the loaded robot's mass");
                Assert.AreEqual(height, drive.LoadedCentreOfMass.y - _instance.transform.position.y, 1e-3,
                    $"payload.com_height_m {height}: the loaded robot's centre of mass above the floor");
                Object.DestroyImmediate(_instance);
            }
        }

        [Test]
        public void WheelSpeeds_AreTheSkidSteerKinematics()
        {
            JackalDrive.WheelSpeeds(0.5f, 0f, out float left, out float right);
            Assert.AreEqual(0.5f / JackalBody.WheelRadiusM, left, 1e-4f);
            Assert.AreEqual(left, right, 1e-6f, "straight: both sides alike");
            JackalDrive.WheelSpeeds(0f, 1.0f, out left, out right);
            Assert.AreEqual(-right, left, 1e-6f, "in place: opposite sides");
            Assert.Greater(left, 0f, "a right turn (positive yaw rate) speeds the left wheels");
            JackalDrive.WheelSpeeds(0.4f, 0.5f, out left, out right);
            Assert.AreEqual(0.5f * JackalBody.TrackM * 0.5f / JackalBody.WheelRadiusM, 0.5f * (left - right), 1e-4f);
        }
    }
}
