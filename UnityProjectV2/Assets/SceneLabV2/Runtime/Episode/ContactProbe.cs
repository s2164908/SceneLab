// Penetration and contact queries of telemetry v2 (S3-B27; 05 §11.2).
//
// DM2 is measured by overlap queries plus Physics.ComputePenetration with explicit current poses, not by
// collision callbacks, because kinematic pairs raise none by default. A probe collider (a robot body part
// or a prop) is tested against every collider outside an allowed-layer mask (the allowed-pair matrix:
// wheel and foot against support, resting props against support, robot self-pairs). The result is the
// worst depth and the ids of the pairs, as spec entity ids (SceneEntity), so a finding can name them.

using System.Collections.Generic;
using SceneLab.V2.Scene;
using UnityEngine;

namespace SceneLab.V2.Episode
{
    /// <summary>The pairs one telemetry step found, with the worst depth.</summary>
    public sealed class ContactAccumulator
    {
        private readonly HashSet<string> _pairs = new HashSet<string>();

        public float MaxPenetrationM { get; private set; }

        /// <summary>"a|b" of the pair with the greatest depth; the first touch when nothing penetrates.</summary>
        public string WorstPair { get; private set; }

        public int PairCount => _pairs.Count;

        public void Reset()
        {
            _pairs.Clear();
            MaxPenetrationM = 0f;
            WorstPair = null;
        }

        /// <summary>A pair that overlaps by <paramref name="depth"/> metres.</summary>
        public void Add(string pair, float depth)
        {
            _pairs.Add(pair);
            if (depth > MaxPenetrationM || WorstPair == null)
            {
                MaxPenetrationM = Mathf.Max(MaxPenetrationM, depth);
                WorstPair = pair;
            }
        }

        /// <summary>A pair the controller reported touching (no depth: it slides).</summary>
        public void AddTouch(string pair)
        {
            if (_pairs.Add(pair) && WorstPair == null)
            {
                WorstPair = pair;
            }
        }
    }

    public static class ContactProbe
    {
        private static Collider[] _buffer = new Collider[128];
        private static int _unsupported;

        /// <summary>Overlaps with a non-convex mesh collider that ComputePenetration cannot take (counted, then skipped).</summary>
        public static int UnsupportedPairs => _unsupported;

        /// <summary>The spec id of the entity a collider belongs to (SceneEntity.entityId), else its object's name.</summary>
        public static string OwnerId(Component component)
        {
            var entity = component.GetComponentInParent<SceneEntity>();
            return entity != null ? entity.entityId : component.gameObject.name;
        }

        /// <summary>
        /// Tests <paramref name="probe"/> against every collider whose layer is not in <paramref name="allowedMask"/>
        /// and which is not part of <paramref name="own"/>; each overlapping pair goes into <paramref name="into"/>
        /// as "ownerId|otherId". Call Physics.SyncTransforms() first when transforms changed this step.
        /// </summary>
        public static void Query(Collider probe, int allowedMask, Transform own, string ownerId, ContactAccumulator into)
        {
            if (probe == null || !probe.enabled || probe.isTrigger || probe is CharacterController)
            {
                return;
            }
            Bounds bounds = probe.bounds;
            int count = Physics.OverlapBoxNonAlloc(bounds.center, bounds.extents, _buffer, Quaternion.identity, ~allowedMask, QueryTriggerInteraction.Ignore);
            while (count == _buffer.Length)
            {
                _buffer = new Collider[_buffer.Length * 2];
                count = Physics.OverlapBoxNonAlloc(bounds.center, bounds.extents, _buffer, Quaternion.identity, ~allowedMask, QueryTriggerInteraction.Ignore);
            }
            for (int i = 0; i < count; i++)
            {
                var other = _buffer[i];
                if (other == probe || other.transform.IsChildOf(own))
                {
                    continue;
                }
                if (other is MeshCollider mesh && !mesh.convex)
                {
                    _unsupported++;
                    continue;
                }
                if (Physics.ComputePenetration(probe, probe.transform.position, probe.transform.rotation,
                        other, other.transform.position, other.transform.rotation, out _, out float depth))
                {
                    into.Add(ownerId + "|" + OwnerId(other), depth);
                }
            }
        }

        /// <summary>The layers that never count against a robot body: floors and ramps (Support), robots and limb capsules.</summary>
        public static int RobotAllowedMask()
        {
            return Mask(SceneLayers.Support, SceneLayers.Robot, SceneLayers.Limb);
        }

        public static int Mask(params string[] layers)
        {
            int mask = 0;
            foreach (string layer in layers)
            {
                mask |= 1 << SceneLayers.Index(layer);
            }
            return mask;
        }
    }
}
