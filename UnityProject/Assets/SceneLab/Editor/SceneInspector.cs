// Scene inspection -> SceneInspection schema (plan T03). Component presence is reported by type
// name and missing scripts are counted, never guessed.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using UnityEngine;

namespace SceneLab.Editor
{
    [Serializable]
    public sealed class InspectedObjectDto
    {
        public string path;
        public string name;
        public Vec3Dto position = new Vec3Dto();
        public string tag = "Untagged";
        public string layer = "Default";
        public List<string> components = new List<string>();
        public bool active = true;
        public int missing_script_count;
    }

    [Serializable]
    public sealed class InspectedPipeDto
    {
        public int ring_count;
        public List<Vec3Dto> ring_centres = new List<Vec3Dto>();
        public float measured_length_m;
        public int collider_segment_count;
        public int null_collider_count;
        public bool inward_normals_ok;
    }

    [Serializable]
    public sealed class SceneInspectionDto
    {
        public string schema_version = "1.0";
        public string scene_id;
        public string unity_version;
        public float fixed_timestep_s;
        public List<InspectedObjectDto> objects = new List<InspectedObjectDto>();
        public TagCountsDto tag_counts = new TagCountsDto();
        public int missing_script_count;
        public List<string> camera_ids = new List<string>();
        public InspectedPipeDto pipe = new InspectedPipeDto();
    }

    // JsonUtility cannot serialise arbitrary dictionaries; a fixed schema tag set is enough here.
    [Serializable]
    public sealed class TagCountsDto
    {
        public int PipeWall;
        public int GroundSupport;
        public int RobotBody;
        public int RobotWheel;
        public int ExitZone;
        public int Untagged;
    }

    public static class SceneInspector
    {
        public static SceneInspectionDto Inspect(SceneBuildResult scene)
        {
            var inspection = new SceneInspectionDto
            {
                scene_id = scene.spec.scene_id,
                unity_version = Application.unityVersion,
                fixed_timestep_s = Time.fixedDeltaTime,
            };
            int missing = 0;
            var cameraIds = new List<string>();
            Walk(scene.root.transform, scene.root.name, inspection, ref missing, cameraIds);
            inspection.missing_script_count = missing;
            inspection.camera_ids = cameraIds.OrderBy(id => id, StringComparer.Ordinal).ToList();

            var metadata = scene.pipe;
            var pipe = new InspectedPipeDto
            {
                ring_count = metadata.ring_count,
                collider_segment_count = metadata.collider_segment_count,
                inward_normals_ok = metadata.inward_normals_ok,
            };
            float length = 0.0f;
            for (int i = 0; i < metadata.ring_centres.Count; i++)
            {
                pipe.ring_centres.Add(ToDto(metadata.ring_centres[i]));
                if (i > 0)
                {
                    length += Vector3.Distance(metadata.ring_centres[i - 1], metadata.ring_centres[i]);
                }
            }
            pipe.measured_length_m = length;
            foreach (var segment in scene.pipeColliderSegments)
            {
                var collider = segment.GetComponent<MeshCollider>();
                if (collider == null || collider.sharedMesh == null)
                {
                    pipe.null_collider_count++;
                }
            }
            inspection.pipe = pipe;
            return inspection;
        }

        private static void Walk(
            Transform transform,
            string path,
            SceneInspectionDto inspection,
            ref int missing,
            List<string> cameraIds)
        {
            var components = transform.GetComponents<Component>();
            var inspected = new InspectedObjectDto
            {
                path = path,
                name = transform.name,
                position = ToDto(transform.position),
                tag = transform.tag,
                layer = LayerMask.LayerToName(transform.gameObject.layer),
            };
            foreach (var component in components)
            {
                if (component == null)
                {
                    inspected.missing_script_count++;
                    missing++;
                    continue;
                }
                inspected.components.Add(component.GetType().Name);
                if (component is Camera)
                {
                    cameraIds.Add(transform.name);
                }
            }
            inspected.active = transform.gameObject.activeInHierarchy;
            inspection.objects.Add(inspected);
            CountTag(inspection.tag_counts, transform.tag);
            for (int i = 0; i < transform.childCount; i++)
            {
                var child = transform.GetChild(i);
                Walk(child, path + "/" + child.name, inspection, ref missing, cameraIds);
            }
        }

        private static void CountTag(TagCountsDto counts, string tag)
        {
            switch (tag)
            {
                case "PipeWall":
                    counts.PipeWall++;
                    break;
                case "GroundSupport":
                    counts.GroundSupport++;
                    break;
                case "RobotBody":
                    counts.RobotBody++;
                    break;
                case "RobotWheel":
                    counts.RobotWheel++;
                    break;
                case "ExitZone":
                    counts.ExitZone++;
                    break;
                default:
                    counts.Untagged++;
                    break;
            }
        }

        public static Vec3Dto ToDto(Vector3 value)
        {
            return new Vec3Dto { x = value.x, y = value.y, z = value.z };
        }
    }
}
