// Spike S-STEP (S3-B24; 05 §11 "Time origin"): one physics step per rendered frame.
//
// The PlayMode phase of a job steps with Time.captureDeltaTime = fixedDeltaTime = 0.02 s, so that every
// frame advances exactly one physics step and the telemetry and the probes land on exact steps. This
// spike measures it on the real renderer: for each scenario it counts FixedUpdate calls per frame over
// 1,600 frames (a 2 s pre-roll and a 30 s episode), and frames per step in a WaitForFixedUpdate loop.
//   plain       frames with nothing to draw
//   render      a camera renders into a render target and is read back every frame (a heavy frame)
//   stall       every 10th frame is held up 60 ms of wall time (a frame three times the step)
//   timescale   the same with Time.timeScale = 0.5 (the replays never use it; recorded for the memo)
// The spike asserts that the stepping route holds in every scenario but timescale and records everything
// in -sceneLabOut/s_step.json. If it fails, the fallback is Physics.simulationMode = Script with an owned
// Physics.Simulate(0.02) per frame.

using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using NUnit.Framework;
using SceneLab.V2.Json;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V2.SpikeTests
{
    public sealed class StepSpikeTests
    {
        private const float StepS = 0.02f;
        private const int Frames = 1600;

        private sealed class StepCounter : MonoBehaviour
        {
            public int FixedCount;
            public int UpdateCount;
            public double LastFixedTime;

            private void FixedUpdate()
            {
                FixedCount++;
                LastFixedTime = Time.fixedTimeAsDouble;
            }

            private void Update()
            {
                UpdateCount++;
            }
        }

        private readonly List<Object> _created = new List<Object>();
        private readonly List<string> _logs = new List<string>();

        private void OnLog(string message, string stack, LogType type)
        {
            if (type != LogType.Log && _logs.Count < 16)
            {
                _logs.Add(type + ": " + (message.Length > 200 ? message.Substring(0, 200) : message));
            }
        }

        [TearDown]
        public void TearDown()
        {
            foreach (var o in _created)
            {
                if (o != null)
                {
                    Object.DestroyImmediate(o);
                }
            }
            _created.Clear();
            Time.captureDeltaTime = 0f;
            Time.timeScale = 1f;
        }

        private sealed class Result
        {
            public readonly Dictionary<int, int> StepsPerFrame = new Dictionary<int, int>();
            public int Frames;
            public int FirstFrameSteps = -1;
            public double FixedTimeElapsed;
            public double GameTimeElapsed;
            public double DeltaMin = double.PositiveInfinity;
            public double DeltaMax = double.NegativeInfinity;
            public double WallSeconds;
        }

        private IEnumerator Measure(string scenario, float timeScale, bool render, bool stall, Result result)
        {
            var go = new GameObject("step-counter:" + scenario);
            _created.Add(go);
            var counter = go.AddComponent<StepCounter>();
            Camera camera = null;
            RenderTexture target = null;
            Texture2D readback = null;
            if (render)
            {
                var cameraGo = new GameObject("cam:" + scenario);
                _created.Add(cameraGo);
                camera = cameraGo.AddComponent<Camera>();
                cameraGo.transform.position = new Vector3(0f, 2f, -5f);
                target = new RenderTexture(640, 360, 24, RenderTextureFormat.ARGB32);
                target.Create();
                camera.targetTexture = target;
                readback = new Texture2D(640, 360, TextureFormat.RGBA32, false);
                _created.Add(readback);
            }
            Time.captureDeltaTime = StepS;
            Time.timeScale = timeScale;
            yield return null; // settle: the first frame after the change is not counted
            int fixedBefore = counter.FixedCount;
            double fixedTime0 = Time.fixedTimeAsDouble;
            double time0 = Time.timeAsDouble;
            var wall = System.Diagnostics.Stopwatch.StartNew();
            for (int frame = 0; frame < Frames; frame++)
            {
                int before = counter.FixedCount;
                if (stall && frame % 10 == 9)
                {
                    System.Threading.Thread.Sleep(60);
                }
                if (render)
                {
                    camera.Render();
                    var previous = RenderTexture.active;
                    RenderTexture.active = target;
                    readback.ReadPixels(new Rect(0, 0, 640, 360), 0, 0);
                    RenderTexture.active = previous;
                }
                yield return null;
                int steps = counter.FixedCount - before;
                if (frame == 0)
                {
                    result.FirstFrameSteps = steps;
                }
                result.StepsPerFrame.TryGetValue(steps, out int n);
                result.StepsPerFrame[steps] = n + 1;
                result.DeltaMin = System.Math.Min(result.DeltaMin, Time.deltaTime);
                result.DeltaMax = System.Math.Max(result.DeltaMax, Time.deltaTime);
            }
            result.Frames = Frames;
            result.WallSeconds = wall.Elapsed.TotalSeconds;
            result.FixedTimeElapsed = Time.fixedTimeAsDouble - fixedTime0;
            result.GameTimeElapsed = Time.timeAsDouble - time0;
            if (target != null)
            {
                camera.targetTexture = null; // Unity logs an error if a camera's target is released
                target.Release();
                Object.DestroyImmediate(target);
            }
            Assert.Greater(counter.FixedCount - fixedBefore, 0, "no FixedUpdate ran");
        }

        private static JsonValue Row(string scenario, Result r)
        {
            var histogram = JsonValue.NewObject();
            var keys = new List<int>(r.StepsPerFrame.Keys);
            keys.Sort();
            foreach (int k in keys)
            {
                histogram.Set(k.ToString(), (long)r.StepsPerFrame[k]);
            }
            r.StepsPerFrame.TryGetValue(1, out int exactlyOne);
            return JsonValue.NewObject()
                .Set("scenario", scenario)
                .Set("frames", (long)r.Frames)
                .Set("steps_per_frame_histogram", histogram)
                .Set("frames_with_exactly_one_step", (long)exactlyOne)
                .Set("first_frame_steps", (long)r.FirstFrameSteps)
                .Set("fixed_time_elapsed_s", System.Math.Round(r.FixedTimeElapsed, 6))
                .Set("game_time_elapsed_s", System.Math.Round(r.GameTimeElapsed, 6))
                .Set("expected_elapsed_s", System.Math.Round(Frames * (double)StepS, 6))
                .Set("delta_time_min_s", System.Math.Round(double.IsInfinity(r.DeltaMin) ? 0.0 : r.DeltaMin, 6))
                .Set("delta_time_max_s", System.Math.Round(double.IsInfinity(r.DeltaMax) ? 0.0 : r.DeltaMax, 6))
                .Set("wall_seconds", System.Math.Round(r.WallSeconds, 3));
        }

        private sealed class WaitResult
        {
            public readonly Dictionary<int, int> StepsPerWait = new Dictionary<int, int>();
            public int Waits;
            public int FixedTotal;
            public int UpdateTotal;
        }

        // The loop the telemetry and the probes use: one WaitForFixedUpdate per step.
        private IEnumerator WaitLoop(WaitResult result)
        {
            var go = new GameObject("step-counter:wait-loop");
            _created.Add(go);
            var counter = go.AddComponent<StepCounter>();
            Time.captureDeltaTime = StepS;
            yield return null;
            int updates0 = counter.UpdateCount;
            int fixed0 = counter.FixedCount;
            for (int i = 0; i < Frames; i++)
            {
                int before = counter.FixedCount;
                yield return new WaitForFixedUpdate();
                int steps = counter.FixedCount - before;
                result.StepsPerWait.TryGetValue(steps, out int n);
                result.StepsPerWait[steps] = n + 1;
            }
            result.Waits = Frames;
            result.FixedTotal = counter.FixedCount - fixed0;
            result.UpdateTotal = counter.UpdateCount - updates0;
        }

        private static JsonValue WaitRow(WaitResult r)
        {
            var histogram = JsonValue.NewObject();
            var keys = new List<int>(r.StepsPerWait.Keys);
            keys.Sort();
            foreach (int k in keys)
            {
                histogram.Set(k.ToString(), (long)r.StepsPerWait[k]);
            }
            return JsonValue.NewObject()
                .Set("scenario", "wait_for_fixed_update_loop")
                .Set("waits", (long)r.Waits)
                .Set("steps_per_wait_histogram", histogram)
                .Set("fixed_updates_total", (long)r.FixedTotal)
                .Set("updates_total", (long)r.UpdateTotal);
        }

        [UnityTest, Timeout(900000)]
        public IEnumerator Stepping_CaptureDeltaTime_GivesOneStepPerFrame()
        {
            var rows = JsonValue.NewArray();
            bool holds = true;
            bool complete = false;
            var failures = new List<string>();
            LogAssert.ignoreFailingMessages = true;
            Application.logMessageReceived += OnLog;
            try
            {
            foreach (var scenario in new[]
            {
                new { Name = "plain", Scale = 1f, Render = false, Stall = false },
                new { Name = "render", Scale = 1f, Render = true, Stall = false },
                new { Name = "stall", Scale = 1f, Render = false, Stall = true },
                new { Name = "timescale", Scale = 0.5f, Render = false, Stall = false },
            })
            {
                var result = new Result();
                yield return Measure(scenario.Name, scenario.Scale, scenario.Render, scenario.Stall, result);
                rows.Add(Row(scenario.Name, result));
                result.StepsPerFrame.TryGetValue(1, out int exactlyOne);
                // The first counted frame may lag or lead by one step while the clock catches up.
                bool ok = exactlyOne >= Frames - 2;
                if (scenario.Name != "timescale" && !ok)
                {
                    holds = false;
                    failures.Add($"{scenario.Name}: {exactlyOne} of {Frames} frames had exactly one step");
                }
                Time.captureDeltaTime = 0f;
                Time.timeScale = 1f;
                yield return null;
            }
            var wait = new WaitResult();
            yield return WaitLoop(wait);
            rows.Add(WaitRow(wait));
            wait.StepsPerWait.TryGetValue(1, out int waitOne);
            if (waitOne < Frames - 2)
            {
                holds = false;
                failures.Add($"wait loop: {waitOne} of {Frames} waits advanced exactly one step");
            }
            complete = true;
            }
            finally
            {
                Application.logMessageReceived -= OnLog;
                LogAssert.ignoreFailingMessages = false;
                WriteReport(rows, holds && complete, complete);
            }
            Assert.IsTrue(holds, string.Join("; ", failures));
        }

        private void WriteReport(JsonValue rows, bool holds, bool complete)
        {

            string outDir = null;
            var args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == "-sceneLabOut")
                {
                    outDir = args[i + 1];
                }
            }
            if (!string.IsNullOrEmpty(outDir))
            {
                Directory.CreateDirectory(outDir);
                var logs = JsonValue.NewArray();
                foreach (string line in _logs)
                {
                    logs.Add(JsonValue.From(line));
                }
                var json = JsonValue.NewObject()
                    .Set("schema_version", "1.0")
                    .Set("item", "S3-B24 S-STEP")
                    .Set("unity_version", Application.unityVersion)
                    .Set("graphics_api", SystemInfo.graphicsDeviceType.ToString())
                    .Set("fixed_delta_time_s", System.Math.Round((double)Time.fixedDeltaTime, 6))
                    .Set("capture_delta_time_s", (double)StepS)
                    .Set("route", holds ? "Time.captureDeltaTime = fixedDeltaTime" : "fallback: Physics.simulationMode = Script, owned Physics.Simulate(0.02) per frame")
                    .Set("holds", holds)
                    .Set("complete", complete)
                    .Set("scenarios", rows)
                    .Set("logs", logs);
                File.WriteAllText(Path.Combine(outDir, "s_step.json"), json.ToPrettyString(), new UTF8Encoding(false));
            }
        }
    }
}
