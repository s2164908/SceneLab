// A body held motionless (kinematic) through the pre-roll and released when the episode clock
// starts, so what it does next is measured from t = 0 (DEC-78): the cap-1 ball is dropped at the
// scene's own height and starts falling at t = 0, not seconds before the first telemetry frame.
// The release is not a task-controller write: it happens at the episode boundary, before the
// physics audit begins, so no kinematic switch is counted after the start.

using UnityEngine;

namespace SceneLab.V3.Episode
{
    public sealed class HeldUntilEpisodeV3 : MonoBehaviour
    {
        private Rigidbody _body;

        // The seeded perturbation's release velocity, applied at the release.
        public Vector3 ReleaseVelocity { get; set; }

        // A calibration projectile's launch velocity (job.calibration_projectiles, DEC-82 class D): serialised
        // by the builder, added to the perturbation's release velocity (zero for a prop) at the release.
        public Vector3 calibrationVelocity;

        // The built scene is saved and reloaded, which drops private fields: the body is looked up on use.
        private Rigidbody Body => _body != null ? _body : (_body = GetComponent<Rigidbody>());

        public bool Held => Body != null && Body.isKinematic;

        public void Hold()
        {
            if (Body == null)
            {
                return;
            }
            Body.isKinematic = true;
        }

        public void Release()
        {
            if (Body == null || !Body.isKinematic)
            {
                return;
            }
            _body.isKinematic = false;
            _body.linearVelocity = ReleaseVelocity + calibrationVelocity;
            _body.angularVelocity = Vector3.zero;
            _body.WakeUp();
        }
    }
}
