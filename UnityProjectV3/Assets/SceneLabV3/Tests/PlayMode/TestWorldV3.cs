using SceneLab.V3.Episode;
using UnityEngine;

namespace SceneLab.V3.Tests.PlayMode
{
    // A built scene stays loaded after its test, and its colliders keep colliding. Tests that build
    // their own small worlds (or measure restitution) must not share the physics scene with it.
    // Real evaluations are unaffected: each episode loads its scene in single mode, which unloads
    // the previous one.
    internal static class TestWorldV3
    {
        public static void DestroyBuiltScenes()
        {
            PhysicsAuditV3.Active = null;
            GameObject root;
            while ((root = GameObject.Find("SceneLabRoot")) != null)
            {
                Object.DestroyImmediate(root);
            }
        }
    }
}
