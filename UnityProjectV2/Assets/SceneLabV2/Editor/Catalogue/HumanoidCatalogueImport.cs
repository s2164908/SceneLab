// Import settings and qualification of the admitted CC0 humanoid, A03 KayKit Adventurers Rogue
// (S3-B26, the CC0 fallback qualification of 05 §5.2; admitted 2026-10-15, docs/stage3/assets A03).
//
// ConfigureFromCommandLine sets the model importer (Humanoid rig created from this model, animations
// imported, the locomotion clips looping, no materials imported: the template assigns owned URP
// materials), so Unity writes the .meta; the .meta is committed, never written by hand.
// QualifyFromCommandLine then answers the qualification questions and writes
// cc0_fallback_qualification.json to -sceneLabOut: is the avatar a valid Mecanim humanoid
// (Avatar.isHuman), does it have walk clips, how tall is the figure, do the limb and hand capsules
// bind (HumanoidAvatarBinding), and what lateral swing envelope does the first walk clip give, sampled
// in place over one cycle. The weapon and cape meshes are hidden (procurement's A03 notes).
//   Unity -batchmode -quit -projectPath WORKSPACE -executeMethod SceneLab.V2.Editor.Catalogue.HumanoidCatalogueImport.ConfigureFromCommandLine
//   Unity -batchmode -quit -projectPath WORKSPACE -executeMethod SceneLab.V2.Editor.Catalogue.HumanoidCatalogueImport.QualifyFromCommandLine -sceneLabOut OUT

using System;
using System.Collections.Generic;
using System.IO;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Json;
using UnityEditor;
using UnityEngine;
using Object = UnityEngine.Object;

namespace SceneLab.V2.Editor.Catalogue
{
    public static class HumanoidCatalogueImport
    {
        public const string ModelPath = "Assets/SceneLabV2/Catalogue/A03/Rogue.fbx";
        public static readonly string[] HiddenMeshes = { "Knife", "Knife_Offhand", "1H_Crossbow", "2H_Crossbow", "Throwable", "Rogue_Cape" };
        public static readonly string[] LoopingClipPrefixes = { "Idle", "Walking", "Running" };

        public static void ConfigureFromCommandLine()
        {
            Exit(() => Configure());
        }

        public static void QualifyFromCommandLine()
        {
            Exit(() =>
            {
                string outDir = CommandLine.Value("-sceneLabOut");
                Directory.CreateDirectory(outDir);
                BuildEntryV2.Write(outDir, "cc0_fallback_qualification.json", Qualify());
            });
        }

        private static void Exit(Action body)
        {
            try
            {
                body();
                EditorApplication.Exit(0);
            }
            catch (Exception exception)
            {
                Debug.LogException(exception);
                EditorApplication.Exit(1);
            }
        }

        public static void Configure()
        {
            var importer = AssetImporter.GetAtPath(ModelPath) as ModelImporter;
            if (importer == null)
            {
                throw new InvalidOperationException($"{ModelPath} is not an imported model");
            }
            importer.animationType = ModelImporterAnimationType.Human;
            importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
            importer.importAnimation = true;
            importer.importCameras = false;
            importer.importLights = false;
            importer.importBlendShapes = false;
            importer.materialImportMode = ModelImporterMaterialImportMode.None;
            importer.globalScale = 1f;
            var clips = importer.defaultClipAnimations;
            foreach (var clip in clips)
            {
                foreach (string prefix in LoopingClipPrefixes)
                {
                    if (clip.name.StartsWith(prefix, StringComparison.Ordinal))
                    {
                        clip.loopTime = true;
                    }
                }
            }
            importer.clipAnimations = clips;
            importer.SaveAndReimport();
            Debug.Log($"[HumanoidCatalogueImport] configured {ModelPath}: {clips.Length} clips");
        }

