// Whether a wheel touches a Support-layer collider this step (S3-B25; telemetry v2 wheel_grounded_*; 05 §11.2 DM5).
//
// Collision callbacks of an ArticulationBody's colliders go to the GameObject that owns the body, so this sits on
// each wheel link. The telemetry reads Grounded after the step's physics (WaitForFixedUpdate runs after the
// collision callbacks) and calls Consume, which clears it for the next step; sleeping is switched off on the
// robot, because a sleeping body raises no OnCollisionStay.

using UnityEngine;

namespace SceneLab.V2.Jackal
{
    [DisallowMultipleComponent]
    public sealed class WheelContact : MonoBehaviour
    {
        private bool _grounded;
        private int _support = -1;

        public bool Grounded => _grounded;

        /// <summary>Reads the flag and clears it for the next step.</summary>
        public bool Consume()
        {
            bool value = _grounded;
            _grounded = false;
            return value;
        }

        private void Note(Collision collision)
        {
            if (_support < 0)
            {
                _support = LayerMask.NameToLayer("Support");
            }
            if (collision.collider != null && collision.collider.gameObject.layer == _support)
            {
                _grounded = true;
            }
        }

        private void OnCollisionEnter(Collision collision) => Note(collision);

        private void OnCollisionStay(Collision collision) => Note(collision);
    }
}
