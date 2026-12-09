// The only place the humanoid's code may apply a force, a velocity or a torque to one of its links
// (Stage 3.1 lane B). Every call is counted; the counts go to humanoid_audit_summary.json so the
// verifier can check that the controller is pure joint torque plus the DEC-61 pelvis stabiliser.
// An EditMode test scans the humanoid sources for any other use of these APIs.

using UnityEngine;

namespace SceneLab.V3.Humanoid
{
    public sealed class HumanoidForceGateV3
    {
        public int addForceCalls;
        public int addForceAtPositionCalls;
        public int velocityWrites;
        public int addTorqueCalls;

        // The audit summary covers the logged (episode) steps only: the counters restart at the episode boundary.
        public void ResetCounters()
        {
            addForceCalls = 0;
            addForceAtPositionCalls = 0;
            velocityWrites = 0;
            addTorqueCalls = 0;
        }

        public void AddForce(ArticulationBody body, Vector3 force, ForceMode mode)
        {
            addForceCalls++;
            body.AddForce(force, mode);
        }

        public void AddRelativeForce(ArticulationBody body, Vector3 force, ForceMode mode)
        {
            addForceCalls++;
            body.AddRelativeForce(force, mode);
        }

        public void AddForceAtPosition(ArticulationBody body, Vector3 force, Vector3 position, ForceMode mode)
        {
            addForceAtPositionCalls++;
            body.AddForceAtPosition(force, position, mode);
        }

        public void SetLinearVelocity(ArticulationBody body, Vector3 velocity)
        {
            velocityWrites++;
            body.linearVelocity = velocity;
        }

        public void SetAngularVelocity(ArticulationBody body, Vector3 velocity)
        {
            velocityWrites++;
            body.angularVelocity = velocity;
        }

        public void AddTorque(ArticulationBody body, Vector3 torque, ForceMode mode)
        {
            addTorqueCalls++;
            body.AddTorque(torque, mode);
        }
    }
}
