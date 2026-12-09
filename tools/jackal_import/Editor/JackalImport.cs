// Offline Jackal import and bake (S3-B25, smoke tests T1 to T3; 05 §5.1, §5.5).
//
// This file lives outside UnityProjectV2/: scripts/unity_v2_jackal_import.py overlays it, the URDF-Importer
// package (v0.5.2, commit 90f353e, Runtime only), the expanded URDF and A01's three STL meshes onto a disposable
// copy of the template, so the run template never contains the importer or its DLLs. Two launches:
//   SceneLab.Import.JackalImport.Probe          T1: the importer compiled and loaded; versions and pipeline.
//   SceneLab.Import.JackalImport.ImportAndBake  T2 (import and measure) and T3 (strip, bake, bake again, compare).
// Everything is reported to -sceneLabOut/jackal_import.json; the baked prefab, meshes and materials land in
// Assets/SceneLabV2/Catalogue/A01/ (A01's folder, 'repo_prefix' in the asset manifest), which the runner collects for review and commit.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using Unity.Robotics.UrdfImporter;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

namespace SceneLab.Import
{
    public static class JackalImport
    {
        public const string ImportFolder = "Assets/JackalImport";
        public const string UrdfPath = ImportFolder + "/jackal.urdf";
        public const string BakedFolder = "Assets/SceneLabV2/Catalogue/A01";
        public const string PrefabName = "jackal_ab_v1";
        public const string ImporterAssembly = "Unity.Robotics.UrdfImporter";

        /// <summary>The Jackal's physical numbers, A01 (05 §5.1). Template constants; the drive gains are retuned at T4.</summary>
        public const float WheelRadiusM = 0.098f;
        public const float NavRadiusMarginM = 0.05f;

