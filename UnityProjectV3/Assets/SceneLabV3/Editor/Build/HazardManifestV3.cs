// As-built hazard geometry for build_manifest.json. Every number is measured from the built
// colliders, meshes and ray casts rather than copied from the SceneSpec, so verify_v3 can compare
// the built world with the declared one (hurdle lowered, cliff moved, water treated as ground, a
// bridge that does not match its declaration, and so on).

using System.Collections.Generic;
using SceneLab.V2.Json;
using SceneLab.V3.Hazards;
using SceneLab.V3.Vehicle;
using UnityEngine;
using UnityEngine.AI;

namespace SceneLab.V3.Editor.Build
{
    public static class HazardManifestV3
    {
        private const float ProbeHeightM = 60f;

        public static JsonValue Measure(GameObject root)
        {
            Physics.SyncTransforms();
            var rows = JsonValue.NewArray();
            foreach (HurdleMarkerV3 hurdle in root.GetComponentsInChildren<HurdleMarkerV3>(true))
            {
                Bounds bounds = ColliderBounds(hurdle.gameObject);
                rows.Add(JsonValue.NewObject()
                    .Set("kind", "hurdle")
                    .Set("id", hurdle.name)
                    .Set("bounds_min", Vector(bounds.min))
                    .Set("bounds_max", Vector(bounds.max)));
            }
            foreach (CliffEdgeV3 cliff in root.GetComponentsInChildren<CliffEdgeV3>(true))
            {
                rows.Add(MeasureCliff(cliff));
            }
            foreach (WaterVolumeV3 water in root.GetComponentsInChildren<WaterVolumeV3>(true))
            {
                rows.Add(MeasureWater(water));
            }
            foreach (BridgeDeckV3 bridge in root.GetComponentsInChildren<BridgeDeckV3>(true))
            {
                rows.Add(MeasureBridge(bridge));
            }
            foreach (ObstructionMarkerV3 obstruction in
                     root.GetComponentsInChildren<ObstructionMarkerV3>(true))
            {
                Bounds bounds = ColliderBounds(obstruction.gameObject);
                JsonValue row = JsonValue.NewObject()
                    .Set("kind", "obstruction")
                    .Set("id", obstruction.name)
                    .Set("object_id", obstruction.object_id)
                    .Set("bounds_min", Vector(bounds.min))
                    .Set("bounds_max", Vector(bounds.max));
                // Distance from the car's origin to the obstruction's nearest face along the car's
                // heading: the lane position the braking and lane-change policies reason about.
                CarControllerV3 car = root.GetComponentInChildren<CarControllerV3>(true);
                if (car != null)
                {
                    Vector3 heading = Vector3.ProjectOnPlane(car.transform.forward, Vector3.up).normalized;
                    float nearest = float.PositiveInfinity;
                    for (int corner = 0; corner < 8; corner++)
                    {
                        Vector3 point = new Vector3(
                            (corner & 1) == 0 ? bounds.min.x : bounds.max.x,
                            (corner & 2) == 0 ? bounds.min.y : bounds.max.y,
                            (corner & 4) == 0 ? bounds.min.z : bounds.max.z);
                        nearest = Mathf.Min(
                            nearest,
                            Vector3.Dot(point - car.transform.position, heading));
                    }
                    row.Set("distance_ahead_of_car_m", (double)nearest);
                }
                rows.Add(row);
            }
            foreach (ProtectedActorMarkerV3 protectedActor in
                     root.GetComponentsInChildren<ProtectedActorMarkerV3>(true))
            {
                var path = JsonValue.NewArray();
                foreach (Vector2 point in protectedActor.declared_path)
                {
                    path.Add(JsonValue.NewArray()
                        .Add(JsonValue.From((double)point.x))
                        .Add(JsonValue.From((double)point.y)));
                }
                JsonValue row = JsonValue.NewObject()
                    .Set("kind", "protected_actor")
                    .Set("id", protectedActor.actor_id)
                    .Set("policy_gap_m", (double)protectedActor.policy_gap_m)
                    .Set("position", XZ(protectedActor.transform.position))
                    .Set("declared_path", path);
                if (protectedActor.declared_path.Length > 0)
                {
                    Vector2 end = protectedActor.declared_path[protectedActor.declared_path.Length - 1];
                    row.Set("declared_path_end", JsonValue.NewArray()
                        .Add(JsonValue.From((double)end.x))
                        .Add(JsonValue.From((double)end.y)));
                }
                rows.Add(row);
            }
            var result = JsonValue.NewObject().Set("hazards", rows);
            RouteMarkerV3 route = root.GetComponentInChildren<RouteMarkerV3>(true);
            if (route != null)
            {
                result.Set("goal_point", JsonValue.NewArray()
                    .Add(JsonValue.From((double)route.goal.x))
                    .Add(JsonValue.From((double)route.goal.y)));
                result.Set("route_mode", route.mode);
            }
            return result;
        }

