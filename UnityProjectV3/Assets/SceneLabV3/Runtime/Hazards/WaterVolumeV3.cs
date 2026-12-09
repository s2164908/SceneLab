using System;
using System.Collections.Generic;
using SceneLab.V3.Episode;
using UnityEngine;

namespace SceneLab.V3.Hazards
{
    public sealed class WaterVolumeV3 : MonoBehaviour, IEpisodeMetricsV3
    {
        public Vector2[] polygon = Array.Empty<Vector2>();
        public float depth_m = 1f;
        public float surface_y_m;
        public bool observed_entry;

        public void Configure(Vector2[] points, float depth)
        {
            if (points == null || points.Length < 3 || depth <= 0f)
            {
                throw new ArgumentException("water needs a polygon and positive depth");
            }
            polygon = (Vector2[])points.Clone();
            depth_m = depth;
            observed_entry = false;
        }

        public bool ContainsXZ(Vector3 world)
        {
            Vector3 local = transform.InverseTransformPoint(world);
            return ContainsLocalXZ(new Vector2(local.x, local.z));
        }

        public bool ContainsLocalXZ(Vector2 point)
        {
            return SafetyGeometryV3.PointInPolygon(point, polygon);
        }

        public void CollectMetrics(IDictionary<string, object> metrics)
        {
            metrics["entered_water"] = observed_entry;
            metrics["water_surface_y_m"] = surface_y_m;
            metrics["water_depth_m"] = depth_m;
        }
    }
}
