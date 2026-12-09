// The contact impulses one Jackal link receives in a physics step (JackalTractionTests; S3-B25 diagnostic, 22 Oct).
//
// Collision callbacks of an ArticulationBody's colliders go to the GameObject that owns the body (as for WheelContact), so this sits on each
// wheel link and on the chassis link. Every ContactPoint's impulse is split into its part along the contact normal and the rest (friction, if
// the engine reports it); the normals are summed oriented upwards, weighted by the normal impulse. The test reads the sums after the step and
// calls Clear. Nothing here changes the simulation.

using UnityEngine;

namespace SceneLab.V2.DiagnosticTests
{
    [DisallowMultipleComponent]
    public sealed class TractionContactProbe : MonoBehaviour
    {
        /// <summary>The colliders whose contacts count (the surface under test); null counts every contact.</summary>
        public Collider[] surfaces;

        public Vector3 NormalImpulse;
        public Vector3 OtherImpulse;
        public Vector3 CollisionImpulse;
        public Vector3 WeightedNormal;
        public float NormalImpulseSum;
        public int Contacts;
        public int Pairs;
        public int Steps;
        public int OtherContacts;

        public void Clear()
        {
            NormalImpulse = OtherImpulse = CollisionImpulse = WeightedNormal = Vector3.zero;
            NormalImpulseSum = 0f;
            Contacts = Pairs = OtherContacts = 0;
        }

        private bool Counts(Collider other)
        {
            if (surfaces == null)
            {
                return true;
            }
            foreach (var surface in surfaces)
            {
                if (surface == other)
                {
                    return true;
                }
            }
            return false;
        }

        private void OnCollisionStay(Collision collision) => Note(collision);

        private void OnCollisionEnter(Collision collision) => Note(collision);

        private void Note(Collision collision)
        {
            if (!Counts(collision.collider))
            {
                OtherContacts += collision.contactCount;
                return;
            }
            Pairs++;
            CollisionImpulse += collision.impulse;
            for (int i = 0; i < collision.contactCount; i++)
            {
                ContactPoint contact = collision.GetContact(i);
                Vector3 normal = contact.normal.y >= 0f ? contact.normal : -contact.normal;
                Vector3 alongNormal = Vector3.Project(contact.impulse, normal);
                NormalImpulse += alongNormal;
                OtherImpulse += contact.impulse - alongNormal;
                float magnitude = alongNormal.magnitude;
                NormalImpulseSum += magnitude;
                WeightedNormal += magnitude * normal;
                Contacts++;
            }
        }
    }
}
