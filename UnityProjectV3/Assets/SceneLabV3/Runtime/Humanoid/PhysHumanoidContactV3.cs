using UnityEngine;

namespace SceneLab.V3.Humanoid
{
    public sealed class PhysHumanoidContactV3 : MonoBehaviour
    {
        public PhysHumanoidV3 owner;
        public bool hand;

        private void OnCollisionEnter(Collision collision)
        {
            owner?.NoteCollision(collision.collider, hand, gameObject.name);
            owner?.NoteContactImpulse(collision, gameObject.name);
        }

        private void OnCollisionStay(Collision collision)
        {
            owner?.NoteCollision(collision.collider, hand, gameObject.name);
            owner?.NoteContactImpulse(collision, gameObject.name);
        }
    }
}
