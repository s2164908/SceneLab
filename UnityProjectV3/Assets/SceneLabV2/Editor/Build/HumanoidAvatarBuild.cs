// A02 (Unity Starter Assets, ThirdPerson; Tier 2: its bytes stay outside git) as the humanoid's body in a build (S3-B26, DEC-40: the operator chose it as the template humanoid).
//
// The package is staged into the disposable workspace under Assets/SceneLabV2/Catalogue/A02 by the job (scripts/unity_v2_suite.py --stage, against the operator's hash record). When it is there, a humanoid robot is
// built as the avatar: the model scaled to the template's 1.8 m by its visible skinned mesh, its own Humanoid Avatar, a locomotion controller made from the blend tree of the package's own controller (the state named like walk:
// Idle, Walk and Run clips at their thresholds on the Speed parameter, which the humanoid driver sets from the speed it walks at), and the twelve limb capsules and the body mirror bound to its bones
// (HumanoidAvatarBinding). When it is not (CI's offline tests, a worker without the staged bytes) the placeholder capsule rig is built as before. The model, the controller and the avatar are found by what they are, not by name;
// the radius measurement (AvatarTurnTests.A02TurnTests) uses the same rules, so the build's body is the measured one.

using System;
using System.Collections.Generic;
using SceneLab.V2.Humanoid;
using UnityEditor;
using UnityEditor.Animations;
using UnityEngine;
using Object = UnityEngine.Object;

namespace SceneLab.V2.Editor.Build
{
    public static class HumanoidAvatarBuild
    {
        public const string Root = "Assets/SceneLabV2/Catalogue/A02";
        public const string ControllerPath = "Assets/SceneLabV2/Scenes/A02_locomotion.controller";

        public sealed class Source
        {
            public string ModelPath;
            public GameObject Prefab;
            public Avatar Avatar;
            public AnimationClip Idle;
            public AnimationClip Walk;
            public AnimationClip Run;
            public float WalkSpeedMS;
            public float RunSpeedMS;
            public int Triangles;
            public string ControllerName;
        }

        private static bool Excluded(string lower) =>
            lower.Contains("land") || lower.Contains("jump") || lower.Contains("turn") || lower.Contains("start") || lower.Contains("stop");

        /// <summary>The staged package's avatar, clips and thresholds; null when the package is not in the workspace or is not what it should be (reason in <paramref name="why"/>).</summary>
        public static Source Find(out string why)
        {
            why = null;
            if (!AssetDatabase.IsValidFolder(Root))
            {
                why = $"{Root} is not staged";
                return null;
            }
            var source = new Source();
            int bestTriangles = -1;
            bool bestDefinesAvatar = false;
            foreach (string guid in AssetDatabase.FindAssets("t:Model", new[] { Root }))
            {
                string path = AssetDatabase.GUIDToAssetPath(guid);
                var go = AssetDatabase.LoadAssetAtPath<GameObject>(path);
                var meshes = go == null ? new SkinnedMeshRenderer[0] : go.GetComponentsInChildren<SkinnedMeshRenderer>(true);
                if (meshes.Length == 0)
                {
                    continue;
                }
                int triangles = 0;
                foreach (var mesh in meshes)
                {
                    for (int sub = 0; mesh.sharedMesh != null && sub < mesh.sharedMesh.subMeshCount; sub++)
                    {
                        triangles += (int)(mesh.sharedMesh.GetIndexCount(sub) / 3);
                    }
                }
                var importer = AssetImporter.GetAtPath(path) as ModelImporter;
                bool defines = importer != null && importer.animationType == ModelImporterAnimationType.Human && importer.avatarSetup == ModelImporterAvatarSetup.CreateFromThisModel;
                if (source.Prefab == null || (defines && !bestDefinesAvatar) || (defines == bestDefinesAvatar && triangles > bestTriangles))
                {
                    source.Prefab = go;
                    source.ModelPath = path;
                    bestTriangles = triangles;
                    bestDefinesAvatar = defines;
                }
            }
            if (source.Prefab == null)
            {
                why = $"no skinned model under {Root}";
                return null;
            }
            source.Triangles = bestTriangles;
            foreach (var asset in AssetDatabase.LoadAllAssetsAtPath(source.ModelPath))
            {
                if (asset is Avatar avatar && avatar.isValid && avatar.isHuman)
                {
                    source.Avatar = avatar;
                }
            }
            if (source.Avatar == null)
            {
                why = $"{source.ModelPath} has no Humanoid Avatar";
                return null;
            }
            // The package's own controller: the blend tree of the state named like walk (else the tree with idle and run children) gives the clips and the speeds they play at.
            BlendTree best = null;
            int bestRank = int.MaxValue;
            foreach (string guid in AssetDatabase.FindAssets("t:AnimatorController", new[] { Root }))
            {
                var controller = AssetDatabase.LoadAssetAtPath<AnimatorController>(AssetDatabase.GUIDToAssetPath(guid));
                if (controller == null)
                {
                    continue;
                }
                foreach (var layer in controller.layers)
                {
                    foreach (var state in layer.stateMachine.states)
                    {
                        var tree = state.state.motion as BlendTree;
                        if (tree == null || !tree.blendParameter.ToLowerInvariant().Contains("speed"))
                        {
                            continue;
                        }
                        bool idle = false;
                        bool run = false;
                        foreach (var child in tree.children)
                        {
                            string name = child.motion == null ? "" : child.motion.name.ToLowerInvariant();
                            idle |= name.Contains("idle");
                            run |= name.Contains("run") && !Excluded(name);
                        }
                        int rank = state.state.name.ToLowerInvariant().Contains("walk") ? 0 : idle && run ? 1 : 2;
                        if (rank < bestRank)
                        {
                            bestRank = rank;
                            best = tree;
                            source.ControllerName = controller.name;
                        }
                    }
                }
            }
            if (best == null)
            {
                why = $"no blend tree on a speed parameter under {Root}";
                return null;
            }
            foreach (var child in best.children)
            {
                if (!(child.motion is AnimationClip clip))
                {
                    continue;
                }
                string name = clip.name.ToLowerInvariant();
                if (source.Idle == null && name.Contains("idle"))
                {
                    source.Idle = clip;
                }
                else if (source.Walk == null && name.Contains("walk") && !Excluded(name))
                {
                    source.Walk = clip;
                    source.WalkSpeedMS = child.threshold;
                }
                else if (source.Run == null && name.Contains("run") && !Excluded(name))
                {
                    source.Run = clip;
                    source.RunSpeedMS = child.threshold;
                }
            }
            if (source.Idle == null || source.Walk == null)
            {
                why = "the locomotion blend tree has no idle and walk clips";
                return null;
            }
            return source;
        }