        // Scenery drawn but never simulated (street road, A06 props, the A09 car mesh): it must carry
        // no collider and no body, so the count of both is part of the manifest.
        public static JsonValue MeasureVisualOnly(GameObject root)
        {
            long objects = 0;
            long colliders = 0;
            long bodies = 0;
            foreach (VisualOnlyV3 marker in root.GetComponentsInChildren<VisualOnlyV3>(true))
            {
                objects++;
                colliders += marker.GetComponentsInChildren<Collider>(true).Length;
                bodies += marker.GetComponentsInChildren<Rigidbody>(true).Length +
                          marker.GetComponentsInChildren<ArticulationBody>(true).Length;
            }
            return JsonValue.NewObject()
                .Set("objects", objects)
                .Set("colliders", colliders)
                .Set("bodies", bodies);
        }

        private static JsonValue MeasureCliff(CliffEdgeV3 cliff)
        {
            Transform t = cliff.transform;
            Vector3 start = t.TransformPoint(new Vector3(cliff.start.x, 0f, cliff.start.y));
            Vector3 end = t.TransformPoint(new Vector3(cliff.end.x, 0f, cliff.end.y));
            Vector3 mid = (start + end) * 0.5f;
            Vector3 edge = end - start;
            Vector3 across = Vector3.Cross(Vector3.up, edge).normalized;
            // The cliff faces away from the route: sample the ground on both sides of the edge and
            // call the higher one the top. A side with no ground at all is an unbounded drop.
            float a = GroundY(mid + across * 0.5f);
            float b = GroundY(mid - across * 0.5f);
            float top = Mathf.Max(a, b);
            float bottom = Mathf.Min(a, b);
            JsonValue row = JsonValue.NewObject()
                .Set("kind", "cliff")
                .Set("id", cliff.name)
                .Set("edge_start", XZ(start))
                .Set("edge_end", XZ(end));
            if (float.IsNegativeInfinity(top))
            {
                return row.Set("drop_m", JsonValue.Null);
            }
            return row.Set(
                "drop_m",
                float.IsNegativeInfinity(bottom) ? JsonValue.Null : JsonValue.From((double)(top - bottom)));
        }

