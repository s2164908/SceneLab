// EditMode test of the canonical label mask's classes (S3-B30; 05 §12.1, docs/stage3/capture_label_masks.md).
//
// Spec-agnostic: it builds whatever spec and catalogue the job supplies and asserts the rule EpisodeCapture.LabelClass applies, never a fixture's value: every
// renderer the beauty frame can draw gets a class other than "other", every renderer under a robot is "robot", and every class is one the profile can number.

using System.Collections.Generic;
using NUnit.Framework;
using SceneLab.V2.Editor.Build;
using SceneLab.V2.Episode;
using SceneLab.V2.Scene;
using UnityEngine;
using UnityEngine.Rendering;

namespace SceneLab.V2.EditModeTests
{
    public sealed class CaptureLabelTests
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

        [Test]
        public void EveryRendererOfTheBuiltScene_GetsALabelClass_AndRobotsAreLabelledRobot()
        {
            var build = SceneBuilderV2.Construct(TestSpec.Load(), TestSpec.Options());
            Transform root = build.Root.transform;
            var classes = new HashSet<string>(EpisodeCapture.LabelClasses);
            var seen = new SortedDictionary<string, int>();
            foreach (var renderer in root.GetComponentsInChildren<Renderer>(true))
            {
                string label = EpisodeCapture.LabelClass(renderer, root);
                Assert.IsTrue(classes.Contains(label), $"{renderer.name}: class {label} is not one of EpisodeCapture.LabelClasses");
                seen[label] = seen.TryGetValue(label, out int n) ? n + 1 : 1;
                var entity = renderer.GetComponentInParent<SceneEntity>(true);
                if (entity != null && entity.collection == "robots")
                {
                    Assert.AreEqual("robot", label, $"{renderer.name} belongs to robot {entity.entityId}");
                }
                if (renderer.shadowCastingMode != ShadowCastingMode.ShadowsOnly)
                {
                    Assert.AreNotEqual("other", label, $"{renderer.name} (under {renderer.transform.parent?.name}) is drawn but has no label class");
                }
            }
            Assert.IsTrue(seen.ContainsKey("floor"), "the scene has no floor-labelled renderer");
            Debug.Log("capture label classes: " + string.Join(", ", seen));
        }
    }
}
