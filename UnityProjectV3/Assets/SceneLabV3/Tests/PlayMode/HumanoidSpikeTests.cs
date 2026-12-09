// Lane B spike harness: S-HUM0 (stand, push) and S-HUM1 (walk and stop) on the physical humanoid.
// Entry points are filtered by name; results go to -sceneLabOut as JSON lines. The spikes are
// evidence-producing tests, not capability verdicts.

using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using NUnit.Framework;
using SceneLab.V3.Hazards;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Step;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class HumanoidSpikeTests
    {
        private readonly List<GameObject> _created = new List<GameObject>();

        [TearDown]
        public void Clean()
        {
            foreach (GameObject created in _created)
            {
                if (created != null)
                {
                    Object.DestroyImmediate(created);
                }
            }
            _created.Clear();
        }

        private static string OutDir()
        {
            string output = EditorCommandLine.Value("-sceneLabOut");
            // The spikes only run when asked for (-humSpike 1); the benchmark suite passes
            // -sceneLabOut too and must not execute them.
            if (string.IsNullOrEmpty(output) || EditorCommandLine.Value("-humSpike") != "1")
            {
                Assert.Ignore("spike harness needs -humSpike 1 and -sceneLabOut");
            }
            Directory.CreateDirectory(output);
            return output;
        }

        private void Ground()
        {
            GameObject floor = GameObject.CreatePrimitive(PrimitiveType.Cube);
            _created.Add(floor);
            floor.name = "ground";
            floor.layer = LayerMask.NameToLayer("Support");
            floor.transform.position = new Vector3(0f, -0.05f, 40f);
            floor.transform.localScale = new Vector3(12f, 0.1f, 120f);
            floor.GetComponent<Collider>().providesContacts = true;
        }

        private PhysHumanoidV3 Spawn(int capability, float speed)
        {
            GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(actor);
            actor.name = "robot:humanoid_phys_v1";
            actor.transform.position = new Vector3(0f, PhysHumanoidV3.HeightM * 0.5f, 0f);
            return PhysHumanoidBuilderV3.Build(actor, "humanoid_phys_v1", capability, null, 85f, speed);
        }

        private static float Percentile(List<float> values, float q)
        {
            if (values.Count == 0)
            {
                return 0f;
            }
            var sorted = new List<float>(values);
            sorted.Sort();
            return sorted[Mathf.Min(sorted.Count - 1, Mathf.FloorToInt(q * sorted.Count))];
        }

        private static string F(float value)
        {
            return value.ToString("0.####", CultureInfo.InvariantCulture);
        }

        [UnityTest]
        public IEnumerator Shum0_StandsTenSeconds()
        {
            string dir = OutDir();
            ManualStepClock.Configure();
            Ground();
            PhysHumanoidV3 humanoid = Spawn(4, 0f);
            var controllers = new List<IManualStepV3> { humanoid };
            float worstTilt = 0f;
            float tiltAfterSettle = 0f;
            float drift = 0f;
            Vector3 start = humanoid.transform.position;
            var lines = new List<string>();
            for (int frame = 0; frame < 500; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                float tilt = Vector3.Angle(humanoid.transform.up, Vector3.up);
                worstTilt = Mathf.Max(worstTilt, tilt);
                if (frame >= 50)
                {
                    tiltAfterSettle = Mathf.Max(tiltAfterSettle, tilt);
                }
                Vector3 p = humanoid.transform.position;
                drift = Mathf.Max(drift, new Vector2(p.x - start.x, p.z - start.z).magnitude);
                if (frame % 25 == 0)
                {
                    lines.Add("{\"frame\":" + frame + ",\"tilt\":" + F(tilt) + ",\"y\":" + F(p.y) +
                              ",\"stab\":" + F(humanoid.humanoidMetrics.stabiliserMaxNm) + "}");
                }
                yield return null;
            }
            var metrics = new SortedDictionary<string, object>();
            humanoid.CollectMetrics(metrics);
            File.WriteAllText(
                Path.Combine(dir, "shum0_stand.json"),
                "{\"worst_tilt_deg\":" + F(worstTilt) + ",\"tilt_after_settle_deg\":" + F(tiltAfterSettle) +
                ",\"drift_m\":" + F(drift) + ",\"stabiliser_max_nm\":" + F(humanoid.humanoidMetrics.stabiliserMaxNm) +
                ",\"final_y\":" + F(humanoid.transform.position.y) + ",\"trace\":[" + string.Join(",", lines) + "]}");
            TestContext.WriteLine("shum0 stand tilt=" + F(worstTilt) + " settled=" + F(tiltAfterSettle) +
                                  " stab=" + F(humanoid.humanoidMetrics.stabiliserMaxNm));
            Assert.Less(tiltAfterSettle, 5f);
            Assert.LessOrEqual(humanoid.humanoidMetrics.stabiliserMaxNm, PhysHumanoidV3.CeilingTorqueNm);
        }

        [UnityTest]
        public IEnumerator Shum0_FallsWhenPushedWithStabiliserOff()
        {
            string dir = OutDir();
            ManualStepClock.Configure();
            Ground();
            PhysHumanoidV3 humanoid = Spawn(4, 0f);
            humanoid.stabiliserEnabled = false;
            var controllers = new List<IManualStepV3> { humanoid };
            for (int frame = 0; frame < 100; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                yield return null;
            }
            // A one-off external push on the torso (test perturbation; not part of any controller).
            ArticulationBody torso = humanoid.links[0];
            torso.AddForce(Vector3.forward * 40f, ForceMode.Impulse);
            float worstTilt = 0f;
            for (int frame = 0; frame < 250; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                worstTilt = Mathf.Max(worstTilt, Vector3.Angle(humanoid.transform.up, Vector3.up));
                yield return null;
            }
            File.WriteAllText(Path.Combine(dir, "shum0_push_off.json"),
                "{\"worst_tilt_deg\":" + F(worstTilt) + ",\"final_y\":" + F(humanoid.transform.position.y) + "}");
            TestContext.WriteLine("shum0 push stabiliser off tilt=" + F(worstTilt));
            Assert.Greater(worstTilt, 45f);
        }

        [System.Serializable]
        private sealed class SweepCase
        {
            public string name = "default";
            public string overlay = "";
            public float speed = 1.5f;
            public float route = 10f;
            public int seed = 11;
            public float seconds = 24f;
            public float bound = 100f;
            public bool series = false;
            public float jitter = 1f;
            public int capability = 5;
            public float hurdleZ = -1f;
            public float stopAt = -1f;
            public float measureFrom = 3f;
            public float measureTo = 7f;
        }

        [System.Serializable]
        private sealed class SweepFile
        {
            public SweepCase[] cases = new SweepCase[0];
        }

        [UnityTest]
        [Timeout(3600000)]
        public IEnumerator Shum1_Sweep()
        {
            string dir = OutDir();
            string sweepPath = EditorCommandLine.Value("-humSweep");
            SweepFile file = new SweepFile { cases = new[] { new SweepCase() } };
            if (!string.IsNullOrEmpty(sweepPath))
            {
                file = JsonUtility.FromJson<SweepFile>(File.ReadAllText(sweepPath));
            }
            var summary = new List<string>();
            foreach (SweepCase c in file.cases)
            {
                ManualStepClock.Configure();
                Ground();
                var rng = new System.Random(c.seed);
                float yaw = ((float)rng.NextDouble() - 0.5f) * 4f * c.jitter;
                float dx = ((float)rng.NextDouble() - 0.5f) * 0.06f * c.jitter;
                int preroll = Mathf.RoundToInt((float)rng.NextDouble() * 25f * (c.jitter > 1f ? 1f : 0f));
                GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
                _created.Add(actor);
                actor.name = "robot:humanoid_phys_v1";
                actor.transform.position = new Vector3(dx, PhysHumanoidV3.HeightM * 0.5f, 0f);
                actor.transform.rotation = Quaternion.Euler(0f, yaw, 0f);
                PhysHumanoidV3 humanoid = PhysHumanoidBuilderV3.Build(
                    actor, "humanoid_phys_v1", c.capability, null, c.bound, c.speed);
                humanoid.routeLengthM = c.route;
                if (c.hurdleZ > 0f)
                {
                    GameObject hurdle = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    _created.Add(hurdle);
                    hurdle.name = "hurdle:test";
                    hurdle.layer = LayerMask.NameToLayer("Support");
                    hurdle.transform.position = new Vector3(0f, 0.125f, c.hurdleZ);
                    hurdle.transform.localScale = new Vector3(4f, 0.25f, 0.3f);
                    hurdle.GetComponent<Collider>().providesContacts = true;
                    HurdleMarkerV3 marker = hurdle.AddComponent<HurdleMarkerV3>();
                    marker.height_m = 0.25f;
                    marker.depth_m = 0.3f;
                    marker.width_m = 4f;
                }
                humanoid.gaitOverrideJson = c.overlay;
                var controllers = new List<IManualStepV3> { humanoid };
                for (int pr = 0; pr < preroll; pr++)
                {
                    ManualStepClock.StepFrame(null);
                }
                var trace = new List<string>();
                float worstTilt = 0f;
                float stabMax = 0f;
                float stabSum = 0f;
                int stabN = 0;
                float steadySum = 0f;
                int steadyN = 0;
                float stoppedFor = 0f;
                float maxYawTau = 0f;
                int flightFrames = 0;
                float triggerSpeed = -1f;
                float triggerDist = 0f;
                float stopTravel = -1f;
                float stopTime = -1f;
                float latencyS = -1f;
                int triggerFrame = 0;
                var recentSpeed = new List<float>();
                var stabSamples = new List<float>();
                var seriesRows = new List<string>();
                float stopZ = float.NaN;
                bool fell = false;
                Vector3 startPos = actor.transform.position;
                Vector3 heading = actor.transform.forward;
                int frames = Mathf.RoundToInt(c.seconds / 0.02f);
                for (int frame = 0; frame < frames; frame++)
                {
                    ManualStepClock.StepFrame(controllers);
                    Vector3 pos = actor.transform.position;
                    float dist = Vector3.Dot(pos - startPos, heading);
                    float tilt = Vector3.Angle(actor.transform.up, Vector3.up);
                    worstTilt = Mathf.Max(worstTilt, tilt);
                    Vector3 vel = humanoid.pelvis.linearVelocity;
                    float vf = Vector3.Dot(vel, heading);
                    stabMax = Mathf.Max(stabMax, humanoid.stabiliserNowNm);
                    if (!humanoid.gait.footContact[0] && !humanoid.gait.footContact[1])
                    {
                        flightFrames++;
                    }
                    maxYawTau = Mathf.Max(maxYawTau, Mathf.Abs(humanoid.gait.yawTorqueNm));
                    stabSum += humanoid.stabiliserNowNm;
                    stabSamples.Add(humanoid.stabiliserNowNm);
                    if (c.series)
                    {
                        HumanoidGaitV3 sg = humanoid.gait;
                        seriesRows.Add(F(frame * 0.02f) + "," + F(dist) + "," + F(vf) + "," + F(humanoid.stabiliserNowNm) + "," +
                                       F(tilt) + "," + F(humanoid.pelvis.angularVelocity.x) + "," + sg.stance + "," + F(sg.stateTime) + "," +
                                       (sg.footContact[0] ? 1 : 0) + (sg.footContact[1] ? 1 : 0) + "," + F(sg.hipTorqueNm[0]) + "," + F(sg.hipTorqueNm[1]) + "," +
                                       F(sg.kneeTorqueNm[0]) + "," + F(sg.kneeTorqueNm[1]) + "," + F(sg.ankleTorqueNm[0]) + "," + F(sg.ankleTorqueNm[1]) + "," +
                                       F(sg.yawTorqueNm) + "," + F(sg.headingErrorRad * Mathf.Rad2Deg) + "," + sg.jumpState + "," + F(pos.y) + "," + F(sg.footHeightM[0]) + "," + F(sg.footHeightM[1]) + "," + F(sg.LowestFootY()) + "," + F(sg.jumpScale) + "," + F(sg.ankle[0].transform.position.z - c.hurdleZ) + "," + F(sg.ankle[0].transform.position.y) + "," + F(sg.ankle[1].transform.position.z - c.hurdleZ) + "," + F(sg.ankle[1].transform.position.y) + "," + F(humanoid.stabiliserRollNm) + "," + F(humanoid.stabiliserPitchNm));
                    }
                    stabN++;
                    recentSpeed.Add(vf);
                    if (c.stopAt > 0f && triggerSpeed < 0f && dist >= c.stopAt)
                    {
                        int n = Mathf.Min(10, recentSpeed.Count);
                        float sum = 0f;
                        for (int k = recentSpeed.Count - n; k < recentSpeed.Count; k++) { sum += recentSpeed[k]; }
                        triggerSpeed = sum / n;
                        triggerDist = dist;
                        triggerFrame = frame;
                        humanoid.emergencyStop = true;
                    }
                    if (triggerSpeed >= 0f && latencyS < 0f && vf < 0.97f * triggerSpeed)
                    {
                        latencyS = (frame - triggerFrame) * 0.02f;
                    }
                    if (triggerSpeed >= 0f && stopTravel < 0f && vf < 0.1f)
                    {
                        stopTravel = dist - triggerDist;
                        stopTime = (frame - triggerFrame) * 0.02f;
                    }
                    if (dist > c.measureFrom && dist < c.measureTo)
                    {
                        steadySum += vf;
                        steadyN++;
                    }
                    if (tilt > 45f || pos.y < 0.5f)
                    {
                        fell = true;
                        break;
                    }
                    if (frame % 5 == 0 && file.cases.Length <= 40)
                    {
                        HumanoidGaitV3 g = humanoid.gait;
                        trace.Add("[" + F(frame * 0.02f) + "," + F(dist) + "," + F(vf) + "," + F(tilt) + "," +
                                  F(humanoid.stabiliserNowNm) + "," + g.stance + "," + g.stepsTaken + "," +
                                  ((g.footContact[0] ? 2 : 0) + (g.footContact[1] ? 1 : 0)) + "," +
                                  F(g.footTargetM) + "," + F(pos.y) + "," + F(g.thrustNm) + "," +
                                  F(g.hip[0].jointPosition[0] * Mathf.Rad2Deg) + "," + F(g.knee[0].jointPosition[0] * Mathf.Rad2Deg) + "," +
                                  F(g.ankle[0].jointPosition[0] * Mathf.Rad2Deg) + "," + F(g.hip[1].jointPosition[0] * Mathf.Rad2Deg) + "," +
                                  F(g.knee[1].jointPosition[0] * Mathf.Rad2Deg) + "," + F(g.ankle[1].jointPosition[0] * Mathf.Rad2Deg) + "," +
                                  F(g.footHeightM[0]) + "," + F(g.footHeightM[1]) + "," + F(g.hipTorqueNm[0]) + "," + F(g.kneeTorqueNm[0]) + "," + F(g.headingErrorRad * Mathf.Rad2Deg) + "," + F(g.yawTorqueNm) + "]");
                    }
                    if (vel.magnitude < 0.06f && dist > c.route * 0.5f)
                    {
                        stoppedFor += 0.02f;
                        if (float.IsNaN(stopZ))
                        {
                            stopZ = dist;
                        }
                        if (stoppedFor >= 3.2f)
                        {
                            break;
                        }
                    }
                    else
                    {
                        stoppedFor = 0f;
                        stopZ = float.NaN;
                    }
                    if ((frame & 7) == 0)
                    {
                        yield return null;
                    }
                }
                Vector3 end = actor.transform.position;
                float finalDist = Vector3.Dot(end - startPos, heading);
                float lateral = Vector3.Dot(end - startPos, Vector3.Cross(Vector3.up, heading));
                var hm = new SortedDictionary<string, object>();
                humanoid.CollectMetrics(hm);
                string row = "{\"name\":\"" + c.name + "\",\"seed\":" + c.seed + ",\"speed_cmd\":" + F(c.speed) +
                    ",\"fell\":" + (fell ? "true" : "false") + ",\"worst_tilt_deg\":" + F(worstTilt) +
                    ",\"final_dist_m\":" + F(finalDist) + ",\"lateral_m\":" + F(lateral) +
                    ",\"steady_speed_m_s\":" + F(steadyN > 0 ? steadySum / steadyN : 0f) +
                    ",\"stop_dist_m\":" + F(float.IsNaN(stopZ) ? -1f : stopZ) +
                    ",\"stopped_upright_3s\":" + (stoppedFor >= 3.2f && worstTilt < 15f ? "true" : "false") +
                    ",\"stabiliser_max_nm\":" + F(stabMax) + ",\"stabiliser_mean_nm\":" + F(stabN > 0 ? stabSum / stabN : 0f) +
                    ",\"steps\":" + humanoid.gait.stepsTaken + ",\"trigger_speed\":" + F(triggerSpeed) + ",\"stop_travel_m\":" + F(stopTravel) + ",\"stop_time_s\":" + F(stopTime) + ",\"latency_s\":" + F(latencyS) + ",\"hurdle_outcome\":\"" + (hm.ContainsKey("outcome_code") ? hm["outcome_code"] : "") + "\",\"took_off\":" + (humanoid.humanoidMetrics.tookOff ? "true" : "false") + ",\"speed_before_takeoff\":" + F(humanoid.humanoidMetrics.runSpeedBeforeTakeoffMps) + ",\"hurdle_contact\":" + (humanoid.humanoidMetrics.hurdleContact ? "true" : "false") + ",\"hurdle_link\":\"" + humanoid.humanoidMetrics.hurdleContactLink + "\",\"hurdle_hit_pelvis_to_hurdle_m\":" + F(humanoid.humanoidMetrics.hurdleContactDistM) + ",\"hurdle_clearance_m\":" + F(humanoid.humanoidMetrics.hurdleClearanceM) + ",\"fall_after_landing\":" + (humanoid.humanoidMetrics.fallAfterLanding ? "true" : "false") + ",\"flight_s\":" + F(flightFrames * 0.02f) + ",\"stab_p99_nm\":" + F(Percentile(stabSamples, 0.99f)) + ",\"stab_p999_nm\":" + F(Percentile(stabSamples, 0.999f)) + ",\"hip_dof\":" + humanoid.gait.hip[0].dofCount + ",\"max_yaw_tau\":" + F(maxYawTau) + "}";
                summary.Add(row);
                File.WriteAllText(Path.Combine(dir, "shum1_summary.json"), "[" + string.Join(",\n", summary) + "]");
                if (c.series)
                {
                    File.WriteAllText(Path.Combine(dir, "series_" + c.name + "_" + c.seed + ".csv"), "t,dist,vf,stab,tilt,wx,stance,stateT,contacts,hipT0,hipT1,kneeT0,kneeT1,ankT0,ankT1,yawT,headErr,jump,y,fh0,fh1,lowFoot,jscale,az0,ay0,az1,ay1,stabRoll,stabPitch\n" + string.Join("\n", seriesRows));
                }
                File.WriteAllText(
                    Path.Combine(dir, "trace_" + c.name + "_" + c.seed + ".json"),
                    "{\"cols\":[\"t\",\"dist\",\"vf\",\"tilt\",\"stab\",\"stance\",\"steps\",\"contacts\",\"foot_target\",\"y\",\"thrust\",\"hip0\",\"knee0\",\"ank0\",\"hip1\",\"knee1\",\"ank1\",\"fh0\",\"fh1\",\"hipT0\",\"kneeT0\",\"head_err\",\"yaw_tau\"],\"rows\":[" +
                    string.Join(",", trace) + "]}");
                foreach (GameObject created in _created)
                {
                    if (created != null)
                    {
                        Object.DestroyImmediate(created);
                    }
                }
                _created.Clear();
                yield return null;
            }
            File.WriteAllText(Path.Combine(dir, "shum1_summary.json"), "[" + string.Join(",\n", summary) + "]");
        }

        // Calibration of the ArticulationBody conventions the gait relies on: drive units, joint
        // sign (positive = limb swings backward) and the unit of jointForce.
        [UnityTest]
        public IEnumerator Calibrate_JointConventions()
        {
            string dir = OutDir();
            ManualStepClock.Configure();
            var rows = new List<string>();
            foreach (float stiffness in new[] { 100f, 10f, 1f })
            {
                var root = new GameObject("calroot");
                _created.Add(root);
                var rb = root.AddComponent<ArticulationBody>();
                rb.immovable = true;
                var arm = new GameObject("calarm");
                arm.transform.SetParent(root.transform, false);
                arm.transform.localPosition = new Vector3(0f, 0f, 0f);
                var ab = arm.AddComponent<ArticulationBody>();
                ab.jointType = ArticulationJointType.RevoluteJoint;
                ab.mass = 1f;
                ab.anchorPosition = Vector3.zero;
                ab.twistLock = ArticulationDofLock.LimitedMotion;
                ab.useGravity = true;
                // 1 kg point-ish mass 1 m below the joint: hangs along -Y
                ab.centerOfMass = new Vector3(0f, -1f, 0f);
                ab.inertiaTensor = new Vector3(0.1f, 0.1f, 0.1f);
                ArticulationDrive d = ab.xDrive;
                d.lowerLimit = -170f;
                d.upperLimit = 170f;
                d.stiffness = stiffness;
                d.damping = stiffness * 0.5f;
                d.forceLimit = 1e6f;
                d.target = 30f;
                ab.xDrive = d;
                for (int i = 0; i < 400; i++)
                {
                    ManualStepClock.StepFrame(null);
                }
                float qDeg = ab.jointPosition[0] * Mathf.Rad2Deg;
                Vector3 com = ab.worldCenterOfMass - root.transform.position;
                rows.Add("{\"stiffness\":" + F(stiffness) + ",\"joint_pos_deg\":" + F(qDeg) +
                         ",\"com_y\":" + F(com.y) + ",\"com_z\":" + F(com.z) + "}");
                UnityEngine.Object.DestroyImmediate(root);
                yield return null;
            }
            // jointForce unit: a horizontal-ish check. Hold target at 0 with zero stiffness and apply 9.81 N m.
            {
                var root = new GameObject("calroot2");
                _created.Add(root);
                var rb = root.AddComponent<ArticulationBody>();
                rb.immovable = true;
                var arm = new GameObject("calarm2");
                arm.transform.SetParent(root.transform, false);
                var ab = arm.AddComponent<ArticulationBody>();
                ab.jointType = ArticulationJointType.RevoluteJoint;
                ab.mass = 1f;
                ab.anchorPosition = Vector3.zero;
                ab.twistLock = ArticulationDofLock.LimitedMotion;
                ab.centerOfMass = new Vector3(0f, -1f, 0f);
                ab.inertiaTensor = new Vector3(0.1f, 0.1f, 0.1f);
                ArticulationDrive d = ab.xDrive;
                d.lowerLimit = -170f;
                d.upperLimit = 170f;
                d.stiffness = 0f;
                d.damping = 5f;
                d.forceLimit = 1e6f;
                ab.xDrive = d;
                // hold the arm at 90 degrees (horizontal) by torque: gravity torque is 9.81 N m
                ab.jointPosition = new ArticulationReducedSpace(Mathf.PI * 0.5f);
                for (int i = 0; i < 200; i++)
                {
                    ab.jointForce = new ArticulationReducedSpace(0f);
                    ManualStepClock.StepFrame(null);
                }
                float fall = ab.jointPosition[0] * Mathf.Rad2Deg;
                ab.jointPosition = new ArticulationReducedSpace(Mathf.PI * 0.5f);
                ab.jointVelocity = new ArticulationReducedSpace(0f);
                float worst = 0f;
                for (int i = 0; i < 200; i++)
                {
                    ab.jointForce = new ArticulationReducedSpace(-9.81f);
                    ManualStepClock.StepFrame(null);
                    worst = Mathf.Max(worst, Mathf.Abs(ab.jointPosition[0] * Mathf.Rad2Deg - 90f));
                }
                Vector3 com = ab.worldCenterOfMass - root.transform.position;
                rows.Add("{\"jointforce_test_free_fall_end_deg\":" + F(fall) +
                         ",\"held_max_dev_deg\":" + F(worst) + ",\"com_y\":" + F(com.y) + ",\"com_z\":" + F(com.z) + "}");
            }
            File.WriteAllText(Path.Combine(dir, "calibration.json"), "[" + string.Join(",", rows) + "]");
            yield return null;
        }

        private ArticulationBody CalArm(string name, bool gravity, float stiffness, float damping, out GameObject root)
        {
            root = new GameObject(name);
            _created.Add(root);
            var rb = root.AddComponent<ArticulationBody>();
            rb.immovable = true;
            var arm = new GameObject(name + "_arm");
            arm.transform.SetParent(root.transform, false);
            var ab = arm.AddComponent<ArticulationBody>();
            ab.jointType = ArticulationJointType.RevoluteJoint;
            ab.mass = 1f;
            ab.anchorPosition = Vector3.zero;
            ab.twistLock = ArticulationDofLock.LimitedMotion;
            ab.useGravity = gravity;
            ab.linearDamping = 0f;
            ab.angularDamping = 0f;
            ab.jointFriction = 0f;
            ab.automaticCenterOfMass = false;
            ab.automaticInertiaTensor = false;
            ab.centerOfMass = new Vector3(0f, -1f, 0f);
            ab.inertiaTensor = new Vector3(0.01f, 0.01f, 0.01f);
            ArticulationDrive d = ab.xDrive;
            d.lowerLimit = -170f;
            d.upperLimit = 170f;
            d.stiffness = stiffness;
            d.damping = damping;
            d.forceLimit = 1e6f;
            d.target = 0f;
            ab.xDrive = d;
            return ab;
        }

        [UnityTest]
        public IEnumerator Calibrate2_Units()
        {
            string dir = OutDir();
            ManualStepClock.Configure();
            var rows = new List<string>();
            // (a) jointForce 1 N m, no gravity, no drive: expected angle after 1 s = 0.5/1.01 rad = 28.4 deg
            {
                ArticulationBody ab = CalArm("ca", false, 0f, 0f, out GameObject root);
                for (int i = 0; i < 50; i++)
                {
                    ab.jointForce = new ArticulationReducedSpace(1f);
                    ManualStepClock.StepFrame(null);
                }
                Vector3 com = ab.worldCenterOfMass - root.transform.position;
                rows.Add("{\"case\":\"jointForce_1Nm_1s\",\"angle_deg\":" + F(ab.jointPosition[0] * Mathf.Rad2Deg) +
                         ",\"vel_rad_s\":" + F(ab.jointVelocity[0]) + ",\"com_z\":" + F(com.z) + ",\"com_y\":" + F(com.y) + "}");
                yield return null;
            }
            // (b) drive stiffness k, no damping, no gravity: oscillation about target 0 from 0.1 rad
            foreach (float k in new[] { 1f, 10f, 100f })
            {
                ArticulationBody ab = CalArm("cb" + k, false, k, 0f, out GameObject root);
                ab.jointPosition = new ArticulationReducedSpace(0.1f);
                float prev = ab.jointPosition[0];
                float firstCross = -1f;
                float t = 0f;
                float peak = 0f;
                for (int i = 0; i < 400; i++)
                {
                    ManualStepClock.StepFrame(null);
                    t += 0.02f;
                    float q = ab.jointPosition[0];
                    peak = Mathf.Max(peak, Mathf.Abs(q));
                    if (firstCross < 0f && prev > 0f && q <= 0f)
                    {
                        firstCross = t;
                    }
                    prev = q;
                }
                rows.Add("{\"case\":\"stiffness_" + k + "\",\"quarter_period_s\":" + F(firstCross) + ",\"peak_rad\":" + F(peak) + "}");
                yield return null;
            }
            // (c) gravity + drive: static sag with jointForce 0, damping 0.5k
            File.WriteAllText(Path.Combine(dir, "calibration2.json"), "[" + string.Join(",\n", rows) + "]");
        }

        [UnityTest]
        public IEnumerator Calibrate3_Signs()
        {
            string dir = OutDir();
            ManualStepClock.Configure();
            Vector3 gravity = Physics.gravity;
            Physics.gravity = Vector3.zero;
            GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            _created.Add(actor);
            actor.name = "robot:humanoid_phys_v1";
            actor.transform.position = new Vector3(0f, 2.0f, 0f);
            PhysHumanoidV3 h = PhysHumanoidBuilderV3.Build(actor, "humanoid_phys_v1", 4, null, 85f, 0f);
            h.stabiliserEnabled = false;
            h.EnsureGait();
            var rows = new List<string>();
            string[] names = { "hip", "knee", "ankle" };
            for (int joint = 0; joint < 3; joint++)
            {
                ArticulationBody tb = joint == 0 ? h.gait.hip[0] : joint == 1 ? h.gait.knee[0] : h.gait.ankle[0];
                foreach (ArticulationBody b in h.gait.hip) { Hold(b, 0f); }
                foreach (ArticulationBody b in h.gait.knee) { Hold(b, 0f); }
                foreach (ArticulationBody b in h.gait.ankle) { Hold(b, 0f); }
                Hold(tb, 40f);
                for (int i = 0; i < 100; i++)
                {
                    h.pelvis.WakeUp();
                    ManualStepClock.StepFrame(null);
                }
                Vector3 rel = h.gait.ankle[0].transform.position - h.pelvis.transform.position;
                Vector3 toe = h.gait.ankle[0].transform.TransformPoint(new Vector3(0f, 0f, 0.2f)) - h.gait.ankle[0].transform.position;
                rows.Add("{\"joint\":\"" + names[joint] + "\",\"target_deg\":40,\"q_deg\":" +
                         F(tb.jointPosition[0] * Mathf.Rad2Deg) + ",\"ankle_dz\":" + F(rel.z) + ",\"ankle_dy\":" + F(rel.y) +
                         ",\"toe_dy\":" + F(toe.y) + ",\"toe_dz\":" + F(toe.z) + ",\"asleep\":" + (h.pelvis.IsSleeping() ? "true" : "false") + ",\"sleepThr\":" + F(h.pelvis.sleepThreshold) + ",\"pelvis\":[" +
                         F(h.pelvis.transform.position.y) + "," + F(h.pelvis.transform.position.z) + "]}");
                yield return null;
            }
            // Publish probe: same drive, raw Physics.Simulate with and without PublishTransform.
            for (int variant = 0; variant < 2; variant++)
            {
                Hold(h.gait.hip[0], variant == 0 ? -30f : 30f);
                for (int i = 0; i < 100; i++)
                {
                    h.pelvis.WakeUp();
                    for (int k = 0; k < 4; k++) { Physics.Simulate(0.005f); }
                    if (variant == 1)
                    {
                        foreach (ArticulationBody b in actor.GetComponentsInChildren<ArticulationBody>(true)) { b.PublishTransform(); }
                    }
                }
                ArticulationBody th = h.gait.hip[0];
                rows.Add("{\"probe\":\"raw_simulate\",\"variant\":" + variant + ",\"q_deg\":" + F(th.jointPosition[0] * Mathf.Rad2Deg) +
                         ",\"thigh_wcom_z\":" + F(th.worldCenterOfMass.z - h.pelvis.worldCenterOfMass.z) + ",\"ankle_dz\":" +
                         F(h.gait.ankle[0].transform.position.z - h.pelvis.transform.position.z) + "}");
                yield return null;
            }
            foreach (ArticulationBody b in actor.GetComponentsInChildren<ArticulationBody>(true))
            {
                rows.Add("{\"body\":\"" + b.name + "\",\"type\":\"" + b.jointType + "\",\"isRoot\":" + (b.isRoot ? "true" : "false") +
                         ",\"dof\":" + b.dofCount + ",\"index\":" + b.index + ",\"mass\":" + F(b.mass) + ",\"immovable\":" +
                         (b.immovable ? "true" : "false") + ",\"twist\":\"" + b.twistLock + "\",\"enabled\":" + (b.enabled ? "true" : "false") +
                         ",\"posY\":" + F(b.transform.position.y) + ",\"parent\":\"" + (b.transform.parent != null ? b.transform.parent.name : "") + "\"}");
            }
            Physics.gravity = gravity;
            File.WriteAllText(Path.Combine(dir, "calibration3.json"), "[" + string.Join(",\n", rows) + "]");
        }

        private static void Hold(ArticulationBody b, float targetDeg)
        {
            ArticulationDrive d = b.xDrive;
            d.stiffness = 800f;
            d.damping = 80f;
            d.target = targetDeg;
            d.forceLimit = 1000f;
            b.xDrive = d;
        }

        [UnityTest]
        public IEnumerator Calibrate4_TransformSync()
        {
            string dir = OutDir();
            ManualStepClock.Configure();
            var rows = new List<string>();
            foreach (int mode in new[] { 0, 1, 2, 3 })
            {
                ArticulationBody ab = CalArm("cs" + mode, false, 0f, 0f, out GameObject root);
                var g = ab.gameObject;
                for (int i = 0; i < 20; i++)
                {
                    ab.jointForce = new ArticulationReducedSpace(0.5f);
                    Physics.Simulate(0.005f);
                    if (mode == 1) { ab.PublishTransform(); }
                    if (mode == 2) { Physics.SyncTransforms(); }
                    if (mode == 3) { ab.PublishTransform(); Physics.SyncTransforms(); }
                }
                rows.Add("{\"mode\":" + mode + ",\"q_deg\":" + F(ab.jointPosition[0] * Mathf.Rad2Deg) + ",\"localEulerX\":" +
                         F(g.transform.localRotation.eulerAngles.x) + ",\"q_after_publish_deg\":" + F(ab.jointPosition[0] * Mathf.Rad2Deg) + "}");
                yield return null;
                rows.Add("{\"mode\":" + mode + ",\"after_yield_localEulerX\":" + F(g.transform.localRotation.eulerAngles.x) + ",\"q_deg\":" + F(ab.jointPosition[0] * Mathf.Rad2Deg) + "}");
            }
            File.WriteAllText(Path.Combine(dir, "calibration4.json"), "[" + string.Join(",\n", rows) + "]");
        }

        [UnityTest]
        public IEnumerator Calibrate5_ChildPose()
        {
            string dir = OutDir();
            ManualStepClock.Configure();
            var rows = new List<string>();
            foreach (int variant in new[] { 0, 1, 2 })
            {
                var root = new GameObject("c5root" + variant);
                _created.Add(root);
                root.transform.position = new Vector3(0f, 3f, 0f);
                var rb = root.AddComponent<ArticulationBody>();
                rb.immovable = variant != 1;
                rb.useGravity = variant == 1;
                var arm = new GameObject("c5arm");
                arm.transform.SetParent(root.transform, false);
                if (variant == 2) { arm.transform.localPosition = new Vector3(0f, -0.1f, 0f); }
                var box = arm.AddComponent<BoxCollider>();
                box.size = new Vector3(0.1f, 1f, 0.1f);
                box.center = new Vector3(0f, -0.5f, 0f);
                var ab = arm.AddComponent<ArticulationBody>();
                ab.jointType = ArticulationJointType.RevoluteJoint;
                ab.mass = 2f;
                ab.anchorPosition = Vector3.zero;
                ab.twistLock = ArticulationDofLock.LimitedMotion;
                ab.useGravity = true;
                ArticulationDrive d = ab.xDrive;
                d.lowerLimit = -170f;
                d.upperLimit = 170f;
                d.stiffness = 0f;
                d.damping = 0.5f;
                d.forceLimit = 1e6f;
                ab.xDrive = d;
                ab.jointPosition = new ArticulationReducedSpace(0.8f);
                for (int i = 0; i < 25; i++)
                {
                    ManualStepClock.StepFrame(null);
                }
                rows.Add("{\"variant\":" + variant + ",\"q_deg\":" + F(ab.jointPosition[0] * Mathf.Rad2Deg) +
                         ",\"wcom\":[" + F(ab.worldCenterOfMass.x) + "," + F(ab.worldCenterOfMass.y) + "," + F(ab.worldCenterOfMass.z) +
                         "],\"pos\":[" + F(arm.transform.position.y) + "," + F(arm.transform.position.z) + "],\"euler_x\":" +
                         F(arm.transform.eulerAngles.x) + ",\"vel\":[" + F(ab.linearVelocity.y) + "," + F(ab.linearVelocity.z) + "],\"rootY\":" + F(root.transform.position.y) + "}");
                yield return null;
            }
            File.WriteAllText(Path.Combine(dir, "calibration5.json"), "[" + string.Join(",\n", rows) + "]");
        }

        [UnityTest]
        public IEnumerator Calibrate6_Axis()
        {
            string dir = OutDir();
            ManualStepClock.Configure();
            Vector3 gravity = Physics.gravity;
            Physics.gravity = Vector3.zero;
            var rows = new List<string>();
            Quaternion[] candidates =
            {
                Quaternion.identity,
                Quaternion.Euler(0f, 0f, 90f),
                Quaternion.Euler(0f, 90f, 0f),
                Quaternion.Euler(90f, 0f, 0f),
            };
            for (int c = 0; c < candidates.Length; c++)
            {
                GameObject actor = GameObject.CreatePrimitive(PrimitiveType.Capsule);
                _created.Add(actor);
                actor.name = "robot:humanoid_phys_v1";
                actor.transform.position = new Vector3(0f, 2.0f + c * 5f, 0f);
                PhysHumanoidV3 h = PhysHumanoidBuilderV3.Build(actor, "humanoid_phys_v1", 4, null, 85f, 0f);
                h.stabiliserEnabled = false;
                h.EnsureGait();
                ArticulationBody hip = h.gait.hip[0];
                hip.anchorRotation = candidates[c];
                hip.parentAnchorRotation = candidates[c];
                Hold(hip, 30f);
                for (int i = 0; i < 100; i++)
                {
                    h.pelvis.WakeUp();
                    ManualStepClock.StepFrame(null);
                }
                Quaternion rel = Quaternion.Inverse(h.pelvis.transform.rotation) * hip.transform.rotation;
                rel.ToAngleAxis(out float angle, out Vector3 axis);
                Vector3 ankle = h.gait.ankle[0].transform.position - h.pelvis.transform.position;
                rows.Add("{\"candidate\":" + c + ",\"q_deg\":" + F(hip.jointPosition[0] * Mathf.Rad2Deg) + ",\"rel_angle\":" + F(angle) +
                         ",\"axis\":[" + F(axis.x) + "," + F(axis.y) + "," + F(axis.z) + "],\"ankle_rel\":[" + F(ankle.x) + "," + F(ankle.y) + "," + F(ankle.z) + "]}");
                yield return null;
            }
            Physics.gravity = gravity;
            File.WriteAllText(Path.Combine(dir, "calibration6.json"), "[" + string.Join(",\n", rows) + "]");
        }

        [UnityTest]
        public IEnumerator Audit_StandingImpulse()
        {
            string dir = OutDir();
            ManualStepClock.Configure();
            Ground();
            PhysHumanoidV3 humanoid = Spawn(4, 0f);
            var controllers = new List<IManualStepV3> { humanoid };
            humanoid.auditDebug = true;
            string audit = Path.Combine(dir, "audit_stand");
            humanoid.OpenAudit(audit);
            for (int frame = 0; frame < 150; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                yield return null;
            }
            humanoid.CloseAudit();
            File.WriteAllText(Path.Combine(dir, "audit_stand_mass.txt"), F(humanoid.TotalMass));
        }

        [UnityTest]
        public IEnumerator Audit_WalkRow()
        {
            string dir = OutDir();
            ManualStepClock.Configure();
            Ground();
            PhysHumanoidV3 humanoid = Spawn(5, 1.5f);
            humanoid.routeLengthM = 6f;
            var controllers = new List<IManualStepV3> { humanoid };
            humanoid.auditDebug = true;
            string audit = Path.Combine(dir, "audit_walk");
            humanoid.OpenAudit(audit);
            for (int frame = 0; frame < 500; frame++)
            {
                ManualStepClock.StepFrame(controllers);
                yield return null;
            }
            humanoid.CloseAudit();
        }

        public sealed class ImpulseProbe : MonoBehaviour
        {
            public Vector3 sum;
            public Vector3 sumPointImpulse;
            public int callbacks;
            private void OnCollisionStay(Collision collision)
            {
                sum += collision.impulse;
                callbacks++;
                var points = new ContactPoint[collision.contactCount];
                collision.GetContacts(points);
                foreach (ContactPoint point in points)
                {
                    sumPointImpulse += point.impulse;
                }
            }
            private void OnCollisionEnter(Collision collision)
            {
                sum += collision.impulse;
                callbacks++;
            }
        }

        [UnityTest]
        public IEnumerator Calibrate7_FrictionImpulse()
        {
            string dir = OutDir();
            ManualStepClock.Configure();
            Ground();
            var rows = new List<string>();
            for (int variant = 0; variant < 2; variant++)
            {
                GameObject box = GameObject.CreatePrimitive(PrimitiveType.Cube);
                _created.Add(box);
                box.transform.position = new Vector3(variant * 3f, 0.1f, 0f);
                box.transform.localScale = new Vector3(0.2f, 0.2f, 0.2f);
                box.GetComponent<Collider>().providesContacts = true;
                var probe = box.AddComponent<ImpulseProbe>();
                Vector3 p0;
                float mass = 10f;
                if (variant == 0)
                {
                    var rb = box.AddComponent<Rigidbody>();
                    rb.mass = mass;
                    rb.linearVelocity = new Vector3(0f, 0f, 2f);
                    p0 = rb.mass * rb.linearVelocity;
                    for (int i = 0; i < 100; i++)
                    {
                        ManualStepClock.StepFrame(null);
                    }
                    Vector3 p1 = rb.mass * rb.linearVelocity;
                    rows.Add("{\"variant\":\"rigidbody\",\"dp\":[" + F(p1.x - p0.x) + "," + F(p1.y - p0.y) + "," + F(p1.z - p0.z) +
                             "],\"sum_impulse\":[" + F(probe.sum.x) + "," + F(probe.sum.y) + "," + F(probe.sum.z) + "],\"point_impulse\":[" + F(probe.sumPointImpulse.x) + "," + F(probe.sumPointImpulse.y) + "," + F(probe.sumPointImpulse.z) + "],\"callbacks\":" + probe.callbacks +
                             ",\"gravity_dp_y\":" + F(-mass * 9.81f * 100 * 0.02f) + "}");
                }
                else
                {
                    var ab = box.AddComponent<ArticulationBody>();
                    ab.mass = mass;
                    ab.linearVelocity = new Vector3(0f, 0f, 2f);
                    p0 = ab.mass * ab.linearVelocity;
                    for (int i = 0; i < 100; i++)
                    {
                        ManualStepClock.StepFrame(null);
                    }
                    Vector3 p1 = ab.mass * ab.linearVelocity;
                    rows.Add("{\"variant\":\"articulation\",\"dp\":[" + F(p1.x - p0.x) + "," + F(p1.y - p0.y) + "," + F(p1.z - p0.z) +
                             "],\"sum_impulse\":[" + F(probe.sum.x) + "," + F(probe.sum.y) + "," + F(probe.sum.z) + "],\"point_impulse\":[" + F(probe.sumPointImpulse.x) + "," + F(probe.sumPointImpulse.y) + "," + F(probe.sumPointImpulse.z) + "],\"callbacks\":" + probe.callbacks +
                             ",\"gravity_dp_y\":" + F(-mass * 9.81f * 100 * 0.02f) + "}");
                }
                yield return null;
            }
            File.WriteAllText(Path.Combine(dir, "calibration7.json"), "[" + string.Join(",\n", rows) + "]");
        }
    }
}