        private static string OutDir()
        {
            var args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == "-sceneLabOut")
                {
                    return args[i + 1];
                }
            }
            throw new InvalidOperationException("-sceneLabOut is required");
        }

        private static void Write(string name, JsonValue value)
        {
            string dir = OutDir();
            Directory.CreateDirectory(dir);
            File.WriteAllText(Path.Combine(dir, name), value.ToPrettyString(), new UTF8Encoding(false));
        }

        // ---- T1 -----------------------------------------------------------------------------------

        public static void Probe()
        {
            var report = JsonValue.NewObject();
            try
            {
                var assembly = typeof(UrdfRobotExtensions).Assembly;
                report.Set("importer_assembly", assembly.GetName().Name);
                report.Set("importer_assembly_version", assembly.GetName().Version.ToString());
                report.Set("unity_version", Application.unityVersion);
#pragma warning disable CS0618
                var pipeline = GraphicsSettings.defaultRenderPipeline;
#pragma warning restore CS0618
                report.Set("render_pipeline_asset", pipeline == null ? null : pipeline.GetType().Name);
                var types = JsonValue.NewArray();
                foreach (var t in assembly.GetTypes().Where(t => t.Namespace == "Unity.Robotics.UrdfImporter" && t.IsPublic).OrderBy(t => t.Name))
                {
                    types.Add(JsonValue.From(t.Name));
                }
                report.Set("public_types", types);
                report.Set("urdf_present", File.Exists(UrdfPath));
                report.Set("passed", true);
            }
            catch (Exception exception)
            {
                report.Set("passed", false);
                report.Set("error", exception.GetType().Name + ": " + exception.Message);
                Debug.LogException(exception);
            }
            Write("jackal_probe.json", report);
            EditorApplication.Exit(report.TryGet("passed", out var ok) && ok.AsBool ? 0 : 1);
        }

        // ---- T2 and T3 ----------------------------------------------------------------------------

        public static void ImportAndBake()
        {
            var report = JsonValue.NewObject().Set("schema_version", "1.0").Set("item", "S3-B25").Set("tests", "T2,T3");
            bool ok = false;
            try
            {
                ClearBaked(); // a bake starts from nothing: assets a previous bake committed to the template are replaced
                report.Set("unity_version", Application.unityVersion);
                var import = JsonValue.NewObject();
                report.Set("t2_import", import);
                var first = ImportRobot(import);
                report.Set("t2_facts", Measure(first));
                var bakeA = JsonValue.NewObject();
                report.Set("t3_bake_a", bakeA);
                Bake(first, bakeA, "a");
                string[] filesA = Snapshot(BakedFolder);
                CopyTree(BakedFolder, Path.Combine(OutDir(), "bake_a", BakedFolder)); // for the runner's normalised comparison
                // A second import and bake into the same folder, to see whether the result is stable.
                if (first != null)
                {
                    UnityEngine.Object.DestroyImmediate(first);
                }
                ClearBaked();
                var second = ImportRobot(JsonValue.NewObject());
                var bakeB = JsonValue.NewObject();
                report.Set("t3_bake_b", bakeB);
                Bake(second, bakeB, "b");
                string[] filesB = Snapshot(BakedFolder);
                report.Set("t3_stability", Compare(filesA, filesB));
                ok = true;
            }
            catch (Exception exception)
            {
                report.Set("error", exception.GetType().Name + ": " + exception.Message + "\n" + exception.StackTrace);
                Debug.LogException(exception);
            }
            report.Set("passed", ok);
            Write("jackal_import.json", report);
            EditorApplication.Exit(ok ? 0 : 1);
        }

        /// <summary>Deletes what a bake writes (the prefab, the meshes, the materials); the A01 folder's source/ stays.</summary>
        private static void ClearBaked()
        {
            AssetDatabase.DeleteAsset(BakedFolder + "/" + PrefabName + ".prefab");
            AssetDatabase.DeleteAsset(BakedFolder + "/Meshes");
            AssetDatabase.DeleteAsset(BakedFolder + "/Materials");
            AssetDatabase.Refresh();
        }

        private static GameObject ImportRobot(JsonValue import)
        {
            AssetDatabase.Refresh();
            var settings = new ImportSettings
            {
                chosenAxis = ImportSettings.axisType.zAxis,
                convexMethod = ImportSettings.convexDecomposer.unity,
            };
            import.Set("urdf", UrdfPath);
            import.Set("mode", "editor (AssetDatabase, STL post-processor)");
            GameObject robot = null;
            var routine = UrdfRobotExtensions.Create(Path.GetFullPath(UrdfPath), settings, false, false);
            while (routine.MoveNext())
            {
                if (routine.Current != null)
                {
                    robot = routine.Current;
                }
            }
            if (robot == null)
            {
                import.Set("mode", "runtime (CreateRuntime), the editor path returned nothing");
                robot = UrdfRobotExtensions.CreateRuntime(Path.GetFullPath(UrdfPath), settings);
            }
            if (robot == null)
            {
                throw new InvalidOperationException("the URDF import returned no robot (see the editor log)");
            }
            return robot;
        }

        /// <summary>T2: link and joint counts, mass, materials, and the chassis footprint that sets the NavMesh radius.</summary>
        private static JsonValue Measure(GameObject robot)
        {
            var facts = JsonValue.NewObject();
            var links = robot.GetComponentsInChildren<UrdfLink>(true);
            var joints = robot.GetComponentsInChildren<UrdfJoint>(true);
            var bodies = robot.GetComponentsInChildren<ArticulationBody>(true);
            facts.Set("urdf_links", (long)links.Length);
            facts.Set("urdf_joints", (long)joints.Length);
            facts.Set("articulation_bodies", (long)bodies.Length);
            var linkNames = JsonValue.NewArray();
            foreach (var link in links)
            {
                linkNames.Add(JsonValue.From(link.name));
            }
            facts.Set("link_names", linkNames);
            double mass = 0.0;
            var bodyList = JsonValue.NewArray();
            foreach (var body in bodies)
            {
                mass += body.mass;
                bodyList.Add(JsonValue.NewObject().Set("name", body.name).Set("mass_kg", Math.Round((double)body.mass, 6))
                    .Set("joint_type", body.jointType.ToString()).Set("is_root", body.isRoot));
            }
            facts.Set("articulation_body_list", bodyList);
            facts.Set("joint_details", JointDetails(bodies));
            facts.Set("total_mass_kg", Math.Round(mass, 6));
            facts.Set("mass_within_1_percent_of_18_43", Math.Abs(mass - 18.43) / 18.43 < 0.01);

            int invalid = 0;
            var shaders = new SortedSet<string>(StringComparer.Ordinal);
            foreach (var renderer in robot.GetComponentsInChildren<Renderer>(true))
            {
                foreach (var material in renderer.sharedMaterials)
                {
                    bool bad = material == null || material.shader == null || !material.shader.isSupported
                        || material.shader.name.Contains("InternalErrorShader");
                    if (bad)
                    {
                        invalid++;
                    }
                    else
                    {
                        shaders.Add(material.shader.name);
                    }
                }
            }
            facts.Set("renderers", (long)robot.GetComponentsInChildren<Renderer>(true).Length);
            facts.Set("materials_magenta_or_unsupported", (long)invalid);
            facts.Set("shaders", JsonWrite.Strings(shaders));
            AppendFootprint(robot, facts);
            return facts;
        }

        /// <summary>What the drive code needs to know about each joint: axis in the world, the drive the importer set, locks.</summary>
        private static JsonValue JointDetails(ArticulationBody[] bodies)
        {
            var list = JsonValue.NewArray();
            var root = bodies.FirstOrDefault(b => b.isRoot);
            foreach (var body in bodies)
            {
                var drive = body.xDrive;
                var entry = JsonValue.NewObject()
                    .Set("name", body.name)
                    .Set("is_root", body.isRoot)
                    .Set("joint_type", body.jointType.ToString())
                    .Set("immovable", body.immovable)
                    .Set("use_gravity", body.useGravity)
                    .Set("linear_damping", Math.Round((double)body.linearDamping, 6))
                    .Set("angular_damping", Math.Round((double)body.angularDamping, 6))
                    .Set("joint_friction", Math.Round((double)body.jointFriction, 6))
                    .Set("twist_lock", body.twistLock.ToString())
                    .Set("drive_stiffness", Math.Round((double)drive.stiffness, 6))
                    .Set("drive_damping", Math.Round((double)drive.damping, 6))
                    .Set("drive_force_limit", Math.Round((double)drive.forceLimit, 6))
                    .Set("drive_lower", Math.Round((double)drive.lowerLimit, 6))
                    .Set("drive_upper", Math.Round((double)drive.upperLimit, 6))
                    .Set("solver_iterations", (long)body.solverIterations)
                    .Set("solver_velocity_iterations", (long)body.solverVelocityIterations)
                    .Set("sleep_threshold", Math.Round((double)body.sleepThreshold, 6));
                if (root != null)
                {
                    Vector3 local = root.transform.InverseTransformPoint(body.transform.position);
                    entry.Set("position_in_chassis", JsonValue.NewObject().Set("x", Math.Round((double)local.x, 4)).Set("y", Math.Round((double)local.y, 4)).Set("z", Math.Round((double)local.z, 4)));
                    if (body.jointType == ArticulationJointType.RevoluteJoint)
                    {
                        Vector3 axis = root.transform.InverseTransformDirection(body.transform.rotation * body.anchorRotation * Vector3.right);
                        entry.Set("axis_in_chassis", JsonValue.NewObject().Set("x", Math.Round((double)axis.x, 4)).Set("y", Math.Round((double)axis.y, 4)).Set("z", Math.Round((double)axis.z, 4)));
                    }
                }
                list.Add(entry);
            }
            return list;
        }

        /// <summary>
        /// The robot's collision footprint in the ground plane and its half-diagonal: the navigation radius is at least that
        /// plus 0.05 m (05 §5.1, fixed at G1b). Read from the imported colliders' own bounds in the robot's yaw frame.
        /// </summary>
        private static void AppendFootprint(GameObject robot, JsonValue facts)
        {
            Physics.SyncTransforms();
            var chassis = robot.GetComponentsInChildren<ArticulationBody>(true).FirstOrDefault(b => b.isRoot);
            Transform frame = chassis != null ? chassis.transform : robot.transform;
            Quaternion inverse = Quaternion.Inverse(Quaternion.Euler(0f, frame.eulerAngles.y, 0f));
            double minX = double.PositiveInfinity, maxX = double.NegativeInfinity, minZ = double.PositiveInfinity, maxZ = double.NegativeInfinity;
            double chassisX = 0, chassisZ = 0;
            int colliders = 0;
            foreach (var collider in robot.GetComponentsInChildren<Collider>(true))
            {
                colliders++;
                var bounds = collider.bounds;
                for (int i = 0; i < 8; i++)
                {
                    Vector3 corner = bounds.center + Vector3.Scale(bounds.extents, new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1));
                    Vector3 local = inverse * (corner - frame.position);
                    minX = Math.Min(minX, local.x);
                    maxX = Math.Max(maxX, local.x);
                    minZ = Math.Min(minZ, local.z);
                    maxZ = Math.Max(maxZ, local.z);
                }
                if (collider is BoxCollider)
                {
                    chassisX = Math.Max(chassisX, bounds.size.x);
                    chassisZ = Math.Max(chassisZ, bounds.size.z);
                }
            }
            double width = maxX - minX;
            double length = maxZ - minZ;
            double half = 0.5 * Math.Sqrt(width * width + length * length);
            facts.Set("colliders", (long)colliders);
            facts.Set("chassis_box_m", JsonValue.NewObject().Set("width_x", Math.Round(chassisX, 4)).Set("length_z", Math.Round(chassisZ, 4)));
            facts.Set("footprint_with_wheels_m", JsonValue.NewObject().Set("width_x", Math.Round(width, 4)).Set("length_z", Math.Round(length, 4)));
            facts.Set("footprint_half_diagonal_m", Math.Round(half, 4));
            facts.Set("nav_radius_candidate_m", Math.Round(half + NavRadiusMarginM, 4));
            // Centre of the footprint relative to the chassis origin: the radius is about the body centre.
            facts.Set("footprint_centre_offset_m", JsonValue.NewObject().Set("x", Math.Round(0.5 * (minX + maxX), 4)).Set("z", Math.Round(0.5 * (minZ + maxZ), 4)));
        }

        // ---- T3 -----------------------------------------------------------------------------------

        private static void Bake(GameObject robot, JsonValue report, string tag)
        {
            foreach (var inertial in robot.GetComponentsInChildren<UrdfInertial>(true))
            {
                inertial.UpdateLinkData(); // centre of mass and inertia tensor, which the importer applies only at Start
            }
            var masses = JsonValue.NewObject();
            foreach (var body in robot.GetComponentsInChildren<ArticulationBody>(true))
            {
                masses.Set(body.name, Math.Round((double)body.mass, 6));
            }
            report.Set("masses_after_inertia_kg", masses);

            // Unpack the visuals' prefab instances (the STL post-processor's prefabs) so the baked prefab owns its meshes.
            foreach (var instance in robot.GetComponentsInChildren<Transform>(true).Select(t => t.gameObject).Distinct().ToArray())
            {
                if (instance != null && PrefabUtility.IsOutermostPrefabInstanceRoot(instance))
                {
                    PrefabUtility.UnpackPrefabInstance(instance, PrefabUnpackMode.Completely, InteractionMode.AutomatedAction);
                }
            }
            int stripped = 0;
            foreach (var behaviour in robot.GetComponentsInChildren<MonoBehaviour>(true))
            {
                if (behaviour != null && behaviour.GetType().Assembly.GetName().Name == ImporterAssembly)
                {
                    UnityEngine.Object.DestroyImmediate(behaviour);
                    stripped++;
                }
            }
            report.Set("importer_components_stripped", (long)stripped);
            var remaining = JsonValue.NewArray();
            foreach (var behaviour in robot.GetComponentsInChildren<MonoBehaviour>(true))
            {
                remaining.Add(JsonValue.From(behaviour == null ? "<missing>" : behaviour.GetType().FullName));
            }
            report.Set("remaining_monobehaviours", remaining);

            EnsureFolder(BakedFolder);
            EnsureFolder(BakedFolder + "/Meshes");
            EnsureFolder(BakedFolder + "/Materials");
            robot.name = PrefabName;
            var copied = JsonValue.NewArray();
            var meshCopies = new Dictionary<Mesh, Mesh>();
            foreach (var filter in robot.GetComponentsInChildren<MeshFilter>(true))
            {
                filter.sharedMesh = Own(filter.sharedMesh, meshCopies, copied);
            }
            foreach (var collider in robot.GetComponentsInChildren<MeshCollider>(true))
            {
                collider.sharedMesh = Own(collider.sharedMesh, meshCopies, copied);
            }
            var materialCopies = new Dictionary<Material, Material>();
            foreach (var renderer in robot.GetComponentsInChildren<Renderer>(true))
            {
                var shared = renderer.sharedMaterials;
                for (int i = 0; i < shared.Length; i++)
                {
                    shared[i] = Own(shared[i], materialCopies);
                }
                renderer.sharedMaterials = shared;
                renderer.shadowCastingMode = ShadowCastingMode.On;
            }
            report.Set("owned_meshes", copied);
            SetLayers(robot);
            string prefabPath = BakedFolder + "/" + PrefabName + ".prefab";
            var saved = PrefabUtility.SaveAsPrefabAsset(robot, prefabPath);
            UnityEngine.Object.DestroyImmediate(robot);
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            report.Set("prefab", prefabPath);
            report.Set("prefab_saved", saved != null);
            var check = AssetDatabase.LoadAssetAtPath<GameObject>(prefabPath);
            if (check != null)
            {
                report.Set("prefab_missing_scripts", (long)check.GetComponentsInChildren<Transform>(true)
                    .Sum(t => GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(t.gameObject)));
                report.Set("prefab_articulation_bodies", (long)check.GetComponentsInChildren<ArticulationBody>(true).Length);
            }
            report.Set("tag", tag);
        }

        private static void SetLayers(GameObject robot)
        {
            int layer = LayerMask.NameToLayer(SceneLayers.Robot);
            if (layer >= 0)
            {
                foreach (var transform in robot.GetComponentsInChildren<Transform>(true))
                {
                    transform.gameObject.layer = layer;
                }
            }
        }

        private static Mesh Own(Mesh mesh, Dictionary<Mesh, Mesh> copies, JsonValue copied)
        {
            if (mesh == null)
            {
                return null;
            }
            string path = AssetDatabase.GetAssetPath(mesh);
            if (string.IsNullOrEmpty(path) || path.StartsWith("Library/", StringComparison.Ordinal))
            {
                return mesh; // a built-in resource (the cylinder primitive): referenced, not copied
            }
            if (path.StartsWith(BakedFolder, StringComparison.Ordinal))
            {
                return mesh;
            }
            if (copies.TryGetValue(mesh, out var done))
            {
                return done;
            }
            var copy = UnityEngine.Object.Instantiate(mesh);
            copy.name = Sanitise(mesh.name.Length > 0 ? mesh.name : Path.GetFileNameWithoutExtension(path));
            string target = BakedFolder + "/Meshes/" + copy.name + ".asset";
            if (AssetDatabase.LoadAssetAtPath<Mesh>(target) != null)
            {
                target = BakedFolder + "/Meshes/" + copy.name + "_" + (copies.Count + 1) + ".asset";
            }
            AssetDatabase.CreateAsset(copy, target);
            copies[mesh] = copy;
            copied.Add(JsonValue.NewObject().Set("from", path).Set("to", target)
                .Set("vertices", (long)copy.vertexCount).Set("triangles", (long)(copy.triangles.Length / 3)));
            return copy;
        }

        private static Material Own(Material material, Dictionary<Material, Material> copies)
        {
            if (material == null)
            {
                return null;
            }
            string path = AssetDatabase.GetAssetPath(material);
            if (string.IsNullOrEmpty(path) || path.StartsWith(BakedFolder, StringComparison.Ordinal))
            {
                return material;
            }
            if (copies.TryGetValue(material, out var done))
            {
                return done;
            }
            var copy = new Material(material) { name = Sanitise(material.name) };
            string target = BakedFolder + "/Materials/" + copy.name + ".mat";
            AssetDatabase.CreateAsset(copy, target);
            copies[material] = copy;
            return copy;
        }

        private static string Sanitise(string name)
        {
            return Regex.Replace(name, "[^A-Za-z0-9_.-]", "_");
        }

        private static void EnsureFolder(string path)
        {
            if (AssetDatabase.IsValidFolder(path))
            {
                return;
            }
            string parent = Path.GetDirectoryName(path).Replace('\\', '/');
            EnsureFolder(parent);
            AssetDatabase.CreateFolder(parent, Path.GetFileName(path));
        }

        // ---- stability ----------------------------------------------------------------------------

        private static void CopyTree(string folder, string target)
        {
            foreach (string file in Directory.GetFiles(folder, "*", SearchOption.AllDirectories))
            {
                string destination = Path.Combine(target, file.Substring(folder.Length).TrimStart('/', '\\'));
                Directory.CreateDirectory(Path.GetDirectoryName(destination));
                File.Copy(file, destination, true);
            }
        }

        private static string[] Snapshot(string folder)
        {
            var lines = new List<string>();
            foreach (string file in Directory.GetFiles(folder, "*", SearchOption.AllDirectories).OrderBy(f => f, StringComparer.Ordinal))
            {
                if (file.EndsWith(".meta", StringComparison.Ordinal))
                {
                    continue;
                }
                string text = File.ReadAllText(file);
                lines.Add(file.Replace('\\', '/') + "\n" + text);
            }
            return lines.ToArray();
        }

        private static string Sha(string text)
        {
            using (var sha = SHA256.Create())
            {
                var builder = new StringBuilder();
                foreach (byte b in sha.ComputeHash(new UTF8Encoding(false).GetBytes(text)))
                {
                    builder.Append(b.ToString("x2"));
                }
                return builder.ToString();
            }
        }

        private static string NormaliseGuids(string text)
        {
            return Regex.Replace(text, "guid: [0-9a-f]{32}", "guid: G");
        }

        private static JsonValue Compare(string[] a, string[] b)
        {
            var result = JsonValue.NewObject();
            result.Set("files_a", (long)a.Length);
            result.Set("files_b", (long)b.Length);
            bool exact = a.Length == b.Length && a.SequenceEqual(b, StringComparer.Ordinal);
            bool modGuids = a.Length == b.Length && a.Select(NormaliseGuids).SequenceEqual(b.Select(NormaliseGuids), StringComparer.Ordinal);
            result.Set("identical_bytes", exact);
            result.Set("identical_modulo_guids", modGuids);
            var files = JsonValue.NewArray();
            for (int i = 0; i < Math.Min(a.Length, b.Length); i++)
            {
                files.Add(JsonValue.NewObject().Set("file", a[i].Substring(0, a[i].IndexOf('\n')))
                    .Set("sha256_a", Sha(a[i])).Set("sha256_b", Sha(b[i]))
                    .Set("sha256_a_modulo_guids", Sha(NormaliseGuids(a[i]))).Set("sha256_b_modulo_guids", Sha(NormaliseGuids(b[i]))));
            }
            result.Set("files", files);
            return result;
        }
    }
}
