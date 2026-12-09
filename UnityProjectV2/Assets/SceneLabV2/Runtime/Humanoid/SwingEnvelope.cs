// The humanoid's lateral swing envelope and limb clearance (S3-B26; 05 §5.2, §11.2).
//
// Envelope: at every step, the farthest lateral reach of the forearm and hand capsules from the
// body's vertical axis, in the body's own frame (|local x| of each capsule end plus its radius),
// split into straight walking and turning (|yaw rate| above TurnThresholdDegPerS). The humanoid's
// navigation radius is r_h = envelope + 0.05 m, measured on straight walking and turns up to 90
// degrees at walk speed (smoke test T9).
//
// Clearance (DM2b): a limb or hand capsule keeps a margin of at least Margin to every collider that is
// not an allowed contact (its own body, the floor and other walkable supports), checked by an
// overlap query of the capsule inflated by the margin; the penetration depth of a touching pair comes
// from Physics.ComputePenetration with the capsule's current pose, as the verifier specifies.

using System;
using System.Collections.Generic;
using UnityEngine;

namespace SceneLab.V2.Humanoid
{
    public sealed class SwingEnvelope
    {
        public const float NavRadiusMarginM = 0.05f;
        public const float TurnThresholdDegPerS = 5f;
        public const float ClearanceMarginM = 0.05f;

        public float StraightM;
        public float TurningM;
        public int StraightSamples;
        public int TurningSamples;

        public float EnvelopeM => Mathf.Max(StraightM, TurningM);

        public float NavigationRadiusM => EnvelopeM + NavRadiusMarginM;

        /// <summary>Records one step; returns this step's lateral reach.</summary>
        public float Sample(Transform root, HumanoidRig rig, float yawRateDegPerS)
        {
            float reach = LateralReach(root, rig);
            if (Mathf.Abs(yawRateDegPerS) > TurnThresholdDegPerS)
            {
                TurningM = Mathf.Max(TurningM, reach);
                TurningSamples++;
            }
            else
            {
                StraightM = Mathf.Max(StraightM, reach);
                StraightSamples++;
            }
            return reach;
        }

        public static float LateralReach(Transform root, HumanoidRig rig)
        {
            float reach = 0f;
            var frame = Quaternion.Inverse(Quaternion.Euler(0f, root.eulerAngles.y, 0f));
            foreach (var capsule in rig.limbs)
            {
                if (Array.IndexOf(HumanoidBody.EnvelopeSegments, capsule.name.Substring("limb:".Length)) < 0)
                {
                    continue;
                }
                Ends(capsule, out Vector3 a, out Vector3 b, out float radius);
                float la = Mathf.Abs((frame * (a - root.position)).x);
                float lb = Mathf.Abs((frame * (b - root.position)).x);
                reach = Mathf.Max(reach, Mathf.Max(la, lb) + radius);
            }
            return reach;
        }

        /// <summary>World centres of a capsule's two end spheres and its world radius.</summary>
        public static void Ends(CapsuleCollider capsule, out Vector3 a, out Vector3 b, out float radius)
        {
            var t = capsule.transform;
            Vector3 scale = t.lossyScale;
            Vector3 axis;
            float axisScale;
            float radiusScale;
            switch (capsule.direction)
            {
                case 0:
                    axis = t.right;
                    axisScale = Mathf.Abs(scale.x);
                    radiusScale = Mathf.Max(Mathf.Abs(scale.y), Mathf.Abs(scale.z));
                    break;
                case 2:
                    axis = t.forward;
                    axisScale = Mathf.Abs(scale.z);
                    radiusScale = Mathf.Max(Mathf.Abs(scale.x), Mathf.Abs(scale.y));
                    break;
                default:
                    axis = t.up;
                    axisScale = Mathf.Abs(scale.y);
                    radiusScale = Mathf.Max(Mathf.Abs(scale.x), Mathf.Abs(scale.z));
                    break;
            }
            radius = capsule.radius * radiusScale;
            float half = Mathf.Max(0f, 0.5f * capsule.height * axisScale - radius);
            Vector3 centre = t.TransformPoint(capsule.center);
            a = centre + axis * half;
            b = centre - axis * half;
        }

