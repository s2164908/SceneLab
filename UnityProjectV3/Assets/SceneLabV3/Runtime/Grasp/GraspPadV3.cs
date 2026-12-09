using System.Collections.Generic;
using UnityEngine;

namespace SceneLab.V3.Grasp
{
    public sealed class GraspPadV3 : MonoBehaviour
    {
        public ContactGatedGraspV3 owner;
        public int padIndex;
        private readonly HashSet<int> _contacts = new HashSet<int>();
        // The smallest ContactPoint.separation of the latest collision with each collider: positive is a
        // gap (a SPECULATIVE contact exists within the contactOffset, ~10 mm, without touching), zero or
        // negative is a real touch. The grasp joint is gated on this (docs/stage31/cap4_forearm_clearance.md).
        private readonly List<ContactPoint> _points = new List<ContactPoint>();

        private struct Closest
        {
            public float Separation;
            public Vector3 Point;
            public Vector3 Normal;
            public Collider Pad;
        }

        private readonly Dictionary<int, Closest> _closest = new Dictionary<int, Closest>();

        public bool TryGetSeparation(Collider other, out float separation)
        {
            separation = float.PositiveInfinity;
            if (other != null && _closest.TryGetValue(other.GetInstanceID(), out Closest value))
            {
                separation = value.Separation;
                return true;
            }
            return false;
        }

        // The contact point with the smallest separation of the latest collision with ``other``.
        public bool TryGetClosest(
            Collider other,
            out float separation,
            out Vector3 point,
            out Vector3 normal,
            out Collider pad)
        {
            separation = float.PositiveInfinity;
            point = Vector3.zero;
            normal = Vector3.up;
            pad = null;
            if (other == null || !_closest.TryGetValue(other.GetInstanceID(), out Closest value))
            {
                return false;
            }
            separation = value.Separation;
            point = value.Point;
            normal = value.Normal;
            pad = value.Pad;
            return true;
        }

        private void Record(Collision collision)
        {
            if (collision.collider == null)
            {
                return;
            }
            _points.Clear();
            collision.GetContacts(_points);
            var best = new Closest
            {
                Separation = float.PositiveInfinity,
                Normal = Vector3.up,
                Pad = collision.thisCollider,
            };
            for (int index = 0; index < _points.Count; index++)
            {
                if (_points[index].separation < best.Separation)
                {
                    best.Separation = _points[index].separation;
                    best.Point = _points[index].point;
                    best.Normal = _points[index].normal;
                }
            }
            _closest[collision.collider.GetInstanceID()] = best;
        }

        public bool HasContact(Collider other)
        {
            return other != null && _contacts.Contains(other.GetInstanceID());
        }

        // A contact with a stated separation (tests and any caller without a Collision): recorded as the
        // pad's closest contact point to ``other`` before the contact is observed.
        public void Observe(Collider other, float separation)
        {
            if (other != null)
            {
                _closest[other.GetInstanceID()] = new Closest
                {
                    Separation = separation,
                    Point = transform.position,
                    Normal = Vector3.up,
                    Pad = GetComponentInChildren<Collider>(),
                };
            }
            Observe(other);
        }

        public void Observe(Collider other)
        {
            if (other == null)
            {
                return;
            }
            _contacts.Add(other.GetInstanceID());
            owner?.RegisterContact(this, other);
        }

        public void Forget(Collider other)
        {
            if (other == null)
            {
                return;
            }
            _contacts.Remove(other.GetInstanceID());
            _closest.Remove(other.GetInstanceID());
            owner?.UnregisterContact(this, other);
        }

        private void OnCollisionEnter(Collision collision)
        {
            Record(collision);
            Observe(collision.collider);
        }

        private void OnCollisionStay(Collision collision)
        {
            Record(collision);
            Observe(collision.collider);
        }

        private void OnCollisionExit(Collision collision)
        {
            Forget(collision.collider);
        }
    }
}
