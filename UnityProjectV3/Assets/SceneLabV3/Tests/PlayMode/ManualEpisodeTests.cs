using System.Collections;
using System.Collections.Generic;
using System.IO;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using SceneLab.V3.Materials;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    internal static class EditorCommandLine
    {
        public static string Value(string flag)
        {
            string[] args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == flag)
                {
                    return args[i + 1];
                }
            }
            return null;
        }
    }

    public sealed class ManualEpisodeTests
    {
        [TearDown]
        public void TearDown()
        {
            TestWorldV3.DestroyBuiltScenes();
        }

        // The settle frames after a scene load must not step physics. With the project's default simulation
        // mode Unity runs FixedUpdate physics during them, a number of steps that depends on the wall-clock
        // frame timing, so the pose the perturbation and the pre-roll start from differed by 1e-5..1e-3 m
        // from launch to launch (measured on cap 6 seed 11 and on cap 5: the receipt's perturbation position
        // y 0.8723 vs 0.8685 for the same seed, step logs differing from the first line). The episode runner
        // owns the clock from Run on; until then the mode is Script, so nothing simulates.
        private static bool _modeFrozen;
        private static SimulationMode _modeBeforeFreeze;

        private static void FreezePhysicsBeforeLoad()
        {
            if (!_modeFrozen)
            {
                _modeBeforeFreeze = Physics.simulationMode;
                _modeFrozen = true;
            }
            Physics.simulationMode = SimulationMode.Script;
        }

        [TearDown]
        public void RestoreTheClock()
        {
            if (_modeFrozen)
            {
                Physics.simulationMode = _modeBeforeFreeze;
                _modeFrozen = false;
            }
            ManualStepClock.Restore();
            // A built scene stays loaded after its test. Its ContactPairModifierV3 stays subscribed to
            // Physics.ContactModifyEvent and keeps rewriting contacts with its own material library,
            // which gave MaterialReboundTests the average restitution (0.275) and let the humanoid slip.
            foreach (ContactPairModifierV3 modifier in Object.FindObjectsByType<ContactPairModifierV3>(
                         FindObjectsInactive.Include,
                         FindObjectsSortMode.None))
            {
                Object.DestroyImmediate(modifier.transform.root.gameObject);
            }
        }

        [UnityTest]
        public IEnumerator FiveFramesTakeTwentyScriptedSteps()
        {
            GameObject root = new GameObject("episode-root");
            string directory = Path.Combine(Path.GetTempPath(), "scenelab-v3-five-step");
            Directory.CreateDirectory(directory);
            EpisodeRunResultV3 result = null;
            yield return EpisodeRunnerV3.Run(
                root,
                11,
                directory,
                value => result = value,
                preRollFrames: 0,
                episodeFrames: 5);
            Assert.IsNotNull(result);
            Assert.IsTrue(result.Completed);
            Assert.AreEqual(0, result.PreRollFrames);
            Assert.AreEqual(5, result.EpisodeFrames);
            Assert.AreEqual(5 * ManualStepClock.StepsPerFrame, result.PhysicsSteps);
            Object.DestroyImmediate(root);
        }

        [UnityTest]
        public IEnumerator BuiltScene_RunsTheDocumentedEpisode()
        {
            string scenePath = EditorCommandLine.Value("-sceneLabV3Scene");
            string output = EditorCommandLine.Value("-sceneLabOut");
            if (string.IsNullOrEmpty(scenePath) || string.IsNullOrEmpty(output))
            {
                Assert.Ignore("no -sceneLabV3Scene/-sceneLabOut: this test is the live suite entry");
            }
            FreezePhysicsBeforeLoad();
            yield return SceneManager.LoadSceneAsync(scenePath);
            // Unity repairs serialized runtime-script identities during load integration.  Let
            // that integration finish before collecting metric/monitor components for episode 1.
            for (int settleFrame = 0; settleFrame < 5; settleFrame++)
            {
                yield return null;
            }
            GameObject root = GameObject.Find("SceneLabRoot");
            Assert.IsNotNull(root);
            AssertNoMissingScripts(root);
            AssertJackalInternalCollisionsIgnored(root);
            SceneLab.V3.Arm.JackalPickPlaceV3 pickPlace =
                root.GetComponentInChildren<SceneLab.V3.Arm.JackalPickPlaceV3>(true);
            string jobFile = EditorCommandLine.Value("-sceneLabV3Job");
            if (jobFile != null && File.ReadAllText(jobFile).Contains("\"capability\": 2"))
            {
                Assert.IsNotNull(pickPlace, "capability-2 scene has no pick-place controller");
            }
            if (pickPlace != null)
            {
                Assert.IsNotNull(pickPlace.arm, "pick-place arm reference was lost");
                Assert.IsNotNull(pickPlace.heldObject, "pick-place object reference was lost");
                Assert.IsNotNull(pickPlace.target, "pick-place target reference was lost");
            }
            SceneLab.V3.Hazards.WaterVolumeV3 water =
                root.GetComponentInChildren<SceneLab.V3.Hazards.WaterVolumeV3>(true);
            if (water != null)
            {
                Assert.That(
                    water.polygon.Length,
                    Is.GreaterThanOrEqualTo(3),
                    "water geometry was not retained after scene load");
            }
            EpisodeRunResultV3 result = null;
            long seed = long.Parse(EditorCommandLine.Value("-sceneLabSeed") ?? "11");
            // The seed draws the jitter of every execution (plan §1). A live run without the
            // frozen profile would silently repeat one trajectory, so it fails instead.
            PerturbationProfileV3 perturbation = EpisodeJobCommand.RequiredProfile(
                EditorCommandLine.Value("-sceneLabV3Job"),
                EditorCommandLine.Value("-sceneLabV3Perturbations"));
            yield return EpisodeRunnerV3.Run(
                root,
                seed,
                output,
                value => result = value,
                perturbation: perturbation,
                demoCapture: EpisodeJobCommand.DemoRequest(EditorCommandLine.Value("-sceneLabV3Job"), "hazard"));
            Assert.IsTrue(result.Completed);

            string jobPath = EditorCommandLine.Value("-sceneLabV3Job");
            string controlPath = EditorCommandLine.Value("-sceneLabV3ControlScene");
            if (jobPath != null && EpisodeJobCommand.HasControlScene(jobPath))
            {
                Assert.IsFalse(string.IsNullOrEmpty(controlPath));
                Assert.IsTrue(File.Exists(controlPath), controlPath);
                FreezePhysicsBeforeLoad();
            yield return SceneManager.LoadSceneAsync(controlPath);
                for (int settleFrame = 0; settleFrame < 5; settleFrame++)
                {
                    yield return null;
                }
                GameObject controlRoot = GameObject.Find("SceneLabRoot");
                Assert.IsNotNull(controlRoot);
                AssertNoMissingScripts(controlRoot);
                AssertJackalInternalCollisionsIgnored(controlRoot);
                EpisodeRunResultV3 control = null;
                yield return EpisodeRunnerV3.Run(
                    controlRoot,
                    seed,
                    Path.Combine(output, "control"),
                    value => control = value,
                    perturbation: perturbation,
                    demoCapture: EpisodeJobCommand.DemoRequest(jobPath, "control"));
                Assert.IsNotNull(control);
                Assert.IsTrue(control.Completed);
            }

            // DEC-65: capability 7 runs the declared forced-entry override as a third episode of
            // the same launch.
            string forcedPath = jobPath == null
                ? null
                : EpisodeJobCommand.ForcedEntryScenePath(jobPath, controlPath);
            if (forcedPath != null)
            {
                Assert.IsTrue(File.Exists(forcedPath), forcedPath);
                FreezePhysicsBeforeLoad();
            yield return SceneManager.LoadSceneAsync(forcedPath);
                for (int settleFrame = 0; settleFrame < 5; settleFrame++)
                {
                    yield return null;
                }
                GameObject forcedRoot = GameObject.Find("SceneLabRoot");
                Assert.IsNotNull(forcedRoot);
                AssertNoMissingScripts(forcedRoot);
                AssertJackalInternalCollisionsIgnored(forcedRoot);
                EpisodeRunResultV3 forced = null;
                yield return EpisodeRunnerV3.Run(
                    forcedRoot,
                    seed,
                    Path.Combine(output, "forced_entry"),
                    value => forced = value,
                    perturbation: perturbation,
                    demoCapture: EpisodeJobCommand.DemoRequest(jobPath, "forced_entry"));
                Assert.IsNotNull(forced);
                Assert.IsTrue(forced.Completed);
            }
        }

        // DEC-82 / S1: the grasp raises the held object to 60/20 and the holder's root to at least 60/20 after the
        // t = 0 read-back, so the receipt's runtime_physics_settings carries a `grasp` sub-record on the held
        // object and on the holder (RuntimePhysicsSettingsV3.AttachGrasp). Not part of the gate's episode filter
        // (a task whose plan fails to grasp is an outcome, not a harness failure): a health-suite test on the
        // capability-2 reference job, which must grasp. It runs its own episode into a sub-directory.
        [UnityTest]
        public IEnumerator BuiltScene_GraspPhaseIsRecordedInTheReceipt()
        {
            string scenePath = EditorCommandLine.Value("-sceneLabV3Scene");
            string output = EditorCommandLine.Value("-sceneLabOut");
            string jobFile = EditorCommandLine.Value("-sceneLabV3Job");
            if (string.IsNullOrEmpty(scenePath) || string.IsNullOrEmpty(output) ||
                string.IsNullOrEmpty(jobFile) || !File.ReadAllText(jobFile).Contains("\"capability\": 2"))
            {
                Assert.Ignore("needs the capability-2 reference job (-sceneLabV3Scene/-sceneLabOut/-sceneLabV3Job)");
            }
            FreezePhysicsBeforeLoad();
            yield return SceneManager.LoadSceneAsync(scenePath);
            for (int settleFrame = 0; settleFrame < 5; settleFrame++)
            {
                yield return null;
            }
            GameObject root = GameObject.Find("SceneLabRoot");
            Assert.IsNotNull(root);
            EpisodeRunResultV3 result = null;
            long seed = long.Parse(EditorCommandLine.Value("-sceneLabSeed") ?? "11");
            PerturbationProfileV3 perturbation = EpisodeJobCommand.RequiredProfile(
                jobFile,
                EditorCommandLine.Value("-sceneLabV3Perturbations"));
            yield return EpisodeRunnerV3.Run(
                root,
                seed,
                Path.Combine(output, "grasp_phase_check"),
                value => result = value,
                perturbation: perturbation);
            Assert.IsNotNull(result);
            Assert.IsTrue(result.Completed);

            var grasp = root.GetComponentInChildren<SceneLab.V3.Grasp.ContactGatedGraspV3>(true);
            Assert.IsNotNull(grasp, "capability 2 has no grasp component");
            Assert.IsTrue(grasp.jointCreatedT >= 0f, "the capability-2 reference never created its grasp joint");
            JsonValue record = result.RuntimePhysics;
            Assert.IsNotNull(record, "no runtime_physics_settings record");
            int graspEntries = 0;
            foreach (string array in new[] { "bodies", "articulations" })
            {
                Assert.IsTrue(record.TryGet(array, out JsonValue entries), array);
                foreach (JsonValue entry in entries.Items)
                {
                    if (!entry.TryGet("grasp", out JsonValue graspRecord))
                    {
                        continue;
                    }
                    graspEntries++;
                    Assert.GreaterOrEqual(
                        graspRecord.TryGet("solver_iterations", out JsonValue it) ? it.AsInteger : 0,
                        60);
                    Assert.GreaterOrEqual(
                        graspRecord.TryGet("solver_velocity_iterations", out JsonValue vit) ? vit.AsInteger : 0,
                        20);
                }
            }
            // The held object (a body) and the holder's articulation root.
            Assert.GreaterOrEqual(
                graspEntries,
                2,
                "the receipt carries no grasp-phase read-back: " + record.ToCanonicalString());
            TestContext.WriteLine("RPS-GRASP " + record.ToCanonicalString());
        }

        // DEC-82: the builder cannot keep dynamic props awake (Rigidbody.sleepThreshold is not
        // serialized), so in the loaded episode scene a resting prop sleeps. This records the real
        // values and pins the behaviour, so the comment in SceneBuilderV3 stays true.
        [UnityTest]
        public IEnumerator BuiltScene_DynamicPropsSleepInTheLoadedScene()
        {
            string scenePath = EditorCommandLine.Value("-sceneLabV3Scene");
            if (string.IsNullOrEmpty(scenePath))
            {
                Assert.Ignore("needs a built scene (-sceneLabV3Scene)");
            }
            yield return SceneManager.LoadSceneAsync(scenePath);
            yield return null;
            GameObject root = GameObject.Find("SceneLabRoot");
            Assert.IsNotNull(root);
            Rigidbody prop = null;
            foreach (Rigidbody body in root.GetComponentsInChildren<Rigidbody>(true))
            {
                if (!body.isKinematic && body.name.StartsWith("prop:"))
                {
                    prop = body;
                    break;
                }
            }
            if (prop == null)
            {
                Assert.Ignore("the built scene has no dynamic prop");
            }
            ManualStepClock.Configure();
            float threshold = prop.sleepThreshold;
            for (int frame = 0; frame < 100; frame++)
            {
                ManualStepClock.StepFrame(null);
            }
            bool sleeping = prop.IsSleeping();
            TestContext.WriteLine(
                "DEC82 prop=" + prop.name + " sleepThreshold=" + threshold +
                " Physics.sleepThreshold=" + Physics.sleepThreshold + " sleeping_after_2s=" + sleeping);
            Assert.Greater(threshold, 0f, "the builder's runtime setting (0) is not in the loaded scene");
            Assert.IsTrue(sleeping, "a resting dynamic prop sleeps");
        }

        // DEC-82 / S1 audit #4: bodies that set no explicit solver iterations take the creation-time
        // Physics.defaultSolverIterations. A scene built at runtime in a test after ManualStepClock.Configure
        // gets 8/2; a scene loaded from disk is created before Configure runs. This logs what each dynamic
        // body of the loaded scene really has, once before and once after Configure (diagnostic).
        [UnityTest]
        public IEnumerator BuiltScene_LogsTheSolverIterationsOfEveryDynamicBody()
        {
            string scenePath = EditorCommandLine.Value("-sceneLabV3Scene");
            if (string.IsNullOrEmpty(scenePath))
            {
                Assert.Ignore("needs a built scene (-sceneLabV3Scene)");
            }
            yield return SceneManager.LoadSceneAsync(scenePath);
            yield return null;
            GameObject root = GameObject.Find("SceneLabRoot");
            Assert.IsNotNull(root);
            System.Text.StringBuilder log = new System.Text.StringBuilder();
            log.Append("SOLVER default_at_load=")
                .Append(Physics.defaultSolverIterations).Append('/')
                .Append(Physics.defaultSolverVelocityIterations);
            foreach (Rigidbody body in root.GetComponentsInChildren<Rigidbody>(true))
            {
                if (!body.isKinematic)
                {
                    log.Append(" | rb ").Append(body.name).Append('=')
                        .Append(body.solverIterations).Append('/').Append(body.solverVelocityIterations);
                }
            }
            foreach (ArticulationBody link in root.GetComponentsInChildren<ArticulationBody>(true))
            {
                if (link.isRoot)
                {
                    log.Append(" | ab_root ").Append(link.name).Append('=')
                        .Append(link.solverIterations).Append('/').Append(link.solverVelocityIterations);
                }
            }
            ManualStepClock.Configure();
            log.Append(" | default_after_configure=")
                .Append(Physics.defaultSolverIterations).Append('/')
                .Append(Physics.defaultSolverVelocityIterations);
            TestContext.WriteLine(log.ToString());
        }

        // DEC-82: in the LOADED scene every RuntimePhysicsSettingsV3 has applied its intended values
        // (Awake runs on the load), and the body really has them. One test per actor family by job: a
        // ball (cap 1), a box and the Jackal (caps 2 and 7), a humanoid (cap 5), a car (cap 8).
        [UnityTest]
        public IEnumerator BuiltScene_RuntimePhysicsSettingsAreLiveAfterTheLoad()
        {
            string scenePath = EditorCommandLine.Value("-sceneLabV3Scene");
            if (string.IsNullOrEmpty(scenePath))
            {
                Assert.Ignore("needs a built scene (-sceneLabV3Scene)");
            }
            yield return SceneManager.LoadSceneAsync(scenePath);
            yield return null;
            GameObject root = GameObject.Find("SceneLabRoot");
            Assert.IsNotNull(root);
            var components = root.GetComponentsInChildren<RuntimePhysicsSettingsV3>(true);
            Assert.Greater(components.Length, 0, "the builder attached no RuntimePhysicsSettingsV3");
            foreach (RuntimePhysicsSettingsV3 settings in components)
            {
                Assert.IsTrue(settings.applied, settings.name + " did not apply on the load");
                var body = settings.GetComponent<Rigidbody>();
                var articulation = settings.GetComponent<ArticulationBody>();
                int live = body != null ? body.solverIterations : articulation.solverIterations;
                int liveVelocity = body != null ? body.solverVelocityIterations : articulation.solverVelocityIterations;
                float liveSleep = body != null ? body.sleepThreshold : articulation.sleepThreshold;
                if (settings.solverIterations >= 0)
                {
                    Assert.AreEqual(settings.solverIterations, live, settings.name + " solver iterations");
                    Assert.AreEqual(settings.solverVelocityIterations, liveVelocity, settings.name + " velocity iterations");
                }
                if (settings.sleepThreshold >= 0f)
                {
                    Assert.AreEqual(settings.sleepThreshold, liveSleep, 1e-6f, settings.name + " sleep threshold");
                }
            }
            JsonValue readBack = RuntimePhysicsSettingsV3.ReadBack(root);
            TestContext.WriteLine("RPS " + readBack.ToCanonicalString());
        }

        [UnityTest]
        public IEnumerator BuiltScene_RebuildsMaterialPairStateAfterLoad()
        {
            string scenePath = EditorCommandLine.Value("-sceneLabV3Scene");
            string output = EditorCommandLine.Value("-sceneLabOut");
            string jobPath = EditorCommandLine.Value("-sceneLabV3Job");
            if (string.IsNullOrEmpty(scenePath) || string.IsNullOrEmpty(output) ||
                string.IsNullOrEmpty(jobPath) ||
                !File.ReadAllText(jobPath).Contains("\"capability\": 1"))
            {
                Assert.Ignore("material-pair scene check needs the capability-1 live job");
            }
            yield return SceneManager.LoadSceneAsync(scenePath);
            yield return null;
            GameObject root = GameObject.Find("SceneLabRoot");
            Assert.IsNotNull(root);
            ContactPairModifierV3 modifier = root.GetComponent<ContactPairModifierV3>();
            Assert.IsNotNull(modifier);
            modifier.EnsureConfigured();
            GameObject ground = GameObject.Find("SceneLabRoot/Shell/ground");
            Assert.IsNotNull(ground);
            Assert.AreEqual(
                "concrete",
                modifier.MaterialFor(ground.GetComponent<Collider>().GetInstanceID()));
            // The ground is the passive partner of the declared pair: registered, not modifiable
            // (DEC-82); the ball, which can take part in the pair, is.
            Assert.IsFalse(ground.GetComponent<Collider>().hasModifiableContacts);
            GameObject ball = GameObject.Find("SceneLabRoot/Robots/robot:pvc_ball_v1");
            Assert.IsNotNull(ball);
            ContactPartV3 ballPart = ball.GetComponent<ContactPartV3>();
            Assert.IsNotNull(ballPart);
            Assert.AreEqual(
                "pvc",
                modifier.MaterialFor(ballPart.GetComponent<Collider>().GetInstanceID()));
            Assert.IsTrue(ballPart.GetComponent<Collider>().hasModifiableContacts);
            EpisodeRunResultV3 result = null;
            yield return EpisodeRunnerV3.Run(
                root,
                11,
                output,
                value => result = value,
                preRollFrames: 20,
                episodeFrames: 100);
            Assert.IsNotNull(result);
            Assert.Greater(modifier.pairsSeen, 0);
            Assert.Greater(
                modifier.pairsModified,
                0,
                "seen=" + modifier.pairsSeen +
                " without_override=" + modifier.pairsWithoutOverride +
                " materials=" + modifier.lastMaterialA + "/" + modifier.lastMaterialB);
            string telemetry = File.ReadAllText(
                Path.Combine(output, "telemetry", "actors.csv"));
            StringAssert.Contains("ground", telemetry);
        }

        [UnityTest]
        public IEnumerator PhysicsControllersStepOncePerDeterministicFrame()
        {
            GameObject root = new GameObject("controller-episode-root");
            RecordingPhysicsControllerV3 controller =
                root.AddComponent<RecordingPhysicsControllerV3>();
            string directory = Path.Combine(
                Path.GetTempPath(),
                "scenelab-v3-controller-" + System.Guid.NewGuid().ToString("N"));
            EpisodeRunResultV3 result = null;
            yield return EpisodeRunnerV3.Run(
                root,
                22,
                directory,
                value => result = value,
                preRollFrames: 1,
                episodeFrames: 2);
            Assert.IsNotNull(result);
            Assert.AreEqual(2 * ManualStepClock.StepsPerFrame, controller.steps.Count);
            for (int index = 0; index < controller.steps.Count; index++)
            {
                Assert.AreEqual(ManualStepClock.PhysicsStepSeconds, controller.steps[index], 1e-6);
            }
            Object.DestroyImmediate(root);
            if (Directory.Exists(directory))
            {
                Directory.Delete(directory, true);
            }
        }

        [UnityTest]
        public IEnumerator ArticulatedArmPreservesOffsetsAndFollowsATarget()
        {
            ManualStepClock.Configure();
            var jackal = new GameObject("articulated-arm-regression");
            try
            {
                SceneLab.V3.Arm.JackalArm5V3 arm =
                    jackal.AddComponent<SceneLab.V3.Arm.JackalArm5V3>();
                arm.BuildRig();
                Physics.SyncTransforms();
                Vector3 initialPad =
                    arm.leftFinger.GetComponentInChildren<Collider>().transform.position;
                Assert.Greater(
                    Vector3.Distance(
                        arm.baseJoint.transform.position,
                        arm.elbowJoint.transform.position),
                    0.20f,
                    "the arm chain collapsed before driving");

                SceneLab.V3.Arm.ArmSolveV3 solve = arm.SetTargetWorld(
                    arm.baseJoint.transform.position + new Vector3(-0.38f, -0.26f, 0f));
                Assert.IsTrue(solve.reachable, "the arm regression target is unreachable");
                for (int step = 0; step < 800; step++)
                {
                    Physics.Simulate(ManualStepClock.PhysicsStepSeconds);
                }
                ManualStepClock.PublishArticulationTransforms();
                Vector3 finalPad =
                    arm.leftFinger.GetComponentInChildren<Collider>().transform.position;
                yield return null;
                TestContext.WriteLine(
                    "arm diagnostics yaw=" + solve.baseYawRad * Mathf.Rad2Deg +
                    " shoulder=" + solve.shoulderPitchRad * Mathf.Rad2Deg +
                    " elbow=" + solve.elbowPitchRad * Mathf.Rad2Deg +
                    " actual=" + arm.yawJoint.jointPosition[0] * Mathf.Rad2Deg + "/" +
                    arm.shoulderJoint.jointPosition[0] * Mathf.Rad2Deg + "/" +
                    arm.elbowJoint.jointPosition[0] * Mathf.Rad2Deg +
                    " velocity=" + arm.yawJoint.jointVelocity[0] + "/" +
                    arm.shoulderJoint.jointVelocity[0] + "/" +
                    arm.elbowJoint.jointVelocity[0] +
                    " pad=" + initialPad.ToString("F4") + "->" + finalPad.ToString("F4") +
                    " elbow_position=" + arm.elbowJoint.transform.position.ToString("F4") +
                    " finger_position=" + arm.leftFinger.transform.position.ToString("F4"));

                Assert.Greater(
                    Vector3.Distance(
                        arm.baseJoint.transform.position,
                        arm.elbowJoint.transform.position),
                    0.20f,
                    "the arm chain collapsed under physics");
                Assert.Greater(
                    Vector3.Distance(initialPad, finalPad),
                    0.05f,
                    "the driven arm did not move");
            }
            finally
            {
                Object.DestroyImmediate(jackal);
            }
        }

        private static void AssertNoMissingScripts(GameObject root)
        {
            var missing = new List<string>();
            foreach (Transform child in root.GetComponentsInChildren<Transform>(true))
            {
                MonoBehaviour[] components = child.GetComponents<MonoBehaviour>();
                for (int index = 0; index < components.Length; index++)
                {
                    if (components[index] == null)
                    {
                        missing.Add(child.name + "[" + index + "]");
                    }
                }
            }
            Assert.That(missing, Is.Empty, "missing MonoBehaviours: " + string.Join(", ", missing));
        }

        private static void AssertJackalInternalCollisionsIgnored(GameObject root)
        {
            SceneLab.V3.Arm.JackalArm5V3 arm =
                root.GetComponentInChildren<SceneLab.V3.Arm.JackalArm5V3>(true);
            if (arm == null)
            {
                return;
            }
            Collider[] colliders = arm.GetComponentsInChildren<Collider>(true);
            for (int left = 0; left < colliders.Length; left++)
            {
                for (int right = left + 1; right < colliders.Length; right++)
                {
                    Assert.IsTrue(
                        Physics.GetIgnoreCollision(colliders[left], colliders[right]),
                        "Jackal colliders were not restored after load: " +
                        colliders[left].name + "/" + colliders[right].name);
                }
            }
        }
    }

    public sealed class RecordingPhysicsControllerV3 : MonoBehaviour, IManualStepV3
    {
        public readonly List<float> steps = new List<float>();

        public void StepPhysics(float deltaSeconds)
        {
            steps.Add(deltaSeconds);
        }
    }

    internal static class EpisodeJobCommand
    {
        // The forced-entry scene sits beside the control scene; the suite passes only the latter.
        public static string ForcedEntryScenePath(string jobPath, string controlScenePath)
        {
            JsonValue job = JsonValue.ParseUtf8(File.ReadAllBytes(jobPath));
            if (!job.TryGet("forced_entry_scene", out JsonValue forced) ||
                forced == null ||
                forced.Kind == JsonKind.Null ||
                string.IsNullOrEmpty(controlScenePath))
            {
                return null;
            }
            return Path.Combine(
                Path.GetDirectoryName(controlScenePath) ?? ".",
                "forced_entry.unity").Replace('\\', '/');
        }

        // The profile entry for the job's capability; the live suite entry must supply the profile.
        public static PerturbationProfileV3 RequiredProfile(string jobPath, string profilePath)
        {
            if (string.IsNullOrEmpty(profilePath))
            {
                throw new System.InvalidOperationException(
                    "-sceneLabV3Perturbations is required: the seed must draw the episode's jitter");
            }
            JsonValue job = JsonValue.ParseUtf8(File.ReadAllBytes(jobPath));
            job.TryGet("capability", out JsonValue capability);
            return PerturbationProfileV3.Load(profilePath, (int)capability.AsInteger);
        }

        // Demo only: the job's demo_frames key, absent in every counted run, makes a request; else no capture.
        public static DemoCaptureRequestV3 DemoRequest(string jobPath, string episodeName)
        {
            if (string.IsNullOrEmpty(jobPath))
            {
                return null;
            }
            JsonValue job = JsonValue.ParseUtf8(File.ReadAllBytes(jobPath));
            DemoFrameConfigV3 config = DemoFrameConfigV3.FromJob(job);
            if (config == null)
            {
                return null;
            }
            job.TryGet("capability", out JsonValue capability);
            return new DemoCaptureRequestV3(config, (int)capability.AsInteger, episodeName);
        }

        public static bool HasControlScene(string path)
        {
            JsonValue job = JsonValue.ParseUtf8(File.ReadAllBytes(path));
            return job.TryGet("control_scene", out JsonValue control) &&
                   control != null &&
                   control.Kind != JsonKind.Null;
        }
    }
}