        private static JsonValue MeasureWater(WaterVolumeV3 water)
        {
            var polygon = JsonValue.NewArray();
            Vector3 centre = Vector3.zero;
            foreach (Vector2 point in water.polygon)
            {
                Vector3 world = water.transform.TransformPoint(new Vector3(point.x, 0f, point.y));
                polygon.Add(XZ(world));
                centre += world;
            }
            centre /= Mathf.Max(1, water.polygon.Length);
            bool ownCollider = water.GetComponentInChildren<Collider>(true) != null;
            // A walkable surface at the water level, wherever it came from, counts as a surface
            // collider: probe the polygon's vertices and centroid from above.
            bool groundAtSurface = ownCollider;
            var samples = new List<Vector3> { centre };
            foreach (Vector2 point in water.polygon)
            {
                Vector3 vertex = water.transform.TransformPoint(new Vector3(point.x, 0f, point.y));
                samples.Add(Vector3.Lerp(vertex, centre, 0.1f));
            }
            foreach (Vector3 sample in samples)
            {
                // A declared bridge deck is the one thing allowed over the water.
                float y = GroundY(sample, ignoreBridgeDecks: true);
                if (!float.IsNegativeInfinity(y) && y > water.surface_y_m - 0.2f)
                {
                    groundAtSurface = true;
                }
            }
            bool navmesh = NavMesh.SamplePosition(
                new Vector3(centre.x, water.surface_y_m, centre.z),
                out NavMeshHit _,
                1.0f,
                NavMesh.AllAreas);
            return JsonValue.NewObject()
                .Set("kind", "water")
                .Set("id", water.name)
                .Set("polygon", polygon)
                .Set("surface_y_m", (double)water.surface_y_m)
                .Set("depth_m", (double)water.depth_m)
                .Set("surface_collider", groundAtSurface)
                .Set("navmesh_area_over_surface", navmesh);
        }

        private static JsonValue MeasureBridge(BridgeDeckV3 bridge)
        {
            Collider collider = bridge.GetComponent<Collider>();
            Bounds bounds = ColliderBounds(bridge.gameObject);
            Vector3 forward = bridge.transform.forward;
            float planar = new Vector2(forward.x, forward.z).magnitude;
            float slope = Mathf.Atan2(forward.y, Mathf.Max(planar, 1e-6f)) * Mathf.Rad2Deg;
            float width = collider is BoxCollider box
                ? box.size.x * bridge.transform.lossyScale.x
                : bounds.size.x;
            return JsonValue.NewObject()
                .Set("kind", "bridge")
                .Set("id", bridge.name)
                .Set("deck_bounds_min", Vector(bounds.min))
                .Set("deck_bounds_max", Vector(bounds.max))
                .Set("deck_has_collider", collider != null && collider.enabled)
                .Set("width_m", (double)width)
                .Set("slope_deg", (double)Mathf.Abs(slope));
        }

        private static Bounds ColliderBounds(GameObject target)
        {
            Collider[] colliders = target.GetComponentsInChildren<Collider>(true);
            if (colliders.Length == 0)
            {
                return new Bounds(target.transform.position, Vector3.zero);
            }
            Bounds bounds = colliders[0].bounds;
            for (int index = 1; index < colliders.Length; index++)
            {
                bounds.Encapsulate(colliders[index].bounds);
            }
            return bounds;
        }

        // Highest collider surface under a point, or -infinity when nothing is there.
        private static float GroundY(Vector3 point, bool ignoreBridgeDecks = false)
        {
            Vector3 origin = new Vector3(point.x, ProbeHeightM, point.z);
            RaycastHit[] hits = Physics.RaycastAll(
                origin,
                Vector3.down,
                2f * ProbeHeightM,
                ~0,
                QueryTriggerInteraction.Ignore);
            float best = float.NegativeInfinity;
            foreach (RaycastHit hit in hits)
            {
                if (ignoreBridgeDecks && hit.collider.GetComponentInParent<BridgeDeckV3>() != null)
                {
                    continue;
                }
                best = Mathf.Max(best, hit.point.y);
            }
            return best;
        }

        private static JsonValue Vector(Vector3 value)
        {
            return JsonValue.NewArray()
                .Add(JsonValue.From((double)value.x))
                .Add(JsonValue.From((double)value.y))
                .Add(JsonValue.From((double)value.z));
        }

        private static JsonValue XZ(Vector3 value)
        {
            return JsonValue.NewArray()
                .Add(JsonValue.From((double)value.x))
                .Add(JsonValue.From((double)value.z));
        }
    }
}
