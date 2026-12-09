// Deterministic scene construction from a typed SceneSpec (plan T03).
//
// Construct() is pure scene construction and is used by EditMode/PlayMode tests; the editor-only
// SceneBuildEntry wraps it to save Assets/SceneLab/Scenes/Pipe20.unity and write the receipt and
// hierarchy. No scene YAML is ever edited by hand or by a model.

using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace SceneLab
{
    public sealed class ChaseCamera : MonoBehaviour
    {
        public Transform target;
        // The spec pose is the robot-local base pose; the capture profile trails the chase camera
        // 2.0 m behind the robot so the pipe interior ahead is visible (recorded in frames.json).
        public Vector3 localOffset = new Vector3(0.0f, 0.45f, -2.0f);

        public void PlaceAtTarget()
        {
            if (target == null)
            {
                return;
            }
            transform.position = target.position + target.rotation * localOffset;
            transform.LookAt(target.position + Vector3.up * 0.1f);
        }

        private void LateUpdate()
        {
            PlaceAtTarget();
        }
    }

    public sealed class SceneBuildResult
    {
        public GameObject root;
        public PipeMetadata pipe;
        public GameObject robot;
        public GameObject[] pipeColliderSegments = new GameObject[0];
        public readonly Dictionary<string, Camera> cameras = new Dictionary<string, Camera>();
        public SceneSpecDto spec;
        public EpisodeInputsDto episode;
    }

    /// <summary>
    /// The photometric model (builder v2). The spec's light intensities are authored numbers with
    /// ranges up to 5000 (headlight 120, entry proxy 800), while a URP Light.intensity is a
    /// unitless multiplier with inverse-square falloff next to a sun of 1.0. Passed through raw, a
    /// "weak" 120 headlight is about a hundred times brighter than daylight and floods the pipe, so
    /// builder v1 produced a tunnel as bright as the outdoors. The spec's punctual intensities are
    /// therefore scaled by two documented constants: the headlight is a direct lamp (120 gives a
    /// URP intensity of 6), and the entry proxy stands in for a diffuse daylight bounce, an order
    /// of magnitude weaker per spec unit (800 gives 4), calibrated so the spill on the opening
    /// wall stays dimmer than the sunlit exterior it comes from. The sun is used as given, and the
    /// spec ambient is read as a linear irradiance like the sun (Unity takes a script-set ambient
    /// colour as gamma, so it is converted). Nothing else lights the inside: the sun casts shadows,
    /// the pipe casts two-sided shadows, and environment reflections are off (the default probe
    /// would reflect the sky into the pipe with no occlusion).
    /// </summary>
    public static class Photometry
    {
        public const float HeadlightUnitsPerUrpIntensity = 20.0f;
        public const float DaylightSpillUnitsPerUrpIntensity = 200.0f;

        public static float Headlight(float specIntensity)
        {
            return Mathf.Max(0.0f, specIntensity) / HeadlightUnitsPerUrpIntensity;
        }

        public static float DaylightSpill(float specIntensity)
        {
            return Mathf.Max(0.0f, specIntensity) / DaylightSpillUnitsPerUrpIntensity;
        }

        public static Color Ambient(float specIntensity)
        {
            float linear = Mathf.Clamp01(specIntensity);
            return new Color(linear, linear, linear).gamma;
        }
    }

    public static class SceneBuilder
    {
        public static SceneBuildResult Construct(SceneSpecDto spec, EpisodeInputsDto episode)
        {
            var existing = GameObject.Find("SceneLabRoot");
            if (existing != null)
            {
                Object.DestroyImmediate(existing);
            }
            var root = new GameObject("SceneLabRoot");
            var result = new SceneBuildResult { root = root, spec = spec, episode = episode };

            BuildPipe(root.transform, spec, result);
            BuildYard(root.transform, spec);
            BuildRobot(root.transform, spec, episode, result);
            BuildLights(root.transform, spec, result);
            BuildCameras(root.transform, spec, result);

            RenderSettings.ambientMode = AmbientMode.Flat;
            RenderSettings.ambientLight = Photometry.Ambient(spec.lighting.ambient_intensity);
            // No image-based lighting: the default reflection probe is the sky and knows nothing
            // about the pipe, so metallic walls would glow with daylight from outside.
            RenderSettings.reflectionIntensity = 0.0f;
            return result;
        }

        private static void BuildPipe(Transform parent, SceneSpecDto spec, SceneBuildResult result)
        {
            var pipeObject = new GameObject("Pipe");
            pipeObject.transform.SetParent(parent, false);
            var meshFilter = pipeObject.AddComponent<MeshFilter>();
            var meshRenderer = pipeObject.AddComponent<MeshRenderer>();
            var built = PipeMeshBuilder.Build(spec.pipe);
            meshFilter.sharedMesh = built.mesh;
            meshRenderer.sharedMaterial = OwnedMaterials.Create(
                spec.pipe.material_id, new Color(0.30f, 0.31f, 0.33f), 0.40f, 0.30f, true);
            // The pipe shades the sun from its own interior; only the open ends admit daylight.
            meshRenderer.shadowCastingMode = ShadowCastingMode.TwoSided;
            meshRenderer.receiveShadows = true;
            var metadata = pipeObject.AddComponent<PipeMetadata>();
            metadata.ring_count = built.ringCentres.Count;
            metadata.ring_centres = new List<Vector3>(built.ringCentres);
            metadata.inner_radius_m = built.innerRadius;
            metadata.wall_thickness_m = built.wallThickness;
            metadata.inward_normals_ok = built.inwardNormalsOk;
            metadata.collider_segment_count = built.axialSegments;
            result.pipe = metadata;

            var colliders = new GameObject("PipeColliders");
            colliders.transform.SetParent(parent, false);
            int layer = LayerMask.NameToLayer("PipeWall");
            var segments = new GameObject[built.axialSegments];
            for (int i = 0; i < built.axialSegments; i++)
            {
                var segment = new GameObject($"PipeWallSegment{i:000}");
                segment.transform.SetParent(colliders.transform, false);
                segment.tag = "PipeWall";
                if (layer >= 0)
                {
                    segment.layer = layer;
                }
                var collider = segment.AddComponent<MeshCollider>();
                collider.sharedMesh = PipeMeshBuilder.BuildSegmentMesh(built, i);
                collider.convex = false;
                segments[i] = segment;
            }
            result.pipeColliderSegments = segments;
        }

        private static void BuildYard(Transform parent, SceneSpecDto spec)
        {
            var deck = GameObject.CreatePrimitive(PrimitiveType.Cube);
            deck.name = "SupportDeck";
            deck.transform.SetParent(parent, false);
            deck.transform.position = new Vector3(0.0f, -0.30f, 10.5f);
            deck.transform.localScale = new Vector3(0.5f, 0.10f, 21.0f);
            deck.tag = "GroundSupport";
            deck.GetComponent<MeshRenderer>().sharedMaterial = OwnedMaterials.Create(
                "support_deck_v1", new Color(0.35f, 0.33f, 0.30f), 0.1f, 0.1f, false);

            var exitZone = new GameObject("ExitZone");
            exitZone.transform.SetParent(parent, false);
            exitZone.transform.position = new Vector3(0.0f, 0.0f, 20.5f);
            var exitCollider = exitZone.AddComponent<BoxCollider>();
            exitCollider.size = new Vector3(2.6f, 2.6f, 1.0f);
            exitCollider.isTrigger = true;
            exitZone.tag = "ExitZone";

            var ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ground.name = "Ground";
            ground.transform.SetParent(parent, false);
            ground.transform.position = new Vector3(0.0f, -1.10f, 26.0f);
            ground.transform.localScale = new Vector3(16.0f, 0.10f, 14.0f);
            ground.GetComponent<MeshRenderer>().sharedMaterial = OwnedMaterials.Create(
                spec.environment.ground_material_id, new Color(0.62f, 0.62f, 0.60f), 0.0f, 0.15f,
                false);
        }

        private static void BuildRobot(
            Transform parent, SceneSpecDto spec, EpisodeInputsDto episode, SceneBuildResult result)
        {
            var robot = new GameObject("Robot");
            robot.transform.SetParent(parent, false);
            robot.tag = "RobotBody";
            int robotLayer = LayerMask.NameToLayer("RobotBody");
            if (robotLayer >= 0)
            {
                robot.layer = robotLayer;
            }

            var body = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            body.name = "Body";
            body.transform.SetParent(robot.transform, false);
            body.transform.localScale = new Vector3(0.36f, 0.22f, 0.36f);
            Object.DestroyImmediate(body.GetComponent<Collider>());
            body.GetComponent<MeshRenderer>().sharedMaterial = OwnedMaterials.Create(
                "robot_body_v1", new Color(0.90f, 0.90f, 0.92f), 0.2f, 0.5f, false);

            int wheelLayer = LayerMask.NameToLayer("RobotWheel");
            string[] wheelNames = { "WheelLeft", "WheelRight" };
            float[] wheelX = { -0.18f, 0.18f };
            for (int i = 0; i < wheelNames.Length; i++)
            {
                var wheel = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
                wheel.name = wheelNames[i];
                wheel.tag = "RobotWheel";
                if (wheelLayer >= 0)
                {
                    wheel.layer = wheelLayer;
                }
                wheel.transform.SetParent(robot.transform, false);
                wheel.transform.localPosition = new Vector3(wheelX[i], -0.20f, 0.0f);
                wheel.transform.localRotation = Quaternion.Euler(0.0f, 0.0f, 90.0f);
                wheel.transform.localScale = new Vector3(0.24f, 0.05f, 0.24f);
                Object.DestroyImmediate(wheel.GetComponent<Collider>());
                wheel.GetComponent<MeshRenderer>().sharedMaterial = OwnedMaterials.Create(
                    "robot_wheel_v1", new Color(0.05f, 0.05f, 0.05f), 0.0f, 0.2f, false);
            }

            // Weak robot lights: small emissive lamps (they light nothing else, so the photometric
            // ratios are unaffected) keep the robot identifiable in a dark pipe. They are part of
            // the owned robot and of its mask.
            AddLamp(robot.transform, "Beacon", new Vector3(0.0f, 0.25f, 0.0f), 0.045f,
                new Color(1.0f, 0.82f, 0.45f) * 3.0f);
            AddLamp(robot.transform, "TailLampLeft", new Vector3(-0.10f, 0.0f, -0.17f), 0.03f,
                new Color(1.0f, 0.08f, 0.04f) * 3.0f);
            AddLamp(robot.transform, "TailLampRight", new Vector3(0.10f, 0.0f, -0.17f), 0.03f,
                new Color(1.0f, 0.08f, 0.04f) * 3.0f);

            var headlight = new GameObject("Headlight");
            headlight.transform.SetParent(robot.transform, false);
            headlight.transform.localPosition = new Vector3(0.0f, 0.05f, 0.18f);
            // Pitched down so the pool lands on the deck 1-3 m ahead (a level beam only grazes it).
            headlight.transform.localRotation = Quaternion.Euler(8.0f, 0.0f, 0.0f);
            var light = headlight.AddComponent<Light>();
            light.type = LightType.Spot;
            // The episode carries the sampled lamp gain (EpisodeProtocol v1): the headlight uses the
            // effective intensity, so the three replay episodes differ in their lamp as specified.
            light.intensity = Photometry.Headlight(episode.effective_lamp_intensity);
            light.range = 12.0f;
            light.spotAngle = 70.0f;
            light.color = new Color(1.0f, 0.97f, 0.9f);

            var rigidbody = robot.AddComponent<Rigidbody>();
            rigidbody.isKinematic = true;
            rigidbody.useGravity = false;
            var sphere = robot.AddComponent<SphereCollider>();
            sphere.radius = spec.robot.envelope_radius_m;
            sphere.isTrigger = true;
            robot.AddComponent<RobotController>();
            robot.AddComponent<WallContactRecorder>();
            robot.AddComponent<TelemetryRecorder>();
            robot.GetComponent<RobotController>().Configure(spec.robot, episode.effective_robot_pose,
                result.pipe);
            result.robot = robot;
        }

        private static void AddLamp(
            Transform robot, string name, Vector3 localPosition, float radius, Color emission)
        {
            var lamp = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            lamp.name = name;
            lamp.transform.SetParent(robot, false);
            lamp.transform.localPosition = localPosition;
            lamp.transform.localScale = Vector3.one * (radius * 2.0f);
            Object.DestroyImmediate(lamp.GetComponent<Collider>());
            var renderer = lamp.GetComponent<MeshRenderer>();
            renderer.sharedMaterial = OwnedMaterials.CreateEmissive("robot_lamp_v1", emission);
            renderer.shadowCastingMode = ShadowCastingMode.Off;
        }

        private static void BuildLights(
            Transform parent, SceneSpecDto spec, SceneBuildResult result)
        {
            var sun = new GameObject("Sun");
            sun.transform.SetParent(parent, false);
            var sunLight = sun.AddComponent<Light>();
            sunLight.type = LightType.Directional;
            sunLight.intensity = spec.environment.outside_sun_intensity;
            sunLight.color = new Color(1.0f, 0.96f, 0.88f);
            sunLight.shadows = LightShadows.Soft;
            sunLight.shadowStrength = 1.0f;
            sun.transform.rotation = Quaternion.Euler(50.0f, -25.0f, 0.0f);

            // The entry proxy approximates daylight spilling in through the pipe's far opening (URP
            // real-time lighting has no global illumination, so the bounce light a real opening
            // admits is absent). It is an inward-facing spot placed at the end of the centreline,
            // so it brightens the pipe wall near the opening and lights nothing outside it. Its
            // position follows the spec's centreline end, and the approximation is recorded in
            // lighting.approximation_notes.
            var entry = new GameObject("EntryProxyLight");
            entry.transform.SetParent(parent, false);
            var centres = result.pipe.ring_centres;
            Vector3 end = centres[centres.Count - 1];
            Vector3 inward = (centres[centres.Count - 2] - end).normalized;
            entry.transform.position = end;
            entry.transform.rotation = Quaternion.LookRotation(inward);
            var entryLight = entry.AddComponent<Light>();
            entryLight.type = LightType.Spot;
            entryLight.spotAngle = 170.0f;
            entryLight.innerSpotAngle = 110.0f;
            entryLight.intensity = Photometry.DaylightSpill(spec.lighting.entry_proxy_intensity);
            entryLight.range = 18.0f;
            entryLight.color = new Color(1.0f, 0.98f, 0.92f);
            entryLight.shadows = LightShadows.None;
            entryLight.enabled = spec.lighting.entry_proxy_enabled;
        }

        private static void BuildCameras(
            Transform parent, SceneSpecDto spec, SceneBuildResult result)
        {
            foreach (var cameraSpec in spec.cameras)
            {
                var cameraObject = new GameObject(cameraSpec.camera_id);
                cameraObject.transform.SetParent(parent, false);
                cameraObject.transform.position = cameraSpec.pose.Position();
                cameraObject.transform.rotation = cameraSpec.pose.Rotation();
                var camera = cameraObject.AddComponent<Camera>();
                camera.fieldOfView = cameraSpec.fov_deg;
                camera.nearClipPlane = cameraSpec.near_m;
                camera.farClipPlane = cameraSpec.far_m;
                camera.allowHDR = true;
                camera.allowMSAA = false;
                camera.clearFlags = CameraClearFlags.Skybox;
                camera.GetUniversalAdditionalCameraData();
                if (cameraSpec.follow_target == "robot")
                {
                    var chase = cameraObject.AddComponent<ChaseCamera>();
                    chase.target = result.robot.transform;
                    chase.PlaceAtTarget();
                }
                result.cameras[cameraSpec.camera_id] = camera;
            }
        }
    }

    public static class OwnedMaterials
    {
        public static Material Create(
            string materialId, Color baseColor, float metallic, float smoothness, bool doubleSided)
        {
            var shader = Shader.Find("Universal Render Pipeline/Lit");
            var material = new Material(shader) { name = materialId };
            material.SetColor("_BaseColor", baseColor);
            material.SetFloat("_Metallic", metallic);
            material.SetFloat("_Smoothness", smoothness);
            if (doubleSided)
            {
                material.SetFloat("_Cull", 0.0f);
            }
            return material;
        }

        public static Material CreateEmissive(string materialId, Color emission)
        {
            var material = Create(materialId, new Color(0.02f, 0.02f, 0.02f), 0.0f, 0.3f, false);
            material.EnableKeyword("_EMISSION");
            material.SetColor("_EmissionColor", emission);
            material.globalIlluminationFlags = MaterialGlobalIlluminationFlags.EmissiveIsBlack;
            return material;
        }
    }
}
