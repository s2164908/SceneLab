// The car's wheel substeps are set through a method (WheelCollider.ConfigureVehicleSubsteps) that the saved episode
// scene does not store, so they must be applied from code that runs in the loaded scene. This pins that: the call
// appears once in the runtime sources, in CarControllerV3.ApplyRuntimePhysics, and Awake calls it
// (docs/stage31/nonserialised_builder_properties.md, finding 3).

using System.IO;
using System.Text.RegularExpressions;
using NUnit.Framework;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class CarRuntimePhysicsV3Tests
    {
        [Test]
        public void VehicleSubstepsAreAppliedOnlyThroughTheRuntimeApply()
        {
            string runtime = Path.Combine(Application.dataPath, "SceneLabV3", "Runtime");
            int calls = 0;
            string where = null;
            foreach (string file in Directory.GetFiles(runtime, "*.cs", SearchOption.AllDirectories))
            {
                string text = File.ReadAllText(file);
                int count = Regex.Matches(text, @"\.ConfigureVehicleSubsteps\(").Count;
                if (count > 0)
                {
                    calls += count;
                    where = Path.GetFileName(file);
                }
            }
            Assert.AreEqual(1, calls, "ConfigureVehicleSubsteps is called from exactly one place");
            Assert.AreEqual("CarControllerV3.cs", where);
            string car = File.ReadAllText(Path.Combine(runtime, "Vehicle", "CarControllerV3.cs"));
            Match apply = Regex.Match(
                car,
                @"public void ApplyRuntimePhysics\(\)\s*\{(?<body>.*?)\n        \}",
                RegexOptions.Singleline);
            Assert.IsTrue(apply.Success, "ApplyRuntimePhysics exists");
            Assert.IsTrue(apply.Groups["body"].Value.Contains("ConfigureVehicleSubsteps"));
            Match awake = Regex.Match(
                car,
                @"private void Awake\(\)\s*\{(?<body>.*?)\n        \}",
                RegexOptions.Singleline);
            Assert.IsTrue(awake.Success, "the car has an Awake");
            Assert.IsTrue(awake.Groups["body"].Value.Contains("ApplyRuntimePhysics()"),
                "Awake re-applies the substeps in a loaded scene");
        }
    }
}
