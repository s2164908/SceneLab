// The static gates (StaticGates, a port of the Python pre-check) on the bodies the builder BUILT (S3-B28).
//
// StaticGates.Check takes bodies; here they come from the scene: each object's and motif member's catalogue box as its collider stands in the world, each
// robot's catalogue footprint at its holder's pose. They are compared with the spec's own bodies (StaticGates.ObjectBodiesFromSpec): a placement that the builder
// got wrong against the spec is a mismatch, and the findings of the built bodies are what the scene really contains at t = 0. The builder runs it at the end of
// P5 (the movers, dynamic props and robots exist only then), logs the result in the phase record and warns; it never fails the build (the Python pre-check decides).

using System;
using System.Collections.Generic;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V2.Spec;
using UnityEngine;

namespace SceneLab.V2.Editor.Build
{
    public sealed class StaticGateResult
    {
        public readonly List<GateFinding> BuiltFindings = new List<GateFinding>();
        public readonly List<GateFinding> SpecFindings = new List<GateFinding>();
        public readonly List<string> Mismatches = new List<string>();
        public int Bodies;
    }

    public static class StaticGateCheck
    {
        /// <summary>A placement that differs from the spec by more than this (1 mm) is a mismatch.</summary>
        public const double PlacementToleranceM = 0.001;
        public const double YawToleranceDeg = 0.01;

        public static StaticGateResult Run(SceneBuildResult build, SceneSpecV2Dto spec, CatalogueV2Dto catalogue, IList<MotifMember> members)
        {
            var result = new StaticGateResult();
            var specObjects = StaticGates.ObjectBodiesFromSpec(spec, catalogue, members);
            var specRobots = StaticGates.RobotBodiesFromSpec(spec, catalogue);
            var builtObjects = BuiltObjectBodies(build, spec, specObjects, members, result);
            var builtRobots = BuiltRobotBodies(build, spec, specRobots, result);
            result.Bodies = builtObjects.Count + builtRobots.Count;
            result.SpecFindings.AddRange(StaticGates.Check(spec, catalogue, specObjects, specRobots));
            result.BuiltFindings.AddRange(StaticGates.Check(spec, catalogue, builtObjects, builtRobots));
            return result;
        }

        /// <summary>The objects' and motif members' bodies as built (a missing one is a mismatch and stands in as the spec's own).</summary>
        public static List<GateBody> BuiltObjectBodies(SceneBuildResult build, SceneSpecV2Dto spec, IList<GateBody> specObjects, IList<MotifMember> members, StaticGateResult result)
        {
            var builtObjects = new List<GateBody>();
            int index = 0;
            foreach (var id in spec.objects.Keys)
            {
                AddBuilt(build, "/objects/" + JsonValue.EscapePointer(id), specObjects[index++], builtObjects, result, false);
            }
            foreach (var member in members)
            {
                AddBuilt(build, SceneBuilderV2.MemberPointer(member), specObjects[index++], builtObjects, result, false);
            }
            return builtObjects;
        }

        public static List<GateBody> BuiltRobotBodies(SceneBuildResult build, SceneSpecV2Dto spec, IList<GateBody> specRobots, StaticGateResult result)
        {
            var builtRobots = new List<GateBody>();
            int index = 0;
            foreach (var id in spec.robots.Keys)
            {
                AddBuilt(build, "/robots/" + JsonValue.EscapePointer(id), specRobots[index++], builtRobots, result, true);
            }
            return builtRobots;
        }

        /// <summary>The shell's walls as boxes (their colliders as built), for tests that compare a body with the walls.</summary>
        public static List<GateBody> WallBodies(SceneBuildResult build)
        {
            var bodies = new List<GateBody>();
            var shell = build.Root.transform.Find(SceneNames.ShellGroup);
            var walls = shell == null ? null : shell.Find("walls");
            if (walls == null)
            {
                return bodies;
            }
            foreach (var box in walls.GetComponentsInChildren<BoxCollider>(true))
            {
                var centre = box.transform.TransformPoint(box.center);
                var scale = box.transform.lossyScale;
                double hy = 0.5 * Math.Abs(box.size.y * scale.y);
                bodies.Add(new GateBody
                {
                    Pointer = "/shell/" + box.name,
                    Ident = box.name,
                    Cx = centre.x,
                    Cz = centre.z,
                    Hx = 0.5 * Math.Abs(box.size.x * scale.x),
                    Hz = 0.5 * Math.Abs(box.size.z * scale.z),
                    YawDeg = box.transform.eulerAngles.y,
                    Y0 = centre.y - hy,
                    Y1 = centre.y + hy,
                });
            }
            return bodies;
        }

