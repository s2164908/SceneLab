using System.IO;
using NUnit.Framework;
using SceneLab;
using UnityEngine;

namespace SceneLab.PlayModeTests
{
    public sealed class RobotNavigationTests
    {
        private SceneSpecDto spec;
        private EpisodeInputsDto episode;
        private SceneBuildResult scene;
        private TelemetryRecorder telemetry;
        private WallContactRecorder contacts;

        [OneTimeSetUp]
        public void SetUp()
        {
            string root = CommandLineArgs.ProjectRoot();
            spec = JsonUtility.FromJson<SceneSpecDto>(
                File.ReadAllText(Path.Combine(root, "in", "spec.json")));
            string episodePath = Path.Combine(root, "in", "episode.json");
            episode = File.Exists(episodePath)
                ? JsonUtility.FromJson<EpisodeInputsDto>(File.ReadAllText(episodePath))
                : new EpisodeInputsDto
                {
                    seed = spec.seed,
                    effective_robot_pose = spec.robot.spawn,
                    lamp_gain = 1.0f,
                    effective_lamp_intensity = spec.robot.headlight_intensity,
                };
            scene = SceneBuilder.Construct(spec, episode);
            telemetry = scene.robot.GetComponent<TelemetryRecorder>();
            contacts = scene.robot.GetComponent<WallContactRecorder>();
        }

        [OneTimeTearDown]
        public void TearDown()
        {
            if (scene != null && scene.root != null)
            {
                Object.DestroyImmediate(scene.root);
            }
        }

        private void Run()
        {
            RobotSimulation.Run(scene);
        }

        [Test]
        public void ReachesGoalWithin30s()
        {
            Run();
            Assert.IsTrue(telemetry.goalReached, "goal_reached never became true");
            Assert.GreaterOrEqual(telemetry.goalReachedStep, 0);
            Assert.LessOrEqual(
                telemetry.goalReachedStep * RobotSimulation.FixedTimestep, 30.0f);
        }

        [Test]
        public void NoPipeWallContacts()
        {
            Run();
            Assert.Zero(contacts.wallContactCount);
        }

        [Test]
        public void PenetrationAtMost1cm()
        {
            Run();
            Assert.LessOrEqual(contacts.maxPenetration, 0.01f);
        }

        [Test]
        public void ClearanceAtLeast5cm()
        {
            Run();
            Assert.GreaterOrEqual(contacts.minClearance, 0.05f);
        }

        [Test]
        public void TelemetryHas1501Rows()
        {
            Run();
            Assert.AreEqual(RobotSimulation.ExpectedRows, telemetry.rows.Count);
            Assert.AreEqual(1501, telemetry.rows.Count);
        }
    }
}
