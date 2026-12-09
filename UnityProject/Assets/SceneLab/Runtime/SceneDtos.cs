// Versioned SceneSpec / EpisodeInputs DTOs (plan T03 DTO parity).
//
// Field names are the schema field names verbatim (snake_case) so UnityEngine.JsonUtility can
// round-trip fixtures/scenes/pipe20.json without a mapping layer; the Python unity-tests command
// compares the re-serialised JSON against the canonical fixture.

using System;
using System.Collections.Generic;

namespace SceneLab
{
    public static class CommandLineArgs
    {
        public static string Value(string flag)
        {
            var args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == flag)
                {
                    return args[i + 1];
                }
            }
            return null;
        }

        public static string ProjectRoot()
        {
            return System.IO.Directory.GetParent(UnityEngine.Application.dataPath).FullName;
        }
    }

    [Serializable]
    public sealed class Vec3Dto
    {
        public float x;
        public float y;
        public float z;

        public UnityEngine.Vector3 ToVector3()
        {
            return new UnityEngine.Vector3(x, y, z);
        }
    }

    [Serializable]
    public sealed class PoseDto
    {
        public float x;
        public float y;
        public float z;
        public float yaw_deg;
        public float pitch_deg;
        public float roll_deg;

        public UnityEngine.Vector3 Position()
        {
            return new UnityEngine.Vector3(x, y, z);
        }

        public UnityEngine.Quaternion Rotation()
        {
            return UnityEngine.Quaternion.Euler(pitch_deg, yaw_deg, roll_deg);
        }

        public static PoseDto From(UnityEngine.Transform transform)
        {
            var euler = transform.eulerAngles;
            return new PoseDto
            {
                x = transform.position.x,
                y = transform.position.y,
                z = transform.position.z,
                yaw_deg = euler.y,
                pitch_deg = euler.x,
                roll_deg = euler.z,
            };
        }
    }

    [Serializable]
    public sealed class PipeSpecDto
    {
        public List<Vec3Dto> centreline = new List<Vec3Dto>();
        public float inner_radius_m;
        public int radial_segments;
        public int axial_segments;
        public float wall_thickness_m;
        public string material_id;
        public string collider_mode;
    }

    [Serializable]
    public sealed class RobotSpecDto
    {
        public string prefab_id;
        public PoseDto spawn = new PoseDto();
        public float envelope_radius_m;
        public List<Vec3Dto> waypoints = new List<Vec3Dto>();
        public float max_speed_m_s;
        public string controller;
        public float headlight_intensity;
        public string intensity_unit;
    }

    [Serializable]
    public sealed class LightingSpecDto
    {
        public float fixed_exposure_ev;
        public bool auto_exposure;
        public bool entry_proxy_enabled;
        public float entry_proxy_intensity;
        public float ambient_intensity;
        public List<string> approximation_notes = new List<string>();
    }

    [Serializable]
    public sealed class CameraSpecDto
    {
        public string camera_id;
        public PoseDto pose = new PoseDto();
        public string follow_target;
        public float fov_deg;
        public float near_m;
        public float far_m;
        public int width;
        public int height;
        public List<float> capture_times_s = new List<float>();
    }

    [Serializable]
    public sealed class EnvironmentSpecDto
    {
        public string preset;
        public string ground_material_id;
        public float outside_sun_intensity;
        public List<string> owned_asset_ids = new List<string>();
    }

    [Serializable]
    public sealed class ExtensionRefDto
    {
        public string source_sha256;
        public string artifact_id;
        public string entry_type;
        public string validator_policy_version;
    }

    [Serializable]
    public sealed class SceneSpecDto
    {
        public string schema_version;
        public string scene_id;
        public string units;
        public string render_pipeline;
        public int seed;
        public PipeSpecDto pipe = new PipeSpecDto();
        public RobotSpecDto robot = new RobotSpecDto();
        public LightingSpecDto lighting = new LightingSpecDto();
        public List<CameraSpecDto> cameras = new List<CameraSpecDto>();
        public EnvironmentSpecDto environment = new EnvironmentSpecDto();
        public ExtensionRefDto extension;
    }

    [Serializable]
    public sealed class EpisodeInputsDto
    {
        public string protocol_sha256;
        public int seed;
        public float lateral_x_offset_m;
        public float heading_yaw_offset_deg;
        public float lamp_gain;
        public PoseDto effective_robot_pose = new PoseDto();
        public float effective_lamp_intensity;
    }
}