        /// <summary>The blend tree on Speed (Idle at 0, Walk and Run at their thresholds) as a controller asset beside the scene.</summary>
        public static AnimatorController CreateController(Source source)
        {
            if (!AssetDatabase.IsValidFolder("Assets/SceneLabV2/Scenes"))
            {
                AssetDatabase.CreateFolder("Assets/SceneLabV2", "Scenes");
            }
            AssetDatabase.DeleteAsset(ControllerPath);
            var controller = AnimatorController.CreateAnimatorControllerAtPath(ControllerPath);
            controller.AddParameter(HumanoidDriver.SpeedParameter, AnimatorControllerParameterType.Float);
            controller.AddParameter(HumanoidDriver.MotionSpeedParameter, AnimatorControllerParameterType.Float);
            var tree = new BlendTree
            {
                name = "locomotion",
                blendType = BlendTreeType.Simple1D,
                blendParameter = HumanoidDriver.SpeedParameter,
                useAutomaticThresholds = false,
            };
            tree.AddChild(source.Idle, 0f);
            tree.AddChild(source.Walk, source.WalkSpeedMS);
            if (source.Run != null)
            {
                tree.AddChild(source.Run, source.RunSpeedMS);
            }
            AssetDatabase.AddObjectToAsset(tree, controller);
            var state = controller.layers[0].stateMachine.AddState("locomotion");
            state.motion = tree;
            controller.layers[0].stateMachine.defaultState = state;
            EditorUtility.SetDirty(controller);
            AssetDatabase.SaveAssets();
            return controller;
        }

        /// <summary>Builds the avatar body under <paramref name="root"/> (standing on its spawn pose): the controller, the model scaled to the template's height, the Animator and the capsules bound to its bones.</summary>
        public static HumanoidRig Build(GameObject root, int robotLayer, int limbLayer, Source source, Material material, float baseOffset, out float scale)
        {
            HumanoidBody.AddController(root, robotLayer, baseOffset);
            var model = Object.Instantiate(source.Prefab, root.transform);
            model.name = "model";
            model.transform.localPosition = new Vector3(0f, baseOffset, 0f);
            // The figure's height at import scale is whatever the model has: scale it to the template's 1.8 m by its visible skinned mesh (the measurement does the same).
            Bounds? bounds = null;
            foreach (var renderer in model.GetComponentsInChildren<SkinnedMeshRenderer>(false))
            {
                if (!renderer.gameObject.activeInHierarchy || renderer.sharedMesh == null)
                {
                    continue;
                }
                if (bounds.HasValue)
                {
                    var merged = bounds.Value;
                    merged.Encapsulate(renderer.bounds);
                    bounds = merged;
                }
                else
                {
                    bounds = renderer.bounds;
                }
            }
            scale = bounds.HasValue && bounds.Value.size.y > 0f ? HumanoidBody.Height / bounds.Value.size.y : 1f;
            model.transform.localScale = Vector3.one * scale;
            foreach (var renderer in model.GetComponentsInChildren<Renderer>(true))
            {
                var materials = new Material[Math.Max(1, renderer.sharedMaterials.Length)];
                for (int i = 0; i < materials.Length; i++)
                {
                    materials[i] = material;
                }
                renderer.sharedMaterials = materials;
            }
            var animator = model.GetComponent<Animator>();
            if (animator == null)
            {
                animator = model.AddComponent<Animator>();
            }
            animator.avatar = source.Avatar;
            animator.applyRootMotion = false;
            animator.runtimeAnimatorController = CreateController(source);
            if (model.GetComponent<HumanoidAnimationEvents>() == null)
            {
                model.AddComponent<HumanoidAnimationEvents>(); // the clips' OnFootstep and OnLand events have a receiver
            }
            var rig = HumanoidAvatarBinding.Bind(root, animator, limbLayer);
            // The pose is evaluated once per physics step with the fixed time step, not once per rendered frame with the frame's delta: in the first frames after a scene load that delta is not yet the
            // fixed one, which left the pose of two runs of one session apart by up to 4 mm (the first A02 run's replays were not identical in the feet, the pelvis and the limb margin).
            animator.updateMode = AnimatorUpdateMode.Fixed;
            return rig;
        }
    }
}
