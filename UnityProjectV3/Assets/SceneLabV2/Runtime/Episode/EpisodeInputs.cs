// in/episode.json, the episode's inputs (scenelab.contracts.v2.episode.EpisodeInputsV2; 05 §13; S3-B35).
//
// Python samples every perturbation (random.Random(seed), a fixed draw order) and the template applies the sampled
// values and never resamples. The file has two forms:
//   seed only   {"seed", "seed_set", "spec_sha256"} (the stage 2 launches pass {}; scripts/unity_v2_suite.py's
//               validation runs pass the seed): the nominal episode, the reference controller, no held-out camera.
//   episode_v2  the whole EpisodeInputsV2, recognised by its protocol_sha256: every field is then required, and the
//               episode applies them (EpisodePerturbation): each robot's lateral and yaw offsets, the light gain, each
//               mover's time offset, the controller ("reference" or "swapped", seed 66) and the held-out camera.
// No UnityEngine here: tools/SceneSpecV2Check compiles this file and reads Python's bytes with it (episode-inputs).

using System.Collections.Generic;
using System.IO;
using SceneLab.V2.Json;

namespace SceneLab.V2.Episode
{
    public sealed class RobotPerturbation
    {
        /// <summary>Sideways along the spawn's right (Unity yaw: right = (cos yaw, 0, -sin yaw)), metres.</summary>
        public double LateralM;

        /// <summary>Added to the spawn's yaw, degrees.</summary>
        public double YawDeg;

        /// <summary>The spawn after the offsets, as Python computed it; the episode checks the built pose against it.</summary>
        public double EffectiveX;
        public double EffectiveY;
        public double EffectiveZ;
        public double EffectiveYawDeg;
    }

    /// <summary>EpisodeInputsV2 as the episode reads it.</summary>
    public sealed class EpisodeInputs
    {
        public const string Reference = "reference";
        public const string Swapped = "swapped";

        public string SpecSha256;
        public long Seed;
        public string SeedSet = "in_loop";

        /// <summary>True for the whole EpisodeInputsV2 (protocol_sha256 present): only then are perturbations applied.</summary>
        public bool Full;

        public string ProtocolSha256;
        public readonly SortedDictionary<string, RobotPerturbation> Robots = new SortedDictionary<string, RobotPerturbation>(CodePointComparer.Instance);
        public double LightGain = 1.0;

        /// <summary>Each mover's schedule moves this much later: its pose at t is the keyframes' pose at t minus the offset.</summary>
        public readonly SortedDictionary<string, double> MoverTimeOffsetsS = new SortedDictionary<string, double>(CodePointComparer.Instance);

        public string Controller = Reference;
        public bool HeldOutCamera;

        public bool ControllerSwapped => Controller == Swapped;

        /// <summary>Reads in/episode.json; a missing file is the in-loop episode, seed 0 (03 §8.1 P9).</summary>
        public static EpisodeInputs Read(string path)
        {
            if (string.IsNullOrEmpty(path) || !File.Exists(path))
            {
                return new EpisodeInputs();
            }
            return Parse(File.ReadAllBytes(path));
        }

