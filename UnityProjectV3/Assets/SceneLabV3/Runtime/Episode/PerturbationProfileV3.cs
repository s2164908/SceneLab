// The frozen per-capability perturbation magnitudes (config/stage31_perturbations.json, pinned by
// stage31_lock.py). The profile's hash goes into every episode receipt, so a result can be traced to
// the exact magnitudes that produced it.

using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using SceneLab.V2.Json;

namespace SceneLab.V3.Episode
{
    public sealed class PerturbationProfileV3
    {
        public const string SchemaVersion = "stage31-perturbations/v1";

        public int capability;
        public string profileSha256;
        public float actorLateralM;
        public float actorAlongM;
        public float actorYawDeg;
        public float propLateralM;
        public float propAlongM;
        public float propYawDeg;
        public float fixtureLateralM;
        public float fixtureAlongM;
        public float fixtureYawDeg;
        public float ballLateralM;
        public float startDelayS;
        public float releaseHeightM;
        public float releaseSpeedMps;

        public static PerturbationProfileV3 Load(string path, int capability)
        {
            if (string.IsNullOrEmpty(path) || !File.Exists(path))
            {
                throw new FileNotFoundException(
                    "the seeded perturbation profile is missing: " + path);
            }
            byte[] bytes = File.ReadAllBytes(path);
            return Parse(bytes, capability);
        }

        public static PerturbationProfileV3 Parse(byte[] bytes, int capability)
        {
            JsonValue document = JsonValue.ParseUtf8(bytes);
            if (!document.TryGet("schema_version", out JsonValue schema) ||
                schema.AsString != SchemaVersion)
            {
                throw new InvalidDataException("perturbation profile schema is not " + SchemaVersion);
            }
            if (!document.TryGet("capabilities", out JsonValue capabilities) ||
                !capabilities.TryGet(
                    capability.ToString(System.Globalization.CultureInfo.InvariantCulture),
                    out JsonValue row))
            {
                throw new InvalidDataException(
                    "perturbation profile has no entry for capability " + capability);
            }
            var profile = new PerturbationProfileV3
            {
                capability = capability,
                profileSha256 = Sha256(bytes),
                actorLateralM = Magnitude(row, "actor_lateral_m"),
                actorAlongM = Magnitude(row, "actor_along_m"),
                actorYawDeg = Magnitude(row, "actor_yaw_deg"),
                propLateralM = Magnitude(row, "prop_lateral_m"),
                propAlongM = Magnitude(row, "prop_along_m"),
                propYawDeg = Magnitude(row, "prop_yaw_deg"),
                fixtureLateralM = Magnitude(row, "fixture_lateral_m"),
                fixtureAlongM = Magnitude(row, "fixture_along_m"),
                fixtureYawDeg = Magnitude(row, "fixture_yaw_deg"),
                ballLateralM = Magnitude(row, "ball_lateral_m"),
                startDelayS = Magnitude(row, "start_delay_s"),
                releaseHeightM = Magnitude(row, "release_height_m"),
                releaseSpeedMps = Magnitude(row, "release_speed_mps"),
            };
            return profile;
        }

        public JsonValue ToJson()
        {
            return JsonValue.NewObject()
                .Set("schema_version", SchemaVersion)
                .Set("capability", (long)capability)
                .Set("profile_sha256", profileSha256)
                .Set("actor_lateral_m", (double)actorLateralM)
                .Set("actor_along_m", (double)actorAlongM)
                .Set("actor_yaw_deg", (double)actorYawDeg)
                .Set("prop_lateral_m", (double)propLateralM)
                .Set("prop_along_m", (double)propAlongM)
                .Set("prop_yaw_deg", (double)propYawDeg)
                .Set("fixture_lateral_m", (double)fixtureLateralM)
                .Set("fixture_along_m", (double)fixtureAlongM)
                .Set("fixture_yaw_deg", (double)fixtureYawDeg)
                .Set("ball_lateral_m", (double)ballLateralM)
                .Set("start_delay_s", (double)startDelayS)
                .Set("release_height_m", (double)releaseHeightM)
                .Set("release_speed_mps", (double)releaseSpeedMps);
        }

        private static float Magnitude(JsonValue row, string key)
        {
            if (!row.TryGet(key, out JsonValue value))
            {
                throw new InvalidDataException("perturbation profile entry lacks " + key);
            }
            double number = value.AsDouble;
            if (double.IsNaN(number) || double.IsInfinity(number) || number < 0.0)
            {
                throw new InvalidDataException("perturbation magnitude " + key + " is invalid");
            }
            return (float)number;
        }

        private static string Sha256(byte[] bytes)
        {
            using (SHA256 hash = SHA256.Create())
            {
                var text = new StringBuilder();
                foreach (byte value in hash.ComputeHash(bytes))
                {
                    text.Append(value.ToString("x2", System.Globalization.CultureInfo.InvariantCulture));
                }
                return text.ToString();
            }
        }
    }
}
