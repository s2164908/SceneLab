// EditMode tests of the static gates on the built scene (S3-B28): the bodies the builder placed are the spec's bodies, and the gates find in them what they
// find in the spec (overlap, out of bounds, support, straight route corridor; StaticGates is a port of the Python pre-check, compared with it by
// tests/unity_v2/test_static_gates.py). Spec-agnostic: each test runs on whatever spec and catalogue the job supplies.

using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V2.Editor.Build;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V2.Spec;
using UnityEngine;

namespace SceneLab.V2.EditModeTests
{
    public sealed class StaticGatesTests
    {
        [TearDown]
        public void RemoveRoots()
        {
            foreach (var candidate in Object.FindObjectsByType<GameObject>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                if (candidate != null && candidate.transform.parent == null && candidate.name == SceneNames.Root)
                {
                    Object.DestroyImmediate(candidate);
                }
            }
        }

        private static List<string> Keys(IEnumerable<GateFinding> findings)
        {
            var keys = new List<string>();
            foreach (var finding in findings)
            {
                keys.Add(finding.Code + " " + finding.Pointer);
            }
            keys.Sort(System.StringComparer.Ordinal);
            return keys;
        }

        private static StaticGateResult Run(SceneSpecV2Dto spec, out SceneBuildOptions options)
        {
            options = TestSpec.Options();
            var build = SceneBuilderV2.Construct(spec, options);
            return StaticGateCheck.Run(build, spec, options.Catalogue, MotifExpansion.ExpandAll(spec, options.Catalogue));
        }

        private static double EastEdge(SceneSpecV2Dto spec)
        {
            double edge = 0.0;
            if (spec.shell is RoomShellDto rooms)
            {
                foreach (var room in rooms.rooms.Values)
                {
                    foreach (var corner in room.polygon)
                    {
                        edge = System.Math.Max(edge, corner.x);
                    }
                }
            }
            else if (spec.shell is YardShellDto yard)
            {
                edge = yard.extent_m.x_m;
            }
            return edge;
        }

        [Test]
        public void BuiltBodies_AreTheSpecsBodies_AndFindTheSameProblems()
        {
            var spec = TestSpec.Load();
            var result = Run(spec, out var options);
            if (options.Catalogue == null)
            {
                Assert.Pass("the job supplied no catalogue");
            }
            Assert.IsEmpty(result.Mismatches, string.Join("; ", result.Mismatches));
            CollectionAssert.AreEqual(Keys(result.SpecFindings), Keys(result.BuiltFindings));
            Assert.Greater(result.Bodies, 0);
        }

        [Test]
        public void ASeededLiftAndAShove_AreFoundInTheBuiltScene_AsTheSpecFindsThem()
        {
            var spec = TestSpec.Load();
            string chosen = null;
            foreach (var entry in spec.objects)
            {
                if (entry.Value.support.kind == SupportDto.Floor && entry.Value.motion.kind == MotionDto.None)
                {
                    chosen = entry.Key;
                    break;
                }
            }
            if (chosen == null)
            {
                Assert.Pass("the spec has no static object resting on the floor");
            }
            // lifted 0.3 m off the floor, then (second run) put 3 m beyond the shell's east edge (near, so the NavMesh bake stays small)
            spec.objects[chosen].transform.position.y += 0.3;
            var lifted = Run(spec, out var options);
            if (options.Catalogue == null)
            {
                Assert.Pass("the job supplied no catalogue");
            }
            string pointer = "/objects/" + JsonValue.EscapePointer(chosen);
            CollectionAssert.Contains(Keys(lifted.BuiltFindings), "support " + pointer);
            CollectionAssert.AreEqual(Keys(lifted.SpecFindings), Keys(lifted.BuiltFindings));
            Assert.IsEmpty(lifted.Mismatches, string.Join("; ", lifted.Mismatches));

            spec.objects[chosen].transform.position.y -= 0.3;
            spec.objects[chosen].transform.position.x = EastEdge(spec) + 3.0;
            var shoved = Run(spec, out _);
            CollectionAssert.Contains(Keys(shoved.BuiltFindings), "out_of_bounds " + pointer);
            CollectionAssert.AreEqual(Keys(shoved.SpecFindings), Keys(shoved.BuiltFindings));
            Assert.IsEmpty(shoved.Mismatches, string.Join("; ", shoved.Mismatches));
        }
    }
}
