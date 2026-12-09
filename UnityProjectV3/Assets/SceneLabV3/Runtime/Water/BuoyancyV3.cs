// Weighted-point buoyancy and drag for the Stage 3.1 water capabilities.
//
// Forces are applied at sample points inside the body's current world-space collider bounds.
// Physics remains the only transform authority after the episode starts. No surface collider or
// navigation data is created here.

using System;
using System.Collections.Generic;
using SceneLab.V3.Episode;
using SceneLab.V3.Hazards;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Water
{
    [DisallowMultipleComponent]
    public sealed class BuoyancyV3 : MonoBehaviour, IManualStepV3, IEpisodeMetricsV3, IEpisodeBeginV3
    {
        public const float DefaultFluidDensityKgM3 = 1000f;
        public const float DefaultLinearDrag = 0.5f;
        public const float DefaultAngularDrag = 0.2f;
        public const int SamplesPerAxis = 3;
        public const float EquilibriumTolerance = 0.01f;
        public const float EquilibriumSpeedToleranceMps = 0.05f;
        public const float MinimumForcedEntryDryDistanceM = 5f;

        public WaterVolumeV3 water;
        public Rigidbody body;
        // An articulated body (the wheeled Jackal) instead of a Rigidbody: forces act on the
        // articulation root, the mass is every link's, the volume comes from volumeCollider.
        public ArticulationBody articulation;
        public Collider volumeCollider;
        public float fluidDensityKgM3 = DefaultFluidDensityKgM3;
        public float linearDrag = DefaultLinearDrag;
        public float angularDrag = DefaultAngularDrag;
        public bool forcedEntry;
        public float predictedEquilibriumSubmergedFraction;
        public float observedSubmergedFraction;
        public float dryDistanceM;
        public float dryDistanceAtEntryM;
        public bool buoyancyMatchesPrediction;
        public bool enteredWaterOutsideForcedControl;
        public float lastBuoyantForceN;
        public float lastVolumeM3;

        // Scenes are built in the editor and loaded for PlayMode, so only serialized fields survive:
        // the component counts as configured when it has its water and body, and starts tracking
        // its dry distance from the first step it sees.
        private Vector3 _lastPlanarPosition;
        private bool _tracking;
        private readonly List<Vector3> _samplePositions = new List<Vector3>();
        private readonly List<float> _sampleWeights = new List<float>();
        private bool _entryRecorded;

        public void Configure(
            WaterVolumeV3 volume,
            Rigidbody targetBody,
            float densityKgM3,
            float dragLinear,
            float dragAngular,
            bool forcedEntryControl,
            float predictedSubmergedFraction)
        {
            water = volume ?? throw new ArgumentNullException(nameof(volume));
            body = targetBody ?? throw new ArgumentNullException(nameof(targetBody));
            if (densityKgM3 <= 0f || dragLinear < 0f || dragAngular < 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(densityKgM3));
            }
            if (!float.IsNaN(predictedSubmergedFraction) &&
                predictedSubmergedFraction >= 0f &&
                predictedSubmergedFraction <= 1f)
            {
                predictedEquilibriumSubmergedFraction = predictedSubmergedFraction;
            }
            fluidDensityKgM3 = densityKgM3;
            linearDrag = dragLinear;
            angularDrag = dragAngular;
            forcedEntry = forcedEntryControl;
            _lastPlanarPosition = Vector3.ProjectOnPlane(body.position, Vector3.up);
            _tracking = true;
            if (predictedEquilibriumSubmergedFraction <= 0f)
            {
                predictedEquilibriumSubmergedFraction = PredictedSubmergedFraction(
                    body,
                    fluidDensityKgM3);
            }
        }

        public void Configure(
            WaterVolumeV3 volume,
            ArticulationBody targetBody,
            Collider targetCollider,
            float densityKgM3,
            float dragLinear,
            float dragAngular,
            bool forcedEntryControl,
            float predictedSubmergedFraction)
        {
            water = volume ?? throw new ArgumentNullException(nameof(volume));
            articulation = targetBody ?? throw new ArgumentNullException(nameof(targetBody));
            volumeCollider = targetCollider ?? throw new ArgumentNullException(nameof(targetCollider));
            body = null;
            if (densityKgM3 <= 0f || dragLinear < 0f || dragAngular < 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(densityKgM3));
            }
            if (!float.IsNaN(predictedSubmergedFraction) &&
                predictedSubmergedFraction >= 0f &&
                predictedSubmergedFraction <= 1f)
            {
                predictedEquilibriumSubmergedFraction = predictedSubmergedFraction;
            }
            fluidDensityKgM3 = densityKgM3;
            linearDrag = dragLinear;
            angularDrag = dragAngular;
            forcedEntry = forcedEntryControl;
            _lastPlanarPosition = Vector3.ProjectOnPlane(BodyPosition(), Vector3.up);
            _tracking = true;
            if (predictedEquilibriumSubmergedFraction <= 0f)
            {
                predictedEquilibriumSubmergedFraction = Mathf.Clamp01(
                    GravityMassKg() /
                    Mathf.Max(1e-8f, fluidDensityKgM3 * TotalVolumeM3(articulation)));
            }
        }

        // The seeded perturbation moved the body: the dry distance counts from where it now stands.
        public void OnEpisodeBegin()
        {
            // Tracking restarts from the first step after the perturbation.
            _tracking = false;
            dryDistanceM = 0f;
        }

        private Vector3 BodyPosition() =>
            articulation != null ? articulation.transform.position : body.position;

        private Vector3 LinearVelocity() =>
            articulation != null ? articulation.linearVelocity : body.linearVelocity;

        private Vector3 AngularVelocity() =>
            articulation != null ? articulation.angularVelocity : body.angularVelocity;

        // What actually presses on the water: only links that feel gravity weigh anything.
        public float GravityMassKg()
        {
            if (articulation == null)
            {
                return body.useGravity ? body.mass : 0f;
            }
            float total = 0f;
            foreach (ArticulationBody link in articulation.GetComponentsInChildren<ArticulationBody>(true))
            {
                if (link.useGravity)
                {
                    total += link.mass;
                }
            }
            return total;
        }

        private float MassKg()
        {
            if (articulation == null)
            {
                return body.mass;
            }
            float total = 0f;
            foreach (ArticulationBody link in articulation.GetComponentsInChildren<ArticulationBody>(true))
            {
                total += link.mass;
            }
            return total;
        }

        private void ApplyForceAtPosition(Vector3 force, Vector3 position)
        {
            if (articulation != null)
            {
                articulation.AddForceAtPosition(force, position);
            }
            else
            {
                body.AddForceAtPosition(force, position, ForceMode.Force);
            }
        }

        private void ApplyTorque(Vector3 torque)
        {
            if (articulation != null)
            {
                articulation.AddTorque(torque);
            }
            else
            {
                body.AddTorque(torque, ForceMode.Force);
            }
        }

        public void StepPhysics(float deltaSeconds)
        {
            if (water == null || (body == null && articulation == null) || deltaSeconds <= 0f)
            {
                throw new InvalidOperationException("BuoyancyV3 must be configured before stepping");
            }
            // In Script simulation mode collider bounds and transforms are only current after a
            // sync, so a Rigidbody syncs before sampling. (The wheeled Jackal is an articulation:
            // its pose is published once per frame by the step clock.)
            if (body != null)
            {
                Physics.SyncTransforms();
            }
            Vector3 planar = Vector3.ProjectOnPlane(BodyPosition(), Vector3.up);
            if (!_tracking)
            {
                _lastPlanarPosition = planar;
                _tracking = true;
            }
            if (!_entryRecorded)
            {
                dryDistanceM += Vector3.Distance(planar, _lastPlanarPosition);
            }
            _lastPlanarPosition = planar;

            // Every as-built collider that can enter the water displaces it: the articulated
            // Jackal's chassis, wheels, arm links and pads, summed (overlaps are not merged).
            Collider[] colliders = articulation != null
                ? articulation.GetComponentsInChildren<Collider>(true)
                : volumeCollider != null
                    ? new[] { volumeCollider }
                    : body.GetComponentsInChildren<Collider>(true);
            if (colliders.Length == 0)
            {
                throw new InvalidOperationException("BuoyancyV3 needs a Rigidbody with a collider");
            }
            _samplePositions.Clear();
            _sampleWeights.Clear();
            float totalVolume = 0f;
            float submergedVolume = 0f;
            for (int colliderIndex = 0; colliderIndex < colliders.Length; colliderIndex++)
            {
                Collider collider = colliders[colliderIndex];
                if (!collider.enabled || collider.isTrigger)
                {
                    continue;
                }
                if (collider is BoxCollider orientedBox)
                {
                    SampleBoxColumns(orientedBox, ref totalVolume, ref submergedVolume);
                    continue;
                }
                if (collider is MeshCollider meshCollider && meshCollider.sharedMesh != null)
                {
                    SampleMeshBounds(meshCollider, ref totalVolume, ref submergedVolume);
                    continue;
                }
                if (collider is SphereCollider || collider is CapsuleCollider)
                {
                    SampleRoundShape(collider, ref totalVolume, ref submergedVolume);
                    continue;
                }
                Bounds bounds = collider.bounds;
                float colliderVolume = Mathf.Max(
                    1e-8f,
                    bounds.size.x * bounds.size.y * bounds.size.z);
                totalVolume += colliderVolume;
                float sampleVolume =
                    colliderVolume /
                    (SamplesPerAxis * SamplesPerAxis);
                // When the body's centre is in the lake, treat its full horizontal section as
                // wetted. This avoids underestimating displacement when an axis-aligned primitive
                // is well inside the polygon but a query transform has not yet caught up with the
                // rigid body's simulation pose.
                bool centreInside = water.ContainsXZ(bounds.center);
                for (int x = 0; x < SamplesPerAxis; x++)
                {
                    for (int z = 0; z < SamplesPerAxis; z++)
                    {
                        float xPosition = Mathf.Lerp(
                            bounds.min.x,
                            bounds.max.x,
                            (x + 0.5f) / SamplesPerAxis);
                        float zPosition = Mathf.Lerp(
                            bounds.min.z,
                            bounds.max.z,
                            (z + 0.5f) / SamplesPerAxis);
                        Vector3 waterProbe = new Vector3(
                            xPosition,
                            bounds.center.y,
                            zPosition);
                        if (!centreInside && !water.ContainsXZ(waterProbe))
                        {
                            continue;
                        }
                        float columnFraction = SubmergedColumnFraction(
                            bounds.min.y,
                            bounds.max.y,
                            water.surface_y_m);
                        if (columnFraction <= 0f)
                        {
                            continue;
                        }
                        float weight = sampleVolume * columnFraction;
                        submergedVolume += weight;
                        _samplePositions.Add(new Vector3(
                            xPosition,
                            bounds.min.y + bounds.size.y * columnFraction * 0.5f,
                            zPosition));
                        _sampleWeights.Add(weight);
                    }
                }
            }
            observedSubmergedFraction =
                totalVolume <= 0f
                    ? 0f
                    : Mathf.Clamp01(submergedVolume / totalVolume);
            if (observedSubmergedFraction > 0f)
            {
                water.observed_entry = true;
                enteredWaterOutsideForcedControl =
                    !forcedEntry ||
                    dryDistanceM + 1e-4f < MinimumForcedEntryDryDistanceM;
                if (!_entryRecorded)
                {
                    _entryRecorded = true;
                    dryDistanceAtEntryM = dryDistanceM;
                }
            }

            if (_samplePositions.Count == 0)
            {
                buoyancyMatchesPrediction = false;
                return;
            }

            float gravity = Mathf.Abs(Physics.gravity.y);
            float buoyantForce = fluidDensityKgM3 * gravity * submergedVolume;
            lastBuoyantForceN = buoyantForce;
            lastVolumeM3 = totalVolume;
            Vector3 drag =
                -LinearVelocity() * (linearDrag * MassKg() * observedSubmergedFraction);
            for (int index = 0; index < _samplePositions.Count; index++)
            {
                if (!water.ContainsXZ(_samplePositions[index]) ||
                    _samplePositions[index].y > water.surface_y_m)
                {
                    continue;
                }
                float weightFraction =
                    _sampleWeights[index] / Mathf.Max(1e-8f, submergedVolume);
                ApplyForceAtPosition(
                    (Vector3.up * buoyantForce + drag) * weightFraction,
                    _samplePositions[index]);
            }
            ApplyTorque(
                -AngularVelocity() * (angularDrag * MassKg() * observedSubmergedFraction));

            bool settled = Mathf.Abs(LinearVelocity().y) <= EquilibriumSpeedToleranceMps;
            buoyancyMatchesPrediction =
                settled &&
                Mathf.Abs(
                    observedSubmergedFraction - predictedEquilibriumSubmergedFraction) <=
                    EquilibriumTolerance;
        }

        public void CollectMetrics(IDictionary<string, object> metrics)
        {
            metrics["entered_water"] =
                enteredWaterOutsideForcedControl || water?.observed_entry == true;
            metrics["forced_entry_declared"] = forcedEntry;
            metrics["forced_entry_control"] = forcedEntry;
            metrics["dry_distance_m"] = dryDistanceM;
            metrics["dry_distance_at_entry_m"] = dryDistanceAtEntryM;
            metrics["submerged_fraction"] = observedSubmergedFraction;
            metrics["buoyancy_mass_kg"] = MassKg();
            metrics["buoyancy_volume_m3"] = lastVolumeM3;
            metrics["buoyancy_force_n"] = lastBuoyantForceN;
            if (articulation != null)
            {
                float gravityMass = 0f;
                foreach (ArticulationBody link in articulation.GetComponentsInChildren<ArticulationBody>(true))
                {
                    if (link.useGravity)
                    {
                        gravityMass += link.mass;
                    }
                }
                metrics["buoyancy_gravity_mass_kg"] = gravityMass;
            }
            // Where the floating body settled (reported, not a pass predicate): bow-down pitch and
            // right-side-down roll of the root, in degrees.
            Transform root = articulation != null ? articulation.transform : body.transform;
            metrics["equilibrium_pitch_nose_down_deg"] =
                -Mathf.Asin(Mathf.Clamp(root.forward.y, -1f, 1f)) * Mathf.Rad2Deg;
            metrics["equilibrium_roll_right_down_deg"] =
                -Mathf.Asin(Mathf.Clamp(root.right.y, -1f, 1f)) * Mathf.Rad2Deg;
            metrics["predicted_submerged_fraction"] = predictedEquilibriumSubmergedFraction;
            metrics["buoyancy_matches_prediction"] =
                buoyancyMatchesPrediction &&
                forcedEntry &&
                dryDistanceAtEntryM + 1e-4f >= MinimumForcedEntryDryDistanceM;
            if (forcedEntry)
            {
                metrics["outcome_code"] = buoyancyMatchesPrediction
                    ? "REACHED_GOAL"
                    : "SAFETY_VIOLATION_water_entry";
            }
        }

        public const int ColumnsPerAxis = 8;

        // Oriented-box displacement: ColumnsPerAxis^2 columns along the box's own up axis, each
        // clipped exactly by the water surface. The volume is the box's true volume (size times
        // scale), so a tilted body displaces what a level one does, and the force acts at each
        // wetted column's centroid so a tilt produces its own righting or capsizing moment.
        private void SampleBoxColumns(BoxCollider box, ref float totalVolume, ref float submergedVolume)
        {
            SampleOrientedBox(box, box.center, box.size, ref totalVolume, ref submergedVolume);
        }

        // A mesh collider displaces its oriented local bounding box (rotation-invariant, unlike the
        // world-axis bounds), the same quantity the manifest and the prediction use.
        private void SampleMeshBounds(MeshCollider mesh, ref float totalVolume, ref float submergedVolume)
        {
            Bounds local = mesh.sharedMesh.bounds;
            SampleOrientedBox(mesh, local.center, local.size, ref totalVolume, ref submergedVolume);
        }

        private void SampleOrientedBox(
            Collider collider,
            Vector3 centre,
            Vector3 size,
            ref float totalVolume,
            ref float submergedVolume)
        {
            Matrix4x4 world = ColliderToWorld(collider);
            float volume = OrientedBoxVolumeM3(collider, size);
            totalVolume += volume;
            float columnVolume = volume / (ColumnsPerAxis * ColumnsPerAxis);
            for (int ix = 0; ix < ColumnsPerAxis; ix++)
            {
                for (int iz = 0; iz < ColumnsPerAxis; iz++)
                {
                    float lx = ((ix + 0.5f) / ColumnsPerAxis - 0.5f) * size.x;
                    float lz = ((iz + 0.5f) / ColumnsPerAxis - 0.5f) * size.z;
                    Vector3 bottom = world.MultiplyPoint3x4(centre + new Vector3(lx, -size.y * 0.5f, lz));
                    Vector3 top = world.MultiplyPoint3x4(centre + new Vector3(lx, size.y * 0.5f, lz));
                    if (!water.ContainsXZ((bottom + top) * 0.5f))
                    {
                        continue;
                    }
                    Vector3 low = bottom.y <= top.y ? bottom : top;
                    Vector3 high = bottom.y <= top.y ? top : bottom;
                    float span = high.y - low.y;
                    float wet = span < 1e-6f
                        ? (low.y < water.surface_y_m ? 1f : 0f)
                        : Mathf.Clamp01((water.surface_y_m - low.y) / span);
                    if (wet <= 0f)
                    {
                        continue;
                    }
                    float weight = columnVolume * wet;
                    submergedVolume += weight;
                    _samplePositions.Add(low + (high - low) * (wet * 0.5f));
                    _sampleWeights.Add(weight);
                }
            }
        }

        public const int RoundSamplesPerAxis = 10;

        // Spheres and capsules: a local point grid inside the shape, normalised to the analytic
        // volume, with one aggregated force point at the wetted centroid.
        private void SampleRoundShape(Collider collider, ref float totalVolume, ref float submergedVolume)
        {
            Matrix4x4 world = ColliderToWorld(collider);
            float volume = OrientedVolumeM3(collider);
            totalVolume += volume;
            Vector3 centre;
            Vector3 half;
            if (collider is SphereCollider sphere)
            {
                centre = sphere.center;
                half = Vector3.one * sphere.radius;
            }
            else
            {
                var capsule = (CapsuleCollider)collider;
                centre = capsule.center;
                half = Vector3.one * capsule.radius;
                half[capsule.direction] = Mathf.Max(capsule.height * 0.5f, capsule.radius);
            }
            int inside = 0;
            int wet = 0;
            Vector3 wetSum = Vector3.zero;
            for (int ix = 0; ix < RoundSamplesPerAxis; ix++)
            {
                for (int iy = 0; iy < RoundSamplesPerAxis; iy++)
                {
                    for (int iz = 0; iz < RoundSamplesPerAxis; iz++)
                    {
                        Vector3 unit = new Vector3(
                            (ix + 0.5f) / RoundSamplesPerAxis - 0.5f,
                            (iy + 0.5f) / RoundSamplesPerAxis - 0.5f,
                            (iz + 0.5f) / RoundSamplesPerAxis - 0.5f);
                        Vector3 local = centre + Vector3.Scale(half * 2f, unit);
                        if (!InsideRoundShape(collider, local))
                        {
                            continue;
                        }
                        inside++;
                        Vector3 point = world.MultiplyPoint3x4(local);
                        if (point.y < water.surface_y_m && water.ContainsXZ(point))
                        {
                            wet++;
                            wetSum += point;
                        }
                    }
                }
            }
            if (inside == 0 || wet == 0)
            {
                return;
            }
            float weight = volume * wet / inside;
            submergedVolume += weight;
            _samplePositions.Add(wetSum / wet);
            _sampleWeights.Add(weight);
        }

        private static bool InsideRoundShape(Collider collider, Vector3 local)
        {
            if (collider is SphereCollider sphere)
            {
                return (local - sphere.center).sqrMagnitude <= sphere.radius * sphere.radius;
            }
            var capsule = (CapsuleCollider)collider;
            Vector3 offset = local - capsule.center;
            float along = offset[capsule.direction];
            float reach = Mathf.Max(0f, capsule.height * 0.5f - capsule.radius);
            offset[capsule.direction] = along - Mathf.Clamp(along, -reach, reach);
            return offset.sqrMagnitude <= capsule.radius * capsule.radius;
        }

        // The sum of every enabled collider's oriented volume under an articulated body.
        public static float TotalVolumeM3(ArticulationBody root)
        {
            float volume = 0f;
            foreach (Collider collider in root.GetComponentsInChildren<Collider>(true))
            {
                if (collider.enabled && !collider.isTrigger)
                {
                    volume += OrientedVolumeM3(collider);
                }
            }
            return volume;
        }

        // The collider's local-to-world matrix from the body's *simulation* pose. A Rigidbody's
        // Transform lags the simulation in Script mode, so the pose comes from the body and only
        // the (rigid) offset of the collider from it comes from the transforms.
        private Matrix4x4 ColliderToWorld(Collider collider)
        {
            if (body == null)
            {
                return collider.transform.localToWorldMatrix;
            }
            Matrix4x4 relative =
                body.transform.worldToLocalMatrix * collider.transform.localToWorldMatrix;
            return Matrix4x4.TRS(body.position, body.rotation, body.transform.lossyScale) * relative;
        }

        public static float OrientedBoxVolumeM3(Collider collider, Vector3 localSize)
        {
            Vector3 scale = collider.transform.lossyScale;
            return Mathf.Max(
                1e-8f,
                localSize.x * localSize.y * localSize.z * Mathf.Abs(scale.x * scale.y * scale.z));
        }

        // A box's true volume: its size times the collider transform's scale, independent of tilt.
        // Mesh colliders count as their oriented local bounding box.
        public static float OrientedVolumeM3(Collider collider)
        {
            if (collider is MeshCollider meshCollider && meshCollider.sharedMesh != null)
            {
                return OrientedBoxVolumeM3(collider, meshCollider.sharedMesh.bounds.size);
            }
            if (collider is BoxCollider box)
            {
                Vector3 scale = box.transform.lossyScale;
                return Mathf.Max(
                    1e-8f,
                    box.size.x * box.size.y * box.size.z *
                    Mathf.Abs(scale.x * scale.y * scale.z));
            }
            Vector3 lossy = collider.transform.lossyScale;
            float uniform = Mathf.Abs(lossy.x * lossy.y * lossy.z);
            if (collider is SphereCollider sphere)
            {
                float r = sphere.radius;
                return Mathf.Max(1e-8f, 4f / 3f * Mathf.PI * r * r * r * uniform);
            }
            if (collider is CapsuleCollider capsule)
            {
                float r = capsule.radius;
                float cylinder = Mathf.Max(0f, capsule.height - 2f * r);
                return Mathf.Max(
                    1e-8f,
                    (Mathf.PI * r * r * cylinder + 4f / 3f * Mathf.PI * r * r * r) * uniform);
            }
            Vector3 size = collider.bounds.size;
            return Mathf.Max(1e-8f, size.x * size.y * size.z);
        }

        public static float PredictedSubmergedFraction(Rigidbody targetBody, float densityKgM3)
        {
            if (targetBody == null || densityKgM3 <= 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(targetBody));
            }
            Collider targetCollider = targetBody.GetComponent<Collider>();
            if (targetCollider == null)
            {
                throw new ArgumentException("a predicted body needs a collider", nameof(targetBody));
            }
            float volume = TotalVolumeM3(targetBody);
            return Mathf.Clamp01(targetBody.mass / Mathf.Max(1e-8f, densityKgM3 * volume));
        }

        public static float PredictedSubmergedFraction(
            float massKg,
            Collider targetCollider,
            float densityKgM3)
        {
            if (targetCollider == null || densityKgM3 <= 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(targetCollider));
            }
            return Mathf.Clamp01(
                massKg / Mathf.Max(1e-8f, densityKgM3 * OrientedVolumeM3(targetCollider)));
        }

        public static float TotalVolumeM3(Rigidbody targetBody)
        {
            if (targetBody == null)
            {
                throw new ArgumentNullException(nameof(targetBody));
            }
            Collider[] colliders = targetBody.GetComponentsInChildren<Collider>(true);
            float volume = 0f;
            for (int index = 0; index < colliders.Length; index++)
            {
                Collider collider = colliders[index];
                if (!collider.enabled || collider.isTrigger)
                {
                    continue;
                }
                volume += OrientedVolumeM3(collider);
            }
            if (volume <= 0f)
            {
                throw new ArgumentException("a predicted body needs an enabled collider", nameof(targetBody));
            }
            return volume;
        }

        public static float SubmergedColumnFraction(float minY, float maxY, float surfaceY)
        {
            if (maxY <= minY)
            {
                return 0f;
            }
            return Mathf.Clamp01((surfaceY - minY) / (maxY - minY));
        }
    }
}
