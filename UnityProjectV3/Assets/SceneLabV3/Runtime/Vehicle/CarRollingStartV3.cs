// The one place the car's rolling start (DEC-81) writes a velocity: at the episode boundary, before
// the audit and before any task step, the car at rest on its parking brake is given the commanded
// speed along its heading and its wheels the matching spin. Kept in its own file so the gate scan's
// allowlist names exactly this write (Tests/EditMode/HumanoidGateCoverageV3Tests).

using UnityEngine;

namespace SceneLab.V3.Vehicle
{
    internal static class CarRollingStartV3
    {
        internal static void Apply(Rigidbody chassis, WheelCollider[] wheels, Vector3 heading, float speed)
        {
            chassis.linearVelocity = heading * speed;
            chassis.angularVelocity = Vector3.zero;
            // WheelCollider.rotationSpeed is in DEGREES per second (the trace of the first version, which
            // assumed rpm, showed the wheels at 17 % of the road speed: slip -0.7 and a 3 % speed loss).
            float spin = speed / wheels[0].radius * Mathf.Rad2Deg;
            foreach (WheelCollider wheel in wheels)
            {
                wheel.brakeTorque = 0f;
                wheel.motorTorque = 0f;
                wheel.rotationSpeed = spin;
            }
        }
    }
}