        private static void AddBuilt(SceneBuildResult build, string entityPointer, GateBody expected, List<GateBody> into, StaticGateResult result, bool robot)
        {
            if (!build.Entities.TryGetValue(entityPointer, out var go))
            {
                result.Mismatches.Add($"{entityPointer}: not built");
                into.Add(expected);
                return;
            }
            GateBody built;
            if (robot)
            {
                // the footprint is the catalogue's box at the holder's pose (the articulation inside it is not a box)
                built = new GateBody
                {
                    Pointer = expected.Pointer,
                    Ident = expected.Ident,
                    Cx = go.transform.position.x,
                    Cz = go.transform.position.z,
                    Hx = expected.Hx,
                    Hz = expected.Hz,
                    YawDeg = go.transform.eulerAngles.y,
                    Y0 = go.transform.position.y,
                    Y1 = go.transform.position.y + (expected.Y1 - expected.Y0),
                    IsRobot = true,
                };
            }
            else if (TryBox(go, out var box))
            {
                var centre = box.transform.TransformPoint(box.center);
                var scale = box.transform.lossyScale;
                double hx = 0.5 * Math.Abs(box.size.x * scale.x);
                double hy = 0.5 * Math.Abs(box.size.y * scale.y);
                double hz = 0.5 * Math.Abs(box.size.z * scale.z);
                built = new GateBody
                {
                    Pointer = expected.Pointer,
                    Ident = expected.Ident,
                    Cx = centre.x,
                    Cz = centre.z,
                    Hx = hx,
                    Hz = hz,
                    YawDeg = box.transform.eulerAngles.y,
                    Y0 = centre.y - hy,
                    Y1 = centre.y + hy,
                };
            }
            else
            {
                result.Mismatches.Add($"{entityPointer}: no catalogue box collider");
                into.Add(expected);
                return;
            }
            Compare(entityPointer, expected, built, result);
            into.Add(built);
        }

        private static bool TryBox(GameObject go, out BoxCollider box)
        {
            foreach (var candidate in go.GetComponentsInChildren<BoxCollider>(true))
            {
                if (candidate.name == "collider" || candidate.name == "placeholder")
                {
                    box = candidate;
                    return true;
                }
            }
            box = null;
            return false;
        }

        private static void Compare(string pointer, GateBody expected, GateBody built, StaticGateResult result)
        {
            double worst = Math.Max(Math.Max(Math.Abs(expected.Cx - built.Cx), Math.Abs(expected.Cz - built.Cz)),
                Math.Max(Math.Max(Math.Abs(expected.Hx - built.Hx), Math.Abs(expected.Hz - built.Hz)),
                    Math.Max(Math.Abs(expected.Y0 - built.Y0), Math.Abs(expected.Y1 - built.Y1))));
            double yaw = Math.Abs(Mathf.DeltaAngle((float)expected.YawDeg, (float)built.YawDeg));
            // a box turned by 180 degrees is the same box
            double yawFolded = Math.Min(yaw, Math.Abs(180.0 - yaw));
            if (worst > PlacementToleranceM || yawFolded > YawToleranceDeg)
            {
                result.Mismatches.Add($"{pointer}: placement differs from the spec by {worst:0.0000} m and {yawFolded:0.000} degrees");
            }
        }

        public static JsonValue FindingsJson(IList<GateFinding> findings)
        {
            var list = JsonValue.NewArray();
            foreach (var finding in findings)
            {
                list.Add(JsonValue.NewObject().Set("code", finding.Code).Set("pointer", finding.Pointer).Set("message", finding.Message));
            }
            return list;
        }
    }
}