        public static JsonValue Qualify()
        {
            var assets = AssetDatabase.LoadAllAssetsAtPath(ModelPath);
            Avatar avatar = null;
            var clips = new List<AnimationClip>();
            foreach (var asset in assets)
            {
                if (asset is Avatar a)
                {
                    avatar = a;
                }
                else if (asset is AnimationClip clip && !clip.name.StartsWith("__preview__", StringComparison.Ordinal))
                {
                    clips.Add(clip);
                }
            }
            clips.Sort((x, y) => string.CompareOrdinal(x.name, y.name));
            var report = JsonValue.NewObject()
                .Set("item", "S3-B26 CC0 fallback qualification")
                .Set("asset", "A03 KayKit Adventurers 1.0 Rogue (CC0)")
                .Set("model", ModelPath)
                .Set("unity_version", Application.unityVersion)
                .Set("avatar_present", avatar != null)
                .Set("avatar_is_valid", avatar != null && avatar.isValid)
                .Set("avatar_is_human", avatar != null && avatar.isHuman)
                .Set("clips", JsonWrite.Strings(clips.ConvertAll(c => c.name)));
            AnimationClip walk = clips.Find(c => c.name.StartsWith("Walking_A", StringComparison.Ordinal))
                ?? clips.Find(c => c.name.StartsWith("Walking", StringComparison.Ordinal));
            report.Set("walk_clip", walk == null ? null : walk.name);
            if (walk != null)
            {
                report.Set("walk_clip_length_s", Math.Round((double)walk.length, 4))
                    .Set("walk_clip_is_human_motion", walk.humanMotion)
                    .Set("walk_clip_average_speed_m_s", Math.Round((double)walk.averageSpeed.magnitude, 4))
                    .Set("walk_clip_loops", walk.isLooping);
            }
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(ModelPath);
            var robot = new GameObject("robot:qualification");
            try
            {
                var model = (GameObject)Object.Instantiate(prefab, robot.transform);
                model.name = "model";
                var hidden = new List<string>();
                foreach (var t in model.GetComponentsInChildren<Transform>(true))
                {
                    if (Array.IndexOf(HiddenMeshes, t.name) >= 0)
                    {
                        t.gameObject.SetActive(false);
                        hidden.Add(t.name);
                    }
                }
                hidden.Sort(string.CompareOrdinal);
                report.Set("hidden_meshes", JsonWrite.Strings(hidden));
                long triangles = 0;
                Bounds? bounds = null;
                foreach (var renderer in model.GetComponentsInChildren<SkinnedMeshRenderer>(false))
                {
                    if (!renderer.gameObject.activeInHierarchy || renderer.sharedMesh == null)
                    {
                        continue;
                    }
                    triangles += renderer.sharedMesh.triangles.Length / 3;
                    var b = renderer.bounds;
                    if (bounds.HasValue)
                    {
                        var merged = bounds.Value;
                        merged.Encapsulate(b);
                        bounds = merged;
                    }
                    else
                    {
                        bounds = b;
                    }
                }
                report.Set("visible_triangles", triangles);
                report.Set("height_m", bounds.HasValue ? Math.Round((double)bounds.Value.size.y, 4) : 0.0);
                var animator = model.GetComponent<Animator>();
                if (animator == null || avatar == null || !avatar.isHuman)
                {
                    report.Set("qualified", false).Set("reason", "no Mecanim humanoid avatar");
                    return report;
                }
                animator.avatar = avatar;
                animator.applyRootMotion = false;
                var rig = HumanoidAvatarBinding.Bind(robot, animator, LayerMask.NameToLayer("Limb"));
                report.Set("bound_capsules", (long)rig.limbs.Length);
                report.Set("rest_lateral_reach_m", Math.Round((double)SwingEnvelope.LateralReach(robot.transform, rig), 4));
                if (walk != null)
                {
                    // Sample one walk cycle in place with the editor's AnimationMode (the Animation
                    // window's sampler, which poses humanoid clips through the avatar in edit mode; the
                    // first run's PlayableGraph left the bind pose) and take the largest lateral reach.
                    float envelope = 0f;
                    float minimum = float.MaxValue;
                    const int samples = 60;
                    AnimationMode.StartAnimationMode();
                    try
                    {
                        for (int i = 0; i <= samples; i++)
                        {
                            AnimationMode.BeginSampling();
                            AnimationMode.SampleAnimationClip(model, walk, walk.length * i / samples);
                            AnimationMode.EndSampling();
                            robot.transform.position = Vector3.zero;
                            float reach = SwingEnvelope.LateralReach(robot.transform, rig);
                            envelope = Mathf.Max(envelope, reach);
                            minimum = Mathf.Min(minimum, reach);
                        }
                    }
                    finally
                    {
                        AnimationMode.StopAnimationMode();
                    }
                    float height = bounds.HasValue ? bounds.Value.size.y : 0f;
                    float scale = height > 0f ? HumanoidBody.Height / height : 1f;
                    // The clip must move the arms: a constant reach means the pose was never sampled.
                    bool sampled = envelope - minimum > 1e-3f;
                    report.Set("walk_sampled", sampled)
                        .Set("walk_lateral_envelope_m", Math.Round((double)envelope, 4))
                        .Set("walk_r_h_m", Math.Round((double)(envelope + SwingEnvelope.NavRadiusMarginM), 4))
                        .Set("scale_to_template_height", Math.Round((double)scale, 4))
                        .Set("walk_lateral_envelope_at_template_height_m", Math.Round((double)(envelope * scale), 4))
                        .Set("walk_r_h_at_template_height_m", Math.Round((double)(envelope * scale + SwingEnvelope.NavRadiusMarginM), 4))
                        .Set("envelope_note", "in-place clip sampling, straight walking only; T9 measures turns on the NavMesh");
                    if (!sampled)
                    {
                        report.Set("qualified", false).Set("reason", "the walk clip did not pose the skeleton");
                        return report;
                    }
                }
                bool qualified = avatar.isValid && avatar.isHuman && walk != null && rig.limbs.Length == 12;
                report.Set("qualified", qualified);
                return report;
            }
            finally
            {
                Object.DestroyImmediate(robot);
            }
        }
    }
}
