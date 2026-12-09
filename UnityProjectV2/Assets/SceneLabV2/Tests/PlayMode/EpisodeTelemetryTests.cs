// PlayMode tests of phase P9, the pre-roll and the episode with telemetry v2 (S3-B27).
//
// They load the scene the Build launch saved (Assets/SceneLabV2/Scenes/SceneV2.unity, with its NavMesh
// data) and run EpisodeRunner on it: whatever robots the job's spec has, whatever family. Nothing here
// names a fixture value (the stage 2 lesson, docs/unity_io_contract.md §6): the tests assert the
// contract of telemetry v2, one file per robot with 100 pre-roll rows and 1,501 episode rows, every row
// one physics step, the header equal to the contract's, finite cells, and identical replays. What the
// robots did is in episode_receipt.json and the telemetry files, written to -sceneLabOut for the Python
// verifier (src/scenelab/verify_v2) to read.

using System.Collections;
using System.Collections.Generic;
using System.IO;
using NUnit.Framework;
using SceneLab.V2.Episode;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V2.Spec;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace SceneLab.V2.PlayModeTests
{
    public sealed class EpisodeTelemetryTests
    {
        private const string SceneAsset = "Assets/SceneLabV2/Scenes/SceneV2.unity";

        private static string ProjectRoot => Directory.GetParent(Application.dataPath).FullName;

        private static string Flag(string flag)
        {
            var args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == flag)
                {
                    return args[i + 1];
                }
            }
            return null;
        }

        private static UnityEngine.SceneManagement.Scene _loaded;

        [TearDown]
        public void TearDown()
        {
            Time.captureDeltaTime = 0f;
        }

        /// <summary>
        /// The saved scene is unloaded after each test: left loaded, its apartment or yard would stand in the world
        /// of every later test of the assembly (the first run found the humanoid tests blocked by it).
        /// </summary>
        [UnityTearDown]
        public IEnumerator UnloadTheSavedScene()
        {
            yield return UnloadSavedScene();
        }

        private static IEnumerator UnloadSavedScene()
        {
            if (_loaded.IsValid() && _loaded.isLoaded)
            {
                yield return SceneManager.UnloadSceneAsync(_loaded);
            }
            _loaded = default;
            yield return null;
        }

        private static IEnumerator LoadSavedScene()
        {
#if UNITY_EDITOR
            Assert.IsTrue(File.Exists(Path.Combine(ProjectRoot, SceneAsset)),
                $"the Build launch left no scene at {SceneAsset}: run the build before the PlayMode launch");
            var load = UnityEditor.SceneManagement.EditorSceneManager.LoadSceneAsyncInPlayMode(
                SceneAsset, new LoadSceneParameters(LoadSceneMode.Additive));
            yield return load;
            _loaded = SceneManager.GetSceneByPath(SceneAsset);
            yield return null;
#else
            Assert.Fail("loading the saved scene needs the editor");
            yield break;
#endif
        }

        private static SceneSpecV2Dto LoadSpec(out byte[] bytes)
        {
            string path = Path.Combine(ProjectRoot, "in", "spec.json");
            Assert.IsTrue(File.Exists(path), $"the job supplied no spec at {path}");
            bytes = File.ReadAllBytes(path);
            return SceneSpecV2Dto.ParseUtf8(bytes);
        }

        private static IEnumerator RunOnce(EpisodeResult result, System.Action<GameObject> beforeRun = null, System.Action<int> onStep = null)
        {
            var spec = LoadSpec(out byte[] bytes);
            var inputs = EpisodeInputs.Read(Path.Combine(ProjectRoot, "in", "episode.json"));
            string specSha = TemplateHash.Sha256Hex(bytes);
            if (inputs.SpecSha256 != null)
            {
                Assert.AreEqual(specSha, inputs.SpecSha256, "in/episode.json belongs to another spec");
            }
            yield return LoadSavedScene();
            var root = GameObject.Find(SceneNames.Root);
            Assert.IsNotNull(root, $"the saved scene has no {SceneNames.Root}");
            Assert.AreEqual(spec.robots.Count, root.transform.Find(SceneNames.RobotsGroup).childCount, "robots built versus robots in the spec");
            // The seed's perturbations, controller and held-out camera are applied by the runner (S3-B35); a seed-only file applies none.
            _inputs = inputs;
            var options = new EpisodeOptions
            {
                SpecSha256 = specSha,
                Seed = inputs.Seed,
                Inputs = inputs,
                UrpShadowDistanceM = spec.lighting.urp.shadow_distance_m,
                UrpCascadeCount = spec.lighting.urp.cascade_count,
            };
            if (!_firstDone)
            {
                // The measurement cameras record the session's first episode only, the one a job keeps (S3-B30).
                options.Capture = CaptureProfile.Read(Path.Combine(ProjectRoot, "in", "capture_profile.json"));
                options.CaptureExposureEv = spec.lighting.exposure.fixed_ev;
            }
            beforeRun?.Invoke(root);
            // The validation's hooks (ValidationHooks.cs): a fault injection the spec cannot express, when the job names one, and the toe bones' positions per step (a side file, not telemetry).
            string injection = ValidationHooks.Inject(root, ValidationHooks.Injection);
            var feet = new FeetRecorder(root, result);
            options.OnStep = onStep == null ? (System.Action<int>)feet.Sample : step =>
            {
                feet.Sample(step);
                onStep(step);
            };
            yield return EpisodeRunner.Run(root.transform, options, result);
            if (!_firstDone)
            {
                // The first simulation of the editor session, as a campaign job's only episode is: two fresh launches of one
                // episode must give this same trace (scripts/unity_v2_launch_compare.py compares them).
                _firstDone = true;
                _firstResult = result;
                string outDir = Flag("-sceneLabOut");
                if (!string.IsNullOrEmpty(outDir) && result.Completed)
                {
                    result.WriteTo(Path.Combine(outDir, "first_in_session"));
                    feet.WriteTo(outDir);
                    ValidationHooks.WriteInjection(outDir, injection);
                }
            }
        }

        private static bool _firstDone;
        private static EpisodeResult _firstResult;
        private static EpisodeInputs _inputs = new EpisodeInputs();

        /// <summary>How far the first pre-roll row may stand from the effective spawn (the spec-apply audit, 22 Oct).</summary>
        private const double SpawnToleranceM = 0.002;
        private const double SpawnToleranceDeg = 0.1;

        /// <summary>A mover's schedule offset in the last run (0 for a seed-only in/episode.json): its pose at t is the keyframes' at t minus it.</summary>
        private static double MoverOffset(string id)
        {
            return _inputs.Full && _inputs.MoverTimeOffsetsS.TryGetValue(id, out double offset) ? offset : 0.0;
        }

        /// <summary>
        /// The physics materials survive the save and the load (S3-B29): the shell's colliders carry the template's floor material and every spec object's
        /// colliders the catalogue's material of its physics.material, in the scene the episode runs in.
        /// </summary>
        [UnityTest]
        public IEnumerator SavedScene_KeepsTheFloorAndObjectPhysicsMaterials()
        {
            yield return LoadSavedScene();
            var root = GameObject.Find(SceneNames.Root);
            Assert.IsNotNull(root, $"the saved scene has no {SceneNames.Root}");
            int shellColliders = 0;
            foreach (var collider in root.transform.Find(SceneNames.ShellGroup).GetComponentsInChildren<Collider>(true))
            {
                Assert.IsNotNull(collider.sharedMaterial, $"{collider.name} lost its physics material");
                Assert.AreEqual(TemplatePhysics.FloorFriction, collider.sharedMaterial.dynamicFriction, 1e-4f, collider.name);
                Assert.AreEqual(PhysicsMaterialCombine.Minimum, collider.sharedMaterial.frictionCombine, collider.name);
                shellColliders++;
            }
            Assert.Greater(shellColliders, 0, "the shell has no collider");
            var objects = root.transform.Find(SceneNames.ObjectsGroup);
            int objectColliders = 0;
            foreach (var collider in objects.GetComponentsInChildren<Collider>(true))
            {
                Assert.IsNotNull(collider.sharedMaterial, $"{collider.name} lost its physics material");
                Assert.AreEqual(PhysicsMaterialCombine.Minimum, collider.sharedMaterial.frictionCombine, collider.name);
                objectColliders++;
            }
            Assert.AreEqual(objects.childCount > 0, objectColliders > 0, "objects without colliders");
        }

        /// <summary>
        /// The PlayMode mirrors of the Python dynamic gates (05 section 10.2, S3-B31): goal arrival, stuck, robot penetration with contacts, and the Jackal's tip-over or
        /// the humanoid's feet, computed from the episode's telemetry by GateMirrors with the thresholds of the same registry entry as the Python gates. They must
        /// execute and produce a verdict for every robot and gate that applies; the verdict itself is diagnostic: where it differs from the Python gate on the same
        /// telemetry the Python gate decides and scripts/unity_v2_episode_check.py --unity-gates logs the disagreement. Written to unity_gates.json.
        /// </summary>
        [UnityTest]
        public IEnumerator Episode_UnityGateMirrors_ProduceAVerdictForEveryGateThatApplies()
        {
            var spec = LoadSpec(out _);
            // The mirrors read the telemetry of the session's FIRST episode, the one written as first_in_session and read by E1's gates: a later run of an articulation
            // robot differs from it by the engine's run-to-run drift, which is not a disagreement between a mirror and a Python gate on the same data.
            if (_firstResult == null)
            {
                yield return RunOnce(new EpisodeResult());
            }
            Assert.IsNotNull(_firstResult, "no episode has been simulated in this editor session");
            var result = _firstResult;
            Assert.IsTrue(result.Completed, "the session's first episode did not complete");
            Assert.IsEmpty(result.Problems, string.Join("; ", result.Problems));
            // the spec's /lighting/urp was the run's pipeline (UrpOverride): the pipeline reported the spec's values after the swap
            Assert.AreEqual((float)spec.lighting.urp.shadow_distance_m, result.UrpShadowDistanceM, 1e-4f, "/lighting/urp/shadow_distance_m as applied");
            Assert.AreEqual((int)spec.lighting.urp.cascade_count, result.UrpCascadeCount, "/lighting/urp/cascade_count as applied");
            var robots = JsonValue.NewObject();
            foreach (var entry in result.Tables)
            {
                var robot = spec.robots[entry.Key];
                string kind = robot.prefab_id == RobotSpecDto.Humanoid ? "humanoid" : "jackal";
                var rows = GateMirrors.RowsOf(entry.Value);
                var verdicts = new List<GateVerdict>
                {
                    GateMirrors.Arrival(rows, robot.goal.x, robot.goal.z),
                    GateMirrors.Stuck(rows, robot.goal.x, robot.goal.z),
                    GateMirrors.RobotPenetration(rows),
                    GateMirrors.FootPenetration(rows),
                    GateMirrors.TipOver(rows),
                };
                var perRobot = JsonValue.NewObject();
                int applicable = 0;
                foreach (var verdict in verdicts)
                {
                    if (!TestProfiles.Gate(verdict.Gate).AppliesTo(kind))
                    {
                        continue;
                    }
                    applicable++;
                    var item = JsonValue.NewObject().Set("passed", verdict.Passed);
                    item.Set("value", verdict.Value.HasValue ? JsonValue.From(verdict.Value.Value) : JsonValue.Null);
                    item.Set("first_t", verdict.FirstT.HasValue ? JsonValue.From(verdict.FirstT.Value) : JsonValue.Null);
                    perRobot.Set(verdict.Gate, item);
                }
                Assert.AreEqual(4, applicable, $"{entry.Key}: a {kind} has four mirrored telemetry gates (arrival, stuck, robot penetration and {(kind == "humanoid" ? "feet" : "tip-over")})");
                robots.Set(entry.Key, perRobot);
            }
            string outDir = Flag("-sceneLabOut");
            if (!string.IsNullOrEmpty(outDir))
            {
                Directory.CreateDirectory(outDir);
                File.WriteAllText(Path.Combine(outDir, "unity_gates.json"), JsonValue.NewObject().Set("robots", robots).ToPrettyString());
            }
        }

        /// <summary>
        /// The episode applies in/episode.json (S3-B35; 05 §13). Each robot's first pre-roll row stands at its spawn: Python's
        /// effective_spawn for the whole EpisodeInputsV2, the spec's for a seed-only file. Every light of the spec shines at its
        /// spec intensity times the gain, and every mover carries its schedule offset. The controller is swapped exactly on a
        /// "swapped" input: the humanoid's two fields, the Jackal's NavMeshAgent with avoidance. The held-out camera records on
        /// stream B's schedule exactly when the input asks for it, in the session's first episode, the captured one. A held-out
        /// dry run names this test, so its first episode is the job's (first_in_session). Nothing here names a fixture value.
        /// The spec-apply audit (22 Oct; contract §17) tightened the spawn check to 2 mm and 0.1 degrees, with the perturbed spawn
        /// nearer than the nominal one (seed 11's draw is 4.8 mm and 0.36 degrees, under the first 0.02 m and 1 degree), and reads
        /// back here, so that no extra episode runs, the spec's values applied at runtime: /lighting/urp as the current pipeline reports
        /// it at t = 0 and t = 30 s (the template's asset current and unedited after the run), each Jackal's loaded centre of mass at
        /// t = 0 against payload.com_height_m, and /lighting/exposure/fixed_ev on every canonical sample of the capture.
        /// </summary>
        [UnityTest]
        public IEnumerator Episode_AppliesTheEpisodeInputs()
        {
            var spec = LoadSpec(out _);
            bool captured = !_firstDone;
            var result = new EpisodeResult();
            // the spec's /lighting/urp as the pipeline reports it while the episode runs (S3-B30's UrpOverride), and the template's asset around it
            var template = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
            Assert.IsNotNull(template, "the template's pipeline is not a URP asset");
            float templateDistance = template.shadowDistance;
            int templateCascades = template.shadowCascadeCount;
            var during = new List<string>();
            var loadedCom = new Dictionary<string, double>();
            yield return RunOnce(result, onStep: step =>
            {
                if (step == 0 || step == TelemetryColumns.EpisodeRows - 1)
                {
                    var now = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
                    during.Add(now == null ? "none" : $"{now.shadowDistance:R}|{now.shadowCascadeCount}");
                }
                if (step == 0)
                {
                    // each Jackal's loaded centre of mass (chassis with the payload, wheels) above its spawn's floor at t = 0
                    foreach (var drive in GameObject.Find(SceneNames.Root).GetComponentsInChildren<JackalDrive>(true))
                    {
                        string id = drive.GetComponent<SceneEntity>().entityId;
                        loadedCom[id] = drive.LoadedCentreOfMass.y - spec.robots[id].spawn.position.y;
                    }
                }
            });
            var inputs = _inputs;
            Assert.IsTrue(result.Completed, "the episode did not complete");
            string want = $"{(float)spec.lighting.urp.shadow_distance_m:R}|{spec.lighting.urp.cascade_count}";
            CollectionAssert.AreEqual(new[] { want, want }, during, "/lighting/urp shadow_distance_m|cascade_count as the current pipeline reports them at t = 0 and t = 30 s");
            var after = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
            Assert.AreSame(template, after, "/lighting/urp: the template's pipeline asset is current again after the run");
            Assert.AreEqual(templateDistance, after.shadowDistance, "/lighting/urp/shadow_distance_m: the template's asset was edited");
            Assert.AreEqual(templateCascades, after.shadowCascadeCount, "/lighting/urp/cascade_count: the template's asset was edited");
            foreach (var entry in loadedCom)
            {
                var payload = spec.robots[entry.Key].payload;
                if (payload.com_height_m > 0.0)
                {
                    Assert.AreEqual(payload.com_height_m, entry.Value, 1e-3, $"/robots/{entry.Key}/payload/com_height_m: the loaded robot's centre of mass above the floor at t = 0");
                }
            }
            Assert.IsEmpty(result.Problems, string.Join("; ", result.Problems));
            Assert.IsNotNull(result.AppliedInputs, "the receipt has no episode_inputs");
            Assert.AreEqual(inputs.Full ? "episode_v2" : "seed_only", result.AppliedInputs.TryGet("form", out var form) ? form.AsString : null);
            double gain = inputs.Full ? inputs.LightGain : 1.0;
            bool swapped = inputs.Full && inputs.ControllerSwapped;
            var root = GameObject.Find(SceneNames.Root);
            Assert.IsNotNull(root, $"the saved scene has no {SceneNames.Root}");

            foreach (var entry in result.Tables)
            {
                var robot = spec.robots[entry.Key];
                double x = robot.spawn.position.x;
                double z = robot.spawn.position.z;
                double yaw = robot.spawn.yaw_deg;
                if (inputs.Full)
                {
                    var p = inputs.Robots[entry.Key];
                    x = p.EffectiveX;
                    z = p.EffectiveZ;
                    yaw = p.EffectiveYawDeg;
                }
                var first = GateMirrors.RowsOf(entry.Value)[0];
                double off = System.Math.Sqrt(System.Math.Pow(first[TelemetryColumns.RobotX] - x, 2) + System.Math.Pow(first[TelemetryColumns.RobotZ] - z, 2));
                double turn = Mathf.Abs(Mathf.DeltaAngle((float)first[TelemetryColumns.RobotYawDeg], (float)yaw));
                // 2 mm and 0.1 degrees: the DVC seeds' smallest draws (seed 11: 4.8 mm and 0.36 degrees) must be told from none (the spec-apply audit)
                Assert.Less(off, SpawnToleranceM, $"/robots/{entry.Key}/spawn: the first pre-roll row stands {off:0.0000} m from its effective spawn");
                Assert.Less(turn, SpawnToleranceDeg, $"/robots/{entry.Key}/spawn/yaw_deg: the first pre-roll row faces {turn:0.000} degrees off its effective spawn");
                if (inputs.Full)
                {
                    // and nearer the perturbed spawn than the nominal one, wherever the seed moved it by more than twice the tolerance
                    var p = inputs.Robots[entry.Key];
                    double nominalOff = System.Math.Sqrt(System.Math.Pow(first[TelemetryColumns.RobotX] - robot.spawn.position.x, 2) + System.Math.Pow(first[TelemetryColumns.RobotZ] - robot.spawn.position.z, 2));
                    double nominalTurn = Mathf.Abs(Mathf.DeltaAngle((float)first[TelemetryColumns.RobotYawDeg], (float)robot.spawn.yaw_deg));
                    if (System.Math.Abs(p.LateralM) > 2 * SpawnToleranceM)
                    {
                        Assert.Less(off, nominalOff, $"/robots/{entry.Key}/spawn: lateral_m {p.LateralM:0.0000} m was not applied");
                    }
                    if (System.Math.Abs(p.YawDeg) > 2 * SpawnToleranceDeg)
                    {
                        Assert.Less(turn, nominalTurn, $"/robots/{entry.Key}/spawn/yaw_deg: yaw_deg {p.YawDeg:0.000} was not applied");
                    }
                }
            }

            int lights = 0;
            foreach (var entity in root.GetComponentsInChildren<SceneEntity>(true))
            {
                var light = entity.GetComponent<Light>();
                if (entity.collection == "lighting" && light != null)
                {
                    double nominal = entity.entityId == "sun" ? spec.lighting.sun.intensity : spec.lighting.lights[entity.entityId].intensity;
                    Assert.AreEqual(nominal * gain, light.intensity, 1e-5 * System.Math.Max(1.0, nominal), $"{entity.entityId}: intensity");
                    lights++;
                }
            }
            Assert.AreEqual(1 + spec.lighting.lights.Count, lights, "lights of the spec in the scene");

            foreach (var playback in root.GetComponentsInChildren<MoverPlayback>(true))
            {
                string id = playback.GetComponent<SceneEntity>().entityId;
                Assert.AreEqual(-(float)MoverOffset(id), playback.timeOffsetS, 1e-6f, $"{id}: schedule offset");
            }

            foreach (var humanoid in root.GetComponentsInChildren<HumanoidDriver>(true))
            {
                var agent = humanoid.GetComponent<NavMeshAgent>();
                Assert.AreEqual(swapped ? HumanoidDriver.HeldOutReplanIntervalS : HumanoidDriver.ReplanIntervalS, humanoid.replanIntervalS, 1e-6f, "humanoid replan interval");
                Assert.AreEqual(swapped ? ObstacleAvoidanceType.HighQualityObstacleAvoidance : ObstacleAvoidanceType.NoObstacleAvoidance, agent.obstacleAvoidanceType, "humanoid avoidance");
            }
            foreach (var jackal in root.GetComponentsInChildren<JackalDriver>(true))
            {
                Assert.AreEqual(swapped, jackal.Swapped, "the Jackal's controller");
                if (swapped)
                {
                    Assert.AreEqual(ObstacleAvoidanceType.HighQualityObstacleAvoidance, jackal.HeldOutAgent.obstacleAvoidanceType, "the swapped Jackal's avoidance");
                    Assert.AreEqual(jackal.AgentTypeId, jackal.HeldOutAgent.agentTypeID, "the swapped Jackal's agent type");
                    Assert.IsFalse(jackal.HeldOutAgent.updatePosition, "the swapped Jackal's agent moves no transform");
                }
            }

            if (captured && result.Capture != null)
            {
                var profile = CaptureProfile.Read(Path.Combine(ProjectRoot, "in", "capture_profile.json"));
                int expected = inputs.Full && inputs.HeldOutCamera ? profile.Streams.Find(stream => stream.Name == EpisodeCapture.ShadowStream).Samples : 0;
                Assert.AreEqual(expected, result.Capture.SamplesOfKind("probe_" + EpisodeCapture.HeldOutCamera), "held-out camera samples");
                foreach (var stream in profile.Streams)
                {
                    // a stream marked beauty (stream A) has a beauty frame on every probe sample: the roles' frames between the canonical times
                    string name = stream.Name.ToLowerInvariant();
                    Assert.AreEqual(stream.Samples, result.Capture.SamplesOfKind("probe_" + name), $"stream {stream.Name}: probe samples");
                    Assert.AreEqual(stream.Beauty ? stream.Samples : 0, result.Capture.SamplesOfKind("beauty_" + name), $"stream {stream.Name}: beauty frames");
                }
            }
            string outDir = Flag("-sceneLabOut");
            if (!string.IsNullOrEmpty(outDir))
            {
                Directory.CreateDirectory(outDir);
                File.WriteAllText(Path.Combine(outDir, "episode_inputs_applied.json"), result.AppliedInputs.ToPrettyString());
                string frames = Path.Combine(outDir, "first_in_session", "capture", "frames.json");
                if (captured && result.Capture != null && File.Exists(frames))
                {
                    // the spec's /lighting/exposure/fixed_ev on every canonical sample of the session's capture (applied as 2^EV at capture)
                    int canonical = 0;
                    Assert.IsTrue(JsonValue.ParseUtf8(File.ReadAllBytes(frames)).TryGet("samples", out var samples), "frames.json has no samples");
                    foreach (var sample in samples.Items)
                    {
                        if (sample.TryGet("kind", out var kind) && (kind.AsString == "canonical" || kind.AsString.StartsWith("beauty_", System.StringComparison.Ordinal)))
                        {
                            Assert.IsTrue(sample.TryGet("exposure_ev", out var ev), $"a {kind.AsString} frame without exposure_ev");
                            Assert.AreEqual(spec.lighting.exposure.fixed_ev, ev.AsDouble, 1e-9, $"/lighting/exposure/fixed_ev on a {kind.AsString} frame");
                            Assert.IsTrue(File.Exists(Path.Combine(outDir, "first_in_session", "capture", sample.TryGet("file", out var file) ? file.AsString : "")), $"{kind.AsString}: no image file");
                            canonical += kind.AsString == "canonical" ? 1 : 0;
                        }
                    }
                    Assert.Greater(canonical, 0, "the capture has no canonical frame");
                }
            }
        }

        /// <summary>
        /// The nine toe cells (toe_l_x to toe_r_z, toe_floor_l_y and toe_floor_r_y, anim_speed; DM4a) are filled in every row of a humanoid whose avatar has toe bones and whose controller has a Speed parameter,
        /// and empty in every row of any other robot (the Jackal, the placeholder rig): a test of the writer under whichever body the job built, never of a value.
        /// </summary>
        [UnityTest]
        public IEnumerator Episode_ToeColumns_AreFilledExactlyForAHumanoidWithToeBones()
        {
            var result = new EpisodeResult();
            yield return RunOnce(result);
            Assert.IsEmpty(result.Problems, string.Join("; ", result.Problems));
            var root = GameObject.Find(SceneNames.Root);
            var toeColumns = new[]
            {
                TelemetryColumns.ToeLX, TelemetryColumns.ToeLY, TelemetryColumns.ToeLZ, TelemetryColumns.ToeRX, TelemetryColumns.ToeRY, TelemetryColumns.ToeRZ,
                TelemetryColumns.ToeFloorLY, TelemetryColumns.ToeFloorRY,
            };
            int withToes = 0;
            foreach (var entity in root.GetComponentsInChildren<SceneEntity>(true))
            {
                if (entity.collection != "robots" || !result.Tables.TryGetValue(entity.entityId, out var table))
                {
                    continue;
                }
                bool humanoidWithToes = false;
                bool speedParameter = false;
                if (entity.GetComponent<HumanoidDriver>() != null)
                {
                    var animator = entity.GetComponentInChildren<Animator>();
                    humanoidWithToes = animator != null && animator.avatar != null && animator.avatar.isHuman
                        && animator.GetBoneTransform(HumanBodyBones.LeftToes) != null && animator.GetBoneTransform(HumanBodyBones.RightToes) != null;
                    if (animator != null && animator.runtimeAnimatorController != null)
                    {
                        foreach (var parameter in animator.parameters)
                        {
                            speedParameter |= parameter.type == AnimatorControllerParameterType.Float && parameter.name == HumanoidDriver.SpeedParameter;
                        }
                    }
                }
                foreach (var row in table.Rows)
                {
                    foreach (string column in toeColumns)
                    {
                        // the floor under a toe is empty where no support is under it; the position cells are never empty for a humanoid with toes
                        if (column == TelemetryColumns.ToeFloorLY || column == TelemetryColumns.ToeFloorRY)
                        {
                            Assert.IsTrue(humanoidWithToes || !row.Has(column), $"{entity.entityId} step {row.Step}: {column} is set on a robot without toe bones");
                        }
                        else
                        {
                            Assert.AreEqual(humanoidWithToes, row.Has(column), $"{entity.entityId} step {row.Step}: {column}");
                        }
                    }
                    Assert.AreEqual(speedParameter, row.Has(TelemetryColumns.AnimSpeed), $"{entity.entityId} step {row.Step}: anim_speed");
                }
                if (humanoidWithToes)
                {
                    withToes++;
                    Assert.IsTrue(table.Rows[table.RowCount - 1].Has(TelemetryColumns.ToeFloorLY), $"{entity.entityId}: the floor under the left toe is read on the flat floor");
                }
            }
            Debug.Log($"toe columns: {withToes} humanoid(s) with toe bones in this job");
        }

        [UnityTest]
        public IEnumerator Episode_WritesTelemetryV2_ForEveryRobot()
        {
            var result = new EpisodeResult();
            yield return RunOnce(result);
            var spec = LoadSpec(out _);
            Assert.IsEmpty(result.Problems, string.Join("; ", result.Problems));
            Assert.IsTrue(result.Completed);
            CollectionAssert.AreEquivalent(new List<string>(spec.robots.Keys), new List<string>(result.Tables.Keys),
                "one telemetry table per robot of the spec");
            foreach (var entry in result.Tables)
            {
                var table = entry.Value;
                Assert.AreEqual(TelemetryColumns.TotalRows, table.RowCount, entry.Key);
                Assert.IsNull(table.Check(), entry.Key);
                string[] lines = table.ToCsv().Split('\n');
                Assert.AreEqual(string.Join(",", TelemetryColumns.All), lines[0], "the header is the contract's");
                Assert.AreEqual(TelemetryColumns.TotalRows + 2, lines.Length, "header, rows and the final newline");
                int preRoll = 0;
                int episode = 0;
                foreach (var row in table.Rows)
                {
                    if (row.TimeS < 0)
                    {
                        preRoll++;
                    }
                    else
                    {
                        episode++;
                    }
                    Assert.IsTrue(row.Has(TelemetryColumns.RobotX) && row.Has(TelemetryColumns.RobotZ), "every row has the robot's pose");
                    Assert.IsTrue(row.Has(TelemetryColumns.PathStatus), "every row says what the path is");
                }
                Assert.AreEqual(TelemetryColumns.PreRollRows, preRoll, "pre-roll rows have t < 0");
                Assert.AreEqual(TelemetryColumns.EpisodeRows, episode, "episode rows have t >= 0");
                Assert.AreEqual(0.0, table.Rows[TelemetryColumns.PreRollRows].TimeS, "t = 0 is the end of the pre-roll");
                Assert.AreEqual(30.0, table.Rows[table.RowCount - 1].TimeS, 1e-9, "the episode lasts 30 s");
            }
            Assert.AreEqual(0, result.StepViolations, "every row advanced exactly one physics step");
            Assert.AreEqual(0, result.Trace.Clamped, "no trace value left the schema range");
            Assert.Greater(result.Trace.ObjectLines, 0);
            Assert.Greater(result.Trace.NavLines, 0);
            Assert.Greater(result.Trace.LightLines, 0);
            string outDir = Flag("-sceneLabOut");
            if (!string.IsNullOrEmpty(outDir))
            {
                result.WriteTo(Path.Combine(outDir, "episode"));
            }
        }

        [UnityTest]
        public IEnumerator Episode_MoversFollowTheirKeyframes()
        {
            var result = new EpisodeResult();
            yield return RunOnce(result);
            var spec = LoadSpec(out _);
            Assert.IsEmpty(result.Problems, string.Join("; ", result.Problems));
            // Every object sample of a mover: its displacement from its t = 0 sample equals the keyframes' displacement
            // (the placeholder's OBB centre is not the object's root, so displacements are compared, not poses).
            var samples = new Dictionary<string, List<JsonValue>>();
            foreach (string line in result.Trace.Objects.Split('\n'))
            {
                if (line.Length == 0)
                {
                    continue;
                }
                var sample = JsonValue.Parse(line);
                string id = sample.TryGet("id", out var idValue) ? idValue.AsString : null;
                if (id != null && spec.objects.ContainsKey(id) && spec.objects[id].motion.kind != MotionDto.None)
                {
                    if (!samples.TryGetValue(id, out var list))
                    {
                        list = samples[id] = new List<JsonValue>();
                    }
                    list.Add(sample);
                }
            }
            double worst = 0.0;
            foreach (var entry in samples)
            {
                var obj = spec.objects[entry.Key];
                double shift = MoverOffset(entry.Key); // S3-B35: the schedule moved later by the seed's offset
                var at0 = entry.Value.Find(v => System.Math.Abs(v.TryGet("t", out var tv) ? tv.AsDouble : 99.0) < 1e-9);
                Assert.IsNotNull(at0, $"{entry.Key}: no t = 0 sample");
                double x0 = at0.TryGet("center", out var c0) && c0.TryGet("x", out var cx0) ? cx0.AsDouble : 0.0;
                double z0 = c0.TryGet("z", out var cz0) ? cz0.AsDouble : 0.0;
                double yaw0 = at0.TryGet("yaw_deg", out var yv0) ? yv0.AsDouble : 0.0;
                var pose0 = KeyframeMath.At(obj.motion.kind, obj.motion.keyframes, obj.transform.position.x, obj.transform.position.y,
                    obj.transform.position.z, obj.transform.yaw_deg, 0.0 - shift);
                foreach (var sample in entry.Value)
                {
                    double t = sample.TryGet("t", out var tv) ? tv.AsDouble : 0.0;
                    if (t < 0)
                    {
                        // frozen in the pre-roll: the same as at t = 0
                        Assert.AreEqual(x0, sample.TryGet("center", out var cp) && cp.TryGet("x", out var cpx) ? cpx.AsDouble : 0.0, 1e-4, $"{entry.Key} moved in the pre-roll");
                        continue;
                    }
                    var expected = KeyframeMath.At(obj.motion.kind, obj.motion.keyframes, obj.transform.position.x, obj.transform.position.y,
                        obj.transform.position.z, obj.transform.yaw_deg, t - shift);
                    double yaw = sample.TryGet("yaw_deg", out var yv) ? yv.AsDouble : 0.0;
                    double yawError = System.Math.Abs(Mathf.DeltaAngle((float)(yaw - yaw0), (float)(expected.YawDeg - pose0.YawDeg)));
                    if (obj.motion.kind == MotionDto.ScriptedPath)
                    {
                        double x = sample.TryGet("center", out var c) && c.TryGet("x", out var cx) ? cx.AsDouble : 0.0;
                        double z = c.TryGet("z", out var cz) ? cz.AsDouble : 0.0;
                        double error = System.Math.Sqrt(System.Math.Pow((x - x0) - (expected.X - pose0.X), 2) + System.Math.Pow((z - z0) - (expected.Z - pose0.Z), 2));
                        worst = System.Math.Max(worst, error);
                        Assert.LessOrEqual(error, 0.03, $"{entry.Key} at t = {t}: displacement is {error} m off its keyframes");
                    }
                    Assert.LessOrEqual(yawError, 1.0, $"{entry.Key} at t = {t}: heading {yaw - yaw0} versus {expected.YawDeg - pose0.YawDeg} degrees");
                }
            }
            string outDir = Flag("-sceneLabOut");
            if (!string.IsNullOrEmpty(outDir))
            {
                Directory.CreateDirectory(outDir);
                File.WriteAllText(Path.Combine(outDir, "movers.json"),
                    JsonValue.NewObject().Set("movers_checked", (long)samples.Count).Set("worst_displacement_error_m", System.Math.Round(worst, 6)).ToPrettyString());
            }
        }

        /// <summary>
        /// A hinged mover with a navigation obstacle carries it on its leaf: after the episode (the playback has turned the hinge to its
        /// last keyframe) the obstacle's centre is where the leaf is, not where the closed door was (review finding on #70).
        /// </summary>
        [UnityTest]
        public IEnumerator Episode_HingedMoversCarveWhereTheirLeafIs()
        {
            var result = new EpisodeResult();
            var before = new Dictionary<NavMeshObstacle, Vector3>();
            var swings = new Dictionary<NavMeshObstacle, float>();
            yield return RunOnce(result, root =>
            {
                foreach (var playback in root.GetComponentsInChildren<MoverPlayback>(true))
                {
                    if (playback.kind != MotionDto.Hinge)
                    {
                        continue;
                    }
                    foreach (var obstacle in playback.GetComponentsInChildren<NavMeshObstacle>(true))
                    {
                        Assert.IsTrue(obstacle.transform.IsChildOf(playback.hinge), $"{playback.name}: the obstacle is not on the swinging leaf");
                        before[obstacle] = obstacle.transform.TransformPoint(obstacle.center);
                        swings[obstacle] = Mathf.Abs(Mathf.DeltaAngle(playback.yaws[0], playback.yaws[playback.yaws.Length - 1]));
                    }
                }
            });
            Assert.IsEmpty(result.Problems, string.Join("; ", result.Problems));
            // (a spec with no hinged mover that carries an obstacle has nothing to check)
            foreach (var entry in before)
            {
                Vector3 after = entry.Key.transform.TransformPoint(entry.Key.center);
                if (swings[entry.Key] >= 30f)
                {
                    Assert.Greater(Vector3.Distance(entry.Value, after), 0.05f,
                        $"{entry.Key.name}: the obstacle stayed at the closed door after a swing of {swings[entry.Key]} degrees");
                }
            }
        }

        /// <summary>
        /// A light attached to a robot moves with it: its pose in the lights trace at the end of the episode is its pose at t = 0 plus the
        /// robot's displacement (review finding on #68: the light was parented to the Jackal's static holder, not its chassis).
        /// </summary>
        [UnityTest]
        public IEnumerator Episode_LightsAttachedToARobotMoveWithIt()
        {
            var spec = LoadSpec(out _);
            var attached = new Dictionary<string, string>();
            foreach (var light in spec.lighting.lights)
            {
                if (spec.robots.ContainsKey(light.Value.attach_to))
                {
                    attached[light.Key] = light.Value.attach_to;
                }
            }
            var result = new EpisodeResult();
            yield return RunOnce(result);
            Assert.IsEmpty(result.Problems, string.Join("; ", result.Problems));
            // (a spec that attaches no light to a robot has nothing to check)
            var first = new Dictionary<string, Vector3>();
            var last = new Dictionary<string, Vector3>();
            foreach (string line in result.Trace.Lights.Split('\n'))
            {
                if (line.Length == 0)
                {
                    continue;
                }
                var sample = JsonValue.Parse(line);
                sample.TryGet("light_id", out var id);
                if (!attached.ContainsKey(id.AsString))
                {
                    continue;
                }
                sample.TryGet("t", out var t);
                sample.TryGet("position", out var position);
                position.TryGet("x", out var x);
                position.TryGet("z", out var z);
                var planar = new Vector3((float)x.AsDouble, 0f, (float)z.AsDouble);
                if (System.Math.Abs(t.AsDouble) < 1e-9)
                {
                    first[id.AsString] = planar;
                }
                last[id.AsString] = planar;
            }
            foreach (var entry in attached)
            {
                var table = result.Tables[entry.Value];
                TelemetryRow start = null;
                foreach (var row in table.Rows)
                {
                    if (System.Math.Abs(row.TimeS) < 1e-9)
                    {
                        start = row;
                        break;
                    }
                }
                var end = table.Rows[table.RowCount - 1];
                Assert.IsNotNull(start, $"{entry.Value}: no t = 0 row");
                var robotMove = new Vector3(
                    (float)(Cell(end, TelemetryColumns.RobotX) - Cell(start, TelemetryColumns.RobotX)), 0f,
                    (float)(Cell(end, TelemetryColumns.RobotZ) - Cell(start, TelemetryColumns.RobotZ)));
                Assert.Greater(robotMove.magnitude, 0.5f, $"{entry.Value} barely moved, so the test cannot tell whether {entry.Key} follows it");
                var lightMove = last[entry.Key] - first[entry.Key];
                Assert.Less(Vector3.Distance(lightMove, robotMove), 0.05f,
                    $"{entry.Key} moved {lightMove} while {entry.Value} moved {robotMove}: the light is not under the moving body");
            }
        }

        /// <summary>
        /// Three runs of one scene in one editor session. The telemetry of every robot the controller places (the humanoid, the
        /// placeholder box) and the light traces must be bit-identical in all three; the objects trace may differ only by the
        /// settling of dynamic props, about 1e-6 m and 5e-5 degrees on a chair resting on the floor (artifacts/telemetry-v2-r3,
        /// -r4): it is bounded here (1e-4 m, 0.01 degrees) and reported, except at the first sample (t = -2.0), where a prop takes one
        /// of two settling states per scene load (up to 0.11 mm on the apartment's floor lamp, 22 Oct) and which no gate reads: it has
        /// its own 1 mm bound and is reported apart (FirstObjectSampleBoundM). The same settling reaches telemetry through the
        /// scene-wide prop_max_pen_m, which the determinism hash leaves out since 22 Oct (the robot's hash is its own state) and
        /// which is bounded and reported here the same way (artifacts/humanoid-replay-diag-r1/). A robot the physics engine integrates (the Jackal's
        /// ArticulationBody) is not bit-identical between the first run of an editor session and a later one, from the first
        /// pre-roll step on (artifacts/jackal-reproducibility-r1: 1.5e-5 m at the first row, centimetres by t = 30): for it the
        /// run must reach the same outcome (arrive in every run, within 0.5 s of the first run's arrival), its drift is
        /// reported in replays.json, and the navigation trace, which holds its pose, is not compared. A campaign job is a fresh
        /// editor launch, so the property that matters is that two fresh launches of identical project bytes give identical
        /// traces (scripts/unity_v2_launch_compare.py; artifacts/telemetry-v2-r4 for the kinematic robots, jackal-reproducibility-r1
        /// for the Jackal); S3-B33's determinism replays check it at scale.
        /// </summary>
        [UnityTest]
        public IEnumerator Episode_ReplaysAreIdentical()
        {
            var runs = new EpisodeResult[3];
            for (int i = 0; i < runs.Length; i++)
            {
                runs[i] = new EpisodeResult();
                yield return RunOnce(runs[i]);
                Assert.IsEmpty(runs[i].Problems, string.Join("; ", runs[i].Problems));
                if (i < runs.Length - 1)
                {
                    yield return UnloadSavedScene();
                }
            }
            string dumpDir = Flag("-sceneLabOut");
            if (ValidationHooks.ReplayDump && !string.IsNullOrEmpty(dumpDir))
            {
                for (int i = 0; i < runs.Length; i++)
                {
                    runs[i].WriteTo(Path.Combine(dumpDir, "replay_dump", "run_" + (i + 1)));
                }
            }
            var report = JsonValue.NewObject();
            var pairs = JsonValue.NewArray();
            double worstCentre = 0.0;
            double worstYaw = 0.0;
            double worstFirstCentre = 0.0;
            double worstFirstYaw = 0.0;
            double worstProp = 0.0;
            for (int i = 1; i < runs.Length; i++)
            {
                var a = runs[0];
                var b = runs[i];
                var drifts = JsonValue.NewObject();
                bool allTablesIdentical = true;
                foreach (var entry in a.Tables)
                {
                    var other = b.Tables[entry.Key];
                    allTablesIdentical &= entry.Value.DeterminismSha256() == other.DeterminismSha256();
                    if (!a.PhysicsRobots.Contains(entry.Key))
                    {
                        Assert.AreEqual(entry.Value.DeterminismSha256(), other.DeterminismSha256(),
                            $"{entry.Key}: telemetry of run {i + 1} differs from run 1 (metric_us and the scene-wide prop_max_pen_m aside)");
                        continue;
                    }
                    Drift(entry.Value, other, out double position, out double yawDiff, out double arrivalA, out double arrivalB);
                    Assert.AreEqual(arrivalA >= 0.0, arrivalB >= 0.0, $"{entry.Key}: arrives in one of runs 1 and {i + 1} only");
                    if (arrivalA >= 0.0)
                    {
                        Assert.LessOrEqual(System.Math.Abs(arrivalA - arrivalB), 0.5, $"{entry.Key}: arrival time of run {i + 1} against run 1");
                    }
                    drifts.Set(entry.Key, JsonValue.NewObject()
                        .Set("telemetry_identical", entry.Value.DeterminismSha256() == other.DeterminismSha256())
                        .Set("max_position_difference_m", position)
                        .Set("max_yaw_difference_deg", yawDiff)
                        .Set("arrival_s_run_1", arrivalA)
                        .Set("arrival_s_this_run", arrivalB));
                }
                if (a.PhysicsRobots.Count == 0)
                {
                    Assert.AreEqual(a.Trace.Nav, b.Trace.Nav, $"navtrace of run {i + 1} differs from run 1");
                }
                Assert.AreEqual(a.Trace.Lights, b.Trace.Lights, $"lights of run {i + 1} differ from run 1");
                ObjectDifference(a.Trace.Objects, b.Trace.Objects, out double centre, out double yaw, out double firstCentre, out double firstYaw, out string first);
                worstCentre = System.Math.Max(worstCentre, centre);
                worstYaw = System.Math.Max(worstYaw, yaw);
                worstFirstCentre = System.Math.Max(worstFirstCentre, firstCentre);
                worstFirstYaw = System.Math.Max(worstFirstYaw, firstYaw);
                double prop = PropDifference(a, b);
                worstProp = System.Math.Max(worstProp, prop);
                pairs.Add(JsonValue.NewObject()
                    .Set("run", (long)(i + 1))
                    .Set("telemetry_identical", allTablesIdentical)
                    .Set("physics_driven_robots", drifts)
                    .Set("navtrace_identical", a.Trace.Nav == b.Trace.Nav)
                    .Set("objects_byte_identical", a.Trace.Objects == b.Trace.Objects)
                    .Set("objects_max_centre_difference_m", centre)
                    .Set("objects_max_yaw_difference_deg", yaw)
                    .Set("objects_first_sample_max_centre_difference_m", firstCentre)
                    .Set("objects_first_sample_max_yaw_difference_deg", firstYaw)
                    .Set("first_differing_object_sample", first)
                    .Set("prop_max_pen_max_difference_m", prop));
                if (a.Trace.Objects != b.Trace.Objects)
                {
                    string outDir = Flag("-sceneLabOut");
                    if (!string.IsNullOrEmpty(outDir))
                    {
                        a.WriteTo(Path.Combine(outDir, "replay_first"));
                        b.WriteTo(Path.Combine(outDir, "replay_second"));
                    }
                }
            }
            report.Set("runs_compared_with_run_1", pairs);
            report.Set("objects_between_runs_2_and_3_identical", runs[1].Trace.Objects == runs[2].Trace.Objects);
            report.Set("prop_max_pen_max_difference_m", worstProp);
            report.Set("objects_first_sample_max_centre_difference_m", worstFirstCentre);
            string dir = Flag("-sceneLabOut");
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
                File.WriteAllText(Path.Combine(dir, "replays.json"), report.ToPrettyString());
            }
            Assert.LessOrEqual(worstCentre, 1e-4, "an object settled differently between runs by more than 0.1 mm (after the first sample)");
            Assert.LessOrEqual(worstYaw, 0.01, "an object settled differently between runs by more than 0.01 degrees (after the first sample)");
            Assert.LessOrEqual(worstFirstCentre, FirstObjectSampleBoundM, "an object's first sample (t = -2.0) differs between runs by more than 1 mm");
            Assert.LessOrEqual(worstFirstYaw, 0.01, "an object's first sample (t = -2.0) differs between runs by more than 0.01 degrees");
            Assert.LessOrEqual(worstProp, 1e-4, "prop_max_pen_m (scene state, out of the robots' hashes) differs between runs by more than the props' 0.1 mm settling bound");
        }

        /// <summary>
        /// The largest difference of prop_max_pen_m between two runs over every row of every robot's table (the column is scene-wide:
        /// the deepest penetration of any mover or dynamic prop). It is left out of the determinism hash, so a dynamic prop's settling in
        /// the first pre-roll steps (one of two states per scene load) does not read as robot nondeterminism, and is bounded here as the
        /// props' settling is in the objects trace.
        /// </summary>
        private static double PropDifference(EpisodeResult a, EpisodeResult b)
        {
            double worst = 0.0;
            foreach (var entry in a.Tables)
            {
                var other = b.Tables[entry.Key];
                for (int i = 0; i < System.Math.Min(entry.Value.RowCount, other.RowCount); i++)
                {
                    worst = System.Math.Max(worst, System.Math.Abs(Cell(entry.Value.Rows[i], TelemetryColumns.PropMaxPenM) - Cell(other.Rows[i], TelemetryColumns.PropMaxPenM)));
                }
            }
            return worst;
        }

        /// <summary>
        /// How far two runs of one physics-driven robot drift apart over all rows (planar position, yaw wrapped at 360), and the
        /// time each reached its goal (the first row whose remaining distance is 0; -1 when it never did).
        /// </summary>
        private static void Drift(TelemetryTable a, TelemetryTable b, out double position, out double yaw, out double arrivalA, out double arrivalB)
        {
            position = 0.0;
            yaw = 0.0;
            Assert.AreEqual(a.RowCount, b.RowCount, "the telemetry tables have different numbers of rows");
            for (int i = 0; i < a.RowCount; i++)
            {
                var x = a.Rows[i];
                var y = b.Rows[i];
                double dx = Cell(x, TelemetryColumns.RobotX) - Cell(y, TelemetryColumns.RobotX);
                double dz = Cell(x, TelemetryColumns.RobotZ) - Cell(y, TelemetryColumns.RobotZ);
                position = System.Math.Max(position, System.Math.Sqrt(dx * dx + dz * dz));
                double turn = System.Math.Abs(Cell(x, TelemetryColumns.RobotYawDeg) - Cell(y, TelemetryColumns.RobotYawDeg)) % 360.0;
                yaw = System.Math.Max(yaw, System.Math.Min(turn, 360.0 - turn));
            }
            arrivalA = ArrivalTime(a);
            arrivalB = ArrivalTime(b);
        }

        private static double Cell(TelemetryRow row, string column)
        {
            return double.Parse(row.Cell(column), System.Globalization.CultureInfo.InvariantCulture);
        }

        private static double ArrivalTime(TelemetryTable table)
        {
            foreach (var row in table.Rows)
            {
                if (row.Has(TelemetryColumns.RemainingDistanceM) && Cell(row, TelemetryColumns.RemainingDistanceM) == 0.0)
                {
                    return row.TimeS;
                }
            }
            return -1.0;
        }

        /// <summary>
        /// The first object sample (t = -2.0, the first pre-roll sample): a dynamic prop's settling takes one of two states there per
        /// scene load, up to 0.11 mm on the apartment's floor lamp (22 Oct), and no gate reads it (contract §8;
        /// tests/verify_v2/test_gates_ignore_the_pre_roll_object_samples.py). Its own bound, about 9 times the largest difference seen,
        /// set before the burn-in and revisited there; every later sample keeps 1e-4 m and 0.01 degrees.
        /// </summary>
        private const double FirstObjectSampleT = -2.0;
        private const double FirstObjectSampleBoundM = 1e-3;

        /// <summary>The largest centre and yaw differences between two object traces, the first sample (t = -2.0) apart.</summary>
        private static void ObjectDifference(string a, string b, out double centre, out double yaw, out double firstCentre, out double firstYaw, out string first)
        {
            centre = 0.0;
            yaw = 0.0;
            firstCentre = 0.0;
            firstYaw = 0.0;
            first = string.Empty;
            string[] x = a.Split('\n');
            string[] y = b.Split('\n');
            Assert.AreEqual(x.Length, y.Length, "the object traces have different numbers of lines");
            for (int i = 0; i < x.Length; i++)
            {
                if (x[i] == y[i] || x[i].Length == 0)
                {
                    continue;
                }
                var u = JsonValue.Parse(x[i]);
                var v = JsonValue.Parse(y[i]);
                double dx = Coordinate(u, "x") - Coordinate(v, "x");
                double dy = Coordinate(u, "y") - Coordinate(v, "y");
                double dz = Coordinate(u, "z") - Coordinate(v, "z");
                double distance = System.Math.Sqrt(dx * dx + dy * dy + dz * dz);
                u.TryGet("yaw_deg", out var yu);
                v.TryGet("yaw_deg", out var yv);
                double turn = System.Math.Abs(yu.AsDouble - yv.AsDouble) % 360.0;
                turn = System.Math.Min(turn, 360.0 - turn); // 180 and -179.99999 are 0.00001 apart
                u.TryGet("t", out var t);
                if (t.AsDouble <= FirstObjectSampleT + 1e-9)
                {
                    firstCentre = System.Math.Max(firstCentre, distance);
                    firstYaw = System.Math.Max(firstYaw, turn);
                }
                else
                {
                    centre = System.Math.Max(centre, distance);
                    yaw = System.Math.Max(yaw, turn);
                }
                if (first.Length == 0)
                {
                    u.TryGet("id", out var id);
                    first = id.AsString + " at t = " + t.AsDouble;
                }
            }
        }

        private static double Coordinate(JsonValue sample, string axis)
        {
            sample.TryGet("center", out var c);
            c.TryGet(axis, out var value);
            return value.AsDouble;
        }
    }
}