        public static EpisodeInputs Parse(byte[] bytes)
        {
            var inputs = new EpisodeInputs();
            var tree = JsonValue.ParseUtf8(bytes);
            if (tree.Kind != JsonKind.Object || tree.Count == 0)
            {
                return inputs; // the stage 2 launches pass an empty object
            }
            if (tree.TryGet("spec_sha256", out var spec) && spec.Kind == JsonKind.String)
            {
                inputs.SpecSha256 = spec.AsString;
            }
            if (tree.TryGet("seed", out var seed) && seed.Kind == JsonKind.Integer)
            {
                inputs.Seed = seed.AsInteger;
            }
            if (tree.TryGet("seed_set", out var set) && set.Kind == JsonKind.String)
            {
                inputs.SeedSet = set.AsString;
            }
            if (!tree.TryGet("protocol_sha256", out var protocol))
            {
                return inputs;
            }
            // The whole EpisodeInputsV2: every field is required, and a value the episode cannot apply is refused.
            inputs.Full = true;
            inputs.ProtocolSha256 = protocol.AsString;
            inputs.SpecSha256 = Get(tree, "spec_sha256").AsString;
            inputs.Seed = Get(tree, "seed").AsInteger;
            inputs.SeedSet = Get(tree, "seed_set").AsString;
            if (inputs.SeedSet != "in_loop" && inputs.SeedSet != "dvc" && inputs.SeedSet != "heldout")
            {
                throw new JsonFormatException($"episode inputs: /seed_set {inputs.SeedSet} is not in_loop, dvc or heldout");
            }
            foreach (var entry in Get(tree, "robots").Members)
            {
                var r = entry.Value;
                var spawn = Get(r, "effective_spawn");
                var position = Get(spawn, "position");
                inputs.Robots[entry.Key] = new RobotPerturbation
                {
                    LateralM = Get(r, "lateral_m").AsDouble,
                    YawDeg = Get(r, "yaw_deg").AsDouble,
                    EffectiveX = Get(position, "x").AsDouble,
                    EffectiveY = Get(position, "y").AsDouble,
                    EffectiveZ = Get(position, "z").AsDouble,
                    EffectiveYawDeg = Get(spawn, "yaw_deg").AsDouble,
                };
            }
            inputs.LightGain = Get(tree, "light_gain").AsDouble;
            if (!(inputs.LightGain > 0.0))
            {
                throw new JsonFormatException($"episode inputs: /light_gain {inputs.LightGain} is not positive");
            }
            foreach (var entry in Get(tree, "mover_time_offsets_s").Members)
            {
                inputs.MoverTimeOffsetsS[entry.Key] = entry.Value.AsDouble;
            }
            inputs.Controller = Get(tree, "controller").AsString;
            if (inputs.Controller != Reference && inputs.Controller != Swapped)
            {
                throw new JsonFormatException($"episode inputs: /controller {inputs.Controller} is not {Reference} or {Swapped}");
            }
            inputs.HeldOutCamera = Get(tree, "heldout_camera").AsBool;
            return inputs;
        }

        /// <summary>What the episode was asked to apply, for the receipt (and for the offline check of the reader).</summary>
        public JsonValue ToJson()
        {
            var robots = JsonValue.NewObject();
            foreach (var entry in Robots)
            {
                var r = entry.Value;
                robots.Set(entry.Key, JsonValue.NewObject()
                    .Set("lateral_m", r.LateralM)
                    .Set("yaw_deg", r.YawDeg)
                    .Set("effective_spawn", JsonValue.NewObject()
                        .Set("x", r.EffectiveX)
                        .Set("y", r.EffectiveY)
                        .Set("z", r.EffectiveZ)
                        .Set("yaw_deg", r.EffectiveYawDeg)));
            }
            var movers = JsonValue.NewObject();
            foreach (var entry in MoverTimeOffsetsS)
            {
                movers.Set(entry.Key, entry.Value);
            }
            return JsonValue.NewObject()
                .Set("form", Full ? "episode_v2" : "seed_only")
                .Set("seed", Seed)
                .Set("seed_set", SeedSet)
                .Set("spec_sha256", SpecSha256)
                .Set("protocol_sha256", ProtocolSha256)
                .Set("robots", robots)
                .Set("light_gain", LightGain)
                .Set("mover_time_offsets_s", movers)
                .Set("controller", Controller)
                .Set("heldout_camera", HeldOutCamera);
        }

        private static JsonValue Get(JsonValue tree, string key)
        {
            if (!tree.TryGet(key, out var value))
            {
                throw new JsonFormatException($"episode inputs: missing key {key}");
            }
            return value;
        }
    }
}
