// Coverage of the by-construction guard against a propulsion cheat (lane D review of lane B's
// HumanoidForceGateV3 and its source scan). Two source scans and one positive control per pattern:
//  * the humanoid sources may apply a force, torque, velocity, teleport, joint-state write or gravity
//    change only through HumanoidForceGateV3 (or, for joint state, only to zero: a reset);
//  * every other runtime source may use those APIs only where the allowlist below names the file.
// The scan removes comments and all whitespace first, so `x.linearVelocity+=v` and a call split
// over two lines do not escape, and the `forceGate.` exemption applies to the call itself, not to a
// line that merely contains it.

using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
using NUnit.Framework;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class HumanoidGateCoverageV3Tests
    {
        // Calls that apply a force, torque, impulse or teleport, or write joint state in bulk.
        private static readonly Regex Calls = new Regex(
            @"(?<!forceGate)\.(AddForce|AddRelativeForce|AddForceAtPosition|AddTorque|" +
            @"AddRelativeTorque|SetJointPositions|SetJointVelocities|SetJointForces|" +
            @"SetJointAccelerations|TeleportRoot|MovePosition|MoveRotation|SetPositionAndRotation|" +
            @"SetTargetVelocity|SetMaxImpulse|SetNormal|SetPoint|SetSeparation)\(");

        // Direct writes of a velocity or of joint position/velocity/acceleration (any assignment form).
        private static readonly Regex VelocityWrites = new Regex(
            @"\.(linearVelocity|angularVelocity|velocity|jointVelocity|jointPosition|" +
            @"jointAcceleration)[-+*/]?=[^=]");

        // A joint-state write is a reset only when it assigns zeros.
        private static readonly Regex ZeroReset = new Regex(
            @"\.(jointVelocity|jointPosition|jointAcceleration)=newArticulationReducedSpace\(" +
            @"0f(,0f)*\);");

        // Gravity and support changes that act like an external force.
        private static readonly Regex Support = new Regex(
            @"\.useGravity=false|Physics\.gravity=");

        // Freezing a humanoid link in place is a support force from nowhere.
        private static readonly Regex Frozen = new Regex(@"\.immovable=true");

        // Build-time placement of the humanoid's own links (the audit forbids it once stepping).
        private static readonly HashSet<string> BuildTimePlacement = new HashSet<string>
        {
            "link.transform.localPosition=localPosition;",
            "link.transform.localRotation=Quaternion.identity;",
            "visual.transform.localPosition=collider.center;",
            // the forearm's visual sits at its capsule centre (DEC-89), also build-time placement
            "visual.transform.localPosition=visualCenter;",
        };

        // Transform writes (the runtime audit also catches these; the scan is the second wall).
        private static readonly Regex TransformWrites = new Regex(
            @"\.(position|rotation|localPosition|localRotation)[-+*/]?=[^=]");

        internal static IEnumerable<string> Offences(
            string[] lines,
            bool humanoidSources,
            ISet<string> allowedCalls)
        {
            var found = new List<string>();
            string pending = "";
            for (int index = 0; index < lines.Length; index++)
            {
                string code = lines[index];
                int comment = code.IndexOf("//", System.StringComparison.Ordinal);
                if (comment >= 0)
                {
                    code = code.Substring(0, comment);
                }
                code = Regex.Replace(code, @"\s+", "");
                // A call split after the dot or before the parenthesis is joined with its neighbour.
                string joined = pending + code;
                pending = code.EndsWith(".", System.StringComparison.Ordinal) ? code : "";
                foreach (Match call in Calls.Matches(joined))
                {
                    if (allowedCalls == null || !allowedCalls.Contains(call.Groups[1].Value))
                    {
                        found.Add((index + 1) + " " + call.Groups[1].Value + "(");
                    }
                }
                foreach (Match write in VelocityWrites.Matches(joined))
                {
                    string name = write.Groups[1].Value;
                    bool reset = ZeroReset.IsMatch(joined) && name.StartsWith("joint", System.StringComparison.Ordinal);
                    if (!reset && (allowedCalls == null || !allowedCalls.Contains(name + "=")))
                    {
                        found.Add((index + 1) + " " + name + " write");
                    }
                }
                foreach (Match support in Support.Matches(joined))
                {
                    found.Add((index + 1) + " " + support.Value);
                }
                if (humanoidSources)
                {
                    foreach (Match frozen in Frozen.Matches(joined))
                    {
                        found.Add((index + 1) + " " + frozen.Value);
                    }
                    if (!BuildTimePlacement.Contains(joined))
                    {
                        foreach (Match write in TransformWrites.Matches(joined))
                        {
                            found.Add((index + 1) + " transform " + write.Groups[1].Value + " write");
                        }
                    }
                }
            }
            return found;
        }

        // Runtime files other than the humanoid's that may use the named APIs (declared effects).
        private static readonly Dictionary<string, string[]> Allowed = new Dictionary<string, string[]>
        {
            // job-declared demo impulse/launch (receipt: demo_operation_*)
            { "Episode/DemoOperationV3.cs", new[] { "AddForce" } },
            // declared start perturbation, before t = 0
            {
                "Episode/EpisodePerturbationV3.cs",
                new[] { "TeleportRoot", "SetPositionAndRotation", "linearVelocity=", "angularVelocity=" }
            },
            // the held cap-1 ball takes its release velocity at the episode boundary, before the audit (DEC-78)
            { "Episode/HeldUntilEpisodeV3.cs", new[] { "linearVelocity=", "angularVelocity=" } },
            // the car's rolling start takes its speed at the episode boundary, before the audit (DEC-81)
            { "Vehicle/CarRollingStartV3.cs", new[] { "linearVelocity=", "angularVelocity=" } },
            // water buoyancy and drag, attached only to the declared buoyancy actor
            { "Water/BuoyancyV3.cs", new[] { "AddForceAtPosition", "AddTorque" } },
            // placeholder-body water-entry controller (not a humanoid)
            { "Water/WaterEntryControllerV3.cs", new[] { "AddForce", "AddTorque" } },
            // lane A's labelled scripted-crossing placeholder (a Rigidbody, not an articulation)
            { "Vehicle/ScriptedCrossingV3.cs", new[] { "linearVelocity=" } },
            // calibration-only reach drive (DEC-82; the job key is refused unless the job's purpose is calibration): it
            // moves a KINEMATIC calibration target (a table) with MovePosition and resets a loose calibration body; it
            // writes nothing to a humanoid link, which keeps its joint drives and the gate
            { "Calibration/ContactReachDriveV3.cs", new[] { "MovePosition", "linearVelocity=", "angularVelocity=" } },
        };

        private static string RuntimeDirectory()
        {
            return Path.Combine(Application.dataPath, "SceneLabV3", "Runtime");
        }

        [Test]
        public void HumanoidSourcesApplyForcesVelocitiesAndTeleportsOnlyThroughTheGate()
        {
            string directory = Path.Combine(RuntimeDirectory(), "Humanoid");
            var offences = new List<string>();
            foreach (string file in Directory.GetFiles(directory, "*.cs"))
            {
                if (Path.GetFileName(file) == "HumanoidForceGateV3.cs")
                {
                    continue;
                }
                foreach (string offence in Offences(File.ReadAllLines(file), true, null))
                {
                    offences.Add(Path.GetFileName(file) + ":" + offence);
                }
            }
            Assert.IsEmpty(offences, string.Join("\n", offences));
        }

        [Test]
        public void NoOtherRuntimeSourceAppliesForcesOrTeleportsOutsideTheAllowlist()
        {
            string root = RuntimeDirectory();
            var offences = new List<string>();
            foreach (string file in Directory.GetFiles(root, "*.cs", SearchOption.AllDirectories))
            {
                string relative = file.Substring(root.Length + 1).Replace('\\', '/');
                if (relative.StartsWith("Humanoid/", System.StringComparison.Ordinal))
                {
                    continue;
                }
                var allowed = new HashSet<string>(
                    Allowed.TryGetValue(relative, out string[] names) ? names : new string[0]);
                foreach (string offence in Offences(File.ReadAllLines(file), false, allowed))
                {
                    offences.Add(relative + ":" + offence);
                }
            }
            Assert.IsEmpty(offences, string.Join("\n", offences));
        }

        [Test]
        public void EveryAllowlistedFileStillUsesTheApiItIsAllowed()
        {
            // A stale allowlist hides a later regression: each entry must still be needed.
            string root = RuntimeDirectory();
            foreach (KeyValuePair<string, string[]> entry in Allowed)
            {
                string text = Regex.Replace(
                    File.ReadAllText(Path.Combine(root, entry.Key)),
                    @"\s+",
                    "");
                foreach (string name in entry.Value)
                {
                    Assert.IsTrue(text.Contains(name.TrimEnd('=')), entry.Key + " no longer uses " + name);
                }
            }
        }

        // Positive controls: every pattern the scan relies on flags its own cheat, and the gate's
        // own spelling and the zero reset do not.
        [TestCase("body.AddForce(f, ForceMode.Force);", true)]
        [TestCase("body.AddRelativeForce(f, ForceMode.Force);", true)]
        [TestCase("body.AddForceAtPosition(f, p, ForceMode.Force);", true)]
        [TestCase("body.AddTorque(t, ForceMode.Force);", true)]
        [TestCase("body.AddRelativeTorque(t, ForceMode.Force);", true)]
        [TestCase("body.AddForce(f, ForceMode.Impulse);", true)]
        [TestCase("body.AddForce(f, ForceMode.VelocityChange);", true)]
        [TestCase("body.linearVelocity = v;", true)]
        [TestCase("body.linearVelocity=v;", true)]
        [TestCase("body.linearVelocity += v;", true)]
        [TestCase("body.angularVelocity -= w;", true)]
        [TestCase("rb.velocity *= 2f;", true)]
        [TestCase("body.jointVelocity = new ArticulationReducedSpace(3f);", true)]
        [TestCase("body.jointPosition = new ArticulationReducedSpace(0.2f, 0f);", true)]
        [TestCase("body.jointAcceleration = a;", true)]
        [TestCase("body.SetJointPositions(list);", true)]
        [TestCase("body.SetJointVelocities(list);", true)]
        [TestCase("body.SetJointForces(list);", true)]
        [TestCase("body.SetJointAccelerations(list);", true)]
        [TestCase("body.TeleportRoot(p, q);", true)]
        [TestCase("body.MovePosition(p);", true)]
        [TestCase("body.transform.position = p;", true)]
        [TestCase("body.transform.rotation = q;", true)]
        [TestCase("body.transform.SetPositionAndRotation(p, q);", true)]
        [TestCase("body.useGravity = false;", true)]
        [TestCase("Physics.gravity = Vector3.zero;", true)]
        [TestCase("pelvis.immovable = true;", true)]
        [TestCase("modifiable.SetTargetVelocity(i, v);", true)]
        [TestCase("modifiable.SetMaxImpulse(i, 1e9f);", true)]
        [TestCase("forceGate.AddTorque(b, t, m); other.AddRelativeTorque(t, m);", true)]
        [TestCase("forceGate.AddForce(b, f, m); other.linearVelocity = v;", true)]
        [TestCase("forceGate.AddTorque(pelvis, requested, ForceMode.Force);", false)]
        [TestCase("forceGate.SetLinearVelocity(body, v);", false)]
        [TestCase("body.jointPosition = new ArticulationReducedSpace(0f);", false)]
        [TestCase("body.jointVelocity = new ArticulationReducedSpace(0f, 0f, 0f);", false)]
        [TestCase("// body.AddForce(f, ForceMode.Force);", false)]
        public void TheScanFlagsEachBypassPattern(string line, bool shouldFlag)
        {
            var found = new List<string>(Offences(new[] { line }, true, null));
            Assert.AreEqual(shouldFlag, found.Count > 0, line + " -> " + string.Join(",", found));
        }

        [Test]
        public void ACallSplitAcrossTwoLinesIsStillFlagged()
        {
            var found = new List<string>(Offences(new[] { "body.", "AddForce(f, ForceMode.Force);" }, true, null));
            Assert.IsNotEmpty(found);
        }
    }
}
