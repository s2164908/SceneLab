// The spec's /lighting/urp applied for one run without touching the template (S3-B30 r5, the manager's decision of 22 Oct;
// the route is spike S-URP's "clone", artifacts/s-urp-r2/).
//
// SceneSpec v2 carries /lighting/urp/shadow_distance_m (5 to 150) and cascade_count (1 to 4). Until this class, the builder
// recorded them and nothing applied them, so every run rendered with the pipeline asset's 50 m and 4 cascades whatever the spec
// said. Apply makes an in-memory copy of the active pipeline asset with the spec's values the current quality level's pipeline;
// Restore puts the previous one back and destroys the copy, so PC_RPAsset is never edited and the template's hash is unchanged.
// The copy keeps the asset's renderer list, so the capture's probe renderer (index 1) is the same. The applied values are read
// back from the pipeline that is current after the swap and go to episode_receipt.json ("urp").

using SceneLab.V2.Json;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace SceneLab.V2.Episode
{
    public sealed class UrpOverride
    {
        private readonly RenderPipelineAsset _previous;
        private readonly UniversalRenderPipelineAsset _clone;

        /// <summary>What was asked, what the current pipeline reports after the swap, and the asset's own values.</summary>
        public readonly JsonValue Record = JsonValue.NewObject();

        /// <summary>The current pipeline's shadow distance and cascade count after the swap (NaN and -1 when nothing was applied).</summary>
        public readonly float AppliedShadowDistanceM = float.NaN;
        public readonly int AppliedCascadeCount = -1;

        public readonly string Problem;

        private UrpOverride(RenderPipelineAsset previous, UniversalRenderPipelineAsset clone, float distance, int cascades, string problem)
        {
            _previous = previous;
            _clone = clone;
            AppliedShadowDistanceM = distance;
            AppliedCascadeCount = cascades;
            Problem = problem;
        }

        /// <summary>Makes a copy of the active URP asset with these values the current pipeline; null values leave the asset's.</summary>
        public static UrpOverride Apply(double? shadowDistanceM, long? cascadeCount)
        {
            var active = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
            if (active == null)
            {
                var none = new UrpOverride(QualitySettings.renderPipeline, null, float.NaN, -1, "urp: the active pipeline is not a URP asset; /lighting/urp not applied");
                none.Record.Set("applied", false).Set("problem", none.Problem);
                return none;
            }
            var previous = QualitySettings.renderPipeline;
            var clone = Object.Instantiate(active);
            clone.name = active.name + " (run override)";
            if (shadowDistanceM.HasValue)
            {
                clone.shadowDistance = (float)shadowDistanceM.Value;
            }
            if (cascadeCount.HasValue)
            {
                clone.shadowCascadeCount = (int)cascadeCount.Value;
            }
            QualitySettings.renderPipeline = clone;
            var now = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
            float distance = now != null ? now.shadowDistance : float.NaN;
            int cascades = now != null ? now.shadowCascadeCount : -1;
            string problem = null;
            if (now != clone)
            {
                problem = "urp: the run's pipeline copy did not become the current pipeline";
            }
            else if ((shadowDistanceM.HasValue && Mathf.Abs(distance - (float)shadowDistanceM.Value) > 1e-4f)
                || (cascadeCount.HasValue && cascades != cascadeCount.Value))
            {
                problem = $"urp: the current pipeline reports {distance} m and {cascades} cascades, the spec asks {shadowDistanceM} m and {cascadeCount}";
            }
            var applied = new UrpOverride(previous, clone, distance, cascades, problem);
            applied.Record
                .Set("applied", problem == null)
                .Set("route", "clone")
                .Set("requested_shadow_distance_m", shadowDistanceM.HasValue ? JsonValue.From(shadowDistanceM.Value) : JsonValue.Null)
                .Set("requested_cascade_count", cascadeCount.HasValue ? JsonValue.From(cascadeCount.Value) : JsonValue.Null)
                .Set("shadow_distance_m", System.Math.Round(distance, 6))
                .Set("cascade_count", (long)cascades)
                .Set("asset", active.name)
                .Set("asset_shadow_distance_m", System.Math.Round(active.shadowDistance, 6))
                .Set("asset_cascade_count", (long)active.shadowCascadeCount);
            if (problem != null)
            {
                applied.Record.Set("problem", problem);
            }
            return applied;
        }

        /// <summary>Puts the previous pipeline back and destroys the copy.</summary>
        public void Restore()
        {
            if (_clone == null)
            {
                return;
            }
            QualitySettings.renderPipeline = _previous;
            Object.Destroy(_clone);
        }
    }
}