        /// <summary>
        /// The smallest surface distance this step between any limb capsule and a collider outside
        /// <paramref name="allowedLayers"/> within <paramref name="searchM"/> (negative when they
        /// overlap), and the pair that attains it. Closest points are refined twice between the
        /// capsule's axis and the collider, which is exact for the convex colliders the scenes use.
        /// </summary>
        public static float MinLimbMargin(HumanoidRig rig, int allowedLayers, float searchM, out string pair)
        {
            float best = float.PositiveInfinity;
            pair = null;
            var buffer = new Collider[32];
            foreach (var capsule in rig.limbs)
            {
                Ends(capsule, out Vector3 a, out Vector3 b, out float radius);
                int count = Physics.OverlapCapsuleNonAlloc(a, b, radius + searchM, buffer, ~allowedLayers, QueryTriggerInteraction.Ignore);
                for (int i = 0; i < count; i++)
                {
                    var other = buffer[i];
                    if (other.transform.IsChildOf(rig.transform) || (other is MeshCollider mesh && !mesh.convex))
                    {
                        continue;
                    }
                    float distance = float.PositiveInfinity;
                    for (int k = 0; k <= 4; k++)
                    {
                        Vector3 p = Vector3.Lerp(a, b, k / 4f);
                        for (int refine = 0; refine < 2; refine++)
                        {
                            Vector3 q = other.ClosestPoint(p);
                            p = ClosestOnSegment(a, b, q);
                        }
                        Vector3 surface = other.ClosestPoint(p);
                        distance = Mathf.Min(distance, Vector3.Distance(p, surface) - radius);
                    }
                    if (distance < best)
                    {
                        best = distance;
                        pair = capsule.name + "|" + other.name;
                    }
                }
            }
            return best;
        }

        public static Vector3 ClosestOnSegment(Vector3 a, Vector3 b, Vector3 point)
        {
            Vector3 ab = b - a;
            float lengthSq = ab.sqrMagnitude;
            if (lengthSq < 1e-12f)
            {
                return a;
            }
            return a + ab * Mathf.Clamp01(Vector3.Dot(point - a, ab) / lengthSq);
        }

        /// <summary>
        /// The worst penetration depth this step of any limb capsule into a collider outside
        /// <paramref name="allowedLayers"/> (0 when none overlaps), and the pair that attains it: telemetry v2's
        /// limb_max_pen_m and, with the pair, worst_pair_id.
        /// </summary>
        public static float LimbPenetration(HumanoidRig rig, int allowedLayers, out CapsuleCollider worstLimb, out Collider worstOther)
        {
            float worst = 0f;
            worstLimb = null;
            worstOther = null;
            var buffer = new Collider[32];
            foreach (var capsule in rig.limbs)
            {
                Ends(capsule, out Vector3 a, out Vector3 b, out float radius);
                int count = Physics.OverlapCapsuleNonAlloc(a, b, radius, buffer, ~allowedLayers, QueryTriggerInteraction.Ignore);
                for (int i = 0; i < count; i++)
                {
                    var other = buffer[i];
                    if (other.transform.IsChildOf(rig.transform) || (other is MeshCollider mesh && !mesh.convex))
                    {
                        continue;
                    }
                    if (Physics.ComputePenetration(capsule, capsule.transform.position, capsule.transform.rotation,
                            other, other.transform.position, other.transform.rotation, out _, out float depth) && depth > worst)
                    {
                        worst = depth;
                        worstLimb = capsule;
                        worstOther = other;
                    }
                }
            }
            return worst;
        }

        /// <summary>
        /// Limb clearance this step: the worst penetration depth of any limb capsule into a collider
        /// outside <paramref name="allowedLayers"/>, and the names of colliders inside the margin.
        /// </summary>
        public static float LimbClearance(HumanoidRig rig, int allowedLayers, float margin, List<string> withinMargin)
        {
            float worst = 0f;
            var buffer = new Collider[32];
            foreach (var capsule in rig.limbs)
            {
                Ends(capsule, out Vector3 a, out Vector3 b, out float radius);
                int count = Physics.OverlapCapsuleNonAlloc(a, b, radius + margin, buffer, ~allowedLayers, QueryTriggerInteraction.Ignore);
                for (int i = 0; i < count; i++)
                {
                    var other = buffer[i];
                    if (other.transform.IsChildOf(rig.transform))
                    {
                        continue;
                    }
                    withinMargin?.Add(capsule.name + "|" + other.name);
                    if (Physics.ComputePenetration(capsule, capsule.transform.position, capsule.transform.rotation,
                            other, other.transform.position, other.transform.rotation, out _, out float depth))
                    {
                        worst = Mathf.Max(worst, depth);
                    }
                }
            }
            return worst;
        }
    }
}
